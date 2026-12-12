"""Synthetic series only: every price below was typed by hand, with answers worked out by hand."""

import numpy as np
import pandas as pd
import pytest

from vibequant.integrity import flag_suspicious, quality_flags
from vibequant.returns import (
    classify_nights,
    decompose,
    drop_limit_gaps,
    drop_suspicious_open,
    exclude_years,
    leg_stats,
    leg_summary,
    limit_size_gap,
    one_day_only,
)


def frame(rows):
    return pd.DataFrame(rows, columns=["date", "open", "close"]).assign(
        date=lambda d: pd.to_datetime(d["date"])
    )


# Fri 2024-02-02, Mon 2024-02-05 (weekend), Tue, Wed 2024-02-07, then a Tet break to Thu 2024-02-15
TET = frame(
    [
        ("2024-02-01", 100.0, 100.0),  # Thu: first row, no previous close
        ("2024-02-02", 101.0, 102.0),  # Fri: one-day night
        ("2024-02-05", 103.0, 104.0),  # Mon: weekend night (3 days)
        ("2024-02-06", 104.0, 105.0),  # Tue: one-day night
        ("2024-02-07", 106.0, 106.0),  # Wed: one-day night
        ("2024-02-15", 107.0, 108.0),  # Thu: Tet night (8 days)
    ]
)


def test_decompose_legs_match_hand_values():
    d = decompose(TET)
    assert len(d) == 5  # the first row has no previous close and is dropped
    row = d.iloc[0]  # night into Fri 2024-02-02: prev close 100, open 101, close 102
    assert row["r_overnight"] == pytest.approx(np.log(101 / 100), abs=1e-15)
    assert row["r_intraday"] == pytest.approx(np.log(102 / 101), abs=1e-15)
    assert row["r_cc"] == pytest.approx(np.log(102 / 100), abs=1e-15)
    assert (d["r_overnight"] + d["r_intraday"] - d["r_cc"]).abs().max() < 1e-15


def test_planted_tet_gap_and_weekend_are_visible_in_gap_days_and_labels():
    d = decompose(TET)
    assert d["gap_days"].tolist() == [1, 3, 1, 1, 8]
    assert d["prev_date"].iloc[-1] == pd.Timestamp("2024-02-07")
    assert d["prev_close"].iloc[-1] == 106.0
    kinds = classify_nights(d["prev_date"], d["date"])
    assert kinds.tolist() == ["one_day", "weekend", "one_day", "one_day", "holiday"]


def test_first_night_keeps_its_previous_date_and_close():
    """The first-night bug in miniature: take prev_date/prev_close after dropping row 0 and the night is lost."""
    raw = frame([("2024-03-04", 50.0, 51.0), ("2024-03-05", 52.0, 53.0), ("2024-03-06", 53.0, 54.0)])
    d = decompose(raw)
    assert d["date"].iloc[0] == pd.Timestamp("2024-03-05")
    assert d["prev_date"].iloc[0] == pd.Timestamp("2024-03-04")  # taken from the raw series
    assert d["prev_close"].iloc[0] == 51.0
    assert d["gap_days"].iloc[0] == 1

    # the wrong order: decompose first, then shift. The first surviving night has no previous date or close.
    wrong = decompose(raw[["date", "open", "close"]])
    wrong = wrong.assign(prev_date=wrong["date"].shift(1), prev_close=wrong["close"].shift(1))
    assert pd.isna(wrong["prev_date"].iloc[0]) and pd.isna(wrong["prev_close"].iloc[0])
    assert len(one_day_only(d)) == 2  # ours keeps both nights as one-day nights


def test_decompose_sorts_and_does_not_mutate_input():
    shuffled = TET.sample(frac=1, random_state=3)
    before = shuffled.copy()
    out = decompose(shuffled)
    pd.testing.assert_frame_equal(shuffled, before)
    assert out["date"].is_monotonic_increasing


def test_classify_nights_other_and_holiday_table():
    prev = pd.Series(pd.to_datetime([None, "2024-02-07", "2024-02-02", "2024-02-09"]))
    date = pd.Series(pd.to_datetime(["2024-02-01", "2024-02-15", "2024-02-06", "2024-02-09"]))
    # NaT (no previous night), 8-day gap, 4-day gap that starts on a Friday, and a zero-day gap
    plain = classify_nights(prev, date)
    assert plain.tolist() == ["other", "holiday", "holiday", "other"]
    # with a holiday table: the Tet gap contains a weekday holiday, the 4-day gap contains none -> a data hole
    with_table = classify_nights(prev, date, holidays=["2024-02-12", "2024-02-13"])
    assert with_table.tolist() == ["other", "holiday", "other", "other"]


