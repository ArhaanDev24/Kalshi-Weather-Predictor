"""Open-Meteo forecasts.

**Previous Runs API** (historical, point-in-time by lead offset). For each valid hour ``h`` the
variable ``temperature_2m_previous_dayN`` is the forecast for ``h`` from a model run initialised
at least ``24 * N`` hours before ``h``. There is no explicit cycle time, so the point-in-time
layer treats the run as initialised at exactly ``h - 24N`` (the latest it can be) and adds the
configured publication latency. ``N = 0`` (the spliced best-match series) is never used.

**Ensemble API** only serves roughly the last three months (measured on 2026-11-11: earliest
``start_date`` accepted was 2026-08-10), so it cannot support the backtest. It is archived for
the coverage table and for future work.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import polars as pl

from kwe.config import City, Config
from kwe.ingest.http import CachedClient

HOURLY_SCHEMA: dict[str, Any] = {
    "model": pl.String,
    "city": pl.String,
    "valid_ts": pl.Datetime("us", "UTC"),
    "offset_days": pl.Int32,
    "temp_f": pl.Float64,
}


def parse_previous_runs(raw: dict[str, Any], city_id: str, models: list[str]) -> pl.DataFrame:
    hourly = raw.get("hourly") or {}
    times = [dt.datetime.fromisoformat(t).replace(tzinfo=dt.UTC) for t in hourly.get("time", [])]
    frames = []
    for key, values in hourly.items():
        if key == "time" or not key.startswith("temperature_2m"):
            continue
        rest = key[len("temperature_2m") :]
        offset = 0
        if rest.startswith("_previous_day"):
            digits = ""
            for ch in rest[len("_previous_day") :]:
                if not ch.isdigit():
                    break
                digits += ch
            offset = int(digits)
            rest = rest[len("_previous_day") + len(digits) :]
        model = rest.lstrip("_") or (models[0] if len(models) == 1 else "")
        if model not in models or offset == 0:
            continue
        frames.append(
            pl.DataFrame(
                {"valid_ts": times, "temp_f": values},
                schema={"valid_ts": pl.Datetime("us", "UTC"), "temp_f": pl.Float64},
            ).with_columns(
                model=pl.lit(model), city=pl.lit(city_id), offset_days=pl.lit(offset, pl.Int32)
            )
        )
    if not frames:
        return pl.DataFrame(schema=HOURLY_SCHEMA)
    return pl.concat(frames).drop_nulls("temp_f").select(list(HOURLY_SCHEMA))


def fetch_previous_runs(
    cfg: Config, city_id: str, city: City, start: dt.date, end: dt.date
) -> pl.DataFrame:
    om = cfg.openmeteo
    client = CachedClient(cfg, "openmeteo_prev", om.requests_per_second)
    variables = ",".join(
        f"temperature_2m_previous_day{n}" for n in range(1, om.max_previous_days + 1)
    )
    today = dt.datetime.now(dt.UTC).date()
    frames = []
    for model in om.models:
        d = start
        while d <= end:
            e = min(d + dt.timedelta(days=om.chunk_days - 1), end + dt.timedelta(days=1))
            raw = client.get_json(
                om.previous_runs_url,
                {
                    "latitude": city.latitude,
                    "longitude": city.longitude,
                    "hourly": variables,
                    "models": model,
                    "start_date": d.isoformat(),
                    "end_date": e.isoformat(),
                    "temperature_unit": "fahrenheit",
                    "timezone": "GMT",
                },
                partition=f"{city_id}/{model}/{d.year}",
                refresh=e >= today - dt.timedelta(days=4),
            )
            frames.append(parse_previous_runs(raw, city_id, [model]))
            d = e + dt.timedelta(days=1)
    client.close()
    out = pl.concat(frames) if frames else pl.DataFrame(schema=HOURLY_SCHEMA)
    return out.unique(["model", "city", "valid_ts", "offset_days"], keep="last").sort(
        ["model", "valid_ts", "offset_days"]
    )


def fetch_ensemble_recent(cfg: Config, city_id: str, city: City) -> pl.DataFrame:
    """Hourly ensemble members for the window the Ensemble API still serves (~92 days)."""
    om = cfg.openmeteo
    client = CachedClient(cfg, "openmeteo_ens", om.requests_per_second)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d")
    frames = []
    for model in om.ensemble_models:
        raw = client.get_json(
            om.ensemble_url,
            {
                "latitude": city.latitude,
                "longitude": city.longitude,
                "hourly": "temperature_2m",
                "models": model,
                "past_days": 92,
                "forecast_days": 3,
                "temperature_unit": "fahrenheit",
                "timezone": "GMT",
                "_retrieved": stamp,
            },
            partition=f"{city_id}/{model}",
        )
        hourly = raw.get("hourly") or {}
        times = [
            dt.datetime.fromisoformat(t).replace(tzinfo=dt.UTC) for t in hourly.get("time", [])
        ]
        for key, values in hourly.items():
            if not key.startswith("temperature_2m"):
                continue
            member = int(key.rsplit("member", 1)[1]) if "member" in key else 0
            frames.append(
                pl.DataFrame(
                    {"valid_ts": times, "temp_f": values},
                    schema={"valid_ts": pl.Datetime("us", "UTC"), "temp_f": pl.Float64},
                ).with_columns(
                    model=pl.lit(model), city=pl.lit(city_id), member=pl.lit(member, pl.Int32)
                )
            )
    client.close()
    if not frames:
        return pl.DataFrame()
    return pl.concat(frames).drop_nulls("temp_f")
