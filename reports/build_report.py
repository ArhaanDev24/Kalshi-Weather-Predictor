"""Build ``reports/report.qmd`` from the result tables and render it.

The Quarto document contains no executable code: every number is substituted here from a
committed table in ``reports/tables/``, so the document cannot drift from the results.

Rendering: pandoc (HTML, with the preprint template and stylesheet) and headless Chromium
via Playwright (PDF). Citations are numbered from references.yaml.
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
    "emos_pure": "EMOS (no obs.)",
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


def pval(p: float) -> str:
    return "<0.001" if p < 0.0005 else f"{p:.3f}"


def money(x: float) -> str:
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def md_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] * len(header)) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


COVERAGE_NAMES = {
    "kalshi events": "Kalshi events",
    "kalshi exhaustive ladders": "Kalshi complete bucket ladders",
    "kalshi hourly bid/ask candles": "Kalshi hourly bid/ask candles",
    "kalshi 1-min bid/ask candles": "Kalshi 1-minute candles (holdout only)",
    "label: kalshi result": "Label: Kalshi result",
    "label: kalshi expiration_value": "Label: Kalshi settlement value",
    "label: NWS CLI (IEM)": "Label: NWS climate report",
    "label: integer tmax_f": "Label: integer daily high",
    "forecast: mos_gfs (IEM)": "GFS MOS",
    "forecast: mos_nam (IEM)": "NAM MOS",
    "forecast: mos_nbs (IEM)": "NBM text bulletin",
    "forecast: ecmwf_ifs025 (Open-Meteo previous runs)": "ECMWF IFS (Open-Meteo)",
    "forecast: gem_seamless (Open-Meteo previous runs)": "GEM (Open-Meteo)",
    "forecast: gfs_seamless (Open-Meteo previous runs)": "GFS (Open-Meteo)",
    "forecast: icon_seamless (Open-Meteo previous runs)": "ICON (Open-Meteo)",
    "obs: METAR temperature": "METAR temperature",
    "obs: 6-hour max group": "METAR 6-hour maximum",
}


def coverage_table() -> str:
    t = csv("coverage.csv")
    if t is None:
        return "_not available_"
    rows = []
    for r in t.iter_rows(named=True):
        if r["source"] not in COVERAGE_NAMES:  # e.g. the ensemble API, which has no archive
            continue
        rows.append(
            [
                COVERAGE_NAMES[r["source"]],
                str(r["first_date"]),
                str(r["last_date"]),
                f"{int(r['days_in_market_range']):,}",
                f"{float(r['missing_pct']):.1f}",
            ]
        )
    return md_table(["Source", "First", "Last", "Days", "Missing %"], rows)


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
                pval(g["p_value"][0]),
                f"{int(g['n'][0])}",
            ]
        )
    return md_table(
        ["Decision time", "Model", "Market", "Model − market", "DM stat", "p", "Days"], rows
    )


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
                pval(v["model"]["p_value"]),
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
    c["coverage_table"] = coverage_table()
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
    c["fl_bins_holdout"] = simple_csv_table(
        "favourite_longshot_bins_holdout.csv",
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


CITE = re.compile(r"\[((?:@[\w-]+)(?:\s*;\s*@[\w-]+)*)\]")


def number_citations(text: str) -> str:
    """Replace ``[@a; @b]`` with numbered citations ``[1, 2]`` in order of first appearance.

    The reference list is generated from ``references.yaml`` and replaces the
    ``{{references}}`` placeholder, so it can never cite a work that is not listed, nor list
    one that is not cited. Working papers and preprints are marked with a dagger.
    """
    import yaml

    db = yaml.safe_load((HERE / "references.yaml").read_text())
    order: list[str] = []

    def number(m: re.Match[str]) -> str:
        keys = [k.strip().lstrip("@") for k in m.group(1).split(";")]
        nums = []
        for k in keys:
            if k not in db:
                raise SystemExit(f"citation [@{k}] is not in references.yaml")
            if k not in order:
                order.append(k)
            nums.append(order.index(k) + 1)
        return "[" + ", ".join(str(n) for n in sorted(nums)) + "]"

    body = CITE.sub(number, text)
    items = []
    for i, k in enumerate(order, 1):
        e = db[k]
        txt = e["text"] if isinstance(e, dict) else e
        dagger = "<sup>†</sup> " if isinstance(e, dict) and e.get("nonpeer") else ""
        items.append(f'<li><span class="refnum">[{i}]</span>{dagger}{" ".join(txt.split())}</li>')
    refs = '<ol class="refs">\n' + "\n".join(items) + "\n</ol>"
    return body.replace("{{references}}", refs)


def number_floats(text: str) -> str:
    """Prefix figure captions with "Figure n:" and table captions with "Table n:"."""
    fig = iter(range(1, 1000))
    text = re.sub(
        r"^!\[(?!Figure \d)(.+?)\]\(",
        lambda m: f"![Figure {next(fig)}: {m.group(1)}](",
        text,
        flags=re.M,
    )
    tab = iter(range(1, 1000))
    return re.sub(
        r"^: (?!Table \d)(\S.*)$",
        lambda m: f": Table {next(tab)}: {m.group(1)}",
        text,
        flags=re.M,
    )


def typographic_minus(text: str) -> str:
    """Use a true minus sign for negative numbers in the body (not in the front matter).

    A hyphen counts as a minus only when it directly precedes a digit and follows a space,
    an opening bracket or a table bar, so ranges (1-15), dates and labels (D-1) are untouched.
    """
    head, sep, body = text.partition("\n---\n")
    return head + sep + re.sub(r"(?<=[\s\[(|])-(?=\d)", "\u2212", body)


def build() -> Path:
    template = (HERE / "report_template.qmd").read_text()
    ctx = context()
    keep = {"references"}
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", template)) - set(ctx) - keep)
    if missing:
        raise SystemExit(f"report template placeholders without values: {missing}")
    out = re.sub(
        r"\{\{(\w+)\}\}", lambda m: m.group(0) if m.group(1) in keep else ctx[m.group(1)], template
    )
    out = number_citations(out)
    out = number_floats(out)
    out = typographic_minus(out)
    path = HERE / "report.qmd"
    path.write_text(out)
    return path


def split_abstract(path: Path) -> tuple[Path, Path]:
    """Move the ``## Abstract`` section into front-matter metadata for the title page."""
    import yaml

    text = path.read_text()
    _, front, body = text.split("---", 2)
    m = re.search(r"^## Abstract[^\n]*\n(.*?)(?=^## )", body, re.S | re.M)
    meta = yaml.safe_load(front)
    if m:
        meta["abstract"] = m.group(1).strip()
        body = body[: m.start()] + body[m.end() :]
    meta_path = path.with_name("report_meta.yaml")
    meta_path.write_text(yaml.safe_dump(meta, allow_unicode=True, sort_keys=False))
    body_path = path.with_name("report_body.md")
    body_path.write_text(body)
    return meta_path, body_path


