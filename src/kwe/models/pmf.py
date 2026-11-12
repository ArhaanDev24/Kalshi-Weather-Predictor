"""Integer-temperature probability mass functions.

Settlement is an integer °F. A continuous temperature ``T`` settles at ``k`` when
``T ∈ [k - 0.5, k + 0.5)``; open tails integrate to ±∞. A :class:`Pmf` is defined on a
contiguous integer support and always sums to 1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import norm

Array = NDArray[np.float64]


@dataclass(frozen=True)
class Pmf:
    lo: int
    p: Array

    def __post_init__(self) -> None:
        if self.p.ndim != 1 or self.p.size == 0:
            raise ValueError("pmf must be a non-empty 1-d array")
        if np.any(self.p < -1e-12) or not np.isfinite(self.p).all():
            raise ValueError("pmf has negative or non-finite mass")
        if abs(float(self.p.sum()) - 1.0) > 1e-9:
            raise ValueError(f"pmf sums to {self.p.sum()!r}, not 1")

    @property
    def hi(self) -> int:
        return self.lo + self.p.size - 1

    @property
    def support(self) -> NDArray[np.int64]:
        return np.arange(self.lo, self.lo + self.p.size)

    def cdf(self) -> Array:
        out: Array = np.cumsum(self.p)
        return out

    def mean(self) -> float:
        return float(np.dot(self.support, self.p))

    def std(self) -> float:
        m = self.mean()
        return float(np.sqrt(np.dot((self.support - m) ** 2, self.p)))

    def prob(self, lower: int | None, upper: int | None) -> float:
        """P(lower <= T <= upper); ``None`` is an open bound."""
        a = self.lo if lower is None else max(lower, self.lo)
        b = self.hi if upper is None else min(upper, self.hi)
        if a > b:
            return 0.0
        return float(self.p[a - self.lo : b - self.lo + 1].sum())

    def prob_at(self, k: int) -> float:
        return self.prob(k, k)

    def truncate_below(self, floor: int) -> Pmf:
        """Condition on ``T >= floor`` and renormalise.

        If the pmf has no mass at or above ``floor`` all mass is placed on ``floor``.
        """
        if floor <= self.lo:
            return self
        if floor > self.hi:
            return Pmf(floor, np.ones(1))
        p = self.p.copy()
        p[: floor - self.lo] = 0.0
        total = p.sum()
        if total <= 0.0:
            return Pmf(floor, np.ones(1))
        return normalise(self.lo, p)


def soft_floor(pmf: Pmf, floor: int, violation_prob: float) -> Pmf:
    """Condition on ``T >= floor`` while allowing the floor to be wrong with small probability.

    With probability ``1 - violation_prob`` the distribution is the pmf truncated at ``floor``;
    with probability ``violation_prob`` it is the pmf's own shape *below* the floor. This keeps
    a small, data-calibrated mass on outcomes that a hard floor would call impossible (the
    official high occasionally settles below the highest METAR temperature, see DECISIONS).
    """
    hard = pmf.truncate_below(floor)
    if violation_prob <= 0.0 or floor <= pmf.lo:
        return hard
    below = pmf.p.copy()
    below[max(floor - pmf.lo, 0) :] = 0.0
    if floor > pmf.hi or below.sum() <= 0.0:
        return hard
    lo = min(pmf.lo, hard.lo)
    hi = max(pmf.hi, hard.hi)
    out = np.zeros(hi - lo + 1)
    out[hard.lo - lo : hard.lo - lo + hard.p.size] += (1.0 - violation_prob) * hard.p
    out[pmf.lo - lo : pmf.lo - lo + pmf.p.size] += violation_prob * below / below.sum()
    return normalise(lo, out)


def normalise(lo: int, p: Array) -> Pmf:
    p = np.clip(np.asarray(p, dtype=np.float64), 0.0, None)
    total = p.sum()
    if total <= 0 or not np.isfinite(total):
        raise ValueError("cannot normalise a pmf with no mass")
    return Pmf(lo, p / total)


def from_cdf(lo: int, hi: int, cdf_at_half: Array) -> Pmf:
    """Build a pmf from a continuous CDF evaluated at ``lo+0.5, ..., hi-0.5``.

    The first and last integers absorb the open tails, so the result sums to 1 exactly.
    """
    edges = np.concatenate([[0.0], np.clip(cdf_at_half, 0.0, 1.0), [1.0]])
    edges = np.maximum.accumulate(edges)
    return normalise(lo, np.diff(edges))


def from_normal(mu: float, sigma: float, lo: int, hi: int) -> Pmf:
    half = np.arange(lo, hi) + 0.5
    return from_cdf(lo, hi, norm.cdf(half, loc=mu, scale=max(sigma, 1e-6)))


def from_mixture(mus: Array, sigma: float, lo: int, hi: int, weights: Array | None = None) -> Pmf:
    """Gaussian-kernel mixture (kernel density of ``mus`` with bandwidth ``sigma``)."""
    mus = np.asarray(mus, dtype=np.float64)
    w = np.full(mus.size, 1.0 / mus.size) if weights is None else weights / weights.sum()
    half = np.arange(lo, hi) + 0.5
    cdf = (norm.cdf((half[:, None] - mus[None, :]) / max(sigma, 1e-6)) * w[None, :]).sum(axis=1)
    return from_cdf(lo, hi, cdf)


def from_quantiles(levels: Array, values: Array, lo: int, hi: int) -> Pmf:
    """Interpolate predicted quantiles into a CDF, with Gaussian tails beyond the outer levels.

    ``values`` are sorted first (rearrangement), which enforces quantile monotonicity.
    """
    q = np.sort(np.asarray(values, dtype=np.float64))
    lv = np.asarray(levels, dtype=np.float64)
    q = q + np.arange(q.size) * 1e-9  # strictly increasing for interpolation
    half = np.arange(lo, hi) + 0.5
    cdf = np.interp(half, q, lv)
    # Tails: normal whose quantiles match the two outermost levels on each side.
    z = norm.ppf(lv)
    s_lo = max((q[1] - q[0]) / (z[1] - z[0]), 0.25)
    s_hi = max((q[-1] - q[-2]) / (z[-1] - z[-2]), 0.25)
    below = half < q[0]
    above = half > q[-1]
    cdf[below] = norm.cdf(z[0] + (half[below] - q[0]) / s_lo)
    cdf[above] = norm.cdf(z[-1] + (half[above] - q[-1]) / s_hi)
    return from_cdf(lo, hi, cdf)


def from_counts(
    values: Array, lo: int, hi: int, smoothing_sd: float, weights: Array | None = None
) -> Pmf:
    """Empirical distribution of (integer) values, smoothed with a Gaussian kernel."""
    return from_mixture(np.asarray(values, dtype=np.float64), smoothing_sd, lo, hi, weights)


def convolve_error(point: float, err_lo: int, err_p: Array, lo: int, hi: int) -> Pmf:
    """Distribution of ``round(point) + error`` with an integer error pmf, clipped to support."""
    centre = round(point)
    p = np.zeros(hi - lo + 1)
    idx = centre + err_lo + np.arange(err_p.size) - lo
    np.add.at(p, np.clip(idx, 0, p.size - 1), err_p)
    return normalise(lo, p)
