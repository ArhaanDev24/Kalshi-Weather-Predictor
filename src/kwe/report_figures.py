"""Report figures, rendered with matplotlib from the result tables.

Black and white throughout, so the paper prints and photocopies cleanly: a series is
identified by its line style and marker shape (fixed per forecaster, never by rank), with
grey levels only as a secondary cue. 2px lines, hairline grid, a legend for every
multi-series chart plus direct end labels.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import polars as pl

from kwe.config import Config

SURFACE = "#ffffff"
INK = "#000000"
INK_2 = "#3c3c3c"
GRID = "#d9d9d9"
# Fixed entity -> grey level. Shape and dash pattern (STYLES) carry the identity.
COLORS = {
    "gbm": "#000000",
    "emos": "#4d4d4d",
    "mos": "#6e6e6e",
    "raw_ensemble": "#6e6e6e",
    "emos_pure": "#8c8c8c",
    "climatology": "#a6a6a6",
    "mkt": "#000000",
    "blend_gbm": "#2b2b2b",
    "blend_emos": "#2b2b2b",
}
# (line style, marker, filled marker?)
STYLES: dict[str, tuple[Any, str, bool]] = {
    "gbm": ("-", "o", True),
    "emos": ((0, (5, 2)), "s", True),
    "mos": ((0, (1, 1.5)), "^", True),
    "raw_ensemble": ((0, (5, 2, 1, 2)), "D", False),
    "emos_pure": ((0, (3, 1.5)), "v", False),
    "climatology": ((0, (1, 3)), "x", True),
    "mkt": ((0, (4, 2)), "s", False),
    "blend_gbm": ((0, (6, 2, 1, 2)), "P", True),
    "blend_emos": ((0, (6, 2, 1, 2)), "P", True),
}


def _series_kw(key: str) -> dict[str, Any]:
    """Matplotlib keywords that identify one forecaster without colour."""
    ls, marker, filled = STYLES[key]
    c = COLORS[key]
    return {
        "color": c,
        "linestyle": ls,
        "marker": marker,
        "markersize": 5.5,
        "markerfacecolor": c if filled else SURFACE,
        "markeredgecolor": c,
        "markeredgewidth": 1.3,
    }


LABELS = {
    "gbm": "GBM quantile",
    "emos": "EMOS",
    "mos": "MOS baseline",
    "raw_ensemble": "Raw ensemble",
    "emos_pure": "EMOS (no obs)",
    "climatology": "Climatology",
    "mkt": "Kalshi market",
    "blend_gbm": "Model+market blend",
    "blend_emos": "Model+market blend",
}
# Sequential greys for the sensitivity heat map: dark = loss, white = profit.
DIVERGING = ("#4d4d4d", "#bdbdbd", "#ffffff")


def style() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": SURFACE,
            "axes.facecolor": SURFACE,
            "savefig.facecolor": SURFACE,
            "axes.edgecolor": GRID,
            "axes.labelcolor": INK_2,
            "text.color": INK,
            "xtick.color": INK_2,
            "ytick.color": INK_2,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 10.5,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "legend.frameon": False,
            "lines.linewidth": 2,
            "lines.solid_capstyle": "round",
            "figure.dpi": 150,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def _save(cfg: Config, fig: Any, name: str) -> Path:
    out = cfg.path("figures")
    out.mkdir(parents=True, exist_ok=True)
    path: Path = out / f"{name}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def _read(cfg: Config, name: str) -> pl.DataFrame | None:
    p = cfg.path("tables") / name
    return pl.read_csv(p) if p.exists() else None


def _json(cfg: Config, name: str) -> Any:
    p = cfg.path("tables") / name
    return json.loads(p.read_text()) if p.exists() else None


def _pending(ax: Any) -> None:
    """Mark a panel whose segment has not been evaluated (e.g. holdout before `kwe holdout`)."""
    ax.grid(False)
    ax.set_xticks([])
    ax.text(
        0.5, 0.5, "not yet evaluated", transform=ax.transAxes, ha="center", va="center", color=INK_2
    )


def _leads(cfg: Config) -> list[str]:
    return [d.id for d in cfg.decision_times]


def _line_with_ci(
    ax: Any,
    x: list[int],
    y: list[float],
    lo: list[float],
    hi: list[float],
    key: str,
    *,
    ends: list[tuple[float, float, str]] | None = None,
) -> None:
    c = COLORS[key]
    ax.fill_between(x, lo, hi, color=c, alpha=0.10, linewidth=0)
    ax.plot(x, y, label=LABELS[key], **_series_kw(key))
    if ends is not None:
        ends.append((x[-1], y[-1], LABELS[key]))


def _end_labels(ax: Any, ends: list[tuple[float, float, str]], *, gap_pt: float = 11.0) -> None:
    """Name each line at its right end, moving labels apart so that none overlap."""
    ax.figure.canvas.draw()
    to_pt = 72.0 / ax.figure.dpi
    rows = sorted((float(ax.transData.transform((x, y))[1]) * to_pt, x, y, t) for x, y, t in ends)
    pos: list[float] = []
    for y_pt, *_ in rows:
        pos.append(max(y_pt, pos[-1] + gap_pt) if pos else y_pt)
    shift = sum(p - r[0] for p, r in zip(pos, rows, strict=True)) / max(len(rows), 1)
    for p, (y_pt, x, y, text) in zip(pos, rows, strict=True):
        ax.annotate(
            text,
            (x, y),
            xytext=(8, p - shift - y_pt),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=INK_2,
        )


def _lead_axis(ax: Any, leads: list[str]) -> None:
    ax.set_xticks(range(len(leads)), leads)
    ax.set_xlim(-0.3, len(leads) - 1 + 1.3)
    ax.set_xlabel("decision time (local; D = event day)")


def fig_skill(cfg: Config) -> None:
    leads = _leads(cfg)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        t = _read(cfg, f"skill_crps_{seg}.csv")
        ax.set_title(f"CRPS skill vs climatology - {seg}")
        if t is None:
            _pending(ax)
            continue
        ends: list[tuple[float, float, str]] = []
        for m in ("mos", "raw_ensemble", "emos_pure", "emos", "gbm"):
            g = {r["decision_id"]: r for r in t.filter(pl.col("model") == m).iter_rows(named=True)}
            xs = [i for i, d in enumerate(leads) if d in g]
            if not xs:
                continue
            _line_with_ci(
                ax,
                xs,
                [g[leads[i]]["crpss_vs_clim"] for i in xs],
                [g[leads[i]]["crpss_lo"] for i in xs],
                [g[leads[i]]["crpss_hi"] for i in xs],
                m,
                ends=ends,
            )
        _lead_axis(ax, leads)
        _end_labels(ax, ends)
    axes[0].set_ylabel("CRPSS (1 = perfect, 0 = climatology)")
    axes[0].legend(loc="upper left", fontsize=8.5)
    axes[0].set_ylim(top=0.97)
    _save(cfg, fig, "fig1_skill")


def fig_vs_market(cfg: Config) -> None:
    leads = _leads(cfg)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        t = _read(cfg, f"scores_vs_market_{seg}.csv")
        ax.set_title(f"Bucket log loss - {seg}")
        if t is None:
            _pending(ax)
            continue
        ends: list[tuple[float, float, str]] = []
        for m in ("mos", "emos", "gbm", "mkt"):
            g = {
                r["decision_id"]: r
                for r in t.filter(pl.col("forecaster") == m).iter_rows(named=True)
            }
            xs = [i for i, d in enumerate(leads) if d in g]
            if not xs:
                continue
            _line_with_ci(
                ax,
                xs,
                [g[leads[i]]["log_loss"] for i in xs],
                [g[leads[i]]["log_loss_lo"] for i in xs],
                [g[leads[i]]["log_loss_hi"] for i in xs],
                m,
                ends=ends,
            )
        _lead_axis(ax, leads)
        _end_labels(ax, ends)
    axes[0].set_ylabel("multi-category log loss (lower is better)")
    axes[0].legend(loc="lower left", fontsize=9)
    _save(cfg, fig, "fig2_model_vs_market")


def fig_reliability(cfg: Config) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.2), sharey=True)
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        t = _read(cfg, f"reliability_{seg}.csv")
        ax.set_title(f"Reliability - {seg}")
        ax.plot([0, 1], [0, 1], color=GRID, linewidth=1)
        if t is None:
            _pending(ax)
            continue
        t = t.filter(pl.col("group") == "all")
        for fc in sorted(t["forecaster"].unique().to_list()):
            g = t.filter(pl.col("forecaster") == fc).sort("mean_p")
            key = fc.removeprefix("p_")
            c = COLORS[key]
            ax.fill_between(g["mean_p"], g["lo"], g["hi"], color=c, alpha=0.12, linewidth=0)
            ax.plot(g["mean_p"], g["obs_freq"], label=LABELS[key], **_series_kw(key))
        ax.set_xlabel("forecast probability (bin mean)")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
    axes[0].set_ylabel("observed frequency")
    axes[0].legend(loc="upper left", fontsize=9)
    _save(cfg, fig, "fig3_reliability")


def fig_favourite_longshot(cfg: Config) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True)
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        t = _read(cfg, f"favourite_longshot_bins_{seg}.csv")
        ax.set_title(f"Outcome frequency minus price - {seg}")
        ax.axhline(0, color=INK_2, linewidth=1)
        if t is None or t.is_empty():
            _pending(ax)
            continue
        x = np.arange(t.height)
        y = t["outcome_minus_price"].to_numpy() * 100
        err = np.vstack([y - t["lo"].to_numpy() * 100, t["hi"].to_numpy() * 100 - y])
        ax.errorbar(
            x,
            y,
            yerr=err,
            fmt="o",
            color=INK,
            markersize=6,
            elinewidth=1.3,
            capsize=3,
        )
        ax.set_xticks(
            x,
            [
                f"{int(a * 100)}-{int(b * 100)}c"
                for a, b in zip(t["bin_lo"], t["bin_hi"], strict=True)
            ],
            rotation=45,
            ha="right",
        )
        ax.set_xlabel("YES mid price")
    axes[0].set_ylabel("percentage points (> 0: underpriced)")
    _save(cfg, fig, "fig4_favourite_longshot")


def fig_encompassing(cfg: Config, model: str) -> None:
    leads = _leads(cfg)
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True)
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        e = _json(cfg, f"encompassing_{seg}.json")
        ax.set_title(f"Encompassing weights - {seg}")
        ax.axhline(0, color=INK_2, linewidth=1)
        if not e or model not in e:
            _pending(ax)
            continue
        for off, (key, name) in zip(
            (-0.08, 0.08), (("model", model), ("market", "mkt")), strict=True
        ):
            xs = [i for i, d in enumerate(leads) if d in e[model]]
            ys = np.array([e[model][leads[i]][key]["coef"] for i in xs])
            lo = np.array([e[model][leads[i]][key]["lo"] for i in xs])
            hi = np.array([e[model][leads[i]][key]["hi"] for i in xs])
            ax.errorbar(
                np.array(xs) + off,
                ys,
                yerr=[ys - lo, hi - ys],
                fmt=STYLES[name][1],
                color=INK,
                markersize=6,
                markerfacecolor=INK if STYLES[name][2] else SURFACE,
                markeredgewidth=1.3,
                elinewidth=1.3,
                capsize=3,
                label=f"weight on {LABELS[name]}",
            )
        ax.set_xticks(range(len(leads)), leads)
        ax.set_xlabel("decision time")
    axes[0].set_ylabel("logit coefficient (95% CI, event-clustered)")
    axes[0].legend(loc="upper left", fontsize=9)
    _save(cfg, fig, "fig5_encompassing")


def fig_event_study(cfg: Config) -> None:
    t = _read(cfg, "event_study.csv")
    if t is None or t.is_empty():
        return
    kinds = sorted(t["kind"].unique().to_list())
    names = {
        "run:mos_gfs": "New GFS MOS bulletin",
        "run:mos_nbs": "New NBM bulletin",
        "obs:new_max": "New observed daily max",
    }
    fig, axes = plt.subplots(1, len(kinds), figsize=(4.2 * len(kinds), 3.6), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, kind in zip(axes, kinds, strict=True):
        g = t.filter(pl.col("kind") == kind).sort("horizon_min")
        ax.axhline(0, color=INK_2, linewidth=1)
        ax.axvline(0, color=INK_2, linewidth=1)
        ax.fill_between(
            g["horizon_min"], g["lo"], g["hi"], color=COLORS["gbm"], alpha=0.12, linewidth=0
        )
        ax.plot(g["horizon_min"], g["beta"], **_series_kw("gbm"))
        ax.set_title(names.get(kind, kind))
        ax.set_xlabel("minutes from information becoming public")
    axes[0].set_ylabel("share of model update in price (beta)")
    _save(cfg, fig, "fig6_event_study")


def fig_equity(cfg: Config) -> None:
    import datetime as dt

    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    switch = dt.date(2026, 8, 14)  # first event settled on The Weather Company's data
    for ax, seg in zip(axes, ("validation", "holdout"), strict=True):
        t = _read(cfg, f"bt_daily_unit_{seg}.csv")
        ax.set_title(f"Cumulative P&L, one contract per signal - {seg}")
        ax.axhline(0, color=INK_2, linewidth=1)
        if t is None:
            _pending(ax)
            continue
        dates = t["date"].str.to_date().to_list()
        eq = np.cumsum(t["pnl"].to_numpy())
        ax.plot(dates, eq, color=INK, linewidth=1.6)
        if dates[0] <= switch <= dates[-1]:
            ax.axvline(switch, color=INK_2, linewidth=1, linestyle=(0, (4, 2)))
            ax.annotate(
                "Weather Company\nsettlement",
                (switch, ax.get_ylim()[1]),
                xytext=(-4, -6),
                textcoords="offset points",
                ha="right",
                va="top",
                fontsize=8.5,
                color=INK_2,
            )
        ax.annotate(
            f"${eq[-1]:,.2f}",
            (dates[-1], eq[-1]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=INK_2,
        )
        ax.set_ylabel("dollars (one contract per signal)")
        fig.autofmt_xdate()
    _save(cfg, fig, "fig7_equity")


def fig_sensitivity(cfg: Config) -> None:
    t = _read(cfg, "bt_sensitivity_validation.csv")
    if t is None:
        return
    from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

    base = t.filter(pl.col("kelly_fraction") == cfg.backtest.kelly_fraction)
    fees = sorted(base["fee_multiplier"].unique().to_list())
    fig, axes = plt.subplots(1, len(fees), figsize=(3.6 * len(fees), 3.4), sharey=True)
    vmax = float(np.abs(base["total_pnl"].to_numpy()).max()) or 1.0
    cmap = LinearSegmentedColormap.from_list("div", list(DIVERGING))
    for ax, f in zip(np.atleast_1d(axes), fees, strict=True):
        g = base.filter(pl.col("fee_multiplier") == f)
        piv = g.pivot("extra_slippage", index="edge_threshold", values="total_pnl").sort(
            "edge_threshold"
        )
        z = piv.drop("edge_threshold").to_numpy()
        ax.imshow(z, cmap=cmap, norm=TwoSlopeNorm(0, -vmax, vmax), aspect="auto")
        ax.grid(False)
        ax.set_xticks(range(z.shape[1]), [f"+{float(c) * 100:.0f}c" for c in piv.columns[1:]])
        ax.set_yticks(range(z.shape[0]), [f"{v:.2f}" for v in piv["edge_threshold"]])
        for i in range(z.shape[0]):
            for j in range(z.shape[1]):
                ax.text(
                    j,
                    i,
                    f"{z[i, j]:,.0f}",
                    ha="center",
                    va="center",
                    fontsize=8,
                    color=SURFACE if z[i, j] < -0.5 * vmax else INK,
                )
        ax.set_title(f"fees x{f:g}")
        ax.set_xlabel("extra slippage per contract")
    np.atleast_1d(axes)[0].set_ylabel("edge threshold")
    fig.suptitle(
        "Validation P&L ($) sensitivity (quarter-Kelly)",
        x=0.02,
        ha="left",
        fontsize=10,
        fontweight="bold",
        y=1.06,
    )
    _save(cfg, fig, "fig8_sensitivity")


def fig_pit(cfg: Config, model: str) -> None:
    t = _read(cfg, "pit_validation.csv")
    if t is None:
        return
    leads = _leads(cfg)
    fig, axes = plt.subplots(1, len(leads), figsize=(2.3 * len(leads), 2.6), sharey=True)
    for ax, d in zip(axes, leads, strict=True):
        g = t.filter((pl.col("model") == model) & (pl.col("decision_id") == d)).sort("bin")
        ax.bar(g["bin"], g["freq"], width=0.82, color="#8c8c8c", edgecolor=INK, linewidth=0.6)
        ax.axhline(1 / max(g.height, 1), color=INK_2, linewidth=1)
        ax.set_title(d)
        ax.set_xticks([])
        ax.set_xlabel("PIT decile")
    axes[0].set_ylabel("frequency")
    fig.suptitle(
        f"PIT histograms, {LABELS[model]} (validation); flat = calibrated",
        x=0.02,
        ha="left",
        fontsize=10,
        fontweight="bold",
        y=1.04,
    )
    _save(cfg, fig, "fig9_pit")


def fig_polymarket(cfg: Config) -> None:
    """Section 8.2: P&L by configuration and kind, and the half-spread actually quoted."""
    k1, c2, c3 = (
        _json(cfg, f"polymarket_check_{n}.json") for n in ("v1_by_kind", "v2_base4", "v2")
    )
    fit, sp = _json(cfg, "polymarket_blend.json"), _json(cfg, "polymarket_spreads.json")
    if not (k1 and c2 and c3 and fit and sp):
        return
    rows = [
        ("First model\nKalshi blend", k1),
        ("Better model\nKalshi blend", c2["strategy_by_kind"]),
        ("Nine forecasts\nKalshi blend", c3["strategy_by_kind"]),
        ("Better model\nPolymarket blend", fit["test"]),
    ]
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 3.8), width_ratios=[1.7, 1])
    for off, kind, filled in ((-0.09, "high", True), (0.09, "low", False)):
        u = [r[kind] for _, r in rows]
        y = np.array([100 * x["pnl_per_contract"] for x in u])
        lo = np.array([100 * x["pnl_per_contract_lo"] for x in u])
        hi = np.array([100 * x["pnl_per_contract_hi"] for x in u])
        ax.errorbar(
            np.arange(len(rows)) + off,
            y,
            yerr=[y - lo, hi - y],
            fmt="o" if filled else "s",
            color=INK,
            markersize=6,
            markerfacecolor=INK if filled else SURFACE,
            markeredgewidth=1.3,
            elinewidth=1.3,
            capsize=3,
            label=f"daily {kind}s",
        )
    ax.axhline(0, color=INK_2, linewidth=1)
    ax.set_xticks(range(len(rows)), [n for n, _ in rows], fontsize=9)
    ax.set_ylabel("cents per contract, midpoint + 2c")
    ax.set_title("P&L at an assumed 2-cent half-spread")
    ax.legend(loc="upper left", fontsize=9)
    stats = []
    for kind in ("high", "low"):
        k = sp["by_kind"][kind]
        q = {a: 100 * v for a, v in k["half_spread"].items()}
        stats.append(
            {
                "label": f"daily {kind}s\n({k['buckets']:,} quotes)",
                "med": q["0.5"],
                "q1": q["0.25"],
                "q3": q["0.75"],
                "whislo": q["0.25"],
                "whishi": q["0.9"],
            }
        )
    bx.bxp(stats, showfliers=False, widths=0.45, medianprops={"color": INK, "linewidth": 2})
    bx.axhline(2, color=INK_2, linewidth=1.2, linestyle=(0, (4, 2)))
    bx.set_ylim(bottom=0)
    bx.set_ylabel("half-spread, cents")
    bx.set_title("Half-spread actually quoted")
    fig.tight_layout()
    _save(cfg, fig, "fig10_polymarket")


def make_all(cfg: Config) -> None:
    style()
    primary = (_json(cfg, "primary_model.json") or {}).get("primary_model", "gbm")
    fig_skill(cfg)
    fig_vs_market(cfg)
    fig_reliability(cfg)
    fig_favourite_longshot(cfg)
    fig_encompassing(cfg, primary)
    fig_event_study(cfg)
    fig_equity(cfg)
    fig_sensitivity(cfg)
    fig_pit(cfg, primary)
    fig_polymarket(cfg)
