"""Reality Check / SPA test on synthetic P&L with known answers."""

from __future__ import annotations

import numpy as np
import pytest

from kwe.backtest.spa import spa_test, stationary_bootstrap_indices


def test_stationary_bootstrap_keeps_runs_of_consecutive_days():
    rng = np.random.default_rng(1)
    idx = stationary_bootstrap_indices(500, 10.0, 50, rng)
    assert idx.shape == (50, 500) and idx.min() >= 0 and idx.max() < 500
    # With mean block length 10, about 90% of steps continue the current block.
    cont = (np.diff(idx, axis=1) % 500 == 1).mean()
    assert 0.85 < cont < 0.95


def test_no_skill_search_is_not_significant():
    """Many zero-mean variants: the best one looks good, but the tests account for the search."""
    rng = np.random.default_rng(2)
    x = rng.normal(0.0, 1.0, size=(600, 150))
    best_naive_t = (np.sqrt(600) * x.mean(0) / x.std(0, ddof=1)).max()
    assert best_naive_t > 2.0  # the naive best variant would look "significant"
    r = spa_test(x, reps=500, mean_block=5.0, seed=3)
    assert r["p_consistent"] > 0.10 and r["p_reality_check"] > 0.10


def test_real_edge_is_detected():
    rng = np.random.default_rng(4)
    x = rng.normal(0.0, 1.0, size=(600, 50))
    x[:, 7] += 0.4  # one variant with a genuine positive mean
    r = spa_test(x, reps=500, mean_block=5.0, seed=5)
    assert r["best_variant"] == 7
    assert r["p_consistent"] < 0.01


def test_p_values_are_ordered_and_constant_variants_dropped():
    rng = np.random.default_rng(6)
    x = rng.normal(0.02, 1.0, size=(300, 20))
    x[:, 3] = 0.0  # a variant that never traded
    x[:, 5] -= 0.5  # a very poor variant, recentred differently by the three versions
    r = spa_test(x, reps=400, mean_block=5.0, seed=7)
    assert r["n_variants_dropped_constant"] == 1 and r["n_variants"] == 19
    assert r["p_lower"] <= r["p_consistent"] <= r["p_upper"]


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        spa_test(np.zeros((5, 3)))
    with pytest.raises(ValueError):
        spa_test(np.zeros((50, 3)))
