"""Moving-block bootstrap over calendar days.

Outcomes on neighbouring days are dependent (weather regimes persist, and positions opened at
several decision times share one settlement), so resampling is done in blocks of consecutive
days. Statistics are functions of per-day arrays.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]


def block_indices(n: int, block: int, rng: np.random.Generator) -> NDArray[np.int64]:
    """Indices of one moving-block bootstrap resample of ``n`` ordered observations."""
    block = max(1, min(block, n))
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=n_blocks)
    idx = (starts[:, None] + np.arange(block)[None, :]).ravel()[:n]
    out: NDArray[np.int64] = idx.astype(np.int64)
    return out


def block_bootstrap(
    arrays: tuple[Array, ...] | Array,
    stat: Callable[..., float],
    *,
    reps: int,
    block: int,
    seed: int,
) -> dict[str, float]:
    """Point estimate and 95% percentile interval of ``stat(*arrays)`` (rows = days)."""
    arrs: tuple[Any, ...] = arrays if isinstance(arrays, tuple) else (arrays,)
    n = arrs[0].shape[0]
    point = float(stat(*arrs))
    if n < 2:
        return {"estimate": point, "lo": float("nan"), "hi": float("nan"), "n_days": float(n)}
    rng = np.random.default_rng(seed)
    draws = np.empty(reps)
    for r in range(reps):
        idx = block_indices(n, block, rng)
        draws[r] = stat(*(a[idx] for a in arrs))
    lo, hi = np.nanpercentile(draws, [2.5, 97.5])
    return {"estimate": point, "lo": float(lo), "hi": float(hi), "n_days": float(n)}


def ratio_of_sums(num: Array, den: Array) -> float:
    d = float(den.sum())
    return float(num.sum()) / d if d else float("nan")
