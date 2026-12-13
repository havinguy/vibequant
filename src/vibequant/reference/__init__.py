"""Shipped reference data: HOSE trading holidays and daily price-limit bands.

Every row names the public HOSE / SSC / government document it comes from (``source_url`` and
``source_doc``). Years or eras without a qualifying document are absent, not guessed: see
``hose_calendar_coverage.csv`` for the years the holiday table covers.
"""

from __future__ import annotations

from importlib import resources

import pandas as pd

__all__ = ["SOURCE_DOMAINS", "bands", "coverage", "holidays", "vn30_changes", "vn30_membership"]

#: Hosts a shipped ``source_url`` may point to (public HOSE, SSC, government, VSD documents).
SOURCE_DOMAINS = (
    "hsx.vn",
    "www.hsx.vn",
    "staticfile.hsx.vn",
    "forum.hsx.vn",
    "ssc.gov.vn",
    "www.ssc.gov.vn",
    "vsd.vn",
    "www.vsd.vn",
    "vbpl.vn",
    "www.vbpl.vn",
    "chinhphu.vn",
    "www.chinhphu.vn",
    "congbao.chinhphu.vn",
    "congbaocdn.chinhphu.vn",
    "mof.gov.vn",
    "www.mof.gov.vn",
    "static2.vietstock.vn",
    "cmsv5.fiingroup.vn",
    "file.fpts.com.vn",
    "web.archive.org",
)


def _read(name: str, **kw) -> pd.DataFrame:
    with resources.files(__package__).joinpath(name).open("rb") as fh:
        return pd.read_csv(fh, **kw)


def holidays() -> pd.DataFrame:
    """HOSE closures: ``date, type (holiday|closure|compensatory), name, source_url, source_doc, ...``."""
    return _read("hose_holidays.csv", parse_dates=["date"])


def coverage() -> pd.DataFrame:
    """Per-year coverage of the holiday table: ``year, covered (yes|no), notice_ids``."""
    return _read("hose_calendar_coverage.csv", keep_default_na=False)


def bands() -> pd.DataFrame:
    """Price-limit eras: ``exchange, start, end, band_pct, applies_to, source_url, source_doc, ...``."""
    return _read("price_bands.csv", parse_dates=["start", "end"])


def vn30_membership() -> pd.DataFrame:
    """VN30 point-in-time membership: ``effective_date, ticker, shares_index, free_float_pct, source_tier, ...``.

    30 tickers on every date. ``shares_index`` and ``free_float_pct`` (percent, e.g. 85 or 70.8) are filled only where the cited
    HOSE document discloses them; ``source_tier`` is ``hose_pdf``, ``hose_pdf_third_party``, ``hose_notice`` or ``review_rule``.
    """
    return _read("vn30_membership.csv", parse_dates=["effective_date", "source_date"], keep_default_na=True)


def vn30_changes() -> pd.DataFrame:
    """Every add and drop between VN30 snapshots, each citing the HOSE notice that announced it."""
    return _read("vn30_changes.csv", parse_dates=["effective_date", "source_date"])
