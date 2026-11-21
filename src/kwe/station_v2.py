"""Station model v2 for Polymarket temperature markets (DECISIONS D-039).

Changes from v1 (``kwe.live.station_model``), each fixed before development:

1. **Skill weights.** Weather models are weighted by inverse mean squared error of the day's
   extreme over the trailing 60 resolved days (per station, kind and lead).
2. **Empirical residuals.** The settlement value is the weighted forecast plus a residual drawn
   from the trailing 60 days, kernel-smoothed (bandwidth 0.5 of the unit), mixed 1% with a wide
   normal so no outcome is impossible.
3. **Same-day nowcast.** On the day itself: the latest report's anomaly to the weighted hourly
   forecast, decaying with a 6-hour e-folding time over the remaining hours; the final value is
   the extreme already reported or the adjusted remaining path plus a residual from the same
   decision time over the trailing 60 days, whichever is more extreme.

Everything is point in time: residuals come from days strictly before the decision date;
reports count only once public (10 minutes); forecasts are those issued one (on the day) or two
(the day before) days ahead. ``evaluate`` scores variants on weather outcomes only.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import math
from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import polars as pl

from kwe.config import ROOT, Config
from kwe.ingest.http import CachedClient
from kwe.live import station_model as sm
from kwe.log import get_logger
from kwe.models.pmf import Pmf

log = get_logger(__name__)

TRAIN_DAYS = 60
MIN_TRAIN = 20
TAU_HOURS = 6.0
BANDWIDTH = 0.5  # of the unit
TAIL_WEIGHT = 0.01
TAIL_SD = {"C": 4.0, "F": 7.0}
N_KERNEL = 8
VARIANTS = ("v1", "weights", "weights+resid", "weights+resid+nowcast")
CHOSEN = "weights+resid+nowcast"  # set from the development scores (D-039)


# --------------------------------------------------------------------------- data
# D-041: models added to the original four (Open-Meteo Previous Runs, global coverage).
EXTRA_MODELS = (
    "ecmwf_aifs025",
    "gfs_graphcast025",
    "jma_seamless",
    "ukmo_seamless",
    "meteofrance_seamless",
    "kma_seamless",
)
MODEL_SETS = {"base4": tuple(sm.MODELS), "extended": tuple(sm.MODELS) + EXTRA_MODELS}
CHOSEN_MODELS = "extended"  # set from the D-041 development scores
LIVE_MIN_WEIGHT = 0.05  # live: only fetch models carrying at least this skill weight


def _columns(h: dict[str, Any], var: str, models: tuple[str, ...]) -> dict[str, list[Any]]:
    """Per-model value lists of one hourly variable (Open-Meteo suffixes them when several)."""
    if len(models) == 1:
        return {models[0]: h.get(var) or []}
    return {m: h.get(f"{var}_{m}") or [] for m in models}


def fetch_hourly_history(
    cfg: Config,
    lat: float,
    lon: float,
    tz: str,
    start: dt.date,
    end: dt.date,
    models: tuple[str, ...] | None = None,
    *,
    combined: bool = False,
) -> pl.DataFrame:
    """Hourly 2 m temperature forecasts issued one and two days ahead, per model (local time).

    A model the service cannot provide for this place or period is skipped (logged); a daily
    request limit stops the whole fetch, since every later model would fail the same way.
    ``combined`` asks for every model in one request (live use: one call instead of ten).
    """
    client = CachedClient(cfg, "om_station_hourly", cfg.openmeteo.requests_per_second)
    wanted = tuple(models or MODEL_SETS[CHOSEN_MODELS])
    groups: list[tuple[str, ...]] = [wanted] if combined else [(m,) for m in wanted]
    frames = []
    try:
        while groups:
            group = groups.pop(0)
            try:
                d = sm._get(
                    client,
                    cfg.openmeteo.previous_runs_url,
                    {
                        "latitude": round(lat, 4),
                        "longitude": round(lon, 4),
                        "hourly": "temperature_2m_previous_day1,temperature_2m_previous_day2",
                        "models": ",".join(group),
                        "start_date": start.isoformat(),
                        "end_date": end.isoformat(),
                        "timezone": tz,
                    },
                    partition=f"{lat:.2f}_{lon:.2f}/{start}_{end}",
                )
            except sm.ForecastUnavailable as exc:
                if "limit" in str(exc).lower():
                    raise
                if len(group) > 1:  # one model the service lacks: ask for each separately
                    groups = [(m,) for m in group] + groups
                    continue
                log.info("station_v2.model_skipped", model=group[0], error=str(exc)[:120])
                continue
            h = d.get("hourly") or {}
            times = [dt.datetime.fromisoformat(t) for t in h.get("time", [])]
            for lead in (1, 2):
                for model, vals in _columns(h, f"temperature_2m_previous_day{lead}", group).items():
                    if not any(v is not None for v in vals):
                        continue
                    frames.append(
                        pl.DataFrame(
                            {"local": times, "temp_c": vals},
                            schema={"local": pl.Datetime("us"), "temp_c": pl.Float64},
                            strict=False,
                        ).with_columns(model=pl.lit(model), lead=pl.lit(lead, pl.Int32))
                    )
    finally:
        client.close()
    if not frames:
        raise sm.ForecastUnavailable("no model returned a forecast history")
    return (
        pl.concat(frames)
        .drop_nulls("temp_c")
        .with_columns(date=pl.col("local").dt.date(), hour=pl.col("local").dt.hour())
    )


BLOCK_DAYS = 14  # Open-Meteo counts a request of up to two weeks as one call


def fetch_hourly_history_live(
    cfg: Config, lat: float, lon: float, tz: str, start: dt.date, end: dt.date
) -> pl.DataFrame:
    """``fetch_hourly_history`` in fixed two-week blocks, all models per request.

    Blocks are aligned to the calendar, so a finished block has the same request every day
    and comes from the disk cache: after the first start only the latest block is fetched.
    """
    first = dt.date.fromordinal(start.toordinal() - start.toordinal() % BLOCK_DAYS)
    frames = []
    b = first
    while b <= end:
        e = min(b + dt.timedelta(days=BLOCK_DAYS - 1), end)
        try:
            frames.append(fetch_hourly_history(cfg, lat, lon, tz, b, e, combined=True))
        except sm.ForecastUnavailable as exc:
            limited = "limit" in str(exc).lower()
            if limited and not frames:
                raise
            if limited:  # older blocks came from the cache: use them, retry the rest later
                log.info("station_v2.history_partial", block=str(b), error=str(exc)[:80])
                break
        b += dt.timedelta(days=BLOCK_DAYS)
    if not frames:
        raise sm.ForecastUnavailable("no model returned a forecast history")
    out = pl.concat(frames)
    return out.filter((pl.col("date") >= start) & (pl.col("date") <= end))


@dataclass
class StationData:
    icao: str
    tz: str
    obs: pl.DataFrame  # ts (UTC), temp_c
    hourly: pl.DataFrame  # local, date, hour, model, lead, temp_c
    extremes: pl.DataFrame  # date, max_c, min_c, n
    daily_fc: pl.DataFrame  # date, model, lead, fmax_c, fmin_c
    # Fast lookups
    paths: dict[tuple[dt.date, int], dict[str, np.ndarray]]  # (date, lead) -> model -> 24 h
    obs_by_day: dict[dt.date, tuple[np.ndarray, np.ndarray, np.ndarray]]  # ts_s, temp, local hour


def build(icao: str, tz: str, obs: pl.DataFrame, hourly: pl.DataFrame) -> StationData:
    daily = (
        hourly.group_by("date", "model", "lead")
        .agg(fmax_c=pl.col("temp_c").max(), fmin_c=pl.col("temp_c").min(), k=pl.len())
        .filter(pl.col("k") >= 20)
        .drop("k")
    )
    paths: dict[tuple[dt.date, int], dict[str, np.ndarray]] = {}
    for (date, lead, model), g in hourly.group_by(["date", "lead", "model"]):
        arr = np.full(24, np.nan)
        arr[g["hour"].to_numpy()] = g["temp_c"].to_numpy()
        paths.setdefault((date, lead), {})[model] = arr
    o = obs.with_columns(local=pl.col("ts").dt.convert_time_zone(tz)).with_columns(
        d=pl.col("local").dt.date(), h=pl.col("local").dt.hour(), s=pl.col("ts").dt.epoch("s")
    )
    obs_by_day = {
        d: (g["s"].to_numpy(), g["temp_c"].to_numpy(), g["h"].to_numpy())
        for (d,), g in o.sort("ts").group_by(["d"])
    }
    return StationData(icao, tz, obs, hourly, sm.daily_extremes(obs, tz), daily, paths, obs_by_day)


# --------------------------------------------------------------------------- components
def model_weights(
    sd: StationData, kind: str, lead: int, before: dt.date, skill: bool
) -> dict[str, float]:
    """Inverse-MSE weights of each weather model over the trailing window (equal if not skill)."""
    col, oc = ("fmax_c", "max_c") if kind == "high" else ("fmin_c", "min_c")
    j = (
        sd.daily_fc.filter(
            (pl.col("lead") == lead)
            & (pl.col("date") < before)
            & (pl.col("date") >= before - dt.timedelta(days=TRAIN_DAYS))
        )
        .join(sd.extremes.filter(pl.col("n") >= 12), on="date")
        .with_columns(e2=(pl.col(col) - pl.col(oc)) ** 2)
        .group_by("model")
        .agg(mse=pl.col("e2").mean(), k=pl.len())
        .filter(pl.col("k") >= MIN_TRAIN)
    )
    if j.is_empty():
        return {}
    if not skill:
        return {m: 1.0 / j.height for m in j["model"].to_list()}
    inv = {
        m: 1.0 / max(v, 0.05) for m, v in zip(j["model"].to_list(), j["mse"].to_list(), strict=True)
    }
    s = sum(inv.values())
    return {m: v / s for m, v in inv.items()}


def weighted_daily(sd: StationData, kind: str, lead: int, w: dict[str, float]) -> pl.DataFrame:
    """date -> weighted forecast of the day's extreme (°C), requiring at least two models."""
    col = "fmax_c" if kind == "high" else "fmin_c"
    f = sd.daily_fc.filter((pl.col("lead") == lead) & pl.col("model").is_in(list(w)))
    f = f.with_columns(w=pl.col("model").replace_strict(w, default=0.0))
    return (
        f.group_by("date")
        .agg(f=(pl.col(col) * pl.col("w")).sum() / pl.col("w").sum(), k=pl.len())
        .filter(pl.col("k") >= 2)
        .select("date", "f")
    )


