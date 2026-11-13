"""Build ``reports/report.qmd`` from the result tables and render it.

The Quarto document contains no executable code: every number is substituted here from a
committed table in ``reports/tables/``, so the document cannot drift from the results.

Rendering: Quarto (HTML + PDF) when it is installed; otherwise pandoc (HTML) and headless
Chromium via Playwright (PDF).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import polars as pl

HERE = Path(__file__).resolve().parent
TABLES = HERE / "tables"
LEADS = ["D-1 12:00", "D-1 20:00", "D 07:00", "D 12:00", "D 15:00"]
NAMES = {
    "climatology": "Climatology",
    "mos": "MOS baseline",
    "raw_ensemble": "Raw ensemble",
    "emos_pure": "EMOS (brief spec)",
    "emos": "EMOS + obs",
    "gbm": "GBM quantile",
    "mkt": "**Kalshi market**",
    "blend_gbm": "GBM+market blend",
    "blend_emos": "EMOS+market blend",
}


def js(name: str) -> Any:
    p = TABLES / name
    return json.loads(p.read_text()) if p.exists() else None


def csv(name: str) -> pl.DataFrame | None:
    p = TABLES / name
    return pl.read_csv(p) if p.exists() else None


def ci(est: float, lo: float, hi: float, fmt: str = "{:.3f}") -> str:
    return f"{fmt.format(est)} [{fmt.format(lo)}, {fmt.format(hi)}]"


def money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def md_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def skill_table(seg: str) -> str:
    t = csv(f"skill_crps_{seg}.csv")
    if t is None:
        return "_not evaluated_"
    rows = []
    for m in ["climatology", "mos", "raw_ensemble", "emos_pure", "emos", "gbm"]:
        r = [NAMES[m]]
        for d in [*LEADS, "all"]:
            g = t.filter((pl.col("model") == m) & (pl.col("decision_id") == d))
            if g.is_empty():
                r.append("-")
            elif m == "climatology":
                r.append(f"{g['crps'][0]:.2f}")
            else:
                r.append(f"{g['crps'][0]:.2f} ({g['crpss_vs_clim'][0]:.2f})")
        rows.append(r)
    return md_table(["Model", *LEADS, "All"], rows)


def market_table(seg: str, metric: str = "log_loss") -> str:
    t = csv(f"scores_vs_market_{seg}.csv")
    if t is None:
        return "_not evaluated_"
    rows = []
    for m in ["climatology", "mos", "raw_ensemble", "emos", "gbm", "mkt"]:
        r = [NAMES[m]]
        for d in [*LEADS, "all"]:
            g = t.filter((pl.col("forecaster") == m) & (pl.col("decision_id") == d))
            r.append(
                "-"
                if g.is_empty()
                else ci(g[metric][0], g[f"{metric}_lo"][0], g[f"{metric}_hi"][0], "{:.2f}")
            )
        rows.append(r)
    n = ["n events"]
    for d in [*LEADS, "all"]:
        g = t.filter((pl.col("forecaster") == "mkt") & (pl.col("decision_id") == d))
        n.append("-" if g.is_empty() else str(g["n_events"][0]))
    rows.append(n)
    return md_table(["Forecaster", *LEADS, "All"], rows)


def dm_table(seg: str, model: str) -> str:
    t = csv(f"dm_vs_market_{seg}.csv")
    if t is None:
        return "_not evaluated_"
    t = t.filter((pl.col("a") == model) & (pl.col("metric") == "log_loss"))
    rows = []
    for d in LEADS:
        g = t.filter(pl.col("decision_id") == d)
        if g.is_empty():
            continue
        rows.append(
            [
                d,
                f"{g['mean_a'][0]:.3f}",
                f"{g['mean_b'][0]:.3f}",
                f"{g['mean_diff'][0]:+.3f}",
                f"{g['stat'][0]:+.2f}",
                f"{g['p_value'][0]:.3f}",
                f"{int(g['n'][0])}",
            ]
        )
    return md_table(["Decision time", "Model", "Market", "Diff", "DM stat", "p", "days"], rows)


def enc_table(seg: str, model: str) -> str:
    e = js(f"encompassing_{seg}.json")
    if not e or model not in e:
        return "_not evaluated_"
    rows = []
    for d in [*LEADS, "all"]:
        v = e[model].get(d)
        if not v:
            continue
        rows.append(
            [
                d,
                ci(v["model"]["coef"], v["model"]["lo"], v["model"]["hi"], "{:.2f}"),
                f"{v['model']['p_value']:.3f}",
                ci(v["market"]["coef"], v["market"]["lo"], v["market"]["hi"], "{:.2f}"),
                str(v["n_clusters"]),
            ]
        )
    return md_table(
        [
            "Decision time",
            "Weight on model [95% CI]",
            "p (model)",
            "Weight on market [95% CI]",
            "events",
        ],
        rows,
    )


def bt_table() -> str:
    rows = []
    for seg in ("validation", "holdout"):
        b = js(f"backtest_{seg}.json")
        if not b:
            continue
        s = b["summary"]
        rows.append(
            [
                seg,
                f"{int(s['n_trades'])}",
                f"{money(s['total_pnl'])} [{money(s['total_pnl_lo'])}, {money(s['total_pnl_hi'])}]",
                ci(
                    s["roi_on_deployed"] * 100,
                    s["roi_on_deployed_lo"] * 100,
                    s["roi_on_deployed_hi"] * 100,
                    "{:.1f}%",
                ),
                ci(s["hit_rate"] * 100, s["hit_rate_lo"] * 100, s["hit_rate_hi"] * 100, "{:.0f}%"),
                ci(s["sharpe"], s["sharpe_lo"], s["sharpe_hi"], "{:.2f}"),
                money(s["max_drawdown"]),
                f"{s['avg_predicted_edge'] * 100:.1f}c / {s['avg_realized_edge'] * 100:.1f}c",
            ]
        )
    return md_table(
        [
            "Segment",
            "Trades",
            "P&L [95% CI]",
            "ROI on deployed",
            "Hit rate",
            "Sharpe (ann.)",
            "Max DD",
            "Edge/contract pred. / real.",
        ],
        rows,
    )


def bt_by_lead(seg: str) -> str:
    b = js(f"backtest_{seg}.json")
    if not b:
        return "_not evaluated_"
    rows = []
    for d in LEADS:
        s = b["by_decision_time"].get(d)
        if not s or not s["n_trades"]:
            rows.append([d, "0", "-", "-", "-"])
            continue
        rows.append(
            [
                d,
                f"{int(s['n_trades'])}",
                f"{money(s['total_pnl'])} [{money(s['total_pnl_lo'])}, {money(s['total_pnl_hi'])}]",
                f"{s['roi_on_deployed'] * 100:.1f}%",
                f"{s['hit_rate'] * 100:.0f}%",
            ]
        )
    return md_table(["Decision time", "Trades", "P&L [95% CI]", "ROI", "Hit rate"], rows)


def simple_csv_table(name: str, cols: dict[str, tuple[str, str]], limit: int = 40) -> str:
    t = csv(name)
    if t is None or t.is_empty():
        return "_not available_"
    rows = []
    for r in t.head(limit).iter_rows(named=True):
        rows.append([fmt.format(r[c]) if r[c] is not None else "-" for c, (_, fmt) in cols.items()])
    return md_table([h for h, _ in cols.values()], rows)


def context() -> dict[str, str]:
    c: dict[str, str] = {}
    for seg in ("validation", "holdout"):
        c[f"skill_table_{seg}"] = skill_table(seg)
        c[f"market_table_{seg}"] = market_table(seg)
        c[f"bt_by_lead_{seg}"] = bt_by_lead(seg)
    frozen = js("frozen.json") or {}
    primary = frozen.get("primary_model", "gbm")
    c["primary"] = NAMES.get(primary, primary)
    c["signal"] = NAMES.get(frozen.get("signal", ""), frozen.get("signal", "")).strip("*")
    c["threshold"] = f"{frozen.get('edge_threshold', 0) * 100:.0f}"
    c["n_variants"] = str(frozen.get("n_variants_tried", ""))
    for seg in ("validation", "holdout"):
        c[f"dm_table_{seg}"] = dm_table(seg, primary)
        c[f"enc_table_{seg}"] = enc_table(seg, primary)
    c["bt_table"] = bt_table()
    c["coverage_table"] = simple_csv_table(
        "coverage.csv",
        {
            "source": ("Source", "{}"),
            "first_date": ("First", "{}"),
            "last_date": ("Last", "{}"),
            "days_in_market_range": ("Days", "{}"),
            "missing_pct": ("Missing %", "{}"),
        },
    )
    c["bt_position_holdout"] = simple_csv_table(
        "bt_by_position_holdout.csv",
        {
            "position": ("Bucket", "{}"),
            "n_trades": ("Trades", "{}"),
            "pnl": ("P&L $", "{:,.0f}"),
            "roi": ("ROI", "{:.1%}"),
            "hit_rate": ("Hit rate", "{:.0%}"),
        },
    )
    c["bt_side_holdout"] = simple_csv_table(
        "bt_by_side_holdout.csv",
        {
            "side": ("Side", "{}"),
            "n_trades": ("Trades", "{}"),
            "pnl": ("P&L $", "{:,.0f}"),
            "roi": ("ROI", "{:.1%}"),
            "hit_rate": ("Hit rate", "{:.0%}"),
        },
    )
    c["edge_cal_holdout"] = simple_csv_table(
        "bt_edge_calibration_holdout.csv",
        {
            "edge_bin": ("Predicted-edge bin", "{}"),
            "n_trades": ("Trades", "{}"),
            "pred_edge": ("Predicted", "{:+.3f}"),
            "real_edge": ("Realised", "{:+.3f}"),
        },
    )
    c["fl_bins_validation"] = simple_csv_table(
        "favourite_longshot_bins_validation.csv",
        {
            "bin_lo": ("Price from", "{:.2f}"),
            "bin_hi": ("to", "{:.2f}"),
            "n": ("n", "{}"),
            "mean_price": ("Mean price", "{:.3f}"),
            "mean_outcome": ("Outcome freq.", "{:.3f}"),
            "outcome_minus_price": ("Diff", "{:+.3f}"),
            "lo": ("lo", "{:+.3f}"),
            "hi": ("hi", "{:+.3f}"),
        },
    )
    extra = HERE / "report_values.json"
    if extra.exists():
        c |= {k: str(v) for k, v in json.loads(extra.read_text()).items()}
    return c


def build() -> Path:
    template = (HERE / "report_template.qmd").read_text()
    ctx = context()
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", template)) - set(ctx))
    if missing:
        raise SystemExit(f"report template placeholders without values: {missing}")
    out = re.sub(r"\{\{(\w+)\}\}", lambda m: ctx[m.group(1)], template)
    path = HERE / "report.qmd"
    path.write_text(out)
    return path


def author_metadata(path: Path) -> list[str]:
    """Pandoc arguments for the author block.

    The front matter uses Quarto's structured author (name, affiliation, email, ORCID).
    Plain pandoc cannot print that, so each author becomes three title-block lines.
    """
    import yaml

    front = yaml.safe_load(path.read_text().split("---")[1])
    args: list[str] = []
    for a in front.get("author", []):
        lines = [a["name"], *[x["name"] for x in a.get("affiliations", [])]]
        contact = " · ".join(
            x for x in (a.get("email"), f"ORCID: {a['orcid']}" if a.get("orcid") else None) if x
        )
        for line in [*lines, contact]:
            if line:
                args += ["--metadata", f"author={line}"]
    return args


def render(path: Path) -> None:
    if shutil.which("quarto"):
        subprocess.run(["quarto", "render", str(path)], check=True, cwd=HERE)
        return
    html = path.with_suffix(".html")
    if not shutil.which("pandoc"):
        print("Neither quarto nor pandoc found: report.qmd written but not rendered.")
        return
    subprocess.run(
        [
            "pandoc",
            str(path),
            "-f",
            "markdown",
            "-t",
            "html5",
            "--standalone",
            "--toc",
            "--embed-resources",
            "--metadata",
            "pagetitle=Kalshi Weather Edge",
            *author_metadata(path),
            "--css",
            str(HERE / "report.css"),
            "-o",
            str(html),
        ],
        check=True,
        cwd=HERE,
    )
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        script = (
            "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
            "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
            "await p.pdf({path:process.argv[2],format:'Letter',printBackground:true,"
            "margin:{top:'18mm',bottom:'18mm',left:'16mm',right:'16mm'}});await b.close();})()"
        )
        if shutil.which("node"):
            subprocess.run(
                ["node", "-e", script, str(html), str(path.with_suffix(".pdf"))],
                check=False,
                cwd=HERE,
            )
        return
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{html}")
        page.pdf(path=str(path.with_suffix(".pdf")), format="Letter", print_background=True)
        browser.close()


if __name__ == "__main__":
    report = build()
    print(f"wrote {report}")
    if "--no-render" not in sys.argv:
        render(report)
