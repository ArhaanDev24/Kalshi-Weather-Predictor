# Methods and licence notes: data-snooping tests, convergence statistic, CC BY 4.0 on arXiv (as of 14 Nov 2026)

Access note: direct page fetches to arxiv.org, info.arxiv.org, bashtage.github.io and arch.readthedocs.io all failed with DNS errors (hosts outside this session's network allowlist); they were not retried. Evidence below therefore comes from (i) web-search summaries of those pages, and (ii) the actual source code and docstrings of the `arch` Python package, version 9.0.0, downloaded as a wheel from PyPI and read locally (file `arch/bootstrap/multiple_comparison.py`). Verification labels: **verified** = read in a primary source/code; **partially verified** = seen only in a search summary of the primary page, or in secondary sources; **unverified** = from background knowledge, not confirmed in this session.

## (a) Data-snooping tests for ~186 strategy variants (White RC, Hansen SPA, stationary bootstrap, Romano-Wolf StepM)

### Takeaway
Use `arch.bootstrap.SPA` (stationary bootstrap, studentised, report the *consistent* p-value as headline, lower/upper as bounds) on a T x 186 matrix of daily *losses* = -P&L, with a benchmark of zeros, and `arch.bootstrap.StepM` to identify which individual variants survive at a controlled family-wise error rate. The main practical traps are: arch works with losses (smaller is better), variants that never trade have zero-variance differentials and must be dropped, no-trade days must be 0 not NaN, and the default block length (sqrt(T)) should be replaced by a justified choice plus a sensitivity table.

### Cited Findings
**Test statistics**
- White (2000) Reality Check: statistic is the maximum over the k models of sqrt(n) x the mean performance differential vs. the benchmark; the bootstrap resamples the differentials with the Politis-Romano stationary bootstrap and the p-value is the share of bootstrapped maxima (of re-centred means) exceeding the sample maximum. Partially verified (course handout and R implementation, not the Econometrica text) — [Sheppard AFE handout](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/AFE_Week_4_handout.pdf); [R white_reality_check](https://rdrr.io/github/Reckziegel/PortfolioMoments/src/R/white_reality_check.R); paper: White (2000), Econometrica 68(5), 1097-1126 ([copy](https://users.ssc.wisc.edu/~bhansen/718/White2000.pdf)).
  - In formulas (standard notation, unverified against the original page): d_{k,t} = L_{0,t} - L_{k,t} (benchmark loss minus model loss; positive = model better); V_n = max_k sqrt(n) dbar_k; bootstrap V*_n = max_k sqrt(n)(dbar*_k - dbar_k).
- Hansen (2005) SPA: studentised statistic T^SPA = max( max_k sqrt(n) dbar_k / omega_k , 0 ) (the floor at 0 is from background knowledge — unverified); the "consistent" null keeps model k's sample mean as its centring value only if dbar_k >= -sqrt( (omega_k^2/n) * 2 log log n ), otherwise uses 0. Concretely, the bootstrap draw is (dbar*_k - mu_k)/se_k with mu_k = dbar_k for "upper", mu_k = dbar_k * 1{dbar_k >= threshold} for "consistent", and mu_k = max(dbar_k, 0) for "lower". Verified in arch source: `upper_mean = loss_diff.mean`; `consistent_mean[not valid] = 0`; `lower_mean[lower_mean < 0] = 0`; threshold `-sqrt((variances / t) * 2 * log(log(t)))` with `valid = mean_loss_diff >= threshold` — arch 9.0.0 source, `arch/bootstrap/multiple_comparison.py` (PyPI wheel `arch-9.0.0`), class `SPA`, methods `_simulate_values` and `_check_column_validity`. Paper: Hansen, P. R. (2005), "A Test for Superior Predictive Ability," JBES 23(4), 365-380 ([UNC working-paper copy](https://cdr.lib.unc.edu/downloads/zp38wf793)).
  - Note on signs: in arch, subtracting mu_k from the bootstrap mean means that a model *worse* than the threshold gets mu_k = 0 so its bootstrap draws are centred at -|dbar_k| (i.e. not re-centred) and it rarely drives the max. "Re-centring" in arch's own wording means the `mean` subtracted; the docstring describes: "Upper : Never recenter to all models are relevant to distribution; Consistent : Only recenter if closer than a log(log(t)) bound; Lower : Never recenter a model if worse than benchmark" — verified (arch 9.0.0 SPA docstring).
- The threshold -sqrt(2 log log n) is motivated by the law of the iterated logarithm; Hansen notes other thresholds also give valid tests with different finite-sample p-values — partially verified — [ResearchGate: Re-Examining ... Reality Check and SPA](https://www.researchgate.net/publication/256066609_Re-Examining_the_Profitability_of_Technical_Analysis_with_White's_Reality_Check_and_Hansen's_SPA_Test).
- Upper p-value = White's Reality Check (least-favourable configuration, all models treated as relevant); upper >= consistent >= lower; consistent is the recommended one — partially verified — [RDocumentation RCtest SPA](https://www.rdocumentation.org/packages/RCtest/versions/1.1/topics/superior_predictive_ability_test); [Hansen-Lunde SPA for Ox manual](http://qed.econ.queensu.ca/jae/2005-v20.7/hansen-lunde/SPA-Manual.pdf).
  - Caveat: arch's "upper" is studentised by default, so it equals a *studentised* RC; White's original RC is unstudentised (set `studentize=False` to reproduce it). Inference from verified arch code plus partially verified descriptions.

**arch implementation details (all verified from arch 9.0.0 source/docstrings)**
- `SPA(benchmark, models, block_size=None, reps=1000, bootstrap="stationary", studentize=True, nested=False, *, seed=None)`; inputs are *losses* ("T element array of benchmark model losses"; "T by k element array of alternative model losses"); loss differential computed as `benchmark - models`.
- `block_size` default: "If not provided, sqrt(T) is used. In general, this should be provided and chosen to be appropriate for the data." (T = 1,000 gives 31.)
- Studentisation: SE is sqrt(kernel long-run variance / T) with the kernel matched to the bootstrap; for the stationary bootstrap the lag-i weight is (1 - i/T)(1 - p)^i + (i/T)(1 - p)^(T - i), p = 1/block_size. SEs are re-estimated inside each bootstrap replication; if a model's bootstrap differential is constant (model differs from benchmark on very few days) the original-sample SE is used for that replication. `nested=True` replaces the kernel with a bootstrap-of-bootstrap variance (reps^2 resamples; slow).
- Models whose differential is constant in the original data (e.g. identical to the benchmark) trigger a `RuntimeWarning`; "such models should be removed".
- p-value computed as `(max_simulated_vals > max_loss_diff).mean()`, where `max_loss_diff` is the max studentised mean over selected models (no explicit floor at zero in the code; with a zero floor a negative max would give p = 1 — an implementation difference to note if the best variant loses money).
- Results: `spa.compute(); spa.pvalues` gives a Series indexed `lower`, `consistent`, `upper`; `spa.subset(bool_mask)` restricts models.
- Minimum sample: needs log(log(T)) > 0 (at least 3 observations).
- `StepM(benchmark, models, size=0.05, block_size=None, reps=1000, bootstrap="stationary", studentize=True, nested=False, seed=None)`: Romano-Wolf stepwise procedure controlling FWER at `size`; "Uses SPA and the consistent selection procedure"; reference Romano & Wolf (2005), Econometrica 73(4), 1237-1282. After `compute()`, `stepm.superior_models` lists models found better than the benchmark (property confirmed in arch 9.0.0 source). SPA also exposes `critical_values(pvalue)` and `better_models(...)` (verified present in source).
- `arch.bootstrap.optimal_block_length(x)` returns columns `b_sb` (stationary) and `b_cb` (circular), implementing Politis-White (2004) with the Patton-Politis-White (2009) correction — partially verified — [arch optimal_block_length doc (search summary)](https://bashtage.github.io/arch/doc/bootstrap/generated/arch.bootstrap.optimal_block_length.html); correction: [Patton, Politis & White 2009, Econometric Reviews 28(4):372-375](https://public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf).

**Stationary bootstrap / block length**
- Politis & Romano (1994), JASA 89(428), 1303-1313: blocks start at uniform random positions with geometric lengths, mean block length 1/p (p = "smoothing parameter" q in White/Hansen notation), wrapping circularly. Geometric-length detail is background knowledge — unverified here (the arch kernel formula with p = 1/block_size, verified, is consistent with it). Citation partially verified — [search summary of Patton-Politis-White](https://public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf).
- Politis-White (2004) Eqs. (6)-(7) still give the optimal expected block size for the stationary bootstrap once the corrected D_SB (Nordman 2008) is used — partially verified — [Patton-Politis-White 2009](https://public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf).
- Sullivan, Timmermann & White (1999) are commonly cited as using q = 0.1 (mean block 10) for technical-trading-rule RC tests — unverified (search did not confirm the value).

### Inferences
**Recommended set-up for 186 variants x ~1,000 validation days**
1. Build a common calendar of all T validation days (same for all variants). P&L on a no-trade day = 0.0, not NaN (arch rejects non-finite values; dropping days per-variant would break the common-T requirement and the dependence structure).
2. losses = -PnL (T x 186); benchmark = np.zeros(T) (zero-profit benchmark = "don't trade"). Then d_k,t = 0 - (-PnL_k,t) = PnL_k,t, so the test is H0: max_k E[PnL_k] <= 0.
3. Drop variants with zero trades (constant zero differential → warning, meaningless studentised stat). For variants with very few trading days (e.g. < 20-30), either drop them by a pre-registered rule *before* testing, or keep them and note that their SEs are poorly estimated; a few-trade variant with one lucky day can have a large studentised mean. Never drop variants *because* they performed badly — that undoes the snooping correction (the 186 must be the full searched universe, including discarded ideas if possible).
4. Use P&L in consistent units (e.g. $ per day on fixed stake, or return on capital); scaling differences across variants matter for the unstudentised RC but not for the studentised SPA.
5. Block length: compute `optimal_block_length` on each variant's daily P&L (or on the cross-sectional mean / best variant) and use the median `b_sb`, rounded; report a sensitivity table for block sizes e.g. 1, 5, 10, 20, 31(sqrt T). Daily weather-strategy P&L is likely weakly autocorrelated, so the optimal block may be small; seasonality is a reason to check larger blocks.
6. reps >= 10,000 for stable p-values near 0.05 (Monte Carlo SE of p is sqrt(p(1-p)/reps) ≈ 0.002 at reps = 10,000); fix the seed and report it.
7. Report: consistent p (headline), lower and upper (= studentised RC) as bounds, plus unstudentised RC (`studentize=False`, upper) for comparability with White (2000).
8. StepM (`size=0.05` and 0.10) to name the variants that individually beat zero with FWER control. Romano-Wolf is more powerful than Bonferroni/Holm because it uses the joint bootstrap distribution.

**Pseudo-code**
```python
import numpy as np, pandas as pd
from arch.bootstrap import SPA, StepM, optimal_block_length
pnl = daily_pnl.reindex(all_validation_days).fillna(0.0)   # T x 186, $ per day
ntrade_days = (trade_counts.reindex(all_validation_days).fillna(0) > 0).sum()
keep = ntrade_days >= MIN_TRADE_DAYS                        # pre-registered rule, report it
losses = -pnl.loc[:, keep]
bench  = np.zeros(len(losses))
b = int(np.ceil(optimal_block_length(pnl.loc[:, keep])["b_sb"].median()))
rows = []
for bs in sorted({1, 5, 10, 20, b, int(np.sqrt(len(losses)))}):
    spa = SPA(bench, losses, block_size=bs, reps=10_000, bootstrap="stationary",
              studentize=True, seed=20261114)
    spa.compute(); p = spa.pvalues
    rc = SPA(bench, losses, block_size=bs, reps=10_000, studentize=False, seed=20261114)
    rc.compute()
    rows.append(dict(block=bs, spa_l=p["lower"], spa_c=p["consistent"],
                     spa_u=p["upper"], rc_unstud=rc.pvalues["upper"]))
stepm = StepM(bench, losses, size=0.05, block_size=b, reps=10_000, seed=20261114)
stepm.compute(); survivors = stepm.superior_models
```
Hand-rolled equivalent (for appendix): for r in 1..R draw stationary-bootstrap indices (start uniform, continue with prob 1-1/b, wrap), compute dbar*_k; z*_k = (dbar*_k - mu_k)/se_k with mu_k per lower/consistent/upper; T*_r = max_k z*_k; p = mean(T*_r > max_k dbar_k/se_k).

**Pitfalls**
- Passing profits instead of losses to arch flips the test (would test whether any variant is *worse* than zero).
- Using the selected best variant's own in-sample period for both selection and SPA is fine (that is the point), but the 186 must include every variant tried; if the search was adaptive (variants added after seeing results), say so — the test then understates snooping.
- Highly correlated variants (parameter grid neighbours) are handled correctly by the joint bootstrap; no need to thin them, but the RC/upper p-value is hurt by many poor variants, which is exactly what SPA-consistent fixes.
- If the best variant's mean is negative, arch's p (no zero floor) and Hansen's floored statistic can differ; report "no variant has positive mean" in that case.
- Strategies with overlapping or multi-day positions: attribute P&L to settlement day consistently; the bootstrap block should be at least the holding period.
- Version: arch's in-bootstrap studentisation and kernel-matched variance are as documented in 9.0.0; earlier arch versions may differ — pin and report the version.

### Gaps
- Could not open White (2000) or Hansen (2005) text directly; the exact Hansen statistic (zero floor) and his recommended q (Hansen's empirical work is often cited with q around 0.5 or a range) are unverified.
- Sullivan-Timmermann-White (1999) q = 0.1 not confirmed.
- arch online docs (bashtage.github.io) blocked; API confirmed from source instead.

## (b) Crosier-style convergence / lead-lag statistic between the market-implied forecast and NBM updates

### Takeaway
Crosier (arXiv:2609.23969, submitted 21 Sep 2026) extracts an hourly market-implied forecast of tomorrow's high from Kalshi data for seven cities (7,590 city-days), finds it beats the NBM, and in Section 5 ("Does the market jump on forecast updates?") reports (i) essentially no market jump at NBM posting times and (ii) that NBM revisions move toward the prior market forecast about four times as far as the market moves toward the NBM. A comparable statistic is a pair of "gap-closing" regressions of NBM revisions and market moves on the prior market-minus-NBM gap, plus an event-window response ratio.

### Cited Findings
- Title "Prediction Markets Beat the Weather Forecast on Tomorrow's High Temperature", Alexander W. Crosier, arXiv:2609.23969, submitted 21 Sep 2026; five years of Kalshi data, seven cities (NYC, Chicago, Miami, Austin, Philadelphia, Denver, LA), 7,590 city-days; market beats NBM in six of seven cities (Miami the exception) — partially verified (search summaries of the abstract/HTML; arxiv.org fetch blocked) — [arXiv abs](https://arxiv.org/abs/2609.23969); [arXiv HTML](https://arxiv.org/html/2609.23969v1); [Prediction News coverage](https://predictionnews.com/story/study-finds-kalshi-weather-markets-outperform-public-meteorologists).
- Market-implied forecast has lower error than the NBM at every hour — partially verified — [arXiv abs](https://arxiv.org/abs/2609.23969).
- Section 5 event study: for NBM revisions of 1°F, the market moved 0.011°F in the 45 minutes before the posting and 0.007°F afterward, together ~2% of the revision; no jump at publication (Chicago example) — partially verified (single search summary; a second search could not confirm the 45-minute detail, so treat the window length as uncertain) — [arXiv HTML](https://arxiv.org/html/2609.23969).
- "The NBM travels toward the market about four times as far as the market travels toward the NBM" between postings; author's reading: the forecast slowly publishes information the market already had — partially verified — [arXiv PDF](https://arxiv.org/pdf/2609.23969); [nextpredict.io coverage](https://nextpredict.io/market-news/industry/study-kalshi-weather-markets-outperform-public-forecasts/).
- Last markets used 12 Aug 2026; afterwards Kalshi changed settlement source from NWS to The Weather Company; market's edge largest in high-forecast-error seasons — partially verified — [arXiv abs](https://arxiv.org/abs/2609.23969).
- Whether Crosier's "four times" is a regression slope ratio, a ratio of summed distances, or median — not found; and the word "convergence" was not found in his framing — partially verified absence — [search summary of arXiv abs](https://arxiv.org/abs/2609.23969).
- A separate 2026 paper reports short-horizon weather prices are, if anything, too extreme — partially verified — [arXiv:2602.19520](https://arxiv.org/pdf/2602.19520).

### Inferences
**Precise definition implementable from hourly mids and NBM bulletin times (our proposal; not Crosier's verified formula)**
Notation, per city c and target date d:
- m(t): market-implied point forecast at hour t (e.g. mean or median of the bracket distribution built from normalised YES mids; state which, and the bracket-edge convention). Use the last hourly mid strictly before a time when "before" is required.
- NBM postings j = 1..J for target date d at *availability* times tau_j (when the bulletin was publicly available, not the nominal cycle hour; availability lag must be measured or assumed and stated), with point forecast f_j of the daily max (°F).
- Gap after posting j-1: G_{j-1} = m(tau_{j-1}^+) - f_{j-1}, i.e. market minus NBM immediately after NBM posting j-1 (m at first hourly mark after tau_{j-1}).
- NBM revision: Delta f_j = f_j - f_{j-1}. Market move over the same interval: Delta m_j = m(tau_j^-) - m(tau_{j-1}^+).
1. **Fraction of gap closed (FGC)**, pooled: FGC_NBM = sum_j Delta f_j * sign(G_{j-1}) / sum_j |G_{j-1}|; FGC_MKT = - sum_j Delta m_j * sign(G_{j-1}) / sum_j |G_{j-1}| (positive = moves toward the other). Crosier-comparable ratio R = FGC_NBM / FGC_MKT (Crosier reports ~4).
2. **Gap-closing regressions** (error-correction form): Delta f_j = a_F + beta_F G_{j-1} + e_j and Delta m_j = a_M - beta_M G_{j-1} + u_j; beta_F, beta_M in [0,1] are the fractions closed per interval; report beta_F/beta_M and beta_F/(beta_F+beta_M) (a Gonzalo-Granger-style "market share of price discovery"). Optionally add lagged Delta m, Delta f terms (VECM/Granger-causality: test whether lagged gap/market moves predict Delta f, and vice versa).
3. **Event-window response ratio** (Crosier-style jump test): rho_pre = Delta m over [tau_j - 1h, tau_j) / Delta f_j and rho_post = Delta m over [tau_j, tau_j + 1h] / Delta f_j, estimated as slopes of window market moves on Delta f_j (hourly data forces 1-hour windows; Crosier apparently used 45 min with finer data). Small rho_post ≈ no reaction to the posting.
- Inference: cluster SEs by target date (all cities share weather regimes) or use a block bootstrap over dates; exclude intervals where m is stale (no quotes/wide spreads), and the final hours after the high is effectively observed. Use signed winsorisation for outliers. A placebo using pseudo-posting times (e.g. mid-interval) guards against mechanical drift.
- Mincer-Zarnowitz/Nordhaus-style efficiency tests (revisions predictable from prior gap ⇒ NBM inefficient relative to market) are the standard forecast-revision literature analogue — background knowledge, unverified here.

### Gaps
- Crosier's exact estimator, window lengths, which NBM product/cycle times and availability lags he used, and how he formed the point forecast from brackets — not retrievable (arxiv.org blocked); search summaries only.
- NBM text-bulletin publication lags and cadence not researched here (unverified).

## (c) CC BY 4.0 on arXiv: what it entails, journal compatibility, PDF licence statement, third-party material

### Takeaway
The licence chosen on arXiv is irrevocable for that version (later versions may carry a different licence). CC BY 4.0 on the preprint is compatible with later submission to Elsevier and Wiley journals per their policies; the one known friction is Elsevier's requirement that an *accepted manuscript* posted to arXiv carry CC BY-NC-ND, which must then be done as a new arXiv version (v1 stays CC BY). The PDF should carry a plain notice such as "© 2026 [Author]. This work is licensed under a Creative Commons Attribution 4.0 International License (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/". Third-party figures must be either the author's own, or reusable under compatible terms with their own credit/licence line.

### Cited Findings
- arXiv help: the licence chosen is irrevocable and cannot be changed; applies to each version — partially verified (search summary; page blocked) — [arXiv licence help](https://info.arxiv.org/help/license/).
- arXiv blog (2020): licence irrevocable, "but different versions of the same work can have different licenses" — partially verified — [arXiv blog, 9 Nov 2020](https://blog.arxiv.org/2020/11/09/arxiv-authors-now-have-a-new-license-option).
- Submission agreement: licence granted upon submission is irrevocable; arXiv separately receives a non-exclusive, perpetual, irrevocable, royalty-free licence to distribute — partially verified — [arXiv submission agreement](https://info.arxiv.org/help/policies/submission_agreement.html).
- CC licences cannot be revoked for those who already received the work; the holder can license future versions differently — partially verified — [Scholarly Kitchen 2022](https://scholarlykitchen.sspnet.org/2022/05/11/q-can-you-revoke-a-creative-commons-license-a-no-er-sort-of-maybe/).
- Elsevier: an electronic preprint is not prior publication; authors can share their preprint anywhere at any time; arXiv/RePEc preprints may be updated with the accepted manuscript "with CC BY-NC-ND" and a DOI link; Cell Press, The Lancet and some society titles differ — partially verified — [Elsevier hosting policy](https://www.elsevier.com/about/policies-and-standards/hosting); [Elsevier sharing FAQ](https://www.elsevier.com/about/policies/sharing/policy-faq).
- Wiley: journals should allow submission of manuscripts already on preprint servers; authors retain copyright when posting preprints; preprints under CC BY/NC/NC-ND accepted and can still be published under a CTA or ELA; individual journals may set own rules — partially verified — [Wiley preprints policy](https://authors.wiley.com/author-resources/Journal-Authors/open-access/preprints-policy.html). A Wikipedia table saying Wiley requires permission conflicts and appears outdated — [Wikipedia: copyright policies of academic publishers](https://en.wikipedia.org/wiki/Copyright_policies_of_academic_publishers).
- INFORMS: posted author accepted manuscripts must include a DOI link to the version of record; authors may not post the final VoR except under INFORMS Open Option; check journal-specific policies. No explicit statement on pre-submission arXiv posting was found — partially verified — [INFORMS Author Posting & Sharing](https://pubsonline.informs.org/authorportal/author-posting-and-sharing); [INFORMS Rights & Permissions](https://pubsonline.informs.org/authorportal/rights-permissions).
- CC marking: licence sentence "This work is licensed under a Creative Commons Attribution 4.0 International License" with link to the deed https://creativecommons.org/licenses/by/4.0/; CC's 4.0 plaintext example pairs a "(c) [year] by [author]" line, the licence sentence and the deed URL; CC recommends attribution with TASL (Title, Author, Source, Licence); offline/print marking has no live link so the URL should be printed — partially verified — [CC wiki: Marking works](https://wiki.creativecommons.org/Marking_works); [CC: plaintext versions of 4.0 licences](https://creativecommons.org/2014/01/07/plaintext-versions-of-creative-commons-4-0-licenses/); [CC: Recommended practices for attribution](https://wiki.creativecommons.org/Best_practices_for_attribution); [uOttawa attribution guide](https://uottawa.ca/library/copyright/what-is-copyright/how-attribute-creative-commons-licensed-content-best-practices).
- CC also has 4.1 licence pages in search results — check which version is current before writing "4.0"; arXiv's option is CC BY 4.0 — partially verified — [creativecommons.org by 4.1](https://creativecommons.org/by/licenses/4.1/).
- CC BY 4.0 legal code exists at creativecommons.org/licenses/by/4.0/legalcode — partially verified — [CC BY 4.0 legal code](https://creativecommons.org/licenses/by/4.0//legalcode).

### Inferences
- Recommended PDF footer/title-page note (print-safe, includes URL): "© 2026 [Author name]. This work is licensed under a Creative Commons Attribution 4.0 International License (CC BY 4.0). To view a copy, visit https://creativecommons.org/licenses/by/4.0/." The short form "© 2026 Author · CC BY 4.0" is acceptable as a compact label but is weaker in print because it omits the licence URL; showing the URL is recommended. The copyright line and the CC licence are compatible (the author keeps copyright and licenses it).
- The arXiv listing shows the licence chosen in the submission form; the PDF note should match it exactly.
- Third-party material: CC BY 4.0 licenses only what the author owns. Figures built from public NWS/NOAA data (US government works, generally public domain — background knowledge, unverified) or Kalshi data plotted by the author are the author's own figures; but a reproduced third-party figure, logo or map tile needs permission or a compatible licence and an explicit caption note ("Reproduced from X under CC BY 4.0" or "© X, used with permission; excluded from this article's CC BY licence"). Data terms of use (e.g. Kalshi API terms) govern redistribution of raw data, separate from the paper's licence — check before releasing data files.
- Journal path: Elsevier/Wiley allow it; for the Elsevier AAM step post v2 with CC BY-NC-ND (v1 remains CC BY forever). For INFORMS journals, check the specific journal's author guidelines; no INFORMS barrier was found but none was confirmed either. Note that some journals reject papers already "widely disseminated" — always check the target journal's page (and Sherpa Romeo).

### Gaps
- Could not read the arXiv licence page itself, or CC's "Marking works" page, verbatim.
- INFORMS pre-submission preprint rule for Management Science/Operations Research/IJOC not confirmed.

## (d) 2025-2026 arXiv submission-rule changes relevant to an independent author (endorsement, ORCID, q-fin.TR + stat.AP)

### Takeaway
Since 21 Jan 2026, an institutional email alone no longer earns endorsement: a new submitter needs an endorsement from an established author in the domain, or institutional email plus prior accepted authorship in that domain; arXiv staff will not endorse or waive. From 1 Oct 2026 each submitter is limited to two new submissions per calendar month (three active), counting rejections. An independent author should secure a q-fin endorser in advance; cross-listing to stat.AP does not need separate endorsement under general arXiv practice (unverified).

### Cited Findings
- arXiv blog 21 Jan 2026 "Attention Authors: updated endorsement policy": institutional email no longer accepted as sole qualifier; two-path system; staff cannot waive or personally endorse — partially verified — [arXiv blog](https://blog.arxiv.org/2026/01/21/attention-authors-updated-endorsement-policy/).
- Rollout began in Mathematics (Dec 2025) then extended to all categories (Jan 2026); a returning author submitting to a new subject area is treated as first-time there — partially verified (secondary) — [CASRAI](https://casrai.org/news/arxiv-2026-endorsement-english-ai-policy-changes); [Papex guide](https://papex.org/blog/how-to-get-arxiv-endorsement).
- HAL's trusted channel to arXiv is unaffected (transfer without endorsement, not guaranteed acceptance) — partially verified — [CCSD/HAL, Mar 2026](https://www.ccsd.cnrs.fr/en/2026/03/do-arxiv-s-rule-changes-have-an-impact-on-hal/).
- From 1 Oct 2026: max two new submissions per calendar month per submitter, max three active; rejected ones count, deleting before announcement restores the slot; counts against the submitting account; described as temporary; motivated by record 40,363 submissions in September — partially verified (secondary; arXiv's own post not fetched) — [Terence Tao blog, 1 Oct 2026](https://terrytao.wordpress.com/2026/10/01/arxiv-updates-its-rate-limiting-policy/); [Research Information](https://www.researchinformation.info/news/arxiv-imposes-submission-limits-amid-surge-in-ai-generated-papers/).
- Science reports arXiv clamping down on low-quality/AI-generated submissions in 2026 — partially verified (headline only) — [Science](https://doi.org/10.1126/science.z66g9k7).
- ORCID: no source found linking ORCID to endorsement or making it mandatory — [search results above](https://blog.arxiv.org/2026/01/21/).

### Inferences
- Primary category q-fin.TR with cross-list stat.AP is a plausible pairing; endorsement is required for the primary category's domain (q-fin); moderators may reclassify. Adding an ORCID to the arXiv profile is good practice but not shown to be required.
- Given the two-per-month cap and that rejections count, submit once with final metadata (licence, categories, abstract), and do not resubmit hastily after a hold.

### Gaps
- Whether cross-listing to stat.AP needs separate endorsement in 2026, and any q-fin-specific moderation rules: not found.
- ORCID requirement status: not found.
- arXiv's own 1 Oct 2026 announcement not read directly.