def weighted_hourly(
    sd: StationData, date: dt.date, lead: int, w: dict[str, float]
) -> dict[int, float]:
    """hour -> weighted hourly forecast (°C) for one local date."""
    ms = {m: a for m, a in sd.paths.get((date, lead), {}).items() if m in w}
    if len(ms) < 2:
        return {}
    num = np.zeros(24)
    den = np.zeros(24)
    for m, arr in ms.items():
        ok = ~np.isnan(arr)
        num[ok] += w[m] * arr[ok]
        den[ok] += w[m]
    return {h: float(num[h] / den[h]) for h in range(24) if den[h] > 0}


def settle_pmf(
    values_c: np.ndarray, weights: np.ndarray, unit: str, center_c: float, spread_u: float
) -> Pmf:
    """Distribution of the whole-degree settlement value from weighted sample readings (°C)."""
    vals_u = values_c * 9.0 / 5.0 + 32.0 if unit == "F" else values_c
    k = np.floor(vals_u + 0.5).astype(int)
    lo, hi = int(k.min()) - 6, int(k.max()) + 6
    cu = sm.to_unit(center_c, unit)
    lo, hi = min(lo, math.floor(cu - 4 * TAIL_SD[unit])), max(hi, math.ceil(cu + 4 * TAIL_SD[unit]))
    p = np.zeros(hi - lo + 1)
    np.add.at(p, k - lo, weights)
    p = p / p.sum()
    grid = np.arange(lo, hi + 1, dtype=float)
    tail = sm._phi((grid + 0.5 - cu) / TAIL_SD[unit]) - sm._phi((grid - 0.5 - cu) / TAIL_SD[unit])
    tail = tail / tail.sum()
    out = (1 - TAIL_WEIGHT) * p + TAIL_WEIGHT * tail
    _ = spread_u
    return Pmf(lo, out / out.sum())


