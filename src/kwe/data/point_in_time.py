"""Point-in-time access layer.

**This module is the only allowed way to fetch model inputs for a decision timestamp.**
Every function takes ``as_of`` (a scalar, or a ``decision_ts`` column for the vectorised
variants) and returns only information with ``available_at <= as_of``:

* forecasts  - ``available_at`` = cycle time + measured publication latency;
* Open-Meteo previous-run hourlies - treated as initialised at ``valid_ts - 24h * offset``
  (the latest possible) plus latency;
* observations - report time + dissemination delay;
* prices - candles whose *period end* is at or before ``as_of``;
* labels - known only once Kalshi has settled the event (``settled_at``).

The climate day of local date ``D`` runs midnight-to-midnight **Local Standard Time**, i.e.
``[D 00:00 LST, D+1 00:00 LST)``; during DST that is 01:00 to 01:00 local wall-clock time.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import polars as pl

from kwe.config import City, Config

DECISION_KEYS = ["city", "date", "decision_id", "decision_ts"]
SYNOPTIC_NOMINAL_ROUND = dt.timedelta(minutes=15)


def climate_day_bounds(date: dt.date, lst_utc_offset_hours: int) -> tuple[dt.datetime, dt.datetime]:
    """UTC start (inclusive) and end (exclusive) of the NWS climate day for ``date``."""
    start = dt.datetime.combine(date, dt.time(0), tzinfo=dt.UTC) - dt.timedelta(
        hours=lst_utc_offset_hours
    )
    return start, start + dt.timedelta(days=1)


def _day_start_expr(lst_offset_hours: int) -> pl.Expr:
    return pl.col("date").cast(pl.Datetime("us")).dt.replace_time_zone("UTC") - pl.duration(
        hours=lst_offset_hours
    )


@dataclass
class PointInTime:
    """As-of joins over the clean tables. Construct once, query for any decision timestamps."""

    cfg: Config
    forecasts: pl.DataFrame
    forecast_hourly: pl.DataFrame
    obs: pl.DataFrame
    prices: pl.DataFrame
    labels: pl.DataFrame

    # ------------------------------------------------------------------ forecasts
    def forecasts_asof(self, decisions: pl.DataFrame) -> pl.DataFrame:
        """Latest available cycle per (decision, model). Long format."""
        j = decisions.select(DECISION_KEYS).join(
            self.forecasts, left_on=["city", "date"], right_on=["city", "valid_date"]
        )
        j = j.filter(pl.col("available_at") <= pl.col("decision_ts"))
        return (
            j.sort("cycle_time")
            .group_by([*DECISION_KEYS, "model"], maintain_order=True)
            .last()
            .select(
                [
                    *DECISION_KEYS,
                    "model",
                    "tmax_f",
                    "spread_f",
                    "cycle_time",
                    "available_at",
                    "lead_hours",
                ]
            )
        )

    def hourly_asof(self, decisions: pl.DataFrame, city: City) -> pl.DataFrame:
        """Daily max per (decision, model) from Open-Meteo previous-run hourlies.

        For each hour of the climate day the *smallest* offset ``N >= 1`` is used such that
        ``valid_ts - 24N h + latency(model) <= decision_ts``. A model is returned only if every
        hour of the climate day has an eligible value.
        """
        if self.forecast_hourly.is_empty():
            return pl.DataFrame()
        lat = self.cfg.latency_hours.openmeteo
        lat_df = pl.DataFrame({"model": list(lat), "latency_h": [float(v) for v in lat.values()]})
        d = decisions.select(DECISION_KEYS).with_columns(
            _start=_day_start_expr(city.lst_utc_offset_hours)
        )
        hours = pl.DataFrame({"_h": list(range(24))}, schema={"_h": pl.Int64})
        grid = d.join(hours, how="cross").with_columns(
            valid_ts=pl.col("_start") + pl.duration(hours=pl.col("_h"))
        )
        j = grid.join(self.forecast_hourly, on=["city", "valid_ts"]).join(lat_df, on="model")
        j = j.with_columns(
            available_at=pl.col("valid_ts")
            - pl.duration(hours=24 * pl.col("offset_days"))
            + pl.duration(minutes=(pl.col("latency_h") * 60).cast(pl.Int64))
        ).filter((pl.col("available_at") <= pl.col("decision_ts")) & (pl.col("offset_days") >= 1))
        best = (
            j.sort("offset_days")
            .group_by([*DECISION_KEYS, "model", "valid_ts"], maintain_order=True)
            .first()
        )
        return (
            best.group_by([*DECISION_KEYS, "model"])
            .agg(
                tmax_f=pl.col("temp_f").max(),
                n_hours=pl.len(),
                max_offset=pl.col("offset_days").max(),
                available_at=pl.col("available_at").max(),
            )
            .filter(pl.col("n_hours") == 24)
            .drop("n_hours")
        )

    def nowcast_asof(
        self, decisions: pl.DataFrame, city: City, *, max_age_hours: float = 3.0
    ) -> pl.DataFrame:
        """Inputs describing "how is it going right now" at each decision (DECISIONS D-031).

        * ``obs_now``: latest temperature public at the decision and at most
          ``max_age_hours`` old (any day, not only the event's climate day);
        * ``now_err``: ``obs_now`` minus the mean, over Open-Meteo models, of the forecast for
          the hour nearest to that observation, using only runs public at the decision;
        * ``start_gap``: mean over models of (forecast max in the first two hours of the
          climate day) minus (forecast max from hour 6 on): positive when the guidance
          itself expects the day's high at midnight.
        """
        keys = decisions.select(DECISION_KEYS)
        out = keys
        temps = self.obs.filter(pl.col("kind") == "temp").select(
            "city", "available_at", obs_ts="ts", obs_now="temp_f"
        )
        latest = (
            keys.sort("decision_ts")
            .join_asof(
                temps.sort("available_at"),
                left_on="decision_ts",
                right_on="available_at",
                by="city",
                strategy="backward",
                check_sortedness=False,
            )
            .filter(pl.col("obs_ts") >= pl.col("decision_ts") - pl.duration(hours=max_age_hours))
            .select(*DECISION_KEYS, "obs_ts", "obs_now")
        )
        out = out.join(latest.drop("obs_ts"), on=DECISION_KEYS, how="left")
        if self.forecast_hourly.is_empty():
            return out.with_columns(
                now_err=pl.lit(None, pl.Float64), start_gap=pl.lit(None, pl.Float64)
            )
        lat = self.cfg.latency_hours.openmeteo
        lat_df = pl.DataFrame({"model": list(lat), "latency_h": [float(v) for v in lat.values()]})

        def eligible(grid: pl.DataFrame) -> pl.DataFrame:
            """Freshest forecast per (decision, model, valid hour) public at the decision."""
            j = grid.join(self.forecast_hourly, on=["city", "valid_ts"]).join(lat_df, on="model")
            j = j.with_columns(
                available_at=pl.col("valid_ts")
                - pl.duration(hours=24 * pl.col("offset_days"))
                + pl.duration(minutes=(pl.col("latency_h") * 60).cast(pl.Int64))
            ).filter(
                (pl.col("available_at") <= pl.col("decision_ts")) & (pl.col("offset_days") >= 1)
            )
            return (
                j.sort("offset_days")
                .group_by([*DECISION_KEYS, "model", "valid_ts"], maintain_order=True)
                .first()
            )

        # Forecast for the hour of the latest observation.
        g_now = latest.with_columns(valid_ts=pl.col("obs_ts").dt.round("1h"))
        fc_now = (
            eligible(g_now.select(*DECISION_KEYS, "valid_ts"))
            .group_by(DECISION_KEYS)
            .agg(_fc_now=pl.col("temp_f").mean())
        )
        out = (
            out.join(fc_now, on=DECISION_KEYS, how="left")
            .with_columns(now_err=pl.col("obs_now") - pl.col("_fc_now"))
            .drop("_fc_now")
        )
        # Shape of the forecast day: first two hours against hour 6 onwards.
        d = keys.with_columns(_start=_day_start_expr(city.lst_utc_offset_hours))
        hours = pl.DataFrame({"_h": list(range(24))}, schema={"_h": pl.Int64})
        grid = d.join(hours, how="cross").with_columns(
            valid_ts=pl.col("_start") + pl.duration(hours=pl.col("_h"))
        )
        per_model = (
            eligible(grid)
            .group_by([*DECISION_KEYS, "model"])
            .agg(
                _early=pl.col("temp_f").filter(pl.col("_h") < 2).max(),
                _rest=pl.col("temp_f").filter(pl.col("_h") >= 6).max(),
                _n=pl.len(),
            )
            .filter(pl.col("_n") == 24)
        )
        gap = per_model.group_by(DECISION_KEYS).agg(
            start_gap=(pl.col("_early") - pl.col("_rest")).mean()
        )
        return out.join(gap, on=DECISION_KEYS, how="left")

    # --------------------------------------------------------------- observations
    def obs_asof(self, decisions: pl.DataFrame, city: City) -> pl.DataFrame:
        """Observations of the event's climate day that were public at each decision.

        Returns ``obs_max`` (the running maximum: a hard floor on the settlement value),
        ``obs_last`` (latest temperature), ``obs_n`` and ``obs_last_ts``. Six-hour maximum
        groups count toward ``obs_max`` only when their whole window lies in the climate day.
        """
        d = decisions.select(DECISION_KEYS).with_columns(
            _start=_day_start_expr(city.lst_utc_offset_hours)
        )
        # Join on the climate day (not just the city) to keep the join small.
        o = self.obs.with_columns(
            date=(pl.col("ts") + pl.duration(hours=city.lst_utc_offset_hours)).dt.date()
        )
        j = d.join(o, on=["city", "date"]).filter(
            (pl.col("available_at") <= pl.col("decision_ts"))
            & (pl.col("ts") >= pl.col("_start"))
            & (pl.col("ts") < pl.col("_start") + pl.duration(days=1))
        )
        window_ok = (pl.col("kind") == "temp") | (
            pl.col("ts") + SYNOPTIC_NOMINAL_ROUND - pl.duration(hours=6) >= pl.col("_start")
        )
        j = j.filter(window_ok).sort("ts")
        temps = j.filter(pl.col("kind") == "temp")
        agg_all = j.group_by(DECISION_KEYS).agg(obs_max=pl.col("temp_f").max())
        agg_t = temps.group_by(DECISION_KEYS, maintain_order=True).agg(
            obs_last=pl.col("temp_f").last(), obs_n=pl.len(), obs_last_ts=pl.col("ts").last()
        )
        return agg_all.join(agg_t, on=DECISION_KEYS, how="left")

    # --------------------------------------------------------------------- prices
    def prices_asof(
        self, quotes: pl.DataFrame, *, interval_min: int, max_age_hours: float
    ) -> pl.DataFrame:
        """Last candle whose period ended at or before ``decision_ts`` for each market.

        ``quotes`` has ``market_ticker`` and ``decision_ts``. Candles are only emitted when
        the book or tape changes, so the last candle's closing bid/ask is the standing quote;
        quotes older than ``max_age_hours`` are returned as null.
        """
        p = (
            self.prices.filter(pl.col("interval_min") == interval_min)
            .select("market_ticker", "ts", "yes_bid", "yes_ask", "last", "open_interest")
            .sort("ts")
        )
        out = quotes.sort("decision_ts").join_asof(
            p,
            left_on="decision_ts",
            right_on="ts",
            by="market_ticker",
            strategy="backward",
            tolerance=dt.timedelta(hours=max_age_hours),
            check_sortedness=False,
        )
        return out.rename({"ts": "quote_ts"})

    def volume_window(
        self,
        quotes: pl.DataFrame,
        *,
        interval_min: int,
        hours: int,
        backward: bool = False,
        name: str = "window_volume",
    ) -> pl.DataFrame:
        """Contracts traded around the decision - a liquidity measure only.

        Default: ``(decision_ts, decision_ts + hours]``. This looks *forward* by design: it
        caps how much could plausibly have been filled and must never be used as a model or
        signal input. ``backward=True`` gives ``(decision_ts - hours, decision_ts]`` instead,
        which is known at the decision and is used as a robustness check on the cap.
        """
        p = self.prices.filter(pl.col("interval_min") == interval_min).select(
            "market_ticker", "ts", "volume"
        )
        j = quotes.select("market_ticker", "decision_ts").unique().join(p, on="market_ticker")
        if backward:
            j = j.filter(
                (pl.col("ts") <= pl.col("decision_ts"))
                & (pl.col("ts") > pl.col("decision_ts") - pl.duration(hours=hours))
            )
        else:
            j = j.filter(
                (pl.col("ts") > pl.col("decision_ts"))
                & (pl.col("ts") <= pl.col("decision_ts") + pl.duration(hours=hours))
            )
        vol = j.group_by(["market_ticker", "decision_ts"]).agg(pl.col("volume").sum().alias(name))
        return quotes.join(vol, on=["market_ticker", "decision_ts"], how="left").with_columns(
            pl.col(name).fill_null(0.0)
        )

    # --------------------------------------------------------------------- labels
    def labels_known(self, as_of: dt.datetime, city: str) -> pl.DataFrame:
        """Labels whose settlement was public at ``as_of``."""
        return self.labels.filter(
            (pl.col("city") == city)
            & pl.col("known_at").is_not_null()
            & (pl.col("known_at") <= as_of)
        )

    # -------------------------------------------------------------- scalar helpers
    def forecasts_at(self, city: str, date: dt.date, as_of: dt.datetime) -> pl.DataFrame:
        return self.forecasts_asof(_one(city, date, as_of))

    def obs_at(self, city_id: str, city: City, date: dt.date, as_of: dt.datetime) -> pl.DataFrame:
        return self.obs_asof(_one(city_id, date, as_of), city)

    def hourly_at(
        self, city_id: str, city: City, date: dt.date, as_of: dt.datetime
    ) -> pl.DataFrame:
        return self.hourly_asof(_one(city_id, date, as_of), city)


def _one(city: str, date: dt.date, as_of: dt.datetime) -> pl.DataFrame:
    return pl.DataFrame(
        {"city": [city], "date": [date], "decision_id": ["adhoc"], "decision_ts": [as_of]},
        schema={
            "city": pl.String,
            "date": pl.Date,
            "decision_id": pl.String,
            "decision_ts": pl.Datetime("us", "UTC"),
        },
    )
