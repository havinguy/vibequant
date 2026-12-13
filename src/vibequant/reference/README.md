# Shipped reference data

Public facts only, each row linked to the public document it comes from. Links, not copies: the PDFs are not stored here.
A row without a qualifying source is not shipped (it is not interpolated and not flagged); years and eras that could not
be sourced are simply absent.

**Allowed sources**: HOSE (`hsx.vn`, `staticfile.hsx.vn`), the State Securities Commission (`ssc.gov.vn`), the Ministry of
Finance and government legal gazettes (`vbpl.vn`, `chinhphu.vn`, `congbao.chinhphu.vn`), VSD (`vsd.vn`), and a HOSE or SSC
document hosted by a third party with its URL as published. Never press, broker notes, news sites or price vendors.

## `hose_holidays.csv`
`date, type, name, source_url, source_doc, source_date, retrieved`

- `type`: `holiday` (a weekday closure listed in the HOSE notice), `compensatory` (only where the notice itself says the day is
  "nghỉ bù" or the notice is titled as a swap of the weekly day off), `closure` (any other ad-hoc closure). Days that follow from
  a swap notice with named working Saturdays but are not labelled "nghỉ bù" are typed `holiday`. Weekends are implicit and not listed.
  Event names are taken from the notice; where one notice gives a single lumped range (for example 28/04-01/05/2015) the split into
  Hung Kings' Day and Reunification/Labour Day is calendar inference.
- `source_url` is the HOSE document (PDF on `staticfile.hsx.vn`) or the public notice page on `hsx.vn`; `source_doc` is the
  notice number and title where the number is legible; `source_date` is the date written on the notice, or the page's posting date where the notice number and date are not printed on the hsx.vn page (the `source_doc` says so); `retrieved` is the day
  the link was checked.
- Later notices that change an earlier schedule are used for the dates they change (for example the April 2024 update of the
  30/4 and 1/5 closure, the December 2025 update of the New Year closure).

## `hose_calendar_coverage.csv`
`year, covered, notice_ids`. A year is **covered** only when its annual HOSE holiday notice was found and read; ad-hoc notices
found for other years are listed but do not make the year covered. `TradingCalendar.hose(start, end)` raises a `ValueError` for
any range that touches an uncovered year and points to `from_observed_dates` or `from_holidays` with your own table.

## `price_bands.csv`
`exchange, start, end, band_pct, band_kind, applies_to, last_confirmed, last_confirmed_doc, source_url, source_doc, source_date, retrieved`

- `applies_to`: `normal`, `first_day`, `resumption`, `other`. Eras never overlap for one exchange and `applies_to`
  (`BandTable.shipped(applies_to)` enforces this).
- `band_kind`: `exact` (the band that applied) or `minimum` (the rule text fixed only a floor, "at least +/-20%", and the exchange could
  set a wider band). A lookup that lands on a `minimum` row raises `MinimumBandError` (it is also what `limit_hit(..., bands=...)` does):
  the floor is never used silently; supply the actual band yourself, for example `limit_hit(..., band=...)`.
- `start` and `end` are effective dates read from the texts: for `normal` rows, the date a document says the band changed; for the
  other rows, the effective date of each rule text that was read. Decision 894/QĐ-SGDHCM (30/12/2020, which amends the 2018 band decision 67/QĐ-SGDHCM) was not read; it does not touch the first-day rule in the Quy chế. Where the date a text started or stopped applying was not read from a
  document, no row is shipped (a lookup raises `KeyError` rather than guessing).
- An empty `end` means no later change was found. `last_confirmed` is the latest date **stated in the text of a document read** that shows the row
  in force, and `last_confirmed_doc` names it (and any later, undated confirmation). For a row that has an `end`, it is the date of the
  text that replaced it, which shows the row was in force until then. The table says nothing about dates after `last_confirmed`.
