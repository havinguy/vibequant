"""The documentation's numbers and snippets match the shipped tables and the code (docs source only; the site is built separately)."""

import re
from pathlib import Path

from vibequant import reference

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def _blocks(path):
    return re.findall(r"```python\n(.*?)```", path.read_text(encoding="utf-8"), flags=re.DOTALL)


def test_reference_data_page_numbers_match_the_tables():
    t = (DOCS / "reference-data.md").read_text(encoding="utf-8")
    h, c, b = reference.holidays(), reference.coverage(), reference.bands()
    m, ch = reference.vn30_membership(), reference.vn30_changes()
    covered = [int(y) for y, v in zip(c["year"], c["covered"]) if v == "yes"]
    assert f"**{len(h)} closure dates**" in t
    assert (
        f"{(h['type'] == 'holiday').sum()} `holiday` and {(h['type'] == 'compensatory').sum()} `compensatory`"
        in t
    )
    assert f"covered ({len(covered)} years)" in t and ", ".join(map(str, covered)) in t
    assert len(b) == 6 and "Six rows" in t
    assert f"**{m['effective_date'].nunique()} snapshot dates x 30 tickers ({len(m):,} rows)**" in t
    assert (
        f"**{len(ch)} changes** ({(ch['action'] == 'add').sum()} adds, {(ch['action'] == 'drop').sum()} drops)"
        in t
    )
    by_date = m.groupby("effective_date")["source_tier"].agg(lambda s: s.mode().iloc[0])
    by_row = m["source_tier"].value_counts()
    for tier in ("hose_pdf", "hose_notice", "review_rule"):
        assert f"| `{tier}` | {int((by_date == tier).sum())} |" in t
        assert f"{by_row[tier]:,} `{tier}`" in t
    assert (
        f"{int(m['shares_index'].notna().sum()):,} rows and free float on {int(m['free_float_pct'].notna().sum()):,}"
        in t
    )
    for _, r in b.iterrows():  # every band row is in the table of the page
        assert f"| {r['exchange']} | {r['applies_to']} | {r['band_pct']:g}% |" in t


def test_quickstart_and_readme_snippets_run():
    ns = {}
    for path in (DOCS / "quickstart.md", ROOT / "README.md"):
        for block in _blocks(path):
            if "raw" in block:  # needs the reader's own data
                continue
            exec(compile(block, str(path), "exec"), ns)  # noqa: S102
    assert ns["cal"].is_trading_day("2024-04-29") is False


def test_nav_files_exist_and_pages_are_listed():
    nav = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    for page in re.findall(r":\s+([\w/.-]+\.md)\s*$", nav, flags=re.MULTILINE):
        assert (DOCS / page).exists(), page
    assert (ROOT / "DISCLAIMER.md").exists() and (Path(reference.__file__).parent / "NOTICE.md").exists()
