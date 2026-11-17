"""Live paper trading. **Never places orders**: it only reads public market data and logs
the orders the frozen strategy *would* have sent at the then-current ask.

At each configured decision time the trader:

1. pulls the newest forecasts and observations (same fetchers and latencies as the backtest);
2. refits the frozen model on the trailing window using NWS CLI highs as labels (the label
   source that agreed with Kalshi's settlement on every cross-checked day in the TWC era);
3. computes bucket probabilities for all open events through the point-in-time layer;
4. snapshots live order books and sizes hypothetical orders with the backtest's Kelly rule,
   capped by the depth displayed at the best ask;
5. appends orders and book snapshots to Parquet logs (one new file per run: append-only) and
   writes a human-readable daily summary.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl

from kwe.backtest.engine import BtParams, snapshot_candidates
from kwe.backtest.sizing import kelly_event
from kwe.config import City, Config
from kwe.data.point_in_time import PointInTime
from kwe.eval.encompassing import blend
from kwe.features import build_features
from kwe.ingest import asos, mos, nws_cli, openmeteo
from kwe.ingest.kalshi import KalshiClient, market_row
from kwe.log import get_logger
from kwe.markets.buckets import Bucket as _Bucket
from kwe.markets.buckets import BucketParseError, is_exhaustive
from kwe.markets.fees import FeeSchedule, taker_fee
from kwe.markets.implied_probs import mid_price
from kwe.models.pmf import Pmf

log = get_logger(__name__)
DECISION_WINDOW_MIN = 25  # a run counts as "at" a decision time within this many minutes
WARMUP_DAYS = 60

TS = pl.Datetime("us", "UTC")
ORDER_SCHEMA: dict[str, Any] = {
    "run_ts": TS,
    "city": pl.String,
    "date": pl.Date,
    "decision_id": pl.String,
    "event_ticker": pl.String,
    "market_ticker": pl.String,
    "side": pl.String,
    "qty": pl.Float64,
    "qty_desired": pl.Float64,
    "price": pl.Float64,
    "fee": pl.Float64,
    "p_model": pl.Float64,
    "p_signal": pl.Float64,
    "edge": pl.Float64,
    "displayed_depth": pl.Float64,
    "signal": pl.String,
    "minutes_late": pl.Float64,
}
BOOK_SCHEMA: dict[str, Any] = {
    "run_ts": TS,
    "event_ticker": pl.String,
    "market_ticker": pl.String,
    "lower_f": pl.Int32,
    "upper_f": pl.Int32,
    "yes_bid": pl.Float64,
    "yes_ask": pl.Float64,
    "yes_bid_size": pl.Float64,
    "yes_ask_size": pl.Float64,
    "p_model": pl.Float64,
    "p_signal": pl.Float64,
    "decision_id": pl.String,
    "minutes_late": pl.Float64,
}


def best_levels(book: dict[str, Any]) -> dict[str, float | None]:
    """Best YES bid/ask with displayed size from an order book of resting YES and NO bids.

    The book lists bids only. The best YES ask is ``1 - best NO bid`` and its size is the
    size of that NO bid level (and symmetrically for the NO ask).
    """

    def top(levels: list[list[Any]] | None) -> tuple[float | None, float]:
        if not levels:
            return None, 0.0
        price, size = max(((float(p), float(s)) for p, s in levels), key=lambda x: x[0])
        return price, size

    yes_p, yes_s = top(book.get("yes_dollars") or book.get("yes"))
    no_p, no_s = top(book.get("no_dollars") or book.get("no"))
    return {
        "yes_bid": yes_p,
        "yes_bid_size": yes_s,
        "yes_ask": None if no_p is None else round(1.0 - no_p, 4),
        "yes_ask_size": no_s,
    }


def current_decision(
    cfg: Config, city: City, date: dt.date, now: dt.datetime, *, force: bool
) -> str | None:
    """Decision id whose scheduled time matches ``now`` (or the latest past one if forced)."""
    best: tuple[dt.datetime, str] | None = None
    for d in cfg.decision_times:
        ts = d.timestamp(date, city.tz)
        if abs((now - ts).total_seconds()) <= DECISION_WINDOW_MIN * 60:
            return d.id
        if ts <= now and (best is None or ts > best[0]):
            best = (ts, d.id)
    return best[1] if force and best else None


def pending_decision(
    cfg: Config,
    city: City,
    date: dt.date,
    now: dt.datetime,
    *,
    event_ticker: str,
    done: set[tuple[str, str]],
) -> tuple[str, float] | None:
    """Decision time this run should record for an event, with how late the run is.

    Schedulers are not punctual (GitHub's cron fires hours late), so a run is assigned to
    the most recent decision time that has passed (or is at most ``DECISION_WINDOW_MIN``
    ahead), provided nothing has been recorded for that event and decision time yet. The
    delay in minutes is logged with every row so on-time and late runs can be separated.
    Each decision time is recorded at most once; older missed ones are not back-filled.
    """
    window = dt.timedelta(minutes=DECISION_WINDOW_MIN)
    past = [(d.timestamp(date, city.tz), d.id) for d in cfg.decision_times]
    past = [(ts, did) for ts, did in past if ts <= now + window]
    if not past:
        return None
    ts, did = max(past)
    if (event_ticker, did) in done:
        return None
    return did, max(0.0, (now - ts).total_seconds() / 60.0)


def recorded_decisions(cfg: Config) -> set[tuple[str, str]]:
    """(event, decision time) pairs already present in the append-only book logs."""
    files = sorted((cfg.path("paper") / "books").glob("*.parquet"))
    frames = [pl.read_parquet(f, columns=["event_ticker", "decision_id"]) for f in files]
    frames = [f for f in frames if f.height]
    if not frames:
        return set()
    return set(pl.concat(frames).unique().iter_rows())


def live_point_in_time(cfg: Config, city_id: str, city: City, now: dt.datetime) -> PointInTime:
    """Fresh point-in-time tables for one city (trailing training window + today)."""
    start = now.date() - dt.timedelta(days=cfg.models.emos.train_days + WARMUP_DAYS)
    end = now.date() + dt.timedelta(days=2)
    forecasts = mos.fetch_mos(cfg, city_id, city, start, end)
    hourly = openmeteo.fetch_previous_runs(cfg, city_id, city, start, end)
    obs = asos.fetch_obs(cfg, city_id, city, start, end)
    cli = nws_cli.fetch_cli(cfg, city, start, end)
    labels = cli.select(
        city=pl.lit(city_id),
        date="date",
        tmax_f=pl.col("tmax_f_cli").cast(pl.Int32),
        known_at=pl.col("cli_issued_at"),
        kalshi_lower_f=pl.lit(None, pl.Int32),
        kalshi_upper_f=pl.lit(None, pl.Int32),
        settlement_source=pl.lit("CLI"),
    ).filter(pl.col("known_at") <= now)
    empty_prices = pl.DataFrame(
        schema={
            "market_ticker": pl.String,
            "ts": TS,
            "interval_min": pl.Int32,
            "yes_bid": pl.Float64,
            "yes_ask": pl.Float64,
            "last": pl.Float64,
            "volume": pl.Float64,
            "open_interest": pl.Float64,
            "source": pl.String,
        }
    )
    return PointInTime(cfg, forecasts, hourly, obs, empty_prices, labels)


def history_grid(cfg: Config, city_id: str, city: City, pit: PointInTime) -> pl.DataFrame:
    rows = []
    for d in pit.labels["date"].to_list():
        for t in cfg.decision_times:
            rows.append(
                {
                    "city": city_id,
                    "date": d,
                    "decision_id": t.id,
                    "decision_ts": t.timestamp(d, city.tz),
                    "event_ticker": "",
                }
            )
    return pl.DataFrame(
        rows,
        schema={
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": TS,
            "event_ticker": pl.String,
        },
    )


LIVE_VARIANT_FILE = "live_variant.json"


def live_config(cfg: Config) -> Config:
    """Config the live tools (paper trader, watch page) should run.

    If ``<tables>/live_variant.json`` names a variant config that was adopted for live use
    (DECISIONS D-031), that config is returned with ``cfg``'s paper-log directory, so the
    paper record stays in one place. Otherwise ``cfg`` is returned unchanged. Backtests and
    the holdout never call this.
    """
    from kwe.config import load_config

    pointer = cfg.path("tables") / LIVE_VARIANT_FILE
    if not pointer.exists():
        return cfg
    variant = load_config(json.loads(pointer.read_text())["config"])
    return variant.model_copy(
        update={
            "paths": variant.paths.model_copy(update={"paper": cfg.paths.paper}),
            "cities": cfg.cities,
        }
    )


@dataclass
class Strategy:
    """The frozen strategy as the paper trader applies it."""

    signal: str
    model_name: str
    blend_params: dict[str, list[float]]
    params: BtParams
    fees: Any

    @classmethod
    def load(cls, cfg: Config) -> Strategy:
        from kwe.pipeline_analysis import fee_schedule, frozen_path

        frozen = json.loads(frozen_path(cfg).read_text())
        signal: str = frozen["signal"]
        return cls(
            signal=signal,
            model_name=signal.removeprefix("blend_"),
            blend_params=frozen.get("blend_params", {}),
            params=BtParams.from_config(
                cfg, f"paper|{signal}", edge_threshold=frozen["edge_threshold"]
            ),
            fees=fee_schedule(cfg),
        )


@dataclass
class EventForecast:
    """Model-side state of one open event: its buckets and the model's probability of each."""

    city_id: str
    event_ticker: str
    date: dt.date
    decision_id: str
    rows: list[dict[str, Any]]
    p_model: list[float]
    asof: dt.datetime
    pmf_mean: float
    pmf_std: float
    obs_max: float | None = None
    minutes_late: float = 0.0
    inputs: dict[str, Any] = field(default_factory=dict)
    pmf: Pmf | None = None


def predict_pmfs(
    cfg: Config,
    city_id: str,
    city: City,
    strat: Strategy,
    now: dt.datetime,
    items: list[tuple[str, dt.date, str]],
) -> tuple[dict[str, tuple[Pmf, dict[str, Any]]], list[str]]:
    """Refit the frozen model recipe on one station's trailing history and forecast each item.

    ``items`` are (key, event date, decision id). Returns {key: (pmf, feature row)} and notes.
    Any station with NWS climate reports, MOS and ASOS data works (Kalshi or Polymarket).
    """
    from kwe.features import add_ensemble_stats, add_recent_bias
    from kwe.pipeline_research import model_factories

    out: dict[str, tuple[Pmf, dict[str, Any]]] = {}
    notes: list[str] = []
    pit = live_point_in_time(cfg, city_id, city, now)
    hist = build_features(cfg, pit, city_id, city, history_grid(cfg, city_id, city, pit))
    model = model_factories(cfg)[strat.model_name]()
    model.fit(hist.filter(pl.col("tmax_f").is_not_null() & (pl.col("known_at") <= now)))
    for event_ticker, date, did in items:
        grid = pl.DataFrame(
            {
                "city": [city_id],
                "date": [date],
                "decision_id": [did],
                "decision_ts": [now],
                "event_ticker": [event_ticker],
            },
            schema={
                "city": pl.String,
                "date": pl.Date,
                "decision_id": pl.String,
                "decision_ts": TS,
                "event_ticker": pl.String,
            },
        )
        feats = pl.concat(
            [hist, build_features(cfg, pit, city_id, city, grid)], how="diagonal_relaxed"
        )
        # Recompute as-of bias/ensemble stats with history present, then take today's row.
        base_cols = [c for c in feats.columns if not c.startswith(("bias_", "ens_"))]
        feats = add_ensemble_stats(cfg, add_recent_bias(cfg, feats.select(base_cols)))
        row = feats.filter((pl.col("date") == date) & (pl.col("decision_ts") == now)).row(
            0, named=True
        )
        pmf: Pmf | None = model.predict_pmf(row, now)
        if pmf is None:
            notes.append(f"{event_ticker}: model inputs unavailable")
            continue
        out[event_ticker] = (pmf, row)
    return out, notes


def forecast_open_events(
    cfg: Config,
    client: KalshiClient,
    strat: Strategy,
    now: dt.datetime,
    *,
    force: bool,
    done: set[tuple[str, str]] | None = None,
) -> tuple[list[EventForecast], list[str]]:
    """Refit the frozen model per city and price every open event's buckets as of ``now``.

    With ``done`` (the paper trader), each event is assigned its pending decision time and
    skipped if that one is already recorded. Without it (the watch page, ``force``), the
    latest past decision time is used.
    """
    out: list[EventForecast] = []
    notes: list[str] = []
    for city_id, city in cfg.cities.items():
        open_events = [e for s in city.series for e in client.open_events(s)]
        todo = []
        for ev in open_events:
            try:
                rows = [
                    market_row(m, city_id, "live")
                    for m in ev.get("markets", [])
                    if m.get("status") == "active"
                ]
            except BucketParseError as exc:
                notes.append(f"{ev['event_ticker']}: skipped ({exc})")
                continue
            if not rows:
                continue
            late = 0.0
            if done is not None and not force:
                pend = pending_decision(
                    cfg, city, rows[0]["date"], now, event_ticker=ev["event_ticker"], done=done
                )
                if pend is None:
                    continue
                did, late = pend
            else:
                forced = current_decision(cfg, city, rows[0]["date"], now, force=force)
                if forced is None:
                    continue
                did = forced
                at = next(d for d in cfg.decision_times if d.id == did).timestamp(
                    rows[0]["date"], city.tz
                )
                late = max(0.0, (now - at).total_seconds() / 60.0)
            todo.append((ev["event_ticker"], rows, did, late))
        if not todo:
            notes.append(f"{city_id}: no open event with an unrecorded decision time")
            continue
        preds, pnotes = predict_pmfs(
            cfg, city_id, city, strat, now, [(t[0], t[1][0]["date"], t[2]) for t in todo]
        )
        notes += pnotes
        for event_ticker, rows, did, late in todo:
            date = rows[0]["date"]
            if event_ticker not in preds:
                continue
            pmf, row = preds[event_ticker]
            buckets = [_Bucket(r["lower_f"], r["upper_f"], r["strike_type"]) for r in rows]
            if not is_exhaustive(buckets):
                notes.append(f"{event_ticker}: ladder not exhaustive, skipped")
                continue
            out.append(
                EventForecast(
                    city_id=city_id,
                    event_ticker=event_ticker,
                    date=date,
                    decision_id=did,
                    rows=rows,
                    p_model=[pmf.prob(r["lower_f"], r["upper_f"]) for r in rows],
                    asof=now,
                    pmf_mean=float(pmf.mean()),
                    pmf_std=float(pmf.std()),
                    obs_max=row.get("obs_max"),
                    minutes_late=late,
                    inputs={k: row.get(k) for k in ("ens_mean", "ens_n", "obs_last", "obs_n")},
                    pmf=pmf,
                )
            )
    return out, notes


def price_event(
    cfg: Config,
    client: KalshiClient | None,
    strat: Strategy,
    ef: EventForecast,
    now: dt.datetime,
    *,
    levels: list[dict[str, float | None]] | None = None,
    fees: FeeSchedule | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Snapshot the live books of one event and size the orders the strategy would send.

    ``levels`` (best bid/ask and sizes per row) and ``fees`` replace Kalshi's order books and
    fee schedule for another venue (Polymarket). Returns (book rows, hypothetical orders,
    notes). Nothing is ever sent to any exchange.
    """
    signal, params = strat.signal, strat.params
    fees = fees or strat.fees
    event_ticker, did = ef.event_ticker, ef.decision_id
    floor = cfg.models.prob_floor
    books: list[dict[str, Any]] = []
    orders: list[dict[str, Any]] = []
    notes: list[str] = []
    snap = []
    for i, (r, pm) in enumerate(zip(ef.rows, ef.p_model, strict=True)):
        if levels is not None:
            lv = levels[i]
        else:
            assert client is not None
            lv = best_levels(client.orderbook(r["market_ticker"]))
        snap.append({**r, **lv, "decision_ts": now, "decision_id": did, "p_model": pm})
    # Same market-forecast rule as the backtest: an absent bid is a bid of zero; every
    # bucket needs a usable quote no wider than the configured maximum spread.
    max_spread = cfg.evaluation.max_spread_for_implied
    mids: list[float | None] = []
    for s in snap:
        bid = s["yes_bid"] if s["yes_bid"] is not None else 0.0
        m = mid_price(bid, s["yes_ask"])
        wide = s["yes_ask"] is None or s["yes_ask"] - bid > max_spread
        mids.append(None if wide else m)
    p_signal = np.array([s["p_model"] for s in snap])
    tradable = True
    if signal.startswith("blend_"):
        if did not in strat.blend_params:
            notes.append(f"{event_ticker}: no blend coefficients for {did}")
            tradable = False
        elif any(m is None for m in mids):
            notes.append(
                f"{event_ticker}: no market forecast (a bucket has no quote within "
                f"{max_spread:.2f}); book logged, no orders"
            )
            tradable = False
        else:
            mk = np.array(mids, dtype=np.float64)
            p_signal = blend(p_signal, mk / mk.sum(), strat.blend_params[did], floor)
            p_signal = p_signal / p_signal.sum()
    for s, p in zip(snap, p_signal, strict=True):
        s["p_signal"] = float(p)
        s["exhaustive"] = True
        s["yes_bid"] = s["yes_bid"] if s["yes_bid"] is not None else 0.0
        s["yes_ask"] = s["yes_ask"] if s["yes_ask"] is not None else 1.0
        books.append(
            {
                "run_ts": now,
                "event_ticker": event_ticker,
                "market_ticker": s["market_ticker"],
                "lower_f": s["lower_f"],
                "upper_f": s["upper_f"],
                "yes_bid": s["yes_bid"],
                "yes_ask": s["yes_ask"],
                "yes_bid_size": s["yes_bid_size"],
                "yes_ask_size": s["yes_ask_size"],
                "p_model": s["p_model"],
                "p_signal": s["p_signal"],
                "decision_id": did,
                "minutes_late": ef.minutes_late,
            }
        )
    if not tradable:
        return books, orders, notes
    cands = snapshot_candidates(snap, params, fees, "p_signal")
    if not cands:
        return books, orders, notes
    k = len(snap)
    payoff = np.zeros((len(cands), k))
    for j, c in enumerate(cands):
        if c["side"] == "yes":
            payoff[j, c["i"]] = 1.0
        else:
            payoff[j, :] = 1.0
            payoff[j, c["i"]] = 0.0
    cost = np.array([c["cost"] for c in cands])
    qty = kelly_event(p_signal, payoff, cost) * params.kelly_fraction * params.bankroll
    spend = float(qty @ cost)
    cap = params.max_event_fraction * params.bankroll
    if spend > cap:
        qty = qty * cap / spend
    for j, c in enumerate(cands):
        s = snap[c["i"]]
        depth = s["yes_ask_size"] if c["side"] == "yes" else s["yes_bid_size"]
        desired = float(np.floor(qty[j]))
        filled = float(np.floor(min(desired, depth)))
        if filled < 1:
            continue
        rule = fees.rule(event_ticker.rsplit("-", 1)[0], now)
        fee = taker_fee(
            c["price"],
            filled,
            multiplier=rule.multiplier,
            coefficient=fees.coefficient,
            balance_precision=fees.balance_precision,
        )
        orders.append(
            {
                "run_ts": now,
                "city": ef.city_id,
                "date": ef.date,
                "decision_id": did,
                "event_ticker": event_ticker,
                "market_ticker": s["market_ticker"],
                "side": c["side"],
                "qty": filled,
                "qty_desired": desired,
                "price": c["price"],
                "fee": fee,
                "p_model": s["p_model"] if c["side"] == "yes" else 1 - s["p_model"],
                "p_signal": c["p_side"],
                "edge": c["p_side"] - c["price"] - fee / filled,
                "displayed_depth": depth,
                "signal": signal,
                "minutes_late": ef.minutes_late,
            }
        )
    return books, orders, notes


def run(cfg: Config, *, force: bool = False, now: dt.datetime | None = None) -> dict[str, Any]:
    cfg = live_config(cfg)
    now = now or dt.datetime.now(dt.UTC)
    strat = Strategy.load(cfg)
    client = KalshiClient(cfg)
    orders: list[dict[str, Any]] = []
    books: list[dict[str, Any]] = []
    forecasts, notes = forecast_open_events(
        cfg, client, strat, now, force=force, done=recorded_decisions(cfg)
    )
    for ef in forecasts:
        b, o, n = price_event(cfg, client, strat, ef, now)
        books += b
        orders += o
        notes += n
    client.http.close()
    return write_logs(cfg, now, orders, books, notes)


def write_logs(
    cfg: Config,
    now: dt.datetime,
    orders: list[dict[str, Any]],
    books: list[dict[str, Any]],
    notes: list[str],
) -> dict[str, Any]:
    root = cfg.path("paper")
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    for name, rows, schema in (("orders", orders, ORDER_SCHEMA), ("books", books, BOOK_SCHEMA)):
        d = root / name
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{stamp}.parquet"
        if path.exists():
            raise FileExistsError(f"{path} exists: paper logs are append-only")
        pl.DataFrame(rows, schema=schema).write_parquet(path)
    summary = root / "summary" / f"{now:%Y-%m-%d}.md"
    summary.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"\n## Run {now:%Y-%m-%d %H:%M} UTC\n",
        f"- events snapshotted: {len({b['event_ticker'] for b in books})}",
        f"- hypothetical orders: {len(orders)}",
    ]
    for o in orders:
        lines.append(
            f"  - BUY {o['side'].upper()} {o['qty']:.0f} x {o['market_ticker']} @ "
            f"{o['price']:.2f} (fee ${o['fee']:.2f}, signal p={o['p_signal']:.3f}, "
            f"edge {o['edge']:+.3f}, depth {o['displayed_depth']:.0f}, "
            f"{o['decision_id']}, {o.get('minutes_late') or 0:.0f} min late)"
        )
    lines += [f"- note: {n}" for n in notes]
    with summary.open("a") as f:
        if summary.stat().st_size == 0:
            f.write(f"# Paper trading summary {now:%Y-%m-%d}\n\nNo real orders are ever placed.\n")
        f.write("\n".join(lines) + "\n")
    return {"run_ts": now.isoformat(), "orders": len(orders), "books": len(books), "notes": notes}
