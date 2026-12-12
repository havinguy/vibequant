"""Pre-commit data guard: generic checks only (size, extensions, data paths). Pass the staged file names as arguments.

Blocks a commit that stages
  * a data file (csv tsv parquet feather xlsx xls zip gz tar tgz pkl pickle json jsonl) larger than MAX_KB;
  * any file under data/ other than data/snapshots/README.md and data/snapshots/<folder>/MANIFEST.sha256;
  * a file inside a folder named raw, raw_*, prices or prices_* at any depth.
Raw vendor data is never committed or published. Tune MAX_KB and the lists below in their own commit, and say why in the message.
"""

import sys
from pathlib import Path

MAX_KB = 200
DATA_EXT = {
    ".csv",
    ".tsv",
    ".parquet",
    ".feather",
    ".xlsx",
    ".xls",
    ".zip",
    ".gz",
    ".tar",
    ".tgz",
    ".pkl",
    ".pickle",
    ".json",
    ".jsonl",
}
BLOCKED_DIR_PREFIXES = ("raw", "prices")


def problems(path: str) -> list[str]:
    p = Path(path)
    parts = p.parts
    out = []
    if parts and parts[0] == "data":
        ok = path == "data/snapshots/README.md" or (
            len(parts) == 4 and parts[1] == "snapshots" and parts[3] == "MANIFEST.sha256"
        )
        if not ok:
            out.append("under data/ (only data/snapshots/README.md and snapshot manifests may be committed)")
    for d in parts[:-1]:
        if d.lower().startswith(BLOCKED_DIR_PREFIXES):
            out.append(f"inside a folder named like raw/prices ({d}/)")
            break
    if p.suffix.lower() in DATA_EXT or p.name.lower().endswith(".tar.gz"):
        try:
            kb = p.stat().st_size / 1024
        except OSError:
            kb = 0
        if kb > MAX_KB:
            out.append(f"data file of {kb:.0f} KB (limit {MAX_KB} KB)")
    return out


def main(argv: list[str]) -> int:
    bad = 0
    for f in argv:
        for why in problems(f):
            print(f"BLOCKED [data guard]: {f}: {why}", file=sys.stderr)
            bad = 1
    if bad:
        print("Data guard failed. Raw data stays out of git; see data/snapshots/README.md.", file=sys.stderr)
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
