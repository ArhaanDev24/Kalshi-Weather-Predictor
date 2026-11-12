"""Event-driven backtest engine.

Input is a *panel*: one row per (event snapshot, market) holding only what was known at the
decision timestamp - the model probability and the standing quote - plus the eventual result
(used solely to settle positions) and the post-decision traded volume (used solely as a
liquidity cap). Snapshots are processed in time order; positions are held to settlement.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.accounting import Fill, settle
from kwe.backtest.execution import Quote, entry_price
from kwe.backtest.sizing import kelly_event
from kwe.config import Config
from kwe.markets.fees import FeeSchedule, fee_per_contract_approx

TRADE_SCHEMA: dict[str, Any] = {
    "strategy_id": pl.String,
    "city": pl.String,
    "date": pl.Date,
    "decision_id": pl.String,
    "decision_ts": pl.Datetime("us", "UTC"),
    "event_ticker": pl.String,
    "market_ticker": pl.String,
    "position": pl.String,
    "side": pl.String,
    "qty": pl.Float64,
    "qty_desired": pl.Float64,
    "price": pl.Float64,
    "fee": pl.Float64,
    "cost": pl.Float64,
    "p_model": pl.Float64,
    "edge": pl.Float64,
    "result": pl.String,
    "pnl": pl.Float64,
}


@dataclass(frozen=True)
class BtParams:
    strategy_id: str
    bankroll: float
    kelly_fraction: float
    edge_threshold: float
    max_event_fraction: float
    max_day_fraction: float
    liquidity_fraction: float
    min_price: float
    max_price: float
    extra_slippage: float = 0.0
    fee_multiplier: float = 1.0
    decision_ids: tuple[str, ...] | None = None
    whole_contracts: bool = True
    liquidity_col: str = "window_volume"
    max_contracts: float | None = None

    @classmethod
    def from_config(cls, cfg: Config, strategy_id: str, **overrides: Any) -> BtParams:
        b = cfg.backtest
        base = cls(
            strategy_id=strategy_id,
            bankroll=b.bankroll,
            kelly_fraction=b.kelly_fraction,
            edge_threshold=b.edge_threshold,
            max_event_fraction=b.max_event_fraction,
            max_day_fraction=b.max_day_fraction,
            liquidity_fraction=b.liquidity_fraction,
            min_price=b.min_price,
            max_price=b.max_price,
        )
        return replace(base, **overrides)


def position_of(lower: int | None, upper: int | None) -> str:
    if lower is None:
        return "lower_tail"
    if upper is None:
        return "upper_tail"
    return "middle"


def _series_of(event_ticker: str) -> str:
    return event_ticker.rsplit("-", 1)[0]


def snapshot_candidates(
    rows: list[dict[str, Any]],
    params: BtParams,
    fees: FeeSchedule,
    prob_col: str,
) -> list[dict[str, Any]]:
    """Tradable (market, side) pairs whose model edge after all-in cost exceeds the threshold."""
    out = []
    for i, r in enumerate(rows):
        p = r[prob_col]
        if p is None:
            continue
        quote = Quote(r["yes_bid"], r["yes_ask"])
        rule = fees.rule(_series_of(r["event_ticker"]), r["decision_ts"])
        for side, p_side in (("yes", p), ("no", 1.0 - p)):
            price = entry_price(
                quote,
                side,
                extra_slippage=params.extra_slippage,
                min_price=params.min_price,
                max_price=params.max_price,
            )
            if price is None:
                continue
            fee_pc = fee_per_contract_approx(
                price,
                multiplier=rule.multiplier * params.fee_multiplier,
                coefficient=fees.coefficient,
            )
            edge = p_side - price - fee_pc
            if edge > params.edge_threshold:
                out.append(
                    {
                        "i": i,
                        "side": side,
                        "price": price,
                        "cost": price + fee_pc,
                        "edge": edge,
                        "p_side": p_side,
                    }
                )
    return out


def run_backtest(
    panel: pl.DataFrame,
    fees: FeeSchedule,
    params: BtParams,
    *,
    prob_col: str = "p_model",
) -> pl.DataFrame:
    """Run one strategy variant over the panel and return its settled trades."""
    df = panel
    if params.decision_ids is not None:
        df = df.filter(pl.col("decision_id").is_in(list(params.decision_ids)))
    df = df.filter(pl.col("result").is_in(["yes", "no"])).sort(
        ["decision_ts", "event_ticker", "market_ticker"]
    )
    trades: list[dict[str, Any]] = []
    event_spend: dict[str, float] = {}
    day_spend: dict[dt.date, float] = {}
    held: dict[str, list[tuple[str, str, float]]] = {}  # event -> (market idx key, side, qty)
    bank = params.bankroll
    for (_ts, ev), g in df.group_by(["decision_ts", "event_ticker"], maintain_order=True):
        rows = g.to_dicts()
        exhaustive = bool(rows[0]["exhaustive"])
        if not exhaustive and len(rows) != 1:
            continue
        if any(r[prob_col] is None for r in rows):
            continue
        cands = snapshot_candidates(rows, params, fees, prob_col)
        if not cands:
            continue
        k = len(rows) if exhaustive else 2
        probs = (
            np.array([r[prob_col] for r in rows], dtype=np.float64)
            if exhaustive
            else np.array([rows[0][prob_col], 1.0 - rows[0][prob_col]])
        )
        if probs.sum() <= 0:
            continue
        payoff = np.zeros((len(cands), k))
        for j, c in enumerate(cands):
            if c["side"] == "yes":
                payoff[j, c["i"]] = 1.0
            else:
                payoff[j, :] = 1.0
                payoff[j, c["i"]] = 0.0
        tickers = [r["market_ticker"] for r in rows]
        base = np.zeros(k)
        for tkr, side, held_qty in held.get(str(ev), []):
            if tkr in tickers:
                i = tickers.index(tkr)
                vec = np.zeros(k)
                if side == "yes":
                    vec[i] = 1.0
                else:
                    vec[:] = 1.0
                    vec[i] = 0.0
                base += vec * held_qty / bank
        cost = np.array([c["cost"] for c in cands])
        x = kelly_event(probs, payoff, cost, base=base) * params.kelly_fraction
        qty = x * bank
        date = rows[0]["date"]
        spend = float(qty @ cost)
        room = min(
            params.max_event_fraction * bank - event_spend.get(str(ev), 0.0),
            params.max_day_fraction * bank - day_spend.get(date, 0.0),
        )
        if spend > 0 and spend > room:
            qty = qty * max(room, 0.0) / spend
        for j, c in enumerate(cands):
            r = rows[c["i"]]
            desired = float(qty[j])
            filled = min(desired, params.liquidity_fraction * float(r[params.liquidity_col] or 0.0))
            if params.max_contracts is not None:
                filled = min(filled, params.max_contracts)
            if params.whole_contracts:
                filled = float(np.floor(filled + 1e-9))
                desired = float(np.floor(desired + 1e-9))
            if filled <= 0:
                continue
            rule = fees.rule(_series_of(str(ev)), r["decision_ts"])
            from kwe.markets.fees import taker_fee

            fee = taker_fee(
                c["price"],
                filled,
                multiplier=rule.multiplier * params.fee_multiplier,
                coefficient=fees.coefficient,
                balance_precision=fees.balance_precision,
            )
            fill = Fill(r["market_ticker"], c["side"], filled, c["price"], fee)
            event_spend[str(ev)] = event_spend.get(str(ev), 0.0) + fill.cost
            day_spend[date] = day_spend.get(date, 0.0) + fill.cost
            held.setdefault(str(ev), []).append((r["market_ticker"], c["side"], filled))
            trades.append(
                {
                    "strategy_id": params.strategy_id,
                    "city": r["city"],
                    "date": date,
                    "decision_id": r["decision_id"],
                    "decision_ts": r["decision_ts"],
                    "event_ticker": ev,
                    "market_ticker": r["market_ticker"],
                    "position": position_of(r["lower_f"], r["upper_f"]),
                    "side": c["side"],
                    "qty": filled,
                    "qty_desired": max(desired, filled),
                    "price": c["price"],
                    "fee": fee,
                    "cost": fill.cost,
                    "p_model": c["p_side"],
                    "edge": c["p_side"] - c["price"] - fee / filled,
                    "result": r["result"],
                    "pnl": settle(fill, r["result"]),
                }
            )
    return pl.DataFrame(trades, schema=TRADE_SCHEMA)


def random_entry_baseline(
    panel: pl.DataFrame,
    trades: pl.DataFrame,
    fees: FeeSchedule,
    params: BtParams,
    *,
    reps: int,
    seed: int,
) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Total P&L of ``reps`` random strategies with the same trade count, timing and size.

    Each real trade is replaced by a uniformly random tradable (market, side) in the same
    snapshot. With no information this should lose about the spread plus fees.
    """
    rng = np.random.default_rng(seed)
    snaps = {
        (ts, ev): g.to_dicts()
        for (ts, ev), g in panel.filter(pl.col("result").is_in(["yes", "no"])).group_by(
            ["decision_ts", "event_ticker"]
        )
    }
    loose = replace(params, edge_threshold=-1.0)
    pools: list[tuple[list[dict[str, Any]], list[dict[str, Any]], float]] = []
    for t in trades.iter_rows(named=True):
        rows = snaps.get((t["decision_ts"], t["event_ticker"]))
        if not rows:
            continue
        rows = [dict(r, _p=0.5) for r in rows]
        cands = snapshot_candidates(rows, loose, fees, "_p")
        if cands:
            pools.append((rows, cands, float(t["qty"])))
    totals = np.zeros(reps)
    from kwe.markets.fees import taker_fee

    for rep in range(reps):
        total = 0.0
        for rows, cands, qty in pools:
            c = cands[int(rng.integers(len(cands)))]
            r = rows[c["i"]]
            rule = fees.rule(_series_of(r["event_ticker"]), r["decision_ts"])
            fee = taker_fee(
                c["price"],
                qty,
                multiplier=rule.multiplier * params.fee_multiplier,
                coefficient=fees.coefficient,
                balance_precision=fees.balance_precision,
            )
            total += settle(Fill(r["market_ticker"], c["side"], qty, c["price"], fee), r["result"])
        totals[rep] = total
    return totals


class VariantRegistry:
    """Append-only log of every backtest variant ever evaluated (for the Deflated Sharpe)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def record(
        self,
        params: BtParams,
        model_id: str,
        segment: str,
        summary: dict[str, float],
        sharpe_per_period: float,
    ) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "params": asdict(params),
            "model_id": model_id,
            "segment": segment,
            "n_trades": summary.get("n_trades"),
            "total_pnl": summary.get("total_pnl"),
            "sharpe_annualised": summary.get("sharpe"),
            "sharpe_per_period": sharpe_per_period,
        }
        with self.path.open("a") as f:
            f.write(json.dumps(entry, sort_keys=True, default=str) + "\n")

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]

    def reset(self) -> None:
        if self.path.exists():
            self.path.unlink()
