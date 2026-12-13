# Known gaps

A public summary of what the shipped reference data does **not** contain, and what is only partly sourced.

## Holidays

- **2011** has all four closures sourced, but the annual schedule was not found, so the year is not marked covered.
- **2021, 2022, 2023**: no HOSE document was available for these years. `TradingCalendar.hose` refuses them.

## Price-limit bands

- Bands before 2013 (HOSE ±5%), HNX ±7% before 2013, all UPCOM bands, and the HNX and UPCOM first-day bands have no readable start date in a
  qualifying document and are not shipped.
- The HOSE first-day band is shipped only from 2016-09-12: the rule texts of 2007-2016 could not be fully read, and 2016-09 to 2021-07 states a minimum
  only (`MinimumBandError`).
- The ±20% ex-rights-day band and any temporary bands of 2008 are not shipped.

## VN30 membership

- Three quarter dates that no HOSE notice or citable rule states (2018-02-05, 2018-08-06, 2019-02-04) are not shipped. Membership on them equals the previous snapshot.
- The 10 `review_rule` dates carry membership only. The quarterly update lists for 2018-2022 were not collected.
- Figures revised by a HOSE notice were found with a keyword search of notice titles; a revision notice with an unusual title could be missed.

## Index rules

- `rule_ad` is cited to HOSE's summary of the HOSE-Index v4.0 rules; the full text was not read.
- No HOSE text was found for the effective-date rule, `cutoff` / `cap_date`, or the 10% and 15% caps ("citation pending" in the docstrings).
- `ff_round` defaults to HOSE's round-up rule for every period, but HOSE's 2019 amendment applies from April 2019; era-aware rounding is a v0.2 item.
- The 40% same-sector cap that v4.0 adds for VN30 is available (`use_sector=True`, with your own sector labels) but is off by default and not switched on by date (v0.2).

See [HOSE-Index rule citations](hose_index_rule_citations.md) for the detail.
