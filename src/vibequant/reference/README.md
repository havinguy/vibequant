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
`exchange, start, end, band_pct, applies_to, last_confirmed, last_confirmed_doc, source_url, source_doc, source_date, retrieved`

- `applies_to`: `normal`, `first_day`, `resumption`, `other`. Eras never overlap for one exchange and `applies_to`
  (`BandTable.shipped(applies_to)` enforces this).
- `start` is the effective date read from a document. For `HOSE normal`, `HNX normal` and `UPCOM normal` it is the date the
  band was changed (a document says "from X to Y, applying from D"). For `first_day` and `resumption` it is the effective date
  of the **earliest text read** that contains the rule; an earlier text that was not read could have set it sooner, so a lookup
  before `start` raises `KeyError` instead of guessing.
- An empty `end` means no later change was found. `last_confirmed` and `last_confirmed_doc` give the date and name of the
  latest document read that shows the row still in force; the table says nothing about dates after it.
- **First-day +/-20% (HOSE)**: intermediate rule texts reviewed: 2007 Decision 25/QĐ-TTGDHCM (+/-20% of the expected price),
  2012 Quy chế 02/2012/QĐ-SGDHCM, 2016 Decision 341/QĐ-SGDHCM, 2018 Decision 66/QĐ-SGDHCM (each: "at least +/-20%"), 2021
  Decision 352/QĐ-SGDHCM (+/-20%), and the HOSE rule guide (file T2.2026, PDF created 2026-04-15). **Not reviewed**: Decisions 124/QĐ-SGDHCM (09/10/2007) and
  40/QĐ-SGDHCM (24/11/2008), which the 2012 Quy chế says it replaces (Decision 25 therefore appears to have been replaced in
  2007), the 2014 Decision 314/QĐ-SGDHCM, the companion band decisions 342/QĐ (2016) and 67/QĐ (2018) for the first-day rule, and the
  2022 and 2025 rule texts (the 2025 text is cited by the 2026 guide). The rule is assumed unchanged between 2007-04-17 and
  `last_confirmed`; the 2012-2018 texts word it as a minimum ("tối thiểu"), the others as a flat +/-20%.
- **Resumption (HOSE)**: +/-20% on the first day after a suspension of more than 25 trading days (the 2026 guide words it "25 or more");
  first seen in the 2016 text.
  The 2012 text had a different rule (no band after more than 90 days) and the 2014 text was not read.
- UPCOM +/-15% from 2015-07-01 is lower confidence: it rests on one sentence of an SSC portal item (an HNX monthly report dated
  08/07/2015) that reports the HNX decision; the year is inferred from the item date and the decision itself was not read.
- A few 2012 rows are typed `compensatory` from the annual 2012 schedule ("nghỉ bù theo Luật Lao động"); the later single-event
  notices for the same dates say only "theo quy định" and agree on the date.
- Only bands with a read start date are shipped. Missing eras (HOSE +/-5% before 2013, HNX +/-7% before 2013, UPCOM +/-10%,
  HNX +/-30% and UPCOM +/-40% first-day, any 2008 temporary bands) are gaps.
- No tick sizes (v0.2).
