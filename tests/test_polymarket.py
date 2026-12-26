"""Polymarket parsing, fees and books (no network)."""

from __future__ import annotations

import datetime as dt
import json

import pytest

from kwe.ingest.polymarket import event_date, event_rows, parse_bucket, settlement_era
from kwe.live.account import Settings, fee_for, size_ticket, venue_of
from kwe.live.polymarket_live import best_levels


def test_parse_bucket_labels():
    assert parse_bucket("75–76°F") == (75, 76)
    assert parse_bucket("26-27°F") == (26, 27)
    assert parse_bucket("74°F or below") == (None, 74)
    assert parse_bucket("85°F or higher") == (85, None)
    with pytest.raises(ValueError):
        parse_bucket("<29°F")  # ambiguous early label (the next bucket starts at 30): excluded


def test_event_date_from_title_with_year_nearest_end_date():
    assert event_date(
        {"title": "Highest temperature in NYC on July 15?", "endDate": "2025-07-15T12:00:00Z"}
    ) == dt.date(2025, 7, 15)
    # endDate a day off (seen in the data) does not move the observation date.
    assert event_date(
        {"title": "Highest temperature in NYC on May 12?", "endDate": "2025-05-13T12:00:00Z"}
    ) == dt.date(2025, 5, 12)
    # Year boundary: a 31 Dec event whose endDate falls on 1 Jan.
    assert event_date(
        {"title": "Highest temperature in NYC on December 31?", "endDate": "2026-01-01T12:00:00Z"}
    ) == dt.date(2025, 12, 31)


def _market(label, win, *, fees=True):
    return {
        "id": label,
        "groupItemTitle": label,
        "outcomes": json.dumps(["Yes", "No"]),
        "outcomePrices": json.dumps(["1", "0"] if win else ["0", "1"]),
        "clobTokenIds": json.dumps([f"y-{label}", f"n-{label}"]),
        "conditionId": f"c-{label}",
        "umaResolutionStatus": "resolved",
        "createdAt": "2026-11-08T10:00:00Z",
        "closedTime": "2026-11-11 06:09:56+00",
        "feesEnabled": fees,
        "feeSchedule": {"rate": 0.05},
    }


def _event(slug, title, markets, desc="aviationweather.gov METAR"):
    return {
        "slug": slug,
        "title": title,
        "endDate": "2026-11-10T12:00:00Z",
        "closed": True,
        "version": "v1",
        "markets": markets,
        "description": desc,
    }


def test_event_rows_resolution_duplicates_and_bad_winner_counts():
    t = "Highest temperature in NYC on November 10?"
    ok = _event(
        "highest-temperature-in-nyc-on-november-10-2026",
        t,
        [
            _market("51°F or below", False),
            _market("52-53°F", True),
            _market("54°F or higher", False),
        ],
    )
    dup = _event(
        "arch-highest-temperature-in-nyc-on-november-10-2026", t, [_market("52-53°F", True)]
    )
    test = _event(
        "polyv2-highest-temperature-in-nyc-on-november-10-2026", t, [_market("52-53°F", True)]
    )
    rows, notes = event_rows("nyc", [dup, test, ok])
    assert len(rows) == 3 and {r["slug"] for r in rows} == {ok["slug"]}
    assert [r["result"] for r in rows] == ["no", "yes", "no"]
    assert rows[1]["lower_f"] == 52 and rows[1]["upper_f"] == 53 and rows[0]["lower_f"] is None
    assert rows[0]["event_ticker"] == "PMNYC-20261110" and rows[0]["fee_rate"] == 0.05
    assert any("duplicate" in n for n in notes)
    two = _event(
        "highest-temperature-in-nyc-on-november-11-2026",
        "Highest temperature in NYC on November 11?",
        [_market("51°F or below", True), _market("52°F or higher", True)],
    )
    rows, notes = event_rows("nyc", [two])
    assert all(r["result"] is None for r in rows) and any("2 winning" in n for n in notes)


def test_settlement_era():
    assert settlement_era({"description": "Wunderground ... KLGA"}) == "Wunderground"
    assert (
        settlement_era({"resolutionSource": "https://www.weather.gov/wrh/timeseries?site=KLGA"})
        == "NWS timeseries"
    )
    assert (
        settlement_era({"resolutionSource": "https://aviationweather.gov/api/data/metar?ids=KLGA"})
        == "METAR"
    )


def test_best_levels_does_not_assume_sorted_lists():
    book = {
        "bids": [{"price": "0.40", "size": "10"}, {"price": "0.44", "size": "5"}],
        "asks": [{"price": "0.52", "size": "7"}, {"price": "0.47", "size": "3"}],
    }
    assert best_levels(book) == {
        "yes_bid": 0.44,
        "yes_bid_size": 5.0,
        "yes_ask": 0.47,
        "yes_ask_size": 3.0,
    }
    assert best_levels({})["yes_ask"] is None


