"""Parser for HOSE index-constituent list PDFs ("CBTT Danh sách thành phần HOSE-Index" and its translations).

One parser for every list: ``parse_pdf`` reads the VN30 / VNMidcap / VN100 sections of a list, ``shares_by_ticker``
reads the "index shares" number by word position (text-line regexes cannot tell a stray space inside a number from a
digit that ends a company name), and ``parse_lists`` applies V30's pre-registered acceptance rules to a folder of PDFs.

* Needs the optional extra: ``pip install vibequant[pdf]`` (pdfplumber). It is imported only when a PDF is opened.
* The library never downloads or re-hosts a PDF. A ``SourceRegistry`` records, for each file **you** hold, its
  effective date, kind and the link it came from; no registry ships.

Acceptance rules (from the study that wrote them, pre-registered there before parsing)
--------------------------------------------------------------------------------------
* A period's VN100 membership is taken from the PDF's VN100 section when present, else VN30 + VNMidcap. Where both
  exist they must agree; any disagreement is reported in the audit, never silently resolved.
* A section is accepted only if its constituent count is exactly 30 (VN30), 70 (VNMidcap), 100 (VN100) and the
  ranks run 1..n; reserve ("dự phòng" / "Reserve") lists are excluded. A period failing the check is flagged, not patched.
* Share counts are best effort (blank when the line is wrapped or garbled), since membership is what matters.
* Periods with no valid VN100 set are left out and listed in the audit; nothing is interpolated.
* Kinds: ``pdf`` (Vietnamese HOSE list), ``pdf_en`` (an English translation), ``pdf_qupdate`` (the next quarterly update
  that lists the same phase's constituents). Confidence is ``high`` for ``pdf`` and ``medium`` otherwise.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import pandas as pd

__all__ = [
    "SIZE",
    "ListSource",
    "ParseResult",
    "SourceRegistry",
    "norm",
    "parse_lists",
    "parse_pdf",
    "shares_by_ticker",
]

SIZE = {"VN30": 30, "VNMIDCAP": 70, "VN100": 100}

# from vn30-index-effect@f43f3fc src/pdf_shares.py
NUM = re.compile(r"^[\d.,]+$")
TICK = re.compile(r"^[A-Z][A-Z0-9]{2}$")
ADJ = 3.0  # pt


# from vn30-index-effect@f43f3fc src/pdf_shares.py
def shares_by_ticker(page) -> dict[str, int]:
    """Position-based extraction of the "index shares" number from one pdfplumber page: ``{ticker: shares}``.

    For every row that has a ticker word followed (on the same line) by a free-float "%" word, the shares value is the
    run of numeric words that end immediately before the first "%" word and touch each other (x1 of one piece equals
    x0 of the next, within 3 pt). A name that ends with a digit sits far to the left of the shares column, so it is not
    absorbed.
    """
    words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
    lines: dict[int, list] = {}
    for w in words:
        lines.setdefault(round(w["top"] / 2), []).append(w)
    out: dict[str, int] = {}
    keys = sorted(lines)
    for k in keys:
        line = sorted(lines[k] + lines.get(k - 1, []) + lines.get(k + 1, []), key=lambda w: w["x0"])
        line = [
            w
            for i, w in enumerate(line)
            if all(abs(w["x0"] - v["x0"]) > 0.1 or w["text"] != v["text"] for v in line[:i])
        ]
        for i, w in enumerate(line):
            # the row's ticker is the first word, or the second after an integer row number; a 3-letter word inside a
            # company name (e.g. "Hạ tầng CII") is not a ticker
            if not TICK.match(w["text"]) or w["text"] in out:
                continue
            if not (i == 0 or (i == 1 and line[0]["text"].isdigit())):
                continue
            pct = next((j for j in range(i + 1, len(line)) if line[j]["text"].endswith("%")), None)
            if pct is None:
                continue
            j = pct - 1
            if j <= i or not NUM.match(line[j]["text"]):
                continue
            parts = [line[j]]
            while j - 1 > i and NUM.match(line[j - 1]["text"]) and parts[0]["x0"] - line[j - 1]["x1"] <= ADJ:
                j -= 1
                parts.insert(0, line[j])
            txt = (
                re.sub(r"\.\d{2}$", "", "".join(p["text"] for p in parts))
                if "," in parts[-1]["text"]
                else "".join(p["text"] for p in parts)
            )
            digits = re.sub(
                r"[^\d]", "", txt
            )  # English lists print "38,047,973.00": the ".00" is dropped above
            if digits:
                out[w["text"]] = int(digits)
    return out


# from vn30-index-effect@f43f3fc src/parse_hose_lists.py
HEAD = re.compile(
    r"(?:DANH MỤC|Danh mục|List of|LIST OF|Cập nhật thông tin|CẬP NHẬT THÔNG TIN)[^\n]{0,80}?"
    r"(?:CHỈ SỐ|Chỉ số|chỉ số|CỦA CHỈ SỐ|of|OF)\s+(VN30|VNMIDCAP|VNMidcap|VNMidCap|VN100|VNSMALL ?CAP|"
    r"VNSmallcap|VNSmallCap|VNALLSHARE|VNAllShare|VNAllshare|VNSI|VNX|VNSector|VNDIAMOND|VNFIN)",
    re.IGNORECASE,
)
RESERVE = re.compile(r"(dự phòng|DỰ PHÒNG|Reserve|RESERVE)")
ROW = re.compile(r"(?:^|\s)(\d{1,3})\s+([A-Z][A-Z0-9]{2})(?=\s)")
TRIPLE = re.compile(
    r"(\d[\d.,]*(?: ?[\d.,]+)?)\s+(\d{1,3})\s?%\s+(\d{1,3}(?:[.,]\d+)?)\s?%"
)  # also "8 ,000,000"


# from vn30-index-effect@f43f3fc src/parse_hose_lists.py
def norm(sec: str) -> str:
    """Normalised section name: upper case, no spaces."""
    s = sec.upper().replace(" ", "")
    return {"VNMIDCAP": "VNMIDCAP", "VNSMALLCAP": "VNSMALLCAP"}.get(s, s)


# from vn30-index-effect@f43f3fc src/parse_hose_lists.py
# changes: pdfplumber is imported here, lazily; the SIZE table is the module's
def parse_pdf(path: str | Path):
    """Return ``{section: [(stt, ticker, shares, ff, cap)]}`` for the main (non-reserve) constituent sections of one list PDF.

    Rows are found by ``(stt, ticker)`` plus the first shares / free-float % / cap % triple on the line; the shares
    value from ``shares_by_ticker`` wins when present. A value under 100,000 shares is garbled text and is blanked.
    Reserve lists end the section (rows after a "Reserve" / "dự phòng" line are skipped until the next section
    header); footnote lines match no row and are ignored.
    """
    try:
        import pdfplumber
    except ImportError as e:  # pragma: no cover - exercised only without the extra installed
        raise ImportError("parsing HOSE list PDFs needs pdfplumber: pip install 'vibequant[pdf]'") from e
    secs: dict[str, list] = {}
    cur, reserve = None, False
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            pos_shares = shares_by_ticker(page)  # position-based shares
            for line in unicodedata.normalize("NFC", page.extract_text() or "").split("\n"):
                h = HEAD.search(line)
                if h:
                    cur, reserve = norm(h.group(1)), bool(RESERVE.search(line))
                    continue
                if RESERVE.search(line) and len(line) < 200:
                    reserve = True
                    continue
                if cur is None or reserve or cur not in SIZE:
                    continue
                for m in ROW.finditer(line):
                    stt, tk = int(m.group(1)), m.group(2)
                    t = TRIPLE.search(line, m.end())
                    sh = ff = cap = None
                    if t:
                        try:
                            sh = int(re.sub(r"[^\d]", "", t.group(1)))
                        except ValueError:
                            sh = None
                        ff, cap = int(t.group(2)), float(t.group(3).replace(",", "."))
                    sh = pos_shares.get(tk, sh)
                    if (
                        sh is not None and sh < 100_000
                    ):  # garbled text (e.g. "m9p,0a4n1y,940") -> blank, not a value
                        sh = None
                    secs.setdefault(cur, []).append((stt, tk, sh, ff, cap))
    # de-duplicate (a section header can repeat on continuation pages); keep first occurrence per stt
    clean = {}
    for k, rows in secs.items():
        seen, out = set(), []
        for r in rows:
            if r[0] in seen:
                continue
            seen.add(r[0])
            out.append(r)
        clean[k] = out
    return clean


@dataclass(frozen=True)
class ListSource:
    """One list PDF you hold: its file name, the effective date of the phase it lists, its kind and where it came from."""

    file: str
    effective_date: str
    kind: str
    url: str = ""


class SourceRegistry:
    """Links-only registry of the PDFs behind a membership table. It stores where a file came from, never the file."""

    KINDS = ("pdf", "pdf_en", "pdf_qupdate")

    def __init__(self, sources: Iterable[ListSource]) -> None:
        self.sources = list(sources)
        for s in self.sources:
            if s.kind not in self.KINDS:
                raise ValueError(f"{s.file}: kind must be one of {self.KINDS}, not {s.kind!r}")
        files = [s.file for s in self.sources]
        if len(set(files)) != len(files):
            raise ValueError("duplicate file names in the registry")

    @classmethod
    def from_table(cls, table: pd.DataFrame) -> SourceRegistry:
        """From a table with columns ``file``, ``effective_date``, ``kind`` and (optionally) ``url``."""
        t = table.fillna("")
        return cls(
            ListSource(r.file, str(r.effective_date), r.kind, getattr(r, "url", "")) for r in t.itertuples()
        )

    def __iter__(self):
        return iter(self.sources)

    def __len__(self) -> int:
        return len(self.sources)


class ParseResult(NamedTuple):
    members: (
        pd.DataFrame
    )  # effective_date, ticker, shares, free_float, cap_published, source, confidence, basis
    audit: pd.DataFrame  # one row per section check (and per disagreement / left-out period)
    long: pd.DataFrame  # every accepted section row: effective_date, section, stt, ticker, source


# from vn30-index-effect@f43f3fc src/parse_hose_lists.py (main)
# changes: takes a registry and a folder; computes nothing about hashes or URLs and writes nothing; the off-cycle
# press entry of the source is not part of the parser (apply cited changes with membership.apply_changes)
def parse_lists(
    registry: SourceRegistry, folder: str | Path, sizes: dict[str, int] | None = None
) -> ParseResult:
    """Parse every registered PDF in ``folder`` and apply the acceptance rules in the module docstring."""
    sizes = sizes or SIZE
    audit, out, long = [], [], []
    for src in registry:
        eff, kind, f = src.effective_date, src.kind, src.file
        secs = parse_pdf(Path(folder) / f)
        sets = {}
        for s in ("VN30", "VNMIDCAP", "VN100"):
            rows = secs.get(s, [])
            tk = [r[1] for r in rows]
            ok = len(set(tk)) == sizes[s] and sorted(r[0] for r in rows) == list(range(1, sizes[s] + 1))
            audit.append(
                {
                    "effective_date": eff,
                    "file": f,
                    "section": s,
                    "n_rows": len(rows),
                    "n_unique": len(set(tk)),
                    "count_ok": ok,
                }
            )
            if ok:
                sets[s] = {r[1]: r for r in rows}
                long += [
                    {"effective_date": eff, "section": s, "stt": r[0], "ticker": r[1], "source": kind}
                    for r in rows
                ]
        union = set(sets["VN30"]) | set(sets["VNMIDCAP"]) if "VN30" in sets and "VNMIDCAP" in sets else None
        if "VN100" in sets:
            mem, basis = sets["VN100"], "VN100 section"
            if union is not None and set(mem) != union:
                audit.append(
                    {
                        "effective_date": eff,
                        "file": f,
                        "section": "VN100 vs VN30∪MIDCAP",
                        "n_rows": len(set(mem) ^ union),
                        "n_unique": "",
                        "count_ok": False,
                        "detail": f"only VN100: {sorted(set(mem) - union)}; only union: {sorted(union - set(mem))}",
                    }
                )
        elif union is not None and len(union) == sizes["VN100"]:
            mem, basis = {**sets["VNMIDCAP"], **sets["VN30"]}, "VN30 ∪ VNMidcap"
        else:
            audit.append(
                {
                    "effective_date": eff,
                    "file": f,
                    "section": "VN100 membership",
                    "n_rows": 0,
                    "n_unique": "",
                    "count_ok": False,
                    "detail": "no valid VN100 set; period left out",
                }
            )
            continue
        for tk, (_stt, _, sh, ff, cap) in sorted(mem.items()):
            out.append(
                {
                    "effective_date": eff,
                    "ticker": tk,
                    "shares": sh if sh else "",
                    "free_float": ff if ff is not None else "",
                    "cap_published": cap if cap is not None else "",
                    "source": kind,
                    "confidence": "high" if kind == "pdf" else "medium",
                    "basis": basis,
                }
            )
    df = pd.DataFrame(out)
    if len(df):
        df = df.sort_values(["effective_date", "ticker"]).reset_index(drop=True)
    lg = pd.DataFrame(long)
    if len(lg):
        lg = lg.sort_values(["effective_date", "section", "stt"]).reset_index(drop=True)
    return ParseResult(df, pd.DataFrame(audit), lg)
