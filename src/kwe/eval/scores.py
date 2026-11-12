"""Proper scoring rules for integer-temperature and bucket forecasts."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from kwe.models.pmf import Pmf

Array = NDArray[np.float64]


def crps_pmf(pmf: Pmf, y: int) -> float:
    """CRPS of an integer-valued predictive distribution.

    For integer support, ``CRPS = Σ_k (F(k) - 1{y <= k})²`` (unit spacing), which equals
    ``E|X - y| - ½ E|X - X'|``.
    """
    lo, hi = min(pmf.lo, y), max(pmf.hi, y)
    p = np.zeros(hi - lo + 1)
    p[pmf.lo - lo : pmf.lo - lo + pmf.p.size] = pmf.p
    cdf = np.cumsum(p)
    ind = (np.arange(lo, hi + 1) >= y).astype(np.float64)
    return float(((cdf - ind) ** 2).sum())


def crps_normal(mu: Array, sigma: Array, y: Array) -> Array:
    """Closed-form CRPS of N(mu, sigma²) (Gneiting et al. 2005)."""
    from scipy.stats import norm

    z = (y - mu) / sigma
    out: Array = sigma * (z * (2 * norm.cdf(z) - 1) + 2 * norm.pdf(z) - 1 / np.sqrt(np.pi))
    return out


def log_loss(probs: Array, outcome_index: int, floor: float) -> float:
    """Multi-category log loss of one event; probabilities are floored then renormalised."""
    p = np.clip(probs, floor, None)
    p = p / p.sum()
    return float(-np.log(p[outcome_index]))


def rps(probs: Array, outcome_index: int) -> float:
    """Ranked probability score over ordered categories (not normalised by K-1)."""
    cdf = np.cumsum(probs)[:-1]
    obs = (np.arange(probs.size - 1) >= outcome_index).astype(np.float64)
    return float(((cdf - obs) ** 2).sum())


def brier(p: Array, y: Array) -> float:
    return float(np.mean((p - y) ** 2))


def skill_score(score: float, reference: float) -> float:
    """1 - score/reference: positive means better than the reference."""
    return 1.0 - score / reference if reference != 0 else float("nan")


def murphy_decomposition(p: Array, y: Array, bins: int) -> dict[str, float]:
    """Brier = reliability - resolution + uncertainty (Murphy 1973), on equal-width bins.

    The identity is exact for the binned forecasts; ``brier_binned`` is reported alongside the
    raw Brier score so the within-bin variance term is visible.
    """
    edges = np.linspace(0.0, 1.0, bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    base = float(y.mean())
    rel = res = 0.0
    n = p.size
    pbin = np.zeros(n)
    for b in range(bins):
        m = idx == b
        if not m.any():
            continue
        pk, ok = float(p[m].mean()), float(y[m].mean())
        pbin[m] = pk
        rel += m.sum() / n * (pk - ok) ** 2
        res += m.sum() / n * (ok - base) ** 2
    unc = base * (1 - base)
    return {
        "brier": brier(p, y),
        "brier_binned": brier(pbin, y),
        "reliability": rel,
        "resolution": res,
        "uncertainty": unc,
    }
