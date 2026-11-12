"""Execution model: always cross the spread.

Buy YES at the YES ask; buy NO at the NO ask = 1 - YES bid. Fills never happen at mid.
An empty side (ask of 1.00, or bid of 0.00 for the NO side) is not tradable.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Quote:
    yes_bid: float | None
    yes_ask: float | None


def entry_price(
    quote: Quote,
    side: str,
    *,
    extra_slippage: float = 0.0,
    min_price: float = 0.0,
    max_price: float = 1.0,
) -> float | None:
    """All-in entry price per contract for ``side`` ('yes' or 'no'), or None if untradable."""
    if side == "yes":
        if quote.yes_ask is None or quote.yes_ask >= 1.0 or quote.yes_ask <= 0.0:
            return None
        price = quote.yes_ask
    elif side == "no":
        if quote.yes_bid is None or quote.yes_bid <= 0.0 or quote.yes_bid >= 1.0:
            return None
        price = 1.0 - quote.yes_bid
    else:
        raise ValueError(f"unknown side {side!r}")
    price = round(price + extra_slippage, 6)
    if price < min_price or price > max_price or price >= 1.0:
        return None
    return price


def exit_price(quote: Quote, side: str) -> float | None:
    """Price received when selling a held position at the bid."""
    if side == "yes":
        return quote.yes_bid if quote.yes_bid is not None and quote.yes_bid > 0 else None
    if quote.yes_ask is None or quote.yes_ask >= 1.0:
        return None
    return 1.0 - quote.yes_ask
