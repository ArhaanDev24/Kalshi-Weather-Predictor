"""Station model v2: weights, residual distribution and the same-day nowcast (synthetic data)."""

from __future__ import annotations

import datetime as dt
import math
from zoneinfo import ZoneInfo

import numpy as np
import polars as pl
import pytest

from kwe import station_v2 as v2

TZ = "Europe/London"
DAYS = [dt.date(2026, 8, 1) + dt.timedelta(days=i) for i in range(100)]


def _truth(d: dt.date, h: int) -> float:
    return 12.0 + 6.0 * math.sin(math.pi * (h - 8) / 12) if 8 <= h <= 20 else 9.0


def _data(bias_by_model: dict[str, float]) -> v2.StationData:
    rows_h, rows_o = [], []
    for d in DAYS:
        for h in range(24):
            t = _truth(d, h)
            local = dt.datetime.combine(d, dt.time(h))
            for m, b in bias_by_model.items():
                for lead in (1, 2):
                    rows_h.append((local, t + b, m, lead, d, h))
            ts = local.replace(tzinfo=ZoneInfo(TZ)).astimezone(dt.UTC) + dt.timedelta(minutes=50)
            rows_o.append((ts, t))
    hourly = pl.DataFrame(
        rows_h,
        schema={
            "local": pl.Datetime("us"),
            "temp_c": pl.Float64,
            "model": pl.String,
            "lead": pl.Int32,
            "date": pl.Date,
            "hour": pl.Int8,
        },
        orient="row",
    )
    obs = pl.DataFrame(
        rows_o, schema={"ts": pl.Datetime("us", "UTC"), "temp_c": pl.Float64}, orient="row"
    )
    return v2.build("EGLC", TZ, obs, hourly)


def test_skill_weights_favour_the_accurate_model():
    sd = _data({"gfs_seamless": 0.0, "ecmwf_ifs025": 3.0})
    w = v2.model_weights(sd, "high", 1, DAYS[-1], skill=True)
    assert w["gfs_seamless"] > 0.95
    eq = v2.model_weights(sd, "high", 1, DAYS[-1], skill=False)
    assert eq["gfs_seamless"] == pytest.approx(0.5)


def test_predictions_are_sharp_when_the_models_are_right():
    sd = _data({"gfs_seamless": 0.0, "ecmwf_ifs025": 0.0})
    tz = ZoneInfo(TZ)
    d = DAYS[-1]
    times = {x: dt.datetime.combine(x, dt.time(12), tz) for x in DAYS}
    for variant in ("weights+resid", "weights+resid+nowcast"):
        p = v2.Predictor(sd, variant).predict("high", "C", d, times[d], "D 12:00", times)
        assert p is not None
        assert abs(sum(p.pmf.p) - 1) < 1e-9
        assert p.pmf.prob(18, 18) > 0.6  # true high 18.0 °C


def test_nowcast_never_puts_mass_below_what_was_seen():
    sd = _data({"gfs_seamless": -4.0, "ecmwf_ifs025": -4.0})  # models far too cold
    tz = ZoneInfo(TZ)
    d = DAYS[-1]
    times = {x: dt.datetime.combine(x, dt.time(15), tz) for x in DAYS}
    p = v2.Predictor(sd, "weights+resid+nowcast").predict(
        "high", "C", d, times[d], "D 15:00", times
    )
    assert p is not None and p.method == "nowcast" and p.observed_c is not None
    seen = math.floor(p.observed_c + 0.5)
    assert p.pmf.prob(None, seen - 1) < 0.02  # only the 1% tail mixture can sit below


def test_settle_pmf_uses_half_up_rounding_in_fahrenheit():
    vals = np.array([18.3, 18.3, 17.8])  # 64.94 -> 65, 64.04 -> 64
    pmf = v2.settle_pmf(vals, np.full(3, 1 / 3), "F", 18.2, 0.0)
    assert pmf.prob(65, 65) == pytest.approx(0.99 * 2 / 3, abs=0.02)


def test_max_price_keeps_the_edge_after_fees():
    from kwe.live.polymarket_live import day_end_utc, max_price

    x = max_price(0.70, 0.03, 0.05)
    assert 0.65 < x < 0.67
    assert 0.70 - x - 0.05 * x * (1 - x) > 0.03  # still clears the threshold
    y = x + 0.002
    assert 0.70 - y - 0.05 * y * (1 - y) <= 0.03  # a little higher does not
    assert max_price(0.70, 0.03, 0.0) == pytest.approx(0.669, abs=0.001)
    assert day_end_utc("2026-11-21", "Europe/London") == "2026-11-22T00:00:00+00:00"
    assert day_end_utc(dt.date(2026, 11, 21), "America/New_York") == "2026-11-22T05:00:00+00:00"


def test_live_fetch_keeps_only_models_that_carry_weight():
    sd = _data({"gfs_seamless": 0.0, "ecmwf_ifs025": 0.2, "gem_seamless": 6.0})
    keep = v2.live_models(sd.hourly, sd.extremes, DAYS[-1])
    assert "gfs_seamless" in keep and "gem_seamless" not in keep


def test_live_forecast_falls_back_to_saved_copy_on_daily_limit(tmp_path, monkeypatch):
    """A restart after the free daily limit uses the last saved forecast instead of failing."""
    import datetime as dt
    import gzip
    import json

    from kwe import station_v2 as v2
    from kwe.config import load_config
    from kwe.live import station_model as sm

    cfg = load_config()
    monkeypatch.setattr(type(cfg), "path", lambda self, name: tmp_path / name)
    body = {
        "hourly": {
            "time": ["2026-11-21T00:00", "2026-11-21T01:00"],
            "temperature_2m_gfs_seamless": [5.0, 6.0],
            "temperature_2m_icon_seamless": [5.5, None],
        }
    }
    now = dt.datetime(2026, 11, 21, 10, tzinfo=dt.UTC)
    params = {
        "latitude": 40.0,
        "longitude": -73.0,
        "hourly": "temperature_2m",
        "models": "gfs_seamless,icon_seamless",
        "forecast_days": 3,
        "timezone": "America/New_York",
    }
    from kwe.ingest.http import CachedClient

    c = CachedClient(cfg, "om_station_live", 1.0)
    old = c.cache_path(v2._live_slot(now - dt.timedelta(hours=4)), sm.FORECAST_URL, params)
    old.parent.mkdir(parents=True)
    with gzip.open(old, "wb") as f:
        f.write(json.dumps(body).encode())

    def limited(*a, **k):
        raise sm.ForecastUnavailable("Open-Meteo: Daily API request limit exceeded.")

    monkeypatch.setattr(sm, "_get", limited)
    df = v2.fetch_forecast_now_hourly(
        cfg, 40.0, -73.0, "America/New_York", ("gfs_seamless", "icon_seamless"), now
    )
    assert sorted(df["model"].unique().to_list()) == ["gfs_seamless", "icon_seamless"]
    assert df.height == 3
