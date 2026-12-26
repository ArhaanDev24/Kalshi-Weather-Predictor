"""Command-line interface: ``kwe <stage>``."""

from __future__ import annotations

import json
from typing import Any

import typer
from rich.console import Console

from kwe.config import load_config

app = typer.Typer(add_completion=False, help="Weather Market Edge research pipeline (read-only).")
console = Console()


def _show(title: str, obj: Any) -> None:
    console.print(f"[bold]{title}[/bold]")
    console.print_json(json.dumps(obj, default=str))


@app.command()
def ingest(
    offline: bool = typer.Option(False, help="Rebuild clean tables from the raw cache only."),
    no_fine: bool = typer.Option(False, help="Skip 1-minute candles."),
) -> None:
    """Download all sources (idempotent, resumable) and write the clean tables + manifest."""
    from kwe.pipeline_data import ingest as run

    _show("ingest", run(load_config(), offline=offline, fine=not no_fine))


@app.command("validate-data")
def validate_data() -> None:
    """Re-validate clean tables, write the coverage table and the label cross-check report."""
    from kwe.data.schemas import SCHEMAS
    from kwe.data.storage import has_table, read_table, validate
    from kwe.pipeline_data import coverage_table, label_report

    cfg = load_config()
    for table in SCHEMAS:
        if has_table(cfg, table):
            validate(table, read_table(cfg, table), seed=cfg.seed)
            console.print(f"ok  {table}")
    console.print(coverage_table(cfg))
    _show("labels", label_report(cfg))


@app.command()
def features() -> None:
    """Build the decision-level feature table through the point-in-time layer."""
    from kwe.pipeline_research import build_feature_table

    df = build_feature_table(load_config())
    console.print(f"features: {df.height} decision rows, {df['date'].n_unique()} dates")


@app.command()
def train() -> None:
    """Walk-forward predictive pmfs for the validation period (never the holdout)."""
    from kwe.pipeline_research import train as run

    pmfs = run(load_config(), "validation")
    console.print(pmfs.group_by("model_id").len().sort("model_id"))


@app.command()
def evaluate() -> None:
    """RQ1-RQ3 on validation data; selects the primary model."""
    from kwe.pipeline_analysis import evaluate_market, evaluate_skill, make_panel

    cfg = load_config()
    make_panel(cfg, "validation")
    _show("skill", evaluate_skill(cfg, "validation"))
    _show("market", evaluate_market(cfg, "validation"))


@app.command()
def backtest() -> None:
    """RQ5 on validation data: variant search, frozen strategy, baselines, timing leak check."""
    from kwe.pipeline_analysis import backtest_validation, timing_leak_check

    cfg = load_config()
    out = backtest_validation(cfg)
    _show("frozen", out["frozen"])
    _show("validation summary", out["summary"])
    _show("timing leak check", timing_leak_check(cfg))


@app.command()
def corrected(
    segment: str = typer.Argument("validation", help="validation or holdout"),
) -> None:
    """Lookahead-free evaluation of the frozen signal (unit size; trailing-volume cap)."""
    from kwe.pipeline_analysis import corrected_protocol, log_holdout_rerun

    cfg = load_config()
    if segment == "holdout":
        log_holdout_rerun(
            cfg,
            "protocol_correction_rerun",
            "Same frozen signal and threshold; sizing uses only pre-decision information "
            "(DECISIONS D-023). No selection.",
        )
    out = corrected_protocol(cfg, segment)
    _show(f"corrected protocol ({segment})", {k: out[k] for k in ("unit", "trailing_cap", "max10")})


@app.command("early-exit")
def early_exit_cmd(
    segment: str = typer.Argument("validation", help="validation or holdout"),
) -> None:
    """Exit at the bid at the next decision time instead of holding to settlement."""
    from kwe.pipeline_analysis import early_exit, log_holdout_rerun

    cfg = load_config()
    if segment == "holdout":
        log_holdout_rerun(
            cfg,
            "early_exit_analysis",
            "Same unit-size entries as the corrected protocol, closed at the bid at the next "
            "decision time (DECISIONS D-027). No selection.",
        )
    _show(f"early exit ({segment})", early_exit(cfg, segment))


@app.command()
def robustness() -> None:
    """Frozen strategy on validation data under harsher execution assumptions."""
    from kwe.pipeline_analysis import make_panel, robustness_validation

    cfg = load_config()
    make_panel(cfg, "validation")
    _show("robustness", robustness_validation(cfg))


