from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from kwe.config import Config, Paths
from kwe.live.paper_trader import (
    best_levels,
    current_decision,
    live_config,
    pending_decision,
    recorded_decisions,
    write_logs,
)
from tests.conftest import load_fixture

UTC = dt.UTC


def with_paths(cfg: Config, root: Path) -> Config:
    paths = Paths(
        raw=root / "raw",
        clean=root / "clean",
        features=root / "features",
        results=root / "results",
        paper=root / "paper",
        tables=root / "tables",
        figures=root / "figures",
    )
    return cfg.model_copy(update={"paths": paths})


def test_best_levels_from_recorded_orderbook():
    book = load_fixture("kalshi/orderbook.json")["orderbook_fp"]
    lv = best_levels(book)
    best_no = max(float(p) for p, _ in book["no_dollars"])
    assert lv["yes_ask"] == pytest.approx(1.0 - best_no)  # YES ask = 1 - best NO bid
    assert lv["yes_ask_size"] > 0
    if book.get("yes_dollars"):
        assert lv["yes_bid"] == max(float(p) for p, _ in book["yes_dollars"])
        assert lv["yes_bid"] < lv["yes_ask"]


def test_best_levels_empty_book():
    assert best_levels({}) == {
        "yes_bid": None,
        "yes_bid_size": 0.0,
        "yes_ask": None,
        "yes_ask_size": 0.0,
    }


def test_decision_time_matching_handles_dst(cfg):
    city = cfg.cities["nyc"]
    # 12:00 local is 16:00Z in summer (EDT) and 17:00Z in winter (EST).
    summer, winter = dt.date(2026, 7, 10), dt.date(2026, 1, 10)
    assert (
        current_decision(
            cfg, city, summer, dt.datetime(2026, 7, 10, 16, 2, tzinfo=UTC), force=False
        )
        == "D 12:00"
    )
    assert (
        current_decision(
            cfg, city, winter, dt.datetime(2026, 1, 10, 17, 2, tzinfo=UTC), force=False
        )
        == "D 12:00"
    )
    # The "wrong season" cron firing an hour off must not trade...
    assert (
        current_decision(
            cfg, city, winter, dt.datetime(2026, 1, 10, 16, 2, tzinfo=UTC), force=False
        )
        is None
    )
    # ...unless forced, in which case the latest past decision time is used.
    assert (
        current_decision(cfg, city, winter, dt.datetime(2026, 1, 10, 16, 2, tzinfo=UTC), force=True)
        == "D 07:00"
    )
    # D-1 20:00 for tomorrow's event
    assert (
        current_decision(
            cfg, city, dt.date(2026, 7, 11), dt.datetime(2026, 7, 11, 0, 5, tzinfo=UTC), force=False
        )
        == "D-1 20:00"
    )


def test_decision_timestamps_in_utc(cfg):
    city = cfg.cities["nyc"]
    by_id = {d.id: d for d in cfg.decision_times}
    assert by_id["D-1 20:00"].timestamp(dt.date(2026, 7, 11), city.tz) == dt.datetime(
        2026, 7, 11, 0, 0, tzinfo=UTC
    )
    assert by_id["D 15:00"].timestamp(dt.date(2026, 1, 10), city.tz) == dt.datetime(
        2026, 1, 10, 20, 0, tzinfo=UTC
    )


def test_paper_logs_are_append_only(cfg, tmp_path):
    c = with_paths(cfg, tmp_path)
    now = dt.datetime(2026, 11, 12, 17, 0, 3, tzinfo=UTC)
    order = {
        "run_ts": now,
        "city": "nyc",
        "date": dt.date(2026, 11, 12),
        "decision_id": "D 12:00",
        "event_ticker": "KXHIGHNY-26NOV12",
        "market_ticker": "KXHIGHNY-26NOV12-B61.5",
        "side": "yes",
        "qty": 5.0,
        "qty_desired": 9.0,
        "price": 0.31,
        "fee": 0.08,
        "p_model": 0.4,
        "p_signal": 0.38,
        "edge": 0.054,
        "displayed_depth": 5.0,
        "signal": "gbm",
    }
    out = write_logs(c, now, [order], [], ["a note"])
    assert out["orders"] == 1
    assert (tmp_path / "paper" / "orders" / "20261112T170003Z.parquet").exists()
    summary = (tmp_path / "paper" / "summary" / "2026-11-12.md").read_text()
    assert "BUY YES 5 x KXHIGHNY-26NOV12-B61.5 @ 0.31" in summary and "a note" in summary
    with pytest.raises(FileExistsError):  # an existing log file is never overwritten
        write_logs(c, now, [order], [], [])
    later = now + dt.timedelta(hours=3)
    write_logs(c, later, [], [], [])
    assert summary in (tmp_path / "paper" / "summary" / "2026-11-12.md").read_text()