- **HOSE first-day band**: shipped eras, each from a text read: 2016-09-12 to 2018-03-01 (Decision 341/QĐ-SGDHCM: "at least ±20%", `minimum`),
  2018-03-02 to 2021-07-04 (Decision 66/QĐ-SGDHCM: "at least ±20%", `minimum`), and from 2021-07-05 (Decision 352/QĐ-SGDHCM: ±20%, `exact`).
  **Not shipped**: 2007-04-17 onward (Decision 25/QĐ-TTGDHCM: exact ±20% of the expected price, replaced by Decision 124/QĐ-SGDHCM of 09/10/2007, not
  read), the period of Decisions 124/2007 and 40/2008 (not read), the period from 2012-03-05 (Quy chế 02/2012/QĐ-SGDHCM, "at least ±20%") to the
  2016 text (the 2014 Decision 314/QĐ-SGDHCM was not found, so when the 2012 text stopped applying is unknown).
- **HOSE resumption band** (first day after a suspension of more than 25 days): ±20% from 2016-09-12. Article 12 of Decisions 341, 66 and 352 each state a flat
  ±20%, so one `exact` row covers them; the 2026 HOSE guide words the threshold "25 or more". The 2012 text had a different rule (no band after more than 90 days).
- Not shipped (no read start date, or no decision read): HOSE ±5% before 2013-01-15, HNX ±7% before 2013-01-15, all UPCOM bands (the HNX decision was not
  found), HNX and UPCOM first-day bands, HOSE ex-rights-day ±20%, any 2008 temporary bands.
- No tick sizes (v0.2).

## `vn30_membership.csv` and `vn30_changes.csv` (VN30 point in time)
`vn30_membership.csv`: `effective_date, ticker, shares_index, free_float_pct, source_tier, source_url, alt_source_url, source_doc, source_date, retrieved`.
30 tickers on every one of 53 dates (2012-02-06 to 2026-08-03). `shares_index` is the HOSE "index shares" (khối lượng lưu hành tính chỉ số);
`free_float_pct` is a percentage (85 means 85%; the 2012 launch list has one decimal). Both are filled **only** where the cited HOSE document discloses
them and only from a document that was parsed; they are never interpolated. A ticker whose HOSE list number was revised by a HOSE effective-date
notice of the same day has `shares_index` left empty (the list number is stale). The 2012-07, 2013-01 and 2013-07 lists give free float only.

`source_tier` (the meaning of the old "confidence" flag):

| tier | meaning |
|---|---|
| `hose_pdf` | the VN30 list (or quarterly update) is a HOSE document; `source_url` is the original on `staticfile.hsx.vn`, parsed. `alt_source_url` is a third-party copy with identical bytes, where one was found |
| `hose_pdf_third_party` | the same, but only a third-party host's copy of the HOSE document was found (none in the current table) |
| `hose_notice` | not a full list: membership = the previous shipped HOSE list with the add/drop of a single HOSE replacement notice applied (2013-09-24, 2015-07-14, 2026-05-13). Shares and free float only where the notice itself discloses them |
| `review_rule` | membership only: unchanged since the cited HOSE snapshot. Dates are the nominal quarter dates (first Monday of Feb/May/Aug/Nov), not HOSE-stated dates. The claim rests on no HOSE replacement notice in the notice index listing VN30 for the interval |

`effective_date` is the date the HOSE document states (for example 2023-05-04, not the first Monday, when HOSE was closed); `source_date` is the date of the
document (its file-name date, equal to the notice's posting date). `vn30_changes.csv`: `effective_date, action (add|drop), ticker, review, source_url,
source_doc, source_date, retrieved`: every add and drop, each citing the HOSE review-result notice (the page on `hsx.vn`) that announced it. Applying the
change table to the first snapshot with `vibequant.membership.apply_changes` reproduces the membership on every shipped date (tested).
The diff against the earlier study table is in `docs/vn30_table_diff.md`.
