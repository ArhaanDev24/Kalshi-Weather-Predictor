"""Diebold-Mariano test of equal predictive accuracy with HAC (Newey-West) errors."""

from __future__ import annotations

import numpy as np
import statsmodels.api as sm
from numpy.typing import NDArray


def newey_west_lags(n: int) -> int:
    return int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))


def diebold_mariano(loss_a: NDArray[np.float64], loss_b: NDArray[np.float64]) -> dict[str, float]:
    """Test H0: E[loss_a - loss_b] = 0 on a time-ordered series (one value per day).

    Negative ``mean_diff`` means forecaster A has the lower (better) loss.
    """
    d = np.asarray(loss_a, dtype=np.float64) - np.asarray(loss_b, dtype=np.float64)
    n = d.size
    if n < 10 or np.allclose(d, d[0]):
        return {
            "mean_diff": float(d.mean()) if n else float("nan"),
            "se": float("nan"),
            "stat": float("nan"),
            "p_value": float("nan"),
            "n": float(n),
        }
    res = sm.OLS(d, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": newey_west_lags(n)})
    return {
        "mean_diff": float(res.params[0]),
        "se": float(res.bse[0]),
        "stat": float(res.tvalues[0]),
        "p_value": float(res.pvalues[0]),
        "n": float(n),
    }
