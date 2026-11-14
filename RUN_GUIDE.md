# How to run and test Kalshi Weather Edge

Everything here is **read-only**: it reads Kalshi's public market data and public weather
data, and it never logs in or places an order. "Simulation" means paper trading: the program
works out what the strategy *would* buy at the live prices and records it.

These steps were checked on a fresh copy of the repository on 14 November 2026: all 134
tests passed, the paper trader ran, and the live page came up.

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

You should see `134 passed`. The tests include the lookahead checks: a forecast published one
second after a decision must be ignored, shuffled forecasts must lose money, and so on.

Optional code-quality checks:

```bash
uv run ruff check src tests
```

```bash
uv run mypy
```

## 5. Watch the strategy live (the "simulation")

```bash
uv run kwe watch
```

Then open **http://127.0.0.1:8787** in your browser. The first screen says it is fitting the
model; after one to two minutes the blue terminal page shows, for every open New York event:

* each temperature bucket's live bid, ask and displayed size;
* the market's, the model's and the blended probability;
* the edge after fees on each side, and the orders the strategy would send right now;
* a simulated session blotter with running profit and loss, and a log.

Order books refresh every 30 seconds and the model every 15 minutes. Stop it with
**Ctrl+C** in the terminal.

Useful options:

```bash
uv run kwe watch --cities all
```

shows NYC plus Denver, Philadelphia, Los Angeles, Miami, Austin and Chicago (about two minutes
of fitting per city).

```bash
uv run kwe watch --port 8790 --refresh 20
```

uses another port (if 8787 is busy) and refreshes the books every 20 seconds.

Add `?theme=green` to the address for the green-screen look.

**How to read it.** The page is a display, not evidence: the blotter lives only in memory,
and between the five official decision times it reuses the nearest decision time's settings.
Very large "edges" usually mean the model is wrong (for example on days whose high comes just
after midnight), not that money is on the table.

## 6. Record paper trades (the official record)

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

## 7. Rebuild the paper (optional)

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

## 8. Reproduce every result from scratch (optional, several hours)

```bash
make all
```

This downloads about five years of Kalshi prices and weather data (several hours at Kalshi's
public rate limit; downloads are cached and resume if interrupted), then rebuilds every table
and the paper. The holdout guard checks that the frozen settings are unchanged and logs the
run as a reproduction. On Windows without `make`, run the steps listed on the `all:` line of
the `Makefile` one by one as `uv run kwe <step>`.

## Troubleshooting

* **`uv: command not found`**: reopen the terminal after installing uv.
* **The page stays on "fitting model"**: the first fit downloads recent forecasts and
  observations; give it two minutes. The log at the bottom shows progress and any error.
* **`Address already in use`**: another program uses port 8787; add `--port 8790`.
* **HTTP 429 errors**: Kalshi's public rate limit; the program waits and retries.
* **No open events**: Kalshi lists each day's market at 10:00 New York time the day before;
  outside that window there may be only one open event.
