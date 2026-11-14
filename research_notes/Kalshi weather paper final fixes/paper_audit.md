# Line-by-line audit of "Kalshi Weather Edge" (reports/report.pdf, 23 pages, built 2026-11-14)

Method: `pdftotext -layout` of reports/report.pdf, cross-read with reports/report.qmd, reports/report_text.py, reports/build_report.py, and every number recomputed from the committed tables (reports/tables*, JSON/CSV). Pages rendered at 60 dpi and inspected. Sources below are local file paths (no web sources were needed; this is an internal audit). Priority tags: **P1** = a referee would flag it as an error or contradiction; **P2** = inconsistency or open plan item; **P3** = typography or presentation.

## Q1. Does every number in the paper match its table?

### Takeaway
Nearly every headline number now matches the lookahead-free unit-size tables. The remaining mismatches are: (a) the six-city "from Nov 2025" interval is quoted from two different bootstraps; (b) a degenerate bootstrap interval is printed; (c) "p = 0.000" still appears; (d) the fee-doubling claim is contradicted by the paper's own numbers; (e) "every day so far" ignores a Miami TWC-era disagreement.

### Cited Findings
- **P1. Six-city "from November 2025" CI differs by location.** The Abstract, C5 and Section 7 ("+4.0¢ [+2.3¢, +5.8¢] on 4,167 trades since") give [+2.3, +5.8]. That matches tables_cities/unit_breakdowns_holdout.json `all` (lo 0.0228, hi 0.0580) and tables_cities/backtest_corrected_holdout.json `unit`. But the Section 7 replication table row "All six … from Nov 2025 +4.0¢ [+2.2¢, +5.7¢] (4,167)" comes from tables_cities/unit_by_city_period.csv (lo 0.02220, hi 0.05730). RESULTS.md and README.md use [+2.2, +5.7]. Fix: use one bootstrap for both. The simplest choice is to regenerate unit_by_city_period.csv with the same seed, or quote [+2.2, +5.7] everywhere. — [tables_cities/unit_by_city_period.csv](reports/tables_cities/unit_by_city_period.csv); [tables_cities/unit_breakdowns_holdout.json](reports/tables_cities/unit_breakdowns_holdout.json)
- **P1. Degenerate interval printed.** In the table "P&L per contract [95% CI] (trades) by the decision time…", the row "D 15:00 +4.9¢ [−7.2¢, +4.9¢] (9)" has a point estimate equal to its upper bound. The file gives pnl 0.04889, lo −0.0722, hi 0.04889 on 9 trades over 9 days, so the bootstrap is degenerate. Print "n/a (9 trades)" or add a footnote saying the interval is not meaningful. The hit-rate CI is degenerate too (hi = point = 0.778). — [tables/backtest_corrected_validation.json](reports/tables/backtest_corrected_validation.json) `unit_by_decision_time["D 15:00"]`
- **P1. Fee-doubling claim is contradicted.** Section 7, Fees: "the taker fee averaged 1.7¢ per holdout trade against a predicted edge of +5.4¢ … the strategy would not survive a doubling of it." The realised holdout edge is +5.8¢ net of a 1.70¢ mean fee (fee_per_contract 0.01696). Doubling the fee mechanically leaves about +4.1¢ on the same trades, and no unit-size fee-sensitivity run exists. The only sensitivity file is the superseded validation run (tables/bt_sensitivity_validation.csv, liquidity_fraction 0.1). Fix: delete the clause, or run the 2× fee test at unit size and report it. — [tables/backtest_corrected_holdout.json](reports/tables/backtest_corrected_holdout.json) `unit.fee_per_contract`, `unit.pnl_per_contract`
- **P1. "It has matched the NWS report on every day so far"** (Section 8, "Settlement source" bullet). This is true for NYC (89/89, tables/label_report.json). It is not true across the seven cities the paper says switched together: Miami has 1 disagreement in 90 TWC-era events (`cli_final_outside_kalshi_bucket_TWC`: 1). Wording: "In NYC it has matched … on all 89 days; across the six other cities, 1 of about 540 TWC-era days (Miami) disagreed." — [tables_cities/label_report.json](reports/tables_cities/label_report.json) `by_source`, `disagreement_reasons`
- **P2. "p = 0.000" / "0.000" still printed.** It appears in the RQ3 text ("(DM p = 0.000)"), in the holdout DM table column p (D 07:00, D 12:00, D 15:00 show 0.000) and in the encompassing table ("all … 0.000"). Write "< 0.001". The blend p at D-1 12:00 is 6.9e-5. — [tables/dm_vs_market_holdout.csv](reports/tables/dm_vs_market_holdout.csv) row blend_gbm D-1 12:00
- **P2. Sharpe/DSR rounding.** The Holdout row prints "PSR / DSR 1.00 / 0.99", but psr_vs_zero = 0.99902, which rounds to 1.00 at two decimals. Write "> 0.99" so it does not read as certainty. — tables/backtest_corrected_holdout.json `unit.deflated_sharpe`
- **P2. Trade counts 892 / 852 / 853 unexplained.** The unit run has 892 trades. The dollar table has "Holdout, trailing-volume cap 852" and "Holdout, max 10 contracts 853". A reader will ask why the counts differ, so add one clause: sized runs drop trades whose size rounds to zero or that a cap blocks. — tables/backtest_corrected_holdout.json `trailing_cap.n_trades`=852, `max10.n_trades`=853
- **P2. "Capacity … Fees were $1,086 in the trailing-cap run, 17% of gross profit."** The figure is correct (1085.74 / (5247.15+1085.74) = 17.1%), but it sits in a paragraph about the ten-contract version, which paid $102.47 in fees (`max10.fees`), about 19% of gross. Quote the max-10 figure or say which run is meant. — tables/backtest_corrected_holdout.json
- **P2. Spurious causal context.** RQ5, "Reading these": "evidence of a small one in the most recent year, when quoted spreads fell to about a cent and three more forecast models became available." The three models (ECMWF, ICON, GEM) start 2024-01-19 to 2024-02-03 per the paper's own coverage table, so they were available for about 21 months of validation, in which there is no edge. Drop "and three more forecast models became available". — [tables/coverage.csv](reports/tables/coverage.csv)
- **Verified correct.** CRPS tables; skill 0.79 [0.76, 0.82]; log-loss tables (n events 2527/1869 sum correctly); DM model-vs-market rows (1.325/1.265 … 0.704/0.440); encompassing 0.28 [0.12, 0.43] and per-time weights; validation encompassing 0.29 [0.20, 0.39] with 0.12 (p = 0.21) at 15:00 (tables/encompassing_validation.json `gbm`); blend gains 0.037/0.024/0.021/0.010/0.017, significant at D-1 12:00, D-1 20:00 and D 15:00; unit P&L +1.3 [−3.1, +4.3] (662) and +5.8 [+2.5, +9.3] (892); per-decision-time holdout rows; side/position/price/edge breakdowns (tables/unit_breakdowns_*.json); dollar table ($−255, $53, $5,247, $431; ROI 3.0% = 53.42/1803.58); baselines −$1,786 / −$3,004; regime split NYC +5.5 [+2.0, +9.6] (672) / +6.8 [+0.1, +13.7] (220), six cities +4.8 [+2.6, +7.0] / +0.4 [−1.9, +3.1] (699), log losses 0.98/1.15 and 0.79/0.94 (`by_settlement_regime`, `log_loss_by_settlement_regime`); FLB rules −2.8/−0.6 and −4.5/+0.2 (`flb_benchmark`); early exit −6.0 [−8.3, −4.3] / −0.6 [−1.9, +0.7]; stress +6.1 [+2.2, +9.7] (685), +0.6; cities stress +3.7 [+1.8, +5.6] / +3.9 [+2.3, +5.6] (tables_cities_stress); cities shuffled −$19,912, random −$5,612; cities exit −4.8 / −1.0; 9 of 6,573; cities log loss 0.96 vs 1.21, CRPS skill 0.78, weight 0.17 [0.12, 0.22]; Sharpe 4.5 [2.5, 6.7]; 186 variants (variant_registry.jsonl has 186 lines); 24 signal-threshold combos (bt_threshold_search_validation.csv has 24 rows); validation spreads 5¢/16¢ (market_quotes_validation.csv); FLB slope 0.88 [0.85, 0.90] and 1.03 [1.00, 1.07].

