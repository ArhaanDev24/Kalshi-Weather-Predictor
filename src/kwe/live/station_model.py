"""Station model for Polymarket temperature markets, built on the markets' own settlement rule.

Polymarket's daily highest/lowest temperature markets (since late October 2026) settle on the
**routine METAR reports** of one airport: the hourly temperature remark ``Tsnnnsnnn`` in tenths
of a degree Celsius (or, without it, the whole-degree body group), SPECI reports excluded, over
the station's local calendar day, converted to the market's unit and rounded half up. This
module reproduces that number from the IEM METAR archive and forecasts it:

* **Inputs.** Hourly 2 m temperature from four global models (Open-Meteo): for history, the
  forecast issued one or two days earlier (Previous Runs API, point in time); live, the latest
  run. The day's extreme of each model's hourly series, averaged over models.
* **Calibration.** Per station, kind (high/low) and lead: bias and spread of the observed
  settlement value minus that average over the trailing ``TRAIN_DAYS`` resolved days.
* **Distribution.** Normal in the market's unit, discretised to whole degrees with half-up
  rounding; on the day itself, conditioned on the extreme already observed (the high cannot end
  below it, the low cannot end above it).

Nothing here is fitted on market prices. The frozen strategy's blend with the market is applied
on top, unchanged.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.ingest.http import CachedClient
from kwe.models.pmf import Pmf

MODELS = ("gfs_seamless", "ecmwf_ifs025", "icon_seamless", "gem_seamless")
TRAIN_DAYS = 60
MIN_TRAIN = 20
SIGMA_FLOOR = {"C": 0.6, "F": 1.1}
OBS_LATENCY = dt.timedelta(minutes=10)
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_TGROUP = re.compile(r"\sT([01])(\d{3})([01])(\d{3})\b")
_BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?\s")


class ForecastUnavailable(RuntimeError):
    """The forecast service refused or failed (e.g. its free daily limit is used up)."""


# --------------------------------------------------------------------------- settlement value
def metar_temp_c(metar: str) -> float | None:
    """Temperature of one report, per the market rules: T-group tenths, else body whole degrees."""
    m = _TGROUP.search(" " + metar + " ")
    if m:
        v = int(m.group(2)) / 10.0
        return -v if m.group(1) == "1" else v
    b = _BODY.search(" " + metar.split(" RMK")[0] + " ")
    if b:
        t = b.group(1)
        return -float(t[1:]) if t.startswith("M") else float(t)
    return None


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5)


def to_unit(c: float, unit: str) -> float:
    return c * 9.0 / 5.0 + 32.0 if unit == "F" else c


def settle_value(c: float, unit: str) -> int:
    """The whole-degree value a reading in Celsius settles to in ``unit``."""
    return round_half_up(round(to_unit(c, unit), 6))


def parse_iem_metar_csv(text: str) -> list[tuple[dt.datetime, float]]:
    """(UTC time, °C) for every routine report with a temperature."""
    out: list[tuple[dt.datetime, float]] = []
    for line in text.splitlines():
        if not line or line.startswith(("station", "#")):
            continue
        parts = line.split(",", 2)
        if len(parts) < 3:
            continue
        metar = parts[2].strip()
        if metar.startswith("SPECI"):
            continue
        t = metar_temp_c(metar)
        if t is None:
            continue
        ts = dt.datetime.strptime(parts[1], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
        out.append((ts, t))
    return out


def fetch_metar(cfg: Config, icao: str, start: dt.date, end: dt.date) -> pl.DataFrame:
    """Routine METAR temperatures (°C) for ``icao`` between two UTC dates (IEM archive)."""
    client = CachedClient(cfg, "iem_metar", cfg.iem.requests_per_second)
    rows: list[tuple[dt.datetime, float]] = []
    today = dt.datetime.now(dt.UTC).date()
    y, m = start.year, start.month
    while dt.date(y, m, 1) <= end:
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        params = (
            f"station={icao}&data=metar&year1={y}&month1={m}&day1=1&year2={ny}&month2={nm}"
            "&day2=1&tz=Etc/UTC&format=onlycomma&latlon=no&missing=empty&trace=empty"
            "&direct=no&report_type=3"
        )
        text = client.get_text(
            f"{cfg.iem.base_url}/cgi-bin/request/asos.py?{params}",
            partition=f"{icao}/{y}",
            refresh=dt.date(ny, nm, 1) > today - dt.timedelta(days=2),
        )
        rows += parse_iem_metar_csv(text)
        y, m = ny, nm
    client.close()
    return (
        pl.DataFrame(
            rows, schema={"ts": pl.Datetime("us", "UTC"), "temp_c": pl.Float64}, orient="row"
        )
        .unique("ts", keep="last")
        .sort("ts")
    )


def daily_extremes(obs: pl.DataFrame, tz: str) -> pl.DataFrame:
    """Per local date: highest and lowest qualifying reading (°C) and the report count."""
    return (
        obs.with_columns(date=pl.col("ts").dt.convert_time_zone(tz).dt.date())
        .group_by("date")
        .agg(max_c=pl.col("temp_c").max(), min_c=pl.col("temp_c").min(), n=pl.len())
        .sort("date")
    )


def observed_so_far(
    obs: pl.DataFrame, tz: str, date: dt.date, at: dt.datetime
) -> tuple[float | None, float | None]:
    """Highest and lowest reading of local ``date`` public by ``at`` (°C)."""
    at = at.astimezone(dt.UTC)
    seen = obs.filter(pl.col("ts") <= at - OBS_LATENCY).with_columns(
        d=pl.col("ts").dt.convert_time_zone(tz).dt.date()
    )
    day = seen.filter(pl.col("d") == date)
    if day.is_empty():
        return None, None
    return float(day["temp_c"].max()), float(day["temp_c"].min())  # type: ignore[arg-type]


# --------------------------------------------------------------------------- forecasts
def _hourly_to_daily(hourly: dict[str, Any], key: str) -> dict[dt.date, tuple[float, float]]:
    """{local date: (max °C, min °C)} of one hourly series (complete days only)."""
    times = [dt.datetime.fromisoformat(t) for t in hourly.get("time", [])]
    by_day: dict[dt.date, list[float]] = {}
    for t, v in zip(times, hourly.get(key) or [], strict=False):
        if v is not None:
            by_day.setdefault(t.date(), []).append(float(v))
    return {d: (max(vs), min(vs)) for d, vs in by_day.items() if len(vs) >= 20}


def _get(client: CachedClient, url: str, params: dict[str, Any], **kw: Any) -> dict[str, Any]:
    try:
        d: dict[str, Any] = client.get_json(url, params, **kw)
    except Exception as exc:
        raise ForecastUnavailable(f"Open-Meteo: {exc}") from exc
    if d.get("error"):
        raise ForecastUnavailable(f"Open-Meteo: {d.get('reason')}")
    return d


def fetch_forecast_history(
    cfg: Config, lat: float, lon: float, tz: str, start: dt.date, end: dt.date
) -> pl.DataFrame:
    """Point-in-time forecasts of each day's extremes, issued one and two days earlier.

    One request per model; cached for the day (history does not change once past).
    """
    client = CachedClient(cfg, "om_station", cfg.openmeteo.requests_per_second)
    rows = []
    try:
        for model in MODELS:
            d = _get(
                client,
                cfg.openmeteo.previous_runs_url,
                {
                    "latitude": round(lat, 4),
                    "longitude": round(lon, 4),
                    "hourly": "temperature_2m_previous_day1,temperature_2m_previous_day2",
                    "models": model,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                    "timezone": tz,
                },
                partition=f"{lat:.2f}_{lon:.2f}/{end.isoformat()}",
            )
            for lead in (1, 2):
                for date, (mx, mn) in _hourly_to_daily(
                    d["hourly"], f"temperature_2m_previous_day{lead}"
                ).items():
                    rows.append((date, lead, model, mx, mn))
    finally:
        client.close()
    return pl.DataFrame(
        rows,
        schema={
            "date": pl.Date,
            "lead": pl.Int32,
            "model": pl.String,
            "fmax_c": pl.Float64,
            "fmin_c": pl.Float64,
        },
        orient="row",
    )


def fetch_forecast_now(cfg: Config, lat: float, lon: float, tz: str) -> pl.DataFrame:
    """Latest forecast of today's and the next two days' extremes per model (never cached)."""
    client = CachedClient(cfg, "om_station_live", cfg.openmeteo.requests_per_second)
    rows = []
    try:
        for model in MODELS:
            d = _get(
                client,
                FORECAST_URL,
                {
                    "latitude": round(lat, 4),
                    "longitude": round(lon, 4),
                    "hourly": "temperature_2m",
                    "models": model,
                    "forecast_days": 3,
                    "timezone": tz,
                },
                partition="live",
                cache=False,
            )
            for date, (mx, mn) in _hourly_to_daily(d["hourly"], "temperature_2m").items():
                rows.append((date, model, mx, mn))
    finally:
        client.close()
    return pl.DataFrame(
        rows,
        schema={"date": pl.Date, "model": pl.String, "fmax_c": pl.Float64, "fmin_c": pl.Float64},
        orient="row",
    )


# --------------------------------------------------------------------------- model
@dataclass
class Calibration:
    bias: float  # mean (observed - forecast) in the market's unit
    sigma: float
    n: int


def calibrate(
    extremes: pl.DataFrame,
    history: pl.DataFrame,
    *,
    kind: str,
    unit: str,
    lead: int,
    before: dt.date,
    train_days: int = TRAIN_DAYS,
) -> Calibration | None:
    """Bias and spread over the ``train_days`` resolved days strictly before ``before``."""
    col_f, col_o = ("fmax_c", "max_c") if kind == "high" else ("fmin_c", "min_c")
    ens = (
        history.filter(pl.col("lead") == lead)
        .group_by("date")
        .agg(f=pl.col(col_f).mean(), k=pl.len())
        .filter(pl.col("k") >= 2)
    )
    j = (
        ens.join(extremes.filter(pl.col("n") >= 12), on="date")
        .filter(
            (pl.col("date") < before) & (pl.col("date") >= before - dt.timedelta(days=train_days))
        )
        .sort("date")
    )
    if j.height < MIN_TRAIN:
        return None
    f = np.array([to_unit(x, unit) for x in j["f"].to_list()])
    o = np.array([settle_value(x, unit) for x in j[col_o].to_list()], dtype=float)
    err = o - f
    bias = float(err.mean())
    sigma = max(float(np.sqrt(((err - bias) ** 2).mean())), SIGMA_FLOOR[unit])
    return Calibration(bias, sigma, j.height)


def _phi(x: np.ndarray) -> np.ndarray:
    from scipy.stats import norm

    out: np.ndarray = norm.cdf(x)
    return out


def predict_pmf(
    forecast_c: float,
    cal: Calibration,
    *,
    kind: str,
    unit: str,
    observed_c: float | None = None,
) -> Pmf:
    """Distribution of the settlement value (whole degrees in ``unit``)."""
    mu = to_unit(forecast_c, unit) + cal.bias
    sd = cal.sigma
    lo = math.floor(mu - 6 * sd) - 1
    hi = math.ceil(mu + 6 * sd) + 1
    if observed_c is not None:
        seen = settle_value(observed_c, unit)
        lo, hi = min(lo, seen), max(hi, seen)
    k = np.arange(lo, hi + 1, dtype=float)
    # Settlement value k <=> true reading in [k - 0.5, k + 0.5) after half-up rounding.
    p = _phi((k + 0.5 - mu) / sd) - _phi((k - 0.5 - mu) / sd)
    if observed_c is not None:
        seen = settle_value(observed_c, unit)
        if kind == "high":
            p[k < seen] = 0.0
        else:
            p[k > seen] = 0.0
        if p.sum() <= 0:
            p = (k == seen).astype(float)
    p = p / p.sum()
    return Pmf(int(lo), p)


def ensemble_mean(
    fc: pl.DataFrame, date: dt.date, kind: str, lead: int | None = None
) -> float | None:
    col = "fmax_c" if kind == "high" else "fmin_c"
    f = fc.filter(pl.col("date") == date)
    if lead is not None and "lead" in f.columns:
        f = f.filter(pl.col("lead") == lead)
    if f.height < 2:
        return None
    return float(f[col].mean())  # type: ignore[arg-type]


def lead_for(decision_local: dt.datetime, date: dt.date) -> int:
    """Calibration lead for a decision: two days for the day before, one day on the day."""
    return 2 if decision_local.date() < date else 1


def local_now(tz: str, at: dt.datetime | None = None) -> dt.datetime:
    return (at or dt.datetime.now(dt.UTC)).astimezone(ZoneInfo(tz))


def _f(x: Any) -> float:
    return float(x)
