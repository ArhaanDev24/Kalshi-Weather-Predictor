"""Prose for the report, with every number read from ``reports/tables``.

Writes ``report_values.json``, which ``build_report.py`` substitutes into the template.
"""

from __future__ import annotations

import datetime as dt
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


def psr(x: float) -> str:
    return ">0.99" if x > 0.995 else f"{x:.2f}"


def money(x: float) -> str:
    return f"−\u2060${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def mci(s: dict[str, Any]) -> str:
    return f"{money(s['total_pnl'])} [{money(s['total_pnl_lo'])}, {money(s['total_pnl_hi'])}]"


def row(t: pl.DataFrame, **eq: Any) -> dict[str, Any]:
    for k, v in eq.items():
        t = t.filter(pl.col(k) == v)
    return t.row(0, named=True)


def table_row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"


def global_section(v: dict[str, str]) -> tuple[str, str, str, str]:
    """Section 8.2: every Polymarket city, highs and lows (DECISIONS D-036 to D-043)."""
    c1, c2, c3 = (
        js("polymarket_check.json"),
        js("polymarket_check_v2_base4.json"),
        js("polymarket_check_v2.json"),
    )
    k1, fit, sp = (
        js("polymarket_check_v1_by_kind.json"),
        js("polymarket_blend.json"),
        js("polymarket_spreads.json"),
    )
    ex = js("polymarket_execution.json")
    dev, devm, fw = (
        js("polymarket_dev.json"),
        js("polymarket_dev_models.json"),
        js("polymarket_forward.json"),
    )
    sh, sl = sp["by_kind"]["high"], sp["by_kind"]["low"]
    med_h, med_l = (100 * x["half_spread"]["0.5"] for x in (sh, sl))
    n_s = len(sp["samples"])
    days = sorted({x[:10] for x in sp["samples"]})
    when = " and ".join(f"{dt.date.fromisoformat(d):%-d}" for d in days) + f" {dt.date.fromisoformat(days[-1]):%B}"
    f_l, f_h = fit["test"]["low"], fit["test"]["high"]
    rows = [
        ("First model, Kalshi blend, 3c", k1, None),
        ("Better model, Kalshi blend, 3c", c2["strategy_by_kind"], c2),
        ("Same with nine forecasts", c3["strategy_by_kind"], c3),
        ("Better model, Polymarket blend, 5c / 8c", fit["test"], None),
    ]
    tab = "\n".join(
        table_row(
            name, *(f"{cci(r[k])} ({r[k]['n_trades']:,})" for k in ("high", "low"))
        )
        for name, r, _ in rows
    )
    pk1, pk2 = c1["pooled_by_kind"], c2["pooled_by_kind"]
    prm = fit["blend_params"]
    rng = lambda kind, i: (  # noqa: E731
        f"{min(x[i] for q, x in prm.items() if q.startswith(kind)):.2f} to "
        f"{max(x[i] for q, x in prm.items() if q.startswith(kind)):.2f}"
    )
    v["fig10_caption"] = (
        "Polymarket, every city, 23 October to 19 November 2026. Left: P&L per contract of each "
        "configuration at the midpoint plus an assumed 2 cents, with 95% block-bootstrap "
        f"intervals. Right: half-spread actually quoted on {when} 2026 for buckets priced 10-90 "
        "cents (box: middle half of buckets, line: median, whisker: 90th percentile); the dashed "
        "line is the 2 cents assumed on the left."
    )
    text = (
        "Polymarket lists daily highest and lowest temperature markets for about 50 cities "
        "worldwide, and since 23 October 2026 nearly all settle by one rule: the highest (lowest) hourly "
        "temperature in the routine METAR reports of a named airport over the local day, rounded "
        "to the market's unit. The paper's own model cannot price them, because it forecasts the "
        "NWS climate-report high of seven US stations. This section is a separate and more "
        "exploratory study with a simpler model. Each step was written down before it was run "
        "(DECISIONS D-036 to D-043), but the steps were chosen one after another with the same "
        "four weeks in view, so only the first look at those weeks is clean.\n\n"
        "**Model.** The forecast averages the hourly temperature of four global models (GFS, "
        "ECMWF IFS, ICON, GEM), issued one or two days ahead, and is calibrated per station on "
        "the previous 60 days; the distribution is cut at the extreme already reported. A first "
        f"version, tested on all {c1['events']:,} resolved events at {c1['stations']} stations "
        "from 23 October to 19 November 2026, was far behind the market (event log loss "
        f"{c1['pooled']['ll_model']:.2f} against {c1['pooled']['ll_market']:.2f}). A better one "
        "was then developed on weather outcomes only, before 23 October: skill-weighted models, "
        "an empirical error distribution and a same-day nowcast from the latest report. It lowers "
        f"the development log loss from {dev['pooled']['v1']:.2f} to "
        f"{dev['pooled']['weights+resid+nowcast']:.2f}; on {devm['stations']} stations, adding five more global "
        f"models lowers it from {devm['pooled']['base4']:.3f} to "
        f"{devm['pooled']['extended']:.3f}. On the "
        f"Polymarket window the better model scores {c2['pooled']['ll_model']:.2f}, still well "
        f"behind the market's {c2['pooled']['ll_market']:.2f}. Blended with the price it is "
        f"slightly worse than the price alone on highs ({pk2['high']['ll_blend']:.3f} against "
        f"{pk2['high']['ll_market']:.3f}) and better on lows ({pk2['low']['ll_blend']:.3f} "
        f"against {pk2['low']['ll_market']:.3f}).\n\n"
        "**Trading at an assumed 2-cent half-spread.** The last configuration estimates the "
        f"blend and the edge threshold on {fit['train_events']:,} earlier Polymarket events "
        "(25 February to 22 October 2026). In that fit the model's weight next to the price is "
        f"{rng('high', 1)} for highs and {rng('low', 1)} for lows.\n\n"
        "| Configuration | Daily highs | Daily lows |\n|:--|--:|--:|\n" + tab + "\n\n"
        ": Polymarket, every city, 23 October to 19 November 2026: P&L per contract after fees "
        "[95% CI] (trades), one contract per signal at the midpoint plus 2 cents. All rows use "
        "the same four weeks, so they are not independent tests.\n\n"
        "Highs lose money until the Polymarket-fitted blend all but stops trading them "
        f"({f_h['n_trades']} trades, interval including zero). Lows look spectacular: "
        f"{c(f_l['pnl_per_contract'])} per contract with {f_l['hit_rate'] * 100:.0f}% of bets won. "
        "An edge that size next to highs that show none calls for a check of the assumed "
        "price, and the quoted spread is the obvious one.\n\n"
        "**The quoted spread.** The 2-cent half-spread was measured on daily highs in six US "
        f"cities. On {when} 2026 I sampled the live order books of every open event "
        f"({n_s} sample{'s' if n_s > 1 else ''}) and kept, as the backtest does, events with a "
        "coherent set of midpoints. For highs the median half-spread of buckets priced 10-90 "
        f"cents is {med_h:.1f} cents ({sh['buckets']:,} bucket quotes), as assumed. For lows it is "
        f"**{med_l:.1f} cents** ({sl['buckets']:,} bucket quotes in {sl['usable_events']} usable "
        f"event snapshots of {sl['events']}), only {sl['share_within_2c'] * 100:.0f}% of them "
        f"within 2 cents, with a median of {sl['median_displayed_shares']:.0f} shares displayed at "
        "the best price. The midpoint between a bid of 5 cents and an ask of 35 is 20 cents, but a "
        "buyer pays 35; Shete [@shete2026] warns of the same trap on Kalshi. The sample is small "
        "and later than the backtest, so it cannot re-price the trades. The forward test and the "
        "exchange's trade record below can.\n\n"
        "![{{fig10_caption}}](figures/fig10_polymarket.png)\n\n"
    )
    if fw:
        P = fw["primary"]
        S = fw["strategies"]
        names = {
            "v1": "First model, Kalshi blend, 3c",
            "v2_base4": "Better model, Kalshi blend, 3c",
            "v2_extended": "Same with nine forecasts",
            "fitted_base4": "Better model, Polymarket blend, 5c / 8c",
            "fitted_extended": "Same with nine forecasts",
        }

        def fcell(k: str, kind: str, h: str) -> str:
            u = S[k][kind]["by_half_spread"][h]
            return f"{cci(u)} ({u['n_trades']:,})" if u["n_trades"] >= 20 else f"({u['n_trades']})"

        ftab = "\n".join(
            table_row(n, fcell(k, "high", "0.02"), fcell(k, "low", "0.02"), fcell(k, "low", "0.10"))
            for k, n in names.items()
        )
        text += (
            "**Forward test.** Before any of its data existed I fixed one confirmatory test: the "
            "first model on daily lows from 21 November 2026, unchanged, successful if at least 300 "
            "trades earn a mean whose interval excludes zero. The window was later fixed to end on "
            f"24 December. On {P['n_trades']:,} trades it earns {cci(P)} at the assumed 2 cents: "
            f"the criterion is **{'met' if P['success'] else 'not met'}**.\n\n"
            "| Configuration | Highs, + 2c | Lows, + 2c | Lows, + 10c |\n|:--|--:|--:|--:|\n"
            + ftab
            + "\n\n: Forward test, 21 November to 24 December 2026: P&L per contract [95% CI] "
            "(trades) at two assumed half-spreads.\n\n"
            "The lows profit thus repeats out of sample, and it survives a uniform half-spread of "
            "10 cents. Highs lose with the Kalshi blend and gain with the Polymarket blend, on few "
            "trades.\n\n"
        )
        if ex:
            pr, lv, lh = (ex[k]["60"] for k in ("primary", "live", "live_highs"))

            def erow(name: str, u: dict[str, Any]) -> str:
                return table_row(
                    name,
                    f"{u['signals']:,}",
                    f"{u['with_real_purchase']:,}",
                    f"{u['at_or_below_assumed_price']:,}",
                    f"{cci(u['assumed'])}",
                    f"{cci(u['at_real_price'])} ({u['at_real_price']['n_trades']})"
                    if u["at_real_price"]["n_trades"] >= 20
                    else f"{c(u['at_real_price']['pnl_per_contract'])} "
                    f"({u['at_real_price']['n_trades']}; too few for an interval)",
                )

            text += (
                "**Were those prices available?** The profit has a suspicious shape: it is earned "
                "on the event day, often after the day's low has in effect occurred; with the "
                "Polymarket blend, these contracts win about nine times in ten at midpoints near 65 "
                "cents. After seeing this I "
                "declared one more check (DECISIONS D-044, exploratory). Polymarket publishes every "
                "trade, so for each simulated purchase I looked for real taker purchases of the same "
                "contract in the following hour.\n\n"
                "| Forward-test signals | Signals | Real purchase within 1 h | At or below assumed "
                "price | P&L at assumed price | P&L at real price (trades) |\n"
                "|:--|--:|--:|--:|--:|--:|\n"
                + erow("Lows, first model (primary)", pr) + "\n"
                + erow("Lows, Polymarket blend, nine forecasts", lv) + "\n"
                + erow("Highs, Polymarket blend, nine forecasts", lh) + "\n\n"
                ": Execution check on Polymarket's public trades. The last column re-prices each "
                "signal at the first real purchase, keeping it only if its edge threshold still "
                "holds.\n\n"
                f"Of {lv['signals']} lows signals of the configuration that looks best, "
                f"{lv['at_or_below_assumed_price']} could be matched to a purchase at or below the "
                "assumed price; where someone did buy, the median price was "
                f"{100 * lv['median_real_minus_assumed']:.0f} cents higher. For the primary test it "
                f"is {pr['at_or_below_assumed_price']} of {pr['signals']}. Re-priced at real trades, "
                "both lose money, though on few bets. In one case drawn at random, Milan on 16 December, the "
                "simulation buys at 58 cents a contract whose nearest real purchases were at 96 and "
                "99 cents: the recorded midpoint had not followed the news, but traded prices had. So the "
                "pre-registered criterion was met, but the conclusion it was meant to support **does not "
                "follow**: on Polymarket's daily lows the model appears to beat a stale midpoint, not "
                "the market. The absence of a trade does not prove that no offer stood, so some "
                "signals may have been executable; the evidence is that most were not. For highs, "
                f"{lh['at_real_price']['n_trades']} re-priced trades are too few for a "
                "conclusion.\n"
            )
    else:
        text += (
            "**Forward test.** Before any of its data existed I fixed one confirmatory test: the "
            "first model on daily lows from 21 November 2026, unchanged, at least 300 trades, "
            "interval above zero; the window was later fixed to end on 24 December. Its "
            "evaluation, at several half-spreads up to 10 cents, is not part of this version.\n"
        )
    v["pm_global_text"] = text.replace("{{fig10_caption}}", v["fig10_caption"])
    if not (fw and ex):
        raise SystemExit("run kwe polymarket-forward and kwe polymarket-execution first")
    P, lv = fw["primary"], ex["live"]["60"]
    fl = fw["strategies"]["fitted_extended"]["low"]["by_half_spread"]["0.02"]
    return (
        "Across about 50 cities a simpler model finds no reliable edge on daily highs. On daily "
        f"lows it passes a pre-registered forward test at assumed prices ({cci(P)}), but only "
        f"{lv['at_or_below_assumed_price']} of {lv['signals']} signals of its best-looking version "
        "match a real purchase at the assumed price or better, so the profit appears to be an "
        "artefact of stale midpoints.",
        "A simpler model for daily lows in about 50 cities even passes a pre-registered forward test "
        f"({cci(P)}), but public trade records suggest its prices were rarely available. ",
        "Extending the test to every Polymarket city gives no reliable edge on daily highs. On daily "
        f"lows a forward test repeats a large paper profit (up to {c(fl['pnl_per_contract'])} per "
        "contract), but the exchange's own trades suggest that most of it could not have been "
        "earned: a backtest on midpoints can pass out of sample and still be wrong. ",
        "* **Polymarket lows rest on stale midpoints.** The execution check covers one hour after "
        "each signal and sees trades, not standing offers, so it cannot say exactly how many signals "
        "were tradable.\n",
    )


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
    spa = js("spa_validation.json") or {}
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
        f"evaluated first at {hl[0]['evaluated_at'][:16].replace('T', ' ')} UTC and then "
        "examined "
        f"{len(hl) - 1} further times (sizing correction, latency stress test, early-exit "
        "test and the breakdowns of Section 6.5), each logged with its commit hash and with "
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
        "from 07:00 onward but statistically indistinguishable on the holdout. Its advantage "
        "over EMOS with observations is therefore small. PIT histograms are close to flat the day before and show mild "
        "under-dispersion on the event day."
    )
    v["fig1_caption"] = (
        "CRPS skill relative to climatology of each model by decision time, validation (left) "
        "and holdout (right), with 95% block-bootstrap bands."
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
    v["fig9_caption"] = (
        "Probability integral transform (PIT) histograms of the GBM quantile model on "
        "validation, one panel per decision time, in deciles; the horizontal line marks the "
        "uniform frequency of a calibrated forecast."
    )
    v["fig3_caption"] = (
        "Reliability diagrams of bucket probabilities for the market and the GBM quantile model, "
        "validation (left) and holdout (right): observed frequency against forecast probability "
        "by bin, with 95% block-bootstrap bands; the diagonal marks perfect calibration."
    )
    v["fig4_caption"] = (
        "Outcome frequency minus mid price by price bin, validation (left) and holdout "
        "(right), with 95% block-bootstrap intervals; values above zero mean the contracts were "
        "underpriced."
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
        f"(DM p {"< 0.001" if b12['p_value'] < 0.0005 else "= " + format(b12['p_value'], '.3f')}), and it is ahead at all five decision times, "
        "significantly at three. The improvement is real and small: 0.01 to 0.04 nats."
    )
    v["fig2_caption"] = (
        "Multi-category log loss of the market and three models on the same events and "
        "timestamps, by decision time, validation (left) and holdout (right), with 95% "
        "block-bootstrap bands; lower is better."
    )
    v["fig5_caption"] = (
        "Coefficients of the encompassing regression of bucket outcomes on logit(model) and "
        "logit(market) by decision time, validation (left) and holdout (right), with 95% "
        "event-clustered intervals."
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
        f"**Observations.** When a METAR sets a new daily maximum ({o['n_bucket_events']:,} "
        "bucket-events), the market has already moved by "
        f"{e0['beta']:.2f} [{e0['lo']:.2f}, {e0['hi']:.2f}] of the model's update at the moment "
        f"I treat the report as public (ten minutes after its timestamp), up from "
        f"{e30['beta']:.2f} thirty minutes earlier, and it moves no further over the next four "
        "hours. The market is therefore at least ten minutes faster than my observation "
        "feed, and it sizes the news at about half of what the model does; there is no further "
        "adjustment to measure.\n\n"
        f"**Model runs.** When a new GFS MOS bulletin ({gfs['n_bucket_events']:,} bucket-events) "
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
        "Event study on one-minute quotes (holdout period): share of the model's probability "
        "update reflected in the market mid, by minutes from the news becoming public, for new "
        "observed daily maxima and new GFS MOS and NBM bulletins, with 95% intervals."
    )

    fs_v, fs_h = bt_v["summary"], bt_h["summary"]
    bd_v, bd_h = js("unit_breakdowns_validation.json"), js("unit_breakdowns_holdout.json")
    bdc_h = js("unit_breakdowns_holdout.json", HERE / "tables_cities")
    flbc_h = bdc_h["flb_benchmark"]
    llr = bd_h["log_loss_by_settlement_regime"]
    leads = [d for d in ("D-1 12:00", "D-1 20:00", "D 07:00", "D 12:00", "D 15:00")]

    def cell(u: dict[str, Any] | None) -> str:
        if not u or not u.get("n_trades"):
            return "-"
        if u["n_trades"] < 20:  # a block bootstrap on a handful of trades is not informative
            return f"{c(u['pnl_per_contract'])} ({u['n_trades']}; too few for an interval)"
        return f"{cci(u)} ({u['n_trades']:,})"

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
        f"| {psr(uv['deflated_sharpe']['psr_vs_zero'])} / {psr(uv['deflated_sharpe']['deflated_sharpe'])} |\n"
        f"| Holdout | {uh['n_trades']} | {cci(uh)} | {c(uh['predicted_edge_per_contract'])} "
        f"| {uh['hit_rate']:.0%} | {uh['sharpe']:.2f} [{uh['sharpe_lo']:.2f}, {uh['sharpe_hi']:.2f}] "
        f"| {psr(uh['deflated_sharpe']['psr_vs_zero'])} / {psr(uh['deflated_sharpe']['deflated_sharpe'])} |\n\n"
        ": One contract per signal at the quoted ask, taker fee included, held to settlement. "
        "Intervals are 95% block-bootstrap (7-day blocks). PSR is the probabilistic Sharpe "
        f"ratio; DSR deflates it for the {frozen['n_variants_tried']} variants tried during "
        "selection on validation data, using their Sharpe ratios under the original sizing; "
        "the test of the search itself is the SPA test in Section 7.\n\n"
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
        "**Interpretation.** On validation there is no demonstrable edge: "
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
        "is evidence of a small one in the most recent year**, the year in which quoted spreads "
        "fell to about a cent. Across the whole validation search the best variant is not "
        f"significant once the search is accounted for (Hansen's SPA p = "
        f"{spa.get('p_consistent', float('nan')):.2f}; Section 7).\n\n"
        "**Is it just the favourite-longshot bias?** Two model-free rules, fixed in advance, "
        "test that. They trade one contract on every two-sided quote whose spread is within "
        "the 30¢ limit used for the market forecast. Buying NO on longshots (YES bid 1-15¢) "
        f"earns {cci(flb_v['sell_longshots'])} per contract on validation and "
        f"{cci(flb_h['sell_longshots'])} on the holdout; buying YES on favourites (YES ask "
        f"85-99¢) earns {cci(flb_v['buy_favourites'])} and {cci(flb_h['buy_favourites'])}. "
        "In the six replication cities the holdout figures are "
        f"{cci(flbc_h['sell_longshots'])} and {cci(flbc_h['buy_favourites'])}. The rules lose "
        "money on validation and break even on the holdout, so the strategy's holdout result "
        "is not a repackaged price-level bias.\n\n"
        "**Capacity.** The amounts are small. The live order book showed 8 to 14 contracts at "
        "the best ask on the evening before an event, so the ten-contract version is the "
        f"realistic one: {mci(m10h)} for the year on about {money(m10h['capital_deployed'])} "
        f"deployed, of which {money(m10h['fees'])} went in fees "
        f"({m10h['fees'] / (m10h['total_pnl'] + m10h['fees']):.0%} of gross profit). The "
        "sized runs have fewer trades than the one-contract run "
        f"({int(m10h['n_trades'])} against {uh['n_trades']}) because quarter-Kelly sizing "
        "and the volume cap round some signals down to zero contracts.\n\n"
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
        "**Data snooping.** The strategy was selected among "
        f"{spa.get('n_registry', frozen['n_variants_tried'])} variants (signals, thresholds and "
        "execution assumptions) on validation data. Re-running every one of them at one "
        "contract per signal and testing whether *any* has positive expected daily P&L, "
        "accounting for the search, gives Hansen's [@hansen2005] consistent SPA p-value "
        f"{spa.get('p_consistent', float('nan')):.2f} and the studentised version of White's "
        "[@white2000] Reality Check (Hansen's upper p-value) "
        f"p-value {spa.get('p_reality_check', float('nan')):.2f} (stationary bootstrap, mean "
        f"block {spa.get('mean_block', 7):.0f} days, {spa.get('reps', 2000):,} resamples). "
        "Over mean block lengths of 1 to 31 days the consistent p-value ranges from "
        f"{min(v['p_consistent'] for v in spa.get('block_sensitivity', {'x': {'p_consistent': float('nan')}}).values()):.2f} "
        f"to {max(v['p_consistent'] for v in spa.get('block_sensitivity', {'x': {'p_consistent': float('nan')}}).values()):.2f}. "
        "The validation search therefore produced no significant evidence of an edge; the "
        "frozen strategy ranked "
        f"{spa.get('frozen_rank_by_mean', '-')} of {spa.get('n_registry', '-')} by mean daily P&L "
        "under this protocol. The holdout result is evidence about the recent year, not a "
        "confirmation of something already visible in the search.\n\n"
        "**Fees.** At 0.07·P·(1−P) per contract, with a one-cent minimum on single-contract "
        "orders, the taker fee averaged "
        f"{uh['fee_per_contract'] * 100:.1f}¢ per holdout trade "
        f"against a predicted edge of {c(uh['predicted_edge_per_contract'])}; it is the "
        "largest single cost. Doubling it would, mechanically, lower the holdout edge to about "
        f"{c(uh['pnl_per_contract'] - uh['fee_per_contract'])} and the validation edge to about "
        f"{c(uv['pnl_per_contract'] - uv['fee_per_contract'])} per contract, before counting "
        "the signals that would then no longer clear the threshold.\n\n"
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
        "volume or chance explains the six-city result. In the new regime Kalshi's results "
        "agreed with the NWS climate report on all 89 NYC days and on 539 of 540 days in the "
        "other cities (one Miami disagreement)."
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
            "strategy. The table gives the edge per contract by calendar period.\n\n"
            f"{ptab}\n\n"
            ": Replication cities: P&L per contract after fees, one contract per signal, 95% "
            "block-bootstrap interval, number of trades in parentheses. Periods are calendar "
            "years, with 2025 split at the holdout boundary.\n\n"
            "Three features are notable. First, the edge does not begin in November 2025: it is "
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
        pnov = per.filter(
            (pl.col("city") == "all") & pl.col("period").str.starts_with("from")
        ).row(0, named=True)
        twc_c = bdc_h["by_settlement_regime"]["twc_from_14aug2026"]
        city_abs = (
            "Applied unchanged to six other cities, it earns "
            f"{cci(p25r)} in January-October 2025 and {cci(pnov)} from November 2025, "
            f"but only {cci(twc_c)} after the 14 August 2026 settlement change. "
        )
        city_concl = (
            "Applied unchanged to six other cities, the same strategy earns four to five cents "
            "per contract from January 2025, nothing in 2023-24, and nothing distinguishable "
            "from zero in the three months after Kalshi switched settlement to The Weather "
            "Company's data, while NYC's edge persisted over the same months. The evidence for "
            "a tradable edge is therefore about nineteen months long and regime-dependent, and "
            "the amounts are small: no more than about ten contracts per trade. "
        )
        intro_cities = (
            f"earns {cci(p25r)} per contract in January-October 2025 and {cci(pnov)} "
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


    # ------------------------------------------------------------- live paper trading
    ptj = js("paper_trading.json")
    v["paper_trading_text"] = ""
    pt_concl = ""
    if ptj:
        v["paper_trading_text"] = (
            "**Live paper trading.** Since "
            f"{dt.date.fromisoformat(ptj['first_date']):%-d %B %Y} a scheduled job has recorded "
            "the orders the strategy would send for NYC at each decision time, at the live asks "
            "and displayed depth, without sending them. By "
            f"{dt.date.fromisoformat(ptj['as_of']):%-d %B %Y} it had logged {ptj['orders']} "
            f"orders, of which {ptj['settled']} on {ptj['settled_days']} event days had settled: "
            f"{ptj['won']} won, for {money(ptj['pnl'])} on {money(ptj['cost'])} staked. At one "
            f"contract per order that is {c(ptj['unit_pnl_per_contract'])} "
            f"[{c(ptj['unit_pnl_lo'])}, {c(ptj['unit_pnl_hi'])}] per contract against "
            f"{c(ptj['mean_predicted_edge'])} predicted. The interval covers both the holdout edge "
            "and a sizeable loss, so the record cannot yet discriminate; it is reported so that "
            "it can be followed. Two differences from the backtest matter. It runs the model "
            "variant with nowcast inputs described in Section 9. And GitHub's scheduler ran more "
            f"than 25 minutes late for {ptj['late_orders']} of the {ptj['orders']} orders (median "
            f"{ptj['minutes_late_median'] / 60:.1f} hours, at most "
            f"{ptj['minutes_late_max'] / 60:.1f}), so nearly all were priced away from the "
            "decision times the strategy was tested at.\n"
        )
        pt_concl = (
            f"Its first six weeks ({ptj['settled']} settled bets) are too few to say either way. "
        )
    # ------------------------------------------------------------- Polymarket (D-035)
    pmj = js("polymarket.json")
    pm_abs = pm_concl = pm_limit = pm_intro = ""
    v["polymarket_text"] = "The Polymarket comparison has not been run (`kwe polymarket`)."
    if pmj:
        dd = pmj["data"]
        n_ev = sum(x["events"] for x in dd.values())
        sa = pmj["settlement_agreement"]
        mvm = pmj["model_vs_market"]
        fz = pmj["frozen_strategy"]
        prim = fz["half_spread_0.02"]["blend_gbm"]
        mod2 = fz["half_spread_0.02"]["gbm"]
        mid0 = fz["half_spread_0.00"]["blend_gbm"]
        h3 = fz["half_spread_0.03"]["blend_gbm"]
        ks = pmj["kalshi_same_days"]
        plc = pmj["placebo_shuffled_model"]
        cal = {tuple(b["band"]): b for b in pmj["calibration_all"]}
        agree = [x["agree"] for x in sa.values()]
        above = [x["cli_above_winner"] / (1 - x["agree"]) for x in sa.values() if x["agree"] < 1]

        def pc(x: float) -> str:
            return f"{x * 100:.0f}%"

        def pmrow(name: str, u: dict[str, Any]) -> str:
            return f"| {name} | {u['n_trades']:,} | {cci(u)} | {u['hit_rate'] * 100:.0f}% |"

        city_names = {"mia": "Miami", "aus": "Austin", "lax": "Los Angeles", "den": "Denver"}
        bycity = ", ".join(
            f"{city_names[k]} {c(prim['by_city'][k]['pnl_per_contract'])}"
            for k in ("mia", "den", "aus", "lax")
            if k in prim["by_city"]
        )
        mm = mvm["polymarket"]["model_minus_market"]
        km = mvm["kalshi"]["model_minus_market"]
        v["polymarket_text"] = (
            "Polymarket, a second exchange, lists daily highest-temperature markets for many "
            "cities. I apply the paper's protocol to six US cities: New York and Chicago, whose "
            "Polymarket markets settle on LaGuardia (KLGA) and O'Hare (KORD) rather than "
            "Kalshi's Central Park and Midway, and Miami, Austin, Los Angeles and Denver, where "
            "both venues name the same airport station. The plan (DECISIONS D-035) was fixed "
            "before any result was seen and nothing is fitted on Polymarket outcomes.\n\n"
            "**Data.** Public, unauthenticated endpoints give every event with its buckets, "
            f"final resolution and fee flags, and each bucket's one-minute order-book midpoint: "
            f"{n_ev:,} events from January 2025 (New York) or December 2025 to March 2026 "
            "(other cities) to November 2026. No history of bids and asks is public, so "
            "execution is modelled as the midpoint plus a half-spread of 2 cents (half the "
            "median live spread of 10-90-cent buckets, 3.9 cents, measured on 17 November 2026), "
            "with 0, 1 and 3 cents as sensitivities. Polymarket's weather taker fee, "
            "0.05 x shares x p(1 - p) from 30 March 2026, is charged (it was cut to 0.01 on 20 "
            "November 2026, after this sample ends). Snapshots are taken at the "
            "same five decision times, with the latest midpoint no more than six hours old; "
            f"{pc(pmj['usable_snapshot_share'])} of event snapshots have a complete, coherent "
            "set of midpoints.\n\n"
            "**Different numbers settle the contracts.** Polymarket settled on the Wunderground "
            "history page until 22 August 2026, on the NWS time-series viewer until 22 October "
            "and on the hourly METAR maximum since. The NWS climate-report high of the named "
            f"station falls in Polymarket's winning bucket on only {pc(min(agree))} to "
            f"{pc(max(agree))} of days, depending on the city; when it does not, it lies above "
            f"the winning bucket in {pc(min(above))} to {pc(max(above))} of cases. Polymarket's "
            "sources read the hourly observations, which can miss the peak between them, so the "
            "same station usually yields a lower number than the official daily maximum. In New York the station "
            "itself differs as well: over 2016-2026 LaGuardia's climate-report high averages "
            "0.8°F above Central Park's (standard deviation 1.8°F), matches it on 21% of days "
            "and differs by 3°F or more on 19% (own calculation from the NWS reports). The two "
            "venues' contracts are therefore not the same asset, and price gaps between them are "
            "not arbitrage [@gebele2026].\n\n"
            "**Calibration.** Normalised midpoints are close to calibrated, with a "
            "favourite-longshot pattern: buckets priced under 20% won "
            f"{cal[(0.0, 0.2)]['won'] * 100:.1f}% of the time against "
            f"{cal[(0.0, 0.2)]['stated'] * 100:.1f}% stated, while those priced 60-80% won "
            f"{pc(cal[(0.6, 0.8)]['won'])} against {pc(cal[(0.6, 0.8)]['stated'])} and those at "
            f"80-90% won {pc(cal[(0.8, 0.9)]['won'])} against {pc(cal[(0.8, 0.9)]['stated'])}. "
            "Qiu and Qiu [@qiu2026] report the opposite sign for favourites in the last 12 hours "
            "before the daily peak. They average taker trade prices in ten cities, whereas these "
            "are midpoints at five fixed times in six, so the two are not directly comparable, "
            "but the favourite end should not be treated as settled.\n\n"
            "**Model and market.** On the same "
            f"{mvm['snapshots']:,} city-day-decision snapshots in the four shared-station "
            "cities, the replication's walk-forward model, trained on climate-report highs, "
            f"trails the market by {mm['mean']:.2f} nats [{mm['lo']:.2f}, {mm['hi']:.2f}] of "
            f"event log loss on Polymarket, against {km['mean']:.2f} [{km['lo']:.2f}, "
            f"{km['hi']:.2f}] on Kalshi: it forecasts a slightly different number. The frozen "
            f"blend scores {mvm['polymarket']['blend']:.3f} nats against the market's "
            f"{mvm['polymarket']['market']:.3f}.\n\n"
            "**The frozen strategy on Polymarket.** Unchanged (blend with the frozen New York "
            "weights, 3-cent edge after fees, one contract per signal), it earns:\n\n"
            "| Venue and execution | Trades | P&L per contract [95% CI] | Won |\n"
            "|:--|--:|--:|--:|\n"
            + pmrow("Polymarket, at the midpoint", mid0) + "\n"
            + pmrow("Polymarket, midpoint + 2c (primary)", prim) + "\n"
            + pmrow("Polymarket, midpoint + 3c", h3) + "\n"
            + pmrow("Polymarket, model alone, + 2c", mod2) + "\n"
            + pmrow("Polymarket, forecasts shuffled across days, + 2c", plc) + "\n"
            + pmrow("Kalshi, same stations and days, at the ask", ks) + "\n\n"
            ": The frozen strategy on Polymarket (Miami, Austin, Los Angeles, Denver; "
            f"{prim['first_date']} to {prim['last_date']}). The shuffled-forecast placebo was "
            "added after the plan.\n\n"
            "The point estimate is positive at every assumed spread but its interval includes "
            "zero at the primary assumption, and it is about half the Kalshi result for the "
            "same stations and days. The model alone loses money, as on Kalshi, and replacing "
            "each day's forecast with another day's turns the result negative, so what profit "
            "there is comes from combining the model with the price, not from the price alone. "
            f"By city (exploratory): {bycity}. Polymarket's main site does not let US residents "
            "open positions, so this is a test of efficiency, not of a strategy most US readers "
            "could run.\n"
        )
        pm_glob_intro = pm_glob_abs = pm_glob_concl = ""
        G = global_section(v)
        pm_glob_intro, pm_glob_abs, pm_glob_concl, pm_glob_limit = G
        pm_abs = (
            "On Polymarket, which settles on a different reading, the same strategy earns "
            f"{cci(prim)} per contract under an assumed 2-cent half-spread. " + pm_glob_abs
        )
        pm_intro = (
            "\n\n**C6.** *A second venue.* On Polymarket, the official high of the named station "
            f"falls in the winning bucket on only {pc(min(agree))}-{pc(max(agree))} of days, so "
            "the venues trade different numbers; the frozen strategy, unchanged, earns "
            f"{cci(prim)} per contract there under an assumed spread, against {cci(ks)} on "
            "Kalshi for the same stations and days. " + pm_glob_intro
        )
        pm_concl = (
            "On Polymarket, which settles on a different number, the same strategy earns about "
            f"{prim['pnl_per_contract'] * 100:.0f} cents per contract under an assumed spread, "
            "with an interval that includes zero. " + pm_glob_concl
        )
        pm_limit = (
            "* **Polymarket execution is assumed.** Only midpoints are public historically; "
            "results depend on the assumed half-spread, Polymarket's record is at most a year "
            "long in the four tested cities, and its settlement source changed twice in 2026.\n"
            + pm_glob_limit
        )
    n_looks = len(hl)
    v["limitations_text"] = (
        "* **A short record.** The positive trading result covers the twelve months from "
        "November 2025 in NYC and about nineteen months (January 2025 to mid-August 2026) in "
        "six replication cities. 2023 and 2024 show no edge, on few trades, and all cities "
        "share one calendar, so a single 375-day holdout gives limited power against regime "
        "change.\n"
        "* **Settlement regime.** The settlement source changed to The Weather Company on 14 "
        "August 2026, inside the holdout. The replication edge is indistinguishable from zero "
        "in the three months since, while NYC's is not; three months cannot separate the "
        "switch from rising volume or chance. In that period Kalshi's results agreed with the "
        "NWS climate report on all 89 NYC days and on 539 of 540 days in the other cities "
        "(one Miami disagreement); the contract no longer guarantees agreement.\n"
        "* **Multiple testing.** The selection searched "
        f"{frozen['n_variants_tried']} strategy variants on validation. Re-run at one contract "
        "per signal, the best of them is not significant once the search is accounted for "
        f"(Hansen's SPA p = {spa.get('p_consistent', float('nan')):.2f}, studentised Reality Check "
        f"p = {spa.get('p_reality_check', float('nan')):.2f}). The deflated Sharpe ratio counts "
        "the same variants but uses their Sharpe ratios under the original sizing; neither "
        "counts the later model variant, the replication, the stress test or the early-exit "
        "test.\n"
        f"* **The holdout was examined {n_looks} times.** It was evaluated as frozen, then "
        "re-run under a corrected sizing rule committed before the re-run, under a latency "
        "stress test, an early-exit test and the breakdowns of Section 6.5. No parameter was "
        "chosen on it and every look is logged, but it is no longer a single untouched "
        "evaluation.\n"
        "* **Depth and quote sizes are unobserved historically.** Candles give the best bid and "
        "ask but not their sizes, and Kalshi now allows fractional contracts, so even one "
        "contract per signal may not always have been available at the quoted price; fills "
        "beyond roughly ten contracts are an assumption. Paper trading records displayed "
        "depth going forward.\n"
        "* **Not a true ensemble.** No archive of ensemble members was available; spread comes "
        "from a handful of deterministic models, three of which only start in early 2024.\n"
        "* **Assumed latencies** for GFS MOS, NAM MOS and Open-Meteo (measured only for NBM; the "
        "latency stress test bounds the effect).\n"
        "* **Fee history.** Today's fee schedule is applied to all dates; Kalshi's fee log "
        "records no change for these series.\n"
        "* **Hold to settlement is required.** Exiting at the next decision time loses money, "
        "so capital is tied up until settlement and the result cannot be realised early.\n"
        + midnight_bullet
        + pm_limit
        + "* **Microstructure change.** Quoted spreads fell from about five cents to one in late "
        "2025. An edge that appears with that change may disappear the same way."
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
        + pm_concl
        + "The scheduled paper trader, which records live asks and displayed depth, "
        "is the way to find out which period is the better guide. "
        + pt_concl
    )
    llm, llg = f(mk_h, "mkt", "all")["log_loss"], f(mk_h, "gbm", "all")["log_loss"]
    eh = e_h["all"]["model"]
    v["abstract"] = (
        "Kalshi lists daily contracts on New York City's official high temperature. Do their "
        "prices contain all the information in a statistical forecast built only from public "
        f"weather guidance? On a point-in-time dataset of {lab['events']:,} events (August 2021 to "
        "November 2026), with a 375-day holdout locked before any model was fitted, the market is "
        "the better forecaster at every lead time "
        f"(holdout log loss {llm:.2f} against {llg:.2f}) and well calibrated, but does not "
        "encompass a gradient-boosted quantile model, which keeps a weight of "
        f"{eh['coef']:.2f} [{eh['lo']:.2f}, {eh['hi']:.2f}] next to the price. Prices absorb new "
        "observations before a public feed shows them but move little within four hours of a "
        "model bulletin. Trading a model-market blend, one contract per signal, after fees and "
        f"without lookahead, earns {cci(uv)} per contract on validation and {cci(uh)} on the "
        "holdout. "
        + city_abs
        + pm_abs
        + "Over all 186 variants searched on validation there is no significant edge "
        f"(SPA p = {spa.get('p_consistent', float('nan')):.2f}). The Kalshi edge is small, recent "
        "and regime-dependent; I also document and correct a lookahead in my first backtest."
    )
    v["keywords"] = (
        "prediction markets; forecast encompassing; probabilistic forecasting; "
        "temperature; market efficiency; favourite-longshot bias; Kalshi; Polymarket"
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
        "The paper makes six contributions.\n\n"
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
        "Model-free favourite-longshot rules lose money or break even. I document and correct a sizing "
        "lookahead in my own first evaluation and report every look at the holdout.\n\n"
        "**C5.** *Replication across stations and a regime break.* Applied unchanged to six "
        f"other cities, the strategy {intro_cities}." + pm_intro + "\n"
        ":::\n\n"
        "Together these results say the market is an excellent but not fully efficient "
        "aggregator of public weather information, and that the inefficiency is small: at the "
        "depth the order book shows, the holdout edge is worth "
        f"{mci(m10h)} for a year at no more than ten contracts per trade. Of the two "
        "closest studies, Crosier [@crosier2026] finds the market-implied point forecast about 10% more "
        "accurate than the best public guidance, and Shete [@shete2026] finds no profitable strategy "
        "24 hours before close; this paper confirms the market's advantage "
        "with proper scores on full distributions and adds C2 to C6. Section 2 reviews related "
        "work, Section 3 describes the contracts, Section 4 the data and point-in-time design, "
        "Section 5 the models, Section 6 the results, Section 7 robustness and the replication, "
        "Section 8 the Polymarket comparison, Section 9 limitations and Section 10 concludes. Throughout, log loss is measured in "
        "nats (natural logarithms); the *signal* is the probability a strategy trades on; the "
        "*frozen* strategy is the signal and threshold fixed on validation data before the "
        "holdout was opened; and *one contract per signal* (unit size) means every signal "
        "buys exactly one contract, so results do not depend on a sizing rule."
    )
    (HERE / "report_values.json").write_text(json.dumps(v, indent=1) + "\n")
    print(f"wrote {len(v)} values")


if __name__ == "__main__":
    main()
