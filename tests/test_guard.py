"""Tests for the data-leak guard scripts. Synthetic only: throwaway git repos and dummy patterns."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("check_generic.sh", "check_private_patterns.sh", "prepublish_scan.sh")
LIMIT = 204800
LIMIT_REF = 1048576

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or shutil.which("bash") is None, reason="needs git and bash"
)


def git(repo, *args, env=None):
    cmd = ["git", "-c", "user.name=test", "-c", "user.email=test@users.noreply.github.com",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args]
    full_env = None
    if env:
        import os
        full_env = {**os.environ, **env}
    return subprocess.run(cmd, cwd=repo, check=True, capture_output=True, text=True, env=full_env)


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
    # reference/ keeps the 1 MB cap and the data/ rule (Q2, 2026-12-11)
    ("src/vibequant/reference/huge.csv", LIMIT_REF + 1),
    ("src/vibequant/reference/data/x.txt", None),
]
ALLOWED = [
    ("src/vibequant/reference/big_ref.csv", LIMIT + 1),
    ("src/vibequant/reference/small.csv", None),
    ("src/vibequant/reference/exactly_1mb.csv", LIMIT_REF),
    # reference/ is exempt from the raw/prices path rule only
    ("src/vibequant/reference/raw_notices/x.txt", None),
    ("src/vibequant/reference/prices_note/x.txt", None),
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

# Mirrors the real pattern file's structure with dummy identifiers (case-sensitive identifiers only).
PATTERNS = (
    "# dummy patterns for tests\n"
    "@names Dummy-Repo\n@names ~/Dummy-Repo\nexample-user/Dummy-Repo\n"
    "feature/branch-xyzzy\n0123abc\nvendor_feed_\ns3cr3t-token\n"
)


def test_private_check_skips_without_pattern_file(repo):
    write(repo, "notes.md", "s3cr3t-token\n")
    assert run(repo, "check_private_patterns.sh", "notes.md") == 0


@pytest.mark.parametrize(
    "rel,text,expected",
    [
        # each identifier is blocked
        ("notes.md", "see Dummy-Repo\n", 1),
        ("notes.md", "cd ~/Dummy-Repo\n", 1),
        ("notes.md", "github.com/example-user/Dummy-Repo\n", 1),
        ("notes.md", "branch feature/branch-xyzzy\n", 1),
        ("notes.md", "pinned at 0123abc\n", 1),
        ("notes.md", "path data/vendor_feed_2026/x\n", 1),
        ("notes.md", "contains s3cr3t-token here\n", 1),
        # generic phrases and other casings pass (matching is case-sensitive)
        ("notes.md", "a dummy repo\n", 0),
        ("notes.md", "dummy repos\n", 0),
        ("notes.md", "dummy investor repo\n", 0),
        ("notes.md", "lower-case dummy-repo\n", 0),
        ("notes.md", "S3CR3T-TOKEN\n", 0),
        # CLAUDE.md may contain @names patterns only
        ("CLAUDE.md", "rule: never copy Dummy-Repo data from ~/Dummy-Repo\n", 0),
        ("CLAUDE.md", "github.com/example-user/Dummy-Repo\n", 1),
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
    commit(repo, "copied from Dummy-Repo")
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


def test_prepublish_reference_file_between_caps_passes(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "src/vibequant/reference/table.csv", size=LIMIT + 1)  # over 200 KB, under 1 MB
    commit(repo, "reference table")
    assert run(repo, "prepublish_scan.sh") == 0


def test_prepublish_reference_file_over_1mb_in_history_is_a_hit(repo):
    write(repo, "private/leak_patterns.txt", PATTERNS)
    write(repo, "src/vibequant/reference/huge.csv", size=LIMIT_REF + 1)
    commit(repo, "huge reference")
    (repo / "src/vibequant/reference/huge.csv").unlink()
    commit(repo, "remove it")
    assert run(repo, "prepublish_scan.sh") == 1


# ---- prepublish scan S4: author / committer addresses ---------------------------------------------

def scan_with_output(repo, *args):
    r = subprocess.run(["bash", "scripts/prepublish_scan.sh", *args], cwd=repo, capture_output=True, text=True, check=False)
    return r.returncode, r.stderr


def commit_as(repo, rel, author=None, committer=None):
    write(repo, rel)
    git(repo, "add", rel)
    env = {}
    if author:
        env["GIT_AUTHOR_EMAIL"] = author
    if committer:
        env["GIT_COMMITTER_EMAIL"] = committer
    git(repo, "commit", "-q", "-m", f"add {rel}", env=env)
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def test_prepublish_noreply_addresses_pass(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_patterns.txt").write_text("NEVERMATCHES\n")
    commit_as(repo, "a.txt", author="someone@users.noreply.github.com", committer="noreply@github.com")
    assert run(repo, "prepublish_scan.sh") == 0


def test_prepublish_flags_real_author_address_without_printing_it(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_patterns.txt").write_text("NEVERMATCHES\n")
    commit_as(repo, "a.txt", author="person@example.invalid")
    code, err = scan_with_output(repo)
    assert code == 1
    assert "[S4]" in err and "author" in err
    assert "person@example.invalid" not in err  # the address is only shown with --show
    code, err = scan_with_output(repo, "--show")
    assert code == 1 and "person@example.invalid" in err


def test_prepublish_flags_real_committer_address(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_patterns.txt").write_text("NEVERMATCHES\n")
    commit_as(repo, "a.txt", committer="person@example.invalid")
    code, err = scan_with_output(repo)
    assert code == 1 and "committer" in err


def test_prepublish_accepted_commit_passes_but_a_later_one_is_flagged(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_patterns.txt").write_text("NEVERMATCHES\n")
    sha = commit_as(repo, "a.txt", author="person@example.invalid")
    (repo / "scripts" / "accepted_author_emails.txt").write_text(f"# accepted\n{sha} first commit\n")
    assert run(repo, "prepublish_scan.sh") == 0
    commit_as(repo, "b.txt", author="person@example.invalid")
    assert run(repo, "prepublish_scan.sh") == 1


def test_prepublish_flags_address_on_another_branch(repo):
    (repo / "private").mkdir()
    (repo / "private" / "leak_patterns.txt").write_text("NEVERMATCHES\n")
    commit_as(repo, "a.txt")
    git(repo, "checkout", "-q", "-b", "side")
    commit_as(repo, "b.txt", author="person@example.invalid")
    git(repo, "checkout", "-q", "-")
    assert run(repo, "prepublish_scan.sh") == 1


def test_shipped_accepted_list_holds_only_full_hashes_and_no_addresses():
    text = (ROOT / "scripts" / "accepted_author_emails.txt").read_text()
    assert "@" not in text
    rows = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    assert rows and all(len(ln.split()[0]) == 40 for ln in rows)
