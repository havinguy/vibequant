# Pre-registration v1: {{TITLE}}

**Status: DRAFT (not locked).** Fill every section, then lock the file: commit it, record its SHA-256 and that commit in `docs/LOCKS.csv`
(`path,sha256,locked_commit,rows`), and stop editing it silently. After the lock, every change needs a new dated row in section 12 and a
matching `rows` update in `LOCKS.csv`. `vibequant check locks` reports a change without one.

Write each answer as a decision rule that someone who has not seen the results could apply. Where a number is a parameter, put it in
`docs/preregistration-v1.params.json` and refer to it here by name. Do not pick a window, an outlier rule or a specification after seeing results.

## 0. Question and scope
- The question in one sentence, and what a null or a descriptive answer would mean.
- Go / no-go questions to settle before building the full study (data available? enough observations? enough power?). If one is thin, say so.

## 1. Data and sample
- Sources, with the snapshot folder and manifest each analysis reads from (`data/snapshots/...`).
- Sample start and end, universe, point-in-time membership rule, treatment of delisted names, treatment of non-trading days and limit-locked days.
- Data prerequisites that must pass before any outcome is computed (coverage, duplicates, adjustment checks).

## 2. Hypotheses and nulls
One row per hypothesis. The null states what "no effect" means in the units you will test.

| id | hypothesis | null | alternative (sign) | statistic | family |
|----|------------|------|--------------------|-----------|--------|
| H1 | | | | | A |

## 3. Tests
- For each hypothesis: the estimator, the event or sampling windows, the normal-return or benchmark model, the outlier rule, the pass/fail threshold.
- The primary specification is named here; every other specification is a robustness check and is always shown after the primary result.

## 4. Inference
- Standard errors: Newey-West / HAC (state the lag rule) or a block bootstrap (state the block, the resampling unit, the number of draws, the seed).
- Clustering: observations that share a date, an event or a regime are not independent; say what you cluster on.
- Calibration: how the test's size is checked (placebo or simulated null) before it is trusted on real data.

## 5. Multiple-testing rule
- Define each test family. State the correction (for example Holm or Bonferroni), the family-wise alpha, and which tests are exploratory
  and therefore not corrected (they are reported as such, never as confirmatory).

## 6. Kill criteria
- The conditions under which the study stops or a trading or policy application is dropped, written as numbers: for example
  "stop if net mean < 0 after costs", "stop if power at the minimum effect of interest is below X".
- What is reported when the study stops early.

## 7. Model-selection rules
- Which choices are fixed now and which may be chosen, from what list, by what criterion computed on data that does not include the outcome.
- No choice may be made by looking at the outcome of the test it affects. A choice made after seeing results is a deviation (section 12).

## 8. Robustness checks
- The pre-specified list. Each says what would count as the result being robust and what as fragile.

## 9. Power and minimum detectable effect
- Computed before any outcome is seen: sample size, estimated noise, the smallest effect the study can detect with the stated power.

## 10. What we commit to report
- Every pre-registered test, including nulls and failures, with its CI; claims go into `CLAIMS_REGISTER.md`, none by prose alone.

## 11. Limitations
- Known weaknesses of the data, the design and the inference, stated before the results.

## 12. Deviation log

Add one row per change made after the lock. Date it `YYYY-MM-DD`; say whether results had been seen when the change was made.

| date | section | change | reason | seen results? |
|---|---|---|---|---|
