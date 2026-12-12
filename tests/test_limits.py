import numpy as np
import pandas as pd
import pytest

from vibequant.limits import BandTable, limit_hit, limit_hit_return, move

ROWS = pd.DataFrame(
    {
        "exchange": ["XA", "XA", "XB"],
        "start": ["2010-01-01", "2013-01-15", "2010-01-01"],
        "end": ["2013-01-14", None, None],
        "band": [0.05, 0.07, 0.10],
        "source": ["toy notice 1", "toy notice 2", "toy notice 3"],
    }
)
TABLE = BandTable(ROWS)


# ---- the four rules in use across the studies ---------------------------------------------------
def test_rule_1_overnight_gap_strictly_above_7pct_log():
    ref = np.array([100.0, 100.0, 100.0])
    price = np.array([107.5, 107.0, 92.0])  # ln: +0.0723, +0.0677, -0.0834
    hit = limit_hit(ref, price, band=0.07, kind="log", side="both", inclusive=False)
    assert hit.tolist() == [True, False, True]


def test_rule_2_symmetric_rule_applies_the_same_test_to_both_legs():
    # overnight leg small, intraday leg limit-sized: caught only when the second leg is tested too
    prev_close, open_, close = 100.0, 101.0, 109.0
    assert not limit_hit(prev_close, open_, band=0.07)
    assert limit_hit(open_, close, band=0.07)


def test_rule_3_close_within_0_1pp_of_the_band_simple_return_inclusive_by_side():
    prev = np.array([100.0, 100.0, 100.0, 100.0])
    close = np.array([106.95, 106.8, 93.0, 93.2])  # +6.95%, +6.8%, -7.0%, -6.8%
    up = limit_hit(prev, close, band=0.07, tolerance=0.001, kind="simple", side="up", inclusive=True)
    down = limit_hit(prev, close, band=0.07, tolerance=0.001, kind="simple", side="down", inclusive=True)
    assert up.tolist() == [True, False, False, False]
    assert down.tolist() == [False, False, True, False]


def test_rule_3_threshold_is_exactly_0_069_not_0_06900000000000001():
    assert limit_hit_return(np.array([0.069]), 0.07, tolerance=0.001, inclusive=True).tolist() == [True]
    assert limit_hit_return(np.array([0.069]), 0.07, tolerance=0.001, inclusive=False).tolist() == [False]


def test_rule_4_beyond_dated_band_plus_1pp_from_a_table():
    dates = pd.to_datetime(["2012-06-01", "2012-06-01", "2014-06-02", "2014-06-02"])
    # band 5% in 2012 -> limit at 6%; band 7% in 2014 -> limit at 8%
    ref = np.full(4, 100.0)
    close = np.array([106.5, 105.5, 107.5, 108.5])  # +6.5%, +5.5%, +7.5%, +8.5%
    hit = limit_hit(ref, close, "XA", dates, bands=TABLE, tolerance=-0.01, kind="simple")
    assert hit.tolist() == [True, False, False, True]


def test_the_four_rules_disagree_on_one_move():
    # a +7.5% move: rule 1 (log 7.2% > 7%) yes; rule 3 (>= 6.9%, up) yes; rule 4 in 2014 (> 8%) no
    ref, px = 100.0, 107.5
    assert limit_hit(ref, px, band=0.07)
    assert limit_hit(ref, px, band=0.07, tolerance=0.001, kind="simple", side="up", inclusive=True)
    assert not limit_hit(ref, px, "XA", "2014-06-02", bands=TABLE, tolerance=-0.01, kind="simple")


# ---- arithmetic details -----------------------------------------------------------------------
def test_log_move_is_two_logs_not_log_of_ratio():
    ref, px = np.array([3.37, 11.13]), np.array([3.61, 10.5])
    assert (move(ref, px, "log") == np.log(px) - np.log(ref)).all()
    assert (move(ref, px, "simple") == px / ref - 1).all()


def test_nan_never_hits_and_bad_arguments_raise():
    assert limit_hit(np.array([np.nan, 100.0]), np.array([100.0, np.nan]), band=0.07).tolist() == [
        False,
        False,
    ]
    with pytest.raises(ValueError):
        limit_hit(100, 108)  # neither band nor table
    with pytest.raises(ValueError):
        limit_hit(100, 108, "XA", "2014-01-02", bands=TABLE, band=0.07)  # both
    with pytest.raises(ValueError):
        limit_hit(100, 108, bands=TABLE)  # table without exchange/date
    with pytest.raises(ValueError):
        limit_hit(100, 108, band=0.07, kind="percent")
    with pytest.raises(ValueError):
        limit_hit(100, 108, band=0.07, side="sideways")


# ---- band table -------------------------------------------------------------------------------
def test_lookup_picks_the_band_in_force_per_exchange_and_date():
    got = TABLE.lookup(["XA", "XA", "XA", "XB"], ["2013-01-14", "2013-01-15", "2020-01-01", "2015-05-05"])
    assert got.tolist() == [0.05, 0.07, 0.07, 0.10]
    assert TABLE.lookup("XB", ["2010-01-01", "2030-01-01"]).tolist() == [
        0.10,
        0.10,
    ]  # scalar exchange broadcasts


def test_lookup_outside_every_range_raises_or_gives_nan():
    with pytest.raises(KeyError):
        TABLE.lookup("XA", "2009-12-31")
    with pytest.raises(KeyError):
        TABLE.lookup("XC", "2012-01-01")
    assert np.isnan(TABLE.lookup("XA", "2009-12-31", on_missing="nan")).all()


def test_table_rejects_bad_rows():
    base = ROWS.copy()
    blank_start = base.copy()
    blank_start.loc[0, "start"] = None
    no_source = base.copy()
    no_source.loc[1, "source"] = " "
    overlap = base.copy()
    overlap.loc[0, "end"] = "2014-01-01"
    backwards = base.copy()
    backwards.loc[0, "end"] = "2009-01-01"
    zero = base.copy()
    zero.loc[2, "band"] = 0
    for bad in (blank_start, no_source, overlap, backwards, zero):
        with pytest.raises(ValueError):
            BandTable(bad)
    with pytest.raises(ValueError):
        BandTable(base.drop(columns=["source"]))
