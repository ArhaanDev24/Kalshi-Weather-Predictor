"""Polymarket comparison (DECISIONS D-035): nothing here is fitted on Polymarket outcomes.

1. **Snapshots.** For every Polymarket event and each of the paper's five decision times (local
   clock of the city), the latest 1-minute midpoint of every bucket at or before the decision,
   no older than ``backtest.max_quote_age_hours``. Midpoints normalised over the event give
   ``p_mkt``; an event snapshot is usable only if every bucket has a midpoint and their sum is
   within ``polymarket.overround_range``.
2. **Calibration** of ``p_mkt`` against Polymarket's own resolution (all six cities).
3. **Settlement agreement:** how often the NWS climate-report high of the named station falls in
   Polymarket's winning bucket, by settlement era.
4. **Model vs market**, where the paper already has walk-forward forecasts for the same station
   (Miami, Austin, Los Angeles, Denver): event log loss of market, model and the frozen blend, on
   Polymarket and, for the same city-days and decision times, on Kalshi.
5. **Frozen strategy, unchanged** (blend_gbm, frozen blend weights, 3c edge, one contract per
   signal) on Polymarket, buying at midpoint + half-spread, with Polymarket's weather taker fee.
"""

from __future__ import annotations

import datetime as dt
import itertools
import json
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.bootstrap import block_bootstrap, ratio_of_sums
from kwe.backtest.engine import BtParams, run_backtest
from kwe.config import Config
from kwe.eval.encompassing import blend
from kwe.ingest import nws_cli
from kwe.ingest.polymarket import polymarket_dir
from kwe.markets.fees import FeeRule, FeeSchedule
from kwe.models.pmf import Pmf
from kwe.pipeline_analysis import CONFIDENCE_BANDS, frozen_path, wilson

KEYS = ["city", "date", "decision_id"]


def _f(x: Any) -> float:
    return float(x)


def _decision_ts(date: dt.date, tz: str, day_offset: int, at: dt.time) -> dt.datetime:
    from zoneinfo import ZoneInfo

    local = dt.datetime.combine(date + dt.timedelta(days=day_offset), at, ZoneInfo(tz))
    return local.astimezone(dt.UTC)


def build_snapshots(cfg: Config) -> pl.DataFrame:
    """One row per (event, decision time, bucket) with the point-in-time midpoint."""
    d = polymarket_dir(cfg)
    markets = pl.read_parquet(d / "markets.parquet").with_columns(
        # Series key for the fee schedule must not contain the date's dashes.
        event_ticker=pl.concat_str(
            pl.lit("PM"),
            pl.col("city").str.to_uppercase(),
            pl.lit("-"),
            pl.col("date").dt.strftime("%Y%m%d"),
        )
    )
    prices = pl.read_parquet(d / "prices.parquet").sort("ts")
    rows = []
    for ev in markets.select("city", "date").unique().iter_rows(named=True):
        tz = cfg.polymarket.cities[ev["city"]].timezone
        for t in cfg.decision_times:
            rows.append(
                {
                    **ev,
                    "decision_id": t.id,
                    "decision_ts": _decision_ts(ev["date"], tz, t.day_offset, t.time),
                }
            )
    dec = pl.DataFrame(
        rows,
        schema={
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": pl.Datetime("us", "UTC"),
        },
    )
    q = dec.join(markets, on=["city", "date"]).sort("decision_ts")
    q = q.join_asof(
        prices.rename({"ts": "quote_ts"}),
        left_on="decision_ts",
        right_on="quote_ts",
        by="market_ticker",
        strategy="backward",
    )
    max_age = dt.timedelta(hours=cfg.backtest.max_quote_age_hours)
    q = q.with_columns(
        mid=pl.when(
            (pl.col("decision_ts") - pl.col("quote_ts") <= max_age)
            & (pl.col("created_at").is_null() | (pl.col("created_at") <= pl.col("decision_ts")))
        )
        .then(pl.col("mid"))
        .otherwise(None)
    )
    lo, hi = cfg.polymarket.overround_range
    grp = ["event_ticker", "decision_id"]
    q = q.with_columns(
        overround=pl.col("mid").sum().over(grp),
        _k=pl.col("mid").is_not_null().sum().over(grp),
        _n=pl.len().over(grp),
    ).with_columns(
        usable=(pl.col("_k") == pl.col("_n")) & pl.col("overround").is_between(lo, hi),
    )
    q = q.with_columns(
        p_mkt=pl.when(pl.col("usable")).then(pl.col("mid") / pl.col("overround")).otherwise(None),
        y=pl.when(pl.col("result") == "yes")
        .then(1.0)
        .when(pl.col("result") == "no")
        .then(0.0)
        .otherwise(None),
        exhaustive=pl.lit(True),
        n_markets=pl.col("_n").cast(pl.Int32),
    ).drop("_k", "_n")
    return q.sort(["decision_ts", "event_ticker", "market_ticker"])


