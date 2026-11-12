"""Market-implied probabilities from quotes.

Bucket prices in an event do not sum to exactly $1, so two versions are reported:
``raw mid`` and ``normalised mid`` (raw mids divided by their sum within the event).
"""

from __future__ import annotations

import polars as pl


def has_two_sided_quote(bid: float | None, ask: float | None) -> bool:
    return bid is not None and ask is not None and ask > bid and (bid > 0.0 or ask < 1.0)


def mid_price(bid: float | None, ask: float | None) -> float | None:
    """Mid of a usable quote. A 0.00 bid with a real ask is a valid (longshot) quote;
    an empty book (bid 0, ask 1) or a crossed/locked book is not."""
    if bid is None or ask is None or not has_two_sided_quote(bid, ask):
        return None
    return (bid + ask) / 2.0


def add_implied(df: pl.DataFrame, group: list[str], *, max_spread: float = 1.0) -> pl.DataFrame:
    """Add ``mid``, ``overround`` and ``p_mkt`` (normalised mid) to a quote frame.

    ``group`` identifies one event snapshot (e.g. event ticker + decision id). ``p_mkt`` is
    null unless every bucket in the snapshot has a usable quote no wider than ``max_spread``:
    the mid of a very wide quote says little about the market's belief.
    """
    usable = (
        pl.col("yes_bid").is_not_null()
        & pl.col("yes_ask").is_not_null()
        & (pl.col("yes_ask") > pl.col("yes_bid"))
        & ((pl.col("yes_bid") > 0) | (pl.col("yes_ask") < 1))
    )
    out = df.with_columns(
        mid=pl.when(usable).then((pl.col("yes_bid") + pl.col("yes_ask")) / 2).otherwise(None)
    )
    out = out.with_columns(
        overround=pl.col("mid").sum().over(group),
        _tight=(pl.col("yes_ask") - pl.col("yes_bid") <= max_spread).fill_null(False),
    )
    out = out.with_columns(
        _n_ok=(pl.col("mid").is_not_null() & pl.col("_tight")).sum().over(group),
        _n=pl.len().over(group),
    )
    return out.with_columns(
        p_mkt=pl.when((pl.col("_n_ok") == pl.col("_n")) & (pl.col("overround") > 0))
        .then(pl.col("mid") / pl.col("overround"))
        .otherwise(None)
    ).drop("_n_ok", "_n", "_tight")
