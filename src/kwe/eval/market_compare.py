"""Treat the market as a forecaster: calibration, favourite-longshot bias, model comparison."""

from __future__ import annotations

from typing import Any

import numpy as np
import polars as pl
import statsmodels.api as sm

from kwe.backtest.bootstrap import block_bootstrap
from kwe.eval.diebold_mariano import diebold_mariano
from kwe.eval.scores import murphy_decomposition
from kwe.util import fnum

PRICE_BINS = np.array([0.0, 0.03, 0.07, 0.15, 0.30, 0.50, 0.70, 0.85, 0.93, 0.97, 1.0])


def favourite_longshot_regression(df: pl.DataFrame, price_col: str) -> dict[str, Any]:
    """Linear probability model ``y = a + b * price`` with event-clustered standard errors.

    An efficient, unbiased market has a = 0 and b = 1. b > 1 with a < 0 is the classic
    favourite-longshot bias (longshots overpriced, favourites underpriced).
    """
    d = df.select(price_col, "y", "event_ticker").drop_nulls()
    x = sm.add_constant(d[price_col].to_numpy())
    groups = d["event_ticker"].cast(pl.Categorical).to_physical().to_numpy()
    res = sm.OLS(d["y"].to_numpy(), x).fit(cov_type="cluster", cov_kwds={"groups": groups})
    ci = res.conf_int()
    wald = res.wald_test("const = 0, x1 = 1", scalar=True)
    return {
        "n": d.height,
        "n_events": int(np.unique(groups).size),
        "intercept": float(res.params[0]),
        "intercept_lo": float(ci[0, 0]),
        "intercept_hi": float(ci[0, 1]),
        "slope": float(res.params[1]),
        "slope_lo": float(ci[1, 0]),
        "slope_hi": float(ci[1, 1]),
        "p_value_efficient": float(wald.pvalue),
    }


def favourite_longshot_bins(
    df: pl.DataFrame, price_col: str, *, reps: int, block: int, seed: int
) -> pl.DataFrame:
    """Mean outcome minus mean price per price bin, with a block-bootstrap CI by date."""
    d = df.select("date", price_col, "y").drop_nulls().sort("date")
    idx = np.clip(np.digitize(d[price_col].to_numpy(), PRICE_BINS[1:-1]), 0, PRICE_BINS.size - 2)
    d = d.with_columns(_bin=pl.Series(idx))
    rows = []
    for b in range(PRICE_BINS.size - 1):
        g = d.filter(pl.col("_bin") == b)
        if g.height < 20:
            continue
        daily = (
            g.group_by("date")
            .agg(diff=(pl.col("y") - pl.col(price_col)).sum(), n=pl.len())
            .sort("date")
        )
        ci = block_bootstrap(
            (daily["diff"].to_numpy().astype(np.float64), daily["n"].to_numpy().astype(np.float64)),
            lambda s, n: float(s.sum() / n.sum()) if n.sum() else float("nan"),
            reps=reps,
            block=block,
            seed=seed,
        )
        rows.append(
            {
                "bin_lo": float(PRICE_BINS[b]),
                "bin_hi": float(PRICE_BINS[b + 1]),
                "n": g.height,
                "mean_price": fnum(g[price_col].mean()),
                "mean_outcome": fnum(g["y"].mean()),
                "outcome_minus_price": ci["estimate"],
                "lo": ci["lo"],
                "hi": ci["hi"],
            }
        )
    return pl.DataFrame(rows)


def murphy_by_group(df: pl.DataFrame, p_col: str, group: list[str], bins: int) -> pl.DataFrame:
    rows = []
    d = df.select([*group, p_col, "y"]).drop_nulls()
    for key, g in d.group_by(group, maintain_order=True):
        m = murphy_decomposition(g[p_col].to_numpy(), g["y"].to_numpy(), bins)
        rows.append({**dict(zip(group, key, strict=True)), "n": g.height, **m})
    return pl.DataFrame(rows).sort(group)


def dm_by_lead(scores: pl.DataFrame, a: str, b: str, metric: str) -> pl.DataFrame:
    """Diebold-Mariano test of forecaster ``a`` vs ``b`` per decision time (daily mean loss)."""
    rows = []
    for (did,), g in scores.filter(pl.col("forecaster").is_in([a, b])).group_by(
        ["decision_id"], maintain_order=True
    ):
        w = (
            g.group_by(["date", "forecaster"])
            .agg(v=pl.col(metric).mean())
            .pivot("forecaster", index="date", values="v")
            .drop_nulls()
            .sort("date")
        )
        if a not in w.columns or b not in w.columns or w.height < 10:
            continue
        r = diebold_mariano(w[a].to_numpy(), w[b].to_numpy())
        rows.append(
            {
                "decision_id": did,
                "a": a,
                "b": b,
                "metric": metric,
                "mean_a": fnum(w[a].mean()),
                "mean_b": fnum(w[b].mean()),
                **r,
            }
        )
    return pl.DataFrame(rows)