def _kernel_samples(
    center: float, resid: np.ndarray, unit: str, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Kernel-smoothed residual samples around ``center`` (°C)."""
    bw_c = BANDWIDTH * (5.0 / 9.0 if unit == "F" else 1.0)
    base = np.repeat(center + resid, N_KERNEL)
    vals = base + rng.normal(0.0, bw_c, base.size)
    return vals, np.full(vals.size, 1.0 / vals.size)


# --------------------------------------------------------------------------- prediction
@dataclass
class Prediction:
    pmf: Pmf
    center_c: float
    observed_c: float | None
    method: str


class Predictor:
    """Point-in-time predictions for one station, with per-day caches of the calibration."""

    def __init__(self, sd: StationData, variant: str, seed: int = 20261120) -> None:
        self.sd = sd
        self.variant = variant
        self.skill = variant != "v1"
        self.resid = variant in ("weights+resid", "weights+resid+nowcast")
        self.nowcast = variant == "weights+resid+nowcast"
        self.rng = np.random.default_rng(seed)
        self._cache: dict[tuple[Any, ...], Any] = {}

    # daily residuals (observed - weighted forecast), trailing window before ``before``
    def _daily_resid(
        self, kind: str, lead: int, before: dt.date
    ) -> tuple[dict[str, float], np.ndarray] | None:
        key = ("d", kind, lead, before)
        if key in self._cache:
            return self._cache[key]  # type: ignore[no-any-return]
        w = model_weights(self.sd, kind, lead, before, self.skill)
        out = None
        if w:
            oc = "max_c" if kind == "high" else "min_c"
            j = (
                weighted_daily(self.sd, kind, lead, w)
                .join(self.sd.extremes.filter(pl.col("n") >= 12), on="date")
                .filter(
                    (pl.col("date") < before)
                    & (pl.col("date") >= before - dt.timedelta(days=TRAIN_DAYS))
                )
            )
            if j.height >= MIN_TRAIN:
                out = (w, (j[oc] - j["f"]).to_numpy())
        self._cache[key] = out
        return out

    def _weights(self, kind: str, lead: int, before: dt.date) -> dict[str, float]:
        key = ("w", kind, lead, before)
        if key not in self._cache:
            self._cache[key] = model_weights(self.sd, kind, lead, before, self.skill)
        return self._cache[key]  # type: ignore[no-any-return]

    def _nowcast_value(
        self, kind: str, date: dt.date, at: dt.datetime
    ) -> tuple[float, float | None] | None:
        """(adjusted remaining-path extreme, extreme seen) at ``at`` on local ``date``.

        Weights are those available before ``date`` (point in time), so a day's nowcast does not
        depend on when it is used and can be cached.
        """
        key = ("nv", kind, date, at)
        if key in self._cache:
            return self._cache[key]  # type: ignore[no-any-return]
        w = self._weights(kind, 1, date)
        path = weighted_hourly(self.sd, date, 1, w) if w else {}
        out: tuple[float, float | None] | None = None
        if len(path) >= 20:
            local_now = at.astimezone(ZoneInfo(self.sd.tz))
            cut = (at - sm.OBS_LATENCY).timestamp()
            ts, temps, hours = self.sd.obs_by_day.get(
                date, (np.array([]), np.array([]), np.array([]))
            )
            m = ts <= cut
            if m.any():
                seen_t = temps[m]
                ext = float(seen_t.max() if kind == "high" else seen_t.min())
                last_h = int(hours[m][-1])
                fc_last = path.get(last_h)
                anomaly = 0.0 if fc_last is None else float(seen_t[-1]) - fc_last
            else:
                ext, last_h, anomaly = None, local_now.hour, 0.0
            adj = [
                path[h] + anomaly * math.exp(-(h - last_h) / TAU_HOURS)
                for h in path
                if h > local_now.hour
            ]
            rest = (max(adj) if kind == "high" else min(adj)) if adj else ext
            if rest is not None:
                out = (rest, ext)
        self._cache[key] = out
        return out

    def _nowcast_resid(
        self, kind: str, slot: str, before: dt.date, times: dict[dt.date, dt.datetime]
    ) -> np.ndarray | None:
        """Residuals over the trailing window, same decision time: the extreme of the reports
        *after* the decision minus the nowcast of the remaining path. The final value is then
        the seen extreme or the nowcast plus a residual, whichever is more extreme."""
        key = ("n", kind, slot, before)
        if key in self._cache:
            return self._cache[key]  # type: ignore[no-any-return]
        res = []
        for i in range(1, TRAIN_DAYS + 1):
            d = before - dt.timedelta(days=i)
            at = times.get(d)
            obs = self.sd.obs_by_day.get(d)
            if at is None or obs is None or len(obs[0]) < 12:
                continue
            ts, temps, _ = obs
            after = temps[ts > (at - sm.OBS_LATENCY).timestamp()]
            if after.size == 0:
                continue
            nc = self._nowcast_value(kind, d, at)
            if nc is None:
                continue
            rest_actual = float(after.max() if kind == "high" else after.min())
            res.append(rest_actual - nc[0])
        out = np.array(res) if len(res) >= MIN_TRAIN else None
        self._cache[key] = out
        return out

    def predict(
        self,
        kind: str,
        unit: str,
        date: dt.date,
        at: dt.datetime,
        slot: str,
        slot_times: dict[dt.date, dt.datetime],
        live_daily: float | None = None,
    ) -> Prediction | None:
        local = at.astimezone(ZoneInfo(self.sd.tz))
        lead = 2 if local.date() < date else 1
        dr = self._daily_resid(kind, lead, local.date())
        if dr is None:
            return None
        w, resid = dr
        same_day = local.date() == date
        hi, lo = sm.observed_so_far(self.sd.obs, self.sd.tz, date, at)
        seen = hi if kind == "high" else lo
        if self.nowcast and same_day:
            nc = self._nowcast_value(kind, date, at)
            nres = self._nowcast_resid(kind, slot, local.date(), slot_times)
            if nc is not None and nres is not None:
                rest, s = nc
                vals, wts = _kernel_samples(rest, nres, unit, self.rng)
                if s is not None:
                    vals = np.maximum(vals, s) if kind == "high" else np.minimum(vals, s)
                center = float(np.median(vals))
                return Prediction(settle_pmf(vals, wts, unit, center, 0.0), center, s, "nowcast")
        f = live_daily
        if f is None:
            wd = weighted_daily(self.sd, kind, lead, w).filter(pl.col("date") == date)
            if wd.is_empty():
                return None
            f = float(wd["f"][0])
        if self.resid:
            vals, wts = _kernel_samples(f, resid, unit, self.rng)
            if seen is not None:
                vals = np.maximum(vals, seen) if kind == "high" else np.minimum(vals, seen)
            center = float(np.median(vals))
            return Prediction(settle_pmf(vals, wts, unit, center, 0.0), center, seen, "residuals")
        cal = sm.Calibration(
            float(resid.mean()) * (9 / 5 if unit == "F" else 1),
            max(float(resid.std()) * (9 / 5 if unit == "F" else 1), sm.SIGMA_FLOOR[unit]),
            len(resid),
        )
        return Prediction(
            sm.predict_pmf(f, cal, kind=kind, unit=unit, observed_c=seen), f, seen, "normal"
        )


# --------------------------------------------------------------------------- evaluation
def load_station(
    cfg: Config, icao: str, meta: dict[str, Any], start: dt.date, end: dt.date
) -> StationData:
    obs = sm.fetch_metar(cfg, icao, start, end + dt.timedelta(days=1))
    hourly = fetch_hourly_history(cfg, meta["lat"], meta["lon"], meta["tz"], start, end)
    return build(icao, meta["tz"], obs, hourly)


def evaluate(
    cfg: Config,
    first: dt.date,
    last: dt.date,
    variants: tuple[str, ...] = VARIANTS,
    stations: list[str] | None = None,
) -> dict[str, Any]:
    """Log loss of the settlement value on weather outcomes, per variant, kind and decision time."""
    meta_all: dict[str, dict[str, Any]] = json.loads(
        (ROOT / "data" / "live" / "stations.json").read_text()
    )
    units = _station_units()
    rows: list[dict[str, Any]] = []
    for icao in sorted(stations or meta_all):
        meta = meta_all[icao]
        unit = units.get(icao, "C")
        try:
            sd = load_station(cfg, icao, meta, first - dt.timedelta(days=TRAIN_DAYS + 5), last)
        except Exception as exc:
            log.info("station_v2.skip", station=icao, error=str(exc)[:120])
            continue
        tz = ZoneInfo(meta["tz"])
        days = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
        all_days = [
            first - dt.timedelta(days=TRAIN_DAYS + 5) + dt.timedelta(days=i)
            for i in range((last - first).days + TRAIN_DAYS + 6)
        ]
        ext = {r["date"]: r for r in sd.extremes.filter(pl.col("n") >= 12).iter_rows(named=True)}
        preds = {v: Predictor(sd, v) for v in variants}
        for t in cfg.decision_times:
            slot_times = {d: t.timestamp(d, tz) for d in all_days}
            for d in days:
                if d not in ext:
                    continue
                at = slot_times[d]
                for kind in ("high", "low"):
                    actual = sm.settle_value(ext[d]["max_c" if kind == "high" else "min_c"], unit)
                    for v, p in preds.items():
                        pr = p.predict(kind, unit, d, at, t.id, slot_times)
                        if pr is None:
                            continue
                        rows.append(
                            {
                                "station": icao,
                                "kind": kind,
                                "decision_id": t.id,
                                "date": d,
                                "variant": v,
                                "ll": -math.log(max(pr.pmf.prob(actual, actual), 1e-4)),
                            }
                        )
        log.info("station_v2.done", station=icao, rows=len(rows))
    df = pl.DataFrame(rows)
    # Common sample: (station, kind, decision, date) scored by every variant.
    keys = ["station", "kind", "decision_id", "date"]
    common = df.group_by(keys).agg(n=pl.len()).filter(pl.col("n") == len(variants)).select(keys)
    df = df.join(common, on=keys)
    out = {
        "period": [str(first), str(last)],
        "stations": df["station"].n_unique(),
        "rows": df.height // len(variants),
        "pooled": {v: round(sm._f(g["ll"].mean()), 4) for (v,), g in df.group_by(["variant"])},
        "by_kind_decision": {
            f"{k}|{d}": {
                v: round(sm._f(gg["ll"].mean()), 4) for (v,), gg in g.group_by(["variant"])
            }
            for (k, d), g in df.group_by(["kind", "decision_id"])
        },
    }
    df.write_parquet(cfg.path("raw").parent / "polymarket_check" / "dev_scores.parquet")
    return out


def _station_units() -> dict[str, str]:
    """Unit of each station's Polymarket markets (from the check's event list), default °C."""
    p = ROOT / "data" / "polymarket_check" / "panel.parquet"
    if not p.exists():
        return {}
    d = pl.read_parquet(p).select("city", "event_ticker").unique("city")
    # Event tickers do not carry the unit; US stations (K...) use °F.
    return {c: ("F" if c.startswith("K") else "C") for c in d["city"].to_list()}


LIVE_SLOT_HOURS = 3  # models run every 6 h; a forecast is reused for up to 3 h
LIVE_FALLBACK_HOURS = 12  # when the daily limit is reached, a forecast up to 12 h old is used


def _live_slot(now: dt.datetime) -> str:
    return f"live/{now:%Y%m%d}_{now.hour // LIVE_SLOT_HOURS}"


def _recent_live(client: CachedClient, params: dict[str, Any], now: dt.datetime) -> Any:
    """The newest saved live forecast for these parameters within ``LIVE_FALLBACK_HOURS``."""
    for back in range(0, LIVE_FALLBACK_HOURS + 1, LIVE_SLOT_HOURS):
        path = client.cache_path(
            _live_slot(now - dt.timedelta(hours=back)), sm.FORECAST_URL, params
        )
        if path.exists():
            with gzip.open(path, "rb") as f:
                return json.loads(f.read())
    return None


def fetch_forecast_now_hourly(
    cfg: Config,
    lat: float,
    lon: float,
    tz: str,
    models: tuple[str, ...] | None = None,
    now: dt.datetime | None = None,
) -> pl.DataFrame:
    """Latest run's hourly forecast for today and the next two days, per model."""
    now = now or dt.datetime.now(dt.UTC)
    client = CachedClient(cfg, "om_station_live", cfg.openmeteo.requests_per_second)
    wanted = tuple(models or MODEL_SETS[CHOSEN_MODELS])
    groups: list[tuple[str, ...]] = [wanted]
    frames = []
    try:
        while groups:
            group = groups.pop(0)
            params = {
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "hourly": "temperature_2m",
                "models": ",".join(group),
                "forecast_days": 3,
                "timezone": tz,
            }
            try:
                # Kept on disk per three-hour slot: a restart reuses it instead of asking again.
                d = sm._get(client, sm.FORECAST_URL, params, partition=_live_slot(now))
            except sm.ForecastUnavailable as exc:
                if "limit" in str(exc).lower():
                    old = _recent_live(client, params, now)
                    if old is None:
                        raise
                    d = old
                elif len(group) == 1:
                    raise
                else:
                    groups = [(m,) for m in group] + groups
                    continue
            h = d["hourly"]
            times = [dt.datetime.fromisoformat(t) for t in h["time"]]
            for model, vals in _columns(h, "temperature_2m", group).items():
                frames.append(
                    pl.DataFrame(
                        {"local": times, "temp_c": vals},
                        schema={"local": pl.Datetime("us"), "temp_c": pl.Float64},
                        strict=False,
                    ).with_columns(model=pl.lit(model))
                )
    finally:
        client.close()
    return (
        pl.concat(frames)
        .drop_nulls("temp_c")
        .with_columns(date=pl.col("local").dt.date(), hour=pl.col("local").dt.hour())
    )


