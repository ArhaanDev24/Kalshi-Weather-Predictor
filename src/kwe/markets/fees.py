"""Kalshi trading fees.

Fee model (Kalshi fee schedule; coefficient confirmed by the worked example in
docs.kalshi.com "Fee Rounding"): a taker pays

    model_fee = multiplier * 0.07 * contracts * P * (1 - P)

Rounding (docs.kalshi.com "Fee Rounding", non-direct member with 1-cent balance precision):

1. ``trade_fee = ceil(model_fee)`` to $0.000001;
2. the balance change ``-(cost + trade_fee)`` is floored to the balance precision, the
   difference being charged as a rounding fee.

So the all-in fee of a single-fill order is ``ceil_cent(cost + trade_fee) - cost``. The
per-order rebate accumulator only matters for orders filled in several pieces and is ignored
(conservative: it can only reduce fees).

``fee_type`` values seen in ``GET /series/fee_changes``: ``quadratic`` (takers only),
``quadratic_with_maker_fees`` (makers also pay); this project only takes liquidity.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import Any

MICRO = Decimal("0.000001")


@dataclass(frozen=True)
class FeeRule:
    effective_from: dt.datetime
    fee_type: str
    multiplier: float


class FeeSchedule:
    """Fee rule in force for a series at a point in time."""

    def __init__(
        self,
        default: FeeRule,
        changes: dict[str, list[FeeRule]] | None = None,
        *,
        coefficient: float = 0.07,
        balance_precision: float = 0.01,
    ) -> None:
        self._default = default
        self._changes = {
            k: sorted(v, key=lambda r: r.effective_from) for k, v in (changes or {}).items()
        }
        self.coefficient = coefficient
        self.balance_precision = balance_precision

    @classmethod
    def from_api(
        cls,
        fee_changes: list[dict[str, Any]],
        *,
        coefficient: float,
        balance_precision: float,
        default_type: str = "quadratic",
        default_multiplier: float = 1.0,
    ) -> FeeSchedule:
        changes: dict[str, list[FeeRule]] = {}
        for c in fee_changes:
            ts = dt.datetime.fromisoformat(c["scheduled_ts"].replace("Z", "+00:00"))
            changes.setdefault(c["series_ticker"], []).append(
                FeeRule(ts, c["fee_type"], float(c["fee_multiplier"]))
            )
        default = FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), default_type, default_multiplier)
        return cls(default, changes, coefficient=coefficient, balance_precision=balance_precision)

    def rule(self, series: str, at: dt.datetime) -> FeeRule:
        """Latest change at or before ``at``; the default rule before the first recorded change."""
        current = self._default
        for r in self._changes.get(series, []):
            if r.effective_from <= at:
                current = r
        return current

    def taker_fee(self, series: str, at: dt.datetime, price: float, contracts: float) -> float:
        return taker_fee(
            price,
            contracts,
            multiplier=self.rule(series, at).multiplier,
            coefficient=self.coefficient,
            balance_precision=self.balance_precision,
        )


def model_fee(price: float, contracts: float, *, multiplier: float, coefficient: float) -> float:
    return multiplier * coefficient * contracts * price * (1.0 - price)


def taker_fee(
    price: float,
    contracts: float,
    *,
    multiplier: float = 1.0,
    coefficient: float = 0.07,
    balance_precision: float = 0.01,
) -> float:
    """All-in fee in dollars for buying ``contracts`` at ``price`` in a single fill."""
    if contracts <= 0:
        return 0.0
    if not 0.0 <= price <= 1.0:
        raise ValueError(f"price {price} outside [0, 1]")
    p = Decimal(str(round(price, 6)))
    c = Decimal(str(round(contracts, 6)))
    raw = Decimal(str(multiplier)) * Decimal(str(coefficient)) * c * p * (1 - p)
    trade_fee = raw.quantize(MICRO, rounding=ROUND_CEILING)
    cost = c * p
    prec = Decimal(str(balance_precision))
    total = ((cost + trade_fee) / prec).to_integral_value(rounding=ROUND_CEILING) * prec
    return float(total - cost)


def fee_per_contract_approx(
    price: float, *, multiplier: float = 1.0, coefficient: float = 0.07
) -> float:
    """Marginal (un-rounded) fee per contract, used for sizing before the exact fee is applied."""
    return multiplier * coefficient * price * (1.0 - price)


def break_even_probability(price: float, fee_per_contract: float) -> float:
    """Probability at which buying at ``price`` (plus fee) has zero expected value."""
    return min(1.0, price + fee_per_contract)


def ceil_cents(x: float) -> float:
    return math.ceil(round(x * 100, 9)) / 100.0


class DatedFees(FeeSchedule):
    """One fee rate per date for every series (Polymarket's weather category)."""

    def __init__(
        self, rate_at: Callable[[dt.datetime], float], *, balance_precision: float
    ) -> None:
        self._rate_at = rate_at
        super().__init__(
            FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 1.0),
            coefficient=1.0,
            balance_precision=balance_precision,
        )

    def rule(self, series: str, at: dt.datetime) -> FeeRule:
        return FeeRule(at, "quadratic", self._rate_at(at))
