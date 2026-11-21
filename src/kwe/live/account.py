"""Your own trading: budget settings, sized order tickets and a journal of real fills.

Nothing here talks to a Kalshi account. The app never logs in and never places an order:
it tells you what to buy or sell and how much, you place the order yourself on Kalshi, and
you record the fill here. The journal then values open positions at the live order book and
settles them from Kalshi's public results, so you can see whether the strategy works with
your real money.

Everything is stored in ``data/live/`` as JSON on your own machine.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from kwe.config import ROOT
from kwe.markets.fees import taker_fee

LIVE_DIR = ROOT / "data" / "live"
NY = ZoneInfo("America/New_York")
STRATEGY_BANKROLL = 10_000.0  # the bankroll the strategy's Kelly sizes are computed for
STRATEGY_KELLY = 0.25
FEE_COEFFICIENT = 0.07
BALANCE_PRECISION = 0.01


# --------------------------------------------------------------------------- settings
@dataclass
class Settings:
    bankroll: float = 500.0  # money set aside for this strategy
    max_per_bet: float = 25.0  # most you can lose on one ticket
    max_per_day: float = 100.0  # most you can put into new bets per day (New York date)
    kelly_fraction: float = 0.25  # sizing aggressiveness; the paper uses 0.25
    # Cash in your Polymarket account (0 = not given). Polymarket tickets are sized on it and
    # never ask for more than what is left after the fills you record from then on.
    polymarket_balance: float = 0.0
    polymarket_balance_at: str = ""  # when that balance was entered (UTC, ISO)

    def validate(self) -> Settings:
        for name in ("bankroll", "max_per_bet", "max_per_day", "polymarket_balance"):
            v = float(getattr(self, name))
            if not math.isfinite(v) or v < 0 or v > 1e7:
                raise ValueError(f"{name} must be between 0 and 10,000,000")
            setattr(self, name, round(v, 2))
        k = float(self.kelly_fraction)
        if not 0.0 < k <= 1.0:
            raise ValueError("kelly_fraction must be in (0, 1]")
        self.kelly_fraction = k
        self.polymarket_balance_at = str(self.polymarket_balance_at or "")[:40]
        return self


POLY_FEE_COEFFICIENT = 0.05  # Polymarket weather taker fee rate (docs; feeSchedule.rate)
POLY_PRECISION = 0.000001  # USDC, six decimals


def venue_of(ticker: str) -> str:
    return "polymarket" if ticker.startswith("PM") else "kalshi"


def fee_for(price: float, qty: int, venue: str = "kalshi") -> float:
    """Taker fee for one order.

    Kalshi: 0.07 x qty x P x (1 - P), rounded up to the cent. Polymarket weather markets:
    0.05 x qty x P x (1 - P) in USDC (zero on the few events with fees switched off; enter the
    fee actually paid in the journal).
    """
    if qty <= 0:
        return 0.0
    poly = venue == "polymarket"
    return float(
        taker_fee(
            price,
            qty,
            multiplier=1.0,
            coefficient=POLY_FEE_COEFFICIENT if poly else FEE_COEFFICIENT,
            balance_precision=POLY_PRECISION if poly else BALANCE_PRECISION,
        )
    )


def _utc(t: str) -> dt.datetime:
    d = dt.datetime.fromisoformat(t)
    return d if d.tzinfo else d.replace(tzinfo=dt.UTC)


# ---------------------------------------------------------------------------- sizing
def size_ticket(
    order: dict[str, Any], s: Settings, spent_today: float, pm_cash: float | None = None
) -> dict[str, Any]:
    """How many contracts to buy for one recommendation, within your budget.

    The strategy sizes bets by fractional Kelly on a $10,000 bankroll; that size is scaled to
    your bankroll and aggressiveness, then capped by your per-bet and per-day limits and by
    the contracts the order book shows at this price. For Polymarket, when you have entered
    your account balance, the size is scaled to that balance instead and capped by the cash
    left in it (``pm_cash``).
    """
    price = float(order["price"])
    p_win = float(order["win_prob"])
    venue = str(order.get("venue") or venue_of(str(order["market_ticker"])))
    per_contract = price + fee_for(price, 100, venue) / 100  # cost per contract including fee
    pm_funded = venue == "polymarket" and s.polymarket_balance > 0
    bank = s.polymarket_balance if pm_funded else s.bankroll
    kelly = math.floor(
        float(order["qty_desired"])
        * (bank / STRATEGY_BANKROLL)
        * (s.kelly_fraction / STRATEGY_KELLY)
        + 1e-9
    )
    caps = {
        "strategy size for your bankroll": kelly,
        "your max per bet": math.floor(s.max_per_bet / per_contract + 1e-9),
        "your daily limit": math.floor(max(0.0, s.max_per_day - spent_today) / per_contract + 1e-9),
        "contracts offered at this price": math.floor(float(order.get("displayed_depth") or 0)),
    }
    if pm_funded:
        cash = s.polymarket_balance if pm_cash is None else pm_cash
        caps["cash left in your Polymarket account"] = math.floor(
            max(0.0, cash) / per_contract + 1e-9
        )
    binding = min(caps, key=lambda k: caps[k])
    qty = max(0, caps[binding])
    fee = fee_for(price, qty, venue)
    cost = price * qty + fee
    ticket = {
        "market_ticker": order["market_ticker"],
        "event_ticker": order.get("event_ticker"),
        "side": order["side"],
        "price": price,
        "qty": qty,
        "limited_by": binding,
        "caps": caps,
        "fee": fee,
        "cost": round(cost, 2),
        "max_loss": round(cost, 2),
        "profit_if_right": round(qty * (1.0 - price) - fee, 2),
        "expected_profit": round(qty * (p_win - price) - fee, 2),
        "win_prob": p_win,
        "risk_pct_of_bankroll": cost / bank if bank else None,
        "venue": venue,
        "series_url": order.get("url")
        if venue == "polymarket"
        else "https://kalshi.com/markets/" + str(order["market_ticker"]).split("-")[0].lower(),
    }
    if qty == 0:
        ticket["too_small"] = (
            "The strategy's size for your bankroll rounds to zero contracts."
            if binding == "strategy size for your bankroll"
            else "Not enough cash left in your Polymarket account."
            if binding == "cash left in your Polymarket account"
            else f"Limited to zero by {binding}."
        )
    return ticket


# --------------------------------------------------------------------------- journal
@dataclass
class Fill:
    market_ticker: str
    side: str  # "yes" or "no": which contract
    action: str  # "buy" or "sell"
    qty: int
    price: float  # per contract, in dollars
    fee: float | None = None  # filled in from Kalshi's fee formula when omitted
    time: str = field(default_factory=lambda: dt.datetime.now(dt.UTC).isoformat())
    note: str = ""
    win_prob: float | None = None  # the strategy's stated chance, if logged from a ticket
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def validate(self) -> Fill:
        self.market_ticker = self.market_ticker.strip().upper()
        if not self.market_ticker or len(self.market_ticker) > 64 or " " in self.market_ticker:
            raise ValueError("market ticker is required, e.g. KXHIGHNY-26NOV18-B50.5")
        if self.side not in ("yes", "no"):
            raise ValueError("side must be yes or no")
        if self.action not in ("buy", "sell"):
            raise ValueError("action must be buy or sell")
        self.qty = int(self.qty)
        if not 0 < self.qty <= 1_000_000:
            raise ValueError("quantity must be a positive whole number")
        self.price = float(self.price)
        if not 0.0 < self.price < 1.0:
            raise ValueError("price must be between 1 and 99 cents")
        raw: Any = self.fee
        self.fee = (
            fee_for(self.price, self.qty, venue_of(self.market_ticker))
            if raw in (None, "")
            else float(raw)
        )
        if not 0.0 <= self.fee < 10_000:
            raise ValueError("fee must be zero or positive")
        self.note = str(self.note)[:200]
        if self.win_prob is not None:
            self.win_prob = float(self.win_prob)
            if not 0.0 <= self.win_prob <= 1.0:
                raise ValueError("win_prob must be between 0 and 1")
        return self


class Account:
    """Settings and journal, persisted as JSON in ``data/live``."""

    def __init__(self, root: Path = LIVE_DIR) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.results: dict[str, str] = {}  # market ticker -> "yes" / "no" once settled
        self._load()

    # ---- persistence
    def _load(self) -> None:
        sp, jp, rp = self._paths()
        self.settings = (
            Settings(**json.loads(sp.read_text())).validate() if sp.exists() else Settings()
        )
        self.fills = [Fill(**f) for f in json.loads(jp.read_text())] if jp.exists() else []
        self.results = json.loads(rp.read_text()) if rp.exists() else {}

    def _paths(self) -> tuple[Path, Path, Path]:
        return (
            self.root / "settings.json",
            self.root / "journal.json",
            self.root / "results.json",
        )

    def _save(self) -> None:
        sp, jp, rp = self._paths()
        for path, obj in (
            (sp, asdict(self.settings)),
            (jp, [asdict(f) for f in self.fills]),
            (rp, self.results),
        ):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(obj, indent=2) + "\n")
            tmp.replace(path)

    # ---- mutations
    def update_settings(self, data: dict[str, Any]) -> Settings:
        with self.lock:
            old = asdict(self.settings)
            merged = old | {
                k: v
                for k, v in data.items()
                if k in old and k != "polymarket_balance_at" and v not in (None, "")
            }
            nums = {k: float(v) for k, v in merged.items() if k != "polymarket_balance_at"}
            stamp = old["polymarket_balance_at"]
            if round(nums["polymarket_balance"], 2) != round(old["polymarket_balance"], 2):
                # A new balance replaces what the journal said before: count fills from now.
                stamp = dt.datetime.now(dt.UTC).isoformat()
            self.settings = Settings(**nums, polymarket_balance_at=stamp).validate()
            self._save()
            return self.settings

    def add_fill(self, data: dict[str, Any]) -> Fill:
        allowed = {
            "market_ticker",
            "side",
            "action",
            "qty",
            "price",
            "fee",
            "note",
            "time",
            "win_prob",
        }
        f = Fill(**{k: v for k, v in data.items() if k in allowed and v is not None}).validate()
        with self.lock:
            if f.action == "sell":
                held = self._open_qty(f.market_ticker, f.side)
                if f.qty > held:
                    raise ValueError(
                        f"you hold only {held} {f.side.upper()} contracts of this market"
                    )
            self.fills.append(f)
            self._save()
            return f

    def delete_fill(self, fill_id: str) -> None:
        with self.lock:
            n = len(self.fills)
            self.fills = [f for f in self.fills if f.id != fill_id]
            if len(self.fills) == n:
                raise ValueError("no such journal entry")
            self._save()

    def record_result(self, ticker: str, result: str) -> None:
        if result in ("yes", "no"):
            with self.lock:
                self.results[ticker] = result
                self._save()

    # ---- derived
    def _open_qty(self, ticker: str, side: str) -> int:
        q = 0
        for f in self.fills:
            if f.market_ticker == ticker and f.side == side:
                q += f.qty if f.action == "buy" else -f.qty
        return q

    def spent_today(self, now: dt.datetime | None = None) -> float:
        today = (now or dt.datetime.now(dt.UTC)).astimezone(NY).date()
        total = 0.0
        for f in self.fills:
            if (
                f.action == "buy"
                and dt.datetime.fromisoformat(f.time).astimezone(NY).date() == today
            ):
                total += f.qty * f.price + (f.fee or 0.0)
        return round(total, 2)

    def polymarket_cash(self) -> float | None:
        """Cash left in your Polymarket account: the balance you entered, minus Polymarket buys
        you recorded since, plus sells and winning payouts of those (None: no balance given)."""
        s = self.settings
        if s.polymarket_balance <= 0:
            return None
        since = s.polymarket_balance_at or None
        cash = s.polymarket_balance
        held: dict[tuple[str, str], int] = {}
        for f in self.fills:
            if venue_of(f.market_ticker) != "polymarket":
                continue
            if since is not None and _utc(f.time) < _utc(since):
                continue
            fee = f.fee or 0.0
            if f.action == "buy":
                cash -= f.qty * f.price + fee
                held[(f.market_ticker, f.side)] = held.get((f.market_ticker, f.side), 0) + f.qty
            else:
                cash += f.qty * f.price - fee
                held[(f.market_ticker, f.side)] = held.get((f.market_ticker, f.side), 0) - f.qty
        for (ticker, side), q in held.items():
            if q > 0 and self.results.get(ticker) == side:
                cash += q  # each winning share pays $1
        return round(cash, 2)

    def unsettled_tickers(self) -> list[str]:
        return sorted(
            {
                f.market_ticker
                for f in self.fills
                if f.market_ticker not in self.results
                and self._open_qty(f.market_ticker, f.side) > 0
            }
        )

    def positions(self, quotes: dict[str, dict[str, Any]], threshold: float) -> dict[str, Any]:
        """Positions with live marks, settlement and a sell-or-hold suggestion.

        ``quotes`` maps market ticker to the live bucket row (bid, ask, p_signal) for the
        markets the strategy is currently pricing.
        """
        groups: dict[tuple[str, str], list[Fill]] = {}
        for f in self.fills:
            groups.setdefault((f.market_ticker, f.side), []).append(f)
        rows = []
        tot: dict[str, float] = {
            "realised": 0.0,
            "unrealised": 0.0,
            "settled_bets": 0,
            "won": 0,
            "stated": 0.0,
            "n_stated": 0,
        }
        for (ticker, side), fs in sorted(groups.items()):
            bq = sum(f.qty for f in fs if f.action == "buy")
            bc = sum(f.qty * f.price + (f.fee or 0.0) for f in fs if f.action == "buy")
            sq = sum(f.qty for f in fs if f.action == "sell")
            sp = sum(f.qty * f.price - (f.fee or 0.0) for f in fs if f.action == "sell")
            open_qty = bq - sq
            row: dict[str, Any] = {
                "market_ticker": ticker,
                "side": side,
                "bought": bq,
                "avg_cost": bc / bq if bq else None,
                "sold": sq,
                "open": open_qty,
                "cost": round(bc, 2),
            }
            res = self.results.get(ticker)
            q = quotes.get(ticker)
            if res is not None:
                payout = open_qty * (1.0 if res == side else 0.0)
                pnl = sp + payout - bc
                row |= {
                    "status": "settled",
                    "result": res,
                    "won": res == side,
                    "pnl": round(pnl, 2),
                }
                tot["realised"] += pnl
                if open_qty > 0:
                    tot["settled_bets"] += 1
                    tot["won"] += int(res == side)
                    stated = [
                        f.win_prob for f in fs if f.action == "buy" and f.win_prob is not None
                    ]
                    if stated:
                        tot["stated"] += sum(stated) / len(stated)
                        tot["n_stated"] += 1
            elif open_qty <= 0:
                pnl = sp - bc
                row |= {"status": "closed", "pnl": round(pnl, 2)}
                tot["realised"] += pnl
            else:
                row["status"] = "open"
                if q is not None:
                    sell_price = q["yes_bid"] if side == "yes" else 1.0 - q["yes_ask"]
                    p_side = q["p_signal"] if side == "yes" else 1.0 - q["p_signal"]
                    fee_pc = (
                        fee_for(sell_price, open_qty, venue_of(ticker)) / open_qty
                        if 0 < sell_price < 1
                        else 0.0
                    )
                    value_now = open_qty * max(sell_price, 0.0) - (fee_pc * open_qty)
                    unreal = sp + value_now - bc
                    tot["unrealised"] += unreal
                    gap = (sell_price - fee_pc) - p_side
                    if sell_price > 0 and gap > threshold:
                        advice = (
                            "SELL",
                            f"The bid ({sell_price * 100:.0f}¢) is {gap * 100:.1f}¢ above what the "
                            f"model thinks the contract is worth ({p_side * 100:.0f}% chance).",
                        )
                    else:
                        advice = (
                            "HOLD",
                            f"Model chance {p_side * 100:.0f}% against a sell price of "
                            f"{sell_price * 100:.0f}¢ after fee: holding is worth more.",
                        )
                    row |= {
                        "sell_price": sell_price,
                        "p_side": p_side,
                        "value_now": round(value_now, 2),
                        "pnl": round(unreal, 2),
                        "advice": advice[0],
                        "advice_why": advice[1],
                    }
                else:
                    row |= {
                        "advice": "HOLD",
                        "advice_why": "No live forecast for this market right now; the tested "
                        "strategy holds to settlement.",
                    }
            rows.append(row)
        return {
            "positions": rows,
            "realised_pnl": round(tot["realised"], 2),
            "unrealised_pnl": round(tot["unrealised"], 2),
            "settled_bets": tot["settled_bets"],
            "won": tot["won"],
            "win_rate": tot["won"] / tot["settled_bets"] if tot["settled_bets"] else None,
            "avg_stated": tot["stated"] / tot["n_stated"] if tot["n_stated"] else None,
        }

    def summary(self, quotes: dict[str, dict[str, Any]], threshold: float) -> dict[str, Any]:
        return {
            "settings": asdict(self.settings),
            "spent_today": self.spent_today(),
            "polymarket_cash": self.polymarket_cash(),
            "fills": [asdict(f) for f in reversed(self.fills)],
            **self.positions(quotes, threshold),
        }


__all__ = ["Account", "Fill", "Settings", "fee_for", "size_ticket", "venue_of"]