def live_models(history: pl.DataFrame, extremes: pl.DataFrame, today: dt.date) -> tuple[str, ...]:
    """Models worth fetching live: skill weight at least ``LIVE_MIN_WEIGHT`` for highs or lows."""
    sd = build(
        "",
        "UTC",
        pl.DataFrame(schema={"ts": pl.Datetime("us", "UTC"), "temp_c": pl.Float64}),
        history,
    )
    sd.extremes = extremes
    keep: set[str] = set()
    for kind in ("high", "low"):
        w = model_weights(sd, kind, 1, today, skill=True)
        keep |= {m for m, v in w.items() if v >= LIVE_MIN_WEIGHT}
    ordered = [m for m in MODEL_SETS[CHOSEN_MODELS] if m in keep]
    return tuple(ordered) if len(ordered) >= 2 else tuple(MODEL_SETS[CHOSEN_MODELS])


def live_station(
    icao: str, tz: str, obs: pl.DataFrame, history: pl.DataFrame, live: pl.DataFrame, today: dt.date
) -> StationData:
    """History plus the latest run: today's path as lead 1, later days as lead 2."""
    lv = live.with_columns(
        lead=pl.when(pl.col("date") <= today).then(pl.lit(1)).otherwise(pl.lit(2)).cast(pl.Int32)
    ).select(history.columns)
    hist = history.filter(pl.col("date") < today)
    return build(icao, tz, obs, pl.concat([hist, lv]))


