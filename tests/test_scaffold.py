"""``vibequant init`` and the claims / locks validators. Everything runs in temp folders; nothing is read from a real study."""

import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from importlib import resources
from pathlib import Path

import pytest

from vibequant.cli import main
from vibequant.scaffold import FILES, ScaffoldError, check_claims, check_locks, deviation_rows, init_study

ROOT = Path(__file__).resolve().parents[1]
GIT = [
    "git",
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.hooksPath=/dev/null",
]
TODAY = dt.date.today().isoformat()
HDR = "| id | claim | evidence file(s) | status | 95% CI |\n|----|-------|------------------|--------|--------|\n"


def git(repo, *args):
    return subprocess.run(
        [*GIT, "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def study(tmp_path):
    p = tmp_path / "my study"
    init_study(p, "Toy study")
    return p


def tree_hash(root: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        h.update(str(f.relative_to(root)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def write_claims(study: Path, *rows: str) -> None:
    (study / "CLAIMS_REGISTER.md").write_text("# Claims\n\n" + HDR + "".join(r + "\n" for r in rows))


# ---- init and the exit criterion ---------------------------------------------------------------
def test_a_fresh_scaffold_passes_its_own_validators(study):
    """The phase exit criterion."""
    assert check_claims(study).ok and check_locks(study).ok
    assert main(["check", "claims", "--root", str(study)]) == 0
    assert main(["check", "locks", "--root", str(study)]) == 0


def test_init_creates_the_documented_files_and_a_git_repo(study):
    for rel in FILES:
        assert (study / rel).is_file(), rel
    assert (study / ".git").is_dir() and git(study, "symbolic-ref", "--short", "HEAD") == "main"
    text = (study / "CLAUDE.md").read_text()
    assert text.startswith("# Toy study:") and "{{" not in "".join((study / r).read_text() for r in FILES)
    assert TODAY in (study / "results/LOG.md").read_text()
    params = json.loads((study / "docs/preregistration-v1.params.json").read_text())
    assert {"sample", "inference", "families", "kill_criteria", "model_selection"} <= set(params)
    assert (study / "src/.gitkeep").exists()


def test_house_rules_cover_the_required_rules(study):
    t = (study / "CLAUDE.md").read_text().lower()
    for needle in (
        "pre-register",
        "newey-west",
        "block bootstrap",
        "claims_register.md",
        "supported",
        "undetermined",
        "untestable",
        "retired",
        "results/` wins",
        "claims-verifier",
        "results/log.md",
        "sha-256",
        "frozen inputs",
        "evidence over assumption",
        "never rewrite git history",
        "disable the sandbox",
        "never changed to make a target pass",
        "discrepanc",
    ):
        assert needle in t, needle
    pre = (study / "docs/preregistration-v1.md").read_text().lower()
    for needle in (
        "hypotheses and nulls",
        "multiple-testing rule",
        "kill criteria",
        "model-selection rules",
        "inference",
        "deviation log",
    ):
        assert needle in pre, needle


def test_init_refuses_a_non_empty_folder_and_writes_nothing(tmp_path, capsys):
    d = tmp_path / "work"
    d.mkdir()
    (d / "mine.txt").write_text("keep me")
    before = tree_hash(d)
    with pytest.raises(ScaffoldError, match="not an empty folder"):
        init_study(d)
    assert tree_hash(d) == before
    assert main(["init", str(d)]) == 2 and "not an empty folder" in capsys.readouterr().err
    f = tmp_path / "afile"
    f.write_text("x")
    with pytest.raises(ScaffoldError):
        init_study(f)
    empty = tmp_path / "empty"
    empty.mkdir()
    assert init_study(empty, git=False) and not (empty / ".git").exists()


def test_cli_init_prints_next_steps_and_defaults_the_title(tmp_path, capsys):
    assert main(["init", str(tmp_path / "alpha-study")]) == 0
    assert "created" in capsys.readouterr().out
    assert (tmp_path / "alpha-study/CLAUDE.md").read_text().startswith("# alpha-study:")
    with pytest.raises(ScaffoldError, match="single line"):
        init_study(tmp_path / "b", "two\nlines")


# ---- check_claims -------------------------------------------------------------------------------
def test_a_valid_claim_passes_and_status_is_case_insensitive(study):
    (study / "results/out.csv").write_text("a,b\n1,2\n")
    write_claims(
        study,
        "| C1 | effect is 3 | results/out.csv (row 2); results/LOG.md | Supported | 0.1..0.5 [file] |",
        "| C2 | a count | results/out.csv | undetermined | n/a (count) |",
    )
    res = check_claims(study)
    assert res.ok and res.checked == 2


@pytest.mark.parametrize(
    "row, expect",
    [
        ("| C1 | x | results/LOG.md | supported |  |", "CI cell is empty"),
        ("| C1 | x | results/LOG.md | supported | tbd |", "CI cell is empty"),
        ("| C1 | x | results/LOG.md | proven | 0..1 [calc] |", "status 'proven' is not one of"),
        (
            "| C1 | x | results/missing.csv | supported | 0..1 [calc] |",
            "evidence file missing: results/missing.csv",
        ),
        ("| C1 | x |  | supported | 0..1 [calc] |", "no evidence file listed"),
        ("| C1 | x | /etc/passwd | supported | 0..1 [calc] |", "must be relative"),
        ("| C1 | x | ../outside.csv | supported | 0..1 [calc] |", "must be relative"),
        ("| C1 | x | results/LOG.md | supported |", "cells, header has 5"),
        ("|  | x | results/LOG.md | supported | 0..1 [calc] |", "empty id"),
    ],
)
def test_a_planted_bad_claim_fails(study, row, expect):
    write_claims(study, row)
    res = check_claims(study)
    assert not res.ok and any(expect in p for p in res.problems), res.problems
    assert main(["check", "claims", "--root", str(study)]) == 1


def test_duplicate_ids_a_missing_register_and_a_missing_header_fail(study):
    good = "| C1 | x | results/LOG.md | supported | 0..1 [calc] |"
    write_claims(study, good, good)
    assert any("duplicate id" in p for p in check_claims(study).problems)
    (study / "CLAIMS_REGISTER.md").write_text("# no table here\n")
    assert any("no claims table header" in p for p in check_claims(study).problems)
    (study / "CLAIMS_REGISTER.md").unlink()
    assert any("not found" in p for p in check_claims(study).problems)


def test_all_problems_are_listed_not_just_the_first(study):
    write_claims(
        study, "| C1 | x | nope.csv | bad | |", "| C2 | y | results/LOG.md | supported | 0..1 [calc] |"
    )
    res = check_claims(study)
    assert len(res.problems) == 3 and res.checked == 2


def test_staged_mode_reads_the_index_not_the_working_tree(study):
    write_claims(study, "| C1 | x | results/LOG.md | supported | 0..1 [calc] |")
    git(study, "add", "-A")
    assert check_claims(study, staged=True).ok
    write_claims(study, "| C1 | x | results/LOG.md | bogus | 0..1 [calc] |")  # unstaged edit
    assert check_claims(study, staged=True).ok and not check_claims(study).ok
    git(study, "add", "CLAIMS_REGISTER.md")
    assert not check_claims(study, staged=True).ok


# ---- check_locks --------------------------------------------------------------------------------
def lock(study: Path, ref=None, rows=None):
    """Commit the scaffold, then record a lock row for the pre-registration at that commit."""
    git(study, "add", "-A")
    git(study, "commit", "-q", "-m", "prereg v1 locked")
    commit = ref or git(study, "rev-parse", "HEAD")
    sha = hashlib.sha256((study / "docs/preregistration-v1.md").read_bytes()).hexdigest()
    (study / "docs/LOCKS.csv").write_text(
        f"path,sha256,locked_commit,rows\ndocs/preregistration-v1.md,{sha},{commit},{rows or 0}\n"
    )
    git(study, "commit", "-q", "-am", "record lock")
    return sha


def edit_prereg(study: Path, extra: str) -> None:
    p = study / "docs/preregistration-v1.md"
    p.write_text(p.read_text() + extra)


def test_an_unchanged_lock_passes(study):
    lock(study)
    assert check_locks(study).ok


def test_a_locked_file_change_without_a_deviation_row_fails(study):
    lock(study)
    edit_prereg(study, "\nA silent edit.\n")
    res = check_locks(study)
    assert not res.ok and "no new dated row in its deviation log" in res.problems[0]
    assert main(["check", "locks", "--root", str(study)]) == 1


def test_the_same_change_with_a_dated_row_passes_and_reports_the_new_hash(study):
    lock(study)
    p = study / "docs/preregistration-v1.md"
    p.write_text(
        p.read_text()
        + f"| {TODAY} | 3 | widened the window to 10 days | pilot showed too few events | no |\n"
    )
    res = check_locks(study)
    assert res.ok and "rows=1" in res.notes[0] and hashlib.sha256(p.read_bytes()).hexdigest() in res.notes[0]
    # the validator did not write the hash: the human records it, and then each further change needs its own new row
    sha_now = hashlib.sha256(p.read_bytes()).hexdigest()
    (study / "docs/LOCKS.csv").write_text(
        f"path,sha256,locked_commit,rows\ndocs/preregistration-v1.md,{sha_now},{git(study, 'rev-list', '--max-parents=0', 'HEAD')},1\n"
    )
    git(study, "commit", "-q", "-am", "accept deviation 1")
    assert check_locks(study).ok and not check_locks(study).notes
    edit_prereg(study, "\nAnother edit with no new row.\n")
    assert not check_locks(study).ok


def test_an_old_or_undated_row_does_not_count(study):
    p = study / "docs/preregistration-v1.md"
    p.write_text(p.read_text() + "| 2001-01-01 | 3 | pre-lock note | n/a | no |\n")  # dated before the lock
    lock(study)
    edit_prereg(study, "\nAnother edit.\n| not a date | x | y | z | no |\n")
    assert not check_locks(study).ok
    assert deviation_rows(
        "## 12. Deviation log\n\n| 2026-01-02 | 3 | a | b | no |\n| date | x |\n## 13. Next\n| 2026-01-03 | x |\n"
    ) == ["| 2026-01-02 | 3 | a | b | no |"]


def test_lock_by_commit_message_and_unresolvable_references(study):
    lock(study, ref="msg:prereg v1 locked")
    edit_prereg(study, f"\n| {TODAY} | 1 | a change | a reason | no |\n")
    assert check_locks(study).ok
    sha = hashlib.sha256((study / "docs/preregistration-v1.md").read_bytes()).hexdigest()
    (study / "docs/LOCKS.csv").write_text(
        f"path,sha256,locked_commit,rows\ndocs/preregistration-v1.md,{'0' * 64},deadbeef,0\ndocs/gone.md,{sha},msg:prereg v1 locked,0\n"
    )
    res = check_locks(study)
    assert (
        not res.ok
        and any("not found in git history" in p for p in res.problems)
        and any("file missing" in p for p in res.problems)
    )
    (study / "docs/LOCKS.csv").write_text("path,sha256,locked_commit,rows\n../x,0,0,0\n")
    assert any("must be relative" in p for p in check_locks(study).problems)


def test_staged_lock_check_sees_the_index(study):
    lock(study)
    edit_prereg(study, "\nA silent edit.\n")
    git(study, "add", "docs/preregistration-v1.md")
    assert not check_locks(study, staged=True).ok


# ---- no side effects ----------------------------------------------------------------------------
def test_validators_leave_the_whole_folder_byte_identical(study):
    (study / "results/out.csv").write_text("a\n1\n")
    write_claims(
        study, "| C1 | x | results/out.csv | supported | 0..1 [calc] |", "| C2 | y | missing.csv | bad | |"
    )
    lock(study)
    edit_prereg(study, "\nsilent\n")
    git(
        study, "add", "docs/preregistration-v1.md"
    )  # staged and in the working tree: both modes see the change
    before = tree_hash(study)  # includes .git
    for staged in (False, True):
        assert not check_claims(study, staged=staged).ok
        assert not check_locks(study, staged=staged).ok
    p = study / "docs/preregistration-v1.md"
    p.write_text(p.read_text() + f"| {TODAY} | 1 | a change | a reason | no |\n")
    before = tree_hash(study)
    assert check_locks(study).ok and check_locks(study).notes
    main(["check", "claims", "--root", str(study)])
    main(["check", "locks", "--root", str(study)])
    assert tree_hash(study) == before


# ---- the generated data guard -------------------------------------------------------------------
def run_guard(study: Path, *paths: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "scripts/check_data_guard.py", *paths],
        cwd=study,
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_generated_guard_blocks_a_planted_large_csv(study):
    (study / "data/raw").mkdir()
    (study / "data/raw/prices.csv").write_text("x" * 300_000)
    (study / "docs/big.csv").write_text("x" * 300_000)
    (study / "docs/small.csv").write_text("a,b\n1,2\n")
    for bad in ("data/raw/prices.csv", "docs/big.csv"):
        r = run_guard(study, bad)
        assert r.returncode == 1 and "BLOCKED" in r.stderr, bad
    assert run_guard(study, "docs/small.csv", "docs/preregistration-v1.md", "CLAUDE.md").returncode == 0


def test_the_generated_guard_allows_only_the_snapshot_readme_and_manifests_under_data(study):
    snap = study / "data/snapshots/20260101_src"
    snap.mkdir(parents=True)
    (snap / "MANIFEST.sha256").write_text("")
    (snap / "a.csv").write_text("a\n1\n")
    (study / "data/other.csv").write_text("a\n1\n")
    (study / "raw_pulls").mkdir()
    (study / "raw_pulls/x.txt").write_text("x")
    assert (
        run_guard(study, "data/snapshots/README.md", "data/snapshots/20260101_src/MANIFEST.sha256").returncode
        == 0
    )
    for bad in ("data/snapshots/20260101_src/a.csv", "data/other.csv", "raw_pulls/x.txt"):
        assert run_guard(study, bad).returncode == 1, bad


def test_the_generated_precommit_config_runs_the_guard_and_both_checks(study):
    cfg = (study / ".pre-commit-config.yaml").read_text()
    for needle in ("scripts/check_data_guard.py", "vibequant check claims", "vibequant check locks"):
        assert needle in cfg


# ---- templates carry no study-specific or private content ---------------------------------------------
BANNED = [
    r"https?://",
    r"\b[0-9a-f]{40,64}\b",
    r"/Users/",
    r"~/",
    r"overnight-effect",
    r"vn30-index-effect",
    r"foreign-flow",
    r"vn25",
    r"vietcap",
    r"vnstock",
    r"cafef",
    r"vietstock",
    r"fiin",
    r"hsx\.vn",
    r"\bvci\b",
    r"\bHarry\b",
    r"havinguy",
    r"@gmail",
]


def test_every_template_is_used_and_free_of_study_specific_content(study):
    used = set(FILES.values())
    shipped = {p.name for p in resources.files("vibequant.scaffold").joinpath("templates").iterdir()}
    assert shipped == used
    rendered = {rel: (study / rel).read_text() for rel in FILES}
    for rel, text in rendered.items():
        for pat in BANNED:
            assert not re.search(pat, text, flags=re.IGNORECASE), f"{rel} matches a banned pattern: {pat}"


def test_templates_pass_the_private_leak_patterns_when_they_are_available(study):
    pf = ROOT / "private" / "leak_patterns.txt"
    if not pf.exists():  # CI and clones without private/: the generic checks above and the guard job cover it
        pytest.skip("private/leak_patterns.txt not present")
    pats = [
        re.sub(r"^@names\s+", "", ln.strip())
        for ln in pf.read_text().splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    hits = sorted({rel for rel in FILES for pat in pats if re.search(pat, (study / rel).read_text())})
    assert hits == []  # file names only: the matching pattern is never printed


def test_the_generic_repo_guard_accepts_the_template_sources():
    """The template folder is part of this repo: scripts/check_generic.sh (the CI guard) must pass on it."""
    files = [
        str(p.relative_to(ROOT))
        for p in (ROOT / "src/vibequant/scaffold").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    ]
    r = subprocess.run(
        ["bash", "scripts/check_generic.sh", *files], cwd=ROOT, capture_output=True, text=True, check=False
    )
    assert r.returncode == 0, r.stderr
