"""Q41: numpy 2.5 deprecates the generic-unit timedelta ("will raise an error in the future").

pandas 2.3 builds one inside the keyword form ``pd.Timedelta(days=...)``. Our code uses explicit units; these tests fail if that specific
DeprecationWarning ever comes back from the library. On numpy < 2.5 the warning does not exist and the tests pass trivially; the "latest
deps" CI job (numpy 2.5.x) is where they bite.
"""

import datetime as dt
import warnings

import numpy as np
import pandas as pd
import pytest

from vibequant.calendar import TradingCalendar, nth_weekday
from vibequant.futures import expiry_of, missing_post_expiry_days, night_returns, roll_days, stitch
from vibequant.membership import (
    build_weights,
    cap_date,
    capping_factors,
    cutoff,
    eff_of_snapshot,
    first_monday,
    rebuild,
    review_effective_dates,
    rule_ad,
    third_wed,
)
from vibequant.returns import classify_nights, decompose

PATTERN = r".*generic' unit for NumPy timedelta"
NEW_NUMPY = np.lib.NumpyVersion(np.__version__) >= "2.5.0"
CAL = pd.bdate_range("2024-01-02", "2024-03-29").difference([pd.Timestamp("2024-02-15")])


def _frames():
    close = pd.Series(100.0 + np.arange(len(CAL)), index=CAL)
    f1 = pd.DataFrame(
        {"open": close.shift(1) + 1.0, "high": close + 1, "low": close - 1, "close": close, "volume": 10},
        index=CAL,
    )
    f1.iloc[0, 0] = 100.5
    f2 = pd.DataFrame({"close": close + 7.0}, index=CAL)
    return f1, f2


def _library_calls():
    f1, f2 = _frames()
    contracts = {(2024, k): f1.assign(close=f1.close + 1000 * k) for k in (1, 2, 3)}
    px = pd.DataFrame({f"S{i}": 100.0 + np.arange(len(CAL)) * (1 + i / 100) for i in range(12)}, index=CAL)
    mem = pd.DataFrame(
        {
            "effective_date": pd.Timestamp("2024-02-05"),
            "ticker": px.columns,
            "shares": 1000.0,
            "free_float": 100.0,
        }
    )
    return {
        "roll_days": lambda: roll_days(CAL),
        "expiry_of": lambda: expiry_of(2024, 2, CAL),
        "missing_post_expiry_days": lambda: missing_post_expiry_days(f1, CAL, f2),
        "stitch": lambda: stitch(contracts, CAL),
        "night_returns": lambda: night_returns(f1, f2),
        "third_wed": lambda: third_wed(2024, 1),
        "cutoff": lambda: cutoff("2024-03-04"),
        "cap_date": lambda: cap_date("2024-03-04", "2024-02-01"),
        "eff_of_snapshot": lambda: eff_of_snapshot("2024-01-15"),
        "first_monday": lambda: first_monday(2024, 2),
        "review_effective_dates": lambda: review_effective_dates([2024]),
        "rule_ad": lambda: rule_ad("R2025-07"),
        "nth_weekday": lambda: nth_weekday(2024, 1, 3, 3),
        "TradingCalendar": lambda: (
            TradingCalendar(CAL).next("2024-02-07"),
            TradingCalendar(CAL).prev("2024-02-07"),
            TradingCalendar(CAL).trading_gap("2024-02-01", "2024-02-20"),
        ),
        "classify_nights": lambda: classify_nights(pd.Series(CAL[:-1]), pd.Series(CAL[1:])),
        "decompose": lambda: decompose(f1.rename_axis("date").reset_index()),
        "capping_factors / rebuild / build_weights": lambda: (
            capping_factors(mem, px, data_start="2024-01-02"),
            rebuild(mem, px, px.index, data_start="2024-01-02"),
            build_weights(mem, px, data_start="2024-01-02"),
        ),
    }


def test_the_filter_really_turns_the_generic_unit_warning_into_an_error():
    """Guards the guard: raw numpy emits the warning on numpy >= 2.5 and the filter below makes it an error."""
    if not NEW_NUMPY:
        pytest.skip("numpy < 2.5 does not emit the warning")
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message=PATTERN, category=DeprecationWarning)
        with pytest.raises(DeprecationWarning):
            np.timedelta64(3)


@pytest.mark.parametrize("name", list(_library_calls()))
def test_no_library_function_triggers_the_generic_unit_warning(name):
    fn = _library_calls()[name]
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message=PATTERN, category=DeprecationWarning)
        fn()


def test_the_explicit_unit_rewrite_is_value_preserving():
    """The explicit-unit form is the same duration as the datetime form, and the dates the library computes are unchanged."""
    assert pd.Timedelta(3, unit="D") == dt.timedelta(days=3)
    t = pd.Timestamp(2024, 1, 1)
    assert t + pd.Timedelta(14, unit="D") == pd.Timestamp(2024, 1, 15) and t - pd.Timedelta(
        5, unit="D"
    ) == pd.Timestamp(2023, 12, 27)
    assert third_wed(2024, 1) == pd.Timestamp("2024-01-17") and cutoff("2024-03-04") == pd.Timestamp(
        "2024-01-17"
    )
    assert list(roll_days(CAL)) == [
        pd.Timestamp("2024-01-19"),
        pd.Timestamp("2024-02-16"),
        pd.Timestamp("2024-03-22"),
    ]
