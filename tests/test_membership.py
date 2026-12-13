"""Synthetic tables, prices and groups only."""

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from vibequant.membership import (
    TableError,
    apply_changes,
    build_weights,
    cap_date,
    cap_factors,
    capping_factors,
    cutoff,
    eff_of_snapshot,
    ff_round,
    first_monday,
    members,
    rebuild,
    review_effective_dates,
    rule_ad,
    third_wed,
    validate_rebuild,
    validate_table,
)

D1, D2, D3 = "2024-02-05", "2024-05-06", "2024-08-05"


def snap(date, tickers, **extra):
    return pd.DataFrame(
        {
            "effective_date": date,
            "ticker": tickers,
            "shares": 1000,
            "free_float": 50.0,
            "source": "base",
            **extra,
        }
    )


BASE = snap(D1, ["AAA", "BBB", "CCC"])
CHANGES = pd.DataFrame(
    {
        "effective_date": [D2, D2, D3, D3],
        "ticker": ["BBB", "DDD", "AAA", "EEE"],
        "action": ["drop", "add", "drop", "add"],
        "source": ["notice 1", "notice 1", "notice 2", "notice 2"],
    }
)


# ---- members / apply_changes ---------------------------------------------------------------------
def test_members_across_a_change_date():
    chained = pd.concat([BASE, apply_changes(BASE, CHANGES)], ignore_index=True)
    assert members(chained, "2024-02-05") == ["AAA", "BBB", "CCC"]  # on the first effective date
    assert members(chained, "2024-05-05") == ["AAA", "BBB", "CCC"]  # the day before the change
    assert members(chained, "2024-05-06") == ["AAA", "CCC", "DDD"]  # on the change date
    assert members(chained, "2024-07-31") == ["AAA", "CCC", "DDD"]
    assert members(chained, "2025-01-01") == ["CCC", "DDD", "EEE"]  # after the last one
    with pytest.raises(KeyError, match="no snapshot on or before 2024-02-04"):
        members(chained, "2024-02-04")


def test_apply_changes_carries_columns_and_blanks_new_names():
    new = apply_changes(BASE, CHANGES)
    d2 = new[new.effective_date == D2].set_index("ticker")
    assert sorted(d2.index) == ["AAA", "CCC", "DDD"]
    assert d2.loc["AAA", "shares"] == 1000 and d2.loc["AAA", "source"] == "base"  # carried over
    assert (
        np.isnan(d2.loc["DDD", "shares"]) and d2.loc["DDD", "source"] == "notice 1"
    )  # new name: blanks + its source
    assert sorted(new.effective_date.unique()) == [pd.Timestamp(D2), pd.Timestamp(D3)]  # new snapshots only


def test_apply_changes_can_start_from_an_earlier_snapshot_and_select_an_index():
    later = pd.concat([BASE, snap(D3, ["AAA", "CCC", "ZZZ"])])
    off = pd.DataFrame(
        {"effective_date": ["2024-06-03"], "ticker": ["BBB"], "action": ["drop"], "source": ["notice x"]}
    )
    got = apply_changes(later, off, from_date=D1)  # off-cycle change applied to the February phase
    assert sorted(got.ticker) == ["AAA", "CCC"] and got.effective_date.iloc[0] == pd.Timestamp("2024-06-03")
    two = pd.concat([BASE.assign(index="X"), snap(D1, ["ZZZ"]).assign(index="Y")])
    ch = CHANGES.assign(index="X")
    assert set(apply_changes(two, ch, index="X").ticker) <= {"AAA", "CCC", "DDD", "EEE"}


def test_a_change_row_with_a_missing_source_must_raise():
    for bad in (None, "", "  "):
        ch = CHANGES.copy()
        ch.loc[1, "source"] = bad
        with pytest.raises(ValueError, match="needs a source"):
            apply_changes(BASE, ch)
    with pytest.raises(ValueError, match="missing column"):
        apply_changes(BASE, CHANGES.drop(columns="source"))
    with pytest.raises(ValueError, match="action"):
        apply_changes(BASE, CHANGES.assign(action="swap"))


def test_apply_changes_rejects_impossible_changes():
    drop_ghost = pd.DataFrame(
        {"effective_date": [D2], "ticker": ["ZZZ"], "action": ["drop"], "source": ["n"]}
    )
    with pytest.raises(TableError, match="non-member"):
        apply_changes(BASE, drop_ghost)
    add_twice = pd.DataFrame({"effective_date": [D2], "ticker": ["AAA"], "action": ["add"], "source": ["n"]})
    with pytest.raises(TableError, match="existing member"):
        apply_changes(BASE, add_twice)


