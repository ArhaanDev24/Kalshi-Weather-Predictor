"""Settle paper positions against Kalshi results and compare with the backtest (edge decay)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import polars as pl

from kwe.backtest.accounting import Fill, settle
from kwe.config import Config
from kwe.ingest.kalshi import KalshiClient
from kwe.live.paper_trader import ORDER_SCHEMA
from kwe.util import fnum

ON_TIME_MINUTES = 25.0  # same window as the paper trader's DECISION_WINDOW_MIN


def load_orders(cfg: Config) -> pl.DataFrame:
    files = sorted((cfg.path("paper") / "orders").glob("*.parquet"))
    frames = [pl.read_parquet(f) for f in files]
    frames = [f for f in frames if f.height]
    # Older log files predate the ``minutes_late`` column; it is null for them.
    if not frames:
        return pl.DataFrame(schema=ORDER_SCHEMA)
    return pl.concat(frames, how="diagonal_relaxed")


def market_result(client: KalshiClient, ticker: str) -> str | None:
    for path in (f"/markets/{ticker}", f"/historical/markets/{ticker}"):
        try:
            raw = client.get(path, partition="market", cache=False)
        except httpx.HTTPStatusError:
            continue
        result = (raw.get("market") or {}).get("result")
        if result in ("yes", "no"):
            return str(result)
    return None


def run(cfg: Config) -> dict[str, Any]:
    orders = load_orders(cfg)
    out: dict[str, Any] = {"orders": orders.height}
    if orders.is_empty():
        return out
    client = KalshiClient(cfg)
    results = {t: market_result(client, t) for t in orders["market_ticker"].unique().to_list()}
    client.http.close()
    rows = []
    for o in orders.iter_rows(named=True):
        res = results.get(o["market_ticker"])
        pnl = None
        if res is not None:
            pnl = settle(Fill(o["market_ticker"], o["side"], o["qty"], o["price"], o["fee"]), res)
        rows.append({**o, "result": res, "pnl": pnl})
    settled = pl.DataFrame(rows, infer_schema_length=None)
    root = cfg.path("paper")
    settled.write_parquet(root / "settled.parquet")
    done = settled.drop_nulls("pnl")
    out |= {"settled_orders": done.height, "open_orders": settled.height - done.height}
    if done.height:
        qty = fnum(done["qty"].sum())
        live = {
            "pnl": fnum(done["pnl"].sum()),
            "cost": fnum((done["qty"] * done["price"] + done["fee"]).sum()),
            "hit_rate": fnum((done["pnl"] > 0).mean()),
            "predicted_edge_per_contract": fnum((done["edge"] * done["qty"]).sum()) / qty,
            "realised_edge_per_contract": fnum(done["pnl"].sum()) / qty,
        }
        out["live"] = live
        # Scheduled runs can be late; report punctual and late fills separately.
        if "minutes_late" in done.columns:
            late = pl.col("minutes_late").fill_null(0.0) > ON_TIME_MINUTES
            by_timing = {}
            for name, sub in (("on_time", done.filter(~late)), ("late", done.filter(late))):
                if sub.height:
                    by_timing[name] = {
                        "orders": sub.height,
                        "realised_edge_per_contract": fnum(sub["pnl"].sum())
                        / fnum(sub["qty"].sum()),
                    }
            out["by_timing"] = by_timing
        bt_path = cfg.path("tables") / "backtest_holdout.json"
        if bt_path.exists():
            bt = json.loads(bt_path.read_text())["summary"]
            out["backtest_holdout"] = {
                "predicted_edge_per_contract": bt.get("avg_predicted_edge"),
                "realised_edge_per_contract": bt.get("avg_realized_edge"),
                "hit_rate": bt.get("hit_rate"),
            }
            if bt.get("avg_realized_edge") is not None:
                out["edge_decay_per_contract"] = (
                    live["realised_edge_per_contract"] - bt["avg_realized_edge"]
                )
    (root / "paper_report.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    lines = [
        "# Paper trading vs backtest",
        "",
        f"Orders logged: {orders.height}; settled: "
        f"{out.get('settled_orders', 0)}; still open: {out.get('open_orders', orders.height)}.",
    ]
    if "live" in out:
        lv = out["live"]
        lines += [
            "",
            f"- Live paper P&L: ${lv['pnl']:.2f} on ${lv['cost']:.2f} deployed",
            f"- Hit rate: {lv['hit_rate']:.1%}",
            f"- Edge per contract: predicted {lv['predicted_edge_per_contract']:+.3f}, "
            f"realised {lv['realised_edge_per_contract']:+.3f}",
        ]
        if "backtest_holdout" in out:
            b = out["backtest_holdout"]
            lines.append(
                f"- Backtest (holdout) realised edge per contract: "
                f"{b['realised_edge_per_contract']:+.3f}"
            )
    (root / "paper_report.md").write_text("\n".join(lines) + "\n")
    return out
