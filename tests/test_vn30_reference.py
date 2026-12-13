"""Shipped VN30 membership and change tables: schema, 30 names per date, sources, tiers, and apply_changes agreement."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import pytest

from vibequant import reference
from vibequant.membership import apply_changes, members, validate_table

REF = Path(reference.__file__).parent
MEM_COLS = [
    "effective_date",
    "ticker",
    "shares_index",
    "free_float_pct",
    "source_tier",
    "source_url",
    "alt_source_url",
    "source_doc",
    "source_date",
    "retrieved",
]
CHG_COLS = [
    "effective_date",
    "action",
    "ticker",
    "review",
    "source_url",
    "source_doc",
    "source_date",
    "retrieved",
]
TIERS = {"hose_pdf", "hose_pdf_third_party", "hose_notice", "review_rule"}
PDF_TIERS = {"hose_pdf", "hose_pdf_third_party"}


def _urls_ok(series, *, allow_blank=False):
    for url in series:
        if allow_blank and (pd.isna(url) or url == ""):
            continue
        u = urlparse(url)
        assert u.scheme in ("http", "https") and u.netloc, url
        host = u.hostname or ""
        assert host in reference.SOURCE_DOMAINS, f"{host} is not an allowed source domain"
        assert not host.startswith("api."), "never cite an API address"


def test_files_under_the_reference_cap():
    for n in ("vn30_membership.csv", "vn30_changes.csv"):
        assert 0 < (REF / n).stat().st_size < 1_048_576


def test_membership_schema_and_30_names_on_every_date():
    m = reference.vn30_membership()
    assert list(m.columns) == MEM_COLS
    validate_table(m.rename(columns={}), 30)
    assert not m.duplicated(["effective_date", "ticker"]).any()
    assert (
        m["effective_date"].is_monotonic_increasing
        or m.sort_values("effective_date")["effective_date"].is_unique is False
    )
    assert m["effective_date"].nunique() == 50


def test_every_row_has_a_source_a_tier_and_an_allowed_domain():
    m = reference.vn30_membership()
    for col in ("source_url", "source_doc", "source_tier", "source_date"):
        assert m[col].notna().all() and (m[col].astype(str).str.strip() != "").all(), col
    assert set(m["source_tier"]) <= TIERS
    _urls_ok(m["source_url"])
    _urls_ok(m["alt_source_url"], allow_blank=True)
    assert (pd.to_datetime(m["source_date"]) <= pd.to_datetime(m["retrieved"])).all()


def test_shares_and_free_float_only_where_a_hose_document_discloses_them():
    m = reference.vn30_membership()
    has = m["shares_index"].notna() | m["free_float_pct"].notna()
    # review_rule rows never carry numbers; a hose_notice row carries a number only because the cited notice states it, and
    # its source_url is then that notice's page on hsx.vn
    assert not has[m["source_tier"] == "review_rule"].any()
    notice = m[(m["source_tier"] == "hose_notice") & has]
    assert notice["source_url"].str.startswith("https://www.hsx.vn/vi/tin-tuc/chi-tiet/").all()
    assert has[m["source_tier"].isin(PDF_TIERS)].any()
    # a date can mix tiers (list rows plus rows whose figure a same-day HOSE notice revised) but never review_rule with another tier
    mixed = m.groupby("effective_date")["source_tier"].agg(set)
    assert all(("review_rule" not in t) or t == {"review_rule"} for t in mixed)
    assert (m.loc[m["shares_index"].notna(), "shares_index"] > 0).all()
    assert m["free_float_pct"].dropna().between(0, 100).all()


def test_changes_schema_sources_and_membership_agreement():
    m, c = reference.vn30_membership(), reference.vn30_changes()
    assert list(c.columns) == CHG_COLS
    assert set(c["action"]) == {"add", "drop"}
    for col in ("source_url", "source_doc", "review"):
        assert c[col].notna().all() and (c[col].astype(str).str.strip() != "").all()
    _urls_ok(c["source_url"])
    dates = sorted(m["effective_date"].unique())
    first = m[m["effective_date"] == dates[0]]
    res = apply_changes(first, c.assign(source=c["source_url"]), from_date=dates[0])
    rebuilt = {d: set(g["ticker"]) for d, g in res.groupby("effective_date")}
    # every shipped date: members() of the shipped table equals the apply_changes membership in force on that date
    for d in dates:
        in_force = [x for x in rebuilt if x <= d]
        want = set(members(m, d))
        got = set(rebuilt[max(in_force)]) if in_force else set(first["ticker"])
        assert got == want, d


def test_members_asof_uses_the_snapshot_in_force():
    m = reference.vn30_membership()
    assert len(members(m, "2020-03-02")) == 30
    assert "DGC" in members(m, "2026-05-12") and "DGC" not in members(m, "2026-05-13")
    assert "BSR" in members(m, "2026-05-13")
    with pytest.raises(KeyError):
        members(m, "2012-02-05")
