"""Check the station model against Polymarket's own history (DECISIONS D-036).

Every resolved daily highest/lowest temperature event that settled on the routine-METAR rule
(from 23 October 2026), all cities. For each event and each of the paper's five decision times
(station local clock):

* the market: the latest one-minute midpoint of every bucket at or before the decision, no
  older than ``backtest.max_quote_age_hours``, normalised (usable if they sum to 0.90-1.15);
* the station model, point in time: calibration on the 60 resolved days before the decision
  date, the forecast issued two days earlier for decisions on the day before and one day
  earlier on the day itself, and the reports public by the decision (10-minute latency);
* the frozen blend of the two, with the frozen NYC weights.

Reported per station and kind and pooled: event log loss of market, model and blend, and the
frozen strategy (3-cent edge after fees, one contract per signal) buying at the midpoint plus
a 2-cent half-spread, with a block-bootstrap interval. Nothing is fitted on prices or on the
period checked.
"""

from __future__ import annotations

import bisect
import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import polars as pl

from kwe.backtest.engine import BtParams, run_backtest
from kwe.config import ROOT, Config
from kwe.eval.encompassing import blend
from kwe.ingest.polymarket import PolymarketClient
from kwe.live import station_model as sm
from kwe.live.polymarket_global import (
    StationDirectory,
    WeatherEvent,
    classify,
    list_open_weather_events,
)
from kwe.log import get_logger
from kwe.markets.fees import DatedFees
from kwe.pipeline_analysis import frozen_path
from kwe.polymarket_study import per_contract

log = get_logger(__name__)
METAR_RULE_FROM = dt.date(2026, 10, 23)


def _f(x: Any) -> float:
    return float(x)


def resolved_events(cfg: Config, client: httpx.Client, until: dt.date) -> list[WeatherEvent]:
    raw = list_open_weather_events(
        cfg, client, closed="true", end_min=(METAR_RULE_FROM - dt.timedelta(days=1)).isoformat()
    )
    out: dict[str, WeatherEvent] = {}
    for ev in raw:
        we, _ = classify(ev, resolved=True)
        if (
            we is not None
            and we.metar_rule
            and we.winner is not None
            and METAR_RULE_FROM <= we.date <= until
        ):
            out.setdefault(we.event_ticker, we)
    return sorted(out.values(), key=lambda e: (e.date, e.station, e.kind))


def price_snapshots(
    cfg: Config,
    events: list[WeatherEvent],
    decisions: dict[str, list[tuple[str, dt.datetime]]],
) -> pl.DataFrame:
    """Latest one-minute midpoint at or before each decision time, per bucket.

    Each history (about 7,000 points) is reduced to one row per decision time as it is read,
    so memory stays small; the raw responses stay cached on disk.
    """
    pmc = PolymarketClient(cfg)
    jobs = [(e, b) for e in events if e.event_ticker in decisions for b in e.buckets]

    def one(job: tuple[WeatherEvent, Any]) -> list[tuple[str, str, dt.datetime, float]]:
        e, b = job
        start = dt.datetime.combine(e.date - dt.timedelta(days=3), dt.time(), dt.UTC)
        end = dt.datetime.combine(e.date + dt.timedelta(days=2), dt.time(), dt.UTC)
        try:
            h = pmc.price_history(b.yes_token, start, end)
        except Exception as exc:
            failed.append(repr(exc)[:200])
            return []
        pts = sorted((int(x["t"]), float(x["p"])) for x in h)
        times = [t for t, _ in pts]
        out = []
        for did, ts in decisions[e.event_ticker]:
            i = bisect.bisect_right(times, int(ts.timestamp())) - 1
            if i >= 0:
                out.append((b.ticker, did, dt.datetime.fromtimestamp(times[i], dt.UTC), pts[i][1]))
        return out

    failed: list[str] = []
    rows: list[tuple[str, str, dt.datetime, float]] = []
    with ThreadPoolExecutor(cfg.polymarket.workers) as pool:
        for i, r in enumerate(pool.map(one, jobs)):
            rows += r
            if i % 2000 == 0:
                log.info("polymarket_check.prices", done=i, total=len(jobs))
    pmc.close()
    if len(failed) > 0.02 * len(jobs):  # never turn a broken endpoint into "no quotes"
        raise RuntimeError(f"{len(failed)} of {len(jobs)} price histories failed: {failed[0]}")
    return pl.DataFrame(
        rows,
        schema={
            "market_ticker": pl.String,
            "decision_id": pl.String,
            "quote_ts": pl.Datetime("us", "UTC"),
            "mid": pl.Float64,
        },
        orient="row",
    )


