from __future__ import annotations

import numpy as np
import pytest

from kwe.backtest.accounting import Fill, exit_pnl, payout, settle
from kwe.backtest.bootstrap import block_bootstrap, block_indices
from kwe.backtest.deflated_sharpe import deflated_sharpe, expected_max_sharpe, probabilistic_sharpe
from kwe.backtest.execution import Quote, entry_price, exit_price
from kwe.backtest.metrics import max_drawdown, sharpe
from kwe.backtest.sizing import kelly_event, kelly_single


# ------------------------------------------------------------------ execution
def test_buy_yes_at_ask_and_no_at_one_minus_bid():
    q = Quote(yes_bid=0.40, yes_ask=0.44)
    assert entry_price(q, "yes") == pytest.approx(0.44)
    assert entry_price(q, "no") == pytest.approx(0.60)
    mid = 0.42
    assert entry_price(q, "yes") > mid and entry_price(q, "no") > 1 - mid   # never at mid
    assert entry_price(q, "yes", extra_slippage=0.01) == pytest.approx(0.45)
    assert exit_price(q, "yes") == pytest.approx(0.40)
    assert exit_price(q, "no") == pytest.approx(0.56)


def test_empty_book_sides_are_untradable():
    assert entry_price(Quote(0.0, 1.0), "yes") is None
    assert entry_price(Quote(0.0, 0.05), "no") is None        # no YES bid -> cannot buy NO
    assert entry_price(Quote(None, None), "yes") is None
    assert entry_price(Quote(0.97, 0.99), "yes", max_price=0.98) is None
    with pytest.raises(ValueError):
        entry_price(Quote(0.4, 0.5), "maybe")


# ----------------------------------------------------------------- accounting
def test_pnl_hand_computed_cases():
    win = Fill("M", "yes", qty=10, price=0.40, fee=0.17)
    assert settle(win, "yes") == pytest.approx(10 * 0.60 - 0.17)      # +5.83
    assert settle(win, "no") == pytest.approx(-10 * 0.40 - 0.17)      # -4.17
    no = Fill("M", "no", qty=4, price=0.75, fee=0.06)
    assert settle(no, "no") == pytest.approx(4 * 0.25 - 0.06)         # +0.94
    assert settle(no, "yes") == pytest.approx(-3.06)
    assert win.cost == pytest.approx(4.17)
    assert exit_pnl(win, exit_price=0.55, exit_fee=0.18) == pytest.approx(10 * 0.15 - 0.35)
    assert payout("yes", "yes") == 1.0 and payout("no", "yes") == 0.0
    with pytest.raises(ValueError):
        settle(win, "")


# --------------------------------------------------------------------- sizing
def test_kelly_single_bet_matches_closed_form():
    p, c = 0.60, 0.50
    f = kelly_single(p, c)
    assert f == pytest.approx(0.2)
    x = kelly_event(np.array([p, 1 - p]), np.array([[1.0, 0.0]]), np.array([c]))
    assert x[0] * c == pytest.approx(f, abs=1e-4)       # stake fraction = contracts * cost


def test_kelly_no_edge_means_no_bet():
    x = kelly_event(np.array([0.5, 0.5]), np.array([[1.0, 0.0]]), np.array([0.55]))
    assert x[0] == 0.0
    assert kelly_single(0.4, 0.5) == 0.0


def test_kelly_mutually_exclusive_outcomes_match_closed_form():
    """Exclusive outcomes are sized jointly. For bets on a subset S of exclusive outcomes the
    Kelly stakes are f_i = p_i - b * c_i with reserve rate b = (1 - sum_S p) / (1 - sum_S c)
    (the classic horse-race solution). Because the bets hedge each other, each stake is
    *larger* than the corresponding independent single-bet Kelly stake."""
    probs = np.array([0.45, 0.35, 0.20])
    payoff = np.array([[1.0, 0, 0], [0, 1.0, 0]])
    cost = np.array([0.35, 0.25])
    x = kelly_event(probs, payoff, cost)
    stakes = x * cost
    b = (1 - 0.80) / (1 - 0.60)
    assert stakes[0] == pytest.approx(0.45 - b * 0.35, abs=1e-4)      # 0.275
    assert stakes[1] == pytest.approx(0.35 - b * 0.25, abs=1e-4)      # 0.225
    assert stakes[0] > kelly_single(0.45, 0.35) and stakes[1] > kelly_single(0.35, 0.25)

    def growth(v):
        return float(probs @ np.log(1 - v @ cost + v @ payoff))

    for d in (np.array([1e-3, 0]), np.array([0, 1e-3])):
        assert growth(x) >= growth(x + d) - 1e-9 and growth(x) >= growth(x - d) - 1e-9


def test_kelly_accounts_for_existing_position():
    probs = np.array([0.6, 0.4])
    payoff = np.array([[1.0, 0.0]])
    cost = np.array([0.5])
    fresh = kelly_event(probs, payoff, cost)[0]
    held = kelly_event(probs, payoff, cost, base=np.array([0.2, 0.0]))[0]
    assert held < fresh


# ------------------------------------------------------- bootstrap / statistics
def test_block_bootstrap_indices_are_contiguous_blocks():
    rng = np.random.default_rng(0)
    idx = block_indices(100, 7, rng)
    assert idx.size == 100 and idx.min() >= 0 and idx.max() < 100
    steps = np.diff(idx)
    assert (steps == 1).mean() > 0.8


def test_block_bootstrap_matches_theory_for_iid_data():
    rng = np.random.default_rng(1)
    x = rng.normal(1.0, 2.0, 400)
    ci = block_bootstrap(x, lambda a: float(a.mean()), reps=2000, block=1, seed=3)
    assert ci["estimate"] == pytest.approx(x.mean())
    assert ci["lo"] < x.mean() < ci["hi"]
    # With block length 1 this is the ordinary bootstrap: width = 2 * 1.96 * sd / sqrt(n).
    assert ci["hi"] - ci["lo"] == pytest.approx(2 * 1.96 * x.std(ddof=1) / 20, rel=0.08)


def test_block_bootstrap_widens_interval_for_autocorrelated_data():
    rng = np.random.default_rng(5)
    e = rng.normal(0, 1, 600)
    x = np.zeros(600)
    for t in range(1, 600):
        x[t] = 0.7 * x[t - 1] + e[t]
    iid = block_bootstrap(x, lambda a: float(a.mean()), reps=1000, block=1, seed=3)
    blk = block_bootstrap(x, lambda a: float(a.mean()), reps=1000, block=14, seed=3)
    assert (blk["hi"] - blk["lo"]) > 1.5 * (iid["hi"] - iid["lo"])


def test_sharpe_and_drawdown():
    daily = np.array([1.0, -2.0, 0.5, 0.5, -1.0, 3.0])
    assert max_drawdown(daily) == pytest.approx(2.0)
    assert sharpe(daily) == pytest.approx(daily.mean() / daily.std(ddof=1) * np.sqrt(365))


def test_deflated_sharpe_penalises_multiple_testing():
    rng = np.random.default_rng(2)
    r = rng.normal(0.08, 1.0, 500)
    psr = probabilistic_sharpe(r, 0.0)
    assert 0.5 < psr < 1.0
    few = deflated_sharpe(r, np.array([0.02, 0.08]))
    many = deflated_sharpe(r, rng.normal(0.0, 0.08, 200))
    assert many["deflated_sharpe"] < few["deflated_sharpe"] <= psr + 1e-12
    assert expected_max_sharpe(1, 0.1) == 0.0
    assert expected_max_sharpe(100, 0.01) > expected_max_sharpe(10, 0.01) > 0
