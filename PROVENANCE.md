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
| `futures.expiry_of` | overnight-effect@2d6d993 | src/forward_bar_audit.py | `expiry_of` | 2026-12-12 | docstring only (src/futures_roll_gap_repair.py has an identical copy; one kept) |
| `futures.roll_days` | overnight-effect@2d6d993 | src/level_c_futures.py | `roll_days` | 2026-12-12 | docstring (complete trading calendar); `pd.Timedelta(days=i)` -> `pd.Timedelta(i, unit="D")` (same value; avoids numpy 2.5's generic-unit DeprecationWarning, Q41) |
| `futures.krx_code` | overnight-effect@2d6d993 | src/forward_bar_audit.py | `krx` | 2026-12-12 | renamed; month and year tables are private constants; outside the known years (2026, 2027) it raises `ValueError` (the source raised `KeyError`); no extrapolation without a cited KRX/HNX scheme |
| `futures.stitch` | overnight-effect@2d6d993 | src/forward_bar_audit.py | `stitch` | 2026-12-12 | contracts, month list and contract naming are parameters (no `CONTRACTS` / `krx` globals); also covers the same rule in src/futures_roll_gap_repair.py `contract_front_series`; returns an empty frame when nothing stitches |
| `futures.missing_post_expiry_days` | overnight-effect@2d6d993 | src/futures_roll_gap_repair.py | `step0` (the post-expiry table) | 2026-12-12 | takes frames and a calendar instead of reading files; returns the table only; column names lower-cased (`in_f1`, `f2_has_bar`) |
| `futures.front_match` | overnight-effect@2d6d993 | src/futures_roll_gap_repair.py | `match_table` ("all overlap" subset) | 2026-12-12 | one subset, returns a dict; same tolerance (0.051) and the same `np.isclose` call |
| `futures.repair` | overnight-effect@2d6d993 | src/futures_roll_gap_repair.py | `repair` | 2026-12-12 | pure: frames in, `(repaired, inserted)` out, nothing written; the 99% close-match gate is computed inside (was passed in as `val_ok`); the `source` wording is a parameter (the original named the data vendor); `open_suspicious` recomputed with `integrity.flag_suspicious` |
| `futures.night_returns` | overnight-effect@2d6d993 | src/level_c_futures.py; src/futures_basis_decomp.py | `build` (gross part); `futures_nights` | 2026-12-12 | no costs, equity or statistics; frames in; uninvested nights are NaN, not 0.0: a **deliberate change** from `build`, which filled them with 0.0 for its equity curve (documented in the docstring); night label from `returns.classify_nights`; `prev_date` taken from the raw series before the first row is dropped; adds `expiry`, `dte`, `near_expiry` from `futures_nights` |
| `membership.eff_of_snapshot` | overnight-effect@2d6d993 | src/pit_build_membership.py | `eff_of_snapshot` | 2026-12-12 | unsupported snapshot months raise `ValueError` (was `KeyError`); the first-Monday expression is factored into the new `first_monday` helper (same result); docstring cites the rule's origin |
| `membership.third_wed`, `membership.cutoff` | overnight-effect@2d6d993 | src/pit_reconstruct.py | `third_wed`, `cutoff` | 2026-12-12 | docstrings; `pd.Timedelta(days=x)` -> `pd.Timedelta(x, unit="D")` (same value; numpy 2.5 DeprecationWarning, Q41) |
| `membership.cap_date` | overnight-effect@2d6d993 | src/pit_reconstruct.py | `cap_date` | 2026-12-12 | `DATA_START` (module global) is the `data_start` parameter (`cutoff` it calls has the Q41 change above) |
| `membership.ff_round` | overnight-effect@2d6d993 | src/pit_build_membership.py | `ff_round` | 2026-12-12 | `mode="nearest"` is the copied logic; the default `mode="up"` is HOSE's rule (v2.3 §3.3.5, 2019 amendment), added by the sourcing track |
| `membership.rule_ad` | vn30-index-effect@f43f3fc | src/build_announcement_dates.py | `rule_ad` | 2026-12-12 | docstring only |
| `membership.cap_factors` | overnight-effect@2d6d993 | src/pit_reconstruct.py | `cap_factors` | 2026-12-12 | none to the logic; the related-group labels are an argument (no group table ships) |
| `membership.capping_factors`, `membership.rebuild` | overnight-effect@2d6d993 | src/pit_reconstruct.py | `main` (factor loop; daily reconstruction loop) | 2026-12-12 | frames and parameters instead of files and globals; variant, `data_start`, group and sector tables are arguments; published index series optional; nothing written |
| `membership.validate_rebuild` | overnight-effect@2d6d993 | src/pit_validate.py | `stats` | 2026-12-12 | returns the numbers only; column names are parameters |
| `membership.build_weights` | overnight-effect@2d6d993 | src/pit_dayofweek_2x2.py | `build_weights` | 2026-12-12 | frames and parameters instead of module globals; the table defines the names on each date (the interpolation `sf_ref` used for names outside the table is not carried over); `latest_shares` is a parameter |
| `membership.validate_table` | vn30-index-effect@f43f3fc | src/merge_eras.py | assertions in `vn30`, `vn100` | 2026-12-12 | assertions become `TableError` with the failing dates; size and the disjoint partner are parameters |
| `membership.parser.shares_by_ticker`, `NUM`, `TICK`, `ADJ` | vn30-index-effect@f43f3fc | src/pdf_shares.py | same names | 2026-12-12 | docstring only |
| `membership.parser.parse_pdf`, `norm`, `HEAD`, `RESERVE`, `ROW`, `TRIPLE` | vn30-index-effect@f43f3fc | src/parse_hose_lists.py | same names | 2026-12-12 | `pdfplumber` imported lazily (optional extra `[pdf]`); no path globals or `sys.path` edit; docstring |
| `membership.parser.parse_lists` | vn30-index-effect@f43f3fc | src/parse_hose_lists.py | `main` | 2026-12-12 | takes a registry and a folder; computes no hashes, writes nothing; the hard-coded URL table and the press-sourced off-cycle entry are not carried over (cited changes go through `membership.apply_changes`) |
| `scaffold.checks.check_claims` | vn30-index-effect@f43f3fc | src/check_integrity.py | `check_claims` | 2026-12-12 | rewritten more than copied: only the idea of parsing the table, the status set and the parenthesis-stripping survive. Changes: no module globals or git writes; the table is found by its header and columns by their names (the source used fixed positions and an id pattern `^[A-Z]+\d+$`, dropped here); parenthesised notes are removed BEFORE splitting evidence (the source split first, so a comma in a note broke it); backticks are stripped; every row also needs a CI cell that is not a placeholder (`tbd`, `todo`, `n/a`) and at least one evidence path; an evidence path must be a relative file inside the folder (a folder, glob or escaping symlink counts as missing); `\|` is a literal pipe; duplicate ids and wrong cell counts are reported; a non-UTF-8 register is a clean failure; returns a `CheckResult`; `staged=` reads the index |
| `scaffold.checks.deviation_rows` | vn30-index-effect@f43f3fc | src/check_integrity.py | `dev_rows` | 2026-12-12 | public name; the section number in the heading is optional |
| `scaffold.checks._resolve_commit` | vn30-index-effect@f43f3fc | src/check_integrity.py | `resolve_commit` | 2026-12-12 | takes the study folder; a plain reference is verified with `git rev-parse` |
| `calendar.nth_weekday` | vn30-index-effect@f43f3fc | src/build_announcement_dates.py | `nth_weekday` | 2026-12-12 | docstring only |

## Rewritten from the logic only (no text copied)

| vibequant location | logic from | source path | what was kept |
|---|---|---|---|
| `returns.classify_nights` | overnight-effect@2d6d993 | src/level_c_futures.py (`build`), src/futures_basis_decomp.py (`futures_nights`) | the gap rule (1 day, Friday-to-Monday 3 days, anything longer); adds `other` and an optional holiday table |
| `calendar.TradingCalendar` (`next`, `prev`, `trading_gap`) | vn30-index-effect@f43f3fc; overnight-effect@2d6d993 | src/build_pre2018_membership.py (`next_td`, `prev_td`); src/futures_roll_gap_repair.py (`calendar`) | "first/last trading day strictly after/before"; the calendar built from observed dates. Linear scans replaced by `searchsorted` |
| `integrity.DataCap`, `integrity.freeze_boundary` | overnight-effect@2d6d993 | src/data_cap.py, src/track_forward.py (`freeze_boundary`) | frozen-versus-live file resolution, end-date assertion, write-once boundary; the module globals and `__main__` / environment check are replaced by constructor arguments |
| `integrity.check_prefix_unchanged` | overnight-effect@2d6d993 | src/track_forward.py (`check_raw_rows_unchanged`) | first N lines identical, hash-verified reference, fails closed |
| `limits.limit_hit`, `limits.limit_hit_return` | overnight-effect@2d6d993; vn30-index-effect@f43f3fc | src/level_b.py, src/open_filter_audit.py, src/option_c_t2_equity.py; src/build_band_screen.py, src/h5_overlay.py | the four "hit the limit" comparisons, expressed as parameters (`kind`, `side`, `inclusive`, `tolerance`) |
| `membership.apply_changes` | overnight-effect@2d6d993 | src/pit_build_membership.py (the `chain` of hard-coded add / drop sets) | applying dated adds and drops to a membership set; the new version requires a source on every change row |
| `scaffold.checks.check_locks` | vn30-index-effect@f43f3fc | src/check_integrity.py (`check_locks`) | "a locked file's hash may change only with a new dated deviation row"; the source rewrote docs/LOCKS.csv and ran `git add`, this version only reports, and the lock row has a hand-updated `rows` column so each accepted change needs its own new row. Also new: every state is compared with the file at the locked commit (a hand-edited hash cannot hide a change that has no dated row), paths must be relative and inside the folder, a missing `docs/LOCKS.csv` is a note, a non-UTF-8 lock file is a clean failure |
| scaffold template `CLAUDE.md` | overnight-effect@2d6d993; vn30-index-effect@f43f3fc | CLAUDE.md (both) | the house rules (pre-register, HAC / block bootstrap, claims register with a CI and a status, verifier before "done", log, snapshots, evidence over assumption), rewritten generic with every study-specific line removed |
| scaffold templates `claims-verifier.md`, `data-auditor.md` | overnight-effect@2d6d993; vn30-index-effect@f43f3fc | .claude/agents/claims-verifier.md (both), .claude/agents/data-auditor.md | the read-only skeptical-reviewer procedures, merged and made study-agnostic |
| scaffold templates `preregistration-v1.md`, `.params.json`, `LOCKS.csv` | vn30-index-effect@f43f3fc | docs/preregistration-v1.md, docs/LOCKS.csv | the section layout (hypotheses, tests, inference, multiple testing, kill criteria, deviation log) and the lock file's columns; no study content |
| scaffold template data guard and `.pre-commit-config.yaml` | this repository | scripts/check_generic.sh, .pre-commit-config.yaml | the generic rules (size, extensions, data paths), re-expressed as a portable script and local hooks; plus V30's idea of a hook that runs the integrity checks |

## New in P3, no source code behind it

`membership.members`, `membership.first_monday`, `membership.review_effective_dates`, `membership.parser.SourceRegistry` /
`ListSource` / `ParseResult` (a links-only registry replacing a hard-coded URL table, and the result type of `parse_lists`),
`membership.TableError`, `futures.RepairError`, `sources.DataSource`, `sources.CSVSource`, `sources.SchemaError`, and the private
helpers `membership.tables._snap`, `membership.capping._latest` / `_group_list` / `_check_columns`. `membership.parser.SIZE`
(`{"VN30": 30, "VNMIDCAP": 70, "VN100": 100}`) is the source's table, listed with `parse_pdf` above.

## New in P4, no source code behind it

`scaffold.init_study`, `scaffold.ScaffoldError`, `scaffold.FILES`, `scaffold.CheckResult`, `scaffold.STATUSES`, the `vibequant` command line
(`vibequant.cli`), the templates not listed above (`README.md`, `CLAIMS_REGISTER.md`, `QUESTIONS.md`, `PARKED.md`, `results/LOG.md`,
`data/snapshots/README.md`, `.gitignore`), and the tests.

## Reference data (Part A of the reference-data track), no source code behind it

`src/vibequant/reference/hose_holidays.csv`, `hose_calendar_coverage.csv` and `price_bands.csv` are tables built by hand from public documents,
one row per fact, each row carrying `source_url`, `source_doc`, `source_date` and `retrieved` (see `src/vibequant/reference/README.md`). Nothing
comes from a vendor or a news site; vendor bar dates were used only as a private cross-check outside this repository and are not a source.

| table | documents | note |
|---|---|---|
| holidays 2011-2020 (2011 all four closures but not an annual notice), 2024-2027 | HOSE annual and update notices: PDFs on `staticfile.hsx.vn`, or the notice page on `hsx.vn` where the text is on the page | covered years are listed in `hose_calendar_coverage.csv`; 2011 and 2021-2023 are gaps |
| price bands, HOSE normal ±7% from 2013-01-15 | HOSE Decision 01/2013/QĐ-SGDHCM (10/01/2013) | restated by HOSE Decisions 342/QĐ-SGDHCM (2016), 67/QĐ-SGDHCM (2018); last_confirmed: SSC Q&A page of 23/12/2021 |
| price bands, HNX normal ±10% from 2013-01-15 | SSC letter 04/UBCK-PTTT (09/01/2013) | last_confirmed: SSC Q&A page of 23/12/2021 |
| price bands, HOSE first day: minimum ±20% 2016-09-12 to 2021-07-04, exact ±20% from 2021-07-05 | HOSE Decisions 341/QĐ-SGDHCM (2016), 66/QĐ-SGDHCM (2018), 352/QĐ-SGDHCM (2021) | 2007-2016 texts not shipped (see README) |
| price bands, HOSE resumption ±20% from 2016-09-12 | HOSE Decision 341/QĐ-SGDHCM (22/08/2016), restated in Decisions 66 and 352 | |

`vibequant.reference` (loaders), `TradingCalendar.hose` and `BandTable.shipped` are new code.

## VN30 membership and change tables (Part B of the reference-data track)

`src/vibequant/reference/vn30_membership.csv` and `vn30_changes.csv` start from the merged membership table of vn30-index-effect@f43f3fc (Q8); every date's member
set was re-derived from the HOSE document cited on its rows (HOSE originals on `staticfile.hsx.vn`, parsed with `vibequant.membership.parser` or, for the
2012-2017 lists, a private parser) and equals that base on every date. Shares and free float come only from those parsed documents. No vendor, news or
broker data is used. `docs/vn30_table_diff.md` compares the table with the earlier study table (overnight-effect@2d6d993); `docs/hose_index_rule_citations.md`
lists the HOSE-Index rule citations. New code: `vibequant.reference.vn30_membership`, `vn30_changes`.
