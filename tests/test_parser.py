"""The HOSE list parser, on PDFs written by hand in the test (Helvetica text at fixed positions). Needs the [pdf] extra."""

from pathlib import Path

import pandas as pd
import pytest

from vibequant.membership.parser import ListSource, SourceRegistry, parse_lists, parse_pdf, shares_by_ticker

SIZES = {"VN30": 5, "VNMIDCAP": 3, "VN100": 8}


def make_pdf(pages: list[list[tuple[float, float, str]]]) -> bytes:
    """A minimal PDF: ``pages`` is a list of pages, each a list of ``(x, y, text)`` cells in 9 pt Helvetica."""
    n = len(pages)
    objs: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: (
            "<< /Type /Pages /Kids [" + " ".join(f"{4 + 2 * i} 0 R" for i in range(n)) + f"] /Count {n} >>"
        ).encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, cells in enumerate(pages):
        page_id, cid = 4 + 2 * i, 5 + 2 * i
        objs[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>"
        ).encode()
        body = "".join(
            f"BT /F1 9 Tf {x} {y} Td ({t.replace(chr(92), chr(92) * 2).replace('(', chr(92) + '(').replace(')', chr(92) + ')')}) Tj ET\n"
            for x, y, t in cells
        )
        objs[cid] = f"<< /Length {len(body)} >>\nstream\n{body}endstream".encode()
    out = b"%PDF-1.4\n"
    offsets = {}
    for k in sorted(objs):
        offsets[k] = len(out)
        out += f"{k} 0 obj\n".encode() + objs[k] + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for k in sorted(objs):
        out += f"{offsets[k]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def row(y, stt, tk, name, shares, ff, cap):
    """One table row as separate cells at column positions: the shares column sits far right of the company name."""
    return [
        (30, y, str(stt)),
        (60, y, tk),
        (110, y, name),
        (300, y, shares),
        (400, y, f"{ff}%"),
        (450, y, f"{cap}%"),
    ]


def section(header, y0, rows):
    cells = [(30, y0, header)]
    for i, r in enumerate(rows):
        cells += row(y0 - 14 * (i + 1), i + 1, *r)
    return cells


VN30_ROWS = [
    ("AAA", "Alpha Corp", "1,000,000", 50, "5.00"),
    ("BBB", "Beta Bank", "2,500,000", 100, "9,50"),
    (
        "CCC",
        "Lilama 18",
        "9.388.682",
        40,
        "3.10",
    ),  # the name ends in a number: only positions tell it from the shares
    ("DDD", "Delta Holdings", "800,000", 35, "2.00"),
    ("EEE", "Echo Energy", "1,200,000", 80, "4.40"),
]
MID_ROWS = [
    ("FFF", "Foxtrot", "700,000", 60, "1.10"),
    ("GGG", "Golf", "600,000", 70, "1.20"),
    ("HHH", "Hotel", "99,000", 90, "0.30"),  # garbled / implausibly small shares -> blank, row kept
]


def list_pdf(vn30=VN30_ROWS, mid=MID_ROWS):
    cells = section("LIST OF CONSTITUENTS OF VN30", 740, vn30)
    y = 740 - 14 * (len(vn30) + 1)
    cells += [
        (30, y, "(1) Free float ratio is rounded to the nearest 5%; see the HOSE notice")
    ]  # a footnote row
    cells += [(30, y - 14, "RESERVE LIST")]
    cells += row(y - 28, 6, "ZZZ", "Reserve Zulu", "500,000", 40, "3.00")  # reserve rows must not be parsed
    cells += section("LIST OF CONSTITUENTS OF VNMIDCAP", y - 70, mid)
    return make_pdf([cells])


@pytest.fixture
def pdf_path(tmp_path):
    p = tmp_path / "list.pdf"
    p.write_bytes(list_pdf())
    return p


def test_parse_pdf_reads_sections_stops_at_the_reserve_list_and_ignores_the_footnote(pdf_path):
    secs = parse_pdf(pdf_path)
    assert set(secs) == {"VN30", "VNMIDCAP"}
    assert [r[1] for r in secs["VN30"]] == [
        "AAA",
        "BBB",
        "CCC",
        "DDD",
        "EEE",
    ]  # no ZZZ: it is in the reserve list
    assert [r[0] for r in secs["VN30"]] == [1, 2, 3, 4, 5]
    assert secs["VN30"][0] == (1, "AAA", 1_000_000, 50, 5.0)
    assert secs["VN30"][1] == (2, "BBB", 2_500_000, 100, 9.5)  # decimal comma
    assert [r[1] for r in secs["VNMIDCAP"]] == [
        "FFF",
        "GGG",
        "HHH",
    ]  # the reserve flag was reset by the next section header


def test_a_company_name_ending_in_a_number_is_not_absorbed_into_the_shares(pdf_path):
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        pos = shares_by_ticker(pdf.pages[0])
    assert pos["CCC"] == 9_388_682  # not 189388682
    assert (
        pos["AAA"] == 1_000_000 and "ZZZ" in pos
    )  # positions see every row, reserve or not: the section logic drops it
    assert parse_pdf(pdf_path)["VN30"][2][2] == 9_388_682


