# How to run and test Kalshi Weather Edge

Everything here is **read-only**: it reads Kalshi's public market data and public weather
data, and it never logs in or places an order. The simulator has two modes: **replay**, which steps
through the recorded history, and **live**, which shows today's markets. Nothing is invented:
every price, forecast and outcome on screen is a real recorded or live value.

These steps were checked on a fresh copy of the repository on 14 November 2026: all tests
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
* **or build it yourself** from the full pipeline (several hours of downloads, see step 9):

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

**Live: today's markets.** For every open New York event: live bids, asks and displayed
sizes; the market, model and strategy probabilities; and the edge after fees. Each
recommended bet shows:

* **the chance it wins**, as the strategy estimates it, against the break-even chance
  implied by the price plus fee;
* **the track record**: how often past bets at that stated chance actually won (for example,
  bets stated at 40-60% won 51.5% of the time over 1,853 recorded bets), with a 95% interval;
* the expected value per contract, the payout if it wins and the loss if it does not, and the
  fee.

A table at the bottom gives the full track record across all 8,494 recorded bets, plus a
session blotter and an activity log. Books refresh every 30 seconds, the
model every 15 minutes; the first fit takes one to two minutes. For all seven cities:

```bash
uv run kwe sim --cities all
```

Offline, or for replay only:

```bash
uv run kwe replay
```

Stop with **Ctrl+C**. Use `--port 8790` if port 8787 is busy.

**How to read the live tab.** It is a display, not evidence: the blotter lives only in
memory, and between the five official decision times it reuses the nearest one's settings.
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

## 8. Rebuild the paper (optional)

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

## 9. Reproduce every result from scratch (optional, several hours)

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

* **`uv: command not found`**: reopen the terminal after installing uv.
* **The page stays on "fitting model"**: the first fit downloads recent forecasts and
  observations; give it two minutes. The log at the bottom shows progress and any error.
* **`Address already in use`**: another program uses port 8787; add `--port 8790`.
* **HTTP 429 errors**: Kalshi's public rate limit; the program waits and retries.
* **REPLAY tab says "unavailable"**: the data bundle is missing; see step 5.
* **No open events**: Kalshi lists each day's market at 10:00 New York time the day before;
  outside that window there may be only one open event.
