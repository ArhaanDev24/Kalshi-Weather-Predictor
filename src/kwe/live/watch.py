"""Live watch: a local web page showing the frozen strategy against live order books.

**Read-only.** Like the paper trader, this never places an order: it reads public market
data, prices every open event with the frozen model, and shows the orders the strategy
*would* send, each turned into a buy ticket sized to the user's own budget
(:mod:`kwe.live.account`). The user places any order by hand on kalshi.com and records the
fill in a local journal (``data/live/``), which tracks positions, P&L and sell/hold advice
and settles them from Kalshi's public results. Nothing here is written to the append-only
paper logs: those are produced only by ``kwe paper-trade`` at the configured decision times.

Two refresh cycles run in one background thread:

* the model cycle (minutes): refetch forecasts/observations, refit, price each event's buckets;
* the book cycle (seconds): re-read every bucket's order book and re-evaluate the strategy.

Between decision times the page uses the blend coefficients of the latest past decision time,
which is outside the backtested protocol; the page says so.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from kwe.config import Config
from kwe.ingest.kalshi import KalshiClient
from kwe.live.account import LIVE_DIR, Account, size_ticket
from kwe.live.paper_trader import (
    EventForecast,
    Strategy,
    forecast_open_events,
    live_config,
    price_event,
)
from kwe.live.polymarket_live import PolymarketLive, is_polymarket
from kwe.live.polymarket_live import fee_schedule as polymarket_fees
from kwe.log import get_logger
from kwe.markets.fees import FeeSchedule, fee_per_contract_approx

log = get_logger(__name__)
PAGE = Path(__file__).with_name("sim.html")
LOG_LINES = 200


def with_cities(cfg: Config, cities: str) -> Config:
    """``cfg`` restricted or extended to the requested city ids.

    Ids not in ``cfg`` are taken from ``config.cities.yaml`` (the replication cities). All
    cities are priced with the frozen strategy of ``cfg`` (NYC's), exactly as in ``kwe
    replicate``; nothing else about ``cfg`` changes.
    """
    from kwe.config import ROOT, load_config

    pool = dict(cfg.cities)
    extra = ROOT / "config.cities.yaml"
    if extra.exists():
        for k, v in load_config(str(extra)).cities.items():
            pool.setdefault(k, v)
    wanted = list(pool) if cities.strip().lower() == "all" else [c for c in cities.split(",") if c]
    unknown = [c for c in wanted if c not in pool]
    if unknown or not wanted:
        raise ValueError(f"unknown city id(s) {unknown}; available: {sorted(pool)}")
    return cfg.model_copy(update={"cities": {c: pool[c] for c in wanted}})


def bucket_label(lower: int | None, upper: int | None) -> str:
    if lower is None and upper is not None:
        return f"<={upper}"
    if upper is None and lower is not None:
        return f">={lower}"
    return f"{lower}-{upper}"


def net_edge(p_side: float, price: float, multiplier: float, coefficient: float) -> float | None:
    """Probability minus price minus the approximate taker fee; None if the side has no quote."""
    if not 0.0 < price < 1.0:
        return None
    fee = fee_per_contract_approx(price, multiplier=multiplier, coefficient=coefficient)
    return round(p_side - price - fee, 4)


TRACK_RECORD = (
    Path(__file__).resolve().parents[3] / "reports" / "tables" / "win_rate_by_confidence.json"
)


def load_track_record(path: Path = TRACK_RECORD) -> dict[str, Any] | None:
    try:
        out: dict[str, Any] = json.loads(path.read_text())
        return out
    except (OSError, ValueError):
        return None


def load_polymarket_record(path: Path | None = None) -> dict[str, Any] | None:
    """The frozen strategy's Polymarket backtest (D-035), if `kwe polymarket` has been run."""
    from kwe.config import ROOT

    p = path or ROOT / "reports" / "tables" / "polymarket.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    fz = d.get("frozen_strategy", {}).get("half_spread_0.02", {}).get("blend_gbm")
    ks = d.get("kalshi_same_days")
    if not fz:
        return None
    return {"polymarket": fz, "kalshi_same_days": ks}


def load_polymarket_check() -> dict[str, Any] | None:
    """Headline of the station model's check against Polymarket history (D-036)."""
    from kwe.polymarket_check import load_check

    d = load_check()
    if not d or not d.get("strategy", {}).get("n_trades"):
        return None
    s = d["strategy"]
    return {
        "events": d["events"],
        "period": d["period"],
        "pnl_per_contract": s["pnl_per_contract"],
        "pnl_lo": s["pnl_per_contract_lo"],
        "pnl_hi": s["pnl_per_contract_hi"],
        "n_trades": s["n_trades"],
        "ll_market": d["pooled"]["ll_market"],
        "ll_blend": d["pooled"]["ll_blend"],
        "model": d.get("model", "v1"),
        "by_kind": {
            k: {
                "n_trades": v["n_trades"],
                "pnl": v["pnl_per_contract"],
                "lo": v["pnl_per_contract_lo"],
                "hi": v["pnl_per_contract_hi"],
                "hit": v["hit_rate"],
            }
            for k, v in (d.get("strategy_by_kind") or {}).items()
            if v.get("n_trades")
        },
    }


def band_for(track: dict[str, Any] | None, p: float | None) -> dict[str, Any] | None:
    """The track-record band containing a stated win probability ``p``."""
    if not track or p is None:
        return None
    for b in track["bands"]:
        lo, hi = b["band"]
        if lo <= p < hi or (hi >= 1.0 and p >= lo):
            found: dict[str, Any] = b
            return found
    return None


def bet_economics(
    price: float, fee: float, qty: float, p_win: float, track: dict[str, Any] | None
) -> dict[str, Any]:
    """Win chance, expected value and outcomes of buying ``qty`` contracts at ``price``."""
    fee_pc = fee / qty if qty else 0.0
    return {
        "win_prob": p_win,
        "breakeven_prob": price + fee_pc,
        "ev_per_contract": p_win - price - fee_pc,
        "if_right": (1.0 - price) * qty - fee,
        "if_wrong": -(price * qty + fee),
        "track": band_for(track, p_win),
    }


class Watcher:
    def __init__(
        self,
        cfg: Config,
        *,
        refresh_s: float = 30.0,
        model_refresh_min: float = 15.0,
        client: KalshiClient | None = None,
        account: Account | None = None,
        polymarket: list[str] | None = None,
    ) -> None:
        self.cfg = cfg
        self.poly = (
            PolymarketLive(cfg, polymarket, data_dir=LIVE_DIR) if polymarket is not None else None
        )
        self.refresh_s = refresh_s
        self.model_refresh_s = model_refresh_min * 60.0
        self.strat = Strategy.load(cfg)
        self.track = load_track_record()
        self.account = account or Account()
        self.quotes: dict[str, dict[str, Any]] = {}
        self._last_settle = float("-inf")
        self._pm_asof: dt.datetime | None = None
        self._pm_thread = False  # True once Polymarket runs on its own thread (``loop``)
        self._books_lock = threading.RLock()  # both threads refresh the books
        self.client = client or KalshiClient(cfg)
        self.forecasts: list[EventForecast] = []
        self.model_asof: dt.datetime | None = None
        self.lines: deque[str] = deque(maxlen=LOG_LINES)
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.started = dt.datetime.now(dt.UTC)
        self.state: dict[str, Any] = self._base_state("BOOTING")
        self.say("watcher started; read-only, no orders are ever placed")

    # ------------------------------------------------------------------ helpers
    def say(self, msg: str) -> None:
        self.lines.append(f"{dt.datetime.now(dt.UTC):%H:%M:%S} {msg}")

    def _base_state(self, status: str) -> dict[str, Any]:
        p = self.strat.params
        return {
            "status": status,
            "now": dt.datetime.now(dt.UTC).isoformat(),
            "started": self.started.isoformat(),
            "signal": self.strat.signal
            + (" + nowcast inputs" if self.cfg.experimental.gbm_nowcast_features else ""),
            "edge_threshold": p.edge_threshold,
            "bankroll": p.bankroll,
            "kelly_fraction": p.kelly_fraction,
            "refresh_s": self.refresh_s,
            "model_refresh_s": self.model_refresh_s,
            "model_asof": self.model_asof.isoformat() if self.model_asof else None,
            "books_asof": None,
            "events": [],
            "orders": [],
            "log": list(self.lines),
            "track_record": self.track,
            "polymarket_record": load_polymarket_record(),
            "polymarket_other": [],
            "polymarket_events": None if self.poly is None else 0,
            "polymarket_bets": list(self.cfg.polymarket.bet_kinds),
            "polymarket_check": load_polymarket_check(),
            "polymarket_note": None,
        }

    # ------------------------------------------------------------------ cycles
    def refresh_model(self, now: dt.datetime) -> None:
        """Refit city by city, refreshing the books after each so the page never goes stale."""
        self._publish(status="FITTING MODEL" if not self.forecasts else None)
        for city_id, city in self.cfg.cities.items():
            self.say(f"model: {city.name}: fetching forecasts and observations, refitting ...")
            self._publish()
            one = self.cfg.model_copy(update={"cities": {city_id: city}})
            try:
                forecasts, notes = forecast_open_events(
                    one, self.client, self.strat, now, force=True
                )
            except Exception as exc:  # one city failing must not blank the others
                self.say(f"ERROR: {city.name}: {exc!r}"[:300])
                continue
            self.forecasts = [f for f in self.forecasts if f.city_id != city_id] + forecasts
            self.model_asof = self.model_asof or now  # shown as soon as one city is priced
            for n in notes:
                self.say(f"note: {n}")
            self.say(f"model: {city.name}: priced {len(forecasts)} open event(s)")
            if len(self.cfg.cities) > 1:
                self.refresh_books(dt.datetime.now(dt.UTC))
        if self.poly is not None and not self._pm_thread:
            self.refresh_polymarket(now)
        self.model_asof = now

    def refresh_polymarket(self, now: dt.datetime) -> None:
        """Re-list Polymarket and refit its stations if stale (independent of Kalshi)."""
        assert self.poly is not None
        stale = self._pm_asof is None or (now - self._pm_asof).total_seconds() >= (
            self.cfg.polymarket.model_refresh_min * 60.0
        )
        if not stale:
            return
        self._pm_asof = now
        self.poly.refresh_model(
            self.strat,
            now,
            self.say,
            on_city=lambda: self.refresh_books(dt.datetime.now(dt.UTC)),
            on_listed=lambda: self._publish(
                polymarket_events=len(self.poly.events) if self.poly else 0,
                polymarket_other=self.poly.other if self.poly else [],
            ),
        )

    def poly_loop(self) -> None:
        """Polymarket's own cycle, so its markets appear without waiting for Kalshi."""
        while not self.stop.is_set():
            try:
                self.refresh_polymarket(dt.datetime.now(dt.UTC))
            except Exception as exc:
                log.warning("watch.poly_error", error=repr(exc))
                self.say(f"ERROR: Polymarket: {exc!r}"[:300])
            self.stop.wait(30.0)

    def _event_view(
        self,
        ef: EventForecast,
        books: list[dict[str, Any]],
        orders: list[dict[str, Any]],
        notes: list[str],
        fees: FeeSchedule,
        now: dt.datetime,
        **extra: Any,
    ) -> dict[str, Any]:
        mult = fees.rule(ef.event_ticker.rsplit("-", 1)[0], now).multiplier
        wanted = {(o["market_ticker"], o["side"]): o for o in orders}
        mid_sum = sum((b["yes_bid"] + b["yes_ask"]) / 2 for b in books) or 1.0
        buckets = []
        for b in books:
            ask, bid = b["yes_ask"], b["yes_bid"]
            action = None
            rec = None
            for side in ("yes", "no"):
                o = wanted.get((b["market_ticker"], side))
                if o:
                    action = f"BUY {side.upper()} {o['qty']:.0f} @ {o['price']:.2f}"
                    rec = {
                        "side": side,
                        "qty": o["qty"],
                        "price": o["price"],
                        "win_prob": o["p_signal"],
                        "edge": o["edge"],
                    }
            buckets.append(
                {
                    "label": b.get("label") or bucket_label(b["lower_f"], b["upper_f"]),
                    "ticker": b["market_ticker"],
                    "bid": bid,
                    "ask": ask,
                    "bid_size": b["yes_bid_size"],
                    "ask_size": b["yes_ask_size"],
                    "p_market": round((bid + ask) / 2 / mid_sum, 4),
                    "p_model": round(b["p_model"], 4),
                    "p_signal": round(b["p_signal"], 4),
                    "edge_yes": net_edge(b["p_signal"], ask, mult, fees.coefficient),
                    "edge_no": net_edge(1.0 - b["p_signal"], 1.0 - bid, mult, fees.coefficient),
                    "action": action,
                    "rec": rec,
                }
            )
        return {
            "venue": "kalshi",
            "event_ticker": ef.event_ticker,
            "city": self.cfg.cities[ef.city_id].name if ef.city_id in self.cfg.cities else "",
            "date": ef.date.isoformat(),
            "decision_id": ef.decision_id,
            "pmf_mean": round(ef.pmf_mean, 1),
            "pmf_std": round(ef.pmf_std, 1),
            "obs_max": ef.obs_max,
            "guidance_mean": ef.inputs.get("ens_mean"),
            "guidance_n": ef.inputs.get("ens_n"),
            "notes": notes,
            "buckets": buckets,
        } | extra

    def refresh_books(self, now: dt.datetime) -> None:
        with self._books_lock:
            self._refresh_books(now)

    def _refresh_books(self, now: dt.datetime) -> None:
        events: list[dict[str, Any]] = []
        all_books: list[dict[str, Any]] = []
        all_orders: list[dict[str, Any]] = []
        fees = self.strat.fees
        for ef in self.forecasts:
            books, orders, notes = price_event(self.cfg, self.client, self.strat, ef, now)
            for o in orders:
                o["venue"] = "kalshi"
            all_books += books
            all_orders += orders
            events.append(self._event_view(ef, books, orders, notes, fees, now))
        if self.poly is not None:
            try:
                priced, orders, notes = self.poly.price(self.strat, now)
            except Exception as exc:
                self.say(f"ERROR: Polymarket books: {exc!r}"[:300])
                priced, orders, notes = [], [], []
            all_orders += orders
            for ef, books in priced:
                all_books += books
                meta = self.poly.meta.get(ef.event_ticker, {})
                mine = [o for o in orders if o["event_ticker"] == ef.event_ticker]
                ev_notes = [n for n in notes if n.startswith(ef.event_ticker)]
                events.append(
                    self._event_view(
                        ef,
                        books,
                        mine,
                        ev_notes,
                        polymarket_fees(self.cfg, bool(meta.get("fees_enabled", True))),
                        now,
                        venue="polymarket",
                        city=meta.get("city", ""),
                        station=meta.get("station"),
                        station_name=meta.get("station_name"),
                        kind=meta.get("kind"),
                        unit=meta.get("unit"),
                        model=meta.get("model"),
                        track=meta.get("track"),
                        url=f"https://polymarket.com/event/{meta.get('slug', '')}",
                    )
                )
        if self.poly is not None:
            self._publish(
                polymarket_other=self.poly.other,
                polymarket_note=self.poly.forecast_note,
                polymarket_events=len(self.poly.events),
            )
        self.quotes = {b["market_ticker"]: b for b in all_books}
        self._publish(
            status="LIVE",
            events=events,
            orders=[
                {
                    **{
                        k: (v.isoformat() if isinstance(v, dt.date | dt.datetime) else v)
                        for k, v in o.items()
                    },
                    **bet_economics(o["price"], o["fee"], o["qty"], o["p_signal"], self.track),
                    "model_prob": o["p_model"],
                }
                for o in all_orders
            ],
            books_asof=now.isoformat(),
        )

    def _publish(self, status: str | None = None, **fields: Any) -> None:
        with self.lock:
            st = self.state
            if status:
                st["status"] = status
            st.update(fields)
            st["model_asof"] = self.model_asof.isoformat() if self.model_asof else None
            st["log"] = list(self.lines)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            out = dict(self.state)
            quotes = dict(self.quotes)
        out["now"] = dt.datetime.now(dt.UTC).isoformat()
        acct = self.account
        spent = acct.spent_today()
        pm_cash = acct.polymarket_cash()
        out["tickets"] = [
            size_ticket(o, acct.settings, spent, pm_cash) for o in out.get("orders", [])
        ]
        out["account"] = acct.summary(quotes, self.strat.params.edge_threshold)
        return out

    def settle_journal(self) -> None:
        """Record Kalshi's result for every journal market that has settled (every 10 min)."""
        if time.monotonic() - self._last_settle < 600:
            return
        self._last_settle = time.monotonic()
        from kwe.live.paper_report import market_result

        for ticker in self.account.unsettled_tickers():
            try:
                if is_polymarket(ticker):
                    res = self.poly.result(ticker) if self.poly is not None else None
                else:
                    res = market_result(self.client, ticker)
            except Exception as exc:
                self.say(f"settle: {ticker}: {exc!r}"[:200])
                continue
            if res is not None:
                self.account.record_result(ticker, res)
                self.say(f"settled: {ticker} resolved {res.upper()}")

    def tick(self, now: dt.datetime | None = None) -> None:
        """One iteration: refresh the model if it is stale, then the books."""
        now = now or dt.datetime.now(dt.UTC)
        stale = (
            self.model_asof is None
            or (now - self.model_asof).total_seconds() >= self.model_refresh_s
        )
        if stale:
            self.refresh_model(now)
        self.refresh_books(dt.datetime.now(dt.UTC) if stale else now)

    def loop(self) -> None:
        if self.poly is not None:
            self._pm_thread = True
            threading.Thread(target=self.poly_loop, name="kwe-poly", daemon=True).start()
        while not self.stop.is_set():
            t0 = time.monotonic()
            try:
                self.tick()
                self.settle_journal()
            except Exception as exc:  # keep the page alive; show the error on it
                log.warning("watch.error", error=repr(exc))
                self.say(f"ERROR: {exc!r}"[:300])
                self._publish(status="ERROR (retrying)")
            self.stop.wait(max(1.0, self.refresh_s - (time.monotonic() - t0)))


def make_handler(
    watcher: Any | None, replay: Any | None = None, account: Any | None = None
) -> type[BaseHTTPRequestHandler]:
    """HTTP handler for the simulator: the page, the live state and the replay API.

    ``watcher`` serves live mode (None when started with ``kwe replay``); ``replay`` serves
    historical replays of the recorded data (None when no bundle is available).
    """
    from urllib.parse import parse_qs, urlparse

    lock = threading.Lock()  # strategy re-runs share caches

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, ctype: str, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj: Any, code: int = 200) -> None:
            self._send(code, "application/json", json.dumps(obj, default=str).encode())

        def do_GET(self) -> None:
            url = urlparse(self.path)
            path, q = url.path, {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if path == "/":
                    self._send(200, "text/html; charset=utf-8", PAGE.read_bytes())
                elif path == "/api/info":
                    self._json({"live": watcher is not None, "replay": replay is not None})
                elif path == "/api/state":
                    if watcher is None:
                        self._json({"error": "live mode is off"}, 404)
                    else:
                        self._json(watcher.snapshot())
                elif path == "/api/account":
                    if account is None:
                        self._json({"error": "trading journal unavailable"}, 404)
                    else:
                        quotes = dict(getattr(watcher, "quotes", {}) or {})
                        thr = watcher.strat.params.edge_threshold if watcher is not None else 0.03
                        self._json(account.summary(quotes, thr))
                elif path.startswith("/api/replay/"):
                    if replay is None:
                        self._json({"error": "no replay bundle; run `kwe sim-bundle`"}, 404)
                        return
                    self._replay(path.removeprefix("/api/replay/"), q)
                else:
                    self._send(404, "text/plain", b"not found")
            except (ValueError, KeyError) as exc:
                self._json({"error": str(exc)}, 400)

        def _local_request(self) -> bool:
            """Only this machine's page may change settings or the journal.

            The server binds to 127.0.0.1; on top of that, a write must come from a page served
            by this server (Origin/Host on localhost) and carry JSON, so another website open
            in the same browser cannot post to it.
            """
            from urllib.parse import urlparse as _u

            host = (self.headers.get("Host") or "").split(":")[0]
            origin = self.headers.get("Origin")
            local = {"127.0.0.1", "localhost", "::1", "[::1]"}
            if host not in local:
                return False
            if origin and _u(origin).hostname not in local:
                return False
            return (self.headers.get("Content-Type") or "").startswith("application/json")

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if account is None:
                self._json({"error": "trading journal unavailable"}, 404)
                return
            if not self._local_request():
                self._json({"error": "forbidden"}, 403)
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 20_000:
                    raise ValueError("request too large")
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("expected a JSON object")
                if path == "/api/account/settings":
                    self._json({"settings": account.update_settings(body).__dict__})
                elif path == "/api/account/fill":
                    self._json({"fill": account.add_fill(body).__dict__})
                elif path == "/api/account/delete":
                    account.delete_fill(str(body.get("id", "")))
                    self._json({"ok": True})
                else:
                    self._json({"error": "not found"}, 404)
            except (ValueError, KeyError, TypeError) as exc:
                self._json({"error": str(exc)}, 400)

        def _replay(self, what: str, q: dict[str, str]) -> None:
            import datetime as dt

            assert replay is not None
            if what == "meta":
                self._json(replay.meta())
            elif what == "run":
                thr = q.get("threshold")
                with lock:
                    run = replay.run(
                        q["city"],
                        q.get("segment", "holdout"),
                        q.get("signal") or None,
                        float(thr) if thr not in (None, "") else None,
                        q.get("sizing", "unit"),
                    )
                self._json({"summary": run.summary(), "equity": run.equity})
            elif what == "frame":
                with lock:
                    run = replay.get_run(q["key"])
                    self._json(replay.frame(run, int(q.get("i", "0"))))
            elif what == "seek":
                with lock:
                    run = replay.get_run(q["key"])
                    i = replay.index_for_date(run, dt.date.fromisoformat(q["date"]))
                self._json({"i": i})
            else:
                self._json({"error": "unknown replay endpoint"}, 404)

        def log_message(self, format: str, *args: Any) -> None:  # silence per-request logs
            return

    return Handler


def serve(
    cfg: Config,
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    refresh_s: float = 30.0,
    model_refresh_min: float = 15.0,
    live: bool = True,
    replay: bool = True,
    polymarket: list[str] | None = None,
) -> None:
    """Run the simulator: live mode, replay mode, or both."""
    rp = None
    if replay:
        try:
            from kwe.sim.replay import Replay

            rp = Replay()
        except FileNotFoundError as exc:
            print(f"replay mode off: {exc}")
    account = Account()
    watcher = None
    if live:
        watcher = Watcher(
            live_config(cfg).model_copy(update={"polymarket": cfg.polymarket}),
            polymarket=polymarket,
            refresh_s=refresh_s,
            model_refresh_min=model_refresh_min,
            account=account,
        )
        threading.Thread(target=watcher.loop, name="kwe-watch", daemon=True).start()
    if watcher is None and rp is None:
        raise SystemExit("nothing to serve: live mode is off and there is no replay bundle")
    server = ThreadingHTTPServer((host, port), make_handler(watcher, rp, account))
    modes = " + ".join(m for m, on in (("live", watcher), ("replay", rp)) if on)
    print(
        f"Weather Market Edge simulator ({modes}): open http://{host}:{port}"
        "  (Ctrl+C to stop; read-only, no orders are ever placed)"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if watcher is not None:
            watcher.stop.set()
            watcher.client.http.close()
        server.server_close()
