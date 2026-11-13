from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import polars as pl
import pytest

from kwe.data.point_in_time import PointInTime, climate_day_bounds

UTC = dt.UTC
TS = pl.Datetime("us", "UTC")
NY = ZoneInfo("America/New_York")


def u(*a: int) -> dt.datetime:
    return dt.datetime(*a, tzinfo=UTC)


def forecasts(rows):
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "source": pl.String,
            "model": pl.String,
            "member": pl.Int32,
            "city": pl.String,
            "cycle_time": TS,
            "available_at": TS,
            "valid_date": pl.Date,
            "lead_hours": pl.Float64,
            "tmax_f": pl.Float64,
            "spread_f": pl.Float64,
            "retrieved_at": TS,
        },
    )


def obs(rows):
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "city": pl.String,
            "station": pl.String,
            "ts": TS,
            "available_at": TS,
            "temp_f": pl.Float64,
            "kind": pl.String,
        },
    )


def make_pit(cfg, *, fc=None, hourly=None, ob=None, prices=None):
    empty_h = pl.DataFrame(
        schema={
            "model": pl.String,
            "city": pl.String,
            "valid_ts": TS,
            "offset_days": pl.Int32,
            "temp_f": pl.Float64,
        }
    )
    empty_p = pl.DataFrame(
        schema={
            "market_ticker": pl.String,
            "ts": TS,
            "interval_min": pl.Int32,
            "yes_bid": pl.Float64,
            "yes_ask": pl.Float64,
            "last": pl.Float64,
            "volume": pl.Float64,
            "open_interest": pl.Float64,
            "source": pl.String,
        }
    )
    return PointInTime(
        cfg,
        fc if fc is not None else forecasts([]),
        hourly if hourly is not None else empty_h,
        ob if ob is not None else obs([]),
        prices if prices is not None else empty_p,
        pl.DataFrame(schema={"city": pl.String, "date": pl.Date, "known_at": TS}),
    )


# ------------------------------------------------------------- climate day / DST
def test_climate_day_is_midnight_to_midnight_standard_time():
    start, end = climate_day_bounds(dt.date(2025, 1, 15), -5)
    assert start == u(2025, 1, 15, 5) and end == u(2025, 1, 16, 5)
    assert start.astimezone(NY).hour == 0  # winter: midnight local


def test_climate_day_during_dst_runs_1am_to_1am_local():
    start, end = climate_day_bounds(dt.date(2025, 7, 4), -5)
    assert start.astimezone(NY) == dt.datetime(2025, 7, 4, 1, tzinfo=NY)
    assert end.astimezone(NY) == dt.datetime(2025, 7, 5, 1, tzinfo=NY)


@pytest.mark.parametrize("day", [dt.date(2025, 3, 9), dt.date(2025, 11, 2)])
def test_climate_day_is_24h_on_dst_transition_dates(day):
    """Spring-forward and fall-back days are 23h/25h on the wall clock but the climate day,
    defined in standard time, is always exactly 24 hours."""
    start, end = climate_day_bounds(day, -5)
    assert end - start == dt.timedelta(hours=24)
    # Same-zone datetime subtraction in Python ignores DST, so compare in UTC.
    wall = dt.datetime.combine(day + dt.timedelta(days=1), dt.time(0), tzinfo=NY).astimezone(
        UTC
    ) - dt.datetime.combine(day, dt.time(0), tzinfo=NY).astimezone(UTC)
    assert wall in (dt.timedelta(hours=23), dt.timedelta(hours=25))
    assert start == dt.datetime.combine(day, dt.time(5), tzinfo=UTC)


def test_observation_at_0030_local_in_summer_belongs_to_previous_climate_day(cfg):
    city = cfg.cities["nyc"]
    # 00:30 EDT on Jul 5 = 04:30Z: wall-clock Jul 5, but climate day Jul 4 (ends 05:00Z).
    late = u(2025, 7, 5, 4, 30)
    ob = obs(
        [
            ("nyc", "KNYC", late, late, 91.0, "temp"),
            ("nyc", "KNYC", u(2025, 7, 4, 18), u(2025, 7, 4, 18), 88.0, "temp"),
        ]
    )
    pit = make_pit(cfg, ob=ob)
    jul4 = pit.obs_at("nyc", city, dt.date(2025, 7, 4), u(2025, 7, 5, 6))
    jul5 = pit.obs_at("nyc", city, dt.date(2025, 7, 5), u(2025, 7, 5, 6))
    assert jul4["obs_max"][0] == 91.0
    assert jul5.height == 0


