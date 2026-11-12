"""Same-day truncation wrapper: condition any model on ``T >= max observed so far``."""

from __future__ import annotations

import datetime as dt

import polars as pl

from kwe.models.base import Features, Model, is_num
from kwe.models.pmf import Pmf, soft_floor


def observed_floor(features: Features) -> int | None:
    """Integer floor implied by observations public at the decision time.

    ASOS temperatures are whole °F internally; METAR reports them in 0.1 °C, so rounding the
    back-converted value recovers the integer °F that the climate report is built from.
    """
    v = features.get("obs_max")
    if not is_num(v):
        return None
    return round(float(v))  # type: ignore[arg-type]


class SameDayTruncated(Model):
    """Wraps a model; the output pmf is conditioned on ``T >= observed floor`` (soft floor)."""

    def __init__(self, inner: Model) -> None:
        super().__init__(inner.cfg)
        self.inner = inner
        self.model_id = f"{inner.model_id}+trunc"

    def fit(self, train_df: pl.DataFrame) -> None:
        self.inner.fit(train_df)

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        pmf = self.inner.predict_pmf(features, as_of)
        if pmf is None:
            return None
        floor = observed_floor(features)
        if floor is None:
            return pmf
        return soft_floor(pmf, floor, self.cfg.models.same_day.floor_violation_prob)
