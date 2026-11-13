"""Typed access to ``config.yaml`` (the single source of configuration)."""

from __future__ import annotations

import datetime as dt
import os
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parents[2]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Paths(_Model):
    raw: Path
    clean: Path
    features: Path
    results: Path
    paper: Path
    tables: Path
    figures: Path


class KalshiCfg(_Model):
    base_url: str
    fallback_base_url: str
    category: str
    requests_per_second: float
    page_limit: int
    candle_interval_minutes: int
    fine_candle_interval_minutes: int
    fine_candles_from: dt.date


class HttpCfg(_Model):
    timeout_seconds: float
    max_attempts: int
    backoff_initial_seconds: float
    backoff_max_seconds: float
    user_agent: str


class IemCfg(_Model):
    base_url: str
    requests_per_second: float


class OpenMeteoCfg(_Model):
    previous_runs_url: str
    ensemble_url: str
    requests_per_second: float
    chunk_days: int
    models: list[str]
    max_previous_days: int
    ensemble_models: list[str]


class LatencyCfg(_Model):
    mos_gfs: float
    mos_nam: float
    mos_nbs: float
    openmeteo: dict[str, float]
    obs_minutes: float
    cli_minutes: float


class City(_Model):
    name: str
    series: list[str]
    timezone: str
    lst_utc_offset_hours: int
    station_icao: str
    station_iem: str
    cli_pil: str
    latitude: float
    longitude: float

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class DecisionTime(_Model):
    id: str
    day_offset: int
    time: dt.time

    def timestamp(self, event_date: dt.date, tz: ZoneInfo) -> dt.datetime:
        """UTC timestamp of this decision for an event dated ``event_date``."""
        local = dt.datetime.combine(
            event_date + dt.timedelta(days=self.day_offset), self.time, tzinfo=tz
        )
        return local.astimezone(dt.UTC)


class Splits(_Model):
    start: dt.date
    validation_start: dt.date
    holdout_start: dt.date
    holdout_end: dt.date

    def segment(self, d: dt.date) -> str:
        if d < self.start or d > self.holdout_end:
            return "excluded"
        if d < self.validation_start:
            return "train"
        if d < self.holdout_start:
            return "validation"
        return "holdout"


class ClimatologyCfg(_Model):
    window_days: int
    smoothing_sd_f: float
    pmf_min_f: int
    pmf_max_f: int


class ErrorDistCfg(_Model):
    min_train: int
    half_life_days: float
    kde_bandwidth_f: float


class EmosCfg(_Model):
    train_days: int
    min_train: int


class GbmCfg(_Model):
    quantiles: list[float]
    num_leaves: int
    n_estimators: int
    learning_rate: float
    min_child_samples: int


class ExperimentalCfg(_Model):
    """Variants that are not part of the frozen, holdout-evaluated configuration."""

    # GBM with nowcast inputs (DECISIONS D-031). Never evaluated on the holdout.
    gbm_nowcast_features: bool = False


class WalkForwardCfg(_Model):
    retrain_every_days: int


class SameDayCfg(_Model):
    floor_violation_prob: float


class ModelsCfg(_Model):
    climatology: ClimatologyCfg
    error_dist: ErrorDistCfg
    emos: EmosCfg
    gbm: GbmCfg
    walk_forward: WalkForwardCfg
    same_day: SameDayCfg
    prob_floor: float


class EvalCfg(_Model):
    bootstrap_reps: int
    block_days: int
    reliability_bins: int
    max_spread_for_implied: float


class BacktestGrid(_Model):
    edge_threshold: list[float]
    kelly_fraction: list[float]
    extra_slippage: list[float]
    fee_multiplier: list[float]


class BacktestCfg(_Model):
    bankroll: float
    kelly_fraction: float
    edge_threshold: float
    max_event_fraction: float
    max_day_fraction: float
    liquidity_fraction: float
    liquidity_window_hours: int
    max_quote_age_hours: float
    min_price: float
    max_price: float
    grid: BacktestGrid


class FeesCfg(_Model):
    quadratic_coefficient: float
    balance_precision: float


class Config(_Model):
    seed: int
    paths: Paths
    kalshi: KalshiCfg
    http: HttpCfg
    iem: IemCfg
    openmeteo: OpenMeteoCfg
    latency_hours: LatencyCfg
    cities: dict[str, City]
    decision_times: list[DecisionTime]
    splits: Splits
    models: ModelsCfg
    evaluation: EvalCfg
    backtest: BacktestCfg
    fees: FeesCfg
    experimental: ExperimentalCfg = ExperimentalCfg()

    def path(self, name: str) -> Path:
        p: Path = getattr(self.paths, name)
        return p if p.is_absolute() else ROOT / p


@lru_cache(maxsize=4)
def load_config(path: str | None = None) -> Config:
    # KWE_CONFIG selects an alternative config (e.g. config.cities.yaml for the replication).
    p = Path(path or os.environ.get("KWE_CONFIG") or ROOT / "config.yaml")
    if not p.is_absolute():
        p = ROOT / p
    with p.open() as f:
        raw = yaml.safe_load(f)
    # KWE_CITIES="den,phl" restricts a multi-city config to the cities already downloaded.
    only = [c for c in os.environ.get("KWE_CITIES", "").split(",") if c]
    if only:
        raw["cities"] = {k: v for k, v in raw["cities"].items() if k in only}
    return Config.model_validate(raw)
