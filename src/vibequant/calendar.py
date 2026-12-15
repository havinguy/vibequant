"""Trading-day arithmetic over a calendar you supply.

A ``TradingCalendar`` is built from the trading dates you observed in your own data (``from_observed_dates``),
from a holiday table (``from_holidays``) whose rows must each carry a ``source`` naming the public document they
come from, or from the HOSE holiday table that ships with the package (``TradingCalendar.hose``) for the years it
covers. For other years or exchanges, bring your own.

Terms used below:

* *trading calendar*: the sorted dates on which the exchange traded.
* *calendar gap*: ``(later - earlier).days``.
* *trading gap*: the number of trading days strictly between two dates (0 for consecutive sessions).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

__all__ = ["TradingCalendar", "load_holidays", "nth_weekday"]


def _ts(d) -> pd.Timestamp:
    t = pd.Timestamp(d)
    if t.tzinfo is not None:
        t = t.tz_localize(None)
    return t.normalize()


# from vn30-index-effect@f43f3fc src/build_announcement_dates.py
def nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """Date of the n-th ``weekday`` (Monday = 0) in a month; n counts from 1."""
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def load_holidays(table: pd.DataFrame | str | Path) -> pd.DatetimeIndex:
    """Validate a holiday table and return its dates.

    The table needs a ``date`` column and either a ``source`` column or both ``source_url`` and
    ``source_doc`` (the layout of the shipped HOSE table). A row with no source is rejected, not
    skipped: a holiday without a traceable public document is not a fact this library will carry.
    """
    df = pd.read_csv(table) if isinstance(table, (str, Path)) else table
    if "date" not in df.columns:
        raise ValueError("holiday table is missing column(s): ['date']")
    if {"source_url", "source_doc"} <= set(df.columns) and "source" not in df.columns:
        source_cols = ["source_url", "source_doc"]
    elif "source" in df.columns:
        source_cols = ["source"]
    else:
        raise ValueError("holiday table is missing column(s): ['source'] (or source_url and source_doc)")
    if df["date"].isna().any():
        raise ValueError("holiday table has rows with an empty date")
    for c in source_cols:
        src = df[c]
        if src.isna().any() or (src.astype(str).str.strip() == "").any():
            raise ValueError("every holiday row needs a non-empty source (the public document it comes from)")
    dates = pd.DatetimeIndex(pd.to_datetime(df["date"])).normalize()
    if dates.has_duplicates:
        raise ValueError("holiday table has duplicate dates")
    return dates.sort_values()


# rewritten from the logic in vn30-index-effect@f43f3fc src/build_pre2018_membership.py (next_td, prev_td) and
# overnight-effect@2d6d993 src/futures_roll_gap_repair.py (calendar); linear scans replaced by searchsorted
class TradingCalendar:
    """Sorted trading dates with next/previous lookups and gap lengths."""

    def __init__(self, trading_days: Iterable) -> None:
        idx = pd.DatetimeIndex([_ts(d) for d in trading_days]).unique().sort_values()
        if len(idx) == 0:
            raise ValueError("a TradingCalendar needs at least one trading day")
        self._days = idx

    # ------------------------------------------------------------------ constructors
    @classmethod
    def from_observed_dates(cls, dates: Iterable) -> TradingCalendar:
        """Calendar of the dates on which your own series has a bar (duplicates collapsed).

        A date that is missing from every series you pass is treated as a non-trading day, so a
        data gap looks like a holiday. Use ``from_holidays`` when you have the table.
        """
        return cls(dates)

    @classmethod
    def from_holidays(
        cls, holidays: pd.DataFrame | str | Path | Iterable, start, end, *, weekend: tuple[int, ...] = (5, 6)
    ) -> TradingCalendar:
        """Every weekday from ``start`` to ``end`` (inclusive) that is not in the holiday table.

        ``holidays`` is a table with ``date`` and ``source`` columns (see ``load_holidays``), a CSV
        path to one, or a plain iterable of dates (for tests and for dates you have vetted yourself).
        """
        if isinstance(holidays, (pd.DataFrame, str, Path)):
            hol = load_holidays(holidays)
        else:
            hol = pd.DatetimeIndex([_ts(d) for d in holidays])
        days = pd.date_range(_ts(start), _ts(end), freq="D")
        days = days[~days.weekday.isin(weekend)]
        return cls(days[~days.isin(hol)])

    @classmethod
    def hose(cls, start, end) -> TradingCalendar:
        """HOSE trading days from ``start`` to ``end`` (inclusive), from the shipped holiday table.

        Weekdays minus the closures in ``vibequant.reference.holidays()``. Coverage is per year: a
        year is covered only when its annual HOSE holiday notice was found (see
        ``vibequant.reference.coverage()``). A range that touches an uncovered year raises
        ``ValueError`` instead of guessing; use ``from_observed_dates`` or ``from_holidays`` with a table
        you supply for those years.
        """
        from vibequant import reference

        s, e = _ts(start), _ts(end)
        if e < s:
            raise ValueError("end is before start")
        cov = reference.coverage()
        covered = {int(y) for y, c in zip(cov["year"], cov["covered"]) if c == "yes"}
        wanted = set(range(s.year, e.year + 1))
        missing = sorted(wanted - covered)
        if missing:
            raise ValueError(
                f"the shipped HOSE holiday table does not cover year(s) {missing} (covered: "
                f"{sorted(covered)}); use TradingCalendar.from_observed_dates(...) or "
                "TradingCalendar.from_holidays(your_table, start, end) for those years"
            )
        return cls.from_holidays(reference.holidays(), s, e)

    # ------------------------------------------------------------------ basics
    @property
    def days(self) -> pd.DatetimeIndex:
        return self._days

    def __len__(self) -> int:
        return len(self._days)

    def __contains__(self, d) -> bool:
        return self.is_trading_day(d)

    def is_trading_day(self, d) -> bool:
        t = _ts(d)
        i = int(self._days.searchsorted(t))
        return i < len(self._days) and self._days[i] == t

    # ------------------------------------------------------------------ next / prev
    def next(self, d, n: int = 1) -> pd.Timestamp:
        """The n-th trading day strictly after ``d`` (``d`` itself need not be a trading day)."""
        if n < 1:
            raise ValueError("n must be >= 1")
        i = int(self._days.searchsorted(_ts(d), side="right")) + n - 1
        if i >= len(self._days):
            raise IndexError(
                f"no trading day {n} step(s) after {_ts(d).date()}: calendar ends {self._days[-1].date()}"
            )
        return self._days[i]

    def prev(self, d, n: int = 1) -> pd.Timestamp:
        """The n-th trading day strictly before ``d``."""
        if n < 1:
            raise ValueError("n must be >= 1")
        i = int(self._days.searchsorted(_ts(d), side="left")) - n
        if i < 0:
            raise IndexError(
                f"no trading day {n} step(s) before {_ts(d).date()}: calendar starts {self._days[0].date()}"
            )
        return self._days[i]

    # ------------------------------------------------------------------ gaps
    @staticmethod
    def calendar_gap(earlier, later) -> int:
        """Calendar days from ``earlier`` to ``later``."""
        return int((_ts(later) - _ts(earlier)).days)

    def trading_gap(self, earlier, later) -> int:
        """Trading days strictly between ``earlier`` and ``later``.

        0 for two consecutive sessions, 1 when one session was skipped, and so on. It is defined for
        any two dates, trading days or not, and only counts days in the calendar.
        """
        a, b = _ts(earlier), _ts(later)
        return int(self._days.searchsorted(b, side="left") - self._days.searchsorted(a, side="right"))
