"""Review schedule and capping-date rules of the HOSE VN30 / VN100 reviews.

None of these rules has been checked against a HOSE document inside this library. Each docstring says where
the rule comes from; the HOSE rule text, where found, is cited in docs/hose_index_rule_citations.md.
"""

from __future__ import annotations

import math

import pandas as pd

from vibequant.calendar import nth_weekday

__all__ = [
    "cap_date",
    "cutoff",
    "eff_of_snapshot",
    "ff_round",
    "first_monday",
    "review_effective_dates",
    "rule_ad",
    "third_wed",
]


def first_monday(year: int, month: int) -> pd.Timestamp:
    """The first Monday of a month."""
    first = pd.Timestamp(year, month, 1)
    return (first + pd.offsets.Week(weekday=0)) if first.weekday() != 0 else first


# from overnight-effect@2d6d993 src/pit_build_membership.py (eff_of_snapshot)
# changes: a snapshot month outside Jan/Apr/Jul/Oct raises a clear ValueError instead of a KeyError
def eff_of_snapshot(s) -> pd.Timestamp:
    """Effective date of a quarterly snapshot: the first Monday of Feb / May / Aug / Nov after a Jan / Apr / Jul / Oct snapshot.

    Rule as implemented in overnight-effect src/pit_build_membership.py (reviews effective on the first Monday of
    Feb and Aug, with quarterly cap-factor refreshes in May and Nov, as described in that study's
    pit-vn30-rebuild-spec.md); HOSE citation pending: no HOSE text found (see docs/hose_index_rule_citations.md). A holiday on that Monday moves the real
    effective date to the next trading day: apply a trading calendar to the result.
    """
    d = pd.Timestamp(s)
    if d.month not in (1, 4, 7, 10):
        raise ValueError(f"snapshot month must be Jan, Apr, Jul or Oct, not {d.month}")
    m = {1: 2, 4: 5, 7: 8, 10: 11}[d.month]
    return first_monday(d.year, m)


def review_effective_dates(years, months=(2, 5, 8, 11)) -> list[pd.Timestamp]:
    """The first Mondays of the given months for each year (before any holiday shift). Same rule as ``eff_of_snapshot``."""
    return [first_monday(y, m) for y in years for m in months]


# from vn30-index-effect@f43f3fc src/build_announcement_dates.py (rule_ad)
def rule_ad(eid: str):
    """Calendar rule for the announcement date of a periodic review, as ``(date, label)``.

    ``eid`` is ``R<YYYY>-<MM>`` for a periodic review (``OC...`` for an off-cycle one: no rule, returns ``(None, text)``).
    The 3rd Monday of Jan / Jul for reviews up to and including Jan 2025 (label "rules <=v3.x"); the 3rd Wednesday
    from the Jul 2025 review (label "rules v4.0").

    Rule as implemented in vn30-index-effect src/build_announcement_dates.py, where it is used only as a cross-check
    of announcement dates found in dated documents; that file ties the labels to the HOSE index rules (v4.0 from
    2025).

    HOSE citation: HOSE-Index ground rules v4.0 (Decision 747/QĐ-SGDHCM, signed 30/12/2024, in force from March 2025; HOSE notice
    "Bộ chỉ số HOSE-Index phiên bản 4.0", hsx.vn notice 1743452 and its attached summary): v4.0 moves the announcement of the
    constituent change (Jan and Jul) and of the quarterly share/free-float update (Jan, Apr, Jul, Oct) to the 3rd Wednesday;
    v3.1 (Decision 788/QĐ-SGDHCM of 25/10/2022) had the 3rd Monday. Article number of the full rule text: not read (only the HOSE
    summary was fetched); see docs/hose_index_rule_citations.md.
    """
    if eid.startswith("OC"):
        return None, "off-cycle: no calendar rule"
    y, m = int(eid[1:5]), int(eid[6:8])
    if (y, m) <= (2025, 1):
        return nth_weekday(y, m, 0, 3), "3rd Monday (rules <=v3.x)"
    return nth_weekday(y, m, 2, 3), "3rd Wednesday (rules v4.0)"


