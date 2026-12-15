# Changelog

## 0.1.0 (unreleased; release prepared, nothing published yet)

Highlights only.

- **Integrity (P2):** SHA-256 manifests and their verification, write-once outputs, `DataCap` (a frozen file ends exactly on its cap date), prefix checks, stock-revision
  overlap checks, quality flags and incomplete-bar filters.
- **Returns, limits, calendar (P2-P3):** overnight / intraday decomposition (with the first-night fix), night classification, price-limit tests
  (`limit_hit`, `BandTable`), `TradingCalendar` built from observed dates or a sourced holiday table.
- **Index membership and futures (P3):** point-in-time membership tables (`members`, `apply_changes`, `validate_table`), review schedule rules, capping and
  `rebuild` / `validate_rebuild`, a HOSE list PDF parser, VN30 futures expiry and roll days, front-month stitching and the roll-gap repair.
- **Sources and scaffold (P4):** a `DataSource` protocol and `CSVSource` with a declared schema; `vibequant init` scaffolds a pre-registered study and
  `vibequant check claims` / `check locks` validate it.
- **Data-leak guard:** pre-commit and CI checks that keep price data and private material out of the repository, and a pre-publication history scan.
- **Reference data, calendar and bands (sourcing A):** the HOSE holiday table (163 closures, 13 covered years, per-year coverage table), `TradingCalendar.hose`,
  and the price-limit eras (`BandTable.shipped`, including minimum-only bands that raise `MinimumBandError`). Every row links to its public source.
- **Reference data, VN30 (sourcing B):** VN30 membership on 50 dates and 122 changes, each citing a HOSE document, with four source tiers; `MissingSharesError`
  (no silent fill of a missing share count or free float); `ff_round` follows HOSE's round-up rule; rule citations for the HOSE-Index rules where a text was found.
- **Reproduction check:** the code extracted in P2 and P3 was checked against the results of the studies it came from, in a private reproduction gate whose records are kept outside this repository (the studies' data is private). P2: 29 of 29 targets pass, one of them by a documented discrepancy in the source study; P3: 14 of 14 targets pass; the gate's results were identical across reruns.
- **Numpy 2.5 compatibility (Q41):** explicit-unit timedeltas, with a warning-as-error test.
- **Release prep (P5a):** documentation site source (built locally), runnable examples on synthetic data, disclaimer and data note, packaging checks.

Known gaps are listed in the documentation (`docs/known-gaps.md`).
