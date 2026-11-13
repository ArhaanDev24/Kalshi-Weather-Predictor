"""Decision-level feature table, built exclusively through the point-in-time layer."""

from __future__ import annotations

import datetime as dt
import math

import polars as pl

from kwe.config import City, Config
from kwe.data.point_in_time import DECISION_KEYS, PointInTime

BIAS_WINDOW = 30
MIN_MEMBERS = 2
MIN_ENS_VAR = 0.25
MOS_MODELS = ["mos_gfs", "mos_nam", "mos_nbs"]


NOWCAST_COLS = ["obs_now", "now_err", "start_gap"]


def member_columns(cfg: Config) -> list[str]:
    return [f"f_{m}" for m in MOS_MODELS] + [f"f_om_{m}" for m in cfg.openmeteo.models]


def decision_grid(cfg: Config, city_id: str, city: City, events: pl.DataFrame) -> pl.DataFrame:
    """One row per (event, configured decision time) at which the event's markets were open."""
    rows = []
    for ev in events.filter(pl.col("city") == city_id).iter_rows(named=True):
        for d in cfg.decision_times:
            ts = d.timestamp(ev["date"], city.tz)
            if ev["open_time"] <= ts < ev["close_time"]:
                rows.append(
                    {
                        "city": city_id,
                        "date": ev["date"],
                        "decision_id": d.id,
                        "decision_ts": ts,
                        "event_ticker": ev["event_ticker"],
                    }
                )
    return pl.DataFrame(
        rows,
        schema={
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": pl.Datetime("us", "UTC"),
            "event_ticker": pl.String,
        },
    )


def build_features(
    cfg: Config, pit: PointInTime, city_id: str, city: City, decisions: pl.DataFrame
) -> pl.DataFrame:
    """Join every point-in-time input onto the decision rows."""
    out = decisions
    fc = pit.forecasts_asof(decisions)
    if fc.height:
        wide = fc.pivot("model", index=DECISION_KEYS, values="tmax_f").rename(
            {m: f"f_{m}" for m in fc["model"].unique().to_list()}
        )
        out = out.join(wide, on=DECISION_KEYS, how="left")
        spread = fc.filter(pl.col("model") == "mos_nbs").select(
            [*DECISION_KEYS, pl.col("spread_f").alias("nbs_spread")]
        )
        out = out.join(spread, on=DECISION_KEYS, how="left")
        age = fc.filter(pl.col("model") == "mos_gfs").select(
            [
                *DECISION_KEYS,
                ((pl.col("decision_ts") - pl.col("cycle_time")).dt.total_minutes() / 60).alias(
                    "gfs_age_h"
                ),
            ]
        )
        out = out.join(age, on=DECISION_KEYS, how="left")
    hr = pit.hourly_asof(decisions, city)
    if hr.height:
        wide_h = hr.pivot("model", index=DECISION_KEYS, values="tmax_f").rename(
            {m: f"f_om_{m}" for m in hr["model"].unique().to_list()}
        )
        out = out.join(wide_h, on=DECISION_KEYS, how="left")
    ob = pit.obs_asof(decisions, city)
    out = out.join(ob.drop("obs_last_ts"), on=DECISION_KEYS, how="left")
    out = out.join(pit.nowcast_asof(decisions, city), on=DECISION_KEYS, how="left")
    for c in [
        *member_columns(cfg),
        "nbs_spread",
        "gfs_age_h",
        "obs_max",
        "obs_last",
        "obs_n",
        *NOWCAST_COLS,
    ]:
        if c not in out.columns:
            out = out.with_columns(pl.lit(None, pl.Float64).alias(c))
    # "Same day" means the climate day has begun. At the configured decision times this is
    # the same as "a D decision"; between them (live watch page) it is the correct test for
    # whether observations of the event's day exist (DECISIONS D-031).
    day_start = pl.col("date").cast(pl.Datetime("us")).dt.replace_time_zone("UTC") - pl.duration(
        hours=city.lst_utc_offset_hours
    )
    out = out.with_columns(
        same_day=pl.col("decision_ts") >= day_start,
        doy_sin=(pl.col("date").dt.ordinal_day() * (2 * math.pi / 365.25)).sin(),
        doy_cos=(pl.col("date").dt.ordinal_day() * (2 * math.pi / 365.25)).cos(),
        lead_h=(
            (
                pl.col("date").cast(pl.Datetime("us")).dt.replace_time_zone("UTC")
                - pl.duration(hours=city.lst_utc_offset_hours)
                + pl.duration(days=1)
                - pl.col("decision_ts")
            ).dt.total_minutes()
            / 60
        ),
    )
    # Observations are only a model input on the event day itself.
    out = out.with_columns(
        [
            pl.when(pl.col("same_day")).then(pl.col(c)).otherwise(None).alias(c)
            for c in ("obs_max", "obs_last", "obs_n")
        ]
    )
    labels = pit.labels.select(
        "city",
        "date",
        "tmax_f",
        "known_at",
        "kalshi_lower_f",
        "kalshi_upper_f",
        "settlement_source",
    )
    out = out.join(labels, on=["city", "date"], how="left")
    return add_ensemble_stats(cfg, add_recent_bias(cfg, out)).sort(["date", "decision_ts"])


