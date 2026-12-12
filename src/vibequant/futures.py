"""VN30 futures calendar and series helpers: expiry and roll days, contract codes, front-month stitching,
roll-gap repair and gross roll-fixed overnight returns.

Every function takes frames and parameters and returns new frames. Nothing is read from or written to disk,
no data ships, and no cost model or backtest lives here (those are non-goals).

Contract conventions used throughout
------------------------------------
* A monthly contract expires on the third Thursday of its month, or on the last trading day before it when that
  Thursday is a holiday. The *roll day* is the next trading day after the expiry.
* The front-month contract on date ``t`` is the one with the smallest expiry that is on or after ``t``.
* A night is assigned to the date of the open that ends it (see ``vibequant.returns``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

import numpy as np
import pandas as pd

from vibequant.integrity import FLAG_TOL, flag_suspicious
from vibequant.returns import classify_nights

__all__ = [
    "PRICE_TOL",
    "RepairError",
    "expiry_of",
    "front_match",
    "krx_code",
    "missing_post_expiry_days",
    "night_returns",
    "repair",
    "roll_days",
    "stitch",
]

PRICE_TOL = 0.051  # price match tolerance in index points (the tick is 0.1)

_MCODE = {**{m: str(m) for m in range(1, 10)}, 10: "A", 11: "B", 12: "C"}
_YCODE = {2026: "G", 2027: "H"}


class RepairError(RuntimeError):
    """The front-month series does not validate against the series being repaired."""


# from overnight-effect@2d6d993 src/forward_bar_audit.py
# (one copy: src/futures_roll_gap_repair.py has an identical expiry_of)
def expiry_of(y, m, cal):
    """Expiry of the (year ``y``, month ``m``) contract: its third Thursday, or the last trading day before it.

    ``cal`` is a ``DatetimeIndex`` of trading days (a data hole looks like a holiday, as everywhere here).
    """
    s0 = pd.Timestamp(y, m, 1)
    th = pd.date_range(s0, s0 + pd.offsets.MonthEnd(0), freq="W-THU")[2]
    return th if th in cal else cal[cal <= th].max()


# from overnight-effect@2d6d993 src/level_c_futures.py
def roll_days(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Roll days over a series of trading dates: the first date after each expiry.

    Expiry = the last date on or before the third Thursday of each month. Months whose third Thursday falls
    outside ``dates`` are skipped, and so is an expiry with no later date.

    **Pass a complete trading calendar, not the bars of one series.** The roll day is the next date *in* ``dates``
    after the expiry, so if the series lacks the post-expiry day its roll is booked on the following date: in the
    study this came from, 14 of 111 roll days were booked one trading day late on a front-month file that was missing
    the post-expiry bar (the 14 months from Nov 2022 to Dec 2023). A calendar of exchange trading days gives the true roll days.
    """
    out = []
    for y in range(dates[0].year, dates[-1].year + 1):
        for m in range(1, 13):
            first = pd.Timestamp(y, m, 1)
            thursdays = [
                first + pd.Timedelta(i, unit="D")
                for i in range(31)
                if (first + pd.Timedelta(i, unit="D")).month == m and (first + pd.Timedelta(i, unit="D")).weekday() == 3
            ]
            th = thursdays[2]
            if th < dates[0] or th > dates[-1]:
                continue
            expiry = dates[dates <= th].max()
            nxt = dates[dates > expiry]
            if len(nxt):
                out.append(nxt[0])
    return pd.DatetimeIndex(out)


