# Evaluation and Backtest Methods: comparing/combining forecasts and honest strategy backtests (as of November 2026)

**READ FIRST: verification status of everything below.**
In this session the fetch tool and direct HTTP (Crossref, doi.org, arXiv, publisher sites) were blocked by the sandbox network policy; only web *search* worked. Consequently **no paper's full text was opened**. Every entry carries one of these tags:

- **[V]** = bibliographic details (authors, year, title, journal, volume/pages and usually DOI) confirmed this session from search results pointing at an index or publisher record (EconPapers/IDEAS, Project Euclid, Econometric Society, risk.net, SSRN, PNAS, etc.). The linked URL is the record that surfaced.
- **[P]** = partially confirmed this session (existence, authors and title confirmed; some of volume/pages/DOI are from the researcher's memory).
- **[U]** = UNVERIFIED this session. Citation details are from the researcher's memory of the literature; DOIs given are recalled, not resolved. Check before putting in a bibliography.
- **Formulas and method statements** throughout are the standard textbook statements recalled by the researcher. Where a search snippet confirmed the content it is said so; otherwise treat each formula as "to be checked against the original" (flagged **[formula: recalled]**). None was copied from an opened full text.

Type tags: **[PR]** peer-reviewed journal article; **[WP]** working paper / preprint; **[BK]** book or handbook chapter.

---

## 1. Tests of equal predictive accuracy (DM, HLN, GW, Diebold 2015; HAC choices; nested/estimated models)

### Takeaway
The Diebold-Mariano (DM) test with the Harvey-Leybourne-Newbold small-sample correction is the default for comparing two given forecast *series* (e.g. model probability vs market price) under any loss, including proper scores; it needs only covariance-stationarity of the loss differential. Use Giacomini-White when forecasts come from estimated models with rolling windows or when the question is conditional ("when is the model better than the market?"), and Clark-West only when one forecast is from a model nested in the other; a market price is not a nested estimated model, so the DM/GW setting applies.

### Cited Findings

**Diebold & Mariano (1995) [PR] [V]**
- Diebold, F.X. and Mariano, R.S. (1995). "Comparing Predictive Accuracy." *Journal of Business & Economic Statistics* 13(3): 253-263. DOI 10.1080/07350015.1995.10524599. Working-paper version NBER Technical WP 169 (1994); reprinted JBES 20(1): 134-144 (2002). — [EconPapers record](https://econpapers.repec.org/RePEc:bes:jnlbes:v:13:y:1995:i:3:p:253-63)
- Abstract-level content confirmed by search: tests of the null of no difference in accuracy of two competing forecasts; loss need not be quadratic or symmetric; errors may be non-Gaussian, non-zero-mean, serially and contemporaneously correlated; asymptotic and exact finite-sample tests proposed. — [EconPapers record](https://econpapers.repec.org/RePEc:bes:jnlbes:v:13:y:1995:i:3:p:253-63)
- Method **[formula: recalled]**: loss differential d_t = L(e_{1t}) − L(e_{2t}), t = 1..T; H0: E[d_t] = 0. DM = d̄ / sqrt(V̂(d̄)), with V̂(d̄) = (1/T)[γ̂_0 + 2 Σ_{k=1}^{h−1} γ̂_k] (rectangular/truncated kernel at lag h−1, motivated by optimal h-step errors being MA(h−1)); DM → N(0,1). Exact finite-sample alternatives in the paper: sign test and Wilcoxon signed-rank test on d_t.
- Assumption: d_t covariance stationary with short memory. Pitfalls: (i) over-sized in small samples and for h > 1; (ii) the rectangular kernel is not guaranteed positive, so V̂ can be negative; (iii) not valid as-is for nested *models* with estimated parameters (degenerate limiting variance under the null).

**Harvey, Leybourne & Newbold (1997) [PR] [V]**
- Harvey, D.I., Leybourne, S.J. and Newbold, P. (1997). "Testing the equality of prediction mean squared errors." *International Journal of Forecasting* 13(2): 281-291. DOI 10.1016/S0169-2070(96)00719-4. — [IDEAS record](https://ideas.repec.org/a/eee/intfor/v13y1997i2p281-291.html)
- Abstract-level content confirmed: analyses two tests and modifications designed to circumvent shortcomings, recommends one approach for practice; keywords include non-normality and correlated forecast errors. — [EconPapers record](https://econpapers.repec.org/RePEc:eee:intfor:v:13:y:1997:i:2:p:281-291)
- Method **[formula: recalled]**: DM* = DM × sqrt{[T + 1 − 2h + h(h−1)/T] / T}, compared with Student-t critical values with T−1 degrees of freedom rather than N(0,1). For h = 1 the factor is sqrt((T−1)/T).
- Pitfall: still uses the truncated kernel; for long horizons relative to T the variance estimate can be negative (see Harvey, Leybourne & Whitehouse 2017 below).

**Giacomini & White (2006) [PR] [V]**
- Giacomini, R. and White, H. (2006). "Tests of Conditional Predictive Ability." *Econometrica* 74(6): 1545-1578. DOI 10.1111/j.1468-0262.2006.00718.x. — [Econometric Society record](https://econometricsociety.org/publications/econometrica/2006/11/01/tests-conditional-predictive-ability)
- Confirmed from the abstract: proposes out-of-sample tests of conditional predictive ability in an environment where the finite-sample properties of the estimators on which forecasts depend are preserved asymptotically; delivers both a test of equal *conditional* and of equal *unconditional* predictive ability. — [Econometric Society record](https://econometricsociety.org/publications/econometrica/2006/11/01/tests-conditional-predictive-ability)
- Method **[formula: recalled]**: H0: E[ΔL_{t+h} | G_t] = 0. Choose a q-vector of G_t-measurable instruments h_t (e.g. constant, lagged ΔL, a regime indicator such as time-to-settlement or forecast spread). Z_t = h_t ΔL_{t+h}; statistic T_n = n Z̄' Ω̂^{-1} Z̄ → χ²_q. For h = 1, T_n = n·R² (uncentered) from regressing ΔL_{t+1} on h_t. With h_t = 1 it is the unconditional test, numerically a DM test but with a different null: it compares forecasting *methods* (model + estimation window + estimator), not population models.
- Assumptions: estimation window must be bounded (rolling or fixed scheme; an expanding window is excluded); data may be heterogeneous/mixing. Advantage: valid for nested and non-nested models alike. Pitfall: power depends on the instrument choice; choosing instruments after looking at results is a specification search.

**Diebold (2015) [PR] [V; page range recalled]**
- Diebold, F.X. (2015). "Comparing Predictive Accuracy, Twenty Years Later: A Personal Perspective on the Use and Abuse of Diebold-Mariano Tests." *Journal of Business & Economic Statistics* 33(1): 1-9 (page range from memory; IDEAS lists first page 1). DOI 10.1080/07350015.2014.983236. NBER WP 18391 (2012). — [NBER WP page](https://nber.org/papers/w18391); [IDEAS record](https://ideas.repec.org/a/taf/jnlbes/v33y2015i1p1-1.html)
- Confirmed from the abstract: the DM test was intended for comparing *forecasts*, not *models*; for model comparison, simpler and more compelling full-sample procedures exist. — [NBER WP page](https://nber.org/papers/w18391)
- Recalled content: "Assumption DM" is placed directly on the loss differential (covariance stationarity), so DM is valid whenever that holds, regardless of how forecasts were produced; pseudo-out-of-sample model comparison is costly in power and does not by itself protect against data mining.

**West (1996) [PR] [U]**
- West, K.D. (1996). "Asymptotic Inference about Predictive Ability." *Econometrica* 64(5): 1067-1084. DOI 10.2307/2171956 (recalled). — [doi link, unresolved](https://doi.org/10.2307/2171956)
- Recalled content: derives the asymptotic distribution of out-of-sample average loss when forecasts depend on estimated parameters; parameter-estimation error adds a variance term that vanishes when P/R → 0 or (for MSE loss with OLS-estimated models) when the loss gradient has zero expectation. Requires non-nested models.

**Clark & McCracken (2001) [PR] [P]; Clark & West (2007) [PR] [P]**
- Clark, T.E. and McCracken, M.W. (2001). "Tests of equal forecast accuracy and encompassing for nested models." *Journal of Econometrics* 105(1): 85-110. DOI 10.1016/S0304-4076(01)00071-9 (volume/pages/DOI recalled; existence, title and content confirmed). — [EconPapers working-paper record](https://econpapers.repec.org/paper/scescecf9/1241.htm)
- Confirmed content: tests of equal accuracy and encompassing for nested models have non-standard limiting distributions; the paper's encompassing test (ENC-NEW) is the most powerful of the post-sample tests considered. — [EconPapers working-paper record](https://econpapers.repec.org/paper/scescecf9/1241.htm)
- Clark, T.E. and West, K.D. (2007). "Approximately normal tests for equal predictive accuracy in nested models." *Journal of Econometrics* 138(1): 291-311. DOI 10.1016/j.jeconom.2006.05.023 (DOI confirmed; volume/pages recalled). NBER Technical WP 326. — [NBER t0326](https://www.nber.org/papers/t0326)
- Confirmed content: the MSPE-adjusted statistic is not asymptotically normal under the authors' preferred conditions, but standard normal critical values give approximately correct size. — [NBER t0326](https://www.nber.org/papers/t0326)
- Method **[formula: recalled]**: with parsimonious model 1 nested in model 2, f_{t+h} = (y − ŷ_1)² − [(y − ŷ_2)² − (ŷ_1 − ŷ_2)²]. Regress f on a constant; reject (one-sided) if t > 1.282 (10%) or 1.645 (5%). The adjustment term removes the noise that estimating the larger model's superfluous parameters adds to its MSPE under the null.
- Pitfall: the null is equal *population* accuracy; rejecting does not mean the larger model forecasts better in finite samples. Squared-error loss only.

**Clark & McCracken (2013) [BK] [U]**
- Clark, T.E. and McCracken, M.W. (2013). "Advances in Forecast Evaluation." In Elliott, G. and Timmermann, A. (eds.), *Handbook of Economic Forecasting*, Vol. 2B, ch. 20, pp. 1107-1201. Elsevier. DOI 10.1016/B978-0-444-62731-5.00020-8 (recalled). — [doi link, unresolved](https://doi.org/10.1016/B978-0-444-62731-5.00020-8)

**HAC / long-run variance choices**
- Newey, W.K. and West, K.D. (1987). "A Simple, Positive Semi-Definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix." *Econometrica* 55(3): 703-708. DOI 10.2307/1913610. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.2307/1913610). **[formula: recalled]** Ω̂ = γ̂_0 + 2 Σ_{j=1}^{m} [1 − j/(m+1)] γ̂_j (Bartlett kernel), positive semi-definite by construction.
- Andrews, D.W.K. (1991). "Heteroskedasticity and Autocorrelation Consistent Covariance Matrix Estimation." *Econometrica* 59(3): 817-858. DOI 10.2307/2938229. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.2307/2938229). Data-dependent bandwidth; quadratic-spectral kernel optimal in an MSE sense.
- Kiefer, N.M. and Vogelsang, T.J. (2005). "A New Asymptotic Theory for Heteroskedasticity-Autocorrelation Robust Tests." *Econometric Theory* 21(6): 1130-1164. DOI 10.1017/S0266466605050565. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1017/S0266466605050565). Fixed-b asymptotics: bandwidth a fixed fraction of T, non-standard critical values, better size.
- Lazarus, E., Lewis, D.J., Stock, J.H. and Watson, M.W. (2018). "HAR Inference: Recommendations for Practice." *JBES* 36(4): 541-559. DOI 10.1080/07350015.2018.1506926. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1080/07350015.2018.1506926). Recalled recommendation: larger truncation than textbook rules (Newey-West with S ≈ 1.3·T^{1/2}, or the equal-weighted-cosine estimator with ν ≈ 0.4·T^{2/3}) with fixed-b critical values.
- Harvey, D.I., Leybourne, S.J. and Whitehouse, E.J. (2017). "Forecast evaluation tests and negative long-run variance estimates in small samples." *International Journal of Forecasting* 33(4): 833-847. DOI 10.1016/j.ijforecast.2017.05.001. **[PR] [P]** (existence confirmed via a Nottingham repository copy that describes HLN 1997 as proposing two finite-sample modifications to the DM statistic; volume/pages recalled) — [Nottingham repository copy](https://nottingham-repository.worktribe.com/OutputFile/892033)
- Coroneo, L. and Iacone, F. (2020). "Comparing predictive accuracy in small samples using fixed-smoothing asymptotics." *Journal of Applied Econometrics* 35(4): 391-409. DOI 10.1002/jae.2756. **[PR] [P]** (a York discussion-paper version surfaced; journal details recalled) — [York DP 15/15](https://www.york.ac.uk/media/economics/documents/discussionpapers/2015/1515.pdf)

### Inferences
- For model-vs-market comparison, define d_t as the difference in a proper score (log, Brier or RPS) between the two probability forecasts for the same contract-day. Neither forecast is nested in the other and the market price involves no parameters estimated by the researcher, so DM (with HLN correction) on score differentials is appropriate; Clark-West is not needed unless the paper also compares nested variants of its own statistical model.
- If the statistical model is re-estimated on a rolling window, state the null in Giacomini-White terms (forecasting methods, including the estimation scheme). If an expanding window is used, GW's theory formally does not apply; DM under Diebold's "Assumption DM" is the fallback justification.
- Several contracts on the same day and city (mutually exclusive temperature brackets) produce cross-sectionally dependent score differentials. Aggregate to one score per event-day (e.g. the multi-category log score or RPS across brackets) before a time-series DM test, or use cluster/block resampling by date (Section 4).
- For daily one-step forecasts (h = 1) the DM statistic reduces to a t-test on d̄, but persistent weather regimes can still induce autocorrelation in d_t; report a Bartlett-kernel HAC with a pre-stated bandwidth plus a fixed-b or bootstrap robustness check.

### Gaps
- No full text was opened, so the exact form of the HLN correction, the GW statistic and the Clark-West adjustment were not checked against the originals this session (they are standard and widely reproduced, but verify before typesetting).
- Page range of Diebold (2015) and all details for West (1996), Newey-West (1987), Andrews (1991), Kiefer-Vogelsang (2005), Lazarus et al. (2018), Clark-McCracken (2013) are unverified this session.

---

## 2. Forecast encompassing and combination; log-odds pooling; application to market prices vs model forecasts

### Takeaway
Encompassing asks whether the model adds information beyond the market price (and vice versa); the workhorse is a regression of the outcome on both forecasts (Fair-Shiller), tested robustly as in Harvey-Leybourne-Newbold (1998). For probabilities, the regression should be in log-odds, and a linear pool of calibrated forecasts is necessarily under-confident, which motivates recalibrated pools (beta-transformed linear pool, logit/extremized pooling).

### Cited Findings

**Chong & Hendry (1986) [PR] [V]**
- Chong, Y.Y. and Hendry, D.F. (1986). "Econometric Evaluation of Linear Macro-Economic Models." *Review of Economic Studies* 53(4): 671-690. DOI 10.2307/2297611 (DOI recalled). — [IDEAS record](https://ideas.repec.org/a/oup/restud/v53y1986i4p671-690..html)
- Method **[formula: recalled]**: forecast-encompassing test; regress model 1's forecast error on model 2's forecast, e_{1t} = α f_{2t} + ε_t; α = 0 means model 1 encompasses model 2 (model 2 contains no information that would improve model 1's forecast).

**Fair & Shiller (1989, 1990) [PR] [V]**
- Fair, R.C. and Shiller, R.J. (1989). "The Informational Content of Ex Ante Forecasts." *Review of Economics and Statistics* 71(2): 325-331. (Some RePEc records misspell the title as "Informational Context".) — [IDEAS record](https://ideas.repec.org/a/tpr/restat/v71y1989i2p325-31.html); [author's page](https://fairmodel.econ.yale.edu/rayfair/pdf/1989A.HTM)
- Fair, R.C. and Shiller, R.J. (1990). "Comparing Information in Forecasts from Econometric Models." *American Economic Review* 80(3): 375-389. Working-paper title "Econometric Modeling as Information Aggregation" (NBER WP 2233). — [EconPapers record](https://econpapers.repec.org/RePEc:aea:aecrev:v:80:y:1990:i:3:p:375-89); [NBER w2233](https://www.nber.org/papers/w2233)
- Confirmed content: the method regresses actual values on the predictions of two models to assess the information each contains. — [EconPapers record](https://econpapers.repec.org/RePEc:aea:aecrev:v:80:y:1990:i:3:p:375-89)
- Method **[formula: recalled]**: y_t − y_{t−s} = α + β(ŷ_{1,t|t−s} − y_{t−s}) + γ(ŷ_{2,t|t−s} − y_{t−s}) + u_t. β ≠ 0, γ = 0: forecast 1 contains all the information in forecast 2 plus more; both non-zero: each has independent information; both zero: neither is informative. Errors are MA(s−1) for overlapping horizons, so HAC standard errors are required. No constraint β + γ = 1 and an intercept is allowed.

**Harvey, Leybourne & Newbold (1998) [PR] [V]**
- Harvey, D.S., Leybourne, S.J. and Newbold, P. (1998). "Tests for Forecast Encompassing." *Journal of Business & Economic Statistics* 16(2): 254-259. DOI 10.1080/07350015.1998.10524759 (DOI recalled). — [EconPapers record](https://econpapers.repec.org/RePEc:bes:jnlbes:v:16:y:1998:i:2:p:254-59)
- Confirmed content: the null distribution of the standard least-squares regression test for encompassing is not robust to non-normal forecast errors; robust alternatives are proposed. — [IDEAS record](https://ideas.repec.org/a/bes/jnlbes/v16y1998i2p254-59.html)
- Method **[formula: recalled]**: combined forecast f_c = (1 − λ) f_1 + λ f_2 implies e_{1t} = λ(e_{1t} − e_{2t}) + ε_t; H0: λ = 0 (forecast 1 encompasses 2). Robust test: apply the (HLN-modified) DM statistic to d_t = e_{1t}(e_{1t} − e_{2t}), one-sided, t_{T−1} critical values.

**Bates & Granger (1969) [PR] [P]**
- Bates, J.M. and Granger, C.W.J. (1969). "The Combination of Forecasts." *Operational Research Quarterly* 20(4): 451-468. DOI 10.1057/jors.1969.103. (Existence and seminal role confirmed via survey citations; the search did not return a record confirming volume/pages/DOI, which are from memory.) — [Wang et al. survey, arXiv 2205.04216](https://arxiv.org/pdf/2205.04216)
- Method **[formula: recalled]**: for two unbiased forecasts with error variances σ_1², σ_2² and correlation ρ, combined f_c = w f_1 + (1 − w) f_2 with variance-minimising w* = (σ_2² − ρσ_1σ_2)/(σ_1² + σ_2² − 2ρσ_1σ_2); combined error variance ≤ min(σ_1², σ_2²). Practical variants weight inversely to recent MSE ignoring ρ.

**Granger & Ramanathan (1984) [PR] [U]**
- Granger, C.W.J. and Ramanathan, R. (1984). "Improved methods of combining forecasts." *Journal of Forecasting* 3(2): 197-204. DOI 10.1002/for.3980030207. — [doi link, unresolved](https://doi.org/10.1002/for.3980030207). Recalled: regress outcome on forecasts with intercept and unconstrained weights; nests the Bates-Granger combination and corrects bias.

**Timmermann (2006) [BK] [V]**
- Timmermann, A. (2006). "Forecast Combinations." In Elliott, G., Granger, C.W.J. and Timmermann, A. (eds.), *Handbook of Economic Forecasting*, Vol. 1, ch. 4, pp. 135-196. Elsevier. DOI 10.1016/S1574-0706(05)01004-9 (DOI recalled). — [EconPapers record](https://econpapers.repec.org/RePEc:eee:ecofch:1-04)
- Recalled content: reasons to combine (diversification across information sets, robustness to structural breaks and misspecification); estimation error in weights explains why equal weights are hard to beat (the "forecast combination puzzle"); shrinkage toward equal weights; time-varying weights.

**Combination puzzle and recent survey**
- Stock, J.H. and Watson, M.W. (2004). "Combination forecasts of output growth in a seven-country data set." *Journal of Forecasting* 23(6): 405-430. DOI 10.1002/for.928. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1002/for.928)
- Smith, J. and Wallis, K.F. (2009). "A Simple Explanation of the Forecast Combination Puzzle." *Oxford Bulletin of Economics and Statistics* 71(3): 331-355. DOI 10.1111/j.1468-0084.2008.00541.x. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1111/j.1468-0084.2008.00541.x)
- Claeskens, G., Magnus, J.R., Vasnev, A.L. and Wang, W. (2016). "The forecast combination puzzle: A simple theoretical explanation." *International Journal of Forecasting* 32(3): 754-762. DOI 10.1016/j.ijforecast.2015.12.005. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.ijforecast.2015.12.005)
- Wang, X., Hyndman, R.J., Li, F. and Kang, Y. (2023). "Forecast combinations: An over 50-year review." *International Journal of Forecasting* 39(4): 1518-1547. DOI 10.1016/j.ijforecast.2022.11.005. **[PR] [P]** (arXiv version surfaced; journal details recalled) — [arXiv 2205.04216](https://arxiv.org/pdf/2205.04216)

**Pooling probability forecasts**
- Ranjan, R. and Gneiting, T. (2010). "Combining probability forecasts." *Journal of the Royal Statistical Society: Series B* 72(1): 71-91. DOI 10.1111/j.1467-9868.2009.00726.x. **[PR] [V]** — [EconPapers record](https://econpapers.repec.org/RePEc:bla:jorssb:v:72:y:2010:i:1:p:71-91)
  - Confirmed content: linear pooling of probability forecasts generally needs recalibration even when the components are calibrated; proposes the beta-transformed linear opinion pool (BLP), which composes a beta transform with the traditional linear pool, for calibrated or uncalibrated sources. — [EconPapers record](https://econpapers.repec.org/RePEc:bla:jorssb:v:72:y:2010:i:1:p:71-91)
  - Method **[formula: recalled]**: p_BLP = H_{α,β}(Σ_i w_i p_i), with H_{α,β} the Beta(α, β) CDF, w_i ≥ 0, Σ w_i = 1; α = β = 1 recovers the linear pool; α = β > 1 sharpens (pushes away from 0.5). Parameters by maximum likelihood (equivalently, minimising the log score) on a training sample. Core theorem: a non-trivial linear pool of calibrated forecasts is uncalibrated and under-dispersed.
  - Pitfall: 3+ parameters fit on a training set; needs out-of-sample estimation to avoid optimistic combination scores.
- Gneiting, T. and Ranjan, R. (2013). "Combining predictive distributions." *Electronic Journal of Statistics* 7: 1747-1782. DOI 10.1214/13-EJS823. **[PR] [P]** (Project Euclid record with this DOI surfaced; page range recalled) — [Project Euclid](https://projecteuclid.org/journals/electronic-journal-of-statistics/volume-7/issue-none/Combining-predictive-distributions/10.1214/13-EJS823.full). Extends the result to full predictive distributions (spread-adjusted and beta-transformed linear pools).
- Satopää, V.A., Baron, J., Foster, D.P., Mellers, B.A., Tetlock, P.E. and Ungar, L.H. (2014). "Combining multiple probability predictions using a simple logit model." *International Journal of Forecasting* 30(2): 344-356. DOI 10.1016/j.ijforecast.2013.09.009. **[PR] [V]** — [IDEAS record](https://ideas.repec.org/a/eee/intfor/v30y2014i2p344-356.html)
  - Confirmed content: a simple model of how experts form probabilities yields a likelihood-based aggregator with a simple analytical form depending on a single interpretable parameter. — [IDEAS record](https://ideas.repec.org/a/eee/intfor/v30y2014i2p344-356.html)
  - Method **[formula: recalled]**: p̂ = G^a / (1 + G^a), where G = Π_i [p_i/(1 − p_i)]^{1/N} is the geometric mean of odds, i.e. logit(p̂) = a · mean_i logit(p_i). a = 1 is plain log-odds averaging; a > 1 "extremizes".
  - Pitfalls: probabilities of exactly 0 or 1 must be clipped; a is context-specific (depends on information overlap among forecasters) and should be estimated out of sample.
- Baron, J., Mellers, B.A., Tetlock, P.E., Stone, E. and Ungar, L.H. (2014). "Two Reasons to Make Aggregated Probability Forecasts More Extreme." *Decision Analysis* 11(2): 133-145. DOI 10.1287/deca.2014.0293. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1287/deca.2014.0293)
- Genest, C. and Zidek, J.V. (1986). "Combining Probability Distributions: A Critique and an Annotated Bibliography." *Statistical Science* 1(1): 114-135. DOI 10.1214/ss/1177013825. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1214/ss/1177013825). Classical reference for linear vs logarithmic opinion pools.

**Encompassing/combination applied to market prices vs models**
- Sethi, R., Seager, J., Cai, E., Benjamin, D.M. and Morstatter, F. (2021). "Models, Markets, and the Forecasting of Elections." arXiv:2102.04936 (v4 May 2021). **[WP] [V]** — [arXiv abstract](https://arxiv.org/abs/2102.04936). Confirmed content: compares a statistical model (polls + fundamentals) with PredictIt prices for 2020 battleground states using daily data over seven months; market better months out, model better near the election; a simple average of the two beat either; proposes a *profitability test* in which the model is represented by a virtual trader with a budget, risk preferences and beliefs inherited from the model. A later version "Models, Markets, and Prediction Performance" (adds O. Bobrownicki; SSRN, dated December 2025) is reported by a search snippet but was not opened. — [ISI publication page](https://www.isi.edu/results/publications/16461/models-markets-and-prediction-performance)
- Atanasov, P., Rescober, P., Stone, E., Swift, S.A., Servan-Schreiber, E., Tetlock, P., Ungar, L. and Mellers, B. (2017). "Distilling the Wisdom of Crowds: Prediction Markets vs. Prediction Polls." *Management Science* 63(3): 691-706. DOI 10.1287/mnsc.2015.2374. **[PR] [P]** (DOI and title confirmed; author list, volume/pages recalled) — [INFORMS](https://pubsonline.informs.org/stoken/default+domain/EC-crowds/full/10.1287/mnsc.2015.2374). Confirmed content from snippet: market prices beat the simple mean of poll forecasts, but statistically aggregated (weighted, recalibrated/extremized) team prediction polls beat the market.
- Bürgi, C., Deng, W. and Whelan, K. (2025). "Makers and Takers: The Economics of the Kalshi Prediction Market." UCD Centre for Economic Research WP25/19 (July 2025); CESifo WP 12122; CEPR DP 20631 (Sept 2025). **[WP] [V]** — [UCD WP](https://www.ucd.ie/economics/t4media/WP2025_19.pdf); [EconPapers CEPR record](https://econpapers.repec.org/RePEc:cpr:ceprdp:20631). Confirmed content (abstract/VoxEU): Kalshi prices are informative and become more accurate approaching close; favourite-longshot bias (cheap contracts win less often than needed to break even); makers earn higher returns than takers; VoxEU column reports takers lose about 32% on average and makers about 10%, while the working paper headline is an average return of about −22% after fees across contracts. — [VoxEU column](https://cepr.org/index%2ephp/voxeu/columns/economics-kalshi-prediction-market)
- Further standard references on markets vs model/poll forecasts, all **[U]** this session: Leigh, A. and Wolfers, J. (2006), "Competing Approaches to Forecasting Elections: Economic Models, Opinion Polling and Prediction Markets", *Economic Record* 82(258): 325-340; Erikson, R.S. and Wlezien, C. (2008), "Are Political Markets Really Superior to Polls as Election Predictors?", *Public Opinion Quarterly* 72(2): 190-215, DOI 10.1093/poq/nfn010; Berg, J.E., Nelson, F.D. and Rietz, T.A. (2008), "Prediction market accuracy in the long run", *International Journal of Forecasting* 24(2): 285-300, DOI 10.1016/j.ijforecast.2008.03.007; Rothschild, D. (2009), "Forecasting Elections: Comparing Prediction Markets, Polls, and Their Biases", *Public Opinion Quarterly* 73(5): 895-916, DOI 10.1093/poq/nfp082; Franck, E., Verbeek, E. and Nüesch, S. (2010), "Prediction accuracy of different market structures - bookmakers versus a betting exchange", *International Journal of Forecasting* 26(3): 448-459, DOI 10.1016/j.ijforecast.2010.01.004; Snowberg, E., Wolfers, J. and Zitzewitz, E. (2013), "Prediction Markets for Economic Forecasting", *Handbook of Economic Forecasting* Vol. 2A, ch. 11, pp. 657-687, DOI 10.1016/B978-0-444-53683-9.00011-6; Wolfers, J. and Zitzewitz, E. (2004), "Prediction Markets", *Journal of Economic Perspectives* 18(2): 107-126, DOI 10.1257/0895330041371321; Manski, C.F. (2006), "Interpreting the predictions of prediction markets", *Economics Letters* 91(3): 425-429, DOI 10.1016/j.econlet.2006.01.004; Page, L. and Clemen, R.T. (2013), "Do Prediction Markets Produce Well-Calibrated Probability Forecasts?", *Economic Journal* 123(568): 491-513, DOI 10.1111/j.1468-0297.2012.02561.x. — [doi link for Snowberg et al., unresolved](https://doi.org/10.1016/B978-0-444-53683-9.00011-6)

### Inferences
- A probability-scale encompassing regression suitable for model vs market: logit P(Y_t = 1) = a + b_M·logit(p_model,t) + b_K·logit(p_market,t). b_M = 0 means the market encompasses the model; b_K = 0 the reverse; (a, b_M, b_K) = (0, 0, 1) means the market is calibrated and sufficient. This is the Fair-Shiller design with a logit link (and equals a weighted log-odds pool with recalibration, cf. Satopää et al.). Standard errors must be clustered by event-day (Section 4) because brackets of one event are mutually exclusive.
- Because a linear pool of calibrated forecasts is under-confident (Ranjan-Gneiting), "average of model and market" results such as Sethi et al. are a lower bound on what a recalibrated pool can do; the paper should fit pool parameters on a training window only and score the pool out of sample.
- Market prices are not probabilities one-for-one: favourite-longshot bias and fees (Bürgi-Deng-Whelan) and heterogeneous-belief effects (Manski; Wolfers-Zitzewitz) mean the "market forecast" should be defined explicitly (mid, last trade, or de-biased price) and the choice pre-specified.
- Significant b_M in an encompassing regression is necessary but not sufficient for tradability: the profitability test of Sethi et al. and the cost-inclusive backtest (Sections 5, 9) are the complementary economic criteria.

### Gaps
- I found no peer-reviewed paper that applies a formal Chong-Hendry/Fair-Shiller/HLN encompassing test specifically to Kalshi (or weather-contract) prices vs a statistical weather model; the search surfaced only the election literature and the Kalshi microstructure working paper.
- Citation details for the election/sports market-vs-model literature listed as [U] were not checked this session.

---

## 3. Proper scoring rules for multi-category and ordered outcomes; calibration tests; reliability-diagram uncertainty

### Takeaway
Temperature-bracket markets are ordered multi-category forecasts: report the logarithmic score (local, strictly proper, heavily penalises zero probabilities) alongside the ranked probability score (strictly proper, distance-sensitive), with the Brier score and its Murphy (1973) reliability-resolution-uncertainty decomposition for the binary per-contract view. Reliability diagrams need explicit sampling uncertainty (consistency bars or the isotonic CORP approach), and the binned decomposition is biased in small samples.

### Cited Findings

**Brier (1950) [PR] [U]**
- Brier, G.W. (1950). "Verification of forecasts expressed in terms of probability." *Monthly Weather Review* 78(1): 1-3. DOI 10.1175/1520-0493(1950)078<0001:VOFEIT>2.0.CO;2. — [doi link, unresolved](https://doi.org/10.1175/1520-0493(1950)078%3C0001:VOFEIT%3E2.0.CO;2)
- **[formula: recalled]** Original multi-category form: BS = (1/N) Σ_t Σ_{k=1}^{K} (p_{tk} − o_{tk})², range [0, 2]; the binary "half-Brier" BS = (1/N) Σ_t (p_t − o_t)² has range [0, 1]. State which convention is used.

**Good (1952) [PR] [U]** (logarithmic score)
- Good, I.J. (1952). "Rational Decisions." *Journal of the Royal Statistical Society: Series B* 14(1): 107-114. — [doi link, unresolved](https://doi.org/10.1111/j.2517-6161.1952.tb00104.x)
- **[formula: recalled]** LS = −log p_{t,k*}, where k* is the realised category. The only proper scoring rule that is *local* (depends only on the probability assigned to the realised outcome). Infinite if p = 0 on the realised outcome, so forecasts/prices must be floored; results can be sensitive to the floor. Expected log-score difference between two forecasters equals the expected log growth-rate difference of Kelly bettors (links scoring to Section 7).

**Epstein (1969) and Murphy (1971) [PR] [V]** (ranked probability score)
- Epstein, E.S. (1969). "A Scoring System for Probability Forecasts of Ranked Categories." *Journal of Applied Meteorology* 8(6): 985-987. DOI 10.1175/1520-0450(1969)008<0985:ASSFPF>2.0.CO;2. — [MET verification package reference list](https://met.readthedocs.io/en/latest/Users_Guide/refs.html)
- Murphy, A.H. (1971). "A Note on the Ranked Probability Score." *Journal of Applied Meteorology* 10(1): 155-156. DOI 10.1175/1520-0450(1971)010<0155:ANOTRP>2.0.CO;2 (DOI recalled). Do not confuse with Murphy, A.H. (1969), "On the 'Ranked Probability Score'", *J. Appl. Meteor.* 8(6): 988-989, a separate note. — [MET verification package reference list](https://met.readthedocs.io/en/latest/Users_Guide/refs.html)
- **[formula: recalled]** RPS = Σ_{m=1}^{K−1} (P_m − O_m)², with cumulative forecast P_m = Σ_{k≤m} p_k and cumulative observation O_m = Σ_{k≤m} o_k (some authors divide by K−1). Equivalent to the sum of Brier scores of the K−1 cumulative binary events; the discrete analogue of the CRPS. Murphy (1971) established the simple form and that the RPS is strictly proper. Sensitive to distance: probability placed in a bracket adjacent to the outcome is penalised less than probability placed far away.
- Pitfalls: value depends on the number and width of categories, so RPS is not comparable across markets with different bracket structures unless a skill score against a common reference is used; unequal bracket widths (open-ended tail brackets) are treated as equal steps. The RPS's non-locality has been criticised as a weakness for evaluating forecasters (Wheatcroft 2021, below).

**Murphy (1973) [PR] [V]** (Brier decomposition)
- Murphy, A.H. (1973). "A New Vector Partition of the Probability Score." *Journal of Applied Meteorology* 12(4): 595-600. DOI 10.1175/1520-0450(1973)012<0595:ANVPOT>2.0.CO;2. — [record](https://scilit.com/publications/33f100f3485bed290b76f75810285843)
- Confirmed content (abstract snippet): partitions the probability (Brier) score into three terms, uncertainty, reliability and resolution; the uncertainty term is the score of the sample relative frequencies; the reliability measure is linearly related to that of the earlier partition, the resolution measure is not. — [record](https://scilit.com/publications/33f100f3485bed290b76f75810285843)
- **[formula: recalled]** With forecasts grouped into K distinct values f_k issued n_k times with conditional event frequency ō_k and base rate ō: BS = (1/N) Σ_k n_k (f_k − ō_k)² − (1/N) Σ_k n_k (ō_k − ō)² + ō(1 − ō) = REL − RES + UNC.
- Pitfalls: exact only when forecasts take a finite set of values; with binned continuous probabilities the identity fails unless within-bin variance/covariance terms are added, and REL and RES estimates are biased upward in finite samples (each is a sum of squares of noisy estimates).

**Decomposition bias and variance**
- Bröcker, J. (2009). "Reliability, sufficiency, and the decomposition of proper scores." *Quarterly Journal of the Royal Meteorological Society* 135(643): 1512-1519. DOI 10.1002/qj.456. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1002/qj.456). Recalled: every strictly proper score admits a reliability-resolution-uncertainty decomposition.
- Ferro, C.A.T. and Fricker, T.E. (2012). "A bias-corrected decomposition of the Brier score." *QJRMS* 138(668): 1954-1960. DOI 10.1002/qj.1924. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1002/qj.1924)
- Siegert, S. "Variance estimation for Brier Score decomposition." arXiv:1303.6182 (submitted to QJRMS; published version details not confirmed). **[WP] [P]** — [arXiv 1303.6182](https://pdf.arxiv.org/pdf/1303.6182)

**Gneiting & Raftery (2007) [PR] [U]**
- Gneiting, T. and Raftery, A.E. (2007). "Strictly Proper Scoring Rules, Prediction, and Estimation." *Journal of the American Statistical Association* 102(477): 359-378. DOI 10.1198/016214506000001437. — [doi link, unresolved](https://doi.org/10.1198/016214506000001437). Recalled: standard reference for propriety of the log, quadratic/Brier, spherical, RPS and CRPS scores, and for using score differences with DM-type tests.
- Gneiting, T., Balabdaoui, F. and Raftery, A.E. (2007). "Probabilistic forecasts, calibration and sharpness." *JRSS B* 69(2): 243-268. DOI 10.1111/j.1467-9868.2007.00587.x. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1111/j.1467-9868.2007.00587.x). Recalled principle: "maximise sharpness subject to calibration".

**RPS vs alternatives in betting-style applications**
- Constantinou, A.C. and Fenton, N.E. (2012). "Solving the Problem of Inadequate Scoring Rules for Assessing Probabilistic Football Forecast Models." *Journal of Quantitative Analysis in Sports* 8(1). DOI 10.1515/1559-0410.1418. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1515/1559-0410.1418). Argues for the RPS for ordered outcomes.
- Wheatcroft, E. (2021). "Evaluating probabilistic forecasts of football matches: the case against the ranked probability score." *Journal of Quantitative Analysis in Sports* 17(4): 273-287. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1515/jqas-2019-0089). Argues the log (ignorance) score identifies the better forecaster more reliably than the RPS. The two papers disagree; cite both.

**Reliability diagrams and their uncertainty**
- Bröcker, J. and Smith, L.A. (2007). "Increasing the Reliability of Reliability Diagrams." *Weather and Forecasting* 22(3): 651-661. DOI 10.1175/WAF993.1. **[PR] [V]** — [LSE repository](https://researchonline.lse.ac.uk/id/eprint/22217). Confirmed content: a resampling method attaches *consistency bars* to the observed frequencies (the range expected if the forecast were perfectly reliable, given bin counts), plus an alternative plot on probability paper.
- Dimitriadis, T., Gneiting, T. and Jordan, A.I. (2021). "Stable reliability diagrams for probabilistic classifiers." *PNAS* 118(8): e2016191118. DOI 10.1073/pnas.2016191118. **[PR] [V]** — [PMC full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC7923594). Confirmed content: the CORP approach (Consistent, Optimally binned, Reproducible, PAV-based) replaces ad hoc binning with nonparametric isotonic regression via the pool-adjacent-violators algorithm, gives uncertainty quantification by resampling or asymptotic theory, and yields a score decomposition into miscalibration, discrimination and uncertainty.

**Calibration tests**
- Cox, D.R. (1958). "Two Further Applications of a Model for Binary Regression." *Biometrika* 45(3/4): 562-565. DOI 10.1093/biomet/45.3-4.562. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1093/biomet/45.3-4.562). **[formula: recalled]** Logistic recalibration: logit P(Y = 1) = a + b·logit(p); calibrated iff (a, b) = (0, 1); b < 1 indicates over-confidence, b > 1 under-confidence.
- Spiegelhalter, D.J. (1986). "Probabilistic prediction in patient management and clinical trials." *Statistics in Medicine* 5(5): 421-433. DOI 10.1002/sim.4780050506. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1002/sim.4780050506). **[formula: recalled]** z = Σ_t (o_t − p_t)(1 − 2p_t) / sqrt(Σ_t (1 − 2p_t)² p_t(1 − p_t)) ~ N(0,1) under calibration (independent outcomes).
- Seillier-Moiseiwitsch, F. and Dawid, A.P. (1993). "On Testing the Validity of Sequential Probability Forecasts." *JASA* 88(421): 355-359. DOI 10.1080/01621459.1993.10594328. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1080/01621459.1993.10594328). **[formula: recalled]** Z = Σ (o_t − p_t)/sqrt(Σ p_t(1 − p_t)), valid for sequential (prequential) forecasts with arbitrary dependence on the past.
- Diebold, F.X., Gunther, T.A. and Tay, A.S. (1998). "Evaluating Density Forecasts with Applications to Financial Risk Management." *International Economic Review* 39(4): 863-883. DOI 10.2307/2527342. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.2307/2527342). PIT uniformity/independence for continuous predictive distributions (relevant if the statistical model outputs a full temperature distribution).
- Wilks, D.S. (2019). *Statistical Methods in the Atmospheric Sciences*, 4th ed. Elsevier. **[BK] [U]** — [publisher DOI, unresolved](https://doi.org/10.1016/C2017-0-03921-6). Textbook treatment of BS, RPS, decompositions, reliability diagrams and skill scores.

### Inferences
- For a set of mutually exclusive, ordered temperature brackets, compute event-level scores from the full probability vector: LS and RPS for the model, and for the market after normalising bracket prices to sum to one (state the normalisation; raw asks typically sum to more than one and raw bids to less). Per-contract Brier scores treat the brackets as independent binary events and double-count dependence.
- Report skill scores against a climatological reference so that RPS values are comparable across cities/seasons with different bracket layouts.
- Because the log score is unbounded, pre-specify a probability floor (e.g. the market tick, one cent) applied identically to both forecasts; report sensitivity to it.
- The Spiegelhalter and Cox tests assume independent outcomes; with several brackets per day, cluster by event-day or run tests at one randomly chosen bracket per event. Use Bröcker-Smith consistency bars or CORP resampling bands on reliability diagrams, and a bias-corrected decomposition (Ferro-Fricker) or the CORP decomposition rather than the raw binned Murphy decomposition.
- Test score differences between model and market with the DM/GW machinery of Section 1 applied to event-level score differentials.

### Gaps
- Exact published version of Siegert's variance-estimation paper, and all details of the [U] items (Brier 1950; Good 1952; Gneiting-Raftery 2007; Spiegelhalter 1986; Cox 1958; Seillier-Moiseiwitsch-Dawid 1993; Wheatcroft 2021 and its DOI; Constantinou-Fenton 2012; Wilks 2019 and its DOI), were not verified this session.
- I did not find a source that gives calibration-test theory specifically for mutually exclusive bracket contracts with prices that do not sum to one.

---

## 4. Dependent-data bootstrap and clustered standard errors

### Takeaway
Use a block bootstrap (moving-block or stationary) over *event-days* for time-series dependence, with block length chosen by the Politis-White rule as corrected in 2009; use cluster-robust (possibly two-way: date × city) standard errors for regressions, and the wild cluster bootstrap when clusters are few.

### Cited Findings

**Künsch (1989) [PR] [V]**
- Künsch, H.R. (1989). "The Jackknife and the Bootstrap for General Stationary Observations." *Annals of Statistics* 17(3): 1217-1241. DOI 10.1214/aos/1176347265. — [Project Euclid](https://projecteuclid.org/journals/annals-of-statistics/volume-17/issue-3/The-Jackknife-and-the-Bootstrap-for-General-Stationary-Observations/10.1214/aos/1176347265.full)
- Confirmed content: extends jackknife and bootstrap to general stationary sequences by resampling blocks of length l drawn randomly with replacement from the blocks of consecutive observations. — [Project Euclid](https://projecteuclid.org/journals/annals-of-statistics/volume-17/issue-3/The-Jackknife-and-the-Bootstrap-for-General-Stationary-Observations/10.1214/aos/1176347265.full)
- Method **[recalled]**: n − l + 1 overlapping blocks B_i = (X_i, ..., X_{i+l−1}); draw k = ⌈n/l⌉ blocks with replacement and concatenate. Requires l → ∞ and l/n → 0. Pitfalls: the resampled series is not stationary; edge observations are under-represented (the circular block bootstrap fixes this); results are sensitive to l.

**Politis & Romano (1994) [PR] [V]**
- Politis, D.N. and Romano, J.P. (1994). "The Stationary Bootstrap." *Journal of the American Statistical Association* 89(428): 1303-1313. DOI 10.1080/01621459.1994.10476870 (DOI recalled). — [library record](https://gnosis.library.ucy.ac.cy/handle/7/57533)
- Confirmed content: resamples blocks of random length, with block length geometrically distributed. — [library record](https://gnosis.library.ucy.ac.cy/handle/7/57533)
- Method **[recalled]**: block starts uniform on {1..n}, lengths i.i.d. Geometric(p) with mean 1/p, data wrapped circularly; the pseudo-series is stationary conditional on the data. Less sensitive to the tuning parameter than fixed-block methods, at some cost in efficiency. It is the bootstrap used in White's Reality Check and Hansen's SPA (Section 5).

**Politis & White (2004) and correction [PR] [V]**
- Politis, D.N. and White, H. (2004). "Automatic Block-Length Selection for the Dependent Bootstrap." *Econometric Reviews* 23(1): 53-70. DOI 10.1081/ETC-120028836 (DOI recalled). — [library record](https://gnosis.library.ucy.ac.cy/handle/7/57548)
- Patton, A., Politis, D.N. and White, H. (2009). "Correction to 'Automatic Block-Length Selection for the Dependent Bootstrap' by D. Politis and H. White." *Econometric Reviews* 28(4): 372-375. DOI 10.1080/07474930802459016. — [author-hosted PDF](https://public.econ.duke.edu/~ap172/Patton_Politis_White_2009.pdf); [EconPapers record](https://econpapers.repec.org/RePEc:taf:emetrv:v:28:y:2009:i:4:p:372-375)
- Confirmed content: the 2004 paper reviews block bootstrap methods and proposes estimators of the optimal block size with the fastest possible convergence rate, adaptive to the strength of correlation as measured by the correlogram; the 2009 note corrects the optimal-block-size algorithm following Nordman's correction of Lahiri (1999), replaces Tables 1-4, and leaves the theorem on the stationary-bootstrap estimator valid as stated; corrected code is available. — [library record of the correction](https://gnosis.library.ucy.ac.cy/handle/7/57476)
- Method **[formula: recalled]**: b_opt = (2Ĝ²/D̂)^{1/3} n^{1/3}, with Ĝ = Σ_k λ(k/M)|k| R̂(k) and ĝ(0) = Σ_k λ(k/M) R̂(k) using a flat-top lag window λ; D_CB = (4/3) ĝ(0)² for the circular/moving block bootstrap and, after the 2009 correction, D_SB = 2 ĝ(0)² for the stationary bootstrap. M chosen from the correlogram (first lag after which autocorrelations are insignificant). Pitfall: the rule targets the variance of the sample mean; optimal lengths for distribution/quantile estimation scale differently (n^{1/4}, n^{1/5}).
- Implemented in R package `blocklength` (and `np::b.star`), per search results. — [CRAN blocklength manual](https://search.r-project.org/CRAN/packages/blocklength/blocklength.pdf)

**Other block-bootstrap references [U]**
- Lahiri, S.N. (1999). "Theoretical comparisons of block bootstrap methods." *Annals of Statistics* 27(1): 386-404. DOI 10.1214/aos/1018031117. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1214/aos/1018031117)
- Nordman, D.J. (2009). "A note on the stationary bootstrap's variance." *Annals of Statistics* 37(1): 359-370. **[PR] [U]** (the Patton-Politis-White record cites it as Nordman 2008) — [library record of the correction](https://gnosis.library.ucy.ac.cy/handle/7/57476)
- Lahiri, S.N. (2003). *Resampling Methods for Dependent Data*. Springer. DOI 10.1007/978-1-4757-3803-2. **[BK] [U]** — [doi link, unresolved](https://doi.org/10.1007/978-1-4757-3803-2)

**Clustered standard errors**
- Cameron, A.C., Gelbach, J.B. and Miller, D.L. (2008). "Bootstrap-Based Improvements for Inference with Clustered Errors." *Review of Economics and Statistics* 90(3): 414-427. DOI 10.1162/rest.90.3.414. **[PR] [V]** — [EconPapers record](https://econpapers.repec.org/RePEc:tpr:restat:v:90:y:2008:i:3:p:414-427)
  - Confirmed content: Monte Carlo evaluation of cluster bootstrap-t procedures for few clusters (as few as five); 10% rejection rates of nominal 5% tests under standard methods are reduced to 5%. — [NBER t0344](https://www.nber.org/papers/t0344.pdf)
  - Method **[recalled]**: wild cluster bootstrap-t with the null imposed and Rademacher (±1) weights applied to whole-cluster residual vectors; compare the original cluster-robust t-statistic with its bootstrap distribution.
- Cameron, A.C., Gelbach, J.B. and Miller, D.L. (2011). "Robust Inference With Multiway Clustering." *Journal of Business & Economic Statistics* 29(2): 238-249. DOI 10.1198/jbes.2010.07136. **[PR] [P]** (title, journal, volume/issue and DOI confirmed; page range recalled) — [multiwayvcov reference manual](https://ftp.fau.de/cran/web/packages/multiwayvcov/refman/multiwayvcov.html). **[formula: recalled]** two-way estimator V̂ = V̂_A + V̂_B − V̂_{A∩B}; can be non-positive-semidefinite in small samples.
- Cameron, A.C. and Miller, D.L. (2015). "A Practitioner's Guide to Cluster-Robust Inference." *Journal of Human Resources* 50(2): 317-372. DOI 10.3368/jhr.50.2.317. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.3368/jhr.50.2.317)
- Petersen, M.A. (2009). "Estimating Standard Errors in Finance Panel Data Sets: Comparing Approaches." *Review of Financial Studies* 22(1): 435-480. DOI 10.1093/rfs/hhn053. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1093/rfs/hhn053)
- MacKinnon, J.G., Nielsen, M.Ø. and Webb, M.D. (2023). "Cluster-robust inference: A guide to empirical practice." *Journal of Econometrics* 232(2): 272-299. DOI 10.1016/j.jeconom.2022.04.001. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.jeconom.2022.04.001)

### Inferences
- Natural resampling unit for a weather-market study is the *event-day* (all brackets, and arguably all cities, on a date), since bracket outcomes within an event are perfectly dependent and neighbouring cities share synoptic weather. A stationary bootstrap over dates with mean block length from Politis-White (applied to the daily aggregate score differential or daily P&L) handles both within-day cross-sectional dependence and serial dependence.
- For regressions (encompassing, calibration), cluster by date; consider two-way clustering by date and city, and the wild cluster bootstrap if the number of distinct dates or cities is small (the city dimension usually is).
- Report bootstrap confidence intervals for Sharpe ratios and score differences alongside asymptotic ones; pre-specify the block-length rule.

### Gaps
- DOIs for Politis-Romano (1994) and Politis-White (2004), the page range of Cameron-Gelbach-Miller (2011), and all [U] entries need checking.
- The exact constants in the corrected Politis-White rule were recalled, not read from the correction note this session.

---

## 5. Backtest overfitting and multiple testing; Sharpe-ratio inference

### Takeaway
A reported backtest Sharpe ratio must be (i) given a standard error that accounts for non-normality and autocorrelation (Lo 2002; Probabilistic Sharpe Ratio) and (ii) deflated for the number of strategy variants tried (Deflated Sharpe Ratio; Harvey-Liu haircut; White's Reality Check / Hansen's SPA when all variants' return series are kept). The number of trials must therefore be logged honestly.

### Cited Findings

**Lo (2002) [PR] [U]**
- Lo, A.W. (2002). "The Statistics of Sharpe Ratios." *Financial Analysts Journal* 58(4): 36-52. DOI 10.2469/faj.v58.n4.2453. (The targeted search did not return a record for this paper; details are from memory.) — [doi link, unresolved](https://doi.org/10.2469/faj.v58.n4.2453)
- **[formula: recalled]** i.i.d. returns: sqrt(T)(ŜR − SR) → N(0, 1 + SR²/2), so SE(ŜR) ≈ sqrt((1 + ŜR²/2)/T). Time aggregation with autocorrelated returns: SR(q) = η(q)·SR, η(q) = q / sqrt(q + 2 Σ_{k=1}^{q−1} (q − k) ρ_k); only with ρ_k = 0 does this give the sqrt(q) annualisation rule. Positive serial correlation makes sqrt(q)-annualised Sharpe ratios overstated (Lo reports overstatement of up to about 65% for hedge funds, recalled).
- Related **[U]**: Mertens, E. (2002), "Comments on variance of the IID estimator in Lo (2002)", working paper (non-normal i.i.d. variance: [1 + SR²/2 − γ_3 SR + (γ_4 − 3) SR²/4]/T); Opdyke, J.D. (2007), "Comparing Sharpe ratios: So where are the p-values?", *Journal of Asset Management* 8(5): 308-336, DOI 10.1057/palgrave.jam.2250084; Ledoit, O. and Wolf, M. (2008), "Robust performance hypothesis testing with the Sharpe ratio", *Journal of Empirical Finance* 15(5): 850-859, DOI 10.1016/j.jempfin.2008.03.002 (studentised circular block bootstrap for the difference of two Sharpe ratios). — [doi link for Ledoit-Wolf, unresolved](https://doi.org/10.1016/j.jempfin.2008.03.002)

**Bailey & López de Prado (2012) [PR] [V]** (Probabilistic Sharpe Ratio)
- Bailey, D.H. and López de Prado, M. (2012). "The Sharpe ratio efficient frontier." *Journal of Risk* 15(2): 3-44 (Volume 15, Number 2, December 2012 confirmed; page range and DOI 10.21314/JOR.2012.255 recalled). — [risk.net record](https://www.risk.net/journal-risk/2223785/sharpe-ratio-efficient-frontier); [IDEAS record](https://ideas.repec.org/a/rsk/journ4/2223785.html)
- Confirmed content: evaluates the probability that an estimated Sharpe ratio exceeds a given threshold in the presence of non-normal returns, and the track-record length needed to reject a threshold at a given confidence level. — [IDEAS record](https://ideas.repec.org/a/rsk/journ4/2223785.html)
- **[formula: recalled]** PSR(SR*) = Φ( (ŜR − SR*)·sqrt(T − 1) / sqrt(1 − γ̂_3 ŜR + ((γ̂_4 − 1)/4) ŜR²) ), with ŜR, skewness γ̂_3 and kurtosis γ̂_4 measured at the observation frequency (not annualised), T = number of return observations. Minimum track-record length: MinTRL = 1 + [1 − γ̂_3 ŜR + ((γ̂_4 − 1)/4) ŜR²]·(z_α/(ŜR − SR*))².
- Assumptions/pitfalls: i.i.d. (or at least serially uncorrelated) returns; negative skew and fat tails (typical of selling longshots / buying favourites) widen the confidence band; does not itself correct for multiple testing.

**Bailey & López de Prado (2014) [PR] [V]** (Deflated Sharpe Ratio)
- Bailey, D.H. and López de Prado, M. (2014). "The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting, and Non-Normality." *Journal of Portfolio Management* 40(5): 94-107. DOI 10.3905/jpm.2014.40.5.094. SSRN 2460551. — [SSRN](https://papers.ssrn.com/abstract=2460551); [JPM citation record](https://jpm.iijournals.com/highwire/citation/9993/refworks-tagged)
- Confirmed content: corrects the Sharpe ratio for selection bias under multiple testing and for non-normal returns, accounting for sample length and the number of trials. — [SSRN](https://papers.ssrn.com/abstract=2460551)
- **[formula: recalled]** DSR = PSR(SR_0), where the benchmark is the expected maximum Sharpe ratio among N independent trials with true SR = 0: SR_0 = sqrt(V[ŜR_n]) · [ (1 − γ) Φ^{-1}(1 − 1/N) + γ Φ^{-1}(1 − 1/(N e)) ], γ ≈ 0.5772 (Euler-Mascheroni), V[ŜR_n] the cross-trial variance of estimated Sharpe ratios.
- Pitfalls: requires the number of *effectively independent* trials N and the variance across trials, which the researcher must record; correlated variants need an effective-N estimate (clustering of trials is López de Prado's later proposal); if N is under-reported, DSR is overstated.

**Bailey, Borwein, López de Prado & Zhu (2014) [PR] [U]** (minimum backtest length)
- Bailey, D.H., Borwein, J.M., López de Prado, M. and Zhu, Q.J. (2014). "Pseudo-Mathematics and Financial Charlatanism: The Effects of Backtest Overfitting on Out-of-Sample Performance." *Notices of the American Mathematical Society* 61(5): 458-471. DOI 10.1090/noti1105. — [doi link, unresolved](https://doi.org/10.1090/noti1105)
- **[formula: recalled]** to keep the expected maximum in-sample annualised Sharpe below 1 among N trials with zero true Sharpe, the backtest length must satisfy MinBTL (years) ≈ [ (1 − γ) Φ^{-1}(1 − 1/N) + γ Φ^{-1}(1 − 1/(N e)) ]² / E[max SR]² < 2 ln(N) / E[max SR]².

**Bailey, Borwein, López de Prado & Zhu (2017) [PR] [V]** (Probability of Backtest Overfitting)
- Bailey, D.H., Borwein, J.M., López de Prado, M. and Zhu, Q.J. (2017). "The probability of backtest overfitting." *Journal of Computational Finance* 20(4): 39-69. DOI 10.21314/JCF.2016.322. SSRN 2326253 (lists it as 2015 forthcoming; repositories give 2017; page range recalled). — [risk.net record](https://www.risk.net/journal-of-computational-finance/2471206/the-probability-of-backtest-overfitting); [SSRN](https://papers.ssrn.com/abstract=2326253)
- Confirmed content: a framework that estimates the probability of backtest overfitting (PBO) by combinatorially symmetric cross-validation (CSCV). — [SSRN](https://papers.ssrn.com/abstract=2326253)
- Method **[recalled]**: form the T × N matrix of per-period returns for all N configurations tried; split rows into S (even) contiguous blocks; for each of the C(S, S/2) ways to choose S/2 blocks as in-sample (the rest out-of-sample), find the in-sample best configuration n*, compute its out-of-sample relative rank ω̄ ∈ (0,1) and logit λ = ln(ω̄/(1 − ω̄)); PBO = share of splits with λ ≤ 0 (in-sample winner below the out-of-sample median). Also yields performance-degradation regressions and the probability of out-of-sample loss.
- Pitfalls: needs the full return matrix of all trials; in-sample and out-of-sample blocks are interleaved in time, so it is a cross-validation, not a walk-forward, and serial dependence across block boundaries leaks; PBO is about the *selection procedure*, not a guarantee for the selected strategy.

**White (2000) [PR] [V]** (Reality Check)
- White, H. (2000). "A Reality Check for Data Snooping." *Econometrica* 68(5): 1097-1126. DOI 10.1111/1468-0262.00152. — [Econometric Society record](https://www.econometricsociety.org/publications/econometrica/2000/09/01/reality-check-data-snooping)
- Confirmed content: a procedure for testing the null that the best model encountered in a specification search has no predictive superiority over a given benchmark. — [Econometric Society record](https://www.econometricsociety.org/publications/econometrica/2000/09/01/reality-check-data-snooping)
- Method **[recalled]**: f_{k,t} = performance of rule k minus benchmark in period t, k = 1..M; H0: max_k E[f_k] ≤ 0. Statistic V = max_k sqrt(n) f̄_k; bootstrap distribution from V* = max_k sqrt(n)(f̄*_k − f̄_k) using the Politis-Romano stationary bootstrap applied jointly to all M series; p-value = share of V* > V.
- Pitfalls: conservative; power is eroded by including many poor or irrelevant rules (least-favourable-configuration recentering); not studentised.
- Application precedent **[U]**: Sullivan, R., Timmermann, A. and White, H. (1999). "Data-Snooping, Technical Trading Rule Performance, and the Bootstrap." *Journal of Finance* 54(5): 1647-1691. DOI 10.1111/0022-1082.00163. — [doi link, unresolved](https://doi.org/10.1111/0022-1082.00163)

**Hansen (2005) [PR] [V]** (SPA test)
- Hansen, P.R. (2005). "A Test for Superior Predictive Ability." *Journal of Business & Economic Statistics* 23(4): 365-380. DOI 10.1198/073500105000000063. — [record](https://scilit.com/publications/3acb201045eb64ffec5aeeb2043454cc)
- Confirmed content: the new test is more powerful than the Reality Check and less sensitive to poor and irrelevant alternatives. — [record](https://scilit.com/publications/3acb201045eb64ffec5aeeb2043454cc)
- Method **[recalled]**: studentised statistic T^SPA = max( max_k sqrt(n) f̄_k / ω̂_k , 0 ); sample-dependent null distribution via recentering μ̂^c_k = f̄_k · 1{ sqrt(n) f̄_k / ω̂_k ≥ −sqrt(2 ln ln n) }, so clearly inferior rules do not affect the critical value; reports consistent (SPA_c), lower and upper bound p-values.
- Extensions **[U]**: Romano, J.P. and Wolf, M. (2005), "Stepwise Multiple Testing as Formalized Data Snooping", *Econometrica* 73(4): 1237-1282, DOI 10.1111/j.1468-0262.2005.00615.x (identifies *which* rules beat the benchmark, FWER control); Hsu, P.-H., Hsu, Y.-C. and Kuan, C.-M. (2010), "Testing the predictive ability of technical analysis using a new stepwise test without data snooping bias", *Journal of Empirical Finance* 17(3): 471-484, DOI 10.1016/j.jempfin.2010.01.001; Hansen, P.R., Lunde, A. and Nason, J.M. (2011), "The Model Confidence Set", *Econometrica* 79(2): 453-497, DOI 10.3982/ECTA5771. — [doi link for Romano-Wolf, unresolved](https://doi.org/10.1111/j.1468-0262.2005.00615.x)

**Harvey, Liu & Zhu (2016) [PR] [V]**
- Harvey, C.R., Liu, Y. and Zhu, H. (2016). "... and the Cross-Section of Expected Returns." *Review of Financial Studies* 29(1): 5-68. DOI 10.1093/rfs/hhv059 (DOI recalled). NBER WP 20592 (2014). — [EconPapers record](https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:1:p:5-68.); [NBER w20592](https://nber.org/papers/w20592)
- Confirmed content: given the extent of factor mining, usual significance cut-offs are inadequate; a newly discovered factor should clear a t-statistic of about 3.0; most claimed findings in financial economics are likely false. — [EconPapers record](https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:1:p:5-68.)
- Recalled detail: catalogues 316 published factors; applies Bonferroni, Holm (FWER) and Benjamini-Hochberg-Yekutieli (FDR) adjustments plus a model for unobserved (unpublished) tests.

**Harvey & Liu (2015) [PR] [P]**
- Harvey, C.R. and Liu, Y. (2015). "Backtesting." *Journal of Portfolio Management* 42(1): 13-28. DOI 10.3905/jpm.2015.42.1.013 (journal and year confirmed; volume/pages/DOI recalled, described by the search as consistent with the Fall 2015 issue). — [author-hosted published PDF](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF)
- Confirmed content: the common 50% haircut on backtested Sharpe ratios is wrong because the multiple-testing haircut is non-linear: the highest Sharpe ratios are only moderately penalised, marginal ones heavily; the haircut is computed with Bonferroni, Holm and BHY adjustments given the number of tests; BHY is favoured unless a false discovery is very costly. — [author-hosted published PDF](https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF)
- Method **[recalled]**: convert the Sharpe ratio to a t-statistic (t = SR × sqrt(years) for annualised SR), get the single-test p-value, adjust it for M tests (Bonferroni p_adj = min(M·p, 1); Holm; BHY), invert the adjusted p-value to a "haircut Sharpe ratio". Correlation among tests reduces the effective M.
- Related **[U]**: Harvey, C.R. and Liu, Y. (2020), "False (and Missed) Discoveries in Financial Economics", *Journal of Finance* 75(5): 2503-2553, DOI 10.1111/jofi.12951; Harvey, C.R. (2017), "Presidential Address: The Scientific Outlook in Financial Economics", *Journal of Finance* 72(4): 1399-1440, DOI 10.1111/jofi.12530; Benjamini, Y. and Hochberg, Y. (1995), "Controlling the False Discovery Rate", *JRSS B* 57(1): 289-300; McLean, R.D. and Pontiff, J. (2016), "Does Academic Research Destroy Stock Return Predictability?", *Journal of Finance* 71(1): 5-32, DOI 10.1111/jofi.12365 (out-of-sample and post-publication decay of anomaly returns); Hou, K., Xue, C. and Zhang, L. (2020), "Replicating Anomalies", *Review of Financial Studies* 33(5): 2019-2133, DOI 10.1093/rfs/hhy131. — [doi link for Harvey-Liu 2020, unresolved](https://doi.org/10.1111/jofi.12951)

**Books [BK] [U]**
- López de Prado, M. (2018). *Advances in Financial Machine Learning*. Wiley. ISBN 978-1-119-48208-6. Chapters on purged/embargoed cross-validation, combinatorial purged CV, backtest statistics and the DSR. — [publisher page, not opened](https://www.wiley.com/en-us/Advances+in+Financial+Machine+Learning-p-9781119482086)

### Inferences
- Minimum honest reporting set for the paper's trading backtest: per-period (daily, event-level) net P&L series; non-annualised Sharpe with Lo/Mertens standard error and a stationary-bootstrap CI; PSR against SR* = 0; the number of strategy variants/thresholds/sizing rules tried (N) and the cross-variant variance of Sharpe, giving DSR; and, if the return series of all variants are saved, White RC / Hansen SPA p-values with the zero-return (no-trade) benchmark and a PBO estimate from CSCV.
- Prediction-market bet P&L is highly non-normal (binary payoffs, large skew depending on whether cheap or expensive contracts are bought), so the non-normality terms in PSR/DSR matter; aggregate to daily portfolio returns before computing Sharpe statistics to reduce discreteness and within-day dependence.
- With a short sample (one or two seasons of daily markets), MinTRL and MinBTL calculations are a useful sanity check on whether any Sharpe claim is supportable at all.
- Annualising a daily Sharpe by sqrt(365) (or the number of trading days) assumes no serial correlation; test and apply Lo's η(q) if weather regimes make daily P&L autocorrelated.

### Gaps
- Lo (2002) citation not confirmed by search this session (well-known; verify). Page ranges/DOIs marked recalled for Bailey-López de Prado (2012), Bailey et al. (2017) and Harvey-Liu (2015) need checking.
- The PSR, DSR, MinBTL and SPA formulas were not checked against full texts this session.
- I found no published application of DSR/PBO/SPA specifically to prediction-market or weather-contract strategies.

---

## 6. Lookahead bias, point-in-time data, holdout discipline and pre-registration

### Takeaway
Backtests must use only information in the vintage available at decision time (Croushore-Stark's real-time principle), and the research process should follow a written protocol (Arnott-Harvey-Markowitz): ex-ante hypothesis, a log of everything tried, a fixed sample and a holdout that is used once.

### Cited Findings

**Croushore & Stark (2001) [PR] [V]**
- Croushore, D. and Stark, T. (2001). "A real-time data set for macroeconomists." *Journal of Econometrics* 105(1): 111-130. DOI 10.1016/S0304-4076(01)00072-0 (DOI recalled). Working-paper versions: Federal Reserve Bank of Philadelphia WP 99-4 and WP 00-6 ("... Does Data Vintage Matter for Forecasting?"). — [Philadelphia Fed WP 99-4](https://www.philadelphiafed.org/-/media/FRBP/Assets/working-papers/1999/wp99-4.pdf?sc_lang=en); [EconPapers WP record](https://econpapers.repec.org/RePEc:fip:fedpwp:99-4)
- Confirmed content: the data set consists of vintages, i.e. snapshots of the major macroeconomic data as available at quarterly intervals in real time, usable for forecast evaluation among other purposes. — [EconPapers WP record](https://econpapers.repec.org/RePEc:fip:fedpwp:99-4)
- Principle (recalled): results obtained with latest-available (revised) data can differ materially from those obtainable with the data a forecaster actually had; evaluation should use real-time vintages for both inputs and, where relevant, the "actuals".
- Related **[U]**: Orphanides, A. (2001), "Monetary Policy Rules Based on Real-Time Data", *American Economic Review* 91(4): 964-985, DOI 10.1257/aer.91.4.964; Croushore, D. (2011), "Frontiers of Real-Time Data Analysis", *Journal of Economic Literature* 49(1): 72-100, DOI 10.1257/jel.49.1.72. — [doi link for Croushore 2011, unresolved](https://doi.org/10.1257/jel.49.1.72)

**Arnott, Harvey & Markowitz (2019) [PR] [V]**
- Arnott, R., Harvey, C.R. and Markowitz, H. (2019). "A Backtesting Protocol in the Era of Machine Learning." *Journal of Financial Data Science* 1(1): 64-74. DOI 10.3905/jfds.2019.1.064. SSRN 3275654 (posted 13 Nov 2018). — [SSRN](https://papers.ssrn.com/abstract=3275654)
- Content as reported by secondary summaries (the paper itself was not opened; the two summaries group items slightly differently): a seven-part protocol covering (1) research motivation: an ex-ante economic hypothesis; (2) multiple testing and statistical methods: track everything tried; (3) data and sample choice: fix the sample in advance, no cherry-picking or ad hoc cleaning/outlier exclusion; (4) cross-validation: acknowledge that out-of-sample is not truly out-of-sample once the researcher knows history, and that live trading is the only real holdout; (5) model dynamics: structural change, realistic trading frictions; (6) complexity: prefer simple, regularised, interpretable models; (7) research culture: reward good process, not good results. — [Alpha Architect summary](https://alphaarchitect.com/2018/12/protocol-to-prevent-quants-gone-wild); [CXO Advisory summary](https://www.cxoadvisory.com/?p=31829)

**Other protocol / leakage / pre-registration references [U]**
- Fabozzi, F.J. and López de Prado, M. (2018). "Being Honest in Backtest Reporting: A Template for Disclosing Multiple Tests." *Journal of Portfolio Management* 45(1): 141-147. DOI 10.3905/jpm.2018.45.1.141. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.3905/jpm.2018.45.1.141)
- López de Prado, M. (2018). "The 10 Reasons Most Machine Learning Funds Fail." *Journal of Portfolio Management* 44(6): 120-133. DOI 10.3905/jpm.2018.44.6.120. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.3905/jpm.2018.44.6.120)
- Kaufman, S., Rosset, S., Perlich, C. and Stitelman, O. (2012). "Leakage in Data Mining: Formulation, Detection, and Avoidance." *ACM Transactions on Knowledge Discovery from Data* 6(4): Article 15. DOI 10.1145/2382577.2382579. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1145/2382577.2382579)
- Kapoor, S. and Narayanan, A. (2023). "Leakage and the reproducibility crisis in machine-learning-based science." *Patterns* 4(9): 100804. DOI 10.1016/j.patter.2023.100804. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.patter.2023.100804). Recalled: taxonomy of leakage (no train/test split, pre-processing on the full sample, temporal leakage, illegitimate features, test set not from the target distribution) and "model info sheets".
- Nosek, B.A., Ebersole, C.R., DeHaven, A.C. and Mellor, D.T. (2018). "The preregistration revolution." *PNAS* 115(11): 2600-2606. DOI 10.1073/pnas.1708274114. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1073/pnas.1708274114)
- Tashman, L.J. (2000). "Out-of-sample tests of forecasting accuracy: an analysis and review." *International Journal of Forecasting* 16(4): 437-450. DOI 10.1016/S0169-2070(00)00065-0. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/S0169-2070(00)00065-0). Rolling-origin evaluation.
- Inoue, A. and Kilian, L. (2005). "In-Sample or Out-of-Sample Tests of Predictability: Which One Should We Use?" *Econometric Reviews* 23(4): 371-402. DOI 10.1081/ETC-200040785. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1081/ETC-200040785). Recalled: out-of-sample tests are not inherently protected against data mining and lose power from sample splitting (same theme as Diebold 2015).
- Survivorship: Brown, S.J., Goetzmann, W., Ibbotson, R.G. and Ross, S.A. (1992), "Survivorship Bias in Performance Studies", *Review of Financial Studies* 5(4): 553-580, DOI 10.1093/rfs/5.4.553; Elton, E.J., Gruber, M.J. and Blake, C.R. (1996), "Survivorship Bias and Mutual Fund Performance", *Review of Financial Studies* 9(4): 1097-1120, DOI 10.1093/rfs/9.4.1097. **[PR] [U]** — [doi link for Brown et al., unresolved](https://doi.org/10.1093/rfs/5.4.553)

### Inferences
- Point-in-time checklist specific to a weather-market study (my inference from the real-time-data principle, not from a cited weather source): (a) use only numerical-weather-prediction runs and observations whose *publication* timestamp precedes the simulated decision time (model run time ≠ availability time); (b) use the archived forecast as issued, not reforecasts/reanalyses from a later model version; (c) settle on the same official report the exchange uses and record whether preliminary values were later revised; (d) align all timestamps to a single clock, including DST and the station's local-standard-time climatological day; (e) market quotes must be the book as of decision time, not end-of-day or settlement-adjacent prices; (f) include all listed markets, including delisted/illiquid/voided ones, to avoid a survivorship analogue.
- Fit every tuned quantity (model parameters, calibration maps, pooling weights, trade thresholds, Kelly fraction) on a training window only; freeze the code and a written analysis plan (hash or public timestamp) before touching the final holdout; report the holdout once. This is the practical form of the Arnott-Harvey-Markowitz protocol and of pre-registration.
- An honest caveat per Arnott et al. and Diebold (2015): a pseudo-out-of-sample holdout drawn from history the researcher has lived through is weaker than a prospective (paper-traded or live) test; if available, a prospective period after the freeze date is the strongest evidence.

### Gaps
- The exact wording and ordering of the seven protocol categories in Arnott-Harvey-Markowitz was taken from secondary summaries that differ slightly; check the paper.
- I found no peer-reviewed source documenting lookahead pitfalls specific to weather-forecast archives or prediction-market data; the checklist above is inference.
- All [U] items in this section were not verified this session.

---

## 7. Bet sizing: Kelly, fractional Kelly under parameter uncertainty, mutually exclusive outcomes

### Takeaway
Full Kelly maximises long-run log growth only if the probabilities are known; with estimated probabilities, over-betting is costlier than under-betting, which justifies shrinking stakes (Baker-McHale) or using a fixed fraction (MacLean-Thorp-Ziemba). For mutually exclusive brackets of one event, stakes must be solved jointly (Kelly's horse-race problem; Smoczynski-Tomkins algorithm), not contract by contract.

### Cited Findings

**Kelly (1956) [PR] [V]**
- Kelly, J.L., Jr. (1956). "A New Interpretation of Information Rate." *Bell System Technical Journal* 35(4): 917-926. DOI 10.1002/j.1538-7305.1956.tb03809.x (DOI recalled). — [reprint PDF](https://homepage.sns.it/marmi/esameIUE/kelly.pdf)
- **[formula: recalled]** Single binary bet at net odds b with win probability p, q = 1 − p: maximise E[log(1 + f·X)] to get f* = (bp − q)/b = p − q/b. For a binary contract bought at price c (pays 1): b = (1 − c)/c, so f*_YES = (p − c)/(1 − c); buying NO at price 1 − c: f*_NO = (c − p)/c. Kelly's paper also treats the multi-horse race with a track take: bet on a subset of horses and hold back a cash reserve.
- Assumptions: known probabilities, reinvestment, infinitely divisible stakes, no market impact, log utility.

**Thorp (2006) [BK] [P]**
- Thorp, E.O. (2006). "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market." In Zenios, S.A. and Ziemba, W.T. (eds.), *Handbook of Asset and Liability Management*, Vol. 1, ch. 9, pp. 385-428. North-Holland. DOI 10.1016/B978-044453248-0.50015-0. (Title confirmed by search; the handbook chapter details are from memory.) — [reprint PDF](https://trw-gewang.github.io/article/kelly.pdf)
- **[recalled]** For small edges, betting a fraction λ of Kelly gives approximately (2λ − λ²) of the Kelly growth rate with λ times the volatility; half Kelly keeps about 75% of the growth with half the variance; betting more than twice Kelly gives negative expected growth. Because the growth curve is asymmetric, over-estimating the edge is more damaging than under-estimating it.

**MacLean, Thorp & Ziemba (2010) [PR] [V]**
- MacLean, L.C., Thorp, E.O. and Ziemba, W.T. (2010). "Long-term capital growth: the good and bad properties of the Kelly and fractional Kelly capital growth criteria." *Quantitative Finance* 10(7): 681-687. DOI 10.1080/14697688.2010.506108 (DOI recalled). — [IDEAS record](https://ideas.repec.org/a/taf/quantf/v10y2010i7p681-687.html); [open copy](https://escholarship.org/content/qt5mr5k8qj/qt5mr5k8qj.pdf)
- Confirmed content: Kelly wagers can be very large, making the strategy risky in the short term; the appropriate Kelly fraction depends on risk aversion. — [IDEAS record](https://ideas.repec.org/a/taf/quantf/v10y2010i7p681-687.html)
- Recalled list of properties: good - maximises asymptotic growth rate, minimises expected time to reach large wealth targets, never risks ruin with divisible stakes, myopic; bad - large drawdowns, very long time to dominate with high probability, sensitivity to errors in mean estimates, and an Arrow-Pratt risk aversion of 1/wealth that is "too low" for most investors. Fractional Kelly corresponds to a more risk-averse (negative-power) utility under lognormal assets.
- Companion volume **[BK] [U]**: MacLean, L.C., Thorp, E.O. and Ziemba, W.T. (eds.) (2011). *The Kelly Capital Growth Investment Criterion: Theory and Practice*. World Scientific. — [chapter record surfaced in search](https://ideas.repec.org/h/wsi/wschap/9789814293501_0039.html)

**Baker & McHale (2013) [PR] [V]**
- Baker, R.D. and McHale, I.G. (2013). "Optimal Betting Under Parameter Uncertainty: Improving the Kelly Criterion." *Decision Analysis* 10(3): 189-199. DOI 10.1287/deca.2013.0271. — [IDEAS record](https://ideas.repec.org/a/inm/ordeca/v10y2013i3p189-199.html); [INFORMS](https://pubsonline.informs.org/doi/fpi/10.1287/deca.2013.0271)
- Confirmed content: the Kelly bet computed from an estimated probability ignores estimation uncertainty; shrinking the bet improves expected utility out of sample; shrunken Kelly outperformed raw Kelly in simulations and a tennis-betting application. — [IDEAS record](https://ideas.repec.org/a/inm/ordeca/v10y2013i3p189-199.html)
- **[formula: recalled, check against the paper]** stake = k·s*(p̂) with shrinkage factor approximately k* ≈ s*² / (s*² + ((b + 1)/b)² σ²), where s* is the plug-in Kelly stake and σ² the sampling variance of p̂. Consistent with a second-order expansion of expected log growth: maximising k·s² − ½k²(s² + Var(ŝ)) gives k* = s²/(s² + Var(ŝ)). Small edges relative to estimation noise imply heavy shrinkage. A bootstrap version estimates k from the data.

**Mutually exclusive outcomes**
- Smoczynski, P. and Tomkins, D. (2010). "An explicit solution to the problem of optimizing the allocations of a bettor's wealth when wagering on horse races." *The Mathematical Scientist* 35(1): 10-17. **[PR] [V]** (citation confirmed via the reference list of a later INFORMS paper; no DOI found) — [INFORMS reference list](https://pubsonline.informs.org/doi/references/10.1287/deca.2017.0359)
  - Secondary sources characterise the result inconsistently: one describes a simple procedure derived from the Karush-Kuhn-Tucker conditions / a closed-form solution, while a CEPR discussion paper says an iterative numerical method was recommended in the absence of an explicit formula for the number of outcomes to back. The paper was not opened. — [arXiv 1701.02814 (Metel)](https://ar5iv.arxiv.org/html/1701.02814); contradicted in emphasis by [CEPR DP18060](https://repec.cepr.org/repec/cpr/ceprdp/DP18060.pdf)
  - Algorithm **[recalled, widely reproduced]**: for outcomes i with probabilities p_i and decimal odds D_i (for a contract priced π_i, D_i = 1/π_i net of fees), order by expected return p_i·D_i descending; start with reserve rate R = 1 and empty set S; add outcome i to S while p_i·D_i > R, updating R = (1 − Σ_{j∈S} p_j) / (1 − Σ_{j∈S} 1/D_j); optimal fractions f_i = p_i − R/D_i for i ∈ S, zero otherwise; R is the fraction of wealth kept in cash. An outcome with p_i·D_i < 1 can still be included as a hedge when R < 1. — [blog exposition](https://angrystatistician.blogspot.com/2018/04/simplified-multinomial-kelly.html)
- Metel, M.R. (2018). "Kelly Betting on Horse Races with Uncertainty in Probability Estimates." *Decision Analysis* 15(1): 47-52. DOI 10.1287/deca.2017.0359. **[PR] [P]** (DOI, title and arXiv:1701.02814 confirmed; volume/pages recalled) — [arXiv 1701.02814](https://ar5iv.arxiv.org/html/1701.02814). Extends Baker-McHale-style shrinkage to the multi-outcome race.
- Whitrow, C. (2007). "Algorithms for optimal allocation of bets on many simultaneous events." *Journal of the Royal Statistical Society: Series C* 56(5): 607-623. DOI 10.1111/j.1467-9876.2007.00594.x. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1111/j.1467-9876.2007.00594.x). Simultaneous *independent* events (e.g. several cities on one day): numerical optimisation; simultaneous Kelly stakes are smaller than the sum of single-bet Kelly stakes.
- Chu, D., Wu, Y. and Swartz, T.B. (2018). "Modified Kelly criteria." *Journal of Quantitative Analysis in Sports* 14(1): 1-11. DOI 10.1515/jqas-2017-0122. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1515/jqas-2017-0122). Bayesian treatment of unknown p leading to smaller stakes.
- Breiman, L. (1961). "Optimal gambling systems for favorable games." *Proceedings of the Fourth Berkeley Symposium on Mathematical Statistics and Probability*, Vol. 1: 65-78. **[PR/proceedings] [U]** — [Project Euclid proceedings, not opened](https://projecteuclid.org/proceedings/berkeley-symposium-on-mathematical-statistics-and-probability/Proceedings-of-the-Fourth-Berkeley-Symposium-on-Mathematical-Statistics-and/Chapter/Optimal-Gambling-Systems-for-Favorable-Games/bsmsp/1200512159)

### Inferences
- For Kalshi-style temperature brackets (one bracket wins), size positions with the joint multi-outcome Kelly solution using fee-adjusted effective prices; per-contract binary Kelly applied independently over-bets because the outcomes are perfectly negatively dependent. NO positions can be handled by noting that NO on bracket i is economically a basket of YES on all other brackets at a different price.
- With per-day probabilities estimated from limited data, apply both a shrinkage toward the market price (through the pooled forecast of Section 2) and a fractional Kelly multiplier chosen ex ante (a common range in the literature is one quarter to one half); selecting the fraction by maximising backtest performance is itself a trial that must be counted in the DSR.
- Kelly sizing assumes unlimited fills at the quoted price; in thin books the stake must be capped at displayed depth (Section 9), which often binds before the Kelly fraction does. Report results under flat staking as a robustness check so that performance is not an artefact of the sizing rule.
- The expected log-score advantage of the model over the market equals the theoretical Kelly growth rate before costs, a useful consistency check between Sections 3 and 7.

### Gaps
- The Smoczynski-Tomkins paper itself was not accessible; the algorithm is given from secondary reproduction, and secondary sources disagree on whether the paper offers a closed form or an iterative recipe.
- The Baker-McHale shrinkage formula is recalled/derived, not read from the paper this session.
- I found no source treating Kelly sizing with Kalshi's specific fee schedule and tick constraints.

---

## 8. Event-study methodology for speed of information incorporation; applications to prediction/betting markets

### Takeaway
The MacKinlay (1997) framework (define event and windows, model normal returns, aggregate abnormal returns, test) transfers to prediction markets, where the natural benchmark is a martingale (zero expected price change) and the "event" is a timestamped information release; Croxson-Reade's in-play football design is the cleanest template for testing whether prices update fully and immediately.

### Cited Findings

**MacKinlay (1997) [PR] [U]**
- MacKinlay, A.C. (1997). "Event Studies in Economics and Finance." *Journal of Economic Literature* 35(1): 13-39. (No DOI; JSTOR stable 2729691, recalled. The targeted search did not return a record for this paper.) — [JSTOR stable link, not opened](https://www.jstor.org/stable/2729691)
- Method **[recalled]**: (1) define the event and event window; (2) choose an estimation window that precedes and does not overlap the event window; (3) model normal returns (constant-mean or market model); abnormal return AR_{iτ} = R_{iτ} − E[R_{iτ} | X_τ]; (4) cumulate CAR_i(τ_1, τ_2) = Σ_{τ=τ_1}^{τ_2} AR_{iτ}, with Var(CAR_i) ≈ (τ_2 − τ_1 + 1) σ²_{ε_i} for a long estimation window; (5) aggregate across N events, CAR-bar = (1/N) Σ CAR_i, Var = (1/N²) Σ Var(CAR_i), test J_1 = CAR-bar / sqrt(Var) ~ N(0,1); non-parametric sign and rank tests as complements.
- Assumptions/pitfalls: no overlap (clustering) of event windows across securities, otherwise abnormal returns are cross-correlated and variances understated; event-induced variance increases; event-date uncertainty; non-synchronous/thin trading; power falls quickly with window length.
- Related **[U]**: Fama, E.F., Fisher, L., Jensen, M.C. and Roll, R. (1969), "The Adjustment of Stock Prices to New Information", *International Economic Review* 10(1): 1-21, DOI 10.2307/2525569; Brown, S.J. and Warner, J.B. (1985), "Using daily stock returns: The case of event studies", *Journal of Financial Economics* 14(1): 3-31, DOI 10.1016/0304-405X(85)90042-X; Kolari, J.W. and Pynnönen, S. (2010), "Event Study Testing with Cross-sectional Correlation of Abnormal Returns", *Review of Financial Studies* 23(11): 3996-4025, DOI 10.1093/rfs/hhq072. — [doi link for Kolari-Pynnönen, unresolved](https://doi.org/10.1093/rfs/hhq072)

**Croxson & Reade (2014) [PR] [V]**
- Croxson, K. and Reade, J.J. (2014). "Information and Efficiency: Goal Arrival in Soccer Betting." *Economic Journal* 124(575): 62-91. DOI 10.1111/ecoj.12033. Earlier version: University of Birmingham Department of Economics Discussion Paper 11-01 (2011). — [EconPapers record](https://econpapers.repec.org/RePEc:wly:econjl:v:124:y:2014:i:575:p:62-91); [Reading repository](https://centaur.reading.ac.uk/34884/)
- Confirmed content: betting markets are real-world markets where news breaks remarkably cleanly; using high-frequency exchange data the paper studies price reactions to goals scored on the cusp of half-time; prices update swiftly and fully. — [Reading repository](https://centaur.reading.ac.uk/34884/)
- Design (recalled): goals just before the half-time whistle are followed by a trading interval with no play and hence no further news, so any price drift during the break would indicate under- or over-reaction; no systematic drift is found (semi-strong efficiency).

**Other applications [U]**
- Gil, R. and Levitt, S.D. (2007). "Testing the Efficiency of Markets in the 2002 World Cup." *Journal of Prediction Markets* 1(3): 255-270. **[PR] [U]** — [journal site, not opened](https://www.ubplj.org/index.php/jpm)
- Choi, D. and Hui, S.K. (2014). "The role of surprise: Understanding overreaction and underreaction to unanticipated events using in-play soccer betting market." *Journal of Economic Behavior & Organization* 107(B): 614-629. DOI 10.1016/j.jebo.2014.02.009. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.jebo.2014.02.009)
- Angelini, G., De Angelis, L. and Singleton, C. (2022). "Informational efficiency and behaviour within in-play prediction markets." *International Journal of Forecasting* 38(1): 282-299. DOI 10.1016/j.ijforecast.2021.05.012. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.ijforecast.2021.05.012)
- Related evidence on speed of updating in prediction markets vs models: Sethi et al. (2021) report market prices reacting to news almost immediately while model forecasts adjust slowly. **[WP] [V]** — [arXiv 2102.04936](https://arxiv.org/abs/2102.04936)

### Inferences
- A prediction-market adaptation: events = timestamped information releases (new NWP model run availability, intraday observation crossing a bracket boundary, official preliminary report); return = change in mid-price or, better, in log-odds (prices are bounded and heteroskedastic near 0 and 1); normal return = 0 (martingale) so no estimation-window model is needed, only a variance estimate; CAR over [0, +k minutes] measures incorporation speed and post-event drift tests efficiency; pre-event CAR tests leakage/anticipation.
- All brackets of the same city-day (and nearby cities) react to the same news, so event windows cluster in calendar time by construction: aggregate to one statistic per event (e.g. change in the market-implied mean temperature) or use Kolari-Pynnönen-type corrections / clustering by event.
- Thin trading: stale mid-prices understate speed; use quote updates rather than trades, and report the fraction of events with no quote change in the window.
- The Croxson-Reade identification idea carries over: look for news that arrives immediately before a period with no further information (e.g. after the daily maximum has verifiably occurred) and test for residual drift.

### Gaps
- MacKinlay (1997) bibliographic details not confirmed by search this session (standard reference; verify). No DOI exists to my knowledge.
- I found no peer-reviewed event study of information incorporation in weather-contract or Kalshi markets.
- Details of the other in-play studies are [U].

---

## 9. Transaction costs and execution realism in backtests of thin markets

### Takeaway
There is little peer-reviewed methodology specific to prediction-market backtests; the transferable lessons from the anomalies literature are that apparent profits concentrate where trading is most expensive, so backtests must cross the observed spread (buy at ask, sell at bid), include fees, cap size at displayed depth, and report capacity. Kalshi evidence shows takers lose heavily on average, which is the base rate any taker strategy must overcome.

### Cited Findings
- Bürgi, Deng & Whelan (2025) **[WP] [V]**: on Kalshi all trades are offered by makers and accepted by takers; makers earn higher returns than takers; both show a favourite-longshot pattern, more pronounced for prices accepted by takers; a VoxEU column reports average taker losses of about 32% and maker losses of about 10%, and the working paper reports an average return of about −22% after fees across contracts (figures from the same data, reported on different bases). — [UCD WP25/19](https://www.ucd.ie/economics/t4media/WP2025_19.pdf); [VoxEU column](https://cepr.org/index%2ephp/voxeu/columns/economics-kalshi-prediction-market)
- Whelan, K. (2026), working paper on the Betfair betting exchange (exact title not confirmed) **[WP] [P]**: per the search snippet, analyses the maker-taker asymmetry on a betting exchange and thick versus thin markets. — [author-hosted PDF](https://www.karlwhelan.com/Papers/Betfair.pdf)
- Practitioner guidance (not peer-reviewed; low evidentiary weight) states that neglecting or underestimating transaction costs is among the most common backtest errors and that re-running a backtest on actual bid/ask quotes rather than a flat cost assumption can eliminate apparent profits; slippage depends on volatility, latency and strategy type. — [QuantStart article](https://www.quantstart.com/articles/Successful-Backtesting-of-Algorithmic-Trading-Strategies-Part-II)
- Arnott, Harvey & Markowitz (2019) include realistic trading frictions among the protocol items, per a secondary summary. **[PR] [V]** — [CXO Advisory summary](https://www.cxoadvisory.com/?p=31829)
- Equity-market precedents on costs eliminating paper profits, all **[PR] [U]** this session: Lesmond, D.A., Schill, M.J. and Zhou, C. (2004), "The illusory nature of momentum profits", *Journal of Financial Economics* 71(2): 349-380, DOI 10.1016/S0304-405X(03)00206-X; Korajczyk, R.A. and Sadka, R. (2004), "Are Momentum Profits Robust to Trading Costs?", *Journal of Finance* 59(3): 1039-1082, DOI 10.1111/j.1540-6261.2004.00656.x (price-impact-based capacity estimates); Novy-Marx, R. and Velikov, M. (2016), "A Taxonomy of Anomalies and Their Trading Costs", *Review of Financial Studies* 29(1): 104-147, DOI 10.1093/rfs/hhv063; Hasbrouck, J. (2009), "Trading Costs and Returns for U.S. Equities: Estimating Effective Costs from Daily Data", *Journal of Finance* 64(3): 1445-1477, DOI 10.1111/j.1540-6261.2009.01469.x; Corwin, S.A. and Schultz, P. (2012), "A Simple Way to Estimate Bid-Ask Spreads from Daily High and Low Prices", *Journal of Finance* 67(2): 719-760, DOI 10.1111/j.1540-6261.2012.01729.x; Almgren, R. and Chriss, N. (2001), "Optimal execution of portfolio transactions", *Journal of Risk* 3(2): 5-39, DOI 10.21314/JOR.2001.041; Kyle, A.S. (1985), "Continuous Auctions and Insider Trading", *Econometrica* 53(6): 1315-1335, DOI 10.2307/1913210. — [doi link for Novy-Marx-Velikov, unresolved](https://doi.org/10.1093/rfs/hhv063)
- Frazzini, A., Israel, R. and Moskowitz, T.J. (2018). "Trading Costs." SSRN working paper 3229719. **[WP] [U]** — [SSRN, not opened](https://papers.ssrn.com/abstract=3229719). Live institutional execution data imply lower costs and larger capacity than academic estimates; a contrast case showing that cost conclusions depend on who trades and how.
- Hubáček, O., Šourek, G. and Železný, F. (2019). "Exploiting sports-betting market using machine learning." *International Journal of Forecasting* 35(2): 783-796. DOI 10.1016/j.ijforecast.2019.01.001. **[PR] [U]** — [doi link, unresolved](https://doi.org/10.1016/j.ijforecast.2019.01.001). A model-vs-bookmaker backtest; recalled emphasis on decorrelating the model from the market price and on realistic betting constraints.

### Inferences
- Conservative execution convention for a taker backtest when only top-of-book snapshots are observed: buy YES at the quoted YES ask (or buy NO at the NO ask, i.e. 1 − YES bid), never at mid or last trade; add the exchange fee per contract; hold to settlement unless exit is modelled at the bid; size each order at no more than the displayed quantity at the touch (or a stated fraction of it), with zero fill beyond it when depth is unobserved; require the quote to persist for a latency allowance (e.g. the next snapshot) before counting a fill.
- When depth is unobserved, present results as a function of assumed fill size (1 contract, 10, 100, ...) and report the size at which net expected profit reaches zero as a capacity bound; also report dollar P&L, not only return on stake, since a high percentage return on a few dollars per day is economically immaterial.
- Mid-price backtests measure forecast skill, not profitability; label them as such. Expected-value thresholds for entry should be set net of spread and fees and chosen on training data only.
- The Bürgi-Deng-Whelan maker/taker result implies (i) a taker strategy starts from a strongly negative base rate, and (ii) apparent "edge" from buying favourites/selling longshots may be the favourite-longshot bias rather than model skill; benchmark the strategy against a model-free favourite-longshot rule.
- Maker (limit-order) backtests need an explicit fill model and suffer adverse selection (fills occur disproportionately when the quote is stale); without queue/trade data they cannot be credibly simulated, and this should be stated as a limitation.

### Gaps
- I found no peer-reviewed paper providing a validated methodology for backtesting with unobserved depth in prediction markets, nor published capacity estimates for Kalshi weather contracts.
- The Bürgi-Deng-Whelan working paper and the Whelan Betfair paper were not opened; numbers are from abstracts/VoxEU snippets. Whether the Kalshi paper has since been published in a journal was not determined.
- The Kalshi fee schedule was outside the searches run for this note and must be sourced from the exchange's current rulebook.
- All equity-cost references are [U] this session.
