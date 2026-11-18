# PLAN — Weather Market Edge

Status: **executed.** This is the original plan, kept as written. What actually happened, including
every place reality differed from it, is in `DECISIONS.md`; results are in `RESULTS.md` and
`reports/report.pdf`. Milestone status is at the end of this file.

Question the project answers: are Kalshi daily high-temperature markets efficiently priced, and if
not, where, when and by how much after realistic costs?

## 0. State of the world today (2026-11-11)

- The repo is empty. The project root will be the repo root (`Kalshi-Weather-Predictor/`), not a
  nested `kalshi-weather-edge/` directory.
- **Network access is now in place.** The data hosts were initially refused by the build
  environment's network policy; a project environment (`kalshi-weather-predictor`) now allows
  them. One reachability probe per host succeeded: Kalshi, `docs.kalshi.com`, IEM and three
  Open-Meteo APIs all answer. Nothing was saved and no schema was studied, so everything about
  API shapes in this plan is still a prior from memory, marked *(unverified)*.
- Two things the probes did show: **both** Kalshi base URLs currently serve `GET /series/KXHIGHNY`
  with the same payload (M1 decides which is canonical from the docs), and the series'
  `contract_terms_url` points at `assets.kalshi.com`, which is not yet on the allowlist and will
  need adding before I can read the settlement terms.
