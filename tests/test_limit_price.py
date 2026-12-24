"""Prices for orders that must fill now without being market orders (ADR-238)."""

from __future__ import annotations

import pytest

from eulerlab.oms.limit_price import on_grid, stop_for, through_touch, to_tick


def test_rounding_to_the_tick_is_exact() -> None:
    assert to_tick(100.05, 0.05, up=False) == to_tick(100.05, 0.05, up=True) == 100.05
    assert to_tick(100.07, 0.05, up=False) == 100.05 and to_tick(100.07, 0.05, up=True) == 100.1
    assert on_grid(1234.55, 0.05) and not on_grid(1234.56, 0.05)
    with pytest.raises(ValueError):
        to_tick(100.0, 0.0, up=True)


def test_a_limit_goes_past_the_touch_but_never_past_the_cap() -> None:
    buy = through_touch(buy=True, bid=99.9, ask=100.0, tick=0.05, cap_bps=20)
    sell = through_touch(buy=False, bid=99.9, ask=100.0, tick=0.05, cap_bps=20)
    assert (buy, sell) == (100.2, 99.75)  # 99.7002 rounds up, inside the cap
    # a cap smaller than one tick still reaches the touch
    assert through_touch(buy=True, bid=100.0, ask=105.0, tick=5.0, cap_bps=20) == 105.0


def test_a_stop_loses_no_more_than_asked_and_stays_inside_the_band() -> None:
    long = stop_for(long=True, entry=100.0, distance=3.02, tick=0.05, slack_bps=100)
    short = stop_for(long=False, entry=100.0, distance=3.02, tick=0.05, slack_bps=100)
    assert long == (97.0, 96.0) and short == (103.0, 104.05)
    band = stop_for(
        long=True, entry=100.0, distance=6.0, tick=0.05, slack_bps=100, band=(95.0, 105.0)
    )
    assert band == (95.0, 95.0)
