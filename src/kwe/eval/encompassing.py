"""Forecast encompassing: does the model add information beyond the market, and vice versa?

Logistic regression of the bucket outcome on ``logit(p_model)`` and ``logit(p_market)`` with
standard errors clustered by event (buckets of one event are mutually exclusive, hence
dependent). A significant coefficient on the model means it carries information the market
price does not already contain.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import polars as pl
import statsmodels.api as sm
from numpy.typing import NDArray

Array = NDArray[np.float64]


def logit(p: Array, floor: float) -> Array:
    q = np.clip(p, floor, 1.0 - floor)
    out: Array = np.log(q / (1.0 - q))
    return out


def encompassing_regression(
    df: pl.DataFrame,
    *,
    model_col: str,
    market_col: str,
    y_col: str,
    cluster_col: str,
    floor: float,
) -> dict[str, Any]:
    d = df.select(model_col, market_col, y_col, cluster_col).drop_nulls()
    x = np.column_stack(
        [
            np.ones(d.height),
            logit(d[model_col].to_numpy(), floor),
            logit(d[market_col].to_numpy(), floor),
        ]
    )
    y = d[y_col].to_numpy().astype(np.float64)
    groups = d[cluster_col].cast(pl.Categorical).to_physical().to_numpy()
    res = sm.GLM(y, x, family=sm.families.Binomial()).fit(
        cov_type="cluster", cov_kwds={"groups": groups}
    )
    ci = res.conf_int()
    names = ["const", "model", "market"]
    out: dict[str, Any] = {"n": d.height, "n_clusters": int(np.unique(groups).size)}
    for i, n in enumerate(names):
        out[n] = {
            "coef": float(res.params[i]),
            "se": float(res.bse[i]),
            "lo": float(ci[i, 0]),
            "hi": float(ci[i, 1]),
            "p_value": float(res.pvalues[i]),
        }
    out["params"] = [float(v) for v in res.params]
    return out


def blend(p_model: Array, p_market: Array, params: list[float], floor: float) -> Array:
    """Blended bucket probability from encompassing-regression coefficients (un-normalised)."""
    z = params[0] + params[1] * logit(p_model, floor) + params[2] * logit(p_market, floor)
    out: Array = 1.0 / (1.0 + np.exp(-z))
    return out
