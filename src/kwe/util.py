"""Small typed helpers for polars scalars (whose static type is a wide union)."""

from __future__ import annotations

import datetime as dt
from typing import Any


def fnum(value: Any) -> float:
    """Float from a polars scalar; NaN for null."""
    return float("nan") if value is None else float(value)


def as_date(value: Any) -> dt.date:
    if not isinstance(value, dt.date):
        raise TypeError(f"expected a date, got {type(value).__name__}")
    return value
