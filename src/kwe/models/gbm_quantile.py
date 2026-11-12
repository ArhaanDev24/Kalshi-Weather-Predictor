"""Gradient-boosted quantile regression (LightGBM) -> monotone quantiles -> pmf.

One booster per quantile level predicts the residual ``T - ens_mean``. Predicted quantiles are
sorted (rearrangement) to enforce monotonicity and interpolated to a CDF with Gaussian tails.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import lightgbm as lgb
import numpy as np
import polars as pl

from kwe.config import Config
from kwe.models.base import Features, Model, is_num
from kwe.models.emos import ensemble_stats
from kwe.models.pmf import Pmf, from_quantiles


class GbmQuantile(Model):
    model_id = "gbm"

    def __init__(self, cfg: Config, feature_cols: list[str]) -> None:
        super().__init__(cfg)
        self.feature_cols = feature_cols
        self.boosters: list[Any] = []

    def _row(self, f: Features) -> tuple[np.ndarray[Any, Any], float] | None:
        stats = ensemble_stats(f)
        if stats is None:
            return None
        mean, var = stats
        vals = [float(f[c]) if is_num(f.get(c)) else np.nan for c in self.feature_cols]
        # Express level features relative to the ensemble mean so trees learn corrections.
        rel = [
            v - mean if c.startswith(("f_", "obs_")) else v
            for c, v in zip(self.feature_cols, vals, strict=True)
        ]
        return np.array([*rel, mean, np.sqrt(var)]), mean

    def fit(self, train_df: pl.DataFrame) -> None:
        self.boosters = []
        g = self.cfg.models.gbm
        xs, ys = [], []
        for row in train_df.iter_rows(named=True):
            r = self._row(row)
            if r is not None:
                xs.append(r[0])
                ys.append(float(row["tmax_f"]) - r[1])
        if len(ys) < 10 * g.min_child_samples:
            return
        x, y = np.vstack(xs), np.array(ys)
        for q in g.quantiles:
            m = lgb.LGBMRegressor(
                objective="quantile",
                alpha=q,
                num_leaves=g.num_leaves,
                n_estimators=g.n_estimators,
                learning_rate=g.learning_rate,
                min_child_samples=g.min_child_samples,
                subsample=0.8,
                subsample_freq=1,
                colsample_bytree=0.8,
                random_state=self.cfg.seed,
                n_jobs=2,
                verbose=-1,
                deterministic=True,
                force_row_wise=True,
            )
            m.fit(x, y)
            self.boosters.append(m)

    def predict_quantiles(self, features: Features) -> np.ndarray[Any, Any] | None:
        r = self._row(features)
        if r is None or not self.boosters:
            return None
        x = r[0].reshape(1, -1)
        q = np.array([float(b.predict(x)[0]) for b in self.boosters]) + r[1]
        return np.sort(q)

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        q = self.predict_quantiles(features)
        if q is None:
            return None
        return from_quantiles(np.array(self.cfg.models.gbm.quantiles), q, self.lo, self.hi)
