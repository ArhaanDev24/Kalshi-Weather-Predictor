"""NWS Daily Climate Report (CLI) highs from the Iowa Environmental Mesonet.

``/json/cli.py`` returns, per climate day, the values of the *latest* CLI product IEM parsed
for that day, with the product id (``YYYYMMDDHHMM-WFO-TTAAII-PIL``) giving its issuance time.
A product issued on the day itself is a preliminary (afternoon) report; one issued on a later
day is the final report for that day.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import polars as pl

from kwe.config import City, Config
from kwe.ingest.http import CachedClient


def product_issued_at(product_id: str) -> dt.datetime:
    return dt.datetime.strptime(product_id[:12], "%Y%m%d%H%M").replace(tzinfo=dt.UTC)


def classify_report(valid: dt.date, issued_at: dt.datetime, lst_offset_hours: int) -> str:
    """'final' if issued after the climate day ended (midnight LST), else 'preliminary'."""
    day_end = dt.datetime.combine(
        valid + dt.timedelta(days=1), dt.time(0), tzinfo=dt.UTC
    ) - dt.timedelta(hours=lst_offset_hours)
    return "final" if issued_at >= day_end else "preliminary"


def parse_cli_json(raw: dict[str, Any], city: City) -> list[dict[str, Any]]:
    rows = []
    for r in raw.get("results", []):
        high = r.get("high")
        if not isinstance(high, int | float):
            continue
        valid = dt.date.fromisoformat(r["valid"])
        issued = product_issued_at(r["product"])
        rows.append(
            {
                "date": valid,
                "tmax_f_cli": round(high),
                "cli_issued_at": issued,
                "cli_report_type": classify_report(valid, issued, city.lst_utc_offset_hours),
                "cli_product": r["product"],
            }
        )
    return rows


def fetch_cli(cfg: Config, city: City, start: dt.date, end: dt.date) -> pl.DataFrame:
    client = CachedClient(cfg, "iem_cli", cfg.iem.requests_per_second)
    rows: list[dict[str, Any]] = []
    this_year = dt.datetime.now(dt.UTC).year
    for year in range(start.year, end.year + 1):
        raw = client.get_json(
            f"{cfg.iem.base_url}/json/cli.py",
            {"station": city.station_icao, "year": year},
            partition=f"{city.station_icao}/{year}",
            refresh=year >= this_year - 0,
        )
        rows.extend(parse_cli_json(raw, city))
    client.close()
    df = pl.DataFrame(rows, infer_schema_length=None)
    return df.filter(pl.col("date").is_between(start, end)).unique("date", keep="last").sort("date")


def fetch_cli_issuances(cfg: Config, city: City, date: dt.date) -> list[dict[str, Any]]:
    """All CLI products issued for ``date`` (same day and the two following days)."""
    client = CachedClient(cfg, "iem_afos", cfg.iem.requests_per_second)
    out: list[dict[str, Any]] = []
    for offset in range(3):
        d = date + dt.timedelta(days=offset)
        raw = client.get_json(
            f"{cfg.iem.base_url}/api/1/nws/afos/list.json",
            {"pil": city.cli_pil, "date": d.isoformat()},
            partition=f"{city.cli_pil}/{d.year}",
        )
        out.extend(raw.get("data") or [])
    client.close()
    return out
