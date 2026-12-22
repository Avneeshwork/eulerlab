"""The operator's gold rule (H-0390): range, gap, retest, fills and sizing."""

from __future__ import annotations

import dataclasses
import math
from datetime import date

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import gold_orb_gap as g
from eulerlab.strategies.studies import low_fee_scalps as lf

MIN = sr.MINUTE_MS
DAY = date(2026, 10, 7)  # a Wednesday
START = sr.utc_ms(DAY)
FLAT_MS = START + 960 * MIN

# Closes of the bars from 11:00; each bar opens at the close before it.
LONG_DAY = [
    *(2000.2, 2000.4, 2000.6, 2000.8, 2000.9, 2001.0),  # the range: 2000.0 to 2001.0
    2001.5,  # 11:30 breakout: body 2001.0-2001.5
    2007.5,  # 11:35 strong bar
    2008.0,  # 11:40 gap 2001.5 to 2007.5, middle 2004.5
    2006.0,  # 11:45 not there yet
    2004.0,  # 11:50 reaches the middle: order from 11:55
]


def _chart(closes: list[float], sign: int = 1) -> g.Chart:
    """The day's bars at 5 minutes, ATR 2 and EMA 1990 throughout; sign -1 mirrors around 2000."""
    c = np.asarray(closes)
    o = np.r_[2000.0, c[:-1]]
    c, o = (2000 + sign * (x - 2000) for x in (c, o))
    t = START + (660 + 5 * np.arange(len(c), dtype=np.int64)) * MIN
    top, bottom = np.maximum(o, c), np.minimum(o, c)
    bars = sr.Bars(t, o, top, bottom, c, np.ones(len(c)), 5 * MIN)
    return g.Chart(bars, top, bottom, np.full(len(c), 2.0), np.full(len(c), 2000.0 - sign * 10))


def test_long_day_places_the_documented_order() -> None:
    order, stage = g.day_order(_chart(LONG_DAY), DAY)
    assert stage == "order" and order is not None
    assert (order.side, order.limit, order.edge) == (1, 2004.5, 2001.5)
    assert order.live_ms == START + 715 * MIN
    assert math.isclose(order.stop, 2004.5 * 0.996)  # the 0.4% floor beats 0.8 ATR
    assert math.isclose(order.target, 2004.5 + 7.0)


def test_short_day_is_the_mirror() -> None:
    order, _ = g.day_order(_chart(LONG_DAY, -1), DAY)
    assert order is not None
    assert (order.side, order.limit, order.edge) == (-1, 1995.5, 1998.5)
    assert order.stop > order.limit > order.target


def test_nothing_after_the_retest_bar_changes_the_order() -> None:
    later = _chart([*LONG_DAY, 1900.0, 2100.0])
    assert g.day_order(later, DAY) == g.day_order(_chart(LONG_DAY), DAY)


def test_days_that_stop_early() -> None:
    flat = [2000.5, 2000.2, 2000.6, 2000.1, 2000.4, 2000.05, *LONG_DAY[6:]]
    assert g.day_order(_chart(flat), DAY)[1] == "doji"
    broken = [*LONG_DAY[:-1], 2001.0]
    assert g.day_order(_chart(broken), DAY)[1] == "gap broken"
    chart = _chart(LONG_DAY)
    weak = dataclasses.replace(chart, atr=np.full(len(LONG_DAY), 7.0))
    assert g.day_order(weak, DAY)[1] == "no gap"
    above = dataclasses.replace(chart, ema=np.full(len(LONG_DAY), 2050.0))
    assert g.day_order(above, DAY)[1] == "wrong side of EMA"
    assert g.day_order(_chart(LONG_DAY[:6]), DAY)[1] == "no data"


ORDER = g.Order(1, START + 715 * MIN, FLAT_MS, 100.0, 99.0, 98.0, 103.0)


def _market(prices: list[float], order: g.Order = ORDER) -> sr.Market:
    """Minutes from the order's start: each opens at the price before it."""
    c = np.asarray(prices)
    o = np.r_[prices[0], c[:-1]]
    t = order.live_ms + MIN * np.arange(len(c), dtype=np.int64)
    bars = sr.Bars(t, o, np.maximum(o, c), np.minimum(o, c), c, np.ones(len(c)), MIN)
    return sr.Market.of(bars, sr.resample(bars, 5))


def test_fill_at_a_better_open_or_only_on_a_trade_through() -> None:
    better = g.fill(_market([99.5, 104.0, 104.0]), ORDER)
    assert better is not None and (better.entry, better.reason) == (99.5, "target")
    touched = dataclasses.replace(_market([101.0] * 3), low=[100.0] * 3)
    assert g.fill(touched, ORDER) is None
    through = g.fill(_market([101.0, 99.9, 97.0]), ORDER)
    assert through is not None
    assert (through.entry, through.exit, through.reason) == (100.0, 98.0, "stop")


def test_target_in_the_fill_minute_does_not_count_but_the_stop_does() -> None:
    market = _market([101.0, 101.0, 101.0])
    wild = dataclasses.replace(market, h=[110.0] * 3, low=[99.5, 100.5, 100.5])
    trade = g.fill(wild, ORDER)
    assert trade is not None and trade.exit_ms > trade.entry_ms
    both = dataclasses.replace(market, h=[110.0] * 3, low=[97.0] * 3)
    trade = g.fill(both, ORDER)
    assert trade is not None and trade.reason == "stop"


def test_a_pending_order_dies_when_a_bar_closes_through_the_gap() -> None:
    short = dataclasses.replace(ORDER, side=-1, limit=102.0, edge=103.0, stop=106.0, target=99.0)
    # The edge is put nearer than the limit so a bar can close past it without a fill.
    near = dataclasses.replace(short, edge=101.0)
    assert g.fill(_market([101.5] * 5 + [102.5] * 5, near), near) is None


def test_open_trades_end_at_sixteen_hundred() -> None:
    late = dataclasses.replace(ORDER, live_ms=FLAT_MS - 5 * MIN)
    trade = g.fill(_market([99.8] * 20, late), late)
    assert trade is not None and (trade.exit_ms, trade.reason) == (FLAT_MS, "time")
    never = g.fill(_market([101.0] * 6 + [99.0] * 6, late), late)
    assert never is None


def test_gold_hours_drop_the_daily_break_and_the_weekend() -> None:
    hours = np.arange(0, 7 * 24, dtype=np.int64)
    t = sr.utc_ms(date(2026, 10, 5)) + hours * 60 * MIN  # Monday, New York is UTC-4
    x = np.ones(len(t))
    kept = set(((g.gold_hours(sr.Bars(t, x, x, x, x, x, MIN)).t - t[0]) // (60 * MIN)).tolist())
    assert 21 not in kept and 22 in kept  # 17:00 New York on Monday
    assert 4 * 24 + 20 in kept and 4 * 24 + 21 not in kept  # Friday's close
    assert 6 * 24 + 21 not in kept and 6 * 24 + 22 in kept  # Sunday's open


def test_one_percent_risk_loses_one_percent_at_the_stop() -> None:
    trade = sr.Trade(1, 0, 100.0, MIN, 98.0, "stop", True)
    row = lf._row("X", "d", trade, sr.GROSS, 98.0)
    assert g.risk_account([g.Deal(trade, ORDER, row)], [row.net])["end_of_100"] == 99.0
