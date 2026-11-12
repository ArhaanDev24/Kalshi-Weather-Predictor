"""Data stages of the pipeline: ingest, labels, validation and the coverage table."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import polars as pl

from kwe.config import Config
from kwe.data.labels import build_labels
from kwe.data.manifest import write_manifest
from kwe.data.point_in_time import PointInTime
from kwe.data.storage import read_table, write_table
from kwe.ingest import asos, mos, nws_cli, openmeteo
from kwe.ingest.kalshi import KalshiClient, ingest_city
from kwe.log import get_logger
from kwe.util import as_date

log = get_logger(__name__)
CLIMATOLOGY_START = dt.date(2000, 1, 1)
WEATHER_LEAD_DAYS = 40  # weather history fetched before the first market, for warm-up


def ingest(cfg: Config, *, offline: bool = False, fine: bool = True) -> dict[str, Any]:
    """Download (or rebuild from the raw cache) every source and write the clean tables."""
    frames: dict[str, list[pl.DataFrame]] = {
        k: []
        for k in ("markets", "events", "prices", "exclusions", "forecasts", "hourly", "obs", "cli")
    }
    for city_id, city in cfg.cities.items():
        k = ingest_city(cfg, city_id, city, fine=fine, offline=offline)
        for name in ("markets", "events", "prices", "exclusions"):
            frames[name].append(k[name])
        start = as_date(k["events"]["date"].min()) - dt.timedelta(days=WEATHER_LEAD_DAYS)
        end = dt.datetime.now(dt.UTC).date() + dt.timedelta(days=1)
        frames["cli"].append(
            nws_cli.fetch_cli(cfg, city, CLIMATOLOGY_START, end).with_columns(city=pl.lit(city_id))
        )
        frames["forecasts"].append(mos.fetch_mos(cfg, city_id, city, start, end))
        frames["obs"].append(asos.fetch_obs(cfg, city_id, city, start, end))
        frames["hourly"].append(openmeteo.fetch_previous_runs(cfg, city_id, city, start, end))
        log.info("ingest.city_done", city=city_id)
    markets = pl.concat(frames["markets"])
    write_table(cfg, "markets", markets)
    write_table(cfg, "events", pl.concat(frames["events"]))
    write_table(cfg, "prices", pl.concat(frames["prices"]))
    write_table(cfg, "forecasts", pl.concat(frames["forecasts"]))
    write_table(cfg, "obs", pl.concat(frames["obs"]))
    clean = cfg.path("clean")
    pl.concat(frames["hourly"]).write_parquet(clean / "forecast_hourly.parquet")
    cli = pl.concat(frames["cli"])
    cli.write_parquet(clean / "cli_history.parquet")
    pl.concat(frames["exclusions"]).write_csv(clean / "exclusions_kalshi.csv")
    write_table(cfg, "labels", build_labels(markets, cli))
    if not offline:
        client = KalshiClient(cfg)
        changes = client.get(
            "/series/fee_changes", {"show_historical": "true"}, partition="meta", refresh=True
        )
        (clean / "fee_changes.json").write_text(json.dumps(changes))
        series = client.series_list()
        (clean / "series_list.json").write_text(json.dumps(series))
        client.http.close()
    manifest = write_manifest(cfg)
    return {name: t["rows"] for name, t in manifest["tables"].items()}


def load_pit(cfg: Config) -> PointInTime:
    clean = cfg.path("clean")
    return PointInTime(
        cfg,
        read_table(cfg, "forecasts"),
        pl.read_parquet(clean / "forecast_hourly.parquet"),
        read_table(cfg, "obs"),
        read_table(cfg, "prices"),
        read_table(cfg, "labels"),
    )


def _missing_pct(present: set[dt.date], lo: dt.date, hi: dt.date) -> float:
    total = (hi - lo).days + 1
    have = sum(1 for d in present if lo <= d <= hi)
    return round(100.0 * (1 - have / total), 2) if total > 0 else float("nan")


def coverage_table(cfg: Config) -> pl.DataFrame:
    """city x source x date range x missing % (relative to the city's market date range)."""
    clean = cfg.path("clean")
    events = read_table(cfg, "events")
    markets = read_table(cfg, "markets")
    prices = read_table(cfg, "prices")
    labels = read_table(cfg, "labels")
    forecasts = read_table(cfg, "forecasts")
    obs = read_table(cfg, "obs")
    hourly = pl.read_parquet(clean / "forecast_hourly.parquet")
    rows: list[dict[str, Any]] = []
    for city_id, city in cfg.cities.items():
        ev = events.filter(pl.col("city") == city_id)
        if ev.is_empty():
            continue
        lo, hi = as_date(ev["date"].min()), as_date(ev["date"].max())

        def add(
            source: str,
            dates: pl.Series,
            note: str = "",
            lo: dt.date = lo,
            hi: dt.date = hi,
            city_id: str = city_id,
        ) -> None:
            ds = set(dates.drop_nulls().unique().to_list())
            in_range = [d for d in ds if lo <= d <= hi]
            rows.append(
                {
                    "city": city_id,
                    "source": source,
                    "first_date": str(min(ds)) if ds else "",
                    "last_date": str(max(ds)) if ds else "",
                    "days_in_market_range": len(in_range),
                    "missing_pct": _missing_pct(ds, lo, hi),
                    "note": note,
                }
            )

        add("kalshi events", ev["date"])
        add(
            "kalshi exhaustive ladders",
            ev.filter(pl.col("exhaustive"))["date"],
            "6-bucket ladders; earlier events are single threshold markets",
        )
        mk = markets.filter(pl.col("city") == city_id)
        with_px = prices.join(mk.select("market_ticker", "date"), on="market_ticker")
        add(
            "kalshi hourly bid/ask candles",
            with_px.filter(pl.col("interval_min") == cfg.kalshi.candle_interval_minutes)["date"],
        )
        add(
            "kalshi 1-min bid/ask candles",
            with_px.filter(pl.col("interval_min") == cfg.kalshi.fine_candle_interval_minutes)[
                "date"
            ],
            f"ingested from {cfg.kalshi.fine_candles_from}",
        )
        lb = labels.filter(pl.col("city") == city_id)
        add(
            "label: kalshi result",
            lb.filter(
                pl.col("kalshi_lower_f").is_not_null() | pl.col("kalshi_upper_f").is_not_null()
            )["date"],
        )
        add("label: kalshi expiration_value", lb.drop_nulls("tmax_f_kalshi")["date"])
        add("label: NWS CLI (IEM)", lb.drop_nulls("tmax_f_cli")["date"])
        add("label: integer tmax_f", lb.drop_nulls("tmax_f")["date"])
        fc = forecasts.filter(pl.col("city") == city_id)
        for model in sorted(fc["model"].unique().to_list()):
            add(f"forecast: {model} (IEM)", fc.filter(pl.col("model") == model)["valid_date"])
        hr = hourly.filter(pl.col("city") == city_id).with_columns(
            d=(pl.col("valid_ts") + pl.duration(hours=city.lst_utc_offset_hours)).dt.date()
        )
        for model in sorted(hr["model"].unique().to_list()):
            add(
                f"forecast: {model} (Open-Meteo previous runs)",
                hr.filter((pl.col("model") == model) & (pl.col("offset_days") == 1))["d"],
            )
        ob = obs.filter(pl.col("city") == city_id).with_columns(
            d=(pl.col("ts") + pl.duration(hours=city.lst_utc_offset_hours)).dt.date()
        )
        add("obs: METAR temperature", ob.filter(pl.col("kind") == "temp")["d"])
        add("obs: 6-hour max group", ob.filter(pl.col("kind") == "max6h")["d"])
        rows.append(
            {
                "city": city_id,
                "source": "forecast: Open-Meteo ensemble API",
                "first_date": "last ~92 days only",
                "last_date": "",
                "days_in_market_range": 0,
                "missing_pct": float("nan"),
                "note": "no archive; unusable for backtest",
            }
        )
    out = pl.DataFrame(rows)
    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    out.write_csv(tables / "coverage.csv")
    return out


def label_report(cfg: Config) -> dict[str, Any]:
    """Kalshi-vs-CLI disagreement rate, with every disagreement logged with its reason."""
    labels = read_table(cfg, "labels")
    tables = cfg.path("tables")
    tables.mkdir(parents=True, exist_ok=True)
    checked = labels.filter(pl.col("agree").is_not_null())
    bad = checked.filter(~pl.col("agree")).sort("date")
    bad.select(
        "city",
        "date",
        "event_ticker",
        "kalshi_lower_f",
        "kalshi_upper_f",
        "tmax_f_kalshi",
        "tmax_f_cli",
        "cli_report_type",
        "cli_issued_at",
        "settlement_source",
        "reason",
    ).write_csv(tables / "label_disagreements.csv")
    by_src = (
        checked.group_by("city", "settlement_source")
        .agg(events=pl.len(), disagreements=(~pl.col("agree")).sum())
        .with_columns(rate_pct=(100 * pl.col("disagreements") / pl.col("events")).round(2))
        .sort("city", "settlement_source")
    )
    by_src.write_csv(tables / "label_agreement_by_source.csv")
    excluded = labels.filter(pl.col("agree").is_null())
    summary = {
        "events": labels.height,
        "cross_checked": checked.height,
        "disagreements": bad.height,
        "disagreement_rate_pct": round(100 * bad.height / max(checked.height, 1), 3),
        "not_cross_checked": excluded.height,
        "not_cross_checked_reasons": dict(
            excluded.group_by("reason").len().sort("reason").iter_rows()
        ),
        "disagreement_reasons": dict(bad.group_by("reason").len().sort("reason").iter_rows()),
        "with_integer_label": labels.drop_nulls("tmax_f").height,
        "by_source": by_src.to_dicts(),
    }
    (tables / "label_report.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return summary
