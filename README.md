# vibequant

**The research-integrity toolkit for Vietnamese equities: bring your own data, get point-in-time correctness.**

A small Python library for the checks that keep an event study or a backtest on Vietnamese stocks honest: the HOSE trading calendar, price-limit bands,
point-in-time VN30 membership and capping, overnight/intraday returns, VN30 futures roll days, data-integrity guards, and a scaffold for pre-registered studies.

- No price data and no data fetchers ship with it. You bring your own series.
- Reference tables (holidays, price-limit eras, VN30 membership) ship as small CSV files; every row links to its public HOSE, SSC or government source.
- It raises instead of guessing: uncovered calendar years, missing share counts and minimum-only bands are errors.

## Install

Not on PyPI yet. Install from a clone:

```bash
git clone https://github.com/havinguy/vibequant.git && cd vibequant
python3 -m venv .venv && .venv/bin/python -m pip install -e ".[pdf]"
```

## Quickstart

```python
from vibequant import reference
from vibequant.calendar import TradingCalendar
from vibequant.membership import members

cal = TradingCalendar.hose("2024-01-01", "2024-12-31")      # raises for a year without a sourced notice
print(cal.is_trading_day("2024-04-29"))                        # False
print(members(reference.vn30_membership(), "2024-03-01")[:5])  # VN30 members in force on that date
```

Runnable examples on synthetic data are in `examples/`. The documentation source is in `docs/` (build locally with `mkdocs build --strict`).

## Disclaimer

*This text has not been reviewed by a lawyer.* vibequant ships no price data and no data fetchers. The reference tables contain facts from public HOSE, SSC
and government documents, each row linked to its source, with no document re-hosted. You must obtain your own data and follow each source's terms. No warranty;
not investment advice; not legal clearance. See [`DISCLAIMER.md`](https://github.com/havinguy/vibequant/blob/main/DISCLAIMER.md) and [`src/vibequant/reference/NOTICE.md`](https://github.com/havinguy/vibequant/blob/main/src/vibequant/reference/NOTICE.md).

## Licence

MIT for the code (see `LICENSE`). The reference tables are factual compilations with per-row source links (see the data note).
