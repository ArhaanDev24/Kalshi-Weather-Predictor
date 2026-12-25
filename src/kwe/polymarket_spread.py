"""Sample live order books of every open Polymarket temperature event (DECISIONS D-043).

Backtests buy at the midpoint plus an assumed 2-cent half-spread. This records the half-spread
actually quoted, by kind and by midpoint, for events whose complete set of midpoints passes the
backtests' usability filter, together with the size displayed at the best price.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import httpx
import polars as pl

from kwe.config import ROOT, Config
from kwe.live.polymarket_global import StationDirectory, discover
from kwe.live.polymarket_live import PolymarketLive, best_levels, day_end_utc

OUT = "polymarket_spreads.json"


def sample(cfg: Config) -> pl.DataFrame:
    """One row per bucket of every open priced event, from the books at this moment."""
    now = dt.datetime.now(dt.UTC)
    live = PolymarketLive(cfg, [], data_dir=ROOT / "data" / "live")
    client = httpx.Client(
        timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
    )
    stations = StationDirectory(cfg, ROOT / "data" / "live" / "stations.json")
    events, _ = discover(cfg, client, now.date())
    books = live.books([b.yes_token for e in events for b in e.buckets])
    rows: list[dict[str, Any]] = []
    for e in events:
        meta = stations.get(e.station, client)
        if meta is None:
            continue
        ends = dt.datetime.fromisoformat(day_end_utc(e.date, meta["tz"]))
        for b in e.buckets:
            lv = best_levels(books.get(b.yes_token, {}))
            rows.append(
                {
                    "sampled_at": now,
                    "event_ticker": e.event_ticker,
                    "kind": e.kind,
                    "station": e.station,
                    "hours_to_day_end": (ends - now).total_seconds() / 3600,
                    "bid": lv["yes_bid"],
                    "ask": lv["yes_ask"],
                    "bid_size": lv["yes_bid_size"],
                    "ask_size": lv["yes_ask_size"],
                }
            )
    client.close()
    live.close()
    return pl.DataFrame(rows, infer_schema_length=None)


def summarise(cfg: Config, books: pl.DataFrame) -> dict[str, Any]:
    """Half-spreads of buckets priced 10-90 cents, in usable events that are still trading.

    An empty side counts as 0 (bid) or 1 (ask), which is how the venue's midpoint treats a book
    with nothing on that side. Events within the paper's decision window (noon the day before
    to the end of the day, at most 36 hours) are kept.
    """
    lo, hi = cfg.polymarket.overround_range
    d = (
        books.with_columns(pl.col("bid").fill_null(0.0), pl.col("ask").fill_null(1.0))
        .with_columns(mid=(pl.col("bid") + pl.col("ask")) / 2)
        .with_columns(total=pl.col("mid").sum().over("sampled_at", "event_ticker"))
        .filter(pl.col("hours_to_day_end").is_between(0, 36))
    )
    use = d.filter(pl.col("total").is_between(lo, hi))
    mid = use.filter(pl.col("mid").is_between(0.10, 0.90)).with_columns(
        half=(pl.col("ask") - pl.col("bid")) / 2,
        depth=pl.min_horizontal("bid_size", "ask_size"),
    )
    out: dict[str, Any] = {
        "samples": sorted({str(x) for x in books["sampled_at"].to_list()}),
        "by_kind": {},
    }
    for kind in ("high", "low"):
        g, a, u = (x.filter(pl.col("kind") == kind) for x in (mid, d, use))
        out["by_kind"][kind] = {
            "events": a.select("sampled_at", "event_ticker").n_unique() if a.height else 0,
            "usable_events": u.select("sampled_at", "event_ticker").n_unique() if u.height else 0,
            "buckets": g.height,
        }
        if g.height:
            out["by_kind"][kind] |= {
                "half_spread": {
                    str(q): round(float(g["half"].quantile(q, "linear") or 0.0), 4)
                    for q in (0.25, 0.5, 0.75, 0.9)
                },
                "half_spread_mean": round(float(g["half"].mean() or 0.0), 4),  # type: ignore[arg-type]
                "share_within_2c": round((g["half"] <= 0.0201).sum() / g.height, 3),
                "median_displayed_shares": float(g["depth"].median() or 0.0),  # type: ignore[arg-type]
            }
    return out


def run(cfg: Config) -> dict[str, Any]:
    """Take a sample, add it to the ones on disk and rewrite the summary table."""
    p = Path(cfg.path("raw").parent) / "polymarket_check" / "spreads.parquet"
    p.parent.mkdir(parents=True, exist_ok=True)
    new = sample(cfg)
    books = pl.concat([pl.read_parquet(p), new], how="diagonal_relaxed") if p.exists() else new
    books.write_parquet(p)
    out = summarise(cfg, books)
    (cfg.path("tables") / OUT).write_text(json.dumps(out, indent=2) + "\n")
    return out
