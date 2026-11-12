"""Position and P&L accounting. Contracts pay $1; positions are held to settlement."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Fill:
    market_ticker: str
    side: str  # 'yes' or 'no'
    qty: float  # contracts
    price: float  # dollars per contract paid (the ask of the side bought)
    fee: float  # dollars, total for the fill

    @property
    def cost(self) -> float:
        return self.qty * self.price + self.fee


def payout(side: str, result: str) -> float:
    """Dollars paid per contract at settlement."""
    if result not in ("yes", "no"):
        raise ValueError(f"unsettled result {result!r}")
    return 1.0 if side == result else 0.0


def settle(fill: Fill, result: str) -> float:
    """Realised P&L of a fill held to settlement, net of fees."""
    return fill.qty * (payout(fill.side, result) - fill.price) - fill.fee


def exit_pnl(fill: Fill, exit_price: float, exit_fee: float) -> float:
    """Realised P&L of a fill sold before settlement at ``exit_price`` (the bid)."""
    return fill.qty * (exit_price - fill.price) - fill.fee - exit_fee
