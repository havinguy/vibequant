"""Synthetic calendars and contracts only; every expected value below was worked out by hand."""

import numpy as np
import pandas as pd
import pytest

from vibequant.futures import (
    RepairError,
    expiry_of,
    front_match,
    krx_code,
    missing_post_expiry_days,
    night_returns,
    repair,
    roll_days,
    stitch,
)

# Mon-Fri 2024-01-02 .. 2024-03-29, with Thu 2024-02-15 (the third Thursday of February) a holiday
CAL = pd.bdate_range("2024-01-02", "2024-03-29").difference([pd.Timestamp("2024-02-15")])
OHLCV = ["open", "high", "low", "close", "volume"]


def contract_frame(k, cal=CAL):
    """Constant-price contract bars: close 1000*k, open 1000*k - 1, high +1, low -2, volume 100*k."""
    c = 1000.0 * k
    return pd.DataFrame(
        {"open": c - 1, "high": c + 1, "low": c - 2, "close": c, "volume": 100 * k}, index=cal
    )


CONTRACTS = {(2024, 1): contract_frame(1), (2024, 2): contract_frame(2), (2024, 3): contract_frame(3)}


def test_expiry_is_the_third_thursday_or_the_trading_day_before_it():
    assert expiry_of(2024, 1, CAL) == pd.Timestamp("2024-01-18")
    assert expiry_of(2024, 2, CAL) == pd.Timestamp("2024-02-14")  # third Thursday is a holiday -> Wednesday
    assert expiry_of(2024, 3, CAL) == pd.Timestamp("2024-03-21")


def test_roll_days_across_an_expiry_including_a_holiday_third_thursday():
    got = roll_days(CAL)
    assert list(got) == [pd.Timestamp("2024-01-19"), pd.Timestamp("2024-02-16"), pd.Timestamp("2024-03-22")]
    # the February roll day is the first trading day after the Wednesday expiry, a day later than a plain Friday roll
    assert pd.Timestamp("2024-02-15") not in CAL


def test_roll_days_on_a_series_missing_the_post_expiry_bar_books_the_roll_one_day_late():
    """Why roll_days needs a complete trading calendar: the roll day is the next date *in* the dates passed."""
    holed = CAL.difference([pd.Timestamp("2024-02-16")])  # the February post-expiry day has no bar
    assert pd.Timestamp("2024-02-16") in roll_days(CAL)
    got = roll_days(holed)
    assert (
        pd.Timestamp("2024-02-16") not in got and pd.Timestamp("2024-02-19") in got
    )  # booked on the following Monday
    assert "complete trading calendar" in roll_days.__doc__


def test_roll_days_skips_months_whose_third_thursday_is_outside_the_dates():
    short = CAL[(CAL >= "2024-01-22") & (CAL <= "2024-02-20")]
    assert list(roll_days(short)) == [pd.Timestamp("2024-02-16")]


def test_krx_code_known_range_and_clear_errors():
    assert krx_code(2026, 1) == "41I1G1000"
    assert krx_code(2026, 10) == "41I1GA000"
    assert krx_code(2027, 12) == "41I1HC000"
    with pytest.raises(ValueError, match="no KRX year code"):
        krx_code(2028, 1)
    with pytest.raises(ValueError, match="month"):
        krx_code(2026, 13)


def test_stitch_picks_the_contract_with_the_next_expiry():
    s = stitch(CONTRACTS, CAL, label=lambda ym: f"C{ym[1]}")
    assert s.loc["2024-01-18", ["contract", "close"]].tolist() == [
        "C1",
        1000.0,
    ]  # expiry day: still the old contract
    assert s.loc["2024-01-19", ["contract", "close"]].tolist() == ["C2", 2000.0]  # roll day: next contract
    assert s.loc["2024-02-14", "contract"] == "C2" and s.loc["2024-02-16", "contract"] == "C3"
    assert s.loc["2024-03-21", "contract"] == "C3"
    assert pd.Timestamp("2024-03-22") not in s.index  # no later contract exists: skipped, not filled
    assert list(s.columns) == ["contract", "open", "high", "low", "close", "volume"]


