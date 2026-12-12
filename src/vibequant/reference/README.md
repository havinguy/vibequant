# Shipped reference data

Public facts only, each row linked to the public document it comes from. Links, not copies: the PDFs are not stored here.
A row without a qualifying source is not shipped (it is not interpolated and not flagged); years and eras that could not
be sourced are simply absent.

**Allowed sources**: HOSE (`hsx.vn`, `staticfile.hsx.vn`), the State Securities Commission (`ssc.gov.vn`), the Ministry of
Finance and government legal gazettes (`vbpl.vn`, `chinhphu.vn`, `congbao.chinhphu.vn`), VSD (`vsd.vn`), and a HOSE or SSC
document hosted by a third party with its URL as published. Never press, broker notes, news sites or price vendors.

## `hose_holidays.csv`
`date, type, name, source_url, source_doc, source_date, retrieved`

- `type`: `holiday` (a weekday closure named as a holiday in the HOSE notice), `compensatory` (a weekday off in lieu, or a
  weekday swapped with a working Saturday, where the notice says so), `closure` (any other ad-hoc closure). Weekends
  are implicit and not listed.
- `source_url` is the HOSE document (PDF on `staticfile.hsx.vn`) or the public notice page on `hsx.vn`; `source_doc` is the
  notice number and title where the number is legible; `source_date` is the date written on the notice; `retrieved` is the day
  the link was checked.
- Later notices that change an earlier schedule are used for the dates they change (for example the April 2024 update of the
  30/4 and 1/5 closure, the December 2025 update of the New Year closure).

## `hose_calendar_coverage.csv`
`year, covered, notice_ids`. A year is **covered** only when its annual HOSE holiday notice was found and read; ad-hoc notices
found for other years are listed but do not make the year covered. `TradingCalendar.hose(start, end)` raises a `ValueError` for
any range that touches an uncovered year and points to `from_observed_dates` or `from_holidays` with your own table.

## `price_bands.csv`
`exchange, start, end, band_pct, applies_to, source_url, source_doc, source_date, retrieved`

- `applies_to`: `normal`, `first_day`, `resumption`, `other`. Eras never overlap for one exchange and `applies_to`
  (`BandTable.shipped(applies_to)` enforces this).
- `start` is the effective date read from the document that first set the band; a later text that merely restates a band is not
  used as its start. An empty `end` means no later change was found; the last restatement seen is in `PROVENANCE.md`.
- Only bands with a read start date are shipped. Missing eras (for example HOSE before 2013, HNX before 2013, UPCOM) are gaps.
- No tick sizes (v0.2).
