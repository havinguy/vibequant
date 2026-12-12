"""Validators for a study scaffolded by ``vibequant init``: the claims register and the pre-registration locks.

Both only *report*. They never write a file, never run ``git add``, never touch an audit log. Git is used read-only (``show``, ``log``,
``ls-files``). ``staged=True`` checks the index instead of the working tree (what a pre-commit hook may check).
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

__all__ = ["STATUSES", "CheckResult", "check_claims", "check_locks", "deviation_rows"]

STATUSES = ("supported", "undetermined", "untestable", "retired")
_PLACEHOLDER_CI = {
    "",
    "tbd",
    "todo",
    "na",
}  # compared after dropping punctuation: "n/a (count)" ("nacount") says why there is none and passes
_NO_CI_STATUSES = (
    "untestable",
    "retired",
)  # the only statuses for which "no CI available" is a legitimate entry


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    checked: int
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "--no-optional-locks", "-C", str(root), *args], capture_output=True, text=True, check=False
    )


def _read(root: Path, rel: str, staged: bool) -> bytes | None:
    if staged:
        r = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "show", f":{rel}"],
            capture_output=True,
            check=False,
        )
        return r.stdout if r.returncode == 0 else None
    p = root / rel
    return p.read_bytes() if p.is_file() else None


def _is_file(root: Path, rel: str, staged: bool) -> bool:
    """A regular file inside the study folder: not a directory, and a symlink may not lead outside the folder."""
    if staged:
        out = _git(root, "ls-files", "--stage", "--", rel).stdout.splitlines()
        return any(ln.split("\t", 1)[-1] == rel for ln in out)
    p = root / rel
    try:
        return p.is_file() and p.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def _cells(line: str) -> list[str]:
    """Cells of a markdown table row; ``\\|`` is a literal pipe inside a cell."""
    s = line.strip()
    s = s.removeprefix("|")
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", s)]


def _safe_rel(path: str) -> bool:
    p = PurePosixPath(path)
    return bool(path) and not p.is_absolute() and ".." not in p.parts and not re.match(r"^[A-Za-z]:", path)


# from vn30-index-effect@f43f3fc src/check_integrity.py (check_claims)
# changes: no module globals or git writes; the register must have a header; every row needs a CI and at least one evidence path;
# evidence paths must be relative and inside the folder; duplicate ids are reported; problems are returned, not appended to a list
def check_claims(
    root: str | Path = ".", *, staged: bool = False, register: str = "CLAIMS_REGISTER.md"
) -> CheckResult:
    """Every row of the claims register has a status from ``STATUSES``, a non-empty CI cell and evidence paths that exist.

    The table is found by its header row (cells ``id``, an evidence column, ``status`` and a CI column). Evidence cells are split on ``;`` and ``,``
    after removing parenthesised notes; each path must be an existing *file* inside the folder (a folder, a glob or a symlink that leaves the
    folder is reported as missing). A CI cell of ``tbd``, ``todo`` or ``n/a`` is a placeholder and fails. ``[none]`` alone (no interval) is valid only for status
    ``untestable`` or ``retired``; ``supported`` and ``undetermined`` need an interval (or ``n/a (count)`` for a pure count).
    This checks the form of the register, not whether a status fits its CI: the claims-verifier judges that. An empty table is valid; a
    missing register, a missing header or a register that is not UTF-8 is not.
    """
    root = Path(root)
    raw = _read(root, register, staged)
    if raw is None:
        return CheckResult(False, 0, [f"{register}: not found"])
    try:
        text = raw.decode()
    except UnicodeDecodeError:
        return CheckResult(False, 0, [f"{register}: not valid UTF-8"])
    problems: list[str] = []
    cols: dict[str, int] | None = None
    seen: set[str] = set()
    n = 0
    for lineno, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = _cells(s)
        if cols is None:
            low = [c.lower() for c in cells]
            if low and low[0] == "id" and any("status" in c for c in low):
                cols = {
                    "id": 0,
                    "evidence": next((i for i, c in enumerate(low) if "evidence" in c), -1),
                    "status": next(i for i, c in enumerate(low) if "status" in c),
                    "ci": next(
                        (
                            i
                            for i, c in enumerate(low)
                            if "ci" in c.replace("(", " ").replace(")", " ").split() or "95%" in c
                        ),
                        -1,
                    ),
                    "width": len(cells),
                }
                for k in ("evidence", "ci"):
                    if cols[k] < 0:
                        problems.append(f"{register}:{lineno}: header has no {k} column")
            continue
        if set(s) <= set("|-: "):  # the |---|---| separator
            continue
        n += 1
        where = f"{register}:{lineno}"
        if len(cells) != cols["width"]:
            problems.append(f"{where}: {len(cells)} cells, header has {cols['width']}")
            continue
        cid = cells[0]
        if not cid:
            problems.append(f"{where}: empty id")
            continue
        if cid in seen:
            problems.append(f"claims {cid}: duplicate id")
        seen.add(cid)
        status = cells[cols["status"]].lower()
        if status not in STATUSES:
            problems.append(f"claims {cid}: status {cells[cols['status']]!r} is not one of {list(STATUSES)}")
        if cols["ci"] >= 0:
            ci_key = re.sub(r"[^a-z0-9]", "", cells[cols["ci"]].lower())
            if ci_key in _PLACEHOLDER_CI:
                problems.append(
                    f"claims {cid}: CI cell is empty or a placeholder (write the interval and [file]/[calc], or 'n/a (count)')"
                )
            elif ci_key == "none" and status not in _NO_CI_STATUSES:
                problems.append(
                    f"claims {cid}: a CI of [none] is valid only for status {list(_NO_CI_STATUSES)}; a {status or 'blank'!r} claim needs an interval"
                )
        if cols["evidence"] >= 0:
            text = re.sub(r"\(.*?\)", "", cells[cols["evidence"]])
            paths = [p.strip().strip("`") for p in re.split(r"[;,]", text) if p.strip().strip("`")]
            if not paths:
                problems.append(f"claims {cid}: no evidence file listed")
            for rel in paths:
                if not _safe_rel(rel):
                    problems.append(
                        f"claims {cid}: evidence path {rel!r} must be relative and inside the study folder"
                    )
                elif not _is_file(root, rel, staged):
                    problems.append(
                        f"claims {cid}: evidence file missing (a file is required, not a folder): {rel}"
                    )
    if cols is None:
        problems.append(
            f"{register}: no claims table header (expected a row starting 'id' with status, evidence and CI columns)"
        )
    return CheckResult(not problems, n, problems)


# from vn30-index-effect@f43f3fc src/check_integrity.py (dev_rows)
# changes: public name; the section number in the heading is optional (``## Deviation log`` also matches)
def deviation_rows(text: str) -> list[str]:
    """Dated rows (``| YYYY-MM-DD | ...``) of the ``Deviation log`` section of a pre-registration document."""
    m = re.search(
        r"^##\s+(?:\d+\.\s*)?Deviation log\s*$(.*?)(?=^## |\Z)", text, flags=re.MULTILINE | re.DOTALL
    )
    if not m:
        return []
    return [
        ln.strip() for ln in m.group(1).splitlines() if re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", ln.strip())
    ]


# from vn30-index-effect@f43f3fc src/check_integrity.py (resolve_commit)
# changes: takes the study folder; a plain reference is verified with git rev-parse instead of being trusted
def _resolve_commit(root: Path, ref: str) -> str | None:
    if ref.startswith("msg:"):
        out = _git(root, "log", "--format=%H", "--fixed-strings", f"--grep={ref[4:]}").stdout.split()
        return out[-1] if out else None  # the oldest commit whose message says so
    r = _git(root, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return r.stdout.strip() if r.returncode == 0 else None


# rewritten from the logic in vn30-index-effect@f43f3fc src/check_integrity.py (check_locks)
# changes: reports only (the source rewrote docs/LOCKS.csv and ran git add); the lock row has a `rows` column, updated by hand, so each
# accepted change to a locked file needs its own new dated row; every state is also compared with the file at the locked commit
def check_locks(
    root: str | Path = ".", *, staged: bool = False, locks: str = "docs/LOCKS.csv"
) -> CheckResult:
    """A locked file may change only together with new dated rows in its deviation log.

    ``docs/LOCKS.csv`` has columns ``path, sha256, locked_commit`` and an optional ``rows`` (the number of new deviation rows already
    accounted for by the recorded hash, default 0). ``locked_commit`` is a commit hash or ``msg:<text from the lock commit's message>``.

    For each lock the file is compared with its content at the locked commit. *Fails* when:
    the file changed since that commit but its deviation log has no new row dated on or after the commit's date; when its hash differs from
    the recorded one and the new rows do not outnumber ``rows``; when ``rows`` claims more new rows than the log has. *Passes with a note*
    (the new ``sha256`` and ``rows`` to record by hand) when the hash differs from the record but new rows justify it. This check never
    writes the record.

    Limit: it ties every accepted state to dated rows and to git history, but it cannot see a hand edit of ``LOCKS.csv`` itself that
    re-records a hash and keeps ``rows`` consistent with the rows already in the log. Review every diff of that file.
    """
    root = Path(root)
    raw = _read(root, locks, staged)
    if raw is None:
        return CheckResult(True, 0, [], [f"{locks}: not found, nothing is locked"])
    try:
        rows = list(csv.DictReader(io.StringIO(raw.decode())))
    except UnicodeDecodeError:
        return CheckResult(False, 0, [f"{locks}: not valid UTF-8"])
    problems: list[str] = []
    notes: list[str] = []
    for r in rows:
        path = (r.get("path") or "").strip()
        if not path or not _safe_rel(path):
            problems.append(f"lock {path!r}: path must be relative and inside the study folder")
            continue
        cur_b = _read(root, path, staged)
        if cur_b is None:
            problems.append(f"lock {path}: file missing")
            continue
        cur = hashlib.sha256(cur_b).hexdigest()
        recorded = (r.get("sha256") or "").strip().lower()
        try:
            accounted = int((r.get("rows") or "0").strip() or 0)
        except ValueError:
            problems.append(f"lock {path}: 'rows' must be an integer")
            continue
        commit = _resolve_commit(root, (r.get("locked_commit") or "").strip())
        if not commit:
            problems.append(f"lock {path}: locked commit {r.get('locked_commit')!r} not found in git history")
            continue
        old = _git(root, "show", f"{commit}:{path}")
        if old.returncode != 0:
            problems.append(f"lock {path}: not present at the locked commit {commit[:8]}")
            continue
        lock_date = _git(root, "show", "-s", "--format=%cs", commit).stdout.strip()
        old_rows = set(deviation_rows(old.stdout))
        new = [
            x
            for x in deviation_rows(cur_b.decode(errors="replace"))
            if x not in old_rows and x[1:].strip()[:10] >= lock_date
        ]
        changed = old.stdout.encode() != cur_b
        if changed and not new:
            problems.append(
                f"lock {path}: content changed since lock {commit[:8]} with no new dated row in its deviation log"
            )
        elif cur != recorded:
            if len(new) > accounted:
                notes.append(
                    f"lock {path}: changed with {len(new)} new deviation row(s) (recorded: {accounted}); to accept, set sha256={cur} and rows={len(new)} in {locks}"
                )
            else:
                problems.append(
                    f"lock {path}: content differs from the recorded hash with no new dated row since it was recorded (rows={accounted})"
                )
        elif accounted > len(new):
            problems.append(
                f"lock {path}: {locks} records rows={accounted} but the deviation log has only {len(new)} new dated row(s) since the lock"
            )
    return CheckResult(not problems, len(rows), problems, notes)
