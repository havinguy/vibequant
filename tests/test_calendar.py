import datetime as dt

import pandas as pd
import pytest

from vibequant.calendar import TradingCalendar, load_holidays, nth_weekday

# toy calendar: Mon-Fri 2024-02-05 .. 2024-02-23 minus a made-up break 2024-02-08 .. 2024-02-14
BREAK = pd.bdate_range("2024-02-08", "2024-02-14")
HOLIDAYS = pd.DataFrame({"date": BREAK, "source": "toy notice"})
CAL = TradingCalendar.from_holidays(HOLIDAYS, "2024-02-05", "2024-02-23")


def test_from_holidays_removes_weekends_and_holidays():
    got = [d.strftime("%m-%d") for d in CAL.days]
    assert got == ["02-05", "02-06", "02-07", "02-15", "02-16", "02-19", "02-20", "02-21", "02-22", "02-23"]


def test_next_and_prev_cross_the_break_and_weekends():
    assert CAL.next("2024-02-07") == pd.Timestamp("2024-02-15")
    assert CAL.prev("2024-02-15") == pd.Timestamp("2024-02-07")
    assert CAL.next("2024-02-16") == pd.Timestamp("2024-02-19")  # over a weekend
    assert CAL.next("2024-02-07", n=3) == pd.Timestamp("2024-02-19")
    assert CAL.prev("2024-02-20", n=2) == pd.Timestamp("2024-02-16")


def test_next_and_prev_accept_non_trading_dates_and_stay_strict():
    assert CAL.next("2024-02-10") == pd.Timestamp("2024-02-15")  # a break day
    assert CAL.prev("2024-02-10") == pd.Timestamp("2024-02-07")
    assert CAL.next("2024-02-15") == pd.Timestamp("2024-02-16")  # strictly after itself
    assert CAL.prev("2024-02-15") == pd.Timestamp("2024-02-07")


def test_next_and_prev_raise_at_the_ends():
    with pytest.raises(IndexError):
        CAL.next("2024-02-23")
    with pytest.raises(IndexError):
        CAL.prev("2024-02-05")
    with pytest.raises(ValueError):
        CAL.next("2024-02-05", n=0)


def test_gap_lengths():
    assert TradingCalendar.calendar_gap("2024-02-07", "2024-02-15") == 8
    assert (
        CAL.trading_gap("2024-02-07", "2024-02-15") == 0
    )  # consecutive sessions: the break is not trading days
    assert CAL.trading_gap("2024-02-06", "2024-02-15") == 1  # one session (02-07) skipped
    assert CAL.trading_gap("2024-02-05", "2024-02-23") == 8
    assert CAL.trading_gap("2024-02-09", "2024-02-12") == 0  # both inside the break


def test_from_observed_dates_dedupes_sorts_and_normalises():
    obs = ["2024-03-05 15:00", "2024-03-04", "2024-03-05", "2024-03-08"]
    cal = TradingCalendar.from_observed_dates(obs)
    assert [d.strftime("%m-%d") for d in cal.days] == ["03-04", "03-05", "03-08"]
    assert cal.is_trading_day("2024-03-08") and "2024-03-08" in cal
    assert not cal.is_trading_day("2024-03-06")
    assert len(cal) == 3
    with pytest.raises(ValueError):
        TradingCalendar.from_observed_dates([])


def test_from_holidays_accepts_plain_dates_and_a_csv(tmp_path):
    cal = TradingCalendar.from_holidays([dt.date(2024, 3, 6)], "2024-03-04", "2024-03-08")
    assert [d.day for d in cal.days] == [4, 5, 7, 8]
    f = tmp_path / "h.csv"
    HOLIDAYS.to_csv(f, index=False)
    assert load_holidays(f).equals(pd.DatetimeIndex(BREAK))


def test_holiday_table_rows_need_a_source_and_a_date():
    with pytest.raises(ValueError):
        load_holidays(pd.DataFrame({"date": ["2024-02-08"]}))
    with pytest.raises(ValueError):
        load_holidays(pd.DataFrame({"date": ["2024-02-08"], "source": [None]}))
    with pytest.raises(ValueError):
        load_holidays(pd.DataFrame({"date": ["2024-02-08", "2024-02-08"], "source": ["a", "b"]}))
    with pytest.raises(ValueError):
        load_holidays(pd.DataFrame({"date": [None], "source": ["a"]}))


def test_nth_weekday():
    assert nth_weekday(2024, 1, 3, 3) == dt.date(2024, 1, 18)  # third Thursday of January 2024
    assert nth_weekday(2024, 2, 4, 1) == dt.date(2024, 2, 2)  # first Friday
    assert nth_weekday(2024, 3, 0, 4) == dt.date(2024, 3, 25)  # fourth (last) Monday
    assert nth_weekday(2024, 3, 0, 5) == dt.date(
        2024, 4, 1
    )  # n past the month's last one rolls over; callers check the month
