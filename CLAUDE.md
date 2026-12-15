# vibequant — Claude Code house rules

Open-source Python research-integrity library for Vietnamese equities. Name: `vibequant` (package
`vibequant`; planned CLI `vibequant`). Scope, non-goals and phases are in the project outline, kept in
`private/design-doc.md` (gitignored): §2 v0.1 scope, §3 what we won't do, §3.1 data sources, §5 phases.

## Roles and gates
- Harry = executive (goals, key decisions, approves every gate).
- claude.ai project chat = manager (design, prompts, reviews each phase's output).
- Claude Code = worker. **Never pass a gate yourself**: write the evidence, commit it, then STOP and
  report. The next phase starts only after Harry's written approval.

## House rules
1. **The repo is the single source of truth.** A chat decision counts only once it is written here
   (CLAUDE.md, docs/, LOG.md or private/QUESTIONS.md).
2. **No price data, ever.** No OHLCV, intraday bars, futures or index levels, caches, or test fixtures
   cut from real prices. The only data allowed in this repo is reference data from public HOSE
   disclosures, and every row carries a `source` column naming its HOSE document (outline §3, §3.1).
   A row without a traceable public source is dropped, not shipped.
3. **Forbidden sources.** Nothing from Vietcap (VCI chart API, VCI IQ), CafeF, vnstock caches, or
   Foreign-Flow raw data. Logic may be rewritten; data and source-specific fetchers may not be copied.
   `fetch_vci_direct` stays out of this repo.
4. **Extract, don't rewrite.** Every copied function gets a provenance header
   `# from <repo>@<commit> <path>` and a row in PROVENANCE.md. Refactor only what is needed to remove
   hard-coded paths and globals.
5. **Source repos are read-only.** Never edit, commit, push, or run scripts that write inside
   `~/overnight-effect`, `~/vn30-index-effect`, `~/Foreign-Flow`. Do not `import` their modules either
   (that writes `__pycache__`). Read with cat/grep/AST only; use `git --no-optional-locks` for git reads.
   Do not fetch, pull or push those repos.
6. **Two-tier tests.** Public tests (`tests/`) use synthetic data only. Real-data reproduction tests
   live in `tests_private/` (gitignored), read their input paths from environment variables, and are
   never committed with data. **If the reproduction gate fails, check the numpy and Python versions
   first** (`tests_private/test_gate_env.py`), before touching code.
7. **Token discipline.** Use the Haiku Explore / summarizer subagents for bulk file reading; keep the
   main model for judgement. Do not send unpublished code (Foreign-Flow, unpushed work) to the Gemini
   agent (free tier; inputs may be used for training).
8. **Logs.** Log every session in `LOG.md` (date, what was done, evidence, what is next). Open questions
   for Harry go in `private/QUESTIONS.md`.
9. Never disable the sandbox or bypass approvals without asking Harry first.
10. **Before committing `~/.ai-memory/HANDOFF.md`, run `git diff HANDOFF.md` there.** If it contains another project's uncommitted
    lines, stop and ask Harry; do not commit them with your own line (another session may be mid-edit).

## Private material (`private/`, gitignored, never tracked)
- `private/` holds the project outline (`design-doc.md`), the inventory, `QUESTIONS.md`, the full session
  log (`LOG_private.md`) and the hook's leak patterns (`leak_patterns.txt`).
- Nothing that describes the private study repo's internals (its commits, branches, data folders, vendor
  endpoints) or private gate paths and hashes may appear in a tracked file or commit message. Write those
  details to `private/LOG_private.md`; the public `LOG.md` gets a sanitized entry.
- When a new private hash, branch, path or name appears, add it to `private/leak_patterns.txt` (one
  extended regex per line, matched case-sensitively; prefix `@names ` for a pattern CLAUDE.md may
  contain). List identifiers only, never generic phrases: "foreign flow", "foreign flows" and
  "foreign investor flow" must stay allowed. `tests_private/test_leak_patterns.py` checks both directions.
- No private string may appear in any tracked file, the guard scripts included: every sensitive pattern
  lives only in `private/leak_patterns.txt`.

## Data-leak guard (three layers)
1. **Local pre-commit** (`.pre-commit-config.yaml`, two local hooks):
   - `scripts/check_generic.sh`: nothing under `private/`; no `data/` directory at any depth; no
     directory named `raw*`/`prices*` or with a `raw`/`prices` token (e.g. `raw_kbs/`); no
     `.csv/.parquet/.xlsx/.tar.gz/.zip` over 200 KB. `src/vibequant/reference/` (shipped HOSE reference
     data) is exempt from the `raw*`/`prices*` directory-name rule only; the `data/` rule still applies
     there and its size cap is 1 MB instead of 200 KB (Harry, 2026-12-11).
   - `scripts/check_private_patterns.sh`: staged content must not match `private/leak_patterns.txt`
     (`@names` patterns may appear in CLAUDE.md). Skipped on clones without `private/`.
2. **CI** (`.github/workflows/ci.yml`, job `guard`): `scripts/check_generic.sh --all` on every push and
   pull request. Generic rules only; CI never sees the private patterns.
3. **Before the repo is ever made public:** `scripts/prepublish_scan.sh` must exit 0. It scans every
   ref's full history (`git log --all -p`) against `private/leak_patterns.txt` and the generic rules, and checks that every author/committer address is a GitHub noreply address (S4; the seven commits Harry accepted are listed by hash in `scripts/accepted_author_emails.txt`).

**Setup in every clone** (the hook is not active until `pre-commit install` has run):
```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pip install -e . --no-deps
.venv/bin/pre-commit install
```
- pip: normal TLS only. Never use `--trusted-host` or disable certificate verification. Versions are
  pinned in `requirements-dev.lock`; change a pin only in its own commit.
- Never bypass the hooks with `--no-verify`. If a guard is wrong, fix it in its own commit and say why.

## Stack and layout
- Library spec (v0.1): `pandas>=2.3,<3`, `numpy>=2.2` (declare only what CI tests; Harry, 2026-12-12; Q28), Python >= 3.11 declared (Harry, 2026-12-08; Q20). pandas 3 support is a
  v0.2 item: add its CI matrix job then, not now.
- Dev / gate environment (`requirements-dev.lock`, `.python-version`), matched to the environment
  overnight-effect@2d6d993 used: Python 3.13 and pandas 2.3.3 (recorded in its `results/LOG.md`), numpy
  2.2.6 (inferred: installed with pandas 2.3.3 in that interpreter; overnight-effect never recorded it).
  CI runs Python 3.13 from the lock. Sources: `private/inventory.md` §6.
- Dev tools: pytest, ruff, pre-commit. `src/` layout: `src/vibequant/`.
- Planned modules (outline §2): calendar, returns, limits, membership, futures, integrity,
  sources, scaffold. New modules beyond §2 need a written v0.2 decision.
- License: MIT (Harry, 2026-12-11).
- Remote: `origin` = `https://github.com/havinguy/vibequant.git`. `scripts/prepublish_scan.sh` must exit 0
  before every push, because pushing may make history public.