def evaluate_model_sets(
    cfg: Config,
    first: dt.date,
    last: dt.date,
    sets: tuple[str, ...] = ("base4", "extended"),
    stations: list[str] | None = None,
) -> dict[str, Any]:
    """D-041: the chosen method with each model set, on the same forecasts (outcomes only)."""
    meta_all: dict[str, dict[str, Any]] = json.loads(
        (ROOT / "data" / "live" / "stations.json").read_text()
    )
    units = _station_units()
    union = tuple(dict.fromkeys(m for s_ in sets for m in MODEL_SETS[s_]))
    rows: list[dict[str, Any]] = []
    available: dict[str, list[str]] = {}
    for icao in sorted(stations or meta_all):
        meta = meta_all[icao]
        unit = units.get(icao, "C")
        start = first - dt.timedelta(days=TRAIN_DAYS + 5)
        try:
            obs = sm.fetch_metar(cfg, icao, start, last + dt.timedelta(days=1))
            hourly = fetch_hourly_history(
                cfg, meta["lat"], meta["lon"], meta["tz"], start, last, union
            )
        except Exception as exc:
            log.info("station_v2.skip", station=icao, error=str(exc)[:120])
            continue
        available[icao] = sorted(hourly["model"].unique().to_list())
        tz = ZoneInfo(meta["tz"])
        days = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
        all_days = [start + dt.timedelta(days=i) for i in range((last - start).days + 1)]
        preds = {
            s_: Predictor(
                build(
                    icao,
                    meta["tz"],
                    obs,
                    hourly.filter(pl.col("model").is_in(list(MODEL_SETS[s_]))),
                ),
                CHOSEN,
            )
            for s_ in sets
        }
        ext = {
            r["date"]: r
            for r in sm.daily_extremes(obs, meta["tz"])
            .filter(pl.col("n") >= 12)
            .iter_rows(named=True)
        }
        for t in cfg.decision_times:
            slot_times = {d: t.timestamp(d, tz) for d in all_days}
            for d in days:
                if d not in ext:
                    continue
                for kind in ("high", "low"):
                    actual = sm.settle_value(ext[d]["max_c" if kind == "high" else "min_c"], unit)
                    for s_, p in preds.items():
                        pr = p.predict(kind, unit, d, slot_times[d], t.id, slot_times)
                        if pr is None:
                            continue
                        rows.append(
                            {
                                "station": icao,
                                "kind": kind,
                                "decision_id": t.id,
                                "date": d,
                                "variant": s_,
                                "ll": -math.log(max(pr.pmf.prob(actual, actual), 1e-4)),
                            }
                        )
        log.info("station_v2.sets_done", station=icao, rows=len(rows))
    df = pl.DataFrame(rows)
    keys = ["station", "kind", "decision_id", "date"]
    common = df.group_by(keys).agg(n=pl.len()).filter(pl.col("n") == len(sets)).select(keys)
    df = df.join(common, on=keys)
    return {
        "period": [str(first), str(last)],
        "sets": {s_: list(MODEL_SETS[s_]) for s_ in sets},
        "stations": df["station"].n_unique(),
        "rows": df.height // len(sets),
        "pooled": {v: round(sm._f(g["ll"].mean()), 4) for (v,), g in df.group_by(["variant"])},
        "by_kind": {
            k: {v: round(sm._f(gg["ll"].mean()), 4) for (v,), gg in g.group_by(["variant"])}
            for (k,), g in df.group_by(["kind"])
        },
        "available_models": available,
    }
