# Kalshi daily high-temperature markets: institutional details, history and microstructure (as of 13 Nov 2026)

**Access note (read first).** In this session only three Kalshi hosts could be opened directly: the public Trade API (`api.elections.kalshi.com`), the API docs (`docs.kalshi.com`) and Kalshi's public S3/asset buckets (`kalshi-public-docs.s3.amazonaws.com`, `assets.kalshi.com`). Everything marked **[PRIMARY, opened]** was read directly from those on 12-13 Nov 2026. `cftc.gov`, `help.kalshi.com`, `kalshi.com` (HTTP 429), `weather.com`, `weather.gov` and all news sites were blocked; facts from them are **[search summary only]** - I saw a search-engine summary, not the page - and need re-verification before being quoted. Nothing below is from memory alone unless labelled "inference".

Source classes used: **PRIMARY** = Kalshi contract terms / product certification / API / API docs, NWS pages. **SECONDARY** = news, law-firm notes, blogs. **PRACTITIONER (unverified)** = anonymous blogs and community sites.

---

## 1. Change of settlement source in 2026 (NWS climate report -> The Weather Company)

### Takeaway
There **was** a change. For all seven cities, the daily high-temperature events dated **14 Aug 2026 onward** name **The Weather Company (TWC, weather.com/kalshi)** as settlement source; events through 13 Aug 2026 name the **NWS Climatological Report (Daily)**. The series now point to the generic `GLOBALTEMPERATURE` contract terms, whose source hierarchy is TWC first, NWS second. I could not open any Kalshi statement of the reason; the reasons below come from search summaries of press coverage only.

