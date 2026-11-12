"""Engine behaviour and leak tests 2 and 3 on a small synthetic market.

The synthetic world is used only to test the machinery (it never enters the research
pipeline): each day has a true mean; the model knows it, the market sees it with noise (and is
calibrated for that noise) and quotes a 2-cent spread, so the model has a genuine edge by
construction.
"""

from __future__ import annotations

import datetime as dt

import numpy as np
import polars as pl
import pytest

from kwe.backtest.engine import BtParams, random_entry_baseline, run_backtest
from kwe.backtest.metrics import summarize
from kwe.markets.fees import FeeRule, FeeSchedule, taker_fee
from kwe.models.pmf import from_normal

UTC = dt.UTC
FEES = FeeSchedule(FeeRule(dt.datetime.min.replace(tzinfo=UTC), "quadratic", 1.0))
PRIOR_SD = 3.0
EDGES = [(None, 57), (58, 59), (60, 61), (62, 63), (64, 65), (66, None)]


def make_panel(n_days: int = 300, seed: int = 0, market_noise: float = 2.0) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_days):
        date = dt.date(2024, 1, 1) + dt.timedelta(days=i)
        mu = 61.0 + rng.normal(0, PRIOR_SD)
        temp = round(mu + rng.normal(0, 2.0))
        model = from_normal(mu, 2.0, 20, 100)
        # The market is *rational but less informed*: it sees the day's mean with noise and
        # forms the Bayesian posterior given the climatological prior N(61, 3). A market that
        # were overconfident, or ignored climatology, could be beaten by a forecast with no
        # day-specific information, which would make the shuffled-model null meaningless.
        signal = mu + rng.normal(0, market_noise)
        w = PRIOR_SD**2 / (PRIOR_SD**2 + market_noise**2)
        post_sd = float(np.sqrt(2.0**2 + w * market_noise**2))
        market = from_normal(61.0 + w * (signal - 61.0), post_sd, 20, 100)
        ts = dt.datetime.combine(date, dt.time(17), tzinfo=UTC)
        for k, (lo, hi) in enumerate(EDGES):
            pm = market.prob(lo, hi)
            bid = float(np.clip(round(pm - 0.01, 2), 0.0, 0.98))
            ask = float(np.clip(round(pm + 0.01, 2), 0.02, 1.0))
            inside = (lo is None or temp >= lo) and (hi is None or temp <= hi)
            rows.append(
                {
                    "city": "nyc",
                    "date": date,
                    "decision_id": "D 12:00",
                    "decision_ts": ts,
                    "event_ticker": f"KXTEST-{i}",
                    "market_ticker": f"KXTEST-{i}-{k}",
                    "lower_f": lo,
                    "upper_f": hi,
                    "exhaustive": True,
                    "result": "yes" if inside else "no",
                    "yes_bid": bid,
                    "yes_ask": ask,
                    "window_volume": 5000.0,
                    "p_model": model.prob(lo, hi),
                    "temp": temp,
                }
            )
    return pl.DataFrame(rows, infer_schema_length=None).with_columns(
        pl.col("decision_ts").cast(pl.Datetime("us", "UTC"))
    )


def params(**kw) -> BtParams:
    base = dict(
        strategy_id="t",
        bankroll=10_000.0,
        kelly_fraction=0.25,
        edge_threshold=0.03,
        max_event_fraction=0.05,
        max_day_fraction=0.10,
        liquidity_fraction=0.10,
        min_price=0.02,
        max_price=0.98,
    )
    return BtParams(**{**base, **kw})


def total(trades: pl.DataFrame) -> float:
    return float(trades["pnl"].sum())


@pytest.fixture(scope="module")
def panel() -> pl.DataFrame:
    return make_panel()


def test_engine_makes_money_when_model_is_truly_better(panel):
    trades = run_backtest(panel, FEES, params())
    assert trades.height > 100
    assert total(trades) > 0
    assert (trades["edge"] > 0.03 - 1e-9).all()  # signal rule respected


def test_fills_are_at_the_ask_with_exact_fees(panel):
    trades = run_backtest(panel, FEES, params())
    quotes = {r["market_ticker"]: r for r in panel.iter_rows(named=True)}
    for t in trades.head(50).iter_rows(named=True):
        q = quotes[t["market_ticker"]]
        expected = q["yes_ask"] if t["side"] == "yes" else round(1 - q["yes_bid"], 6)
        assert t["price"] == pytest.approx(expected)  # never the mid
        assert t["fee"] == pytest.approx(taker_fee(t["price"], t["qty"]))
        payoff = 1.0 if t["side"] == t["result"] else 0.0
        assert t["pnl"] == pytest.approx(t["qty"] * (payoff - t["price"]) - t["fee"])
        assert t["qty"] == int(t["qty"]) and t["qty"] >= 1


