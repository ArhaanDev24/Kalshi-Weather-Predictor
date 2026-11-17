# Polymarket price efficiency and Polymarket-Kalshi cross-venue comparisons (weather focus), as of November 2026

Method note: research done with web search on 2026-11-17. arxiv.org, decrypt.co, substack.com, autodidacts.io, minutetemp.com and data.rcc-acis.org (NOAA ACIS) could not be reached from this session's network. Citation details below therefore come from search-result metadata (arXiv listing pages, SSRN listing, Dagstuhl, RePEc) and not from reading the full texts. Numbers marked "(search snippet)" should be checked against the PDF before they are quoted in the paper. No work below is peer reviewed unless stated.

## 1. Papers on Polymarket accuracy, calibration, favourite-longshot bias, liquidity, wash trading and manipulation

### Takeaway
The literature is small and almost all preprints. There are four main strands: (a) 2024-election accuracy and efficiency studies (Clinton & Huang; Ng, Peng, Tao & Zhou), (b) large-sample calibration studies covering both Kalshi and Polymarket (Le 2026), (c) arbitrage and mispricing on Polymarket's on-chain order book (Saguillo et al. 2025, peer reviewed at AFT 2025), and (d) wash trading (Sirolly, Ma, Kanoria & Sethi 2025/26, an estimated 25% of volume). None of them looks at weather markets in detail.

### Cited Findings
**References (verified to exist; status flagged)**
1. Clinton, Joshua D. and TzuFeng Huang (2024/2025). "Prediction Markets? The Accuracy and Efficiency of $2.4 Billion in the 2024 Presidential Election." Working paper, Vanderbilt University. Preprint on SocArXiv (OSF), RePEc handle RePEc:osf:socarx:d5yx2_v1. https://econpapers.repec.org/RePEc:osf:socarx:d5yx2_v1 — **preprint**; it has been revised several times.
2. Ng, Hunter, Lin Peng, Yubo Tao and Dexin Zhou (2025). "Price Discovery and Trading in Modern Prediction Markets." SSRN Working Paper No. 5331995, posted 1 July 2025, revised 28 April 2026. https://papers.ssrn.com/abstract=5331995 — **working paper**.
3. Le, Nam Anh (2026). "Decomposing Crowd Wisdom: Domain-Specific Calibration Dynamics in Prediction Markets." arXiv:2602.19520 [stat.AP], v1 submitted 23 February 2026. https://arxiv.org/abs/2602.19520 — **preprint**; the author is at National Economics University, Vietnam.
4. Saguillo, Oriol, Vahid Ghafouri, Lucianna Kiffer and Guillermo Suarez-Tangil (2025). "Unravelling the Probabilistic Forest: Arbitrage in Prediction Markets." In *7th Conference on Advances in Financial Technologies (AFT 2025)*, LIPIcs vol. 354, paper 27. Schloss Dagstuhl. https://drops.dagstuhl.de/storage/00lipics/lipics-vol354-aft2025/LIPIcs.AFT.2025.27/LIPIcs.AFT.2025.27.pdf ; arXiv:2508.03474 (5 August 2025). https://arxiv.org/abs/2508.03474 — **peer-reviewed conference paper**. The DOI is presumably 10.4230/LIPIcs.AFT.2025.27 by LIPIcs convention but has not been checked.
5. Sirolly, Allen, Hongyao Ma, Yash Kanoria and Rajiv Sethi (2025). "Network-Based Detection of Wash Trading." Working paper, Columbia University. Posted on SSRN 6 November 2025; a revised copy is dated 17 January 2026. PDF copy: https://defirate.com/wp-content/uploads/2026/02/columbia-study-polymarket-wash-trading.pdf — **working paper, not peer reviewed**. The SSRN abstract number was not verified, so cite it as an SSRN working paper or find the ID before submission.
6. Gebele, Jonas and Florian Matthes (2026). "Semantic Non-Fungibility and Violations of the Law of One Price in Prediction Markets." arXiv:2601.01706, submitted 5 January 2026. Technical University of Munich. https://arxiv.org/abs/2601.01706 — **preprint**.