def test_garbled_small_share_counts_are_blanked_but_the_row_is_kept(pdf_path):
    hhh = parse_pdf(pdf_path)["VNMIDCAP"][2]
    assert hhh[1] == "HHH" and hhh[2] is None and hhh[3] == 90


def test_a_section_header_repeated_on_a_continuation_page_does_not_duplicate_rows(tmp_path):
    p1 = section("LIST OF CONSTITUENTS OF VN30", 740, VN30_ROWS[:3])
    p2 = section("LIST OF CONSTITUENTS OF VN30", 740, VN30_ROWS[:3]) + row(
        700 - 42, 4, "DDD", "Delta Holdings", "800,000", 35, "2.00"
    )
    f = tmp_path / "two.pdf"
    f.write_bytes(make_pdf([p1, p2]))
    assert [r[0] for r in parse_pdf(f)["VN30"]] == [1, 2, 3, 4]  # first occurrence of each rank wins


def registry(*items):
    return SourceRegistry(ListSource(*i) for i in items)


def test_parse_lists_applies_the_count_rule_and_builds_vn100_from_vn30_plus_midcap(tmp_path):
    (tmp_path / "good.pdf").write_bytes(list_pdf())
    (tmp_path / "short.pdf").write_bytes(list_pdf(vn30=VN30_ROWS[:4]))  # 4 names where 5 are required
    reg = registry(
        ("good.pdf", "2024-02-05", "pdf", "https://example.invalid/good"),
        ("short.pdf", "2024-08-05", "pdf", "https://example.invalid/short"),
    )
    res = parse_lists(reg, tmp_path, SIZES)
    m = res.members
    assert sorted(m.effective_date.unique()) == ["2024-02-05"]  # the short period is left out, not patched
    assert (
        len(m) == 8
        and set(m.basis) == {"VN30 ∪ VNMidcap"}
        and set(m.confidence) == {"high"}
        and set(m.source) == {"pdf"}
    )
    assert m.set_index("ticker").loc["CCC", "shares"] == 9_388_682
    assert m.set_index("ticker").loc["HHH", "shares"] == ""  # blank, not a made-up value
    a = res.audit
    assert not a[
        (a.file == "short.pdf") & (a.section == "VN30")
    ].count_ok.item()  # 4 names where 5 are required
    assert "no valid VN100 set; period left out" in a.detail.dropna().tolist()
    # every accepted section is kept in the long table, including the mid-cap section of the period left out of the members
    assert set(res.long.section) == {"VN30", "VNMIDCAP"} and len(res.long) == 5 + 3 + 3


def test_parse_lists_prefers_a_vn100_section_and_reports_a_disagreement(tmp_path):
    names = [("AAA", "a", "1,000,000", 50, "1.00")] + VN30_ROWS[1:] + MID_ROWS
    cells = section("LIST OF CONSTITUENTS OF VN30", 740, VN30_ROWS)
    cells += section("LIST OF CONSTITUENTS OF VNMIDCAP", 600, MID_ROWS)
    vn100 = [(t, n, s, f, c) for (t, n, s, f, c) in names[:7]] + [
        ("ZZY", "other", "700,000", 50, "1.00")
    ]  # swaps HHH for ZZY
    cells += section("LIST OF CONSTITUENTS OF VN100", 440, vn100)
    (tmp_path / "x.pdf").write_bytes(make_pdf([cells]))
    res = parse_lists(registry(("x.pdf", "2024-02-05", "pdf_en", "")), tmp_path, SIZES)
    assert set(res.members.basis) == {"VN100 section"} and set(res.members.confidence) == {"medium"}
    assert "ZZY" in set(res.members.ticker) and "HHH" not in set(res.members.ticker)
    dis = res.audit[res.audit.section == "VN100 vs VN30∪MIDCAP"]
    assert len(dis) == 1 and "only VN100: ['ZZY']" in dis.detail.item()  # reported, never silently resolved


def test_source_registry_holds_links_only_and_validates(tmp_path):
    reg = SourceRegistry.from_table(
        pd.DataFrame(
            {
                "file": ["a.pdf"],
                "effective_date": ["2024-02-05"],
                "kind": ["pdf"],
                "url": ["https://example.invalid/a"],
            }
        )
    )
    assert len(reg) == 1 and next(iter(reg)).url == "https://example.invalid/a"
    assert not hasattr(reg, "download") and not any(Path(tmp_path).iterdir())  # nothing is fetched or stored
    with pytest.raises(ValueError, match="kind"):
        registry(("a.pdf", "2024-02-05", "scan", ""))
    with pytest.raises(ValueError, match="duplicate"):
        registry(("a.pdf", "2024-02-05", "pdf", ""), ("a.pdf", "2024-08-05", "pdf", ""))
