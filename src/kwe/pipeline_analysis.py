"""Analysis stages: forecast skill (RQ1), market analysis (RQ2-RQ3), backtest (RQ5)."""

from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import subprocess
from dataclasses import replace
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.accounting import Fill, exit_pnl
from kwe.backtest.bootstrap import block_bootstrap, ratio_of_sums
from kwe.backtest.deflated_sharpe import deflated_sharpe
from kwe.backtest.engine import BtParams, VariantRegistry, random_entry_baseline, run_backtest
from kwe.backtest.execution import Quote, exit_price
from kwe.backtest.metrics import daily_pnl, summarize
from kwe.config import ROOT, Config, load_config
from kwe.data.storage import read_table
from kwe.eval.calibration import pit_histogram, reliability_curve
from kwe.eval.encompassing import blend, encompassing_regression
from kwe.eval.market_compare import (
    dm_by_lead,
    favourite_longshot_bins,
    favourite_longshot_regression,
    murphy_by_group,
)
from kwe.log import get_logger
from kwe.markets.fees import FeeSchedule, taker_fee
from kwe.pipeline_data import load_pit
from kwe.pipeline_research import (
    MODEL_ORDER,
    bucket_probabilities,
    build_panel,
    common_sample,
    event_scores,
    features_path,
    mean_with_ci,
    pmf_path,
    pmf_scores,
    segment_dates,
    skill_with_ci,
    write_json,
)
from kwe.util import fnum

log = get_logger(__name__)
PIT_BINS = 10
BLEND_MIN_EVENTS = 150
BLEND_REFIT_DAYS = 30
MIN_TRADES_FOR_SELECTION = 100
SHUFFLE_REPS = 20
CANDIDATE_SIGNALS = ["emos", "gbm", "blend_emos", "blend_gbm"]


def fee_schedule(cfg: Config) -> FeeSchedule:
    path = cfg.path("clean") / "fee_changes.json"
    changes = json.loads(path.read_text()).get("series_fee_change_arr", []) if path.exists() else []
    return FeeSchedule.from_api(
        changes,
        coefficient=cfg.fees.quadratic_coefficient,
        balance_precision=cfg.fees.balance_precision,
    )


def panel_path(cfg: Config, segment: str) -> Any:
    return cfg.path("results") / f"panel_{segment}.parquet"


def trades_path(cfg: Config, segment: str) -> Any:
    return cfg.path("results") / f"trades_{segment}.parquet"


def frozen_path(cfg: Config) -> Any:
    return cfg.path("tables") / "frozen.json"


def add_walk_forward_blend(
    cfg: Config, panel: pl.DataFrame, model: str, history: pl.DataFrame | None = None
) -> pl.DataFrame:
    """Out-of-sample blend of model and market from the encompassing regression.

    Coefficients are re-estimated every ``BLEND_REFIT_DAYS`` on snapshots of strictly earlier
    dates (lagged two days so their outcomes were known), per decision time. ``history`` is an
    earlier panel (the validation panel when blending the holdout). Rows before enough history
    exists get a null blend.
    """
    floor = cfg.models.prob_floor
    col = f"p_blend_{model}"
    hist = panel if history is None else pl.concat([history, panel], how="diagonal_relaxed")
    usable = hist.filter(
        pl.col(f"p_{model}").is_not_null()
        & pl.col("p_mkt").is_not_null()
        & pl.col("y").is_not_null()
    )
    out = []
    dates = panel["date"].unique().sort().to_list()
    if not dates:
        return panel.with_columns(pl.lit(None, pl.Float64).alias(col))
    fold = dates[0]
    while fold <= dates[-1]:
        end = fold + dt.timedelta(days=BLEND_REFIT_DAYS - 1)
        chunk = panel.filter(pl.col("date").is_between(fold, end))
        for (did,), g in chunk.group_by(["decision_id"], maintain_order=True):
            tr = usable.filter(
                (pl.col("decision_id") == did) & (pl.col("date") < fold - dt.timedelta(days=2))
            )
            if tr["event_ticker"].n_unique() < BLEND_MIN_EVENTS:
                out.append(g.with_columns(pl.lit(None, pl.Float64).alias(col)))
                continue
            try:
                fit = encompassing_regression(
                    tr,
                    model_col=f"p_{model}",
                    market_col="p_mkt",
                    y_col="y",
                    cluster_col="event_ticker",
                    floor=floor,
                )
            except Exception:  # singular fits on tiny samples
                out.append(g.with_columns(pl.lit(None, pl.Float64).alias(col)))
                continue
            ok = g[f"p_{model}"].is_not_null() & g["p_mkt"].is_not_null()
            pm = g[f"p_{model}"].fill_null(0.5).to_numpy()
            pk = g["p_mkt"].fill_null(0.5).to_numpy()
            b = blend(pm, pk, fit["params"], floor)
            out.append(g.with_columns(pl.when(ok).then(pl.Series(b)).otherwise(None).alias(col)))
        fold = end + dt.timedelta(days=1)
    res = pl.concat(out, how="diagonal_relaxed")
    # Renormalise within each event snapshot so blended bucket probabilities sum to 1.
    res = (
        res.with_columns(
            _s=pl.col(col).sum().over(["event_ticker", "decision_id"]),
            _k=pl.col(col).is_not_null().sum().over(["event_ticker", "decision_id"]),
            _n=pl.len().over(["event_ticker", "decision_id"]),
        )
        .with_columns(
            pl.when((pl.col("_k") == pl.col("_n")) & (pl.col("_s") > 0))
            .then(pl.col(col) / pl.col("_s"))
            .otherwise(None)
            .alias(col)
        )
        .drop("_s", "_k", "_n")
    )
    return res.sort(["decision_ts", "event_ticker", "market_ticker"])


def make_panel(
    cfg: Config, segment: str, *, price_shift_hours: float = 0.0, save: bool = True
) -> pl.DataFrame:
    pit = load_pit(cfg)
    first, last = segment_dates(cfg, segment)
    feats = pl.read_parquet(features_path(cfg)).filter(pl.col("date").is_between(first, last))
    pmfs = pl.read_parquet(pmf_path(cfg, segment))
    preds = bucket_probabilities(pmfs, read_table(cfg, "markets"))
    panel = build_panel(cfg, pit, feats, preds, price_shift_hours=price_shift_hours)
    history = None
    if segment == "holdout" and panel_path(cfg, "validation").exists():
        history = pl.read_parquet(panel_path(cfg, "validation"))
    for m in ("emos", "gbm"):
        if f"p_{m}" in panel.columns:
            panel = add_walk_forward_blend(cfg, panel, m, history)
    if save:
        panel.write_parquet(panel_path(cfg, segment))
        if price_shift_hours == 0.0:
            preds.write_parquet(cfg.path("results") / f"predictions_{segment}.parquet")
    return panel


# ------------------------------------------------------------------ RQ1: skill
def evaluate_skill(cfg: Config, segment: str) -> dict[str, Any]:
    pmfs = pl.read_parquet(pmf_path(cfg, segment))
    labels = read_table(cfg, "labels")
    sc = pmf_scores(pmfs, labels, cfg.seed)
    models = [m for m in MODEL_ORDER if m in sc["model_id"].unique().to_list()]
    keys = ["city", "date", "decision_id"]
    sc_c = common_sample(sc, "model_id", models, keys)
    rows = []
    for did in [d.id for d in cfg.decision_times] + ["all"]:
        sub = sc_c if did == "all" else sc_c.filter(pl.col("decision_id") == did)
        ref = sub.filter(pl.col("model_id") == "climatology")
        for m in models:
            g = sub.filter(pl.col("model_id") == m)
            if g.is_empty():
                continue
            ci = mean_with_ci(cfg, g, "crps")
            sk = skill_with_ci(cfg, g, "crps", ref) if m != "climatology" else None
            rows.append(
                {
                    "segment": segment,
                    "decision_id": did,
                    "model": m,
                    "n": g.height,
                    "crps": ci["estimate"],
                    "crps_lo": ci["lo"],
                    "crps_hi": ci["hi"],
                    "crpss_vs_clim": sk["estimate"] if sk else 0.0,
                    "crpss_lo": sk["lo"] if sk else 0.0,
                    "crpss_hi": sk["hi"] if sk else 0.0,
                    "mae": fnum(g["abs_err"].mean()),
                    "mean_sd": fnum(g["sd"].mean()),
                }
            )
    skill = pl.DataFrame(rows)
    tables = cfg.path("tables")
    skill.write_csv(tables / f"skill_crps_{segment}.csv")
    pit_rows = []
    for (m, did), g in sc.group_by(["model_id", "decision_id"], maintain_order=True):
        h = pit_histogram(g["pit"].to_numpy(), PIT_BINS)
        pit_rows += [
            {"model": m, "decision_id": did, "bin": i, "freq": float(v)} for i, v in enumerate(h)
        ]
    pl.DataFrame(pit_rows).write_csv(tables / f"pit_{segment}.csv")
    sc.write_parquet(cfg.path("results") / f"pmf_scores_{segment}.parquet")
    return {"rows": skill.height}


