# DECISIONS

Every decision that shaped the data, the methodology or the scope, in the order it was made.
"Differs from brief" marks places where reality did not match the project brief and what I did
about it.

## D-001 Kalshi base URL
`https://external-api.kalshi.com/trade-api/v2` is the recommended production host
(docs.kalshi.com, "API Environments"); `https://api.elections.kalshi.com/trade-api/v2` is
"also supported" and serves identical payloads. The first is primary; the second is used as a
mirror for bulk downloads. The raw cache is keyed by the canonical URL, so both hosts share it.

## D-002 Rate limits
Unauthenticated limits are not documented. Measured on 2026-11-11: 2 requests/s is sustained
without 429s, 4 requests/s is throttled. The client uses a global limiter at 2 req/s with
exponential backoff on 429/5xx. A full NYC download is roughly 14,000 calls (~2-3 hours).

## D-003 Settlement source changed (differs from brief)
The brief says settlement is the NWS Daily Climate Report. That was true until 2026-08-13.
From the 2026-08-14 event onward every market's `rules_primary` reads "... recorded at New
York City (CLINYC) ... according to The Weather Company", and the series' contract terms
(GLOBALTEMPERATURE) rank the sources as TWC, then NWS. The station is unchanged (CLINYC,
Central Park).

What I did: each event carries a `settlement_source` regime (`NWS`/`TWC`) parsed from its own
rules text; Kalshi's result remains the label in both regimes; the NWS CLI cross-check is run
in both regimes and reported separately. In the TWC regime the CLI high agreed with Kalshi's
settlement on every cross-checked day (see the label report), so the forecasting target is
effectively unchanged, but that is an empirical finding, not a contractual guarantee.

## D-004 Market structure by era (differs from brief)
The brief assumes ~6 exhaustive buckets. Actual NYC history:

| Dates | Structure |
|---|---|
| 2021-08-06 to 2022-04-26 | 1-2 "greater than X" threshold markets per day (no ladder) |
| 2022-04-27 onward | exhaustive ladders: 2 open tails + 4 two-degree buckets (a few 5-market days) |

Legacy events are listed under the `KXHIGHNY` series with `HIGHNY-*` tickers. Legacy markets
have no `strike_type`/`floor_strike`/`cap_strike`; their bounds are parsed from the rules text
and cross-checked against subtitles. Threshold-only days are used for model training and
bucket-level scoring but cannot be scored as a multi-category forecast.

## D-005 Subtitles sometimes contradict the rules
A handful of 2021 markets have subtitles that disagree with the rules text (e.g.
`HIGHNY-21NOV23-T42`: rules "strictly greater than 42°", subtitle "42° or higher"; Kalshi
settled NO at an expiration value of 42, which only the rules reproduce). The rules are the
contract. For legacy markets the rules-derived bounds are kept **only if** they reproduce
Kalshi's own result given its published `expiration_value`; otherwise the market is excluded.
Each kept case is logged in `data/clean/exclusions_kalshi.csv`. For structured markets a
subtitle mismatch is always an exclusion.

## D-006 No historical ensemble archive (differs from brief; the weaker alternative)
Open-Meteo's Ensemble API only serves about the last 92 days (on 2026-11-11 the earliest
accepted `start_date` was 2026-08-10; recorded in `tests/fixtures/openmeteo/ens_hist.json`).
Extracting GEFS members from AWS GRIB2 for five years is on the order of millions of range
requests and was not feasible.

What I did: the "ensemble" is a **multi-model ensemble** of the deterministic guidance
available at each decision time: GFS MOS, NAM MOS, NBM (IEM archive) and four global models
from Open-Meteo's Previous Runs API (GFS from 2021; ECMWF IFS, ICON, GEM from early 2024).
NBM's published temperature standard deviation (`tsd`) is kept as an additional spread
measure. This is a weaker spread signal than a true 31- or 51-member ensemble, and the member
set changes in early 2024. It is listed under limitations in the report.

## D-007 Publication latencies (`available_at`)
`available_at = cycle time + latency`, with latencies in `config.yaml`:

| Source | Latency | Evidence |
|---|---|---|
| NBM text (NBS) | 2.0 h | S3 `LastModified` of `blend_nbstx` for 20 cycles 2021-2026: min 0.93 h, median 1.17 h, max 1.55 h; margin added |
| GFS MOS (MAV) | 5.0 h | No archived issuance timestamps were reachable. Nominal NWS dissemination is about +4h00 to +4h30 after cycle time; +0.5 h margin. **Assumption.** |
| NAM MOS (MET) | 4.0 h | Nominal dissemination about +2h50 to +3h15; margin. **Assumption.** |
| Open-Meteo GFS / ICON | 6.0 h | Open-Meteo model-update documentation plus 1 h. **Assumption.** |
| Open-Meteo ECMWF IFS | 9.0 h | as above. **Assumption.** |
| Open-Meteo GEM | 8.0 h | as above. **Assumption.** |
| METAR observations | 10 min | routine dissemination delay |

The assumed latencies are deliberately on the slow side. RQ4's event study measures whether
prices move *before* these availability times, which is the empirical check on them.

## D-008 Open-Meteo Previous Runs are treated conservatively
`temperature_2m_previous_dayN` for valid hour `h` comes from a run initialised at least
`24·N` hours before `h`; there is no explicit cycle time. The point-in-time layer treats each
value as initialised at exactly `h − 24N` (the latest possible) and adds the model's latency.
For each hour of the climate day it uses the smallest `N ≥ 1` that satisfies
`h − 24N + latency ≤ as_of`. `N = 0` (the spliced "best match" series) is never used.
The Historical Forecast API is not used at all: it splices runs and has no usable issue time.
Sanity check: with `N = 1` the raw daily-max MAE is 2.2-2.8 °F, growing with `N`, and no
better than MOS at a 24 h lead (2.0-2.2 °F), so nothing analysis-like is leaking in.

