# Kalshi Weather Edge - one-command reproduction: `make setup && make all`
UV ?= uv
RUN := $(UV) run

.PHONY: setup ingest validate-data features train evaluate backtest robustness holdout corrected event-study \
        figures report paper-trade paper-report watch sim replay sim-bundle test lint typecheck all

setup:            ## install the pinned environment (and Quarto/TinyTeX if missing)
	$(UV) sync
	@command -v quarto >/dev/null 2>&1 || echo "NOTE: install Quarto (https://quarto.org) to render the report"

ingest:           ## download all sources into data/raw (cached, resumable) and build clean tables
	$(RUN) kwe ingest

validate-data:    ## schema re-validation, coverage table, label cross-check report
	$(RUN) kwe validate-data

features:         ## decision-level features through the point-in-time layer
	$(RUN) kwe features

train:            ## walk-forward predictive distributions (validation period only)
	$(RUN) kwe train

evaluate:         ## RQ1-RQ3 on validation data
	$(RUN) kwe evaluate

backtest:         ## RQ5 on validation data: variant search, frozen strategy, baselines
	$(RUN) kwe backtest

robustness:       ## frozen strategy on validation under harsher execution assumptions
	$(RUN) kwe robustness

holdout:          ## evaluate the frozen models and strategy on the locked holdout (logged)
	$(RUN) kwe holdout

event-study:      ## RQ4: speed of information incorporation
	$(RUN) kwe event-study

figures:
	$(RUN) kwe figures

report: figures   ## render the paper-style report (HTML + PDF)
	$(RUN) python reports/report_text.py
	$(RUN) python reports/build_report.py

paper-trade:      ## log hypothetical orders at live asks (never places real orders)
	$(RUN) kwe paper-trade

watch:            ## live terminal-style page at http://127.0.0.1:8787 (read-only)
	$(RUN) kwe watch

sim:              ## simulator: live order books + replay of the recorded history (read-only)
	$(RUN) kwe sim

replay:           ## replay of the recorded history only; works offline
	$(RUN) kwe replay

sim-bundle:       ## collect the recorded data the replay needs into data/sim/
	$(RUN) kwe sim-bundle

paper-report:
	$(RUN) kwe paper-report

test:
	$(RUN) pytest

lint:
	$(RUN) ruff check src tests
	$(RUN) ruff format --check src tests

typecheck:
	$(RUN) mypy

corrected:        ## lookahead-free evaluation of the frozen signal on both segments (D-023)
	$(RUN) kwe corrected validation
	$(RUN) kwe corrected holdout
	$(RUN) kwe early-exit validation
	$(RUN) kwe early-exit holdout

all: ingest validate-data features train evaluate backtest robustness holdout corrected event-study report