def pandoc_cmd() -> list[str] | None:
    if shutil.which("pandoc"):
        return ["pandoc"]
    if shutil.which("quarto"):
        return ["quarto", "pandoc"]
    return None


def render(path: Path) -> None:
    """HTML with pandoc and the preprint template; PDF with headless Chromium.

    The layout (preprint.css) uses CSS page-margin boxes for the first-page licence line and
    the page numbers, which Chromium supports.
    """
    import yaml

    pandoc = pandoc_cmd()
    if pandoc is None:
        print("pandoc not found: report.qmd written but not rendered.")
        return
    meta_path, body_path = split_abstract(path)
    meta = yaml.safe_load(meta_path.read_text())
    footer = meta.get("footer", "")
    css_footer = HERE / "report_footer.css"
    css_footer.write_text(
        "@page :first { @bottom-center { content: "
        + json.dumps(footer, ensure_ascii=False)
        + "; } }\n"
    )
    html = path.with_suffix(".html")
    try:
        subprocess.run(
            [
                *pandoc,
                str(body_path),
                "-f",
                "markdown",
                "-t",
                "html5",
                "--standalone",
                "--template",
                str(HERE / "preprint.html"),
                "--metadata-file",
                str(meta_path),
                "--number-sections",
                "--shift-heading-level-by=-1",
                "--embed-resources",
                "--css",
                str(HERE / "preprint.css"),
                "--css",
                str(css_footer),
                "--metadata",
                "pagetitle=" + meta["title"],
                "-o",
                str(html),
            ],
            check=True,
            cwd=HERE,
        )
    finally:
        for p in (meta_path, body_path, css_footer):
            p.unlink(missing_ok=True)
    pdf = path.with_suffix(".pdf")
    script = (
        "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
        "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
        "await p.pdf({path:process.argv[2],preferCSSPageSize:true,tagged:true,outline:true});"
        "await b.close();})()"
    )
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        if shutil.which("node"):
            subprocess.run(["node", "-e", script, str(html), str(pdf)], check=False, cwd=HERE)
        else:
            print("No Chromium available: report.html written, PDF not rendered.")
        return
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(f"file://{html}")
        page.pdf(path=str(pdf), prefer_css_page_size=True, tagged=True, outline=True)
        browser.close()


if __name__ == "__main__":
    report = build()
    print(f"wrote {report}")
    if "--no-render" not in sys.argv:
        render(report)
