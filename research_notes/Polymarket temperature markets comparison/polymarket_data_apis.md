# Polymarket public market-data APIs for a zero-lookahead dataset of daily highest-temperature markets

All live tests below were run with `curl` on 2026-11-17 (about 12:00 UTC) with no authentication. "TESTED" means I made the call myself and the result is quoted. "DOC" means the claim comes from docs.polymarket.com and I did not test it. "UNTESTED" means the claim is my inference or comes from memory and has not been checked.

Reference objects used in the tests:
- NYC event for 10 Nov 2026: slug `highest-temperature-in-nyc-on-november-10-2026`, event id `1338990`, series `nyc-daily-weather` (series id `10005`).
- Its winning bucket "62-63°F": conditionId `0x676409b9323023df8a0f2df12b62283451da5b2912a1a32f4eb2422f79ff4516`, YES token `105559142834934665224929530131835272411798709461185987442932768372536836082507`, NO token `54902908358155440853404571865408141099721710997761090343414080421560135858572`.
- Old event for 22 Jan 2025: slug `highest-temperature-in-nyc-on-jan-22`, the first NYC event (event id `17014`).

## Gamma API: listing every highest-temperature event and market

### Takeaway
List NYC events with `GET https://gamma-api.polymarket.com/events/keyset?series_id=10005&closed=any&limit=100`, follow `next_cursor` (passed back as `after_cursor`), and send `Accept-Encoding: gzip`. That returned 663 NYC events covering observation dates 22 Jan 2025 to 19 Nov 2026, with 7 calendar days missing. Each event embeds its bucket markets. Each market carries `groupItemTitle` (the bucket label), `clobTokenIds`, `outcomes`, `outcomePrices`, `umaResolutionStatus`, `closedTime` and the other fields you need. Read the date from the slug or title, not from `endDate`. Filtering by the `highest-temperature` tag misses most of the history.

