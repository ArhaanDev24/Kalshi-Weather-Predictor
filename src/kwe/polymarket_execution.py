"""Could the forward test's trades have been executed? (DECISIONS D-044, exploratory)

For every simulated purchase, looks up Polymarket's public trade record for real taker
purchases of the same outcome token shortly after the decision, and re-prices the signal at
the first of them. Run after ``kwe polymarket-forward``.
"""

from __future__ import annotations

import datetime as dt
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import polars as pl

from kwe import polymarket_fit as pf
from kwe.config import ROOT, Config
from kwe.ingest.http import CachedClient
from kwe.live.polymarket_global import StationDirectory
from kwe.polymarket_check import resolved_events
from kwe.polymarket_forward import FIRST, LAST
from kwe.polymarket_study import per_contract

OUT = "polymarket_execution.json"
WINDOWS_MIN = (60, 180)


def market_trades(client: CachedClient, cfg: Config, condition: str) -> list[dict[str, Any]]:
    """All taker trades of one market, oldest first."""
    out: list[dict[str, Any]] = []
    params: dict[str, Any] = {"condition": condition, "limit": 1000}
    for _ in range(50):
        d = client.get_json(
            f"{cfg.polymarket.data_url}/v2/trades", params, partition=f"trades/{condition[-3:]}"
        )
        out += d.get("data") or []
        cur = (d.get("pagination") or {}).get("next_cursor")
        if not cur:
            break
        params = {"condition": condition, "cursor": cur}
    return sorted(out, key=lambda x: int(x["timestamp"]))


def first_purchase(
    trades: list[dict[str, Any]], side: str, start: dt.datetime, end: dt.datetime
) -> tuple[float, list[float]] | None:
    """(first price, all prices) of taker purchases of the ``side`` token in (start, end]."""
    a, b = start.timestamp(), end.timestamp()
    px = [
        float(t["price"])
        for t in trades
        if t["side"] == "BUY" and str(t["outcome"]).lower() == side and a < int(t["timestamp"]) <= b
    ]
    return (px[0], px) if px else None


def check(
    cfg: Config,
    signals: pl.DataFrame,
    trades: dict[str, list[dict[str, Any]]],
    tz: dict[str, str],
    threshold: float,
    minutes: int,
) -> dict[str, Any]:
    rows, untradable = [], []
    n_any = n_at = 0
    gaps: list[float] = []
    for s in signals.iter_rows(named=True):
        z = ZoneInfo(tz[s["city"]])
        day_end = dt.datetime.combine(s["date"] + dt.timedelta(days=1), dt.time(), z)
        end = min(s["decision_ts"] + dt.timedelta(minutes=minutes), day_end)
        hit = first_purchase(trades[s["market_ticker"]], s["side"], s["decision_ts"], end)
        if hit is None:
            untradable.append(s)
            continue
        n_any += 1
        x, px = hit
        gaps.append(x - s["price"])
        n_at += min(px) <= s["price"] + 1e-9
        p_side = s["price"] + s["fee"] + s["edge"]
        fee = cfg.polymarket.fee_rate_at(s["decision_ts"]) * x * (1 - x)
        if p_side - x - fee > threshold:
            won = s["result"] == s["side"]
            rows.append(
                {**s, "price": x, "fee": fee, "pnl": float(won) - x - fee, "assumed": s["price"]}
            )
    n = signals.height
    real = pl.DataFrame(rows, infer_schema_length=None) if rows else signals.clear()
    out: dict[str, Any] = {
        "signals": n,
        "with_real_purchase": n_any,
        "at_or_below_assumed_price": n_at,
        "still_clear_threshold": real.height,
        "median_real_minus_assumed": round(float(np.median(gaps)), 4) if gaps else None,
        "at_real_price": per_contract(cfg, real),
        "assumed": per_contract(cfg, signals),
        "never_traded": per_contract(cfg, pl.DataFrame(untradable, infer_schema_length=None))
        if untradable
        else {"n_trades": 0},
    }
    return out


def run(cfg: Config) -> dict[str, Any]:
    base = cfg.path("raw").parent / "polymarket_check"
    frozen = json.loads((cfg.path("tables") / "frozen.json").read_text())
    fitted = pf.load_blend()
    assert fitted is not None
    thr1, thr2 = float(frozen["edge_threshold"]), float(fitted["thresholds"]["low"])
    thr3 = float(fitted["thresholds"]["high"])
    lows = pl.col("kind") == "low"
    v1 = pl.read_parquet(base / "forward_v1.parquet").filter(lows)
    both = pf.apply_blend(
        pl.read_parquet(base / "forward_v2_extended.parquet"),
        fitted["blend_params"],
        cfg.models.prob_floor,
    )
    signals = {
        "primary": (pf.trade(cfg, v1, thr1), thr1),
        "live": (pf.trade(cfg, both.filter(lows), thr2), thr2),
        "live_highs": (pf.trade(cfg, both.filter(~lows), thr3), thr3),
    }
    http = httpx.Client(
        timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
    )
    cond = {
        b.ticker: b.condition_id
        for e in resolved_events(cfg, http, LAST)
        if e.date >= FIRST
        for b in e.buckets
    }
    stations = StationDirectory(cfg, ROOT / "data" / "live" / "stations.json")
    tickers = sorted({t for s, _ in signals.values() for t in s["market_ticker"].to_list()})
    client = CachedClient(cfg, "polymarket", cfg.polymarket.requests_per_second)
    with ThreadPoolExecutor(cfg.polymarket.workers) as pool:
        got = pool.map(lambda t: market_trades(client, cfg, cond[t]), tickers)
        trades = dict(zip(tickers, got, strict=True))
    client.close()
    tz = {}
    for c in {x for s, _ in signals.values() for x in s["city"].to_list()}:
        meta = stations.get(c, http)
        assert meta is not None
        tz[c] = str(meta["tz"])
    http.close()
    out: dict[str, Any] = {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "window": [str(FIRST), str(LAST)],
        "markets": len(tickers),
        "public_trades_read": sum(len(x) for x in trades.values()),
    }
    for name, (s, thr) in signals.items():
        out[name] = {str(m): check(cfg, s, trades, tz, thr, m) for m in WINDOWS_MIN}
    (cfg.path("tables") / OUT).write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out
