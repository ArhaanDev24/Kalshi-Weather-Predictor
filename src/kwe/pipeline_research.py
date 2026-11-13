"""Research stages: features, walk-forward training, the evaluation panel and skill tables."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.bootstrap import block_bootstrap, ratio_of_sums
from kwe.config import Config
from kwe.data.point_in_time import DECISION_KEYS, PointInTime
from kwe.data.storage import read_table
from kwe.eval.calibration import pit_value
from kwe.eval.scores import crps_pmf
from kwe.features import NOWCAST_COLS, build_features, decision_grid, member_columns
from kwe.log import get_logger
from kwe.markets.implied_probs import add_implied
from kwe.models.base import Model, walk_forward
from kwe.models.climatology import Climatology
from kwe.models.emos import Emos
from kwe.models.gbm_quantile import GbmQuantile
from kwe.models.mos_baseline import MosBaseline
from kwe.models.pmf import Pmf
from kwe.models.raw_ensemble import RawEnsemble
from kwe.models.same_day import SameDayTruncated
from kwe.pipeline_data import load_pit

log = get_logger(__name__)

# Ordered from simplest to most complex; each model is compared with all simpler ones.
MODEL_ORDER = ["climatology", "mos", "raw_ensemble", "emos_pure", "emos", "gbm"]
MOS_POINT_COLS = ["f_mos_gfs", "f_mos_nam"]
GBM_EXTRA = [
    "nbs_spread",
    "gfs_age_h",
    "obs_max",
    "obs_last",
    "obs_n",
    "doy_sin",
    "doy_cos",
    "lead_h",
    "ens_n",
]


def segment_dates(cfg: Config, segment: str) -> tuple[dt.date, dt.date]:
    s = cfg.splits
    if segment == "validation":
        return s.validation_start, s.holdout_start - dt.timedelta(days=1)
    if segment == "holdout":
        return s.holdout_start, s.holdout_end
    raise ValueError(f"unknown segment {segment!r}")


def features_path(cfg: Config) -> Any:
    return cfg.path("features") / "decisions.parquet"


def build_feature_table(cfg: Config, pit: PointInTime | None = None) -> pl.DataFrame:
    pit = pit or load_pit(cfg)
    events = read_table(cfg, "events").filter(
        pl.col("date").is_between(cfg.splits.start, cfg.splits.holdout_end)
    )
    frames = []
    for city_id, city in cfg.cities.items():
        grid = decision_grid(cfg, city_id, city, events)
        if grid.height:
            frames.append(build_features(cfg, pit, city_id, city, grid))
    out = pl.concat(frames, how="diagonal_relaxed")
    path = features_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.write_parquet(path)
    return out


def model_factories(cfg: Config) -> dict[str, Callable[[], Model]]:

    def history() -> pl.DataFrame:
        # Loaded lazily: only the climatology model needs it (the paper trader does not).
        return pl.read_parquet(cfg.path("clean") / "cli_history.parquet")

    members = member_columns(cfg)
    same_day = {d.id for d in cfg.decision_times if d.day_offset == 0}
    gbm_features = [*members, *[c.replace("f_", "bias_", 1) for c in members], *GBM_EXTRA]
    if cfg.experimental.gbm_nowcast_features:
        gbm_features += NOWCAST_COLS

    def named(model: Model, name: str) -> Model:
        model.model_id = name
        return model

    return {
        "climatology": lambda: Climatology(cfg, history()),
        "mos": lambda: named(SameDayTruncated(MosBaseline(cfg, MOS_POINT_COLS)), "mos"),
        "raw_ensemble": lambda: named(SameDayTruncated(RawEnsemble(cfg, members)), "raw_ensemble"),
        "emos_pure": lambda: named(Emos(cfg, "f_mos_gfs", same_day, use_obs=False), "emos_pure"),
        "emos": lambda: named(SameDayTruncated(Emos(cfg, "f_mos_gfs", same_day)), "emos"),
        "gbm": lambda: named(SameDayTruncated(GbmQuantile(cfg, gbm_features)), "gbm"),
    }


def pmf_path(cfg: Config, segment: str) -> Any:
    return cfg.path("results") / f"pmfs_{segment}.parquet"


def train(
    cfg: Config,
    segment: str,
    *,
    features: pl.DataFrame | None = None,
    models: list[str] | None = None,
    extra: pl.DataFrame | None = None,
    save: bool = True,
) -> pl.DataFrame:
    """Walk-forward pmfs for ``segment``. Single-city models: fit per city."""
    df = features if features is not None else pl.read_parquet(features_path(cfg))
    first, last = segment_dates(cfg, segment)
    factories = model_factories(cfg)
    out = []
    for name in models or MODEL_ORDER:
        for city_id in cfg.cities:
            sub = df.filter(pl.col("city") == city_id)
            ex = extra.filter(pl.col("city") == city_id) if extra is not None else None
            if sub.is_empty():
                continue
            out.append(
                walk_forward(cfg, sub, factories[name], first_date=first, last_date=last, extra=ex)
            )
    pmfs = pl.concat(out)
    if save:
        path = pmf_path(cfg, segment)
        path.parent.mkdir(parents=True, exist_ok=True)
        pmfs.write_parquet(path)
    return pmfs


def bucket_probabilities(pmfs: pl.DataFrame, markets: pl.DataFrame) -> pl.DataFrame:
    """Long table of P(bucket) for every pmf row and every market of its event."""
    by_event: dict[tuple[str, dt.date], list[tuple[str, int | None, int | None]]] = {}
    for m in markets.iter_rows(named=True):
        by_event.setdefault((m["city"], m["date"]), []).append(
            (m["market_ticker"], m["lower_f"], m["upper_f"])
        )
    rows = []
    for r in pmfs.iter_rows(named=True):
        pmf = Pmf(r["pmf_lo"], np.asarray(r["pmf"], dtype=np.float64))
        for ticker, lo, hi in by_event.get((r["city"], r["date"]), []):
            rows.append(
                (
                    r["model_id"],
                    r["city"],
                    r["date"],
                    r["decision_id"],
                    r["decision_ts"],
                    ticker,
                    pmf.prob(lo, hi),
                )
            )
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "model_id": pl.String,
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": pl.Datetime("us", "UTC"),
            "bucket_ticker": pl.String,
            "prob": pl.Float64,
        },
    )


def build_panel(
    cfg: Config,
    pit: PointInTime,
    decisions: pl.DataFrame,
    predictions: pl.DataFrame,
    *,
    price_shift_hours: float = 0.0,
) -> pl.DataFrame:
    """One row per (decision, market): quote as-of the decision, model probabilities, outcome.

    ``price_shift_hours`` deliberately reads quotes from *after* the decision; it exists only
    for the timing leak check and must be 0 in any real analysis.
    """
    markets = read_table(cfg, "markets")
    events = read_table(cfg, "events").select("event_ticker", "exhaustive", "n_markets")
    base = (
        decisions.select([*DECISION_KEYS, "event_ticker"])
        .join(
            markets.select(
                "event_ticker", "market_ticker", "lower_f", "upper_f", "result", "settlement_source"
            ),
            on="event_ticker",
        )
        .join(events, on="event_ticker")
    )
    b = cfg.backtest
    q = base.with_columns(
        _real_ts=pl.col("decision_ts"),
        decision_ts=pl.col("decision_ts") + pl.duration(minutes=int(price_shift_hours * 60)),
    )
    q = pit.prices_asof(
        q, interval_min=cfg.kalshi.candle_interval_minutes, max_age_hours=b.max_quote_age_hours
    )
    q = pit.volume_window(
        q, interval_min=cfg.kalshi.candle_interval_minutes, hours=b.liquidity_window_hours
    )
    q = pit.volume_window(
        q,
        interval_min=cfg.kalshi.candle_interval_minutes,
        hours=b.liquidity_window_hours,
        backward=True,
        name="prev_volume",
    )
    q = q.with_columns(decision_ts=pl.col("_real_ts")).drop("_real_ts")
    q = add_implied(
        q,
        ["event_ticker", "decision_id"],
        max_spread=cfg.evaluation.max_spread_for_implied,
    )
    wide = predictions.pivot("model_id", index=[*DECISION_KEYS, "bucket_ticker"], values="prob")
    wide = wide.rename(
        {c: f"p_{c}" for c in wide.columns if c not in (*DECISION_KEYS, "bucket_ticker")}
    )
    q = q.join(
        wide.rename({"bucket_ticker": "market_ticker"}),
        on=[*DECISION_KEYS, "market_ticker"],
        how="left",
    )
    return q.with_columns(
        y=pl.when(pl.col("result") == "yes")
        .then(1.0)
        .when(pl.col("result") == "no")
        .then(0.0)
        .otherwise(None),
        position=pl.when(pl.col("lower_f").is_null())
        .then(pl.lit("lower_tail"))
        .when(pl.col("upper_f").is_null())
        .then(pl.lit("upper_tail"))
        .otherwise(pl.lit("middle")),
        spread=pl.col("yes_ask") - pl.col("yes_bid"),
    ).sort(["decision_ts", "event_ticker", "market_ticker"])


# --------------------------------------------------------------------------- scoring
def event_scores(panel: pl.DataFrame, prob_cols: list[str], floor: float) -> pl.DataFrame:
    """Per (event snapshot, forecaster): multi-category log loss, RPS and Brier.

    Only exhaustive ladders with a settled YES bucket are scored. Probabilities are floored
    and renormalised within the event before scoring so that every forecaster is treated
    alike (market mids can be 0.5c; models can be numerically 0).
    """
    d = panel.filter(pl.col("exhaustive") & pl.col("y").is_not_null()).sort(
        ["decision_ts", "event_ticker", "lower_f"], nulls_last=False
    )
    rows = []
    for (_ts, ev), g in d.group_by(["decision_ts", "event_ticker"], maintain_order=True):
        y = g["y"].to_numpy()
        if y.sum() != 1:
            continue
        k = int(np.argmax(y))
        base = {
            "city": g["city"][0],
            "date": g["date"][0],
            "decision_id": g["decision_id"][0],
            "event_ticker": ev,
            "n_buckets": g.height,
        }
        for c in prob_cols:
            if g[c].null_count():
                continue
            p = np.clip(g[c].to_numpy().astype(np.float64), floor, None)
            p = p / p.sum()
            cdf = np.cumsum(p)[:-1]
            obs = (np.arange(p.size - 1) >= k).astype(np.float64)
            rows.append(
                {
                    **base,
                    "forecaster": c.removeprefix("p_"),
                    "log_loss": float(-np.log(p[k])),
                    "rps": float(((cdf - obs) ** 2).sum()),
                    "brier": float(((p - y) ** 2).mean()),
                }
            )
    return pl.DataFrame(rows, infer_schema_length=None)


def pmf_scores(pmfs: pl.DataFrame, labels: pl.DataFrame, seed: int) -> pl.DataFrame:
    """Per (decision, model): CRPS, randomised PIT, predictive mean and sd."""
    lab = {
        (r["city"], r["date"]): r["tmax_f"]
        for r in labels.drop_nulls("tmax_f").iter_rows(named=True)
    }
    rng = np.random.default_rng(seed)
    rows = []
    for r in pmfs.iter_rows(named=True):
        y = lab.get((r["city"], r["date"]))
        if y is None:
            continue
        pmf = Pmf(r["pmf_lo"], np.asarray(r["pmf"], dtype=np.float64))
        rows.append(
            {
                "model_id": r["model_id"],
                "city": r["city"],
                "date": r["date"],
                "decision_id": r["decision_id"],
                "crps": crps_pmf(pmf, int(y)),
                "pit": pit_value(pmf, int(y), float(rng.random())),
                "mean": pmf.mean(),
                "sd": pmf.std(),
                "abs_err": abs(pmf.mean() - y),
            }
        )
    return pl.DataFrame(rows, infer_schema_length=None)


def common_sample(df: pl.DataFrame, id_col: str, ids: list[str], keys: list[str]) -> pl.DataFrame:
    """Rows restricted to keys that every forecaster in ``ids`` has scored."""
    d = df.filter(pl.col(id_col).is_in(ids))
    full = d.group_by(keys).agg(n=pl.col(id_col).n_unique()).filter(pl.col("n") == len(ids))
    return d.join(full.select(keys), on=keys)


def mean_with_ci(cfg: Config, df: pl.DataFrame, value: str) -> dict[str, float]:
    """Mean of a per-event score with a block-bootstrap CI (days resampled in blocks)."""
    daily = df.group_by("date").agg(s=pl.col(value).sum(), n=pl.len()).sort("date")
    e = cfg.evaluation
    return block_bootstrap(
        (daily["s"].to_numpy().astype(np.float64), daily["n"].to_numpy().astype(np.float64)),
        ratio_of_sums,
        reps=e.bootstrap_reps,
        block=e.block_days,
        seed=cfg.seed,
    )


def skill_with_ci(cfg: Config, df: pl.DataFrame, value: str, ref: pl.DataFrame) -> dict[str, float]:
    """Skill score 1 - mean(score)/mean(reference) on matched days, with bootstrap CI."""
    a = df.group_by("date").agg(s=pl.col(value).sum()).sort("date")
    b = ref.group_by("date").agg(r=pl.col(value).sum()).sort("date")
    j = a.join(b, on="date").sort("date")
    e = cfg.evaluation
    return block_bootstrap(
        (j["s"].to_numpy().astype(np.float64), j["r"].to_numpy().astype(np.float64)),
        lambda s, r: 1.0 - float(s.sum()) / float(r.sum()) if r.sum() else float("nan"),
        reps=e.bootstrap_reps,
        block=e.block_days,
        seed=cfg.seed,
    )


def write_json(cfg: Config, name: str, obj: Any) -> None:
    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    (tables / name).write_text(json.dumps(obj, indent=2, default=str) + "\n")
