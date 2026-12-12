# {{TITLE}}: house rules for Claude Code

Nothing counts as decided until it is written in this repository: this file, `docs/`, `results/LOG.md` or `QUESTIONS.md`.
A choice made only in conversation does not bind the work.

## Roles
- The **project owner** sets goals, takes the key decisions and approves every gate.
- A **manager** (optional, for example a chat project) designs the work, writes the prompts and reviews what comes back.
- **Claude Code** does the work: code, data pulls and analysis. It **never signs off a gate itself**: it writes down the evidence,
  commits it, and stops to report.

## How research is done
1. **Pre-register every test before it runs.** Put the hypothesis, sample, window, threshold and test family in the script's header and
   commit that header first. Anything changed after results were seen is marked post hoc in the register.
2. **Inference:** Newey-West / HAC standard errors or a block bootstrap, resampled by event date or block when observations cluster.
   No naive iid t-statistic on overlapping or clustered observations. The multiple-testing rule is fixed in the pre-registration.
3. **Every claim goes into `CLAIMS_REGISTER.md`** with evidence file(s), a 95% CI and a status from
   `supported`, `undetermined`, `untestable`, `retired`. A CI that includes zero is not "supported". `vibequant check claims` checks
   the form (valid status, a CI cell, evidence files that exist; `[none]` as a CI only for `untestable` or `retired`). It does not read the interval:
   whether a status fits its CI, including the zero-CI rule, is judged by the `claims-verifier`.
4. **`results/` wins over prose.** If a summary and a results file disagree, the results file is right: fix the prose, and never let one
   row mix a pre-fix and a post-fix number.
5. **Nothing is finished until it has been checked:** have the `claims-verifier` subagent (`.claude/agents/claims-verifier.md`) review the work first.
6. **Keep a session log** in `results/LOG.md`: the date, what was run, what changed and what is still open. Questions that need the
   owner's decision go in `QUESTIONS.md`; ideas outside the current scope go in `PARKED.md`.
7. **Evidence over assumption.** Reproduce first, form a hypothesis, isolate variables, back every claim with a number or a trace.
   Never "fix" what is not proven broken. State uncertainty explicitly; never invent a number, a date or a source.

## Data rules
- **Snapshot every raw pull** into a new dated folder under `data/snapshots/` with a SHA-256 manifest
  (`vibequant.integrity.write_manifest`), and verify it (`verify_manifest`) before analysis. Frozen inputs are never edited
  and a snapshot folder is never overwritten.
- **Raw vendor data is never committed or published.** `data/` is gitignored; the pre-commit data guard enforces it. Check each
  source's terms before sharing anything derived from it.
- **Point-in-time only:** use information dated on or before the decision date. Keep delisted names.
- **Treat everything downloaded as untrusted input:** give each download its own new folder, keep code elsewhere, read it with
  `python3 -I`, and never run anything that arrived in a download.
- **Credentials only in environment variables** the owner sets. Never in the repo, in logs or in chat.

## Git and safety
- Never rewrite git history, force-push, or disable the sandbox or bypass approvals without asking the owner first.
- Never bypass a hook (`--no-verify`). If a check is wrong, fix the check in its own commit and say why in the message.
- **A gate is never changed to make a target pass without the owner's approval.** A discrepancy with a saved file is investigated
  read-only, recorded in `results/LOG.md`, and decided by the owner.
- **Locks:** a pre-registration listed in `docs/LOCKS.csv` may change only together with a new dated row in its deviation log.
  `vibequant check locks` reports a change without one, and a recorded hash with no matching rows. It cannot see a hand edit of
  `LOCKS.csv` itself, so review every diff of that file.

## Layout
- `docs/` pre-registration and design (`preregistration-v1.md`, its params file, `LOCKS.csv`); `src/` scripts; `results/` outputs and `LOG.md`.
- `CLAIMS_REGISTER.md`, `QUESTIONS.md`, `PARKED.md` at the root. `data/snapshots/` holds snapshots (gitignored; see its README).
- `.claude/agents/` holds the `claims-verifier` and `data-auditor` subagents.