def test_stitch_skips_a_date_the_front_contract_has_no_bar_on_and_honours_the_window():
    holed = dict(CONTRACTS)
    holed[(2024, 2)] = CONTRACTS[(2024, 2)].drop(pd.Timestamp("2024-02-01"))
    s = stitch(holed, CAL, "2024-01-30", "2024-02-02")
    assert list(s.index) == [
        pd.Timestamp("2024-01-30"),
        pd.Timestamp("2024-01-31"),
        pd.Timestamp("2024-02-02"),
    ]
    # months= makes the rule independent of which contracts you hold: with February missing, nothing stitches after expiry
    s2 = stitch({(2024, 1): CONTRACTS[(2024, 1)]}, CAL, months=[(2024, 1), (2024, 2)])
    assert s2.index.max() == pd.Timestamp("2024-01-18")
    assert stitch({}, CAL).empty


def front_with_planted_gap():
    front = stitch(CONTRACTS, CAL, label=lambda ym: f"C{ym[1]}")
    f1 = front.drop(columns="contract").drop(pd.Timestamp("2024-02-16"))  # the February roll day is missing
    return front, f1


def test_missing_post_expiry_days_finds_the_planted_gap():
    _front, f1 = front_with_planted_gap()
    t = missing_post_expiry_days(f1, CAL)
    assert t.set_index("post_expiry_day").in_f1.to_dict() == {
        pd.Timestamp("2024-01-19"): True,
        pd.Timestamp("2024-02-16"): False,
    }  # March's post-expiry day is past f1's last bar


def test_repair_inserts_the_missing_post_expiry_row_and_logs_it():
    front, f1 = front_with_planted_gap()
    f2 = contract_frame(
        3
    )  # the second-month series already carries the new front contract on the missing day
    rep, ins = repair(
        f1, front, CAL, f2, original_label="orig", source_label=lambda t, c, same: f"{c}|{t:%m-%d}|{same}"
    )
    assert len(rep) == len(f1) + 1 and len(ins) == 1
    t = pd.Timestamp("2024-02-16")
    assert ins.index[0] == t
    assert ins.loc[t, ["open", "high", "low", "close", "volume"]].tolist() == [
        2999.0,
        3001.0,
        2998.0,
        3000.0,
        300,
    ]
    assert ins.loc[t, "source"] == "C3|02-16|True"
    assert rep.loc[pd.Timestamp("2024-02-14"), "source"] == "orig"
    assert list(rep.columns) == ["open", "high", "low", "close", "volume", "open_suspicious", "source"]
    assert rep.index.is_monotonic_increasing
    # open_suspicious is recomputed over the repaired series: the inserted bar opens at 2999, the day before closed at 2000
    assert not bool(rep.loc[t, "open_suspicious"])
    # nothing is filled elsewhere: the original rows are unchanged
    pd.testing.assert_frame_equal(rep.loc[f1.index, OHLCV], f1[OHLCV])
    # default label is source-neutral and says whether the cross-check had a second-month bar
    _, ins2 = repair(f1, front, CAL, None)
    assert ins2.loc[t, "source"] == "contract C3 (1D); no cross-check (no F2M bar)"
    _, ins3 = repair(f1, front, CAL, f2)
    assert "cross-check F2M identical OHLCV" in ins3.loc[t, "source"]


def test_repair_refuses_a_front_series_that_does_not_validate():
    front, f1 = front_with_planted_gap()
    wrong = front.assign(close=front["close"] + 5.0)  # every overlapping close is 5 points off
    assert front_match(wrong, f1)["close_match"] == 0.0
    with pytest.raises(RepairError, match="need >= 0.99"):
        repair(f1, wrong, CAL)
    with pytest.raises(RepairError):
        repair(f1, front.iloc[0:0], CAL)  # no overlap at all


