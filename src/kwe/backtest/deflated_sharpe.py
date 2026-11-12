"""Probabilistic and Deflated Sharpe Ratio (Bailey & López de Prado, 2014).

All Sharpe ratios here are *per period* (not annualised).
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.stats import kurtosis, norm, skew

EULER_GAMMA = 0.5772156649015329


def expected_max_sharpe(n_trials: int, var_trials: float) -> float:
    """Expected maximum Sharpe ratio among ``n_trials`` unskilled strategies."""
    if n_trials <= 1 or var_trials <= 0:
        return 0.0
    a = norm.ppf(1.0 - 1.0 / n_trials)
    b = norm.ppf(1.0 - 1.0 / (n_trials * np.e))
    return float(np.sqrt(var_trials) * ((1.0 - EULER_GAMMA) * a + EULER_GAMMA * b))


def probabilistic_sharpe(returns: NDArray[np.float64], sr_benchmark: float) -> float:
    """P(true Sharpe > ``sr_benchmark``) given sample length, skewness and kurtosis."""
    r = np.asarray(returns, dtype=np.float64)
    n = r.size
    sd = r.std(ddof=1) if n > 1 else 0.0
    if n < 3 or sd == 0:
        return float("nan")
    sr = r.mean() / sd
    g3 = float(skew(r))
    g4 = float(kurtosis(r, fisher=False))
    denom = np.sqrt(max(1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr**2, 1e-12))
    return float(norm.cdf((sr - sr_benchmark) * np.sqrt(n - 1) / denom))


def deflated_sharpe(
    returns: NDArray[np.float64], trial_sharpes: NDArray[np.float64]
) -> dict[str, float]:
    """DSR of the selected strategy given the Sharpe ratios of every variant tried."""
    r = np.asarray(returns, dtype=np.float64)
    trials = np.asarray(trial_sharpes, dtype=np.float64)
    trials = trials[np.isfinite(trials)]
    n_trials = int(trials.size)
    var_trials = float(trials.var(ddof=1)) if n_trials > 1 else 0.0
    sr0 = expected_max_sharpe(n_trials, var_trials)
    sd = r.std(ddof=1) if r.size > 1 else 0.0
    return {
        "sharpe_per_period": float(r.mean() / sd) if sd else float("nan"),
        "n_trials": float(n_trials),
        "var_trial_sharpes": var_trials,
        "expected_max_sharpe": sr0,
        "psr_vs_zero": probabilistic_sharpe(r, 0.0),
        "deflated_sharpe": probabilistic_sharpe(r, sr0),
    }
