"""Tests for the data-leak guard scripts. Synthetic only: throwaway git repos and dummy patterns."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("check_generic.sh", "check_private_patterns.sh", "prepublish_scan.sh")
LIMIT = 204800

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("bash") is None, reason="needs git and bash"
)


def git(repo, *args):
    cmd = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args]
    return subprocess.run(cmd, cwd=repo, check=True, capture_output=True, text=True)


def run(repo, script, *args, stdin=None):
    return subprocess.run(["bash", f"scripts/{script}", *args], cwd=repo, input=stdin,
                          capture_output=True, text=True, check=False).returncode


def write(repo, rel, text="x\n", size=None):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if size is None:
        p.write_text(text)
    else:
        p.write_bytes(b"a" * size)
    return rel


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / ".gitignore").write_text("private/\n")
    (tmp_path / "scripts").mkdir()
    for s in SCRIPTS:
        shutil.copy2(ROOT / "scripts" / s, tmp_path / "scripts" / s)
    return tmp_path


# ---- generic rules (local pre-commit + CI) -------------------------------------------------------

BLOCKED = [
    ("big.csv", LIMIT + 1),
    ("data/raw/x.txt", None),
    ("data/raw_kbs/y.txt", None),
    ("data/prices/a.txt", None),
    ("snapshots_raw/s.txt", None),
    ("private/notes.md", None),
    ("tests/data/sample.txt", None),
    ("vn30-prices/q.txt", None),
]
ALLOWED = [
    ("src/vibequant/reference/big_ref.csv", LIMIT + 1),
    ("src/vibequant/reference/small.csv", None),
    ("src/vibequant/drawdown.py", None),
    ("tests/fixtures/small.csv", None),
    ("tests/fixtures/medium.csv", 100_000),
]


@pytest.mark.parametrize("rel,size", BLOCKED)
def test_generic_blocks(repo, rel, size):
    write(repo, rel, size=size)
    assert run(repo, "check_generic.sh", rel) == 1


@pytest.mark.parametrize("rel,size", ALLOWED)
def test_generic_allows(repo, rel, size):
    write(repo, rel, size=size)
    assert run(repo, "check_generic.sh", rel) == 0


def test_generic_all_mode_checks_tracked_files(repo):
    write(repo, "src/vibequant/ok.py")
    git(repo, "add", "-A")
    assert run(repo, "check_generic.sh", "--all") == 0
    write(repo, "private/leak.md")
    git(repo, "add", "-f", "private/leak.md")
    assert run(repo, "check_generic.sh", "--all") == 1


def test_generic_paths_only_mode(repo):
    assert run(repo, "check_generic.sh", "--paths-only", stdin="src/a.py\nREADME.md\n") == 0
    assert run(repo, "check_generic.sh", "--paths-only", stdin="src/a.py\ndata/x.md\n") == 1


# ---- private patterns (local only) ---------------------------------------------------------------

PATTERNS = "# dummy patterns for tests\ns3cr3t-token\n@names dummy[-_ ]?repo\n"


def test_private_check_skips_without_pattern_file(repo):
    write(repo, "notes.md", "s3cr3t-token\n")
    assert run(repo, "check_private_patterns.sh", "notes.md") == 0


@pytest.mark.parametrize(
    "rel,text,expected",
    [
        ("notes.md", "contains S3CR3T-TOKEN here\n", 1),
        ("notes.md", "mentions Dummy-Repo\n", 1),
        ("notes.md", "nothing sensitive\n", 0),
        ("CLAUDE.md", "rule: never copy dummy-repo data\n", 0),
        ("CLAUDE.md", "leaks s3cr3t-token\n", 1),
    ],
)
def test_private_check(repo, rel, text, expected):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, rel, text)
    assert run(repo, "check_private_patterns.sh", rel) == expected


# ---- prepublish scan (full history) --------------------------------------------------------------

def commit(repo, msg="c"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", msg)


def test_prepublish_needs_pattern_file(repo):
    commit(repo)
    assert run(repo, "prepublish_scan.sh") == 2


def test_prepublish_clean_history_passes(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "CLAUDE.md", "rule: never copy dummy-repo data\n")
    write(repo, "src/vibequant/ok.py")
    commit(repo, "clean commit")
    assert run(repo, "prepublish_scan.sh") == 0


def test_prepublish_finds_secret_removed_later(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "notes.md", "s3cr3t-token\n")
    commit(repo, "leak")
    (repo / "notes.md").write_text("clean\n")
    commit(repo, "cleanup")
    assert run(repo, "prepublish_scan.sh") == 1


def test_prepublish_names_pattern_in_commit_message_is_a_hit(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "src/vibequant/ok.py")
    commit(repo, "copied from dummy-repo")
    assert run(repo, "prepublish_scan.sh") == 1


def test_prepublish_finds_private_path_in_history(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    git(repo, "add", "-f", "private/leak_patterns.txt")
    git(repo, "commit", "-q", "-m", "oops")
    git(repo, "rm", "-q", "--cached", "private/leak_patterns.txt")
    git(repo, "commit", "-q", "-m", "untrack")
    assert run(repo, "prepublish_scan.sh") == 1


def test_prepublish_finds_big_data_file_in_history(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "big.csv", size=LIMIT + 1)
    commit(repo, "big")
    (repo / "big.csv").unlink()
    commit(repo, "remove big")
    assert run(repo, "prepublish_scan.sh") == 1
