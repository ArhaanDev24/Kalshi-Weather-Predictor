"""Live watch page: pure helpers and the HTTP handler (no network)."""

from __future__ import annotations

import datetime as dt
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from kwe.live import watch

NOW = dt.datetime(2026, 11, 13, 17, 0, tzinfo=dt.UTC)


def order(ticker: str = "E-B50.5", side: str = "yes", did: str = "D 12:00") -> dict:
    return {
        "event_ticker": "E",
        "market_ticker": ticker,
        "side": side,
        "decision_id": did,
        "qty": 10.0,
        "price": 0.30,
        "fee": 0.15,
        "edge": 0.05,
    }


def test_bucket_labels():
    assert watch.bucket_label(None, 49) == "<=49"
    assert watch.bucket_label(58, None) == ">=58"
    assert watch.bucket_label(50, 51) == "50-51"


def test_net_edge_subtracts_price_and_fee_and_needs_a_quote():
    # fee = 0.07 * 0.5 * 0.5 = 0.0175
    assert watch.net_edge(0.60, 0.50, 1.0, 0.07) == pytest.approx(0.0825)
    assert watch.net_edge(0.60, 1.0, 1.0, 0.07) is None
    assert watch.net_edge(0.60, 0.0, 1.0, 0.07) is None


def test_blotter_fills_once_per_signal_per_decision_time():
    pos: dict = {}
    assert len(watch.update_blotter(pos, [order()], NOW)) == 1
    # The same signal seen again on the next book refresh must not add a second fill.
    assert watch.update_blotter(pos, [order()], NOW + dt.timedelta(seconds=30)) == []
    # A different side, or the same market at a later decision time, is a new entry.
    assert len(watch.update_blotter(pos, [order(side="no")], NOW)) == 1
    assert len(watch.update_blotter(pos, [order(did="D 15:00")], NOW)) == 1
    assert len(pos) == 3


def test_blotter_marks_yes_at_bid_and_no_at_one_minus_ask():
    pos: dict = {}
    watch.update_blotter(pos, [order(side="yes"), order(side="no")], NOW)
    book = [{"market_ticker": "E-B50.5", "yes_bid": 0.35, "yes_ask": 0.40}]
    watch.mark_blotter(pos, book)
    yes, no = (pos[f"E-B50.5|{s}|D 12:00"] for s in ("yes", "no"))
    assert yes["mark"] == 0.35
    assert yes["pnl"] == pytest.approx(10 * (0.35 - 0.30) - 0.15)
    assert no["mark"] == 0.60
    assert no["pnl"] == pytest.approx(10 * (0.60 - 0.30) - 0.15)
    # A market missing from the snapshot keeps its last mark.
    watch.mark_blotter(pos, [])
    assert yes["mark"] == 0.35


class FakeWatcher:
    def snapshot(self) -> dict:
        return {"status": "LIVE", "events": [], "now": NOW.isoformat()}


def test_http_handler_serves_page_and_state_and_nothing_else():
    server = ThreadingHTTPServer(("127.0.0.1", 0), watch.make_handler(FakeWatcher()))  # type: ignore[arg-type]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    get = urllib.request.build_opener(urllib.request.ProxyHandler({})).open  # never via a proxy
    try:
        page = get(base + "/").read().decode()
        assert "READ-ONLY" in page and "/api/state" in page
        state = json.loads(get(base + "/api/state").read())
        assert state["status"] == "LIVE"
        with pytest.raises(urllib.error.HTTPError):
            get(base + "/orders")
    finally:
        server.shutdown()
        server.server_close()


def test_watch_module_has_no_order_placement_or_auth():
    src = (watch.PAGE.parent / "watch.py").read_text().lower()
    for word in ("api_key", "authorization", "private_key", "/portfolio", "requests.post"):
        assert word not in src


def test_with_cities_selects_and_extends_without_touching_the_strategy(cfg):
    assert list(watch.with_cities(cfg, "nyc").cities) == ["nyc"]
    every = watch.with_cities(cfg, "all")
    assert set(every.cities) == {"nyc", "den", "phl", "lax", "mia", "aus", "chi"}
    assert list(watch.with_cities(cfg, "chi,nyc").cities) == ["chi", "nyc"]
    # Paths (and so the frozen NYC strategy file) are those of the base config.
    assert every.paths == cfg.paths
    with pytest.raises(ValueError, match="unknown city"):
        watch.with_cities(cfg, "paris")


def test_bet_economics_and_track_record_band():
    track = {
        "bands": [
            {"band": [0.0, 0.2], "n": 10, "won": 0.1},
            {"band": [0.2, 0.4], "n": 20, "won": 0.3},
            {"band": [0.9, 1.0], "n": 30, "won": 0.95},
        ]
    }
    e = watch.bet_economics(price=0.20, fee=2.05, qty=183, p_win=0.25, track=track)
    assert e["win_prob"] == 0.25
    assert e["breakeven_prob"] == pytest.approx(0.20 + 2.05 / 183)
    assert e["ev_per_contract"] == pytest.approx(0.25 - 0.20 - 2.05 / 183)
    assert e["if_right"] == pytest.approx(0.80 * 183 - 2.05)
    assert e["if_wrong"] == pytest.approx(-(0.20 * 183 + 2.05))
    assert e["track"]["band"] == [0.2, 0.4]
    assert watch.band_for(track, 1.0)["band"] == [0.9, 1.0]  # the top band includes 100%
    assert watch.band_for(None, 0.5) is None


def test_committed_track_record_is_well_formed():
    tr = watch.load_track_record()
    assert tr is not None and tr["n_trades"] == sum(b["n"] for b in tr["bands"])
    for b in tr["bands"]:
        if b["n"]:
            assert b["won_lo"] <= b["won"] <= b["won_hi"]
