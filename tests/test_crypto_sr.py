"""Research 231: the BTC support/resistance study's levels, fills and costs on made-up bars."""

from __future__ import annotations

import math

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_sr_five as five

T0 = 1_767_225_600_000  # 2026-01-01 00:00 UTC


def _minutes(
    closes: list[float], highs: list[float] | None = None, lows: list[float] | None = None
) -> sr.Bars:
    n = len(closes)
    c = np.asarray(closes, dtype=np.float64)
    o = np.r_[c[0], c[:-1]]
    h = np.asarray(highs, dtype=np.float64) if highs else np.maximum(o, c)
    lo = np.asarray(lows, dtype=np.float64) if lows else np.minimum(o, c)
    t = T0 + np.arange(n, dtype=np.int64) * sr.MINUTE_MS
    return sr.Bars(t, o, h, lo, c, np.ones(n), sr.MINUTE_MS)


def test_resample_is_utc_anchored_and_keeps_extremes() -> None:
    bars = _minutes([float(i) for i in range(1, 11)])
    five_min = sr.resample(bars, 5)
    assert five_min.t.tolist() == [T0, T0 + 5 * sr.MINUTE_MS]
    assert five_min.o.tolist() == [1.0, 5.0]
    assert five_min.c.tolist() == [5.0, 10.0]
    assert five_min.h.tolist() == [5.0, 10.0]
    assert five_min.low.tolist() == [1.0, 5.0]


def test_a_pivot_is_known_only_k_bars_after_it() -> None:
    closes = [1.0, 2.0, 3.0, 9.0, 3.0, 2.0, 1.0, 1.0]
    bars = _minutes(closes)
    found = [p for p in sr.pivots(bars, 3) if p.is_high]
    assert len(found) == 1
    assert found[0].price == 9.0
    # the high is bar 3; bars 4, 5, 6 must close first
    assert found[0].known_ms == int(bars.t[6]) + sr.MINUTE_MS


def test_level_book_merges_near_pivots_and_ignores_unknown_ones() -> None:
    pivots = [sr.Pivot(10, 100.0, True), sr.Pivot(20, 100.4, False), sr.Pivot(30, 110.0, True)]
    close_ms = np.asarray([0], dtype=np.int64)
    book = sr.LevelBook(pivots, close_ms, np.asarray([1.0]), 0.5, 10_000)
    book.advance(25)
    assert len(book.levels) == 1
    assert book.levels[0].touches == 2
    assert math.isclose(book.levels[0].price, 100.2)
    book.advance(30)
    assert sorted(lv.price for lv in book.levels) == [100.2, 110.0]
    assert [lv.price for lv in book.strong(2)] == [100.2]


def _market(bars: sr.Bars) -> sr.Market:
    return sr.Market.of(bars, sr.resample(bars, 15))


def test_stop_wins_when_one_minute_touches_both() -> None:
    bars = _minutes([100.0, 100.0, 100.0], highs=[100.0, 103.0, 100.0], lows=[100.0, 97.0, 100.0])
    plan = sr.Plan(1, 98.0, 102.0, 3_600_000)
    trade = sr.walk(_market(bars), plan, 0)
    assert trade is not None
    assert trade.reason == "stop"
    assert trade.exit == 98.0


def test_a_gap_through_the_stop_fills_at_the_open() -> None:
    bars = _minutes([100.0, 95.0], highs=[100.0, 100.0], lows=[100.0, 94.0])
    bars = sr.Bars(
        bars.t,
        np.asarray([100.0, 96.0]),
        np.asarray([100.0, 96.5]),
        bars.low,
        bars.c,
        bars.v,
        bars.width_ms,
    )
    trade = sr.walk(_market(bars), sr.Plan(1, 98.0, None, 3_600_000), 0)
    assert trade is not None and trade.exit == 96.0


def test_short_target_and_time_exit() -> None:
    bars = _minutes([100.0, 99.0, 97.0])
    short = sr.walk(_market(bars), sr.Plan(-1, 103.0, 97.5, 3_600_000), 0)
    assert short is not None and short.reason == "target" and short.exit == 97.5
    flat = _minutes([100.0] * 10)
    timed = sr.walk(_market(flat), sr.Plan(1, 90.0, 110.0, 3 * sr.MINUTE_MS), 0)
    assert timed is not None and timed.reason == "time" and timed.exit_ms == T0 + 3 * sr.MINUTE_MS