# from overnight-effect@2d6d993 src/forward_bar_audit.py (krx)
# changes: the year code table is checked, not indexed blindly; outside 2026-2027 it raises with a clear message
def krx_code(y: int, m: int) -> str:
    """KRX-style contract code ``41I1{year}{month}000`` (year G = 2026, H = 2027; month 1-9, A, B, C).

    Only the codes seen in the source studies are known. Other years raise ``ValueError`` rather than guess:
    extend ``_YCODE`` only from a cited KRX/HNX code scheme.
    """
    if y not in _YCODE:
        raise ValueError(
            f"no KRX year code known for {y}: only {sorted(_YCODE)} are covered (extend from a cited KRX/HNX scheme)"
        )
    if m not in _MCODE:
        raise ValueError(f"month must be 1-12, not {m!r}")
    return f"41I1{_YCODE[y]}{_MCODE[m]}000"


# from overnight-effect@2d6d993 src/forward_bar_audit.py (stitch)
# changes: contracts, month list and naming are parameters (no module globals, no krx dependency); also covers
# src/futures_roll_gap_repair.py contract_front_series, which is the same rule with another naming
def stitch(
    contracts: dict[tuple[int, int], pd.DataFrame],
    cal: pd.DatetimeIndex,
    lo=None,
    hi=None,
    *,
    months: Iterable[tuple[int, int]] | None = None,
    label: Callable[[tuple[int, int]], str] | None = None,
) -> pd.DataFrame:
    """Front-month bars stitched from per-contract series.

    ``contracts`` maps ``(year, month)`` to a date-indexed OHLCV frame. On each date of ``cal`` in
    ``[lo, hi]`` the front contract is the one with the smallest expiry on or after that date, over ``months``
    (default: the contracts given; pass the full month list to make the rule independent of which files exist).
    A date on which the front contract has no bar is skipped, never filled. ``label`` names the contract in
    the ``contract`` column (default ``"YYYY-MM"``).
    """
    label = label or (lambda ym: f"{ym[0]}-{ym[1]:02d}")
    keys = list(months) if months is not None else list(contracts)
    exps = {k: expiry_of(k[0], k[1], cal) for k in keys}
    lo = cal[0] if lo is None else pd.Timestamp(lo)
    hi = cal[-1] if hi is None else pd.Timestamp(hi)
    rows = []
    for t in cal[(cal >= lo) & (cal <= hi)]:
        ym = min((k for k, e in exps.items() if e >= t), key=lambda k: exps[k], default=None)
        d = contracts.get(ym)
        if d is None or t not in d.index:
            continue
        r = d.loc[t]
        rows.append(
            {
                "date": t,
                "contract": label(ym),
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": r.volume,
            }
        )
    if not rows:
        return pd.DataFrame(columns=["contract", "open", "high", "low", "close", "volume"])
    return pd.DataFrame(rows).set_index("date")


# from overnight-effect@2d6d993 src/futures_roll_gap_repair.py (step0)
# changes: takes frames and a calendar instead of reading the futures files; returns the table only
def missing_post_expiry_days(
    f1: pd.DataFrame, cal: pd.DatetimeIndex, f2: pd.DataFrame | None = None
) -> pd.DataFrame:
    """For each month inside ``f1``'s date range: the expiry, the first calendar day after it, and whether ``f1`` (and ``f2``) have a bar on it.

    Months whose post-expiry day lies beyond ``f1``'s last date are left out.
    """
    lo, hi = f1.index.min(), f1.index.max()
    rows = []
    for m in pd.period_range(lo, hi, freq="M"):
        e = expiry_of(m.year, m.month, cal)
        n = cal[cal > e]
        if len(n) == 0 or n[0] > hi:
            continue
        rows.append(
            {
                "month": str(m),
                "expiry": e,
                "post_expiry_day": n[0],
                "in_f1": n[0] in f1.index,
                "f2_has_bar": (n[0] in f2.index) if f2 is not None else False,
            }
        )
    return pd.DataFrame(rows)


