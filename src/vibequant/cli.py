"""``vibequant`` command line: ``init`` a study and ``check`` its claims register or locks."""

from __future__ import annotations

import argparse
import sys

from vibequant import __version__
from vibequant.scaffold import ScaffoldError, check_claims, check_locks, init_study


def _report(name: str, res) -> int:
    for n in res.notes:
        print(f"note: {n}")
    for p in res.problems:
        print(f"FAIL: {p}", file=sys.stderr)
    status = "OK" if res.ok else "FAILED"
    print(f"vibequant check {name}: {status} ({res.checked} checked, {len(res.problems)} problem(s))")
    return 0 if res.ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="vibequant", description="Research-integrity toolkit for Vietnamese equities."
    )
    ap.add_argument("--version", action="version", version=f"vibequant {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser(
        "init", help="create a new pre-registered study in an empty folder (runs git init)"
    )
    p_init.add_argument("path")
    p_init.add_argument("--title", default=None, help="study title (default: the folder name)")
    p_chk = sub.add_parser("check", help="validate a study (read-only; exits non-zero on failure)")
    p_chk.add_argument("what", choices=["claims", "locks"])
    p_chk.add_argument("--root", default=".", help="study folder (default: the current folder)")
    p_chk.add_argument(
        "--staged",
        action="store_true",
        help="check the git index instead of the working tree (for pre-commit)",
    )
    a = ap.parse_args(argv)
    if a.cmd == "init":
        try:
            files = init_study(a.path, a.title)
        except ScaffoldError as e:
            print(f"vibequant init: {e}", file=sys.stderr)
            return 2
        print(f"created {len(files)} files in {a.path} and ran git init")
        print("next: read CLAUDE.md, fill docs/preregistration-v1.md, then `pre-commit install`")
        return 0
    fn = check_claims if a.what == "claims" else check_locks
    return _report(a.what, fn(a.root, staged=a.staged))


if __name__ == "__main__":
    sys.exit(main())
