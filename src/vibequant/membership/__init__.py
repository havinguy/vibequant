"""Point-in-time index membership: tables, review schedule, capping and validation, and the HOSE list parser.

Only the VN30 point-in-time membership table ships with the library (``vibequant.reference.vn30_membership()``);
for any other index, or for related-group tables, bring your own. The PDF parser (``membership.parser``)
needs the optional extra ``pip install vibequant[pdf]``.
"""

from vibequant.membership.capping import (
    LIM_GROUP,
    LIM_SECTOR,
    LIM_STOCK,
    MissingSharesError,
    build_weights,
    cap_factors,
    capping_factors,
    rebuild,
    validate_rebuild,
)
from vibequant.membership.parser import (
    ListSource,
    ParseResult,
    SourceRegistry,
    parse_lists,
    parse_pdf,
    shares_by_ticker,
)
from vibequant.membership.schedule import (
    cap_date,
    cutoff,
    eff_of_snapshot,
    ff_round,
    first_monday,
    review_effective_dates,
    rule_ad,
    third_wed,
)
from vibequant.membership.tables import TableError, apply_changes, members, validate_table

__all__ = [
    "LIM_GROUP",
    "LIM_SECTOR",
    "LIM_STOCK",
    "ListSource",
    "MissingSharesError",
    "ParseResult",
    "SourceRegistry",
    "TableError",
    "apply_changes",
    "build_weights",
    "cap_date",
    "cap_factors",
    "capping_factors",
    "cutoff",
    "eff_of_snapshot",
    "ff_round",
    "first_monday",
    "members",
    "parse_lists",
    "parse_pdf",
    "rebuild",
    "review_effective_dates",
    "rule_ad",
    "shares_by_ticker",
    "third_wed",
    "validate_rebuild",
    "validate_table",
]