def pairwise_model_comparison(cfg: Config, scores: pl.DataFrame, segment: str) -> pl.DataFrame:
    """Every model against every simpler model: DM test on daily mean bucket log loss."""
    models = [m for m in MODEL_ORDER if m in scores["forecaster"].unique().to_list()]
    frames = []
    for i, a in enumerate(models):
        for b in models[:i]:
            sub = common_sample(scores, "forecaster", [a, b], ["event_ticker", "decision_id"])
            frames.append(dm_by_lead(sub, a, b, "log_loss"))
    out = pl.concat([f for f in frames if f.height]) if frames else pl.DataFrame()
    out.write_csv(cfg.path("tables") / f"model_pairwise_dm_{segment}.csv")
    return out


# ---------------------------------------------------- RQ1-RQ3: models vs market
def evaluate_market(cfg: Config, segment: str, primary: str | None = None) -> dict[str, Any]:
    panel = pl.read_parquet(panel_path(cfg, segment))
    tables = cfg.path("tables")
    floor = cfg.models.prob_floor
    e = cfg.evaluation
    model_cols = [f"p_{m}" for m in MODEL_ORDER if f"p_{m}" in panel.columns]
    blend_cols = [c for c in panel.columns if c.startswith("p_blend_")]
    scores = event_scores(panel, [*model_cols, "p_mkt", *blend_cols], floor)
    scores.write_parquet(cfg.path("results") / f"event_scores_{segment}.parquet")
    pairwise_model_comparison(cfg, scores, segment)

    # Bucket-level scores per forecaster on the common sample (all models + market present).
    core = [c.removeprefix("p_") for c in [*model_cols, "p_mkt"]]
    common = common_sample(scores, "forecaster", core, ["event_ticker", "decision_id"])
    rows = []
    for did in [d.id for d in cfg.decision_times] + ["all"]:
        sub = common if did == "all" else common.filter(pl.col("decision_id") == did)
        ref = sub.filter(pl.col("forecaster") == "climatology")
        for f in core:
            g = sub.filter(pl.col("forecaster") == f)
            if g.is_empty():
                continue
            row: dict[str, Any] = {
                "segment": segment,
                "decision_id": did,
                "forecaster": f,
                "n_events": g.height,
            }
            for metric in ("log_loss", "rps", "brier"):
                ci = mean_with_ci(cfg, g, metric)
                row |= {metric: ci["estimate"], f"{metric}_lo": ci["lo"], f"{metric}_hi": ci["hi"]}
            sk = (
                skill_with_ci(cfg, g, "log_loss", ref)
                if f != "climatology" and ref.height
                else None
            )
            row["log_loss_skill_vs_clim"] = sk["estimate"] if sk else 0.0
            row["log_loss_skill_lo"] = sk["lo"] if sk else 0.0
            row["log_loss_skill_hi"] = sk["hi"] if sk else 0.0
            rows.append(row)
    table = pl.DataFrame(rows)
    table.write_csv(tables / f"scores_vs_market_{segment}.csv")

    if primary is None:
        # Model selection on validation only: lowest pooled bucket log loss among the models.
        pooled = table.filter(
            (pl.col("decision_id") == "all") & pl.col("forecaster").is_in(["emos", "gbm"])
        )
        primary = str(pooled.sort("log_loss")["forecaster"][0])

    dm_frames = [
        dm_by_lead(common, m, "mkt", metric)
        for m in core
        if m != "mkt"
        for metric in ("log_loss", "rps")
    ]
    for bc in blend_cols:
        name = bc.removeprefix("p_")
        sub = common_sample(scores, "forecaster", [name, "mkt"], ["event_ticker", "decision_id"])
        dm_frames.append(dm_by_lead(sub, name, "mkt", "log_loss"))
    pl.concat([f for f in dm_frames if f.height]).write_csv(tables / f"dm_vs_market_{segment}.csv")

    # RQ2: market calibration.
    quoted = panel.filter(pl.col("mid").is_not_null() & pl.col("y").is_not_null())
    murphy_by_group(quoted, "p_mkt", ["decision_id"], e.reliability_bins).write_csv(
        tables / f"market_murphy_by_lead_{segment}.csv"
    )
    murphy_by_group(quoted, "p_mkt", ["position"], e.reliability_bins).write_csv(
        tables / f"market_murphy_by_position_{segment}.csv"
    )
    rel_frames = []
    for label, sub in (
        [("all", quoted)]
        + [(d.id, quoted.filter(pl.col("decision_id") == d.id)) for d in cfg.decision_times]
        + [
            (p, quoted.filter(pl.col("position") == p))
            for p in ("lower_tail", "middle", "upper_tail")
        ]
    ):
        if sub.drop_nulls("p_mkt").height < 50:
            continue
        for fc in ["p_mkt", f"p_{primary}"]:
            r = reliability_curve(
                sub,
                fc,
                "y",
                bins=e.reliability_bins,
                reps=e.bootstrap_reps // 4,
                block=e.block_days,
                seed=cfg.seed,
            )
            rel_frames.append(r.with_columns(group=pl.lit(label), forecaster=pl.lit(fc)))
    pl.concat(rel_frames).write_csv(tables / f"reliability_{segment}.csv")
    fl: dict[str, Any] = {"all": favourite_longshot_regression(quoted, "mid")}
    for d in cfg.decision_times:
        sub = quoted.filter(pl.col("decision_id") == d.id)
        if sub.height > 100:
            fl[d.id] = favourite_longshot_regression(sub, "mid")
    write_json(cfg, f"favourite_longshot_{segment}.json", fl)
    favourite_longshot_bins(
        quoted, "mid", reps=e.bootstrap_reps, block=e.block_days, seed=cfg.seed
    ).write_csv(tables / f"favourite_longshot_bins_{segment}.csv")
    over = (
        quoted.group_by("decision_id")
        .agg(
            overround=pl.col("overround").mean(),
            spread=pl.col("spread").mean(),
            spread_median=pl.col("spread").median(),
            n=pl.len(),
        )
        .sort("decision_id")
    )
    over.write_csv(tables / f"market_quotes_{segment}.csv")

    # RQ3: encompassing.
    enc: dict[str, Any] = {}
    both = panel.filter(pl.col("p_mkt").is_not_null() & pl.col("y").is_not_null())
    for m in ("emos", "gbm", "mos", "raw_ensemble"):
        if f"p_{m}" not in both.columns:
            continue
        enc[m] = {}
        for did in [d.id for d in cfg.decision_times] + ["all"]:
            sub = both if did == "all" else both.filter(pl.col("decision_id") == did)
            sub = sub.drop_nulls(f"p_{m}")
            if sub["event_ticker"].n_unique() < 50:
                continue
            fit = encompassing_regression(
                sub,
                model_col=f"p_{m}",
                market_col="p_mkt",
                y_col="y",
                cluster_col="event_ticker",
                floor=floor,
            )
            fit.pop("params")
            enc[m][did] = fit
    write_json(cfg, f"encompassing_{segment}.json", enc)
    if segment == "validation":
        write_json(
            cfg,
            "primary_model.json",
            {
                "primary_model": primary,
                "rule": "lowest pooled bucket log loss on validation among emos and gbm",
            },
        )
    cover = (
        panel.filter(pl.col("exhaustive"))
        .group_by("decision_id")
        .agg(
            snapshots=pl.col("event_ticker").n_unique(),
            with_market_forecast=pl.col("event_ticker")
            .filter(pl.col("p_mkt").is_not_null())
            .n_unique(),
        )
        .sort("decision_id")
    )
    cover.write_csv(tables / f"market_forecast_coverage_{segment}.csv")
    return {"primary_model": primary, "n_snapshots": int(scores["event_ticker"].n_unique())}


