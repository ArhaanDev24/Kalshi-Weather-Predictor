"""Raw multi-model ensemble: bias-corrected members -> Gaussian kernel density -> pmf.

No historical ensemble archive was available (see DECISIONS D-006), so the "ensemble" is the
set of deterministic guidance sources available at the decision time (GFS/NAM MOS, NBM, and
Open-Meteo global models). Each member is bias-corrected with its mean training error; the
kernel bandwidth is the one maximising training log-likelihood.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import numpy as np
import polars as pl

from kwe.config import Config
from kwe.models.base import Features, Model, is_num
from kwe.models.pmf import Pmf, from_mixture

BANDWIDTHS = np.array([0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0])
MIN_MEMBERS = 2


class RawEnsemble(Model):
    model_id = "raw_ensemble"

    def __init__(self, cfg: Config, member_cols: list[str]) -> None:
        super().__init__(cfg)
        self.member_cols = member_cols
        self.bias: dict[tuple[str, str], float] = {}
        self.bandwidth: dict[str, float] = {}

    def _members(self, features: Features) -> np.ndarray[Any, np.dtype[np.float64]]:
        did = features["decision_id"]
        vals = [
            float(features[c]) - self.bias[(did, c)]
            for c in self.member_cols
            if is_num(features.get(c)) and (did, c) in self.bias
        ]
        return np.array(vals)

    def fit(self, train_df: pl.DataFrame) -> None:
        self.bias.clear()
        self.bandwidth.clear()
        min_train = self.cfg.models.error_dist.min_train
        for (did,), g in train_df.group_by(["decision_id"]):
            y = g["tmax_f"].to_numpy().astype(np.float64)
            for c in self.member_cols:
                f = g[c].to_numpy().astype(np.float64)
                ok = np.isfinite(f)
                if ok.sum() >= min_train:
                    self.bias[(str(did), c)] = float(np.mean(f[ok] - y[ok]))
            rows = g.to_dicts()
            mems = [self._members(r) for r in rows]
            keep = [(m, int(t)) for m, t in zip(mems, y, strict=True) if m.size >= MIN_MEMBERS]
            if len(keep) < min_train:
                continue
            best, best_ll = float(BANDWIDTHS[0]), -np.inf
            floor = self.cfg.models.prob_floor
            for bw in BANDWIDTHS:
                ll = 0.0
                for m, t in keep:
                    pmf = from_mixture(m, float(bw), self.lo, self.hi)
                    ll += float(np.log(max(pmf.prob_at(t), floor)))
                if ll > best_ll:
                    best, best_ll = float(bw), ll
            self.bandwidth[str(did)] = best

    def predict_pmf(self, features: Features, as_of: dt.datetime) -> Pmf | None:
        did = features["decision_id"]
        if did not in self.bandwidth:
            return None
        m = self._members(features)
        if m.size < MIN_MEMBERS:
            return None
        return from_mixture(m, self.bandwidth[did], self.lo, self.hi)
