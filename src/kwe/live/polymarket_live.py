"""Polymarket on the live page: every open daily temperature market, worldwide.

Read-only: public Gamma listings, CLOB order books (``POST /books``), the IEM METAR archive and
Open-Meteo forecasts; never an order, a wallet or a login.

Each event is priced by ``station_model`` (the settlement value of its own airport, high or
low, in its own unit) and then traded exactly like the paper's frozen strategy: the model is
blended with the market using the frozen blend weights of the decision time, a bet is
recommended when the blend beats the price plus Polymarket's fee by 3 cents, and sizes come
from quarter-Kelly. The station model is new (D-036) and is checked against Polymarket's own
history by ``kwe polymarket-check``; that check, not the Kalshi paper, is its track record.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import polars as pl

from kwe import station_v2 as v2
from kwe.config import City, Config
from kwe.live import station_model as sm
from kwe.live.paper_trader import EventForecast, Strategy, current_decision, price_event
from kwe.live.polymarket_global import StationDirectory, WeatherEvent, discover
from kwe.markets.fees import FeeRule, FeeSchedule
from kwe.models.pmf import Pmf

POLY_PREFIX = "PM"
HISTORY_DAYS = sm.TRAIN_DAYS + 15


def is_polymarket(ticker: str) -> bool:
    return ticker.startswith(POLY_PREFIX)


def fee_schedule(cfg: Config, enabled: bool) -> FeeSchedule:
    pm = cfg.polymarket
    rule = FeeRule(dt.datetime.min.replace(tzinfo=dt.UTC), "quadratic", 1.0 if enabled else 0.0)
    return FeeSchedule(
        rule,
        coefficient=pm.fee_rate_at(dt.datetime.now(dt.UTC)),
        balance_precision=pm.fee_precision,
    )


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


def station_city(name: str, meta: dict[str, Any], icao: str) -> City:
    tz = ZoneInfo(meta["tz"])
    jan = dt.datetime(2026, 1, 15, tzinfo=tz).utcoffset() or dt.timedelta()
    jul = dt.datetime(2026, 7, 15, tzinfo=tz).utcoffset() or dt.timedelta()
    std = min(jan, jul)
    return City(
        name=name,
        series=[],
        timezone=meta["tz"],
        lst_utc_offset_hours=int(std.total_seconds() // 3600),
        station_icao=icao,
        station_iem=icao,
        cli_pil="",
        latitude=meta["lat"],
        longitude=meta["lon"],
    )


class _Station:
    """Cached data of one station: METAR history, forecast history and the live forecast."""

    def __init__(self) -> None:
        self.obs: pl.DataFrame | None = None
        self.obs_at = float("-inf")
        self.history: pl.DataFrame | None = None
        self.history_day: dt.date | None = None
        self.live: pl.DataFrame | None = None
        self.live_at = float("-inf")
        self.predictor: Any = None  # station_v2.Predictor over the current data


class PolymarketLive:
    """Market list, station data and model state, refreshed by the watcher's two cycles."""

    def __init__(
        self, cfg: Config, cities: list[str] | None = None, *, data_dir: Path | None = None
    ) -> None:
        self.cfg = cfg
        self.only = {c.strip().lower() for c in cities or [] if c.strip()} or None
        self.http = httpx.Client(
            timeout=cfg.http.timeout_seconds, headers={"User-Agent": cfg.http.user_agent}
        )
        d = data_dir or Path("data/live")
        self.registry_path = d / "polymarket_markets.json"
        self.registry: dict[str, dict[str, Any]] = (
            json.loads(self.registry_path.read_text()) if self.registry_path.exists() else {}
        )
        self.stations = StationDirectory(cfg, d / "stations.json")
        self.data: dict[str, _Station] = {}
        self.events: list[WeatherEvent] = []
        self.other: list[dict[str, Any]] = []
        self.forecasts: list[EventForecast] = []
        self.meta: dict[str, dict[str, Any]] = {}
        self.listed_at = float("-inf")  # never listed: list on the first cycle
        self.forecast_note: str | None = None
        self.validation = _load_validation()
        from kwe.polymarket_fit import load_blend

        self.fitted = load_blend()

    # ------------------------------------------------------------------ markets
    def wanted(self, e: WeatherEvent) -> bool:
        if self.only is None:
            return True
        name = e.city.lower()
        return any(o in name or o == e.station.lower() for o in self.only)

    def refresh_markets(self, now: dt.datetime, say: Any) -> None:
        if time.monotonic() - self.listed_at < self.cfg.polymarket.list_refresh_min * 60:
            return
        evs, other = discover(self.cfg, self.http, now.date())
        self.events = [e for e in evs if self.wanted(e)]
        self.other = other
        self.listed_at = time.monotonic()
        for e in self.events:
            for b in e.buckets:
                self.registry[b.ticker] = {
                    "condition_id": b.condition_id,
                    "yes_token": b.yes_token,
                    "slug": e.slug,
                    "label": b.label,
                }
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(json.dumps(self.registry))
        say(
            f"Polymarket: {len(self.events)} temperature events in "
            f"{len({e.station for e in self.events})} cities; {len(other)} other weather markets"
        )

    # ------------------------------------------------------------------ station data
    def _station_data(self, icao: str, meta: dict[str, Any], now: dt.datetime) -> _Station:
        st = self.data.setdefault(icao, _Station())
        pm = self.cfg.polymarket
        today = now.date()
        if st.obs is None or time.monotonic() - st.obs_at > pm.obs_refresh_min * 60:
            st.obs = sm.fetch_metar(
                self.cfg,
                icao,
                today - dt.timedelta(days=HISTORY_DAYS),
                today + dt.timedelta(days=1),
            )
            st.obs_at = time.monotonic()
        if st.history is None or st.history_day != today:
            st.history = v2.fetch_hourly_history_live(
                self.cfg,
                meta["lat"],
                meta["lon"],
                meta["tz"],
                today - dt.timedelta(days=HISTORY_DAYS),
                today - dt.timedelta(days=1),
            )
            st.history_day = today
        if st.live is None or time.monotonic() - st.live_at > pm.forecast_refresh_min * 60:
            assert st.history is not None and st.obs is not None
            models = v2.live_models(st.history, sm.daily_extremes(st.obs, meta["tz"]), today)
            st.live = v2.fetch_forecast_now_hourly(
                self.cfg, meta["lat"], meta["lon"], meta["tz"], models, now
            )
            st.live_at = time.monotonic()
        local_today = sm.local_now(meta["tz"], now).date()
        sd = v2.live_station(icao, meta["tz"], st.obs, st.history, st.live, local_today)
        st.predictor = v2.Predictor(sd, v2.CHOSEN)
        return st

    def forecast_event(
        self, e: WeatherEvent, st: _Station, meta: dict[str, Any], now: dt.datetime
    ) -> tuple[Pmf, dict[str, Any]] | None:
        assert st.obs is not None and st.history is not None and st.live is not None
        local = sm.local_now(meta["tz"], now)
        if local.date() > e.date:
            # The local day is over: the settlement value is already in the reports.
            day = sm.daily_extremes(st.obs, meta["tz"]).filter(pl.col("date") == e.date)
            if day.is_empty() or day["n"][0] < 12:
                return None
            v = float(day["max_c" if e.kind == "high" else "min_c"][0])
            k = sm.settle_value(v, e.unit)
            return Pmf(k, np.ones(1)), {
                "forecast": None,
                "bias": None,
                "sigma": None,
                "n_train": 0,
                "lead": 0,
                "observed": k,
                "day_over": True,
            }
        tz = ZoneInfo(meta["tz"])
        slot = next(
            (d for d in reversed(self.cfg.decision_times) if d.timestamp(e.date, tz) <= now),
            self.cfg.decision_times[0],
        )
        slot_times = {
            e.date - dt.timedelta(days=i): slot.timestamp(e.date - dt.timedelta(days=i), tz)
            for i in range(0, 70)
        }
        pr = st.predictor.predict(e.kind, e.unit, e.date, now, slot.id, slot_times)
        if pr is None:
            return None
        seen = pr.observed_c
        return pr.pmf, {
            "forecast": round(sm.to_unit(pr.center_c, e.unit), 1),
            "method": pr.method,
            "lead": 2 if local.date() < e.date else 1,
            "observed": None if seen is None else sm.settle_value(seen, e.unit),
        }

    def refresh_model(
        self,
        strat: Strategy,
        now: dt.datetime,
        say: Any,
        on_city: Any = None,
        on_listed: Any = None,
    ) -> None:
        """Re-list markets, refresh each station's data and forecast every event."""
        try:
            self.refresh_markets(now, say)
        except Exception as exc:
            say(f"ERROR: Polymarket listing failed: {exc!r}"[:300])
        if on_listed is not None:
            on_listed()
        by_station: dict[str, list[WeatherEvent]] = {}
        for e in self.events:
            by_station.setdefault(e.station, []).append(e)
        # Stations with the soonest events first, so today's markets appear first; several
        # stations load at once (each is a few network requests), results shown as they come.
        order = sorted(by_station, key=lambda s: min(e.date for e in by_station[s]))
        workers = max(1, self.cfg.polymarket.workers)
        last_show = time.monotonic()
        ok = failed = 0
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="kwe-pm") as pool:
            futs = {
                pool.submit(self._price_station, icao, by_station[icao], now, say): icao
                for icao in order
            }
            for fut in as_completed(futs):
                icao = futs[fut]
                try:
                    out = fut.result()
                except Exception as exc:
                    say(f"ERROR: Polymarket {icao}: {exc!r}"[:300])
                    continue
                if out is None:
                    failed += 1
                    continue
                ok += 1
                self.forecasts = [f for f in self.forecasts if f.city_id != icao] + out
                if on_city is not None and out and time.monotonic() - last_show > 5:
                    on_city()
                    last_show = time.monotonic()
        if ok:
            self.forecast_note = None
        elif failed and self.forecast_note is None:
            self.forecast_note = f"no city could be priced ({failed} failed); see the log"
        if on_city is not None:
            on_city()
        live = {e.event_ticker for e in self.events}
        self.forecasts = [f for f in self.forecasts if f.event_ticker in live]
        if self.registry:
            self.registry_path.write_text(json.dumps(self.registry))
        say(f"model: Polymarket: priced {len(self.forecasts)} event(s)")

    def _price_station(
        self, icao: str, evs: list[WeatherEvent], now: dt.datetime, say: Any
    ) -> list[EventForecast] | None:
        """Forecasts for one station's events (None: keep its last ones)."""
        meta = self.stations.get(icao, self.http)
        if meta is None:
            say(f"note: Polymarket {evs[0].city}: no coordinates for {icao}, skipped")
            return None
        city = station_city(evs[0].city, meta, icao)
        todo = []
        for e in evs:
            did = current_decision(self.cfg, city, e.date, now, force=True)
            if did is not None:
                todo.append((e, did))
        out: list[EventForecast] = []
        if todo:
            try:
                st = self._station_data(icao, meta, now)
            except sm.ForecastUnavailable as exc:
                self.forecast_note = str(exc)
                say(f"ERROR: {evs[0].city}: forecast unavailable ({exc}); keeping last prices")
                return None
            except Exception as exc:
                say(f"ERROR: Polymarket {evs[0].city}: {exc!r}"[:300])
                return None
            for e, did in todo:
                got = self.forecast_event(e, st, meta, now)
                if got is None:
                    say(f"note: {e.event_ticker}: not enough history to calibrate")
                    continue
                pmf, info = got
                rows = [
                    {
                        "market_ticker": b.ticker,
                        "event_ticker": e.event_ticker,
                        "lower_f": b.lower,
                        "upper_f": b.upper,
                        "strike_type": _strike(b.lower, b.upper),
                        "yes_token": b.yes_token,
                        "label": b.label,
                        "date": e.date,
                        "url": f"https://polymarket.com/event/{e.slug}/{b.slug}"
                        if b.slug
                        else f"https://polymarket.com/event/{e.slug}",
                    }
                    for b in e.buckets
                ]
                self.meta[e.event_ticker] = {
                    "slug": e.slug,
                    "fees_enabled": e.fees_enabled,
                    "station": icao,
                    "station_name": meta.get("name"),
                    "tz": meta.get("tz"),
                    "city": e.city,
                    "kind": e.kind,
                    "unit": e.unit,
                    "model": info,
                    "track": self.validation.get(f"{icao}|{e.kind}"),
                }
                out.append(
                    EventForecast(
                        city_id=icao,
                        event_ticker=e.event_ticker,
                        date=e.date,
                        decision_id=did,
                        rows=rows,
                        p_model=[pmf.prob(b.lower, b.upper) for b in e.buckets],
                        asof=now,
                        pmf_mean=float(pmf.mean()),
                        pmf_std=float(pmf.std()),
                        obs_max=info["observed"],
                        inputs={"ens_mean": info["forecast"], "ens_n": len(sm.MODELS)},
                        pmf=pmf,
                    )
                )
        return out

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
            kind = str(meta.get("kind"))
            b, o, n = price_event(
                self.cfg,
                None,
                self._strategy_for(strat, kind),
                f,
                now,
                levels=levels,
                fees=fee_schedule(self.cfg, bool(meta.get("fees_enabled", True))),
            )
            if kind not in self.cfg.polymarket.bet_kinds:
                o = []
            elif self.fitted is not None and self.fitted["thresholds"].get(kind) is None:
                o = []  # D-042: no profitable threshold for this kind in training
            elif (meta.get("model") or {}).get("day_over"):
                # Shown, never traded: a near-certain bet at 97c+ is all downside if our copy
                # of the reports differs from the resolution source in any way.
                o = []
                n = [*n, f"{f.event_ticker}: the day is over; no bet is recommended"]
            for row in o:
                row["venue"] = "polymarket"
                r = next(x for x in f.rows if x["market_ticker"] == row["market_ticker"])
                row["url"] = r["url"]
                row["event_url"] = f"https://polymarket.com/event/{meta.get('slug', '')}"
                row["label"] = r["label"]
                row["city"] = meta.get("city")
                row["station"] = meta.get("station")
                row["tz"] = meta.get("tz")
                row["fees_enabled"] = bool(meta.get("fees_enabled", True))
                row["max_price"] = max_price(
                    float(row["p_signal"]),
                    self._strategy_for(strat, kind).params.edge_threshold,
                    self.cfg.polymarket.fee_rate_at(now) if row["fees_enabled"] else 0.0,
                )
                row["day_ends"] = day_end_utc(row["date"], meta.get("tz") or "UTC")
                row["next_update"] = (now + dt.timedelta(seconds=30)).isoformat()
                row["unit"] = meta.get("unit")
                row["kind"] = meta.get("kind")
            for row in b:
                row["label"] = next(
                    (r["label"] for r in f.rows if r["market_ticker"] == row["market_ticker"]),
                    None,
                )
            priced.append((f, b))
            orders += o
            notes += n
        return priced, orders, notes

    def _strategy_for(self, strat: Strategy, kind: str) -> Strategy:
        """The frozen strategy, with the Polymarket-fitted blend and threshold if available
        (D-042); otherwise unchanged."""
        if self.fitted is None:
            return strat
        params = {
            k.split("|", 1)[1]: v
            for k, v in self.fitted["blend_params"].items()
            if k.startswith(kind + "|")
        }
        thr = self.fitted["thresholds"].get(kind)
        return dataclasses.replace(
            strat,
            blend_params=params or strat.blend_params,
            params=dataclasses.replace(
                strat.params, edge_threshold=thr if thr is not None else strat.params.edge_threshold
            ),
        )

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