# ---- validate_table ------------------------------------------------------------------------------
def test_validate_table_passes_and_catches_29_names_and_a_duplicate():
    names = [f"T{i:02d}" for i in range(30)]
    good = pd.concat([snap(D1, names), snap(D2, names[1:] + ["NEW"])])
    assert validate_table(good, 30) is None
    short = pd.concat([snap(D1, names), snap(D2, names[:29])])  # 29 names on the second date
    with pytest.raises(TableError, match=r"2024-05-06: 29 rows, 29 distinct"):
        validate_table(short, 30)
    dup = pd.concat([snap(D1, names), snap(D2, names[:29] + [names[0]])])  # 30 rows but only 29 distinct
    with pytest.raises(TableError, match=r"2024-05-06: 30 rows, 29 distinct"):
        validate_table(dup, 30)


def test_validate_table_disjointness_and_index_selection():
    a = snap(D1, ["A1", "A2"])
    b = snap(D1, ["B1", "A2"])  # A2 is in both
    assert validate_table(a, 2) is None
    with pytest.raises(TableError, match="not disjoint"):
        validate_table(b, 2, disjoint_from=a)
    assert validate_table(snap(D1, ["B1", "B2"]), 2, disjoint_from=a) is None
    both = pd.concat([a.assign(index="X"), snap(D1, ["C1", "C2", "C3"]).assign(index="Y")])
    assert validate_table(both, 2, index="X") is None
    with pytest.raises(TableError):
        validate_table(both, 2, index="Y")


# ---- schedule ------------------------------------------------------------------------------------
def test_review_schedule_dates():
    assert first_monday(2024, 2) == pd.Timestamp("2024-02-05")
    assert first_monday(2024, 4) == pd.Timestamp("2024-04-01")  # the 1st is already a Monday
    assert eff_of_snapshot("2024-01-15") == pd.Timestamp("2024-02-05")
    assert eff_of_snapshot("2024-04-15") == pd.Timestamp("2024-05-06")
    assert eff_of_snapshot("2023-10-16") == pd.Timestamp("2023-11-06")
    with pytest.raises(ValueError, match="Jan, Apr, Jul or Oct"):
        eff_of_snapshot("2024-03-15")
    assert review_effective_dates([2024], months=(2, 8)) == [
        pd.Timestamp("2024-02-05"),
        pd.Timestamp("2024-08-05"),
    ]


def test_rule_ad_names_the_rule_version_it_encodes():
    assert rule_ad("R2024-07") == (dt.date(2024, 7, 15), "3rd Monday (rules <=v3.x)")
    assert rule_ad("R2025-01") == (
        dt.date(2025, 1, 20),
        "3rd Monday (rules <=v3.x)",
    )  # last review under the old rule
    assert rule_ad("R2025-07") == (dt.date(2025, 7, 16), "3rd Wednesday (rules v4.0)")
    assert rule_ad("OC2026-05") == (None, "off-cycle: no calendar rule")
    assert "Decision 747/QĐ-SGDHCM" in rule_ad.__doc__  # v4.0 cited by the sourcing track


def test_cap_date_rule_and_data_start_floor():
    assert third_wed(2024, 1) == pd.Timestamp("2024-01-17")
    assert cutoff("2024-03-04") == pd.Timestamp(
        "2024-01-17"
    )  # d - 5 days = Feb 28 -> latest third Wed of Jan/Apr/Jul/Oct
    assert cutoff("2024-05-06") == pd.Timestamp("2024-04-17")
    assert cap_date("2024-03-04") == pd.Timestamp("2024-01-17")
    assert cap_date("2024-03-04", "2024-02-01") == pd.Timestamp(
        "2024-02-01"
    )  # floored at the first date with prices
    for f in (cutoff, cap_date, eff_of_snapshot):  # no HOSE text found for these rules
        assert "citation pending" in f.__doc__
    assert "529/QĐ-SGDHCM" in ff_round.__doc__ and 'mode="nearest"' in ff_round.__doc__


def test_ff_round():
    # nearest: overnight-effect's rule
    assert [ff_round(x, mode="nearest") for x in (14.4, 14.6, 15, 17.4, 17.6)] == [
        14.0,
        15.0,
        15.0,
        15.0,
        20.0,
    ]
    # up (default): HOSE v2.3 section 3.3.5 as amended 2019: <= 15% up in 1% steps, above 15% up in 5% steps
    assert [ff_round(x) for x in (13.55, 14.0, 14.01, 15, 15.01, 17.4, 20, 20.01, 99.9, 4.2)] == [
        14.0,
        14.0,
        15.0,
        15.0,
        20.0,
        20.0,
        20.0,
        25.0,
        100.0,
        5.0,
    ]
    assert ff_round(55.0000000001) == 55.0  # float noise does not jump a step
    assert ff_round(13.55) == ff_round(13.55, mode="up")
    with pytest.raises(ValueError, match="mode"):
        ff_round(10, mode="down")


