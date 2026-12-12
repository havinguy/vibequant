"""Guards that keep a research data set honest.

* SHA-256 manifests (``shasum -a 256 -c`` format): write one, verify a folder against one, read the
  CSV manifest format some studies use instead.
* ``DataCap``: one object that decides which file a script reads and refuses a file that does not end
  on the agreed last date. The mode (``frozen`` or ``live``) is always passed in, never guessed.
* ``check_prefix_unchanged``: the rows you had must still be there, byte for byte.
* ``check_stock_overlap``: refuse to splice fresh vendor rows onto stored ones when the vendor has
  revised the stored rows (a back-adjustment).
* ``flag_suspicious``, ``quality_flags``, ``drop_incomplete``: cheap checks on a daily OHLC frame.
* ``write_once``: a result file is written once and never overwritten.

Nothing here prints price values. Failures report counts, dates and file names only.
"""

from __future__ import annotations

import csv
import hashlib
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import pandas as pd

__all__ = [
    "COLS",
    "DataCap",
    "DataCapError",
    "ManifestError",
    "PrefixCheck",
    "StockRevisionError",
    "VerifyResult",
    "WriteOnceError",
    "check_prefix_unchanged",
    "check_stock_overlap",
    "drop_incomplete",
    "flag_suspicious",
    "freeze_boundary",
    "manifest_entries",
    "new_output_path",
    "quality_flags",
    "read_csv_manifest",
    "sha256_file",
    "verify_csv_manifest",
    "verify_manifest",
    "write_manifest",
    "write_once",
]

COLS = ["date", "open", "high", "low", "close", "volume"]
FLAG_TOL = 1e-9  # open == prior close to the last printed digit
PRICE_TOL = 1e-6  # prices are stored rounded to 2 dp, so any real change is >= 0.005
VN_TZ = "Asia/Ho_Chi_Minh"
MARKET_CLOSE = time(15, 5)  # the closing auction ends 14:45; the rest is a safety margin


# =====================================================================================
# write-once outputs
# =====================================================================================
class WriteOnceError(FileExistsError):
    """A result file that must not be overwritten already exists."""


def new_output_path(path: str | Path) -> Path:
    """Return ``path`` if nothing is there yet; raise ``WriteOnceError`` if something is."""
    p = Path(path)
    if p.exists():
        raise WriteOnceError(f"{p} already exists; result files are written once and never overwritten")
    return p


def write_once(path: str | Path, data: str | bytes, *, encoding: str = "utf-8") -> Path:
    """Write ``data`` to a new file. An existing file is never touched (``WriteOnceError``).

    The file is created exclusively, so two writers racing for the same path cannot both succeed.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = data if isinstance(data, bytes) else data.encode(encoding)
    try:
        with open(p, "xb") as f:
            f.write(raw)
    except FileExistsError as e:
        raise WriteOnceError(
            f"{p} already exists; result files are written once and never overwritten"
        ) from e
    return p


# =====================================================================================
# SHA-256 manifests (shasum -a 256 -c format)
# =====================================================================================
class ManifestError(ValueError):
    """A manifest line or row could not be understood."""


@dataclass(frozen=True)
class VerifyResult:
    """Outcome of checking a folder (or a list of files) against a manifest.

    ``unlisted`` is ``None`` for CSV manifests, which do not describe a whole folder.
    """

    ok_files: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unlisted: list[str] | None = field(default_factory=list)

    @property
    def clean(self) -> bool:
        """Every listed file is present and unchanged (unlisted files are not looked at)."""
        return not self.missing and not self.changed

    @property
    def ok(self) -> bool:
        """``clean`` and no unlisted files."""
        return self.clean and not self.unlisted

    def report(self) -> str:
        parts = [f"{len(self.ok_files)} OK"]
        for tag, items in (
            ("MISSING", self.missing),
            ("CHANGED", self.changed),
            ("UNLISTED", self.unlisted or []),
        ):
            if items:
                parts.append(
                    f"{len(items)} {tag}: " + ", ".join(items[:5]) + (" ..." if len(items) > 5 else "")
                )
        return "; ".join(parts)


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


_LINE = re.compile(r"^([0-9a-fA-F]{64}) [ *](.+)$")


def _norm(rel: str) -> str:
    rel = rel.replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def manifest_entries(manifest: str | Path) -> dict[str, str]:
    """Parse a ``shasum -a 256`` manifest into ``{relative path: sha256}`` (paths without a leading ``./``)."""
    out: dict[str, str] = {}
    for n, line in enumerate(Path(manifest).read_text().splitlines(), 1):
        if not line.strip():
            continue
        m = _LINE.match(line)
        if not m:
            raise ManifestError(f"{manifest}:{n}: not a '<sha256>  <path>' line")
        rel = _norm(m.group(2))
        if rel in out:
            raise ManifestError(f"{manifest}:{n}: {rel} is listed twice")
        out[rel] = m.group(1).lower()
    return out


def _walk(root: Path, exclude: Iterable[str]) -> list[str]:
    skip = set(exclude)
    found = []
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            if name in skip:
                continue
            found.append(_norm(str((Path(dirpath) / name).relative_to(root))))
    return sorted(found)


def write_manifest(
    root: str | Path,
    *,
    name: str = "MANIFEST.sha256",
    files: Iterable[str | Path] | None = None,
    exclude: Iterable[str] = (".DS_Store",),
    overwrite: bool = False,
    output: str | Path | None = None,
) -> Path:
    """Write ``<root>/<name>`` listing the SHA-256 of every file under ``root`` (or of ``files``).

    ``output`` puts the manifest somewhere else (paths in it stay relative to ``root``), so a folder
    that must not be touched can still be listed.

    The output is accepted by ``shasum -a 256 -c`` run from ``root``. An existing manifest is not
    replaced unless ``overwrite=True``; replacing a manifest silently is how a changed file gets
    "verified".
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"{root} is not a folder")
    manifest = Path(output) if output is not None else root / name
    if manifest.exists() and not overwrite:
        raise WriteOnceError(f"{manifest} already exists; pass overwrite=True to replace it deliberately")
    rels = sorted({_norm(str(f)) for f in files}) if files is not None else _walk(root, exclude)
    skip = {
        name,
        _norm(os.path.relpath(manifest, root)),
    }  # a manifest never lists itself or the default manifest
    rels = [r for r in rels if r not in skip]
    lines = []
    for rel in rels:
        p = root / rel
        if not p.is_file():
            raise FileNotFoundError(f"{p} is not a file")
        lines.append(f"{sha256_file(p)}  ./{rel}\n")
    manifest.write_text("".join(lines))
    return manifest