def max_price(p_side: float, threshold: float, fee_rate: float) -> float:
    """Highest price at which the bet still clears the edge threshold after the taker fee."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        x = (lo + hi) / 2
        if p_side - x - fee_rate * x * (1 - x) > threshold:
            lo = x
        else:
            hi = x
    return math.floor(lo * 1000) / 1000  # Polymarket's finest tick is 0.1 cent


def day_end_utc(date: dt.date | str, tz: str) -> str:
    """When the market's local day ends (its value is then fixed by the reports), in UTC."""
    d = dt.date.fromisoformat(date) if isinstance(date, str) else date
    end = dt.datetime.combine(d + dt.timedelta(days=1), dt.time(), ZoneInfo(tz))
    return end.astimezone(dt.UTC).isoformat()


def _strike(lo: int | None, hi: int | None) -> str:
    if lo is None:
        return "less"
    if hi is None:
        return "greater"
    return "between"


def _load_validation() -> dict[str, dict[str, Any]]:
    """Per station and kind: the station model's check against Polymarket history (D-036)."""
    from kwe.config import ROOT

    p = ROOT / "reports" / "tables" / "polymarket_check_v2.json"
    if not p.exists():
        p = ROOT / "reports" / "tables" / "polymarket_check.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text())
    return {k: v for k, v in (d.get("by_station") or {}).items()}
