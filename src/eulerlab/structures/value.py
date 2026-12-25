"""What several options held together are worth: at expiry, and before it.

At expiry the profit is a set of straight lines that bend only at the strikes, so its
largest gain, largest loss and break-even points are worked out exactly from the strikes
and the slopes beyond them, never read off a chart. Before expiry each option is priced
by Black-76 with the volatility its own price implies now (`options/iv.py`).

Legs with different expiries (a calendar) are looked at on the first expiry. The later
ones still have time value then, so those figures are the model's and `exact` is false.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from itertools import pairwise
from statistics import NormalDist

from eulerlab.live.ticks import IST
from eulerlab.master.derivatives import Right
from eulerlab.options.iv import black76_price, greeks

YEAR_S = 365 * 86_400.0
ENDS = time(15, 30)
"""Index options stop on their expiry day then, and both kinds settle on the average
of the half hour before (research 311)."""
FAR = 50.0
"""Beyond this many times the price, nothing happens that the slope does not say."""


@dataclass(frozen=True, slots=True)
class Leg:
    strike: float
    right: Right
    expiry: date
    quantity: int
    """In units, below zero when sold."""
    price: float
    """Paid or received for one unit."""
    vol: float | None = None
    """What its price implies. None: it is worth what it would pay at once."""


def ends_at(expiry: date) -> datetime:
    return datetime.combine(expiry, ENDS, IST)


def years_left(expiry: date, now: datetime) -> float:
    return max(0.0, (ends_at(expiry) - now).total_seconds() / YEAR_S)


def pays(strike: float, right: Right, level: float) -> float:
    return max(level - strike, 0.0) if right is Right.CALL else max(strike - level, 0.0)


def worth(leg: Leg, level: float, now: datetime, carry: float = 1.0) -> float:
    """One unit, with the index or share at `level`. `carry` is the forward over it."""
    years = years_left(leg.expiry, now)
    if years <= 0 or leg.vol is None or level <= 0:
        return pays(leg.strike, leg.right, level)
    return black76_price(
        forward=level * carry,
        strike=leg.strike,
        years=years,
        vol=leg.vol,
        discount=1.0,
        right=leg.right,
    )


def profit(
    legs: Sequence[Leg], level: float, now: datetime, carry: Mapping[date, float] | None = None
) -> float:
    """Rupees made at `level`, before charges."""
    held = carry or {}
    return sum(x.quantity * (worth(x, level, now, held.get(x.expiry, 1.0)) - x.price) for x in legs)


@dataclass(frozen=True)
class Summary:
    most: float | None
    """The largest gain at expiry. None: no limit."""
    least: float | None
    """The largest loss at expiry, below zero. None: no limit."""
    breakevens: list[float]
    chance: float | None
    """Of ending above zero, if the market's own volatility is right."""
    exact: bool


def _crossing(a: float, b: float, at_a: float, at_b: float) -> float:
    return a + (b - a) * at_a / (at_a - at_b)


def summarise(
    legs: Sequence[Leg],
    level: float,
    *,
    vol: float | None,
    now: datetime,
    carry: Mapping[date, float] | None = None,
) -> Summary:
    """At the first expiry among `legs`. `vol` is the market's, at the money."""
    first = min(x.expiry for x in legs)
    then = ends_at(first)
    exact = all(x.expiry == first for x in legs)
    top = max(level, *(x.strike for x in legs)) * (1.0 if exact else 2.0)
    bends = sorted({0.0, top, *(x.strike for x in legs)})
    if not exact:  # curved between the strikes, so look closely
        bends = sorted({*bends, *(top * i / 800 for i in range(1, 800))})
    made = [profit(legs, x, then, carry) for x in bends]
    # Above the last strike only the calls still move, one for one.
    slope = sum(x.quantity for x in legs if x.right is Right.CALL)
    breaks = [
        _crossing(a, b, at_a, at_b)
        for (a, at_a), (b, at_b) in pairwise(zip(bends, made, strict=True))
        if at_a * at_b < 0
    ]
    # A flat stretch exactly at zero has no single break-even; its ends are strikes.
    breaks += [x for x, at in zip(bends[1:], made[1:], strict=True) if at == 0]
    if slope * made[-1] < 0:
        breaks.append(top - made[-1] / slope)
    breaks = sorted(set(breaks))
    return Summary(
        most=None if slope > 0 else max(made),
        least=None if slope < 0 else min(made),
        breakevens=breaks,
        chance=_chance(legs, level, breaks, vol, now, then, carry or {}),
        exact=exact,
    )


def _chance(
    legs: Sequence[Leg],
    level: float,
    breaks: Sequence[float],
    vol: float | None,
    now: datetime,
    then: datetime,
    carry: Mapping[date, float],
) -> float | None:
    years = (then - now).total_seconds() / YEAR_S
    if vol is None or vol <= 0 or years <= 0 or level <= 0:
        return None
    spread = vol * math.sqrt(years)
    middle = math.log(level * carry.get(then.date(), 1.0)) - spread * spread / 2
    normal = NormalDist(middle, spread)
    edges = [0.0, *breaks, max(level, *breaks, *(x.strike for x in legs)) * FAR]
    out = 0.0
    for low, high in pairwise(edges):
        if high > low and profit(legs, (low + high) / 2, then, carry) > 0:
            out += normal.cdf(math.log(high)) - (normal.cdf(math.log(low)) if low > 0 else 0.0)
    return min(1.0, out)


def curve(
    legs: Sequence[Leg], level: float, now: datetime, carry: Mapping[date, float], reach: float
) -> list[tuple[float, float, float]]:
    """(level, profit at the first expiry, profit now), `reach` either side of here.
    Every strike is a point, so the corners are drawn where they are."""
    then = ends_at(min(x.expiry for x in legs))
    low, high = level * (1 - reach), level * (1 + reach)
    at = {low + (high - low) * i / 120 for i in range(121)}
    at |= {x.strike for x in legs if low < x.strike < high}
    return [(x, profit(legs, x, then, carry), profit(legs, x, now, carry)) for x in sorted(at)]


def reach_of(legs: Sequence[Leg], level: float, vol: float | None, now: datetime) -> float:
    """How far to draw: past every strike, and past three of the moves the market expects."""
    years = years_left(min(x.expiry for x in legs), now)
    far = max(abs(x.strike / level - 1) for x in legs) * 1.4
    return min(0.6, max(0.02, far, 3 * (vol or 0.15) * math.sqrt(years)))


def sensitivities(
    legs: Sequence[Leg], level: float, now: datetime, carry: Mapping[date, float]
) -> dict[str, float]:
    """Rupees the whole structure moves by: for one point, for the change in that, for a
    day, and for one point of volatility."""
    out = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    for leg in legs:
        found = greeks(
            forward=level * carry.get(leg.expiry, 1.0),
            strike=leg.strike,
            years=years_left(leg.expiry, now),
            vol=leg.vol or 0.0,
            discount=1.0,
            right=leg.right,
        )
        if found is None:
            continue
        out["delta"] += leg.quantity * found.delta
        out["gamma"] += leg.quantity * found.gamma
        out["theta"] += leg.quantity * found.theta / 365
        out["vega"] += leg.quantity * found.vega / 100
    return out
