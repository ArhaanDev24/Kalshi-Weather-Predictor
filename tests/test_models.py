from __future__ import annotations

import datetime as dt

import numpy as np
import polars as pl
import pytest

from kwe.models.base import Model, walk_forward
from kwe.models.climatology import Climatology
from kwe.models.emos import Emos
from kwe.models.mos_baseline import MosBaseline
from kwe.models.pmf import Pmf, from_normal
from kwe.models.raw_ensemble import RawEnsemble
from kwe.models.same_day import SameDayTruncated

UTC = dt.UTC
SAME_DAY = {"D 15:00"}


def synthetic_decisions(n: int = 500, seed: int = 0) -> pl.DataFrame:
    """Toy decision table (tests only): truth = 2 + ens_mean + noise; MOS is noisier."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        date = dt.date(2023, 1, 1) + dt.timedelta(days=i)
        signal = 60 + 15 * np.sin(2 * np.pi * i / 365.25) + rng.normal(0, 4)
        truth = round(2.0 + signal + rng.normal(0, 2.0))
        for did, hour, same in (("D-1 20:00", -4, False), ("D 15:00", 20, True)):
            ts = dt.datetime.combine(date, dt.time(0), tzinfo=UTC) + dt.timedelta(hours=hour)
            obs = float(truth - abs(rng.normal(0, 1.0))) if same else None
            rows.append(
                {
                    "city": "nyc",
                    "date": date,
                    "decision_id": did,
                    "decision_ts": ts,
                    "f_a": signal + rng.normal(0, 0.5),
                    "f_b": signal + 1.5 + rng.normal(0, 0.5),
                    "ens_mean": signal,
                    "ens_var": 1.0 + rng.random(),
                    "obs_max": obs,
                    "tmax_f": truth,
                    "known_at": dt.datetime.combine(date, dt.time(0), tzinfo=UTC)
                    + dt.timedelta(hours=36),
                }
            )
    return pl.DataFrame(rows, infer_schema_length=None).with_columns(
        pl.col("decision_ts").cast(pl.Datetime("us", "UTC")),
        pl.col("known_at").cast(pl.Datetime("us", "UTC")),
        pl.col("obs_max").cast(pl.Float64),
    )


class Recorder(Model):
    """Records what each fold was trained on."""

    model_id = "recorder"
    fits: list[tuple[dt.date, dt.datetime]] = []  # noqa: RUF012
    dates: list[set[dt.date]] = []  # noqa: RUF012

    def fit(self, train_df: pl.DataFrame) -> None:
        if train_df.height:
            Recorder.fits.append((train_df["date"].max(), train_df["known_at"].max()))
            Recorder.dates.append(set(train_df["date"].to_list()))

    def predict_pmf(self, features, as_of):
        return Pmf(60, np.ones(1))


def test_walk_forward_never_trains_on_the_future(cfg):
    df = synthetic_decisions()
    Recorder.fits = []
    first, last = dt.date(2023, 9, 1), dt.date(2024, 3, 1)
    out = walk_forward(cfg, df, lambda: Recorder(cfg), first_date=first, last_date=last)
    assert out.height == df.filter(pl.col("date").is_between(first, last)).height
    step = dt.timedelta(days=cfg.models.walk_forward.retrain_every_days)
    assert len(Recorder.fits) == -(-((last - first).days + 1) // step.days)  # one fit per fold
    fold = first
    for max_date, max_known in Recorder.fits:
        first_decision = df.filter(pl.col("date") >= fold)["decision_ts"].min()
        assert max_date < fold  # only earlier event dates
        assert max_known <= first_decision  # whose labels were already public
        fold += step


def test_walk_forward_excludes_labels_not_yet_known(cfg):
    """A label that only becomes known after the fold starts must not be trained on, even
    though its event date is earlier."""
    df = synthetic_decisions(200)
    late = dt.date(2023, 5, 28)
    df = df.with_columns(
        known_at=pl.when(pl.col("date") == late)
        .then(pl.lit(dt.datetime(2023, 12, 1, tzinfo=UTC)).cast(pl.Datetime("us", "UTC")))
        .otherwise(pl.col("known_at"))
    )
    Recorder.fits, Recorder.dates = [], []
    walk_forward(
        cfg,
        df,
        lambda: Recorder(cfg),
        first_date=dt.date(2023, 6, 1),
        last_date=dt.date(2023, 6, 20),
    )
    # First decision of the fold is May 31 20:00Z (D-1 20:00 for June 1). Labels are public
    # 36h after their day starts, so May 30 (public May 31 12:00Z) is the latest usable date;
    # May 31 is not yet known, and neither is the artificially late May 28.
    assert Recorder.fits[0][0] == dt.date(2023, 5, 30)
    assert dt.date(2023, 5, 31) not in Recorder.dates[0]
    assert late not in Recorder.dates[0]
    assert dt.date(2023, 5, 27) in Recorder.dates[0]
    assert Recorder.fits[0][1] <= dt.datetime(2023, 5, 31, 20, tzinfo=UTC)


def test_emos_learns_bias_and_is_calibrated(cfg):
    df = synthetic_decisions(700)
    train, test = (
        df.filter(pl.col("date") < dt.date(2024, 6, 1)),
        df.filter(pl.col("date") >= dt.date(2024, 6, 1)),
    )
    model = Emos(cfg, "f_a", SAME_DAY, use_obs=False)
    model.fit(train)
    z = []
    for r in test.filter(pl.col("decision_id") == "D-1 20:00").iter_rows(named=True):
        mu, sigma = model.predict_normal(r)
        z.append((r["tmax_f"] - mu) / sigma)
        pmf = model.predict_pmf(r, r["decision_ts"])
        assert abs(pmf.p.sum() - 1) < 1e-9
    z = np.array(z)
    assert abs(z.mean()) < 0.25  # the +2 bias was learned
    assert 0.8 < z.std() < 1.25  # predictive spread matches the errors
    assert (
        model.predict_pmf(
            {"decision_id": "unknown", "ens_mean": 1.0, "ens_var": 1.0},
            dt.datetime(2024, 1, 1, tzinfo=UTC),
        )
        is None
    )


def test_emos_uses_observed_max_on_same_day_decisions(cfg):
    df = synthetic_decisions(700)
    with_obs = Emos(cfg, "f_a", SAME_DAY)
    without = Emos(cfg, "f_a", SAME_DAY, use_obs=False)
    train = df.filter(pl.col("date") < dt.date(2024, 6, 1))
    with_obs.fit(train)
    without.fit(train)
    row = df.filter(
        (pl.col("decision_id") == "D 15:00") & (pl.col("date") == dt.date(2024, 7, 1))
    ).row(0, named=True)
    assert with_obs.predict_normal(row)[1] < without.predict_normal(row)[1]  # sharper
    row_no_obs = {**row, "obs_max": None}
    assert with_obs.predict_pmf(row_no_obs, row["decision_ts"]) is None  # needs its input


def test_same_day_wrapper_applies_soft_floor(cfg):
    class Fixed(Model):
        model_id = "fixed"

        def fit(self, train_df):
            pass

        def predict_pmf(self, features, as_of):
            return from_normal(60.0, 3.0, self.lo, self.hi)

    wrapped = SameDayTruncated(Fixed(cfg))
    assert wrapped.model_id == "fixed+trunc"
    now = dt.datetime(2024, 1, 1, tzinfo=UTC)
    free = wrapped.predict_pmf({"obs_max": None}, now)
    floored = wrapped.predict_pmf({"obs_max": 62.6}, now)  # rounds to 63
    eps = cfg.models.same_day.floor_violation_prob
    assert free.prob(None, 62) > 0.7
    assert floored.prob(None, 62) == pytest.approx(eps)
    assert floored.prob(63, None) == pytest.approx(1 - eps)


def test_climatology_only_uses_days_known_before_as_of(cfg):
    dates = [dt.date(2015, 1, 1) + dt.timedelta(days=i) for i in range(365 * 8)]
    hist = pl.DataFrame({"date": dates, "tmax_f_cli": [50] * len(dates)}).with_columns(
        tmax_f_cli=pl.when(pl.col("date") >= dt.date(2022, 6, 1)).then(90).otherwise(50)
    )
    model = Climatology(cfg, hist)
    target = {"date": dt.date(2022, 6, 20)}
    before = model.predict_pmf(target, dt.datetime(2022, 6, 1, tzinfo=UTC))
    after = model.predict_pmf(target, dt.datetime(2022, 12, 31, tzinfo=UTC))
    assert before.mean() == pytest.approx(50, abs=0.5)  # the hot June 2022 is not yet known
    assert after.mean() > 52


def test_mos_baseline_and_raw_ensemble_fit_and_predict(cfg):
    df = synthetic_decisions(500)
    train = df.filter(pl.col("date") < dt.date(2024, 3, 1))
    row = df.filter(pl.col("date") == dt.date(2024, 4, 1)).row(0, named=True)
    mos = MosBaseline(cfg, ["f_a"])
    mos.fit(train)
    p = mos.predict_pmf(row, row["decision_ts"])
    assert abs(p.p.sum() - 1) < 1e-9
    assert p.mean() == pytest.approx(row["f_a"] + 2.0, abs=1.0)  # error dist carries the bias
    ens = RawEnsemble(cfg, ["f_a", "f_b"])
    ens.fit(train)
    q = ens.predict_pmf(row, row["decision_ts"])
    assert abs(q.p.sum() - 1) < 1e-9
    assert ens.bias[("D-1 20:00", "f_b")] - ens.bias[("D-1 20:00", "f_a")] == pytest.approx(
        1.5, abs=0.2
    )
    assert mos.predict_pmf({**row, "f_a": None}, row["decision_ts"]) is None
