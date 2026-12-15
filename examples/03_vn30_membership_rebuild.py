"""Point-in-time VN30 membership, and a cap-weighted rebuild on SYNTHETIC prices. No market data.

The shipped table has the members on every review date. ``rebuild`` weights each name by previous close x index shares x free float
x capping factor. Shares and free float are only there where a HOSE document states them; where they are not, ``rebuild`` raises
``MissingSharesError`` instead of filling a number.
"""

import numpy as np
import pandas as pd

from vibequant import reference
from vibequant.membership import MissingSharesError, members, rebuild

table = reference.vn30_membership()
print(len(members(table, "2024-03-01")), "members on 2024-03-01; source tier of that snapshot:",
      table.loc[table.effective_date == "2024-02-05", "source_tier"].unique().tolist())
print("DGC in on 2026-05-12:", "DGC" in members(table, "2026-05-12"), "| on 2026-05-13:", "DGC" in members(table, "2026-05-13"))

# Two snapshots with complete shares and free float, in the column names rebuild expects.
snaps = ["2024-02-05", "2024-05-06"]
M = (
    table[table.effective_date.isin(pd.to_datetime(snaps))]
    .rename(columns={"shares_index": "shares", "free_float_pct": "free_float"})[["effective_date", "ticker", "shares", "free_float"]]
    .reset_index(drop=True)
)
assert M[["shares", "free_float"]].notna().all().all()

# Synthetic closes: a deterministic random walk per ticker, hand-made, not a real series.
days = pd.bdate_range("2024-01-02", "2024-06-28")
rng = np.random.default_rng(7)
tickers = sorted(set(M.ticker))
close = pd.DataFrame(
    {t: 20.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, len(days)))) for t in tickers}, index=days
)
R = rebuild(M, close, days, variant="A", data_start="2024-01-02")
print(R[["basket", "rec", "n_missing"]].tail(3).round(5).to_string())
assert R["n_missing"].eq(0).all()

# A date whose members have no shares in the table: the quarterly dates carried only as "review_rule" rows.
gap = table[table.effective_date == "2022-05-04"].rename(columns={"shares_index": "shares", "free_float_pct": "free_float"})
try:
    rebuild(gap[["effective_date", "ticker", "shares", "free_float"]], close.reindex(columns=sorted(set(gap.ticker))), days, variant="A")
except MissingSharesError as e:
    print("refused:", str(e)[:150], "...")
else:  # pragma: no cover
    raise SystemExit("expected MissingSharesError")

# An explicit fill is allowed; it is yours, not the library's. Here a flat 1e9 shares and 50% free float, for the demo only.
fill_sh = {t: 1e9 for t in gap.ticker}
fill_ff = {t: 50.0 for t in gap.ticker}
cl = close.reindex(columns=sorted(set(gap.ticker)))
R2 = rebuild(gap[["effective_date", "ticker", "shares", "free_float"]], cl, days, variant="A", data_start="2024-01-02",
             shares_fill=fill_sh, free_float_fill=fill_ff)
print("with an explicit fill:", len(R2), "rebuilt days")
