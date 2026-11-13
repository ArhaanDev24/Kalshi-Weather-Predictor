# Statistical and ML Post-Processing of NWP for 2 m / Daily Maximum Temperature, and US Operational Guidance (as of November 2026)

> **Verification status of these notes (read first).** In this research session direct page fetches were blocked by the network policy for every host tried (arxiv.org, weather.gov, vlab.noaa.gov, open-meteo.com, essd.copernicus.org, crossref, openalex, semantic scholar). All findings below therefore come from **web-search result summaries/snippets of the linked pages, not from full texts I opened**. Each source is tagged:
> - **[BIB-OK]** = authors/year/title/journal/volume/pages confirmed by at least one search result (library record, repository, or publisher listing).
> - **[SNIPPET]** = the quantitative/qualitative claim was seen in a search snippet of the linked page; not checked against the full text.
> - **[UNVERIFIED]** = could not be confirmed in this session; any detail given is from background knowledge and must be checked before citing.
>
> Source type is also tagged: **(PR)** peer-reviewed journal article/book; **(TN)** technical note, agency documentation, service change notice, conference preprint, slides; **(PP)** preprint not known to be peer-reviewed; **(WEB)** blog / vendor / news.
> The report writer should treat every number here as "needs a final check against the PDF" before it goes into a paper.

---

## 1. Foundations of ensemble post-processing (EMOS/NGR, BMA, minimum-CRPS estimation, reviews)

### Takeaway
EMOS/NGR (Gneiting et al. 2005) and BMA (Raftery et al. 2005) are the two canonical parametric methods; both were introduced on 48-h surface temperature (and SLP) forecasts from the University of Washington mesoscale ensemble over the Pacific Northwest, and both yield sharp, calibrated predictive PDFs where the raw ensemble is under-dispersive. The exact CRPS/MAE numbers in those papers could not be retrieved in this session.

### Cited Findings