def test_six_hour_max_group_only_counts_when_window_is_inside_the_day(cfg):
    city = cfg.cities["nyc"]
    d = dt.date(2025, 1, 15)  # climate day starts 05:00Z
    ob = obs(
        [
            ("nyc", "KNYC", u(2025, 1, 15, 5, 51), u(2025, 1, 15, 6, 1), 50.0, "max6h"),  # 00-06Z
            ("nyc", "KNYC", u(2025, 1, 15, 11, 51), u(2025, 1, 15, 12, 1), 41.0, "max6h"),  # 06-12Z
            ("nyc", "KNYC", u(2025, 1, 15, 11, 51), u(2025, 1, 15, 12, 1), 38.0, "temp"),
        ]
    )
    out = make_pit(cfg, ob=ob).obs_at("nyc", city, d, u(2025, 1, 15, 13))
    assert out["obs_max"][0] == 41.0  # the 00-06Z group straddles the previous day
    assert out["obs_last"][0] == 38.0


# ------------------------------------------------------------------ leak test 1
def test_leak_forecast_available_one_second_after_as_of_is_excluded(cfg):
    as_of = u(2025, 6, 10, 16, 0, 0)
    d = dt.date(2025, 6, 11)
    old = (
        "iem_mos",
        "mos_gfs",
        0,
        "nyc",
        u(2025, 6, 10, 6),
        u(2025, 6, 10, 11),
        d,
        42.0,
        80.0,
        None,
        as_of,
    )
    leak = (
        "iem_mos",
        "mos_gfs",
        0,
        "nyc",
        u(2025, 6, 10, 12),
        as_of + dt.timedelta(seconds=1),
        d,
        36.0,
        99.0,
        None,
        as_of,
    )
    pit = make_pit(cfg, fc=forecasts([old, leak]))
    got = pit.forecasts_at("nyc", d, as_of)
    assert got.height == 1
    assert got["tmax_f"][0] == 80.0  # the 12Z run is not yet public
    # Exactly at its availability time it becomes visible.
    later = pit.forecasts_at("nyc", d, as_of + dt.timedelta(seconds=1))
    assert later["tmax_f"][0] == 99.0


def test_leak_observation_not_yet_disseminated_is_excluded(cfg):
    city = cfg.cities["nyc"]
    as_of = u(2025, 6, 10, 18, 0)
    ob = obs(
        [
            ("nyc", "KNYC", u(2025, 6, 10, 16, 51), u(2025, 6, 10, 17, 1), 84.0, "temp"),
            ("nyc", "KNYC", u(2025, 6, 10, 17, 51), as_of + dt.timedelta(seconds=1), 95.0, "temp"),
        ]
    )
    out = make_pit(cfg, ob=ob).obs_at("nyc", city, dt.date(2025, 6, 10), as_of)
    assert out["obs_max"][0] == 84.0 and out["obs_n"][0] == 1


