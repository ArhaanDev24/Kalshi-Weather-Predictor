"""RQ4: how quickly do market prices incorporate new information?

Two kinds of information events are studied on 1-minute bid/ask candles:

* **model run** - a new GFS MOS or NBM bulletin becomes public (``available_at``);
* **observation** - a same-day METAR raises the running maximum by at least 1 °F.

For each event the frozen primary model is evaluated just *before* and just *after* the new
information using the point-in-time layer, giving a model probability change ``Δp_model`` per
bucket. Market mids are sampled on a grid of horizons around the event. For each horizon τ the
slope β(τ) of

    mid(t + τ) - mid(t - pre)  ~  β(τ) · Δp_model

measures the share of the model's update that the market has incorporated (β = 1 means fully).
β at negative τ shows whether prices move *before* our assumed availability time. The
half-life is the first τ ≥ 0 at which β reaches half of its final (longest-horizon) value.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.data.point_in_time import DECISION_KEYS
from kwe.data.storage import read_table
from kwe.features import build_features
from kwe.log import get_logger
from kwe.util import fnum

log = get_logger(__name__)

HORIZONS_MIN = [-60, -30, -15, -5, 0, 5, 15, 30, 60, 120, 180, 240]
BASELINE_MIN = -90  # reference mid: 90 minutes before the event
EPS = dt.timedelta(seconds=1)
MIN_ABS_UPDATE = 0.03  # only buckets whose model probability moved by >= 3 points
OBS_JUMP_F = 1.0
QUOTE_MAX_AGE_H = 3.0


def _decision_id_for(cfg: Config, ts: dt.datetime, date: dt.date, tz: Any) -> str | None:
    """Configured decision time whose fitted coefficients apply at ``ts`` (latest one <= ts)."""
    best = None
    for d in cfg.decision_times:
        if d.timestamp(date, tz) <= ts:
            best = d.id
    return best


def information_events(cfg: Config, first: dt.date, last: dt.date) -> pl.DataFrame:
    """Timestamps at which new forecasts or a higher observed maximum became public."""
    events = read_table(cfg, "events").filter(
        pl.col("date").is_between(first, last) & pl.col("exhaustive")
    )
    forecasts = read_table(cfg, "forecasts")
    obs = read_table(cfg, "obs")
    rows: list[dict[str, Any]] = []
    for city_id, city in cfg.cities.items():
        ev = events.filter(pl.col("city") == city_id)
        fc = forecasts.filter(
            (pl.col("city") == city_id) & pl.col("model").is_in(["mos_gfs", "mos_nbs"])
        )
        j = ev.join(fc, left_on="date", right_on="valid_date").filter(
            (pl.col("available_at") > pl.col("open_time") + pl.duration(minutes=-BASELINE_MIN))
            & (pl.col("available_at") < pl.col("close_time") - pl.duration(hours=4))
        )
        for r in j.iter_rows(named=True):
            rows.append(
                {
                    "city": city_id,
                    "date": r["date"],
                    "event_ticker": r["event_ticker"],
                    "t": r["available_at"],
                    "kind": f"run:{r['model']}",
                }
            )
        temps = (
            obs.filter((pl.col("city") == city_id) & (pl.col("kind") == "temp"))
            .with_columns(
                date=(pl.col("ts") + pl.duration(hours=city.lst_utc_offset_hours)).dt.date()
            )
            .sort("ts")
        )
        temps = temps.with_columns(
            prev_max=pl.col("temp_f").cum_max().shift(1).over("date")
        ).filter(pl.col("temp_f") >= pl.col("prev_max") + OBS_JUMP_F)
        k = ev.join(temps, on="date").filter(
            (pl.col("available_at") > pl.col("open_time"))
            & (pl.col("available_at") < pl.col("close_time") - pl.duration(hours=4))
        )
        for r in k.iter_rows(named=True):
            local = r["available_at"].astimezone(city.tz)
            if local.hour >= 9:  # early-morning warming is fully anticipated
                rows.append(
                    {
                        "city": city_id,
                        "date": r["date"],
                        "event_ticker": r["event_ticker"],
                        "t": r["available_at"],
                        "kind": "obs:new_max",
                    }
                )
    return pl.DataFrame(rows, infer_schema_length=None).unique(["event_ticker", "t", "kind"])


def run_event_study(cfg: Config) -> dict[str, Any]:
    import json

    from kwe.pipeline_analysis import frozen_path
    from kwe.pipeline_data import load_pit
    from kwe.pipeline_research import bucket_probabilities, features_path, train, write_json

    frozen = json.loads(frozen_path(cfg).read_text())
    model = frozen.get("primary_model", "emos")
    first = max(cfg.kalshi.fine_candles_from, cfg.splits.validation_start)
    last = cfg.splits.holdout_end
    info = information_events(cfg, first, last)
    if info.is_empty():
        return {"n_events": 0}
    pit = load_pit(cfg)
    # Feature rows just before and just after each information event.
    frames = []
    for city_id, city in cfg.cities.items():
        sub = info.filter(pl.col("city") == city_id)
        rows = []
        for r in sub.iter_rows(named=True):
            did = _decision_id_for(cfg, r["t"], r["date"], city.tz)
            if did is None:
                continue
            for tag, ts in (("pre", r["t"] - EPS), ("post", r["t"])):
                rows.append(
                    {
                        "city": city_id,
                        "date": r["date"],
                        "decision_id": did,
                        "decision_ts": ts,
                        "event_ticker": r["event_ticker"],
                        "_tag": tag,
                        "_t": r["t"],
                        "_kind": r["kind"],
                    }
                )
        grid = pl.DataFrame(rows, infer_schema_length=None).with_columns(
            pl.col("decision_ts").cast(pl.Datetime("us", "UTC")),
            pl.col("_t").cast(pl.Datetime("us", "UTC")),
        )
        uniq = grid.select([*DECISION_KEYS, "event_ticker"]).unique()
        feats = build_features(cfg, pit, city_id, city, uniq)
        frames.append((grid, feats))
    grid = pl.concat([g for g, _ in frames])
    extra = pl.concat([f for _, f in frames], how="diagonal_relaxed")
    base = pl.read_parquet(features_path(cfg))
    pmfs = []
    for segment in ("validation", "holdout"):
        pmfs.append(train(cfg, segment, features=base, models=[model], extra=extra, save=False))
    pm = pl.concat(pmfs).join(extra.select(DECISION_KEYS).unique(), on=DECISION_KEYS)
    probs = bucket_probabilities(pm, read_table(cfg, "markets")).rename(
        {"bucket_ticker": "market_ticker"}
    )
    tagged = grid.join(probs, on=DECISION_KEYS)
    wide = tagged.pivot(
        "_tag",
        index=["event_ticker", "_t", "_kind", "market_ticker"],
        values="prob",
        aggregate_function="first",
    ).drop_nulls()
    wide = wide.with_columns(dp_model=pl.col("post") - pl.col("pre")).filter(
        pl.col("dp_model").abs() >= MIN_ABS_UPDATE
    )
    if wide.is_empty():
        return {"n_events": 0}
    # Market mids on the horizon grid (1-minute candles, as-of each timestamp).
    fine = cfg.kalshi.fine_candle_interval_minutes
    out = wide
    for h in [BASELINE_MIN, *HORIZONS_MIN]:
        q = (
            wide.select("market_ticker", "_t")
            .unique()
            .with_columns(decision_ts=pl.col("_t") + pl.duration(minutes=h))
        )
        px = (
            pit.prices_asof(q, interval_min=fine, max_age_hours=QUOTE_MAX_AGE_H)
            .with_columns(
                mid=pl.when(
                    (pl.col("yes_ask") > pl.col("yes_bid"))
                    & ((pl.col("yes_bid") > 0) | (pl.col("yes_ask") < 1))
                )
                .then((pl.col("yes_bid") + pl.col("yes_ask")) / 2)
                .otherwise(None)
            )
            .select("market_ticker", "_t", pl.col("mid").alias(f"mid_{h}"))
        )
        out = out.join(px, on=["market_ticker", "_t"], how="left")
    base_col = f"mid_{BASELINE_MIN}"
    out = out.drop_nulls(base_col).with_columns(
        gap=pl.col("post") - pl.col(base_col),
        date=pl.col("_t").dt.date(),
        group=pl.col("_kind").str.split(":").list.first(),
    )
    out.write_parquet(cfg.path("results") / "event_study.parquet")
    rng = np.random.default_rng(cfg.seed)
    rows = []
    summary: dict[str, Any] = {"model": model, "window": [str(first), str(last)]}
    for kind in sorted(out["_kind"].unique().to_list()):
        sub = out.filter(pl.col("_kind") == kind)
        days = sub["date"].unique().sort().to_list()
        betas = {}
        for h in HORIZONS_MIN:
            d = sub.drop_nulls(f"mid_{h}")
            if d.height < 30:
                continue
            x = d["dp_model"].to_numpy()
            y = (d[f"mid_{h}"] - d[base_col]).to_numpy()
            beta = float(x @ y / (x @ x))
            day_idx = np.array([days.index(v) for v in d["date"].to_list()])
            draws = []
            for _ in range(cfg.evaluation.bootstrap_reps // 4):
                pick = rng.integers(0, len(days), len(days))
                mask = np.concatenate([np.flatnonzero(day_idx == p) for p in pick])
                if mask.size:
                    draws.append(float(x[mask] @ y[mask] / (x[mask] @ x[mask])))
            lo, hi = np.percentile(draws, [2.5, 97.5]) if draws else (np.nan, np.nan)
            betas[h] = beta
            rows.append(
                {
                    "kind": kind,
                    "horizon_min": h,
                    "beta": beta,
                    "lo": float(lo),
                    "hi": float(hi),
                    "n_bucket_events": d.height,
                    "n_days": len(set(d["date"].to_list())),
                }
            )
        if betas:
            final = betas[max(betas)]
            half = next(
                (h for h in sorted(betas) if h >= 0 and final > 0 and betas[h] >= 0.5 * final), None
            )
            summary[kind] = {
                "n_bucket_events": sub.height,
                "beta_before_availability": betas.get(0),
                "beta_final": final,
                "final_horizon_min": max(betas),
                "half_life_min": half,
                "mean_abs_model_update": fnum(sub["dp_model"].abs().mean()),
            }
    pl.DataFrame(rows).write_csv(cfg.path("tables") / "event_study.csv")
    write_json(cfg, "event_study.json", summary)
    return summary
