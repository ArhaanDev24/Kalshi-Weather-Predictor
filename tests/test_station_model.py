"""Station model: Polymarket's METAR settlement rule, calibration and the distribution."""

from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

from kwe.live import station_model as sm
from kwe.live.polymarket_global import classify, parse_bucket, station_of, ticker_for


def test_metar_temperature_follows_the_market_rules():
    # T-group in tenths wins over the body group.
    assert sm.metar_temp_c("KLGA 170051Z 33011KT 10SM FEW250 10/01 A3042 RMK AO2 T01000006") == 10.0
    assert sm.metar_temp_c("KXXX 170051Z 00000KT 10SM CLR M02/M05 A3000 RMK AO2 T10171022") == -1.7
    # Without a T-group the whole-degree body group governs; M means negative.
    assert sm.metar_temp_c("EGLC 170020Z AUTO 09014KT 5000 OVC004 05/05 Q0993") == 5.0
    assert sm.metar_temp_c("UUWW 170030Z 00000MPS CAVOK M11/M17 Q1030") == -11.0
    assert sm.metar_temp_c("EGLC 170020Z AUTO NIL") is None


def test_settlement_rounding_examples_from_the_rules():
    # Celsius examples from the London rules.
    assert [sm.settle_value(c, "C") for c in (13.9, 17.4, 16.5, -1.7, -8.5)] == [14, 17, 17, -2, -8]
    # Fahrenheit examples from the NYC rules.
    assert [sm.settle_value(c, "F") for c in (18.3, 17.8, 19.0, -22.5)] == [65, 64, 66, -8]


def test_routine_reports_only_and_local_day_extremes():
    csv = "\n".join(
        [
            "station,valid,metar",
            "EGLC,2026-11-18 23:50,EGLC 182350Z AUTO 09014KT 9999 OVC010 09/05 Q0993",
            "EGLC,2026-11-19 00:20,EGLC 190020Z AUTO 09014KT 9999 OVC010 06/05 Q0993",
            "EGLC,2026-11-19 13:50,EGLC 191350Z AUTO 09014KT 9999 OVC010 12/05 Q0993",
            "EGLC,2026-11-19 14:05,SPECI EGLC 191405Z AUTO 09014KT 9999 OVC010 15/05 Q0993",
        ]
    )
    rows = sm.parse_iem_metar_csv(csv)
    assert len(rows) == 3  # the SPECI is excluded
    obs = pl.DataFrame(
        rows, schema={"ts": pl.Datetime("us", "UTC"), "temp_c": pl.Float64}, orient="row"
    )
    ext = sm.daily_extremes(obs, "Europe/London").filter(pl.col("date") == dt.date(2026, 11, 19))
    assert ext["max_c"][0] == 12.0 and ext["min_c"][0] == 6.0
    # Only reports public by the decision (10-minute latency) count as observed.
    at = dt.datetime(2026, 11, 19, 13, 55, tzinfo=dt.UTC)
    assert sm.observed_so_far(obs, "Europe/London", dt.date(2026, 11, 19), at) == (6.0, 6.0)


def test_pmf_is_conditioned_on_what_has_been_observed():
    cal = sm.Calibration(bias=0.0, sigma=1.5, n=60)
    p = sm.predict_pmf(10.0, cal, kind="high", unit="C")
    assert abs(sum(p.p) - 1) < 1e-9 and p.prob(9, 11) > 0.6
    hi = sm.predict_pmf(10.0, cal, kind="high", unit="C", observed_c=11.6)  # settles to 12
    assert hi.prob(None, 11) == pytest.approx(0.0) and hi.prob(12, None) == pytest.approx(1.0)
    lo = sm.predict_pmf(10.0, cal, kind="low", unit="C", observed_c=8.4)  # settles to 8
    assert lo.prob(9, None) == pytest.approx(0.0)
    f = sm.predict_pmf(10.0, cal, kind="high", unit="F")  # 50 °F
    assert 48 <= f.mean() <= 52


def test_calibration_uses_only_earlier_days():
    days = [dt.date(2026, 9, 1) + dt.timedelta(days=i) for i in range(80)]
    ext = pl.DataFrame({"date": days, "max_c": [20.0] * 80, "min_c": [10.0] * 80, "n": [24] * 80})
    hist = pl.DataFrame(
        {
            "date": days * 2,
            "lead": [1] * 160,
            "model": ["a"] * 80 + ["b"] * 80,
            "fmax_c": [19.0] * 160,
            "fmin_c": [10.0] * 160,
        }
    )
    cal = sm.calibrate(ext, hist, kind="high", unit="C", lead=1, before=dt.date(2026, 11, 1))
    assert cal is not None and cal.bias == pytest.approx(1.0) and cal.sigma == sm.SIGMA_FLOOR["C"]
    assert (
        sm.calibrate(ext, hist, kind="high", unit="C", lead=1, before=dt.date(2026, 9, 5)) is None
    )


