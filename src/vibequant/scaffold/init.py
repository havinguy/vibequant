"""``vibequant init``: create a new, empty study folder from the house-rule templates."""

from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
from importlib import resources
from pathlib import Path

__all__ = ["FILES", "ScaffoldError", "init_study"]


class ScaffoldError(RuntimeError):
    """The scaffold could not be created (non-empty folder, git missing)."""


# destination in the new study -> template file in vibequant/scaffold/templates (flat, so the package carries no data/ or dot folders)
FILES: dict[str, str] = {
    "CLAUDE.md": "CLAUDE.md",
    "README.md": "README.md",
    "CLAIMS_REGISTER.md": "CLAIMS_REGISTER.md",
    "QUESTIONS.md": "QUESTIONS.md",
    "PARKED.md": "PARKED.md",
    "results/LOG.md": "LOG.md",
    "docs/preregistration-v1.md": "preregistration-v1.md",
    "docs/preregistration-v1.params.json": "preregistration-v1.params.json",
    "docs/LOCKS.csv": "LOCKS.csv",
    ".claude/agents/claims-verifier.md": "agent-claims-verifier.md",
    ".claude/agents/data-auditor.md": "agent-data-auditor.md",
    "data/snapshots/README.md": "snapshots-README.md",
    ".gitignore": "gitignore",
    ".pre-commit-config.yaml": "pre-commit-config.yaml",
    "scripts/check_data_guard.py": "check_data_guard.py",
}
_EXTRA_DIRS = ("src",)


def _template(name: str) -> str:
    return resources.files("vibequant.scaffold").joinpath("templates", name).read_text(encoding="utf-8")


def _render(text: str, values: dict[str, str]) -> str:
    """Fill ``{{NAME}}`` placeholders in one pass, so a title that contains a placeholder is not expanded."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values.get(m.group(1), m.group(0)), text)


def init_study(path: str | Path, title: str | None = None, *, git: bool = True) -> list[str]:
    """Create the scaffold in ``path`` (created if missing, must be empty if it exists) and run ``git init`` there.

    Returns the created files, relative to ``path``. ``title`` defaults to the folder name. Refuses (``ScaffoldError``) a folder that is
    not empty, and writes nothing in that case.
    """
    dest = Path(path)
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ScaffoldError(f"{dest} is not an empty folder: vibequant init never writes into existing work")
    if git and shutil.which("git") is None:
        raise ScaffoldError(
            "git is not installed or not on PATH (vibequant init runs `git init` in the new folder)"
        )
    title = (title or dest.resolve().name).strip()
    if not title or "\n" in title:
        raise ScaffoldError("the title must be a non-empty single line")
    date = dt.date.today().isoformat()
    dest.mkdir(parents=True, exist_ok=True)
    created = []
    for rel, name in FILES.items():
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            _render(_template(name), {"TITLE": title, "DATE": date}),
            encoding="utf-8",
            newline="\n",
        )
        created.append(rel)
    for d in _EXTRA_DIRS:
        (dest / d).mkdir(exist_ok=True)
        (dest / d / ".gitkeep").write_text("", encoding="utf-8")
        created.append(f"{d}/.gitkeep")
    if git:
        r = subprocess.run(
            ["git", "init", "-q", "-b", "main", str(dest)], capture_output=True, text=True, check=False
        )
        if r.returncode != 0:  # git older than 2.28 has no -b
            r = subprocess.run(["git", "init", "-q", str(dest)], capture_output=True, text=True, check=False)
        if r.returncode != 0:
            raise ScaffoldError(f"git init failed: {r.stderr.strip()}")
    return sorted(created)