**Findings**
- **Clinton & Huang.** The earlier version studied about 2,500 political markets over the last five weeks of the 2024 campaign. It found that the market's favourite won 93% of the time on PredictIt, 78% on Kalshi and 67% on Polymarket — [RePEc](https://econpapers.repec.org/RePEc:osf:socarx:d5yx2_v1); [Good Authority](https://goodauthority.org/news/the-perils-of-election-prediction-markets/).
  - After controlling for market type, the accuracy of Kalshi and Polymarket was not significantly different. PredictIt stayed more accurate — [Good Authority](https://goodauthority.org/news/the-perils-of-election-prediction-markets/).
  - A later version covered about 2,200 markets over nine weeks and reportedly found that 86% of markets beat a coin flip. Conclusions are sensitive to the specification — [American Action Forum](https://www.americanactionforum.org/insight/prediction-markets-and-the-problem-of-calling-elections/).
  - The authors report substantial inefficiency in the Harris-Trump market. Polymarket's daily price changes barely correlated with Kalshi's or PredictIt's for the same outcome — [Yahoo Finance](https://finance.yahoo.com/news/polymarket-kalshi-reliable-not-quite-201417879.html); [DL News](https://dlnews.com/articles/markets/polymarket-kalshi-prediction-markets-not-so-reliable-says-study/).
  - Clinton told DL News that the key point concerns different classes of traders across venues, not accuracy as such — [DL News](https://dlnews.com/articles/markets/polymarket-kalshi-prediction-markets-not-so-reliable-says-study/).
- **Ng, Peng, Tao & Zhou.** The paper uses contracts that trade on Polymarket, Kalshi, PredictIt and Robinhood before the 2024 election.
  - The more liquid markets predicted the result better than polls did.
  - Prices differ significantly across platforms, which creates economically meaningful arbitrage.
  - Polymarket leads Kalshi in price discovery, especially when liquidity and trading activity are high — [SSRN 5331995](https://papers.ssrn.com/abstract=5331995) (search snippet of the abstract).
- **Le (2026), v1.** The study covers 292 million trades on 327,000 binary contracts across Kalshi and Polymarket. Four components of calibration explain 87.3% of calibration variance — [arXiv listing](https://arxiv.org/abs/2602.19520) (search snippet).
  - In political markets prices are chronically compressed toward 50%, i.e. the markets are underconfident. The reported mean calibration slope is 1.31 for Polymarket and 1.64 for Kalshi (search snippet).
  - A later version reportedly uses 353 million trades on 429,000 contracts — [alphaXiv](https://www.alphaxiv.org/abs/2602.19520). Cite the version you checked.
- **Princeton thesis (2026).** It studied about 188,500 resolved Polymarket markets and reportedly found a favourite-longshot bias in every domain, worse at longer horizons — [Princeton theses](https://theses-dissertations.princeton.edu/entities/publication/d5708372-5ea3-4252-b669-7f9cee07387c). The author and title were not read, so open the page before citing it.
- **Saguillo et al.** Using on-chain order-book data, they identify two kinds of arbitrage on Polymarket:
  - "market rebalancing" arbitrage within a single market (prices of a market's outcomes that do not sum to 1);
  - "combinatorial" arbitrage across logically related markets.
  - They estimate that about US$40 million of arbitrage profit was realized over the period studied — [arXiv 2508.03474](https://arxiv.org/abs/2508.03474); [Dagstuhl](https://drops.dagstuhl.de/storage/00lipics/lipics-vol354-aft2025/html/LIPIcs.AFT.2025.27/LIPIcs.AFT.2025.27.html).
- **Sirolly et al.** The method is unsupervised and network based. It scores each wallet on how often it repeatedly opens and closes positions, then refines the scores iteratively using the scores of its volume-weighted counterparties — [paper PDF](https://defirate.com/wp-content/uploads/2026/02/columbia-study-polymarket-wash-trading.pdf).
  - About 25% of Polymarket's historical volume (2022-2025) is flagged, and 14% of its 1.26 million wallets — [Fortune](https://fortune.com/2025/11/07/polymarket-wash-trading-inflated-prediction-markets-columbia-research/); [Decrypt](https://decrypt.co/347842/columbia-study-25-polymarket-volume-wash-trading).
  - The flagged share rose from July 2024 and peaked near 60% in December 2024.
  - By category, the flagged share of all-time volume is 45% in sports, 17% in elections, 12% in politics and 3% in crypto — [Decrypt](https://decrypt.co/347842/columbia-study-25-polymarket-volume-wash-trading).
  - The authors suggest the cause may be airdrop/token farming. They have no evidence the exchange was involved. They point to zero fees, stablecoins and free creation of anonymous wallets as enabling features — [Fortune](https://fortune.com/2025/11/07/polymarket-wash-trading-inflated-prediction-markets-columbia-research/).
- **Other.** A community analysis of Polymarket calibration (LessWrong, "Empirical calibration of Polymarket: analysis of 7,661 …") exists. It is not peer reviewed and excludes multi-outcome markets — [LessWrong](https://www.lesswrong.com/posts/Hruc6Gwo3vBZFGb6v/empirical-calibration-of-polymarket-analysis-of-7-661).

### Inferences
- Polymarket's reported volume can overstate real liquidity: about 25% may be wash trading, and the share varies by category. Volume-weighted comparisons with Kalshi should therefore be read cautiously. The wash-trading paper gives no estimate for weather.
- The calibration literature finds favourite-longshot bias and compressed prices on both venues, with the size depending on domain. A Kalshi weather paper that finds a favourite-longshot pattern fits this literature.

### Gaps
- No peer-reviewed journal article on Polymarket efficiency was found. Everything except Saguillo et al. (AFT 2025) is a preprint or working paper.
- None of the calibration papers reports a separate result for weather/temperature, as far as the snippets show. Le (2026) may have a weather domain, but this could not be checked because arXiv was unreachable.
- No NBER working paper specifically on Polymarket was found in these searches.

## 2. Studies comparing the same or similar events across Polymarket and Kalshi (arbitrage, price gaps, lead-lag)

### Takeaway
There are two systematic studies. Ng et al. (SSRN 5331995) find that Polymarket leads Kalshi in 2024 election price discovery, with economically meaningful price gaps. Gebele & Matthes (arXiv 2601.01706) find that about 6% of events across venues are semantically related, with persistent price gaps. Both deal with political markets, not weather.

### Cited Findings
- **Ng et al.**: Polymarket leads Kalshi, especially when liquidity and activity are high, and there are significant cross-platform price gaps that imply arbitrage opportunities — [SSRN 5331995](https://papers.ssrn.com/abstract=5331995).
  - A March 2026 follow-up paper summarizes their finding as: cross-platform price discovery depends on relative liquidity and on directional order flow from large trades — [arXiv 2603.03152](https://arxiv.org/abs/2603.03152). The title and authors of 2603.03152 were not checked.
- **Gebele & Matthes**:
  - The dataset has more than 100,000 events from Polymarket, Kalshi, PredictIt and others.
  - About 6% of events have a semantic relation to an event on another platform.
  - Price deviations of 2-4% persist, and the paper documents risk-free arbitrage.
  - In the 2024 presidential case study, Polymarket-Kalshi spreads stayed at $0.03-$0.07.
  - Atomic arbitrage (buy YES on one venue and NO on the other) is limited by locked-up capital and legal/settlement risk — [Moonlight review](https://www.themoonlight.io/review/semantic-non-fungibility-and-violations-of-the-law-of-one-price-in-prediction-markets); [arXiv 2601.01706](https://arxiv.org/abs/2601.01706).
  - The key idea for our paper is that contracts that look identical are not fungible, because their resolution wording and sources differ. This applies directly to NYC temperature markets, where the venues settle on different stations.
- **Clinton & Huang**: Polymarket's daily price changes barely correlated with Kalshi's for the same outcomes — [Yahoo Finance](https://finance.yahoo.com/news/polymarket-kalshi-reliable-not-quite-201417879.html).
- **Practitioner material**: guides on Polymarket-Kalshi arbitrage put typical gross edges at 2-5% per position, before fees and resolution risk — [pm.wiki guide](https://pm.wiki/uk/learn/polymarket-kalshi-arbitrage). This is low-authority material, so use it only as colour.

### Inferences
- If a Kalshi-Polymarket comparison of NYC daily highs finds price gaps, the first explanation is not inefficiency but different settlement stations (see sections 3-4). This is a concrete case of the "semantic non-fungibility" that Gebele & Matthes describe. For other cities, gaps that remain after matching station and source would be closer to a pure law-of-one-price violation.
- Ng et al.'s finding that the more liquid venue leads suggests testing lead-lag in both directions for weather. In weather markets Kalshi may be the more liquid venue for US cities, which would be the reverse of the election result. This is a hypothesis, not a finding.

### Gaps
- No academic or practitioner study comparing Polymarket and Kalshi prices for weather or temperature markets was found.

## 3. Analyses, blogs or datasets on Polymarket temperature/weather markets

### Takeaway
Polymarket runs daily highest- and lowest-temperature markets for many cities in 2°F (or 1°C) buckets. The NYC markets settle on Weather Underground data for LaGuardia (KLGA), whereas Kalshi settles on Central Park (KNYC). There are many open-source and commercial bots based on ensemble forecasts, but none with verified performance. In May 2026 there was a well-documented resolution failure, after which misconfigured weather markets were archived and refunded. No academic study of these markets was found.

### Cited Findings
- **Settlement rules.** Polymarket NYC temperature markets resolve on Weather Underground's KLGA (LaGuardia) history page. Some markets specify the "Daily Observations" table rather than the summary high/low. Revisions count until the first data point for the next day is published, and disputes go to UMA tokenholders — [market rules mirror, orrery.me](https://orrery.me/markets/lowest-temperature-in-nyc-on-august-8-2026-74-75f); [Struct explorer](https://explorer.struct.to/markets/highest-temperature-in-nyc-on-june-20-2026-76-77f).
- **Which station each venue uses for NYC.** A third-party tracker says Robinhood, Polymarket (international) and IBKR use LaGuardia (KLGA), while Kalshi and Polymarket US use Central Park (KNYC) — [minutetemp.com (search snippet)](https://minutetemp.com/market/nyc). The page could not be opened; check the station for Polymarket US against its own rules.
- **May 2026 failure.** On 17 May 2026 the Miami highest-temperature market lacked the winning bucket and the buckets next to it.
  - Wrong brackets were reportedly resolved for several cities (Miami, Mexico City, Seoul, Hong Kong).
  - Temperature markets were mass-archived, including retroactively for 18-22 May, and positions disappeared from portfolios.
  - Polymarket co-founder Keaton (@kea1on) tweeted on 18 May 2026 of a "misconfiguration" affecting a small subset of markets, mostly weather, and said they had been archived with refunds to follow — [Autodidacts blog](https://www.autodidacts.io/polymarket-temperature-markets-dissappear/) (search snippet). The tweet was not checked directly.
- **Paris sensor case.** A Paris weather-data anomaly reportedly produced a $37K Polymarket payout. Media describe it as a sensor that was physically tampered with (a "hair dryer") — [crypto.jobs](https://crypto.jobs/news/paris-weather-data-anomaly-triggers-37k-polymarket-payout-highlights-prediction-market-risks); [CiphersSecurity](https://cipherssecurity.com/polymarket-hacking-weather-sensor/). Both are low-authority sources and the claim is unconfirmed. Mention it only as an alleged manipulation risk of single-station settlement.
- **Bots.** Open-source bots get ensemble forecasts (GFS 31-member, ECMWF 51-member, or multi-model sets via Open-Meteo) and treat the fraction of ensemble members falling in each bucket as the probability. They size bets with fractional Kelly and trade when the edge exceeds a threshold (e.g. 6 percentage points). The only performance figure is self-reported ("highest profits $1.8k") — [suislanchez/polymarket-kalshi-weather-bot](https://github.com/suislanchez/polymarket-kalshi-weather-bot); [nikitailin-cs/polymarket-weather-bot](https://github.com/nikitailin-cs/polymarket-weather-bot); [polbots.com directory](https://polbots.com/bots/weather-markets). There are no audited backtests.
- **Market size.** In mid-2026, 39 of 40 active Polymarket weather events were daily-temperature markets. The top cities' markets did $100K-$190K of 24-hour volume each — [polymarkets.co.il guide](https://polymarkets.co.il/en/guide/weather-guide/) (low-authority). The volume for the "temperature" tag differs between snapshots ($44.7M versus $21.3M) — [Struct explorer](https://explorer.struct.to/tags/temperature).
- **Datasets.** The Struct explorer (explorer.struct.to) and Polymarket's own CLOB/Gamma APIs provide market metadata and price history. No curated academic dataset of Polymarket weather markets was found.

### Inferences
- In our empirical comparison, NYC is a station-mismatch case: Kalshi settles on KNYC and Polymarket (international) on KLGA. Other cities should be checked one by one, comparing Polymarket's Wunderground station with Kalshi's NWS CLI station.
- Settlement on Weather Underground also adds differences of source and rounding. Wunderground's observation table versus the NWS CLI report can differ, for example the hourly METAR maximum versus the 24-hour maximum. This is an inference and was not checked.
- Volume figures for Polymarket weather markets should be treated cautiously, given the wash-trading evidence above. Category-specific wash shares for weather are unknown.

### Gaps
- No peer-reviewed or working-paper study of Polymarket weather markets was found.
- No verified evidence was found on how profitable the bots are or what share of volume they account for.
- Wunderground-specific disputes for NYC/LaGuardia were not found. The documented controversies involve Miami (May 2026) and Paris.

## 4. Climatology: LaGuardia (KLGA) versus Central Park (KNYC) daily maximum temperature

### Takeaway
No published statistic (NOAA or academic) was found for the mean or standard deviation of the KLGA−KNYC difference in daily maximum temperature. Only qualitative and anecdotal evidence exists: LaGuardia is often warmer on hot days and has a strong urban heat island signal in minimum temperatures. The NOAA ACIS data needed to compute the difference directly was blocked in this session.

### Cited Findings
- **Climate station.** Central Park is NYC's official long-term climate station. Differences between sites in the metro area are attributed to local geography, the airport's surroundings and the urban heat island. On one July 2026 heat-wave day, LaGuardia exceeded 100°F (37.8°C) and Central Park reached 100°F — [The Watchers](https://watchers.news/2026/07/04/laguardia-records-highest-midnight-temperature-on-record-as-new-york-city-heat-wave-persists/).
- **Anecdote (low reliability).** A 2013 forum post, citing an NWS note, says Central Park's highs were running low, with LaGuardia near 100°F when the park was 96-97°F — [City-Data forum](https://www.city-data.com/forum/new-york-city/664396-new-york-ny-central-park-new.html).
- **Urban heat island (minimum temperatures).** Spencer (2026) finds LaGuardia shows the most warming for its share of impervious surface: more than 3°C at about 45% coverage over a 2×2 km area. The analysis is of minimum temperatures, not maximums — [Roy Spencer blog, Nov 2026](https://www.drroyspencer.com/2026/11/an-urban-heat-island-tale-of-two-cities-new-york-city-vs-los-angeles/). Blog, not peer reviewed.
- **NWS heat-wave climatology.** The NWS Upton office keeps a Central Park heat-wave climatology. It is useful background for KNYC but does not compare it with LGA — [NWS OKX](https://www.weather.gov/okx/nycheatwave).
- **Known site issue.** Tree canopy around the Central Park ASOS is widely discussed as suppressing its maximum temperatures. No primary NOAA document was found in this session, so do not assert it without a citation.

### Inferences
- To report the mean, standard deviation and seasonality of the KLGA−KNYC daily-max difference, compute them from GHCN-Daily (stations USW00094728 Central Park and USW00014732 LaGuardia) or NOAA ACIS. Report it as the authors' own calculation rather than citing a figure. The station IDs are the standard GHCN identifiers and were not checked in this session.
- The qualitative evidence (sea breeze off Flushing Bay and Long Island Sound, Central Park's canopy, the airport's paved surface) suggests the sign and size of the difference vary by season and by synoptic regime. This should be measured, not assumed.

### Gaps
- No NOAA/NCEI or peer-reviewed source gives mean, standard deviation or seasonal statistics for the KLGA−KNYC difference in daily Tmax. NOAA ACIS (data.rcc-acis.org) and arXiv/NCEI were unreachable from this session (proxy 403 / DNS failure), so the figure could not be computed or retrieved.
