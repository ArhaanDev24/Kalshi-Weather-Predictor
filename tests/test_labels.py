from __future__ import annotations

import datetime as dt

import polars as pl

from kwe.data.labels import build_labels, kalshi_interval
from kwe.ingest.kalshi import market_row
from kwe.markets.buckets import parse_bucket


def mk(lower, upper, result):
    return {"lower_f": lower, "upper_f": upper, "result": result}


def test_interval_from_exhaustive_ladder():
    ladder = [mk(None, 60, "no"), mk(61, 62, "yes"), mk(63, 64, "no"), mk(65, None, "no")]
    assert kalshi_interval(ladder) == (61, 62, "ok")
    assert kalshi_interval([mk(None, 60, "yes"), mk(61, None, "no")]) == (None, 60, "ok")


def test_interval_from_legacy_threshold_markets():
    # Two "greater than" markets can both be YES: T > 56 and T > 58  =>  T >= 59.
    assert kalshi_interval([mk(57, None, "yes"), mk(59, None, "yes")]) == (59, None, "ok")
    assert kalshi_interval([mk(57, None, "yes"), mk(59, None, "no")]) == (57, 58, "ok")
    assert kalshi_interval([mk(57, None, "no")]) == (None, 56, "ok")


def test_interval_flags_unsettled_and_inconsistent():
    assert kalshi_interval([mk(57, None, "yes"), mk(59, None, None)])[2] == "unsettled"
    assert kalshi_interval([mk(None, 60, "yes"), mk(61, 62, "yes")])[2] == "inconsistent_results"


def test_labels_from_fixture_events_cross_checked_with_cli(fixture_markets):
    rows = [market_row(m, "nyc", "historical") for m in fixture_markets]
    markets = pl.DataFrame(rows, infer_schema_length=None).unique("market_ticker")
    cli = pl.DataFrame(
        {
            "date": [dt.date(2026, 9, 5), dt.date(2025, 1, 15), dt.date(2023, 6, 15)],
            "tmax_f_cli": [79, 32, 99],
            "cli_issued_at": [dt.datetime(2026, 9, 6, 6, tzinfo=dt.UTC)] * 3,
            "cli_report_type": ["final"] * 3,
        }
    )
    lab = {r["date"]: r for r in build_labels(markets, cli).iter_rows(named=True)}
    sep5 = lab[dt.date(2026, 9, 5)]  # TWC era, expiration_value published
    assert (sep5["kalshi_lower_f"], sep5["kalshi_upper_f"]) == (79, 80)
    assert sep5["tmax_f_kalshi"] == 79 and sep5["agree"] is True and sep5["tmax_f"] == 79
    assert sep5["settlement_source"] == "TWC" and sep5["known_at"] is not None
    jan15 = lab[dt.date(2025, 1, 15)]
    assert jan15["tmax_f"] == 32 and jan15["agree"] is True
    jun15 = lab[dt.date(2023, 6, 15)]  # CLI value outside Kalshi's YES bucket
    assert jun15["agree"] is False and "outside_kalshi_bucket" in jun15["reason"]
    assert jun15["tmax_f"] == 77  # Kalshi's own value is the label
    assert lab[dt.date(2026, 8, 20)]["reason"] == "no_cli_report"


def test_legacy_bracket_market_parses_from_rules():
    m = {
        "ticker": "HIGHNY-22MAY17-B75.5",
        "subtitle": "75-76°",
        "yes_sub_title": "75 to 76°",
        "rules_primary": "If the highest temperature recorded in Central Park, New York for "
        "May 17, 2022 ... is between 75-76°, then the market resolves to Yes.",
    }
    b = parse_bucket(m)
    assert (b.lower_f, b.upper_f, b.strike_type) == (75, 76, "between")


def test_rules_govern_when_legacy_subtitle_contradicts_them():
    """HIGHNY-21NOV23-T42: rules say 'strictly greater than 42', subtitle says '42 or higher'.
    Kalshi settled NO with expiration_value 42, which only the rules reproduce."""
    m = {
        "ticker": "HIGHNY-21NOV23-T42",
        "subtitle": ">41°",
        "yes_sub_title": "42° or higher",
        "rules_primary": "If the highest temperature recorded in Central Park, New York for "
        "November 23, 2021, is strictly greater than 42°, then ...",
        "result": "no",
        "expiration_value": "42",
    }
    import pytest

    from kwe.markets.buckets import BucketParseError

    with pytest.raises(BucketParseError):
        parse_bucket(m)  # strict: mismatch is an error
    b = parse_bucket(m, strict=False)
    assert (b.lower_f, b.upper_f) == (43, None)
    with pytest.raises(BucketParseError):  # no settlement evidence -> not tolerated
        parse_bucket({**m, "result": "", "expiration_value": ""}, strict=False)


def test_labels_use_each_citys_own_climate_report(fixture_markets):
    """Regression test: with several cities, an event must be cross-checked against its own
    city's report, not whichever city's row for that date was read last."""
    rows = [
        market_row(m, "nyc", "historical")
        for m in fixture_markets
        if m["event_ticker"] == "KXHIGHNY-26SEP05"
    ]
    markets = pl.DataFrame(rows, infer_schema_length=None)
    issued = dt.datetime(2026, 9, 6, 6, tzinfo=dt.UTC)
    cli = pl.DataFrame(
        {
            "city": ["nyc", "den"],
            "date": [dt.date(2026, 9, 5)] * 2,
            "tmax_f_cli": [79, 95],
            "cli_issued_at": [issued] * 2,
            "cli_report_type": ["final"] * 2,
        }
    )
    for frame in (cli, cli.reverse()):
        lab = build_labels(markets, frame).row(0, named=True)
        assert lab["tmax_f_cli"] == 79 and lab["agree"] is True
