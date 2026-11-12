from __future__ import annotations

import numpy as np
import pytest
from scipy.stats import norm

from kwe.markets.buckets import parse_bucket
from kwe.models.pmf import (
    Pmf,
    soft_floor,
    convolve_error,
    from_counts,
    from_mixture,
    from_normal,
    from_quantiles,
)

LO, HI = -30, 130


def test_integer_rounding_convention():
    """Bucket 58-59 corresponds to continuous T in [57.5, 59.5)."""
    pmf = from_normal(58.3, 2.1, LO, HI)
    expected = norm.cdf(59.5, 58.3, 2.1) - norm.cdf(57.5, 58.3, 2.1)
    assert pmf.prob(58, 59) == pytest.approx(expected, abs=1e-12)
    assert pmf.prob(None, 57) == pytest.approx(norm.cdf(57.5, 58.3, 2.1), abs=1e-12)
    assert pmf.prob(60, None) == pytest.approx(1 - norm.cdf(59.5, 58.3, 2.1), abs=1e-12)


@pytest.mark.parametrize("builder", ["normal", "mixture", "quantiles", "counts", "extreme"])
def test_pmf_sums_to_one(builder):
    if builder == "normal":
        pmf = from_normal(71.2, 3.0, LO, HI)
    elif builder == "mixture":
        pmf = from_mixture(np.array([60.0, 63.5, 70.1]), 1.5, LO, HI)
    elif builder == "quantiles":
        lv = np.linspace(0.05, 0.95, 19)
        pmf = from_quantiles(lv, norm.ppf(lv, 50, 4)[::-1].copy(), LO, HI)
    elif builder == "counts":
        pmf = from_counts(np.array([55.0, 56.0, 56.0, 61.0]), LO, HI, 1.5)
    else:
        pmf = from_normal(400.0, 0.01, LO, HI)  # far outside the support: tails absorb it
    assert abs(pmf.p.sum() - 1.0) < 1e-9
    assert (pmf.p >= 0).all()


def test_bucket_probabilities_sum_to_one_for_fixture_events(fixture_markets):
    pmf = from_normal(62.4, 2.7, LO, HI)
    by_event: dict[str, list] = {}
    for m in fixture_markets:
        by_event.setdefault(m["event_ticker"], []).append(parse_bucket(m))
    n = 0
    for buckets in by_event.values():
        if len(buckets) < 6:
            continue
        total = sum(pmf.prob(b.lower_f, b.upper_f) for b in buckets)
        assert abs(total - 1.0) < 1e-9
        n += 1
    assert n >= 6


def test_quantile_monotonicity_is_enforced():
    lv = np.linspace(0.05, 0.95, 19)
    crossed = norm.ppf(lv, 70, 3)
    crossed[[3, 4]] = crossed[[4, 3]]
    a = from_quantiles(lv, crossed, LO, HI)
    b = from_quantiles(lv, np.sort(crossed), LO, HI)
    assert np.allclose(a.p, b.p)
    assert (np.diff(a.cdf()) >= -1e-12).all()
    assert a.mean() == pytest.approx(70, abs=0.3)


def test_truncation_renormalises():
    pmf = from_normal(60.0, 3.0, LO, HI)
    t = pmf.truncate_below(62)
    assert t.prob(None, 61) == 0.0
    assert abs(t.p.sum() - 1.0) < 1e-9
    assert t.prob_at(63) == pytest.approx(pmf.prob_at(63) / pmf.prob(62, None))
    assert pmf.truncate_below(LO) is pmf
    far = pmf.truncate_below(HI + 5)
    assert far.prob_at(HI + 5) == 1.0


def test_pmf_validation():
    with pytest.raises(ValueError):
        Pmf(0, np.array([0.5, 0.4]))
    with pytest.raises(ValueError):
        Pmf(0, np.array([1.5, -0.5]))


def test_convolve_error_shifts_distribution():
    err = Pmf(-1, np.array([0.25, 0.5, 0.25]))
    out = convolve_error(70.4, err.lo, err.p, LO, HI)
    assert out.prob_at(69) == pytest.approx(0.25)
    assert out.prob_at(70) == pytest.approx(0.5)
    assert abs(out.p.sum() - 1) < 1e-12


def test_soft_floor_keeps_calibrated_mass_below_floor():
    pmf = from_normal(60.0, 3.0, LO, HI)
    s = soft_floor(pmf, 62, 0.01)
    assert abs(s.p.sum() - 1.0) < 1e-9
    assert s.prob(None, 61) == pytest.approx(0.01)
    assert s.prob(62, None) == pytest.approx(0.99)
    # shape above the floor is the hard truncation, scaled
    hard = pmf.truncate_below(62)
    assert s.prob_at(64) == pytest.approx(0.99 * hard.prob_at(64))
    # most of the below-floor mass sits just under the floor
    assert s.prob_at(61) > s.prob_at(58) > 0
    assert np.allclose(soft_floor(pmf, 62, 0.0).p, hard.p)
    assert soft_floor(pmf, LO, 0.01) is pmf