def test_bucket_labels_and_stations():
    assert parse_bucket("5°C or below") == (None, 5, "C")
    assert parse_bucket("6°C") == (6, 6, "C")
    assert parse_bucket("-3°C") == (-3, -3, "C")
    assert parse_bucket("15°C or higher") == (15, None, "C")
    assert parse_bucket("75–76°F") == (75, 76, "F")
    assert (
        station_of(
            {"resolutionSource": "https://aviationweather.gov/api/data/metar?ids=EGLC&format=raw"}
        )
        == "EGLC"
    )
    assert (
        station_of({"resolutionSource": "https://www.wunderground.com/history/daily/cn/jinan/ZSJN"})
        == "ZSJN"
    )
    assert station_of({"resolutionSource": "", "description": "Hong Kong Observatory"}) is None
    assert ticker_for("low", "EGLC", dt.date(2026, 11, 19), None, 3).startswith("PM")


def test_classify_prices_metar_events_and_lists_others():
    import json

    def mk(label, win=False):
        return {
            "groupItemTitle": label,
            "clobTokenIds": json.dumps(["y" + label, "n" + label]),
            "conditionId": "c" + label,
            "outcomePrices": json.dumps(["1", "0"] if win else ["0", "1"]),
            "umaResolutionStatus": "resolved",
            "closed": True,
            "feesEnabled": True,
        }

    ev = {
        "title": "Lowest temperature in London on November 19?",
        "endDate": "2026-11-19T12:00:00Z",
        "slug": "lowest-temperature-in-london-on-november-19-2026",
        "resolutionSource": "https://aviationweather.gov/api/data/metar?ids=EGLC&format=raw",
        "markets": [mk("3°C or below"), mk("4°C", True), mk("5°C or higher")],
    }
    we, why = classify(ev, resolved=True)
    assert why is None and we is not None
    assert (we.kind, we.unit, we.station, we.metar_rule) == ("low", "C", "EGLC", True)
    assert we.winner == ticker_for("low", "EGLC", dt.date(2026, 11, 19), 4, 4)
    assert classify(ev)[0] is None  # closed buckets are not offered live
    assert (
        classify({"title": "Measles cases in U.S. in 2026?"})[1] == "not a daily temperature market"
    )


def test_first_cycle_lists_markets_even_right_after_boot(monkeypatch, tmp_path):
    """Timers start at -inf: a machine booted minutes ago must still list on the first cycle."""
    import time

    from kwe.config import load_config
    from kwe.live import polymarket_live as pl_mod

    calls = []
    monkeypatch.setattr(time, "monotonic", lambda: 120.0)  # two minutes since boot
    monkeypatch.setattr(pl_mod, "discover", lambda cfg, http, today: (calls.append(1), ([], []))[1])
    live = pl_mod.PolymarketLive(load_config(), [], data_dir=tmp_path)
    live.refresh_markets(dt.datetime.now(dt.UTC), lambda m: None)
    assert calls == [1]
    live.refresh_markets(dt.datetime.now(dt.UTC), lambda m: None)  # within 15 min: no re-list
    assert calls == [1]
    live.close()


def test_polymarket_rows_price_through_the_shared_engine():
    """Rows built by PolymarketLive must carry every field price_event and the backtest need."""
    from kwe.config import load_config
    from kwe.live.paper_trader import EventForecast, Strategy, price_event
    from kwe.live.polymarket_live import fee_schedule

    cfg = load_config()
    strat = Strategy.load(cfg)
    date = dt.date(2026, 11, 20)
    bounds = [(None, 5), (6, 6), (7, 7), (8, None)]
    ev = "PMHEGLC-20261120"
    rows = [
        {
            "market_ticker": ticker_for("high", "EGLC", date, lo, hi),
            "event_ticker": ev,
            "lower_f": lo,
            "upper_f": hi,
            "strike_type": "between",
            "yes_token": str(i),
            "label": f"{lo}°C",
            "date": date,
        }
        for i, (lo, hi) in enumerate(bounds)
    ]
    f = EventForecast(
        city_id="EGLC",
        event_ticker=ev,
        date=date,
        decision_id="D 07:00",
        rows=rows,
        p_model=[0.05, 0.15, 0.6, 0.2],
        asof=dt.datetime(2026, 11, 20, 8, tzinfo=dt.UTC),
        pmf_mean=7.0,
        pmf_std=1.0,
    )
    levels = [
        {"yes_bid": 0.04, "yes_bid_size": 100.0, "yes_ask": 0.06, "yes_ask_size": 100.0},
        {"yes_bid": 0.30, "yes_bid_size": 100.0, "yes_ask": 0.32, "yes_ask_size": 100.0},
        {"yes_bid": 0.40, "yes_bid_size": 100.0, "yes_ask": 0.42, "yes_ask_size": 100.0},
        {"yes_bid": 0.20, "yes_bid_size": 100.0, "yes_ask": 0.22, "yes_ask_size": 100.0},
    ]
    books, orders, _ = price_event(
        cfg, None, strat, f, f.asof, levels=levels, fees=fee_schedule(cfg, True)
    )
    assert len(books) == 4
    for o in orders:  # whatever is recommended carries the Polymarket fee and the event
        assert o["event_ticker"] == ev and o["fee"] == pytest.approx(
            0.01 * o["qty"] * o["price"] * (1 - o["price"]), abs=1e-6
        )
