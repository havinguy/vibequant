# vibequant session log

One entry per session: date, phase, what was done, evidence, what is next. Public entries are sanitized;
full session notes (private-repo details, private gate paths and hashes) are in `private/LOG_private.md`.

## 2026-12-08 — P0 setup (Claude Code, local Mac session)

**Done**
- Created the repo, `git init` (branch `main`). Local git identity set to
  `Harry Nguyen <havinguy@users.noreply.github.com>`, the same identity `~/overnight-effect` and
  `~/vn30-index-effect` use (no global git identity exists on this Mac, so git would otherwise fall back
  to a hostname address).
- Project outline (draft 2026-12-07) copied unchanged. It is kept in `private/design-doc.md` (gitignored)
  because its data-source section describes a private repo; see the fix-up entry below.
- Wrote `CLAUDE.md` (house rules), `pyproject.toml` (Python >= 3.10; pandas >= 2.0, numpy >= 1.24;
  dev: pytest, ruff; setuptools backend, `src/` layout), `src/vibequant/__init__.py`,
  `tests/test_smoke.py`, `.gitignore`, `.githooks/pre-commit`, `.github/workflows/ci.yml`,
  `PROVENANCE.md`, and `private/QUESTIONS.md` (gitignored).
- `git config core.hooksPath .githooks` set. No LICENSE yet (open: Q1). No remote, no push.

**Pre-commit hook test** (files staged, hook run directly; all planted files removed afterwards)

| Planted file | Expected | Hook exit |
|---|---|---|
| `big.csv` (256,000 B) | block (size) | 1 |
| `data/raw/x.txt` | block (path) | 1 |
| `data/raw_kbs/y.txt` | block (path) | 1 |
| `data/prices/a.txt` | block (path) | 1 |
| `snapshots_raw/s.txt` | block (path) | 1 |
| `src/vibequant/reference/big_ref.csv` (256,000 B) | pass (exempt) | 0 |
| `src/vibequant/reference/small.csv` | pass (exempt) | 0 |
| `src/vibequant/drawdown.py` ("raw" substring only) | pass | 0 |
| `tests/fixtures/small.csv` | pass | 0 |
| `tests/fixtures/medium.csv` (100,000 B) | pass | 0 |

- Wiring check: a real `git commit` with `data/raw/x.txt` staged was refused and no commit was created.
- Size is the staged blob's size (`git cat-file -s :path`). Deletions are excluded by construction
  (`--diff-filter=ACMR`); not tested, because a deletion test needs a blocked file already committed.
- Reading of the spec: the `src/vibequant/reference/` exemption applies to **both** rules (size and
  path). Logged for Harry to confirm (Q2).
- Known gap: rule 2 checks directory names only, so a small file named e.g. `vn30_prices.csv` in an
  ordinary folder passes the hook. The CLAUDE.md rule still forbids it.

**Checks**
- `ruff check .` → "All checks passed!" (ruff 0.17.6, scratchpad venv, Python 3.13.14).
- `pytest -q` → 1 passed.
- `pip install -e . --dry-run` built the package metadata (pyproject is valid).
- CI file written but **not run**: there is no GitHub remote, so "CI green" (outline §5 P0 exit
  criterion) cannot be shown yet.

**Next:** P1 inventory (read-only).
