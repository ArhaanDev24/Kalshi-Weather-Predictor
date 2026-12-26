# How to run and test Weather Market Edge

The program reads Kalshi's public market data and public weather data. It never logs in to
Kalshi and never places an order: on the Live tab it tells you what to buy, how many contracts
and how much you risk, and **you** place the order yourself on kalshi.com. The simulator has two modes: **replay**, which steps
through the recorded history, and **live**, which shows today's markets. Nothing is invented:
every price, forecast and outcome on screen is a real recorded or live value.

These steps were checked on a fresh copy of the repository on 14 November 2026 (the live tickets and journal on 17 November 2026): all tests
passed, the paper trader ran, the live page came up, and the replay reproduced the paper.

## 1. Install two tools (once)

You need **git** and **uv** (uv installs the right Python by itself).

**macOS** (in Terminal):

```bash
xcode-select --install
```

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Windows** (in PowerShell): install Git from https://git-scm.com/download/win, then

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Linux**: install git with your package manager, then

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Close and reopen the terminal afterwards so `uv` is found.

**macOS only: install libomp.** The forecast model uses LightGBM, which needs the OpenMP
library that macOS does not include. Without it, `kwe sim` stops with
`Library not loaded: @rpath/libomp.dylib`. Install Homebrew (https://brew.sh) if you do not
have it, then:

```bash
brew install libomp
```

## 2. Get the code

```bash
git clone https://github.com/ArhaanDev24/Kalshi-Weather-Predictor.git
```

```bash
cd Kalshi-Weather-Predictor
```

If the repository is private, sign in to GitHub when git asks, or download it as a ZIP from
the GitHub page (green "Code" button) and unzip it.

## 3. Install the project (once, about a minute)

```bash
uv sync
```

This creates a private Python 3.12 environment in `.venv` with every pinned dependency.
(`make setup` does the same on macOS and Linux.)

## 4. Test it

Run the test suite (about 30 seconds; it uses saved fixtures, so it needs no internet):

```bash
uv run pytest
```

You should see every test pass (a few replay tests are skipped until the data bundle is in
place). The tests include the lookahead checks: a forecast published one
second after a decision must be ignored, shuffled forecasts must lose money, and so on.

Optional code-quality checks:

```bash
uv run ruff check src tests
```

```bash
uv run mypy
```

## 5. Add the recorded data for replay (once)

The replay mode steps through the real history: Kalshi's recorded quotes and results, the
model's walk-forward forecasts and the weather data available at each moment, for seven
cities from December 2022 to November 2026. These files are not in the repository. Either:

* **use the bundle you were given:** unzip `kwe-sim-bundle.zip` into the `data` folder, so
  that the files sit in `data/sim/` (`data/sim/panel.parquet`, `data/sim/manifest.json`, ...);
* **or build it yourself** from the full pipeline (several hours of downloads, see step 10):

```bash
uv run kwe sim-bundle
```

Without the bundle, everything except replay still works.

## 6. Run the simulator

```bash
uv run kwe sim
```

Open **http://127.0.0.1:8787**. There are two tabs, **Live** and **Replay**, and a **Theme**
button for dark or light.

**Replay: the recorded history, decision by decision.**

1. Choose a city and a period: the holdout year (Nov 2025 to Nov 2026), the validation years
   (Dec 2022 to Oct 2025) or both. Click **RUN**.
2. Press **PLAY** (or the space bar). Each step is one of the five daily decision times.
   Use the speed menu, the arrow keys (shift for ten steps), the slider, or **Go to date**.
3. On screen at every step:
   * the bucket ladder with the recorded bid and ask, the market, model and signal
     probabilities, the edge after fees, and the trade the strategy made;
   * the forecasts and observations that were public at that moment;
   * the model's full temperature distribution against the market's prices;
   * the running result, counting only trades whose events have settled, and the equity
     curve up to that date, with the August 2026 settlement switch marked;
   * the last settled day's official high, and a trade tape.
   Outcomes stay hidden ("pending") until the event's day is over, exactly as a trader at
   that moment would have seen it.
4. **Try other settings:** change the signal, the threshold (in cents) or the sizing and
   click RUN; the strategy is re-run on the same recorded data with the paper's backtest
   engine. **FROZEN** restores the paper's strategy, which reproduces the paper's numbers
   (NYC holdout: 892 trades, +5.8¢ per contract). Anything you find by trying settings on
   the holdout is exploratory: the paper fixed its settings before looking.

**Live: today's markets, with buy tickets for your own Kalshi account.**

1. **Set your budget** in the card at the top: the total money you are willing to risk, the
   most on one bet, the most per day, and the aggressiveness (0.25 Kelly is what was tested).
   Click **Save**. It is stored only on your computer, in `data/live/settings.json`.
2. **Wait for a recommended bet.** Most of the time there is none: the strategy only bets when
   its win chance beats the price plus fee by 3¢. Each bet card shows the chance it wins, the
   break-even chance, the track record of past bets at that chance, and a **ticket**:
   "BUY 30 YES at 20¢ or better", what you pay (the most you can lose), profit if it wins,
   expected profit, share of your money, and which limit set the size.
3. **Place it yourself.** Follow the link to the market on kalshi.com, pick the bracket the
   ticket names, choose Buy YES (or NO), a **limit** order at the ticket's price and the
   ticket's number of contracts. If the price has moved above the ticket's price, skip it.
4. **Record the fill.** Click **Record this fill** on the ticket; the trade journal is filled
   in for you. Change the contracts and price to what Kalshi actually filled (and the fee, if
   Kalshi shows a different one), then **Record fill**. A partial fill is just a smaller number.
5. **Watch your positions.** The positions table shows each holding, its value at the current
   bid, your P&L, and advice: **HOLD**, or **SELL** when you could sell now for more (after
   the fee) than the model thinks the contract is worth, by more than 3¢. If you sell on
   Kalshi, record it as "Sold". After each day ends, the result is fetched from Kalshi
   automatically and the position is settled; the "Your record" card then compares how often
   your bets won with the win chance stated when you placed them.

**Polymarket: every daily temperature market.** The page also lists every open Polymarket
daily **highest** and **lowest** temperature market, about 50 cities worldwide in °C or °F, and
prices each one with a model built for Polymarket's own settlement rule:

* **What settles the market.** The highest (or lowest) temperature in the routine weather
  reports (METARs) of one airport over the local day, rounded to a whole degree. The program
  rebuilds that number from the public report archive; on the 26 New York days since Polymarket
  adopted this rule it matched Polymarket's result every time.
* **What it forecasts with.** Four global weather models (GFS, ECMWF, ICON, GEM, via
  Open-Meteo), corrected for each airport's recent bias and spread over the last 60 days, and
  on the day itself the reports already in (the high cannot end below what has been seen).
* **How it keeps up.** Reports are re-read every 30 minutes, forecasts every 3 hours,
  the list of markets every 15 minutes and the order books every 30 seconds.
* **Buy and sell.** Each recommended bet comes with a ticket (BUY YES or BUY NO, contracts,
  price, risk); positions you record show SELL or HOLD advice.

> **Read this first (26 December 2026).** The lows results below assume you can trade 2¢ from the
> midpoint. A forward test repeated them, but Polymarket's own trade record shows that in the hour
> after a signal someone bought at the assumed price or better for only **8 of 177** lows bets, and
> the few bets re-priced at real trades lost money. There is no evidence that these bets make
> money. Use paper money. Polymarket's weather fee has been 1% (was 5%) since 20 November 2026.

**Polymarket buy tickets are given for daily lows.** The model was improved on past weather
(March to October 2026) and then checked once against Polymarket's own prices
(2,466 markets at 48 airports, 23 October to 19 November 2026):

* **Daily lows:** the strategy made **+15.1¢ per contract** (95% range +12.7¢ to +19.0¢, 498
  bets, 84% won). This was spotted after looking, so it is promising, not proven.
* **Daily highs:** it lost **−4.0¢ per contract** (−6.6¢ to −2.3¢, 2,385 bets). Highs are
  shown with the model's chances but no tickets.

To include highs anyway, or turn Polymarket tickets off:

```bash
uv run kwe sim --polymarket-bets all
```

```bash
uv run kwe sim --polymarket-bets none
```

Daily *lows* did better in that check (+6.5¢ per contract), but that was found after looking,
so it is being tested again only on markets from 21 November 2026 onward. After a few weeks:

```bash
uv run kwe polymarket-check --kind low --since 2026-11-21
```

Use the filters above **Open markets** to search a city, pick a venue, highs or lows, or show
only markets with a recommended bet. Other weather markets (Hong Kong, hurricanes, earthquakes,
yearly climate) are listed at the bottom but not priced. To see a station's track record, run
`uv run kwe polymarket-check` once (about an hour); each market then shows how the model did
against Polymarket's prices there. Be careful:

* The station model is new and has only a few weeks of history under the current rule. It is
  not the model tested in the paper.
* Polymarket's main site lets US residents (and those of several other countries) only close
  positions, not open new ones. Check you are allowed to trade it before using a ticket.
* Open-Meteo's free service allows about 10,000 requests a day per internet connection; the
  program needs roughly 3,000. If you restart it many times in one day and hit the limit, the
  page says so and keeps the last prices until the limit resets (midnight UTC).

`--polymarket none` turns Polymarket off; `--polymarket london,nyc` shows only those cities.

The journal is saved in `data/live/journal.json` and survives restarts. To start over, stop
the program and delete the `data/live` folder.

**Is it real money-making? Not proven.** The tested strategy made +5.8¢ per contract on the
New York holdout year, but only +1.3¢ (not statistically significant) over the three earlier
years; the search over strategies does not pass a data-snooping test (p = 0.18); and across
the six other cities the edge is about zero since Kalshi switched settlement source in August
2026. The SELL advice was never backtested (the tested strategy always held to settlement).
Bets the model rates below 20% have won less often than stated. Use small amounts you can
afford to lose and treat the first weeks as a test: compare "Your record" with the stated
chances before risking more.

Further down the page: every open market's bids, asks, displayed sizes, the market, model and
strategy probabilities and the edge after fees; the full track record across 8,494 recorded
bets; and an activity log. Books refresh every 30 seconds, the model every 15 minutes; the
first fit takes one to two minutes. For all seven cities:

```bash
uv run kwe sim --cities all
```

Offline, or for replay only:

```bash
uv run kwe replay
```

Stop with **Ctrl+C**. Use `--port 8790` if port 8787 is busy.

**How to read the live tab.** Between the five official decision times it reuses the nearest
one's settings, which is outside the tested protocol.
Very large "edges" usually mean the model is wrong (for example on days whose high comes just
after midnight), not that money is on the table.

## 7. Record paper trades (the official record)

```bash
uv run kwe paper-trade
```

This records the most recent decision time for each open event once, with the live asks and
displayed depth, and writes:

* `data/paper/summary/<date>.md`: a readable list of the hypothetical orders;
* `data/paper/orders/` and `data/paper/books/`: the raw records (append-only).

Running it again before the next decision time records nothing new. To force a run right now
regardless of the clock:

```bash
uv run kwe paper-trade --force
```

After events settle, compare the paper results with the backtest:

```bash
uv run kwe paper-report
```

This writes `data/paper/paper_report.md`. It needs a few days of recorded trades before it
says anything.

**Run it automatically.** On GitHub, the workflow `.github/workflows/paper_trade.yml` runs
`paper-trade` every hour and `paper-report` daily, and commits the records to the
`paper-logs` branch. To start it by hand: repository page → **Actions** → **paper-trade** →
**Run workflow**.

## 8. Re-run the Polymarket comparison (optional, about 45 minutes)

```bash
uv run kwe polymarket-ingest
```

```bash
uv run kwe polymarket
```

The first downloads every Polymarket event and each bucket's one-minute price history for
the six cities (public data, cached in `data/raw/polymarket`); the second writes
`reports/tables/polymarket.json`, which the paper's Polymarket section reads.

## 9. Rebuild the paper (optional)

The result tables are committed, so the paper can be rebuilt without downloading anything:

```bash
uv run python reports/report_text.py
```

```bash
uv run python reports/build_report.py
```

This needs pandoc (https://pandoc.org/installing.html) and writes `reports/report.html`.
To also print `reports/report.pdf`, install Node.js and, in the repository folder, run
`npm install playwright` and then `npx playwright install chromium` once.

## 10. Reproduce every result from scratch (optional, several hours)

```bash
make all
```

This downloads about five years of Kalshi prices and weather data (several hours at Kalshi's
public rate limit; downloads are cached and resume if interrupted), then rebuilds every table
and the paper. The holdout guard checks that the frozen settings are unchanged and logs the
run as a reproduction. On Windows without `make`, run the steps listed on the `all:` line of
the `Makefile` one by one as `uv run kwe <step>`.

To rebuild the replay bundle afterwards for all seven cities, also run the six-city
replication (another few hours of downloads), then collect the bundle:

```bash
KWE_CONFIG=config.cities.yaml uv run kwe ingest
```

```bash
KWE_CONFIG=config.cities.yaml uv run kwe replicate
```

```bash
uv run kwe sim-bundle
```

## Troubleshooting

* **`Library not loaded: @rpath/libomp.dylib`** (macOS): run `brew install libomp` (step 1),
  then start again. If it persists: `uv sync --reinstall-package lightgbm`.
* **`uv: command not found`**: reopen the terminal after installing uv.
* **The page stays on "fitting model"**: the first fit downloads recent forecasts and
  observations; give it two minutes. The log at the bottom shows progress and any error.
* **`Address already in use`**: another program uses port 8787; add `--port 8790`.
* **HTTP 429 errors**: Kalshi's public rate limit; the program waits and retries.
* **REPLAY tab says "unavailable"**: the data bundle is missing; see step 5.
* **No open events**: Kalshi lists each day's market at 10:00 New York time the day before;
  outside that window there may be only one open event.
