"""What the page shows about a set of legs before anything is sent: a payoff drawn from
the live chain, priced at what it would cost to get in now."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from eulerlab.structures.board import Board
from eulerlab.structures.value import Leg, curve, reach_of, sensitivities, summarise


def look(
    legs: Sequence[tuple[Leg, str]], boards: Mapping[date, Board], costs: float
) -> dict[str, Any]:
    """Each leg is (what it is, its name). Prices already in the legs; volatility is not."""
    first = boards[min(x.expiry for x, _ in legs)]
    now = first.now
    priced = [
        Leg(x.strike, x.right, x.expiry, x.quantity, x.price, boards[x.expiry].vols.get(key))
        for x, key in legs
    ]
    carry = {day: b.forward / first.level for day, b in boards.items()}
    level = first.level
    at = summarise(priced, level, vol=first.vol, now=now, carry=carry)
    reach = reach_of(priced, level, first.vol, now)
    return {
        "level": level,
        "net": -sum(x.quantity * x.price for x in priced),
        "most": at.most,
        "least": at.least,
        "breakevens": at.breakevens,
        "chance": at.chance,
        "exact": at.exact,
        "costs": costs,
        "greeks": sensitivities(priced, level, now, carry),
        "curve": curve(priced, level, now, carry, reach),
        "strikes": sorted({x.strike for x in priced}),
    }
