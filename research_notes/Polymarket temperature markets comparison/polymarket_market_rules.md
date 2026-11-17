# Polymarket daily "Highest temperature in <city> on <date>?" markets: construction, settlement, fees, liquidity, access (as of 17 Nov 2026)

Method note: most figures below come from Polymarket's public Gamma API (pulled 17 Nov 2026 with `curl`). That includes event and market JSON, rules text, fee fields, and volume and liquidity fields, plus the docs.polymarket.com Markdown pages. The links point to the same endpoints, so anyone can re-run the queries. Several third-party pages (NPR, docs.polymarket.us, Interactive Brokers, Autodidacts) were blocked by this session's network proxy. For those sources only search-engine snippets were seen, and they are marked "(snippet only)". The search endpoint `gamma-api.polymarket.com/public-search` returned "search is temporarily unavailable", so cities were enumerated through the "Highest temperature" tag (tag_id 104596) instead.

## 1. Cities, listing history, and settlement stations (vs Kalshi)

### Takeaway
As of 17 Nov 2026, Polymarket's international site runs 49 daily highest-temperature series in °F (10 US cities) and °C (39 non-US cities). Nearly all settle on one airport ICAO station; the exception is Hong Kong, which uses the Hong Kong Observatory. NYC settles at LaGuardia (KLGA), not Kalshi's Central Park (KNYC), and Chicago at O'Hare (KORD), not Kalshi's Midway. The settlement source has changed three times. It was Wunderground's daily history page (Jan 2025 to about Aug 2026), then the NOAA/NWS time-series viewer (about 22 Aug to 20 Oct 2026). Since about 21 Oct 2026 it is raw METAR from the Aviation Weather Center (AWC), read to 0.1 °C from the T-group, converted to °F and rounded.

