"""Overnight / intraday return decomposition, night classification, filters and leg statistics.

Input is a daily OHLC frame you supply (columns ``date``, ``open``, ``close``; ``open_suspicious``
optional). Nothing is read from disk and no data ships with the library.

Conventions
-----------
* ``r_overnight = ln(open_T) - ln(close_{T-1})``, ``r_intraday = ln(close_T) - ln(open_T)``,
  ``r_cc`` their sum. Returns are log returns.
* The previous date, previous close and gap length are taken from the *raw* series, before any row
  is dropped. A night is assigned to the date of its open.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

from vibequant.limits import limit_hit_return

__all__ = [
    "NIGHT_KINDS",
    "TRADING_DAYS",
    "classify_nights",
    "decompose",
    "drop_limit_gaps",
    "drop_suspicious_open",
    "exclude_years",
    "leg_stats",
    "leg_summary",
    "limit_size_gap",
    "one_day_only",
]

TRADING_DAYS = 252
NIGHT_KINDS = ("one_day", "weekend", "holiday", "other")


# from overnight-effect@2d6d993 src/level_a.py
# changes: previous date / close / gap days are added here, taken from the raw series before the first
# row is dropped (the first-night fix in overnight-effect@2d6d993 src/futures_basis_decomp.py index_nights)
def decompose(df: pd.DataFrame) -> pd.DataFrame:
    """Log legs per night, with the previous session taken from the raw series.

    Adds ``prev_date``, ``prev_close`` and ``gap_days`` (calendar days since the previous row) to the
    input columns, then ``r_overnight``, ``r_intraday`` and ``r_cc``. The first raw row has no
    previous close, so it is dropped; the second raw row is kept *with* its previous date and
    close. Taking them after the drop instead leaves that second night without a previous date.
    """
    d = df.sort_values("date").reset_index(drop=True).copy()
    d["prev_date"] = d["date"].shift(1)
    d["prev_close"] = d["close"].shift(1)
    d["gap_days"] = (d["date"] - d["prev_date"]).dt.days
    d["r_overnight"] = np.log(d["open"]) - np.log(d["close"].shift(1))
    d["r_intraday"] = np.log(d["close"]) - np.log(d["open"])
    d["r_cc"] = np.log(d["close"]) - np.log(d["close"].shift(1))
    return d.dropna(subset=["r_overnight"]).reset_index(drop=True)


# rewritten from the logic in overnight-effect@2d6d993 src/level_c_futures.py (build) and
# src/futures_basis_decomp.py (futures_nights); one function in place of the copies, not a text copy
def classify_nights(
    prev_date,
    date,
    *,
    holidays: Iterable | None = None,
) -> pd.Series:
    """Label each night: ``one_day``, ``weekend``, ``holiday`` or ``other``.

    ``prev_date`` and ``date`` are aligned date series (the night runs from the previous session's
    close to this session's open, and is labelled by ``date``).

    * ``one_day``: 1 calendar day apart.
    * ``weekend``: Friday to the Monday 3 days later.
    * ``holiday``: any longer gap. Without a holiday table this is only a label for "longer than a
      weekend", so a data hole looks like a holiday too.
    * ``other``: no previous date, or a previous date on or after this one.

    Pass ``holidays`` (dates you have sourced) to tell holidays from data holes: a longer gap that
    contains no weekday holiday is then labelled ``other``.
    """
    pdt = pd.Series(pd.to_datetime(prev_date)).reset_index(drop=True)
    dt_ = pd.Series(pd.to_datetime(date)).reset_index(drop=True)
    gap = (dt_ - pdt).dt.days
    out = pd.Series("other", index=dt_.index, dtype=object)
    out[gap == 1] = "one_day"
    out[(gap == 3) & (pdt.dt.weekday == 4)] = "weekend"
    longer = (gap > 1) & ~((gap == 3) & (pdt.dt.weekday == 4))
    out[longer] = "holiday"
    if holidays is not None:
        hol = pd.DatetimeIndex(pd.to_datetime(list(holidays))).normalize()
        hol = hol[hol.weekday < 5]
        for i in np.flatnonzero(longer.to_numpy()):
            lo, hi = pdt.iloc[i], dt_.iloc[i]
            if not ((hol > lo) & (hol < hi)).any():
                out.iloc[i] = "other"
    if isinstance(date, pd.Series):
        out.index = date.index
    return out


# ------------------------------------------------------------------ filter helpers
# from overnight-effect@2d6d993 src/level_a.py
# (the --exclude-suspicious branch of main, as a function)
def drop_suspicious_open(d: pd.DataFrame, flag: str = "open_suspicious") -> pd.DataFrame:
    """Drop nights whose open is flagged (open equal to the previous close; see ``integrity.flag_suspicious``)."""
    if flag not in d:
        raise KeyError(f"no {flag!r} column: compute it with vibequant.integrity.flag_suspicious first")
    return d[~d[flag].fillna(False).astype(bool)].reset_index(drop=True)


# from overnight-effect@2d6d993 src/level_a.py
# (the --exclude-years branch of main, as a function)
def exclude_years(d: pd.DataFrame, years: Iterable[int], date_col: str = "date") -> pd.DataFrame:
    """Drop whole calendar years (by the night's date)."""
    return d[~d[date_col].dt.year.isin(list(years))].reset_index(drop=True)


# from overnight-effect@2d6d993 src/level_b.py
# (the large_overnight_gap flag in ticker_row; now takes legs, band and tolerance)
def limit_size_gap(
    d: pd.DataFrame,
    band: float = 0.07,
    *,
    legs: tuple[str, ...] = ("r_overnight",),
    tolerance: float = 0.0,
    inclusive: bool = False,
) -> pd.Series:
    """True where any of ``legs`` has a move of limit size (|log return| > ``band``, by default).

    Defaults reproduce the "large overnight gap" flag (overnight leg, strict ``>`` 7%). Pass
    ``legs=("r_overnight", "r_intraday")`` for the symmetric rule that drops a night when either
    leg is limit-sized. It is a flag, not proof that the day hit a limit.

    The flag, and any count taken from it (``.sum()``), is computed on the frame it receives. Filter
    order is therefore the caller's choice and it changes counts: ``limit_size_gap(d).sum()`` before
    ``exclude_years`` counts the excluded years' gaps too, after it does not. State the order you use.
    """
    hit = pd.Series(False, index=d.index)
    for leg in legs:
        hit |= pd.Series(
            limit_hit_return(d[leg], band, tolerance=tolerance, inclusive=inclusive), index=d.index
        )
    return hit


def drop_limit_gaps(d: pd.DataFrame, band: float = 0.07, **kw) -> pd.DataFrame:
    """Drop the nights ``limit_size_gap`` flags (same arguments)."""
    return d[~limit_size_gap(d, band, **kw)].reset_index(drop=True)


# from overnight-effect@2d6d993 src/level_b_rebuild.py
# (the gap == 1 mask in panels, as a function; gap taken before the first row is dropped)
def one_day_only(d: pd.DataFrame) -> pd.DataFrame:
    """Keep nights that follow the previous session by exactly 1 calendar day (``decompose`` output)."""
    return d[d["gap_days"] == 1].reset_index(drop=True)


# ------------------------------------------------------------------ statistics
# from overnight-effect@2d6d993 src/level_a.py
def leg_stats(r: pd.Series, trading_days: int = TRADING_DAYS) -> dict:
    """n, mean, sd, Sharpe, iid t, annualised mean, cumulative log return and hit rate of one leg.

    The t statistic assumes independent daily returns (no Newey-West correction).
    """
    n = int(r.count())
    mean, sd = r.mean(), r.std(ddof=1)
    return {
        "n": n,
        "mean_daily_%": mean * 100,
        "sd_daily_%": sd * 100,
        "sharpe_like_daily": mean / sd,
        "sharpe_ann": mean / sd * np.sqrt(trading_days),
        "t_stat": mean / (sd / np.sqrt(n)),
        "ann_mean_%": mean * trading_days * 100,
        "cum_log_%": r.sum() * 100,
        "hit_rate_%": float((r > 0).mean() * 100),
    }


# from overnight-effect@2d6d993 src/level_a.py
# (summarize; renamed leg_summary)
def leg_summary(d: pd.DataFrame, symbol: str, sample: str, trading_days: int = TRADING_DAYS) -> pd.DataFrame:
    """One row per leg (overnight, intraday, cc) of ``leg_stats`` for a decomposed frame."""
    rows = []
    for leg in ("r_overnight", "r_intraday", "r_cc"):
        rows.append(
            {
                "symbol": symbol,
                "sample": sample,
                "leg": leg.removeprefix("r_"),
                **leg_stats(d[leg], trading_days),
            }
        )
    return pd.DataFrame(rows)
