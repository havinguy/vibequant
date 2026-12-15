# vibequant

**The research-integrity toolkit for Vietnamese equities: bring your own data, get point-in-time correctness.**

vibequant is a small Python library of the checks that keep an event study or a backtest on Vietnamese stocks honest:
who was in the VN30 *on that date*, was the exchange open, did the price hit its limit, is the futures roll day right, did anyone
change a data file after the study was locked.

- **No prices, no fetchers.** The library ships no market data and no code that downloads any. You bring your own series.
- **Reference tables, each row sourced.** The HOSE holiday calendar (2011-2027, covered years listed), the price-limit eras and the VN30
  point-in-time membership are shipped as small CSV tables. Every row links to the public HOSE, SSC or government document it comes from.
- **It refuses rather than guesses.** A date range with no sourced calendar raises. A member with no share count raises. A band that was
  only a *minimum* raises. See [Design principles](design-principles.md).

Start with [Install](install.md) and the [Quickstart](quickstart.md), then the [module pages](modules/calendar.md).
Read the [Disclaimer](disclaimer.md) before relying on anything here.
