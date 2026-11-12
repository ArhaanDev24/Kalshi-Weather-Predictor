"""Table definitions. Every clean table is validated against these on write."""

from __future__ import annotations

import datetime as dt
from typing import Literal

import polars as pl
from pydantic import BaseModel, ConfigDict, Field, model_validator

UTC = pl.Datetime("us", "UTC")


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketRow(Row):
    event_ticker: str
    market_ticker: str
    city: str
    date: dt.date
    lower_f: int | None
    upper_f: int | None
    strike_type: Literal["between", "greater", "less"]
    result: Literal["yes", "no"] | None
    expiration_value: float | None
    settlement_source: str
    open_time: dt.datetime
    close_time: dt.datetime
    settled_at: dt.datetime | None
    volume: float = Field(ge=0)
    source: Literal["live", "historical"]

    @model_validator(mode="after")
    def _bounds(self) -> MarketRow:
        if self.lower_f is None and self.upper_f is None:
            raise ValueError("market without bounds")
        if self.lower_f is not None and self.upper_f is not None and self.lower_f > self.upper_f:
            raise ValueError("lower_f > upper_f")
        return self


class EventRow(Row):
    event_ticker: str
    city: str
    date: dt.date
    n_markets: int = Field(ge=1)
    exhaustive: bool
    settlement_source: str
    open_time: dt.datetime
    close_time: dt.datetime


class PriceRow(Row):
    market_ticker: str
    ts: dt.datetime
    interval_min: int
    yes_bid: float | None = Field(ge=0, le=1)
    yes_ask: float | None = Field(ge=0, le=1)
    last: float | None = Field(ge=0, le=1)
    volume: float = Field(ge=0)
    open_interest: float | None = Field(ge=0)
    source: Literal["live", "historical"]


class LabelRow(Row):
    city: str
    date: dt.date
    event_ticker: str
    kalshi_lower_f: int | None
    kalshi_upper_f: int | None
    tmax_f_kalshi: int | None
    tmax_f_cli: int | None
    cli_report_type: str | None
    cli_issued_at: dt.datetime | None
    agree: bool | None
    reason: str
    tmax_f: int | None
    settlement_source: str
    known_at: dt.datetime | None


class ForecastRow(Row):
    source: str
    model: str
    member: int
    city: str
    cycle_time: dt.datetime
    available_at: dt.datetime
    valid_date: dt.date
    lead_hours: float
    tmax_f: float = Field(ge=-80, le=140)
    spread_f: float | None
    retrieved_at: dt.datetime

    @model_validator(mode="after")
    def _order(self) -> ForecastRow:
        if self.available_at < self.cycle_time:
            raise ValueError("forecast available before its cycle time")
        return self


class ObsRow(Row):
    city: str
    station: str
    ts: dt.datetime
    available_at: dt.datetime
    temp_f: float = Field(ge=-80, le=140)
    kind: Literal["temp", "max6h"]

    @model_validator(mode="after")
    def _order(self) -> ObsRow:
        if self.available_at < self.ts:
            raise ValueError("observation available before it was taken")
        return self


class PredictionRow(Row):
    model_id: str
    city: str
    date: dt.date
    decision_id: str
    decision_ts: dt.datetime
    bucket_ticker: str
    prob: float = Field(ge=0, le=1)


class TradeRow(Row):
    strategy_id: str
    decision_ts: dt.datetime
    market_ticker: str
    side: Literal["yes", "no"]
    qty: float = Field(gt=0)
    price: float = Field(gt=0, lt=1)
    fee: float = Field(ge=0)
    pnl: float | None


SCHEMAS: dict[str, tuple[type[Row], dict[str, pl.DataType | type[pl.DataType]]]] = {
    "markets": (
        MarketRow,
        {
            "event_ticker": pl.String,
            "market_ticker": pl.String,
            "city": pl.String,
            "date": pl.Date,
            "lower_f": pl.Int32,
            "upper_f": pl.Int32,
            "strike_type": pl.String,
            "result": pl.String,
            "expiration_value": pl.Float64,
            "settlement_source": pl.String,
            "open_time": UTC,
            "close_time": UTC,
            "settled_at": UTC,
            "volume": pl.Float64,
            "source": pl.String,
        },
    ),
    "events": (
        EventRow,
        {
            "event_ticker": pl.String,
            "city": pl.String,
            "date": pl.Date,
            "n_markets": pl.Int32,
            "exhaustive": pl.Boolean,
            "settlement_source": pl.String,
            "open_time": UTC,
            "close_time": UTC,
        },
    ),
    "prices": (
        PriceRow,
        {
            "market_ticker": pl.String,
            "ts": UTC,
            "interval_min": pl.Int32,
            "yes_bid": pl.Float64,
            "yes_ask": pl.Float64,
            "last": pl.Float64,
            "volume": pl.Float64,
            "open_interest": pl.Float64,
            "source": pl.String,
        },
    ),
    "labels": (
        LabelRow,
        {
            "city": pl.String,
            "date": pl.Date,
            "event_ticker": pl.String,
            "kalshi_lower_f": pl.Int32,
            "kalshi_upper_f": pl.Int32,
            "tmax_f_kalshi": pl.Int32,
            "tmax_f_cli": pl.Int32,
            "cli_report_type": pl.String,
            "cli_issued_at": UTC,
            "agree": pl.Boolean,
            "reason": pl.String,
            "tmax_f": pl.Int32,
            "settlement_source": pl.String,
            "known_at": UTC,
        },
    ),
    "forecasts": (
        ForecastRow,
        {
            "source": pl.String,
            "model": pl.String,
            "member": pl.Int32,
            "city": pl.String,
            "cycle_time": UTC,
            "available_at": UTC,
            "valid_date": pl.Date,
            "lead_hours": pl.Float64,
            "tmax_f": pl.Float64,
            "spread_f": pl.Float64,
            "retrieved_at": UTC,
        },
    ),
    "obs": (
        ObsRow,
        {
            "city": pl.String,
            "station": pl.String,
            "ts": UTC,
            "available_at": UTC,
            "temp_f": pl.Float64,
            "kind": pl.String,
        },
    ),
    "predictions": (
        PredictionRow,
        {
            "model_id": pl.String,
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": UTC,
            "bucket_ticker": pl.String,
            "prob": pl.Float64,
        },
    ),
    "trades": (
        TradeRow,
        {
            "strategy_id": pl.String,
            "decision_ts": UTC,
            "market_ticker": pl.String,
            "side": pl.String,
            "qty": pl.Float64,
            "price": pl.Float64,
            "fee": pl.Float64,
            "pnl": pl.Float64,
        },
    ),
}

PRIMARY_KEYS: dict[str, list[str]] = {
    "markets": ["market_ticker"],
    "events": ["event_ticker"],
    "prices": ["market_ticker", "interval_min", "ts"],
    "labels": ["city", "date"],
    "forecasts": ["source", "model", "member", "city", "cycle_time", "valid_date"],
    "obs": ["city", "station", "kind", "ts"],
    "predictions": ["model_id", "city", "date", "decision_id", "bucket_ticker"],
    "trades": [],
}
