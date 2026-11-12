"""ASOS/METAR observations for the settlement station, from IEM.

Two kinds of rows are produced:

* ``temp``  - the temperature of each METAR/SPECI. The remark ``Tsnnnsnnn`` group carries
  0.1 °C precision and is preferred; otherwise the whole-degree body group is used.
* ``max6h`` - the 6-hourly maximum group (``1snnn``) reported at 00/06/12/18Z, which covers
  the six hours ending at the report time and so catches peaks between hourly reports.

Every row gets ``available_at = ts + latency`` and is only usable after that.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

import polars as pl

from kwe.config import City, Config
from kwe.ingest.http import CachedClient

_T_GROUP = re.compile(r"\bT([01])(\d{3})([01])(\d{3})\b")
_BODY_TEMP = re.compile(r"\s(M?\d{2})/(M?\d{2})?\s")
_MAX6 = re.compile(r"\b1([01])(\d{3})\b")
SYNOPTIC_HOURS = {0, 6, 12, 18}


def c_to_f(c: float) -> float:
    return c * 9.0 / 5.0 + 32.0


def parse_metar(metar: str) -> tuple[float | None, float | None]:
    """Return (temperature °F, 6-hour max °F) parsed from a raw METAR string."""
    body, _, remarks = metar.partition(" RMK ")
    temp: float | None = None
    if m := _T_GROUP.search(remarks):
        temp = c_to_f((-1 if m.group(1) == "1" else 1) * int(m.group(2)) / 10.0)
    elif m2 := _BODY_TEMP.search(body + " "):
        raw = m2.group(1)
        temp = c_to_f(-int(raw[1:]) if raw.startswith("M") else int(raw))
    max6: float | None = None
    if m3 := _MAX6.search(remarks):
        max6 = c_to_f((-1 if m3.group(1) == "1" else 1) * int(m3.group(2)) / 10.0)
    return temp, max6


def parse_asos_csv(
    text: str, city_id: str, city: City, latency_minutes: float
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    lines = text.strip().splitlines()
    for line in lines[1:]:
        parts = line.split(",", 3)
        if len(parts) < 4:
            continue
        ts = dt.datetime.strptime(parts[1], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
        temp, max6 = parse_metar(parts[3])
        avail = ts + dt.timedelta(minutes=latency_minutes)
        base = {"city": city_id, "station": city.station_icao, "ts": ts, "available_at": avail}
        if temp is not None and -80 <= temp <= 140:
            rows.append({**base, "temp_f": temp, "kind": "temp"})
        # The 6-hour group is only meaningful on the synoptic reports (xx:51 before 00/06/12/18Z).
        nominal = ts + dt.timedelta(minutes=15)
        if max6 is not None and nominal.hour in SYNOPTIC_HOURS and -80 <= max6 <= 140:
            rows.append({**base, "temp_f": max6, "kind": "max6h"})
    return rows


def fetch_obs(cfg: Config, city_id: str, city: City, start: dt.date, end: dt.date) -> pl.DataFrame:
    client = CachedClient(cfg, "iem_asos", cfg.iem.requests_per_second)
    rows: list[dict[str, Any]] = []
    today = dt.datetime.now(dt.UTC).date()
    y, m = start.year, start.month
    while dt.date(y, m, 1) <= end:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        params = [
            ("station", city.station_iem),
            ("data", "tmpf"),
            ("data", "metar"),
            ("year1", y),
            ("month1", m),
            ("day1", 1),
            ("year2", ny),
            ("month2", nm),
            ("day2", 1),
            ("tz", "Etc/UTC"),
            ("format", "onlycomma"),
            ("latlon", "no"),
            ("missing", "M"),
            ("trace", "T"),
            ("direct", "no"),
            ("report_type", 3),
            ("report_type", 4),
        ]
        url = f"{cfg.iem.base_url}/cgi-bin/request/asos.py?" + "&".join(
            f"{k}={v}" for k, v in params
        )
        text = client.get_text(
            url, partition=f"{city.station_iem}/{y}", refresh=dt.date(ny, nm, 1) > today
        )
        rows.extend(parse_asos_csv(text, city_id, city, cfg.latency_hours.obs_minutes))
        y, m = ny, nm
    client.close()
    df = pl.DataFrame(rows, infer_schema_length=None)
    return df.unique(["city", "station", "kind", "ts"], keep="last").sort("ts")
