# Provenance

Every function, class or file copied from another repo gets a header line
`# from <repo>@<commit> <path>` and one row here. Refactors after the copy are listed in "changes".
Code that reuses only the *logic* of a source is marked `rewritten from the logic in ...` in the file and
listed in the second table: nothing in it is a text copy.

Sources are read-only: text was read with `git show <commit>:<path>`; no source module was imported or run.

## Copied (with a header in the file)

| vibequant location | from repo@commit | source path | symbol | copied on | changes after copy |
|---|---|---|---|---|---|
| `returns.decompose` | overnight-effect@2d6d993 | src/level_a.py | `decompose` | 2026-12-12 | adds `prev_date`, `prev_close`, `gap_days`, taken from the raw series before row 0 is dropped (the first-night fix in src/futures_basis_decomp.py `index_nights`); legs unchanged |
| `returns.leg_stats` | overnight-effect@2d6d993 | src/level_a.py | `leg_stats` | 2026-12-12 | `trading_days` is a parameter (was a module constant); docstring |
| `returns.leg_summary` | overnight-effect@2d6d993 | src/level_a.py | `summarize` | 2026-12-12 | renamed; `trading_days` parameter |
| `returns.drop_suspicious_open` | overnight-effect@2d6d993 | src/level_a.py | `main` (`--exclude-suspicious` branch) | 2026-12-12 | made a function; flag column name is a parameter; raises `KeyError` instead of `SystemExit` |
| `returns.exclude_years` | overnight-effect@2d6d993 | src/level_a.py | `main` (`--exclude-years` branch) | 2026-12-12 | made a function |
| `returns.limit_size_gap`, `returns.drop_limit_gaps` | overnight-effect@2d6d993 | src/level_b.py | `ticker_row` (`large_overnight_gap`) | 2026-12-12 | takes the legs, band, tolerance and comparison as parameters and goes through `limits.limit_hit_return`; defaults reproduce the original flag |
| `returns.one_day_only` | overnight-effect@2d6d993 | src/level_b_rebuild.py | `panels` (`gap == 1` mask) | 2026-12-12 | made a function over `decompose` output (the gap column comes from the raw series) |
| `integrity.StockRevisionError`, `integrity.check_stock_overlap` | overnight-effect@2d6d993 | src/fetch_indices.py | same names | 2026-12-12 | columns and price tolerance are parameters; the message names no data source or fetch path, no longer quotes an example row's prices or says "Stock data is frozen", and its revised-date range covers only the revised rows (the source used the whole overlap); `path` is optional. Comparison logic unchanged |
| `integrity.flag_suspicious` | overnight-effect@2d6d993 | src/fetch_indices.py | `flag_suspicious` | 2026-12-12 | tolerance is a parameter |
| `integrity.drop_incomplete` | overnight-effect@2d6d993 | src/fetch_indices.py | `_drop_incomplete` | 2026-12-12 | public; cutoff time and time zone are parameters |
| `integrity.quality_flags` | overnight-effect@2d6d993 | src/level_a.py | `quality_flags` | 2026-12-12 | none |
| `integrity.read_csv_manifest`, `integrity.verify_csv_manifest` | vn30-index-effect@f43f3fc | src/check_integrity.py | `check_manifests` | 2026-12-12 | split into a reader and a verifier; takes a manifest and a base folder instead of the repo root and a global `fails` list; returns a result object; hashes are stripped and lower-cased before comparing; `is_file()` replaces `exists()`; a manifest without `file` / `sha256` columns raises `ManifestError` (the source silently counted 0 rows) |
| `integrity.COLS`, `FLAG_TOL`, `PRICE_TOL`, `MARKET_CLOSE`, `VN_TZ` | overnight-effect@2d6d993 | src/fetch_indices.py | module constants | 2026-12-12 | values unchanged; `VN_TZ` is now the zone name string |
| `calendar.nth_weekday` | vn30-index-effect@f43f3fc | src/build_announcement_dates.py | `nth_weekday` | 2026-12-12 | docstring only |

## Rewritten from the logic only (no text copied)

| vibequant location | logic from | source path | what was kept |
|---|---|---|---|
| `returns.classify_nights` | overnight-effect@2d6d993 | src/level_c_futures.py (`build`), src/futures_basis_decomp.py (`futures_nights`) | the gap rule (1 day, Friday-to-Monday 3 days, anything longer); adds `other` and an optional holiday table |
| `calendar.TradingCalendar` (`next`, `prev`, `trading_gap`) | vn30-index-effect@f43f3fc; overnight-effect@2d6d993 | src/build_pre2018_membership.py (`next_td`, `prev_td`); src/futures_roll_gap_repair.py (`calendar`) | "first/last trading day strictly after/before"; the calendar built from observed dates. Linear scans replaced by `searchsorted` |
| `integrity.DataCap`, `integrity.freeze_boundary` | overnight-effect@2d6d993 | src/data_cap.py, src/track_forward.py (`freeze_boundary`) | frozen-versus-live file resolution, end-date assertion, write-once boundary; the module globals and `__main__` / environment check are replaced by constructor arguments |
| `integrity.check_prefix_unchanged` | overnight-effect@2d6d993 | src/track_forward.py (`check_raw_rows_unchanged`) | first N lines identical, hash-verified reference, fails closed |
| `limits.limit_hit`, `limits.limit_hit_return` | overnight-effect@2d6d993; vn30-index-effect@f43f3fc | src/level_b.py, src/open_filter_audit.py, src/option_c_t2_equity.py; src/build_band_screen.py, src/h5_overlay.py | the four "hit the limit" comparisons, expressed as parameters (`kind`, `side`, `inclusive`, `tolerance`) |