def test_venue_fees_and_tickets():
    assert (
        venue_of("PMNYC-2026-11-17-58_59") == "polymarket"
        and venue_of("KXHIGHNY-26NOV18-B50.5") == "kalshi"
    )
    assert fee_for(0.5, 100, "polymarket") == pytest.approx(
        0.25
    )  # 0.01 x 100 x 0.25 (rate since 20 Nov 2026), not rounded to cents
    assert fee_for(0.2, 1, "polymarket") == pytest.approx(0.0016)
    assert fee_for(0.2, 1, "kalshi") == pytest.approx(0.02)
    order = {
        "market_ticker": "PMNYC-2026-11-17-58_59",
        "side": "yes",
        "price": 0.2,
        "win_prob": 0.3,
        "qty_desired": 600.0,
        "displayed_depth": 1000.0,
        "venue": "polymarket",
        "url": "https://polymarket.com/event/x",
    }
    t = size_ticket(order, Settings(500, 1000, 1000, 0.25), 0)
    assert t["venue"] == "polymarket" and t["series_url"].startswith("https://polymarket.com/")
    assert t["qty"] == 30 and t["fee"] == pytest.approx(0.01 * 30 * 0.2 * 0.8)


def test_december_2026_label_and_resolution_formats():
    from kwe.ingest.polymarket import is_resolved
    from kwe.live.polymarket_global import parse_bucket as parse_any

    assert parse_bucket("34°F to 35°F") == (34, 35)
    assert parse_any("34°F to 35°F") == (34, 35, "F")
    assert parse_any("-3°F to -2°F") == (-3, -2, "F")
    assert parse_any("-3–-2°F") == (-3, -2, "F")
    # Protocol V2 markets carry no UMA status; a V1 market still in dispute is not resolved.
    assert is_resolved({"closed": True, "automaticallyResolved": True})
    assert is_resolved({"umaResolutionStatus": "resolved"})
    assert not is_resolved({"closed": True, "umaResolutionStatus": "proposed"})
    assert not is_resolved({"closed": True, "automaticallyResolved": None})


def test_weather_fee_rate_by_date():
    from kwe.config import load_config
    from kwe.markets.fees import DatedFees

    pm = load_config().polymarket
    fees = DatedFees(pm.fee_rate_at, balance_precision=pm.fee_precision)

    def fee(*at: int) -> float:
        return fees.taker_fee("any", dt.datetime(*at, tzinfo=dt.UTC), 0.5, 100)

    assert fee(2026, 3, 29) == 0
    assert fee(2026, 3, 30) == pytest.approx(1.25)
    assert fee(2026, 11, 20, 23, 58) == pytest.approx(1.25)
    assert fee(2026, 11, 20, 23, 59) == pytest.approx(0.25)


def test_price_history_never_looks_ahead(monkeypatch):
    """A served point is the first price of its window: it is usable only once the window ends,
    and the payout that closes a resolved series is dropped."""
    from kwe.config import load_config
    from kwe.ingest.polymarket import PolymarketClient

    c = PolymarketClient(load_config())
    data = [
        {"timestamp": 1000, "price": 0.4, "resolution_seconds": 300},
        {"timestamp": 1300, "price": 0.5, "resolution_seconds": 300},
        {"timestamp": 1600, "price": 1.0, "resolution_seconds": 0},
    ]
    monkeypatch.setattr(c.http, "get_json", lambda *a, **k: {"data": data})
    t = dt.datetime(2026, 11, 21, tzinfo=dt.UTC)
    assert c.price_history("abc", t, t) == [{"t": 1300, "p": 0.4}, {"t": 1600, "p": 0.5}]


def test_first_purchase_reads_only_later_taker_buys_of_the_same_side():
    from kwe.polymarket_execution import first_purchase

    t0 = dt.datetime(2026, 12, 16, 11, tzinfo=dt.UTC)

    def trade(minute: int, side: str, outcome: str, price: float) -> dict:
        ts = int((t0 + dt.timedelta(minutes=minute)).timestamp())
        return {"timestamp": ts, "side": side, "outcome": outcome, "price": price}

    trades = [
        trade(-5, "BUY", "Yes", 0.50),  # before the decision
        trade(0, "BUY", "Yes", 0.51),  # at the decision: not yet reachable
        trade(3, "SELL", "Yes", 0.40),  # a sale shows a bid, not an offer
        trade(4, "BUY", "No", 0.05),  # the other contract
        trade(37, "BUY", "Yes", 0.99),
        trade(50, "BUY", "Yes", 0.97),
        trade(61, "BUY", "Yes", 0.60),  # after the window
    ]
    end = t0 + dt.timedelta(minutes=60)
    assert first_purchase(trades, "yes", t0, end) == (0.99, [0.99, 0.97])
    assert first_purchase(trades[:4], "yes", t0, end) is None
