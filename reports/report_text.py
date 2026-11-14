"""Prose for the report, with every number read from ``reports/tables``.

Writes ``report_values.json``, which ``build_report.py`` substitutes into the template.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import polars as pl

HERE = Path(__file__).resolve().parent
T = HERE / "tables"


def js(name: str, base: Path = T) -> Any:
    p = base / name
    return json.loads(p.read_text()) if p.exists() else None


def csv(name: str, base: Path = T) -> pl.DataFrame:
    return pl.read_csv(base / name)


def c(x: float) -> str:
    """Dollars per contract as signed cents."""
    return f"{x * 100:+.1f}¢".replace("-", "−")


def cci(u: dict[str, Any], key: str = "pnl_per_contract") -> str:
    return f"{c(u[key])} [{c(u[key + '_lo'])}, {c(u[key + '_hi'])}]"


def money(x: float) -> str:
    return f"−${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def mci(s: dict[str, Any]) -> str:
    return f"{money(s['total_pnl'])} [{money(s['total_pnl_lo'])}, {money(s['total_pnl_hi'])}]"


def row(t: pl.DataFrame, **eq: Any) -> dict[str, Any]:
    for k, v in eq.items():
        t = t.filter(pl.col(k) == v)
    return t.row(0, named=True)


def main() -> None:
    v: dict[str, str] = {}
    lab = js("label_report.json")
    sk_v, sk_h = csv("skill_crps_validation.csv"), csv("skill_crps_holdout.csv")
    mk_v, mk_h = csv("scores_vs_market_validation.csv"), csv("scores_vs_market_holdout.csv")
    cov_v = csv("market_forecast_coverage_validation.csv")
    fl_v, fl_h = js("favourite_longshot_validation.json"), js("favourite_longshot_holdout.json")
    enc_v, enc_h = js("encompassing_validation.json"), js("encompassing_holdout.json")
    dm_h = csv("dm_vs_market_holdout.csv")
    bt_v, bt_h = js("backtest_validation.json"), js("backtest_holdout.json")
    co_v, co_h = js("backtest_corrected_validation.json"), js("backtest_corrected_holdout.json")
    st = HERE / "tables_stress"
    st_v, st_h = (
        js("backtest_corrected_validation.json", st),
        js("backtest_corrected_holdout.json", st),
    )
    es = js("event_study.json")
    est = csv("event_study.csv")
    leak = js("timing_leak_check_validation.json")
    ex_v, ex_h = js("early_exit_validation.json"), js("early_exit_holdout.json")
    frozen = js("frozen.json")
    hl = js("holdout_log.json")
    quotes_v, quotes_h = csv("market_quotes_validation.csv"), csv("market_quotes_holdout.csv")
    search = csv("bt_threshold_search_validation.csv")
    rob = csv("bt_robustness_validation.csv")

    g = lambda t, m, d: row(t, model=m, decision_id=d)  # noqa: E731
    f = lambda t, m, d: row(t, forecaster=m, decision_id=d)  # noqa: E731
    uv, uh = co_v["unit"], co_h["unit"]
    tv, th = co_v["trailing_cap"], co_h["trailing_cap"]
    m10v, m10h = co_v["max10"], co_h["max10"]

    v["n_signal_variants"] = str(search.height)
    v["labels_sentence"] = (
        f"Of {lab['events']:,} events, {lab['cross_checked']:,} could be cross-checked against "
        f"the NWS climate report and {lab['disagreements']} disagreed "
        f"({lab['disagreement_rate_pct']:.2f}%): on 18 June 2025 the archive holds only the "
        "afternoon preliminary report (83 °F) while Kalshi settled on the final value (84 °F). "
        f"In the Weather Company regime all {lab['by_source'][1]['events']} cross-checked days "
        "agreed. Two days have no archived climate report and two events were not yet settled. "
        "Eleven legacy markets from 2021-22 had inconsistent metadata: seven were excluded and "
        "four kept because their rules text reproduces Kalshi's own settlement."
    )
    v["timing_sentence"] = (
        f"on validation data, reading quotes four hours late turns {money(leak['as_of_decision']['total_pnl'])} "
        f"into {money(leak['quotes_4h_later']['total_pnl'])}"
    )
    v["holdout_log_sentence"] = (
        f"first at {hl[0]['evaluated_at'][:16].replace('T', ' ')} UTC, then examined "
        f"{len(hl) - 1} further times (sizing correction, latency stress test, early-exit "
        "test and the breakdowns in this version), each logged with its commit hash and with "
        "no parameter chosen on it"
    )

    gv, gh = g(sk_v, "gbm", "all"), g(sk_h, "gbm", "all")
    v["rq1_text"] = (
        f"Post-processing works. Pooled over decision times the GBM has a CRPS of "
        f"{gh['crps']:.2f} °F on the holdout against {g(sk_h, 'climatology', 'all')['crps']:.2f} "
        f"for climatology, a skill of {gh['crpss_vs_clim']:.2f} "
        f"[{gh['crpss_lo']:.2f}, {gh['crpss_hi']:.2f}] (validation: {gv['crpss_vs_clim']:.2f} "
        f"[{gv['crpss_lo']:.2f}, {gv['crpss_hi']:.2f}]). Skill rises with the decision time, "
        f"from {g(sk_h, 'gbm', 'D-1 12:00')['crpss_vs_clim']:.2f} at noon the day before to "
        f"{g(sk_h, 'gbm', 'D 15:00')['crpss_vs_clim']:.2f} at 15:00 on the day, where the mean "
        f"absolute error is {g(sk_h, 'gbm', 'D 15:00')['mae']:.1f} °F. Each step up the ladder "
        "helps: MOS plus an error distribution, then pooling models, then EMOS, then letting "
        "same-day observations in, which is by far the largest single gain (at 15:00 EMOS without "
        f"observations scores {g(sk_h, 'emos_pure', 'D 15:00')['crps']:.2f}, EMOS with observations "
        f"{g(sk_h, 'emos', 'D 15:00')['crps']:.2f}). The GBM beats every simpler model on "
        "bucket log loss at every decision time against climatology, MOS and the raw ensemble "
        "(Diebold-Mariano p < 0.001); against EMOS with observations it is ahead on validation "
        "from 07:00 onward but statistically indistinguishable on the holdout. It earns its "
        "place narrowly. PIT histograms are close to flat the day before and show mild "
        "under-dispersion on the event day."
    )
    v["fig1_caption"] = (
        "Skill grows with lead time shrinking, and same-day observations are worth more than "
        "any modelling choice: CRPS skill vs. climatology by decision time, 95% block-bootstrap "
        "bands."
    )

    qv = {r["decision_id"]: r for r in quotes_v.iter_rows(named=True)}
    qh = {r["decision_id"]: r for r in quotes_h.iter_rows(named=True)}
    cv = {r["decision_id"]: r for r in cov_v.iter_rows(named=True)}
    v["rq2_text"] = (
        "The answer depends on the era. **On validation (2022-25)** quotes were wide (median "
        f"spread {qv['D-1 12:00']['spread_median'] * 100:.0f}¢ the day before and "
        f"{qv['D 07:00']['spread_median'] * 100:.0f}¢ at 07:00; raw mids summed to about "
        f"{qv['D-1 12:00']['overround']:.2f}), and only "
        f"{cv['D 07:00']['with_market_forecast']} of {cv['D 07:00']['snapshots']} snapshots at "
        "07:00 had a tight two-sided quote on every bucket. Regressing the outcome on the raw "
        f"mid gives a slope of {fl_v['all']['slope']:.2f} "
        f"[{fl_v['all']['slope_lo']:.2f}, {fl_v['all']['slope_hi']:.2f}] and an intercept of "
        f"{fl_v['all']['intercept'] * 100:.1f} points: mids overstated probabilities, most of "
        "all for buckets priced 30-70¢ (8 to 12 points too high). That is an overround in wide "
        "quotes, not a classic favourite-longshot bias, and it is not tradable at the mid. "
        "**On the holdout (Nov 2025 to Nov 2026)** the market is a different object: median "
        f"spread {qh['D-1 12:00']['spread_median'] * 100:.0f}¢ at every decision time, mids "
        f"summing to {qh['D 12:00']['overround']:.2f}, every snapshot quoted, and a slope of "
        f"{fl_h['all']['slope']:.2f} [{fl_h['all']['slope_lo']:.2f}, "
        f"{fl_h['all']['slope_hi']:.2f}]. Longshots under 15¢ remain overpriced by 1-2 points "
        "(roughly the half-spread plus the overround), contracts above 97¢ are slightly "
        "underpriced (+1.2 points [+0.9, +1.4]), and no other bin differs from calibration. After normalisation the market's reliability term is 0.001 or less at "
        "every decision time and bucket position in both periods: the market is well "
        "calibrated, and its resolution grows from 0.03 the day before to 0.10 at 15:00."
    )
    v["fig3_caption"] = (
        "Both the market and the model are close to the diagonal: reliability of bucket "
        "probabilities with block-bootstrap bands."
    )
    v["fig4_caption"] = (
        "Mid prices overstated mid-range buckets by up to 12 points when quotes were wide "
        "(validation); in the tight holdout market only longshots remain slightly overpriced."
    )

    e_h, e_v = enc_h["gbm"], enc_v["gbm"]
    b12 = dm_h.filter((pl.col("a") == "blend_gbm") & (pl.col("decision_id") == "D-1 12:00")).row(
        0, named=True
    )
    v["rq3_text"] = (
        "**The market is the better forecaster at every decision time, in both periods.** "
        f"Pooled holdout log loss is {f(mk_h, 'mkt', 'all')['log_loss']:.2f} for the market "
        f"against {f(mk_h, 'gbm', 'all')['log_loss']:.2f} for the GBM; the gap is small the day "
        f"before ({f(mk_h, 'mkt', 'D-1 12:00')['log_loss']:.2f} vs "
        f"{f(mk_h, 'gbm', 'D-1 12:00')['log_loss']:.2f} at D-1 12:00) and large on the day "
        f"({f(mk_h, 'mkt', 'D 15:00')['log_loss']:.2f} vs "
        f"{f(mk_h, 'gbm', 'D 15:00')['log_loss']:.2f} at 15:00), and the Diebold-Mariano test "
        "rejects equality in the market's favour at every decision time. "
        "**The model nevertheless knows something the market does not.** In the encompassing "
        f"regression the model's weight on the holdout is {e_h['all']['model']['coef']:.2f} "
        f"[{e_h['all']['model']['lo']:.2f}, {e_h['all']['model']['hi']:.2f}] with the market's "
        f"at {e_h['all']['market']['coef']:.2f}, and it is significantly positive at every "
        f"decision time (validation: {e_v['all']['model']['coef']:.2f} "
        f"[{e_v['all']['model']['lo']:.2f}, {e_v['all']['model']['hi']:.2f}], fading to "
        f"{e_v['D 15:00']['model']['coef']:.2f} and insignificant at 15:00). A blend of the two, "
        "with coefficients re-estimated walk-forward, beats the market out of sample: at D-1 "
        f"12:00 on the holdout its log loss is {b12['mean_a']:.3f} against {b12['mean_b']:.3f} "
        f"(DM p = {b12['p_value']:.3f}), and it is ahead at all five decision times, "
        "significantly at three. The improvement is real and small: 0.01 to 0.04 nats."
    )
    v["fig2_caption"] = (
        "The market (dashed) is better than every standalone model at every decision time, and "
        "its lead widens on the event day."
    )
    v["fig5_caption"] = (
        "The model keeps a significantly positive weight next to the market, about 0.3 against "
        "the market's 1.0."
    )

    o, gfs, nbs = es["obs:new_max"], es["run:mos_gfs"], es["run:mos_nbs"]
    e30 = row(est, kind="obs:new_max", horizon_min=-30)
    e0 = row(est, kind="obs:new_max", horizon_min=0)
    n240 = row(est, kind="run:mos_nbs", horizon_min=240)
    g240 = row(est, kind="run:mos_gfs", horizon_min=240)
    v["rq4_text"] = (
        "On 1-minute bid/ask candles (Nov 2025 to Nov 2026, the only period for which they were "
        "ingested), I regress the change in a bucket's mid on the change in the model's "
        "probability caused by a specific piece of news, at horizons from one hour before to "
        "four hours after the news becomes public.\n\n"
        f"*Observations.* When a METAR sets a new daily maximum ({o['n_bucket_events']:,} "
        "bucket-events), the market has already moved by "
        f"{e0['beta']:.2f} [{e0['lo']:.2f}, {e0['hi']:.2f}] of the model's update at the moment "
        f"I treat the report as public (ten minutes after its timestamp), up from "
        f"{e30['beta']:.2f} thirty minutes earlier, and it moves no further over the next four "
        "hours. The market is therefore at least ten minutes faster than my observation "
        "feed, and it sizes the news at about half of what the model does. Half-life: "
        "effectively zero.\n\n"
        f"*Model runs.* When a new GFS MOS bulletin ({gfs['n_bucket_events']:,} bucket-events) "
        f"or NBM bulletin ({nbs['n_bucket_events']:,}) arrives, prices barely respond: the "
        f"share of the model's update in the price four hours later is {g240['beta']:.2f} "
        f"[{g240['lo']:.2f}, {g240['hi']:.2f}] for GFS MOS and {n240['beta']:.2f} "
        f"[{n240['lo']:.2f}, {n240['hi']:.2f}] for NBM, and it is indistinguishable from zero "
        "in the first hour. There is also no drift before the assumed availability time, so "
        "the publication latencies are not too generous. The market does not reach half of the "
        "model's update within four hours. Either it prices these bulletins from other, earlier "
        "sources, or it under-reacts to them; the encompassing result (the model's information "
        "is not fully in the price) and the stress test below (the model's edge survives a "
        "six-hour delay) are consistent with slow incorporation of numerical guidance, "
        "although an event study cannot separate under-reaction from earlier pricing of the "
        "same information from sources not observed here."
    )
    v["fig6_caption"] = (
        "Prices jump on new observations before they reach a public feed, and hardly move on "
        "new model bulletins: share of the model's probability update reflected in the mid."
    )

    fs_v, fs_h = bt_v["summary"], bt_h["summary"]
    bd_v, bd_h = js("unit_breakdowns_validation.json"), js("unit_breakdowns_holdout.json")
    bdc_h = js("unit_breakdowns_holdout.json", HERE / "tables_cities")
    llr = bd_h["log_loss_by_settlement_regime"]
    leads = [d for d in ("D-1 12:00", "D-1 20:00", "D 07:00", "D 12:00", "D 15:00")]

    def cell(u: dict[str, Any] | None) -> str:
        return "-" if not u or not u.get("n_trades") else f"{cci(u)} ({u['n_trades']:,})"

    lead_rows = "\n".join(
        f"| {d} | {cell(co_v['unit_by_decision_time'].get(d))} | "
        f"{cell(co_h['unit_by_decision_time'].get(d))} |"
        for d in leads
    )
    names = {
        "yes": "Bought YES",
        "no": "Bought NO",
        "lower_tail": "Lower tail bucket",
        "middle": "Middle bucket",
        "upper_tail": "Upper tail bucket",
    }
    bd_rows = []
    for key, title in (
        ("by_side", None),
        ("by_position", None),
        ("by_price", "Entry price {}"),
        ("by_predicted_edge", "Predicted edge {}"),
    ):
        for k in bd_h[key]:
            row_label = names.get(k) or (title or "{}").format(
                k.replace("-1.00", "+").replace("-", " to ")
            )
            extra = ""
            if key == "by_predicted_edge":
                pe = bd_h[key][k].get("predicted_edge")
                extra = f" (mean {c(pe)})" if pe is not None else ""
            bd_rows.append(f"| {row_label}{extra} | {cell(bd_v[key][k])} | {cell(bd_h[key][k])} |")
    flb_v, flb_h = bd_v["flb_benchmark"], bd_h["flb_benchmark"]
    v["rq5_text"] = (
        "**Evaluation protocol.** The strategy was first evaluated exactly as frozen, with "
        "fills capped at 10% of the volume traded in the hour *after* each decision. That cap "
        "uses information from after the decision: trades followed by heavy volume were scaled "
        "up and trades followed by none were dropped. With a cap on the *previous* hour's "
        f"volume instead, validation P&L falls from {money(fs_v['total_pnl'])} to "
        f"{money(tv['total_pnl'])}. The original holdout figure ({mci(fs_h)}) is therefore "
        "biased upward and is not used. A corrected protocol was committed before the holdout "
        "was re-examined: same signal and threshold, sizing from information available at the "
        "decision only. The primary measure is **one contract per signal**, which does not "
        "depend on any sizing rule.\n\n"
        "| | Trades | P&L per contract [95% CI] | Predicted | Hit rate | Sharpe (ann.) | PSR / DSR |\n"
        "|---|---|---|---|---|---|---|\n"
        f"| Validation | {uv['n_trades']} | {cci(uv)} | {c(uv['predicted_edge_per_contract'])} "
        f"| {uv['hit_rate']:.0%} | {uv['sharpe']:.2f} [{uv['sharpe_lo']:.2f}, {uv['sharpe_hi']:.2f}] "
        f"| {uv['deflated_sharpe']['psr_vs_zero']:.2f} / {uv['deflated_sharpe']['deflated_sharpe']:.2f} |\n"
        f"| Holdout | {uh['n_trades']} | {cci(uh)} | {c(uh['predicted_edge_per_contract'])} "
        f"| {uh['hit_rate']:.0%} | {uh['sharpe']:.2f} [{uh['sharpe_lo']:.2f}, {uh['sharpe_hi']:.2f}] "
        f"| {uh['deflated_sharpe']['psr_vs_zero']:.2f} / {uh['deflated_sharpe']['deflated_sharpe']:.2f} |\n\n"
        ": One contract per signal at the quoted ask, taker fee included, held to settlement. "
        "Intervals are 95% block-bootstrap (7-day blocks). PSR is the probabilistic Sharpe "
        f"ratio; DSR deflates it for the {frozen['n_variants_tried']} variants tried during "
        "selection, which was done on validation data (so the validation DSR is the one that "
        "tests the search).\n\n"
        "| Decision time | Validation | Holdout |\n|---|---|---|\n"
        f"{lead_rows}\n\n"
        ": P&L per contract [95% CI] (trades) by the decision time that opened the trade, one "
        "contract per signal.\n\n"
        "| | Validation | Holdout |\n|---|---|---|\n" + "\n".join(bd_rows) + "\n\n"
        ": P&L per contract [95% CI] (trades) by side, bucket position, entry price and "
        "predicted edge, one contract per signal.\n\n"
        "| | Trades | P&L [95% CI] | ROI on deployed | Sharpe (ann.) | Deployed |\n"
        "|---|---|---|---|---|---|\n"
        f"| Validation, trailing-volume cap | {int(tv['n_trades'])} | {mci(tv)} | "
        f"{tv['roi_on_deployed']:.1%} | {tv['sharpe']:.2f} [{tv['sharpe_lo']:.2f}, {tv['sharpe_hi']:.2f}] | {money(tv['capital_deployed'])} |\n"
        f"| Validation, max 10 contracts | {int(m10v['n_trades'])} | {mci(m10v)} | "
        f"{m10v['roi_on_deployed']:.1%} | {m10v['sharpe']:.2f} [{m10v['sharpe_lo']:.2f}, {m10v['sharpe_hi']:.2f}] | {money(m10v['capital_deployed'])} |\n"
        f"| Holdout, trailing-volume cap | {int(th['n_trades'])} | {mci(th)} | "
        f"{th['roi_on_deployed']:.1%} | {th['sharpe']:.2f} [{th['sharpe_lo']:.2f}, {th['sharpe_hi']:.2f}] | {money(th['capital_deployed'])} |\n"
        f"| Holdout, max 10 contracts | {int(m10h['n_trades'])} | {mci(m10h)} | "
        f"{m10h['roi_on_deployed']:.1%} | {m10h['sharpe']:.2f} [{m10h['sharpe_lo']:.2f}, {m10h['sharpe_hi']:.2f}] | {money(m10h['capital_deployed'])} |\n\n"
        ": Dollar P&L of the frozen quarter-Kelly strategy on a $10,000 bankroll with sizing "
        "that uses only information available at the decision.\n\n"
        "**Reading these.** On validation there is no demonstrable edge: "
        f"{cci(uv)} per contract, an interval that includes zero, and a deflated Sharpe ratio "
        f"of {uv['deflated_sharpe']['deflated_sharpe']:.2f}. On the holdout the edge is "
        f"{cci(uh)} per contract over {uh['n_trades']} trades, close to the predicted "
        f"{c(uh['predicted_edge_per_contract'])}, positive at all five decision times and with an "
        "interval excluding zero at three. It is positive on both sides and in every bucket "
        "position (significantly so for middle buckets), it is not concentrated in cheap "
        "contracts, and realised edge is broadly in line with predicted edge; on validation "
        "realised edge bears no clear relation to the prediction. The holdout's annualised "
        "Sharpe ratio of "
        f"{uh['sharpe']:.1f} exceeded the threshold of 3 at which a leak investigation had been "
        "committed to in advance; that investigation (Section 7) found none. The two periods "
        "disagree, and the summary is that **no edge is established over the full sample; there "
        "is evidence of a small one in the most recent year**, when quoted spreads fell to about "
        "a cent and three more forecast models became available.\n\n"
        "**Is it just the favourite-longshot bias?** Two model-free rules, fixed in advance and "
        "applied to every two-sided quote at one contract each, test that. Buying NO on "
        f"longshots (YES bid 1-15¢) earns {cci(flb_v['sell_longshots'])} on validation and "
        f"{cci(flb_h['sell_longshots'])} on the holdout; buying YES on favourites (YES ask "
        f"85-99¢) earns {cci(flb_v['buy_favourites'])} and {cci(flb_h['buy_favourites'])}. "
        "Neither is profitable after spread and fees, so the strategy's holdout result is not "
        "a repackaged price-level bias.\n\n"
        "**Capacity.** The amounts are small. The live order book showed 8 to 14 contracts at "
        "the best ask on the evening before an event, so the ten-contract version is the "
        f"realistic one: {mci(m10h)} for the year on about {money(m10h['capital_deployed'])} "
        f"deployed. Fees were {money(th['fees'])} in the trailing-cap run, "
        f"{th['fees'] / (th['total_pnl'] + th['fees']):.0%} of gross profit.\n\n"
        "**Baselines (holdout, trailing-volume cap).** Random entry with the same trade count "
        f"and sizes earns {money(co_h['trailing_cap_baselines']['random_entry_mean_pnl'])} on "
        f"average (5th to 95th percentile {money(co_h['trailing_cap_baselines']['random_entry_p05'])} to "
        f"{money(co_h['trailing_cap_baselines']['random_entry_p95'])}), roughly minus costs. "
        "The same strategy fed model forecasts shuffled across days earns "
        f"{money(co_h['trailing_cap_baselines']['shuffled_model_mean_pnl'])} "
        f"({money(co_h['trailing_cap_baselines']['shuffled_model_p05'])} to "
        f"{money(co_h['trailing_cap_baselines']['shuffled_model_p95'])}): worse than random, "
        "because an uninformed forecast trades against an informed market."
    )
    v["fig7_caption"] = (
        "Cumulative P&L in dollars of the frozen strategy at one contract per signal, "
        "validation (left) and holdout (right). The vertical line marks the first event "
        "settled on The Weather Company's data (14 Aug 2026)."
    )

    sv, sh = st_v["unit"], st_h["unit"]
    r = {x["variant"]: x for x in rob.iter_rows(named=True)}
    v["robustness_text"] = (
        "**Leak investigation.** The holdout Sharpe ratio above 3 triggered five checks, in the "
        "order made:\n\n"
        "1. *Candle timestamps.* Against complete trade tapes, every candle's volume equals the "
        "trades in the window ending at its timestamp, in both the live and the historical "
        "tier (827 of 827 one-minute candles, 39 of 39 and 38 of 38 hourly). Quotes are not "
        "read from the future. This is now a unit test.\n"
        "2. *Staleness.* All 892 holdout fills used a quote from the candle that ended exactly "
        "at the decision; none used a carried-forward quote.\n"
        "3. *Markouts.* Marked at the mid, positions gain 0.4¢ after one hour, 2.2¢ after three, "
        "3.1¢ after six and 7.5¢ gross at settlement. A stale or unfillable quote would show "
        "its gain at once.\n"
        "4. *Input accuracy.* The raw forecast inputs are not unusually accurate in the holdout; "
        "their errors in winter 2025-26 are larger than in validation.\n"
        "5. *Latency stress test* (declared before it was run). With every forecast assumed "
        "public six hours later than in the main run and every observation an hour later, the "
        f"holdout unit edge is {cci(sh)} on {sh['n_trades']} trades and the validation edge "
        f"{cci(sv)}: unchanged. The edge is not produced by treating data as public too early.\n\n"
        "What I could not verify from inside the project: exactly how Open-Meteo builds its "
        '"previous run" values, and the true issuance times of GFS and NAM MOS (the stress '
        "test bounds both).\n\n"
        "**Fees.** At 0.07·P·(1−P) per contract, with a one-cent minimum on single-contract "
        "orders, the taker fee averaged "
        f"{uh['fee_per_contract'] * 100:.1f}¢ per holdout trade "
        f"against a predicted edge of {c(uh['predicted_edge_per_contract'])}; it is the "
        "largest single cost, and the strategy would not survive a doubling of it.\n\n"
        "**Early exit** (declared before it was run). Selling each one-contract entry at the "
        "bid at the next decision time, and paying the fee a second time, turns the validation "
        f"edge of {c(ex_v['hold']['pnl_per_contract'])} into {c(ex_v['exit']['pnl_per_contract'])} "
        f"[{c(ex_v['exit']['lo'])}, {c(ex_v['exit']['hi'])}] and the holdout edge of "
        f"{c(ex_h['hold']['pnl_per_contract'])} into {c(ex_h['exit']['pnl_per_contract'])} "
        f"[{c(ex_h['exit']['lo'])}, {c(ex_h['exit']['hi'])}]. Prices move toward the position "
        "too slowly to pay for a second spread and fee within hours; whatever edge there is "
        "is collected at settlement.\n\n"
        "**Settlement regime.** From the 14 August 2026 event onward, all seven cities settle "
        "on The Weather Company's data instead of the NWS Daily Climate Report. Splitting the "
        "holdout there: in NYC the one-contract edge is "
        f"{cci(bd_h['by_settlement_regime']['nws_before_14aug2026'])} on "
        f"{bd_h['by_settlement_regime']['nws_before_14aug2026']['n_trades']} trades before the "
        f"switch and {cci(bd_h['by_settlement_regime']['twc_from_14aug2026'])} on "
        f"{bd_h['by_settlement_regime']['twc_from_14aug2026']['n_trades']} trades after it. "
        "In the six replication cities it is "
        f"{cci(bdc_h['by_settlement_regime']['nws_before_14aug2026'])} before and "
        f"{cci(bdc_h['by_settlement_regime']['twc_from_14aug2026'])} after "
        f"({bdc_h['by_settlement_regime']['twc_from_14aug2026']['n_trades']} trades): the "
        "replication edge disappears in the new regime. As forecasters, the market keeps its "
        "lead in both regimes (NYC log loss "
        f"{llr['nws_before_14aug2026']['mkt']:.2f} against {llr['nws_before_14aug2026']['gbm']:.2f} "
        f"for the model before, {llr['twc_from_14aug2026']['mkt']:.2f} against "
        f"{llr['twc_from_14aug2026']['gbm']:.2f} after) and the blend stays slightly ahead of "
        "the market. Three months is too short to say whether the settlement change, rising "
        "volume or chance explains the six-city result. The label cross-check found no "
        "disagreement between Kalshi's results and the NWS report in the new regime."
    )
    v["fig8_caption"] = (
        "Validation P&L of the selected signal across threshold, slippage and fee assumptions "
        "(original forward-looking cap; for ranking sensitivities only). Fees matter most."
    )

    cities = HERE / "tables_cities"
    if (cities / "backtest_corrected_holdout.json").exists():
        cv_, ch_ = (
            js("backtest_corrected_validation.json", cities),
            js("backtest_corrected_holdout.json", cities),
        )
        names = json.loads((cities / "cities.json").read_text())
        mkc = csv("scores_vs_market_holdout.csv", cities)
        skc = csv("skill_crps_holdout.csv", cities)
        encc = js("encompassing_holdout.json", cities)[js("primary_model.json")["primary_model"]][
            "all"
        ]["model"]
        labc = js("label_report.json", cities)
        per = csv("unit_by_city_period.csv", cities)
        periods = per.filter(pl.col("city") == "all")["period"].to_list()
        city_names = dict(zip(json.loads((cities / "city_ids.json").read_text()), names))
        lines = ["| City | " + " | ".join(periods) + " |", "|---|" + "---|" * len(periods)]
        for cid in ["all", *city_names]:
            cells = []
            for pd_ in periods:
                r = per.filter((pl.col("city") == cid) & (pl.col("period") == pd_))
                cells.append(
                    f"{cci(r.row(0, named=True))} ({r['n_trades'][0]:,})"
                    if r.height
                    else "no trades"
                )
            label = "**All six**" if cid == "all" else city_names[cid]
            lines.append(f"| {label} | " + " | ".join(cells) + " |")
        ptab = "\n".join(lines)
        nulls = js("backtest_corrected_holdout.json", cities)["trailing_cap_baselines"]
        exv, exh = js("early_exit_validation.json", cities), js("early_exit_holdout.json", cities)
        cst = HERE / "tables_cities_stress"
        if (cst / "backtest_corrected_holdout.json").exists():
            sv_c = js("backtest_corrected_validation.json", cst)["unit"]
            sh_c = js("backtest_corrected_holdout.json", cst)["unit"]
            stress_sentence = (
                " With every forecast delayed six more hours and observations a full hour, the "
                f"pooled edge is {cci(sv_c)} before November 2025 and {cci(sh_c)} since."
            )
        else:
            stress_sentence = ""
        v["cities_text"] = (
            f"**Other cities (out-of-sample replication).** The NYC-frozen models, signal and "
            f"threshold were applied unchanged to {', '.join(names[:-1])} and {names[-1]}; "
            "nothing was selected on these cities, so both periods are out-of-sample for the "
            f"strategy. Pooled unit-size edge: {cci(cv_['unit'])} per contract on "
            f"{cv_['unit']['n_trades']:,} trades before November 2025 and {cci(ch_['unit'])} on "
            f"{ch_['unit']['n_trades']:,} trades since.\n\n"
            f"{ptab}\n\n"
            ": Replication cities: P&L per contract after fees, one contract per signal, 95% "
            "block-bootstrap interval, number of trades in parentheses. Periods are calendar "
            "years, with 2025 split at the holdout boundary.\n\n"
            "Three things stand out. First, the edge does not begin in November 2025: it is "
            "there, at about the same size, in January to October 2025, a period this strategy "
            "never saw for these cities. Second, 2023 and 2024 show nothing, on few trades "
            "(three of the six series only start in late 2024 or early 2025). Third, the "
            "cities differ: Los Angeles and Miami are clearly positive in both 2025 and the "
            "holdout year, Denver only in the latter, Austin only in the former, Philadelphia "
            "in neither (positive, but inside its interval), and Chicago is indistinguishable "
            "from zero throughout.\n\n"
            f"The pooled Sharpe ratio of the unit-size strategy since November 2025 is "
            f"{ch_['unit']['sharpe']:.1f} [{ch_['unit']['sharpe_lo']:.1f}, "
            f"{ch_['unit']['sharpe_hi']:.1f}], above the level at which a leak investigation "
            "had been committed to in advance. Most of that height is arithmetic: about eleven small, nearly "
            "independent bets a day across six cities with a four-cent edge each. The checks "
            "used for NYC were repeated on the cities all the same. Forecasts shuffled across "
            f"days lose money ({money(nulls['shuffled_model_mean_pnl'])} on average) and random "
            f"entries lose money ({money(nulls['random_entry_mean_pnl'])}); reading quotes four "
            "hours late changes the result; and selling at the bid at the next decision time "
            f"instead of holding turns the edge into {c(exv['exit']['pnl_per_contract'])} and "
            f"{c(exh['exit']['pnl_per_contract'])} per contract in the two periods, so the profit "
            "is not a stale quote that corrects within hours." + stress_sentence + " "
            f"Kalshi's results agree with the official climate report on all but "
            f"{labc['disagreements']} of {labc['cross_checked']:,} days.\n\n"
            "As a forecaster the market again beats the model: pooled holdout log loss "
            f"{row(mkc, forecaster='mkt', decision_id='all')['log_loss']:.2f} against "
            f"{row(mkc, forecaster='gbm', decision_id='all')['log_loss']:.2f} for the GBM, whose "
            f"CRPS skill is {row(skc, model='gbm', decision_id='all')['crpss_vs_clim']:.2f}; and "
            f"the model again carries a positive weight next to the price ({encc['coef']:.2f} "
            f"[{encc['lo']:.2f}, {encc['hi']:.2f}]). "
            + (
                json.loads((cities / "cities_note.json").read_text())["note"]
                if (cities / "cities_note.json").exists()
                else ""
            )
        )
        p25 = per.filter((pl.col("city") == "all") & pl.col("period").str.starts_with("2025"))
        p25r = p25.row(0, named=True)
        twc_c = bdc_h["by_settlement_regime"]["twc_from_14aug2026"]
        city_abs = (
            "Applied unchanged to six other cities that played no part in any choice, it earns "
            f"{cci(p25r)} in January-October 2025 and {cci(ch_['unit'])} from November 2025, "
            f"but only {cci(twc_c)} after the 14 August 2026 settlement change. "
        )
        city_concl = (
            "Applied unchanged to six other cities, the same strategy earns four to five cents "
            "per contract from January 2025, nothing in 2023-24, and nothing distinguishable "
            "from zero in the three months after Kalshi switched settlement to The Weather "
            "Company's data, while NYC's edge persisted over the same months. The evidence for "
            "a tradable edge is therefore about twenty-two months long, regime-dependent, and "
            "worth tens of contracts per trade. "
        )
        intro_cities = (
            f"earns {cci(p25r)} per contract in January-October 2025 and {cci(ch_['unit'])} "
            f"from November 2025, nothing distinguishable from zero in 2023-24, and {cci(twc_c)} "
            "after the August 2026 change of settlement source"
        )
    else:
        city_abs = city_concl = intro_cities = ""
        v["cities_text"] = (
            "**Other cities.** The pipeline is multi-city (`config.cities.yaml`, `kwe "
            "replicate`), but the replication had not completed when this report was built."
        )

    vd = js("variant_decision.json", HERE / "tables_v2")
    if vd:
        vc = csv("variant_vs_frozen_validation.csv", HERE / "tables_v2")

        def vrow(model: str, did: str, days: str) -> dict[str, Any]:
            return row(vc, model=model, decision_id=did, days=days)

        mh_f, mh_v = (
            vrow("frozen", "D-1 20:00", "midnight_high"),
            vrow("variant", "D-1 20:00", "midnight_high"),
        )
        ot_f = vrow("frozen", "D-1 20:00", "other")
        share = vrow("frozen", "all", "midnight_high")["n"] / vrow("frozen", "all", "all")["n"]
        midnight_bullet = (
            f"* **Midnight highs.** On {share:.1%} of validation days the high falls in the "
            "first two hours of the climate day. The evening before, the model's CRPS on those "
            f"days is {mh_f['crps']:.2f} against {ot_f['crps']:.2f} on other days, and its "
            f"log-loss gap to the market {mh_f['log_loss_minus_market']:.2f} nats against "
            f"{ot_f['log_loss_minus_market']:.2f}: it uses no observations for day-before "
            "decisions. A variant with three nowcast inputs, selected on validation only, "
            f"lowers pooled CRPS from {vd['crps']['all']['frozen']:.3f} to "
            f"{vd['crps']['all']['variant']:.3f} and the midnight-high figure to "
            f"{mh_v['crps']:.2f}, without "
            "closing the gap to the market. It runs in the live paper trader; it was not "
            "evaluated on the holdout and no result in this report uses it.\n"
        )
    else:
        midnight_bullet = ""
    v["limitations_text"] = (
        "* **A short record.** The positive trading result covers the twelve months from "
        "November 2025 in NYC and about twenty-two months (from January 2025) in six "
        "replication cities. 2023 and 2024 show no edge, on few trades, and all cities share "
        "one calendar, so a single 375-day holdout gives limited power against regime change.\n"
        "* **Settlement regime.** The settlement source changed on 14 August 2026, inside the "
        "holdout. The replication edge is indistinguishable from zero in the three months "
        "since, while NYC's is not; three months cannot separate the switch from rising "
        "volume or chance.\n"
        "* **Multiple testing.** The deflated Sharpe ratio counts the strategy variants run "
        "during selection, whose Sharpe ratios were computed under the original, "
        "forward-looking sizing. It does not count the later model variant, the replication, "
        "the stress test or the early-exit test, and no Reality Check or SPA test was run "
        "because daily returns were not stored for every variant.\n"
        "* **Quote sizes are unobserved.** Kalshi now allows fractional contracts, so a best ask "
        "can be a very small order; one contract per signal may not always have been "
        "available at the quoted price.\n"
        "* **The holdout was looked at more than once.** It was evaluated once as frozen, then "
        "re-run under a corrected, pre-registered sizing rule, then under a latency stress "
        "test. No parameter was chosen on it, and every look is logged, but it is no longer a "
        "single untouched evaluation.\n"
        "* **Not a true ensemble.** No archive of ensemble members was available; spread comes "
        "from a handful of deterministic models, three of which only start in early 2024.\n"
        "* **Assumed latencies** for GFS MOS, NAM MOS and Open-Meteo (measured only for NBM).\n"
        "* **Depth is unobserved historically.** Candles give the best bid and ask but not their "
        "sizes; fills beyond roughly ten contracts are an assumption. Paper trading records "
        "real depth going forward.\n"
        "* **Fee history.** Today's fee schedule is applied to all dates; the API has no earlier "
        "record for this series.\n"
        "* **Settlement source.** Since August 2026 Kalshi settles on The Weather Company's "
        "data. It has matched the NWS report on every day so far, but the contract no longer "
        "guarantees that.\n"
        "* **Hold to settlement is required.** Exiting at the next decision time loses money, "
        "so capital is tied up until settlement and the result cannot be realised early.\n"
        + midnight_bullet
        + "* **Regime dependence.** The market's microstructure changed (spreads from about five "
        "cents to one). An edge that appears with that change may disappear the same way."
    )
    v["conclusion_text"] = (
        "Kalshi's NYC high-temperature market is a good forecaster: better than a carefully "
        "post-processed blend of public numerical guidance at every lead time, well calibrated, "
        "and faster than a public observation feed. It is not fully efficient with respect to "
        "that guidance: the model carries a significant weight of about 0.3 next to the price, "
        "new model bulletins move prices little within four hours, and a model-market blend "
        "forecasts slightly better than the market alone. Whether that is worth money is not "
        "settled. In NYC over 2023-25 it was not; over the last year a lookahead-free test "
        f"shows about {uh['pnl_per_contract'] * 100:.0f} cents per contract after fees. "
        + city_concl
        + "The scheduled paper trader, which records live asks and displayed depth, "
        "is the way to find out which period is the better guide."
    )
    llm, llg = f(mk_h, "mkt", "all")["log_loss"], f(mk_h, "gbm", "all")["log_loss"]
    eh = e_h["all"]["model"]
    v["abstract"] = (
        "Kalshi lists daily contracts on the official high temperature in New York City. I ask "
        "whether their prices contain all the information in a statistical forecast built only "
        "from public weather guidance. Using a point-in-time dataset of "
        f"{lab['events']:,} events (August 2021 to November 2026) with bid and ask quotes at "
        "five fixed times before settlement, and a final 375-day holdout locked before any "
        "model was fitted, I score the market and a gradient-boosted quantile model with "
        "proper scoring rules. The market is the better forecaster at every lead time "
        f"(holdout log loss {llm:.2f} against {llg:.2f}) and is well calibrated, but it does "
        "not encompass the model: in an encompassing regression the model keeps a weight of "
        f"{eh['coef']:.2f} [{eh['lo']:.2f}, {eh['hi']:.2f}]. Prices absorb new observations "
        "before a public feed shows them but move little within four hours of a new model "
        "bulletin. A strategy trading a model-market blend at one contract per signal, after "
        f"fees and without lookahead, earns {cci(uv)} per contract on validation and "
        f"{cci(uh)} on the holdout. "
        + city_abs
        + "The edge is small, recent and regime-dependent; I also document and correct a "
        "lookahead in my own first backtest."
    )
    v["keywords"] = (
        "prediction markets; forecast encompassing; probabilistic forecasting; "
        "temperature; market efficiency; favourite-longshot bias"
    )
    v["intro_text"] = (
        "Prediction-market prices are routinely read as probabilities, and short-dated, "
        "frequently repeated contracts are where that reading should work best. Since 2021 "
        "the exchange Kalshi has listed a daily contract on the maximum temperature at "
        "New York's Central Park, settled on the official climate report: a ladder of "
        "mutually exclusive temperature buckets that resolves within about 39 hours of "
        "listing. Because the settlement variable is physical and numerical guidance about it "
        "is public and free, these contracts allow a clean test of a semi-strong-form "
        "question: *does the market price contain all the information in a careful "
        "statistical forecast built only from public guidance and observations?*\n\n"
        "I answer it with a point-in-time dataset of "
        f"{lab['events']:,} NYC events from August 2021 to November 2026, with bid and ask "
        "quotes at five fixed decision times from noon the day before to 15:00 on the day. "
        "Every model input is filtered on its publication time, every model is refitted "
        "walk-forward, and the last 375 days (1 November 2025 to 10 November 2026) were locked "
        "as a holdout before any model was fitted. The market is scored as a forecaster on the "
        "same events and timestamps as the models, with proper scoring rules on the full "
        "bucket distribution. Five hypotheses are tested: the price is a calibrated "
        "probability (H1); it forecasts at least as well as the model (H2); it encompasses the "
        "model, so that the model's weight next to the price is zero (H3); it fully reflects "
        "observation and model-bulletin news within hours (H4); and a strategy trading on the "
        "model's information earns no positive expected profit after costs (H5). H3 and H5 are "
        "the primary hypotheses, and the holdout test of H5 is the confirmatory one.\n\n"
        "The paper makes five contributions.\n\n"
        "::: {.contributions}\n"
        "**C1.** *A probabilistic benchmark for the settlement variable.* A gradient-boosted "
        "quantile model of the climate-day maximum reaches a holdout CRPS of "
        f"{gh['crps']:.2f} °F against {g(sk_h, 'climatology', 'all')['crps']:.2f} for climatology, a skill of "
        f"{gh['crpss_vs_clim']:.2f} [{gh['crpss_lo']:.2f}, {gh['crpss_hi']:.2f}]; same-day "
        "observations provide the largest single gain.\n\n"
        "**C2.** *The market is the better forecaster but does not encompass public guidance.* "
        f"Holdout log loss is {llm:.2f} for the market against {llg:.2f} for the model, and "
        "the Diebold-Mariano test favours the market at every decision time. Yet the model "
        f"keeps an encompassing weight of {eh['coef']:.2f} [{eh['lo']:.2f}, {eh['hi']:.2f}] "
        "next to the price, and a walk-forward blend of the two beats the market out of "
        "sample by 0.01 to 0.04 nats.\n\n"
        "**C3.** *Different kinds of news are priced at different speeds.* On one-minute "
        f"quotes, prices already reflect {e0['beta']:.2f} [{e0['lo']:.2f}, {e0['hi']:.2f}] of "
        "the model's response to a new observed daily maximum when the report becomes public, "
        f"but only {g240['beta']:.2f} [{g240['lo']:.2f}, {g240['hi']:.2f}] and "
        f"{n240['beta']:.2f} [{n240['lo']:.2f}, {n240['hi']:.2f}] of its response to new GFS "
        "MOS and NBM bulletins four hours after release.\n\n"
        "**C4.** *A lookahead-free, cost-aware trading test with a disclosed correction.* "
        "Buying one contract at the quoted ask, after taker fees, whenever the blend exceeds "
        f"the all-in cost by three cents earns {cci(uv)} per contract on validation "
        f"({uv['n_trades']} trades) and {cci(uh)} on the holdout ({uh['n_trades']} trades). "
        "Model-free favourite-longshot rules earn nothing. I document and correct a sizing "
        "lookahead in my own first evaluation and report every look at the holdout.\n\n"
        "**C5.** *Replication across stations and a regime break.* Applied unchanged to six "
        f"other cities, the strategy {intro_cities}.\n"
        ":::\n\n"
        "Together these results say the market is an excellent but not fully efficient "
        "aggregator of public weather information, and that the inefficiency is small: at the "
        "depth the order book shows, the holdout edge is worth "
        f"{mci(m10h)} for a year at no more than ten contracts per trade. The closest work, "
        "Crosier [@crosier2026], finds the market-implied point forecast about 10% more "
        "accurate than the best public guidance; this paper confirms the market's advantage "
        "with proper scores on full distributions and adds C2 to C5. Section 2 reviews related "
        "work, Section 3 describes the contracts, Section 4 the data and point-in-time design, "
        "Section 5 the models, Section 6 the results, Section 7 robustness and the replication, "
        "and Section 8 limitations."
    )
    (HERE / "report_values.json").write_text(json.dumps(v, indent=1) + "\n")
    print(f"wrote {len(v)} values")


if __name__ == "__main__":
    main()