def run(
    cfg: Config,
    *,
    prices_only: bool = False,
    since: dt.date | None = None,
    kind: str | None = None,
    model: str = "v1",
    reuse_prices: bool = False,
    until: dt.date | None = None,
    tag: str = "",
) -> dict[str, Any]:
    """``since``/``kind`` restrict the events (D-037 forward test: kind='low', since=2026-11-21);
    restricted runs write ``polymarket_check_<kind>_<since>.json`` and leave the D-036 table.
    ``until`` fixes the last event date (default: yesterday); ``tag`` is added to the name."""
    out_dir = cfg.path("raw").parent / "polymarket_check"
    out_dir.mkdir(parents=True, exist_ok=True)
    client = httpx.Client(
        timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
    )
    until = until or dt.datetime.now(dt.UTC).date() - dt.timedelta(days=1)
    events = [
        e
        for e in resolved_events(cfg, client, until)
        if (since is None or e.date >= since) and (kind is None or e.kind == kind)
    ]
    log.info("polymarket_check.events", events=len(events))
    stations = StationDirectory(cfg, ROOT / "data" / "live" / "stations.json")
    decisions: dict[str, list[tuple[str, dt.datetime]]] = {}
    for e in events:
        meta = stations.get(e.station, client)
        if meta is not None:
            decisions[e.event_ticker] = [
                (d.id, d.timestamp(e.date, ZoneInfo(meta["tz"]))) for d in cfg.decision_times
            ]
    snap_path = out_dir / "price_snapshots.parquet"
    if reuse_prices and snap_path.exists():
        prices = pl.read_parquet(snap_path)
    else:
        prices = price_snapshots(cfg, events, decisions)
        prices.write_parquet(snap_path)
    if prices_only:
        return {"events": len(events), "price_snapshots": prices.height}

    frozen = json.loads(frozen_path(cfg).read_text())
    params = frozen["blend_params"]
    floor = cfg.models.prob_floor
    lo_ok, hi_ok = cfg.polymarket.overround_range
    max_age = dt.timedelta(hours=cfg.backtest.max_quote_age_hours)
    rows: list[dict[str, Any]] = []
    skipped: dict[str, str] = {}
    by_station: dict[str, list[WeatherEvent]] = {}
    for e in events:
        by_station.setdefault(e.station, []).append(e)
    for icao, evs in sorted(by_station.items()):
        meta = stations.get(icao, client)
        if meta is None:
            skipped[icao] = "no station coordinates"
            continue
        first, last = min(e.date for e in evs), max(e.date for e in evs)
        start = first - dt.timedelta(days=sm.TRAIN_DAYS + 5)
        try:
            obs = sm.fetch_metar(cfg, icao, start, last + dt.timedelta(days=1))
            if model == "v2":
                from kwe import station_v2 as v2

                sd = v2.load_station(cfg, icao, meta, start, last)
                pred = v2.Predictor(sd, v2.CHOSEN)
                hist = pl.DataFrame()
            else:
                hist = sm.fetch_forecast_history(
                    cfg, meta["lat"], meta["lon"], meta["tz"], start, last
                )
        except Exception as exc:
            skipped[icao] = f"data unavailable: {exc}"[:200]
            continue
        ext = sm.daily_extremes(obs, meta["tz"])
        log.info("polymarket_check.station", station=icao, events=len(evs))
        for e in evs:
            tz = meta["tz"]
            for d in cfg.decision_times:
                ts = d.timestamp(e.date, ZoneInfo(tz))
                if model == "v2":
                    slot_times = {
                        e.date - dt.timedelta(days=i): d.timestamp(
                            e.date - dt.timedelta(days=i), ZoneInfo(tz)
                        )
                        for i in range(0, 70)
                    }
                    pr = pred.predict(e.kind, e.unit, e.date, ts, d.id, slot_times)
                    if pr is None:
                        continue
                    pmf = pr.pmf
                else:
                    local = ts.astimezone(ZoneInfo(tz))
                    lead = sm.lead_for(local, e.date)
                    cal = sm.calibrate(
                        ext, hist, kind=e.kind, unit=e.unit, lead=lead, before=local.date()
                    )
                    mean = sm.ensemble_mean(hist, e.date, e.kind, lead=lead)
                    if cal is None or mean is None:
                        continue
                    hi, lo = sm.observed_so_far(obs, tz, e.date, ts)
                    seen = hi if e.kind == "high" else lo
                    pmf = sm.predict_pmf(mean, cal, kind=e.kind, unit=e.unit, observed_c=seen)
                for b in e.buckets:
                    rows.append(
                        {
                            "city": icao,
                            "kind": e.kind,
                            "date": e.date,
                            "decision_id": d.id,
                            "decision_ts": ts,
                            "event_ticker": f"{e.event_ticker}",
                            "market_ticker": b.ticker,
                            "lower_f": b.lower,
                            "upper_f": b.upper,
                            "p_model": pmf.prob(b.lower, b.upper),
                            "y": 1.0 if b.ticker == e.winner else 0.0,
                            "result": "yes" if b.ticker == e.winner else "no",
                            "fees_enabled": e.fees_enabled,
                        }
                    )
    client.close()
    if not rows:
        return {"events": len(events), "skipped": skipped, "snapshots": 0}
    panel = (
        pl.DataFrame(rows)
        .sort("decision_ts")
        .join(prices, on=["market_ticker", "decision_id"], how="left")
        .with_columns(
            mid=pl.when(pl.col("decision_ts") - pl.col("quote_ts") <= max_age)
            .then(pl.col("mid"))
            .otherwise(None)
        )
    )
    grp = ["event_ticker", "decision_id"]
    panel = (
        panel.with_columns(
            overround=pl.col("mid").sum().over(grp),
            _k=pl.col("mid").is_not_null().sum().over(grp),
            _n=pl.len().over(grp),
        )
        .with_columns(
            p_mkt=pl.when(
                (pl.col("_k") == pl.col("_n")) & pl.col("overround").is_between(lo_ok, hi_ok)
            )
            .then(pl.col("mid") / pl.col("overround"))
            .otherwise(None),
            exhaustive=pl.lit(True),
            n_markets=pl.col("_n").cast(pl.Int32),
        )
        .drop("_k", "_n")
    )
    vals = []
    for did, pm_, pk in panel.select("decision_id", "p_model", "p_mkt").iter_rows():
        vals.append(
            None
            if pk is None or did not in params
            else float(blend(np.array([pm_]), np.array([pk]), params[did], floor)[0])
        )
    panel = panel.with_columns(p_blend=pl.Series(vals, dtype=pl.Float64))
    panel = (
        panel.with_columns(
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
    panel.write_parquet(out_dir / "panel.parquet")

    usable = panel.filter(pl.col("p_mkt").is_not_null() & pl.col("p_blend").is_not_null())
    win = usable.filter(pl.col("y") == 1.0).with_columns(
        *[
            (-pl.col(c).clip(floor, 1.0).log()).alias(f"ll_{c}")
            for c in ("p_mkt", "p_model", "p_blend")
        ]
    )
    pm = cfg.polymarket
    fees = DatedFees(pm.fee_rate_at, balance_precision=pm.fee_precision)
    h = pm.half_spread
    trades = run_backtest(
        usable.with_columns(
            yes_bid=(pl.col("mid") - h).clip(0.0, 1.0),
            yes_ask=(pl.col("mid") + h).clip(0.0, 1.0),
            _unlimited=pl.lit(1e12),
        ),
        fees,
        BtParams.from_config(
            cfg,
            "pm-check|blend",
            edge_threshold=frozen["edge_threshold"],
            max_contracts=1.0,
            liquidity_col="_unlimited",
        ),
        prob_col="p_blend",
    )
    trades.write_parquet(out_dir / "trades.parquet")

    def ll(g: pl.DataFrame) -> dict[str, Any]:
        if g.is_empty():
            return {"snapshots": 0}
        return {
            "snapshots": g.height,
            "events": g["event_ticker"].n_unique(),
            "ll_market": round(_f(g["ll_p_mkt"].mean()), 4),
            "ll_model": round(_f(g["ll_p_model"].mean()), 4),
            "ll_blend": round(_f(g["ll_p_blend"].mean()), 4),
        }

    by: dict[str, Any] = {}
    for (icao, k_), g in win.group_by(["city", "kind"]):
        t = trades.filter(
            (pl.col("city") == icao)
            & (pl.col("event_ticker").str.starts_with("PMH" if k_ == "high" else "PML"))
        )
        by[f"{icao}|{k_}"] = ll(g) | {
            "n_trades": t.height,
            "pnl_per_contract": round(_f(t["pnl"].mean()), 4) if t.height else None,
        }
    out: dict[str, Any] = {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "period": [str(max(since or METAR_RULE_FROM, METAR_RULE_FROM)), str(until)],
        "events": len(events),
        "stations": len(by_station),
        "skipped": skipped,
        "usable_snapshot_share": round(
            _f(
                panel.select("event_ticker", "decision_id", "p_mkt")
                .group_by("event_ticker", "decision_id")
                .agg(ok=pl.col("p_mkt").is_not_null().all())["ok"]
                .mean()
            ),
            3,
        ),
        "pooled": ll(win),
        "pooled_by_kind": {kk: ll(g) for (kk,), g in win.group_by(["kind"])},
        "strategy": per_contract(cfg, trades),
        "strategy_by_kind": {
            kk: per_contract(cfg, g)
            for (kk,), g in trades.with_columns(
                kind=pl.when(pl.col("event_ticker").str.starts_with("PMH"))
                .then(pl.lit("high"))
                .otherwise(pl.lit("low"))
            ).group_by(["kind"])
        },
        "by_station": by,
    }
    tables = cfg.path("tables")
    name = (
        "polymarket_check.json"
        if since is None and kind is None
        else f"polymarket_check_{kind or 'all'}_{since or 'start'}.json"
    )
    if model != "v1":
        name = name.replace(".json", f"_{model}.json")
    if tag:
        name = name.replace(".json", f"_{tag}.json")
    out["model"] = model
    out["filter"] = {"since": str(since) if since else None, "kind": kind}
    (tables / name).write_text(json.dumps(out, indent=2, default=str))
    return out


def load_check(path: Path | None = None) -> dict[str, Any] | None:
    p = path or ROOT / "reports" / "tables" / "polymarket_check_v2.json"
    if path is None and not p.exists():
        p = ROOT / "reports" / "tables" / "polymarket_check.json"
    return json.loads(p.read_text()) if p.exists() else None
