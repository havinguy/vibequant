"""The shipped HOSE trading calendar, and what happens outside the years it covers. Dates only: no prices.

``TradingCalendar.hose(start, end)`` is built from the shipped holiday table plus weekends. Coverage is per year: a year counts only if its
annual HOSE holiday notice was found (see ``vibequant.reference.coverage()``). A range that touches an uncovered year raises instead of guessing.
"""

import pandas as pd

from vibequant import reference
from vibequant.calendar import TradingCalendar

cov = reference.coverage()
print("covered years:", [int(y) for y, c in zip(cov["year"], cov["covered"]) if c == "yes"])

cal = TradingCalendar.hose("2024-01-01", "2024-12-31")
print("HOSE trading days in 2024:", len(cal))
print("2024-04-29 trades?", cal.is_trading_day("2024-04-29"), "(closed: the April 2024 notice added it to the 30/4-1/5 break)")
print("trading days between 2024-04-26 and 2024-05-02:", cal.trading_gap("2024-04-26", "2024-05-02"))

# 2022 has no HOSE notice in the shipped table, so the call refuses.
try:
    TradingCalendar.hose("2022-01-03", "2022-12-30")
except ValueError as e:
    print("refused:", str(e)[:140], "...")
else:  # pragma: no cover
    raise SystemExit("expected a ValueError for the uncovered year 2022")

# The fallback the error points to: a calendar from the dates your own (synthetic here) series has a bar on.
observed = pd.bdate_range("2022-01-03", "2022-01-14").drop(pd.Timestamp("2022-01-05"))  # pretend 2022-01-05 had no bar
cal22 = TradingCalendar.from_observed_dates(observed)
print("observed-date calendar:", len(cal22), "days; a data hole looks like a holiday:", not cal22.is_trading_day("2022-01-05"))
