"""Reliability curves with block-bootstrap bands, and PIT histograms."""

from __future__ import annotations

import numpy as np
import polars as pl
from numpy.typing import NDArray

from kwe.backtest.bootstrap import block_indices
from kwe.models.pmf import Pmf

Array = NDArray[np.float64]


def reliability_curve(
    df: pl.DataFrame,
    p_col: str,
    y_col: str,
    *,
    bins: int,
    reps: int,
    block: int,
    seed: int,
    edges: Array | None = None,
) -> pl.DataFrame:
    """Observed frequency per forecast-probability bin with a 95% block-bootstrap band.

    ``df`` needs a ``date`` column; whole days are resampled in blocks.
    """
    e = np.linspace(0.0, 1.0, bins + 1) if edges is None else edges
    nb = e.size - 1
    d = df.select("date", p_col, y_col).drop_nulls().sort("date")
    p = d[p_col].to_numpy()
    y = d[y_col].to_numpy().astype(np.float64)
    b = np.clip(np.digitize(p, e[1:-1]), 0, nb - 1)
    days, day_idx = np.unique(d["date"].to_numpy(), return_inverse=True)
    nd = days.size
    cnt = np.zeros((nd, nb))
    sy = np.zeros((nd, nb))
    sp = np.zeros((nd, nb))
    np.add.at(cnt, (day_idx, b), 1.0)
    np.add.at(sy, (day_idx, b), y)
    np.add.at(sp, (day_idx, b), p)
    rng = np.random.default_rng(seed)
    draws = np.full((reps, nb), np.nan)
    for r in range(reps):
        idx = block_indices(nd, block, rng)
        c = cnt[idx].sum(0)
        with np.errstate(invalid="ignore", divide="ignore"):
            draws[r] = sy[idx].sum(0) / c
    c = cnt.sum(0)
    with np.errstate(invalid="ignore", divide="ignore"):
        obs = sy.sum(0) / c
        mean_p = sp.sum(0) / c
        lo, hi = np.nanpercentile(draws, [2.5, 97.5], axis=0)
    return pl.DataFrame(
        {
            "bin_lo": e[:-1],
            "bin_hi": e[1:],
            "n": c,
            "mean_p": mean_p,
            "obs_freq": obs,
            "lo": lo,
            "hi": hi,
        }
    ).filter(pl.col("n") > 0)


def pit_value(pmf: Pmf, y: int, u: float) -> float:
    """Randomised PIT for a discrete distribution: F(y-1) + u * P(Y = y)."""
    below = pmf.prob(None, y - 1)
    return below + u * pmf.prob_at(y)


def pit_histogram(pits: Array, bins: int) -> Array:
    hist, _ = np.histogram(pits, bins=bins, range=(0.0, 1.0))
    out: Array = hist.astype(np.float64) / max(float(hist.sum()), 1.0)
    return out
