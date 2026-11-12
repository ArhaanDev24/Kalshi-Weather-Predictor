"""Bucket bounds for temperature markets.

A bucket is a set of integer °F settlement values ``{lower_f, ..., upper_f}`` (inclusive);
``None`` means the bound is open. Bounds are parsed from the structured fields
(``strike_type``, ``floor_strike``, ``cap_strike``) and cross-checked against the subtitle.
Legacy 2021-22 markets have no structured fields and are parsed from ticker + rules text.
"""

from __future__ import annotations

import datetime as dt
import itertools
import math
import re
from dataclasses import dataclass
from typing import Any

_MONTHS = {
    m: i + 1
    for i, m in enumerate(
        ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    )
}
_EVENT_DATE = re.compile(r"-(\d{2})([A-Z]{3})(\d{2})$")
_TICKER_STRIKE = re.compile(r"-([TB])(-?\d+(?:\.\d+)?)$")


class BucketParseError(ValueError):
    pass


@dataclass(frozen=True)
class Bucket:
    lower_f: int | None
    upper_f: int | None
    strike_type: str

    def __post_init__(self) -> None:
        if self.lower_f is None and self.upper_f is None:
            raise BucketParseError("bucket with no bounds")
        if self.lower_f is not None and self.upper_f is not None and self.lower_f > self.upper_f:
            raise BucketParseError(f"empty bucket [{self.lower_f}, {self.upper_f}]")

    def contains(self, t: int) -> bool:
        return (self.lower_f is None or t >= self.lower_f) and (
            self.upper_f is None or t <= self.upper_f
        )

    @property
    def position(self) -> str:
        if self.lower_f is None:
            return "lower_tail"
        if self.upper_f is None:
            return "upper_tail"
        return "middle"

    @property
    def continuous_interval(self) -> tuple[float, float]:
        """Interval of the un-rounded temperature that maps into this bucket.

        Settlement is an integer, so integer ``k`` corresponds to ``[k - 0.5, k + 0.5)``.
        """
        lo = -math.inf if self.lower_f is None else self.lower_f - 0.5
        hi = math.inf if self.upper_f is None else self.upper_f + 0.5
        return lo, hi


def event_date(event_ticker: str) -> dt.date:
    m = _EVENT_DATE.search(event_ticker)
    if not m or m.group(2) not in _MONTHS:
        raise BucketParseError(f"cannot parse date from event ticker {event_ticker!r}")
    return dt.date(2000 + int(m.group(1)), _MONTHS[m.group(2)], int(m.group(3)))


def _bucket_from_structured(strike_type: str, floor: float | None, cap: float | None) -> Bucket:
    if strike_type == "between":
        if floor is None or cap is None:
            raise BucketParseError("between without both strikes")
        return Bucket(math.ceil(floor), math.floor(cap), "between")
    if strike_type == "greater":
        if floor is None:
            raise BucketParseError("greater without floor_strike")
        return Bucket(math.floor(floor) + 1, None, "greater")
    if strike_type == "greater_or_equal":
        if floor is None:
            raise BucketParseError("greater_or_equal without floor_strike")
        return Bucket(math.ceil(floor), None, "greater")
    if strike_type == "less":
        if cap is None:
            raise BucketParseError("less without cap_strike")
        return Bucket(None, math.ceil(cap) - 1, "less")
    if strike_type == "less_or_equal":
        if cap is None:
            raise BucketParseError("less_or_equal without cap_strike")
        return Bucket(None, math.floor(cap), "less")
    raise BucketParseError(f"unknown strike_type {strike_type!r}")


_RULES_BETWEEN = re.compile(r"between\s+(-?\d+)\s*(?:-|to|and)\s*(-?\d+)")