# ---- capping -------------------------------------------------------------------------------------
def weights(m, groups):
    c = cap_factors(m, [f"S{i}" for i in range(len(m))], groups)
    w = c * np.asarray(m, float)
    return c, w / w.sum()


def test_cap_factors_bind_a_single_stock_at_10_percent():
    m = [100.0] + [10.0] * 10  # the first stock would be 50%
    c, w = weights(m, [""] * 11)
    assert w[0] == pytest.approx(0.10, abs=1e-9)
    assert np.allclose(w[1:], 0.09)  # the rest share the other 90% equally
    assert c.max() == 1.0 and c[1:].min() == c[1:].max() == 1.0 and c[0] < 1.0


def test_cap_factors_bind_a_related_group_at_15_percent():
    m = [20.0, 20.0] + [5.0] * 12  # the two related names are 40% together
    c, w = weights(m, ["G", "G"] + [""] * 12)
    assert w[:2].sum() == pytest.approx(0.15, abs=1e-9)
    assert w[0] == pytest.approx(w[1]) == pytest.approx(0.075, abs=1e-9)  # one common factor per group
    assert c[0] == c[1] < 1.0
    assert np.allclose(w[2:], 0.85 / 12) and w[2:].max() < 0.10


def test_cap_factors_cut_a_member_above_10_percent_inside_a_capped_group():
    m = [30.0, 3.0] + [
        3.0
    ] * 22  # group (first two names): 33/(30+3+66) = 33.3%; first name alone would be 30.3%
    _, w = weights(m, ["G", "G"] + [""] * 22)
    assert w[0] == pytest.approx(0.10, abs=1e-9)  # the single-name cap applies inside the group
    # the group total is held at 15% while the cap is applied and then renormalised with everyone else, so it ends a little under
    assert 0.14 < w[:2].sum() < 0.151
    assert w[1] > 0.04  # the second member took the excess the first one gave up


def test_cap_factors_without_groups_and_nothing_to_cap_gives_ones():
    c, _ = weights([10.0] * 10, [""] * 10)  # ten equal names are exactly 10% each
    assert np.allclose(c, 1.0)


def prices_and_members(n=10):
    days = pd.bdate_range("2024-02-01", "2024-02-09")
    r = np.arange(n) / 100.0  # day 1 returns 0%, 1%, ... (n-1)%
    p = pd.DataFrame(100.0, index=days, columns=[f"S{i}" for i in range(n)])
    p.iloc[1:] = 100.0 * (1 + r)
    p.iloc[2:] = p.iloc[1:2].to_numpy() * (1 + r[::-1])  # day 2: the reverse returns on the day-1 price
    mem = pd.DataFrame(
        {
            "effective_date": pd.Timestamp("2024-02-01"),
            "ticker": p.columns,
            "shares": 1000.0,
            "free_float": 100.0,
        }
    )
    return days, p, mem


def test_rebuild_matches_the_hand_formula():
    days, p, mem = prices_and_members()
    R = rebuild(mem, p, days, data_start="2024-02-01", variant="A")
    # day 1: all prior prices equal -> equal weights -> plain mean of returns 0.045
    assert R.rec.iloc[0] == pytest.approx(0.045, abs=1e-12)
    # day 2: weights are day-1 prices: sum(p2 - p1) / sum(p1)
    assert R.rec.iloc[1] == pytest.approx((p.iloc[2].sum() - p.iloc[1].sum()) / p.iloc[1].sum(), abs=1e-12)
    assert (R.n_missing == 0).all() and (R.basket == pd.Timestamp("2024-02-01")).all()
    pub = p.sum(axis=1)  # a published level series
    R2 = rebuild(mem, p, days, data_start="2024-02-01", published=pub)
    assert R2.pub.iloc[1] == pytest.approx(pub.iloc[2] / pub.iloc[1] - 1)


