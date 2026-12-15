# Quickstart

Every snippet runs on the shipped reference tables or on made-up numbers. The full scripts are in
[`examples/`](https://github.com/havinguy/vibequant/tree/main/examples) and run in CI.

## Was the exchange open?

```python
from vibequant.calendar import TradingCalendar

cal = TradingCalendar.hose("2024-01-01", "2024-12-31")
cal.is_trading_day("2024-04-29")   # False: HOSE closed 29/04 to 01/05/2024
cal.trading_gap("2024-04-26", "2024-05-02")
```

A range that touches a year without a sourced annual notice raises `ValueError` and points you to `TradingCalendar.from_observed_dates`
(a calendar from the dates your own data has a bar on) or `from_holidays` with a table you supply.

## Who was in the VN30 on a date?

```python
from vibequant import reference
from vibequant.membership import members

table = reference.vn30_membership()
members(table, "2026-05-12")        # 30 tickers, including DGC
members(table, "2026-05-13")        # the off-cycle replacement: DGC out, BSR in
```

## Overnight versus intraday

```python
from vibequant.returns import decompose, leg_summary

legs = decompose(raw)               # raw: columns date, open, close
leg_summary(legs, "XYZ", "all")
```

## Did the move hit the limit?

```python
from vibequant.limits import BandTable, limit_hit

bands = BandTable.shipped()          # normal bands: HOSE 7%, HNX 10%
limit_hit(100.0, 107.0, "HOSE", "2024-03-01", bands=bands, kind="simple", inclusive=True)   # True: +7% reaches the 7% limit
```

For first-day bands in 2016-09 to 2021-07 the rule text only fixed a *minimum* of 20%, so `BandTable.shipped("first_day")` raises
`MinimumBandError` for those dates: supply the actual band yourself with `limit_hit(..., band=...)`.

## Start a pre-registered study

```bash
vibequant init my-study --title "My study"
cd my-study && vibequant check claims && vibequant check locks
```