def test_risk_and_liquidity_caps_bind(panel):
    p = params()
    trades = run_backtest(panel, FEES, p)
    per_event = trades.group_by("event_ticker").agg(pl.col("cost").sum())["cost"]
    assert per_event.max() <= p.max_event_fraction * p.bankroll + 1e-6
    thin = panel.with_columns(window_volume=pl.lit(30.0))
    capped = run_backtest(thin, FEES, p)
    assert capped["qty"].max() <= 3.0  # 10% of 30 contracts
    assert (capped["qty"] <= capped["qty_desired"]).all()
    none = run_backtest(panel.with_columns(window_volume=pl.lit(0.0)), FEES, p)
    assert none.height == 0


def test_higher_costs_reduce_pnl_and_trades(panel):
    base = run_backtest(panel, FEES, params())
    slipped = run_backtest(panel, FEES, params(extra_slippage=0.02))
    pricey = run_backtest(panel, FEES, params(fee_multiplier=3.0))
    assert slipped.height < base.height and total(slipped) < total(base)
    assert pricey.height <= base.height and total(pricey) < total(base)


def test_leak_shuffled_model_collapses_to_no_skill(panel):
    """Leak test 2: a model whose forecasts are shuffled across days (what a model trained on
    shuffled labels amounts to: right climatology, no day-specific information) must lose its
    edge and earn about minus trading costs against a market that is still informed. If it
    kept making money, profits would not be coming from forecasts matched to their own days.

    (Shuffling the *outcomes* instead would not be a valid null: it also makes the market's
    prices uninformative, so fading confident prices would look profitable.)"""
    real = run_backtest(panel, FEES, params())
    rng = np.random.default_rng(7)
    events = panel["event_ticker"].unique(maintain_order=True).to_list()
    probs = {e: g["p_model"].to_list() for (e,), g in panel.group_by(["event_ticker"])}
    totals = []
    for _ in range(20):
        perm = rng.permutation(len(events))
        col = []
        for r in panel.iter_rows(named=True):
            src = events[perm[events.index(r["event_ticker"])]]
            col.append(probs[src][int(r["market_ticker"].rsplit("-", 1)[1])])
        shuffled = panel.with_columns(p_model=pl.Series(col))
        totals.append(total(run_backtest(shuffled, FEES, params())))
    assert total(real) > 0
    assert np.mean(totals) < 0  # no skill: pays spread, fees, adverse selection
    assert total(real) > np.max(totals)
    # The random-entry baseline (same trades, random market/side) also earns < 0.
    rand = random_entry_baseline(panel, real, FEES, params(), reps=30, seed=1)
    assert rand.mean() < 0 < total(real)


def test_leak_shifting_prices_one_interval_changes_results(panel):
    """Leak test 3: quotes are read as-of the decision. Replacing each day's quotes with the
    next snapshot's (a one-interval shift) must change trades and P&L; if nothing changed,
    the engine would not actually be using decision-time prices."""
    base = run_backtest(panel, FEES, params())
    by_event = panel.sort("decision_ts").with_columns(
        k=pl.col("market_ticker").str.split("-").list.last()
    )
    shifted = (
        by_event.with_columns(
            yes_bid=pl.col("yes_bid").shift(-1).over("k"),
            yes_ask=pl.col("yes_ask").shift(-1).over("k"),
        )
        .drop_nulls(["yes_bid", "yes_ask"])
        .drop("k")
    )
    moved = run_backtest(shifted, FEES, params())
    assert moved.height != base.height
    assert total(moved) != pytest.approx(total(base))
    # The set of (market, side, price) fills is different, not merely re-ordered.
    key = ["market_ticker", "side", "price"]
    assert base.select(key).join(moved.select(key), on=key, how="anti").height > 0


def test_no_edge_no_profit():
    """If the model equals the market's belief there is nothing to trade above the threshold."""
    p = make_panel(market_noise=0.0)
    assert run_backtest(p, FEES, params()).height == 0


def test_summary_metrics_and_cis(panel):
    trades = run_backtest(panel, FEES, params())
    cal = sorted(set(panel["date"].to_list()))
    s = summarize(trades, cal, bankroll=10_000.0, reps=200, block=7, seed=0)
    assert s["n_trades"] == trades.height
    assert s["total_pnl"] == pytest.approx(total(trades))
    assert s["total_pnl_lo"] < s["total_pnl"] < s["total_pnl_hi"]
    assert 0 <= s["hit_rate"] <= 1 and s["roi_on_deployed"] > 0
    assert s["avg_predicted_edge"] > 0
