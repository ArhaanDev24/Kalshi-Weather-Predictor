from __future__ import annotations

import numpy as np
import pytest

from kwe.eval.scores import (
    brier,
    crps_normal,
    crps_pmf,
    log_loss,
    murphy_decomposition,
    rps,
    skill_score,
)
from kwe.models.pmf import Pmf, from_normal


def test_crps_normal_reference_value():
    # CRPS(N(0,1), y=0) = 2*phi(0) - 1/sqrt(pi) = 0.233695...
    v = crps_normal(np.array([0.0]), np.array([1.0]), np.array([0.0]))[0]
    assert v == pytest.approx(0.2336949772, abs=1e-9)


def test_crps_pmf_known_cases():
    assert crps_pmf(Pmf(5, np.array([1.0])), 5) == 0.0
    assert crps_pmf(Pmf(5, np.array([1.0])), 8) == pytest.approx(3.0)   # |x - y| for a point mass
    assert crps_pmf(Pmf(5, np.array([1.0])), 1) == pytest.approx(4.0)
    assert crps_pmf(Pmf(0, np.array([0.5, 0.5])), 0) == pytest.approx(0.25)


def test_crps_pmf_matches_energy_form():
    rng = np.random.default_rng(0)
    p = rng.random(12)
    pmf = Pmf(40, p / p.sum())
    x = pmf.support.astype(float)
    for y in (38, 44, 55):
        e1 = float(np.sum(pmf.p * np.abs(x - y)))
        e2 = float(np.sum(pmf.p[:, None] * pmf.p[None, :] * np.abs(x[:, None] - x[None, :])))
        assert crps_pmf(pmf, y) == pytest.approx(e1 - 0.5 * e2, abs=1e-12)


def test_discretised_normal_crps_close_to_closed_form():
    pmf = from_normal(60.0, 8.0, -30, 130)
    closed = crps_normal(np.array([60.0]), np.array([8.0]), np.array([63.0]))[0]
    assert crps_pmf(pmf, 63) == pytest.approx(closed, rel=0.01)


def test_log_loss_and_rps():
    p = np.array([0.1, 0.6, 0.3])
    assert log_loss(p, 1, 1e-6) == pytest.approx(-np.log(0.6), abs=1e-5)
    assert log_loss(np.array([0.0, 1.0]), 0, 1e-4) == pytest.approx(-np.log(1e-4 / (1 + 1e-4)))
    assert rps(p, 1) == pytest.approx(0.1**2 + (0.7 - 1.0) ** 2)
    assert rps(np.array([0.0, 1.0, 0.0]), 1) == 0.0


def test_murphy_decomposition_identity():
    rng = np.random.default_rng(1)
    p = rng.random(5000)
    y = (rng.random(5000) < p).astype(float)
    m = murphy_decomposition(p, y, 10)
    assert m["brier_binned"] == pytest.approx(
        m["reliability"] - m["resolution"] + m["uncertainty"], abs=1e-12)
    assert m["reliability"] < 0.002           # forecasts are calibrated by construction
    assert m["brier"] == pytest.approx(brier(p, y))
    assert skill_score(0.5, 1.0) == 0.5
