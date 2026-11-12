"""NWS station MOS guidance (GFS MAV, NAM MET) and NBM text (NBS) from the IEM archive.

For a valid local date D the daytime maximum is the ``n_x`` (GFS/NAM) or ``txn`` (NBS) value
on the row whose forecast time is 00Z on D+1. NBS also carries ``tsd``, the NBM temperature
standard deviation, which we keep as a published measure of forecast spread.

MOS max temperature is a *daytime* (roughly 7 AM-7 PM LST) maximum, not the midnight-to-midnight
climate-day maximum; the post-processing models learn the resulting bias.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from typing import Any

import polars as pl

from kwe.config import City, Config
from kwe.ingest.http import CachedClient

MODELS = {"GFS": "mos_gfs", "NAM": "mos_nam", "NBS": "mos_nbs"}


def _num(v: str | None) -> float | None:
    if v is None or v == "" or v == "None":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def parse_mos_csv(
    text: str, model: str, city_id: str, latency_hours: float, retrieved_at: dt.datetime
) -> list[dict[str, Any]]:
    by_run: dict[str, list[dict[str, str]]] = {}
    for rec in csv.DictReader(io.StringIO(text)):
        if rec.get("runtime"):
            by_run.setdefault(rec["runtime"], []).append(rec)
    rows: list[dict[str, Any]] = []
    for runtime, recs in by_run.items():
        cycle = dt.datetime.strptime(runtime[:16], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
        spreads: dict[dt.date, list[float]] = {}
        for rec in recs:
            ft = dt.datetime.strptime(rec["ftime"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
            sd = _num(rec.get("tsd"))
            # Afternoon hours (18Z-00Z) of the day whose max is reported at 00Z next day.
            if sd is not None and ft.hour in (18, 21, 0):
                d = (ft - dt.timedelta(hours=1)).date()
                spreads.setdefault(d, []).append(sd)
        for rec in recs:
            ft = dt.datetime.strptime(rec["ftime"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
            if ft.hour != 0:
                continue
            tmax = _num(rec.get("txn")) if model == "NBS" else _num(rec.get("n_x"))
            if tmax is None or not -80 <= tmax <= 140:
                continue
            valid = (ft - dt.timedelta(days=1)).date()
            sds = spreads.get(valid)
            rows.append(
                {
                    "source": "iem_mos",
                    "model": MODELS[model],
                    "member": 0,
                    "city": city_id,
                    "cycle_time": cycle,
                    "available_at": cycle + dt.timedelta(hours=latency_hours),
                    "valid_date": valid,
                    "lead_hours": (ft - cycle).total_seconds() / 3600.0,
                    "tmax_f": tmax,
                    "spread_f": sum(sds) / len(sds) if sds else None,
                    "retrieved_at": retrieved_at,
                }
            )
    return rows


def fetch_mos(cfg: Config, city_id: str, city: City, start: dt.date, end: dt.date) -> pl.DataFrame:
    client = CachedClient(cfg, "iem_mos", cfg.iem.requests_per_second)
    lat = cfg.latency_hours
    latency = {"GFS": lat.mos_gfs, "NAM": lat.mos_nam, "NBS": lat.mos_nbs}
    now = dt.datetime.now(dt.UTC)
    rows: list[dict[str, Any]] = []
    for model in MODELS:
        y, m = start.year, start.month
        while dt.date(y, m, 1) <= end:
            ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
            text = client.get_text(
                f"{cfg.iem.base_url}/cgi-bin/request/mos.py",
                {
                    "station": city.station_icao,
                    "model": model,
                    "sts": f"{y}-{m:02d}-01T00:00Z",
                    "ets": f"{ny}-{nm:02d}-01T00:00Z",
                    "format": "csv",
                },
                partition=f"{city.station_icao}/{model}/{y}",
                refresh=dt.date(ny, nm, 1) > now.date(),
            )
            rows.extend(parse_mos_csv(text, model, city_id, latency[model], now))
            y, m = ny, nm
    client.close()
    df = pl.DataFrame(rows, infer_schema_length=None)
    return df.unique(
        ["source", "model", "member", "city", "cycle_time", "valid_date"], keep="last"
    ).sort("cycle_time")