### Inferences
- Item (a) is the most visible defect: the abstract and the table directly beneath the text disagree on the same statistic, and the paper's own reader-facing documents (README, RESULTS) use the other value.

### Gaps
- Not recomputed: event-study shares (tables/event_study.json), markouts (0.4/2.2/3.1/7.5¢) and the "Denver and Philadelphia … +6.3c [+3.0c, +9.8c]" figure from the earlier two-city run. That run has no committed table in reports/tables_cities, so the figure cannot be traced to a file. Either cite DECISIONS D-025 or drop it.

## Q2. Which items of the improvement plan remain open?

### Takeaway
The big items are done: the superseded numbers have been replaced by unit-size tables, a regime split has been added, the FLB benchmark exists, an Introduction with C1–C5 and H1–H5 has been added, plus keywords and JEL codes, and the holdout looks are logged. Several editorial items remain open: captions still state conclusions, there is no blend equation, no hyperparameter table, no PIT figure, no table or figure numbers, and inconsistent counts of holdout looks.

### Cited Findings
- **P1. Holdout-look count is inconsistent in three places.**
  - Section 4 (Sample split) says "evaluated once (first at 2026-11-12 04:18 UTC, then examined 4 further times (…))". That makes five looks in total, matching the 5 entries in tables/holdout_log.json (first_and_only_evaluation, protocol_correction_rerun, leak_diagnosis_latency_stress, early_exit_analysis, revision_breakdowns).
  - Section 8 says "It was evaluated once as frozen, then re-run under a corrected, pre-registered sizing rule, then under a latency stress test", which is three looks.
  - The holdout CRPS table caption reads "Holdout: same table, evaluated once."
  - README.md says "looked at four times".
  - Fix everywhere: "examined five times, each logged with its commit hash: the frozen evaluation, a sizing correction, a latency stress test, an early-exit test and the descriptive breakdowns in this version; no parameter was chosen on it." Remove "evaluated once" from the Section 4 sentence (it also has nested parentheses) and from the table caption. — [tables/holdout_log.json](reports/tables/holdout_log.json); report.qmd line 462