**Peer-reviewed**
- (PR) [BIB-OK] Gneiting, T., A. E. Raftery, A. H. Westveld III, and T. Goldman, 2005: Calibrated probabilistic forecasting using ensemble model output statistics and minimum CRPS estimation. *Monthly Weather Review*, **133**(5), 1098–1118, doi:10.1175/MWR2904.1. — [UW Statistics PDF](https://sites.stat.washington.edu/raftery/Research/PDF/gneiting2005.pdf); [ANU record](https://researchportalplus.anu.edu.au/en/publications/calibrated-probabilistic-forecasting-using-ensemble-model-output-/); [DOI listing](https://next.sciencegate.app/document/10.1175/mwr2904.1)
  - [SNIPPET] EMOS is a regression-based post-processor whose coefficients are found by optimising the CRPS over training data ("minimum CRPS estimation"); applied to 48-h forecasts of sea level pressure and surface temperature over the North American Pacific Northwest in spring 2000; "EMOS predictive PDFs were sharp, and much better calibrated than the raw ensemble or the bias-corrected ensemble". — [UW Statistics PDF](https://sites.stat.washington.edu/raftery/Research/PDF/gneiting2005.pdf)
- (PR) [BIB-OK] Raftery, A. E., T. Gneiting, F. Balabdaoui, and M. Polakowski, 2005: Using Bayesian model averaging to calibrate forecast ensembles. *Monthly Weather Review*, **133**, 1155–1174 (doi:10.1175/MWR2906.1 — DOI is [UNVERIFIED], from memory). — [LMU-hosted PDF](https://w2w.meteo.physik.lmu.de/publications/previous_publications/gneiting_2005b.pdf); [Heidelberg library record](https://heibib.ub.uni-heidelberg.de/search/Record/1428576878)
  - [SNIPPET] BMA predictive PDF = weighted mixture of member-centred kernels, weights reflecting each member's past performance, fitted by EM; applied to 48-h surface temperature forecasts in the Pacific Northwest, January–June 2000, University of Washington mesoscale ensemble. — [LMU-hosted PDF](https://w2w.meteo.physik.lmu.de/publications/previous_publications/gneiting_2005b.pdf)
- (PR) [BIB-OK] Wilks, D. S., and T. M. Hamill, 2007: Comparison of ensemble-MOS methods using GFS reforecasts. *Monthly Weather Review*, **135**(6), 2379–2390. — [NOAA ESRL abstract (archived)](https://webarchive.library.unt.edu/eot2008/20090109192112/http:/www.esrl.noaa.gov/psd/pubs/2007/abstracts/wilks_01abs.html)
  - [SNIPPET] Compares three promising ensemble-MOS methods (incl. logistic regression and nonhomogeneous Gaussian regression) on a multidecadal GFS reforecast dataset for daily temperature and medium-range temperature/precipitation; a later NOAA presentation summarises NGR as "the best of common calibration methods for surface temperature using reforecasts". — [NOAA ESRL abstract (archived)](https://webarchive.library.unt.edu/eot2008/20090109192112/http:/www.esrl.noaa.gov/psd/pubs/2007/abstracts/wilks_01abs.html); [MDL presentation](https://www.weather.gov/media/mdl/Veenhuis2012SecondMoment.pdf)
- (PR, book) [BIB-OK] Vannitsem, S., D. S. Wilks, and J. W. Messner (eds.), 2018: *Statistical Postprocessing of Ensemble Forecasts*. Elsevier, Amsterdam, ISBN 978-0-12-812372-0, doi:10.1016/C2016-0-03244-8 (1st ed., 22 May 2018). — [Elsevier](https://shop.elsevier.com/books/statistical-postprocessing-of-ensemble-forecasts/vannitsem/978-0-12-812372-0); [CRAN ensemblepp citation](https://archive.linux.duke.edu/cran/web/packages/ensemblepp/citation.html)
- (PR) [BIB-OK] Vannitsem, S., and 23 co-authors, 2021: Statistical postprocessing for weather forecasts: Review, challenges, and avenues in a big data world. *Bulletin of the American Meteorological Society*, **102**(3), E681–E699, doi:10.1175/BAMS-D-19-0308.1 (arXiv:2004.06582). — [KNMI record](https://www.knmi.nl/research/publications/statistical-postprocessing-for-weather-forecasts-review-challenges-and-avenues-in-a-big-data-world); [arXiv](https://arxiv.org/pdf/2004.06582)
  - [SNIPPET] "Statistical postprocessing techniques are key components of forecasting suites in many national meteorological services"; named challenges: km-scale ensembles and data volume, need for dense high-quality observations, preserving space-time dependence, model changes invalidating fitted corrections, blending forecasts with different behaviour, and research-to-operations transfer. — [KNMI record](https://www.knmi.nl/research/publications/statistical-postprocessing-for-weather-forecasts-review-challenges-and-avenues-in-a-big-data-world)

### Inferences
- For a station daily-maximum-temperature paper, the natural "classical" baseline is a Gaussian EMOS (mean linear in ensemble mean / guidance value, variance linear in ensemble variance) fitted by minimum CRPS on a rolling or seasonal window; this is exactly the Gneiting et al. (2005) recipe and is the baseline used by nearly all later ML papers (Section 2).
- Model-version changes (GFS, NBM v4.1 -> v4.2 -> v4.3 -> v5.0) are a documented threat to the stationarity of fitted coefficients (Vannitsem et al. 2021), which argues for rolling-window training in any multi-year back-test.

### Gaps
- Exact scores from Gneiting et al. (2005) and Raftery et al. (2005) were not retrievable. From background knowledge only ([UNVERIFIED]): the EMOS paper reports roughly 7–9% lower CRPS/MAE than the bias-corrected ensemble for temperature and SLP, and the BMA paper reports a CRPS reduction of roughly 10% vs. the raw ensemble with ~90% interval coverage near nominal. **Check the PDFs before citing any number.**
- Full author list of Vannitsem et al. (2021) (24 authors) not captured.

---

## 2. Machine-learning post-processing (QRF, neural networks, gradient boosting, benchmarks)

### Takeaway
Across European station benchmarks for 2 m temperature, local EMOS reduces raw-ensemble CRPS by roughly 20% and neural distributional regression networks (DRN) by roughly 30%; QRF and gradient-boosted EMOS sit in between. Benchmarks (Rasp & Lerch 2018; Schulz & Lerch 2022; EUPPBench) consistently rank NN approaches with auxiliary predictors and station embeddings first, but the margin over well-tuned boosted EMOS is modest.

### Cited Findings

**Peer-reviewed**
- (PR) [BIB-OK] Taillardat, M., O. Mestre, M. Zamo, and P. Naveau, 2016: Calibrated ensemble forecasts using quantile regression forests and ensemble model output statistics. *Monthly Weather Review*, **144**(6), 2375–2393 (doi:10.1175/MWR-D-15-0260.1 — DOI [UNVERIFIED]). — [Météo-France library record](https://bibliotheque.meteo.fr/pub/DOC00036367-calibrated-ensemble-forecasts-using-quantile-regre.html); [HAL PDF](https://hal-meteofrance.archives-ouvertes.fr/meteo-03544106/file/%5B15200493%20-%20Monthly%20Weather%20Review%5D%20Calibrated%20Ensemble%20Forecasts%20Using%20Quantile%20Regression%20Forests%20and%20Ensemble%20Model%20Output%20Statistics.pdf)
  - [SNIPPET] Non-parametric QRF applied to the 35-member Météo-France PEARP ensemble for surface temperature and wind speed, lead times 3–54 h; can use any predictor including statistics of other variables; all post-processed ensembles much better calibrated than raw PEARP; QRF outperformed EMOS; forecasts "sharp and reliable". — [Météo-France library record](https://bibliotheque.meteo.fr/pub/DOC00036367-calibrated-ensemble-forecasts-using-quantile-regre.html)
- (PR) [BIB-OK] Rasp, S., and S. Lerch, 2018: Neural networks for postprocessing ensemble weather forecasts. *Monthly Weather Review*, **146**(11), 3885–3900, doi:10.1175/MWR-D-18-0187.1 (arXiv:1805.09091; code github.com/slerch/ppnn). — [ADS record](https://ui.adsabs.harvard.edu/abs/2018MWRv..146.3885R/abstract); [arXiv](https://arxiv.org/abs/1805.09091v1)
  - [SNIPPET] Data: 48-h-ahead ECMWF 50-member ensemble forecasts of 2 m temperature at German surface stations, 2007–2016 (test year 2016). — [Lerch slides, NOAA STAR 2020](https://www.star.nesdis.noaa.gov/star/documents/meetings/2020AI/presentations/202010/20201022_Lerch.pdf)
  - [SNIPPET] Mean CRPS (K), training on 2015 only: raw ensemble 1.16; global EMOS 1.01; local EMOS 0.90; local EMOS with boosting 0.85; QRF 0.95. Raw ensemble is 1.16 for both training set-ups (2015 only and 2007–2015). — [Lerch slides, WU Vienna 2020](https://statmath.wu.ac.at/research/talks/resources/2020_03_Lerch.pdf); [Lerch slides, NOAA STAR 2020](https://www.star.nesdis.noaa.gov/star/documents/meetings/2020AI/presentations/202010/20201022_Lerch.pdf)
  - [SNIPPET, secondary] The best network (NN-aux-emb: auxiliary predictors + station embeddings) achieved a ~29% CRPS reduction relative to the raw ensemble with the single training year 2015, beating global/local EMOS and boosted EMOS. — [Emergent Mind summary](https://www.emergentmind.com/papers/1805.09091)
  - [SNIPPET] The DRN is one model estimated jointly for all stations with CRPS as the loss; "significantly outperforms benchmark post-processing methods while being computationally more affordable". — [arXiv](https://arxiv.org/abs/1805.09091v1)
- (PR) [BIB-OK] Messner, J. W., G. J. Mayr, and A. Zeileis, 2017: Nonhomogeneous boosting for predictor selection in ensemble postprocessing. *Monthly Weather Review*, **145**(1), 137–147 (doi:10.1175/MWR-D-16-0088.1 — DOI [UNVERIFIED]). — [SciSpace listing](https://typeset.io/papers/nonhomogeneous-boosting-for-predictor-selection-in-ensemble-1y5i272evk); [Innsbruck working paper 2016-04](https://www2.uibk.ac.at/downloads/c4041030/wpaper/2016-04.pdf)
  - [SNIPPET] Gradient-boosting estimation of NGR coefficients that simultaneously selects predictors (shrinking unimportant ones to zero); with ECMWF ensemble inputs it improves **minimum and maximum temperature** predictions at 5 central European stations. — [Innsbruck working paper 2016-04](https://www2.uibk.ac.at/downloads/c4041030/wpaper/2016-04.pdf)
- (PR) [BIB-OK] Schulz, B., and S. Lerch, 2022: Machine learning methods for postprocessing ensemble forecasts of wind gusts: A systematic comparison. *Monthly Weather Review*, **150**(1), 235–257, doi:10.1175/MWR-D-21-0150.1 (arXiv:2106.09512). — [arXiv](https://arxiv.org/pdf/2106.09512); [KIT RADAR data record](https://radar.kit.edu/radar/en/dataset/afEBrMYqNrxxvrLX)
  - [SNIPPET] Eight methods compared (EMOS, member-by-member, isotonic distributional regression, gradient-boosting-extended EMOS, QRF, and three NN variants) on six years of DWD COSMO-DE-EPS forecasts at 175 stations; NN methods significantly outperform all benchmarks and reduce forecast error by about 36% on average relative to the raw ensemble. **Note: the target variable is wind gusts, not temperature** — cite for method ranking, not temperature magnitudes. — [arXiv](https://arxiv.org/pdf/2106.09512); [KIT press release](https://kit.edu/kit/english/pi_2022_021_better-forecasts-of-wind-gusts-with-ai.php)
- (PR) [BIB-OK] Demaeyer, J., and co-authors, 2023: The EUPPBench postprocessing benchmark dataset v1.0. *Earth System Science Data*, **15**(6), 2635–2653, doi:10.5194/essd-15-2635-2023 (published 28 June 2023). — [ESSD](https://essd.copernicus.org/articles/15/2635/2023/essd-15-2635-2023.html); [Bielefeld record](https://pub.uni-bielefeld.de/record/2981385)
  - [SNIPPET] ECMWF IFS forecasts 2017–2018 plus reforecasts 1997–2018 over western/central Europe, >40 variables, gridded and station parts; benchmark task = correcting ensemble 2 m temperature at the grid point nearest each station; submissions include EMOS (per station and lead time, `crch` R package), AR-EMOS, MBM, DRN, DVQR, ANET; text notes "remaining large biases" for some EMOS variants while AR-EMOS shows the smallest biases. — [ECMWF Newsletter 179](https://www.ecmwf.int/node/29045); [ESSD preprint](https://essd.copernicus.org/preprints/essd-2022-465/essd-2022-465-manuscript-version2.pdf)

**Preprints (not confirmed peer-reviewed in this session)**
- (PP) [SNIPPET] "Postprocessing of ensemble weather forecasts using permutation-invariant neural networks" (arXiv:2309.04452): on EUPPBench reforecasts, DRN mean CRPS of 0.67 K, 0.86 K and 1.19 K for three lead-time groups (short to long). — [arXiv 2309.04452](https://arxiv.org/html/2309.04452v2)
- (PP) [SNIPPET] "D-vine GAM copula based quantile regression with application to ensemble postprocessing" (arXiv:2309.05603): all post-processing models significantly outperform the raw ensemble in CRPS at more than 90% of stations. — [arXiv 2309.05603](https://arxiv.org/pdf/2309.05603)
- (PP) [SNIPPET] 2026 station-held-out study on EUPPBench: under spatial blocking the CRPS of a DRN rises by 0.147 °C relative to boosted EMOS compared with random hold-outs; authors say a robust ranking reversal is not established. — [Research Square rs-11244380](https://www.researchsquare.com/article/rs-11244380/v1)

### Inferences
- From the slide figures (raw 1.16 -> local EMOS 0.90 -> boosted EMOS 0.85 K), local EMOS gives ~22% and boosted EMOS ~27% CRPS reduction; the secondary ~29% figure for the best NN implies a CRPS near 0.82 K. So the incremental gain of NN over boosted EMOS in this benchmark is only a few percent of raw CRPS.
- A day-2 European station 2 m temperature CRPS of ~0.8–0.9 K corresponds (for a Gaussian, CRPS ~ 0.234 x sigma... i.e. sigma ~ CRPS/0.56 when perfectly calibrated and centred) to predictive sigma ~1.5 K ~ 2.7 °F, consistent with the 2.5–3.5 °F day-1 MaxT MAE reported for US guidance in Section 5 (MAE ~ 0.80 sigma for a Gaussian).
- All these benchmarks target instantaneous 2 m temperature at fixed lead times; none targets a *daily maximum over a local climate day*, which is a gap a US-station paper can claim.

### Gaps
- Exact NN-aux-emb CRPS values in Rasp & Lerch (2018) Table (from memory, [UNVERIFIED]: ~0.82 with 2015 training, ~0.78 with 2007–2015 training) were not confirmed by any snippet.
- Per-method CRPS/CRPSS table of the EUPPBench paper and its full author list were not retrieved.
- No temperature CRPS numbers were retrieved for Taillardat et al. (2016).
- No source found in this session for XGBoost/LightGBM-style (as opposed to boosted-EMOS) post-processing of US station maximum temperature with published CRPS.

---

## 3. US operational guidance: MOS, GFS MOS (MAV), NAM MOS (MET), NBM, issuance times

### Takeaway
MOS (Glahn & Lowry 1972) is multiple linear regression of station observations on NWP output; its "max temperature" predictand is a **daytime (7 a.m.–7 p.m. LST) maximum**, not a calendar-day maximum. The NBM (Craven et al. 2020; hourly cycles; probabilistic percentiles since v4.0) is now the primary NWS guidance, with core products documented as available roughly 55–70 minutes after the nominal cycle hour; precise MAV/MET release times and NBM MaxT MAE-by-lead tables could not be retrieved.

### Cited Findings

**Peer-reviewed**
- (PR) [BIB-OK] Glahn, H. R., and D. A. Lowry, 1972: The use of model output statistics (MOS) in objective weather forecasting. *Journal of Applied Meteorology*, **11**(8), 1203–1211 (doi:10.1175/1520-0450(1972)011<1203:TUOMOS>2.0.CO;2 — DOI and issue number [UNVERIFIED]). — [Glahn, MOS history 1972–2012 (AMS 2020 manuscript)](https://ams.confex.com/ams/2020Annual/webprogram/Manuscript/Paper365032/MOS%20from%201972%20to%202012_rev_2col_Feb15_2020.pdf)
  - [SNIPPET] MOS "determines a statistical relationship between a predictand and variables forecast by a numerical model at some projection time(s)". — [NWS MDL "What is MOS?"](https://vlab.noaa.gov/web/mdl/mos)
- (PR) [BIB-OK] Hamill, T. M., E. Engle, D. Myrick, M. Peroutka, C. Finan, and M. Scheuerer, 2017: The U.S. National Blend of Models for statistical postprocessing of probability of precipitation and deterministic precipitation amount. *Monthly Weather Review*, **145**(9), 3441–3463 (doi:10.1175/MWR-D-16-0331.1 — DOI [UNVERIFIED]). **Covers precipitation, not temperature.** — [NOAA Institutional Repository](https://repository.library.noaa.gov/view/noaa/28094)
- (PR) [title and DOI stem confirmed; volume/pages UNVERIFIED] Craven, J. P., D. E. Rudack, and P. E. Shafer, 2020: National Blend of Models: A statistically post-processed multi-model ensemble. *Journal of Operational Meteorology*, **8**(1), 1–14, doi:10.15191/nwajom.2020.0801. — [Readkong mirror of the article](https://www.readkong.com/page/national-blend-of-models-a-statistically-post-processed-2496992). (Cited as "Craven et al. 2020" for the purpose of the NBM in [Hamill, Stovern & Smith, NOAA repository](https://repository.library.noaa.gov/view/noaa/53339).) Note: this is in *J. Operational Meteorology* (National Weather Association), **not** *Weather and Forecasting*.
- (PR) [BIB-OK] Ruth, D. P., B. Glahn, V. Dagostaro, and K. Gilbert, 2009: The performance of MOS in the digital age. *Weather and Forecasting*, **24**, 504–519, doi:10.1175/2008WAF2222158.1. — [MDL-hosted PDF](https://vlab.noaa.gov/documents/6609493/36173392/Ruth2009ThePerformance_rev.pdf)
  - [SNIPPET] Compares MOS and gridded MOS against forecaster-produced NDFD at ~1200 CONUS stations; day 1 and day 2 MaxT MAE shown by warm (Apr–Sep) and cool (Oct–Mar) season from 0000 UTC guidance. — [MDL-hosted PDF](https://www.weather.gov/media/mdl/Ruth2009ThePerformance_rev.pdf)

**Technical notes / documentation**
- (TN) [SNIPPET] MOS max/min definitions: "The max temperature is valid during the daytime period, which is defined as 7 a.m. to 7 p.m. Local Standard Time (LST). The min temperature is valid during the nighttime period, which is defined as 7 p.m. to 8 a.m. LST. Since the standard METAR observations of the max/min temperature do not correspond to these definitions, MDL has developed an algorithm that estimates the predictand values from the 6-h max/min and hourly temperature reports." — [MDL Technical Procedures Bulletin 05-03](https://www.weather.gov/media/mdl/mdltpb05-03.pdf); [NWS "Definitions of MOS Weather Elements"](https://w2.weather.gov/mdl/mos_about_acronym)
- (TN) [SNIPPET] MAV (short-range GFS MOS) message is generated four times daily (0000, 0600, 1200, 1800 UTC), elements valid 6–72 h; the max/min date group gives only the approximate ending time of the daytime/nighttime periods; from the 0000 UTC cycle the sequence is today's max, tonight's min, tomorrow's max, tomorrow night's min. — [MDL TPB 05-03](https://vlab.noaa.gov/documents/6609493/36173388/mdltpb05-03.pdf); [MAV card](https://vlab.noaa.gov/web/mdl/mav-card)
- (TN) [SNIPPET] MAV full-text files are posted per cycle on the NCEP server as `gfsmos.YYYYMMDD/mdl_gfsmav.tCCz` (00/06/12/18Z); the extended MEX message is produced only at 0000 and 1200 UTC; GEFS MOS text products have been discontinued; a 2023 notice (SCN 23-49, GFS MOS v5.4.0) changed the MAV cycles. Archive file timestamps in that directory are the practical way to establish real release times. — [MDL, Short Range GFS MOS](https://vlab.noaa.gov/web/mdl/short-range-gfs-mos); [MDL, Extended Range GFS MOS](https://vlab.noaa.gov/web/mdl/extended-range-gfs-mos); [SCN 23-49](https://www.weather.gov/media/notification/pdf_2023_24/scn23-49_gfs_mos_v5.4.0_aaa.pdf)
- (TN) [SNIPPET] In an earlier NBM version, MaxT/MinT (and MaxRH/MinRH) were produced on the 0600 and 1800 UTC cycles out to 264 h. — [SCN 17-59 (NBM v3.0)](https://www.weather.gov/media/notification/pdfs/scn17-59nbm_3_aaf.pdf)
- (TN) [SNIPPET, dated 2005] Eta/NAM MOS (MET) was produced twice daily (00, 12 UTC). — [Maloney 2005, "Everything you wanted to know about MOS"](https://www.weather.gov/media/mdl/Maloney2005.pdf)
- (TN) [SNIPPET] NBM text products: NBH hourly (1–25 h), NBS short (3-hourly, 6–72 h), NBE extended (12-hourly, 24–192 h), NBX super-extended (12-hourly, 204–264 h), NBP probabilistic (12-hourly, 24–264 h). All bulletin times are UTC. — [NBM text products, MDL](https://vlab.noaa.gov/web/mdl/nbm-text-products); [NBM v4.2 text card](https://vlab.noaa.gov/web/mdl/nbm-textcard-v4.2)
- (TN) [SNIPPET] NBP probabilistic max/min temperature fields: TXNSD = "QMD standard deviation minimum/maximum temperature, F. Minimum is listed at 12z, and Maximum is listed at 00z"; TXNP1 = 10th percentile; TXNP2, TXNP5, TXNP7, TXNP9 = 25th, 50th, 75th, 90th percentiles of daily max/min temperature. — [NBM v4.2 text card](https://vlab.noaa.gov/web/mdl/nbm-textcard-v4.2); [SCN 22-131 (NBM v4.1)](https://www.weather.gov/media/notification/pdf2/scn22-131_nbm_v4.1.pdf)
- (TN) [SNIPPET] NBM v4.0 added probabilistic daytime maximum (MaxT) guidance; GFS MOS is one of the NBM inputs. — [SCN 20-78 (NBM v4.0)](https://weather.gov/media/notification/pdf2/scn20-78nbm_v4_aaa.pdf)
- (TN) [SNIPPET] NBM grid output: hourly through 36 h, 3-hourly to 192 h, 6-hourly to 264 h; domains CONUS, Alaska, Hawaii, Puerto Rico, Guam, Oceanic. — [NOMADS NBM description](https://nomads.ncep.noaa.gov/txt_descriptions/BLEND_txt.html)
- (TN) [SNIPPET] NBM product timing windows (UTC) published by MDL for the Core suite include "00 cycle: 00:55–01:00" and "07 cycle: 08:05–08:10", with a separate table for the 01 and 07 (long-range-input) cycles and for the QMD (quantile-mapped) suite. — [NBM documentation, MDL](https://blend.mdl.nws.noaa.gov/nbm-documentation)
- (TN) [SNIPPET] With v4.1, most cycles of NBH/NBS/NBE/NBX text bulletins were to be disseminated on average ~30 minutes earlier, while the 01, 07, 13, 19 UTC cycles ~30 minutes later. — [SCN 22-131 (NBM v4.1)](https://www.weather.gov/media/notification/pdf2/scn22-131_nbm_v4.1.pdf)
- (TN) [SNIPPET] With v4.2 "dissemination delays can be expected for many of the quantile mapped products with shorter delays for a majority of the NBM core products". — [SCN 24-41 (NBM v4.2)](https://www.weather.gov/media/notification/pdf_2023_24/scn24-41_nbm_v4.2.pdf)
- (TN) [SNIPPET] NBM version chronology has service change notices for v4.2 (SCN 24-41) and v4.3 (SCN 25-34), and a 2025 public notice soliciting comments on v5.0 (PNS 25-45). — [SCN 25-34](https://www.weather.gov/media/notification/pdf_2025/scn25-34_upgradeNBM_V4.3.pdf); [PNS 25-45](https://www.weather.gov/media/notification/pdf_2025/pns25-45_soliciting_comments_NBM_v5.0.pdf)
- (WEB) [SNIPPET, single secondary source] "As of May/2026, the NBM model is now at version 5.0." — [LuckGrib NBM page](https://luckgrib.com/models/nbm_conus/)
- (TN) [SNIPPET] NBM operational files have 1–2 day retention on NOMADS; the long archive is on AWS Open Data. — [NOMADS](https://nomads.ncep.noaa.gov/); [AWS registry: NOAA NBM](https://registry.opendata.aws/noaa-nbm/)
- (TN) [SNIPPET] NBM v1 temperature elements (2 m T, dew point, daytime max, nighttime min) used MAE-based weighting of bias-corrected inputs downscaled to the 2.5 km NDFD grid; MAE-weighted blend beat equal weights. — [Veenhuis 2015 MDL presentation](https://www.weather.gov/media/mdl/Veenhuis_Presentation2015.pdf)
- (TN) [SNIPPET] NBM v2.0 verification: at stations NBM was best at all projections; MAE comparable to NDFD and WPC. NBM gridded verification uses MAE and bias with URMA as truth. — [AMS 2017 NBM verification slides](https://www.weather.gov/media/mdl/AMS2017-NBMVerification.pdf); [Rudack, AMS 2020 NBM history](https://ams.confex.com/ams/2020Annual/webprogram/Manuscript/Paper364390/AMS%20Extended%20Abstract%20_2020_NBM-History-11-25-19._Figures-atEnd_DB.pdf)

### Inferences
- The NBP "maximum listed at 00Z" and the MOS "7 a.m.–7 p.m. LST" definition are both *daytime-window* maxima. (The exact NBM MaxT window — commonly described as 1200–0600 UTC for CONUS — was **not** confirmed in this session; see Gaps.) Any model that feeds these fields into a climate-day (midnight–midnight LST) settlement variable needs an explicit adjustment (Section 6).
- For point-in-time back-testing, a conservative availability assumption for NBM core station text is cycle hour + ~60–70 minutes, with quantile-mapped/probabilistic (NBP-type) products later, and the 01/07/13/19 UTC cycles later still. The paper should state the lag assumption explicitly and, if possible, use archive file timestamps (AWS) rather than nominal cycle times.
- Since NBM changed versions at least three times in 2020–2026 (v4.0, v4.1, v4.2, v4.3, and reportedly v5.0), verification statistics are not stationary across a multi-year sample.

### Gaps
- **MAV/MET real-world release times** after cycle were not found in any retrieved snippet, in two separate extended searches. Background knowledge only ([UNVERIFIED]): GFS MOS MAV text is typically available ~4–4.5 h after cycle time (e.g. ~0400–0430 UTC for 00Z), NAM MOS MET ~3 h after cycle. Must be verified against MDL/NCEP production-status pages or archive timestamps.
- Current status of NAM MOS (MET) in 2026 (whether still produced, and at what cycles) not confirmed; the only source found is from 2005.
- Exact NBM MaxT/MinT valid-window definitions for v4.x/v5.0 and the complete per-cycle timing table from blend.mdl.nws.noaa.gov could not be opened (hosts blocked).
- **NBM MaxT MAE by lead time**: no numeric table retrieved from Craven et al. (2020) or MDL verification pages.
- Whether Craven et al. (2020) is volume 8, pp. 1–14 is from memory; only the title and DOI stem were confirmed.

---

## 4. Proper scoring rules and verification

### Takeaway
The standard toolkit is: CRPS and logarithmic score as strictly proper rules for predictive distributions (Gneiting & Raftery 2007); calibration-sharpness diagnostics with PIT histograms (Gneiting, Balabdaoui & Raftery 2007); Brier score with Murphy's reliability–resolution–uncertainty decomposition; reliability diagrams with resampled consistency bars (Bröcker & Smith 2007); and, for integer-valued outcomes such as whole-°F highs, the discrete ranked probability score and non-randomised PIT (Czado, Gneiting & Held 2009).

### Cited Findings

**Peer-reviewed**
- (PR) [BIB-OK] Gneiting, T., and A. E. Raftery, 2007: Strictly proper scoring rules, prediction, and estimation. *Journal of the American Statistical Association*, **102**(477), 359–378 (doi:10.1198/016214506000001437 — DOI [UNVERIFIED]). — [MaRDI record](https://portal.mardi4nfdi.de/wiki/Publication:60263); [Heidelberg library record](https://heibib.ub.uni-heidelberg.de/search/Record/1628649828)
  - [SNIPPET] Covers theory of proper scoring rules on general probability spaces; logarithmic, spherical and quadratic scores for densities; CRPS for predictive CDFs; optimum-score estimation; and the interval score for interval forecasts. — [DTIC technical-report version](https://apps.dtic.mil/sti/pdfs/ADA459827.pdf)
- (PR) [BIB-OK] Gneiting, T., F. Balabdaoui, and A. E. Raftery, 2007: Probabilistic forecasts, calibration and sharpness. *Journal of the Royal Statistical Society: Series B*, **69**(2), 243–268 (doi:10.1111/j.1467-9868.2007.00587.x — DOI [UNVERIFIED]). — [RePEc record](https://econpapers.repec.org/RePEc:bla:jorssb:v:69:y:2007:i:2:p:243-268); [UW PDF](https://sites.stat.washington.edu/people/raftery/Research/PDF/Gneiting2007jrssb.pdf)
  - [SNIPPET] Proposes the paradigm "maximizing the sharpness of the predictive distributions subject to calibration"; tools: PIT histogram, marginal calibration plots, sharpness diagram, proper scoring rules. — [RePEc record](https://econpapers.repec.org/RePEc:bla:jorssb:v:69:y:2007:i:2:p:243-268)
- (PR) [BIB-OK] Bröcker, J., and L. A. Smith, 2007: Increasing the reliability of reliability diagrams. *Weather and Forecasting*, **22**(3), 651–661, doi:10.1175/WAF993.1. — [LSE Research Online](https://researchonline.lse.ac.uk/id/eprint/22217); [LSE-hosted PDF](https://www.lse.ac.uk/CATS/Assets/PDFs/Publications/Papers/2007/73-IncreasingReliabilityDiagrams-2006-Brocker-Smith.pdf)
  - [SNIPPET] Introduces a resampling method assigning **consistency bars** to observed frequencies (the range expected if the forecasts were reliable, given the bin populations), plus an alternative display on probability paper. — [LSE Research Online](https://researchonline.lse.ac.uk/id/eprint/22217)
- (PR) [existence and content confirmed; volume/pages UNVERIFIED] Murphy, A. H., 1973: A new vector partition of the probability score. *Journal of Applied Meteorology*, **12**(4), 595–600. — described as the first decomposition of the mean Brier score into reliability (miscalibration), resolution (discrimination) and uncertainty in [Dimitriadis et al., arXiv 2005.01835](https://ar5iv.arxiv.org/html/2005.01835)
- (PR) [BIB-OK] Czado, C., T. Gneiting, and L. Held, 2009: Predictive model assessment for count data. *Biometrics*, **65**(4), 1254–1261, doi:10.1111/j.1541-0420.2009.01191.x. — [R `surveillance` scores documentation](https://search.r-project.org/CRAN/refmans/surveillance/html/scores.html); [R `tscount` scoring documentation](https://search.r-project.org/CRAN/refmans/tscount/html/scoring.html)
  - [SNIPPET] Toolbox for "any type of ordered discrete outcomes": non-randomised PIT histogram, marginal calibration diagram, proper scoring rules. Discrete ranked probability score: RPS(P, x) = sum over integers k of {P(X <= k) - 1(x <= k)}^2. — [R `surveillance` scores documentation](https://search.r-project.org/CRAN/refmans/surveillance/html/scores.html)

### Inferences
- Because settlement highs are whole °F, the CRPS of a discrete predictive distribution on the integer lattice equals the discrete RPS with unit bin width (sum of squared CDF differences at each integer threshold); this gives a score in °F directly comparable with MAE (CRPS reduces to absolute error for a point forecast). A market-implied distribution over bracket contracts can be scored with the same RPS after mapping brackets to cumulative thresholds, though brackets coarser than 1 °F make it a coarsened RPS, so both forecasts should be coarsened to the market's bracket partition for a like-for-like comparison.
- Standard (randomised or continuous) PIT histograms are inappropriate for integer outcomes; use the non-randomised PIT of Czado et al. (2009).
- With one observation per city-day and strongly unequal bin populations, reliability diagrams for bracket probabilities should carry Bröcker–Smith consistency bars rather than naive binomial error bars.

### Gaps
- Murphy (1973) volume/page details are from memory and should be checked against the AMS journal site.
- Not retrieved in this session (relevant, [UNVERIFIED] bibliographic recollections to check): Hersbach (2000, *Wea. Forecasting* 15, 559–570) CRPS decomposition; Dimitriadis, Gneiting & Jordan (2021, *PNAS* 118, e2016191118) CORP reliability diagrams (the arXiv 2005.01835 preprint surfaced in search); Diebold & Mariano (1995) test for equal predictive accuracy; Jordan, Krüger & Lerch (2019, *J. Stat. Software* 90(12)) `scoringRules` package.

---

## 5. Typical accuracy of day-ahead / same-day maximum temperature forecasts at US stations; value of nowcasting

### Takeaway
The only concrete US MAE numbers retrieved are from the Baars & Mass work: total (max+min, all periods to ~60 h) MAE of 3.64 °F for NWS forecasters, 3.48 °F for consensus MOS and 3.63 °F for GFS(AVN)-based MOS in 2003. The widely quoted "roughly 2.5–3 °F at day 1" for modern guidance could not be confirmed with a citable number in this session; LAMP literature confirms qualitatively that observation-based updates beat MOS in the first hours and converge to it later.

### Cited Findings

**Peer-reviewed**
- (PR) [bibliographic details partly UNVERIFIED] Baars, J. A., and C. F. Mass, 2005: Performance of National Weather Service forecasts compared to operational, consensus, and weighted model output statistics. *Weather and Forecasting*, **20**, 1034–1047 (pages/DOI doi:10.1175/WAF896.1 from memory). — [UW-hosted manuscript](https://atmos.uw.edu/~jbaars/mvn_paper/mvn_paper_v9_withjpgs.pdf)
  - [SNIPPET] 29 US locations, 1 Aug 2003–1 Aug 2004; consensus MOS = simple average of GFS, Eta and NGM MOS; weighted MOS uses minimum-variance weights; human forecasters are most skilful relative to MOS on day 1 and when temperatures depart strongly from climatology. Uses the MOS 7 a.m.–7 p.m. / 7 p.m.–8 a.m. definitions for verification. — [AMS 2005 conference abstract](https://ams.confex.com/ams/WAFNWP34BC/webprogram/Paper93978.html); [UW extended abstract](https://atmos.uw.edu/~jbaars/mvn_paper/mvn_extended.htm)
- (PR) Ruth et al. (2009) — see Section 3; day-1/day-2 MaxT MAE by season at ~1200 stations (values not retrieved). — [MDL-hosted PDF](https://www.weather.gov/media/mdl/Ruth2009ThePerformance_rev.pdf)

**Technical notes / conference papers**
- (TN) [SNIPPET] Baars & Mass 2004 precursor (30 stations, July–Nov 2003): total MAE 3.64 °F (NWS), 3.48 °F (consensus MOS), 3.63 °F (AVN/GFS MOS), combining max and min temperatures over all forecast periods; individual MOS products had higher MAE than NWS and consensus MOS for all MAX-T periods. — [AMS 2004 extended abstract](https://ams.confex.com/ams/pdfpapers/70832.pdf); [UW extended abstract](https://atmos.uw.edu/~jbaars/mvn_paper/mvn_extended.htm)
- (TN) [BIB-OK as conference paper] Huntemann, T. L., D. E. Rudack, and D. P. Ruth, 2015: Forty years of NWS forecasts: Past performance and future advances. *Harry R. Glahn Symposium, 95th AMS Annual Meeting*, Phoenix, AZ, paper 449. — [AMS preprint](https://ams.confex.com/ams/95Annual/webprogram/Manuscript/Paper258606/Huntemann_449_NDFD-GFSMOS-ECMWFMOS_preprint.pdf); [MDL copy](https://www.weather.gov/media/mdl/AMSGlahnSymp2015_Huntemann_paper.pdf)
  - [SNIPPET] Four decades of official NWS max/min temperature and 12-h PoP forecasts vs MOS out to ~60 h; skill of both NWS forecasts and guidance "has increased significantly since the late 1960's and early 1970's"; recent two years compare NDFD, GFS MOS and ECMWF MOS by MAE. — [AMS abstract](https://ams.confex.com/ams/95Annual/webprogram/Paper258606.html)
- (TN) [SNIPPET] NWS NDFD verification: MAE = mean |forecast − observation|; "Daytime maximum temperature is defined as the highest temperature observed from 7 AM to 7 PM LST." — [NDFD verification help](https://sats.nws.noaa.gov/~verification/ndfd/help.html)
- (TN) [SNIPPET] Single-site study (Mount Washington, KMWN, 2024): GFS MOS and NAM MOS close in MAE, NBM trailing by ~0.5 °F (an extreme summit site; not generalisable). — [Elms & Garside 2024](https://mountwashington.org/wp-content/uploads/2024/08/KMWN_MOS_Verification.pdf)
- (TN) [SNIPPET] CBRFC (2018) comparison of GFS MOS, NBM and bias-corrected NBM temperatures for lead days 1–10: MOS ("MDL forecast") generally had the largest errors. — [CBRFC NBM temperature project](https://www.cbrfc.noaa.gov/present/projects/NBM_Temperature.pdf)
- (PR) [bibliographic details UNVERIFIED] Ghirardelli, J. E., and B. Glahn, 2010: The Meteorological Development Laboratory's aviation weather prediction system. *Weather and Forecasting*, **25**, 1027–1051. — [MDL-hosted PDF](https://www.weather.gov/media/mdl/pub/Ghirardelli_Glahn_MDLsLAMP_2010.pdf)
  - [SNIPPET] LAMP combines the latest surface observations with MOS and simple models, and is designed to improve on both MOS and persistence; "LAMP outperforms persistence in the early period and trends towards MOS at the end of the period"; in the earlier system LAMP and persistence were about equally skilful at 1 h, with persistence deteriorating rapidly afterwards. — [Ghirardelli SAWS8 2019 slides](https://www.weather.gov/media/psr/Ghiradelli%20SAWS8_201906_LAMP_Ghirardelli_final.pdf); [Glahn 2004 LAMP paper](https://weather.gov/media/mdl/Glahn2004NewandImproved.pdf)

**Preprint directly on the paper's topic (check carefully)**
- (PP) [existence, author, date confirmed by search; content SNIPPET only] Crosier, A. W., 2026: Prediction markets beat the weather forecast on tomorrow's high temperature. arXiv:2609.23969 (posted 21 Sep 2026). — [arXiv abstract](https://arxiv.org/abs/2609.23969)
  - [SNIPPET] Uses Kalshi daily-high markets for seven US cities over ~five years, extracting an hourly market-implied forecast; concludes the market's forecast of tomorrow's high is more accurate than public forecasts (NBM, ECMWF and others) combined; "the National Blend travels four times further toward the market between its postings than the market travels toward the NBM"; market advantage smallest in Miami; advantage grows through the target day as observations arrive. — [arXiv abstract](https://arxiv.org/abs/2609.23969); [NextPredict coverage](https://nextpredict.io/market-news/industry/study-kalshi-weather-markets-outperform-public-forecasts/); [John Lothian News](https://johnlothiannews.com/prediction-markets-beat-weather-models-in-temperature-study-interactive-brokers-brown-says/)
  - [SNIPPET] States that NBM, NDFD and GFS MOS daily-max fields are daytime maxima excluding overnight hours, and that on **4.6% of days** in its panel the settlement high fell outside that window; patched by combining MOS with hourly guidance and observed temperatures since local midnight. — [arXiv PDF](https://arxiv.org/pdf/2609.23969)

### Inferences
- Early-2000s total max/min MAE of ~3.5 °F out to 60 h, combined with the documented steady improvement of guidance since then, is consistent with (but does not prove) a present-day day-1 MaxT MAE in the ~2.5–3 °F range for NBM/MOS; the paper should compute this directly on its own station sample rather than cite a number.
- The LAMP evidence and the Crosier preprint both imply that on the target day, a forecast conditioned on observations (running maximum since local midnight, latest temperature, hours of heating remaining) should dominate any cycle-based guidance; the observed running max is also a hard lower bound on the settlement value, which truncates the predictive distribution from below.
- The Crosier (2026) preprint is the closest prior work to the planned paper and must be addressed in Related Work; it is a non-peer-reviewed preprint and its claims were seen only through search snippets.

### Gaps
- **No citable modern numeric MAE for day-1 MaxT (NBM v4.x/v5.0, NDFD, GFS MOS)** was retrieved; the NWS verification site (sats.nws.noaa.gov) and Huntemann et al. / Ruth et al. figures hold them but were unreachable.
- No peer-reviewed study was found quantifying the skill gain from using the observed running maximum for same-day daily-high prediction at ASOS stations.
- Baars & Mass (2005) max-temperature-only MAE values not retrieved.

---

## 6. Midnight / non-diurnal highs and the daytime-max vs climate-day definition mismatch

### Takeaway
Guidance "MaxT" (MOS, NDFD, NBM) is a daytime (7 a.m.–7 p.m. LST) maximum, whereas the settlement-relevant CLI/DSM daily maximum covers the full local-standard-time calendar day (00:00–23:59 LST). The only quantification found is a 2026 preprint reporting that 4.6% of city-days had the climate-day high outside the daytime window; no peer-reviewed climatology of "midnight highs" was found.

### Cited Findings
- (TN) [SNIPPET] MOS max = 7 a.m.–7 p.m. LST; min = 7 p.m.–8 a.m. LST; because METAR max/min groups do not correspond to these windows, MDL estimates the predictand from 6-h max/min and hourly temperatures. — [MDL TPB 05-03](https://www.weather.gov/media/mdl/mdltpb05-03.pdf); [NWS "Definitions of MOS Weather Elements"](https://w2.weather.gov/mdl/mos_about_acronym)
- (TN) [SNIPPET] NDFD verification uses the same 7 AM–7 PM LST daytime maximum definition. — [NDFD verification help](https://sats.nws.noaa.gov/~verification/ndfd/help.html)
- (TN) [SNIPPET] The ASOS Daily Summary Message (DSM) covers 00:00–23:59 LST; the 24-hour max/min group in the midnight-LST METAR is usually transmitted before 23:59 LST, so the two can differ slightly. — [IEM, "Wagering on ASOS Temperatures"](https://mesonet.agron.iastate.edu/onsite/news.phtml?id=1469)
- (TN) [SNIPPET] WPC defines the national daily high as the highest reliable temperature "between LOCAL midnight to midnight". — [WPC national high/low discussion](https://www.wpc.ncep.noaa.gov/discussions/hpcdiscussions.php?disc=nathilo)
- (TN) [SNIPPET] CLI sample products report the day's maximum with its time of occurrence in LST (e.g. "MAXIMUM 66 216 PM"), so the time of the high — and hence midnight-high days — can be identified from the CLI itself. — [NWS CLI product example (DEN)](https://forecast.weather.gov/product.php?site=NWS&product=CLI&issuedby=DEN)
- (TN) [SNIPPET] NWS Chicago FAQ: "The observation period for a calendar day spans from midnight to midnight local standard time. This does not change during daylight saving time"; daily highs/lows can occur between METAR reports because ASOS records continuously. — [NWS LOT, Weather Observations and Climate Products FAQ](https://www.weather.gov/lot/weather_observations_faq)
- (TN) [SNIPPET] NWS Quad Cities (F-6 explainer) and IEM: the climate day is midnight-to-midnight standard time, i.e. 1 a.m. to 1 a.m. during daylight time; ASOS internal clocks are not adjusted for daylight time; times of the high/low in climate reports are always in LST (described by NWS LOX as a national standard). — [NWS DVN, How to read the F-6](https://www.weather.gov/dvn/Climate_Data); [IEM CLI table](https://www.mesonet.agron.iastate.edu/nws/clitable.php); [IEM ASOS precipitation note](https://mesonet.agron.iastate.edu/ASOS/precipnote.phtml); [NWS LOX](https://www.weather.gov/index.php/lox/asostemperature)
- (TN) [SNIPPET] NBM max/min are "calibrated, probabilistic 18-hour maximum and minimum 2-meter temperatures", "roughly equivalent to a 'daytime maximum temperature' and 'nighttime minimum temperature'"; the NBM valid time is the end of the period. (So NBM MaxT is an 18-h window, wider than the 12-h MOS 7 a.m.-7 p.m. window, but still not the 24-h climate day.) — [MDL, Description of Field-Selected Algorithms for NBM](https://vlab.noaa.gov/documents/6609493/7858320/Description_of_Field-Selected_Algorithms_for_National_Blend_of_Models.pdf)
- (TN) [SNIPPET] IEM climate feature: there is an increased chance of the daily high occurring at midnight in the winter season; the high otherwise typically occurs around 3-4 p.m. local time (Iowa); the feature excluded midnight-set highs from its plot rather than counting them. — [IEM features tagged "climate"](http://mesonet.agron.iastate.edu/onsite/features/tags/climate.html)
- (TN) [SNIPPET] IEM CLI audit tool compares CLI values with METAR-derived values and notes the timing of the METAR just before midnight at the period boundary is sometimes ambiguous. — [IEM CLI audit](https://mesonet.agron.iastate.edu/nws/cli-audit/)
- (TN) [SNIPPET] WPC national product: daily high = local midnight to midnight, but daily low = local noon of the prior day to noon of the report date (a third, different window convention). — [WPC national high/low](https://www.wpc.ncep.noaa.gov/national_highlow)
- (PP) [SNIPPET] Crosier (2026): daytime-max guidance fields miss the settlement high on 4.6% of days across seven Kalshi cities (~5 years). — [arXiv 2609.23969](https://arxiv.org/pdf/2609.23969)
- (WEB) [SNIPPET] Illustration of an extreme post-frontal day (11 Nov 1911 "Great Blue Norther"-type case: high >= 81 °F around 3:45 pm, 10 °F by midnight), showing how frontal passages decouple daily extremes from the diurnal cycle. — [Weather Underground, "Same-day record high and low temperatures"](https://www.wunderground.com/blog/weatherhistorian/sameday-record-high-and-low-temperatures.html)

### Inferences
- The climate day is kept in **local standard time year-round** (1 a.m.–1 a.m. clock time during DST; sourced above). A "midnight high" can occur at either end: just after 00:00 LST behind a cold front, or late evening LST under warm advection (inference).
- Three windows are in play: MOS/NDFD 12-h daytime (7 a.m.–7 p.m. LST), NBM 18-h "daytime" max, and the 24-h LST climate day used by DSM/CLI. NBM's wider window should miss fewer non-diurnal highs than MOS, but neither equals the settlement variable.
- The 4.6% figure will be strongly seasonal and site-dependent (higher in cool-season, frontal climates such as Chicago/New York/Denver; lower in Miami/Los Angeles); a paper can contribute a station-by-month table of this frequency computed from CLI time-of-max fields or 1-/5-minute ASOS data — an apparent literature gap.
- A principled forecast for the climate-day max is max(observed/forecast temperature at 00:00–07:00 LST, daytime MaxT guidance, forecast temperature 19:00–23:59 LST), which requires hourly guidance (NBH/NBS hourly temperature, HRRR/GFS hourly 2 m T) in addition to the MaxT field.

### Gaps
- **No peer-reviewed paper quantifying midnight/non-diurnal highs or the daytime-max vs calendar-day-max discrepancy at US stations was found.** This is a genuine gap rather than a search failure only in the sense that two differently-phrased extended searches returned nothing peer-reviewed; a targeted search of AMS journals (e.g. on "time of observation bias", Karl et al. 1986; Janis 2002 on observation-time effects — both [UNVERIFIED], from memory) may yield adjacent literature.
- NBM's MaxT window is confirmed only as "18-hour"; the exact UTC bounds (commonly stated as 1200–0600 UTC for CONUS, [UNVERIFIED]) were not found in any snippet.
- NWS Instruction 10-1004's exact wording on the climate day could not be read (weather.gov blocked); the LST convention is sourced from WFO FAQ pages and IEM instead.

---

## 7. Settlement data quality: ASOS measurement/reporting precision, CLI derivation, rounding

### Takeaway
ASOS computes a running 5-minute average temperature each minute, reports it in whole °F internally, and derives the calendar-day (LST) max/min from those values; the DSM and then the CLI carry that whole-°F maximum. Public feeds lose information: routine/5-minute METAR bodies carry whole °C, hourly METARs add a tenths-°C T-group, so °F values reconstructed from METARs can differ from the CLI by ±1 °F (or more versus hourly-only maxima).

### Cited Findings

**Technical documentation**
- (TN) [BIB-OK as document] NOAA/NWS, 1998: *Automated Surface Observing System (ASOS) User's Guide*. National Oceanic and Atmospheric Administration, Department of Defense, Federal Aviation Administration, U.S. Navy, March 1998. — [NTSB-hosted copy](https://data.ntsb.gov/Docket/Document/docBLOB?ID=9019443&FileExtension=pdf&FileName=attachment3_ASOSmasterpdffrom1998-Rel.pdf); [NWS table of contents](https://www.weather.gov/media/asos/aum-toc.pdf)
  - [SNIPPET] The hygrothermometer is sampled about six times per minute; 1-minute averages are formed and **5-minute averages are computed once each minute** provided at least four valid 1-minute averages exist in the past five minutes; if not, the most recent 5-minute average within the past 15 minutes is used. Once each minute ASOS computes the highest and lowest ambient temperature so far for the current calendar day. — [ASOS User's Guide, Yumpu page 20](https://www.yumpu.com/en/document/view/24842885/automated-surface-observing-system-asos-users-guide/20)
- (TN) [SNIPPET] NWS Los Angeles: the ASOS sensor records air temperature approximately every 10 seconds; readings are averaged and stored internally **in whole degrees Fahrenheit every minute**; the 5-minute observation "only has a precision to the nearest whole degree Celsius and may not match what is being tracked internally". — [NWS LOX, ASOS temperature explainer](https://www.weather.gov/lox/asostemperature)
- (TN) [SNIPPET] NWS Chicago FAQ: ASOS's stored °F temperatures are converted to °C before dissemination in METARs; the METAR carries whole-°C values in the body and tenths-°C values (T-group) so the original °F value can be recovered on back-conversion. — [NWS LOT, Weather Observations and Climate Products FAQ](https://www.weather.gov/lot/weather_observations_faq)
- (TN) [SNIPPET] Iowa Environmental Mesonet: "official ASOS temperatures that go into 'daily' max/min summaries are 2 minute averages of 2-5 second sampled data reported in integer (whole degree) Fahrenheit"; IEM ingests the DSM, which "tends to come before the CLI and has a reliable max/min temperature", and also uses the 6-hour METAR max/min groups. — [IEM, "Wagering on ASOS Temperatures"](https://mesonet.agron.iastate.edu/onsite/news.phtml?id=1469). **Conflict:** IEM says "2 minute averages" whereas the ASOS User's Guide and the IBKR explainer say 5-minute averages; treat the ASOS User's Guide as primary.
- (TN) [SNIPPET] IEM METAR dataset notes: the feed is in METAR format, so transmitted temperatures are whole °C, "but sometimes the METAR T-group is included, so there is enough added precision to reliably convert back to whole degree Fahrenheit". — [IEM METAR dataset documentation](https://mesonet.agron.iastate.edu/info/datasets/metar.html)
- (TN) [SNIPPET] METAR 6-hourly max/min groups: 1snTxTxTx / 2snTnTnTn in tenths °C at 00, 06, 12, 18 UTC (e.g. 10183 = +18.3 °C? — the sign digit convention is 0 = positive, 1 = negative, so check the example before quoting). — [NWS METAR decode key](https://www.weather.gov/media/wrh/mesowest/metar_decode_key.pdf)
- (TN) [SNIPPET] 5-minute ASOS data provide temperature only in whole °C (e.g. 29 °C), versus hourly observations usually in tenths (e.g. 28.7 °C). — [MesoWest/Univ. of Utah, NWS/FAA station max/min discussion](https://mesowest.utah.edu/html/help/nws_station_maxmin_discussion.html)
- (TN) [BIB-OK as directive] NWS Instruction 10-1004, *Climate Records* (under NWSPD 10-10, Climate Services); current version dated 1 Oct 2024 with change of 5 June 2025. — [NWSI 10-1004 current](https://www.weather.gov/media/directives/010_pdfs/pd01010004curr.pdf)
  - [SNIPPET] The CLI gives climatological data for each day; older editions state the AWIPS climate program uses the ASOS **Daily Summary Message (DSM)** to produce the CLI; the CLI is issued at least twice daily for each ASOS LCD site, with an early-evening report and a next-morning final. — [NWSI 10-1004 (2011 edition, archived)](https://www.weather.gov/media/directives/010_pdfs_archived/pd01010004c.pdf); [NWSI 10-1004 (2008 edition, archived)](https://www.weather.gov/media/directives/010_pdfs_archived/pd01010004b.pdf)

**Web / vendor explainer (non-peer-reviewed, but directly on point)**
- (WEB) [SNIPPET] Interactive Brokers, "Nuances in the calculations of daily temperature market values": the CLI high "is calculated as the maximum of the 5-minute running mean, rounded to the nearest degree Fahrenheit". Worked example: a 30.6 °C reading rounds to 31 °C in a 5-minute METAR, converts to 87.8 °F and rounds to 88 °F; on that day the NWS Time Series Viewer showed 88 °F, the CLI 87 °F, and the maximum of hourly METARs 86 °F. — [IBKR Campus](https://www.interactivebrokers.com/campus/traders-insight/ibkr-climate-energy/nuances-in-the-calculations-of-daily-temperature-market-values/)

**Peer-reviewed**
- (PR) [BIB-OK] Rhines, A., M. P. Tingley, K. A. McKinnon, and P. Huybers, 2015: Decoding the precision of historical temperature observations. *Quarterly Journal of the Royal Meteorological Society*, **141**(693), 2923–2933, doi:10.1002/qj.2612. — [Harvard DASH](https://dash.harvard.edu/handle/1/32097099); [author PDF](https://phuybers.sites.fas.harvard.edu/Doc/Rhines_QJRMS2015.pdf)
  - [SNIPPET] In GHCN-Daily (644 million observations), most archived temperatures are misaligned with the original measurements because of rounding in °F, conversion to °C and re-rounding; **63% of samples are biased by double rounding**; average absolute bias correction 0.018 °C; average inferred precision 0.41 °C although data are archived at 0.1 °C; quantile regression and similar methods are sensitive to this finite precision. — [Penn State record](https://pure.psu.edu/en/publications/decoding-the-precision-of-historical-temperature-observations/); [author PDF](https://phuybers.sites.fas.harvard.edu/Doc/Rhines_QJRMS2015.pdf)

### Inferences
- A whole-°C 5-minute value maps to a 1.8 °F-wide interval, so each whole-°C reading is compatible with two (occasionally one) whole-°F values; intraday tracking of the running maximum from 5-minute METARs is therefore ambiguous by ±1 °F, whereas hourly T-group values (0.1 °C = 0.18 °F) determine the whole-°F reading uniquely — but only at the reporting minute, so they can miss the true 5-minute-average peak between hourlies. This is exactly the 88 / 87 / 86 °F pattern in the IBKR example.
- The settlement variable is thus an integer-rounded maximum of a smoothed (5-minute mean) series: the appropriate predictive distribution is discrete on whole °F, and continuous model output should be integrated over [k − 0.5, k + 0.5) °F to obtain bracket probabilities.
- The maximum of 6-hourly METAR max groups (tenths °C, at 00/06/12/18 UTC) gives an independent near-real-time bound on the climate-day max but is aligned to UTC synoptic windows, not the LST climate day.

### Gaps
- The exact ASOS algorithm wording on rounding of the daily max to whole °F (and the round-half-up convention), and the sensor accuracy specification (from memory, [UNVERIFIED]: RMSE 0.9 °F / max error 1.8 °F over −58 to +122 °F), were not confirmed from the ASOS User's Guide.
- Conflict between "2-minute" (IEM) and "5-minute" (ASOS User's Guide, IBKR) averaging remains unresolved by a primary document read.
- No peer-reviewed paper was found specifically on rounding effects in ASOS/CLI daily maxima for contract settlement; Rhines et al. (2015) is the closest (GHCN-Daily double rounding).
- How quality-control edits by WFO staff can revise a CLI maximum after first issuance was not documented in retrieved snippets.

---

## 8. Open-Meteo historical-forecast / previous-runs archives as a point-in-time data source

### Takeaway
Open-Meteo offers three distinct archives: the Historical Forecast API (runs stitched into one continuous short-lead series — not point-in-time), the Previous Runs API (values at fixed 1–7-day lead offsets, mostly from January 2024; GFS 2 m temperature from March 2021), and the Single Runs API (individual model runs addressed by a `run` parameter). There is no peer-reviewed paper; the citable reference is the Zenodo software record (Zippenfenig 2023).

### Cited Findings
- (TN, software citation) [BIB-OK] Zippenfenig, P., 2023: *Open-Meteo.com Weather API* [Computer software]. Zenodo. https://doi.org/10.5281/ZENODO.7970649 (concept DOI; versioned records include doi:10.5281/zenodo.8112599 for v0.2.69 and a v1.4.0 record dated 31 Dec 2024). — [Open-Meteo licence page](https://open-meteo.com/en/licence); [Zenodo 8112599](https://zenodo.org/records/8112599); [Zenodo 14582479](https://zenodo.org/records/14582479)
- (TN) [SNIPPET] Previous Runs API: `temperature_2m_previous_day1` returns the value predicted 24 hours before the valid time, `_previous_day2` 48 hours before, and so on up to day 7; it uses the same models as the forecast API. — [Previous Runs API docs](https://open-meteo.com/en/docs/previous-runs-api)
- (TN) [SNIPPET] Previous Runs coverage: "Most models are archived from January 2024. GFS 2 m temperature extends back to March 2021." — [Previous Runs API docs](https://open-meteo.com/en/docs/previous-runs-api); [Open-Meteo blog, "Weather forecasts from previous model runs"](https://openmeteo.substack.com/p/weather-forecasts-from-previous-model-runs)
- (TN) [SNIPPET] Short-range models offer fewer offsets (e.g. UKV 2 km has a 2-day horizon, so only `previous_day1` exists). — [Open-Meteo GitHub discussion #1607](https://github.com/open-meteo/open-meteo/discussions/1607)
- (TN) [SNIPPET] Historical Forecast API: stitches successive model runs into one continuous time series; served from the separate host `historical-forecast-api.open-meteo.com`; archives the same high-resolution models. — [Historical Forecast API docs](https://open-meteo.com/en/docs/historical-forecast-api); [Open-Meteo blog, "Introducing the Historical Forecast API"](https://openmeteo.substack.com/p/introducing-the-historical-forecast)
- (TN) [SNIPPET] Single Runs API: preserves the original run structure; endpoint `https://single-runs-api.open-meteo.com/v1/forecast` takes the forecast-API parameters plus a required `run` parameter; one docs snippet states "ECMWF IFS HRES at 9 km is archived from March 2024; all other models from 2nd of April 2026" (the search tool attributed this ambiguously — it most plausibly refers to the Single Runs archive; **verify**). — [Single Runs API docs](https://open-meteo.com/en/docs/single-runs-api); [Open-Meteo blog, "Single Runs API"](https://openmeteo.substack.com/p/single-runs-api)

### Inferences
- For a prediction-market back-test, the **Historical Forecast API is not point-in-time**: each valid hour is filled from the most recent run(s), with unspecified effective lead (a few hours), and it carries no issuance timestamp — using it as a "day-ahead forecast" leaks information. The Previous Runs API is closer to point-in-time, but a "previous_day1" value is defined by a 24-h offset from *valid time*, not by a known run initialisation and public-availability time; exact information sets at a given market timestamp require the Single Runs API (only from 2024/2026) or the primary archives (NOAA NBM/GFS/HRRR on AWS with file timestamps).
- Open-Meteo values are grid-point interpolations (with elevation downscaling) of raw NWP, not station-calibrated guidance; they are inputs to post-processing, not substitutes for MOS/NBM station forecasts.
- Citing Open-Meteo requires the Zenodo software DOI plus citations of the underlying model providers (NOAA GFS/HRRR, ECMWF IFS, etc.), per the licence page.

### Gaps
- Model-by-model start dates, the exact stitching rule (which lead hours of each run are used) in the Historical Forecast API, and the exact dissemination latency Open-Meteo applies were not retrievable (open-meteo.com blocked).
- No peer-reviewed description or validation of Open-Meteo archives was found.
- Whether Open-Meteo exposes NBM as a model, and whether its `daily=temperature_2m_max` aggregates over local calendar day in the requested timezone (DST-observing, hence differing by one hour from the LST climate day in summer), were not confirmed in this session — both matter for settlement alignment.

---

## Consolidated reference list (status-tagged)

**Peer-reviewed journal articles and books**
1. Baars, J. A., and C. F. Mass, 2005: Performance of National Weather Service forecasts compared to operational, consensus, and weighted model output statistics. *Wea. Forecasting*, 20, 1034–1047. [title confirmed; vol/pages UNVERIFIED] — https://atmos.uw.edu/~jbaars/mvn_paper/mvn_paper_v9_withjpgs.pdf
2. Bröcker, J., and L. A. Smith, 2007: Increasing the reliability of reliability diagrams. *Wea. Forecasting*, 22(3), 651–661, doi:10.1175/WAF993.1. [BIB-OK]
3. Craven, J. P., D. E. Rudack, and P. E. Shafer, 2020: National Blend of Models: A statistically post-processed multi-model ensemble. *J. Operational Meteor.*, 8(1), 1–14, doi:10.15191/nwajom.2020.0801. [title/DOI stem confirmed; vol/pages UNVERIFIED]
4. Czado, C., T. Gneiting, and L. Held, 2009: Predictive model assessment for count data. *Biometrics*, 65(4), 1254–1261, doi:10.1111/j.1541-0420.2009.01191.x. [BIB-OK]
5. Demaeyer, J., and co-authors, 2023: The EUPPBench postprocessing benchmark dataset v1.0. *Earth Syst. Sci. Data*, 15, 2635–2653, doi:10.5194/essd-15-2635-2023. [BIB-OK; full author list not captured]
6. Ghirardelli, J. E., and B. Glahn, 2010: The Meteorological Development Laboratory's aviation weather prediction system. *Wea. Forecasting*, 25, 1027–1051. [title per MDL file name; vol/pages UNVERIFIED]
7. Glahn, H. R., and D. A. Lowry, 1972: The use of model output statistics (MOS) in objective weather forecasting. *J. Appl. Meteor.*, 11, 1203–1211. [BIB-OK]
8. Gneiting, T., F. Balabdaoui, and A. E. Raftery, 2007: Probabilistic forecasts, calibration and sharpness. *J. Roy. Stat. Soc. B*, 69(2), 243–268. [BIB-OK]
9. Gneiting, T., and A. E. Raftery, 2007: Strictly proper scoring rules, prediction, and estimation. *J. Amer. Stat. Assoc.*, 102(477), 359–378. [BIB-OK]
10. Gneiting, T., A. E. Raftery, A. H. Westveld III, and T. Goldman, 2005: Calibrated probabilistic forecasting using ensemble model output statistics and minimum CRPS estimation. *Mon. Wea. Rev.*, 133(5), 1098–1118, doi:10.1175/MWR2904.1. [BIB-OK]
11. Hamill, T. M., E. Engle, D. Myrick, M. Peroutka, C. Finan, and M. Scheuerer, 2017: The U.S. National Blend of Models for statistical postprocessing of probability of precipitation and deterministic precipitation amount. *Mon. Wea. Rev.*, 145(9), 3441–3463. [BIB-OK]
12. Messner, J. W., G. J. Mayr, and A. Zeileis, 2017: Nonhomogeneous boosting for predictor selection in ensemble postprocessing. *Mon. Wea. Rev.*, 145(1), 137–147. [BIB-OK]
13. Murphy, A. H., 1973: A new vector partition of the probability score. *J. Appl. Meteor.*, 12, 595–600. [vol/pages UNVERIFIED]
14. Raftery, A. E., T. Gneiting, F. Balabdaoui, and M. Polakowski, 2005: Using Bayesian model averaging to calibrate forecast ensembles. *Mon. Wea. Rev.*, 133, 1155–1174. [BIB-OK]
15. Rasp, S., and S. Lerch, 2018: Neural networks for postprocessing ensemble weather forecasts. *Mon. Wea. Rev.*, 146, 3885–3900, doi:10.1175/MWR-D-18-0187.1. [BIB-OK]
16. Rhines, A., M. P. Tingley, K. A. McKinnon, and P. Huybers, 2015: Decoding the precision of historical temperature observations. *Quart. J. Roy. Meteor. Soc.*, 141(693), 2923–2933, doi:10.1002/qj.2612. [BIB-OK]
17. Ruth, D. P., B. Glahn, V. Dagostaro, and K. Gilbert, 2009: The performance of MOS in the digital age. *Wea. Forecasting*, 24, 504–519, doi:10.1175/2008WAF2222158.1. [BIB-OK]
18. Schulz, B., and S. Lerch, 2022: Machine learning methods for postprocessing ensemble forecasts of wind gusts: A systematic comparison. *Mon. Wea. Rev.*, 150, 235–257, doi:10.1175/MWR-D-21-0150.1. [BIB-OK]
19. Taillardat, M., O. Mestre, M. Zamo, and P. Naveau, 2016: Calibrated ensemble forecasts using quantile regression forests and ensemble model output statistics. *Mon. Wea. Rev.*, 144(6), 2375–2393. [BIB-OK]
20. Vannitsem, S., D. S. Wilks, and J. W. Messner (eds.), 2018: *Statistical Postprocessing of Ensemble Forecasts*. Elsevier, ISBN 978-0-12-812372-0. [BIB-OK]
21. Vannitsem, S., and co-authors, 2021: Statistical postprocessing for weather forecasts: Review, challenges, and avenues in a big data world. *Bull. Amer. Meteor. Soc.*, 102(3), E681–E699, doi:10.1175/BAMS-D-19-0308.1. [BIB-OK]
22. Wilks, D. S., and T. M. Hamill, 2007: Comparison of ensemble-MOS methods using GFS reforecasts. *Mon. Wea. Rev.*, 135(6), 2379–2390. [BIB-OK]

**Technical notes, agency documentation, conference papers**
- NOAA/NWS, 1998: *ASOS User's Guide*. https://www.weather.gov/media/asos/aum-toc.pdf
- NWS Instruction 10-1004, *Climate Records* (1 Oct 2024; change 5 Jun 2025). https://www.weather.gov/media/directives/010_pdfs/pd01010004curr.pdf
- NWS MDL Technical Procedures Bulletin 05-03 (11 May 2005), GFS-based MOS guidance — the short-range alphanumeric messages. https://www.weather.gov/media/mdl/mdltpb05-03.pdf
- NWS MDL, NBM v4.2 text bulletin card; NBM text products; NBM documentation/timing. https://vlab.noaa.gov/web/mdl/nbm-textcard-v4.2 ; https://vlab.noaa.gov/web/mdl/nbm-text-products ; https://blend.mdl.nws.noaa.gov/nbm-documentation
- NWS Service Change Notices 20-78 (NBM v4.0), 22-131 (v4.1), 24-41 (v4.2), 25-34 (v4.3); Public Information Statement 25-45 (v5.0 comments). URLs in Section 3.
- Huntemann, T. L., D. E. Rudack, and D. P. Ruth, 2015: Forty years of NWS forecasts: Past performance and future advances. Harry R. Glahn Symposium, 95th AMS Annual Meeting, paper 449. https://www.weather.gov/media/mdl/AMSGlahnSymp2015_Huntemann_paper.pdf
- Rudack, D. E., 2020: An historical overview of NOAA's National Blend of Models. 100th AMS Annual Meeting, paper 7.3. https://ams.confex.com/ams/2020Annual/webprogram/Paper364390.html
- Iowa Environmental Mesonet: "Wagering on ASOS Temperatures" (news item 1469) and METAR dataset documentation. https://mesonet.agron.iastate.edu/onsite/news.phtml?id=1469
- NWS WFO Los Angeles ASOS temperature explainer; NWS WFO Chicago observations FAQ. https://www.weather.gov/lox/asostemperature ; https://www.weather.gov/lot/weather_observations_faq
- Zippenfenig, P., 2023: Open-Meteo.com Weather API [software]. Zenodo, doi:10.5281/ZENODO.7970649; Open-Meteo API documentation pages (Section 8).

**Preprints / web (not peer-reviewed)**
- Crosier, A. W., 2026: Prediction markets beat the weather forecast on tomorrow's high temperature. arXiv:2609.23969.
- Interactive Brokers Campus: Nuances in the calculations of daily temperature market values. https://www.interactivebrokers.com/campus/traders-insight/ibkr-climate-energy/nuances-in-the-calculations-of-daily-temperature-market-values/
- arXiv:2309.04452 (permutation-invariant NN post-processing); arXiv:2309.05603 (GAM-DVQR); Research Square rs-11244380 (station-held-out EUPPBench).
