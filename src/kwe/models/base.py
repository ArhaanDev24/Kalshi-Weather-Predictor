"""Common model interface and walk-forward runner."""

from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from collections.abc import Callable
from typing import Any

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.log import get_logger
from kwe.models.pmf import Pmf

log = get_logger(__name__)

Features = dict[str, Any]


def is_num(v: Any) -> bool:
    return v is not None and isinstance(v, int | float) and np.isfinite(v)


class Model(ABC):
    """A model outputs a full predictive pmf of the integer settlement temperature."""

    model_id: str = "model"

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.lo = cfg.models.climatology.pmf_min_f
        self.hi = cfg.models.climatology.pmf_max_f

    @abstractmethod
    def fit(self, train_df: pl.DataFrame) -> None:
        """Fit on decision rows whose labels were known before the first prediction."""

    @abstractmethod
    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        """Predictive pmf, or ``None`` when the model's required inputs are unavailable."""


def members(features: Features, names: list[str]) -> np.ndarray[Any, np.dtype[np.float64]]:
    return np.array([float(features[n]) for n in names if is_num(features.get(n))])


PMF_SCHEMA: dict[str, Any] = {
    "model_id": pl.String,
    "city": pl.String,
    "date": pl.Date,
    "decision_id": pl.String,
    "decision_ts": pl.Datetime("us", "UTC"),
    "pmf_lo": pl.Int32,
    "pmf": pl.List(pl.Float64),
}


def walk_forward(
    cfg: Config,
    df: pl.DataFrame,
    factory: Callable[[], Model],
    *,
    first_date: dt.date,
    last_date: dt.date,
    extra: pl.DataFrame | None = None,
) -> pl.DataFrame:
    """Strict walk-forward prediction.

    The model is refit every ``retrain_every_days``. A fold starting on date ``F`` is trained
    only on rows with ``date < F`` whose label was publicly known before the fold's first
    decision timestamp. ``extra`` rows (e.g. event-study timestamps) are predicted with the
    fold model for their date but never used for training.
    """
    step = dt.timedelta(days=cfg.models.walk_forward.retrain_every_days)
    labelled = df.filter(pl.col("tmax_f").is_not_null() & pl.col("known_at").is_not_null())
    out: list[dict[str, Any]] = []
    fold_start = first_date
    model_id = factory().model_id
    while fold_start <= last_date:
        fold_end = min(fold_start + step - dt.timedelta(days=1), last_date)
        target = df.filter(pl.col("date").is_between(fold_start, fold_end))
        ex = (
            extra.filter(pl.col("date").is_between(fold_start, fold_end))
            if extra is not None
            else None
        )
        if target.height or (ex is not None and ex.height):
            frames = [f["decision_ts"] for f in (target, ex) if f is not None and f.height]
            t0 = min(s.min() for s in frames)  # type: ignore[type-var]
            train = labelled.filter((pl.col("date") < fold_start) & (pl.col("known_at") <= t0))
            model = factory()
            model.fit(train)
            for frame in (target, ex):
                if frame is None:
                    continue
                for row in frame.iter_rows(named=True):
                    pmf = model.predict_pmf(row, row["decision_ts"])
                    if pmf is None:
                        continue
                    out.append(
                        {
                            "model_id": model_id,
                            "city": row["city"],
                            "date": row["date"],
                            "decision_id": row["decision_id"],
                            "decision_ts": row["decision_ts"],
                            "pmf_lo": pmf.lo,
                            "pmf": pmf.p.tolist(),
                        }
                    )
        fold_start = fold_end + dt.timedelta(days=1)
    log.info("walk_forward", model=model_id, rows=len(out))
    return pl.DataFrame(out, schema=PMF_SCHEMA)
