from __future__ import annotations

import datetime as dt

import pytest

from kwe.markets.fees import FeeRule, FeeSchedule, model_fee, taker_fee
from tests.conftest import load_fixture

UTC = dt.UTC


def test_documented_rounding_example():
    """docs.kalshi.com 'Fee Rounding' worked example: revenue -$0.055, model fee $0.00363825
    -> trade fee $0.003639 and total fee exactly $0.005 for a 1-cent-precision account."""
    assert model_fee(0.055, 1, multiplier=1, coefficient=0.07) == pytest.approx(0.00363825)
    assert taker_fee(0.055, 1) == pytest.approx(0.005, abs=1e-12)


@pytest.mark.parametrize(
    ("price", "qty", "expected"),
    [
        (0.50, 100, 1.75),
        (0.50, 1, 0.02),
        (0.10, 10, 0.07),
        (0.99, 1, 0.01),
        (0.37, 23, 0.38),
        (0.01, 1, 0.01),
    ],
)
def test_taker_fee_table(price, qty, expected):
    # 0.07 * C * P * (1 - P), then rounded up to the next cent of total cost.
    assert taker_fee(price, qty) == pytest.approx(expected, abs=1e-9)


def test_fee_is_symmetric_and_zero_at_extremes():
    assert taker_fee(0.3, 50) == pytest.approx(taker_fee(0.7, 50))
    assert taker_fee(0.5, 0) == 0.0
    assert taker_fee(1.0, 10) == 0.0
    with pytest.raises(ValueError):
        taker_fee(1.2, 1)


def test_multiplier_scales_fee():
    assert taker_fee(0.5, 100, multiplier=0.5) == pytest.approx(0.88)  # 0.875 -> next cent
    assert taker_fee(0.5, 100, multiplier=0.0) == 0.0


def test_schedule_applies_rule_in_force_on_each_date():
    sched = FeeSchedule(
        FeeRule(dt.datetime.min.replace(tzinfo=UTC), "quadratic", 1.0),
        {
            "KXTEST": [
                FeeRule(dt.datetime(2025, 6, 1, tzinfo=UTC), "quadratic", 0.5),
                FeeRule(dt.datetime(2026, 1, 1, tzinfo=UTC), "quadratic", 2.0),
            ]
        },
    )
    assert sched.rule("KXTEST", dt.datetime(2025, 1, 1, tzinfo=UTC)).multiplier == 1.0
    assert sched.rule("KXTEST", dt.datetime(2025, 6, 1, tzinfo=UTC)).multiplier == 0.5
    assert sched.rule("KXTEST", dt.datetime(2026, 3, 1, tzinfo=UTC)).multiplier == 2.0
    assert sched.rule("OTHER", dt.datetime(2026, 3, 1, tzinfo=UTC)).multiplier == 1.0
    assert sched.taker_fee(
        "KXTEST", dt.datetime(2026, 3, 1, tzinfo=UTC), 0.5, 100
    ) == pytest.approx(3.5)


def test_schedule_from_recorded_api_response():
    changes = load_fixture("kalshi/fee_changes_hist.json")["series_fee_change_arr"]
    sched = FeeSchedule.from_api(changes, coefficient=0.07, balance_precision=0.01)
    one = changes[0]
    at = dt.datetime.fromisoformat(one["scheduled_ts"].replace("Z", "+00:00"))
    latest = max(
        (
            c
            for c in changes
            if c["series_ticker"] == one["series_ticker"]
            and c["scheduled_ts"] <= one["scheduled_ts"]
        ),
        key=lambda c: c["scheduled_ts"],
    )
    assert sched.rule(one["series_ticker"], at).multiplier == latest["fee_multiplier"]
    # No recorded change for the NYC series: the series default (quadratic x1) applies.
    assert sched.rule("KXHIGHNY", dt.datetime(2024, 1, 1, tzinfo=UTC)).multiplier == 1.0