# ------------------------------------------------------------------ RQ5: backtest
def calendar(cfg: Config, segment: str) -> list[object]:
    first, last = segment_dates(cfg, segment)
    return [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]


def run_variant(
    cfg: Config,
    panel: pl.DataFrame,
    fees: FeeSchedule,
    signal: str,
    segment: str,
    registry: VariantRegistry | None,
    **overrides: Any,
) -> tuple[pl.DataFrame, dict[str, float], BtParams]:
    tag = ",".join(f"{k}={v}" for k, v in sorted(overrides.items()))
    params = BtParams.from_config(cfg, f"{signal}|{tag}" if tag else signal, **overrides)
    trades = run_backtest(panel, fees, params, prob_col=f"p_{signal}")
    e = cfg.evaluation
    cal = calendar(cfg, segment)
    summary = summarize(
        trades,
        cal,
        bankroll=params.bankroll,
        reps=e.bootstrap_reps // 4,
        block=e.block_days,
        seed=cfg.seed,
    )
    if registry is not None:
        d = daily_pnl(trades, cal)["pnl"].to_numpy() / params.bankroll
        sd = d.std(ddof=1)
        registry.record(params, signal, segment, summary, float(d.mean() / sd) if sd > 0 else 0.0)
    return trades, summary, params


def breakdowns(cfg: Config, trades: pl.DataFrame, segment: str) -> None:
    tables = cfg.path("tables")
    t = trades.with_columns(month=pl.col("date").dt.strftime("%Y-%m"))
    for by in ("city", "decision_id", "position", "side", "month"):
        g = (
            t.group_by(by)
            .agg(
                n_trades=pl.len(),
                pnl=pl.col("pnl").sum(),
                cost=pl.col("cost").sum(),
                fees=pl.col("fee").sum(),
                hit_rate=(pl.col("pnl") > 0).mean(),
                pred_edge=(pl.col("edge") * pl.col("qty")).sum() / pl.col("qty").sum(),
                real_edge=pl.col("pnl").sum() / pl.col("qty").sum(),
            )
            .with_columns(roi=pl.col("pnl") / pl.col("cost"))
            .sort(by)
        )
        g.write_csv(tables / f"bt_by_{by}_{segment}.csv")
    # Calibration of edge: predicted vs realised edge per contract, by predicted-edge bin.
    edges = [0.0, 0.03, 0.05, 0.08, 0.12, 0.2, 1.0]
    t = t.with_columns(edge_bin=pl.col("edge").cut(edges[1:-1]).cast(pl.String))
    t.group_by("edge_bin").agg(
        n_trades=pl.len(),
        pred_edge=(pl.col("edge") * pl.col("qty")).sum() / pl.col("qty").sum(),
        real_edge=pl.col("pnl").sum() / pl.col("qty").sum(),
    ).sort("pred_edge").write_csv(tables / f"bt_edge_calibration_{segment}.csv")


