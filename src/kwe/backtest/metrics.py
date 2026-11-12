"""Backtest performance metrics."""

from __future__ import annotations

import numpy as np
import polars as pl
from numpy.typing import NDArray

from kwe.backtest.bootstrap import block_bootstrap

Array = NDArray[np.float64]
DAYS_PER_YEAR = 365.0


def sharpe(daily: Array) -> float:
    sd = daily.std(ddof=1) if daily.size > 1 else 0.0
    return float(daily.mean() / sd * np.sqrt(DAYS_PER_YEAR)) if sd > 0 else float("nan")


def sortino(daily: Array) -> float:
    downside = np.sqrt(np.mean(np.minimum(daily, 0.0) ** 2)) if daily.size else 0.0
    return float(daily.mean() / downside * np.sqrt(DAYS_PER_YEAR)) if downside > 0 else float("nan")


def max_drawdown(daily: Array) -> float:
    if daily.size == 0:
        return 0.0
    equity = np.cumsum(daily)
    peak = np.maximum.accumulate(np.maximum(equity, 0.0))
    return float((peak - equity).max())


def daily_pnl(trades: pl.DataFrame, calendar: list[object]) -> pl.DataFrame:
    """P&L per settlement date over the full calendar (zero on days without trades)."""
    cal = pl.DataFrame({"date": calendar}, schema={"date": pl.Date})
    by = (
        trades.group_by("date").agg(
            pnl=pl.col("pnl").sum(),
            cost=pl.col("cost").sum(),
            n=pl.len(),
            wins=(pl.col("pnl") > 0).sum(),
        )
        if trades.height
        else pl.DataFrame(
            schema={
                "date": pl.Date,
                "pnl": pl.Float64,
                "cost": pl.Float64,
                "n": pl.UInt32,
                "wins": pl.UInt32,
            }
        )
    )
    return cal.join(by, on="date", how="left").fill_null(0).sort("date")


def summarize(
    trades: pl.DataFrame,
    calendar: list[object],
    *,
    bankroll: float,
    reps: int,
    block: int,
    seed: int,
) -> dict[str, float]:
    """Headline metrics with block-bootstrap 95% CIs for P&L, Sharpe and hit rate."""
    d = daily_pnl(trades, calendar)
    pnl = d["pnl"].to_numpy().astype(np.float64)
    cost = d["cost"].to_numpy().astype(np.float64)
    n = d["n"].to_numpy().astype(np.float64)
    wins = d["wins"].to_numpy().astype(np.float64)
    out: dict[str, float] = {
        "n_trades": float(trades.height),
        "n_days": float(d.height),
        "n_days_traded": float((n > 0).sum()),
        "total_pnl": float(pnl.sum()),
        "capital_deployed": float(cost.sum()),
        "roi_on_deployed": float(pnl.sum() / cost.sum()) if cost.sum() > 0 else float("nan"),
        "pnl_per_trade": float(pnl.sum() / trades.height) if trades.height else float("nan"),
        "hit_rate": float(wins.sum() / n.sum()) if n.sum() > 0 else float("nan"),
        "sharpe": sharpe(pnl / bankroll),
        "sortino": sortino(pnl / bankroll),
        "max_drawdown": max_drawdown(pnl),
        "turnover": float(cost.sum() / bankroll),
    }
    if trades.height:
        out["avg_predicted_edge"] = float(
            (trades["edge"] * trades["qty"]).sum() / trades["qty"].sum()
        )
        out["avg_realized_edge"] = float(trades["pnl"].sum() / trades["qty"].sum())
        out["fees"] = float(trades["fee"].sum())
        out["capacity_constrained_share"] = float(
            (trades["qty"] < trades["qty_desired"] - 1e-9).mean()
        )
        out["filled_share_of_desired"] = float(trades["qty"].sum() / trades["qty_desired"].sum())
    if d.height > 1:
        kw = {"reps": reps, "block": block, "seed": seed}
        for name, ci in (
            ("total_pnl", block_bootstrap(pnl, lambda a: float(a.sum()), **kw)),
            ("sharpe", block_bootstrap(pnl / bankroll, sharpe, **kw)),
            (
                "hit_rate",
                block_bootstrap(
                    (wins, n),
                    lambda w, c: float(w.sum() / c.sum()) if c.sum() else float("nan"),
                    **kw,
                ),
            ),
            (
                "roi_on_deployed",
                block_bootstrap(
                    (pnl, cost),
                    lambda a, c: float(a.sum() / c.sum()) if c.sum() else float("nan"),
                    **kw,
                ),
            ),
        ):
            out[f"{name}_lo"], out[f"{name}_hi"] = ci["lo"], ci["hi"]
    return out
