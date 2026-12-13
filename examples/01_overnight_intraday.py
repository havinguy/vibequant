"""Overnight vs intraday returns, and the first-night fix. Synthetic prices typed by hand: no market data.

``decompose`` splits each session's log return into the overnight leg (previous close to this open) and the intraday leg
(open to close). The first raw row has no previous close, so it is dropped, but the second row keeps *its* previous date and
close: that is the first-night fix (taking the previous date after the drop would leave that night without one).
"""

import pandas as pd

from vibequant.returns import classify_nights, decompose, leg_summary

raw = pd.DataFrame(
    [
        ("2024-02-01", 100.0, 100.0),  # Thu: first row, no previous close
        ("2024-02-02", 101.0, 102.0),  # Fri
        ("2024-02-05", 103.0, 104.0),  # Mon: a weekend night (3 calendar days)
        ("2024-02-06", 104.0, 105.0),  # Tue
        ("2024-02-07", 106.0, 106.0),  # Wed
        ("2024-02-15", 107.0, 108.0),  # Thu: a long break (8 days)
    ],
    columns=["date", "open", "close"],
).assign(date=lambda d: pd.to_datetime(d["date"]))

d = decompose(raw)
assert len(d) == len(raw) - 1  # the first row is gone ...
assert d.loc[0, "prev_date"] == pd.Timestamp("2024-02-01")  # ... but the first kept night knows its previous session
assert d.loc[0, "prev_close"] == 100.0

# Without a holiday table, any gap longer than a weekend is labelled "holiday" (and a data hole looks the same).
d["night"] = classify_nights(d["prev_date"], d["date"])
print(d[["date", "prev_date", "gap_days", "night", "r_overnight", "r_intraday"]].round(5).to_string(index=False))

# Say which long gap is a real holiday: pass the dates you have sourced (here, the Tet days of the synthetic example).
tet = pd.bdate_range("2024-02-08", "2024-02-14")
d["night_with_holidays"] = classify_nights(d["prev_date"], d["date"], holidays=tet)
assert d.loc[d["date"] == "2024-02-15", "night_with_holidays"].item() == "holiday"

print(leg_summary(d, "SYNTH", "all").round(5).to_string(index=False))
