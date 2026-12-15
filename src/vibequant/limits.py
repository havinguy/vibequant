"""Price-limit (band) lookup and "did this move hit the limit?" tests.

A ``BandTable`` is built from rows of ``(exchange, start, end, band, source)`` that you supply, or loaded from
the table that ships with the package (``BandTable.shipped()``), which is sourced from public SSC/HOSE documents. Tick sizes are not handled here.

Four different "hit the limit" rules are in use across the studies this library came out of. They
differ in more than the threshold, so ``limit_hit`` makes each ingredient a parameter:

=================================  ======  =======  ========  ===========  ======================
rule                               kind    side     compare   tolerance    band
=================================  ======  =======  ========  ===========  ======================
overnight gap strictly above 7%    log     both     ``>``     0            0.07
same, applied to both legs         log     both     ``>``     0            0.07 (open->close too)
close at or beyond 6.9%            simple  up/down  ``>=``    0.001        0.07
beyond the band plus 1 pp          simple  both     ``>``     -0.01        dated band from a table
=================================  ======  =======  ========  ===========  ======================

A move hits the limit when its size reaches ``band - tolerance``. A positive tolerance therefore
counts moves *near* the limit; a negative one asks for moves *beyond* the band.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

import numpy as np
import pandas as pd

# rewritten from the logic (thresholds and comparisons) in overnight-effect@2d6d993 src/level_b.py,
# src/open_filter_audit.py, src/option_c_t2_equity.py and vn30-index-effect@f43f3fc src/build_band_screen.py,
# src/h5_overlay.py; no text was copied and no constant table is carried over.
__all__ = ["BandTable", "MinimumBandError", "limit_hit", "limit_hit_return", "move"]

Kind = Literal["log", "simple"]
Side = Literal["both", "up", "down"]


def move(ref, price, kind: Kind = "log") -> np.ndarray:
    """Return of ``price`` against ``ref``.

    ``log``: ``ln(price) - ln(ref)`` (computed as two logs, the way the decomposition does, so the
    result matches it to the last bit). ``simple``: ``price / ref - 1``.
    """
    p = np.asarray(price, dtype=float)
    r = np.asarray(ref, dtype=float)
    if kind == "log":
        return np.log(p) - np.log(r)
    if kind == "simple":
        return p / r - 1
    raise ValueError(f"kind must be 'log' or 'simple', not {kind!r}")


def _threshold(band, tolerance):
    # rounded so that e.g. 0.07 - 0.001 is the float 0.069 and not 0.06900000000000001
    return np.round(np.asarray(band, dtype=float) - tolerance, 12)


def limit_hit_return(
    ret,
    band,
    *,
    tolerance: float = 0.0,
    side: Side = "both",
    inclusive: bool = False,
) -> np.ndarray:
    """Limit test on returns you already computed. Same rule as ``limit_hit``.

    ``band`` may be a number or an array aligned with ``ret``. NaN returns or bands never hit.
    """
    r = np.asarray(ret, dtype=float)
    thr = _threshold(band, tolerance)
    if side == "both":
        x = np.abs(r)
    elif side == "up":
        x = r
    elif side == "down":
        x = -r
    else:
        raise ValueError(f"side must be 'both', 'up' or 'down', not {side!r}")
    return (x >= thr) if inclusive else (x > thr)


class MinimumBandError(ValueError):
    """A lookup landed on a band the rule text gives only as a minimum (a floor), not as the band itself."""


class BandTable:
    """Daily price-limit bands by exchange and date range.

    ``rows`` has columns ``exchange``, ``start``, ``end``, ``band`` (a fraction, 0.07 for 7%) and
    ``source`` (the public document the row comes from). ``start`` and ``end`` are both inclusive;
    an empty ``end`` means "still in force". Rows with an empty ``start``, an empty ``source`` or an
    overlapping range for the same exchange are rejected.

    An optional ``band_kind`` column says what ``band`` means: ``"exact"`` (the default, the band that
    applied) or ``"minimum"`` (the rule text only fixed a floor, for example "at least +/-20%" on a first
    trading day, and the exchange could set a wider band). ``lookup`` raises ``MinimumBandError`` for a
    date that falls in a ``"minimum"`` row instead of returning the floor as if it were the band: supply the
    actual band yourself (``limit_hit(..., band=...)``).
    """

    COLUMNS = ("exchange", "start", "end", "band", "source")

    def __init__(self, rows: pd.DataFrame) -> None:
        missing = [c for c in self.COLUMNS if c not in rows.columns]
        if missing:
            raise ValueError(f"band table is missing column(s): {missing}")
        t = rows[[*self.COLUMNS, *(["band_kind"] if "band_kind" in rows.columns else [])]].copy()
        if "band_kind" not in t.columns:
            t["band_kind"] = "exact"
        if not t["band_kind"].isin(["exact", "minimum"]).all():
            raise ValueError("band_kind must be 'exact' or 'minimum' on every row")
        t["start"] = pd.to_datetime(t["start"])
        t["end"] = pd.to_datetime(t["end"])
        if t["start"].isna().any():
            raise ValueError("band table has a row with an empty start date; it would never match")
        if t["band"].isna().any() or (t["band"] <= 0).any():
            raise ValueError("band must be a positive fraction on every row")
        src = t["source"]
        if src.isna().any() or (src.astype(str).str.strip() == "").any():
            raise ValueError("every band row needs a non-empty source")
        if (t["end"] < t["start"]).any():
            raise ValueError("band table has a row that ends before it starts")
        for ex, g in t.groupby("exchange"):
            g = g.sort_values("start")
            ends = g["end"].fillna(pd.Timestamp.max)
            if (g["start"].iloc[1:].to_numpy() <= ends.iloc[:-1].to_numpy()).any():
                raise ValueError(f"band table has overlapping ranges for exchange {ex!r}")
        self._t = t.sort_values(["exchange", "start"]).reset_index(drop=True)

    @classmethod
    def shipped(cls, applies_to: str = "normal") -> BandTable:
        """The shipped band eras (``vibequant.reference.bands()``) for one ``applies_to`` value.

        Rows with other ``applies_to`` values (``first_day``, ``resumption``, ``other``) are separate
        regimes; pick one at a time. Only eras with a cited public document are shipped, so a date
        before the first shipped era raises ``KeyError`` on lookup.
        """
        from vibequant import reference

        b = reference.bands()
        b = b[b["applies_to"] == applies_to]
        if b.empty:
            raise ValueError(f"no shipped band rows with applies_to={applies_to!r}")
        rows = pd.DataFrame(
            {
                "exchange": b["exchange"],
                "start": b["start"],
                "end": b["end"],
                "band": b["band_pct"] / 100.0,
                "source": b["source_url"],
                "band_kind": b["band_kind"],
            }
        )
        return cls(rows.reset_index(drop=True))

    @property
    def table(self) -> pd.DataFrame:
        return self._t.copy()

    def lookup(self, exchange, date, *, on_missing: Literal["raise", "nan"] = "raise") -> np.ndarray:
        """Band in force for each ``(exchange, date)``.

        ``exchange`` and ``date`` are scalars or arrays; scalars broadcast. A date that no row covers
        raises ``KeyError`` (or gives NaN with ``on_missing="nan"``).
        """
        d = pd.DatetimeIndex(np.atleast_1d(pd.to_datetime(date)))
        ex = np.broadcast_to(np.atleast_1d(np.asarray(exchange, dtype=object)), d.shape)
        out = np.full(d.shape, np.nan)
        for e in np.unique(ex):
            g = self._t[self._t["exchange"] == e]
            sel = ex == e
            for row in g.itertuples():
                inside = (d >= row.start) & ((d <= row.end) if pd.notna(row.end) else True)
                hit = sel & np.asarray(inside)
                if row.band_kind == "minimum" and hit.any():
                    first = d[hit][0].date()
                    raise MinimumBandError(
                        f"the {e} band for {first} (and any other date in {row.start.date()}..."
                        f"{row.end.date() if pd.notna(row.end) else 'open'}) was only a minimum of "
                        f"+/-{row.band:.0%}: the rule text did not fix the actual band, which could be wider. "
                        "Supply the actual band yourself (for example limit_hit(..., band=...)); "
                        "it is not silently taken as the minimum."
                    )
                out[hit] = row.band
        if on_missing == "raise" and np.isnan(out).any():
            bad = sorted({(str(e), str(x.date())) for e, x, v in zip(ex, d, out) if np.isnan(v)})[:3]
            raise KeyError(f"no band covers {len(bad)}+ date(s), e.g. {bad}")
        return out


def limit_hit(
    ref,
    price,
    exchange=None,
    date=None,
    *,
    bands: BandTable | None = None,
    band: float | Iterable[float] | None = None,
    tolerance: float = 0.0,
    kind: Kind = "log",
    side: Side = "both",
    inclusive: bool = False,
    on_missing: Literal["raise", "nan"] = "raise",
) -> np.ndarray:
    """Did ``price`` reach the price limit set from ``ref`` (usually the previous close)?

    The band is either a fixed number (``band=``) or looked up by ``exchange`` and ``date`` in a
    ``BandTable`` (``bands=``). Give exactly one. The move is ``price`` against ``ref`` (see ``move``
    for ``kind``). With ``side="up"`` only rises count, with ``"down"`` only falls, with ``"both"``
    either. The test is ``size >= band - tolerance`` when ``inclusive`` and ``size > band - tolerance``
    otherwise, so ``tolerance`` can express "within 0.1 pp of the limit" (positive) or "beyond the band
    plus 1 pp" (negative).
    """
    if (bands is None) == (band is None):
        raise ValueError("give exactly one of bands= (with exchange and date) or band=")
    if bands is not None:
        if exchange is None or date is None:
            raise ValueError("bands= needs exchange and date")
        b = bands.lookup(exchange, date, on_missing=on_missing)
    else:
        b = np.asarray(band, dtype=float)
    return limit_hit_return(move(ref, price, kind), b, tolerance=tolerance, side=side, inclusive=inclusive)
