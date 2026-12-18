"""The big-movers study (research 236): labels, timing of inputs, and no look-ahead."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from eulerlab.research import big_movers as bm


def _prices(days: int = 80, symbols: tuple[str, ...] = ("AAA", "BBB", "CCC")) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    rows = []
    dates = pd.bdate_range("2020-01-01", periods=days)
    for i, sym in enumerate(symbols):
        price = 100.0 + 10 * i
        for d in dates:
            o = price * (1 + rng.normal(0, 0.005))
            c = o * (1 + rng.normal(0, 0.01))
            h, lo = max(o, c) * 1.005, min(o, c) * 0.995
            rows.append(
                {
                    "s": sym,
                    "isin": f"INE00{i}A010",
                    "d": d,
                    "o": o,
                    "h": h,
                    "l": lo,
                    "c": c,
                    "v": 1e5,
                    "t": 2e7,
                }
            )
            price = c
    return pd.DataFrame(rows)


def _set(df: pd.DataFrame, sym: str, day: pd.Timestamp, **vals: float) -> None:
    mask = (df["s"] == sym) & (df["d"] == day)
    for k, v in vals.items():
        df.loc[mask, k] = v


def test_labels_are_tomorrows_close_over_todays() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    t, t1 = days[40], days[41]
    c_t = float(px[(px["s"] == "AAA") & (px["d"] == t)]["c"].iloc[0])
    _set(px, "AAA", t1, o=c_t * 1.05, h=c_t * 1.13, l=c_t * 1.04, c=c_t * 1.12)
    out = bm.build(px)
    row = out[(out["s"] == "AAA") & (out["d"] == t)].iloc[0]
    assert row["fwd"] == pytest.approx(0.12)
    assert row["up"] == 1.0 and row["down"] == 0.0
    assert row["fwd_gap"] == pytest.approx(0.05)


def test_a_split_is_not_a_crash() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    t, t1 = days[40], days[41]
    c_t = float(px[(px["s"] == "BBB") & (px["d"] == t)]["c"].iloc[0])
    # A 1:1 bonus: everything halves, from the open.
    _set(px, "BBB", t1, o=c_t / 2, h=c_t / 2 * 1.01, l=c_t / 2 * 0.99, c=c_t / 2)
    out = bm.build(px)
    row = out[(out["s"] == "BBB") & (out["d"] == t)].iloc[0]
    assert np.isnan(row["fwd"]) and np.isnan(row["down"])
    nxt = out[(out["s"] == "BBB") & (out["d"] == t1)].iloc[0]
    assert np.isnan(nxt["r1"])


def test_a_listed_action_day_is_dropped_even_off_ratio() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    t, t1 = days[30], days[31]
    c_t = float(px[(px["s"] == "CCC") & (px["d"] == t)]["c"].iloc[0])
    _set(px, "CCC", t1, o=c_t * 0.86, h=c_t * 0.87, l=c_t * 0.85, c=c_t * 0.86)
    without = bm.build(px)
    assert without[(without["s"] == "CCC") & (without["d"] == t)]["down"].iloc[0] == 1.0
    isin = str(px[px["s"] == "CCC"]["isin"].iloc[0])
    with_action = bm.build(px, actions={(isin[:10], pd.Timestamp(t1))})
    assert np.isnan(
        with_action[(with_action["s"] == "CCC") & (with_action["d"] == t)]["down"].iloc[0]
    )


def test_features_do_not_see_tomorrow() -> None:
    """Changing tomorrow's bar changes the label and nothing else on today's row."""
    px = _prices()
    days = sorted(px["d"].unique())
    t, t1 = days[50], days[51]
    base = bm.build(px)
    bumped = px.copy()
    _set(
        bumped,
        "AAA",
        t1,
        c=float(px[(px["s"] == "AAA") & (px["d"] == t1)]["c"].iloc[0]) * 1.2,
        v=9e6,
        t=9e9,
    )
    moved = bm.build(bumped)
    a = base[(base["s"] == "AAA") & (base["d"] == t)][list(bm.NAMES)].iloc[0]
    b = moved[(moved["s"] == "AAA") & (moved["d"] == t)][list(bm.NAMES)].iloc[0]
    pd.testing.assert_series_equal(a, b, check_names=False)


def test_evening_files_are_lagged_one_session() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    rows = [(d, s, 1000.0, 40.0) for d in days for s in ("AAA", "BBB", "CCC")]
    deliv = pd.DataFrame(rows, columns=["d", "s", "deliv_qty", "deliv_pct"])
    deliv.loc[(deliv["s"] == "AAA") & (deliv["d"] == days[40]), "deliv_pct"] = 90.0
    out = bm.build(px, delivery=deliv)
    aaa = out[out["s"] == "AAA"].set_index("d")
    assert aaa.loc[days[40], "deliv_pct"] == 40.0
    assert aaa.loc[days[41], "deliv_pct"] == 90.0


def test_results_after_the_cutoff_count_the_next_session() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    d = pd.Timestamp(days[40])
    results = pd.DataFrame(
        {
            "s": ["AAA", "BBB"],
            "known": [d + pd.Timedelta(hours=11), d + pd.Timedelta(hours=16)],
        }
    )
    out = bm.build(px, results=results).set_index(["s", "d"])
    assert out.loc[("AAA", d), "results_today"] == 1.0
    assert out.loc[("BBB", d), "results_today"] == 0.0
    assert out.loc[("BBB", pd.Timestamp(days[41])), "results_today"] == 1.0
    assert out.loc[("AAA", pd.Timestamp(days[41])), "days_since_results"] == 1.0


def test_a_locked_rise_is_not_buyable() -> None:
    px = _prices()
    days = sorted(px["d"].unique())
    prev = float(px[(px["s"] == "AAA") & (px["d"] == days[39])]["c"].iloc[0])
    lock = prev * 1.05
    _set(px, "AAA", days[40], o=lock, h=lock, l=lock, c=lock)
    out = bm.build(px).set_index(["s", "d"])
    assert not out.loc[("AAA", pd.Timestamp(days[40])), "buyable"]
    assert out.loc[("AAA", pd.Timestamp(days[40])), "upper_lock"] == 1.0


def test_sector_mean_leaves_the_stock_out() -> None:
    px = _prices()
    sectors = {"INE000A010": "X", "INE001A010": "X", "INE002A010": ""}
    out = bm.build(px, sectors=sectors)
    day = out["d"].iloc[100]
    today = out[out["d"] == day].set_index("s")
    assert today.loc["AAA", "sector_r1"] == pytest.approx(today.loc["BBB", "r1"])
    # No sector: compared with the market (blank here, so blank).
    assert np.isnan(today.loc["CCC", "sector_r1"])


def test_action_ratios_cover_common_bonuses() -> None:
    ratios = pd.Series([0.5, 2 / 3, 0.75, 0.1, 0.97, 0.9, 0.8])
    # 0.9 and 0.8 are lower-band opens, not bonuses.
    assert bm.likely_action(ratios).tolist() == [True, True, True, True, False, False, False]


def test_scores_against_the_base_rate() -> None:
    days = pd.bdate_range("2021-01-01", periods=10)
    rows = []
    for d in days:
        for i in range(20):
            rows.append({"d": d, "up": 1.0 if i == 0 else 0.0, "p": 1.0 - i / 20, "year": d.year})
    res = bm.score(pd.DataFrame(rows), "up")
    assert res["base_rate"] == pytest.approx(0.05)
    assert res["precision_at_5"] == pytest.approx(0.2)
    assert res["recall_at_5"] == pytest.approx(1.0)
    assert res["auc"] == pytest.approx(1.0)


def test_delivery_cost_is_charged() -> None:
    rate = bm.cost_rate(pd.Timestamp("2023-06-30").date())
    # STT alone is 0.1% a side on delivery.
    assert 0.002 < rate < 0.004