def test_capping_factors_use_the_group_table_the_caller_supplies():
    _days, p, mem = prices_and_members()
    p.iloc[:, 0] *= 40  # one big name: 40/(40+9) = 81% of the free-float cap
    f = capping_factors(mem, p, data_start="2024-02-01")
    c = f[pd.Timestamp("2024-02-01")]
    assert c["S0"] < 1.0 and (c.drop("S0") > c["S0"]).all()
    f_grouped = capping_factors(mem, p, {"S0": "G", "S1": "G"}, data_start="2024-02-01")
    assert not np.allclose(f_grouped[pd.Timestamp("2024-02-01")], c)  # a group changes the factors
    with pytest.raises(KeyError, match="no price column"):
        capping_factors(mem.assign(ticker="ZZZ"), p, data_start="2024-02-01")


def test_uncappable_date_gets_unit_factors_when_a_price_is_missing():
    _days, p, mem = prices_and_members()
    p.iloc[:, 3] = np.nan
    c = capping_factors(mem, p, data_start="2024-02-01")[pd.Timestamp("2024-02-01")]
    assert (c == 1.0).all()


def test_build_weights_returns_shares_free_float_and_factor_and_drops_unpriced_names():
    _days, p, mem = prices_and_members(30)
    p.iloc[:, 0] *= 40
    p["S29"] = np.nan  # never priced
    w = build_weights(mem, p, data_start="2024-02-01", variant="A")
    ws = w[pd.Timestamp("2024-02-01")]
    assert "S29" not in ws.index and len(ws) == 29
    assert ws["S1"] == pytest.approx(
        1000 * 100 / 100 * 1.0
    )  # shares x free float / 100 x factor (S1 is uncapped here)
    assert ws["S0"] < ws["S1"]  # the big name is capped
    latest = pd.Series({"S1": 2000.0})
    wb = build_weights(mem, p, data_start="2024-02-01", variant="B", latest_shares=latest)
    assert wb[pd.Timestamp("2024-02-01")]["S1"] == pytest.approx(
        2000 * 1.0
    )  # variant B uses the latest shares


def test_validate_rebuild_hand_values():
    e = np.array([1e-4, -1e-4, 2e-4])
    pub = pd.Series([0.01, -0.02, 0.005])
    R = pd.DataFrame({"rec": pub + e, "pub": pub})
    R.loc[3] = [np.nan, 0.01]  # a day without a rebuilt return is dropped
    v = validate_rebuild(R)
    assert v["n"] == 3
    assert v["mae_bp"] == pytest.approx(np.mean(np.abs(e)) * 1e4)
    assert v["bias_bp"] == pytest.approx(np.mean(e) * 1e4)
    assert v["rmse_bp"] == pytest.approx(np.sqrt(np.mean(e**2)) * 1e4)
    assert v["ann_te_pct"] == pytest.approx(np.std(e, ddof=1) * np.sqrt(252) * 100)
    assert v["corr"] == pytest.approx(np.corrcoef(R.rec[:3], R.pub[:3])[0, 1])


def test_missing_shares_raise_with_the_date_and_tickers_and_are_never_filled():
    from vibequant.membership import MissingSharesError, build_weights

    days, p, mem = prices_and_members()
    kw = {"data_start": "2024-02-01"}
    hole = mem.copy()
    hole.loc[hole.ticker.isin(["S2", "S5"]), "shares"] = np.nan
    for fn in (capping_factors, build_weights):
        with pytest.raises(MissingSharesError, match=r"2024-02-01.*S2.*S5"):
            fn(hole, p, variant="A", **kw)
    with pytest.raises(MissingSharesError, match="shares"):
        rebuild(hole, p, days, variant="A", **kw)
    # an explicit user fill is accepted; the table itself is not modified
    assert capping_factors(hole, p, variant="A", shares_fill={"S2": 1000.0, "S5": 1000.0}, **kw)
    assert hole["shares"].isna().sum() == 2
    # missing free float always raises, in both variants
    ff = mem.copy()
    ff.loc[ff.ticker == "S1", "free_float"] = np.nan
    for v in ("A", "B"):
        with pytest.raises(MissingSharesError, match="free float"):
            capping_factors(ff, p, variant=v, **kw)
    assert capping_factors(ff, p, variant="B", free_float_fill={"S1": 100.0}, **kw)
    # variant B never borrows a share count from another date either: it needs the complete table or an explicit latest_shares input
    with pytest.raises(MissingSharesError, match="S2"):
        capping_factors(hole, p, variant="B", **kw)
    with pytest.raises(MissingSharesError, match="S2"):
        capping_factors(hole, p, variant="b", **kw)  # case-insensitive variant
    latest = pd.Series(1000.0, index=mem.ticker)
    assert capping_factors(hole, p, variant="B", latest_shares=latest, **kw)
    with pytest.raises(MissingSharesError, match="S2"):
        capping_factors(hole, p, variant="B", latest_shares=latest.drop("S2"), **kw)
