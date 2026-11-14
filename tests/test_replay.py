"""Replay of the recorded data: reproduces the paper and never leaks outcomes.

These tests need the replay bundle built from the pipeline outputs (``kwe sim-bundle``), which
is not part of the repository; they are skipped where it is absent (e.g. in CI).
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from kwe.sim.replay import BUNDLE_DIR, Replay, bucket_label

needs_bundle = pytest.mark.skipif(
    not (BUNDLE_DIR / "panel.parquet").exists(), reason="replay bundle not built"
)


def test_bucket_labels():
    assert bucket_label(None, 74) == "74° or below"
    assert bucket_label(91, None) == "91° or above"
    assert bucket_label(83, 84) == "83-84°"


@pytest.fixture(scope="module")
def rp() -> Replay:
    return Replay()


@needs_bundle
def test_frozen_strategy_reproduces_the_papers_numbers(rp):
    """Re-running the frozen strategy on the recorded panel gives the committed results."""
    for seg in ("validation", "holdout"):
        unit = json.loads(
            (
                BUNDLE_DIR.parents[1] / "reports" / "tables" / f"backtest_corrected_{seg}.json"
            ).read_text()
        )["unit"]
        s = rp.run("nyc", seg).summary()
        assert s["trades"] == unit["n_trades"]
        assert s["pnl_per_contract"] == pytest.approx(unit["pnl_per_contract"], abs=1e-9)


@needs_bundle
def test_frames_never_reveal_unsettled_outcomes(rp):
    run = rp.run("nyc", "holdout")
    for i in range(0, len(run.snapshots), 97):
        f = rp.frame(run, i)
        today = dt.datetime.fromisoformat(f["ts"]).astimezone(run.tz).date()
        event_day = dt.date.fromisoformat(f["event_date"])
        won = [b["won"] for b in f["buckets"]]
        if event_day >= today:
            assert all(w is None for w in won)
        # A trade's P&L is shown only once its event's climate day is over.
        for t in f["tape"]:
            if t["pnl"] is not None:
                assert dt.date.fromisoformat(t["time"][:10]) < today + dt.timedelta(days=1)
        assert f["stats"]["settled"] <= f["stats"]["entered"]


@needs_bundle
def test_running_pnl_reaches_the_full_result_at_the_end(rp):
    run = rp.run("nyc", "holdout")
    last = rp.frame(run, len(run.snapshots) - 1)
    s = run.summary()
    # Everything except the final day's events has settled by the last decision.
    assert last["stats"]["entered"] == s["trades"]
    assert last["stats"]["pnl"] <= s["pnl"] + 1.0


@needs_bundle
def test_custom_settings_and_seek(rp):
    run = rp.run("den", "holdout", "gbm", 0.05, "max10")
    assert run.summary()["signal"] == "gbm" and run.trades.height > 0
    i = rp.index_for_date(run, dt.date(2026, 8, 14))
    f = rp.frame(run, i)
    assert f["event_date"] >= "2026-08-14" and f["settlement_source"] == "TWC"
    with pytest.raises(ValueError):
        rp.run("nyc", "holdout", "nonsense")
