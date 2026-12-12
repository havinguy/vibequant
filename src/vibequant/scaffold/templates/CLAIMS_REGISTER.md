# Claims register: {{TITLE}}

The source of truth for every claim this study makes. One row per claim. `vibequant check claims` validates the table.

- **status** is one of `supported`, `undetermined`, `untestable`, `retired`. A 95% CI that includes zero is not `supported`.
- **95% CI**: the interval, followed by where it came from: `[file]` (printed in the evidence file) or `[calc]` (computed from it). For a pure count
  write `n/a (count)`. `[none]` on its own (no CI available) is valid only for `untestable` and `retired` claims; `supported` and
  `undetermined` need an interval. The cell may not be empty. The validator checks this form; whether a status fits its CI is judged by the claims-verifier.
- **evidence file(s)**: repo-relative paths, separated by `;` or `,`. Every path must exist. A note in parentheses after a path is ignored.
- A claim that changes keeps its id: update the row and add a dated note in `results/LOG.md`. A withdrawn claim becomes `retired`; never delete it.

| id | claim | evidence file(s) | status | 95% CI |
|----|-------|------------------|--------|--------|
