"""MOS baseline: MOS point forecast + empirical error distribution by lead time and season."""

from __future__ import annotations

import datetime as dt

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.models.base import Features, Model, is_num
from kwe.models.pmf import Pmf, convolve_error, from_counts

ERR_LO, ERR_HI = -25, 25
WARM_MONTHS = {4, 5, 6, 7, 8, 9}


def season(date: dt.date) -> str:
    return "warm" if date.month in WARM_MONTHS else "cool"


class MosBaseline(Model):
    model_id = "mos"

    def __init__(self, cfg: Config, point_cols: list[str]) -> None:
        super().__init__(cfg)
        self.point_cols = point_cols  # first available column is used
        self.err: dict[tuple[str, str, str], Pmf] = {}

    def fit(self, train_df: pl.DataFrame) -> None:
        self.err.clear()
        e = self.cfg.models.error_dist
        for col in self.point_cols:
            for (did,), g in train_df.drop_nulls(col).group_by(["decision_id"]):
                err = g["tmax_f"].to_numpy().astype(np.float64) - np.round(
                    g[col].to_numpy().astype(np.float64)
                )
                dates = g["date"].to_list()
                age = np.array([(max(dates) - d).days for d in dates], dtype=np.float64)
                w = 0.5 ** (age / e.half_life_days)
                seas = np.array([season(d) for d in dates])
                for s in ("warm", "cool", "all"):
                    m = np.ones(err.size, bool) if s == "all" else seas == s
                    if m.sum() >= e.min_train:
                        self.err[(str(did), col, s)] = from_counts(
                            err[m], ERR_LO, ERR_HI, e.kde_bandwidth_f, w[m]
                        )

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        did = features["decision_id"]
        for col in self.point_cols:
            if not is_num(features.get(col)):
                continue
            for s in (season(features["date"]), "all"):
                err = self.err.get((did, col, s))
                if err is not None:
                    return convolve_error(float(features[col]), err.lo, err.p, self.lo, self.hi)
        return None
