"""Polymarket on the live page: open temperature events, live books, model prices, orders.

Read-only: public Gamma listings and CLOB order books (``POST /books``); never an order, a
wallet or a login. The frozen strategy is applied unchanged (frozen blend weights, 3c edge,
quarter-Kelly), with Polymarket's weather taker fee. Each station's model is either the
watcher's own forecast for the same station and date (Miami, Austin, Los Angeles, Denver when
those Kalshi cities are running) or a fresh fit of the same frozen recipe on that station's
history (LaGuardia, O'Hare, ...). Neither has been backtested on Polymarket: the comparison
study (``kwe polymarket``) is the only historical evidence.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import httpx

from kwe.config import Config, PolymarketCity
from kwe.ingest.polymarket import PolymarketClient, event_rows
from kwe.live.paper_trader import (
    EventForecast,
    Strategy,
    current_decision,
    predict_pmfs,
    price_event,
)
from kwe.markets.fees import FeeRule, FeeSchedule
from kwe.models.pmf import Pmf

POLY_PREFIX = "PM"


def is_polymarket(ticker: str) -> bool:
    return ticker.startswith(POLY_PREFIX)


def fee_schedule(cfg: Config, enabled: bool) -> FeeSchedule:
    pm = cfg.polymarket
    rule = FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 1.0 if enabled else 0.0)
    return FeeSchedule(rule, coefficient=pm.fee_rate, balance_precision=pm.fee_precision)


def best_levels(book: dict[str, Any]) -> dict[str, float | None]:
    """Best bid/ask and their sizes from a CLOB book (lists are not guaranteed sorted)."""
    bids = [(float(x["price"]), float(x["size"])) for x in book.get("bids") or []]
    asks = [(float(x["price"]), float(x["size"])) for x in book.get("asks") or []]
    bid = max(bids) if bids else None
    ask = min(asks) if asks else None
    return {
        "yes_bid": bid[0] if bid else None,
        "yes_bid_size": bid[1] if bid else 0.0,
        "yes_ask": ask[0] if ask else None,
        "yes_ask_size": ask[1] if ask else 0.0,
    }


class PolymarketLive:
    """Model and book state for Polymarket events, refreshed by the watcher's two cycles."""

    def __init__(self, cfg: Config, cities: list[str], *, registry_path: Any = None) -> None:
        self.cfg = cfg
        self.cities = {k: cfg.polymarket.cities[k] for k in cities if k in cfg.polymarket.cities}
        self.client = PolymarketClient(cfg)
        self.http = httpx.Client(
            timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
        )
        self.forecasts: list[EventForecast] = []
        self.meta: dict[str, dict[str, Any]] = {}  # event ticker -> slug, fees, station, ...
        self.registry_path = registry_path
        self.registry: dict[str, dict[str, Any]] = {}
        if registry_path is not None and registry_path.exists():
            self.registry = json.loads(registry_path.read_text())

    # ------------------------------------------------------------------ model cycle
    def open_events(self, city_id: str, city: PolymarketCity) -> list[dict[str, Any]]:
        evs = self.client.events(city.series_id)
        rows, _ = event_rows(city_id, [e for e in evs if not e.get("closed")])
        return rows

    def refresh_model(
        self,
        strat: Strategy,
        now: dt.datetime,
        shared: dict[tuple[str, dt.date], Pmf],
        say: Any,
        on_city: Any = None,
    ) -> None:
        """Re-list open events and forecast each one. ``shared`` maps (station, date) -> pmf.

        ``on_city`` is called after each city so the page can show it without waiting for the
        others (a station fit downloads weeks of forecasts and takes a minute or more).
        """
        for city_id, pc in self.cities.items():
            out: list[EventForecast] = []
            try:
                rows = self.open_events(city_id, pc)
            except Exception as exc:
                say(f"ERROR: Polymarket {pc.name}: listing failed: {exc!r}"[:300])
                continue
            city = pc.as_city()
            by_event: dict[str, list[dict[str, Any]]] = {}
            for r in rows:
                by_event.setdefault(r["event_ticker"], []).append(r)
            todo: list[tuple[str, list[dict[str, Any]], str]] = []
            for ev, rs in by_event.items():
                did = current_decision(self.cfg, city, rs[0]["date"], now, force=True)
                if did is not None:
                    todo.append((ev, sorted(rs, key=_order), did))
            if not todo:
                self.forecasts = [f for f in self.forecasts if f.city_id != city_id]
                continue
            need = [
                (ev, rs[0]["date"], did)
                for ev, rs, did in todo
                if (pc.station_icao, rs[0]["date"]) not in shared
            ]
            fitted: dict[str, tuple[Pmf, dict[str, Any]]] = {}
            failed = False
            if need:
                say(f"model: Polymarket {pc.name} ({pc.station_icao}): fitting station model ...")
                try:
                    fitted, notes = predict_pmfs(self.cfg, f"pm_{city_id}", city, strat, now, need)
                    for n in notes:
                        say(f"note: {n}")
                except Exception as exc:
                    failed = True
                    say(f"ERROR: Polymarket {pc.name}: model failed: {exc!r}"[:300])
            for ev, rs, did in todo:
                pmf = shared.get((pc.station_icao, rs[0]["date"]))
                source = "shared"
                row: dict[str, Any] = {}
                if pmf is None and ev in fitted:
                    pmf, row = fitted[ev]
                    source = "station fit"
                if pmf is None:
                    continue
                for r in rs:
                    self.registry[r["market_ticker"]] = {
                        "condition_id": r["condition_id"],
                        "yes_token": r["yes_token"],
                        "slug": r["slug"],
                        "label": r["label"],
                    }
                self.meta[ev] = {
                    "slug": rs[0]["slug"],
                    "fees_enabled": any(r["fees_enabled"] for r in rs),
                    "station": pc.station_icao,
                    "model_source": source,
                    "settlement": rs[0]["settlement_source"],
                    "city": pc.name,
                }
                out.append(
                    EventForecast(
                        city_id=city_id,
                        event_ticker=ev,
                        date=rs[0]["date"],
                        decision_id=did,
                        rows=[{**r, "strike_type": _strike(r)} for r in rs],
                        p_model=[pmf.prob(r["lower_f"], r["upper_f"]) for r in rs],
                        asof=now,
                        pmf_mean=float(pmf.mean()),
                        pmf_std=float(pmf.std()),
                        obs_max=row.get("obs_max"),
                        inputs={k: row.get(k) for k in ("ens_mean", "ens_n")},
                        pmf=pmf,
                    )
                )
            if failed:
                # Keep the last good forecasts for events still open; retry next cycle.
                keep = {ev for ev, _, _ in todo}
                old = [f for f in self.forecasts if f.city_id == city_id and f.event_ticker in keep]
                have = {f.event_ticker for f in out}
                out += [f for f in old if f.event_ticker not in have]
                say(f"model: Polymarket {pc.name}: kept {len(old)} earlier forecast(s)")
            self.forecasts = [f for f in self.forecasts if f.city_id != city_id] + out
            say(f"model: Polymarket {pc.name}: priced {len(out)} open event(s)")
            if self.registry_path is not None:
                self.registry_path.parent.mkdir(parents=True, exist_ok=True)
                self.registry_path.write_text(json.dumps(self.registry))
            if on_city is not None:
                on_city()

    # ------------------------------------------------------------------ book cycle
    def books(self, tokens: list[str]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(tokens), 100):
            r = self.http.post(
                f"{self.cfg.polymarket.clob_url}/books",
                json=[{"token_id": t} for t in tokens[i : i + 100]],
            )
            r.raise_for_status()
            for b in r.json():
                out[str(b.get("asset_id"))] = b
        return out

    def price(
        self, strat: Strategy, now: dt.datetime
    ) -> tuple[list[tuple[EventForecast, list[dict[str, Any]]]], list[dict[str, Any]], list[str]]:
        """Books and orders for every forecast event: ([(forecast, books)], orders, notes)."""
        tokens = [r["yes_token"] for f in self.forecasts for r in f.rows]
        if not tokens:
            return [], [], []
        books = self.books(tokens)
        priced: list[tuple[EventForecast, list[dict[str, Any]]]] = []
        orders: list[dict[str, Any]] = []
        notes: list[str] = []
        for f in self.forecasts:
            levels = [best_levels(books.get(r["yes_token"], {})) for r in f.rows]
            meta = self.meta.get(f.event_ticker, {})
            b, o, n = price_event(
                self.cfg,
                None,
                strat,
                f,
                now,
                levels=levels,
                fees=fee_schedule(self.cfg, bool(meta.get("fees_enabled", True))),
            )
            for row in o:
                row["venue"] = "polymarket"
                row["url"] = f"https://polymarket.com/event/{meta.get('slug', '')}"
            priced.append((f, b))
            orders += o
            notes += n
        return priced, orders, notes

    def result(self, ticker: str) -> str | None:
        """'yes'/'no' once the bucket has resolved, else None (CLOB market endpoint)."""
        reg = self.registry.get(ticker)
        if not reg:
            return None
        r = self.http.get(f"{self.cfg.polymarket.clob_url}/markets/{reg['condition_id']}")
        if r.status_code != 200:
            return None
        m = r.json()
        if not m.get("closed"):
            return None
        for t in m.get("tokens") or []:
            if str(t.get("token_id")) == str(reg["yes_token"]) and t.get("winner") is not None:
                return "yes" if t.get("winner") else "no"
        return None

    def close(self) -> None:
        self.http.close()
        self.client.close()


def _order(r: dict[str, Any]) -> float:
    return -1e9 if r["lower_f"] is None else float(r["lower_f"])


def _strike(r: dict[str, Any]) -> str:
    if r["lower_f"] is None:
        return "less"
    if r["upper_f"] is None:
        return "greater"
    return "between"