def test_leak_hourly_previous_run_offsets_respect_latency(cfg):
    """A previous-day-1 value for hour h may come from a run initialised as late as h-24h, so it
    is only usable once h - 24h + latency <= as_of; otherwise the day-2 value must be used."""
    city = cfg.cities["nyc"]
    d = dt.date(2025, 6, 11)
    start, _ = climate_day_bounds(d, city.lst_utc_offset_hours)
    rows = []
    for h in range(24):
        ts = start + dt.timedelta(hours=h)
        rows.append(("gfs_seamless", "nyc", ts, 1, 90.0 if h == 20 else 70.0))  # fresher run
        rows.append(("gfs_seamless", "nyc", ts, 2, 75.0))  # older run
    hourly = pl.DataFrame(
        rows,
        orient="row",
        schema={
            "model": pl.String,
            "city": pl.String,
            "valid_ts": TS,
            "offset_days": pl.Int32,
            "temp_f": pl.Float64,
        },
    )
    pit = make_pit(cfg, hourly=hourly)
    lat = dt.timedelta(hours=cfg.latency_hours.openmeteo["gfs_seamless"])
    hot_hour = start + dt.timedelta(hours=20)
    just_before = hot_hour - dt.timedelta(hours=24) + lat - dt.timedelta(seconds=1)
    out = pit.hourly_at("nyc", city, d, just_before)
    assert out["tmax_f"][0] == 75.0  # the 90°F value is not yet public
    out2 = pit.hourly_at("nyc", city, d, just_before + dt.timedelta(seconds=1))
    assert out2["tmax_f"][0] == 90.0


def test_prices_asof_uses_only_candles_that_closed_before_decision(cfg):
    prices = pl.DataFrame(
        [
            ("M1", u(2025, 6, 10, 15), 60, 0.30, 0.34, 0.32, 10.0, 5.0, "historical"),
            ("M1", u(2025, 6, 10, 16), 60, 0.40, 0.44, 0.42, 20.0, 5.0, "historical"),
            ("M1", u(2025, 6, 10, 17), 60, 0.80, 0.84, 0.82, 30.0, 5.0, "historical"),
        ],
        orient="row",
        schema={
            "market_ticker": pl.String,
            "ts": TS,
            "interval_min": pl.Int32,
            "yes_bid": pl.Float64,
            "yes_ask": pl.Float64,
            "last": pl.Float64,
            "volume": pl.Float64,
            "open_interest": pl.Float64,
            "source": pl.String,
        },
    )
    pit = make_pit(cfg, prices=prices)
    q = pl.DataFrame(
        {
            "market_ticker": ["M1", "M1", "M1"],
            "decision_ts": [u(2025, 6, 10, 16), u(2025, 6, 10, 16, 59, 59), u(2025, 6, 11, 16)],
        },
        schema={"market_ticker": pl.String, "decision_ts": TS},
    )
    out = pit.prices_asof(q, interval_min=60, max_age_hours=6).sort("decision_ts")
    assert out["yes_ask"].to_list() == [0.44, 0.44, None]  # 17:00 candle never leaks; stale -> null
    vol = pit.volume_window(q.head(1), interval_min=60, hours=1)
    assert vol["window_volume"][0] == 30.0


# ------------------------------------------------------------------ nowcast inputs (D-031)
def _decision(d: dt.date, ts: dt.datetime) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "city": ["nyc"],
            "date": [d],
            "decision_id": ["D-1 20:00"],
            "decision_ts": [ts],
            "event_ticker": ["E"],
        },
        schema={
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": TS,
            "event_ticker": pl.String,
        },
    )


def _hourly(rows):
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "model": pl.String,
            "city": pl.String,
            "valid_ts": TS,
            "offset_days": pl.Int32,
            "temp_f": pl.Float64,
        },
    )


def test_leak_nowcast_uses_only_observations_public_at_the_decision(cfg):
    city = cfg.cities["nyc"]
    as_of = u(2025, 6, 11, 0, 0)  # 20:00 EDT on 10 June, deciding about 11 June
    ob = obs(
        [
            ("nyc", "KNYC", u(2025, 6, 10, 22, 51), u(2025, 6, 10, 23, 1), 80.0, "temp"),
            # Taken before the decision but disseminated one second after it: must be ignored.
            ("nyc", "KNYC", u(2025, 6, 10, 23, 51), as_of + dt.timedelta(seconds=1), 99.0, "temp"),
        ]
    )
    out = make_pit(cfg, ob=ob).nowcast_asof(_decision(dt.date(2025, 6, 11), as_of), city)
    assert out["obs_now"][0] == 80.0


