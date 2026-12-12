"""Validators for a study scaffolded by ``vibequant init``: the claims register and the pre-registration locks.

Both only *report*. They never write a file, never run ``git add``, never touch an audit log. Git is used read-only (``show``, ``log``,
``ls-files``). ``staged=True`` checks the index instead of the working tree (what a pre-commit hook should check).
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
    "-",
    "--",
    "—",
    "?",
    "tbd",
    "todo",
    "n/a",
    "na",
}  # "n/a (count)" is accepted: it says why there is none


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


def _exists(root: Path, rel: str, staged: bool) -> bool:
    if staged:
        return bool(_git(root, "ls-files", "--cached", "--", rel).stdout.strip())
    return (root / rel).exists()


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
    after removing parenthesised notes. An empty table is valid; a missing register or header is not.
    """
    root = Path(root)
    raw = _read(root, register, staged)
    if raw is None:
        return CheckResult(False, 0, [f"{register}: not found"])
    problems: list[str] = []
    cols: dict[str, int] | None = None
    seen: set[str] = set()
    n = 0
    for lineno, line in enumerate(raw.decode().splitlines(), 1):
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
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
        if cols["ci"] >= 0 and cells[cols["ci"]].lower().strip() in _PLACEHOLDER_CI:
            problems.append(
                f"claims {cid}: CI cell is empty or a placeholder (write the interval and [file]/[calc]/[none], or 'n/a (count)')"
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
                elif not _exists(root, rel, staged):
                    problems.append(f"claims {cid}: evidence file missing: {rel}")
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
# accepted change to a locked file needs its own new dated deviation row
def check_locks(
    root: str | Path = ".", *, staged: bool = False, locks: str = "docs/LOCKS.csv"
) -> CheckResult:
    """A locked file's hash may change only together with a new dated row in its deviation log.

    ``docs/LOCKS.csv`` has columns ``path, sha256, locked_commit`` and an optional ``rows`` (the number of new deviation rows already
    accounted for by the recorded hash, default 0). ``locked_commit`` is a commit hash or ``msg:<text from the lock commit's message>``.
    A file whose hash equals the recorded one passes. If it differs, the rows added to its deviation log since the locked commit (dated on
    or after that commit's date) must outnumber ``rows``; the result then carries a note with the new ``sha256`` and ``rows`` to record by
    hand. This check never writes them.
    """
    root = Path(root)
    raw = _read(root, locks, staged)
    if raw is None:
        return CheckResult(True, 0, [], [f"{locks}: not found, nothing is locked"])
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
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
        if cur == (r.get("sha256") or "").strip().lower():
            continue
        commit = _resolve_commit(root, (r.get("locked_commit") or "").strip())
        if not commit:
            problems.append(f"lock {path}: locked commit {r.get('locked_commit')!r} not found in git history")
            continue
        old = _git(root, "show", f"{commit}:{path}")
        lock_date = _git(root, "show", "-s", "--format=%cs", commit).stdout.strip()
        old_rows = set(deviation_rows(old.stdout if old.returncode == 0 else ""))
        new = [
            x for x in deviation_rows(cur_b.decode()) if x not in old_rows and x[1:].strip()[:10] >= lock_date
        ]
        try:
            accounted = int((r.get("rows") or "0").strip() or 0)
        except ValueError:
            problems.append(f"lock {path}: 'rows' must be an integer")
            continue
        if len(new) > accounted:
            notes.append(
                f"lock {path}: changed with {len(new)} new deviation row(s) (recorded: {accounted}); to accept, set sha256={cur} and rows={len(new)} in {locks}"
            )
        else:
            problems.append(
                f"lock {path}: content changed since lock {commit[:8]} with no new dated row in its deviation log"
            )
    return CheckResult(not problems, len(rows), problems, notes)