def test_holdout_guard_logs_once_and_refuses_changed_parameters(cfg, tmp_path):
    from kwe.pipeline_analysis import holdout_guard

    c = with_paths(cfg, tmp_path)
    tables = tmp_path / "tables"
    tables.mkdir(parents=True)
    (tables / "frozen.json").write_text(json.dumps({"signal": "gbm", "edge_threshold": 0.05}))
    assert holdout_guard(c) == "first_and_only_evaluation"
    assert holdout_guard(c) == "reproduction"  # identical settings: allowed
    log = json.loads((tables / "holdout_log.json").read_text())
    assert [e["kind"] for e in log] == ["first_and_only_evaluation", "reproduction"]
    # Changing the strategy after the holdout has been seen is refused...
    (tables / "frozen.json").write_text(json.dumps({"signal": "gbm", "edge_threshold": 0.08}))
    with pytest.raises(RuntimeError, match="already evaluated"):
        holdout_guard(c)
    # ...as is changing any model or backtest setting in the config.
    (tables / "frozen.json").write_text(json.dumps({"signal": "gbm", "edge_threshold": 0.05}))
    tweaked = c.model_copy(
        update={"backtest": c.backtest.model_copy(update={"kelly_fraction": 0.5})}
    )
    with pytest.raises(RuntimeError):
        holdout_guard(tweaked)
    assert len(json.loads((tables / "holdout_log.json").read_text())) == 2


def test_segments_never_overlap(cfg):
    s = cfg.splits
    assert s.start < s.validation_start < s.holdout_start <= s.holdout_end
    assert s.segment(s.holdout_start) == "holdout"
    assert s.segment(s.holdout_start - dt.timedelta(days=1)) == "validation"
    assert s.segment(s.validation_start - dt.timedelta(days=1)) == "train"
    share = ((s.holdout_end - s.holdout_start).days + 1) / ((s.holdout_end - s.start).days + 1)
    assert 0.17 < share < 0.23


def test_late_scheduled_run_records_its_decision_time_once(cfg, tmp_path):
    """GitHub's cron fires hours late: the run must still record, once, and say how late."""
    city = cfg.cities["nyc"]
    date = dt.date(2026, 11, 12)
    noon = next(d for d in cfg.decision_times if d.id == "D 12:00").timestamp(date, city.tz)
    kw = {"event_ticker": "KXHIGHNY-26NOV12"}
    # On time, and a few minutes early, count as the decision time itself.
    assert pending_decision(cfg, city, date, noon, done=set(), **kw) == ("D 12:00", 0.0)
    early = noon - dt.timedelta(minutes=10)
    assert pending_decision(cfg, city, date, early, done=set(), **kw) == ("D 12:00", 0.0)
    # 1 h 46 min late (a real GitHub delay): still recorded as D 12:00, with the delay.
    late = noon + dt.timedelta(minutes=106)
    assert pending_decision(cfg, city, date, late, done=set(), **kw) == ("D 12:00", 106.0)
    # Already recorded: a second late run for the same decision time records nothing.
    done = {("KXHIGHNY-26NOV12", "D 12:00")}
    assert pending_decision(cfg, city, date, late, done=done, **kw) is None
    # Once the next decision time arrives it is the pending one; missed ones are not back-filled.
    three = next(d for d in cfg.decision_times if d.id == "D 15:00").timestamp(date, city.tz)
    assert pending_decision(cfg, city, date, three, done=done, **kw) == ("D 15:00", 0.0)
    # Before the first decision time of an event there is nothing to record.
    first = min(d.timestamp(date, city.tz) for d in cfg.decision_times)
    assert (
        pending_decision(cfg, city, date, first - dt.timedelta(hours=2), done=set(), **kw) is None
    )


def test_recorded_decisions_are_read_from_the_book_logs(cfg, tmp_path):
    c = with_paths(cfg, tmp_path)
    assert recorded_decisions(c) == set()
    now = dt.datetime(2026, 11, 12, 18, 48, tzinfo=dt.UTC)
    book = {
        "run_ts": now,
        "event_ticker": "KXHIGHNY-26NOV12",
        "market_ticker": "KXHIGHNY-26NOV12-B61.5",
        "lower_f": 61,
        "upper_f": 62,
        "yes_bid": 0.3,
        "yes_ask": 0.31,
        "yes_bid_size": 5.0,
        "yes_ask_size": 5.0,
        "p_model": 0.4,
        "p_signal": 0.35,
        "decision_id": "D 12:00",
        "minutes_late": 106.0,
    }
    write_logs(c, now, [], [book], [])
    assert recorded_decisions(c) == {("KXHIGHNY-26NOV12", "D 12:00")}


def test_holdout_refuses_an_experimental_model_variant(cfg, tmp_path):
    from kwe.pipeline_analysis import holdout_guard

    c = with_paths(cfg, tmp_path)
    (tmp_path / "tables").mkdir(parents=True)
    (tmp_path / "tables" / "frozen.json").write_text(json.dumps({"signal": "gbm"}))
    v2 = c.model_copy(
        update={"experimental": c.experimental.model_copy(update={"gbm_nowcast_features": True})}
    )
    with pytest.raises(RuntimeError, match="must not be scored"):
        holdout_guard(v2)
    assert not (tmp_path / "tables" / "holdout_log.json").exists()


def test_live_config_follows_the_adoption_pointer_but_keeps_the_paper_log(cfg, tmp_path):
    c = with_paths(cfg, tmp_path)
    (tmp_path / "tables").mkdir(parents=True)
    assert live_config(c) is c  # no pointer: the frozen configuration is used as is
    (tmp_path / "tables" / "live_variant.json").write_text(json.dumps({"config": "config.v2.yaml"}))
    live = live_config(c)
    assert live.experimental.gbm_nowcast_features is True
    assert live.paths.paper == c.paths.paper  # one paper record, whatever the model
    assert live.cities == c.cities
    # Everything that defines the frozen, holdout-evaluated strategy is identical.
    assert (live.models, live.splits, live.backtest, live.decision_times, live.latency_hours) == (
        c.models,
        c.splits,
        c.backtest,
        c.decision_times,
        c.latency_hours,
    )