@app.command()
def holdout() -> None:
    """Evaluate the frozen models and strategy on the locked holdout. Logged; tuning-proof."""
    import json as _json

    from kwe.pipeline_analysis import (
        backtest_final,
        evaluate_market,
        evaluate_skill,
        frozen_path,
        holdout_guard,
        make_panel,
    )
    from kwe.pipeline_research import train as run_train

    cfg = load_config()
    kind = holdout_guard(cfg)
    console.print(f"holdout evaluation: {kind}")
    run_train(cfg, "holdout")
    make_panel(cfg, "holdout")
    evaluate_skill(cfg, "holdout")
    primary = _json.loads(frozen_path(cfg).read_text()).get("primary_model")
    evaluate_market(cfg, "holdout", primary=primary)
    _show("holdout summary", backtest_final(cfg, "holdout")["summary"])


@app.command()
def replicate(
    source_tables: str = typer.Option(
        "reports/tables", help="Tables of the run that froze the strategy."
    ),
) -> None:
    """M11: apply the frozen NYC models and strategy, unchanged, to this config's cities."""
    from kwe.config import ROOT
    from kwe.pipeline_analysis import replicate as run

    _show("replicate", run(load_config(), ROOT / source_tables))


@app.command()
def stress(
    source_tables: str = typer.Option("reports/tables", help="Tables holding the frozen strategy."),
) -> None:
    """Leak diagnosis: frozen signal under this config's harsher latencies (config.stress.yaml)."""
    from kwe.config import ROOT
    from kwe.pipeline_analysis import stress as run

    _show("stress", run(load_config(), ROOT / source_tables))


@app.command("event-study")
def event_study() -> None:
    """RQ4: speed at which prices incorporate new model runs and observations."""
    from kwe.eval.event_study import run_event_study

    _show("event study", run_event_study(load_config()))


@app.command()
def figures() -> None:
    """Render all report figures from the result tables."""
    from kwe.report_figures import make_all

    make_all(load_config())


@app.command("paper-trade")
def paper_trade(
    force: bool = typer.Option(False, help="Run even if now is not a configured decision time."),
) -> None:
    """Log hypothetical orders at live asks for all open events (never places real orders)."""
    from kwe.live.paper_trader import run

    _show("paper-trade", run(load_config(), force=force))


@app.command("paper-report")
def paper_report() -> None:
    """Settle paper positions and compare live paper results with the backtest."""
    from kwe.live.paper_report import run

    _show("paper-report", run(load_config()))


@app.command()
def variant(
    base_config: str = typer.Option("config.yaml", help="Config of the frozen model."),
) -> None:
    """Validation-only evaluation of a model variant (use with KWE_CONFIG=config.v2.yaml)."""
    from kwe.pipeline_analysis import variant_validation

    _show("variant", variant_validation(load_config(), load_config(base_config)))


@app.command()
def watch(
    port: int = typer.Option(8787, help="Local port for the page."),
    refresh: float = typer.Option(30.0, help="Seconds between order-book refreshes."),
    model_refresh: float = typer.Option(15.0, help="Minutes between model refits."),
    host: str = typer.Option("127.0.0.1", help="Interface to bind (local only by default)."),
    cities: str = typer.Option(
        "nyc", help="Comma-separated city ids, or 'all' for NYC plus the six replication cities."
    ),
) -> None:
    """Live terminal-style page: frozen strategy vs. live books (never places real orders)."""
    from kwe.live.watch import serve, with_cities

    cfg = with_cities(load_config(), cities)
    serve(cfg, host=host, port=port, refresh_s=refresh, model_refresh_min=model_refresh)


@app.command()
def sim(
    port: int = typer.Option(8787, help="Local port for the page."),
    cities: str = typer.Option("nyc", help="Live cities: comma-separated ids, or 'all'."),
    host: str = typer.Option("127.0.0.1", help="Interface to bind (local only by default)."),
    polymarket: str = typer.Option(
        "all",
        help="Polymarket weather markets: 'all', 'none', or city names (e.g. 'london,nyc').",
    ),
    polymarket_bets: str = typer.Option(
        "lows",
        help="Polymarket buy tickets: 'lows' (default: daily lowest-temperature markets, where "
        "the model made money in the check against Polymarket history), 'all' (highs too, "
        "which lost money in that check) or 'none'.",
    ),
) -> None:
    """Simulator: live mode (real-time books) plus replay of the recorded history."""
    from kwe.live.watch import serve, with_cities

    cfg = load_config()
    kinds = {"lows": ["low"], "all": ["low", "high"], "none": []}.get(polymarket_bets.lower())
    if kinds is None:
        raise typer.BadParameter("--polymarket-bets must be lows, all or none")
    cfg = cfg.model_copy(
        update={"polymarket": cfg.polymarket.model_copy(update={"bet_kinds": kinds})}
    )
    pm = polymarket.strip().lower()
    pm_cities: list[str] | None = (
        None if pm == "none" else [] if pm == "all" else [c for c in pm.split(",") if c]
    )
    serve(with_cities(cfg, cities), host=host, port=port, polymarket=pm_cities)