### Cited Findings
- **Deprecation (TESTED):** `GET /events?slug=...` still works. Its response headers include `deprecation: true`, `sunset: Fri, 01 May 2026 00:00:00 GMT` and `warning: 299 - "use /events/keyset"`. Gamma responses carry `cache-control: public, max-age=300` and come through CloudFront, so data can be up to 5 minutes stale. — [live call](https://gamma-api.polymarket.com/events?slug=highest-temperature-in-nyc-on-november-10-2026)
- **Keyset pagination (DOC + TESTED):** `/events/keyset` takes `after_cursor`, the `next_cursor` value from the previous response. It rejects `offset` with a 422. `limit` is "max 100". The response shape is `{"events":[...],"next_cursor":"..."}`. Supported filters include `id, slug, closed, live, featured, title_search, liquidity/volume min/max, start_date_min/max, end_date_min/max, start_time_min/max, tag_id, tag_slug, exclude_tag_id, related_tags, tag_match, series_id, game_id, event_date, event_week, recurrence, created_by, parent_event_id, include_children, order, ascending`. `closed` takes `true`, `false` or `any`, and leaving it out returns both. — [List events (keyset)](https://docs.polymarket.com/api-reference/events/list-events-keyset-pagination.md)
- **gzip pitfall (TESTED):** a request with `limit=500` and no gzip header returned `{"error":"gzip_required","hint":"send the header Accept-Encoding: gzip. /events and /events/keyset pages with limit above 50 are served compressed only."}`. With `curl --compressed` and `limit=500`, the server silently capped each page at about 100 events: 663 events came back in 7 pages in 3.9 s. — live call `https://gamma-api.polymarket.com/events/keyset?series_id=10005&limit=500`
- **NYC count and date range (TESTED):** `series_id=10005` returned 663 unique events.
  - 660 have `closed=true` and 3 are open (17, 18 and 19 Nov 2026).
  - By `endDate` year: 339 in 2025 and 323 in 2026. The first event was created on 2025-01-21 for 22 Jan 2025.
  - Slug patterns:
    - 659 are `highest-temperature-in-nyc-on-<date>`.
    - 3 are `arch-highest-temperature-in-nyc-on-may-{17,18,19}-2026`. These are real traded events (volume $122k, $48k and $9k), and 19 May 2026 also has a normal-slug twin.
    - 1 is `highest-temperature-in-new-york-city-on-jan-26` (2025).
  - Slugs carry no year until the 2026 format (`...-on-november-10-2026`). Older slugs look like `...-on-jan-22` and `...-on-may-13`.
  - Every title matches the pattern "Highest temperature in NYC on X?".
  - Observation days in 22 Jan 2025 to 19 Nov 2026 with no event (by `endDate`): 2025-01-27, 2025-02-10, 2025-04-06, 2025-04-22, 2025-05-09, 2025-05-12, 2026-06-18. 2025-05-12 is probably not really missing (see the `endDate` finding). — keyset enumeration, TESTED
- **Hidden inactive events (TESTED):** `GET /series/10005` embeds events that keyset never returns, all with `active=false`:
  - `highest-temperature-in-nyc-on-feb-10`, `-april-6` and `-april-22`: closed, volume 0, with a winner set in `outcomePrices`.
  - `arch1highest-temperature-in-nyc-on-may-4`, `-may-29-761` and similar: `outcomePrices` is null.
  - `/events?slug=highest-temperature-in-nyc-on-feb-10` returns `[]`, but `/events/slug/<slug>` returns the event.

  These have zero volume, so they do not affect the price dataset, but they explain three of the "missing" days. — [series](https://gamma-api.polymarket.com/series/10005)
- **"polyv2-" test events (TESTED):** the series also embeds Protocol-V2 events such as `polyv2-highest-temperature-in-nyc-on-november-16-2026`, `polyv2-highest-temperature-{atomic,buckets,thresholds}-in-nyc-on-...`. They have `version: "v2"`, null volume and placeholder prices such as `["0.5","0.5"]`. They carry the same tags, but keyset by `series_id` and keyset by `tag_slug` both excluded them. Drop them anyway (filter on `version=='v1'`, or drop the `polyv2-` slug prefix).
- **The tag filter is incomplete (TESTED):** the event tags are `weather (84)`, `recurring (101757)`, `hide-from-new (102169)`, `new-york-city (100091)`, `daily-temperature (103040)` and `highest-temperature (104596)`. But `tag_slug=highest-temperature&closed=any` returns only 276 NYC events (dates 2025-12-30 to 2026-11-19), because older events were never given that tag. That same query returned 12,340 events across 53 city series in 124 pages (66 s). Examples: nyc 276, dallas 275, london 275, seoul 275, toronto 275, … lagos 35, plus 6 with no series. **Enumerate by `series_id` for each city.** — keyset enumeration, TESTED
- **Event fields (TESTED):**
  - `id, slug, ticker, title, description, resolutionSource, startDate, creationDate, endDate, createdAt, updatedAt, closedTime, active, closed, archived, restricted, volume, openInterest`
  - `negRisk, negRiskMarketID, enableNegRisk`
  - `eventDate` (e.g. `"2026-11-10"`, but missing on 416 of 663 NYC events)
  - `seriesSlug`, `series[]`, `tags[]`, `markets[]`, `automaticallyResolved`, `version`
- **Market (bucket) fields (TESTED on the 10 Nov 2026 event; values shown are for the "51°F or below" bucket):**
  - Identity: `id, question, conditionId, slug, questionID, negRiskRequestID`
  - Bucket label: `groupItemTitle` (e.g. "51°F or below", "52-53°F", … "70°F or higher") and `groupItemThreshold` (bucket ordinal "0".."10")
  - Outcomes and prices: `outcomes` (`"[\"Yes\", \"No\"]"`), `outcomePrices` (`"[\"0\", \"1\"]"`), `clobTokenIds` (`"[\"<YES token>\", \"<NO token>\"]"`). All three are JSON-encoded strings and must be parsed a second time.
  - Dates: `startDate, endDate, endDateIso, startDateIso, createdAt, closedTime ("2026-11-11 06:09:56.32904+00"), umaEndDate, acceptingOrdersTimestamp, eventStartTime ("2026-11-10T05:00:00Z", local midnight ET)`
  - Resolution: `umaResolutionStatus ("resolved")`, `umaResolutionStatuses ("[\"proposed\", \"proposed\"]")`, `resolvedBy`, `automaticallyResolved`, `resolutionMechanism ("oracle")`
  - Volume and quotes: `volume`, `volumeClob`, `lastTradePrice`, `bestBid`, `bestAsk`, `spread`
  - Trading: `orderPriceMinTickSize (0.001)`, `orderMinSize (5)`, `acceptingOrders`, `enableOrderBook`
  - Fees: `feesEnabled (true)`, `feeType ("weather_fees")`, `feeSchedule {"exponent":1,"rate":0.05,"takerOnly":true,"rebateRate":0.25}`, `makerBaseFee/takerBaseFee (1000)`
- **Bucket structure over time (TESTED):**
  - 7 markets per event from Jan 2025 through Jan 2026 (one event in May 2025 has 6).
  - 9 markets during Feb–Mar 2026.
  - 11 markets from mid-March 2026 onward (2°F bins plus two tails). — keyset enumeration
- **Resolution source changed over time (TESTED, from the `resolutionSource` field):**
  - Wunderground KLGA from 2025-01-22 to 2026-08-22 (some early-2026 events have the field empty).
  - `weather.gov/wrh/timeseries` from 2026-08-23 to 2026-10-22.
  - `aviationweather.gov/api/data/metar` (KLGA METAR "T-group" tenths, °C converted to °F) from 2026-10-23 onward.
  - The full rule text is in the `description` field.

### Inferences
- **`endDate` is not the end of trading or the observation date.** It is set to `YYYY-MM-DDT12:00:00Z` of the observation date for 657 of 662 events, which is mid-day while the market keeps trading. The 10 Nov 2026 market traded until about 2026-11-11 06:09 UTC. Some events are off by a day: slug `...-on-may-12` has `endDate` 2025-05-13, which duplicates `...-on-may-13`. Take the observation date from the slug or title, plus the year from `createdAt`/`endDate`, or from `eventDate` when present. Use `closedTime` or the last trade as the effective trading end.
- To keep a dataset free of lookahead, use only `createdAt`/`startDate` (when the market existed) and the bucket definitions as "ex-ante" metadata. `outcomePrices`, `lastTradePrice`, `bestBid` and `bestAsk` in Gamma are final or current snapshots and must never be used as historical features.

### Gaps
- I did not test `/markets/keyset` separately. Embedded `markets[]` in events was enough.
- Why the 7 dates are missing (other than the 3 inactive zero-volume events) was not investigated.

## CLOB /prices-history (and data-api /v2/prices-history)

### Takeaway
`GET https://clob.polymarket.com/prices-history?market=<token_id>&startTs=<s>&endTs=<e>&fidelity=1` returns about 1-minute points for both resolved and very old markets (tested back to Jan 2025), provided the window is 15 days or less. `interval=max` returns nothing for old markets and only about 10-minute points for recent ones. The series is the order-book midpoint, not the last trade.

### Cited Findings
- **Documented parameters (DOC):** `market` (asset/token id, required), `startTs`, `endTs` (unix seconds), `interval` (one of `max, all, 1m, 1w, 1d, 6h, 1h`), `fidelity` ("accuracy in minutes, default 1 minute"). The response is `{"history":[{"t":<unix>,"p":<price>}]}`. There is also `POST /batch-prices-history`, with `markets` capped at 20 token ids plus `start_ts`, `end_ts`, `interval` and `fidelity`. I did not test the batch endpoint. — [Get prices history](https://docs.polymarket.com/api-reference/markets/get-prices-history.md), [Batch](https://docs.polymarket.com/api-reference/markets/get-batch-prices-history.md)
- **Tests on the resolved 10 Nov 2026 YES token, window 8 Nov 00:00Z to 12 Nov 00:00Z (TESTED):**
  - `startTs/endTs` with no fidelity or `fidelity=1`: 4,187 points, median step 60 s, from 2026-11-08T08:12:18 (p=0.33) to 2026-11-11T06:10:20 (p=0.9995). So the series runs through resolution and the endpoint works for resolved markets.
  - `fidelity=5`: 827 points, median step 300 s.
  - `fidelity=60`: 69 points, step about 3,600 s.
  - `startTs` alone: the same 4,187 points.
  - `endTs` alone: `{"error":"invalid filters: 'startTs' and 'endTs' interval is too long"}`.
  - `interval=max` or `interval=all`, with or without `fidelity=1`: 408 points, step about 575 s, meaning `fidelity` is ignored there. `interval=max&fidelity=60` gave 69 points and `fidelity=1440` gave 3 points.
  - `interval=1d`: empty, because it is relative to now.
  - `interval=1d` combined with `startTs`: `{"history":[]}`.
  - `interval=1w&fidelity=1`: `{"error":"invalid filters: minimum 'fidelity' for '1w' range is 5"}`.
- **Range cap (TESTED):** a binary search on `endTs - startTs` found that the maximum accepted window is exactly 1,296,000 s (15 days). Longer windows return the "interval is too long" error, and this was the same with `fidelity` 1 and 60.
- **Old market, 22 Jan 2025 winning token (TESTED):**
  - `interval=max` and `interval=max&fidelity=1` both return **0 points**.
  - `startTs`=2025-01-20 and `endTs`=2025-01-24 return 2,455 points, median step 60 s, from 2025-01-21T16:50:03 (p=0.5) to 2025-01-23T09:44:04 (p=0.9995).
  - A 60-day window was rejected as too long.

  So 1-minute history is retained back to the first market, but only through explicit windows of 15 days or less.
- **Midpoint, not last trade (TESTED):**
  - On the 10 Nov token, 114 history points come before the first trade in data-api `/v2/trades` (first fill 2026-11-08T10:05:39Z; history starts 08:12:18Z at p=0.33).
  - Of 4,073 points after the first fill, only 207 equal the most recent fill price, while 1,765 end in a half-tick such as 0.4355, which is typical of (bid+ask)/2.
  - Live check on the 18 Nov "64-65°F" token: the latest history points were p=0.4435, `/midpoint` gave 0.436, and `/last-trade-price` gave 0.411 SELL.
  - The docs say the displayed price "is the midpoint of the bid-ask spread. If the spread is wider than $0.10, the last traded price is shown instead." It is UNTESTED whether `/prices-history` applies that over-$0.10 fallback. — [Prices & Orderbook](https://docs.polymarket.com/concepts/prices-orderbook.md)
- **Timestamps (TESTED):** points land at irregular sampling times, about 60 s apart and sometimes closer: the minimum step seen was 15 s with `startTs` only. The final point can be duplicated (two identical `t` values in a live call). Response header: `cache-control: public, max-age=90`.
- **data-api `/v2/prices-history` (DOC + TESTED):**
  - Parameters: `token_id`, then exactly one of `start` (+ optional `end`, exclusive), `interval` or `as_of`, plus optional `bucket_seconds` (60–86400), `limit` (up to 10,000) and `cursor`. The response is `{"data":[{"timestamp","price","resolution_seconds"}],"pagination":{...}}`.
  - The docs say the store is graded: raw (1-minute) data is kept for at least 7 days, 5-minute for at least 60 days and 30-minute for at least 90 days. 3-hour data is permanent from July 2026 and 12-hour data is permanent for all history. `start` alone is capped at 15 days back.
  - TESTED: for the Jan 2025 token, `start/end` returned only 4 points at `resolution_seconds` 10800, and `bucket_seconds=60` returned `[]`. For the 10 Nov 2026 token, `bucket_seconds=60` data began only at 2026-11-09T15:00Z, the raw window edge.
  - TESTED: `as_of=<ts>` returned the latest observation at or before that time, for example `{"timestamp":1794236100,"price":0.62,"resolution_seconds":300}`. That form is useful for point-in-time reads.
  - **Conclusion: for deep fine-grained history, use CLOB `/prices-history` with windows of 15 days or less.** — [Data API overview](https://docs.polymarket.com/api-reference/data-api/overview.md), [Get a token's price history](https://docs.polymarket.com/api-reference/markets/get-a-tokens-price-history.md)

### Inferences
- These are short-lived markets (about 2–3 days from creation to resolution), so one `startTs=createdAt-1h` / `endTs=closedTime+1h` request per token at `fidelity=1` captures the full life. Each bucket has 2 tokens, and the NO side should be close to 1 minus the YES side (UNTESTED that the series are exact complements).
- For zero lookahead, timestamp `t` is the sample time. Treat the price at `t` as known only at or after `t`. Do not interpolate forward from future points.

### Gaps
- Whether the CLOB 1-minute archive is truly kept indefinitely (it was present for a 22-month-old market) is not documented for the CLOB endpoint.
- `POST /batch-prices-history` was not tested.

## Order book: /book, /books, /price, /midpoint, /spread, and historical bid/ask

### Takeaway
Live L2 book data is public: `/book`, `/books`, `/price`, `/midpoint`, `/spread` and `/last-trade-price`. Every one of them returns "No orderbook exists" once a market resolves, and I found no public endpoint for historical bid/ask snapshots. For backtests, approximate the spread from the midpoint series plus fills from `/v2/trades`, or reconstruct from on-chain `OrderFilled` events. Polling `/book` live yourself is the only way to get true historical bid/ask.

### Cited Findings
- **Live tests on the 18 Nov 2026 "64-65°F" YES token (TESTED):**
  - `GET /book?token_id=<id>` returns `{market, asset_id, timestamp (ms), hash, bids[], asks[], min_order_size:"5", tick_size:"0.001", neg_risk:true, last_trade_price:"0.411"}`.
  - The book had 24 bid levels and 55 ask levels. Bids are sorted ascending, so the best bid is last (0.397). Asks are sorted descending, so the best ask is last (0.474).
  - `GET /price?token_id=<id>&side=BUY` returned `{"price":"0.397"}`, the best bid. `side=SELL` returned `{"price":"0.474"}`, the best ask. The side names are easy to read backwards.
  - `GET /midpoint` returned `{"mid":"0.4355"}`, `GET /spread` returned `{"spread":"0.077"}`, and `GET /last-trade-price` returned `{"price":"0.411","side":"SELL"}`.
  - `POST /books` with body `[{"token_id":...},{"token_id":...}]` returned an array of books.
  - At the same moment, Gamma showed bestBid 0.402 and bestAsk 0.481. Gamma lags the CLOB because of its 300 s cache.
- **Resolved token (TESTED):** `/book` and `/midpoint` return `{"error":"No orderbook exists for the requested token id"}`. `GET /markets/<conditionId>` still works and shows `enable_order_book:false`, `accepting_orders:false`.
- **Documented limits (DOC):** `/book`, `/price` and `/midpoint` allow 1,500 requests per 10 s. `/books`, `/prices` and `/midpoints` allow 500 per 10 s. — [Rate Limits](https://docs.polymarket.com/api-reference/rate-limits.md)
- **On-chain source (DOC):** the CTF exchanges emit `OrderFilled`, `OrdersMatched` and `FeeCharged`, and the Protocol V2 exchange emits the same events. These can be indexed for a complete fill history. — [Onchain Position Data](https://docs.polymarket.com/resources/onchain-position-data.md)

### Inferences
- Standard approximation (UNTESTED as a method): use the 1-minute midpoint from `/prices-history` as the mid. Estimate half-spread from (a) the tick or typical spread seen in fills (taker BUY vs SELL prices clustered around the mid), or (b) a fixed assumption. On a recent book the spread was 0.077 (TESTED once), which is wide, so assuming midpoint execution is optimistic. Add the weather taker fee from `feeSchedule` (rate 0.05, taker only) when estimating costs. The exact fee formula is UNTESTED.
- The Goldsky-hosted Polymarket "orderbook" subgraph (orderFilledEvents) is a commonly cited alternative (UNTESTED, from memory). I did not check its current URL or availability.

### Gaps
- No public historical order-book snapshot API was found in the docs index ([llms.txt](https://docs.polymarket.com/llms.txt)).
- The Goldsky subgraph was not checked.

## data-api /v2/trades and activity endpoints

### Takeaway
Data API v1 has been retired: `GET /trades` returns HTTP 410. Use `GET https://data-api.polymarket.com/v2/trades?condition=<conditionId>&limit=500[&taker_only=false]` and follow `pagination.next_cursor` (pass it back as `?cursor=`). It returned the complete fill history of a resolved NYC bucket. `/v2/activity` needs a `user`, so it is not usable for listing a market's activity.

### Cited Findings
- **v1 retirement (TESTED + DOC):** `GET /trades?market=...` returned HTTP 410 `{"error":"Data API v1 has been retired","migration":"https://data-api.polymarket.com/v2/",...}`. The docs say v1 retired on 2 Nov 2026. The v1 `offset` stopped at 10,000 rows. v2 uses opaque cursors, `snake_case` fields and `condition` (up to 20 ids), and returns 400 for `market` or `offset`. — [Migrate v1→v2](https://docs.polymarket.com/migrate/data-api-v1-to-v2.md)
- **v2 trades parameters (DOC):**
  - `user, limit, cursor`
  - `taker_only` (default true, "each fill is served once, on its taker side"; false includes maker rows)
  - `filter_type` (CASH or TOKENS), `filter_amount` (default minimum 0.01)
  - `start/end`, honored only for `user` queries. The condition and event_id queries "serve a fixed three-year window".
  - `condition`, `event_id` (up to 20), `side`
- **Row fields (DOC + TESTED):** `proxy_wallet, side, token_id, condition_id, size (shares), price, timestamp (block time, epoch s), title, slug, event_slug, icon, outcome ("Yes"/"No"), outcome_index, name, pseudonym, bio, profile_image(_optimized), transaction_hash`. There is no fill or log id, so de-duplicate on (tx hash, token, size, price, wallet). The page envelope is `{"limit","offset","has_more","next_cursor"}`. — [List trades](https://docs.polymarket.com/api-reference/feeds/list-trades.md)
- **Test on the 62-63°F bucket of 10 Nov 2026 (TESTED):**
  - `taker_only=false`: 1,051 rows in 3 pages (about 1.3 s), spanning 2026-11-08T10:05:39Z to 2026-11-11T06:09:10Z.
  - Default taker-only: 370 rows in 1 page, split Yes/BUY 186, No/BUY 133, No/SELL 28, Yes/SELL 23. There were no duplicate (tx, token, size, price) rows.
  - `limit=500` was accepted. Responses are newest-first.
  - Fills appear on both the YES and the NO token. To convert to the YES price, use p_yes = price for Yes and 1 − price for No.
- **Other v2 reads (TESTED):**
  - `GET /v2/activity?condition=...` returns `{"error":"required query param 'user' not provided",...}`.
  - `GET /v2/resolutions?condition=<id>` returns `{question_id, condition_id, status:"resolved", extended_review, was_disputed, proposed_price:"1000000000000000000", price:"1000000000000000000", transaction_hash, last_update_timestamp:"1794377346"}`.
  - `GET /v2/tokens?condition=<id>` returns, for each token, `{token_id, outcome, opposite_token_id, resolved:true, final_price:1.0, question_index:6, event_id, event_slug, neg_risk...}`.

### Inferences
- The "fixed three-year window" for condition queries covers the whole history of these markets (Jan 2025 onward). I did not test trade retrieval on a Jan 2025 condition.
- Trade timestamps are block times, so they are safe to use as "known at" times.

### Gaps
- I did not test whether a market with more than about 10k fills pages cleanly, or what the maximum `limit` is.
- I did not test trades for a 2025 condition.

## Rate limits by host

### Takeaway
The limits are IP-based Cloudflare throttles that delay or queue requests rather than reject them. data-api returns 429 with `Retry-After` under heavy load. The limits are generous for this workload.

### Cited Findings
- **General:** 15,000 requests per 10 s.
- **Gamma:** general 4,000/10 s; `/events` 500/10 s; `/markets` 300/10 s; `/markets` + `/events` listing combined 900/10 s; `/tags` 200/10 s; `/public-search` 350/10 s.
- **Data API v2:** general 800/10 s; `/v2/trades` 300/10 s; `/v2/activity` 200/10 s; `/v2/prices-history` 200/10 s.
- **Data API v1 (now retired):** general 1,000/10 s; `/trades` 200/10 s.
- **CLOB:** general 9,000/10 s; `/book`, `/price` and `/midpoint` 1,500/10 s each; `/books`, `/prices` and `/midpoints` 500/10 s each; `/prices-history` 1,000/10 s.
- Source for all of the above: [Rate Limits](https://docs.polymarket.com/api-reference/rate-limits.md)
- When throttled, requests "are throttled (delayed/queued) rather than immediately rejected". On data-api, "Heavy load answers with `429` and a `Retry-After` header". — [Rate Limits](https://docs.polymarket.com/api-reference/rate-limits.md), [Data API overview](https://docs.polymarket.com/api-reference/data-api/overview.md)
- No rate-limit headers were seen in responses (TESTED: Gamma, CLOB and data-api headers checked). I hit no throttling during about 200 sequential requests, including 124 keyset pages.

### Inferences
- The full NYC history is about 663 events × up to 11 buckets × 2 tokens, roughly 10k prices-history calls. That takes a few minutes, even rate-limited to about 50 requests/s.

### Gaps
- None material.

## Determining the winning bucket for a resolved market

### Takeaway
Four sources agree on the winner, and all are public:
- **Gamma:** `outcomePrices == ["1","0"]` on the winning bucket market, with `umaResolutionStatus == "resolved"`.
- **CLOB:** `GET /markets/<conditionId>` gives `tokens[].winner == true`.
- **data-api tokens:** `GET /v2/tokens?condition=...` gives `final_price` 1.0 and `resolved: true`.
- **data-api resolutions:** `GET /v2/resolutions` gives `price` 1e18 for YES.

### Cited Findings
- **10 Nov 2026 event (TESTED):** the 62-63°F market has `outcomePrices ["1","0"]`. All 11 markets have `umaResolutionStatus "resolved"` and `closed: true`. CLOB `/markets/0x6764…4516` returns `tokens:[{"outcome":"Yes","price":1,"winner":true},{"outcome":"No","price":0,"winner":false}]`. `/v2/tokens` returns `final_price: 1.0`. `/v2/resolutions` returns `status:"resolved", price:"1000000000000000000", was_disputed:false`.
- **All 660 closed NYC events (TESTED):** every one has exactly one bucket with `outcomePrices[0]=="1"`, and all 5,663 of their markets have `umaResolutionStatus=="resolved"`.
- **Jan 2025 event (TESTED):** each bucket market was resolved individually at different times. `closedTime` values ran from 2025-01-22 20:37 for buckets ruled out early to 2025-01-23 09:41 for the winner "21-22°F". The 2026 events resolve all buckets together, about 06:09 UTC the day after the observation date.

### Inferences
- For zero lookahead in the 2025 events, a losing bucket's price goes to about 0 as soon as the observed temperature passes it. That reflects real information at that time and is not lookahead. Do not use `closedTime` or the resolution as features before they happen.

### Gaps
- The handling of disputed or `extended_review` cases was not observed in NYC data, since all had `was_disputed:false` in the one checked.
- I did not review the py-clob-client and polymarket-apis READMEs. The docs now point to unified SDKs (`polymarket-client` for Python, `@polymarket/client` for TypeScript, v0.10.0+ for Data API v2) — [Migrate v1→v2](https://docs.polymarket.com/migrate/data-api-v1-to-v2.md).
