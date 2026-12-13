"""Shipped reference tables: schema, per-row sources, URL hygiene, weekend rule, era overlaps, loaders."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import pytest

from vibequant import reference
from vibequant.calendar import TradingCalendar, load_holidays
from vibequant.limits import BandTable, MinimumBandError, limit_hit

REF = Path(reference.__file__).parent
HOLIDAY_COLS = ["date", "type", "name", "source_url", "source_doc", "source_date", "retrieved"]
BAND_COLS = [
    "exchange",
    "start",
    "end",
    "band_pct",
    "band_kind",
    "applies_to",
    "last_confirmed",
    "last_confirmed_doc",
    "source_url",
    "source_doc",
    "source_date",
    "retrieved",
]
COVER_COLS = ["year", "covered", "notice_ids"]
HOLIDAY_TYPES = {"holiday", "closure", "compensatory"}
APPLIES_TO = {"normal", "first_day", "resumption", "other"}


def _check_sources(df: pd.DataFrame) -> None:
    for col in ("source_url", "source_doc"):
        assert df[col].notna().all() and (df[col].astype(str).str.strip() != "").all(), col
    for url in df["source_url"]:
        u = urlparse(url)
        assert u.scheme == "https" and u.netloc, url
        host = u.hostname or ""
        assert host in reference.SOURCE_DOMAINS, f"{host} is not an allowed source domain"
        assert not host.startswith("api."), "never cite an API address"
    sd = pd.to_datetime(df["source_date"])
    rt = pd.to_datetime(df["retrieved"])
    assert (sd <= rt).all(), "a document cannot be dated after the day it was retrieved"


def test_files_exist_and_stay_under_the_reference_cap():
    for name in ("hose_holidays.csv", "hose_calendar_coverage.csv", "price_bands.csv"):
        assert 0 < (REF / name).stat().st_size < 1_048_576, name


def test_holiday_table_schema_and_sources():
    h = reference.holidays()
    assert list(h.columns) == HOLIDAY_COLS
    assert len(h) > 0 and not h["date"].duplicated().any()
    assert set(h["type"]) <= HOLIDAY_TYPES
    assert h["name"].notna().all()
    _check_sources(h)


def test_holiday_dates_are_not_weekends_unless_compensatory():
    h = reference.holidays()
    weekend = h["date"].dt.weekday >= 5
    assert (h.loc[weekend, "type"] == "compensatory").all()


def test_holiday_table_passes_load_holidays():
    d = load_holidays(reference.holidays())
    assert len(d) == len(reference.holidays())


def test_coverage_table_schema_and_consistency():
    c = reference.coverage()
    assert list(c.columns) == COVER_COLS
    assert not c["year"].duplicated().any()
    assert set(c["covered"]) <= {"yes", "no"}
    yes = c[c["covered"] == "yes"]
    assert (yes["notice_ids"].str.strip() != "").all()  # a covered year names its notice(s)
    h = reference.holidays()
    for y in yes["year"]:
        assert (h["date"].dt.year == y).any(), f"covered year {y} has no rows"


def test_hose_calendar_builds_for_covered_years():
    cal = TradingCalendar.hose("2024-01-01", "2024-12-31")
    assert cal.is_trading_day("2024-04-26") and not cal.is_trading_day("2024-04-29")
    assert not cal.is_trading_day("2024-02-08") and not cal.is_trading_day("2024-02-14")
    assert cal.is_trading_day("2024-02-15") and not cal.is_trading_day("2024-02-10")  # Saturday
    assert 235 <= len(cal) <= 255
    # a multi-year range of covered years works, and so does a sub-year range
    assert len(TradingCalendar.hose("2018-12-27", "2019-01-04")) == 5  # 12/31 and 1/1 closed


def test_hose_calendar_refuses_a_range_with_an_uncovered_year():
    with pytest.raises(ValueError, match="from_observed_dates"):
        TradingCalendar.hose("2022-03-01", "2022-03-31")
    with pytest.raises(ValueError, match="2021"):
        TradingCalendar.hose("2020-12-01", "2021-01-31")  # 2020 covered, 2021 is not
    with pytest.raises(ValueError):
        TradingCalendar.hose("2024-06-01", "2024-01-01")


def test_price_band_table_schema_sources_and_eras():
    b = reference.bands()
    assert list(b.columns) == BAND_COLS
    assert len(b) > 0
    assert set(b["applies_to"]) <= APPLIES_TO
    assert ((b["band_pct"] > 0) & (b["band_pct"] <= 100)).all()
    assert b["start"].notna().all()
    assert (b["end"].isna() | (b["end"] >= b["start"])).all()
    _check_sources(b)
    # every row says which document last confirmed it is still in force, and when
    lc = pd.to_datetime(b["last_confirmed"])
    assert lc.notna().all() and (lc >= pd.to_datetime(b["source_date"])).all()
    assert (lc <= pd.to_datetime(b["retrieved"])).all()
    assert set(b["band_kind"]) <= {"exact", "minimum"}
    assert (
        b["last_confirmed_doc"].notna().all()
        and (b["last_confirmed_doc"].astype(str).str.strip() != "").all()
    )
    # no overlapping eras per exchange and applies_to (BandTable raises on overlap)
    for ap in set(b["applies_to"]):
        BandTable.shipped(ap)


def test_band_table_loads_and_looks_up():
    t = BandTable.shipped()
    assert float(t.lookup("HOSE", "2020-05-05")[0]) == pytest.approx(0.07)
    assert float(t.lookup("HNX", "2020-05-05")[0]) == pytest.approx(0.10)
    with pytest.raises(KeyError):
        t.lookup("HOSE", "2012-12-31")  # before the first documented era: no guessed band
    fd = BandTable.shipped("first_day")
    assert float(fd.lookup("HOSE", "2021-07-05")[0]) == pytest.approx(0.20)  # exact era
    with pytest.raises(KeyError):
        fd.lookup("HOSE", "2016-09-11")  # before the first read text: no guessed band
    assert float(BandTable.shipped("resumption").lookup("HOSE", "2020-05-05")[0]) == pytest.approx(0.20)
    with pytest.raises(ValueError):
        BandTable.shipped("no-such-regime")


def test_minimum_kind_band_is_not_used_silently():
    fd = BandTable.shipped("first_day")
    for day in ("2016-09-12", "2020-05-05", "2021-07-04"):
        with pytest.raises(MinimumBandError, match="only a minimum"):
            fd.lookup("HOSE", day)
    # the same error comes out of limit_hit, and the user-supplied band path still works
    with pytest.raises(MinimumBandError, match="actual band yourself"):
        limit_hit(10.0, 12.0, "HOSE", "2020-05-05", bands=fd)
    assert bool(limit_hit(10.0, 12.0, band=0.15, kind="simple"))
    # an exact era on either side is unaffected
    assert float(fd.lookup("HOSE", "2021-07-05")[0]) == pytest.approx(0.20)


def test_band_table_band_kind_validation_and_default():
    rows = pd.DataFrame(
        {"exchange": ["X"], "start": ["2020-01-01"], "end": [None], "band": [0.1], "source": ["toy"]}
    )
    assert BandTable(rows).table["band_kind"].tolist() == ["exact"]  # default
    with pytest.raises(ValueError, match="band_kind"):
        BandTable(rows.assign(band_kind="floor"))
    mn = BandTable(rows.assign(band_kind="minimum"))
    with pytest.raises(MinimumBandError):
        mn.lookup("X", "2021-01-01")