# from overnight-effect@2d6d993 src/futures_roll_gap_repair.py (match_table, the 'all overlap' subset)
def front_match(front: pd.DataFrame, ref: pd.DataFrame, tol: float = PRICE_TOL) -> dict[str, Any]:
    """How well a stitched front-month series matches a reference series on the dates both have.

    Returns ``n`` and the share of dates whose open, high, low and close agree within ``tol`` index points, plus
    the share with identical and within-1% volume. NaN shares when there is no overlap.
    """
    k = front.join(ref[["open", "high", "low", "close", "volume"]].add_suffix("_v"), how="inner")
    out: dict[str, Any] = {"n": len(k)}
    for c in ("open", "high", "low", "close"):
        out[f"{c}_match"] = float(np.isclose(k[c], k[c + "_v"], atol=tol).mean()) if len(k) else np.nan
    out["volume_exact"] = float((k.volume == k.volume_v).mean()) if len(k) else np.nan
    out["volume_within_1pct"] = float((abs(k.volume / k.volume_v - 1) < 0.01).mean()) if len(k) else np.nan
    return out


# from overnight-effect@2d6d993 src/futures_roll_gap_repair.py (repair)
# changes: pure (frames in, frames out, nothing written); the gate "close match >= 99%" is computed here instead of
# passed in; the wording of the source column is a parameter (the original named the data vendor)
def repair(
    f1: pd.DataFrame,
    front: pd.DataFrame,
    cal: pd.DatetimeIndex,
    f2: pd.DataFrame | None = None,
    *,
    min_close_match: float = 0.99,
    tol: float = PRICE_TOL,
    flag_tol: float = FLAG_TOL,
    original_label: str = "original",
    source_label: Callable[[pd.Timestamp, str, bool | None], str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Insert the missing post-expiry bars of a front-month series from a stitched contract series.

    ``f1`` is the front-month frame to repair (date-indexed ``open high low close volume``, optionally
    ``open_suspicious``); ``front`` is the stitched front month from ``stitch``; ``cal`` is the trading calendar;
    ``f2`` (optional) is the second-month series, used only to cross-check an inserted bar.

    The repair is refused (``RepairError``) unless ``front`` matches ``f1`` on at least ``min_close_match`` of their
    common dates (close within ``tol``). Only post-expiry days that ``f1`` lacks and ``front`` has are inserted;
    nothing is interpolated. ``open_suspicious`` is recomputed over the repaired series.

    ``source_label(date, contract, f2_identical)`` builds the ``source`` text of an inserted row (``f2_identical`` is
    None when there is no ``f2`` bar). Returns ``(repaired, inserted)``, both date-indexed; ``repaired`` has
    ``open high low close volume open_suspicious source`` and ``inserted`` has the same columns for the new rows only.
    """
    m = front_match(front, f1, tol)
    if not m["n"] or not m["close_match"] >= min_close_match:
        raise RepairError(
            f"front-month series matches the series to repair on {m['close_match']:.4f} of {m['n']} common dates "
            f"(need >= {min_close_match})"
        )
    gaps = missing_post_expiry_days(f1, cal, f2)
    gaps = gaps[~gaps.in_f1 & gaps.post_expiry_day.isin(front.index)]
    ohlcv = ["open", "high", "low", "close", "volume"]
    ins = []
    for _, g in gaps.iterrows():
        t = g.post_expiry_day
        r = front.loc[t]
        same = None
        if f2 is not None and t in f2.index:
            same = bool(all(np.isclose(r[c], f2.loc[t, c]) for c in ohlcv))
        src = (
            source_label(t, r.contract, same)
            if source_label
            else f"contract {r.contract} (1D)"
            + ("; cross-check F2M identical OHLCV" if same else "; no cross-check (no F2M bar)")
        )
        ins.append(
            {
                "date": t,
                "open": r.open,
                "high": r.high,
                "low": r.low,
                "close": r.close,
                "volume": int(r.volume),
                "source": src,
            }
        )
    base = f1.rename_axis("date").reset_index().drop(columns="open_suspicious", errors="ignore")
    base["source"] = original_label
    parts = [base] + ([pd.DataFrame(ins)] if ins else [])
    rep = pd.concat(parts, ignore_index=True).sort_values("date").reset_index(drop=True)
    rep = flag_suspicious(rep, tol=flag_tol)
    cols = ["date", "open", "high", "low", "close", "volume", "open_suspicious", "source"]
    rep = rep[cols].set_index("date")
    inserted = rep.loc[[d["date"] for d in ins]] if ins else rep.iloc[0:0]
    return rep, inserted


# from overnight-effect@2d6d993 src/level_c_futures.py (build, gross part) and src/futures_basis_decomp.py (futures_nights)
# changes: no costs, equity curves or statistics; pure (frames in); uninvested nights are NaN, not 0.0
def night_returns(f1: pd.DataFrame, f2: pd.DataFrame) -> pd.DataFrame:
    """Gross overnight returns of the front-month future, roll-fixed.

    Buy at a close, sell at the next open. Entry is the previous front-month close, except on a roll day, where
    the front-month series switches contract between the close and the open: there the entry is the previous
    *second-month* close (the contract that becomes the front month), so the roll basis is not booked as a
    return. Where that second-month close does not exist the night is uninvested and its return is **NaN, not 0.0**: a deliberate
    change from the source, whose ``build`` filled uninvested nights with 0.0 (needed for its equity curve). A mean taken over all
    rows of the NaN version skips those nights; a mean over the 0.0 version silently includes them as zero-return nights.

    ``f1`` and ``f2`` are date-indexed frames with ``open`` and ``close`` (``f1`` may also carry ``high``,
    ``low``, ``volume``, ``open_suspicious``, which are passed through). The first row has no previous close and
    is dropped, but its date is kept as the first night's ``prev_date``.

    Columns added: ``is_roll``, ``entry``, ``invested``, ``r_gross`` (simple, ``open / entry - 1``), ``fut_on``
    (log), ``fut_id`` (log, open to close), ``prev_date``, ``gap_days``, ``night_kind`` (``one_day`` / ``weekend`` /
    ``holiday`` / ``other``), ``entry_weekday``, ``expiry``, ``dte`` (rows from the night's date to the next
    expiry) and ``near_expiry`` (within one row of an expiry).
    """
    keep = [c for c in ("open", "high", "low", "close", "volume", "open_suspicious") if c in f1]
    d = f1[keep].copy()
    d["is_roll"] = d.index.isin(roll_days(d.index))
    entry = d["close"].shift(1)
    f2c = f2["close"].reindex(d.index).shift(1)
    entry = entry.where(~d["is_roll"], f2c)  # NaN where the roll night has no second-month history: skipped
    d["entry"] = entry
    d["invested"] = d["entry"].notna()
    d["r_gross"] = (d["open"] / d["entry"] - 1).where(d["invested"])
    d["prev_date"] = d.index.to_series().shift(1)
    d["gap_days"] = (d.index.to_series() - d["prev_date"]).dt.days
    d["night_kind"] = classify_nights(d["prev_date"], d.index.to_series()).to_numpy()
    d["entry_weekday"] = d["prev_date"].dt.weekday
    d["fut_on"] = np.log(d["open"] / d["entry"]).where(d["invested"])
    d["fut_id"] = np.log(d["close"] / d["open"])
    d = d.iloc[1:].copy()
    allf = f1.index
    rolls = roll_days(allf)
    exp = pd.DatetimeIndex([allf[allf < r].max() for r in rolls])
    pos = pd.Series(np.arange(len(allf)), index=allf)
    nxt = np.searchsorted(exp.values, d.index.values, side="left")
    d["expiry"] = [exp[i] if i < len(exp) else pd.NaT for i in nxt]
    d["dte"] = [pos[e] - pos[t] if pd.notna(e) else np.nan for t, e in zip(d.index, d["expiry"], strict=True)]
    near = set()
    for e in exp:
        for k in (-1, 0, 1):
            p = pos[e] + k
            if 0 <= p < len(allf):
                near.add(allf[p])
    d["near_expiry"] = d.index.isin(list(near))
    return d