def add_model(cfg: Config, snaps: pl.DataFrame, pmfs: pl.DataFrame) -> pl.DataFrame:
    """Map the paper's walk-forward GBM forecast (same station) onto Polymarket's buckets."""
    city_map = {k: c.kalshi_city for k, c in cfg.polymarket.cities.items() if c.kalshi_city}
    want = pmfs.filter(
        (pl.col("model_id") == "gbm") & pl.col("city").is_in(list(city_map.values()))
    )
    by_key = {
        (r["city"], r["date"], r["decision_id"]): Pmf(r["pmf_lo"], np.asarray(r["pmf"]))
        for r in want.iter_rows(named=True)
    }
    probs = []
    for r in snaps.select("city", "date", "decision_id", "lower_f", "upper_f").iter_rows():
        k = city_map.get(r[0])
        pmf = by_key.get((k, r[1], r[2])) if k else None
        probs.append(pmf.prob(r[3], r[4]) if pmf is not None else None)
    out = snaps.with_columns(p_gbm=pl.Series(probs, dtype=pl.Float64))
    # Frozen blend weights (fitted on NYC Kalshi validation data), renormalised per snapshot.
    params = json.loads(frozen_path(cfg).read_text())["blend_params"]
    floor = cfg.models.prob_floor
    vals: list[float | None] = []
    for did, pm, pk in out.select("decision_id", "p_gbm", "p_mkt").iter_rows():
        if pm is None or pk is None or did not in params:
            vals.append(None)
        else:
            vals.append(_f(blend(np.array([pm]), np.array([pk]), params[did], floor)[0]))
    out = out.with_columns(p_blend_gbm=pl.Series(vals, dtype=pl.Float64))
    grp = ["event_ticker", "decision_id"]
    return (
        out.with_columns(
            _s=pl.col("p_blend_gbm").sum().over(grp),
            _ok=pl.col("p_blend_gbm").is_not_null().all().over(grp),
        )
        .with_columns(
            p_blend_gbm=pl.when(pl.col("_ok") & (pl.col("_s") > 0))
            .then(pl.col("p_blend_gbm") / pl.col("_s"))
            .otherwise(None)
        )
        .drop("_s", "_ok")
    )


def event_logloss(df: pl.DataFrame, cols: list[str], floor: float) -> pl.DataFrame:
    """Per event snapshot: -log P(winning bucket) for each probability column."""
    win = df.filter(pl.col("y") == 1.0)
    return win.select(
        *KEYS,
        *[(-pl.col(c).clip(floor, 1.0).log()).alias(c) for c in cols],
    )


def calibration(df: pl.DataFrame, col: str) -> list[dict[str, Any]]:
    out = []
    edges = CONFIDENCE_BANDS
    for a, b in itertools.pairwise(edges):
        g = df.filter(pl.col(col).is_not_null() & pl.col("y").is_not_null())
        g = g.filter((pl.col(col) >= a) & ((pl.col(col) < b) if b < 1 else (pl.col(col) <= b)))
        n = g.height
        k = int(g["y"].sum()) if n else 0
        lo, hi = wilson(k, n)
        out.append(
            {
                "band": [a, b],
                "n": n,
                "stated": g[col].mean() if n else None,
                "won": k / n if n else None,
                "won_lo": lo,
                "won_hi": hi,
            }
        )
    return out


