"""Forward test on Polymarket, 21 November to 24 December 2026 (DECISIONS D-037, D-043).

Evaluates, once and unchanged, every configuration declared before its data existed:

* ``v1``: the D-036 station model with the Kalshi blend and a 3-cent edge (primary: lows);
* ``v2_base4`` / ``v2_extended``: the D-039 model on four or ten global models, same trading;
* ``fitted_base4`` / ``fitted_extended``: the same forecasts with the D-042 Polymarket-fitted
  blend and thresholds (the second is what the live page uses).

Each is traded at the midpoint plus a grid of half-spreads.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import polars as pl

from kwe import polymarket_check as check
from kwe import polymarket_fit as pf
from kwe import station_v2 as v2
from kwe.config import Config
from kwe.pipeline_analysis import frozen_path
from kwe.polymarket_study import per_contract

FIRST, LAST = dt.date(2026, 11, 21), dt.date(2026, 12, 24)
HALF_SPREADS = (0.01, 0.02, 0.03, 0.05, 0.10)
OUT = "polymarket_forward.json"


def panels(cfg: Config) -> dict[str, dict[str, Any]]:
    """Forecast every event with each model; keep the panels and return the check's scores."""
    base = cfg.path("raw").parent / "polymarket_check"
    scores: dict[str, dict[str, Any]] = {}
    chosen = v2.CHOSEN_MODELS
    try:
        for name, model, models in (
            ("v1", "v1", chosen),
            ("v2_base4", "v2", "base4"),
            ("v2_extended", "v2", "extended"),
        ):
            v2.CHOSEN_MODELS = models
            scores[name] = check.run(
                cfg, since=FIRST, until=LAST, model=model, reuse_prices=True, tag=name
            )
            (base / "panel.parquet").replace(base / f"forward_{name}.parquet")
    finally:
        v2.CHOSEN_MODELS = chosen
    return scores


def evaluate(cfg: Config, scores: dict[str, dict[str, Any]]) -> dict[str, Any]:
    base = cfg.path("raw").parent / "polymarket_check"
    frozen = json.loads(frozen_path(cfg).read_text())
    fitted = pf.load_blend()
    assert fitted is not None
    floor = cfg.models.prob_floor
    out: dict[str, Any] = {
        "generated": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "window": [str(FIRST), str(LAST)],
        "half_spreads": list(HALF_SPREADS),
        "scores": {
            k: {
                x: s.get(x)
                for x in (
                    "events",
                    "stations",
                    "skipped",
                    "usable_snapshot_share",
                    "pooled_by_kind",
                )
            }
            for k, s in scores.items()
        },
        "strategies": {},
    }
    for name in scores:
        panel = pl.read_parquet(base / f"forward_{name}.parquet")
        runs = {name: (panel, {k: float(frozen["edge_threshold"]) for k in ("high", "low")})}
        if name != "v1":
            runs[name.replace("v2", "fitted")] = (
                pf.apply_blend(panel, fitted["blend_params"], floor),
                fitted["thresholds"],
            )
        for label, (p, thresholds) in runs.items():
            for kind in ("high", "low"):
                sub = p.filter(pl.col("kind") == kind)
                row: dict[str, Any] = {"threshold": thresholds[kind], "by_half_spread": {}}
                for h in HALF_SPREADS:
                    c = cfg.model_copy(
                        update={"polymarket": cfg.polymarket.model_copy(update={"half_spread": h})}
                    )
                    row["by_half_spread"][f"{h:.2f}"] = per_contract(
                        c, pf.trade(c, sub, thresholds[kind])
                    )
                out["strategies"].setdefault(label, {})[kind] = row
    prim = out["strategies"]["v1"]["low"]["by_half_spread"]["0.02"]
    out["primary"] = {
        "configuration": "D-036 model, lows, midpoint + 2c (D-037)",
        "enough_trades": prim["n_trades"] >= 300,
        "success": prim["n_trades"] >= 300 and (prim.get("pnl_per_contract_lo") or -1.0) > 0,
        **prim,
    }
    return out


def run(cfg: Config) -> dict[str, Any]:
    out = evaluate(cfg, panels(cfg))
    (cfg.path("tables") / OUT).write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out
