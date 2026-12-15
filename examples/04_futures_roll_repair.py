"""A futures roll-gap repair on SYNTHETIC contract series. No market data.

A front-month file that lacks the bar for the first session after an expiry books that roll one trading day late. ``roll_days`` is a function of
the dates it is given, so pass a complete trading calendar. ``repair`` inserts the missing post-expiry bars from a stitched contract series (never
interpolated) and refuses if the stitched series does not match the file on the dates they share.
"""

import numpy as np
import pandas as pd

from vibequant.futures import expiry_of, missing_post_expiry_days, repair, roll_days, stitch

cal = pd.bdate_range("2023-01-02", "2023-06-30")  # a synthetic trading calendar (weekdays only)
rng = np.random.default_rng(3)


def contract(y, m):  # one contract's bars: a hand-made walk, long enough to cover its front-month spell
    idx = cal[(cal >= pd.Timestamp(y, m, 1) - pd.Timedelta(80, unit="D")) & (cal <= pd.Timestamp(y, m, 28))]
    c = 1000.0 + np.cumsum(rng.normal(0.0, 3.0, len(idx)))
    return pd.DataFrame({"open": c - 1, "high": c + 2, "low": c - 2, "close": c, "volume": 1000.0}, index=idx)


months = [(2023, m) for m in (1, 2, 3, 4, 5, 6, 7)]
contracts = {k: contract(*k) for k in months}
front = stitch(contracts, cal, months=months)  # front month on each date of cal
front = front.set_index("date") if "date" in front.columns else front
f1 = front[["open", "high", "low", "close", "volume"]].copy()

exp = expiry_of(2023, 3, cal)
post = cal[cal > exp][0]
f1_holey = f1.drop(post)  # the front-month file is missing the first session after the March expiry

print("expiry", exp.date(), "| first session after:", post.date())
print("roll days with the full calendar:", [d.date().isoformat() for d in roll_days(cal)][:3])
print("roll days from the holey file:   ", [d.date().isoformat() for d in roll_days(f1_holey.index)][:3], "(March is one session late)")
print(missing_post_expiry_days(f1_holey, cal)[lambda t: ~t["in_f1"]].to_string(index=False))

repaired, inserted = repair(f1_holey, front, cal)
print("inserted rows:", len(inserted), inserted.index[0].date(), "|", inserted["source"].iloc[0])
assert post in repaired.index and len(repaired) == len(f1)
assert [d for d in roll_days(repaired.index)] == [d for d in roll_days(cal)]
