"""Shipped reference data: HOSE trading holidays and daily price-limit bands.

Every row names the public HOSE / SSC / government document it comes from (``source_url`` and
``source_doc``). Years or eras without a qualifying document are absent, not guessed: see
``hose_calendar_coverage.csv`` for the years the holiday table covers.
"""

from __future__ import annotations

from importlib import resources

import pandas as pd

__all__ = ["SOURCE_DOMAINS", "bands", "coverage", "holidays"]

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
