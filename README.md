# Weather Market Edge

A reproducible, point-in-time study of whether Kalshi's daily high-temperature markets are
efficiently priced: it forecasts the full distribution of the settlement temperature, turns
it into bucket probabilities, compares those with bid/ask quotes at fixed decision times, and
backtests a cost-aware strategy. Everything is read-only: no authentication, no orders, paper
trading only.

**Short answer (NYC, Aug 2021 to Nov 2026):** the market forecasts better than the model at
every lead time, but the model still knows something the price does not; whether that is
worth money is unsettled, with no demonstrable edge over 2023-25 and a small one in the most
recent year. Six other cities, run with the NYC strategy unchanged, show the same small edge
from early 2025 until Kalshi switched settlement to The Weather Company's data in August 2026,
and none after it.

Full write-up: [`reports/report.pdf`](reports/report.pdf) · [`reports/report.html`](reports/report.html) ·
plain-language summary: [`RESULTS.md`](RESULTS.md) · every methodological choice:
[`DECISIONS.md`](DECISIONS.md).

**New here? [`reports/HOW_IT_WORKS.pdf`](reports/HOW_IT_WORKS.pdf) explains the project, the simulator and every term in five pages.**

**To run the simulator (live markets and a replay of the recorded history) and the tests,
follow [`RUN_GUIDE.md`](RUN_GUIDE.md).**


## Headline results

All intervals are 95% block-bootstrap (7-day blocks). Validation = 22 Dec 2022 to 31 Oct 2025;
holdout = 1 Nov 2025 to 10 Nov 2026, locked before any model was fit.

| Question | Validation | Holdout |
|---|---|---|
| **RQ1** Model skill: CRPS skill of the best model vs. climatology | 0.76 [0.74, 0.78] | 0.79 [0.76, 0.82] |
| **RQ2** Market calibration: slope of outcome on mid price (1 = calibrated) | 0.88 [0.85, 0.90] | 1.03 [1.00, 1.07] |
| **RQ3** Bucket log loss, market vs. best model (lower is better) | 1.08 vs. 1.22 | 0.94 vs. 1.10 |
| **RQ3** Weight on the model next to the market (encompassing regression) | 0.29 [0.20, 0.39] | 0.28 [0.12, 0.43] |
| **RQ4** Share of a model update in the price 4 h after a new NBM bulletin | n/a (1-min data from Nov 2025) | 0.13 [0.01, 0.27] |
| **RQ4** Share already in the price when a new observed max becomes public | n/a | 0.47 [0.41, 0.53] |
| **RQ5** P&L per contract after fees, one contract per signal | +1.3c [−3.1c, +4.3c] | +5.8c [+2.5c, +9.3c] |
| **RQ5** Sharpe of that unit-size strategy (deflated Sharpe, 186 variants tried) | 0.37 (DSR 0.27) | 3.14 (DSR 0.99) |
| **RQ5** Dollar P&L, quarter-Kelly, max 10 contracts per fill, $10k bankroll | $53 [−$107, $192] | $431 [$139, $722] |

**Replication on six cities that played no part in any choice** (Denver, Philadelphia, Los
Angeles, Miami, Austin, Chicago; NYC-frozen models, signal and threshold applied unchanged).
P&L per contract after fees, one contract per signal:

| Period | Trades | Edge per contract [95% CI] |
|---|---|---|
| 2023 | 90 | −0.8c [−9.7c, +11.1c] |
| 2024 | 330 | +1.6c [−2.5c, +6.2c] |
| January to October 2025 | 2,353 | +4.9c [+2.7c, +7.2c] |
| November 2025 to November 2026 | 4,167 | +4.0c [+2.2c, +5.7c] |

