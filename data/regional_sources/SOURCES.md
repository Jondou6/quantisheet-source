# Regional cost database: where the numbers come from

Everything here is free public data from the US government. No licensed cost guide or
other licensed cost data is in QuantiSheet.

| File | What | Source | Read |
| --- | --- | --- | --- |
| `bea_rpp_goods_2025_state.csv` | Regional Price Parities, goods, 2025 (US = 100), 50 states + DC | U.S. Bureau of Economic Analysis, released Dec 2026, via FRED's release table: https://fred.stlouisfed.org/release/tables?eid=233639&rid=403 (series `{ST}RPPGOOD`) | 2026-12-12 |
| `bea_rpp_goods_2025_metro.csv` | Regional Price Parities, goods, 2025, 365 metro areas (MSAs) | U.S. Bureau of Economic Analysis via FRED: https://fred.stlouisfed.org/release/tables?eid=233895&rid=403 | 2026-12-12 |
| `oews_may2025_state_median_hourly.csv` | Median hourly wage, all industries, May 2025, for 17 construction occupations (SOC 2018), every state + DC and the US | U.S. Bureau of Labor Statistics, Occupational Employment and Wage Statistics (OEWS) state file, as republished per occupation at https://wagedex.com/jobs/&lt;occupation&gt; (the same republication the 2026 starter book used) | 2026-12-12 |

Checks made when these were read: the wages for Florida times the starter
book's own factors (x 1.02 to Jan 2026, x 1.4352 Florida burden) give the
starter book's Florida rates to the cent for Laborer, Carpenter,
Electrician, Plumber, Operator, Cement Finisher, Mason, Painter, Roofer,
Drywall Hanger, Sheet Metal Worker, Ironworker, HVAC Mechanic, Glazier and
Truck Driver, so the two sources agree.

A metro area's goods index is BEA's own figure. Most smaller metro areas
carry the "rest of state" value (BEA publishes separate figures for the
large metros), so many small metros show the same number as each other.

To rebuild the database and the starter book's added states after editing
these files:

    python tools/build_regional_costs.py

Newer figures: BEA publishes the next year's RPPs each December and BLS the
next OEWS each spring. Replace the CSVs, bump `VERSION` in the tool, run it,
and publish `app/data/regional_costs.json` at
https://quantisheet.com/data/regional-costs.json so every copy's
**Check for Update** picks it up.
