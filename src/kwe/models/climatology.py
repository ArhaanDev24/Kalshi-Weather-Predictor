"""Climatology: smoothed empirical distribution of past highs near the same day of year."""

from __future__ import annotations

import datetime as dt

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.models.base import Features, Model
from kwe.models.pmf import Pmf, from_counts

DAYS_IN_YEAR = 365.25
KNOWN_LAG = dt.timedelta(hours=36)  # a day's high is treated as known 36h after the day starts


class Climatology(Model):
    """±``window_days`` around the day of year, using only days known before ``as_of``."""

    model_id = "climatology"

    def __init__(self, cfg: Config, history: pl.DataFrame) -> None:
        super().__init__(cfg)
        h = history.drop_nulls("tmax_f_cli").sort("date")
        self._dates = h["date"].to_numpy().astype("datetime64[D]")
        self._doy = h["date"].dt.ordinal_day().to_numpy().astype(np.float64)
        self._tmax = h["tmax_f_cli"].to_numpy().astype(np.float64)

    def fit(self, train_df: pl.DataFrame) -> None:
        """Nothing to fit: the history is filtered by ``as_of`` at prediction time."""

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        c = self.cfg.models.climatology
        date: dt.date = features["date"]
        cutoff = np.datetime64((as_of - KNOWN_LAG).date())
        doy = float(date.timetuple().tm_yday)
        dist = np.abs(self._doy - doy)
        dist = np.minimum(dist, DAYS_IN_YEAR - dist)
        mask = (self._dates < cutoff) & (dist <= c.window_days)
        if mask.sum() < 30:
            return None
        return from_counts(self._tmax[mask], self.lo, self.hi, c.smoothing_sd_f)
