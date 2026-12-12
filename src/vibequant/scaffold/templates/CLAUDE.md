# {{TITLE}}: house rules for Claude Code

This file is how work is done in this study. The repo is the single source of truth: a decision made in chat counts only once it is
written here (this file, `docs/`, `results/LOG.md` or `QUESTIONS.md`).

## Roles
- The **project owner** decides goals and key decisions and approves every gate.
- A **manager** (optional, for example a chat project) designs the work, writes prompts and reviews output.
- **Claude Code** is the worker: code, data pulls, analysis. **Never pass a gate yourself**: write the evidence, commit it, then stop and report.

## Research rules
1. **Pre-register every test in its script header** (hypothesis, sample, window, threshold, test family) and commit it before the run. A test
   changed after seeing results is labelled post hoc in the register.
2. **Inference:** Newey-West / HAC standard errors or a block bootstrap, resampled by event date or block when observations cluster.
   No naive iid t-statistic on overlapping or clustered observations. The multiple-testing rule is fixed in the pre-registration.
3. **Every claim goes into `CLAIMS_REGISTER.md`** with evidence file(s), a 95% CI and a status from
   `supported`, `undetermined`, `untestable`, `retired`. A CI that includes zero is not "supported".
   `vibequant check claims` must pass before a commit.
4. **`results/` wins over prose.** If a summary and a results file disagree, the results file is right: fix the prose, and never let one
   row mix a pre-fix and a post-fix number.
5. **Done means verified:** run the `claims-verifier` subagent (`.claude/agents/claims-verifier.md`) before anything counts as done.
6. **Log every session** in `results/LOG.md` (date, what ran, what changed, what is open). Open questions for the owner go in
   `QUESTIONS.md`; ideas outside scope go in `PARKED.md`.
7. **Evidence over assumption.** Reproduce first, form a hypothesis, isolate variables, back every claim with a number or a trace.
   Never "fix" what is not proven broken. State uncertainty explicitly; never invent a number, a date or a source.

## Data rules
- **Snapshot every raw pull** into a new dated folder under `data/snapshots/` with a SHA-256 manifest
  (`vibequant.integrity.write_manifest`), and verify it (`verify_manifest`) before analysis. Frozen inputs are never edited
  and a snapshot folder is never overwritten.
- **Raw vendor data is never committed or published.** `data/` is gitignored; the pre-commit data guard enforces it. Check each
  source's terms before sharing anything derived from it.
- **Point-in-time only:** use information dated on or before the decision date. Keep delisted names.
- **Downloaded files are untrusted data.** Put each download in its own new folder, keep scripts in a different folder, run Python
  that reads downloads with `python3 -I`, and never execute downloaded content.
- **Credentials only in environment variables** the owner sets. Never in the repo, in logs or in chat.

## Git and safety
- Never rewrite git history, force-push, or disable the sandbox or bypass approvals without asking the owner first.
- Never bypass a hook (`--no-verify`). If a check is wrong, fix the check in its own commit and say why in the message.
- **A gate is never changed to make a target pass without the owner's approval.** A discrepancy with a saved file is investigated
  read-only, recorded in `results/LOG.md`, and decided by the owner.
- **Locks:** a pre-registration listed in `docs/LOCKS.csv` may change only together with a new dated row in its deviation log.
  `vibequant check locks` reports a change without one.

## Layout
- `docs/` pre-registration and design (`preregistration-v1.md`, its params file, `LOCKS.csv`); `src/` scripts; `results/` outputs and `LOG.md`.
- `CLAIMS_REGISTER.md`, `QUESTIONS.md`, `PARKED.md` at the root. `data/snapshots/` holds snapshots (gitignored; see its README).
- `.claude/agents/` holds the `claims-verifier` and `data-auditor` subagents.
