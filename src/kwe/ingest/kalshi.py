"""Read-only ingestion of public Kalshi market data.

Only unauthenticated GET endpoints are used. There is deliberately no code here for
authentication or order placement.

Kalshi partitions data into *live* and *historical* tiers split by the cutoff timestamps of
``GET /historical/cutoff``. Markets (and their candlesticks) that settled before
``market_settled_ts`` are only in ``/historical/*``. Everything here reads both tiers and
stitches them, de-duplicating on the natural key.
"""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterator
from typing import Any

import httpx
import polars as pl

from kwe.config import City, Config
from kwe.ingest.http import CachedClient, CacheMiss
from kwe.log import get_logger
from kwe.markets.buckets import (
    Bucket,
    BucketParseError,
    consistent_with_settlement,
    event_date,
    is_exhaustive,
    parse_bucket,
    subtitle_mismatches,
)

log = get_logger(__name__)

MAX_CANDLES_PER_REQUEST = 4000
FINAL_STATUSES = {"finalized", "settled", "determined"}


def parse_ts(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(dt.UTC)


def _f(value: Any) -> float | None:
    """Float from an API field; ``None`` for empty or non-numeric values.

    ``expiration_value`` is usually a number ("62.00") but some markets carry free text
    there (e.g. "70° to 71°", or a sentence about a report not being final).
    """
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def settlement_source(rules_primary: str) -> str:
    """Settlement regime named by the market's own rules text."""
    text = rules_primary.lower()
    if "weather company" in text:
        return "TWC"
    if (
        "national weather service" in text
        or "central park" in text
        or "nws" in text
        or "daily climate report" in text
    ):
        return "NWS"
    return "UNKNOWN"


class KalshiClient:
    def __init__(
        self, cfg: Config, *, use_fallback_host: bool = False, offline: bool = False
    ) -> None:
        self.cfg = cfg
        self.http = CachedClient(cfg, "kalshi", cfg.kalshi.requests_per_second, offline=offline)
        # Both hosts serve the same API (docs: "API Environments"). Cache entries are keyed by
        # the canonical URL so a mirror download is reused by the main ingest.
        self.canonical = cfg.kalshi.base_url
        mirror = use_fallback_host or os.environ.get("KWE_KALSHI_MIRROR") == "1"
        self.base = cfg.kalshi.fallback_base_url if mirror else cfg.kalshi.base_url

    def get(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        partition: str,
        refresh: bool = False,
        cache: bool = True,
    ) -> Any:
        return self.http.get_json(
            self.base + path,
            params,
            partition=partition,
            refresh=refresh,
            cache=cache,
            key_url=self.canonical + path,
        )

    def paginate(
        self, path: str, key: str, params: dict[str, Any], *, partition: str
    ) -> Iterator[dict[str, Any]]:
        """Cursor pagination. Listings can grow, so pages are always re-fetched."""
        cursor = ""
        while True:
            p = dict(params)
            if cursor:
                p["cursor"] = cursor
            page = self.get(path, p, partition=partition, refresh=True)
            items = page.get(key) or []
            yield from items
            cursor = page.get("cursor") or ""
            if not cursor or not items:
                return

    def cutoff(self) -> dict[str, dt.datetime]:
        raw = self.get("/historical/cutoff", partition="meta", refresh=True)
        return {k: ts for k, v in raw.items() if (ts := parse_ts(v)) is not None}

    def series_list(self) -> list[dict[str, Any]]:
        raw = self.get(
            "/series", {"category": self.cfg.kalshi.category}, partition="meta", refresh=True
        )
        return list(raw.get("series") or [])

    def events(self, series: str) -> list[dict[str, Any]]:
        return list(
            self.paginate(
                "/events",
                "events",
                {"series_ticker": series, "limit": self.cfg.kalshi.page_limit},
                partition=f"events/{series}",
            )
        )

    def live_markets(self, series: str) -> list[dict[str, Any]]:
        return list(
            self.paginate(
                "/markets",
                "markets",
                {"series_ticker": series, "limit": 1000},
                partition=f"markets_live/{series}",
            )
        )

    def historical_markets(self, series: str) -> list[dict[str, Any]]:
        return list(
            self.paginate(
                "/historical/markets",
                "markets",
                {"series_ticker": series, "limit": 1000},
                partition=f"markets_hist_list/{series}",
            )
        )

    def historical_markets_for_event(self, event_ticker: str) -> list[dict[str, Any]]:
        raw = self.get(
            "/historical/markets",
            {"event_ticker": event_ticker, "limit": 100},
            partition=f"markets_hist/{event_ticker[:-5]}",
        )
        return list(raw.get("markets") or [])

    def candlesticks(
        self,
        series: str,
        market: dict[str, Any],
        interval_min: int,
        *,
        tier: str,
        final: bool,
    ) -> list[dict[str, Any]]:
        """Candles for one market from one tier, chunked to stay under the per-call cap."""
        ticker = market["ticker"]
        start = parse_ts(market["open_time"])
        end = parse_ts(market["close_time"])
        assert start is not None and end is not None
        end = min(end, dt.datetime.now(dt.UTC)) + dt.timedelta(minutes=interval_min)
        step = dt.timedelta(minutes=interval_min * MAX_CANDLES_PER_REQUEST)
        path = (
            f"/historical/markets/{ticker}/candlesticks"
            if tier == "historical"
            else f"/series/{series}/markets/{ticker}/candlesticks"
        )
        out: list[dict[str, Any]] = []
        t0 = start
        while t0 < end:
            t1 = min(t0 + step, end)
            params = {
                "period_interval": interval_min,
                "start_ts": int(t0.timestamp()),
                "end_ts": int(t1.timestamp()),
            }
            try:
                raw = self.get(
                    path,
                    params,
                    partition=f"candles_{tier}_{interval_min}/{market['event_ticker']}",
                    refresh=not final,
                    cache=final or self.http.offline,
                )
            except CacheMiss:
                return []
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (400, 404):
                    return []
                raise
            out.extend(raw.get("candlesticks") or [])
            t0 = t1
        return out

    def orderbook(self, ticker: str) -> dict[str, Any]:
        raw = self.get(f"/markets/{ticker}/orderbook", partition="orderbook", cache=False)
        book: dict[str, Any] = raw.get("orderbook_fp") or raw.get("orderbook") or {}
        return book

    def market(self, ticker: str) -> dict[str, Any]:
        raw = self.get(f"/markets/{ticker}", partition="market", cache=False)
        m: dict[str, Any] = raw["market"]
        return m

    def open_events(self, series: str) -> list[dict[str, Any]]:
        raw = self.get(
            "/events",
            {
                "series_ticker": series,
                "status": "open",
                "with_nested_markets": "true",
                "limit": self.cfg.kalshi.page_limit,
            },
            partition="open_events",
            cache=False,
        )
        return list(raw.get("events") or [])


def stitch_markets(
    live: list[dict[str, Any]], historical: list[dict[str, Any]]
) -> list[tuple[dict[str, Any], str]]:
    """Union of both tiers keyed by ticker. A market present in both must agree on result."""
    out: dict[str, tuple[dict[str, Any], str]] = {
        m["ticker"]: (m, "historical") for m in historical
    }
    for m in live:
        prior = out.get(m["ticker"])
        if prior is not None:
            if (prior[0].get("result") or "") != (m.get("result") or ""):
                raise ValueError(f"{m['ticker']}: live and historical tiers disagree on result")
            continue
        out[m["ticker"]] = (m, "live")
    return [out[k] for k in sorted(out)]


def normalize_candle(c: dict[str, Any]) -> dict[str, Any]:
    """Map either tier's candle shape (``close_dollars`` vs ``close``) onto one row."""

    def pick(obj: dict[str, Any] | None, name: str) -> float | None:
        if not obj:
            return None
        v = obj.get(f"{name}_dollars", obj.get(name))
        return _f(v)

    return {
        "ts": dt.datetime.fromtimestamp(int(c["end_period_ts"]), dt.UTC),
        "yes_bid": pick(c.get("yes_bid"), "close"),
        "yes_ask": pick(c.get("yes_ask"), "close"),
        "last": pick(c.get("price"), "close"),
        "volume": _f(c.get("volume_fp", c.get("volume"))) or 0.0,
        "open_interest": _f(c.get("open_interest_fp", c.get("open_interest"))),
    }


def stitch_candles(
    live: list[dict[str, Any]], historical: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Merge candles from both tiers; one row per period end, historical tier wins ties."""
    rows: dict[dt.datetime, dict[str, Any]] = {}
    for tier, candles in (("live", live), ("historical", historical)):
        for c in candles:
            row = normalize_candle(c)
            row["source"] = tier
            rows[row["ts"]] = row
    return [rows[k] for k in sorted(rows)]


def market_row(m: dict[str, Any], city: str, source: str) -> dict[str, Any]:
    bucket = parse_bucket(m, strict=False)
    result = m.get("result") or None
    return {
        "event_ticker": m["event_ticker"],
        "market_ticker": m["ticker"],
        "city": city,
        "date": event_date(m["event_ticker"]),
        "lower_f": bucket.lower_f,
        "upper_f": bucket.upper_f,
        "strike_type": bucket.strike_type,
        "result": result if result in ("yes", "no") else None,
        "expiration_value": _f(m.get("expiration_value")),
        "settlement_source": settlement_source(m.get("rules_primary", "")),
        "open_time": parse_ts(m["open_time"]),
        "close_time": parse_ts(m["close_time"]),
        "settled_at": parse_ts(m.get("settlement_ts")),
        "volume": _f(m.get("volume_fp", m.get("volume"))) or 0.0,
        "source": source,
    }


def drop_duplicate_dates(
    markets: pl.DataFrame, events: pl.DataFrame, prices: pl.DataFrame
) -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame, list[dict[str, str]]]:
    """Exclude every event on a date that has more than one event for the city.

    Kalshi occasionally relists a day's ladder under a second event ticker (seen once:
    HIGHCHI-24FEB28 and HIGHCHI-2-24FEB28). The data model has one event per city and date,
    and choosing between the two after the fact would be a judgement call, so the whole date
    is dropped and logged.
    """
    counts = events.group_by("date").len().filter(pl.col("len") > 1)
    if counts.height == 0:
        return markets, events, prices, []
    dup = events.filter(pl.col("date").is_in(counts["date"].to_list()))
    tickers = dup["event_ticker"].to_list()
    notes = [
        {
            "event_ticker": r["event_ticker"],
            "reason": f"excluded: more than one event listed for {r['date']}",
        }
        for r in dup.iter_rows(named=True)
    ]
    dropped = markets.filter(pl.col("event_ticker").is_in(tickers))["market_ticker"].to_list()
    markets = markets.filter(~pl.col("event_ticker").is_in(tickers))
    events = events.filter(~pl.col("event_ticker").is_in(tickers))
    if prices.height:
        prices = prices.filter(~pl.col("market_ticker").is_in(dropped))
    return markets, events, prices, notes


def ingest_city(
    cfg: Config, city_id: str, city: City, *, fine: bool = True, offline: bool = False
) -> dict[str, pl.DataFrame]:
    """Ingest events, markets and candles for one city and return the clean frames.

    ``offline=True`` rebuilds the tables from the raw cache without any network access.
    """
    client = KalshiClient(cfg, offline=offline)
    log.info("kalshi.cutoff", market_settled_ts=str(client.cutoff().get("market_settled_ts")))
    raw_markets: list[tuple[dict[str, Any], str, str]] = []
    exclusions: list[dict[str, str]] = []
    notes: list[dict[str, str]] = []
    for series in city.series:
        events = client.events(series)
        live = client.live_markets(series)
        live_events = {m["event_ticker"] for m in live}
        hist = client.historical_markets(series)
        have = live_events | {m["event_ticker"] for m in hist}
        # The series-level archive listing can omit events (e.g. legacy tickers): fetch those
        # one event at a time so that no event is silently missing.
        todo = sorted(e["event_ticker"] for e in events if e["event_ticker"] not in have)
        for i, ev in enumerate(todo):
            hist.extend(client.historical_markets_for_event(ev))
            if i % 200 == 0:
                log.info("kalshi.markets", series=series, done=i, total=len(todo))
        got = {m["event_ticker"] for m in live} | {m["event_ticker"] for m in hist}
        for e in events:
            if e["event_ticker"] not in got:
                exclusions.append(
                    {"event_ticker": e["event_ticker"], "reason": "no markets in either tier"}
                )
        raw_markets += [(m, src, series) for m, src in stitch_markets(live, hist)]

    market_rows: list[dict[str, Any]] = []
    price_frames: list[pl.DataFrame] = []
    n = len(raw_markets)
    for i, (m, src, series) in enumerate(raw_markets):
        try:
            row = market_row(m, city_id, src)
        except BucketParseError as exc:
            exclusions.append({"event_ticker": m["event_ticker"], "reason": f"unparseable: {exc}"})
            continue
        market_rows.append(row)
        if subtitle_mismatches(m, Bucket(row["lower_f"], row["upper_f"], row["strike_type"])):
            notes.append(
                {
                    "event_ticker": m["event_ticker"],
                    "reason": f"kept {m['ticker']}: subtitle contradicts rules; rules-derived "
                    "bounds reproduce Kalshi's settlement",
                }
            )
        if (
            consistent_with_settlement(
                m, Bucket(row["lower_f"], row["upper_f"], row["strike_type"])
            )
            is False
        ):
            notes.append(
                {
                    "event_ticker": m["event_ticker"],
                    "reason": f"warning {m['ticker']}: result inconsistent with "
                    "expiration_value under parsed bounds",
                }
            )
        final = m.get("status") in FINAL_STATUSES
        intervals = [cfg.kalshi.candle_interval_minutes]
        if fine and row["date"] >= cfg.kalshi.fine_candles_from:
            intervals.append(cfg.kalshi.fine_candle_interval_minutes)
        for interval in intervals:
            primary = "historical" if src == "historical" else "live"
            other = "live" if primary == "historical" else "historical"
            a = client.candlesticks(series, m, interval, tier=primary, final=final)
            b: list[dict[str, Any]] = []
            if not a and final:
                b = client.candlesticks(series, m, interval, tier=other, final=final)
            candles = stitch_candles(
                a if primary == "live" else b, a if primary == "historical" else b
            )
            if candles:
                price_frames.append(
                    pl.DataFrame(candles, infer_schema_length=None).with_columns(
                        market_ticker=pl.lit(m["ticker"]), interval_min=pl.lit(interval)
                    )
                )
        if i % 500 == 0:
            log.info(
                "kalshi.candles",
                done=i,
                total=n,
                network=client.http.network_calls,
                cached=client.http.cache_hits,
            )

    markets = pl.DataFrame(market_rows, infer_schema_length=None)
    ev_rows = []
    for (ev,), g in markets.group_by(["event_ticker"], maintain_order=True):
        buckets = [
            Bucket(r["lower_f"], r["upper_f"], r["strike_type"]) for r in g.iter_rows(named=True)
        ]
        sources = set(g["settlement_source"].to_list())
        ev_rows.append(
            {
                "event_ticker": ev,
                "city": city_id,
                "date": g["date"][0],
                "n_markets": g.height,
                "exhaustive": is_exhaustive(buckets),
                "settlement_source": sources.pop() if len(sources) == 1 else "MIXED",
                "open_time": g["open_time"].min(),
                "close_time": g["close_time"].max(),
            }
        )
    events_df = pl.DataFrame(ev_rows, infer_schema_length=None)
    prices = pl.concat(price_frames, how="diagonal_relaxed") if price_frames else pl.DataFrame()
    cols = [
        "market_ticker",
        "ts",
        "interval_min",
        "yes_bid",
        "yes_ask",
        "last",
        "volume",
        "open_interest",
        "source",
    ]
    prices = prices.select(cols) if prices.height else pl.DataFrame(schema=dict.fromkeys(cols))
    markets, events_df, prices, dup_notes = drop_duplicate_dates(markets, events_df, prices)
    notes = notes + dup_notes
    client.http.close()
    log.info(
        "kalshi.done",
        city=city_id,
        markets=markets.height,
        prices=prices.height,
        network=client.http.network_calls,
        cached=client.http.cache_hits,
    )
    return {
        "markets": markets,
        "events": events_df,
        "prices": prices,
        "exclusions": pl.DataFrame(
            exclusions + notes, schema={"event_ticker": pl.String, "reason": pl.String}
        ),
    }