def _bucket_from_legacy(ticker: str, rules: str) -> Bucket:
    """Legacy markets (no structured strike fields): the rules text is the contract."""
    m = _TICKER_STRIKE.search(ticker)
    if not m:
        raise BucketParseError(f"legacy market {ticker!r} has no strike in its ticker")
    text = rules.lower()
    if m.group(1) == "B":
        r = _RULES_BETWEEN.search(text)
        if not r:
            raise BucketParseError(f"legacy bracket market {ticker!r}: no 'between' in rules")
        lo, hi = int(r.group(1)), int(r.group(2))
        if (lo + hi) / 2.0 != float(m.group(2)):
            raise BucketParseError(f"{ticker!r}: rules bounds {lo}-{hi} disagree with ticker")
        return Bucket(lo, hi, "between")
    strike = float(m.group(2))
    if "greater than" in text or "above" in text:
        return Bucket(math.floor(strike) + 1, None, "greater")
    if "less than" in text or "below" in text:
        return Bucket(None, math.ceil(strike) - 1, "less")
    raise BucketParseError(f"cannot infer direction for legacy market {ticker!r}")


def bucket_from_subtitle(subtitle: str) -> Bucket | None:
    """Independent parse of the human-readable subtitle; ``None`` if unrecognised."""
    s = subtitle.replace("°", "").replace("F", "").strip().lower()
    if m := re.fullmatch(r"(-?\d+)\s*(?:to|-)\s*(-?\d+)", s):
        return Bucket(int(m.group(1)), int(m.group(2)), "between")
    if m := re.fullmatch(r"(-?\d+)\s*or\s*(below|lower|less)", s):
        return Bucket(None, int(m.group(1)), "less")
    if m := re.fullmatch(r"(-?\d+)\s*or\s*(above|higher|more)", s):
        return Bucket(int(m.group(1)), None, "greater")
    if m := re.fullmatch(r">\s*(-?\d+)", s):
        return Bucket(int(m.group(1)) + 1, None, "greater")
    if m := re.fullmatch(r"<\s*(-?\d+)", s):
        return Bucket(None, int(m.group(1)) - 1, "less")
    return None


def subtitle_mismatches(market: dict[str, Any], bucket: Bucket) -> list[str]:
    """Subtitle fields whose independent parse disagrees with ``bucket``."""
    bad = []
    for key in ("yes_sub_title", "subtitle"):
        sub = market.get(key)
        if not sub:
            continue
        check = bucket_from_subtitle(sub)
        if check is not None and (check.lower_f, check.upper_f) != (bucket.lower_f, bucket.upper_f):
            bad.append(f"{key}={sub!r}")
    return bad


def consistent_with_settlement(market: dict[str, Any], bucket: Bucket) -> bool | None:
    """Whether the bounds reproduce Kalshi's own result given its ``expiration_value``.

    ``None`` when the market does not publish both a result and an integer expiration value.
    """
    result, value = market.get("result"), market.get("expiration_value")
    if result not in ("yes", "no") or value in (None, ""):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if abs(v - round(v)) > 1e-6:
        return None
    return bool(bucket.contains(round(v)) == (result == "yes"))


def parse_bucket(market: dict[str, Any], *, strict: bool = True) -> Bucket:
    """Parse a Kalshi market object into a :class:`Bucket`.

    Bounds come from the structured fields, or from the rules text for legacy markets, and
    are cross-checked against the subtitles. With ``strict=False`` a subtitle mismatch on a
    *legacy* market is tolerated when the rules-derived bounds reproduce Kalshi's own
    settlement (some 2021 subtitles contradict the rules; the rules are the contract).
    """
    strike_type = market.get("strike_type")
    if strike_type:
        bucket = _bucket_from_structured(
            strike_type, market.get("floor_strike"), market.get("cap_strike")
        )
    else:
        bucket = _bucket_from_legacy(market["ticker"], market.get("rules_primary", ""))
    bad = subtitle_mismatches(market, bucket)
    if bad:
        tolerated = (
            not strict and not strike_type and consistent_with_settlement(market, bucket) is True
        )
        if not tolerated:
            raise BucketParseError(
                f"{market['ticker']}: bounds {bucket} disagree with {', '.join(bad)}"
            )
    return bucket


def is_exhaustive(buckets: list[Bucket]) -> bool:
    """True if the buckets partition the integers (two open tails, no gaps or overlaps)."""
    bs = sorted(buckets, key=lambda b: -math.inf if b.lower_f is None else b.lower_f)
    if not bs or bs[0].lower_f is not None or bs[-1].upper_f is not None:
        return False
    for a, b in itertools.pairwise(bs):
        if a.upper_f is None or b.lower_f is None or b.lower_f != a.upper_f + 1:
            return False
    return True
