"""Every open Polymarket weather market: discovery, station lookup and classification.

Daily highest and lowest temperature events for any city whose rules name a METAR station are
*priced* (``station_model``); every other weather market (Hong Kong Observatory temperatures,
precipitation, tornado counts, global temperature, ...) is *listed* with a link but not priced:
the model has nothing to say about it.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from kwe.config import Config
from kwe.ingest.polymarket import event_date

TAG = "weather"
_ICAO_IDS = re.compile(r"ids=([A-Z][A-Z0-9]{3})")
_ICAO_WU = re.compile(r"wunderground\.com/history/daily/[^\s\"]*/([A-Z][A-Z0-9]{3})\b")
_ICAO_PAREN = re.compile(r"\(([A-Z][A-Z0-9]{3})\)")
_KIND = re.compile(r"^(Highest|Lowest) temperature in (.+?) on ", re.I)
_DEG = "[°º]"
_RANGE = re.compile(rf"(-?\d+)\s*[-–]\s*(-?\d+)\s*{_DEG}\s*([CF])", re.I)
_BELOW = re.compile(rf"(-?\d+)\s*{_DEG}\s*([CF]) or (?:below|lower|less)", re.I)
_ABOVE = re.compile(rf"(-?\d+)\s*{_DEG}\s*([CF]) or (?:higher|above|more)", re.I)
_SINGLE = re.compile(rf"^\s*(-?\d+)\s*{_DEG}\s*([CF])\s*$", re.I)


def parse_bucket(label: str) -> tuple[int | None, int | None, str]:
    """(lower, upper, unit) of a bucket label in °C or °F; open bounds are None."""
    s = label.replace("−", "-")
    if m := _BELOW.search(s):
        return None, int(m.group(1)), m.group(2).upper()
    if m := _ABOVE.search(s):
        return int(m.group(1)), None, m.group(2).upper()
    if m := _RANGE.search(s):
        lo, hi = int(m.group(1)), int(m.group(2))
        if hi < lo:
            raise ValueError(f"bad bucket {label!r}")
        return lo, hi, m.group(3).upper()
    if m := _SINGLE.search(s):
        v = int(m.group(1))
        return v, v, m.group(2).upper()
    raise ValueError(f"unparseable bucket {label!r}")


def station_of(ev: dict[str, Any]) -> str | None:
    src = (ev.get("resolutionSource") or "") + " " + (ev.get("description") or "")
    for rx in (_ICAO_IDS, _ICAO_WU, _ICAO_PAREN):
        if m := rx.search(src):
            return m.group(1)
    return None


@dataclass
class Bucket:
    ticker: str
    label: str
    lower: int | None
    upper: int | None
    yes_token: str
    condition_id: str
    slug: str = ""  # Polymarket market slug: polymarket.com/event/<event>/<market> opens it


@dataclass
class WeatherEvent:
    event_ticker: str
    kind: str  # "high" or "low"
    city: str
    date: dt.date
    unit: str  # "C" or "F"
    station: str
    slug: str
    fees_enabled: bool
    buckets: list[Bucket] = field(default_factory=list)
    winner: str | None = None  # winning bucket ticker, for resolved events
    metar_rule: bool = True  # settles on the routine-METAR rule

    @property
    def url(self) -> str:
        return f"https://polymarket.com/event/{self.slug}"


def ticker_for(kind: str, station: str, date: dt.date, lo: int | None, hi: int | None) -> str:
    """Journal ticker; the PM prefix marks Polymarket for the account module."""
    k = "H" if kind == "high" else "L"
    return f"PM{k}{station}-{date:%Y%m%d}-{'' if lo is None else lo}_{'' if hi is None else hi}"


def classify(
    ev: dict[str, Any], *, resolved: bool = False
) -> tuple[WeatherEvent | None, str | None]:
    """(priceable event, None) or (None, reason it is not priced).

    ``resolved=True`` keeps closed buckets (for checking against history) and records each
    bucket's outcome in ``WeatherEvent.winner``.
    """
    title = ev.get("title") or ""
    m = _KIND.match(title)
    if not m:
        return None, "not a daily temperature market"
    station = station_of(ev)
    if station is None:
        return None, "settles on a source other than an airport METAR"
    markets = ev.get("markets") or []
    try:
        date = event_date(ev)
        parsed = [(mk, *parse_bucket(mk.get("groupItemTitle") or "")) for mk in markets]
    except (ValueError, KeyError) as exc:
        return None, f"unreadable: {exc}"
    units = {u for *_, u in parsed}
    if len(units) != 1 or not parsed:
        return None, "mixed or missing units"
    kind = "high" if m.group(1).lower() == "highest" else "low"
    src = (ev.get("resolutionSource") or "") + " " + (ev.get("description") or "")
    out = WeatherEvent(
        event_ticker=f"PM{'H' if kind == 'high' else 'L'}{station}-{date:%Y%m%d}",
        kind=kind,
        city=m.group(2).strip(),
        date=date,
        unit=units.pop(),
        station=station,
        slug=str(ev.get("slug")),
        fees_enabled=any(bool(mk.get("feesEnabled")) for mk in markets),
        metar_rule="aviationweather.gov" in src,
    )
    for mk, lo, hi, _ in sorted(parsed, key=lambda t: -1e9 if t[1] is None else t[1]):
        tokens = json.loads(mk.get("clobTokenIds") or "null") or []
        if len(tokens) != 2 or (mk.get("closed") and not resolved):
            continue
        if resolved:
            prices = json.loads(mk.get("outcomePrices") or "null") or []
            if (
                mk.get("umaResolutionStatus") == "resolved"
                and len(prices) == 2
                and float(prices[0]) > 0.5
            ):
                out.winner = ticker_for(kind, station, date, lo, hi)
        out.buckets.append(
            Bucket(
                ticker_for(kind, station, date, lo, hi),
                str(mk.get("groupItemTitle")),
                lo,
                hi,
                str(tokens[0]),
                str(mk.get("conditionId")),
                str(mk.get("slug") or ""),
            )
        )
    if len(out.buckets) != len(parsed):
        return None, "some buckets already closed"
    return out, None


def list_open_weather_events(
    cfg: Config, client: httpx.Client, *, closed: str = "false", end_min: str | None = None
) -> list[dict[str, Any]]:
    """Every event tagged weather (keyset pagination, gzip as Gamma requires)."""
    out: list[dict[str, Any]] = []
    cursor = None
    for _ in range(400):
        params: dict[str, Any] = {"tag_slug": TAG, "closed": closed, "limit": 100}
        if end_min:
            params["end_date_min"] = end_min
        if cursor:
            params["after_cursor"] = cursor
        r = client.get(
            f"{cfg.polymarket.gamma_url}/events/keyset",
            params=params,
            headers={"Accept-Encoding": "gzip"},
        )
        r.raise_for_status()
        d = r.json()
        out += d.get("events") or []
        cursor = d.get("next_cursor")
        if not cursor or not d.get("events"):
            break
    return out


def discover(
    cfg: Config, client: httpx.Client, today: dt.date
) -> tuple[list[WeatherEvent], list[dict[str, Any]]]:
    """(priceable temperature events for today onwards, other open weather markets)."""
    priced: dict[str, WeatherEvent] = {}
    other: list[dict[str, Any]] = []
    for ev in list_open_weather_events(cfg, client):
        we, why = classify(ev)
        if we is not None:
            if we.date >= today - dt.timedelta(days=1):
                priced.setdefault(we.event_ticker, we)
            continue
        if _KIND.match(ev.get("title") or "") and why == "unreadable":
            continue
        other.append(
            {
                "title": ev.get("title"),
                "url": f"https://polymarket.com/event/{ev.get('slug')}",
                "end": ev.get("endDate"),
                "reason": why,
                "volume": ev.get("volume"),
            }
        )
    return sorted(priced.values(), key=lambda e: (e.date, e.city, e.kind)), other


# --------------------------------------------------------------------------- stations
class StationDirectory:
    """Coordinates and time zone of each ICAO station (IEM), cached on disk."""

    def __init__(self, cfg: Config, path: Path) -> None:
        self.cfg = cfg
        self.path = path
        self.data: dict[str, dict[str, Any]] = json.loads(path.read_text()) if path.exists() else {}
        self._lock = threading.Lock()  # stations load in parallel

    def get(self, icao: str, client: httpx.Client) -> dict[str, Any] | None:
        with self._lock:
            return self._get(icao, client)

    def _get(self, icao: str, client: httpx.Client) -> dict[str, Any] | None:
        if icao in self.data:
            return self.data[icao]
        ids = [icao, icao[1:]] if icao.startswith("K") and len(icao) == 4 else [icao]
        for sid in ids:
            r = client.get(f"{self.cfg.iem.base_url}/api/1/station/{sid}.json")
            if r.status_code != 200:
                continue
            rows = r.json().get("data") or []
            rows.sort(key=lambda x: not str(x.get("network", "")).endswith("ASOS"))
            for x in rows:
                if x.get("latitude") is not None and x.get("tzname"):
                    self.data[icao] = {
                        "name": x.get("name"),
                        "lat": float(x["latitude"]),
                        "lon": float(x["longitude"]),
                        "tz": str(x["tzname"]),
                        "country": x.get("country"),
                    }
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    self.path.write_text(json.dumps(self.data, indent=1))
                    return self.data[icao]
        return None