- Toolchain: `uv` is present, system Python is 3.13 (I'll pin 3.12 via `uv`), Quarto is not
  installed.

## 1. Milestones

NYC (`KXHIGHNY`) only until M8 is complete. Each milestone ends with the report format from §14.3
of the brief (Built / Verified / Data surprises / Current numbers / Decisions / Next), and its
decisions are appended to `DECISIONS.md`.

| # | Milestone | Exit criteria |
|---|-----------|---------------|
| M0 | Scaffold | `pyproject.toml` + `uv.lock` (py3.12), `config.yaml` skeleton, `Makefile`, `ruff`/`mypy --strict`/`pytest` wired, CI workflow green on an empty package |
| M1 | API exploration, fixtures, coverage | Every call in §3 made live, raw responses in `tests/fixtures/`, a written diff of "brief vs. reality", data-coverage table (city × source × date range × missing %), **holdout dates locked in `config.yaml`** |
| M2 | Labels | `labels` table from Kalshi settled results; implied integer high per event; CLI cross-check from IEM; disagreement rate reported with a reason per disagreement |
| M3 | Markets + prices | `markets`, `prices` tables from live + `/historical/`, stitched at the cutoff; no-gap/no-duplicate test; bucket parser tested on every shape in fixtures; `fees.py` with dated schedule |
| M4 | Point-in-time forecasts + obs | `forecasts`, `obs` tables with `available_at`; per-source latency in config with its evidence; `point_in_time.py`; leak test 1 (future `available_at` excluded) |
| M5 | Baselines + scoring | Climatology, raw ensemble, MOS baseline; `scores.py` (CRPS vs. reference value, RPS, log loss, Brier + Murphy); walk-forward harness; per-lead-time table on validation folds |
| M6 | EMOS, GBM, same-day | EMOS by closed-form CRPS; LightGBM quantile model kept only if it beats EMOS on validation; truncation wrapper; PIT histograms |
| M7 | Market analysis (RQ2–RQ4) | Market scored as a forecaster at identical timestamps; reliability + favorite–longshot; encompassing regression (event-clustered SEs); Diebold–Mariano (HAC); event study |
| M8 | Backtest (RQ5) | Engine, execution, event-level Kelly, accounting; leak tests 2 and 3; block bootstrap CIs; variant log + Deflated Sharpe; random-entry and shuffled-label baselines; sensitivity grids; **single holdout evaluation, logged** |
| M9 | Report | `reports/report.qmd` → HTML + PDF, `README.md`, `RESULTS.md`, all with real numbers and CIs |
| M10 | Paper trading | `kwe paper-trade`, `kwe paper-report`, scheduled workflow, append-only logs |
| M11 | All cities | Series discovery via `/series`, per-series contract terms → station, full re-run |

Ordering note: the holdout is locked at the end of M1, before any label or price is looked at
beyond counting rows, because the window is unknown until coverage is measured. That is the
earliest moment "day one" can honestly mean.

## 2. Design decisions I'm proposing up front

1. **`available_at` is measured, not assumed.** For each forecast source I'll record the evidence
   for its latency (documentation, or the empirical gap between cycle time and first appearance)
   in `config.yaml` next to the number, and add a safety margin. Where a source can't be pinned
   down, it gets the conservative end of the range.
2. **Open-Meteo "Historical Forecast" is not point-in-time** *(unverified)*. As I understand it,
   that API splices together the short-lead hours of successive runs, so it has no single cycle
   time per value. If confirmed, it's excluded from model inputs and only **Previous Runs**
   (fixed lead offsets per run) is used for deterministic models.
3. **Ensemble history is the main data risk.** I believe the Open-Meteo Ensemble API serves only
   recent runs, not an archive *(unverified)*. If so, the fallback for historical ensembles is
   GEFS from AWS Open Data (the "stretch" item becomes necessary), or IEM's archived NBM text
   bulletins as a probabilistic source. This is a §2.6 "big fork" and I'll stop and ask when M1
   settles it.
4. **Market state at a decision time = last candle that closed at or before it.** Never a candle
   whose interval contains the decision timestamp.
5. **Kalshi result is the label; CLI is the audit.** A model is trained and scored on what the
   contract actually paid.
6. **`data/` is gitignored.** Only small fixtures are committed. `make all` re-downloads into the
   raw cache; `data_manifest.json` (row counts, ranges, hashes) is committed so a re-run can be
   compared against mine.
7. **Variant registry from M8 day one.** Every backtest configuration that is ever executed is
   appended to a log file by the engine itself, so the Deflated Sharpe trial count can't be
   under-reported by omission.

## 3. API calls to verify first (M1), in order

Each is a single small request, saved verbatim to `tests/fixtures/` before any ingestion code is
written.

**Kalshi** — try both `https://api.elections.kalshi.com/trade-api/v2` and
`https://external-api.kalshi.com/trade-api/v2`; cross-check against `docs.kalshi.com`.

| Call | What I'm checking |
|------|-------------------|
| `GET /series/KXHIGHNY` | Which base URL is live; `contract_terms_url`, settlement source, fee fields |
| `GET /series?category=Climate and Weather` | Exact category string; how daily-high series are identifiable; whether legacy tickers (e.g. `HIGHNY`) are separate series |
| `GET /events?series_ticker=KXHIGHNY&status=settled&limit=5&with_nested_markets=true` | Pagination cursor, event ticker date format, bucket count per event |
| `GET /markets?event_ticker=<one event>` | `strike_type`, `floor_strike`, `cap_strike`, subtitles, `result`, settlement timestamps; price field names and units (cents vs. dollar strings; integer vs. fractional counts) |
| `GET /historical/cutoff` | Cutoff timestamps and which objects each one governs |
| `GET /historical/markets?...` and the historical candlestick + trades equivalents | Schema parity with live endpoints; how far back the archive goes |
| `GET /series/KXHIGHNY/markets/<ticker>/candlesticks?period_interval=60&start_ts=&end_ts=` | **Whether candles carry bid/ask OHLC** or trade price only; max candles per request; behavior for empty intervals |
| `GET /markets/trades?ticker=<ticker>&limit=5` | Trade tape fields, taker side |
| `GET /markets/<open ticker>/orderbook` | Depth format (for paper trading) |
| `GET /series/fee_changes` | Fee history shape; plus the published fee schedule for the rounding rule |
| Response headers on all of the above | Rate limits for unauthenticated clients |
| Contract terms document for `KXHIGHNY` | Exact station, which CLI report settles (preliminary vs. final), revision policy |

**IEM**

| Call | What I'm checking |
|------|-------------------|
| AFOS text archive, `pil=CLINYC`, one recent day and one day ~2 years back | Multiple CLI issuances per day, their timestamps, parseability of the max-temp line |
| IEM parsed CLI JSON for `KNYC` | Whether a pre-parsed feed exists and whether it keeps report versions |
| ASOS download for `NYC`, one DST-transition day | Timestamps (UTC), temp precision, presence of 6-hour max groups, 1-minute/5-minute availability |
| MOS archive for `KNYC`, GFS MAV + NAM MET (and NBM text if archived), one runtime | Max-temp field, runtime stamps, archive depth, whether ingest time is exposed |

**Open-Meteo**

| Call | What I'm checking |
|------|-------------------|
| Previous Runs API, `daily=temperature_2m_max` + `_previous_dayN`, Central Park lat/lon | How runs are indexed, archive start per model, timezone handling of "daily" (must match the LST climate day or be rebuilt from hourly) |
| Historical Forecast API, same point | Confirm or refute design decision 2 |
| Ensemble API, with a `start_date` months back | Confirm or refute design decision 3; members per model |
| Any run-metadata endpoint | Empirical publication latency per model |

**NOAA (only if the ensemble fallback is needed):** list one day of
`noaa-gefs-pds` and `noaa-nbm-grib2-pds` on S3 and check object `LastModified` as latency evidence.

## 4. Open questions for you

Each has a default I'll use if you just say "go".

1. **One more host.** Reading the contract terms needs `assets.kalshi.com`. *Default: I request
   it at the start of M1; hard constraint 3 means I won't infer the station without the terms.*
2. **Legacy series.** If pre-rename NYC history (`HIGHNY`) exists as a separate series, include it
   to lengthen the sample? *Default: yes, if contract terms name the same station and rule; report
   results with and without.*
3. **Holdout definition.** *Default: the most recent 20% of settled event dates as of the M1 lock,
   contiguous, fixed by date in `config.yaml`; data arriving after the lock is used only for paper
   trading.*
4. **Decision times.** *Default: the five in your example (D-1 10:00, D-1 20:00, D 07:00, D 12:00,
   D 15:00 local).* More times multiply the event-study value but also the variant count.
5. **Paper-trade log persistence.** GitHub Actions runners are ephemeral, so logs must be written
   somewhere. *Default: the workflow commits Parquet logs + the daily summary to a dedicated
   `paper-logs` branch (needs `contents: write` for that workflow only).*
6. **PDF report.** Quarto → PDF needs a TeX install (~250 MB TinyTeX). *Default: install it in the
   `setup` target and in CI only for the report job.*
7. **Runtime of `make all`.** A clean-clone run re-downloads every candle under public rate limits
   and may take hours. *Default: accept that; ingestion is resumable and cached.*

## 5. Risks

| Risk | Consequence | Mitigation |
|------|-------------|------------|
| No archive of historical ensemble runs on Open-Meteo | Models 2 and 4 lose their main input over the backtest window | GEFS from AWS or NBM text from IEM; ask before switching (design decision 3) |
| Short overlap of market history × forecast archive | Wide CIs; RQ5 may be undecidable for one city | Report the window honestly; M11 pools cities; legacy series (Q2) |
| Candles lack bid/ask | Execution must be proxied | Half-spread estimated from the trade tape by bucket and lead time, with a sensitivity grid; flagged in every result |
| Thin liquidity in tail buckets | Paper edge that can't be filled | Volume-fraction fill cap; capacity-constraint report |
| Latency assumed too small | Lookahead that looks like alpha | Evidence-backed latencies plus margin; leak test 3; red-flag rule (Sharpe > 3, hit rate > 70%) triggers investigation before proceeding |
| Preliminary vs. final CLI, and later revisions | Label noise, mis-scored same-day floor | Kalshi result is the label; every CLI disagreement logged with a reason |
| °C/°F rounding at ASOS | Observed max-so-far can differ from the CLI max by 1°F | Quantify in M2; truncation wrapper uses a floor with an empirically justified tolerance |
| "Daily max" from a forecast API uses the wrong day window | Systematic bias around DST and for late-evening highs | Rebuild daily max from hourly data on the LST climate day; DST tests |
| Kalshi API schema drift (base URL, price units) | Ingestion breaks or silently misreads units | Fixtures first; pydantic validation on write; `-m live` contract tests |
| Kalshi or weather APIs refuse GitHub-hosted runner IPs | Scheduled paper trader can't run | Test in M10 with a manual dispatch before relying on the schedule; report if blocked |
| Cron is UTC, decision times are local | Runs drift an hour across DST | Schedule both UTC candidates; the command exits unless local time matches a configured decision time |
| Multiple testing | Overstated Sharpe | Engine-written variant registry; Deflated Sharpe; threshold chosen on validation only; holdout once |

## 6. What I will not do

- Implement authentication, order placement, or anything that touches a real account.
- Generate, simulate or hand-type data to make a stage run.
- Evaluate on the holdout more than once, or tune anything after seeing it.
- Weaken a failing test, or drop a day without a logged reason.

## 7. Milestone status (2026-11-12)

| # | Status | Notes |
|---|---|---|
| M0 | done | `uv`, pinned lockfile, ruff, mypy --strict, pytest, CI workflow |
| M1 | done | fixtures in `tests/fixtures`, coverage table, holdout locked (D-011) |
| M2 | done | 1 disagreement in 1,917 cross-checked days (D-012) |
| M3 | done | 9,909 markets, 3.5M candles with bid/ask, both tiers stitched (D-009) |
| M4 | done | latencies in config with evidence (D-007, D-008); leak test 1 |
| M5 | done | climatology, raw ensemble, MOS baseline |
| M6 | done | EMOS, GBM (kept: beats EMOS on validation from 07:00 on), soft same-day floor (D-013) |
| M7 | done | calibration, encompassing, Diebold-Mariano, event study |
| M8 | done, with a correction | forward-looking liquidity cap found and corrected (D-023); red-flag investigation (D-024) |
| M9 | done | committed renders use pandoc + Chromium; the `report` workflow renders the same file with Quarto on GitHub (D-022, D-028) |
| M10 | done | scheduled on GitHub; two manual runs succeeded and committed logs to `paper-logs` (D-028) |
| M11 | done | NYC-frozen strategy replicated on Denver, Philadelphia, Los Angeles, Miami, Austin and Chicago (`config.cities.yaml`, `kwe replicate`), with the leak checks repeated on them (D-029). Non-US cities are out of scope (no MOS/NBM guidance) |