So the edge is not confined to the last twelve months: it is there at the same size from early
2025, in cities the strategy was never tuned on, and absent (on few trades) before that. It is
uneven: Los Angeles and Miami are clearly positive in both periods, Chicago in neither. The
pooled Sharpe ratio since November 2025 is 4.5 [2.5, 6.7], high enough that I re-ran the leak
checks on these cities (shuffled forecasts, late quotes, early exit, and every forecast delayed
six more hours, which leaves +3.7c [+1.8c, +5.6c] and +3.9c [+2.3c, +5.6c]); none found a leak. All seven cities share one calendar, so this is about nineteen months of
evidence replicated across stations, not several independent years.
**After the switch to The Weather Company's settlement data on 14 August 2026, the six-city edge disappears (+0.4c [-1.9c, +3.1c] on 699 trades) while NYC's holds (+6.8c [+0.1c, +13.7c] on 220).** Model-free favourite-longshot rules lose money on validation and break even on the holdout, so the edge is not that bias in disguise (DECISIONS D-033). Across all 186 variants of the validation search, re-run at one contract per signal, the best is not significant once the search is accounted for (Hansen's SPA p = 0.18; D-034).

Things to know before quoting any of this:

* **The holdout Sharpe above 3 triggered a leak investigation** (candle-timestamp check
  against trade tapes, quote staleness, markouts, input-accuracy audit, and a stress test that
  delays every forecast by six more hours). Nothing was found and the edge survived the stress
  test (+6.1c [+2.2c, +9.7c]). Validation does not confirm it.
* **My first evaluation had a flaw, which I found and corrected.** The original liquidity cap
  used volume traded *after* each decision, which scaled up the trades that later did well.
  That run showed +$6,287 on the holdout; it is biased upward and is reported only for the
  record. The correction was written down and committed before the holdout was re-examined.
* **The holdout was therefore looked at five times** (original run, corrected sizing,
  latency stress, early-exit test, breakdowns for the preprint revision), each logged in `reports/tables/holdout_log.json`, with no parameter chosen
  on it.
* **Label quality:** Kalshi's settlement and the NWS climate report disagreed on 1 of 1,917
  cross-checked days (0.05%), a preliminary-vs-final report.

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    K[Kalshi public API<br/>events, markets, bid/ask candles]
    I[IEM<br/>CLI reports, METAR, MOS, NBM]
    O[Open-Meteo<br/>previous model runs]
  end
  K & I & O --> RAW[(data/raw<br/>immutable gzip cache)]
  RAW --> CLEAN[(data/clean<br/>validated Parquet + manifest)]
  CLEAN --> PIT[point_in_time.py<br/>available_at <= as_of]
  PIT --> FEAT[decision-level features]
  FEAT --> MODELS[climatology, MOS, raw ensemble,<br/>EMOS, GBM quantile, same-day floor]
  MODELS --> PMF[integer-temperature pmfs<br/>walk-forward]
  PMF --> PANEL[panel: model probs + quotes as-of decision]
  PIT --> PANEL
  PANEL --> EVAL[scores, calibration,<br/>encompassing, Diebold-Mariano, event study]
  PANEL --> BT[backtest engine<br/>ask fills, fees, event-level Kelly]
  EVAL & BT --> REPORT[report.qmd, figures, tables]
  PIT --> LIVE[paper trader<br/>live order books, append-only logs]
```

## Reproduce

```bash
make setup
```

```bash
make all
```

`make all` runs `ingest → validate-data → features → train → evaluate → backtest → robustness →
holdout → corrected → event-study → report` (`corrected` includes the early-exit test). Notes:

* **Ingestion takes hours** on a clean clone: Kalshi's public API sustains about 2 requests
  per second and NYC needs roughly 14,000 calls. Downloads are cached in `data/raw` and
  resumable; `uv run kwe ingest --offline` rebuilds every table from the cache alone.
* `make holdout` refuses to run if any frozen setting has changed since the first holdout
  evaluation; with unchanged settings it logs a reproduction.
* The report is a Quarto document. With Quarto installed, `make report` renders HTML and PDF;
  without it the same file is rendered with pandoc and headless Chromium. The `report`
  GitHub workflow renders it with Quarto and uploads both files as an artifact.
* Other cities: `KWE_CONFIG=config.cities.yaml uv run kwe ingest` then
  `KWE_CONFIG=config.cities.yaml uv run kwe replicate` applies the NYC-frozen strategy
  unchanged. Latency stress test: `KWE_CONFIG=config.stress.yaml uv run kwe stress`
  (`config.cities_stress.yaml` for the replication cities).

```bash
make test lint typecheck
```

runs 110+ unit tests without network access (recorded API fixtures), `ruff`, and
`mypy --strict`.

## Polymarket comparison

`kwe polymarket-ingest` downloads Polymarket's daily highest-temperature markets for six US
cities (public endpoints only: Gamma listings and CLOB one-minute midpoints) and
`kwe polymarket` runs the comparison declared in DECISIONS D-035
(`reports/tables/polymarket.json`, paper Section 8). Polymarket's New York settles on
LaGuardia and Chicago on O'Hare; even on shared stations its hourly-reading settlement puts
the official high in the winning bucket on only 58-79% of days. The frozen strategy,
unchanged, earns +2.2¢ [−0.2¢, +4.7¢] per contract there under an assumed 2-cent half-spread,
against +4.1¢ [+1.2¢, +6.9¢] on Kalshi for the same stations and days. The live page shows
Polymarket markets too (`kwe sim --polymarket none` turns them off).

## Watching it live

```bash
uv run kwe watch
```

then open <http://127.0.0.1:8787>. A blue, DOS-style terminal page (`?theme=green` for green
phosphor) shows, for every open NYC event, each
bucket's live bid/ask and displayed size next to the market, model and blend probabilities,
the edge after fees on each side, the orders the frozen strategy would send right now. (`uv run kwe sim` serves the newer
dashboard with buy tickets sized to your budget and a trade journal; see RUN_GUIDE.md.) Order books refresh every 30 seconds
(`--refresh`), the model is refit every 15 minutes (`--model-refresh`); the first fit takes a
minute or two. It needs no prior `make ingest`: it downloads the trailing window it needs.
`--cities all` adds the six replication cities (or name some: `--cities nyc,mia,lax`), priced
with the same frozen NYC strategy; the first fit then takes about two minutes per city.

It is read-only like everything else here: no orders, no authentication. Fills you record
yourself are kept in `data/live/` and are not part of the paper-trading record, and between the five
decision times it uses the blend weights of the latest one, which is outside the backtested
protocol. Treat it as a display, not as evidence.

![The live watch page](reports/figures/watch_terminal.png)

## Paper trading

`uv run kwe paper-trade` refits the frozen model on the trailing two years, prices every open
event, snapshots live order books, and logs the orders the strategy would send at the current
ask, limited to the displayed depth. `uv run kwe paper-report` settles them against Kalshi's
results and compares realised edge with the backtest. `.github/workflows/paper_trade.yml`
runs both hourly and commits the append-only logs to a `paper-logs` branch.

Two things to know about the live side:

* **Scheduled runs are late.** GitHub starts them one to five hours after the cron time, so
  each decision time is recorded once, at the first run after it, with `minutes_late` logged.
  Only fills within 25 minutes of a decision time are comparable with the backtest; the paper
  report shows on-time and late fills separately.
* **The live model has three extra inputs.** The frozen model handles days whose high falls
  just after midnight badly (about 8% of days; it ignores the evening's observations). A variant
  that sees the current temperature, how wrong the guidance is right now, and whether the
  guidance itself expects a midnight high was chosen on validation data only (CRPS 1.025
  against 1.058) and is used by `paper-trade` and `watch` since 13 Nov 2026
  (`reports/tables/live_variant.json`, DECISIONS D-031). It helps on those days (CRPS 1.63
  against 1.74 the evening before) without closing the gap to the market. It was never scored
  on the holdout, and every number in the report is still the frozen model's. Delete the
  pointer file to run the frozen model live. `KWE_CONFIG=config.v2.yaml uv run kwe variant`
  reproduces the comparison.

## Assumptions

* Fees: today's schedule (0.07·P·(1−P) per contract, rounded up to the cent) on all dates.
* Publication latency: NBM 2 h (measured 0.9-1.6 h), GFS MOS 5 h, NAM MOS 4 h, Open-Meteo
  models 6-9 h, observations 10 min.
* A quote is the closing bid/ask of the last candle that ended at or before the decision,
  valid for up to 6 hours.
* Labels become known at Kalshi's settlement timestamp.

## Limitations

* A short record: the trading result covers November 2025 onward in NYC and January 2025
  onward in six other cities, with nothing in 2023-24. All cities share one calendar.
* Quote sizes are unobserved historically. Kalshi now allows fractional contracts, so a best
  ask can be a tiny order; the paper trader records displayed depth to measure this.
* No archive of true ensemble forecasts exists in the sources I could use; the "ensemble" is
  seven deterministic models, three of them only from early 2024.
* Order-book depth is not available historically, so fill sizes beyond about ten contracts are
  an assumption.
* Since 14 Aug 2026 Kalshi settles on The Weather Company's data rather than the NWS report;
  the two have agreed on every day so far.
* Exiting early does not work: selling at the bid at the next decision time gives −6.0c
  [−8.3c, −4.3c] per contract on validation and −0.6c [−1.9c, +0.7c] on the holdout, so the
  edge, if real, is only collected at settlement.

## Layout

```
config.yaml            all parameters (cities, decision times, latencies, splits, models, backtest)
config.cities.yaml     multi-city replication   config.stress.yaml  latency stress test
src/kwe/ingest         kalshi, nws_cli, asos, mos, openmeteo, cached HTTP client
src/kwe/data           schemas, storage, point_in_time, labels, manifest
src/kwe/markets        buckets, fees, implied_probs
src/kwe/models         climatology, mos_baseline, raw_ensemble, emos, gbm_quantile, same_day, pmf
src/kwe/eval           scores, calibration, market_compare, encompassing, diebold_mariano, event_study
src/kwe/backtest       engine, execution, sizing, accounting, metrics, bootstrap, deflated_sharpe
src/kwe/live           paper_trader, paper_report
tests/                 unit tests + recorded fixtures
reports/               report_template.qmd, build_report.py, tables/, figures/
```

Not included from the brief's layout: `ingest/nbm.py` (NBM is read from IEM's text archive in
`mos.py`; GRIB extraction was not needed) and `data/validate.py` (validation lives in
`storage.py` and the `validate-data` command).

## Licence

Code: [MIT](LICENSE). Paper text and figures (`reports/`): CC BY 4.0. Market and weather data
remain subject to their providers' terms.
