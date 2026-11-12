from __future__ import annotations

import datetime as dt

import polars as pl
import pytest

from kwe.data.storage import SchemaError, validate
from kwe.ingest.kalshi import (
    market_row,
    normalize_candle,
    parse_ts,
    settlement_source,
    stitch_candles,
    stitch_markets,
)
from tests.conftest import load_fixture


def test_candles_carry_bid_and_ask_in_both_tiers():
    live = load_fixture("kalshi/candles_live_60.json")["candlesticks"]
    hist = load_fixture("kalshi/hist_candles_KXHIGHNY-25JAN15-B31.5_60.json")["candlesticks"]
    a = normalize_candle(live[5])  # live tier: "*_dollars" / "*_fp" field names
    b = normalize_candle(hist[len(hist) // 2])  # historical tier: bare field names
    for row in (a, b):
        assert row["yes_bid"] is not None and row["yes_ask"] is not None
        assert 0 <= row["yes_bid"] <= row["yes_ask"] <= 1
        assert row["ts"].tzinfo is not None
    assert a["yes_bid"] == 0.68 and a["yes_ask"] == 0.69 and a["last"] == 0.69
    assert a["volume"] == pytest.approx(119.17) and a["open_interest"] == pytest.approx(496.06)


def test_candle_without_trades_has_null_last_but_valid_quote():
    hist = load_fixture("kalshi/hist_candles_HIGHNY-23JUN15-B79.5_60.json")["candlesticks"]
    quiet = next(c for c in hist if c["price"]["close"] is None)
    row = normalize_candle(quiet)
    assert row["last"] is None and row["volume"] == 0.0
    assert row["yes_bid"] is not None and row["yes_ask"] is not None


def test_stitch_candles_across_cutoff_has_no_gaps_or_duplicates():
    """Split one market's candles at an arbitrary boundary with a two-candle overlap, as
    happens when a market straddles the live/historical cutoff, then stitch."""
    hist = load_fixture("kalshi/hist_candles_KXHIGHNY-25JAN15-B31.5_60.json")["candlesticks"]
    k = len(hist) // 2
    older, newer = hist[: k + 1], hist[k - 1 :]
    stitched = stitch_candles(live=newer, historical=older)
    ts = [r["ts"] for r in stitched]
    assert len(ts) == len(set(ts)) == len(hist)  # no duplicates, no gaps
    assert ts == sorted(ts)
    expected = [dt.datetime.fromtimestamp(c["end_period_ts"], dt.UTC) for c in hist]
    assert ts == expected
    by_ts = {r["ts"]: r for r in stitched}
    assert by_ts[expected[k]]["source"] == "historical"  # archive wins overlaps
    assert by_ts[expected[-1]]["source"] == "live"


def test_stitch_markets_dedupes_and_detects_conflicts():
    hist = load_fixture("kalshi/historical_markets_KXHIGHNY-26SEP05.json")["markets"]
    live = [dict(m) for m in hist[:2]]
    stitched = stitch_markets(live=live, historical=hist)
    assert len(stitched) == len(hist)
    assert all(src == "historical" for _, src in stitched)
    extra = dict(hist[0], ticker="KXHIGHNY-26SEP06-B79.5")
    assert "live" in [s for _, s in stitch_markets([extra], hist)]
    bad = dict(hist[0], result="yes" if hist[0]["result"] == "no" else "no")
    with pytest.raises(ValueError):
        stitch_markets([bad], hist)


def test_market_rows_validate_against_schema(fixture_markets):
    rows = [market_row(m, "nyc", "historical") for m in fixture_markets]
    df = pl.DataFrame(rows, infer_schema_length=None).unique("market_ticker")
    out = validate("markets", df)
    assert out.height == df.height
    assert set(out["settlement_source"].unique()) == {"NWS", "TWC"}
    with pytest.raises(SchemaError):
        validate("markets", pl.concat([df, df.head(1)]))  # duplicate primary key
    with pytest.raises(SchemaError):
        validate("markets", df.drop("result"))


def test_settlement_source_regimes():
    assert (
        settlement_source(
            "... recorded in Central Park, New York ... National Weather "
            "Service's Daily Climate Report ..."
        )
        == "NWS"
    )
    assert (
        settlement_source("... at New York City (CLINYC) ... according to The Weather Company ...")
        == "TWC"
    )
    # Real wording of older Chicago markets (HIGHCHI-24FEB27-T78).
    assert (
        settlement_source(
            "If the highest temperature recorded at Chicago Midway, IL for February 27, 2024, "
            "is greater than 78° according to the NWS's Daily Climate Report, then the market "
            "resolves to Yes."
        )
        == "NWS"
    )
    assert settlement_source("something else") == "UNKNOWN"


def test_expiration_value_is_exposed():
    m = load_fixture("kalshi/historical_markets_KXHIGHNY-26SEP05.json")["markets"][0]
    assert market_row(m, "nyc", "historical")["expiration_value"] == 79.0
    assert parse_ts("2026-11-11T06:00:00Z") == dt.datetime(2026, 11, 11, 6, tzinfo=dt.UTC)
    assert parse_ts("") is None


def test_historical_cutoff_fixture_shape():
    cut = load_fixture("kalshi/historical_cutoff.json")
    assert {"market_settled_ts", "trades_created_ts"} <= set(cut)


def test_candle_timestamp_is_the_end_of_its_period():
    """A candle stamped ``end_period_ts`` aggregates trades in (end - interval, end].

    Checked against the complete recorded trade tape of one market: every candle's volume
    equals the trades in the window *ending* at its timestamp, and (almost) never the window
    starting there. This is what makes "last candle at or before the decision" lookahead-free.
    """
    tape = load_fixture("kalshi/trades_full_KXHIGHNY-26NOV10-B61.5.json")["trades"]
    trades = [
        (dt.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp(), float(q))
        for t, q, _ in tape
    ]
    for name, width in (("candles_live_1.json", 60), ("candles_live_60.json", 3600)):
        candles = [
            c for c in load_fixture(f"kalshi/{name}")["candlesticks"] if float(c["volume_fp"]) > 0
        ]
        assert len(candles) > 30
        ends = starts = 0
        for c in candles:
            e, v = c["end_period_ts"], float(c["volume_fp"])
            ends += abs(sum(q for ts, q in trades if e - width < ts <= e) - v) < 0.02
            starts += abs(sum(q for ts, q in trades if e <= ts < e + width) - v) < 0.02
        assert ends == len(candles)
        assert starts < 0.05 * len(candles)


def test_non_numeric_expiration_value_is_treated_as_missing():
    """Some markets carry free text in expiration_value; it must not break ingestion."""
    m = dict(load_fixture("kalshi/historical_markets_KXHIGHNY-26SEP05.json")["markets"][0])
    for text in ("70° to 71°", "84. Although the Daily Climate Report was not finalized"):
        row = market_row({**m, "expiration_value": text}, "nyc", "historical")
        assert row["expiration_value"] is None
        assert row["result"] in ("yes", "no")


def test_dates_with_two_events_are_excluded_and_logged():
    import datetime as dt

    from kwe.ingest.kalshi import drop_duplicate_dates

    d1, d2 = dt.date(2024, 2, 27), dt.date(2024, 2, 28)
    events = pl.DataFrame(
        {"event_ticker": ["E-A", "E-B", "E-2-B"], "date": [d1, d2, d2]},
    )
    markets = pl.DataFrame(
        {
            "market_ticker": ["E-A-T1", "E-B-T1", "E-2-B-T1"],
            "event_ticker": ["E-A", "E-B", "E-2-B"],
        }
    )
    prices = pl.DataFrame({"market_ticker": ["E-A-T1", "E-B-T1", "E-2-B-T1"], "yes_bid": [1, 2, 3]})
    m, e, p, notes = drop_duplicate_dates(markets, events, prices)
    assert e["event_ticker"].to_list() == ["E-A"]
    assert m["market_ticker"].to_list() == ["E-A-T1"]
    assert p["market_ticker"].to_list() == ["E-A-T1"]
    assert sorted(n["event_ticker"] for n in notes) == ["E-2-B", "E-B"]
    assert all("more than one event" in n["reason"] for n in notes)
    # nothing changes when every date has one event
    m2, e2, p2, n2 = drop_duplicate_dates(m, e, p)
    assert (e2.height, m2.height, p2.height, n2) == (1, 1, 1, [])
