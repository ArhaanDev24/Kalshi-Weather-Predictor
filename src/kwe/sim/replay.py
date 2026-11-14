"""Historical replay of the strategy on the real recorded data.

The replay reads only what the research pipeline produced from public sources: Kalshi's
recorded bid/ask quotes and settled results, the walk-forward model probabilities and full
predictive distributions, the forecast inputs available at each decision, and the official
daily highs. Nothing is simulated or synthesised: a "simulation" here means re-running the
paper's backtest engine (``kwe.backtest.engine.run_backtest``) over the recorded panel with
settings you choose, and stepping through it one decision time at a time, with each event's
outcome hidden until it has settled.

Data come from a *bundle* (``data/sim/``), built once from the pipeline outputs with
``kwe sim-bundle``. The bundle can be copied to another machine to replay without
re-running the multi-hour download.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import polars as pl

from kwe.backtest.engine import BtParams, run_backtest
from kwe.config import ROOT, Config, load_config
from kwe.log import get_logger
from kwe.markets.fees import FeeSchedule, fee_per_contract_approx
from kwe.pipeline_analysis import win_rate_by_confidence

log = get_logger(__name__)

BUNDLE_DIR = ROOT / "data" / "sim"
SEGMENTS = ("validation", "holdout")
SIGNALS = {
    "blend_gbm": "Model-market blend (GBM) - the paper's frozen signal",
    "gbm": "GBM quantile model alone",
    "blend_emos": "Model-market blend (EMOS)",
    "emos": "EMOS with observations alone",
}
SIZING = {
    "unit": "One contract per signal (the paper's primary measure)",
    "max10": "Quarter-Kelly, previous-hour volume cap, at most 10 contracts per fill",
}
PANEL_COLS = [
    "city",
    "date",
    "decision_id",
    "decision_ts",
    "event_ticker",
    "market_ticker",
    "lower_f",
    "upper_f",
    "result",
    "settlement_source",
    "exhaustive",
    "n_markets",
    "yes_bid",
    "yes_ask",
    "mid",
    "spread",
    "window_volume",
    "prev_volume",
    "p_mkt",
    "p_gbm",
    "p_emos",
    "p_blend_gbm",
    "p_blend_emos",
    "y",
    "position",
]
GUIDANCE_COLS = {
    "f_mos_gfs": "GFS MOS",
    "f_mos_nam": "NAM MOS",
    "f_mos_nbs": "NBM",
    "f_om_gfs_seamless": "GFS",
    "f_om_ecmwf_ifs025": "ECMWF",
    "f_om_icon_seamless": "ICON",
    "f_om_gem_seamless": "GEM",
    "ens_mean": "Bias-corrected mean",
    "obs_max": "Observed max so far",
    "obs_last": "Latest observation",
}
RUNS = (("nyc", "config.yaml"), ("cities", "config.cities.yaml"))


# --------------------------------------------------------------------------- bundle
def build_bundle(out: Path = BUNDLE_DIR) -> dict[str, Any]:
    """Collect the replay inputs from the pipeline outputs of the NYC and six-city runs."""
    out.mkdir(parents=True, exist_ok=True)
    panels, pmfs, guides, labels = [], [], [], []
    for run, cfg_name in RUNS:
        cfg = load_config(str(ROOT / cfg_name))
        res, clean, feats = cfg.path("results"), cfg.path("clean"), cfg.path("features")
        for seg in SEGMENTS:
            p = res / f"panel_{seg}.parquet"
            if not p.exists():
                log.warning("sim.bundle.missing", run=run, file=str(p))
                continue
            panel = pl.read_parquet(p)
            cols = [c for c in PANEL_COLS if c in panel.columns]
            panels.append(panel.select(cols).with_columns(segment=pl.lit(seg), run=pl.lit(run)))
            m = res / f"pmfs_{seg}.parquet"
            if m.exists():
                pmfs.append(
                    pl.read_parquet(m)
                    .filter(pl.col("model_id") == "gbm")
                    .select("city", "date", "decision_id", "pmf_lo", "pmf")
                )
        f = feats / "decisions.parquet"
        if f.exists():
            g = pl.read_parquet(f)
            guides.append(
                g.select(
                    ["city", "date", "decision_id", *[c for c in GUIDANCE_COLS if c in g.columns]]
                )
            )
        lab = clean / "labels.parquet"
        if lab.exists():
            labels.append(
                pl.read_parquet(lab).select("city", "date", "tmax_f", "settlement_source")
            )
    if not panels:
        raise SystemExit(
            "No pipeline outputs found. Run `make all` (and the city replication) first, or "
            "copy a replay bundle into data/sim/."
        )
    panel = pl.concat(panels, how="diagonal_relaxed")
    panel.write_parquet(out / "panel.parquet")
    pl.concat(pmfs, how="diagonal_relaxed").write_parquet(out / "pmf.parquet")
    pl.concat(guides, how="diagonal_relaxed").unique(["city", "date", "decision_id"]).write_parquet(
        out / "guidance.parquet"
    )
    pl.concat(labels, how="diagonal_relaxed").unique(["city", "date"]).write_parquet(
        out / "labels.parquet"
    )
    shutil.copy(ROOT / "reports" / "tables" / "frozen.json", out / "frozen.json")
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        commit = "unknown"
    manifest = {
        "built_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "git_commit": commit,
        "rows": panel.height,
        "events": panel["event_ticker"].n_unique(),
        "cities": sorted(panel["city"].unique().to_list()),
        "first_date": str(panel["date"].min()),
        "last_date": str(panel["date"].max()),
        "sources": [
            "Kalshi public market-data API (quotes, results)",
            "NWS climate reports, METAR, GFS/NAM MOS and NBM via the Iowa Environmental Mesonet",
            "Open-Meteo previous-runs archive (GFS, ECMWF, ICON, GEM)",
        ],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


# --------------------------------------------------------------------------- replay
def bucket_label(lower: int | None, upper: int | None) -> str:
    if lower is None and upper is not None:
        return f"{upper}° or below"
    if upper is None and lower is not None:
        return f"{lower}° or above"
    return f"{lower}-{upper}°"


@dataclass
class Run:
    """One strategy re-run over one city and segment, ready to step through."""

    key: str
    city: str
    segment: str
    signal: str
    threshold: float
    sizing: str
    snapshots: list[tuple[dt.datetime, str]]
    rows: dict[tuple[dt.datetime, str], list[dict[str, Any]]]
    trades: pl.DataFrame
    tz: ZoneInfo
    equity: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        t = self.trades
        n = int(t["qty"].sum()) if t.height else 0
        return {
            "key": self.key,
            "city": self.city,
            "segment": self.segment,
            "signal": self.signal,
            "threshold": self.threshold,
            "sizing": self.sizing,
            "frames": len(self.snapshots),
            "trades": t.height,
            "contracts": n,
            "pnl": float(t["pnl"].sum()) if t.height else 0.0,
            "pnl_per_contract": float(t["pnl"].sum()) / n if n else None,
            "first": self.snapshots[0][0].isoformat() if self.snapshots else None,
            "last": self.snapshots[-1][0].isoformat() if self.snapshots else None,
        }


class Replay:
    def __init__(self, bundle: Path = BUNDLE_DIR, cfg: Config | None = None) -> None:
        if not (bundle / "panel.parquet").exists():
            raise FileNotFoundError(f"no replay bundle in {bundle}; run `kwe sim-bundle`")
        self.bundle = bundle
        self.cfg = cfg or load_config(str(ROOT / "config.yaml"))
        self.cities_cfg = load_config(str(ROOT / "config.cities.yaml"))
        self.panel = pl.read_parquet(bundle / "panel.parquet")
        self.pmf = pl.read_parquet(bundle / "pmf.parquet")
        self.guidance = pl.read_parquet(bundle / "guidance.parquet")
        self.labels = pl.read_parquet(bundle / "labels.parquet")
        self.frozen = json.loads((bundle / "frozen.json").read_text())
        self.manifest = json.loads((bundle / "manifest.json").read_text())
        self.fees = FeeSchedule.from_api(
            [],
            coefficient=self.cfg.fees.quadratic_coefficient,
            balance_precision=self.cfg.fees.balance_precision,
        )
        self._runs: dict[str, Run] = {}
        self._pmf_idx = {
            (r["city"], r["date"], r["decision_id"]): (r["pmf_lo"], r["pmf"])
            for r in self.pmf.iter_rows(named=True)
        }
        self._guide_idx = {
            (r["city"], r["date"], r["decision_id"]): r for r in self.guidance.iter_rows(named=True)
        }
        self._label_idx = {(r["city"], r["date"]): r for r in self.labels.iter_rows(named=True)}

    # ---- metadata
    def city_name(self, cid: str) -> str:
        for cfg in (self.cfg, self.cities_cfg):
            if cid in cfg.cities:
                return cfg.cities[cid].name
        return cid

    def city_tz(self, cid: str) -> ZoneInfo:
        for cfg in (self.cfg, self.cities_cfg):
            if cid in cfg.cities:
                return cfg.cities[cid].tz
        return ZoneInfo("America/New_York")

    def meta(self) -> dict[str, Any]:
        avail = (
            self.panel.group_by("city", "segment")
            .agg(
                first=pl.col("date").min(),
                last=pl.col("date").max(),
                events=pl.col("event_ticker").n_unique(),
            )
            .sort("city", "segment")
        )
        cities = []
        for cid in sorted(self.panel["city"].unique().to_list(), key=lambda c: (c != "nyc", c)):
            segs = {
                r["segment"]: {
                    "first": str(r["first"]),
                    "last": str(r["last"]),
                    "events": r["events"],
                }
                for r in avail.filter(pl.col("city") == cid).iter_rows(named=True)
            }
            cities.append({"id": cid, "name": self.city_name(cid), "segments": segs})
        return {
            "cities": cities,
            "signals": SIGNALS,
            "sizing": SIZING,
            "frozen": {
                "signal": self.frozen["signal"],
                "threshold": self.frozen["edge_threshold"],
            },
            "manifest": self.manifest,
        }

    # ---- strategy re-run
    def run(
        self,
        city: str,
        segment: str,
        signal: str | None = None,
        threshold: float | None = None,
        sizing: str = "unit",
    ) -> Run:
        signal = signal or self.frozen["signal"]
        threshold = float(self.frozen["edge_threshold"] if threshold is None else threshold)
        if signal not in SIGNALS:
            raise ValueError(f"unknown signal {signal!r}")
        if sizing not in SIZING:
            raise ValueError(f"unknown sizing {sizing!r}")
        segs = list(SEGMENTS) if segment == "both" else [segment]
        key = f"{city}|{segment}|{signal}|{threshold:.4f}|{sizing}"
        if key in self._runs:
            return self._runs[key]
        panel = self.panel.filter(pl.col("city") == city, pl.col("segment").is_in(segs))
        if panel.is_empty():
            raise ValueError(f"no recorded data for {city} / {segment}")
        panel = panel.sort("decision_ts", "event_ticker", "market_ticker").with_columns(
            _unlimited=pl.lit(1e12)
        )
        over: dict[str, Any] = {"edge_threshold": threshold}
        if sizing == "unit":
            over |= {"max_contracts": 1.0, "liquidity_col": "_unlimited"}
        else:
            over |= {"max_contracts": 10.0, "liquidity_col": "prev_volume"}
        params = BtParams.from_config(self.cfg, f"replay|{key}", **over)
        trades = run_backtest(panel, self.fees, params, prob_col=f"p_{signal}")
        rows: dict[tuple[dt.datetime, str], list[dict[str, Any]]] = {}
        for r in panel.iter_rows(named=True):
            rows.setdefault((r["decision_ts"], r["event_ticker"]), []).append(r)
        snaps = sorted(rows)
        run = Run(
            key=key,
            city=city,
            segment=segment,
            signal=signal,
            threshold=threshold,
            sizing=sizing,
            snapshots=snaps,
            rows=rows,
            trades=trades,
            tz=self.city_tz(city),
        )
        if trades.height:
            daily = (
                trades.group_by("date")
                .agg(pnl=pl.col("pnl").sum(), n=pl.col("qty").sum())
                .sort("date")
                .with_columns(cum=pl.col("pnl").cum_sum())
            )
            run.equity = [
                {"date": str(r["date"]), "pnl": r["pnl"], "cum": r["cum"]}
                for r in daily.iter_rows(named=True)
            ]
        if len(self._runs) > 24:
            self._runs.pop(next(iter(self._runs)))
        self._runs[key] = run
        log.info("sim.run", **{k: v for k, v in run.summary().items() if k != "key"})
        return run

    def get_run(self, key: str) -> Run:
        return self._runs[key]

    # ---- one frame
    def frame(self, run: Run, i: int) -> dict[str, Any]:
        i = max(0, min(i, len(run.snapshots) - 1))
        ts, event = run.snapshots[i]
        rows = sorted(
            run.rows[(ts, event)],
            key=lambda r: r["lower_f"] if r["lower_f"] is not None else -999,
        )
        local = ts.astimezone(run.tz)
        today = local.date()
        r0 = rows[0]
        date, did, city = r0["date"], r0["decision_id"], r0["city"]
        t = run.trades
        now_trades = t.filter((pl.col("decision_ts") == ts) & (pl.col("event_ticker") == event))
        taken = {(r["market_ticker"]): r for r in now_trades.iter_rows(named=True)}
        held = t.filter((pl.col("event_ticker") == event) & (pl.col("decision_ts") < ts))
        held_by: dict[str, list[str]] = {}
        for r in held.iter_rows(named=True):
            held_by.setdefault(r["market_ticker"], []).append(f"{r['side'].upper()} {r['qty']:.0f}")
        sig = f"p_{run.signal}"
        series = event.rsplit("-", 1)[0]
        mult = self.fees.rule(series, ts).multiplier
        buckets = []
        for r in rows:
            bid, ask = r["yes_bid"], r["yes_ask"]
            p = r[sig]

            def edge(p_side: float | None, price: float | None) -> float | None:
                if p_side is None or price is None or not 0.0 < price < 1.0:
                    return None
                return (
                    p_side
                    - price
                    - fee_per_contract_approx(
                        price, multiplier=mult, coefficient=self.fees.coefficient
                    )
                )

            tr = taken.get(r["market_ticker"])
            buckets.append(
                {
                    "label": bucket_label(r["lower_f"], r["upper_f"]),
                    "lower": r["lower_f"],
                    "upper": r["upper_f"],
                    "bid": bid,
                    "ask": ask,
                    "p_mkt": r["p_mkt"],
                    "p_model": r["p_gbm"],
                    "p_signal": p,
                    "edge_yes": edge(p, ask),
                    "edge_no": edge(None if p is None else 1 - p, None if bid is None else 1 - bid),
                    "trade": None
                    if tr is None
                    else {
                        "side": tr["side"],
                        "qty": tr["qty"],
                        "price": tr["price"],
                        "fee": tr["fee"],
                        "win_prob": tr["p_model"],
                        "edge": tr["edge"],
                    },
                    "held": held_by.get(r["market_ticker"], []),
                    # The outcome is only shown once the event's climate day is over.
                    "won": bool(r["y"] == 1.0) if (r["y"] is not None and date < today) else None,
                }
            )
        pmf_lo, pmf = self._pmf_idx.get((city, date, did), (None, None))
        dist = None
        if pmf is not None:
            arr = np.asarray(pmf, dtype=np.float64)
            nz = np.flatnonzero(arr > 1e-4)
            if nz.size:
                a, b = int(nz[0]), int(nz[-1])
                dist = {"lo": int(pmf_lo) + a, "p": [round(float(x), 5) for x in arr[a : b + 1]]}
        g = self._guide_idx.get((city, date, did), {})
        guidance = [
            {"name": name, "value": g.get(col)}
            for col, name in GUIDANCE_COLS.items()
            if g.get(col) is not None
        ]
        # Everything known as of this frame: events whose climate day has ended are settled.
        upto = t.filter(pl.col("decision_ts") <= ts)
        settled = upto.filter(pl.col("date") < today)
        n_set = int(settled["qty"].sum()) if settled.height else 0
        stats = {
            "entered": upto.height,
            "settled": settled.height,
            "contracts_settled": n_set,
            "pnl": float(settled["pnl"].sum()) if settled.height else 0.0,
            "fees": float(settled["fee"].sum()) if settled.height else 0.0,
            "pnl_per_contract": float(settled["pnl"].sum()) / n_set if n_set else None,
            "hit_rate": float((settled["pnl"] > 0).mean()) if settled.height else None,  # type: ignore[arg-type]
            "open_positions": upto.height - settled.height,
        }
        # Track record known at this moment: only bets whose events had already settled.
        bands: list[dict[str, Any]] = win_rate_by_confidence(settled)
        track: dict[str, Any] = {"n_trades": settled.height, "bands": bands}
        for bk in buckets:
            if bk["trade"] is not None:
                p_win = bk["trade"]["win_prob"]
                bk["trade"]["track"] = next(
                    (
                        x
                        for x in bands
                        if x["band"][0] <= p_win < x["band"][1]
                        or (x["band"][1] >= 1.0 and p_win >= x["band"][0])
                    ),
                    None,
                )
        tape = [
            {
                "time": r["decision_ts"].astimezone(run.tz).strftime("%Y-%m-%d %H:%M"),
                "market": r["market_ticker"],
                "side": r["side"].upper(),
                "qty": r["qty"],
                "price": r["price"],
                "edge": r["edge"],
                "win_prob": r["p_model"],
                "pnl": r["pnl"] if r["date"] < today else None,
            }
            for r in upto.tail(14).reverse().iter_rows(named=True)
        ]
        last_settled = None
        lab_date = today - dt.timedelta(days=1)
        lab = self._label_idx.get((city, lab_date))
        if lab is not None:
            day = t.filter(pl.col("date") == lab_date)
            last_settled = {
                "date": str(lab_date),
                "tmax_f": lab["tmax_f"],
                "source": lab["settlement_source"],
                "trades": day.height,
                "pnl": float(day["pnl"].sum()) if day.height else 0.0,
            }
        return {
            "i": i,
            "n": len(run.snapshots),
            "ts": ts.isoformat(),
            "local": local.strftime("%a %d %b %Y, %H:%M"),
            "tz": str(run.tz),
            "event": event,
            "event_date": str(date),
            "decision_id": did,
            "segment": "holdout" if date >= self.cfg.splits.holdout_start else "validation",
            "settlement_source": r0["settlement_source"],
            "city": self.city_name(city),
            "buckets": buckets,
            "dist": dist,
            "guidance": guidance,
            "stats": stats,
            "tape": tape,
            "track_record": track,
            "last_settled": last_settled,
            "cum_date": str(today),
        }

    def index_for_date(self, run: Run, date: dt.date) -> int:
        for i, (ts, _) in enumerate(run.snapshots):
            if ts.astimezone(run.tz).date() >= date:
                return i
        return len(run.snapshots) - 1


__all__ = ["Replay", "Run", "bucket_label", "build_bundle"]
