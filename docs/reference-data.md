# Shipped reference data

Five small tables ship inside the package (`vibequant/reference/*.csv`, about 0.6 MB in total). Load them with `vibequant.reference`
(`holidays()`, `coverage()`, `bands()`, `vn30_membership()`, `vn30_changes()`) or through `TradingCalendar.hose`, `BandTable.shipped`
and `members`. Every row of the four sourced tables (all but the coverage table, which only summarises which years the holiday table covers) links to the public HOSE, SSC or government document it comes from (`source_url`, `source_doc`, `source_date`,
`retrieved`). The documents are linked, not copied. Allowed hosts are listed in `vibequant.reference.SOURCE_DOMAINS`.

## HOSE holidays: `hose_holidays.csv`

Columns: `date, type, name, source_url, source_doc, source_date, retrieved`. **163 closure dates**, 2011-01-31 to 2027-11-24:
140 `holiday` and 23 `compensatory` (a weekday off in lieu, only where the notice itself says so). Weekends are implicit and not listed.

**Coverage is per year** (`hose_calendar_coverage.csv`: `year, covered, notice_ids`). A year is covered only when its annual HOSE holiday notice
was found:

| covered (13 years) | not covered |
|---|---|
| 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020, 2024, 2025, 2026, 2027 | 2011 (all four closures are sourced but the annual schedule was not found), 2021, 2022, 2023 (no HOSE document was available) |

`TradingCalendar.hose(start, end)` raises `ValueError` for any range that touches a not-covered year.

## Price-limit eras: `price_bands.csv`

Columns: `exchange, start, end, band_pct, band_kind, applies_to, last_confirmed, last_confirmed_doc, source_url, source_doc, source_date, retrieved`.
Six rows:

| exchange | applies_to | band | kind | start | end |
|---|---|---|---|---|---|
| HOSE | normal | 7% | exact | 2013-01-15 | open |
| HNX | normal | 10% | exact | 2013-01-15 | open |
| HOSE | first_day | 20% | **minimum** | 2016-09-12 | 2018-03-01 |
| HOSE | first_day | 20% | **minimum** | 2018-03-02 | 2021-07-04 |
| HOSE | first_day | 20% | exact | 2021-07-05 | open |
| HOSE | resumption | 20% | exact | 2016-09-12 | open |

`band_kind` is `exact` (the band that applied) or `minimum` (the rule text said "at least 20%" and the exchange could set a wider band).
A lookup that lands on a minimum row raises `MinimumBandError`; supply the actual band yourself. `last_confirmed` is the latest date written in a
document that shows the row still in force. Eras that no readable document dates (for example HOSE ±5% before 2013, all UPCOM bands) are not shipped.

## VN30 membership: `vn30_membership.csv` and `vn30_changes.csv`

**50 snapshot dates x 30 tickers (1,500 rows)**, 2012-02-06 to 2026-08-03, and **122 changes** (61 adds, 61 drops), each citing the HOSE notice that announced it.
`apply_changes` over the change table reproduces the membership on every shipped date.

Columns: `effective_date, ticker, shares_index, free_float_pct, source_tier, source_url, alt_source_url, source_doc, source_date, retrieved`.
`shares_index` and `free_float_pct` (a percentage) are filled only where a HOSE document states them; nothing is interpolated.

| source tier | dates | meaning |
|---|---|---|
| `hose_pdf` | 37 | the VN30 list or quarterly update is a HOSE document (original on `staticfile.hsx.vn`), parsed |
| `hose_pdf_third_party` | 0 | the same, when only a third-party copy of the HOSE document was found (documented; no current rows) |
| `hose_notice` | 3 | a single HOSE replacement notice applied to the previous shipped list (2013-09-24, 2015-07-14, 2026-05-13) |
| `review_rule` | 10 | membership only, unchanged since the cited review; each date is stated by a HOSE quarterly-update notice |

Row counts by tier: 1,066 `hose_pdf`, 134 `hose_notice` (the three replacement dates plus 44 rows whose figure a later HOSE notice revised), 300 `review_rule`.
Shares are present on 1,021 rows and free float on 1,111. See the [diff against the earlier study table](vn30_table_diff.md) and the
[known gaps](known-gaps.md).