def shuffled_model_pnl(
    cfg: Config,
    segment: str,
    panel: pl.DataFrame,
    fees: FeeSchedule,
    params: BtParams,
    signal: str,
    blend_params: dict[str, list[float]],
    reps: int,
) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Total P&L of the frozen strategy when the model's forecasts are shuffled across days.

    Predictive pmfs are permuted among dates within each decision time, which is what a model
    trained on shuffled labels amounts to: the right climatology but no day-specific
    information. The market and the outcomes are untouched. A strategy whose profit comes from
    forecasting skill should then earn about minus its trading costs.
    """
    model = signal.removeprefix("blend_")
    pmfs = pl.read_parquet(pmf_path(cfg, segment)).filter(pl.col("model_id") == model)
    markets = read_table(cfg, "markets")
    rng = np.random.default_rng(cfg.seed)
    keep = [c for c in panel.columns if c != f"p_{signal}"]
    out = np.zeros(reps)
    floor = cfg.models.prob_floor
    for r in range(reps):
        parts = []
        for (_did,), g in pmfs.group_by(["decision_id"], maintain_order=True):
            idx = rng.permutation(g.height)
            parts.append(g.with_columns(pmf=g["pmf"].gather(idx), pmf_lo=g["pmf_lo"].gather(idx)))
        probs = bucket_probabilities(pl.concat(parts), markets).select(
            "city",
            "date",
            "decision_id",
            "decision_ts",
            pl.col("bucket_ticker").alias("market_ticker"),
            pl.col("prob").alias("_p"),
        )
        p = panel.select(keep).join(
            probs, on=["city", "date", "decision_id", "decision_ts", "market_ticker"], how="left"
        )
        if signal.startswith("blend_"):
            frames = []
            for (did,), g in p.group_by(["decision_id"], maintain_order=True):
                prm = blend_params.get(str(did))
                ok = g["_p"].is_not_null() & g["p_mkt"].is_not_null()
                if prm is None:
                    frames.append(g.with_columns(pl.lit(None, pl.Float64).alias("_p")))
                    continue
                b = blend(
                    g["_p"].fill_null(0.5).to_numpy(),
                    g["p_mkt"].fill_null(0.5).to_numpy(),
                    prm,
                    floor,
                )
                frames.append(
                    g.with_columns(pl.when(ok).then(pl.Series(b)).otherwise(None).alias("_p"))
                )
            p = (
                pl.concat(frames)
                .with_columns(
                    _s=pl.col("_p").sum().over(["event_ticker", "decision_id"]),
                    _k=pl.col("_p").is_not_null().sum().over(["event_ticker", "decision_id"]),
                    _n=pl.len().over(["event_ticker", "decision_id"]),
                )
                .with_columns(
                    _p=pl.when((pl.col("_k") == pl.col("_n")) & (pl.col("_s") > 0))
                    .then(pl.col("_p") / pl.col("_s"))
                    .otherwise(None)
                )
                .drop("_s", "_k", "_n")
            )
        trades = run_backtest(p, fees, params, prob_col="_p")
        out[r] = float(trades["pnl"].sum())
    return out


def backtest_validation(cfg: Config) -> dict[str, Any]:
    """Variant search on validation data only; freezes the strategy for the holdout."""
    segment = "validation"
    panel = pl.read_parquet(panel_path(cfg, segment))
    fees = fee_schedule(cfg)
    registry = VariantRegistry(cfg.path("tables") / "variant_registry.jsonl")
    registry.reset()
    grid = cfg.backtest.grid
    rows = []
    signals = [s for s in CANDIDATE_SIGNALS if f"p_{s}" in panel.columns]
    for signal, thr in itertools.product(signals, grid.edge_threshold):
        _, summary, _ = run_variant(cfg, panel, fees, signal, segment, registry, edge_threshold=thr)
        rows.append({"signal": signal, "edge_threshold": thr, **summary})
    search = pl.DataFrame(rows, infer_schema_length=None)
    search.write_csv(cfg.path("tables") / "bt_threshold_search_validation.csv")
    eligible = search.filter(pl.col("n_trades") >= MIN_TRADES_FOR_SELECTION).drop_nulls("sharpe")
    best = eligible.sort("sharpe", descending=True).row(0, named=True)
    signal, thr = str(best["signal"]), float(best["edge_threshold"])

    # Sensitivity grid around the selected signal (all counted as variants tried).
    sens = []
    for t, k, s, f in itertools.product(
        grid.edge_threshold, grid.kelly_fraction, grid.extra_slippage, grid.fee_multiplier
    ):
        _, summary, _ = run_variant(
            cfg,
            panel,
            fees,
            signal,
            segment,
            registry,
            edge_threshold=t,
            kelly_fraction=k,
            extra_slippage=s,
            fee_multiplier=f,
        )
        sens.append(
            {
                "edge_threshold": t,
                "kelly_fraction": k,
                "extra_slippage": s,
                "fee_multiplier": f,
                "n_trades": summary["n_trades"],
                "total_pnl": summary["total_pnl"],
                "sharpe": summary["sharpe"],
                "roi_on_deployed": summary["roi_on_deployed"],
            }
        )
    pl.DataFrame(sens, infer_schema_length=None).write_csv(
        cfg.path("tables") / "bt_sensitivity_validation.csv"
    )

    primary = json.loads((cfg.path("tables") / "primary_model.json").read_text())["primary_model"]
    base_model = signal.removeprefix("blend_")
    blend_params = validation_blend_params(cfg, panel, base_model)
    frozen = {
        "primary_model": primary,
        "blend_params": blend_params,
        "signal": signal,
        "edge_threshold": thr,
        "kelly_fraction": cfg.backtest.kelly_fraction,
        "selected_on": "validation",
        "selection_rule": "max annualised Sharpe among signals x thresholds with >= "
        f"{MIN_TRADES_FOR_SELECTION} trades",
        "n_variants_tried": len(registry.load()),
    }
    write_json(cfg, "frozen.json", frozen)
    result = backtest_final(cfg, segment)
    return {"frozen": frozen, **result}


def backtest_final(cfg: Config, segment: str) -> dict[str, Any]:
    """Run the frozen strategy on ``segment`` with baselines, breakdowns and DSR."""
    frozen = json.loads(frozen_path(cfg).read_text())
    panel = pl.read_parquet(panel_path(cfg, segment))
    fees = fee_schedule(cfg)
    signal, thr = frozen["signal"], frozen["edge_threshold"]
    e = cfg.evaluation
    params = BtParams.from_config(cfg, f"{signal}|frozen", edge_threshold=thr)
    trades = run_backtest(panel, fees, params, prob_col=f"p_{signal}")
    trades.write_parquet(trades_path(cfg, segment))
    cal = calendar(cfg, segment)
    summary = summarize(
        trades,
        cal,
        bankroll=params.bankroll,
        reps=e.bootstrap_reps,
        block=e.block_days,
        seed=cfg.seed,
    )
    by_lead = {}
    for d in cfg.decision_times:
        # Same trades, split by the decision time that opened them (not separate variants).
        sub = trades.filter(pl.col("decision_id") == d.id)
        by_lead[d.id] = summarize(
            sub,
            cal,
            bankroll=params.bankroll,
            reps=e.bootstrap_reps // 2,
            block=e.block_days,
            seed=cfg.seed,
        )
    if trades.height:
        breakdowns(cfg, trades, segment)
    daily = daily_pnl(trades, cal)
    daily.write_csv(cfg.path("tables") / f"bt_daily_{segment}.csv")
    registry = VariantRegistry(cfg.path("tables") / "variant_registry.jsonl")
    trial = np.array(
        [v["sharpe_per_period"] for v in registry.load() if v["sharpe_per_period"] is not None]
    )
    dsr = deflated_sharpe(daily["pnl"].to_numpy() / params.bankroll, trial)
    rand = random_entry_baseline(panel, trades, fees, params, reps=200, seed=cfg.seed)
    shuf = shuffled_model_pnl(
        cfg, segment, panel, fees, params, signal, frozen.get("blend_params", {}), reps=SHUFFLE_REPS
    )
    out = {
        "segment": segment,
        "signal": signal,
        "edge_threshold": thr,
        "summary": summary,
        "by_decision_time": by_lead,
        "deflated_sharpe": dsr,
        "baselines": {
            "random_entry_mean_pnl": float(rand.mean()),
            "random_entry_p05": float(np.percentile(rand, 5)),
            "random_entry_p95": float(np.percentile(rand, 95)),
            "share_random_beating_strategy": float((rand >= summary["total_pnl"]).mean()),
            "shuffled_model_mean_pnl": float(shuf.mean()),
            "shuffled_model_p05": float(np.percentile(shuf, 5)),
            "shuffled_model_p95": float(np.percentile(shuf, 95)),
            "share_shuffled_beating_strategy": float((shuf >= summary["total_pnl"]).mean()),
        },
    }
    write_json(cfg, f"backtest_{segment}.json", out)
    return out


# ----------------------------------------------------------------- holdout guard
def validation_blend_params(
    cfg: Config, panel: pl.DataFrame, base_model: str
) -> dict[str, list[float]]:
    """Encompassing-regression weights of model and market per decision time (for live use)."""
    blend_params: dict[str, list[float]] = {}
    both = panel.filter(pl.col("p_mkt").is_not_null() & pl.col("y").is_not_null()).drop_nulls(
        f"p_{base_model}"
    )
    for d in cfg.decision_times:
        sub = both.filter(pl.col("decision_id") == d.id)
        if sub["event_ticker"].n_unique() >= BLEND_MIN_EVENTS:
            blend_params[d.id] = encompassing_regression(
                sub,
                model_col=f"p_{base_model}",
                market_col="p_mkt",
                y_col="y",
                cluster_col="event_ticker",
                floor=cfg.models.prob_floor,
            )["params"]
    return blend_params


def frozen_hash(cfg: Config) -> str:
    """Hash of everything that must not change once the holdout has been evaluated."""
    payload = {
        "frozen": json.loads(frozen_path(cfg).read_text()),
        "splits": cfg.splits.model_dump(mode="json"),
        "models": cfg.models.model_dump(mode="json"),
        "backtest": cfg.backtest.model_dump(mode="json"),
        "decision_times": [d.model_dump(mode="json") for d in cfg.decision_times],
        "latency": cfg.latency_hours.model_dump(mode="json"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return "unknown"


def holdout_guard(cfg: Config) -> str:
    """Log this holdout evaluation; refuse if frozen parameters changed since the first one.

    Re-running with *identical* frozen parameters is a reproduction (allowed and logged).
    Any change to models, strategy or splits after the first evaluation is refused.
    """
    if cfg.experimental.gbm_nowcast_features:
        raise RuntimeError(
            "experimental.gbm_nowcast_features is on: this model variant was chosen after the "
            "holdout had been evaluated and must not be scored on it (DECISIONS D-031)."
        )
    path = cfg.path("tables") / "holdout_log.json"
    log_entries: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    h = frozen_hash(cfg)
    if log_entries and log_entries[0]["frozen_hash"] != h:
        raise RuntimeError(
            "The holdout was already evaluated with different frozen parameters "
            f"({log_entries[0]['frozen_hash']} != {h}). Tuning after seeing the holdout is not "
            "allowed. Restore the frozen configuration to reproduce."
        )
    kind = "reproduction" if log_entries else "first_and_only_evaluation"
    log_entries.append(
        {
            "evaluated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "kind": kind,
            "frozen_hash": h,
            "git_commit": _git_commit(),
            "holdout": [str(cfg.splits.holdout_start), str(cfg.splits.holdout_end)],
        }
    )
    path.write_text(json.dumps(log_entries, indent=2) + "\n")
    return kind


def robustness_validation(cfg: Config) -> dict[str, Any]:
    """Frozen strategy on *validation* data under harsher execution assumptions.

    Run after the strategy was frozen and never used for selection; the holdout is not
    touched. Checks: a liquidity cap known at the decision (previous hour's volume instead of
    the next hour's), small fixed maximum fill sizes (the live book often shows only tens of
    contracts at the best ask), and each settlement regime / market era separately.
    """
    frozen = json.loads(frozen_path(cfg).read_text())
    fees = fee_schedule(cfg)
    panel = pl.read_parquet(panel_path(cfg, "validation"))
    variants: dict[str, dict[str, Any]] = {
        "frozen (10% of next-hour volume)": {},
        "cap = 10% of previous-hour volume": {"liquidity_col": "prev_volume"},
        "max 25 contracts per fill": {"max_contracts": 25.0},
        "max 10 contracts per fill": {"max_contracts": 10.0},
        "+1c slippage on every fill": {"extra_slippage": 0.01},
        "fees doubled": {"fee_multiplier": 2.0},
    }
    rows = []
    for name, kw in variants.items():
        _, sm, _ = run_variant(
            cfg,
            panel,
            fees,
            frozen["signal"],
            "validation",
            None,
            edge_threshold=frozen["edge_threshold"],
            **kw,
        )
        rows.append(
            {
                "variant": name,
                **{
                    k: sm.get(k)
                    for k in (
                        "n_trades",
                        "total_pnl",
                        "total_pnl_lo",
                        "total_pnl_hi",
                        "roi_on_deployed",
                        "hit_rate",
                        "sharpe",
                        "avg_predicted_edge",
                        "avg_realized_edge",
                    )
                },
            }
        )
    out = pl.DataFrame(rows, infer_schema_length=None)
    out.write_csv(cfg.path("tables") / "bt_robustness_validation.csv")
    return {"rows": rows}


def corrected_protocol(cfg: Config, segment: str) -> dict[str, Any]:
    """Lookahead-free evaluation of the frozen signal (DECISIONS D-023).

    * ``unit``: one contract per signal, no liquidity cap; P&L per contract with a CI.
    * ``trailing_cap``: frozen Kelly sizing, fills capped at 10% of the previous hour's volume.
    * ``max10``: frozen Kelly sizing, trailing cap, and at most 10 contracts per fill.
    """
    frozen = json.loads(frozen_path(cfg).read_text())
    signal, thr = frozen["signal"], frozen["edge_threshold"]
    fees = fee_schedule(cfg)
    panel = pl.read_parquet(panel_path(cfg, segment))
    if "prev_volume" not in panel.columns:
        panel = make_panel(cfg, segment)
    e = cfg.evaluation
    cal = calendar(cfg, segment)
    kw = {"reps": e.bootstrap_reps, "block": e.block_days, "seed": cfg.seed}

    # 1. Unit size.
    unit_panel = panel.with_columns(_unlimited=pl.lit(1e12))
    unit = run_backtest(
        unit_panel,
        fees,
        BtParams.from_config(
            cfg, f"{signal}|unit", edge_threshold=thr, max_contracts=1.0, liquidity_col="_unlimited"
        ),
        prob_col=f"p_{signal}",
    )
    unit.write_parquet(cfg.path("results") / f"trades_unit_{segment}.parquet")

    def per_contract(t: pl.DataFrame) -> dict[str, Any]:
        if t.is_empty():
            return {"n_trades": 0}
        d = (
            t.group_by("date")
            .agg(
                pnl=pl.col("pnl").sum(),
                n=pl.len(),
                wins=(pl.col("pnl") > 0).sum(),
                edge=pl.col("edge").sum(),
                fee=pl.col("fee").sum(),
            )
            .sort("date")
        )
        pnl, n = d["pnl"].to_numpy().astype(np.float64), d["n"].to_numpy().astype(np.float64)
        ci = block_bootstrap((pnl, n), ratio_of_sums, **kw)
        hit = block_bootstrap((d["wins"].to_numpy().astype(np.float64), n), ratio_of_sums, **kw)
        return {
            "n_trades": t.height,
            "n_days_traded": d.height,
            "pnl_per_contract": ci["estimate"],
            "pnl_per_contract_lo": ci["lo"],
            "pnl_per_contract_hi": ci["hi"],
            "predicted_edge_per_contract": fnum(t["edge"].mean()),
            "fee_per_contract": fnum(t["fee"].mean()),
            "mean_price": fnum(t["price"].mean()),
            "hit_rate": hit["estimate"],
            "hit_rate_lo": hit["lo"],
            "hit_rate_hi": hit["hi"],
        }

    out: dict[str, Any] = {
        "segment": segment,
        "signal": signal,
        "edge_threshold": thr,
        "unit": per_contract(unit),
    }
    out["unit_by_decision_time"] = {
        d.id: per_contract(unit.filter(pl.col("decision_id") == d.id)) for d in cfg.decision_times
    }
    daily_unit = daily_pnl(unit, cal)["pnl"].to_numpy()
    registry = VariantRegistry(cfg.path("tables") / "variant_registry.jsonl")
    trial = np.array(
        [v["sharpe_per_period"] for v in registry.load() if v["sharpe_per_period"] is not None]
    )
    out["unit"]["deflated_sharpe"] = deflated_sharpe(daily_unit, trial)
    sharpe_ci = block_bootstrap(
        daily_unit,
        lambda a: (
            float(a.mean() / a.std(ddof=1) * np.sqrt(365.0)) if a.std(ddof=1) > 0 else float("nan")
        ),
        **kw,
    )
    out["unit"] |= {
        "sharpe": sharpe_ci["estimate"],
        "sharpe_lo": sharpe_ci["lo"],
        "sharpe_hi": sharpe_ci["hi"],
    }
    pl.DataFrame({"date": cal, "pnl": daily_unit}).write_csv(
        cfg.path("tables") / f"bt_daily_unit_{segment}.csv"
    )

    # 2. Dollar P&L with sizing that uses only information known at the decision.
    for name, extra in (
        ("trailing_cap", {"liquidity_col": "prev_volume"}),
        ("max10", {"liquidity_col": "prev_volume", "max_contracts": 10.0}),
    ):
        params = BtParams.from_config(cfg, f"{signal}|{name}", edge_threshold=thr, **extra)
        trades = run_backtest(panel, fees, params, prob_col=f"p_{signal}")
        trades.write_parquet(cfg.path("results") / f"trades_{name}_{segment}.parquet")
        out[name] = summarize(
            trades,
            cal,
            bankroll=params.bankroll,
            reps=e.bootstrap_reps,
            block=e.block_days,
            seed=cfg.seed,
        )
        if name == "trailing_cap":
            daily_pnl(trades, cal).write_csv(
                cfg.path("tables") / f"bt_daily_trailing_{segment}.csv"
            )
            rand = random_entry_baseline(panel, trades, fees, params, reps=200, seed=cfg.seed)
            shuf = shuffled_model_pnl(
                cfg,
                segment,
                panel,
                fees,
                params,
                signal,
                frozen.get("blend_params", {}),
                reps=SHUFFLE_REPS,
            )
            out["trailing_cap_baselines"] = {
                "random_entry_mean_pnl": float(rand.mean()),
                "random_entry_p05": float(np.percentile(rand, 5)),
                "random_entry_p95": float(np.percentile(rand, 95)),
                "shuffled_model_mean_pnl": float(shuf.mean()),
                "shuffled_model_p05": float(np.percentile(shuf, 5)),
                "shuffled_model_p95": float(np.percentile(shuf, 95)),
            }
    write_json(cfg, f"backtest_corrected_{segment}.json", out)
    return out


def early_exit(cfg: Config, segment: str) -> dict[str, Any]:
    """Unit-size signals closed at the bid at the next decision time instead of at settlement.

    Each one-contract entry of the lookahead-free run is sold at the standing bid of its side
    at the next configured decision time (paying the taker fee again). Entries made at the
    last decision time, or with no bid at the exit time, are held to settlement. Reported
    next to hold-to-settlement on the same entries.
    """
    fees = fee_schedule(cfg)
    unit = pl.read_parquet(cfg.path("results") / f"trades_unit_{segment}.parquet")
    panel = pl.read_parquet(panel_path(cfg, segment))
    order = [d.id for d in cfg.decision_times]
    nxt = {a: b for a, b in itertools.pairwise(order)}
    quotes = {
        (r["market_ticker"], r["decision_id"]): (r["yes_bid"], r["yes_ask"])
        for r in panel.select("market_ticker", "decision_id", "yes_bid", "yes_ask").iter_rows(
            named=True
        )
    }
    rows = []
    for t in unit.iter_rows(named=True):
        pnl, exited = t["pnl"], False
        q = quotes.get((t["market_ticker"], nxt.get(t["decision_id"], "")))
        if q is not None:
            px = exit_price(Quote(q[0], q[1]), t["side"])
            if px is not None and 0.0 < px < 1.0:
                rule = fees.rule(t["event_ticker"].rsplit("-", 1)[0], t["decision_ts"])
                fee_out = taker_fee(
                    px,
                    t["qty"],
                    multiplier=rule.multiplier,
                    coefficient=fees.coefficient,
                    balance_precision=fees.balance_precision,
                )
                pnl = exit_pnl(
                    Fill(t["market_ticker"], t["side"], t["qty"], t["price"], t["fee"]), px, fee_out
                )
                exited = True
        rows.append(
            {
                "date": t["date"],
                "decision_id": t["decision_id"],
                "hold": t["pnl"],
                "exit": pnl,
                "exited": exited,
            }
        )
    d = pl.DataFrame(rows, infer_schema_length=None)
    e = cfg.evaluation
    out: dict[str, Any] = {
        "segment": segment,
        "n_trades": d.height,
        "share_exited": fnum(d["exited"].mean()),
    }
    for col in ("hold", "exit"):
        daily = d.group_by("date").agg(s=pl.col(col).sum(), n=pl.len()).sort("date")
        ci = block_bootstrap(
            (daily["s"].to_numpy().astype(np.float64), daily["n"].to_numpy().astype(np.float64)),
            ratio_of_sums,
            reps=e.bootstrap_reps,
            block=e.block_days,
            seed=cfg.seed,
        )
        out[col] = {"pnl_per_contract": ci["estimate"], "lo": ci["lo"], "hi": ci["hi"]}
    sub = d.filter(pl.col("exited"))
    out["exited_only"] = {
        "n": sub.height,
        "hold": fnum(sub["hold"].mean()),
        "exit": fnum(sub["exit"].mean()),
    }
    write_json(cfg, f"early_exit_{segment}.json", out)
    return out


def log_holdout_rerun(cfg: Config, kind: str, note: str) -> None:
    """Append a disclosed re-examination of the holdout to the holdout log."""
    path = cfg.path("tables") / "holdout_log.json"
    entries: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    if not entries:
        raise RuntimeError("The holdout has not been evaluated yet; run `kwe holdout` first.")
    if entries[0]["frozen_hash"] != frozen_hash(cfg):
        raise RuntimeError("Frozen parameters changed since the holdout evaluation.")
    entries.append(
        {
            "evaluated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "kind": kind,
            "frozen_hash": frozen_hash(cfg),
            "git_commit": _git_commit(),
            "note": note,
        }
    )
    path.write_text(json.dumps(entries, indent=2) + "\n")


def timing_leak_check(cfg: Config, segment: str = "validation") -> dict[str, Any]:
    """Leak test 3 on real data: reading quotes one decision interval late must change results."""
    frozen = json.loads(frozen_path(cfg).read_text())
    fees = fee_schedule(cfg)
    base = pl.read_parquet(panel_path(cfg, segment))
    shifted = make_panel(cfg, segment, price_shift_hours=4.0, save=False)
    out: dict[str, Any] = {}
    for name, panel in (("as_of_decision", base), ("quotes_4h_later", shifted)):
        _, summary, _ = run_variant(
            cfg,
            panel,
            fees,
            frozen["signal"],
            segment,
            None,
            edge_threshold=frozen["edge_threshold"],
        )
        out[name] = {k: summary[k] for k in ("n_trades", "total_pnl", "sharpe")}
    out["results_differ"] = out["as_of_decision"] != out["quotes_4h_later"]
    write_json(cfg, f"timing_leak_check_{segment}.json", out)
    return out


def stress(cfg: Config, source_tables: Any) -> dict[str, Any]:
    """Re-run the frozen signal under this config's (harsher) latencies; no selection.

    Used with ``config.stress.yaml``: if the measured edge came from forecasts or observations
    being treated as public too early, it should disappear when they are delayed by hours.
    """
    import shutil

    from kwe.pipeline_research import build_feature_table, train

    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    for name in ("frozen.json", "primary_model.json", "variant_registry.jsonl"):
        shutil.copy(source_tables / name, tables / name)
    frozen = json.loads((tables / "frozen.json").read_text())
    model = frozen["signal"].removeprefix("blend_")
    build_feature_table(cfg)
    out: dict[str, Any] = {}
    for segment in ("validation", "holdout"):
        train(cfg, segment, models=[model])
        make_panel(cfg, segment)
        res = corrected_protocol(cfg, segment)
        out[segment] = {k: res[k] for k in ("unit", "trailing_cap")}
    return out


def variant_validation(cfg: Config, base: Config) -> dict[str, Any]:
    """Evaluate a model variant on VALIDATION ONLY against the frozen model (D-031).

    Signal and threshold are copied from ``base`` and not re-selected. The holdout is never
    read. Writes the usual validation tables under this config's paths, a side-by-side
    comparison, and a ``frozen.json`` whose blend weights are re-estimated on validation with
    the variant (for the live paper trader only).
    """
    import shutil

    from kwe.pipeline_research import build_feature_table, train

    if not cfg.experimental.gbm_nowcast_features:
        raise RuntimeError("variant_validation expects a config with an experimental flag on")
    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    for name in ("frozen.json", "primary_model.json", "variant_registry.jsonl"):
        shutil.copy(base.path("tables") / name, tables / name)
    frozen = json.loads((tables / "frozen.json").read_text())
    primary = json.loads((tables / "primary_model.json").read_text())["primary_model"]
    model = frozen["signal"].removeprefix("blend_")
    build_feature_table(cfg)
    train(cfg, "validation")
    panel = make_panel(cfg, "validation")
    evaluate_skill(cfg, "validation")
    evaluate_market(cfg, "validation", primary=primary)
    unit = corrected_protocol(cfg, "validation")["unit"]
    frozen["blend_params"] = validation_blend_params(cfg, panel, model)
    frozen["model_variant"] = "gbm_nowcast_features (D-031): validation only, never on holdout"
    (tables / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n")

    # Side-by-side with the frozen model on the same validation days.
    off = next(iter(cfg.cities.values())).lst_utc_offset_hours
    lst = pl.col("ts") + pl.duration(hours=off)
    obs = read_table(cfg, "obs").filter(pl.col("kind") == "temp")
    day = (
        obs.with_columns(date=lst.dt.date(), hr=lst.dt.hour())
        .group_by("city", "date")
        .agg(
            early=pl.col("temp_f").filter(pl.col("hr") < 2).max(),
            rest=pl.col("temp_f").filter(pl.col("hr") >= 6).max(),
        )
        .with_columns(midnight_high=pl.col("early") >= pl.col("rest"))
        .drop_nulls("midnight_high")
    )
    rows: list[dict[str, Any]] = []
    for name, c in (("frozen", base), ("variant", cfg)):
        ps = pl.read_parquet(c.path("results") / "pmf_scores_validation.parquet").filter(
            pl.col("model_id") == model
        )
        es = pl.read_parquet(c.path("results") / "event_scores_validation.parquet")
        gap = (
            es.filter(pl.col("forecaster").is_in([model, "mkt"]))
            .pivot("forecaster", index=["city", "date", "decision_id"], values="log_loss")
            .drop_nulls()
            .with_columns(ll_gap=pl.col(model) - pl.col("mkt"))
        )
        j = ps.join(day.select("city", "date", "midnight_high"), on=["city", "date"])
        g = gap.join(day.select("city", "date", "midnight_high"), on=["city", "date"])
        for did in ["all", *[d.id for d in cfg.decision_times]]:
            for mh in ("all", True, False):
                a, b = j, g
                if did != "all":
                    a, b = (
                        a.filter(pl.col("decision_id") == did),
                        b.filter(pl.col("decision_id") == did),
                    )
                if mh != "all":
                    a, b = (
                        a.filter(pl.col("midnight_high") == mh),
                        b.filter(pl.col("midnight_high") == mh),
                    )
                rows.append(
                    {
                        "model": name,
                        "decision_id": did,
                        "days": "all" if mh == "all" else ("midnight_high" if mh else "other"),
                        "n": a.height,
                        "crps": float(a["crps"].mean()) if a.height else None,  # type: ignore[arg-type]
                        "mae": float(a["abs_err"].mean()) if a.height else None,  # type: ignore[arg-type]
                        "n_with_market": b.height,
                        "log_loss_minus_market": float(b["ll_gap"].mean())  # type: ignore[arg-type]
                        if b.height
                        else None,
                    }
                )
    comp = pl.DataFrame(rows, infer_schema_length=None)
    comp.write_csv(tables / "variant_vs_frozen_validation.csv")

    def crps(name: str, did: str) -> float:
        r = comp.filter(
            (pl.col("model") == name) & (pl.col("decision_id") == did) & (pl.col("days") == "all")
        )
        return float(r["crps"][0])

    day_before = [d.id for d in cfg.decision_times if d.day_offset < 0]
    checks = {did: crps("variant", did) < crps("frozen", did) for did in ["all", *day_before]}
    base_unit = json.loads(
        (base.path("tables") / "backtest_corrected_validation.json").read_text()
    )["unit"]
    out = {
        "adoption_rule": "variant CRPS lower pooled and at every day-before decision time",
        "checks": checks,
        "adopt_for_live": all(checks.values()),
        "crps": {
            did: {"frozen": crps("frozen", did), "variant": crps("variant", did)} for did in checks
        },
        "unit_validation": {"frozen": base_unit, "variant": unit},
    }
    (tables / "variant_decision.json").write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out


def replicate(cfg: Config, source_tables: Any) -> dict[str, Any]:
    """Apply the frozen models and strategy from another run (NYC) to this config's cities.

    Nothing is selected or tuned here: the primary model, signal, threshold and variant
    registry are copied from ``source_tables`` and used unchanged on both date segments.
    """
    import shutil

    from kwe.pipeline_research import build_feature_table, train

    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    for name in ("frozen.json", "primary_model.json", "variant_registry.jsonl"):
        shutil.copy(source_tables / name, tables / name)
    primary = json.loads((tables / "primary_model.json").read_text())["primary_model"]
    build_feature_table(cfg)
    out: dict[str, Any] = {}
    for segment in ("validation", "holdout"):
        train(cfg, segment)
        make_panel(cfg, segment)
        evaluate_skill(cfg, segment)
        evaluate_market(cfg, segment, primary=primary)
        res = backtest_final(cfg, segment)
        out[segment] = res["summary"]
    # Per-city breakdown of the frozen strategy over the whole period.
    trades = pl.concat([pl.read_parquet(trades_path(cfg, s)) for s in ("validation", "holdout")])
    if trades.height:
        e = cfg.evaluation
        rows = []
        cal = calendar(cfg, "validation") + calendar(cfg, "holdout")
        for (city,), g in trades.group_by(["city"], maintain_order=True):
            first = g["date"].min()
            ccal = [d for d in cal if d >= first]  # type: ignore[operator]
            sm = summarize(
                g,
                ccal,
                bankroll=cfg.backtest.bankroll,
                reps=e.bootstrap_reps // 2,
                block=e.block_days,
                seed=cfg.seed,
            )
            rows.append({"city": city, **sm})
        pl.DataFrame(rows, infer_schema_length=None).write_csv(
            tables / "bt_by_city_all_periods.csv"
        )
    for segment in ("validation", "holdout"):
        out[f"corrected_{segment}"] = corrected_protocol(cfg, segment)["unit"]
        timing_leak_check(cfg, segment)
        early_exit(cfg, segment)
    unit_by_city_period(cfg)
    return out


TWC_SWITCH = dt.date(2026, 8, 14)  # first event settled on The Weather Company's data
FLB_LONGSHOT_MAX = 0.15  # model-free rules: fixed in advance, not searched (DECISIONS D-033)
FLB_FAVOURITE_MIN = 0.85


def _per_contract_ci(cfg: Config, t: pl.DataFrame) -> dict[str, Any]:
    """P&L per contract with a block-bootstrap interval over trading days."""
    if t.is_empty():
        return {"n_trades": 0}
    e = cfg.evaluation
    d = t.group_by("date").agg(pnl=pl.col("pnl").sum(), n=pl.col("qty").sum()).sort("date")
    ci = block_bootstrap(
        (d["pnl"].to_numpy().astype(np.float64), d["n"].to_numpy().astype(np.float64)),
        ratio_of_sums,
        reps=e.bootstrap_reps,
        block=e.block_days,
        seed=cfg.seed,
    )
    return {
        "n_trades": t.height,
        "n_days": d.height,
        "pnl_per_contract": ci["estimate"],
        "pnl_per_contract_lo": ci["lo"],
        "pnl_per_contract_hi": ci["hi"],
        "hit_rate": float((t["pnl"].to_numpy() > 0).mean()),
    }


def flb_benchmark(cfg: Config, segment: str) -> dict[str, Any]:
    """Model-free favourite-longshot rules at one contract per quote (no forecast used).

    * ``sell_longshots``: buy NO whenever the YES bid is between 1c and 15c;
    * ``buy_favourites``: buy YES whenever the YES ask is between 85c and 99c.
    Every configured decision time and bucket with a standing quote is a trade; fills at the
    quote, taker fee charged. The thresholds were fixed before this was run and not varied.
    """
    fees = fee_schedule(cfg)
    # A usable two-sided quote, as for the market forecast elsewhere in the paper: a bid of at
    # least 1c and a spread no wider than the configured maximum. One-sided books (a 99c ask
    # with nothing bid) are placeholders, not prices anyone could trade against fairly.
    max_spread = cfg.evaluation.max_spread_for_implied
    panel = pl.read_parquet(panel_path(cfg, segment)).filter(
        pl.col("y").is_not_null()
        & (pl.col("yes_bid") >= 0.01)
        & (pl.col("yes_ask") - pl.col("yes_bid") <= max_spread)
    )
    rows: dict[str, list[dict[str, Any]]] = {"sell_longshots": [], "buy_favourites": []}
    for r in panel.iter_rows(named=True):
        series = r["event_ticker"].rsplit("-", 1)[0]
        bid, ask = r["yes_bid"], r["yes_ask"]
        if bid is not None and 0.01 <= bid <= FLB_LONGSHOT_MAX:
            price = round(1.0 - bid, 4)
            fee = fees.taker_fee(series, r["decision_ts"], price, 1)
            rows["sell_longshots"].append(
                {"date": r["date"], "qty": 1.0, "pnl": (1 - r["y"]) - price - fee}
            )
        if ask is not None and FLB_FAVOURITE_MIN <= ask <= 0.99:
            fee = fees.taker_fee(series, r["decision_ts"], ask, 1)
            rows["buy_favourites"].append(
                {"date": r["date"], "qty": 1.0, "pnl": r["y"] - ask - fee}
            )
    out = {
        k: _per_contract_ci(
            cfg, pl.DataFrame(v, schema={"date": pl.Date, "qty": pl.Float64, "pnl": pl.Float64})
        )
        for k, v in rows.items()
    }
    out["thresholds"] = {
        "longshot_max_bid": FLB_LONGSHOT_MAX,
        "favourite_min_ask": FLB_FAVOURITE_MIN,
    }
    return out


def unit_breakdowns(cfg: Config, segment: str) -> dict[str, Any]:
    """Lookahead-free (one contract per signal) results broken down for the paper.

    Replaces the breakdowns that were only available for the superseded forward-looking
    sizing run: by side, bucket position, entry-price bin, predicted-edge bin, and (holdout)
    by settlement regime, plus the model-free favourite-longshot benchmark.
    """
    unit = pl.read_parquet(cfg.path("results") / f"trades_unit_{segment}.parquet")
    out: dict[str, Any] = {"segment": segment, "all": _per_contract_ci(cfg, unit)}
    out["by_side"] = {
        k: _per_contract_ci(cfg, unit.filter(pl.col("side") == k)) for k in ("yes", "no")
    }
    out["by_position"] = {
        k: _per_contract_ci(cfg, unit.filter(pl.col("position") == k))
        for k in sorted(unit["position"].unique().to_list())
    }
    price_bins = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0)]
    out["by_price"] = {
        f"{lo:.1f}-{hi:.1f}": _per_contract_ci(
            cfg, unit.filter((pl.col("price") >= lo) & (pl.col("price") < hi))
        )
        for lo, hi in price_bins
    }
    edge_bins = [(0.03, 0.05), (0.05, 0.08), (0.08, 0.12), (0.12, 1.0)]
    out["by_predicted_edge"] = {}
    for lo, hi in edge_bins:
        sub = unit.filter((pl.col("edge") >= lo) & (pl.col("edge") < hi))
        res = _per_contract_ci(cfg, sub)
        res["predicted_edge"] = float(sub["edge"].mean()) if sub.height else None  # type: ignore[arg-type]
        out["by_predicted_edge"][f"{lo:.2f}-{hi:.2f}"] = res
    if segment == "holdout":
        out["by_settlement_regime"] = {
            "nws_before_14aug2026": _per_contract_ci(cfg, unit.filter(pl.col("date") < TWC_SWITCH)),
            "twc_from_14aug2026": _per_contract_ci(cfg, unit.filter(pl.col("date") >= TWC_SWITCH)),
        }
        es = pl.read_parquet(cfg.path("results") / f"event_scores_{segment}.parquet")
        wide = (
            es.filter(pl.col("forecaster").is_in(["mkt", "gbm", "blend_gbm"]))
            .pivot(
                "forecaster",
                index=["city", "date", "decision_id", "event_ticker"],
                values="log_loss",
            )
            .drop_nulls()
        )
        out["log_loss_by_settlement_regime"] = {
            name: {
                "n": sub.height,
                **{k: float(sub[k].mean()) for k in ("mkt", "gbm", "blend_gbm")},  # type: ignore[arg-type]
            }
            for name, sub in (
                ("nws_before_14aug2026", wide.filter(pl.col("date") < TWC_SWITCH)),
                ("twc_from_14aug2026", wide.filter(pl.col("date") >= TWC_SWITCH)),
            )
        }
    out["flb_benchmark"] = flb_benchmark(cfg, segment)
    path = cfg.path("tables") / f"unit_breakdowns_{segment}.json"
    path.write_text(json.dumps(out, indent=2, default=str) + "\n")
    return out


def search_spa(cfg: Config) -> dict[str, Any]:
    """Reality Check and SPA test over every variant of the validation search (D-034).

    Each registered variant is re-run on validation at one contract per signal, so no
    variant's result depends on the forward-looking cap. Returns the test and writes it, plus
    each variant's unit-size summary, to the tables directory.
    """
    from kwe.backtest.spa import spa_test

    fees = fee_schedule(cfg)
    panel = pl.read_parquet(panel_path(cfg, "validation")).with_columns(_unlimited=pl.lit(1e12))
    cal = calendar(cfg, "validation")
    registry = [
        json.loads(line)
        for line in (cfg.path("tables") / "variant_registry.jsonl").read_text().splitlines()
        if line.strip()
    ]
    keep = {
        "decision_ids",
        "edge_threshold",
        "extra_slippage",
        "fee_multiplier",
        "min_price",
        "max_price",
        "kelly_fraction",
        "whole_contracts",
    }
    series: list[np.ndarray[Any, np.dtype[np.float64]]] = []
    rows: list[dict[str, Any]] = []
    for i, v in enumerate(registry):
        over = {k: val for k, val in v["params"].items() if k in keep}
        params = BtParams.from_config(
            cfg,
            f"spa|{v['params']['strategy_id']}",
            **over,
            max_contracts=1.0,
            liquidity_col="_unlimited",
        )
        trades = run_backtest(panel, fees, params, prob_col=f"p_{v['model_id']}")
        daily = daily_pnl(trades, cal)["pnl"].to_numpy().astype(np.float64)
        series.append(daily)
        n = trades.height
        rows.append(
            {
                "variant": i,
                "strategy_id": v["params"]["strategy_id"],
                "signal": v["model_id"],
                "n_trades": n,
                "pnl_per_contract": float(trades["pnl"].sum()) / n if n else None,
                "mean_daily_pnl": float(daily.mean()),
            }
        )
        log.info("spa.variant", i=i, of=len(registry), trades=n)
    x = np.column_stack(series)
    pl.DataFrame(x, schema=[f"v{i}" for i in range(x.shape[1])]).with_columns(
        date=pl.Series(cal)
    ).write_parquet(cfg.path("results") / "spa_daily_pnl_validation.parquet")
    e = cfg.evaluation
    res = spa_test(x, reps=e.bootstrap_reps, mean_block=float(e.block_days), seed=cfg.seed)
    res["block_sensitivity"] = {
        str(b): {
            k: spa_test(x, reps=e.bootstrap_reps, mean_block=float(b), seed=cfg.seed)[k]
            for k in ("p_consistent", "p_reality_check")
        }
        for b in (1, 5, 10, 20, 31)
    }
    best = rows[res["best_variant"]] if res["n_variants_dropped_constant"] == 0 else None
    frozen = json.loads(frozen_path(cfg).read_text())
    frozen_id = f"{frozen['signal']}|edge_threshold={frozen['edge_threshold']}"
    res["best"] = best
    res["frozen_strategy_id"] = frozen_id
    res["frozen_rank_by_mean"] = 1 + sum(
        r["mean_daily_pnl"]
        > next((q["mean_daily_pnl"] for q in rows if q["strategy_id"] == frozen_id), np.inf)
        for r in rows
    )
    res["n_registry"] = len(registry)
    pl.DataFrame(rows, infer_schema_length=None).write_csv(
        cfg.path("tables") / "spa_variants_validation.csv"
    )
    (cfg.path("tables") / "spa_validation.json").write_text(
        json.dumps(res, indent=2, default=str) + "\n"
    )
    return res


CONFIDENCE_BANDS = (0.0, 0.2, 0.4, 0.6, 0.8, 0.9, 1.0)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(c - h), float(c + h)


def win_rate_by_confidence(trades: pl.DataFrame) -> list[dict[str, Any]]:
    """How often bets placed at each stated win probability actually won.

    ``trades`` are one-contract trades with ``p_model`` (the signal's probability that the
    side bought settles in the money) and ``pnl``. Returns one row per confidence band with
    the number of trades, mean stated probability, realised win rate (Wilson 95% interval)
    and mean P&L per contract.
    """
    rows = []
    for lo, hi in itertools.pairwise(CONFIDENCE_BANDS):
        top = hi if hi < 1.0 else 1.0 + 1e-9
        g = trades.filter((pl.col("p_model") >= lo) & (pl.col("p_model") < top))
        n = g.height
        k = int((g["pnl"] > 0).sum()) if n else 0
        ci = wilson(k, n)
        rows.append(
            {
                "band": [lo, hi],
                "n": n,
                "stated": float(g["p_model"].mean()) if n else None,  # type: ignore[arg-type]
                "won": k / n if n else None,
                "won_lo": ci[0] if n else None,
                "won_hi": ci[1] if n else None,
                "pnl_per_contract": float(g["pnl"].mean()) if n else None,  # type: ignore[arg-type]
            }
        )
    return rows


def track_record() -> dict[str, Any]:
    """Win rate by stated confidence over every recorded one-contract trade (all cities).

    Aggregates only; written to ``reports/tables/win_rate_by_confidence.json`` for the
    simulator, which shows it next to each recommended bet.
    """
    frames = []
    for name in ("config.yaml", "config.cities.yaml"):
        c = load_config(str(ROOT / name))
        for seg in ("validation", "holdout"):
            p = c.path("results") / f"trades_unit_{seg}.parquet"
            if p.exists():
                frames.append(pl.read_parquet(p))
    if not frames:
        raise SystemExit("no recorded trades: run the pipeline first")
    t = pl.concat(frames, how="diagonal_relaxed")
    out = {
        "description": "Bets of the frozen strategy at one contract per signal, all cities, "
        "validation and holdout: how often a bet placed at a given stated win probability won.",
        "n_trades": t.height,
        "first_date": str(t["date"].min()),
        "last_date": str(t["date"].max()),
        "bands": win_rate_by_confidence(t),
    }
    path = ROOT / "reports" / "tables" / "win_rate_by_confidence.json"
    path.write_text(json.dumps(out, indent=2) + "\n")
    return out


def unit_by_city_period(cfg: Config) -> pl.DataFrame:
    """Unit-size edge per contract by city and calendar period (descriptive, no selection).

    Periods are calendar years, with 2025 split at the holdout boundary. Intervals are
    block-bootstrap 95% over trading days.
    """
    e = cfg.evaluation
    unit = pl.concat(
        [
            pl.read_parquet(cfg.path("results") / f"trades_unit_{s}.parquet")
            for s in ("validation", "holdout")
        ],
        how="diagonal_relaxed",
    )
    hs = cfg.splits.holdout_start
    unit = unit.with_columns(
        period=pl.when(pl.col("date") >= hs)
        .then(pl.lit(f"from {hs:%b %Y}"))
        .when(pl.col("date").dt.year() == hs.year)
        .then(pl.lit(f"{hs.year} before holdout"))
        .otherwise(pl.col("date").dt.year().cast(pl.String))
    )
    rows: list[dict[str, Any]] = []
    for city in ["all", *sorted(unit["city"].unique().to_list())]:
        sub = unit if city == "all" else unit.filter(pl.col("city") == city)
        for (period,), g in sub.sort("date").group_by(["period"], maintain_order=True):
            d = g.group_by("date").agg(pnl=pl.col("pnl").sum(), n=pl.len()).sort("date")
            ci = block_bootstrap(
                (
                    d["pnl"].to_numpy().astype(np.float64),
                    d["n"].to_numpy().astype(np.float64),
                ),
                ratio_of_sums,
                reps=e.bootstrap_reps // 2,
                block=e.block_days,
                seed=cfg.seed,
            )
            rows.append(
                {
                    "city": city,
                    "period": period,
                    "n_trades": g.height,
                    "n_days_traded": d.height,
                    "pnl_per_contract": ci["estimate"],
                    "pnl_per_contract_lo": ci["lo"],
                    "pnl_per_contract_hi": ci["hi"],
                    "hit_rate": float((g["pnl"].to_numpy() > 0).mean()),
                }
            )
    out = pl.DataFrame(rows, infer_schema_length=None)
    out.write_csv(cfg.path("tables") / "unit_by_city_period.csv")
    return out


__all__ = [
    "backtest_final",
    "backtest_validation",
    "corrected_protocol",
    "evaluate_market",
    "evaluate_skill",
    "holdout_guard",
    "log_holdout_rerun",
    "make_panel",
    "replace",
    "robustness_validation",
    "timing_leak_check",
]
