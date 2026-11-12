from __future__ import annotations

import datetime as dt
import math

import pytest

from kwe.markets.buckets import (
    Bucket,
    BucketParseError,
    bucket_from_subtitle,
    event_date,
    is_exhaustive,
    parse_bucket,
)


def test_every_fixture_market_parses(fixture_markets):
    assert len(fixture_markets) > 60
    shapes = set()
    for m in fixture_markets:
        b = parse_bucket(m)
        shapes.add(b.strike_type)
    assert shapes == {"between", "greater", "less"}


def test_between_bucket_bounds():
    m = {
        "ticker": "KXHIGHNY-26NOV10-B61.5",
        "strike_type": "between",
        "floor_strike": 61,
        "cap_strike": 62,
        "yes_sub_title": "61° to 62°",
    }
    b = parse_bucket(m)
    assert (b.lower_f, b.upper_f) == (61, 62)
    assert b.continuous_interval == (60.5, 62.5)
    assert b.position == "middle"


def test_tails_are_strict_inequalities():
    less = parse_bucket(
        {
            "ticker": "KXHIGHNY-26NOV10-T61",
            "strike_type": "less",
            "cap_strike": 61,
            "yes_sub_title": "60° or below",
        }
    )
    assert (less.lower_f, less.upper_f) == (None, 60)
    assert less.continuous_interval == (-math.inf, 60.5)
    more = parse_bucket(
        {
            "ticker": "KXHIGHNY-26NOV10-T68",
            "strike_type": "greater",
            "floor_strike": 68,
            "yes_sub_title": "69° or above",
        }
    )
    assert (more.lower_f, more.upper_f) == (69, None)
    assert more.continuous_interval == (68.5, math.inf)
    assert less.position == "lower_tail" and more.position == "upper_tail"


def test_legacy_market_without_structured_fields():
    m = {
        "ticker": "HIGHNY-21AUG06-T86",
        "subtitle": ">86°",
        "rules_primary": "If the highest temperature recorded in Central Park, New York on "
        "August 6, 2021 is strictly greater than 86°F, then ...",
    }
    b = parse_bucket(m)
    assert (b.lower_f, b.upper_f) == (87, None)


def test_subtitle_cross_check_catches_disagreement():
    m = {
        "ticker": "X-26NOV10-B61.5",
        "strike_type": "between",
        "floor_strike": 61,
        "cap_strike": 62,
        "yes_sub_title": "63° to 64°",
    }
    with pytest.raises(BucketParseError):
        parse_bucket(m)


def test_unknown_strike_type_raises():
    with pytest.raises(BucketParseError):
        parse_bucket({"ticker": "X-26NOV10-B1", "strike_type": "structured"})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("61° to 62°", (61, 62)),
        ("60° or below", (None, 60)),
        ("69° or above", (69, None)),
        ("23° or higher", (23, None)),
        (">86°", (87, None)),
        ("nonsense", None),
    ],
)
def test_subtitle_parser(text, expected):
    b = bucket_from_subtitle(text)
    assert (None if b is None else (b.lower_f, b.upper_f)) == expected


def test_event_ladders_in_fixtures_are_exhaustive(fixture_markets):
    by_event: dict[str, list[Bucket]] = {}
    for m in fixture_markets:
        by_event.setdefault(m["event_ticker"], []).append(parse_bucket(m))
    ladders = {k: v for k, v in by_event.items() if len(v) >= 6}
    assert len(ladders) >= 6
    for ev, buckets in ladders.items():
        assert is_exhaustive(buckets), ev
        for t in range(-20, 121):
            assert sum(b.contains(t) for b in buckets) == 1
    singles = [v for v in by_event.values() if len(v) == 1]
    assert singles and not any(is_exhaustive(v) for v in singles)


def test_event_date():
    assert event_date("KXHIGHNY-26NOV10") == dt.date(2026, 11, 10)
    assert event_date("HIGHNY-21AUG06") == dt.date(2021, 8, 6)
    with pytest.raises(BucketParseError):
        event_date("KXHIGHNY")