def verify_manifest(
    manifest: str | Path,
    root: str | Path | None = None,
    *,
    exclude: Iterable[str] = (".DS_Store",),
) -> VerifyResult:
    """Check every file the manifest lists, and look for files it does not list.

    ``root`` defaults to the manifest's folder. MISSING = listed but absent, CHANGED = hash differs,
    UNLISTED = present under ``root`` but not in the manifest. A malformed line raises ``ManifestError``.
    """
    manifest = Path(manifest)
    root = Path(root) if root is not None else manifest.parent
    entries = manifest_entries(manifest)
    ok, missing, changed = [], [], []
    for rel, want in entries.items():
        p = root / rel
        if not p.is_file():
            missing.append(rel)
        elif sha256_file(p) != want:
            changed.append(rel)
        else:
            ok.append(rel)
    mres, rres = manifest.resolve(), root.resolve()
    skip_self = {_norm(str(mres.relative_to(rres)))} if mres.is_relative_to(rres) else set()
    unlisted = [f for f in _walk(root, exclude) if f not in entries and f not in skip_self]
    return VerifyResult(ok_files=ok, missing=missing, changed=changed, unlisted=unlisted)


# from vn30-index-effect@f43f3fc src/check_integrity.py
# (check_manifests; now takes a manifest and a base folder, returns a result instead of appending to a global list)
def read_csv_manifest(manifest: str | Path) -> list[tuple[str, str]]:
    """Read a CSV manifest with ``file`` and ``sha256`` columns (other columns are ignored).

    Rows with an empty file or hash are skipped, as the original does.
    """
    rows = []
    with open(manifest, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None or not {"file", "sha256"} <= set(reader.fieldnames):
            raise ManifestError(f"{manifest}: needs 'file' and 'sha256' columns")
        for row in reader:
            if not row.get("file") or not row.get("sha256"):
                continue
            rows.append((row["file"], row["sha256"].strip().lower()))
    return rows


def verify_csv_manifest(manifest: str | Path, base: str | Path) -> VerifyResult:
    """Check each row of a CSV manifest: relative paths resolve against ``base``, ``~`` is expanded."""
    ok, missing, changed = [], [], []
    for file, want in read_csv_manifest(manifest):
        f = Path(os.path.expanduser(file))
        p = f if f.is_absolute() else Path(base) / f
        if not p.is_file():
            missing.append(file)
        elif sha256_file(p) != want:
            changed.append(file)
        else:
            ok.append(file)
    return VerifyResult(ok_files=ok, missing=missing, changed=changed, unlisted=None)


# =====================================================================================
# DataCap, write-once boundary, prefix check
# =====================================================================================
class DataCapError(RuntimeError):
    """A capped file does not end on the cap date, or the cap was set up inconsistently."""


def _last_date_field(path: Path) -> str:
    """First comma-separated field of the last non-empty line (reads only the tail of the file)."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - 4096))
        tail = f.read().decode("utf-8", "replace")
    lines = [ln for ln in tail.splitlines() if ln.strip()]
    if not lines:
        raise DataCapError(f"{path} has no rows")
    return lines[-1].split(",", 1)[0].strip().strip('"')


# rewritten from the logic in overnight-effect@2d6d993 src/data_cap.py
# (module globals and the __main__ / environment check are replaced by constructor arguments)
class DataCap:
    """Resolve data files to a frozen snapshot or to the live folder, and enforce the cap date.

    ``capped`` names the files that must not run past ``cap``. In ``mode="frozen"`` they resolve to
    ``frozen_dir`` and each must end exactly on ``cap`` (checked once per file, on first use). In
    ``mode="live"`` they resolve to ``live_dir`` and are not checked, because a live logger appends to
    them. Every other name resolves to ``live_dir``. ``overrides`` maps a name to an explicit path.
    The mode is required: there is no default, no environment variable and no look at which script
    started the process.
    """

    def __init__(
        self,
        cap,
        *,
        mode: Literal["frozen", "live"],
        frozen_dir: str | Path,
        live_dir: str | Path,
        capped: Iterable[str] = (),
        overrides: dict[str, str | Path] | None = None,
        suffix: str = ".csv",
    ) -> None:
        if mode not in ("frozen", "live"):
            raise ValueError(f"mode must be 'frozen' or 'live', not {mode!r}")
        self.cap = pd.Timestamp(cap).normalize()
        self.mode = mode
        self.frozen_dir = Path(frozen_dir)
        self.live_dir = Path(live_dir)
        self.capped = tuple(capped)
        self.overrides = {k: Path(v) for k, v in (overrides or {}).items()}
        self.suffix = suffix
        self._checked: set[str] = set()

    @classmethod
    def from_boundary(cls, boundary_file: str | Path, **kw) -> DataCap:
        """A cap whose date is read from a write-once boundary file (see ``freeze_boundary``)."""
        return cls(Path(boundary_file).read_text().strip(), **kw)

    def assert_ends_at_cap(self, path: str | Path) -> None:
        last = pd.Timestamp(_last_date_field(Path(path))).normalize()
        if last != self.cap:
            raise DataCapError(f"{path} ends {last.date()}, expected the cap {self.cap.date()}")

    def path(self, name: str) -> Path:
        if name in self.overrides:
            return self.overrides[name]
        if name in self.capped and self.mode == "frozen":
            p = self.frozen_dir / f"{name}{self.suffix}"
            if name not in self._checked:
                self.assert_ends_at_cap(p)
                self._checked.add(name)
            return p
        return self.live_dir / f"{name}{self.suffix}"


# rewritten from the logic in overnight-effect@2d6d993 src/track_forward.py (freeze_boundary)
def freeze_boundary(
    boundary_file: str | Path, source_csv: str | Path, *, date_col: str = "date"
) -> pd.Timestamp:
    """Write-once boundary: the last date of ``source_csv``, stored in ``boundary_file`` the first time.

    If the boundary file exists it is read back and never changed, whatever ``source_csv`` now holds.
    """
    b = Path(boundary_file)
    if not b.exists():
        last = pd.read_csv(source_csv, usecols=[date_col], parse_dates=[date_col])[date_col].max()
        write_once(b, f"{last:%Y-%m-%d}\n")
    return pd.Timestamp(b.read_text().strip())


@dataclass(frozen=True)
class PrefixCheck:
    """Result of ``check_prefix_unchanged``. ``changed_lines`` are 0-based line numbers, never contents."""

    ok: bool
    reason: str
    n_reference: int = 0
    n_current: int = 0
    changed_lines: tuple[int, ...] = ()

    def raise_if_failed(self) -> None:
        if not self.ok:
            raise DataCapError(self.reason)


# rewritten from the logic in overnight-effect@2d6d993 src/track_forward.py (check_raw_rows_unchanged)
def check_prefix_unchanged(
    reference: str | Path, current: str | Path, *, expected_sha256: str | None = None
) -> PrefixCheck:
    """The first N lines of ``current`` must equal the N lines of ``reference``. Fails closed.

    If ``expected_sha256`` is given, the reference must hash to it first (take it from a manifest with
    ``manifest_entries``), so a tampered reference cannot vouch for a tampered file. A missing file
    or a hash mismatch is a failed check, not an exception. Rows appended after the prefix are fine.
    """
    ref, cur = Path(reference), Path(current)
    if not ref.is_file():
        return PrefixCheck(False, f"reference {ref.name} is missing")
    if not cur.is_file():
        return PrefixCheck(False, f"current file {cur.name} is missing")
    if expected_sha256 is not None and sha256_file(ref) != expected_sha256.lower():
        return PrefixCheck(False, f"reference {ref.name} does not match its recorded hash")
    a, b = ref.read_bytes().splitlines(), cur.read_bytes().splitlines()
    n = len(a)
    if len(b) < n:
        return PrefixCheck(
            False, f"{cur.name} has {len(b)} lines, fewer than the {n} of the reference", n, len(b)
        )
    bad = tuple(i for i in range(n) if a[i] != b[i])
    if bad:
        return PrefixCheck(
            False,
            f"{cur.name} differs from the reference in {len(bad)} of its first {n} lines",
            n,
            len(b),
            bad,
        )
    return PrefixCheck(True, f"first {n} lines identical; {len(b) - n} appended", n, len(b))


# =====================================================================================
# vendor revisions, suspicious opens, incomplete bars
# =====================================================================================
# from overnight-effect@2d6d993 src/fetch_indices.py
class StockRevisionError(RuntimeError):
    """The data source revised rows you already stored. Never retried, never spliced."""


# from overnight-effect@2d6d993 src/fetch_indices.py
# changes: columns and tolerance are parameters; the message no longer names a source or a fetch path
def check_stock_overlap(
    symbol: str,
    cached: pd.DataFrame,
    new: pd.DataFrame,
    path: str | Path | None = None,
    *,
    columns: list[str] | None = None,
    price_tol: float = PRICE_TOL,
) -> int:
    """Raise ``StockRevisionError`` if any overlapping stored row changed in a fresh pull; else return the number of rows compared.

    A price differing by more than ``price_tol``, or any volume change, on a date present in both
    frames counts as a revision. After a corporate action a source may rewrite the whole history;
    splicing new rows onto old ones then creates a false gap at the join.
    """
    cols = columns or COLS
    j = cached[cols].merge(new[cols], on="date", how="inner", suffixes=("_old", "_new"))
    if j.empty:
        return 0
    bad = pd.Series(False, index=j.index)
    fields = {}
    for c in ["open", "high", "low", "close"]:
        m = (j[f"{c}_old"].astype(float) - j[f"{c}_new"].astype(float)).abs() > price_tol
        bad |= m
        fields[c] = int(m.sum())
    mv = j["volume_old"].astype(float) != j["volume_new"].astype(float)
    bad |= mv
    fields["volume"] = int(mv.sum())
    if bad.any():
        first, last = j.loc[bad, "date"].min(), j.loc[bad, "date"].max()
        where = f" Nothing was written to {path}." if path is not None else ""
        raise StockRevisionError(
            f"{symbol}: the data source REVISED {int(bad.sum())} of {len(j)} already-stored rows "
            f"(revised dates {first:%Y-%m-%d}..{last:%Y-%m-%d}; changed fields: {fields}). "
            f"This looks like a back-adjustment (corporate action).{where} "
            "Do NOT splice. Re-pull the full history into a new dated snapshot instead."
        )
    return len(j)


# from overnight-effect@2d6d993 src/fetch_indices.py
# changes: the tolerance is a parameter
def flag_suspicious(df: pd.DataFrame, tol: float = FLAG_TOL) -> pd.DataFrame:
    """``open_suspicious`` = the open equals the previous row's close (to within ``tol``).

    A genuine opening auction that prints exactly the previous close is rare, while some sources fill
    a missing open from the previous close. The flag compares with the previous *row*, so it assumes
    the frame has no holes you care about. Recomputed over the whole series on every call.
    """
    d = df.sort_values("date").reset_index(drop=True).copy()
    d["open_suspicious"] = ((d["open"] - d["close"].shift(1)).abs() < tol).fillna(False)
    return d


# from overnight-effect@2d6d993 src/level_a.py
def quality_flags(d: pd.DataFrame) -> dict:
    """Open-price sanity on a decomposed frame: the share of nights with open == previous close, and so on."""
    return {
        "open_eq_prev_close_pct": float((d["r_overnight"].abs() < 1e-12).mean() * 100),
        "open_eq_close_pct": float((d["r_intraday"].abs() < 1e-12).mean() * 100),
        "max_abs_overnight": float(d["r_overnight"].abs().max()),
        "max_abs_intraday": float(d["r_intraday"].abs().max()),
    }


# from overnight-effect@2d6d993 src/fetch_indices.py
# changes: the cutoff time and time zone are parameters (the original fixed 15:05 Ho Chi Minh time)
def drop_incomplete(
    df: pd.DataFrame, now: datetime | None = None, *, cutoff: time = MARKET_CLOSE, tz: str = VN_TZ
) -> pd.DataFrame:
    """Drop today's bar unless ``now`` is at or after ``cutoff`` (a bar still forming is not a bar)."""
    now = now or datetime.now(ZoneInfo(tz))
    today = now.date()
    keep = df["date"].dt.date < today
    if now.time() >= cutoff:
        keep |= df["date"].dt.date == today
    return df[keep]