def test_classify_nights_keeps_the_index_of_the_date_series():
    d = decompose(TET)
    dates, prevs = d["date"].set_axis(range(10, 15)), d["prev_date"].set_axis(range(10, 15))
    assert list(classify_nights(prevs, dates).index) == list(range(10, 15))


def test_planted_fake_open_is_flagged_and_dropped():
    raw = frame(
        [
            ("2024-04-01", 100.0, 100.0),
            ("2024-04-02", 100.5, 101.0),
            ("2024-04-03", 101.0, 102.0),  # open == previous close: planted fake open
            ("2024-04-04", 102.5, 103.0),
        ]
    ).assign(high=0.0, low=0.0, volume=1)
    f = flag_suspicious(raw)
    assert f["open_suspicious"].tolist() == [False, False, True, False]
    d = decompose(f)
    assert quality_flags(d)["open_eq_prev_close_pct"] == pytest.approx(100 / 3)
    clean = drop_suspicious_open(d)
    assert clean["date"].tolist() == [pd.Timestamp("2024-04-02"), pd.Timestamp("2024-04-04")]
    with pytest.raises(KeyError):
        drop_suspicious_open(decompose(raw))


def test_exclude_years_and_limit_gap_filters():
    raw = frame(
        [
            ("2020-12-30", 100.0, 100.0),
            ("2020-12-31", 100.5, 101.0),
            ("2021-01-04", 109.0, 110.0),  # +7.6% open: limit-sized overnight gap
            ("2021-01-05", 110.5, 90.0),  # -18.5% intraday
            ("2022-01-04", 90.5, 91.0),
        ]
    )
    d = decompose(raw)
    assert exclude_years(d, [2021])["date"].dt.year.tolist() == [2020, 2022]
    assert limit_size_gap(d).tolist() == [False, True, False, False]  # overnight leg only
    both = limit_size_gap(d, legs=("r_overnight", "r_intraday"))
    assert both.tolist() == [False, True, True, False]
    assert len(drop_limit_gaps(d)) == 3
    assert len(drop_limit_gaps(d, legs=("r_overnight", "r_intraday"))) == 2


def test_one_day_only_drops_weekend_and_holiday_nights():
    d = decompose(TET)
    assert one_day_only(d)["date"].dt.strftime("%m-%d").tolist() == ["02-02", "02-06", "02-07"]


def test_leg_stats_hand_values():
    r = pd.Series([0.01, -0.02, 0.03, 0.00])
    s = leg_stats(r)
    assert s["n"] == 4
    assert s["mean_daily_%"] == pytest.approx(0.5)
    assert s["sd_daily_%"] == pytest.approx(np.std([1, -2, 3, 0], ddof=1))
    assert s["t_stat"] == pytest.approx(0.005 / (np.std([0.01, -0.02, 0.03, 0.0], ddof=1) / 2))
    assert s["cum_log_%"] == pytest.approx(2.0)
    assert s["hit_rate_%"] == pytest.approx(50.0)
    assert s["ann_mean_%"] == pytest.approx(0.005 * 252 * 100)


def test_leg_summary_has_three_legs():
    t = leg_summary(decompose(TET), "TOY", "all")
    assert t["leg"].tolist() == ["overnight", "intraday", "cc"]
    assert set(t["symbol"]) == {"TOY"} and (t["n"] == 5).all()


def test_gap_count_depends_on_the_frame_it_gets_so_filter_order_is_the_callers():
    raw = frame(
        [
            ("2020-12-30", 100.0, 100.0),
            ("2020-12-31", 100.5, 101.0),
            ("2021-01-04", 109.0, 110.0),  # limit-sized overnight gap in 2021
            ("2022-01-04", 110.5, 111.0),
            ("2022-01-05", 120.0, 121.0),  # limit-sized overnight gap in 2022
        ]
    )
    d = decompose(raw)
    count_then_exclude = int(limit_size_gap(d).sum())  # counts both years' gaps
    exclude_then_count = int(limit_size_gap(exclude_years(d, [2021])).sum())  # counts only the kept years
    assert (count_then_exclude, exclude_then_count) == (2, 1)
    # the nights that survive are the same either way
    assert len(exclude_years(d, [2021])) == 3
