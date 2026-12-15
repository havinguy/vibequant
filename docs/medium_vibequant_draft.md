# Research integrity for Vietnamese equities: a toolkit that refuses to guess

*Draft for a Medium post. Not published.*

A backtest can be wrong in ways that never raise an error. The code runs, the chart looks fine, and the result is quietly built on something that was not true at the time: a holiday that was not on the calendar, a price limit that changed years earlier, an index member who had not joined yet. In Vietnamese equities these traps are everywhere, because the small facts that decide what a day, a limit or a membership list *was* live in scattered exchange notices rather than in one clean table.

`vibequant` is a small open-source Python library for exactly this layer. It does not give you data or signals. It gives you the checks and the reference facts that stop a study from fooling its author. Its pitch is one line: **the research-integrity toolkit for Vietnamese equities: bring your own data, get point-in-time correctness.**

## The problem

Three examples of silent errors that come up again and again in Vietnamese market research.

**Gaps that look like holidays.** If your price file is missing a day, a naive calendar treats it as a closure. If you instead guess holidays, you get the opposite error. Either way, an "overnight" return can quietly span a long break and get averaged in with ordinary nights.

**Rules that changed.** The daily price limit on the main exchange was not always the same, and for some periods the rule text fixed only a *minimum* band, not an exact one. A test of "did the stock hit its limit?" that uses one number for all years is wrong for some of them, and nothing tells you which.

**Membership that was not known yet.** An index list "as of today" applied to the past leaks the future. Rebuilding a point-in-time list needs the dates the changes actually took effect, plus share counts and free float for each date. When one of those numbers is missing, the easy move is to borrow a neighbouring date's value. The result still looks like a weighted index.

Each of these is a small decision, made once, usually in a hurry. Each one changes results, and none of them leaves a trace.

## What vibequant does

The library has eight modules, all documented with their real signatures:

- **calendar:** trading-day arithmetic, built from the dates your own data has, or from a shipped holiday table.
- **returns:** overnight versus intraday decomposition and per-leg summaries.
- **limits:** price-limit bands by era, and "did this move hit the limit?" tests.
- **membership:** point-in-time index membership, change tables, review schedules and a rebuild that refuses to guess.
- **futures:** contract expiry, roll days, stitching and gap repair.
- **integrity:** checksums, write-once outputs and a hard cap on the last date a dataset may contain.
- **sources:** a declared schema for your own CSVs, so a bad column fails loudly.
- **scaffold:** `vibequant init` creates a pre-registered study folder, and `vibequant check` validates its claims and locks.

It also ships a few small reference tables, each row linked to the public exchange or regulator document it was read from: a holiday calendar, price-limit eras, and VN30 membership with its changes. The documents themselves are linked, never copied.

## Three examples, all on synthetic data

Nothing below touches real prices. The full scripts are in the repository's `examples/` folder and run in its automated tests.

### 1. A calendar that refuses to guess

```python
from vibequant.calendar import TradingCalendar

cal = TradingCalendar.hose("2024-01-01", "2024-12-31")
cal.is_trading_day("2024-04-29")                 # False: the exchange was closed
cal.trading_gap("2024-04-26", "2024-05-02")      # 0 trading days in between

TradingCalendar.hose("2022-01-03", "2022-12-30")
# ValueError: the shipped HOSE holiday table does not cover year(s) [2022] ...
```

The shipped table covers the years for which the exchange's annual holiday notice was found: 2012 to 2020 and 2024 to 2027. For 2011 and 2021 to 2023 it raises instead of filling in a plausible answer, and the error points you to the fallback: build a calendar from the dates your own data has a bar on.

### 2. Overnight versus intraday, with the first night handled

```python
import pandas as pd
from vibequant.returns import decompose, classify_nights, leg_summary

raw = pd.DataFrame(
    [("2024-02-01", 100.0, 100.0), ("2024-02-02", 101.0, 102.0),
     ("2024-02-05", 103.0, 104.0), ("2024-02-06", 104.0, 105.0),
     ("2024-02-07", 106.0, 106.0), ("2024-02-15", 107.0, 108.0)],
    columns=["date", "open", "close"],
).assign(date=lambda d: pd.to_datetime(d["date"]))

legs = decompose(raw)
legs["night"] = classify_nights(legs["prev_date"], legs["date"])
print(legs[["date", "gap_days", "night", "r_overnight", "r_intraday"]])
```

Each session's return splits into the overnight leg (previous close to today's open) and the intraday leg (open to close). The first row has no previous close, so it is dropped, but the next row keeps its own previous date and close, so the first night is not lost. The `night` column labels each overnight as a one-day night, a weekend or a holiday. In this tiny example the Friday-to-Monday night comes out as `weekend` and the 8-day jump as `holiday`. Without a holiday table, any long gap gets that label, which is why the next step is to pass the holidays you have sourced.

### 3. A rebuild that says no

```python
from vibequant import reference
from vibequant.membership import members

table = reference.vn30_membership()
members(table, "2026-05-12")   # 30 tickers, including one that leaves the next day
members(table, "2026-05-13")   # the off-cycle replacement is in, the other is out
```

The shipped VN30 table has 1,500 rows on 50 effective dates, with 122 add and drop changes. Some of those dates come from a rule-based review where the source document gives no share count or free float. If you ask `rebuild` to weight such a date without telling it what to use, it raises `MissingSharesError` and names the date and the tickers (the shipped example prints `members lack shares or free float on 2022-05-04: ...` followed by the tickers). To go on, you must pass an explicit `shares_fill` or `free_float_fill`, so the assumption is written in your code instead of hidden in the library.

## The design principles

Three rules shaped everything above.

**No price data, ever.** The library ships no prices, index levels or bars, and no code that downloads them. You bring your own data and follow your own source's terms. This keeps market data out of the repository, and it keeps the tests honest: public tests use synthetic numbers only.

**No silent fills.** When a number is missing, the library stops and says which one. A missing share count, an uncovered holiday year, a price limit that was only ever a minimum: each raises a named error. You can still fill the gap, but you do it on purpose and in the open.

**Every row is sourced.** Each row of a reference table carries a link to the public document it came from, plus the document's title and date where they are legible. Where a document could not be found, the row is absent and the gap is listed in the documentation. Absence is better than a plausible guess.

A fourth habit is less visible. The repository has a guard that blocks price-like data from being committed, and a scan of the full history before anything is published. The library came out of private studies, and the guard is how it stays that way.

## What it does not do

- It does not provide market data, and it will not fetch any.
- It does not generate signals, run backtests or give investment advice.
- The reference tables are incomplete. The holiday table has no coverage for 2011 and 2021 to 2023. First-day price bands are known only as minimums for part of the record. Some rule dates have no citable exchange text, and the documentation lists them. Check anything that matters to you against the cited source.
- The wording of the disclaimer and data note has not been reviewed by a lawyer.
- pandas 3 is not supported yet; it is a planned item.

## Try it

```bash
pip install vibequant
vibequant init my-study --title "My study"
cd my-study && vibequant check claims && vibequant check locks
```

- Documentation: https://havinguy.github.io/vibequant/
- Package: https://pypi.org/project/vibequant/
- Source and issues: https://github.com/havinguy/vibequant

The library is MIT-licensed. If you find a holiday, a band or a membership date that disagrees with the cited document, that is the most useful bug report there is.

*Not investment advice. No warranty.*
