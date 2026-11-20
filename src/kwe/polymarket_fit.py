"""Fit the model-market blend and the edge thresholds on Polymarket history (DECISIONS D-042).

Training: resolved daily highest/lowest temperature events with a METAR station, 25 February to
22 October 2026 (all settlement eras), five decision times, the D-039 station model. Test: the
D-036 window (23 October to 19 November), using the panel ``kwe polymarket-check`` built.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import polars as pl

from kwe import station_v2 as v2
from kwe.backtest.engine import BtParams, run_backtest
from kwe.config import ROOT, Config
from kwe.eval.encompassing import blend, encompassing_regression
from kwe.live.polymarket_global import (
    StationDirectory,
    WeatherEvent,
    classify,
    list_open_weather_events,
)
from kwe.log import get_logger
from kwe.markets.fees import FeeRule, FeeSchedule
from kwe.polymarket_check import price_snapshots
from kwe.polymarket_study import per_contract

log = get_logger(__name__)
TRAIN_FIRST = dt.date(2026, 2, 25)
TRAIN_LAST = dt.date(2026, 10, 22)
HIST_START = dt.date(2025, 12, 26)  # the D-039 development download (cached)
THRESHOLDS = (0.03, 0.05, 0.08, 0.12)
MIN_TRADES = 100
OUT = "polymarket_blend.json"


def _f(x: Any) -> float:
    return float(x)


def training_events(cfg: Config, client: httpx.Client) -> list[WeatherEvent]:
    raw = list_open_weather_events(
        cfg, client, closed="true", end_min=(TRAIN_FIRST - dt.timedelta(days=1)).isoformat()
    )
    out: dict[str, WeatherEvent] = {}
    for ev in raw:
        we, _ = classify(ev, resolved=True)
        if we is not None and we.winner is not None and TRAIN_FIRST <= we.date <= TRAIN_LAST:
            out.setdefault(we.event_ticker, we)
    return sorted(out.values(), key=lambda e: (e.date, e.station, e.kind))


def fees(cfg: Config) -> FeeSchedule:
    """Polymarket weather fee by date (zero before ``fees_from``); one series key per event."""
    pm = cfg.polymarket

    class _Sched(FeeSchedule):
        def rule(self, series: str, at: dt.datetime) -> FeeRule:
            on = at >= pm.fees_from
            return FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 1.0 if on else 0.0)

    return _Sched(
        FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 1.0),
        coefficient=pm.fee_rate,
        balance_precision=pm.fee_precision,
    )


def build_panel(cfg: Config, *, prices_only: bool = False) -> pl.DataFrame | None:
    out_dir = cfg.path("raw").parent / "polymarket_fit"
    out_dir.mkdir(parents=True, exist_ok=True)
    client = httpx.Client(
        timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
    )
    events = training_events(cfg, client)
    log.info("polymarket_fit.events", events=len(events))
    stations = StationDirectory(cfg, ROOT / "data" / "live" / "stations.json")
    decisions: dict[str, list[tuple[str, dt.datetime]]] = {}
    for e in events:
        meta = stations.get(e.station, client)
        if meta is not None:
            decisions[e.event_ticker] = [
                (d.id, d.timestamp(e.date, ZoneInfo(meta["tz"]))) for d in cfg.decision_times
            ]
    snap = out_dir / "price_snapshots.parquet"
    if snap.exists():
        prices = pl.read_parquet(snap)
    else:
        prices = price_snapshots(cfg, events, decisions)
        prices.write_parquet(snap)
    if prices_only:
        return None
    rows: list[dict[str, Any]] = []
    by_station: dict[str, list[WeatherEvent]] = {}
    for e in events:
        by_station.setdefault(e.station, []).append(e)
    for icao, evs in sorted(by_station.items()):
        meta = stations.get(icao, client)
        if meta is None:
            continue
        try:
            sd = v2.load_station(cfg, icao, meta, HIST_START, TRAIN_LAST)
        except Exception as exc:
            log.info("polymarket_fit.skip", station=icao, error=str(exc)[:120])
            continue
        pred = v2.Predictor(sd, v2.CHOSEN)
        tz = ZoneInfo(meta["tz"])
        for e in evs:
            for d in cfg.decision_times:
                ts = d.timestamp(e.date, tz)
                slot_times = {
                    e.date - dt.timedelta(days=i): d.timestamp(e.date - dt.timedelta(days=i), tz)
                    for i in range(70)
                }
                pr = pred.predict(e.kind, e.unit, e.date, ts, d.id, slot_times)
                if pr is None:
                    continue
                for b in e.buckets:
                    rows.append(
                        {
                            "city": icao,
                            "kind": e.kind,
                            "date": e.date,
                            "decision_id": d.id,
                            "decision_ts": ts,
                            "event_ticker": e.event_ticker,
                            "market_ticker": b.ticker,
                            "lower_f": b.lower,
                            "upper_f": b.upper,
                            "p_model": pr.pmf.prob(b.lower, b.upper),
                            "y": 1.0 if b.ticker == e.winner else 0.0,
                            "result": "yes" if b.ticker == e.winner else "no",
                        }
                    )
        log.info("polymarket_fit.station", station=icao, rows=len(rows))
    client.close()
    panel = add_market(cfg, pl.DataFrame(rows).sort("decision_ts"), prices)
    panel.write_parquet(out_dir / "panel.parquet")
    return panel


def add_market(cfg: Config, panel: pl.DataFrame, prices: pl.DataFrame) -> pl.DataFrame:
    lo_ok, hi_ok = cfg.polymarket.overround_range
    max_age = dt.timedelta(hours=cfg.backtest.max_quote_age_hours)
    grp = ["event_ticker", "decision_id"]
    return (
        panel.join(prices, on=["market_ticker", "decision_id"], how="left")
        .with_columns(
            mid=pl.when(pl.col("decision_ts") - pl.col("quote_ts") <= max_age).then(pl.col("mid"))
        )
        .with_columns(
            overround=pl.col("mid").sum().over(grp),
            _k=pl.col("mid").is_not_null().sum().over(grp),
            _n=pl.len().over(grp),
        )
        .with_columns(
            p_mkt=pl.when(
                (pl.col("_k") == pl.col("_n")) & pl.col("overround").is_between(lo_ok, hi_ok)
            ).then(pl.col("mid") / pl.col("overround")),
            exhaustive=pl.lit(True),
            n_markets=pl.col("_n").cast(pl.Int32),
        )
        .drop("_k", "_n")
    )


def apply_blend(panel: pl.DataFrame, params: dict[str, list[float]], floor: float) -> pl.DataFrame:
    """p_blend from per (kind|decision) coefficients, renormalised within each snapshot."""
    vals = []
    for kind, did, pm_, pk in panel.select("kind", "decision_id", "p_model", "p_mkt").iter_rows():
        prm = params.get(f"{kind}|{did}")
        vals.append(
            None
            if pk is None or pm_ is None or prm is None
            else float(blend(np.array([pm_]), np.array([pk]), prm, floor)[0])
        )
    grp = ["event_ticker", "decision_id"]
    return (
        panel.with_columns(p_blend=pl.Series(vals, dtype=pl.Float64))
        .with_columns(
            _s=pl.col("p_blend").sum().over(grp),
            _ok=pl.col("p_blend").is_not_null().all().over(grp),
        )
        .with_columns(
            p_blend=pl.when(pl.col("_ok") & (pl.col("_s") > 0)).then(
                pl.col("p_blend") / pl.col("_s")
            )
        )
        .drop("_s", "_ok")
    )


def trade(cfg: Config, panel: pl.DataFrame, threshold: float) -> pl.DataFrame:
    h = cfg.polymarket.half_spread
    usable = panel.filter(pl.col("p_mkt").is_not_null() & pl.col("p_blend").is_not_null())
    return run_backtest(
        usable.with_columns(
            yes_bid=(pl.col("mid") - h).clip(0.0, 1.0),
            yes_ask=(pl.col("mid") + h).clip(0.0, 1.0),
            _unlimited=pl.lit(1e12),
        ),
        fees(cfg),
        BtParams.from_config(
            cfg,
            f"pm-fit|{threshold}",
            edge_threshold=threshold,
            max_contracts=1.0,
            liquidity_col="_unlimited",
        ),
        prob_col="p_blend",
    )


def fit(cfg: Config) -> dict[str, Any]:
    floor = cfg.models.prob_floor
    train = pl.read_parquet(cfg.path("raw").parent / "polymarket_fit" / "panel.parquet")
    usable = train.filter(pl.col("p_mkt").is_not_null() & pl.col("p_model").is_not_null())
    params: dict[str, list[float]] = {}
    coef: dict[str, Any] = {}
    for (kind, did), g in usable.group_by(["kind", "decision_id"]):
        if g["event_ticker"].n_unique() < 50:
            continue
        r = encompassing_regression(
            g,
            model_col="p_model",
            market_col="p_mkt",
            y_col="y",
            cluster_col="event_ticker",
            floor=floor,
        )
        params[f"{kind}|{did}"] = [float(x) for x in r["params"]]
        coef[f"{kind}|{did}"] = {
            "params": params[f"{kind}|{did}"],
            "events": g["event_ticker"].n_unique(),
        }
    tr = apply_blend(train, params, floor)
    choice: dict[str, Any] = {}
    grid: dict[str, Any] = {}
    for kind in ("high", "low"):
        sub = tr.filter(pl.col("kind") == kind)
        best = None
        grid[kind] = {}
        for thr in THRESHOLDS:
            t = trade(cfg, sub, thr)
            pc = per_contract(cfg, t)
            grid[kind][str(thr)] = {
                k: pc.get(k)
                for k in (
                    "n_trades",
                    "pnl_per_contract",
                    "pnl_per_contract_lo",
                    "pnl_per_contract_hi",
                )
            }
            if (
                pc["n_trades"] >= MIN_TRADES
                and pc["pnl_per_contract"] > 0
                and (best is None or pc["pnl_per_contract"] > best[1])
            ):
                best = (thr, pc["pnl_per_contract"])
        choice[kind] = best[0] if best else None

    # Test on the D-036 window with the D-039 panel (model v2), once.
    test = pl.read_parquet(cfg.path("raw").parent / "polymarket_check" / "panel.parquet")
    test = test.with_columns(
        kind=pl.when(pl.col("event_ticker").str.starts_with("PMH"))
        .then(pl.lit("high"))
        .otherwise(pl.lit("low"))
    )
    te = apply_blend(test, params, floor)
    win = te.filter(
        (pl.col("y") == 1.0) & pl.col("p_mkt").is_not_null() & pl.col("p_blend").is_not_null()
    )
    result: dict[str, Any] = {}
    for kind in ("high", "low"):
        w = win.filter(pl.col("kind") == kind)
        ll = {
            "ll_market": round(_f((-w["p_mkt"].clip(floor, 1).log()).mean()), 4),
            "ll_blend": round(_f((-w["p_blend"].clip(floor, 1).log()).mean()), 4),
            "snapshots": w.height,
        }
        thr = choice[kind]
        if thr is None:
            result[kind] = ll | {"threshold": None, "note": "no positive threshold in training"}
            continue
        t = trade(cfg, te.filter(pl.col("kind") == kind), thr)
        result[kind] = ll | {"threshold": thr} | per_contract(cfg, t)
    out = {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "train": [str(TRAIN_FIRST), str(TRAIN_LAST)],
        "train_events": train["event_ticker"].n_unique(),
        "train_usable_snapshots": usable.select("event_ticker", "decision_id").n_unique(),
        "blend_params": params,
        "coefficients": coef,
        "threshold_grid": grid,
        "thresholds": choice,
        "test_window": ["2026-10-23", "2026-11-19"],
        "test": result,
    }
    (cfg.path("tables") / OUT).write_text(json.dumps(out, indent=2, default=str))
    return out


def load_blend() -> dict[str, Any] | None:
    p = ROOT / "reports" / "tables" / OUT
    return json.loads(p.read_text()) if p.exists() else None