def test_nowcast_ignores_stale_observations_and_six_hour_groups(cfg):
    city = cfg.cities["nyc"]
    as_of = u(2025, 6, 11, 0, 0)
    ob = obs(
        [
            ("nyc", "KNYC", u(2025, 6, 10, 19, 51), u(2025, 6, 10, 20, 1), 80.0, "temp"),  # 4 h old
            ("nyc", "KNYC", u(2025, 6, 10, 23, 51), u(2025, 6, 10, 23, 58), 91.0, "max6h"),
        ]
    )
    out = make_pit(cfg, ob=ob).nowcast_asof(_decision(dt.date(2025, 6, 11), as_of), city)
    assert out["obs_now"][0] is None and out["now_err"][0] is None


def test_leak_nowcast_error_and_start_gap_respect_forecast_latency(cfg):
    """``now_err`` and ``start_gap`` may only use forecast runs public at the decision."""
    city = cfg.cities["nyc"]
    d = dt.date(2025, 6, 11)
    start, _ = climate_day_bounds(d, city.lst_utc_offset_hours)
    lat = dt.timedelta(hours=cfg.latency_hours.openmeteo["gfs_seamless"])
    rows = []
    for h in range(24):
        ts = start + dt.timedelta(hours=h)
        # The fresher run (offset 1) has a warm first hour; the older run (offset 2) is flat.
        rows.append(("gfs_seamless", "nyc", ts, 1, 80.0 if h == 0 else 70.0))
        rows.append(("gfs_seamless", "nyc", ts, 2, 70.0))
    obs_hour = u(2025, 6, 10, 23, 0)
    rows.append(("gfs_seamless", "nyc", obs_hour, 1, 60.0))  # fresher forecast for "now"
    rows.append(("gfs_seamless", "nyc", obs_hour, 2, 65.0))  # older forecast for "now"
    ob = obs([("nyc", "KNYC", u(2025, 6, 10, 22, 51), u(2025, 6, 10, 23, 1), 75.0, "temp")])
    pit = make_pit(cfg, hourly=_hourly(rows), ob=ob)

    # Offset-1 value for the observation hour becomes public at obs_hour - 24h + latency,
    # long before this decision; the offset-1 value for the first hour of the day does not.
    first_hour_public = start - dt.timedelta(hours=24) + lat
    before = pit.nowcast_asof(_decision(d, first_hour_public - dt.timedelta(seconds=1)), city)
    after = pit.nowcast_asof(_decision(d, first_hour_public), city)
    assert before["start_gap"][0] == pytest.approx(0.0)  # warm first hour not yet public
    assert after["start_gap"][0] == pytest.approx(10.0)
    # At 20:00 local the observation is public; its hour's freshest eligible forecast is 60.
    evening = pit.nowcast_asof(_decision(d, u(2025, 6, 11, 0, 0)), city)
    assert evening["obs_now"][0] == 75.0
    assert evening["now_err"][0] == pytest.approx(75.0 - 60.0)


def test_same_day_flag_follows_the_climate_day_not_the_decision_label(cfg):
    """Between decision times (live page) a "D-1" label after midnight is still the event day."""
    from kwe.features import build_features

    city = cfg.cities["nyc"]
    d = dt.date(2025, 1, 15)
    start, _ = climate_day_bounds(d, city.lst_utc_offset_hours)
    ob = obs(
        [
            (
                "nyc",
                "KNYC",
                start + dt.timedelta(minutes=20),
                start + dt.timedelta(minutes=30),
                51.0,
                "temp",
            )
        ]
    )
    pit = make_pit(cfg, ob=ob)
    pit.labels = pl.DataFrame(
        schema={
            "city": pl.String,
            "date": pl.Date,
            "tmax_f": pl.Int32,
            "known_at": TS,
            "kalshi_lower_f": pl.Int32,
            "kalshi_upper_f": pl.Int32,
            "settlement_source": pl.String,
        }
    )
    before = build_features(cfg, pit, "nyc", city, _decision(d, start - dt.timedelta(hours=1)))
    after = build_features(cfg, pit, "nyc", city, _decision(d, start + dt.timedelta(hours=1)))
    assert before["same_day"][0] is False and before["obs_max"][0] is None
    assert after["same_day"][0] is True and after["obs_max"][0] == 51.0