## D-009 Candles carry bid and ask; execution uses them
Both live and historical candlesticks include `yes_bid` and `yes_ask` OHLC as well as trade
prices (the two tiers use different field names; both are normalised). So the backtest fills
at the actual closing ask of the last candle that ended at or before the decision time, and
no trade-price proxy is needed. Candles are emitted only when the book or tape changes, so
the last candle's close is the standing quote; quotes older than 6 hours are treated as
missing.

## D-010 Decision times (differs from brief's example)
Markets open at 10:00 local on D-1, so a "D-1 10:00" decision would have no quote. The first
decision time is **D-1 12:00**. The five are: D-1 12:00, D-1 20:00, D 07:00, D 12:00, D 15:00
(local). At 07:00 the books are very wide (median spread tens of cents), which limits both
the market-as-forecaster sample and trading at that time.

## D-011 Sample splits, locked before any model was fit
Locked 2026-11-11 in `config.yaml`:

* training warm-up: 2021-08-06 to 2022-12-21 (never scored);
* validation: 2022-12-22 to 2025-10-31 (all model, signal and threshold selection);
* holdout: 2025-11-01 to 2026-11-10, the most recent 375 of 1,923 event dates (19.5%).

The holdout guard hashes the splits, model settings, backtest settings, decision times,
latencies and the frozen strategy, logs each evaluation to `reports/tables/holdout_log.json`,
and refuses to run if any of them changed since the first evaluation. Re-running with
identical settings is logged as a reproduction.

The split dates were chosen when legacy bracket markets were not yet parsed (the ladder era
then appeared to start on 2022-12-22). After fixing the parser the first ladders date from
2022-04-27; I left the lock unchanged, so ladders from April to December 2022 are training
data only.

## D-012 Labels
Primary label = Kalshi's result. Per event, the interval of settlement values consistent with
every market's result is computed (this handles ladders and multi-threshold days alike).
`tmax_f` (the integer used for training and CRPS) is Kalshi's `expiration_value` when
published, otherwise the CLI high when it lies inside Kalshi's interval, otherwise null.
A label is treated as known only from Kalshi's `settlement_ts`.