### Cited Findings
- **First series.** The NYC series ("NYC Daily Weather", slug `nyc-daily-weather`, id 10005, recurrence "daily") and London were both created 21 Jan 2025. The first NYC event was `highest-temperature-in-nyc-on-jan-22` (Jan 22, 2025). — [Gamma series nyc-daily-weather](https://gamma-api.polymarket.com/series?slug=nyc-daily-weather); [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100)
- **London started in °F.** London's first market (22 Jan 2025) used Fahrenheit buckets from "35°F or lower" to "46°F or higher" (7 outcomes) at the "London City Airport Station" via Wunderground. It switched to °C buckets with the 11 Dec 2025 event (listed 9 Dec 2025). — [Gamma event London Jan 22](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-london-on-jan-22)
- **Active series on 17 Nov 2026.** There are 49 active city series. The station each one names in its current rules is listed below, with the series creation date in brackets — [Gamma events tag_id=104596 (open)](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
  - **US (°F):**
    - NYC: LaGuardia KLGA [2025-01-21]
    - Chicago: O'Hare KORD [2025-12-03]
    - Dallas: Love Field KDAL [2025-12-03]
    - Miami: KMIA [2025-12-03]
    - Denver: Denver Intl KDEN [2025-12-03]
    - Seattle: KSEA [2025-12-04]
    - Atlanta: KATL [2025-12-05]
    - Austin: KAUS [2026-03-20]
    - Houston: Hobby KHOU [2026-03-20]
    - Los Angeles: KLAX [2026-03-20]
    - San Francisco: KSFO [2026-03-20]
  - **Non-US (°C):**
    - London: London City EGLC [2025-01-21]
    - Tokyo: Haneda RJTT [2025-12-05]
    - Seoul: Incheon RKSI [2025-12-05]
    - Shanghai: Pudong ZSPD [2025-12-05]
    - Toronto: Pearson CYYZ [2025-12-05]
    - Buenos Aires: Ezeiza SAEZ [2025-12-05]
    - Ankara: LTAC [2026-01-16]
    - Wellington: NZWN [2026-01-16]
    - Paris: Le Bourget LFPB [2026-02-11]
    - São Paulo: Guarulhos SBGR [2026-02-11]
    - Lucknow: VILK [2026-03-02]
    - Munich: EDDM [2026-03-02]
    - Tel Aviv: Ben Gurion LLBG [2026-03-07]
    - Hong Kong: Hong Kong Observatory [2026-03-10]
    - Singapore: Changi WSSS [2026-03-10]
    - Madrid: LEMD [2026-03-16]
    - Milan: Malpensa LIMC [2026-03-16]
    - Warsaw: EPWA [2026-03-16]
    - Taipei: Songshan RCSS [2026-03-16]
    - Beijing: ZBAA [2026-03-19]
    - Chongqing: ZUCK [2026-03-19]
    - Chengdu: ZUUU [2026-03-19]
    - Wuhan: ZHHH [2026-03-19]
    - Shenzhen: ZGSZ [2026-03-19]
    - Istanbul: LTFM [2026-03-26]
    - Moscow: Vnukovo UUWW [2026-03-26]
    - Mexico City: MMMX [2026-03-26]
    - Amsterdam: Schiphol EHAM [2026-04-03]
    - Busan: Gimhae RKPK [2026-04-03]
    - Helsinki: EFHK [2026-04-03]
    - Kuala Lumpur: WMKK [2026-04-03]
    - Panama: Gelabert MPMG [2026-04-03]
    - Jeddah: OEJN [2026-04-07]
    - Cape Town: FACT [2026-04-07]
    - Guangzhou: ZGGG [2026-04-13]
    - Karachi: OPKC [2026-04-13]
    - Manila: RPLL [2026-04-13]
    - Qingdao: Jiaodong ZSQD [2026-04-27]
  - **Other listings:** Stray events with no series (e.g. Jinan ZSJN, May 2026) and a "dubai-daily-weather" series created 2025-05-29 with $0 volume also appear.
  - Sources for the above: [Gamma events tag_id=104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100); [Gamma series](https://gamma-api.polymarket.com/series?limit=500&recurrence=daily)
- **Hong Kong uses a non-airport source.** It resolves on the Hong Kong Observatory's "Absolute Daily Max (deg. C)" in the Daily Extract, to 0.1 °C. It resolves when the data are published, with a 7-day fallback to the lowest bracket. Revisions after the first publication are ignored. — [Gamma HK event (open)](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
- **NYC rules wording by era**, from the NYC series' full history (663 events):
  - **Wunderground era, through about 22 Aug 2026.** Example from 15 Jul 2026: "highest temperature recorded at the LaGuardia Airport Station in degrees Fahrenheit … resolution source … Wunderground, specifically the highest temperature recorded for all times on this day … available here: https://www.wunderground.com/history/daily/us/ny/new…". Earlier text (e.g. 22 Jan 2026) said "by the Forecast for the LaGuardia Airport Station once information is finalized". — [Gamma event NYC Jul 15 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-july-15-2026); [Gamma event NYC Jan 22 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-january-22)
  - **NOAA era, first event NYC 23 Aug 2026 (listed 22 Aug).** Example from 15 Sep 2026: "highest temperature recorded by NOAA at the LaGuardia Airport Station … the highest reading under the 'Temp' column for all times on this day, available here: https://www.weather.gov/wrh/timeseries?site=klga". London moved to the same NOAA wording from the 24 Aug 2026 event. — [Gamma event NYC Sep 15 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-september-15-2026); [Gamma London series events](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-london-on-august-24-2026)
  - **METAR era, first event NYC 23 Oct 2026 (listed 21 Oct).** London also switched with its 23 Oct 2026 event. — [Gamma event NYC Oct 23 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-october-23-2026)
- **Current (METAR-era) rule, verbatim essentials (NYC, 17 Nov 2026):**
  - "The qualifying value is the highest temperature reported in the hourly temperature remark of any routine (METAR) observation for LaGuardia Airport (KLGA) on that date, in tenths of a degree Celsius as reported. A report whose line begins with SPECI is a special observation and does not count."
  - If the T-group remark is missing, the whole-°C body temperature is used.
  - "°F = °C × 9/5 + 32 and rounded to the nearest whole degree, with a value ending in exactly half rounded up". The rules give worked examples: 18.3 °C = 64.94 °F counts as 65 °F; 17.8 °C counts as 64 °F.
  - An observation counts if its timestamp, converted to station local time including DST, falls on the date.
  - The resolution source is `https://aviationweather.gov/api/data/metar?ids=KLGA&format=raw&date=2026-11-18T08:00:00Z&hours=30`.
  - The fallback source is the Wunderground Daily Observations table. If neither source has data by 11:59 PM ET the next day, the market resolves to the lowest bracket.
  - COR (corrected) reports count as shown. Changes are considered only until the first observation of the following date is published.
  - If data are "clearly erroneous", the market may stay open up to 7 calendar days pending a correction.
  - Source: [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)
- **Celsius cities in the METAR era.** They use the same T-group rule, e.g. London City EGLC (resolution URL `…metar?ids=EGLC…`) and Incheon RKSI. — [Gamma events tag 104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
- **Paris station switch after suspected tampering.** Paris used Charles de Gaulle via Wunderground through the 18 Apr 2026 event and Paris-Le Bourget from the 21 Apr 2026 event. — [Gamma event Paris Apr 18 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-paris-on-april-18-2026); [Gamma event Paris Apr 21 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-paris-on-april-21-2026)
  - French police investigated suspected tampering with a weather device at CDG after an unusual winning Paris bet. Search summaries state that Polymarket switched Paris to Le Bourget on 19 Apr 2026. — [NPR, 23 Apr 2026 (snippet only)](https://www.npr.org/2026/04/23/nx-s1-5797876/polymarket-paris-weather-bet); [Bubblemaps on X (snippet only)](https://twitter.com/bubblemaps/status/2046976718616023279); [The Thermometer That Moved a Market, Substack (snippet only)](https://epistemesci.substack.com/p/the-thermometer-that-moved-a-market)
- **Polymarket US product (separate, CFTC-regulated).** Its Weather FAQ reportedly describes "Temperature Contracts" that settle on the NWS Daily Climate Report (CLI), using stations including Central Park (NYC), Midway (Chicago), SFO, Miami and LAX. Settlement is reportedly 8:00 AM ET the next day, delayed to 11:00 AM ET if the CLI conflicts with METAR. These stations mirror Kalshi's. — [Polymarket US Weather FAQs (snippet only; host blocked)](https://docs.polymarket.us/faqs/weather-faqs)

### Inferences
- For a Kalshi comparison, the international Polymarket NYC and Chicago contracts measure different stations from Kalshi (KLGA vs KNYC, KORD vs KMDW). Miami (KMIA), Austin (KAUS), Los Angeles (KLAX) and Denver (KDEN) share the ICAO identifier with Kalshi's stations. Even then, the measured quantity differs. Since late Oct 2026, Polymarket's value is the maximum of routine hourly METAR T-groups (excluding SPECI), which misses between-hour peaks. Kalshi settles on a daily-maximum product: the NWS CLI before Aug 2026, The Weather Company after. Over the same day, the Polymarket METAR-based value should systematically be ≤ the CLI value.
- Philadelphia (a Kalshi city) had no active Polymarket series on 17 Nov 2026.
- Polymarket US reportedly uses the CLI with Kalshi-like stations. For US users, Polymarket US temperature contracts are therefore probably closer substitutes for Kalshi than the international markets are (unverified; see Gaps).

### Gaps
- Exact date each non-NYC/London city moved between eras was not checked city by city. Spot checks of Wunderground → NOAA → METAR show NYC and London switching on the same dates.
- Polymarket's own announcements of the Aug and Oct 2026 rule changes were not found. The dates are inferred from the rules text of consecutive events.
- docs.polymarket.us could not be fetched. The Polymarket US city list, bucket design and launch date for weather contracts are unverified.
- Station history for Chicago, Dallas and other cities before the current rules (e.g. whether Chicago was ever Midway) was not checked.

## 2. Bucket structure, listing, close and resolution timing, UMA process, disputes

### Takeaway
Each event is a neg-risk multi-outcome group. Since about March 2026 it has 11 binary Yes/No markets: two open-ended tails plus nine interior buckets. US buckets are 2 °F wide; non-US buckets are 1 °C wide. Events list about 2 days ahead (roughly 05:00–08:00 UTC, two days before the observation date). Their nominal `endDate` is 12:00 UTC on the observation date. They resolve through the UMA optimistic oracle roughly 5–7 hours after local midnight. In the NYC series 2025–2026, about 20 events had at least one disputed UMA proposal.

### Cited Findings
- **NYC 17 Nov 2026 buckets.** The event has 11 outcomes: "47°F or below", 48-49, 50-51, 52-53, 54-55, 56-57, 58-59, 60-61, 62-63, 64-65, "66°F or higher". It is `negRisk: true` with `enableOrderBook: true`. It was listed 15 Nov 2026 07:11 UTC (`acceptingOrdersTimestamp`) with `endDate` 2026-11-17T12:00:00Z. — [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)
- **Celsius buckets.** Non-US events use 1 °C buckets with tails, e.g. London 17 Nov 2026: "8°C or below", 9…17 °C, "18°C or higher" (11 outcomes); Seoul: "9°C or below" … "19°C or higher". — [Gamma events tag 104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
- **Outcome count over time (NYC).**
  - 7 outcomes at launch (Jan 2025, e.g. "16°F or lower", "17-18°F", …)
  - 6–7 around May 2025
  - 9 from the 14 Feb 2026 event
  - 11 from the 16 Mar 2026 event onward
  - In 2025 the 2 °F buckets were sometimes odd-even (e.g. "52–53°F", "73-74°F", "59–60°F"), and now they are even-odd. London likewise went 7 → 9 → 11.
  - Source: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100)
- **Resolution timing (recent NYC events).**
  - 11 Oct 2026 event: `umaEndDate` 2026-10-12T05:13Z, `closedTime` 05:25Z.
  - 16 Nov 2026 event: closed 2026-11-17T06:09:53Z, i.e. about 1:10 AM ET the next day.
  - Wunderground-era example: 15 Apr 2026 closed 2026-04-16T07:26Z.
  - The METAR-era rule says the market "will resolve at the issuance of the first METAR observation for the station on the day following the observation date or by 11:59 PM ET on the day following, whichever comes first".
  - Sources: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100); [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)
- **UMA process (Polymarket docs).**
  - Anyone may propose an outcome by posting a bond ("typically $750 pUSD").
  - A 2-hour challenge period follows.
  - A first dispute triggers a second proposal round, and a second dispute escalates to UMA's DVM token-holder vote.
  - Debate takes 24–48 h and voting about 48 h. An undisputed market resolves about 2 h after proposal; a disputed one takes 4–6 days.
  - Polymarket may issue on-chain "Additional context" clarifications.
  - Source: [Polymarket docs, Resolution](https://docs.polymarket.com/concepts/resolution.md)
- **Disputes in the NYC series**, from each market's `umaResolutionStatuses` across 663 events:
  - 34 markets carry `["proposed","disputed","proposed",…]`, spread over about 20 events.
  - The dates are May 10, 12, 22, 23, 31; Jun 3, 16; Jul 6, 7, 16, 27; Aug 28; Oct 7, 23, 28; Nov 11; Dec 30 (2025); Jan 13, Feb 20, Mar 7, Apr 12 (2026).
  - All were followed by a second proposal, i.e. resolved at the second round rather than at the DVM, as far as the status array shows.
  - No disputes appear in NYC after Apr 12, 2026.
  - Source: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100)
- **Miami, May 2026.** A third-party blog reports that a trader disputed a Miami bracket that resolved No although Wunderground KMIA showed 87 °F. It also reports that the 17 May 2026 Miami event was archived without explanation. The Gamma slug `highest-temperature-in-miami-on-may-17-2026` returns no event today, consistent with removal. — [Autodidacts (snippet only)](https://www.autodidacts.io/polymarket-temperature-markets-dissappear/); [Gamma slug query](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-miami-on-may-17-2026)

### Inferences
- `endDate` (12:00 UTC on the observation date) is a nominal date. NYC markets clearly traded past it (e.g. volume24hr on the 17 Nov event). Trading effectively runs until the UMA proposal and resolution, unlike Kalshi's fixed close time.
- The Oct 2026 METAR rule removed reliance on a website's displayed history (Wunderground or NOAA). That rule specifies every edge case (SPECI exclusion, COR, local-time day, rounding), and after it no NYC disputes appear. Disputes were concentrated in the Wunderground era.

### Gaps
- The full dispute count across all 49 cities was not computed. Nor was whether any dispute reached a DVM vote: arrays ending "proposed" with no "resolved" (Mar 7 and Apr 12, 2026) are ambiguous.
- The proposer reward amount for weather markets was not found.

## 3. Wunderground daily "history" maximum vs NWS CLI

### Takeaway
No authoritative Wunderground documentation of its daily-high algorithm was found. Secondary sources say Wunderground's airport history pages are built from hourly METARs (whole °F, plus SPECIs). NWS CLI highs are the maximum of a 5-minute running mean rounded to whole °F, so they can exceed the hourly-METAR maximum by a degree or more when the peak falls between reports. Polymarket's own move to explicit METAR rules (Oct 2026) and the US product's use of CLI with METAR cross-checks reflect this ambiguity.

### Cited Findings
- **How the CLI high is computed.** An analysis (Patrick T. Brown, republished by IBKR Campus) describes the NWS CLI high as the maximum of the 5-minute running mean, rounded to the nearest °F. METAR values are the same running mean but sampled about hourly, so short spikes can set the CLI high without ever appearing in a METAR. It describes Wunderground's high/low as "derived from METAR reports at airport stations". — [IBKR Campus, "Nuances in the Calculations of Daily Temperature Market Values" (snippet only)](https://www.interactivebrokers.com/campus/traders-insight/ibkr-climate-energy/nuances-in-the-calculations-of-daily-temperature-market-values/); [Patrick T. Brown on X (snippet only)](https://x.com/PatrickTBrown31/status/2019105377321725981)
- **NWS observations FAQ.** The NWS Chicago office has an FAQ on weather observations vs NWS climate products, which explains why the time-series and METAR maxima can differ from the official climate report. — [NWS LOT Weather Observations and Climate Products FAQ (search result)](https://www.weather.gov/lot/weather_observations_faq)
- **Anecdotal rounding reports.** Forum posts say Wunderground history uses hourly obs and rounding behaviour varies by station. — [City-Data forum thread (snippet only)](https://www.city-data.com/forum/weather/2644662-weather-underground-historical-data-accuracy.html)
- **Personal weather stations.** Wunderground aggregates more than 250,000 personal weather stations. In the Paris case, Bubblemaps noted the bracket depended on a station feed shown via Wunderground ("MISOL Metis77"). — [Wikipedia, Weather Underground](https://en.wikipedia.org/wiki/Weather_Underground_(weather_service)); [Bubblemaps on X (snippet only)](https://twitter.com/bubblemaps/status/2046976718616023279)
- **Polymarket's METAR-era tie-breaking rules.** The rule ignores SPECI reports and uses the 0.1 °C T-group, converted with half-up rounding. — [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)

### Inferences
- **Wunderground era (to Aug 2026).** Settlement value = max of whole-°F hourly/special METAR temps as displayed by Wunderground. It is typically equal to or 1 °F below the CLI high, and occasionally above it when Wunderground rounding of °C differs.
- **Current METAR era.** Settlement value = max over routine hourly reports only, with SPECI excluded. It is also weakly ≤ CLI.
- **Consequence for a KLGA comparison.** Comparing KLGA Polymarket outcomes with a CLI-based model needs a station-specific bias term (CLI − METAR max ≥ 0), in addition to the KLGA vs KNYC station difference.

### Gaps
- No documented Polymarket-specific case was found with exact numbers where the Wunderground and CLI highs disagreed and moved a resolution. The Miami May 2026 case is only reported second-hand.
- Wunderground's official methodology page was not found.

## 4. Fees, tick size, minimum order, rebates and liquidity rewards

### Takeaway
Weather markets were fee-free until Polymarket's "Fee Structure V2" on 30 Mar 2026.
- **Taker fee:** fee = C × 0.05 × p × (1−p) in USDC (peak $1.25 per 100 shares at p = 0.50).
- **Makers:** pay nothing and receive a 25% fee-curve-weighted rebate.
- **Ticks:** 0.01 near the middle of the price range and 0.001 near the extremes.
- **Minimum order:** 5 shares.
- **Liquidity rewards:** paid on orders of at least 20–50 shares within 4.5¢ of the midpoint.

A brief `zero_fees` window appeared on NYC events listed 18–28 Oct 2026.

### Cited Findings
- **Fee formula and table.** The docs give the formula "fee = C × feeRate × p × (1 - p)" and state "Makers are never charged fees". The category table gives Weather a taker rate of 0.05, a maker rate of 0 and a maker rebate of 25%. For comparison:
  - Crypto 0.07 (rebate 20%)
  - Sports 0.05 (rebate 15%)
  - Finance/Politics/Mentions/Tech 0.04
  - Economics/Culture/Other 0.05
  - Geopolitics 0
  - In the weather table for 100 shares, the fee is $0.45 at 10¢ and $1.25 at 50¢.
  - Fees are rounded to 5 decimals (minimum 0.00001 USDC).
  - Source: [Polymarket docs, Fees](https://docs.polymarket.com/trading/fees.md)
- **Fee rollout dates (changelog):**
  - 5 Jan 2026: taker fees enabled on 15-minute crypto markets (peak 1.56%).
  - 12 Feb 2026: 5-minute crypto markets launched with fees.
  - 18 Feb 2026: NCAAB and Serie A markets.
  - 6 Mar 2026: all crypto markets.
  - 30 Mar 2026 ("Fee Structure V2"): "Fees now apply to Crypto, Sports, Finance, Politics, Economics, Culture, Weather, Tech, Mentions, and Other / General markets… Geopolitical and world events markets remain fee-free".
  - 31 Mar 2026: fees to be read from each market's `feeSchedule` object.
  - 28 Apr 2026 (V2 exchange): fees set at match time and `feeRateBps` removed from orders.
  - 10 Jul 2026: sports rate 0.03 → 0.05 and sports rebate 25% → 15%. Weather was unchanged.
  - Source: [Polymarket Predictions Changelog](https://docs.polymarket.com/changelog/predictions.md)
- **Fee fields in the API (NYC history):**
  - Through the 27 Feb 2026 events, `feeType` is null with no `feeSchedule`.
  - From the event for 31 Mar 2026 (listed 27 Mar), `feeType: "weather_fees"` and `feeSchedule {exponent: 1, rate: 0.05, takerOnly: true, rebateRate: 0.25}`.
  - Events listed 18–28 Oct 2026 (observation dates about 20–30 Oct) carry `feeType: "zero_fees"`, `rate: 0`, `rebateRate: 0`. Weather fees return from the 31 Oct 2026 event.
  - Source: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100)
- **Maker rebates.** They are paid daily in pUSD, with a $1 minimum payout. Weather is 25%, "fee-curve weighted": rebates are distributed with the same p(1−p) curve as the taker fees. — [Polymarket docs, Maker Rebates Program](https://docs.polymarket.com/programs/maker-rebates.md)
- **Liquidity rewards.** Separate from rebates, they are paid daily at midnight UTC with a $1 minimum. Each market sets `rewardsMinSize` and `rewardsMaxSpread`. — [Polymarket docs, Liquidity Rewards](https://docs.polymarket.com/programs/liquidity-rewards.md)
  - NYC weather markets: `rewardsMinSize` 20, 50 or 100 shares, with alternating events sometimes 0 (no rewards) in 2025, and `rewardsMaxSpread` 3.5¢ in 2025, 4.5¢ in 2026.
  - All markets for 18 Nov 2026 show (min 20 or 50, max spread 4.5).
  - Sources: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100); [Gamma events tag 104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
- **Tick size and minimum order.** `orderMinSize` is 5 shares on every NYC market since Jan 2025. `orderPriceMinTickSize` is 0.01 on buckets priced in the middle (e.g. 16¢, 74.5¢) and 0.001 on buckets near 0 or 1. Across 539 markets for 18 Nov 2026, 387 had a 0.001 tick and 152 a 0.01 tick. — [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026); [Gamma events tag 104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)
- **Taker rebate and referral programs.** A tiered Taker Rebate Program and a Referral Program also exist (details not extracted). — [Polymarket docs index](https://docs.polymarket.com/llms.txt)
- **Secondary-source confusion.** Some secondary sources quote weather as "1.25% at 50/50", and River Markets gives a 5% coefficient for Polymarket US effective 1 Jul 2026. Treat these as secondary. — [WebSearch summary: River Markets, Polymarket US fees](https://www.rivermarkets.com/insights/polymarket-us-fees.html)

### Inferences
- **Fee in percentage terms.** As a share of notional, the weather taker fee is 0.05 × (1−p): 2.5% at 50¢, 4.5% at 10¢, 0.5% at 90¢. In fee-per-contract terms it is the same functional form as Kalshi's taker fee but with a coefficient of 0.05 rather than Kalshi's 0.07. The Kalshi coefficient is not verified in this note, and Polymarket does not round up to the cent.
- **Fee-free sample period.** Weather markets were fee-free from Jan 2025 to 29 Mar 2026, and again for the late-Oct 2026 `zero_fees` events. A cost-comparison study should treat these as fee-free sub-samples.

### Gaps
- The reason for the 18–28 Oct 2026 `zero_fees` window was not found. It coincides with the METAR rules rollout, but that is only correlation.
- Per-market daily liquidity-reward pool sizes for weather were not retrieved (`rewards_config` was not queried).

## 5. Volume, liquidity and spreads

### Takeaway
Over 17 Oct to 16 Nov 2026, the 49 city series traded about $54.1 M in total (Gamma `volume`), about $1.74 M per day. The typical city-day event traded $15–60 k, with Hong Kong, Tokyo, Seoul, Paris and London on top. NYC event-days had a median of about $84 k over its whole history, peaking at about $1.16 M on 22 Feb 2025. The typical quoted spread on buckets priced 10–90¢ was about 4¢.

### Cited Findings
- **Last 30 days (closed, end dates 17 Oct to 16 Nov 2026).**
  - 1,519 events, total volume $54,077,492.
  - Top series by total: Hong Kong $2.08 M (median per day $62 k), Tokyo $1.87 M, Seoul $1.85 M, Paris $1.71 M, London $1.71 M, Shanghai $1.65 M, Beijing $1.56 M, Munich $1.55 M, NYC $1.36 M (median $41.7 k).
  - Other US cities: Dallas $1.19 M, Houston $1.18 M, Miami $1.16 M, Atlanta $1.03 M, LA $0.99 M, SF $0.94 M, Austin $0.93 M, Chicago $0.89 M, Seattle $0.85 M, Denver $0.80 M.
  - Lowest: Panama $0.52 M.
  - Source: [Gamma events tag_id=104596 closed, end_date window](https://gamma-api.polymarket.com/events?tag_id=104596&closed=true&end_date_min=2026-10-17T00:00:00Z&end_date_max=2026-11-16T23:59:59Z&limit=100)
- **NYC series history.**
  - 660 closed events. Median volume per event $84.1 k; maximum $1,155,260 (22 Feb 2025).
  - Monthly medians: Feb 2025 $101 k; Jun–Aug 2025 about $40–45 k; Nov 2025 $338 k; Feb 2026 $268 k; Apr 2026 $229 k; Jul 2026 $145 k; Sep 2026 $58.5 k; Oct 2026 $50.7 k.
  - Monthly totals peaked at $9.66 M in Nov 2025.
  - Source: [Gamma events series_id=10005](https://gamma-api.polymarket.com/events?series_id=10005&order=startDate&ascending=true&limit=100)
- **Live snapshot, NYC 17 Nov 2026 event (morning of the observation date).**
  - Event: volume $21.5 k, liquidity (CLOB) $15.9 k, open interest $13.4 k.
  - Modal bucket 58–59°F: bid 0.72 / ask 0.77. 56–57°F: 0.14/0.18. 60–61°F: 0.080/0.102.
  - Source: [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)
- **Spreads across all 18 Nov 2026 events (49 events).** For 148 markets with a mid between 0.10 and 0.90, the median bid-ask spread was 3.9¢ (mean 3.8¢, IQR 2.0–4.0¢). The median event-level displayed liquidity was $17.3 k. — [Gamma events tag 104596](https://gamma-api.polymarket.com/events?tag_id=104596&closed=false&limit=100)

### Inferences
- **Volume trend.** NYC volume per event fell after spring 2026, from medians of $130–230 k in Apr–Jul to about $40–60 k in Sep–Nov. This happened while the number of cities grew from 2 to about 49, consistent with volume spreading across cities. The 30 Mar 2026 fee introduction may also have contributed, but causality is not established.
- **Spread scale.** The 4¢ spreads are close to the 4.5¢ max-spread band for liquidity rewards. This suggests reward-seeking makers anchor quotes at that band.

### Gaps
- Gamma's `volume` definition (USDC notional of matched trades; possible double counting of complementary fills in neg-risk groups) was not verified against on-chain data.
- No historical spread time series was collected. The CLOB/Data API v2 `/v2/prices-history` exists for this ([changelog, Sep 4 2026](https://docs.polymarket.com/changelog/predictions.md)).

## 6. Access: international vs Polymarket US, geo-restrictions

### Takeaway
The international weather markets are flagged `restricted: true` and are not tradable from the US. Polymarket's geoblock lists the United States as "close-only", alongside the UK, France, Germany and others. Polymarket US is a separate CFTC-regulated DCM, operating under an amended CFTC order of Nov 2025, with an app rollout from Dec 2025. It reportedly offers CLI-settled US temperature contracts, but this could not be verified first-hand.

### Cited Findings
- **Geoblock rules.** Three groups apply:
  - OFAC-sanctioned regions are fully blocked: Iran, Syria, Cuba, North Korea, Crimea, Donetsk, Luhansk.
  - "Close-only on frontend and API" includes the United States (US) and US Minor Outlying Islands, plus the UK, France, Germany, Italy, Poland, Belgium, Australia, Singapore, Taiwan, Thailand, Russia, several Canadian provinces (BC, ON, AB, QC), Brazil, Argentina and New Zealand.
  - Ireland, Japan, Netherlands and South Korea are close-only on the frontend.
  - The check endpoint is `GET https://polymarket.com/api/geoblock`.
  - Source: [Polymarket docs, Geographic Restrictions](https://docs.polymarket.com/api-reference/geoblock.md)
- **Restricted flag.** Weather events and series carry `restricted: true` in Gamma (e.g. NYC 17 Nov 2026 and the nyc-daily-weather series). — [Gamma event NYC Nov 17 2026](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-17-2026)
- **Polymarket US regulatory status.** It operates under an amended CFTC order (Nov 2025) as a designated contract market with intermediated access through FCMs. Its app rolled out to waitlisted users from Dec 2025, starting with sports. In Apr 2026 Polymarket was reported to be asking the CFTC to let its main platform return to the US. — [Cointelegraph (search result)](https://cointelegraph.com/news/polymarket-cftc-approval-main-platform-us-report); [Finance Magnates (search result)](https://www.financemagnates.com/forex/polymarket-rolls-out-us-mobile-app-after-cftc-green-light-starting-with-sports-events/); [Cointelegraph, US relaunch to waitlisted users (search result)](https://cointelegraph.com/news/polymarket-us-relaunch-waitlisted-users)
- **Weather on Polymarket US.** The Polymarket US Weather FAQ (snippet) describes CLI-settled Temperature Contracts (Central Park, Midway, SFO, Miami, LAX). An Action Network review lists Weather among Polymarket US categories. — [Polymarket US Weather FAQs (snippet only)](https://docs.polymarket.us/faqs/weather-faqs); [Action Network review (snippet only)](https://www.actionnetwork.com/prediction-markets/polymarket)
- **QCEX acquisition.** No source retrieved in this session documented the QCEX acquisition details. Only the CFTC-order and app-launch coverage above was found.

### Inferences
- A US-based research team can observe international weather market data through the public Gamma/CLOB APIs (unauthenticated reads worked) but cannot place new orders. Any "tradable by US participants" comparison should use Polymarket US contracts, which reportedly share Kalshi's CLI/station design.

### Gaps
- The Polymarket US weather contract specs, bucket design, fees, launch date and volumes are unverified because docs.polymarket.us and polymarket.us were blocked by the network proxy.
- The QCEX acquisition date and price were not verified in this session.
