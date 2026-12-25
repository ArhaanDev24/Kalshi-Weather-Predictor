"""Polymarket daily highest-temperature markets: public, unauthenticated, read-only.

Three public endpoints are used (DECISIONS D-035):

* Gamma ``/events/keyset?series_id=..``: every event of a city series with its bucket markets,
  their YES token ids, final prices (the resolved winner) and fee flags;
* Data API ``/v2/prices-history?token_id=<token>``: the order-book **midpoint** of each bucket
  (no historical bid/ask exists). It replaced CLOB ``/prices-history``, removed on 11 December
  2026, and keeps 1-minute points for about a week and 5-minute points for about 60 days;
  the paper's 1-minute histories were downloaded before that;
* CLOB ``/book`` (live only): the current bids and asks, used by the live page.

Only ex-ante metadata (bucket bounds, creation time) and point-in-time midpoints are used as
inputs; Gamma's final ``outcomePrices`` are used only as the outcome label.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import polars as pl

from kwe.config import Config, PolymarketCity
from kwe.ingest.http import CachedClient
from kwe.log import get_logger

log = get_logger(__name__)

MAX_HISTORY_SECONDS = 15 * 86_400  # /prices-history rejects longer windows
MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
    )
}
_TITLE = re.compile(r"on ([A-Za-z]+)\.? (\d{1,2})(?:, (\d{4}))?\?", re.I)
_RANGE = re.compile(r"(-?\d+)\s*(?:°?F\s+to|[-–])\s*(-?\d+)\s*°?F", re.I)
_BELOW = re.compile(r"(-?\d+)\s*°?F or (?:below|lower|less)", re.I)
_ABOVE = re.compile(r"(-?\d+)\s*°?F or (?:higher|above|more)", re.I)


class PolymarketClient:
    def __init__(self, cfg: Config, *, offline: bool = False) -> None:
        self.cfg = cfg
        self.pm = cfg.polymarket
        self.http = CachedClient(cfg, "polymarket", self.pm.requests_per_second, offline=offline)

    def events(self, series_id: int, *, refresh: bool = True) -> list[dict[str, Any]]:
        """Every event of a series (open and closed), following the keyset cursor."""
        out: list[dict[str, Any]] = []
        cursor: str | None = None
        page = 0
        while True:
            params: dict[str, Any] = {"series_id": series_id, "closed": "any", "limit": 100}
            if cursor:
                params["after_cursor"] = cursor
            d = self.http.get_json(
                f"{self.pm.gamma_url}/events/keyset",
                params,
                partition=f"events/{series_id}",
                refresh=refresh,
            )
            out += d.get("events") or []
            cursor = d.get("next_cursor")
            page += 1
            if not cursor or not d.get("events") or page > 200:
                break
        return out

    def price_history(
        self, token: str, start: dt.datetime, end: dt.datetime
    ) -> list[dict[str, Any]]:
        """Midpoints ``{"t", "p"}`` of one YES token in a window (cached once it is closed).

        1-minute points where the service still has them, else 5-minute. A served point is the
        first price seen in ``[timestamp, timestamp + resolution)``; ``t`` is the END of that
        window, so using points with ``t <= as_of`` can never look ahead. The settlement payout
        that ends a resolved market's series (resolution 0) is dropped: it is the outcome.
        """
        a = int(start.timestamp())
        b = min(int(end.timestamp()), a + MAX_HISTORY_SECONDS)
        now = dt.datetime.now(dt.UTC)
        closed = end < now - dt.timedelta(hours=6)
        width = 60 if now - start < dt.timedelta(days=6) else 300
        d = self.http.get_json(
            f"{self.pm.data_url}/v2/prices-history",
            {"token_id": token, "start": a, "end": b, "bucket_seconds": width},
            partition=f"prices/{token[-3:]}",
            refresh=not closed,
            cache=closed,
        )
        return [
            {"t": int(x["timestamp"]) + int(x["resolution_seconds"]), "p": float(x["price"])}
            for x in d.get("data") or []
            if int(x["resolution_seconds"]) > 0
        ]

    def book(self, token: str) -> dict[str, Any]:
        """Live order book for one token (never cached)."""
        out: dict[str, Any] = self.http.get_json(
            f"{self.pm.clob_url}/book", {"token_id": token}, partition="book", cache=False
        )
        return out

    def close(self) -> None:
        self.http.close()


# --------------------------------------------------------------------------- parsing
def is_resolved(market: dict[str, Any]) -> bool:
    """Final outcome known: UMA-resolved, or (Protocol V2, December 2026) closed and resolved
    automatically, for which Gamma leaves ``umaResolutionStatus`` empty."""
    if market.get("umaResolutionStatus") == "resolved":
        return True
    return bool(
        market.get("closed")
        and market.get("automaticallyResolved")
        and market.get("umaResolutionStatus") is None
    )


def parse_bucket(label: str) -> tuple[int | None, int | None]:
    """'75–76°F' -> (75, 76); '74°F or below' -> (None, 74); '85°F or higher' -> (85, None)."""
    if m := _BELOW.search(label):
        return None, int(m.group(1))
    if m := _ABOVE.search(label):
        return int(m.group(1)), None
    if m := _RANGE.search(label):
        lo, hi = int(m.group(1)), int(m.group(2))
        if hi < lo:
            raise ValueError(f"bad bucket {label!r}")
        return lo, hi
    raise ValueError(f"unparseable bucket {label!r}")


def event_date(ev: dict[str, Any]) -> dt.date:
    """Observation date from the title (month, day), the year chosen nearest to ``endDate``."""
    m = _TITLE.search(ev.get("title") or "")
    ref = ev.get("endDate") or ev.get("startDate") or ev.get("createdAt")
    if not ref:
        raise ValueError("event has no dates")
    end = dt.datetime.fromisoformat(str(ref).replace("Z", "+00:00")).date()
    if not m:
        return end
    month = MONTHS[m.group(1)[:3].lower()]
    day = int(m.group(2))
    if m.group(3):
        return dt.date(int(m.group(3)), month, day)
    cands = [dt.date(y, month, day) for y in (end.year - 1, end.year, end.year + 1)]
    return min(cands, key=lambda d: abs((d - end).days))


def _ts(v: Any) -> dt.datetime | None:
    if not v:
        return None
    s = str(v).replace("Z", "+00:00").replace(" ", "T")
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    t = dt.datetime.fromisoformat(s)
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def settlement_era(ev: dict[str, Any]) -> str:
    src = (ev.get("resolutionSource") or "") + " " + (ev.get("description") or "")
    if "aviationweather" in src:
        return "METAR"
    if "weather.gov" in src:
        return "NWS timeseries"
    return "Wunderground"


def event_rows(
    city_id: str, events: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[str]]:
    """One row per bucket market; returns (rows, exclusion notes). One event kept per date."""
    rows: list[dict[str, Any]] = []
    notes: list[str] = []
    seen: dict[dt.date, str] = {}
    for ev in sorted(events, key=lambda e: (str(e.get("slug", "")).startswith("arch"), e["slug"])):
        slug = str(ev.get("slug", ""))
        if slug.startswith("polyv2") or ev.get("version") not in (None, "v1"):
            continue
        try:
            date = event_date(ev)
        except ValueError as exc:
            notes.append(f"{slug}: {exc}")
            continue
        if date in seen:
            notes.append(f"{slug}: duplicate of {seen[date]} for {date}, dropped")
            continue
        markets = ev.get("markets") or []
        try:
            buckets = [(m, *parse_bucket(m.get("groupItemTitle") or "")) for m in markets]
        except ValueError as exc:
            notes.append(f"{slug}: {exc}")
            continue
        seen[date] = slug
        closed = bool(ev.get("closed"))
        winners = 0
        for m, lo, hi in buckets:
            prices = json.loads(m.get("outcomePrices") or "null") or []
            tokens = json.loads(m.get("clobTokenIds") or "null") or []
            outcomes = json.loads(m.get("outcomes") or "null") or []
            if len(tokens) != 2 or outcomes[:1] != ["Yes"]:
                notes.append(f"{slug}: market {m.get('id')} has no YES/NO token pair")
                continue
            result = None
            if closed and is_resolved(m) and len(prices) == 2:
                result = "yes" if float(prices[0]) > 0.5 else "no"
                winners += result == "yes"
            fees_on = bool(m.get("feesEnabled"))
            rate = (m.get("feeSchedule") or {}).get("rate")
            rows.append(
                {
                    "city": city_id,
                    "date": date,
                    "event_ticker": f"PM{city_id.upper()}-{date:%Y%m%d}",
                    "market_ticker": f"PM{city_id.upper()}-{date.isoformat()}-"
                    f"{'' if lo is None else lo}_{'' if hi is None else hi}",
                    "slug": slug,
                    "label": m.get("groupItemTitle"),
                    "lower_f": lo,
                    "upper_f": hi,
                    "yes_token": tokens[0],
                    "condition_id": m.get("conditionId"),
                    "result": result,
                    "created_at": _ts(m.get("createdAt")),
                    "closed_at": _ts(m.get("closedTime")),
                    "volume": float(m.get("volumeNum") or m.get("volume") or 0.0),
                    "fees_enabled": fees_on,
                    "fee_rate": float(rate) if fees_on and rate is not None else 0.0,
                    "settlement_source": settlement_era(ev),
                }
            )
        if closed and winners != 1:
            notes.append(f"{slug}: {winners} winning buckets; outcome left unknown")
            for r in rows:
                if r["slug"] == slug:
                    r["result"] = None
    return rows, notes


MARKET_SCHEMA: dict[str, Any] = {
    "city": pl.String,
    "date": pl.Date,
    "event_ticker": pl.String,
    "market_ticker": pl.String,
    "slug": pl.String,
    "label": pl.String,
    "lower_f": pl.Int32,
    "upper_f": pl.Int32,
    "yes_token": pl.String,
    "condition_id": pl.String,
    "result": pl.String,
    "created_at": pl.Datetime("us", "UTC"),
    "closed_at": pl.Datetime("us", "UTC"),
    "volume": pl.Float64,
    "fees_enabled": pl.Boolean,
    "fee_rate": pl.Float64,
    "settlement_source": pl.String,
}


def ingest(cfg: Config, *, offline: bool = False) -> dict[str, Any]:
    """Download every event and every bucket's midpoint history; write data/polymarket/."""
    out_dir = cfg.path("raw").parent / "polymarket"
    out_dir.mkdir(parents=True, exist_ok=True)
    client = PolymarketClient(cfg, offline=offline)
    all_rows: list[dict[str, Any]] = []
    notes: list[str] = []
    for city_id, city in cfg.polymarket.cities.items():
        evs = client.events(city.series_id, refresh=not offline)
        rows, n = event_rows(city_id, evs)
        log.info("polymarket.events", city=city_id, events=len({r["date"] for r in rows}))
        all_rows += rows
        notes += n
    markets = pl.DataFrame(all_rows, schema=MARKET_SCHEMA)

    def hist(r: dict[str, Any]) -> pl.DataFrame:
        start = r["created_at"] or dt.datetime.combine(
            r["date"] - dt.timedelta(days=3), dt.time(), dt.UTC
        )
        end = r["closed_at"] or dt.datetime.now(dt.UTC)
        try:
            h = client.price_history(r["yes_token"], start, end)
        except Exception as exc:  # recorded, never silently dropped
            notes.append(f"{r['market_ticker']}: price history failed: {exc}")
            h = []
        return pl.DataFrame(
            {
                "market_ticker": [r["market_ticker"]] * len(h),
                "ts": [dt.datetime.fromtimestamp(int(x["t"]), dt.UTC) for x in h],
                "mid": [float(x["p"]) for x in h],
            },
            schema={"market_ticker": pl.String, "ts": pl.Datetime("us", "UTC"), "mid": pl.Float64},
        )

    todo = markets.to_dicts()
    frames: list[pl.DataFrame] = []
    with ThreadPoolExecutor(cfg.polymarket.workers) as pool:
        for i, f in enumerate(pool.map(hist, todo)):
            frames.append(f)
            if i % 500 == 0:
                log.info("polymarket.prices", done=i, total=len(todo))
    prices = pl.concat(frames) if frames else pl.DataFrame()
    markets.write_parquet(out_dir / "markets.parquet")
    prices.write_parquet(out_dir / "prices.parquet")
    (out_dir / "notes.txt").write_text("\n".join(notes) + "\n")
    client.close()
    return {
        "events": markets["event_ticker"].n_unique(),
        "markets": markets.height,
        "price_points": prices.height,
        "notes": len(notes),
        "network_calls": client.http.network_calls,
    }


def polymarket_dir(cfg: Config) -> Any:
    return cfg.path("raw").parent / "polymarket"


def city_of(cfg: Config, city_id: str) -> PolymarketCity:
    return cfg.polymarket.cities[city_id]