@app.command()
def replay(
    port: int = typer.Option(8787, help="Local port for the page."),
    host: str = typer.Option("127.0.0.1", help="Interface to bind (local only by default)."),
) -> None:
    """Replay only: step through the recorded history; needs no internet connection."""
    from kwe.live.watch import serve

    serve(load_config(), host=host, port=port, live=False)


@app.command("track-record")
def track_record_cmd() -> None:
    """How often past bets won at each stated win probability (feeds the simulator)."""
    from kwe.pipeline_analysis import track_record

    _show("track-record", track_record())


@app.command("polymarket-ingest")
def polymarket_ingest(
    offline: bool = typer.Option(False, help="Rebuild from the raw cache only."),
) -> None:
    """Download Polymarket temperature events and 1-minute midpoints (public, read-only)."""
    from kwe.ingest.polymarket import ingest as run

    _show("polymarket ingest", run(load_config(), offline=offline))


@app.command("polymarket")
def polymarket_study() -> None:
    """Polymarket comparison: calibration, settlement agreement, frozen strategy (D-035)."""
    from kwe.polymarket_study import run

    _show("polymarket", run(load_config()))


@app.command("polymarket-check")
def polymarket_check(
    prices_only: bool = typer.Option(False, help="Only download the price histories."),
    since: str = typer.Option("", help="Only events on or after this date (YYYY-MM-DD)."),
    kind: str = typer.Option("", help="Only 'high' or 'low' events."),
    model: str = typer.Option("v2", help="Station model: v2 (current) or v1 (D-036)."),
    reuse_prices: bool = typer.Option(False, help="Reuse the saved price snapshots."),
) -> None:
    """Check the station model against Polymarket history, all cities (D-036, D-037)."""
    import datetime as dt

    from kwe.polymarket_check import run

    _show(
        "polymarket-check",
        run(
            load_config(),
            prices_only=prices_only,
            since=dt.date.fromisoformat(since) if since else None,
            kind=kind or None,
            model=model,
            reuse_prices=reuse_prices,
        ),
    )


@app.command("polymarket-fit")
def polymarket_fit_cmd(
    prices_only: bool = typer.Option(False, help="Only download the training price snapshots."),
    skip_panel: bool = typer.Option(False, help="Reuse the saved training panel."),
) -> None:
    """Fit the blend and thresholds on Polymarket history, then test once (D-042)."""
    from kwe.polymarket_fit import build_panel, fit

    cfg = load_config()
    if not skip_panel:
        build_panel(cfg, prices_only=prices_only)
    if not prices_only:
        _show("polymarket-fit", fit(cfg))


@app.command("paper-table")
def paper_table() -> None:
    """Summarise the settled live paper trades for the paper (run after ``paper-report``)."""
    from kwe.live.paper_table import run

    _show("paper-table", run(load_config()))


@app.command("polymarket-forward")
def polymarket_forward_cmd() -> None:
    """Forward test, 21 November to 24 December 2026 (D-037, D-043); prices must be downloaded."""
    from kwe.polymarket_forward import run

    _show("polymarket-forward", run(load_config()))


@app.command("polymarket-execution")
def polymarket_execution_cmd() -> None:
    """Re-price the forward test's lows at real public trades (D-044)."""
    from kwe.polymarket_execution import run

    _show("polymarket-execution", run(load_config()))


@app.command("polymarket-spread")
def polymarket_spread_cmd() -> None:
    """Sample live order books and summarise the quoted half-spread by kind (D-043)."""
    from kwe.polymarket_spread import run

    _show("polymarket-spread", run(load_config()))


@app.command("sim-bundle")
def sim_bundle() -> None:
    """Collect the recorded data the replay needs into data/sim/ (from the pipeline outputs)."""
    from kwe.sim.replay import build_bundle

    _show("sim-bundle", build_bundle())


if __name__ == "__main__":
    app()