def test_net_charges_both_fees_and_both_slippages() -> None:
    trade = sr.Trade(1, 0, 100.0, 1, 101.0, "target", False)
    assert math.isclose(trade.net(sr.SPOT), 0.01 - 0.002 - 0.0002)
    stopped = sr.Trade(-1, 0, 100.0, 1, 101.0, "stop", True)
    assert math.isclose(stopped.net(sr.SPOT), -0.01 - 0.002 - 0.0001 - 0.0002)


def test_round_number_rule_needs_an_hour_on_the_other_side() -> None:
    ctx = five.Context(
        now_ms=T0,
        o=99_900.0,
        h=100_300.0,
        low=99_900.0,
        c=100_250.0,
        prev_closes=[99_800.0] * 12,
        atr1h=500.0,
        sigma5=0.001,
        ema1h=99_000.0,
        ema1h_6ago=98_000.0,
        close1h=99_800.0,
        prev_close1h=99_700.0,
        hour_close=False,
        levels1h=[],
        levels15=[],
        x_dev=0.0,
    )
    signal = five.s4_round(ctx)
    assert signal is not None and signal.plan.side == 1
    assert signal.plan.stop == 100_000.0 - 250.0
    ctx.prev_closes = [99_800.0] * 11 + [100_100.0]
    assert five.s4_round(ctx) is None


def test_optimal_trading_rule_is_reproducible() -> None:
    rng = np.random.default_rng(1)
    x = np.zeros(2000)
    for i in range(1, 2000):
        x[i] = 0.9 * x[i - 1] + rng.normal(0, 0.001)
    first = five.fit_otr(x, -0.003, 0.003, 0.0)
    second = five.fit_otr(x, -0.003, 0.003, 0.0)
    assert first == second
    assert 0.85 < first.phi < 0.95
    assert first.long_sharpe > 0


def test_funding_is_charged_per_day_held_whatever_the_side() -> None:
    two_days = 2 * sr.DAY_MS
    long = sr.Trade(1, 0, 100.0, two_days, 100.0, "time", False)
    short = sr.Trade(-1, 0, 100.0, two_days, 100.0, "time", False)
    expected = -2 * 0.00059 - 0.0001 - 0.0001 - 2 * 0.0003
    assert math.isclose(long.net(sr.DELTA_TAKER), expected)
    assert math.isclose(short.net(sr.DELTA_TAKER), expected)


def test_volume_nodes_find_the_price_where_volume_sat() -> None:
    from eulerlab.strategies.studies import crypto_sr_swing as swing

    n = 48
    lows = np.full(n, 99.0)
    highs = np.full(n, 101.0)
    vols = np.ones(n)
    lows[10:20], highs[10:20], vols[10:20] = 104.5, 105.5, 50.0
    t = T0 + np.arange(n, dtype=np.int64) * 3_600_000
    h1 = sr.Bars(t, lows, highs, lows, highs, vols, 3_600_000)
    nodes = swing.volume_nodes(h1, n, 0.5)
    assert nodes and abs(nodes[0] - 105.0) <= 0.5
    assert swing.volume_nodes(h1, 10, 0.5) == []  # fewer than 24 bars before index 10


def test_merge_keeps_one_bar_a_minute_and_the_later_file_wins() -> None:
    from eulerlab.strategies.studies import crypto_sr_swing as swing

    old = _minutes([1.0, 2.0, 3.0])
    new = _minutes([9.0, 9.0])
    new = sr.Bars(new.t + 2 * sr.MINUTE_MS, new.o, new.h, new.low, new.c, new.v, new.width_ms)
    merged = swing.merge([old, new])
    assert merged.c.tolist() == [1.0, 2.0, 9.0, 9.0]
    assert merged.t.tolist() == [T0 + i * sr.MINUTE_MS for i in range(4)]


def test_a_level_walk_counts_bounces_until_the_break() -> None:
    from eulerlab.strategies.studies import crypto_sr_quality as q

    # level 100, zone +/-1: above, in, above (bounce), in, below (break)
    x = np.asarray([105.0, 100.5, 104.0, 99.5, 95.0, 105.0])
    exits, broke = q.walk_level(x, 0, len(x), 100.0, 1.0)
    assert broke
    assert [(e[1], e[2], e[3]) for e in exits] == [(1, 0, True), (1, 1, False)]


def test_a_jump_across_the_zone_is_a_break() -> None:
    from eulerlab.strategies.studies import crypto_sr_quality as q

    exits, broke = q.walk_level(np.asarray([105.0, 95.0]), 0, 2, 100.0, 1.0)
    assert broke and exits == [(1, 1, 0, False, 1)]