- **P2. "pre-registered" still used for the sizing correction** (Section 8 bullet, qmd l.462; RESULTS.md l.119). The plan advised "protocol, not pre-registration", because the correction was committed after the holdout had been seen once. Use "a corrected sizing rule committed before the re-run (DECISIONS D-023)". — reports/Kalshi weather paper improvements.md, Priority 4
- **P2. Captions still state conclusions instead of describing the plot** (plan Priority 6). Examples:
  - fig1: "Skill grows with lead time shrinking, and same-day observations are worth more than any modelling choice: …" (also ungrammatical).
  - fig3: "Both the market and the model are close to the diagonal: …"
  - fig4: "Mid prices overstated mid-range buckets by up to 12 points …"
  - fig2: "The market (dashed) is better than every standalone model …"
  - fig5: "The model keeps a significantly positive weight …"
  - fig6: "Prices jump on new observations before they reach a public feed …"
  - Only fig7 is descriptive. Rewrite each as: what is plotted, sample (validation/holdout), units, interval method, then at most one takeaway clause. fig4 also says nothing about its two panels. — report.qmd lines 257, 278, 280, 335, 337, 347
- **P2. No table or figure numbering, and no cross-references to them.** Captions carry no "Table n" or "Figure n" label, and the text never says "Table 3" or "Figure 2" (report.qmd has no `#tbl-`/`#fig-` labels). Number them with Quarto `{#tbl-…}` and `{#fig-…}` and cite them in the text. This is standard for arXiv/NeurIPS-style preprints. — report.qmd (grep for `fig-`/`tbl-` returns nothing)
- **P2. Blend equation missing.** The blend is used in C2, RQ3 and RQ5 ("GBM+market blend signal") but its functional form is never stated. Add e.g. logit p_blend = a + b·logit p_model + c·logit p_mkt, refit walk-forward, renormalised over buckets. The frozen coefficients come from tables/frozen.json (three per decision time, e.g. [0.324, 0.368, 0.853] at D-1 12:00, per the plan). — [tables/frozen.json](reports/tables/frozen.json)
- **P2. No model-settings / hyperparameter table** (LightGBM settings, the 19 quantile levels, refit cadence, EMOS fit details). Still open. — report.qmd Section 5 contains only the descriptive model table
- **P2. PIT figure still unused.** figures/fig9_pit.png exists but is not included. The text says "PIT histograms are close to flat the day before and show mild under-dispersion on the event day" with no exhibit. figures/fig8_sensitivity.png is also unused; that is correct if it comes from the superseded run, but it should be deleted or regenerated. — reports/figures/
- **P2. Holdout favourite-longshot bin table not shown.** Section 6.2 quotes holdout bins ("contracts above 97¢ … +1.2 points [+0.9, +1.4]", "Longshots under 15¢ remain overpriced by 1–2 points") but prints only the validation bin table. Add the holdout table (tables/favourite_longshot_bins_holdout.csv) or merge the two tables.
- **P2. Undefined terms:** "nats" (C2 and RQ3, never defined), "signal", "frozen" (used from Section 6.5 without definition), "unit-size". The plan asked for each to be defined at first use.
- **P2. The 80% missing one-minute candles** (coverage table, "kalshi 1-min bid/ask candles … 377 … 80.42") is not explained in the text. Add: "ingested only for the holdout period". — tables/coverage.csv
- **P3. Informal or telegraphic phrasing left over:**
  - "RQ3: Who knows what?"
  - "RQ5: Is there money in it after costs?"
  - "Reading these."
  - "Is it just the favourite-longshot bias?"
  - "Half-life: effectively zero."
  - "What I could not verify from inside the project:"
  - "Philadelphia in neither (positive, but inside its interval)" (meaning: the interval includes zero)
  - "It earns its place narrowly."
  - "Three things stand out."
