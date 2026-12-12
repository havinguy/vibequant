"""Scaffold a pre-registered study and validate its claims register and locks."""

from vibequant.scaffold.checks import STATUSES, CheckResult, check_claims, check_locks, deviation_rows
from vibequant.scaffold.init import FILES, ScaffoldError, init_study

__all__ = [
    "FILES",
    "STATUSES",
    "CheckResult",
    "ScaffoldError",
    "check_claims",
    "check_locks",
    "deviation_rows",
    "init_study",
]