def add_ensemble_stats(cfg: Config, df: pl.DataFrame) -> pl.DataFrame:
    """Mean / variance / count of the bias-corrected members available at each decision.

    Each member is corrected with its trailing mean error (``bias_*``, labels known as-of);
    members without an established bias are used uncorrected.
    """
    cols = member_columns(cfg)
    adj = [
        (pl.col(c) - pl.col(c.replace("f_", "bias_", 1)).fill_null(0.0)).alias(f"_adj_{c}")
        for c in cols
    ]
    out = df.with_columns(adj)
    names = [f"_adj_{c}" for c in cols]
    n = pl.sum_horizontal([pl.col(c).is_not_null().cast(pl.Int32) for c in names])
    mean = pl.mean_horizontal(names)
    out = out.with_columns(ens_n=n, ens_mean=mean)
    sq = pl.sum_horizontal([((pl.col(c) - pl.col("ens_mean")) ** 2).fill_null(0.0) for c in names])
    out = out.with_columns(
        ens_var=pl.when(pl.col("ens_n") >= MIN_MEMBERS)
        .then(pl.max_horizontal(sq / (pl.col("ens_n") - 1), pl.lit(MIN_ENS_VAR)))
        .otherwise(None),
        ens_mean=pl.when(pl.col("ens_n") >= MIN_MEMBERS).then(pl.col("ens_mean")).otherwise(None),
    )
    return out.drop(names)


def add_recent_bias(cfg: Config, df: pl.DataFrame) -> pl.DataFrame:
    """Trailing mean error of each member, using only labels known before each decision."""
    out = df
    for col in member_columns(cfg):
        name = col.replace("f_", "bias_", 1)
        hist = (
            df.filter(
                pl.col(col).is_not_null()
                & pl.col("tmax_f").is_not_null()
                & pl.col("known_at").is_not_null()
            )
            .select("decision_id", "known_at", (pl.col(col) - pl.col("tmax_f")).alias("_err"))
            .sort("known_at")
            .with_columns(
                pl.col("_err")
                .rolling_mean(BIAS_WINDOW, min_samples=10)
                .over("decision_id")
                .alias(name)
            )
            .select("decision_id", "known_at", name)
            .drop_nulls(name)
        )
        if hist.is_empty():
            out = out.with_columns(pl.lit(None, pl.Float64).alias(name))
            continue
        out = (
            out.sort("decision_ts")
            .join_asof(
                hist.sort("known_at"),
                left_on="decision_ts",
                right_on="known_at",
                by="decision_id",
                strategy="backward",
                suffix="_h",
                tolerance=dt.timedelta(days=90),
            )
            .drop("known_at_h")
        )
    return out