- **P3. Voice.** First person singular ("I ask", "I document", "my own first backtest") is mixed with "this paper confirms" and passive constructions. That is acceptable for a sole author but should be applied consistently; C4 and the Abstract both say "my own", which is fine.
- **Done (verified):**
  - Superseded RQ5 decision-time and position tables are replaced by unit-size values (tables/backtest_corrected_*.json, unit_breakdowns_*.json).
  - Regime split added (Section 7).
  - FLB benchmark added.
  - "the brief", "kwe" and "red-flag" are gone (grep of report.qmd).
  - p in C2 is reported as "0.01 to 0.04 nats".
  - The original $6,287 appears only as the disclosed biased figure.
  - The DSR caveat is in Section 8 ("Multiple testing").

### Inferences
- The original superseded run is now described only as invalid. The one remaining use of a sizing-dependent quantity is the DSR variance from the 186 forward-looking-sizing variants, which Section 8 discloses.

### Gaps
- Not checked: whether fig7's validation panel values (end at about $8.56) were regenerated from bt_daily_unit_validation.csv. The value is consistent with 662 × 1.29¢ = $8.56.

## Q3. Do Abstract, Introduction, Results, Robustness, Limitations and Conclusion agree?

### Takeaway
They agree on the main regime story (six-city edge vanishes after 14 Aug 2026; NYC's holds). Four sentences still contradict or blur it: the "twenty-two months" count, "worth tens of contracts", the FLB wording, and the pooled "before Nov 2025" figure.

### Cited Findings
- **P1. "about twenty-two months" overstates the evidence.**
  - Section 7: "the evidence that the edge persists is about twenty-two months".
  - Section 8: "about twenty-two months (from January 2025)".
  - Conclusion: "The evidence for a tradable edge is therefore about twenty-two months long".
  - Jan 2025 to 10 Nov 2026 is 22 months, but the paper itself says the six-city edge is zero after 14 Aug 2026. The positive span for the replication is about 19.5 months (Jan 2025 to 13 Aug 2026). Only NYC continues past the switch. Reword: "about nineteen months in the six cities, ending at the settlement change; about twelve months in NYC, continuing after it."
  - — tables_cities/unit_breakdowns_holdout.json `by_settlement_regime.twc_from_14aug2026` (+0.37¢ [−1.9, +3.1])
- **P1. Conclusion: "regime-dependent, and worth tens of contracts per trade."** This is garbled. The Introduction and the Capacity paragraph say the edge is realisable only at "no more than ten contracts per trade" (8–14 contracts at the best ask). Replace with "realisable only at about ten contracts per trade ($431 [$139, $722] for the year in NYC)". — tables/backtest_corrected_holdout.json `max10.total_pnl`
- **P2. FLB benchmark wording overstates.**
  - C4 says "Model-free favourite-longshot rules earn nothing", and README/RESULTS say "earn nothing in any period". On validation both rules *lose* significantly: −2.8¢ [−3.7, −2.0] and −4.5¢ [−8.2, −1.4]. On the holdout both intervals include zero.
  - Say "lose money on validation and earn nothing distinguishable from zero on the holdout".
  - The six-city FLB results exist (−0.3¢ [−0.7, +0.1] on 25,316 and −0.5¢ [−1.9, +1.0] on 1,183) but are not reported. Add one sentence, since the six-city result is the one that fades.
  - The paper's rule description omits the ≤30¢ spread filter that D-033 specifies.
  - The FLB result appears in neither the Abstract nor the Conclusion, although it answers the main referee objection.
  - — tables/unit_breakdowns_validation.json and tables_cities/unit_breakdowns_holdout.json `flb_benchmark`; DECISIONS.md D-033
- **P2. Two different "before November 2025" six-city figures.**
  - Section 7 text: "+4.3¢ [+2.2¢, +6.3¢] per contract on 2,773 trades before November 2025". This pools 2023 to Oct 2025 (90 + 330 + 2,353 = 2,773; tables_cities/early_exit_validation.json hold 0.0431 [0.0225, 0.0628]).
  - Abstract, C5, the table and the Conclusion use "+4.9¢ [+2.7¢, +7.2¢]" for Jan–Oct 2025.
  - Both are correct but sit side by side. Keep the 2,773-trade figure only if it is labelled "Dec 2022–Oct 2025, pooled".
- **P2. Introduction's C5 and the Abstract** say "+4.0¢ … from November 2025" alongside "+0.4¢ after 14 Aug". Readers may not see that the +4.0¢ includes the post-switch months. Add "(+4.8¢ before the switch)" to match Section 7.
- **P2. The Section 7 regime paragraph ends** "The label cross-check found no disagreement between Kalshi's results and the NWS report in the new regime." This is true only for NYC; in the cities Miami has one disagreement (see Q1).
- **P3. Redundant Limitations bullets.** "Settlement regime", "Settlement source" and "Regime dependence" overlap, as do "Quote sizes are unobserved" and "Depth is unobserved historically". Merge them into two bullets.
- **P3. Section 2 says "Section 8 finds that the high falls in the first two hours … on about 8% of NYC days"**, which points to a limitation bullet (8.4% of *validation* days). Make it "Section 8 reports … 8.4% of validation days".
- **P3. The roadmap sentence** at the end of the Introduction omits Section 9 (Conclusion) and the back matter. Minor.

### Inferences
- The regime story is coherent across sections. The remaining risk is the "twenty-two months" phrasing, which a referee will read as contradicting the regime finding three sentences away.

### Gaps
- Not checked whether the Conclusion's "In NYC over 2023-25 it was not" should say "Dec 2022–Oct 2025" (validation dates); arguably fine.

## Q4. Citations and reference list

### Takeaway
All 44 references are cited and every citation resolves, but the references section has a rendering bug and inconsistent bibliographic completeness.

### Cited Findings
- **Citation coverage.** Citation numbers found in report.qmd are exactly 1–44, and references.yaml has 44 entries, so no orphans either way. — reports/report.qmd, reports/references.yaml
- **P2. Dagger rendering bug.**
  - build_report.py l.334 emits `^†^ ` (Pandoc superscript syntax) inside raw HTML `<li>`. In the PDF, the † for refs [1], [2], [7], [8] and [9] renders on its own line above the entry (pdftotext shows "†" alone, then "[1] A. W. Crosier…").
  - For [12] the † falls after the number ("[12] † anaborne").
  - The page-21 image confirms the misalignment.
  - Fix: emit `<sup>†</sup>` inside the `<li>` after the refnum span, so every dagger renders consistently.
  - — reports/build_report.py lines 334–335; report.qmd lines 495–507
- **P3. Incomplete or inconsistent entries:**
  - [10] Campbell & Diebold has no issue number (JASA 100(469):6–16).
  - [13] Glahn & Lowry has no issue (11(8)).
  - [21] Craven et al. has no pages or article number.
  - [31] Diebold 2015 has no pages (33(1):1–9).
  - [11] has no DOI while neighbouring entries do; DOIs are present for only about a third of entries. Either add DOIs throughout or drop them.
  - [20] and [34] use "et al." in the reference list; journals usually want full author lists.
  - [7] gives both "CEPR Discussion Paper 20631, 2025" and "SSRN 5502658". The improvement plan cited it as GWU WP 2026-001, so state which version was read.
  - [12] prints a bare URL that breaks across lines ("kalshi-\ntemperature-calibration").
  - [5] "favorite–long shot" uses the original US spelling, which is correct for a title. The body uses "favourite-longshot" with a hyphen while the reference uses an en dash. That is acceptable, but the body should use the en dash consistently ("favourite–longshot").

### Inferences
- None of these blocks posting, but the dagger bug is visible on the first page of the references.

### Gaps
- DOIs were not verified externally (no web check performed in this audit).

## Q5. Layout and typography in the PDF

### Takeaway
The PDF reads like a rendered web page rather than a typeset preprint. It has large white gaps from floats that cannot split, a very tall coverage table, small multi-panel figures, unnumbered captions, and mixed minus signs.

### Cited Findings (from rendered pages p-01…p-23 at 60 dpi)
- **P2. Large white gaps:**
  - Page 5 is about 40% empty after Section 4 "Sources" because the coverage table is pushed to page 6.
  - Page 7 is about 35% empty: the Section 5 heading and one paragraph sit at the foot, and the model table goes to page 8, leaving the heading nearly orphaned.
  - Page 20 is about half empty before "Competing interests" moves to page 21.
  - Fix: allow long tables to break (longtable) or float them with `[tbp]`, and add keep-with-next on headings.
- **P2. The coverage table (page 6) fills a whole page** because source names wrap over 3–4 lines ("forecast: gfs_seamless (Open-Meteo previ‑ous runs)"). It prints the raw identifiers "ecmwf_ifs025", "gem_seamless" and "expiration_value", and a literal **"nan"** in the "Open-Meteo ensemble API" row (Missing % column).
  - Fix: widen the first column and use plain names ("ECMWF IFS 0.25°").
  - Replace "nan" with "–", or drop the row and say so in the text (it has 0 days).
  - — tables/coverage.csv
- **P2. Model table (page 8):** the Description column is right-aligned, so lines appear ragged-left, and the EMOS formula is set in plain text ("N(a + b·ens_mean + c·MOS, exp(d + e·log ens_var))"). Left-align the column and typeset the formula as math.
- **P2. Figures are too small to read at print size.** Two-panel figures (fig1, fig2, fig3, fig4, fig5, fig7) are set at about half text width per panel, and fig6 has three panels with tick labels of about 5 pt at 100%. Use full width, one panel per row where needed, and larger fonts.
- **P3. Caption placement** is consistent (table captions above, figure captions below), but captions are unnumbered and plain body text, with no "Table n:" or "Figure n:" prefix.
- **P3. Minus signs are inconsistent.**
  - U+2212 "−" is used in most ¢ values.
  - ASCII "-" appears in "0.07 [-0.02, 0.15]" (C3 and Section 6.4), "-1.1 points" (6.2), "0.37 [-0.81, 1.39]" (P&L table), "-2.0%", "-0.16 [-1.11, 0.94]" (dollar table), and the FLB bin table ("-0.006").
  - Dollar values use "−$255" in the table but "−\n$898" in the text, where a line break falls between the minus and the "$" (page 7, "turns $1,732 into −$898"). Add a non-breaking join.
- **P3. Cent sign inconsistency:** "+6.3c [+3.0c, +9.8c]" in Section 7 (Denver and Philadelphia sentence) uses "c" where every other figure uses "¢". README.md and RESULTS.md use "c" throughout.
- **P3. Run-in headings are inconsistent:** "*Observations.*" and "*Model runs.*" (6.4) are italic, while every other run-in head ("**Sources.**", "**Prices.**", "**Leak investigation.**") is bold.
- **P3. Holdout DM table:** the column header "Diff" with values "+0.059" etc. needs the sign convention near the numbers. The caption says "Negative difference favours the model", but every value is positive, so say "positive = market better".
- **P3. Table captions duplicate content:** "Holdout: same table." and "Holdout: same table, evaluated once." are not self-contained; repeat the description.
- **P3. Abstract length:** 230 words / 1,398 characters. This is within arXiv's 1,920-character limit but above the IJF guide's 100–150 words (per the improvement plan). It is fine for an arXiv preprint; trim it before journal submission.

### Inferences
- Moving to a LaTeX/arXiv class (or Quarto PDF with tbl/fig cross-refs and longtable) would fix the gaps, numbering and figure scaling together.

### Gaps
- Not checked: PDF metadata (title and author fields), hyperlinks, or font embedding.

## Q6. README.md and RESULTS.md consistency with the paper

### Takeaway
The headline numbers mostly match. Four defects remain: the look count is stale, the CI uses the other bootstrap, the short answers omit the regime fall-off, and the formatting differs (c vs ¢, hyphen minus).

### Cited Findings
- **P1. README "The holdout was therefore looked at four times (original run, corrected sizing, latency stress, early-exit test)".** The holdout log now has 5 entries (adds revision_breakdowns, 2026-11-14). Make it "five times". — README.md l.66; tables/holdout_log.json
- **P2. README short answer** (l.8–13): "Six other cities … show the same small edge from early 2025 onward." It omits that the edge vanishes after 14 Aug 2026. The regime sentence appears only later, in bold.
- **P2. RESULTS "Resume bullet"** (l.104–105): "six untouched cities replicate it out-of-sample (+4.0¢ [2.2¢, 5.7¢])". It omits the post-switch fall-off and drops the plus signs. The three-bullet summary (l.119) says "a pre-registered correction" and "three leak tests".
- **P2. CI mismatch.** README and RESULTS give six-city since-Nov-2025 as [+2.2, +5.7]; the paper's Abstract gives [+2.3, +5.8] (see Q1).
- **P2. "Model-free favourite-longshot rules earn nothing in any period"** (README l.54, RESULTS l.65). On validation they lose significantly (see Q3).
- **P3. Formatting:**
  - README and RESULTS use "c" for cents and ASCII "-" ("+0.4c [-1.9c, +3.1c]").
  - The bold regime sentence in README l.54 is pasted identically into RESULTS l.65 and is not wrapped like the surrounding text.
  - README l.52 has an overlong unwrapped line.
- **Consistent:** RQ1–RQ5 table values in README (0.76/0.79, 0.88/1.03, 1.08 vs 1.22, 0.94 vs 1.10, 0.29/0.28, 0.13, 0.47, +1.3/+5.8, 0.37/3.14, DSR 0.27/0.99, $53/$431); stress +6.1; cities stress +3.7/+3.9; label 1 of 1,917.

### Inferences
- README and RESULTS were updated by appending the D-033 sentence rather than revising the surrounding claims, which is why the earlier sentences now understate the regime result.

### Gaps
- DECISIONS.md D-023 to D-033 were checked only for D-033 (FLB rules and regime split). The others were not re-read line by line.