def test_repair_leaves_a_missing_day_alone_when_the_front_series_has_no_bar_there():
    front, f1 = front_with_planted_gap()
    rep, ins = repair(f1, front.drop(pd.Timestamp("2024-02-16")), CAL)
    assert ins.empty and len(rep) == len(f1)


def night_frames():
    cal = pd.bdate_range("2024-01-02", "2024-02-29").difference([pd.Timestamp("2024-02-15")])
    close = pd.Series(100.0 + np.arange(len(cal)), index=cal)
    f1 = pd.DataFrame({"close": close, "open": close.shift(1) + 1.0}, index=cal)
    f1.iloc[0, f1.columns.get_loc("open")] = 100.5
    f2 = pd.DataFrame({"close": close + 7.0}, index=cal)  # second month trades 7 points above
    return cal, f1, f2


def test_gross_night_returns_across_a_roll_night_use_the_second_month_close_as_entry():
    cal, f1, f2 = night_frames()
    n = night_returns(f1, f2)
    assert len(n) == len(cal) - 1 and n.index[0] == cal[1]  # first row dropped
    plain = pd.Timestamp("2024-01-10")
    prev = f1.close.shift(1)[plain]
    assert n.loc[plain, "r_gross"] == pytest.approx(f1.open[plain] / prev - 1, abs=1e-15)
    roll = pd.Timestamp("2024-01-19")  # first day after the 2024-01-18 expiry
    assert bool(n.loc[roll, "is_roll"]) and int(n.is_roll.sum()) == 2
    entry = f2.close.shift(1)[roll]  # previous F2M close, not the previous F1M close
    assert n.loc[roll, "entry"] == entry != f1.close.shift(1)[roll]
    assert n.loc[roll, "r_gross"] == pytest.approx(f1.open[roll] / entry - 1, abs=1e-15)
    assert n.loc[roll, "fut_on"] == pytest.approx(np.log(f1.open[roll] / entry), abs=1e-15)
    assert n.loc[plain, "fut_id"] == pytest.approx(np.log(f1.close[plain] / f1.open[plain]), abs=1e-15)


def test_night_returns_labels_nights_and_keeps_the_first_nights_previous_date():
    cal, f1, f2 = night_frames()
    n = night_returns(f1, f2)
    assert n.loc["2024-01-03", "prev_date"] == cal[0]  # taken from the raw series before row 0 is dropped
    assert n.loc["2024-01-08", "night_kind"] == "weekend" and n.loc["2024-01-08", "gap_days"] == 3
    assert n.loc["2024-02-16", "night_kind"] == "holiday"  # Wed 14 -> Fri 16 (the 15th is a holiday)
    assert n.loc["2024-01-09", "night_kind"] == "one_day"
    # days to expiry: rows between the night's date and the next expiry (2024-01-18); expiry itself is 0
    assert n.loc["2024-01-17", "dte"] == 1 and n.loc["2024-01-18", "dte"] == 0
    assert bool(n.loc["2024-01-17", "near_expiry"]) and bool(n.loc["2024-01-19", "near_expiry"])
    assert not bool(n.loc["2024-01-10", "near_expiry"])


def test_a_roll_night_without_second_month_history_is_uninvested_not_zero():
    _cal, f1, f2 = night_frames()
    n = night_returns(f1, f2.drop(pd.Timestamp("2024-01-18")))  # no F2M close the night before the roll
    roll = pd.Timestamp("2024-01-19")
    assert (
        not bool(n.loc[roll, "invested"])
        and np.isnan(n.loc[roll, "r_gross"])
        and np.isnan(n.loc[roll, "fut_on"])
    )
    assert n.invested.sum() == len(n) - 1
    assert n.r_gross.count() == n.invested.sum()  # the mean is over invested nights only


def test_night_returns_documents_that_uninvested_nights_are_nan_not_zero():
    doc = night_returns.__doc__
    assert "NaN, not 0.0" in doc and "deliberate" in doc