### Cited Findings
**PRIMARY, opened**
- Event-level `settlement_sources` metadata, scanned over every event of each series: the source switches from "NWS Climatological Report" (`forecast.weather.gov/product.php?site=...&product=CLI&issuedby=...`) to "The Weather Company" (`https://weather.com/kalshi`) at event tickers `KXHIGHNY-26AUG14`, `KXHIGHCHI-26AUG14`, `KXHIGHMIA-26AUG14`, `KXHIGHAUS-26AUG14`, `KXHIGHDEN-26AUG14`, `KXHIGHPHIL-26AUG14`, `KXHIGHLAX-26AUG14`. - [Kalshi API, GET /events?series_ticker=KXHIGHNY](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHNY&limit=200) (same call per series; retrieved 13 Nov 2026)
- Last NWS-settled market wording (`KXHIGHNY-26AUG13`, rules_primary): "If the highest temperature recorded in Central Park, New York for August 13, 2026 as reported by the National Weather Service's Climatological Report (Daily), is between 85-86°, then the market resolves to Yes." - [Kalshi API, historical markets](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=KXHIGHNY-26AUG13)
- First TWC-settled market wording (`KXHIGHNY-26AUG14`): "If the maximum temperature recorded at New York City for Aug 14, 2026, is between 85-86° fahrenheit according to The Weather Company, then the market resolves to Yes." Secondary rules: "Data for CLINYC can be found by clicking the following URL: https://weather.com/kalshi, navigating to the "Observed Weather" tab, and choosing the location "Central Park NY" with Daily Climate Report selected. Please use the latest version of the data for the desired date, keeping in mind that different cities update their reports at different frequencies. ... the official and final value used to determine this market is the maximum/minimum temperature as reported by the Weather Company." - [Kalshi API, historical markets](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=KXHIGHNY-26AUG14)
- Current wording (e.g. `KXHIGHNY-26NOV13`): "If the maximum temperature recorded at New York City (CLINYC) for Nov 13, 2026, is less than 50° fahrenheit according to The Weather Company, then the market resolves to Yes." Other cities use the same template with station codes CLIMDW (Chicago), CLIMIA (Miami), CLIAUS (Austin), CLIDEN (Denver), CLIPHL (Philadelphia), CLILAX (Los Angeles). - [Kalshi API, GET /events](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHNY&limit=3&with_nested_markets=true)
- Current secondary rules (in force by the 5 Sep 2026 event; series metadata id `GLOBALTEMPERATURE-bulk-2026-09-02`): "Preliminary Weather Company data may be subject to rounding and conversion differences from the final reported value. Use caution when interpreting preliminary Weather Company readings. If it is determined in the sole discretion of the Exchange that there is a material error in the initial non-preliminary publication, Expiration may be held until the publication of a non-materially-erroneous data revision or until the Expiration Date, whichever comes first. If no data is available at the end of this period, all markets will resolve to the last fair price determined by Kalshi. Please note, a status of "Final" on weather.com/kalshi is provided for convenience only, and does not guarantee data to be error-free and thus exempt from the above." - [Kalshi API, GET /series/KXHIGHNY](https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHNY)
- All seven `KXHIGH*` series now list `contract_terms_url = https://assets.kalshi.com/contract_terms/GLOBALTEMPERATURE.pdf` and `settlement_sources = [The Weather Company, https://weather.com/kalshi]` (series `last_updated_ts` 12 Nov 2026). - [Kalshi API, GET /series/KXHIGHCHI](https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHCHI)
- Current GLOBALTEMPERATURE terms (PDF created 3 Nov 2026): "Source Agency: The Source Agencies are, in hierarchical order, The Weather Company (TWC), National Weather Service, the national weather service for <area> (e.g., Australian Bureau of Meteorology, the Met Office, etc.)." - [GLOBALTEMPERATURE contract terms](https://assets.kalshi.com/contract_terms/GLOBALTEMPERATURE.pdf)
- The original GLOBALTEMPERATURE self-certification (dated 8 Dec 2025, "initially be listed after close-of-business on December 9, 2025", signed by Xavier Sottile, Head of Markets) had **no TWC**: "The Source Agencies are, in hierarchical order, National Weather Service, the national weather service for <area> (e.g. Australian Bureau of Meteorology, the Met Office, etc.)." So TWC was inserted at the top of the hierarchy by a later amendment. - [KalshiEX Rule 40.2(a) certification, GLOBALTEMPERATURE](https://assets.kalshi.com/regulatory/product-certifications/GLOBALTEMPERATURE.pdf)

**SECONDARY [search summary only - not opened]**
- Kalshi and The Weather Company announced a "strategic partnership" on 28 Aug 2026; Kalshi "will use The Weather Company's enterprise-grade weather data feeds as its trusted source for verifying weather hedging settlements." - [Markets Media](https://marketsmedia.com/kalshi-partners-with-the-weather-company); also [Artemis](https://artemis.bm/news/prediction-market-kalshi-partners-with-the-weather-company-for-weather-hedge-settlements)
- Stated rationale as summarised: TWC runs observations "through its own quality-control system before they are used to settle Kalshi contracts, comparing readings with nearby stations and weather model analysis." - [Insurance Journal, 28 Aug 2026](https://www.insurancejournal.com/news/international/2026/08/28/883211.htm)
- Gizmodo reported that markets such as "Highest temperature in New York City today?" carried notes that from 14 Aug the market would be settled using TWC data, "replacing the National Weather Service as its previous source." This date matches the API evidence above. - [Gizmodo](https://gizmodo.com/kalshi-teams-up-with-the-weather-co-on-markets-that-are-nearly-impossible-to-insider-trade-2000803871)
- CFTC rule filings by Kalshi dated around 17-18 Aug and 2 Sep 2026 surfaced in searches on this topic but could not be opened; their content is unverified. - [CFTC filing rules08172617953](https://www.cftc.gov/filings/orgrules/rules08172617953.pdf); [CFTC filing rules09022622979](https://www.cftc.gov/filings/orgrules/rules09022622979.pdf)
- Kalshi's help-centre article on weather markets was summarised by the search engine as still saying daily temperature markets use the NWS Daily Climate Report and hourly markets use TWC. This **conflicts** with the live API and is probably stale or mis-summarised. - [Kalshi Help Center, Weather Markets](https://help.kalshi.com/en/articles/13823837-weather-markets); contradicted by [Kalshi API](https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHNY)

### Inferences
- The switch happened on the event date 14 Aug 2026, two weeks before the public partnership announcement (28 Aug) and before the 2 Sep bulk rules update. A paper's sample should treat 14 Aug 2026 as a structural break in the settlement variable.
- The station concept appears unchanged (rules still reference the NWS climate-site codes CLINYC, CLIMDW, etc., and TWC's page offers a "Daily Climate Report" view), so TWC looks like a quality-controlled republisher of the same station's daily maximum rather than a different measurement. This is an inference; I could not open weather.com/kalshi.
- The settled `expiration_value` is still a whole number of degrees Fahrenheit in the TWC era (e.g. "62.00" on 10 Nov 2026).

### Gaps
- Kalshi's own stated reason, in its own words (press release, CFTC amendment text, help centre): not opened.
- Whether TWC's value ever differs from the NWS CLI value, and how often: no source found.
- Exact date the amended GLOBALTEMPERATURE terms (TWC first) were certified.

---

## 2. Contract terms of the daily high-temperature markets

### Takeaway
Seven city series, each a daily, mutually exclusive event of six markets (four two-degree "between" buckets plus two tails), fee type "quadratic" with multiplier 1. Until 13 Aug 2026 each city had its own contract terms naming the NWS Daily Climate Report for a specific station; since then all use GLOBALTEMPERATURE with TWC as first source.

### Cited Findings
**Series, launch dates, stations (PRIMARY, opened - first event ticker in each series as returned by the API)**

| City | Current series | Legacy contract code | First event (date in ticker) | NWS CLI product (WFO / site) | Station named in legacy terms |
|---|---|---|---|---|---|
| New York | KXHIGHNY (HIGHNY until 23 Oct 2024) | NHIGH | HIGHNY-21AUG06 | OKX / NYC | "Central Park, New York" |
| Chicago | KXHIGHCHI | CHIHIGH | HIGHCHI-21AUG19 | LOT / MDW | "Chicago Midway, Illinois" |
| Miami | KXHIGHMIA | MIAHIGH | HIGHMIA-23MAY11 | MFL / MIA | "Miami, FL" |
| Austin | KXHIGHAUS | AUSHIGH | HIGHAUS-23MAY11 | EWX / AUS | "Austin Bergstrom" |
| Denver | KXHIGHDEN | DENHIGH | KXHIGHDEN-24NOV20 | BOU / DEN | "Denver, CO" |
| Philadelphia | KXHIGHPHIL | PHILHIGH | KXHIGHPHIL-24NOV20 | PHI / PHL | "Philadelphia, PA" |
| Los Angeles | KXHIGHLAX | LAHIGH (file LAXHIGH.pdf) | KXHIGHLAX-25JAN05 | LOX / LAX | "Los Angeles Airport, CA" |

- Source for the table: [Kalshi API events scan](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHLAX&limit=200); legacy terms [NHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/NHIGH.pdf), [CHIHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/CHIHIGH.pdf), [MIAHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/MIAHIGH.pdf), [AUSHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/AUSHIGH.pdf), [DENHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/DENHIGH.pdf), [PHILHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/PHILHIGH.pdf), [LAXHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/LAXHIGH.pdf)
- Ticker prefix change: the last legacy NYC event is `HIGHNY-24OCT23` and the first prefixed one `KXHIGHNY-24OCT24`. Legacy and KX events are returned together under `series_ticker=KXHIGHNY`; querying `series_ticker=HIGHNY` on /events returns nothing. - [Kalshi API](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHNY&limit=200)
- A separate legacy file `LAHIGH.pdf` names "Downtown Los Angeles, CA", whereas `LAXHIGH.pdf` (headed "LAHIGH") names "Los Angeles Airport, CA". The KXHIGHLAX events always pointed to the LAX CLI. - [LAHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/LAHIGH.pdf); [LAXHIGH](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/LAXHIGH.pdf)

**Legacy (NWS-era) contract terms - exact wording, NHIGH (PRIMARY, opened)** - [NHIGH contract terms](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/NHIGH.pdf)
- "Underlying: The Underlying for this Contract is the maximum temperature recorded for the specified <date> published in the National Weather Service's ("NWS") Daily Climate Report for Central Park, New York. Revisions made to the Underlying made after Expiration will not be taken into account."
- "As stated on the NWS website, "These data are preliminary" and "are subject to revision." Data that is revised past the Expiration Date and Expiration time of the contract will not be used to determine the Expiration Value of the Contract. Revisions made during the statistical period or the period between the Last Trading Date and Time and Expiration Date and Expiration time may be taken into account in settling the contract."
- "Source Agency: The Source Agency is the National Weather Service ("NWS")."
- "Kalshi may list NHIGH contracts with <degrees> levels that fall within an inclusive range between a maximum value of 130 degrees Fahrenheit and a minimum value of -30 degrees Fahrenheit at consecutive increments of 1 degree." (CHIHIGH: minimum -40.)
- Payout: "between" is inclusive of both degrees; "greater than" and "less than" are strict ("if the strike variable values are "greater than" and "56 degrees", then an Expiration Value of 56 degrees is not encompassed in the Payout Criterion").
- "Minimum Tick: ... $0.01." "Position Accountability Level: ... $25,000 per Member."
- "Last Trading Date: The Last Trading Date shall be <date> and the Last Trading Time will be 11:59pm ET." (AUSHIGH: "11:59 PM CT"; LAXHIGH: "11:59 PM PT"; MIAHIGH: "11:59 PM ET".)
- "Expiration Date: ... the sooner of the first 7:00 or 8:00 AM ET following the release of the data for <date>, or one week after <date>." "Settlement Date: ... no later than the day after the Expiration Date unless Market Outcome is under review pursuant to Rule 7.1." (LAXHIGH instead: "Expiration time ... 10:00 AM ET".)
- "Settlement Value: ... $1.00." Contingency clause: under Rule 7.2 "Kalshi retains the authority to designate a new Source Agency and Underlying for that Contract and to change any associated Contract specifications after the first day of trading."
- Series-level trading prohibitions: "Persons who are employed by any of the Source Agencies are not permitted to trade on the Contract." and "Persons who hold any material, non-public information on the Underlying are not permitted to trade on the Contract." - [Kalshi API, GET /series/KXHIGHNY](https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHNY)

**Current (GLOBALTEMPERATURE) terms - exact wording (PRIMARY, opened)** - [GLOBALTEMPERATURE contract terms](https://assets.kalshi.com/contract_terms/GLOBALTEMPERATURE.pdf)
- "Only the first official non-preliminary report published by the Source Agencies that includes the relevant data will be used for resolution unless otherwise explicitly specified by the Exchange. Revisions that the Exchange determines, in its sole discretion, do not remedy a material error are not included in the Payout Criterion."
- "Contract resolution is based on the full precision reported by the Source Agency. Rounding by media outlets, secondary reporting, or third-party summaries does not affect resolution."
- "If multiple weather stations exist within <area>, the Exchange may specify the station in question. Where not specified, the designated "official" or "primary" station for that location as determined by the Source Agencies shall be used."
- "Position Accountability Level ... $25,000 per strike, per Member." "Last Trading Time will be one minute prior to the final time in <time period>." "The latest Expiration Date of the Contract shall be three months after the final day of <time period>." "Expiration time ... 10:00 AM ET." "Minimum Tick ... $0.01."

**Bucket structure over time (PRIMARY, opened; one sampled event per date)** - [Kalshi API, historical markets](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=HIGHNY-22JUL15)
- 6 Aug 2021 (first NYC event): a single threshold market, "87° or higher" ("strictly greater than 86°F").
- 15 Jul 2022: four markets - "84° or lower", "85 to 86°", "87 to 88°", "89° or higher".
- 15 Jul 2023, 15 Jul 2024, 15 Jan 2025, 15 Jul 2025, 2026: six markets - four two-degree buckets plus "X° or below" and "Y° or above". Market tickers: `-B<mid>` for buckets (e.g. `KXHIGHNY-26NOV13-B50.5` = 50° to 51°) and `-T<strike>` for tails (`-T50` = "49° or below", strike_type "less", cap 50; `-T57` = "58° or above", strike_type "greater", floor 57). Events are flagged `mutually_exclusive: true`, `collateral_return_type: MECNET`.

**Listing, close and settlement times actually observed (PRIMARY, opened; NYC unless stated)** - [Kalshi API, historical markets](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=KXHIGHNY-26JUL15)
- Open: 10:00 AM ET on the previous calendar day (14:00Z in summer, 15:00Z in winter) for sampled NYC events 2022-2026. Early DEN/LAX events opened later in the day (19:00Z, 20:00Z); by Nov 2026 all seven cities open at 15:00Z.
- Close, 2021 to mid-2025 samples: 11:59 PM local time on the event date (03:59Z summer / 04:59Z winter for NYC; LAX 07:59Z; DEN 06:59Z).
- Close, 15 Jul 2026 and 13 Aug 2026: 04:59Z = 12:59 AM EDT, i.e. the end of the NWS climate day in local standard time.
- Close, TWC era: 05:00Z on 15 Aug - Oct 2026 (1:00 AM EDT) and, after the clocks changed, 06:00Z (1:00 AM EST) for NYC, MIA, PHIL; 07:00Z CHI, AUS; 08:00Z DEN; 09:00Z LAX (10 Nov 2026 events) - i.e. 1:00 AM local wall-clock time.
- Settlement timestamps: NWS era samples 12:01Z-14:36Z the next morning (2024-2026), 16:05Z-19:03Z in 2021-2023 samples; TWC era about 6 h 10 min after close (NYC 11:10Z-12:10Z; LAX 15:10Z). The first TWC event (14 Aug 2026) settled late, at 16:21Z. `settlement_timer_seconds` = 300; `can_close_early` = true; API `expiration_time` is one week after open.
- Rules text 2022-2024: "The Last Trading Time will be 11:59 PM ET ... Expiration will occur on the sooner of the first 10:00 AM following the release of the data ..., or one week after"; by Jan 2025: "the first 7:00 or 8:00 AM ET following the release of the data".
- The market-rule wording changed from "National Weather Service's Daily Climate Report" to "National Weather Service's Climatological Report (Daily)" (source label changes at event 6 Mar 2025), with a new caution: "Preliminary NWS reporting and measurement methods may be subject to underlying rounding and conversion nuances. Traders should exercise caution when interpreting preliminary NWS data." Earlier text had said: "While the market resolves based on the finalized report from the NWS, traders should use other data sources--including other preliminary NWS reporting--to inform their trades."

**SECONDARY [search summary only]**
- Kalshi help centre, as summarised: settlement processes "approximately 25-35 minutes after the market closes" (this does not match the roughly 6-hour lag seen in the API for daily highs, so it may describe hourly markets); during daylight saving "the high temperature will be recorded between 1:00 AM and 12:59 AM local time the following day"; determination "may be delayed in the rare instances of a) a high temperature is not consistent with 6-hr or 24-hr highs reported by METAR or b) the final NWS Climate Report high temperature value is lower than previous preliminary report." - [Kalshi Help Center, Weather Markets](https://help.kalshi.com/en/articles/13823837-weather-markets)

### Inferences
- The ASOS/ICAO identifiers implied by the CLI site codes are KNYC (Central Park), KMDW, KMIA, KAUS, KDEN, KPHL, KLAX. This mapping is standard but was not confirmed from an NWS page in this session.
- In standard time the 1:00 AM local close falls one hour after the climate day ends; in daylight time it coincides with it. Any intraday study must use per-market `close_time` from the API rather than a fixed rule, since the close convention changed at least twice (11:59 PM -> 12:59 AM -> 1:00 AM).

### Gaps
- Exact date the close moved from 11:59 PM to 12:59 AM local (between Jul 2025 and Jul 2026).
- Per-city product certification dates filed with the CFTC (cftc.gov blocked). API first-event dates are used as launch dates instead.
- Whether the legacy per-city PDFs were formally retired; their S3 copies carry file dates of Sep-Oct 2026 but still contain NWS-era text.

---

## 3. Kalshi's regulatory history, growth and weather-market statistics

### Takeaway
Kalshi (KalshiEX LLC) is a CFTC-registered designated contract market that self-certifies contracts under Rule 40.2(a). Its regulatory history through 2026 is dominated by the 2024 election-contract case and a still unresolved federal-state fight over sports contracts. Almost all of this section rests on search summaries of secondary sources.

### Cited Findings
**PRIMARY, opened**
- Kalshi describes itself in a filing as "KalshiEX LLC (Kalshi), a registered DCM" self-certifying "Pursuant to Section 5c(c) of the Commodity Exchange Act and Section 40.2(a)". - [GLOBALTEMPERATURE certification, 8 Dec 2025](https://assets.kalshi.com/regulatory/product-certifications/GLOBALTEMPERATURE.pdf)
- First weather event contract visible in the API: `HIGHNY-21AUG06` (opened 5 Aug 2021). - [Kalshi API](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=HIGHNY-21AUG06)
- Sampled NYC daily-high event volume in contracts (sum over the event's markets; single days, not averages): 6 Aug 2021: 4,568; 15 Jul 2022: 6,355; 15 Jul 2023: 2,236; 15 Jul 2024: 26,627; 15 Jan 2025: 81,147; 15 Jul 2025: 46,849; 15 Jan 2026: 1,109,893; 15 Jul 2026: 189,489; 12 Nov 2026: 241,611. - [Kalshi API, historical markets](https://api.elections.kalshi.com/trade-api/v2/historical/markets?event_ticker=KXHIGHNY-26JAN15)

**SECONDARY [search summary only]**
- Founded 2018 by Tarek Mansour and Luana Lopes Lara; DCM approval November 2020; first event contract launched 1 Jul 2021. - [YesPress company profile](https://yespress.io/kalshi)
- Election contracts: a D.C. federal district court ruling of 12 Sep 2024 in Kalshi's challenge to the CFTC order on election contracts (outcome not visible in the summary). - [Cleary Gottlieb](https://www.clearygottlieb.com/news-and-insights/publication-listing/elections-betting-pays-off-for-now-implications-for-future-event-contracts)
- Sports: Kalshi self-certified sports event contracts in January (year not shown; 2025 by context). Third Circuit (April 2026) held 2-1 that Kalshi was likely to prevail, affirming an injunction against New Jersey regulators. - [Paul Weiss via CLS Blue Sky Blog, 13 Apr 2026](https://clsbluesky.law.columbia.edu/2026/04/13/paul-weiss-discusses-third-circuit-ruling-on-exclusive-cftc-jurisdiction-over-sports-related-event-contracts/)
- Ninth Circuit (28 Aug 2026) ruled sports event contracts are not CFTC-regulated swaps, creating a circuit split; Nevada then sued. - [Manatt](https://www.manatt.com/insights/newsletters/client-alert/ninth-circuit-ruling-casts-uncertainty-over-prediction-markets-for-sports-event-contracts); [DeFi Rate](https://defirate.com/news/ninth-circuit-kalshi-sports-event-contracts-arent-swaps/)
- CFTC sued Arizona, Connecticut and Illinois in April 2026 asserting "exclusive jurisdiction"; Kentucky was the ninth state sued by the CFTC. State courts in Nevada, Massachusetts and Michigan ordered Kalshi to stop sports contracts; Kalshi won injunctions in New Jersey and Tennessee and lost in Maryland, Ohio, Nevada and Massachusetts. - [Front Office Sports](https://frontofficesports.com/article/trump-administration-sues-three-states-prediction-markets/); [Bloomberg Law](https://news.bloomberglaw.com/bloomberg-government-news/kalshi-pings-between-state-us-courts-as-cftc-grasps-for-control)
- Sports were more than 90% of Kalshi trades and 95% of revenue in 2025, per a court opinion. - [DeFi Rate](https://defirate.com/news/ninth-circuit-kalshi-sports-event-contracts-arent-swaps/)
- Funding: $185M at $2B valuation (June 2025); $300M at $5B (announced Oct 2025); $1B Series E at $11B (reported Mar 2026); $1B Series F at $22B (May 2026). - [Covers](https://www.covers.com/industry/prediction-market-platform-kalshi-receives-185-million-dollars-in-funding-increases-valuation-to-2-billion-dollars-june-26-2025); [Blockworks](https://blockworks.co/news/kalshi-raises-300-million); [KuCoin News](https://www.kucoin.com/news/flash/kalshi-valuation-surpasses-22b-amid-1b-funding-raise)
- Weather category: volume "up about 500%" year on year and "on pace to reach $1.1 billion in annualized volume" (Kalshi press release, Aug 2026); weather markets generated $564 million through July 2026, already above full-year 2025 (attributed to the Wall Street Journal). - [Markets Media](https://marketsmedia.com/kalshi-partners-with-the-weather-company); [Action Network](https://www.actionnetwork.com/news/inside-the-boom-weather-prediction-markets)
- Platform scale: over $12 billion monthly volume in March 2026 and "nearly 90%" of the US prediction market (single lower-quality source). - [Webull news](https://www.webull.ca/news-detail/15475678967514112)

### Inferences
- NYC daily-high volume rose by roughly two orders of magnitude between mid-2023 and early 2026 on the sampled days. A proper series can be built from `/historical/markets` (`volume_fp`) for every event.

### Gaps
- Exact DCM designation date and CFTC order (commonly cited as 3-4 Nov 2020): not verified from cftc.gov.
- Outcome and citation of the election-contract litigation (KalshiEX v. CFTC) and its appeal: not verified.
- Number of weather-market participants: no figure found.

---

## 4. Fee schedule

### Takeaway
The weather series are on the standard "quadratic" fee type with multiplier 1 and no logged fee changes. The formula itself (0.07 x C x P x (1-P), rounded up) is confirmed only through secondary sources because Kalshi's fee-schedule PDF returned HTTP 429.

### Cited Findings
**PRIMARY, opened**
- All seven `KXHIGH*` series: `fee_type: "quadratic"`, `fee_multiplier: 1`. - [Kalshi API, GET /series/KXHIGHNY](https://api.elections.kalshi.com/trade-api/v2/series/KXHIGHNY)
- Fee types as documented: "'quadratic' is described by the General Trading Fees Table, 'quadratic_with_maker_fees' is described by the General Trading Fees Table with maker fees described in the Maker Fees section, 'quadratic_with_combo_maker_fees' is the same maker-fee structure with a 0.5 maker multiplier instead of 0.25, 'flat' is described by the Specific Trading Fees Table." `fee_multiplier` is "a floating point multiplier applied to the fee calculations." - [Kalshi API docs, Get Series](https://docs.kalshi.com/api-reference/market/get-series.md)
- Fee-change log: `GET /series/fee_changes?series_ticker=KXHIGHNY&show_historical=true` returns an empty list. The exchange-wide log holds 107 entries dated 4 Oct 2025 to 3 Sep 2026, none for a HIGH/LOW temperature series; 63 moves to `quadratic_with_maker_fees`, 18 to multiplier 0.5, 14 to multiplier 0. - [Kalshi API, series fee changes](https://api.elections.kalshi.com/trade-api/v2/series/fee_changes?show_historical=true)
- Fee rounding: "Trade fee: Fee from the fee model, rounded up to the nearest $0.000001"; a "rounding fee" then restores balance precision ($0.01 for non-direct members, $0.0001 for direct members) and a per-order "fee accumulator" rebates over-rounding across fills; "Net fee = trade fee + rounding fee - rebate". - [Kalshi API docs, Fee Rounding](https://docs.kalshi.com/getting_started/fee_rounding.md)

**SECONDARY [search summary only]**
- Taker fee = round up(M x 0.07 x C x P x (1-P)), maximum 1.75 cents per contract at 50 cents; maker coefficient 0.0175 (25% of taker) only on series listed with maker fees. - [River Markets](https://www.rivermarkets.com/insights/kalshi-fees.html); [Prediction Hunt](https://www.predictionhunt.com/blog/kalshi-fees-complete-guide-2026)
- Fee-schedule PDF versions cited as "last updated and effective" 5 Feb 2026 and 7 Jul 2026; sources disagree on which is current. - [Kalshi fee schedule PDF](https://kalshi.com/docs/kalshi-fee-schedule.pdf)
- Examples of maker-fee series named by one guide: Fed funds, CPI, jobs, GDP, NFL/NBA; weather not mentioned. - [Prediction Hunt](https://www.predictionhunt.com/blog/kalshi-fees-complete-guide-2026)

### Inferences
- With fee type "quadratic" (not "..._with_maker_fees"), resting orders in the daily high-temperature markets pay no maker fee as of Nov 2026, and takers pay the standard quadratic fee. Since Mar 2026 fractional fills mean the cent-level round-up applies to the order's cumulative fee rather than to each whole contract fill.

### Gaps
- Fee history 2021-2024 (any earlier schedule, and when the 0.07 quadratic formula began): no source found. The API log starts in Oct 2025.
- The fee-schedule PDF text itself: not opened.

---

## 5. Public market-data API

### Takeaway
The Trade API v2 is public for market data, split since 19 Feb 2026 into live and historical tiers, and since March 2026 reports prices and quantities only as fixed-point strings (fractional contracts, sub-cent capable).

### Cited Findings (all PRIMARY, opened)
- Base URLs: production "https://external-api.kalshi.com/trade-api/v2" (recommended), "https://api.elections.kalshi.com/trade-api/v2" (also supported); demo "https://external-api.demo.kalshi.co/trade-api/v2" and "https://demo-api.kalshi.co/trade-api/v2". "Despite the `elections` subdomain, the production Trade API provides access to all Kalshi markets". WebSocket: `wss://external-api-ws.kalshi.com/trade-api/ws/v2`. - [API Environments and Endpoints](https://docs.kalshi.com/getting_started/api_environments.md)
- Live/historical split, announced 19 Feb 2026: "Kalshi now partitions exchange data into live and historical tiers." Partitioned: markets, market candlesticks, trades, orders, positions. "Old Events and Series will always still be available through their original endpoints." Endpoints: `GET /historical/cutoff`, `/historical/markets`, `/historical/markets/{ticker}`, `/historical/markets/{ticker}/candlesticks`, `/historical/trades` (added 6 Mar 2026), `/historical/fills`, `/historical/orders`, `/historical/positions` (added 23 Jul 2026). - [Historical Data](https://docs.kalshi.com/getting_started/historical_data.md); [API Changelog](https://docs.kalshi.com/changelog/index.md)
- Cutoffs on 13 Nov 2026: `market_settled_ts` 2026-09-13, `trades_created_ts` 2026-09-13, `orders_updated_ts` 2026-10-29. - [GET /historical/cutoff](https://api.elections.kalshi.com/trade-api/v2/historical/cutoff)
- Candlesticks: `GET /series/{series_ticker}/markets/{ticker}/candlesticks` with `start_ts`, `end_ts`, `period_interval` in minutes, "Valid values: 1 (1 minute), 60 (1 hour), 1440 (1 day)". Fields: `end_period_ts` ("inclusive end of the candlestick period"); `yes_bid` and `yes_ask` objects with `open_dollars`, `low_dollars`, `high_dollars`, `close_dollars`; `price` object with `open_dollars`, `low_dollars`, `high_dollars`, `close_dollars`, `mean_dollars`, `previous_dollars` (trade fields "May be null if there was no trade during the period"); `volume_fp`; `open_interest_fp`. - [Get Market Candlesticks](https://docs.kalshi.com/api-reference/market/get-market-candlesticks.md)
- Rate limits: token buckets. "Most requests cost the default of 10 tokens." Read/Write budgets in tokens per second: Basic 200/100; Advanced 300/300; Expert 600/600; Premier 1,200/1,200; Paragon 2,400/2,400; Prime 4,800/4,800; Prestige 12,000/9,600. "Unauthenticated public requests are subject to separate limits" (numbers not published). 429s carry no `Retry-After`. Most market data is publicly cacheable (`Cache-Control: public, max-age=5` on `/markets/{ticker}` and `/events/{event_ticker}`). - [Rate Limits and Tiers](https://docs.kalshi.com/getting_started/rate_limits.md)
- Fixed-point representation: "`*_dollars` price fields are fixed-point dollar strings with up to 4 decimal places"; contract quantities are `_fp` strings "up to 2 decimal places". Valid prices per market are given by `price_ranges`; structures include `linear_cent` ($0.01 tick), `deci_cent` ($0.001), `tapered_deci_cent`. The temperature markets are `linear_cent`. - [Fixed-Point Representation](https://docs.kalshi.com/getting_started/fixed_point_migration.md); [Kalshi API](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHNY&limit=3&with_nested_markets=true)
- Timeline from the changelog: 31 Aug 2025 `_dollars` sub-penny fields added read-only ("the minimum allowable tick size for orders is still 1c"); 21 Feb 2026 fractional trading in demo; 9 Mar 2026 "Subpenny pricing goes live on 2 markets"; 12 Mar 2026 legacy integer count and integer-cent price fields "removed from all REST and WebSocket response payloads" and fractional trading extended; 17 Apr 2026 "responses now support fractional trading unconditionally"; 9 Jul 2026 `fractional_trading_enabled` removed; 3 Sep 2026 combo markets moved to $0.0001 edge ticks, "Other markets are unchanged." - [API Changelog](https://docs.kalshi.com/changelog/index.md)
- Weather-specific API additions: 20 Aug 2026 `GET /live_data/weather/{city}` - "the Kalshi-computed city temperature index - the canonical minute-resolution series behind hourly temperature markets (`miami` first)"; 31 Aug 2026 calibrations endpoint; 12 Nov 2026 on-request weather point markets (`KXRFQ...`) traded via RFQ. These concern hourly and on-request markets, not the daily highs. - [API Changelog](https://docs.kalshi.com/changelog/index.md)
- 31 Jul 2025: docs moved from `trading-api.readme.io` to `docs.kalshi.com`; "GetEventMetadata endpoint has been expanded to include settlement sources." - [API Changelog](https://docs.kalshi.com/changelog/index.md)

### Inferences
- Since March 2026 volumes are fractional (e.g. `volume_fp: "77987.48"`), so contract counts before and after are not integer-comparable without care; `/historical/markets` returns pre-2026 volumes as "4568.00"-style strings.

### Gaps
- Numeric limits for unauthenticated requests; depth of 1-minute candlestick history for old markets.

---

## 6. Market makers, liquidity programmes and who trades weather

### Takeaway
Only search summaries were available. They name Susquehanna (SIG) as designated market maker and Kalshi Trading as the affiliated market maker, and describe incentive programmes that were reshaped in 2026. No source identifies who trades the weather markets.

### Cited Findings
**PRIMARY, opened**
- The API exposes liquidity incentive programmes (`incentive_type: "liquidity"`, `incentive_description: "series_lip"`, with `period_reward`, `target_size_fp`, `discount_factor_bps`); a query filtered to KXHIGHNY returned programmes for other series (gas prices), so I could not confirm any incentive on the temperature series. - [Kalshi API, incentive programs](https://api.elections.kalshi.com/trade-api/v2/incentive_programs?series_ticker=KXHIGHNY&limit=5)

**SECONDARY [search summary only]**
- Susquehanna disclosed in 2024 that it would act as a market maker on Kalshi and receives rebates for providing liquidity. - [DeFi Rate](https://defirate.com/news/equity-for-liquidity-jump-trading-set-to-take-stakes-in-kalshi-and-polymarket/)
- A filing is reported to state that "Designated Market Makers and Affiliated Market Makers (SIG and Kalshi Trading, respectively) will not be eligible for the rewards" of the liquidity incentive programme. - [fiftycentdollars Substack](https://fiftycentdollars.substack.com/p/kalshis-new-liquidity-incentives)
- An August 2025 Liquidity Incentive Program and a Volume Incentive Program (notice dated 30 Aug 2025); a "May 2026 Liquidity Provider Program" renamed "Designated Liquidity Provider Market Making Program" with termination date 1 Dec 2027. - [Kalshi notice, Volume Incentive Program](https://kalshi-public-docs.s3.amazonaws.com/regulatory/notices/Volume%20Incentive%20Program%20-%20August%2030,%202025.pdf); [CFTC filing rules10142633803](https://www.cftc.gov/filings/orgrules/rules10142633803.pdf)
- Kalshi moved to end the Volume Incentive Program no earlier than 13 Oct 2026 amid wash-trading allegations. - [The Block, 30 Sep 2026](https://theblock.co/news/business/2026-09-30-kalshi-ends-trader-incentive-program-417247); [SBC Americas, 2 Oct 2026](https://sbcamericas.com/2026/10/02/kalshi-end-volume-rewards-scrutiny/)
- Jump Trading reported to be taking stakes in Kalshi and Polymarket in exchange for liquidity. - [Finance Magnates](https://www.financemagnates.com/forex/prop-firm-jump-trading-to-take-stakes-in-kalshi-and-polymarket-report/)

### Gaps
- No evidence found on the identity or type of traders in the weather markets, or on whether a designated market maker quotes them.
- Programme terms were not read in the original filings.

---

## 7. NWS definitions relevant to settlement

### Takeaway
The climate day runs midnight to midnight local standard time, so 1 AM to 1 AM during daylight saving. This is confirmed only via search summaries of NWS pages; NWS directive text was not opened.

### Cited Findings
**SECONDARY-access to primary pages [search summary only]**
- CLI reports "contain 24 hour totals for a period between midnight local standard time"; the day runs "0000 to 2359 Local Standard Time (0100 to 0059 Daylight Savings Time)". - [NWS Billings, Basic Climate Data Explanation](https://weather.gov/byz/climate_explain); [NWS Fort Worth, understanding the F6](https://www.weather.gov/fwd/understandf6)
- NWS Chicago: ASOS observations "typically do not need to be corrected or changed for the corresponding CLI products"; a CLI high or low can differ from one computed from 5-minute or hourly ASOS data, mostly because of reporting conventions rather than errors. - [NWS Chicago, weather observations FAQ](https://www.weather.gov/lot/weather_observations_faq)
- "Every 6 hours near 00:00, 06:00, 12:00, and 18:00 Greenwich Mean Time (GMT), many NWS/FAA stations report a 6 hour maximum and minimum temperature. Once a day, around midnight local standard time, 24 hour maximum and minimum temperatures for the previous day can also be reported." - [MesoWest, NWS/FAA station summary tables](https://mesowest.utah.edu/html/help/nws_station_maxmin_discussion.html)
- Iowa Environmental Mesonet's CLI audit tool notes it is "sometimes vague what happens with the METAR report that occurs just before midnight local"; the tool "considers the temperature report, but not the 6 hour max/min reported at this time." - [IEM CLI audit](https://mesonet.agron.iastate.edu/nws/cli-audit/)

**PRIMARY, opened (Kalshi's description of NWS practice)**
- Kalshi's legacy terms quote the NWS site: "These data are preliminary" and "are subject to revision." - [NHIGH contract terms](https://kalshi-public-docs.s3.amazonaws.com/contract_terms/NHIGH.pdf)
- CLI product URLs used by Kalshi until Aug 2026: `https://forecast.weather.gov/product.php?site=OKX&product=CLI&issuedby=NYC` (and LOT/MDW, MFL/MIA, EWX/AUS, BOU/DEN, PHI/PHL, LOX/LAX). - [Kalshi API events scan](https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXHIGHNY&limit=200)

### Gaps
- NWS directive wording (e.g. NWSI 10-1004) on the climate day, preliminary versus final CLI issuance times and correction practice: not opened, unverified.
- Station ASOS identifiers were not confirmed from NWS documents (see inference in section 2).

---

## 8. Practitioner and community knowledge (UNVERIFIED practitioner claims)

### Takeaway
Community material is mostly anonymous sites; all of it was seen as search summaries only and predates or ignores the August 2026 source change. Treat every item as an unverified claim.

### Cited Findings (all PRACTITIONER, unverified, search summary only)
- Claim: the ASOS "records temperature in Celsius, rounds it, converts to Fahrenheit, and rounds again", producing ambiguity in real-time readings. - [precipitation-ai, NWS settlement data guide](https://precipitation-ai.pages.dev/learn/nws-settlement-data)
- Counter-claim: "Kalshi does zero rounding of its own - it takes the CLI value as-is. The F->C->F rounding problem only affects the real-time 5-minute time series data, not the settlement value"; third-party apps are "NOT a settlement source" (page dated Feb 2026). - [Kalshi Weather Settlement Research](https://kalshi-settlement-research.pages.dev/settlement.html)
- Claims conflict on finality: one site says contracts "settle on the first published CLI value and do not re-settle based on subsequent corrections", another that Kalshi uses "the first non-preliminary CLI report". - [precipitation-ai, Kalshi weather markets guide](https://precipitation-ai.pages.dev/learn/kalshi-weather-markets); [Kalshi Weather Settlement Research](https://kalshi-settlement-research.pages.dev/)
- Claim: weather markets generate "roughly $3 million in combined daily trading volume" (inconsistent with the company figures in section 3). - [NexusFi](https://nexusfi.com/a/prediction-markets/weather-event-contracts)
- A disputed settlement in an NYC snowfall market is referenced by one aggregator headline; details not seen. - [Briefly story aggregator](https://briefly-prod.herokuapp.com/anchor/US_news/story/nyc-snowfall-sparks-prediction-markets-dispute-debate)
- Gizmodo's headline characterises the TWC-settled weather markets as "nearly impossible to insider trade". - [Gizmodo](https://gizmodo.com/kalshi-teams-up-with-the-weather-co-on-markets-that-are-nearly-impossible-to-insider-trade-2000803871)

### Inferences
- Kalshi's own rule text corroborates that rounding and preliminary-data effects are real concerns: the March 2025 wording warns of "underlying rounding and conversion nuances" in preliminary NWS data, and the TWC-era wording repeats the warning for preliminary TWC data (section 1 and 2 sources).

### Gaps
- No documented, verifiable case of a disputed or surprising daily high-temperature settlement was found.
- Reddit, GitHub and podcast material was not reached; no GitHub project was reviewed.
- Edges such as the METAR 6-hour maximum group are mentioned by Kalshi's help page (as a delay trigger) only via a search summary.