# from overnight-effect@2d6d993 src/pit_reconstruct.py (third_wed)
def third_wed(y, m):
    """The third Wednesday of a month."""
    d = pd.Timestamp(y, m, 1)
    d += pd.Timedelta((2 - d.weekday()) % 7, unit="D")
    return d + pd.Timedelta(14, unit="D")


# from overnight-effect@2d6d993 src/pit_reconstruct.py (cutoff)
def cutoff(d):
    """Capping cutoff for an effective date ``d``: the latest third Wednesday of Jan / Apr / Jul / Oct that is on or before ``d - 5 days``.

    Rule as implemented in overnight-effect src/pit_reconstruct.py; the "HOSE-Index Ground Rules v4.0" section
    numbers that study cites are §7.4-7.5 (cap limits) and §7.8 (iterative procedure), from an English translation
    (the Vietnamese original prevails). The cutoff rule itself is not in that spec: HOSE citation pending: no HOSE text found (see docs/hose_index_rule_citations.md).
    Note: HOSE's own announcement day for the quarterly update was the 3rd *Monday* up to rules v3.1 and the 3rd
    Wednesday from v4.0 (see ``rule_ad``); this function uses the third Wednesday for every date.
    """
    d = pd.Timestamp(d) - pd.Timedelta(5, unit="D")
    cands = [third_wed(y, m) for y in (d.year - 1, d.year) for m in (1, 4, 7, 10)]
    return max(c for c in cands if c <= d)


# from overnight-effect@2d6d993 src/pit_reconstruct.py (cap_date)
# changes: DATA_START (a module global, 2018-11-21 there) is a parameter
def cap_date(d, data_start=None):
    """Date whose prices fix the capping factors for effective date ``d``: ``cutoff(d)``, floored at ``data_start``.

    ``data_start`` is the first date you have prices for; an earlier cutoff then uses that day's prices (flag it).
    Rule as implemented in overnight-effect src/pit_reconstruct.py; HOSE citation pending: no HOSE text found (see docs/hose_index_rule_citations.md).
    """
    c = cutoff(d)
    return c if data_start is None else max(c, pd.Timestamp(data_start))


# from overnight-effect@2d6d993 src/pit_build_membership.py (ff_round)
def ff_round(x, mode="up"):
    """Round a free-float percentage the way HOSE rounds it for the index calculation.

    ``mode="up"`` (default) is HOSE's rule: HOSE-Index ground rules v2.3 §3.3.5 "Làm tròn tỷ lệ free-float khi tính toán chỉ số"
    (Decision 529/QĐ-SGDHCM of 20/12/2018), amended by HOSE's notice of 26/03/2019 (hsx.vn notice 1115335): a free float
    <= 15% is rounded *up* in 1% steps, above 15% *up* in 5% steps (13.55 -> 14, 17.4 -> 20).

    ``mode="nearest"`` reproduces overnight-effect (src/pit_build_membership.py): below 15 to the nearest integer, otherwise to the
    nearest 5, with Python's ``round`` (ties to even). That is **not** HOSE's rule; use it only to reproduce that study's table.

    Scope note: HOSE's amendment of 26/03/2019 applies from the April 2019 period; ``mode="up"`` is applied to every period
    (the earlier v2.3 table is not modelled).
    """
    if mode == "nearest":
        return float(round(x)) if x < 15 else float(5 * round(x / 5))
    if mode != "up":
        raise ValueError("mode must be 'up' (HOSE's rule) or 'nearest' (overnight-effect's)")
    x = round(float(x), 9)  # a float such as 55.0000000001 must not jump a whole step
    return float(math.ceil(x)) if x <= 15 else float(5 * math.ceil(x / 5))
