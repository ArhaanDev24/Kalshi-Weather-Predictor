"""Summarise the live paper-trading record for the paper (``reports/tables/paper_trading.json``).

Reads ``data/paper`` (a checkout of the ``paper-logs`` branch), settled by ``kwe paper-report``.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.bootstrap import block_bootstrap, ratio_of_sums
from kwe.config import Config
from kwe.live.paper_report import ON_TIME_MINUTES

OUT = "paper_trading.json"


def run(cfg: Config) -> dict[str, Any]:
    root = cfg.path("paper")
    d = pl.read_parquet(root / "settled.parquet")
    s = d.drop_nulls("pnl").with_columns(unit=pl.col("pnl") / pl.col("qty"))
    day = s.group_by("date").agg(u=pl.col("unit").sum(), n=pl.len().cast(pl.Float64)).sort("date")
    e = cfg.evaluation
    ci = block_bootstrap(
        (day["u"].to_numpy(), day["n"].to_numpy()),
        ratio_of_sums,
        reps=e.bootstrap_reps,
        block=e.block_days,
        seed=cfg.seed,
    )
    late = d["minutes_late"].drop_nulls()

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *a], capture_output=True, text=True, check=True
        ).stdout.strip()

    out = {
        "source": f"paper-logs branch, commit {git('log', '-1', '--format=%h')}",
        "as_of": git("log", "-1", "--format=%cs"),
        "first_date": str(d["date"].min()),
        "last_date": str(d["date"].max()),
        "orders": d.height,
        "settled": s.height,
        "settled_days": day.height,
        "won": int((s["pnl"] > 0).sum()),
        "pnl": round(float(s["pnl"].sum()), 2),
        "cost": round(float((s["price"] * s["qty"] + s["fee"]).sum()), 2),
        "unit_pnl_per_contract": ci["estimate"],
        "unit_pnl_lo": ci["lo"],
        "unit_pnl_hi": ci["hi"],
        "mean_predicted_edge": float(np.mean(s["edge"].to_numpy())),
        "minutes_late_median": float(np.median(late.to_numpy())),
        "minutes_late_max": float(np.max(late.to_numpy())),
        "late_orders": int((late > ON_TIME_MINUTES).sum()),
    }
    (cfg.path("tables") / OUT).write_text(json.dumps(out, indent=2) + "\n")
    return out
