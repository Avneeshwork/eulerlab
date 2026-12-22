"""The three flush-fade versions (research 239): filters, cost and liquidation arithmetic."""

from __future__ import annotations

import math

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_fast_window as fast
from eulerlab.strategies.studies import crypto_flush_versions as fv
from eulerlab.strategies.studies import crypto_reversion as rev

T = 1_700_000_100_000 // fv.FIVE_MIN_MS * fv.FIVE_MIN_MS


def _entry(k: int = 0) -> fast.Entries:
    return [(rev.Tick(T, 98.0, "5m", k), fast._signal(1, 96.0, 14, 98.0))]


def test_forced_only_needs_a_two_percent_drop_and_waits_a_minute() -> None:
    before = T - fv.FIVE_MIN_MS
    kept = fv.forced_only(_entry(), {before: 100.0, T: 97.9})
    assert [t.now_ms for t, _ in kept] == [T + sr.MINUTE_MS]
    assert fv.forced_only(_entry(), {before: 100.0, T: 98.5}) == []
    assert fv.forced_only(_entry(), {before: 100.0}) == []


def test_big_only_keeps_moves_of_three_percent() -> None:
    one = np.ones(2)
    m5 = sr.Bars(np.array([0, 1]), 100 * one, one, one, np.array([96.9, 97.1]), one, 300_000)
    assert len(fv.big_only(_entry(0), m5)) == 1
    assert fv.big_only(_entry(1), m5) == []


def _placed(side: int, exit_: float, worst: float, reason: str = "time") -> fv.Placed:
    trade = sr.Trade(side, T, 100.0, T + 14 * sr.MINUTE_MS, exit_, reason, reason == "stop")
    return fv.Placed("DOGEUSDT", trade, worst)


def test_limit_entry_costs_nine_bps_and_a_stop_one_more() -> None:
    free = _no_funding(fv.MAKER_IN)
    flat = _placed(1, 100.0, 100.0).trade
    stopped = _placed(1, 100.0, 100.0, "stop").trade
    assert math.isclose(-flat.net(free) * 1e4, 9.26, abs_tol=0.01)
    assert math.isclose(-stopped.net(free) * 1e4, 10.26, abs_tol=0.01)


def _no_funding(c: sr.Costs) -> sr.Costs:
    return sr.Costs(c.name, c.fee, c.slip, c.stop_slip)


def test_leverage_liquidates_on_the_worst_price_not_the_exit() -> None:
    dipped = [_placed(1, 101.0, 90.5)]
    assert fv.levered(dipped, sr.GROSS, 5)["liquidated"] == 0
    ten = fv.levered(dipped, sr.GROSS, 10)
    assert ten["liquidated"] == 1
    assert ten["end_of_100"] == round(100 * (1 - 1 / 6), 1)
    short = [_placed(-1, 99.0, 109.5)]
    assert fv.levered(short, sr.GROSS, 10)["liquidated"] == 1
