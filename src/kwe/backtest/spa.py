"""Data-snooping tests for a strategy search: White's Reality Check and Hansen's SPA test.

Given the daily P&L of every strategy variant that was tried (rows = days, columns =
variants) and a benchmark of zero profit, both test the null that *no* variant has a
positive expected daily P&L, accounting for the fact that the best one was picked from many.
Resampling uses the stationary bootstrap (Politis and Romano, 1994) with geometric block
lengths, so serial dependence across days is kept.

Hansen (2005): statistic T = max_k max(0, sqrt(n) * mean_k / omega_k), with omega_k the
bootstrap standard deviation of sqrt(n) * mean_k. Three recentrings give three p-values:
``upper`` (recentre at zero for every variant: White's Reality Check with studentisation),
``consistent`` (recentre only variants whose t-statistic exceeds -sqrt(2 log log n)) and
``lower`` (recentre at min(mean_k, 0)). Hansen recommends the consistent one.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray


def stationary_bootstrap_indices(
    n: int, mean_block: float, reps: int, rng: np.random.Generator
) -> NDArray[np.int64]:
    """``reps`` x ``n`` index matrix of stationary-bootstrap resamples (wrapping at the end)."""
    p = 1.0 / max(mean_block, 1.0)
    idx = np.empty((reps, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, size=reps)
    starts = rng.random((reps, n)) < p
    fresh = rng.integers(0, n, size=(reps, n))
    for t in range(1, n):
        idx[:, t] = np.where(starts[:, t], fresh[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def spa_test(
    pnl: NDArray[np.float64],
    *,
    reps: int = 2000,
    mean_block: float = 7.0,
    seed: int = 0,
) -> dict[str, Any]:
    """Reality Check and SPA p-values for ``pnl`` (days x variants) against zero profit."""
    x = np.asarray(pnl, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] < 10 or x.shape[1] < 1:
        raise ValueError("pnl must be a (days >= 10) x (variants >= 1) array")
    n = x.shape[0]
    rng = np.random.default_rng(seed)
    idx = stationary_bootstrap_indices(n, mean_block, reps, rng)
    mean = x.mean(axis=0)
    # Bootstrap means of every variant: reps x k.
    boot = np.stack([x[i].mean(axis=0) for i in idx])
    omega = np.sqrt(n) * boot.std(axis=0, ddof=1)
    # Variants with no variation (e.g. never traded) carry no information: drop them.
    live = omega > 1e-12
    if not live.any():
        raise ValueError("no variant has any variation in daily P&L")
    mean, boot, omega = mean[live], boot[:, live], omega[live]
    t_obs = np.sqrt(n) * mean / omega
    stat = float(max(0.0, t_obs.max()))
    threshold = -np.sqrt(2.0 * np.log(np.log(n)))
    centres = {
        "upper": np.zeros_like(mean),
        "consistent": np.where(t_obs <= threshold, mean, 0.0),
        "lower": np.minimum(mean, 0.0),
    }
    out: dict[str, Any] = {
        "statistic": stat,
        "n_days": n,
        "n_variants": int(live.sum()),
        "n_variants_dropped_constant": int((~live).sum()),
        "best_variant": int(np.flatnonzero(live)[int(np.argmax(t_obs))]),
        "best_mean": float(mean[int(np.argmax(t_obs))]),
        "best_t": float(t_obs.max()),
        "reps": reps,
        "mean_block": mean_block,
    }
    for name, mu in centres.items():
        # Recentred bootstrap statistic: max_k max(0, sqrt(n) (mean*_k - mean_k + mu_k)/omega_k).
        z = np.sqrt(n) * (boot - mean + mu) / omega
        t_star = np.maximum(z.max(axis=1), 0.0)
        out[f"p_{name}"] = float((t_star >= stat).mean())
    out["p_reality_check"] = out["p_upper"]
    return out


__all__ = ["spa_test", "stationary_bootstrap_indices"]