def settlement_agreement(cfg: Config, markets: pl.DataFrame) -> dict[str, Any]:
    """Share of resolved events whose station's NWS climate-report high is in the winning bucket."""
    out: dict[str, Any] = {}
    win = markets.filter(pl.col("result") == "yes")
    for cid, c in cfg.polymarket.cities.items():
        w = win.filter(pl.col("city") == cid)
        if w.is_empty():
            continue
        city = c.as_city()
        cli = nws_cli.fetch_cli(cfg, city, w["date"].min(), w["date"].max())  # type: ignore[arg-type]
        j = w.join(cli.select("date", "tmax_f_cli"), on="date", how="inner")
        inside = (pl.col("lower_f").is_null() | (pl.col("tmax_f_cli") >= pl.col("lower_f"))) & (
            pl.col("upper_f").is_null() | (pl.col("tmax_f_cli") <= pl.col("upper_f"))
        )
        above = pl.col("upper_f").is_not_null() & (pl.col("tmax_f_cli") > pl.col("upper_f"))
        j = j.with_columns(inside=inside, above=above)
        out[cid] = {
            "station": c.station_icao,
            "events": j.height,
            "agree": _f(j["inside"].mean()) if j.height else None,
            "cli_above_winner": _f(j["above"].mean()) if j.height else None,
            "by_era": {
                era: {
                    "events": g.height,
                    "agree": _f(g["inside"].mean()),
                    "cli_above_winner": _f(g["above"].mean()),
                }
                for (era,), g in j.group_by(["settlement_source"])
            },
        }
    return out


def fee_schedule(cfg: Config, series: list[str]) -> FeeSchedule:
    pm = cfg.polymarket
    start = FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 0.0)
    on = FeeRule(pm.fees_from, "quadratic", 1.0)
    return FeeSchedule(
        start,
        {s: [on] for s in series},
        coefficient=pm.fee_rate,
        balance_precision=pm.fee_precision,
    )


def per_contract(cfg: Config, t: pl.DataFrame) -> dict[str, Any]:
    if t.is_empty():
        return {"n_trades": 0}
    d = (
        t.group_by("date")
        .agg(pnl=pl.col("pnl").sum(), n=pl.len(), wins=(pl.col("pnl") > 0).sum())
        .sort("date")
    )
    e = cfg.evaluation
    kw = {"reps": e.bootstrap_reps, "block": e.block_days, "seed": cfg.seed}
    n = d["n"].to_numpy().astype(np.float64)
    ci = block_bootstrap((d["pnl"].to_numpy().astype(np.float64), n), ratio_of_sums, **kw)
    return {
        "n_trades": t.height,
        "n_days": d.height,
        "pnl_per_contract": ci["estimate"],
        "pnl_per_contract_lo": ci["lo"],
        "pnl_per_contract_hi": ci["hi"],
        "hit_rate": _f(d["wins"].sum()) / _f(n.sum()),
        "mean_price": _f(t["price"].mean()),
        "fee_per_contract": _f(t["fee"].mean()),
        "first_date": str(t["date"].min()),
        "last_date": str(t["date"].max()),
    }


def kalshi_matched(cfg: Config, keys: pl.DataFrame) -> pl.DataFrame:
    """Kalshi panel rows (same station) for the same city-days and decision times."""
    from kwe.config import ROOT

    frames = []
    for seg in ("validation", "holdout"):
        p = ROOT / "data" / "cities" / "results" / f"panel_{seg}.parquet"
        if p.exists():
            frames.append(pl.read_parquet(p))
    if not frames:
        return pl.DataFrame()
    k = pl.concat(frames, how="diagonal_relaxed")
    rev = {c.kalshi_city: pid for pid, c in cfg.polymarket.cities.items() if c.kalshi_city}
    k = k.filter(pl.col("city").is_in(list(rev))).with_columns(
        city=pl.col("city").replace_strict(rev, default=None)
    )
    return k.join(keys, on=KEYS, how="inner")


