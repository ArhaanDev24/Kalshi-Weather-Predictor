"""Settlement labels.

Primary label = Kalshi's own settled result. For each event the YES bucket gives an interval
``[kalshi_lower_f, kalshi_upper_f]`` for the settlement high; where Kalshi publishes
``expiration_value`` that gives the exact integer. The NWS CLI high (IEM archive) is an
independent cross-check, and every disagreement is logged with a reason.

``tmax_f`` (the integer used to train and to compute CRPS) is, in order of preference:
Kalshi's ``expiration_value``; else the CLI high when it lies inside Kalshi's YES interval;
else null (the event is still scored at bucket level, where only Kalshi's result matters).
"""

from __future__ import annotations

from typing import Any

import polars as pl

SEARCH_LO, SEARCH_HI = -100, 200


def kalshi_interval(markets: list[dict[str, Any]]) -> tuple[int | None, int | None, str]:
    """Interval of settlement values consistent with *every* market result of one event.

    A YES market constrains the value to its bucket and a NO market to its complement, so
    this works for exhaustive ladders (one YES bucket), for the 2021-22 threshold markets
    (several "greater than" markets can all be YES), and for partially parsed ladders.
    Open-ended intervals are returned with ``None`` on the open side.
    """
    if not markets or any(m["result"] not in ("yes", "no") for m in markets):
        return None, None, "unsettled"
    ok = [True] * (SEARCH_HI - SEARCH_LO + 1)
    for m in markets:
        lo, hi = m["lower_f"], m["upper_f"]
        for i in range(len(ok)):
            t = SEARCH_LO + i
            inside = (lo is None or t >= lo) and (hi is None or t <= hi)
            if inside != (m["result"] == "yes"):
                ok[i] = False
    idx = [i for i, v in enumerate(ok) if v]
    if not idx:
        return None, None, "inconsistent_results"
    if idx[-1] - idx[0] + 1 != len(idx):
        return None, None, "non_contiguous_interval"
    lo_f = None if idx[0] == 0 else SEARCH_LO + idx[0]
    hi_f = None if idx[-1] == len(ok) - 1 else SEARCH_LO + idx[-1]
    return lo_f, hi_f, "ok"


def _inside(v: int, lo: int | None, hi: int | None) -> bool:
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def build_labels(markets: pl.DataFrame, cli: pl.DataFrame) -> pl.DataFrame:
    # Keyed by (city, date). A CLI frame without a city column belongs to a single-city run.
    has_city = "city" in cli.columns
    cli_by_date = {
        (r["city"] if has_city else None, r["date"]): r for r in cli.iter_rows(named=True)
    }
    rows: list[dict[str, Any]] = []
    for (ev,), g in markets.sort("market_ticker").group_by(["event_ticker"], maintain_order=True):
        ms = g.to_dicts()
        date, city = ms[0]["date"], ms[0]["city"]
        lo, hi, status = kalshi_interval(ms)
        exp_values = {round(m["expiration_value"]) for m in ms if m["expiration_value"] is not None}
        exp_exact = {m["expiration_value"] for m in ms if m["expiration_value"] is not None}
        tmax_k: int | None = None
        reason = status
        if status == "ok" and len(exp_values) == 1:
            v = exp_values.pop()
            if any(abs(x - round(x)) > 1e-6 for x in exp_exact):
                reason = "expiration_value_not_integer"
            elif _inside(v, lo, hi):
                tmax_k = v
            else:
                reason = "expiration_value_outside_yes_bucket"
        c = cli_by_date.get((city if has_city else None, date))
        tmax_c = c["tmax_f_cli"] if c else None
        agree: bool | None = None
        if status != "ok":
            agree = None
        elif tmax_c is None:
            reason = "no_cli_report" if reason == "ok" else reason
        else:
            in_bucket = _inside(tmax_c, lo, hi)
            agree = in_bucket and (tmax_k is None or tmax_k == tmax_c)
            if not agree and reason == "ok":
                src = ms[0]["settlement_source"]
                kind = c["cli_report_type"] if c else "none"
                if not in_bucket:
                    reason = f"cli_{kind}_outside_kalshi_bucket_{src}"
                else:
                    reason = f"cli_{kind}_differs_from_expiration_value_{src}"
        tmax = tmax_k if tmax_k is not None else (tmax_c if agree else None)
        settled = [m["settled_at"] for m in ms if m["settled_at"] is not None]
        rows.append(
            {
                "city": city,
                "date": date,
                "event_ticker": ev,
                "kalshi_lower_f": lo,
                "kalshi_upper_f": hi,
                "tmax_f_kalshi": tmax_k,
                "tmax_f_cli": tmax_c,
                "cli_report_type": c["cli_report_type"] if c else None,
                "cli_issued_at": c["cli_issued_at"] if c else None,
                "agree": agree,
                "reason": reason,
                "tmax_f": tmax,
                "settlement_source": ms[0]["settlement_source"],
                "known_at": max(settled) if settled and status == "ok" else None,
            }
        )
    return pl.DataFrame(rows, infer_schema_length=None)
