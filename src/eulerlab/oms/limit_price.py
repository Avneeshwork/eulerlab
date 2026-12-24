"""Prices for orders that must fill now, without being market orders (ADR-238).

Brokers no longer take a plain market order from an algo: Angel One bans it and
Kite wants a price limit on it (research 293). So an order that wants to fill at
once is sent as a **limit through the touch**: a buy at the best ask plus a cap,
a sell at the best bid less it. It fills like a market order in a normal book
and simply stops at the cap in a bad one.

The tick is an argument, never a constant here (CLAUDE.md): it is a field of
the instrument on the day.
"""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal


def to_tick(price: float, tick: float, *, up: bool) -> float:
    """`price` moved to the grid of `tick`, up or down."""
    if tick <= 0:
        msg = f"tick must be positive, got {tick}"
        raise ValueError(msg)
    step = Decimal(str(tick))
    # Rounded first: 100.05 as a float is a hair off the grid it sits on.
    steps = (Decimal(str(round(price, 6))) / step).to_integral_value(
        rounding=ROUND_CEILING if up else ROUND_FLOOR
    )
    return float(steps * step)


def on_grid(price: float, tick: float) -> bool:
    """Is a quoted price a whole number of ticks? If not, the tick is wrong."""
    return abs(to_tick(price, tick, up=False) - price) < 1e-6


def through_touch(*, buy: bool, bid: float, ask: float, tick: float, cap_bps: float) -> float:
    """The limit for an order that should fill now: at most `cap_bps` past the touch."""
    if buy:
        return max(ask, to_tick(ask * (1 + cap_bps / 1e4), tick, up=False))
    return min(bid, to_tick(bid * (1 - cap_bps / 1e4), tick, up=True))


def stop_for(
    *,
    long: bool,
    entry: float,
    distance: float,
    tick: float,
    slack_bps: float,
    band: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """(trigger, limit) of the stop that closes a position `distance` against it.

    The trigger rounds toward the entry, so the loss at the trigger is never
    more than asked. The limit sits `slack_bps` past the trigger so the order
    still fills in a moving market; past that it rests unfilled. `band` is the
    day's price band: the exchange refuses an order outside it.
    """
    sign = -1 if long else 1
    trigger = to_tick(entry + sign * distance, tick, up=long)
    limit = to_tick(trigger * (1 + sign * slack_bps / 1e4), tick, up=not long)
    if band is not None:
        low, high = band
        limit = max(limit, low) if long else min(limit, high)
        trigger = max(trigger, limit) if long else min(trigger, limit)
    return trigger, limit
