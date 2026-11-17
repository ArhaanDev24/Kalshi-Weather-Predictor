# LaGuardia (KLGA) vs Central Park (KNYC) daily maximum: own calculation

Source: NWS daily climate reports (CLI) via the Iowa Environmental Mesonet JSON service
(https://mesonet.agron.iastate.edu/json/cli.py?station=KNYC|KLGA&year=YYYY), fetched 2026-11-17.
Days with a numeric high at both stations: 3,969 (2016-01-01 to 2026-11-16).

KLGA minus KNYC, °F:
- mean +0.79, standard deviation 1.83
- identical on 20.7% of days; within 1°F on 56.6%; 3°F or more apart on 18.8%
- monthly mean: Jan +0.61, Feb +0.21, Mar −0.36, Apr −0.92, May +0.45, Jun +1.43, Jul +1.79,
  Aug +1.58, Sep +1.19, Oct +1.67, Nov +1.10, Dec +0.70 (spring sea-breeze cooling at LaGuardia;
  summer/autumn LaGuardia warmer)

Implication: with 2°F buckets, Polymarket's NYC contract (KLGA via Wunderground) and Kalshi's
(KNYC) often settle on different brackets; cross-venue price gaps are not arbitrage.
