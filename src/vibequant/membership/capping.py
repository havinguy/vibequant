"""HOSE-style free-float capping, capped-weight rebuild of an index from its membership table, and validation.

You supply the prices, the membership table and the related-group table (which tickers count as one group for the
15% cap). No related-group table ships: the groups are a judgement of the person running the study.

Rules cited here: the cap limits and the iterative procedure are those of "HOSE-Index Ground Rules v4.0" §7.4-7.5 and
§7.8 as cited (from an English translation; the Vietnamese original prevails) in overnight-effect's
pit-vn30-rebuild-spec.md. HOSE citation of the 10% / 15% caps themselves pending: the HOSE summary of v4.0 (Decision
747/QĐ-SGDHCM, hsx.vn notice 1743452) confirms that §7.4 of v4.0 is the cap-limit section and that v4.0 *added* a 40% limit for a same-sector
group in VN30 (absent in v3.1); ``cap_factors(use_sector=True)`` can apply a 40% sector cap with sectors you supply; it is off by default and is not switched on by date (see docs/hose_index_rule_citations.md).
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import pandas as pd

from vibequant.membership.schedule import cap_date

__all__ = [
    "LIM_GROUP",
    "LIM_SECTOR",
    "LIM_STOCK",
    "MissingSharesError",
    "build_weights",
    "cap_factors",
    "capping_factors",
    "rebuild",
    "validate_rebuild",
]

LIM_STOCK, LIM_GROUP, LIM_SECTOR = 0.10, 0.15, 0.40


class MissingSharesError(ValueError):
    """A member has no share count or free float on a snapshot date. Nothing is filled silently: pass an explicit fill."""


def _complete(members, variant, shares_fill=None, free_float_fill=None, latest_shares=None):
    """Return ``members`` with every share count and free float present, or raise ``MissingSharesError``.

    No carry-forward and no interpolation. A missing value is filled only from an explicit user-supplied mapping
    (``shares_fill`` / ``free_float_fill``: ticker -> value). Variant "A" needs each snapshot's own share count; variant "B" needs
    only the ``latest_shares`` you pass explicitly (a ticker -> shares series); without it variant "B" needs every snapshot's share count too, so
    that nothing is borrowed from another date. Free float is needed on every snapshot row.
    """
    variant = str(variant).upper()
    m = members.copy()
    for col, fill in (("shares", shares_fill), ("free_float", free_float_fill)):
        if fill is not None:
            f = pd.Series(fill)
            m[col] = m[col].where(m[col].notna(), m["ticker"].map(f))
    bad = {}
    miss_ff = m[m["free_float"].isna()]
    if (
        variant.startswith("B") and latest_shares is not None
    ):  # variant B with an explicit latest-shares input
        miss_sh = m[m["shares"].isna() & ~m["ticker"].isin(set(pd.Series(latest_shares).dropna().index))]
    else:
        miss_sh = m[m["shares"].isna()]
    for kind, frame in (("shares", miss_sh), ("free float", miss_ff)):
        for d, g in frame.groupby("effective_date"):
            bad.setdefault(pd.Timestamp(d).date(), {}).setdefault(kind, []).extend(sorted(g["ticker"]))
    if bad:
        parts = [
            f"{d}: {', '.join(f'{k} {v[:6]}' for k, v in kinds.items())}"
            for d, kinds in sorted(bad.items())[:6]
        ]
        more = f" (+{len(bad) - 6} more dates)" if len(bad) > 6 else ""
        raise MissingSharesError(
            "members lack shares or free float on "
            + "; ".join(parts)
            + more
            + ". Nothing is filled silently: pass shares_fill= / free_float_fill= (ticker -> value) or drop those dates."
        )
    return m


# from overnight-effect@2d6d993 src/pit_reconstruct.py (cap_factors)
# changes: none to the logic; the module constants are the ones above; docstring cites the rule source
def cap_factors(m, tickers, groups, sectors=None, iters=5000, tol=1e-12, use_sector=False):
    """HOSE-style capping on raw free-float cap m = p*s*f.
    Entities = related groups (>=2 members present; limit 15%, ONE common factor per group) and all other single
    stocks (limit 10%). Iterative proportional clipping (Ground Rules s7.8): scale any entity above its limit down to
    the limit, renormalise, repeat. Then, inside a capped group, a member still above 10% is cut to 10% and the excess is
    reallocated pro rata to the group's other members (group total unchanged).
    The 40% same-sector cap is OFF by default: published VN30 factors do not apply it (banks are 100% in 2023-25 while
    their combined weight is >40%). use_sector=True reproduces the spec's literal s7.5 for comparison and needs ``sectors`` (user-supplied
    sector labels). HOSE-Index v4.0 (Decision 747/QĐ-SGDHCM, in force from March 2025; HOSE's summary, hsx.vn notice 1743452) adds a 40%
    same-sector limit for VN30 (§7.4); v3.1 had none. Switching it on by date (era-aware) is a v0.2 item; the full v4.0 text was not read.

    ``groups`` is a list aligned with ``m``: the related-group label of each ticker, or "" for none (user supplied)."""
    m = np.asarray(m, float)
    n = len(m)
    c = np.ones(n)
    gcount = {}
    for g in groups:
        if g:
            gcount[g] = gcount.get(g, 0) + 1
    ent = []
    for g, k in gcount.items():
        if k >= 2:
            ent.append((LIM_GROUP, [i for i in range(n) if groups[i] == g]))
    gm = {i for _, ix in ent for i in ix}
    for i in range(n):
        if i not in gm:
            ent.append((LIM_STOCK, [i]))
    if use_sector and sectors is not None:
        for sct in sorted({x for x in sectors if x}):
            ent.append((LIM_SECTOR, [i for i in range(n) if sectors[i] == sct]))
    for _ in range(iters):
        w = c * m
        w = w / w.sum()
        changed = False
        for lim, ix in ent:
            tot = w[ix].sum()
            if tot > lim + tol:
                c[ix] *= lim / tot
                w = c * m
                w = w / w.sum()
                changed = True
        if not changed:
            break
    for lim, ix in [e for e in ent if e[0] == LIM_GROUP]:  # single stock inside a capped group
        for _ in range(100):
            w = c * m
            w = w / w.sum()
            gtot = w[ix].sum()
            over = [i for i in ix if w[i] > LIM_STOCK + tol]
            if not over:
                break
            free = [i for i in ix if i not in over]
            if not free:
                break
            for i in over:
                c[i] *= LIM_STOCK / w[i]
            w2 = c * m
            w2 = w2 / w2.sum()
            k = (gtot - sum(w2[i] for i in over)) / w2[free].sum()
            for i in free:
                c[i] *= k
    return c / c.max()


def _latest(members: pd.DataFrame) -> pd.Series:
    return members.sort_values("effective_date").groupby("ticker").shares.last()


def _group_list(groups: Mapping[str, str] | None, names) -> list[str]:
    return [("" if groups is None else groups.get(t, "")) for t in names]


def _check_columns(close: pd.DataFrame, members: pd.DataFrame) -> None:
    if miss := sorted(set(members["ticker"]) - set(close.columns)):
        raise KeyError(f"no price column for ticker(s): {miss[:8]}")


# from overnight-effect@2d6d993 src/pit_reconstruct.py (main: the per-effective-date factor loop)
# changes: frames and parameters instead of reading files; variant, data_start and the group table are arguments
def capping_factors(
    members: pd.DataFrame,
    close: pd.DataFrame,
    groups: Mapping[str, str] | None = None,
    *,
    variant: str = "A",
    data_start=None,
    sectors: Mapping[str, str] | None = None,
    use_sector: bool = False,
    latest_shares: pd.Series | None = None,
    shares_fill=None,
    free_float_fill=None,
) -> dict[pd.Timestamp, pd.Series]:
    """Capping factor of each member on each effective date, from the prices at the capping date.

    ``members``: rows ``effective_date, ticker, shares, free_float`` (percent). ``close``: wide daily closes
    (columns = tickers). ``variant`` ``"A"`` uses the shares of each snapshot (point in time), ``"B"`` the latest
    known shares of each ticker. Factors are normalised so the largest is 1. When any name has no price or share
    value on the capping date the date gets factors of 1 (uncapped), as the source does.
    """
    _check_columns(close, members)
    members = _complete(members, variant, shares_fill, free_float_fill, latest_shares)
    last = latest_shares if latest_shares is not None else _latest(members)
    out = {}
    for d, g in members.groupby("effective_date"):
        g = g.set_index("ticker")
        co = cap_date(d, data_start)
        pco = close.loc[:co].ffill().iloc[-1].reindex(g.index)
        sh = g.shares if str(variant).upper().startswith("A") else last.reindex(g.index)
        m = (pco * sh * g.free_float / 100).values
        ok = ~np.isnan(m)
        c = np.ones(len(g))
        if ok.all():
            c = cap_factors(
                m,
                list(g.index),
                _group_list(groups, g.index),
                [("" if sectors is None else sectors.get(t, "")) for t in g.index]
                if sectors is not None
                else None,
                use_sector=use_sector,
            )
        out[d] = pd.Series(c, index=g.index)
    return out


# from overnight-effect@2d6d993 src/pit_reconstruct.py (main: the daily reconstruction loop)
# changes: frames and parameters instead of reading files; the published index series is optional
def rebuild(
    members: pd.DataFrame,
    close: pd.DataFrame,
    days: pd.DatetimeIndex,
    groups: Mapping[str, str] | None = None,
    *,
    variant: str = "A",
    data_start=None,
    sectors: Mapping[str, str] | None = None,
    published: pd.Series | None = None,
    factors: dict[pd.Timestamp, pd.Series] | None = None,
    latest_shares: pd.Series | None = None,
    shares_fill=None,
    free_float_fill=None,
) -> pd.DataFrame:
    """Daily capped free-float-weighted return of the membership table's basket.

    On each day after the first of ``days``, the basket is the latest effective snapshot on or before the day;
    weights are the previous close x shares x free float x capping factor. Returns a frame indexed by date with
    ``basket`` (the effective date used), ``rec`` (the rebuilt return), ``n_missing`` (names without a usable
    price or return) and, when ``published`` (an index level series) is given, ``pub`` (its daily simple return).
    """
    _check_columns(close, members)
    members = _complete(members, variant, shares_fill, free_float_fill, latest_shares)
    last = latest_shares if latest_shares is not None else _latest(members)
    C = (
        factors
        if factors is not None
        else capping_factors(
            members,
            close,
            groups,
            variant=variant,
            data_start=data_start,
            sectors=sectors,
            latest_shares=last,
        )
    )
    eff = sorted(C)
    by_date = {e: members[members.effective_date == e].set_index("ticker") for e in eff}
    rets = {}
    for k in range(1, len(days)):
        t, tp = days[k], days[k - 1]
        e = [x for x in eff if x <= t]
        if not e:
            continue
        e = e[-1]
        g = by_date[e]
        p0 = close.loc[tp, g.index]
        p1 = close.loc[t, g.index]
        sh = g.shares if str(variant).upper().startswith("A") else last.reindex(g.index)
        w = p0 * sh * g.free_float / 100 * C[e]
        r = p1 / p0 - 1
        okm = w.notna() & r.notna()
        rets[t] = (e, (w[okm] * r[okm]).sum() / w[okm].sum(), int((~okm).sum()))
    R = pd.DataFrame(rets, index=["basket", "rec", "n_missing"]).T
    R["rec"] = R.rec.astype(float)
    if published is not None:
        R["pub"] = published.pct_change().reindex(R.index)
    return R


# from overnight-effect@2d6d993 src/pit_validate.py (stats)
# changes: returns the numbers only (no label or variant keys); input columns are named
def validate_rebuild(R: pd.DataFrame, rec: str = "rec", pub: str = "pub") -> dict:
    """Tracking statistics of a rebuilt return series against the published one.

    ``n``, ``corr``, ``mae_bp``, ``rmse_bp``, ``bias_bp`` (mean rebuilt minus published, basis points) and
    ``ann_te_pct`` (annualised standard deviation of the difference, percent, 252 days). Days missing either
    return are dropped.
    """
    R = R.dropna(subset=[rec, pub])
    e = R[rec] - R[pub]
    return {
        "n": len(R),
        "corr": R[rec].corr(R[pub]),
        "mae_bp": e.abs().mean() * 1e4,
        "rmse_bp": np.sqrt((e**2).mean()) * 1e4,
        "bias_bp": e.mean() * 1e4,
        "ann_te_pct": e.std() * np.sqrt(252) * 100,
    }


# from overnight-effect@2d6d993 src/pit_dayofweek_2x2.py (build_weights)
# changes: frames and parameters instead of module globals; the table itself defines the names on each date (to
# study another basket, pass a table with those names; the interpolation the source used for names outside the
# table is not carried over)
def build_weights(
    members: pd.DataFrame,
    close: pd.DataFrame,
    groups: Mapping[str, str] | None = None,
    *,
    variant: str = "B",
    data_start=None,
    latest_shares: pd.Series | None = None,
    shares_fill=None,
    free_float_fill=None,
) -> dict[pd.Timestamp, pd.Series]:
    """Per effective date, the weight ingredients ``shares x free float / 100 x capping factor`` of each name.

    Prices enter only through the capping factor (prices at the capping date); multiply by a price on any later
    date to get that day's weight. Names with no price on the capping date, or whose first price is after it,
    are left out of that date. ``variant`` ``"B"`` replaces each name's shares by ``latest_shares`` where it has an
    entry (default: the latest shares in ``members``), ``"A"`` keeps the snapshot's shares.
    """
    members = _complete(members, variant, shares_fill, free_float_fill, latest_shares)
    last = latest_shares if latest_shares is not None else _latest(members)
    out = {}
    for d in sorted(members.effective_date.unique()):
        g = members[members.effective_date == d].set_index("ticker")
        co = cap_date(d, data_start)
        pco = close.loc[:co].ffill().iloc[-1]
        sh, ff = dict(g.shares), dict(g.free_float)
        names = [
            tk
            for tk in g.index
            if pd.notna(pco.get(tk, np.nan)) and (tk in close.columns) and close[tk].first_valid_index() <= co
        ]
        if not names:
            continue
        if str(variant).upper().startswith("B"):
            sh = {tk: last.get(tk, sh[tk]) for tk in names}
        m = np.array([pco[tk] * sh[tk] * ff[tk] / 100 for tk in names])
        c = cap_factors(m, names, _group_list(groups, names), None)
        out[d] = pd.Series([sh[tk] * ff[tk] / 100 * ci for tk, ci in zip(names, c, strict=True)], index=names)
    return out