## D-013 The observed maximum is a *soft* floor (measurement nuance)
Same-day conditioning uses the highest METAR temperature so far (and 6-hour maximum groups
whose window lies inside the climate day). ASOS temperatures are whole °F internally and are
reported in 0.1 °C, so rounding the back-converted value recovers the integer °F. On the
pre-holdout sample, the settlement value was nevertheless *below* that rounded maximum on 9 of
1,543 days at D 15:00 (0.6%): seven by exactly 1 °F (whole-degree-Celsius reports and rounding
at the report level), two by more (apparently erroneous observations). A hard floor would put
probability zero on those outcomes, so the wrapper keeps 1% of the mass below the floor (the
model's own shape there). The 1% was fixed from pre-holdout data only.

## D-014 Market-implied probabilities
Raw mid and overround-normalised mid are both stored. A snapshot counts as a market
*forecast* only if every bucket has a two-sided quote no wider than 30 cents; the mid of a
1c/60c quote is not a belief. The share of snapshots that qualify is reported per decision
time. Trading does not use this filter (it needs only the ask of the side it buys).

## D-015 Fees
Taker fee = `multiplier × 0.07 × contracts × P × (1 − P)`, rounded as documented in
"Fee Rounding" (trade fee up to $0.000001, then the balance change to whole cents); the
documented worked example is a unit test. `GET /series/fee_changes?show_historical=true` has
no entry for `KXHIGHNY` (the API's history starts 2025-10-04), and the series is currently
`quadratic` with multiplier 1, so that rule is applied to all dates. **Assumption:** fees
before the API's recorded history equalled today's schedule; the sensitivity grid includes
fee multipliers of 0x and 2x. Only taker fills are modelled.

## D-016 Liquidity cap
Fills are capped at 10% of the contracts traded in that market during the hour *after* the
decision. This looks forward by construction and is used only as a capacity limit, never as a
signal. Whole contracts only.

## D-017 Same-day information in EMOS
The brief's EMOS has ensemble mean and MOS as predictors. For same-day decision times the
running observed maximum is added as a mean predictor (and the truncation wrapper applied).
The brief's exact specification is kept as `emos_pure` for comparison.

## D-018 Model and strategy selection (validation only)
Primary model = lowest pooled bucket log loss on validation among EMOS and GBM. Trading
signal and threshold = highest annualised Sharpe among {EMOS, GBM, walk-forward blend of each
with the market} × the threshold grid, requiring at least 100 trades. Every variant run is
appended to `reports/tables/variant_registry.jsonl` by the engine and counted in the Deflated
Sharpe Ratio.

## D-019 Null model for the "shuffled labels" check
Shuffling *outcomes* is not a valid no-skill null for a trading strategy: it also makes the
market's prices uninformative, so fading confident prices looks profitable. The null used is
the frozen strategy run on model forecasts permuted across days (what a model trained on
shuffled labels amounts to: correct climatology, no day-specific information), with market
and outcomes untouched. The unit test that established this is
`test_leak_shuffled_model_collapses_to_no_skill`.

## D-020 Paper trading labels
The scheduled paper trader has no access to the multi-hour Kalshi history download, so it
refits the frozen model on the trailing two years using NWS CLI highs as labels. This is
justified by the label cross-check (agreement on essentially every day) and is re-checked by
`kwe paper-report`, which settles against Kalshi's own results.

## D-021 Additions to the library list
* `pyyaml` (+ `types-PyYAML`): reads `config.yaml`.
* `hatchling`: build backend so `kwe` is installed as a package with a console script.
* `properscoring` is **not** used; CRPS is implemented in `kwe/eval/scores.py` and tested
  against the closed-form Gaussian value and the energy form.

## D-022 Report rendering
`reports/report.qmd` is a Quarto document generated from the result tables by
`reports/build_report.py` (no code runs inside the document, so every number in it comes from
a committed table). Where Quarto is installed it renders HTML and PDF; installing Quarto in
the build sandbox was not permitted, so there the same file is rendered to HTML with pandoc
and to PDF with headless Chromium.

## D-023 The forward-looking liquidity cap is a sizing lookahead (protocol correction)
**What happened.** The frozen strategy was evaluated on the holdout once, on 2026-11-12
(commit `3cb40a8`), with the liquidity rule of D-016: fills capped at 10% of the contracts
traded in the hour *after* the decision. That run gave +$6,287 [962, 11,165], Sharpe 2.3.
Because that was strong, I ran robustness checks **on validation data only** and found:

* with the cap based on the *previous* hour's volume (known at the decision), validation P&L
  falls from +$1,732 to -$255;
* with one contract per signal and no liquidity filter, the validation edge is +1.3c per
  contract, 95% CI [-2.9c, +4.3c], against a predicted 5.3c;
* realised edge per contract rises with next-hour volume (-1.2c when nothing trades in the
  next hour, +4.8c when 200-2,000 contracts trade), while it is unrelated to previous-hour
  volume.

So the D-016 rule sizes positions with information from after the decision: trades followed
by heavy volume are scaled up, trades followed by none are dropped, and the former are the
profitable ones. It is a lookahead in *sizing*, even though no model or signal input is
affected. The brief suggested this rule ("cap fills at a fraction of the volume traded in the
window around the decision"); I should have used only the trailing side of that window.

**Correction, declared before looking at the holdout under it.** The signal, threshold, models
and every other frozen setting are unchanged. Two lookahead-free evaluations are added and
reported for both validation and holdout, whatever they show:

1. **Unit-size (primary):** one contract per signal, no liquidity cap. The statistic is P&L
   per contract after fees with a block-bootstrap CI. This measures whether the signal has an
   edge at the quoted ask, independent of any sizing or capacity assumption.
2. **Trailing-volume cap:** the frozen Kelly sizing with fills capped at 10% of the
   *previous* hour's volume; and the same with at most 10 contracts per fill (the live books I
   snapshotted showed roughly 8-15 contracts at the best ask on the day before).

These become the headline RQ5 numbers. The original run is kept and reported as what it is.
The re-run on the holdout is logged in `reports/tables/holdout_log.json` as a
`protocol_correction_rerun`. It is a second look at the holdout and I report it as one; it
involves no selection, and the alternative (leaving a number I know to be contaminated as the
headline) would be worse.

## D-024 Red flag on the holdout and the leak investigation
Under the corrected protocol the holdout unit-size Sharpe is above 3, which by the project's
own rule means "assume a leak or a bug". Checks made, in order:

1. Candle timestamps: verified against complete trade tapes that a candle stamped `t`
   aggregates trades in `(t - interval, t]`, in both the live and the historical tier
   (now a unit test). Quotes are not read from the future.
2. Quote staleness: all 892 holdout fills used a quote from the candle ending exactly at the
   decision; none relied on a carried-forward quote.
3. Markouts: the position's mark moves gradually (+0.4c after 1 h, +2.2c after 3 h, +3.1c
   after 6 h, +7.5c gross at settlement). A stale or unfillable quote would show an immediate
   jump instead.
4. Input errors by period: the raw forecast inputs are not suspiciously accurate in the
   holdout (their errors are larger in winter 2025-26 than in validation).
5. Latency stress test (declared here before it was run): all forecast latencies +6 h,
   observations +60 min (`config.stress.yaml`, `kwe stress`), frozen signal re-run on both
   segments. Results are reported whatever they show.

Not verifiable from inside this project: Open-Meteo's exact construction of "previous run"
values, and the assumed GFS/NAM MOS issuance times (the stress test bounds both).

## D-025 Multi-city replication (M11, first two cities) and a bug it exposed
The NYC-frozen models, signal and threshold were applied unchanged to Denver (`KXHIGHDEN`,
station CLIDEN) and Philadelphia (`KXHIGHPHIL`, CLIPHL), the stations being the ones named in
each series' own market rules. Nothing is selected on these cities (`kwe replicate`), and the
lookahead-free protocol of D-023 is used.

The first multi-city label report showed a 49% disagreement rate with the NWS reports. The
cause was mine: the cross-check looked climate reports up by date only, so Denver was being
compared with Philadelphia. Fixed (lookup by city and date, with a regression test); the
rate is now 2 in 1,442. The climatology model had the same single-city assumption and was
fixed in the same change. NYC results are unaffected: NYC was always run alone.

Los Angeles, Miami, Austin and Chicago were added later (D-029). Non-US cities are out of scope: they have no MOS/NBM
guidance and their settlement stations are not NWS stations.

## D-026 Correction to D-004 (market structure dates)
With legacy bracket markets parsed, the eras for NYC are: threshold markets only from
2021-08-06; four-bucket ladders from 2022-04-27; six-bucket ladders from 2022-12-11.

## D-027 Early exit (declared before it was run)
The brief lists exiting at a later decision time at the bid as optional. Test: every
one-contract entry of the lookahead-free run (D-023) is sold at the bid of its side at the
*next* configured decision time, paying the taker fee a second time; entries with no later
decision time or no bid are held to settlement. Reported on validation and holdout next to
hold-to-settlement for the same entries, whatever it shows; the holdout run is logged as a
further disclosed look with no selection.

## D-028 Verification of the remaining deliverables (2026-11-12)
* **One-command reproduction.** `make setup && make all` was run in a fresh `git clone`
  sharing only the raw download cache (`data/raw`). It completed, the holdout guard accepted
  it as a reproduction (identical frozen settings), and every frozen-strategy, backtest,
  corrected-protocol, encompassing and score table matched the committed one value for
  value. The only differences came from data newer than the first run (one more listed
  event; two more observation events in the event study).
* **Quarto.** The `report` workflow renders `reports/report.qmd` with Quarto on GitHub (HTML
  and PDF via Typst) from the committed tables. The committed `report.html`/`report.pdf` are
  the pandoc/Chromium renders of the same file. Uploading the Quarto output as an artifact
  failed because the account's artifact storage quota is full, so that step is non-fatal.
* **Paper trading on GitHub.** The working branch is the repository's default branch, so the
  schedule is active. Two manual runs succeeded; logs are committed to the `paper-logs`
  branch. The first run exposed that the blend refused to price an event when a tail bucket
  had no bid; an absent bid is now treated as zero, as in the backtest.
* **Free-text `expiration_value`.** Some markets in other cities carry text in that field
  ("70° to 71°", or a sentence about a report not being final). It is treated as missing.

## D-029 Six-city replication and its red-flag check (2026-11-12)
Los Angeles, Miami, Austin and Chicago were added to Denver and Philadelphia; `kwe replicate`
now also runs the lookahead-free protocol (D-023) and writes `unit_by_city_period.csv`.
Nothing is selected on these cities.

* **Result.** Pooled unit-size edge +4.3c [+2.2c, +6.3c] before November 2025 (2,773 trades,
  2,353 of them in 2025) and +4.0c [+2.3c, +5.8c] since (4,167 trades). By calendar period:
  2023 −0.8c (90 trades), 2024 +1.6c (330), January-October 2025 +4.9c [+2.7c, +7.2c],
  holdout year +4.0c. Chicago is flat in every period.
* **Red flag.** The pooled holdout Sharpe is 4.5 [2.5, 6.7] and the hit rate 68%. The brief
  says to assume a leak above Sharpe 3. Checks run on the cities before reporting: forecasts
  shuffled across days lose money (−$19,912 mean) and random entries lose money; reading
  quotes four hours late changes the result; selling at the bid at the next decision time
  gives −4.8c and −1.0c per contract; and with every forecast delayed six more hours and
  observations sixty minutes (`config.cities_stress.yaml`) the edge is +3.7c [+1.8c, +5.6c]
  and +3.9c [+2.3c, +5.6c]. No leak found. The Sharpe is high mainly because about eleven
  small bets a day are spread over six cities; per-contract edge is lower than in NYC.
* **Denver and Philadelphia moved.** Run alone they showed +6.3c since November 2025; in the
  six-city run +6.7c and +2.5c. The GBM and the model-market blend are fit on all cities of a
  run together, so the fits differ. Both numbers are reported; the six-city run is the one
  in the report.
* **One date with two events.** Chicago lists `HIGHCHI-24FEB28` and `HIGHCHI-2-24FEB28` for the
  same day. Choosing one would be a judgement call, so both are excluded and logged in
  `exclusions_kalshi.csv` (`drop_duplicate_dates`, with a test).
* **Settlement tags.** Older Chicago rules say "the NWS's Daily Climate Report"; that wording
  is now recognised as NWS. The 248 Chicago events before 27 April 2022 stay tagged UNKNOWN
  because their primary rules name no source (the secondary rules mention the NWS); they
  predate every evaluated period.
* **Label check.** 9 disagreements with the climate reports in 6,573 cross-checked days.

## D-030 Closing items (2026-11-13)
* **`kwe replicate` end to end.** After the leak checks and the per-period table were wired
  into the command it was re-run in full on the six cities. Every strategy number matched the
  committed tables exactly (2,773 and 4,167 trades, +4.3c and +4.0c per contract); four score
  tables differ only in the last floating-point digit.
* **`kwe paper-trade` after the refactor.** The paper trader was split into
  `forecast_open_events` and `price_event` so the live page can re-read books without
  refitting. A forced run completed end to end afterwards.
* **Live page (`kwe watch`).** A display, not evidence: its session blotter is in memory
  only, and between decision times it uses the blend weights of the latest one. It can show
  all seven cities (`--cities all`), each refit on its own trailing window as the paper trader
  does, whereas `kwe replicate` fits the cities pooled; the two therefore need not agree.
* **Repository history.** Derived Parquet files under `data/cities/` and `data/stress/`
  (47 MB) had been committed by mistake. On the owner's instruction they were removed from
  the branch history (2026-11-13): the final tree is byte-identical, the history holds 21 MB
  of blobs instead of 68 MB, and all commit hashes changed.

## D-031 Midnight highs: diagnosis and a pre-registered model variant (2026-11-13)
**Observation (live page, NYC 13 Nov 2026).** At 23:36 local the night before, the model put
69% on "49 or below" while the market priced 52-53 at 37%, then 75% an hour later. The day's
high was being set just after midnight ahead of a cold front, and the evening was running
warmer than the 24-hour-old forecasts.

**Diagnosis on validation data only (22 Dec 2022 to 31 Oct 2025; the holdout was not used).**
Days whose high occurs in the first two hours of the climate day are 8.5% of days. On them
the GBM's CRPS at the two day-before decisions is 1.79 and 1.74, against 1.30 and 1.22 on other
days; its log-loss gap to the market is 0.36 and 0.30 nats against 0.02 and 0.06; and the 31
unit trades opened at D-1 20:00 on such days lost 6.2c per contract. Cause: for day-before
decisions the model uses no observations at all, so it cannot see that the current temperature
is above what the guidance expected, nor does it get the forecast for the first hours of the
day as a separate input (only each source's daily maximum).

**Two changes.**
1. *Live only, no effect on any backtest number.* `same_day` is now "the decision is at or
   after the start of the climate day" instead of "the decision id is a D one". At the five
   configured times the two definitions agree; between them (the watch page after midnight)
   the observed maximum is now used as the floor.
2. *Model variant `gbm` with nowcast features* (`experimental.gbm_nowcast_features`, default
   off). Three inputs, fixed here before any run, all through the point-in-time layer:
   `obs_now` (latest temperature public at the decision, at most 3 hours old), `now_err`
   (`obs_now` minus the mean of the eligible Open-Meteo forecasts for that hour) and
   `start_gap` (mean over sources of forecast max in the first two hours of the climate day
   minus forecast max from hour 6 on). No hyperparameter changes.

**Protocol.** The variant is evaluated on validation only (`config.v2.yaml`,
`reports/tables_v2`). Adoption rule, fixed now: it replaces the model in the *live* paper
trader and watch page if its validation CRPS is lower than the current GBM's at both
day-before decision times and pooled. The blend weights are then re-estimated on validation
with the variant; signal and threshold stay as frozen. The holdout is **not** evaluated with
the variant: the report's holdout results remain those of the frozen model, `kwe holdout`
refuses to run with the flag on, and the forward paper-trading record is the variant's
out-of-sample test.

**Outcome (validation only).** The variant passes the adoption rule: CRPS 1.025 against 1.058
pooled, 1.316 against 1.340 at D-1 12:00 and 1.233 against 1.266 at D-1 20:00. It is a partial
fix, not a cure. On midnight-high days its D-1 20:00 CRPS falls from 1.74 to 1.63, still far
above the 1.20 of other days, and its log-loss gap to the market on those days only narrows
from 0.30 to 0.27 nats: the market still handles them much better. The strategy's validation
edge is unchanged (+1.1c [-2.3c, +4.2c] on 860 trades against +1.3c [-3.1c, +4.3c] on 662).
Tables: `reports/tables_v2/variant_vs_frozen_validation.csv`, `variant_decision.json`.

**Adopted for live use on 2026-11-13** (`reports/tables/live_variant.json`): the paper trader
and the watch page now run the variant with blend weights re-estimated on validation;
signal and threshold are unchanged. Every backtest, the holdout and the report keep the
frozen model. Paper orders before this date came from the frozen model.

## D-032 Scheduled paper trading was recording nothing (2026-11-13)
GitHub starts scheduled workflows late: the five runs so far began 1.5 to 5 hours after their
cron time. The paper trader only acted within 25 minutes of a decision time, so every
scheduled run logged "no open event at a configured decision time" and the record consisted
of one manually forced order. Fix: a run now records each event's most recent decision time
once, at the first run after it, and stores `minutes_late` with every book row and order;
the workflow runs hourly; `kwe paper-report` reports on-time (within 25 minutes) and late
fills separately. A late fill uses information as of the run, not as of the decision time,
so it is a forward test of the strategy but not of the backtest's exact timing; only the
on-time subset is comparable with the backtest by decision time.


## D-033 Revision for the preprint: breakdowns of existing results (2026-11-14, declared before running)
A referee-style review found that several tables in the paper still came from the superseded
forward-looking sizing run, and that the holdout was never split at the 14 Aug 2026
settlement switch. Planned, before computing anything: (1) one-contract-per-signal results by
side, bucket position, entry-price bin and predicted-edge bin, for validation and holdout,
replacing the superseded breakdowns; (2) holdout split at 14 Aug 2026 (NWS vs The Weather
Company settlement) for P&L and for model/market/blend log loss; (3) two model-free
favourite-longshot rules at one contract per quote, thresholds fixed now and not varied:
buy NO when the YES bid is 1-15c, buy YES when the YES ask is 85-99c. All are descriptive
breakdowns of trades and scores already produced by the frozen strategy; nothing is selected.
The holdout part is logged in `holdout_log.json` as a further disclosed look, and the same
breakdowns are run for the six replication cities. Both rules count only two-sided quotes with a
spread within the 30c limit used for the market forecast; a first run that also counted
one-sided placeholder asks (99c with no bid) gave a meaningless -58c for favourites and was
discarded before anything was written up.

## D-034 Data-snooping test over the strategy search (2026-11-14, declared before running)
The Deflated Sharpe Ratio in the paper counts the 186 variants of the validation search but
uses their Sharpe ratios under the original, forward-looking sizing, and no Reality Check or
SPA test was possible because daily P&L was not stored per variant. Plan: re-run every one
of the 186 registered variants on **validation** at one contract per signal (the corrected
protocol of D-023: no liquidity cap, at most one contract per fill), keep each variant's
daily P&L over the validation calendar, and apply White's Reality Check and Hansen's SPA test
against a benchmark of zero profit with a stationary bootstrap (mean block 7 days, 2,000
resamples, seed from config). Hansen's consistent p-value is the headline. Nothing is
selected or changed as a result, and the holdout is not used.

**Outcome.** Over 1,045 validation days and all 186 variants: Hansen's consistent SPA
p = 0.18 (lower 0.14, upper/Reality Check 0.19); with mean block lengths of 1, 5, 10, 20 and 31
days the consistent p-value is 0.12 to 0.21. The best variant (blend_gbm, 2-cent threshold,
fees set to zero) earns 3.4c per contract; the frozen strategy ranks 36th of 186 by mean daily
P&L. The validation search therefore shows no significant edge once it is accounted for. The
implementation (kwe.backtest.spa) is tested on synthetic searches; a cross-check against the
`arch` package's SPA was attempted but not run in this session.

## D-035 Polymarket comparison (2026-11-17, declared before running)
Polymarket lists daily highest-temperature markets for many cities. Six US cities are used:
New York (LaGuardia, KLGA), Chicago (O'Hare, KORD), Miami, Austin, Los Angeles and Denver; the
last four settle on the same station as the Kalshi markets of the replication. Data come only
from public, unauthenticated endpoints (Gamma event listings; CLOB `/prices-history`, the
1-minute order-book midpoint). There is no public history of bids and asks, so execution is
modelled as the midpoint plus a half-spread: primary 2c (half the 3.9c median live spread of
10-90c buckets measured on 17 Nov 2026), reported also at 0, 1 and 3c. Polymarket's weather
taker fee (0.05 x shares x p x (1 - p), from 30 Mar 2026; zero before) is charged.

Plan, all fixed in advance and nothing fitted on Polymarket outcomes:
1. Snapshots at the paper's five decision times (city local clock), latest midpoint at or
   before the decision and at most `max_quote_age_hours` old; an event snapshot is usable only
   if every bucket has a midpoint and the midpoints sum to between 0.90 and 1.15.
2. Calibration of the normalised midpoints against Polymarket's own resolution (all six).
3. Settlement agreement: share of resolved events whose NWS climate-report high for the named
   station lies in the winning bucket, by settlement era (Wunderground to 22 Aug 2026, NWS
   time series to 22 Oct 2026, METAR hourly maximum after).
4. Model vs market (Miami, Austin, Los Angeles, Denver): event log loss of the market, the
   walk-forward GBM of the replication and the frozen blend, on Polymarket, and on Kalshi for
   the same city-days and decision times. Difference with a 7-day block-bootstrap CI.
5. The frozen strategy unchanged (blend_gbm with the frozen NYC blend weights, 3c edge, one
   contract per signal) on Polymarket in those four cities; the model alone (gbm) as a
   secondary signal. P&L per contract with a block-bootstrap CI.
New York and Chicago get no model test: the paper has no walk-forward forecasts for their
Polymarket stations. The live page may refit the frozen recipe on those stations; that is
not evidence and is labelled as such.

**Outcome.** 1,982 events and 19,885 bucket markets (77.8 million one-minute midpoints);
84% of resolved event snapshots usable.
- Calibration: longshots overpriced (stated under 20%: 2.2% stated, 1.8% won), favourites
  underpriced (60-80%: 67% stated, 73% won; 80-90%: 85%, 90%).
- Settlement: the station's NWS climate-report high falls in Polymarket's winning bucket on
  only 58-79% of days; when it does not, it is almost always above it. Polymarket's sources
  (Wunderground, NWS time series, hourly METAR) read lower than the official daily maximum.
- Model vs market: the model trained on climate-report highs is further behind the market on
  Polymarket (+0.34 nats [0.28, 0.39]) than on Kalshi for the same city-days (+0.22 [0.19,
  0.26]); the blend is slightly better than the market on both.
- Frozen strategy, 2c half-spread: 3,409 trades, +2.2c [-0.2, +4.7] per contract; +2.2c
  [+0.3, +4.1] at the midpoint, +1.8c [-0.9, +4.7] at 3c. Model alone: -1.5c [-2.6, -0.2].
  Kalshi, same strategy, same stations and days: 1,871 trades, +4.1c [+1.2, +6.9].
- Exploratory placebo (added after the plan, before writing up): forecasts shuffled across
  days within city lose -2.4c [-3.5, -1.4], so the result is not a pure market effect.
- Exploratory, by city (not planned; four tests): Miami +4.9c [+0.8, +9.0], Denver +3.4c,
  Austin -0.2c, Los Angeles -1.5c.

## D-036 A station model for every Polymarket temperature market (2026-11-19, declared before running)
Polymarket now lists daily highest and lowest temperature markets for about 50 cities, and
since 23 October 2026 all but Hong Kong settle on one rule: the highest (lowest) hourly
temperature remark of the station's routine METARs over the local day, rounded half up in the
market's unit. The paper's GBM forecasts the NWS climate-report high of seven US stations and
needs US-only inputs (MOS, CLI), so it cannot price these markets and, even where it can, it
forecasts a different number (D-035). For the live page a separate, simpler model is used:

* settlement value rebuilt from the IEM METAR archive exactly as the rules state (checked on
  the 26 NYC days of the METAR era: 26 of 26 fall in Polymarket's winning bucket);
* forecast: mean over GFS, ECMWF IFS, ICON and GEM of the day's hourly extreme (Open-Meteo),
  issued two days earlier for decisions on the day before, one day earlier on the day;
* calibration: mean and standard deviation of (observed - forecast) over the 60 resolved days
  before the decision date, per station, kind and lead; sigma floored at 0.6 °C / 1.1 °F;
* normal in the market's unit, discretised with half-up rounding, conditioned on the extreme
  already reported (10-minute latency);
* traded unchanged with the frozen strategy (frozen NYC blend weights, 3-cent edge, Polymarket
  fee).

Check (``kwe polymarket-check``), fixed now: every resolved METAR-rule event from 23 October
2026 to the day before the run, five decision times; event log loss of market, model and blend
pooled and per station and kind; the frozen strategy at one contract per signal, midpoint plus
2 cents, with a block-bootstrap interval. No parameter above is changed after seeing it. The
period is about four weeks, so the check can rule out a badly broken model but cannot
establish an edge.

**Outcome (2026-11-20).** 2,446 resolved METAR-rule events at 48 stations,
23 October to 19 November 2026; 61% of event snapshots had a usable
market. Pooled event log loss: market 0.893, station model 1.367,
blend 0.915 (7,500 snapshots, 1,705 events). By kind: highs market
0.946, blend 0.976; lows market 0.520,
blend 0.486. Frozen strategy, midpoint + 2c, one contract per signal:
2,864 trades, -3.4c [-5.2, -1.3] per contract.
**The check fails: the station model is far worse than the market and the strategy loses
money.** Nothing above is changed. Consequence for the live page: Polymarket markets are shown
with the model's probabilities and edges, but buy tickets are off by default
(`--polymarket-bets` turns them on, with a warning).
Exploratory (P&L by kind was not part of the plan): highs -5.1c [-8.0, -2.9] on 2,434 trades;
lows +6.5c [+3.9, +12.2] on 430 trades.

## D-037 Forward test of the lows (2026-11-20, declared before any of its data exists)
The lows result above was found after looking, on four weeks, so it is a hypothesis, not a
finding. Test: the D-036 model and strategy, unchanged, on Polymarket daily **lowest**
temperature events dated 21 November 2026 or later only, same five decision times, midpoint +
2 cents, one contract per signal. Evaluate once at least 300 trades have settled. Success:
P&L per contract above zero with the 95% block-bootstrap interval excluding zero. Until then the
live page treats lows like highs (no tickets by default).

## D-038 Polymarket tickets on by request (2026-11-20)
After seeing the D-036 result, the user asked for Polymarket buy tickets to be shown. They are
now on by default (`--no-polymarket-bets` hides them). Nothing about the model or strategy
changes; the page shows the D-036 result in a banner above the markets and on every
Polymarket ticket. D-037 (forward test of the lows) is unaffected.

## D-039 A more accurate station model (2026-11-20, declared before development)
Diagnosis of D-036 (event log loss, model vs market): the model trails by about 0.4 nats the day
before and by 0.5-0.7 nats on the day itself, where the market already uses the morning's
reports and the model only conditions on the extreme seen so far.

Development uses **weather outcomes only** (no market prices) and only dates **before 23
October 2026**: 1 March to 22 October 2026, all 48 stations, highs and lows, the five decision
times, settlement value rebuilt from METARs, forecasts point in time from Open-Meteo Previous
Runs (lead 2 the day before, lead 1 on the day). Score: log loss of the whole-degree settlement
value. Candidate changes, all fixed now:
1. Model weights from inverse mean squared error over the trailing 60 days (instead of equal).
2. Empirical residual distribution of the trailing 60 days, kernel-smoothed (bandwidth 0.5 of
   the unit), with a 1% wide-normal tail mixture (instead of a normal).
3. Same-day nowcast: latest report's anomaly to the weighted hourly forecast, decaying with a
   6-hour e-folding time over the remaining hours; final value = max (min) of the extreme seen
   so far and the adjusted remaining path plus a residual drawn from the trailing 60 days of the
   same decision time.
The variant with the lowest development log loss is kept. It is then tested **once** against
Polymarket prices on the D-036 window (23 October to 19 November, a second look at that window,
logged as such) and, cleanly, forward from 21 November (as D-037). Nothing is tuned on prices.

**D-039 development outcome.** 48 stations, 1 March to 22 October 2026, 113,086 forecasts
scored on every variant: log loss of the settlement value v1 1.508, weights 1.489,
weights+resid 1.428, weights+resid+nowcast **1.276**, which is kept (``CHOSEN``). One
implementation bug was fixed during development (the nowcast residual first used the whole
day's extreme instead of the reports after the decision). Gains are on the day itself (e.g.
highs at 15:00 1.28 to 0.87, lows at 12:00 1.08 to 0.39); the day before is unchanged.

**D-039 test against Polymarket (2026-11-20; second look at the 23 Oct - 19 Nov window).**
2,466 events. Event log loss: market 0.893, model 1.266 (v1 1.367), blend 0.904 (v1 0.915).
Frozen strategy, midpoint + 2c: 2,883 trades, -0.7c [-2.1, +0.7] per contract (v1 -3.4c),
54.6% won. By kind: lows +15.1c [+12.7, +19.0] on 498 trades (84% won; blend 0.448 vs market
0.520); highs -4.0c [-6.6, -2.3] on 2,385. Quotes behind the trades were under a minute old,
so the lows result is not stale prices. The by-kind split was first seen in D-036 and is
being forward-tested (D-037).

## D-040 Polymarket tickets for lows by default (2026-11-20)
The user bets mainly on Polymarket and asked for its tickets. Given D-039, the live page gives
buy tickets for daily **lows** by default and shows highs with the model's chances but no
tickets (`--polymarket-bets all` adds highs, `none` removes all). The banner and every ticket
show the per-kind result. This choice uses the test window, so its only clean evidence will be
the D-037 forward test from 21 November.

## D-041 More weather models (2026-11-20, declared before development)
Add six global models that Open-Meteo's Previous Runs API serves point in time: ECMWF AIFS,
GraphCast, JMA, UK Met Office, Météo-France and KMA (any not available for a place or period is
skipped). Same protocol as D-039: the chosen method (weights+resid+nowcast) with the original
four models vs all ten, scored on weather outcomes only, 1 March to 22 October 2026, same
forecasts for both. The extended set is adopted only if its pooled log loss is lower. It is
then tested against Polymarket on the 23 October - 19 November window (a third look, logged)
and, cleanly, forward from 21 November. Live, only models carrying at least 5% skill weight at
a station are fetched, to stay within Open-Meteo's free daily limit. The run waits for that
limit to reset (00:00 UTC).

## D-042 Fit the model-market blend and thresholds on Polymarket (2026-11-20, declared before running)
D-039 traded Polymarket with the blend weights estimated on Kalshi NYC (D-021), which give the
model more weight than it earns against Polymarket's prices on daily highs. Plan, fixed now:
* Training data: every resolved Polymarket daily highest/lowest temperature event with a METAR
  station, dated 25 February to 22 October 2026 (all settlement eras), five decision times,
  price snapshots as in D-036, the D-039 model (``CHOSEN``, base four models).
* Blend: the encompassing regression (logit of outcome on logit model and logit market),
  fitted separately for highs and lows and each decision time on the training data only;
  renormalised within each event snapshot.
* Threshold: per kind, the edge threshold in {3, 5, 8, 12} cents with the highest training
  P&L per contract among those with at least 100 trades (midpoint + 2c, Polymarket fee from
  30 March 2026); if none is positive, that kind gets no tickets.
* Test once on 23 October - 19 November (a further look at that window, logged) and forward
  from 21 November (D-037). Nothing is changed after the test.

**D-042 outcome (2026-11-20).** Training: 8,296 events, 35,387 usable snapshots. Fitted weights
give the model little say on highs (model coefficient 0.11-0.17, market 0.99-1.09) and much more
on lows (0.11-0.39 model, 0.85-0.89 market). Thresholds chosen on training: highs 5c (356 trades,
+2.5c), lows 8c (246 trades, +15.8c). Test (23 Oct - 19 Nov, one look):
* Lows: log loss 0.449 vs market 0.520; 183 trades, +27.0c per contract [+21.5, +32.7], 91% won.
* Highs: log loss 0.945 vs market 0.946; 23 trades, +13.8c per contract [-4.8, +24.4], 78% won.
  Positive but the interval crosses zero on few trades: not yet shown to be an edge.
Decision, per the plan (nothing changed after the test): the fitted blend and thresholds are
used live. Lows stay the default ticket kind; highs tickets are available with
``--polymarket-bets all`` and are judged on the forward test from 21 November (D-037).

**D-041 outcome (2026-11-21).** 54 stations, 1 March - 22 October 2026, weather outcomes only.
ECMWF AIFS was not served for any station and was skipped; the other five extra models were.
Pooled log loss: base four 1.2631, extended 1.2444 (lows 0.9814 -> 0.9704, highs 1.5447 ->
1.5183). Lower, so ``CHOSEN_MODELS = "extended"`` is adopted. Note: the D-042 blend was fitted on
base-four model probabilities and is not refitted (no change after its test).
Third look at 23 October - 19 November (logged; D-039 strategy with the Kalshi blend, as in
``polymarket_check_v2_base4.json``): model log loss 1.266 -> 1.245 (highs 1.331 -> 1.306, lows
0.805 -> 0.815); market 0.893. Strategy lows +15.0c [+12.7, +19.0] -> +13.6c [+9.1, +20.0]
(509 trades); highs -4.0c -> -5.0c. No better against Polymarket's prices; within noise for
lows. Per the plan nothing is changed after the test; the forward test from 21 November decides.

## D-043 Evaluating the forward test, and measuring the spread (2026-12-25, declared before any forward data was downloaded)
Window fixed now: resolved METAR-rule events dated 21 November to 24 December 2026, five decision
times, one contract per signal, prices as in D-036. Evaluated once. Configurations, each exactly
as declared earlier:
* **Primary (D-037):** daily lows, D-036 model (v1), Kalshi NYC blend, 3c edge, midpoint + 2c.
  Success: at least 300 trades and a 95% block-bootstrap interval above zero.
* Secondary, highs and lows reported separately: D-039 model with the base four forecasts and the
  Kalshi blend; the same with the D-041 extended set; the D-042 Polymarket blend and thresholds
  (highs 5c, lows 8c) on the base four (as tested) and on the extended set (as used live).
* Cost sensitivity, all configurations: half-spread 1, 2, 3, 5 and 10 cents (signals recomputed at
  each cost, as in D-035).
The 2-cent half-spread behind every Polymarket result was assumed, never measured, because
historical order books are not public. Order books of all open priced events are therefore
sampled now (25 December) and the half-spread around the midpoint summarised by kind, for
buckets and snapshots that pass the same usability filter. This is descriptive: one sample
cannot correct the backtests, but it shows whether 2 cents is plausible.
Results are reported whatever they are; nothing is changed after seeing them.

**D-043 correction (same day, before results).** The 2-cent half-spread was measured once, on 17
November 2026: half the median spread of 10-90-cent buckets, for daily highs in the six D-035
cities. It was never measured for daily lows or for the other cities, to which D-036 to D-042
extended it. The sample below covers both.

**D-043 deviations, all forced by changes at Polymarket and recorded before any result.**
* CLOB ``/prices-history`` was removed on 11 December 2026. Its replacement keeps 1-minute points
  for about a week and 5-minute points for about 60 days, so older quotes are 5-minute. A point is
  the first price of its window and is used only after the window ends; the final payout that
  closes a resolved series is dropped.
* The weather taker fee fell from 0.05 to 0.01 on 20 November 2026 at 23:59 UTC; the fee in force
  at each decision is charged. (Earlier windows, before the cut, are unaffected.)
* Since 25 November (three stations) and 3 December (all) markets run on Protocol V2, whose
  records carry no UMA status: an outcome counts as final when the market is closed and resolved
  automatically. Since 19 December US buckets are written "34 F to 35 F"; the parser now reads
  both forms. Both had silently hidden markets, in the live page too.

**D-042 correction (2026-12-25).** The outcome note above quoted the regressions' intercepts as
model weights. The fitted weights are: highs, model 0.01 to 0.13 and market 0.99 to 1.09; lows,
model 0.23 to 0.45 and market 0.78 to 0.89. Nothing else changes: the code always used the right
coefficients.

**D-037 / D-043 outcome (2026-12-26, evaluated once).** 2,587 events, 48 stations, none skipped.
Primary (lows, first model, midpoint + 2c): 519 trades, +3.3c [+1.4, +5.2]: **criterion met**.
Better model +9.7c [+7.3, +12.8]; with nine forecasts +9.6c; Polymarket blend +23.2c [+19.1,
+26.8] (178) and, as used live, +23.3c [+17.9, +27.1] (177). Lows stay positive at every
half-spread up to 10c. Highs lose 3.4c to 3.8c with the Kalshi blend; with the Polymarket blend
+8.4c [+2.9, +11.9] on 85 trades and +7.8c [+1.5, +13.0] on 76.

## D-044 Could the lows trades have been executed? (2026-12-26, exploratory, declared after seeing D-043)
The profit on lows is made on the day itself, much of it once the low has in effect happened, at
midpoints near 65 cents for bets that win 9 times in 10. A uniform half-spread cannot test this,
because quotes may be widest exactly where the model disagrees. Polymarket's public trade record
can. For every lows trade of the primary and of the live configuration, take real taker purchases
of the same outcome token from the decision time to 60 minutes later (sensitivity: 3 hours, both
capped at the end of the local day). Report: (a) the share of signals with any such purchase, and
with one at or below the assumed price; (b) P&L of the signals at the price of the first real
purchase, taken only if the strategy's edge threshold still holds at that price; (c) the outcome
of signals never tradable. The absence of a trade does not prove that no offer stood, so this
is a check of plausibility, not a corrected backtest.

**D-044 extension (2026-12-26, declared after the lows result, before running it).** The same
check on daily highs with the live configuration (Polymarket blend, 5c, nine forecasts), whose 76
forward trades earned +7.8c.

**D-044 outcome (2026-12-26).** 22,536 public trades of the lows markets, first hour after each
signal. Primary: 115 of 519 signals see any purchase of the contract, 48 at or below the assumed
price; re-priced at the first real purchase, 49 trades earn -11.9c [-21.8, -6.2]. Live lows
configuration: 41 of 177, 8 at or below, median real price 24c above the assumed; 8 trades, -7.8c.
Three hours instead of one: 14 of 177, 13 trades, -13.5c. Live highs: 61 of 76, 18 at or below, 10
trades, +22.6c: too few to conclude. The forward test was passed on prices that were mostly not
available: no tradable edge on lows is claimed. The paper, the page and the run guide say so.

## D-045 Polymarket tickets off by default (2026-12-26)
D-040 gave tickets for daily lows because of their backtested profit. D-044 found that its prices
were mostly not available, and the user agreed to switch them off. The page still prices every
market; ``--polymarket-bets lows`` or ``all`` brings tickets back, for following on paper.