def run(cfg: Config) -> dict[str, Any]:
    from kwe.config import ROOT

    floor = cfg.models.prob_floor
    pm = cfg.polymarket
    d = polymarket_dir(cfg)
    markets = pl.read_parquet(d / "markets.parquet")
    snaps = build_snapshots(cfg)
    pmf_frames = [
        pl.read_parquet(p) for p in (ROOT / "data" / "cities" / "results").glob("pmfs_*.parquet")
    ]
    pmfs = pl.concat(pmf_frames) if pmf_frames else pl.DataFrame()
    panel = add_model(cfg, snaps, pmfs) if pmf_frames else snaps
    panel.write_parquet(d / "panel.parquet")

    resolved = panel.filter(pl.col("y").is_not_null())
    snap_events = resolved.select("event_ticker", "decision_id", "usable").unique()
    out: dict[str, Any] = {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "data": {
            cid: {
                "events": markets.filter(pl.col("city") == cid)["event_ticker"].n_unique(),
                "resolved_events": markets.filter(
                    (pl.col("city") == cid) & (pl.col("result") == "yes")
                ).height,
                "first_date": str(markets.filter(pl.col("city") == cid)["date"].min()),
                "last_date": str(markets.filter(pl.col("city") == cid)["date"].max()),
                "station": c.station_icao,
                "same_station_as_kalshi": c.kalshi_city is not None,
            }
            for cid, c in pm.cities.items()
        },
        "usable_snapshot_share": _f(snap_events["usable"].mean()),
    }

    # 2. Calibration of Polymarket prices.
    use = resolved.filter(pl.col("p_mkt").is_not_null())
    out["calibration_all"] = calibration(use, "p_mkt")
    out["logloss_market_by_city"] = {
        cid: _f(event_logloss(g, ["p_mkt"], floor)["p_mkt"].mean())
        for (cid,), g in use.group_by(["city"])
    }

    # 3. Settlement agreement with the NWS climate report.
    out["settlement_agreement"] = settlement_agreement(cfg, markets)

    # 4. Model vs market on both venues, same city-days and decision times.
    if "p_gbm" in panel.columns:
        pmv = resolved.filter(
            pl.col("p_mkt").is_not_null()
            & pl.col("p_gbm").is_not_null()
            & pl.col("p_blend_gbm").is_not_null()
        )
        pm_ll = event_logloss(pmv, ["p_mkt", "p_gbm", "p_blend_gbm"], floor)
        ks = kalshi_matched(cfg, pm_ll.select(KEYS)).filter(
            pl.col("p_mkt").is_not_null()
            & pl.col("p_gbm").is_not_null()
            & pl.col("y").is_not_null()
        )
        k_ll = event_logloss(ks, ["p_mkt", "p_gbm"], floor)
        both = pm_ll.join(k_ll, on=KEYS, suffix="_kalshi")
        e = cfg.evaluation

        def diff_ci(a: str, b: str, df: pl.DataFrame) -> dict[str, float]:
            daily = (
                df.group_by("date").agg(s=(pl.col(a) - pl.col(b)).sum(), n=pl.len()).sort("date")
            )
            ci = block_bootstrap(
                (
                    daily["s"].to_numpy().astype(np.float64),
                    daily["n"].to_numpy().astype(np.float64),
                ),
                ratio_of_sums,
                reps=e.bootstrap_reps,
                block=e.block_days,
                seed=cfg.seed,
            )
            return {"mean": ci["estimate"], "lo": ci["lo"], "hi": ci["hi"]}

        out["model_vs_market"] = {
            "snapshots": both.height,
            "days": both["date"].n_unique(),
            "polymarket": {
                "market": _f(both["p_mkt"].mean()),
                "model": _f(both["p_gbm"].mean()),
                "blend": _f(both["p_blend_gbm"].mean()),
                "model_minus_market": diff_ci("p_gbm", "p_mkt", both),
            },
            "kalshi": {
                "market": _f(both["p_mkt_kalshi"].mean()),
                "model": _f(both["p_gbm_kalshi"].mean()),
                "model_minus_market": diff_ci("p_gbm_kalshi", "p_mkt_kalshi", both),
            },
            "by_city": {
                cid: {
                    "snapshots": g.height,
                    "pm_model_minus_market": _f((g["p_gbm"] - g["p_mkt"]).mean()),
                    "kalshi_model_minus_market": _f((g["p_gbm_kalshi"] - g["p_mkt_kalshi"]).mean()),
                }
                for (cid,), g in both.group_by(["city"])
            },
        }

        # 5. Frozen strategy, unchanged, one contract per signal.
        frozen = json.loads(frozen_path(cfg).read_text())
        series = sorted({t.rsplit("-", 1)[0] for t in pmv["event_ticker"].unique().to_list()})
        fees = fee_schedule(cfg, series)
        strat: dict[str, Any] = {
            "signal": frozen["signal"],
            "edge_threshold": frozen["edge_threshold"],
        }
        base = pmv.with_columns(_unlimited=pl.lit(1e12))
        for h in pm.half_spread_grid:
            pnl = base.with_columns(
                yes_bid=(pl.col("mid") - h).clip(0.0, 1.0),
                yes_ask=(pl.col("mid") + h).clip(0.0, 1.0),
            )
            res = {}
            for sig in ("blend_gbm", "gbm"):
                t = run_backtest(
                    pnl,
                    fees,
                    BtParams.from_config(
                        cfg,
                        f"pm|{sig}|h{h}",
                        edge_threshold=frozen["edge_threshold"],
                        max_contracts=1.0,
                        liquidity_col="_unlimited",
                    ),
                    prob_col=f"p_{sig}",
                )
                res[sig] = per_contract(cfg, t)
                if sig == "blend_gbm":
                    res[sig]["by_city"] = {
                        cid: per_contract(cfg, g) for (cid,), g in t.group_by(["city"])
                    }
                    if h == pm.half_spread:
                        t.write_parquet(d / "trades_frozen.parquet")
            strat[f"half_spread_{h:.2f}"] = res
        out["frozen_strategy"] = strat

        # Kalshi, same strategy (replication, one contract per signal), same four stations and
        # the same (city, date) pairs that the Polymarket test could trade.
        rev = {c.kalshi_city: pid for pid, c in pm.cities.items() if c.kalshi_city}
        kt = [
            pl.read_parquet(f)
            for f in (ROOT / "data" / "cities" / "results").glob("trades_unit_*.parquet")
        ]
        if kt:
            days = pmv.select("city", "date").unique()
            k = (
                pl.concat(kt)
                .filter(pl.col("city").is_in(list(rev)))
                .with_columns(city=pl.col("city").replace_strict(rev, default=None))
                .join(days, on=["city", "date"], how="inner")
            )
            out["kalshi_same_days"] = per_contract(cfg, k) | {
                "by_city": {cid: per_contract(cfg, g) for (cid,), g in k.group_by(["city"])}
            }

        # Exploratory placebo (not in the D-035 plan): the same strategy with each day's model
        # forecast replaced by another day's (dates permuted within city), at the primary
        # half-spread. A real model edge should vanish; a pure market effect would not.
        rng = np.random.default_rng(cfg.seed)
        perm = []
        for (_cty,), g in (
            pmfs.filter(pl.col("model_id") == "gbm")
            .sort("city", "date", "decision_id")
            .group_by(["city"], maintain_order=True)
        ):
            dates = g["date"].unique().sort()
            shuffled = pl.Series(rng.permutation(dates.to_numpy()))
            mapping = dict(zip(dates.to_list(), shuffled.to_list(), strict=True))
            perm.append(g.with_columns(pl.col("date").replace_strict(mapping)))
        placebo = add_model(cfg, snaps, pl.concat(perm)).filter(
            pl.col("y").is_not_null() & pl.col("p_blend_gbm").is_not_null()
        )
        h = pm.half_spread
        t = run_backtest(
            placebo.with_columns(
                yes_bid=(pl.col("mid") - h).clip(0.0, 1.0),
                yes_ask=(pl.col("mid") + h).clip(0.0, 1.0),
                _unlimited=pl.lit(1e12),
            ),
            fees,
            BtParams.from_config(
                cfg,
                "pm|placebo",
                edge_threshold=frozen["edge_threshold"],
                max_contracts=1.0,
                liquidity_col="_unlimited",
            ),
            prob_col="p_blend_gbm",
        )
        out["placebo_shuffled_model"] = per_contract(cfg, t)

    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    (tables / "polymarket.json").write_text(json.dumps(out, indent=2, default=str))
    return out
