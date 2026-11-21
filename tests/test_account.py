"""Budget sizing, the real-trade journal and its accounting (no network, temp directory)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from kwe.live import watch
from kwe.live.account import Account, Settings, fee_for, size_ticket

ORDER = {
    "market_ticker": "KXHIGHNY-26NOV18-B50.5",
    "event_ticker": "KXHIGHNY-26NOV18",
    "side": "yes",
    "price": 0.20,
    "win_prob": 0.25,
    "qty_desired": 600.0,  # quarter-Kelly size on the strategy's $10,000 bankroll
    "displayed_depth": 180.0,
}


def test_fee_matches_kalshi_formula_rounded_up_to_the_cent():
    assert fee_for(0.20, 1) == pytest.approx(0.02)  # 0.0112 rounds up
    assert fee_for(0.50, 100) == pytest.approx(1.75)
    assert fee_for(0.20, 0) == 0.0


def test_ticket_scales_to_bankroll_and_respects_every_cap():
    s = Settings(bankroll=500, max_per_bet=1000, max_per_day=1000, kelly_fraction=0.25)
    t = size_ticket(ORDER, s, spent_today=0)
    assert t["qty"] == 30 and t["limited_by"] == "strategy size for your bankroll"  # 600 x 0.05
    assert t["max_loss"] == pytest.approx(30 * 0.20 + fee_for(0.20, 30))
    assert t["profit_if_right"] == pytest.approx(30 * 0.80 - fee_for(0.20, 30))
    assert t["expected_profit"] == pytest.approx(30 * (0.25 - 0.20) - fee_for(0.20, 30))
    # Per-bet limit binds.
    t = size_ticket(ORDER, Settings(500, max_per_bet=2.0, max_per_day=100, kelly_fraction=0.25), 0)
    assert t["limited_by"] == "your max per bet" and t["max_loss"] <= 2.0
    # Daily limit already used up.
    t = size_ticket(ORDER, Settings(500, 25, max_per_day=10, kelly_fraction=0.25), spent_today=10)
    assert t["qty"] == 0 and "daily" in t["limited_by"] and "too_small" in t
    # Depth binds for a big bankroll.
    t = size_ticket(ORDER, Settings(100_000, 1e6, 1e6, kelly_fraction=0.25), 0)
    assert t["qty"] == 180 and t["limited_by"] == "contracts offered at this price"


def test_settings_validation(tmp_path):
    a = Account(tmp_path)
    a.update_settings({"bankroll": "750", "max_per_bet": 30})
    assert a.settings.bankroll == 750 and a.settings.max_per_bet == 30
    with pytest.raises(ValueError):
        a.update_settings({"kelly_fraction": 2})
    with pytest.raises(ValueError):
        a.update_settings({"bankroll": -5})
    assert Account(tmp_path).settings.bankroll == 750  # persisted


def test_journal_accounting_open_sell_and_settle(tmp_path):
    a = Account(tmp_path)
    t = "KXHIGHNY-26NOV18-B50.5"
    a.add_fill(
        {
            "market_ticker": t,
            "side": "yes",
            "action": "buy",
            "qty": 10,
            "price": 0.30,
            "fee": 0.15,
            "win_prob": 0.4,
        }
    )
    with pytest.raises(ValueError, match="hold only 10"):
        a.add_fill({"market_ticker": t, "side": "yes", "action": "sell", "qty": 11, "price": 0.5})
    quotes = {t: {"yes_bid": 0.45, "yes_ask": 0.47, "p_signal": 0.40}}
    pos = a.positions(quotes, threshold=0.03)["positions"][0]
    assert pos["status"] == "open" and pos["open"] == 10
    # Bid 45c after fee is above the model's 40%: selling is worth more than holding.
    assert pos["advice"] == "SELL"
    a.add_fill(
        {"market_ticker": t, "side": "yes", "action": "sell", "qty": 4, "price": 0.45, "fee": 0.04}
    )
    a.record_result(t, "yes")
    out = a.positions({}, 0.03)
    pos = out["positions"][0]
    cost = 10 * 0.30 + 0.15
    proceeds = 4 * 0.45 - 0.04
    assert pos["status"] == "settled" and pos["won"] is True
    assert pos["pnl"] == pytest.approx(proceeds + 6 * 1.0 - cost)
    assert (
        out["settled_bets"] == 1
        and out["win_rate"] == 1.0
        and out["avg_stated"] == pytest.approx(0.4)
    )


def test_hold_advice_and_fill_validation(tmp_path):
    a = Account(tmp_path)
    t = "KXHIGHNY-26NOV18-T49"
    a.add_fill({"market_ticker": t, "side": "no", "action": "buy", "qty": 5, "price": 0.70})
    assert a.fills[0].fee == pytest.approx(fee_for(0.70, 5))  # fee filled in when omitted
    pos = a.positions({t: {"yes_bid": 0.20, "yes_ask": 0.22, "p_signal": 0.10}}, 0.03)["positions"][
        0
    ]
    # NO sells at 1 - ask = 78c; model says 90% for NO: hold.
    assert pos["advice"] == "HOLD" and pos["sell_price"] == pytest.approx(0.78)
    for bad in ({"price": 1.2}, {"qty": 0}, {"side": "maybe"}, {"market_ticker": ""}):
        with pytest.raises(ValueError):
            a.add_fill(
                {"market_ticker": t, "side": "no", "action": "buy", "qty": 1, "price": 0.5} | bad
            )
    fid = a.fills[0].id
    a.delete_fill(fid)
    assert a.fills == [] and a.unsettled_tickers() == []


def test_write_endpoints_accept_only_local_json(tmp_path):
    acct = Account(tmp_path)
    server = ThreadingHTTPServer(("127.0.0.1", 0), watch.make_handler(None, None, acct))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def post(path, body, headers):
        req = urllib.request.Request(
            base + path, data=json.dumps(body).encode(), headers=headers, method="POST"
        )
        return opener.open(req)

    try:
        ok = post(
            "/api/account/settings",
            {"bankroll": 900},
            {"Content-Type": "application/json", "Origin": base},
        )
        assert json.loads(ok.read())["settings"]["bankroll"] == 900
        with pytest.raises(urllib.error.HTTPError) as e:  # another website's page
            post(
                "/api/account/settings",
                {"bankroll": 1},
                {"Content-Type": "application/json", "Origin": "https://evil.example"},
            )
        assert e.value.code == 403
        with pytest.raises(urllib.error.HTTPError) as e:  # a plain form post
            post("/api/account/settings", {"bankroll": 1}, {"Content-Type": "text/plain"})
        assert e.value.code == 403
        assert acct.settings.bankroll == 900
        summary = json.loads(opener.open(base + "/api/account").read())
        assert summary["settings"]["bankroll"] == 900 and summary["positions"] == []
    finally:
        server.shutdown()
        server.server_close()


def test_polymarket_balance_sizes_and_caps_polymarket_tickets(tmp_path):
    from kwe.live.account import Account, size_ticket

    acct = Account(tmp_path)
    order = {
        "market_ticker": "PMLKLGA-20261121-50_51",
        "side": "no",
        "price": 0.20,
        "win_prob": 0.35,
        "qty_desired": 10_000,
        "displayed_depth": 10_000,
        "venue": "polymarket",
    }
    # Not given: sized on the general bankroll, no cash cap.
    assert acct.polymarket_cash() is None
    t = size_ticket(order, acct.settings, 0.0, acct.polymarket_cash())
    assert "cash left in your Polymarket account" not in t["caps"]

    acct.update_settings({"polymarket_balance": 10, "max_per_bet": 1000, "max_per_day": 1000})
    assert acct.settings.polymarket_balance_at
    assert acct.polymarket_cash() == 10
    acct.add_fill(
        {
            "market_ticker": order["market_ticker"],
            "side": "no",
            "action": "buy",
            "qty": 20,
            "price": 0.2,
            "fee": 0.16,
        }
    )
    assert acct.polymarket_cash() == round(10 - 4 - 0.16, 2)
    t = size_ticket(order, acct.settings, 0.0, acct.polymarket_cash())
    assert t["cost"] <= acct.polymarket_cash() + 1e-9
    # Winning shares pay $1 each once settled.
    acct.record_result(order["market_ticker"], "no")
    assert acct.polymarket_cash() == round(10 - 4.16 + 20, 2)
    # Kalshi tickets are unaffected by the Polymarket balance.
    k = size_ticket(
        order | {"market_ticker": "KXHIGHNY-26NOV21-B62.5", "venue": "kalshi"},
        acct.settings,
        0.0,
        0.0,
    )
    assert "cash left in your Polymarket account" not in k["caps"]
    # Re-entering the balance starts counting again from now.
    acct.update_settings({"polymarket_balance": 50})
    assert acct.polymarket_cash() == 50
