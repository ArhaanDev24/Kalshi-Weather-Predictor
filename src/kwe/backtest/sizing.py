"""Event-level Kelly sizing.

Buckets of one event are mutually exclusive, so positions are sized jointly by maximising
expected log wealth over the event's outcomes:

    max_x  Σ_k p_k · log(1 + base_k - Σ_j x_j c_j + Σ_j x_j A_jk),   x >= 0

where ``x_j`` is contracts of candidate ``j`` per unit bankroll, ``c_j`` its all-in cost
(price + fee) and ``A_jk ∈ {0, 1}`` its payoff in outcome ``k``. ``base_k`` is the payoff of
positions already held in the event. The solution is then scaled by the Kelly fraction.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize

Array = NDArray[np.float64]
WEALTH_FLOOR = 1e-9


def kelly_single(p: float, cost: float) -> float:
    """Closed-form full-Kelly stake (fraction of bankroll) for one binary bet."""
    if cost <= 0 or cost >= 1 or p <= cost:
        return 0.0
    return (p - cost) / (1.0 - cost)


def kelly_event(
    probs: Array,
    payoff: Array,
    cost: Array,
    *,
    base: Array | None = None,
    max_spend: float = 1.0,
) -> Array:
    """Full-Kelly contracts per unit bankroll for each candidate.

    ``probs``: (K,) outcome probabilities; ``payoff``: (J, K) 0/1 matrix; ``cost``: (J,).
    ``max_spend`` bounds total spend as a fraction of bankroll.
    """
    j = cost.size
    if j == 0:
        return np.zeros(0)
    p = probs / probs.sum()
    base_k = np.zeros(p.size) if base is None else base
    edge = payoff @ p - cost
    if np.all(edge <= 0):
        return np.zeros(j)

    def neg_growth(x: Array) -> float:
        w = 1.0 + base_k - float(x @ cost) + x @ payoff
        return -float(p @ np.log(np.maximum(w, WEALTH_FLOOR)))

    def grad(x: Array) -> Array:
        w = np.maximum(1.0 + base_k - float(x @ cost) + x @ payoff, WEALTH_FLOOR)
        g: Array = -((payoff - cost[:, None]) @ (p / w))
        return g

    x0 = np.zeros(j)
    cons = [{"type": "ineq", "fun": lambda x: max_spend - float(x @ cost), "jac": lambda x: -cost}]
    bounds = [(0.0, max_spend / c) for c in cost]
    res = minimize(
        neg_growth,
        x0,
        jac=grad,
        bounds=bounds,
        constraints=cons,
        method="SLSQP",
        options={"maxiter": 200, "ftol": 1e-12},
    )
    x: Array = np.clip(res.x, 0.0, None)
    x[edge <= 0] = np.minimum(x[edge <= 0], x[edge <= 0])  # hedges are allowed by the optimiser
    x[x < 1e-9] = 0.0
    return x
