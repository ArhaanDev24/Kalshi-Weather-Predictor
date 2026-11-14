# RESULTS

Plain-language summary of what the project found for Kalshi's New York City daily
high-temperature market, August 2021 to November 2026. Numbers in brackets are 95% confidence
intervals. "Validation" is December 2022 to October 2025; "holdout" is the most recent 375
days, set aside before any model was built.

## What I found

**1. A post-processed forecast is good, and same-day observations matter most.**
The best model (gradient-boosted quantiles on top of seven sources of numerical guidance)
has an average error of about 1.7 °F at noon the day before and 0.9 °F at 3 PM on the day.
Its CRPS skill over climatology is 0.79 [0.76, 0.82] on the holdout. Adding the highest
temperature observed so far cuts the 3 PM error by almost half; no modelling choice matters
as much.

**2. The market is well calibrated, and it got much tighter.**
Through 2025 quotes were wide (typically 5 cents, 16 cents early in the morning) and mid
prices overstated mid-range buckets by 8 to 12 points. Since late 2025 the typical spread is
one cent and prices are close to calibrated (slope of outcome on price 1.03 [1.00, 1.07]);
only longshots under 15 cents remain overpriced, by one to two points.

**3. The market forecasts better than the model, at every lead time.**
Holdout log loss is 0.94 for the market against 1.10 for the model. The gap is small the day
before and large on the day itself.

**4. The model still knows something the price does not.**
In a regression of outcomes on both forecasts, the model keeps a weight of 0.28 [0.12, 0.43]
next to the market's 1.00, and a blend of the two beats the market alone at all five decision
times on the holdout (significantly at three). The improvement is small.

**5. Prices react instantly to observations and hardly at all to new model runs.**
When a station report sets a new daily maximum, about half of the model's reaction is already
in the price before the report reaches a public feed. When a new NBM or GFS-MOS bulletin
comes out, the price has taken on only 13% [1%, 27%] and 7% [−2%, 15%] of the model's update
four hours later.

**6. Whether this makes money is not settled.**
Buying one contract whenever the model-market blend beat the ask by more than 3 cents after
fees:

* validation: +1.3 cents per contract [−3.1, +4.3], 662 trades. No demonstrable edge.
* holdout: +5.8 cents per contract [+2.5, +9.3], 892 trades, 65% winners.

At a realistic size of ten contracts per trade, the holdout year earned $431 [$139, $722].
Selling early does not work: exiting at the bid at the next decision time, and paying the fee
twice, gives −6.0 cents per contract on validation and −0.6 on the holdout.

The holdout result was strong enough (Sharpe above 3) to trip the project's own leak alarm.
I checked candle timestamps against trade tapes, quote staleness, post-trade price paths and
input accuracy, and re-ran everything with every forecast delayed six more hours; the edge
stayed (+6.1 cents [+2.2, +9.7]) and I found no leak. In NYC it is still one year, and
the NYC years before it do not show the same thing (item 7 covers other cities).

