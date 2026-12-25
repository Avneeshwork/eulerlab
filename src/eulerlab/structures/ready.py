"""Ready-made structures, placed on the strikes of the chain on the page.

A distance is counted in the move the market expects by expiry, which is what the
nearest call and put cost together. So a strangle is as wide on a calm index as on a
lively share. Every strike used has a bid and an offer.
"""

from __future__ import annotations

from dataclasses import dataclass

from eulerlab.structures.board import Board


@dataclass(frozen=True)
class Shape:
    name: str
    view: str
    """What the market should do for it to pay."""
    legs: tuple[tuple[int, str, float], ...]
    """(+1 to buy or -1 to sell, CE or PE, expected moves from the money)"""


SHAPES: dict[str, Shape] = {
    "call": Shape("Buy call", "up", ((1, "CE", 0),)),
    "put": Shape("Buy put", "down", ((1, "PE", 0),)),
    "bull-call": Shape("Bull call spread", "up", ((1, "CE", 0), (-1, "CE", 1))),
    "bear-put": Shape("Bear put spread", "down", ((1, "PE", 0), (-1, "PE", -1))),
    "bull-put": Shape("Bull put spread", "up", ((1, "PE", -1.5), (-1, "PE", -0.5))),
    "bear-call": Shape("Bear call spread", "down", ((1, "CE", 1.5), (-1, "CE", 0.5))),
    "straddle": Shape("Buy straddle", "big move", ((1, "CE", 0), (1, "PE", 0))),
    "strangle": Shape("Buy strangle", "big move", ((1, "CE", 0.6), (1, "PE", -0.6))),
    "short-straddle": Shape("Sell straddle", "calm", ((-1, "CE", 0), (-1, "PE", 0))),
    "short-strangle": Shape("Sell strangle", "calm", ((-1, "CE", 1), (-1, "PE", -1))),
    "condor": Shape(
        "Iron condor", "calm", ((1, "PE", -2), (-1, "PE", -1), (-1, "CE", 1), (1, "CE", 2))
    ),
    "fly": Shape(
        "Iron butterfly", "calm", ((1, "PE", -1), (-1, "PE", 0), (-1, "CE", 0), (1, "CE", 1))
    ),
}


class NoStrikes(RuntimeError):
    """The chain has no strikes with prices where the structure needs them."""


def place(shape: Shape, board: Board) -> list[tuple[str, int]]:
    """(option, +1 or -1) for each leg."""

    def quoted(strike: float, right: str) -> bool:
        q = board.quotes.get(board.key(strike, right))
        return bool(q and q.bid and q.ask)

    usable = {r: [s for s in board.strikes if quoted(s, r)] for r in ("CE", "PE")}
    pair = [board.quotes.get(board.key(board.near, r)) for r in ("CE", "PE")]
    costs = [q.middle for q in pair if q and q.middle]
    if not usable["CE"] or not usable["PE"] or len(costs) < 2:
        msg = "Too few strikes have a bid and an offer now"
        raise NoStrikes(msg)
    move = sum(costs)
    out: list[tuple[str, int]] = []
    held: dict[float, float] = {}
    """Distance -> strike, so the same distance is the same strike on both sides."""
    for side, right, far in sorted(shape.legs, key=lambda leg: abs(leg[2])):
        strike = held.get(far)
        if strike is None:
            # Further out than the last one on this side, never the same strike twice.
            inner = [s for f, s in held.items() if f * far >= 0 and abs(f) < abs(far)]
            room = [
                s
                for s in usable[right]
                if far == 0 or all((s - i) * far > 0 for i in [*inner, board.near])
            ]
            if not room:
                msg = "No strike far enough out has a bid and an offer now"
                raise NoStrikes(msg)
            strike = min(room, key=lambda s: abs(s - (board.near + far * move)))
            held[far] = strike
        out.append((board.key(strike, right), side))
    return sorted(out, key=lambda leg: float(leg[0].split(":")[3]))
