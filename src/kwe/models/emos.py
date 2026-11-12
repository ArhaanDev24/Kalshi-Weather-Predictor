"""EMOS / non-homogeneous Gaussian regression (Gneiting et al., 2005).

    T ~ N(a + b * ens_mean + c * MOS [+ g * obs_max],  exp(d + e * log ens_var))

fit separately per decision time by minimising the closed-form Gaussian CRPS over a rolling
training window. ``obs_max`` (max observed so far) enters only for same-day decision times.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import numpy as np
import polars as pl
from scipy.optimize import minimize

from kwe.config import Config
from kwe.eval.scores import crps_normal
from kwe.models.base import Features, Model, is_num
from kwe.models.pmf import Pmf, from_normal

MIN_VAR = 0.25


def ensemble_stats(features: Features) -> tuple[float, float] | None:
    """(mean, variance) of the bias-corrected ensemble, precomputed point-in-time."""
    if not (is_num(features.get("ens_mean")) and is_num(features.get("ens_var"))):
        return None
    return float(features["ens_mean"]), float(features["ens_var"])


class Emos(Model):
    model_id = "emos"

    def __init__(
        self,
        cfg: Config,
        mos_col: str,
        same_day_ids: set[str],
        *,
        use_obs: bool = True,
    ) -> None:
        super().__init__(cfg)
        self.mos_col = mos_col
        self.same_day_ids = same_day_ids if use_obs else set()
        self.params: dict[str, np.ndarray[Any, np.dtype[np.float64]]] = {}

    def _design(self, f: Features) -> tuple[np.ndarray[Any, Any], float] | None:
        stats = ensemble_stats(f)
        if stats is None:
            return None
        mean, var = stats
        mos = float(f[self.mos_col]) if is_num(f.get(self.mos_col)) else mean
        x = [1.0, mean, mos]
        if f["decision_id"] in self.same_day_ids:
            if not is_num(f.get("obs_max")):
                return None
            x.append(float(f["obs_max"]))
        return np.array(x), float(np.log(var))

    @staticmethod
    def _split(theta: np.ndarray[Any, Any], k: int) -> tuple[np.ndarray[Any, Any], float, float]:
        return theta[:k], float(theta[k]), float(theta[k + 1])

    def fit(self, train_df: pl.DataFrame) -> None:
        self.params.clear()
        e = self.cfg.models.emos
        if train_df.is_empty():
            return
        cutoff = train_df["date"].max() - dt.timedelta(days=e.train_days)  # type: ignore[operator]
        recent = train_df.filter(pl.col("date") >= cutoff)
        for (did,), g in recent.group_by(["decision_id"]):
            xs, lv, ys = [], [], []
            for row in g.iter_rows(named=True):
                d = self._design(row)
                if d is not None:
                    xs.append(d[0])
                    lv.append(d[1])
                    ys.append(float(row["tmax_f"]))
            if len(ys) < e.min_train:
                continue
            x, logv, y = np.vstack(xs), np.array(lv), np.array(ys)
            k = x.shape[1]
            beta0, *_ = np.linalg.lstsq(x, y, rcond=None)
            resid = y - x @ beta0
            theta0 = np.concatenate([beta0, [np.log(max(resid.var(), MIN_VAR)), 0.0]])

            def loss(
                theta: np.ndarray[Any, Any], x: Any = x, logv: Any = logv, y: Any = y, k: int = k
            ) -> float:
                beta, d0, e0 = self._split(theta, k)
                sigma = np.sqrt(np.exp(np.clip(d0 + e0 * logv, -4.0, 8.0)))
                return float(crps_normal(x @ beta, sigma, y).mean())

            res = minimize(loss, theta0, method="L-BFGS-B")
            self.params[str(did)] = res.x if res.success or res.fun < loss(theta0) else theta0

    def predict_normal(self, features: Features) -> tuple[float, float] | None:
        theta = self.params.get(features["decision_id"])
        d = self._design(features)
        if theta is None or d is None:
            return None
        x, logv = d
        beta, d0, e0 = self._split(theta, x.size)
        sigma = float(np.sqrt(np.exp(np.clip(d0 + e0 * logv, -4.0, 8.0))))
        return float(x @ beta), sigma

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        ms = self.predict_normal(features)
        if ms is None:
            return None
        return from_normal(ms[0], ms[1], self.lo, self.hi)