**7. The edge shows up in six cities I never tuned on, and it starts earlier there.**
Running the identical, frozen NYC strategy on Denver, Philadelphia, Los Angeles, Miami, Austin
and Chicago: +4.9 cents per contract [+2.7, +7.2] from January to October 2025 (2,353 trades)
and +4.0 cents [+2.2, +5.7] since November 2025 (4,167 trades). In 2023 and 2024 there is
nothing, on only 420 trades. That makes a fluke of selection unlikely, and it shows the edge
did not begin with my holdout period. It is uneven: Los Angeles and Miami are clearly positive
in both periods, Chicago is flat throughout. Because pooling six cities gives a Sharpe ratio of
4.5, I repeated the leak checks there (shuffled forecasts lose money, early exit loses money, and
delaying every forecast six more hours leaves +3.7 and +3.9 cents) and found no leak. All seven cities share
one calendar, so this is about nineteen months of evidence, not several independent years.
**After the switch to The Weather Company's settlement data on 14 August 2026, the six-city edge disappears (+0.4c [-1.9c, +3.1c] on 699 trades) while NYC's holds (+6.8c [+0.1c, +13.7c] on 220).** Model-free favourite-longshot rules lose money on validation and break even on the holdout, so the edge is not that bias in disguise (DECISIONS D-033). Across all 186 variants of the validation search, re-run at one contract per signal, the best is not significant once the search is accounted for (Hansen's SPA p = 0.18; D-034).

**8. I caught a flaw in my own first backtest.**
The first version capped trade size at a share of the volume traded in the hour *after* each
decision. That quietly made the profitable trades bigger. It reported +$6,287 on the holdout;
the corrected, lookahead-free versions above are the ones to use. The correction was
committed before I looked at the holdout again.

**9. The model has a blind spot the market does not: midnight highs.**
On about 8% of days the high is set in the first two hours of the day, usually ahead of a cold
front. The evening before such days the model's error is about 40% larger than usual and its
gap to the market five times larger, because it does not look at the current temperature
when forecasting tomorrow. Giving it three "how is it going right now" inputs, chosen and
tested on validation data only, improves it everywhere a little (CRPS 1.025 against 1.058)
and on those days somewhat more, but the market still handles them far better. This variant
runs in the live paper trader from 13 November 2026; none of the results above use it.

**10. The live paper-trading record starts on 13 November 2026.**
GitHub ran the scheduled paper trades hours late, and the trader skipped them all. It now
records each decision time at the first run after it and logs how late that run was.

## Data quality notes

* Kalshi's settlement matched the NWS climate report on 1,916 of 1,917 cross-checked days.
  The one exception was a preliminary report standing in for a missing final one.
* Kalshi changed the settlement source from the NWS report to The Weather Company on
  14 August 2026. All 89 days since then still match the NWS report.
* The official high settled below the highest hourly-report temperature on 0.6% of days, so
  the "temperature so far" is treated as a soft floor, not a hard one.
* No archive of true ensemble forecasts was available; the model uses seven deterministic
  sources instead.

## Resume bullet

> Built a point-in-time research pipeline (Python, Polars, DuckDB, LightGBM) testing the
> efficiency of Kalshi's NYC temperature markets over 1,921 events and 3.5M bid/ask quotes:
> showed the market out-forecasts a post-processed NWP model at every lead time (log loss 0.94
> vs. 1.10) yet omits model information (encompassing weight 0.28, 95% CI [0.12, 0.43]); found
> and corrected a sizing lookahead in my own backtest, replacing an inflated +$6,287 holdout
> P&L with a lookahead-free +5.8¢ per contract [2.5¢, 9.3¢]; NYC validation does not confirm
> it, and six untouched cities replicate it out-of-sample (+4.0¢ [+2.2¢, +5.7¢]) only until
> the August 2026 change of settlement source.

## Project summary (three bullets)

* **Forecasting:** EMOS and gradient-boosted quantile models on seven guidance sources, with
  strict walk-forward training and an as-of join layer that enforces publication latency;
  CRPS skill 0.79 [0.76, 0.82] over climatology on a locked 375-day holdout, with same-day
  observations cutting 3 PM error to 0.9 °F.
* **Market analysis:** scored the market as a forecaster on identical events and timestamps;
  it beats the model at all five lead times and is calibrated (slope 1.03 [1.00, 1.07]), but
  absorbs new model bulletins slowly (13% of a model update priced in after four hours)
  while pricing new observations before they reach a public feed.
* **Backtest honesty:** fills at the actual ask with dated fees and event-level Kelly sizing;
  186 variants counted in a Deflated Sharpe Ratio; block-bootstrap intervals; three leak
  tests; a correction of a forward-looking liquidity cap, committed before the holdout was re-run; result of +1.3¢
  [−3.1¢, +4.3¢] per contract on validation and +5.8¢ [+2.5¢, +9.3¢] on the holdout, which
  survived a five-part leak investigation, and replicated out-of-sample in six other cities
  (+4.9¢ [+2.7¢, +7.2¢] in Jan-Oct 2025 and +4.0¢ [+2.2¢, +5.7¢] since), but not after the
  August 2026 settlement change (+0.4¢ [−1.9¢, +3.1¢]); no edge in 2023-24.