def test_shuffling_keeps_each_days_move_and_volume() -> None:
    from eulerlab.strategies.studies import crypto_sr_quality as q

    rng = np.random.default_rng(0)
    n = 3 * 1440
    closes = 100.0 * np.exp(np.cumsum(rng.normal(0, 1e-3, n)))
    bars = _minutes(closes.tolist())
    shuffled, volume = q.shuffled(bars, 1)
    day_ends = [1439, 2879, 4319]
    assert np.allclose(shuffled[day_ends], closes[day_ends])
    assert math.isclose(volume.sum(), bars.v.sum())


def test_ridge_recovers_a_planted_coefficient() -> None:
    from eulerlab.strategies.studies import crypto_sr_features as f

    rng = np.random.default_rng(2)
    x = rng.normal(size=(5000, 3))
    y = 0.5 * x[:, 1] + rng.normal(0, 0.1, 5000)
    fit = f.ridge_fit(x, y, 1.0)
    pred = f.ridge_predict(x, fit)
    assert np.corrcoef(pred, y)[0, 1] > 0.95


def test_a_fair_value_gap_needs_a_displacement_and_a_hole() -> None:
    from eulerlab.strategies.studies import crypto_reversion as rv

    o = np.asarray([100.0, 100.0, 101.0, 106.0, 106.0])
    h = np.asarray([101.0, 101.0, 106.5, 107.0, 107.0])
    lo = np.asarray([99.0, 99.0, 100.5, 105.0, 105.0])
    c = np.asarray([100.0, 100.5, 106.0, 106.5, 106.5])
    t = T0 + np.arange(5, dtype=np.int64) * 3_600_000
    bars = sr.Bars(t, o, h, lo, c, np.ones(5), 3_600_000)
    found = rv.gaps(bars, np.full(5, 2.0), "1h")
    gap = found[3][0]
    assert gap.side == 1 and gap.near == 105.0 and gap.far == 101.0
    assert rv.gaps(bars, np.full(5, 5.0), "1h") == {}  # 6-point bar is under 1.5 ATR


def test_maker_fill_needs_a_trade_through_and_ignores_the_target_in_the_fill_minute() -> None:
    from eulerlab.strategies.studies import crypto_scalp as scalp

    # minute 0 touches the limit (99) but does not trade through; minute 1 trades
    # through and prints the target in the same minute; minute 2 reaches the target.
    bars = _minutes(
        [100.0, 100.0, 100.0, 100.0],
        highs=[100.0, 101.5, 101.5, 100.0],
        lows=[99.0, 98.9, 100.0, 100.0],
    )
    plan = sr.Plan(1, 97.0, 101.0, 15 * sr.MINUTE_MS)
    trade = scalp.maker_fill(_market(bars), plan, 99.0, 0)
    assert trade is not None
    assert trade.entry == 99.0 and trade.entry_ms == T0 + sr.MINUTE_MS
    assert trade.reason == "target" and trade.exit_ms == T0 + 2 * sr.MINUTE_MS


def test_maker_order_that_never_trades_through_is_not_filled() -> None:
    from eulerlab.strategies.studies import crypto_scalp as scalp

    bars = _minutes([100.0] * 5, lows=[99.0] * 5)
    assert scalp.maker_fill(_market(bars), sr.Plan(1, 97.0, 101.0, 900_000), 99.0, 0) is None


def test_scalp_rolling_mean_excludes_the_signal_bar() -> None:
    from eulerlab.strategies.studies import crypto_scalp as scalp

    out = scalp._rolling_mean(np.asarray([1.0, 2.0, 3.0, 10.0]), 2, shift=1)
    assert math.isnan(out[1])
    assert out[2] == 1.5 and out[3] == 2.5


def test_quarter_hour_card_fires_only_on_the_first_minute_of_a_quarter() -> None:
    from eulerlab.strategies.studies import crypto_scalp as scalp

    rng = np.random.default_rng(1)
    closes = (100 * np.exp(np.cumsum(rng.normal(0, 1e-4, 1500)))).tolist()
    closes[1455] = closes[1454] * 1.01  # minute 1455 = 24:15, a quarter-hour's first minute
    closes[1456] = closes[1455] * 1.01  # not a first minute
    m = scalp.Minutes.of(_minutes(closes))
    assert scalp.c3_candidates(m).tolist() == [1455]
