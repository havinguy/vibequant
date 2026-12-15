"""Point-in-time membership tables: look up members as of a date, apply cited changes, validate.

A *snapshot table* has one row per ``(effective_date, ticker)`` and may carry any other columns (shares, free float,
a ``source`` per row, an ``index`` column when several indexes share a table). A *change table* has one row per
add or drop. Only the VN30 tables ship with the library (``vibequant.reference``); for any other index, bring your own, with a
source for every change.
"""

from __future__ import annotations

import pandas as pd

__all__ = ["TableError", "apply_changes", "members", "validate_table"]


class TableError(ValueError):
    """A membership table or change table breaks one of its rules."""


def _snap(table: pd.DataFrame, index: str | None, index_col: str) -> pd.DataFrame:
    if index is not None:
        if index_col not in table:
            raise TableError(f"table has no {index_col!r} column to select index {index!r}")
        table = table[table[index_col] == index]
    t = table.copy()
    t["effective_date"] = pd.to_datetime(t["effective_date"])
    return t


def members(table: pd.DataFrame, asof, index: str | None = None, *, index_col: str = "index") -> list[str]:
    """Tickers that are members on ``asof``: the snapshot with the latest ``effective_date`` on or before it.

    ``index`` selects one index when the table holds several (column ``index_col``). A date before the first
    snapshot raises ``KeyError``: there is no membership to report, and none is invented.
    """
    t = _snap(table, index, index_col)
    when = pd.Timestamp(asof)
    dates = t["effective_date"].drop_duplicates().sort_values()
    eligible = dates[dates <= when]
    if eligible.empty:
        first = dates.min().date() if len(dates) else "n/a"
        raise KeyError(f"no snapshot on or before {when.date()} (first effective date {first})")
    return sorted(t.loc[t["effective_date"] == eligible.iloc[-1], "ticker"])


# rewritten from the logic in overnight-effect@2d6d993 src/pit_build_membership.py (the add/drop chain)
def apply_changes(
    snapshots: pd.DataFrame,
    changes: pd.DataFrame,
    *,
    from_date=None,
    index: str | None = None,
    index_col: str = "index",
) -> pd.DataFrame:
    """Apply dated adds and drops to a snapshot, producing the later snapshots.

    ``changes`` needs ``effective_date``, ``ticker``, ``action`` (``add`` or ``drop``) and ``source``: **every row
    needs a non-empty source** (``ValueError`` otherwise). The starting membership is the snapshot of ``snapshots``
    in force on ``from_date`` (default: its latest). Changes with the same effective date are applied together; a
    drop of a non-member or an add of an existing member raises ``TableError``.

    Returns the new snapshot rows only (not the starting ones). Carried-over tickers keep their other columns; an
    added ticker gets blanks (NaN) in them, except columns the change row also has (e.g. ``source``, ``confidence``).
    """
    need = {"effective_date", "ticker", "action", "source"}
    if missing := need - set(changes.columns):
        raise ValueError(f"change table is missing column(s): {sorted(missing)}")
    ch = changes.copy()
    if index is not None and index_col in ch:
        ch = ch[ch[index_col] == index]
    src = ch["source"]
    bad = ch.index[src.isna() | (src.astype(str).str.strip() == "")]
    if len(bad):
        raise ValueError(
            f"every change row needs a source; {len(bad)} row(s) have none (rows {list(bad)[:5]})"
        )
    if not ch["action"].isin(["add", "drop"]).all():
        raise ValueError("action must be 'add' or 'drop'")
    ch["effective_date"] = pd.to_datetime(ch["effective_date"])
    snap = _snap(snapshots, index, index_col)
    start = pd.Timestamp(from_date) if from_date is not None else snap["effective_date"].max()
    base_date = snap.loc[snap["effective_date"] <= start, "effective_date"].max()
    if pd.isna(base_date):
        raise KeyError(f"no snapshot on or before {start.date()}")
    cur = snap[snap["effective_date"] == base_date].drop_duplicates("ticker")
    out = []
    for date, grp in (
        ch[ch["effective_date"] > base_date]
        .sort_values("effective_date", kind="stable")
        .groupby("effective_date", sort=True)
    ):
        have = set(cur["ticker"])
        drops, adds = grp[grp["action"] == "drop"], grp[grp["action"] == "add"]
        if gone := sorted(set(drops["ticker"]) - have):
            raise TableError(f"{date.date()}: cannot drop non-member(s) {gone}")
        if dup := sorted(set(adds["ticker"]) & (have - set(drops["ticker"]))):
            raise TableError(f"{date.date()}: cannot add existing member(s) {dup}")
        keep = cur[~cur["ticker"].isin(drops["ticker"])].copy()
        new = []
        for _, r in adds.iterrows():
            row = {c: float("nan") for c in cur.columns}
            for c in cur.columns:
                if c in adds.columns and c not in ("action",):
                    row[c] = r[c]
            row["ticker"] = r["ticker"]
            new.append(row)
        cur = pd.concat([keep] + ([pd.DataFrame(new)] if new else []), ignore_index=True)
        cur["effective_date"] = date
        out.append(cur.copy())
    return pd.concat(out, ignore_index=True) if out else snap.iloc[0:0].copy()


# from vn30-index-effect@f43f3fc src/merge_eras.py (the assertions of vn30, vn100)
# changes: assertions become TableError with the offending dates; sizes and the disjoint partner are parameters
def validate_table(
    table: pd.DataFrame,
    size: int,
    *,
    index: str | None = None,
    index_col: str = "index",
    disjoint_from: pd.DataFrame | None = None,
) -> None:
    """Check a snapshot table: exactly ``size`` distinct tickers on every effective date.

    With ``disjoint_from`` (another snapshot table, e.g. the mid-cap list a 100-name list is built from), the
    members of that table in force on each effective date of ``table`` must not overlap this date's tickers.
    Raises ``TableError`` listing the failing dates; returns ``None`` when the table is valid.
    """
    t = _snap(table, index, index_col)
    problems = []
    for d, g in t.groupby("effective_date"):
        n, u = len(g), g["ticker"].nunique()
        if n != size or u != size:
            problems.append(f"{d.date()}: {n} rows, {u} distinct tickers (expected {size})")
    if disjoint_from is not None:
        for d, g in t.groupby("effective_date"):
            try:
                other = set(members(disjoint_from, d))
            except KeyError:
                continue
            if both := sorted(other & set(g["ticker"])):
                problems.append(f"{d.date()}: not disjoint from the other table: {both[:5]}")
    if problems:
        raise TableError(
            "; ".join(problems[:8]) + (f" (+{len(problems) - 8} more)" if len(problems) > 8 else "")
        )
