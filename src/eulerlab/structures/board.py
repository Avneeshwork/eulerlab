"""The live option chain of one index or share and one expiry.

Two of Dhan's answers make it. Its option chain request brings every strike at once,
but may be asked only once in three seconds. Its price feed is quicker, and is on for the
strikes somebody is looking at. Whichever is newer is shown.

Volatility and Greeks are worked out here from the bids and offers on the page, so they
agree with the payoff chart, which is drawn from the same numbers.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from statistics import median
from typing import Any

from eulerlab.live import options
from eulerlab.live.ticks import Tick, market_open, utc_now
from eulerlab.master.derivatives import Right
from eulerlab.options.iv import greeks, implied_vol
from eulerlab.structures.value import years_left

EVERY_S = 3.0
"""Dhan answers the same option chain request once in three seconds (research 311)."""
SHUT_S = 60.0
PARITY = 5
"""Strikes nearest the money whose calls and puts give the forward."""

Ask = Callable[[str, dict[str, Any]], dict[str, Any]]
"""(path, body) -> Dhan's answer. Raises BrokerError or DhanError."""


@dataclass(frozen=True, slots=True)
class Quote:
    """One option as last seen, from either source."""

    bid: float | None
    ask: float | None
    last: float | None
    at: datetime
    bid_size: float = 0.0
    ask_size: float = 0.0
    open_interest: float | None = None
    interest_before: float | None = None
    volume: float | None = None
    previous_close: float | None = None

    @property
    def middle(self) -> float | None:
        """Between the bid and the offer; the last trade when one is missing."""
        return (self.bid + self.ask) / 2 if self.bid and self.ask else self.last


@dataclass(frozen=True)
class Snapshot:
    """One whole chain, as Dhan sent it."""

    at: datetime
    level: float | None
    """The index or share itself."""
    quotes: dict[str, Quote]


def _positive(value: Any) -> float | None:
    number = float(value or 0)
    return number if number > 0 else None


def read(name: str, expiry: str, answer: Mapping[str, Any], at: datetime) -> Snapshot:
    data = answer.get("data") or {}
    quotes = {}
    for strike, pair in (data.get("oc") or {}).items():
        for side, right in (("ce", "CE"), ("pe", "PE")):
            row = pair.get(side)
            if not row:
                continue
            quotes[f"OPT:{name}:{expiry}:{float(strike):g}:{right}"] = Quote(
                bid=_positive(row.get("top_bid_price")),
                ask=_positive(row.get("top_ask_price")),
                last=_positive(row.get("last_price")),
                at=at,
                bid_size=float(row.get("top_bid_quantity") or 0),
                ask_size=float(row.get("top_ask_quantity") or 0),
                open_interest=float(row.get("oi") or 0),
                interest_before=float(row.get("previous_oi") or 0),
                volume=float(row.get("volume") or 0),
                previous_close=_positive(row.get("previous_close_price")),
            )
    return Snapshot(at, _positive(data.get("last_price")), quotes)


@dataclass
class _Held:
    snapshot: Snapshot | None = None
    asked: float = -math.inf
    problem: str = ""
    lock: threading.Lock = field(default_factory=threading.Lock)


class Chains:
    """Dhan's option chains, each asked for no oftener than it allows."""

    def __init__(self, ask: Ask, *, now: Callable[[], datetime] = utc_now) -> None:
        self._ask = ask
        self._now = now
        self._held: dict[tuple[str, str], _Held] = {}
        self._lock = threading.Lock()

    def peek(self, name: str, expiry: str) -> Snapshot | None:
        """The chain last read, without asking Dhan."""
        held = self._held.get((name, expiry))
        return held.snapshot if held else None

    def get(self, name: str, expiry: str) -> tuple[Snapshot | None, str]:
        """The newest chain, and why it could not be read again just now."""
        with self._lock:
            held = self._held.setdefault((name, expiry), _Held())
        with held.lock:
            wait = EVERY_S if market_open("OPT", self._now()) else SHUT_S
            if held.problem:
                wait = max(wait, 10.0)
            if time.monotonic() - held.asked < wait:
                return held.snapshot, held.problem
            held.asked = time.monotonic()
            on = options.underlying_of(name)
            if on is None:
                held.problem = f"Dhan does not list {name}"
                return held.snapshot, held.problem
            body = {
                "UnderlyingScrip": on.security_id,
                "UnderlyingSeg": on.segment,
                "Expiry": expiry,
            }
            try:
                held.snapshot = read(name, expiry, self._ask("/optionchain", body), self._now())
                held.problem = ""
            except Exception as exc:  # shown on the page, and asked again in ten seconds
                held.problem = str(exc)[:200] or type(exc).__name__
            return held.snapshot, held.problem


def newest(old: Quote | None, tick: Tick | None) -> Quote | None:
    """The feed's price when it is the later one, with what only the chain tells."""
    if tick is None or (old is not None and old.at >= tick.knowledge_time):
        return old
    interest, volume = tick.open_interest, tick.day_volume
    if old is not None:
        interest = old.open_interest if interest is None else interest
        volume = old.volume if volume is None else volume
    return Quote(
        bid=tick.bids[0][0] if tick.bids else None,
        ask=tick.asks[0][0] if tick.asks else None,
        last=tick.price,
        at=tick.knowledge_time,
        bid_size=tick.bids[0][1] if tick.bids else 0.0,
        ask_size=tick.asks[0][1] if tick.asks else 0.0,
        open_interest=interest,
        interest_before=old.interest_before if old else None,
        volume=volume,
        previous_close=tick.previous_close or (old.previous_close if old else None),
    )


@dataclass(frozen=True)
class Board:
    name: str
    expiry: date
    level: float
    forward: float
    vol: float | None
    """At the money: the mean of the call's and the put's."""
    near: float
    """The strike nearest the forward."""
    quotes: dict[str, Quote]
    vols: dict[str, float | None]
    now: datetime

    def key(self, strike: float, right: str) -> str:
        return f"OPT:{self.name}:{self.expiry.isoformat()}:{strike:g}:{right}"

    @property
    def strikes(self) -> list[float]:
        return sorted({float(k.split(":")[3]) for k in self.quotes})

    @property
    def carry(self) -> float:
        return self.forward / self.level


def _forward(quotes: Mapping[tuple[float, str], Quote], level: float | None) -> float | None:
    """From put-call parity at the strikes where a call and a put cost nearly the same.
    # ASSUMPTION: A-250 — no interest is taken off, which moves a far expiry's a little."""
    gaps = []
    for strike in {s for s, _ in quotes}:
        call, put = quotes.get((strike, "CE")), quotes.get((strike, "PE"))
        if call and put and call.bid and call.ask and put.bid and put.ask:
            gap = (call.bid + call.ask - put.bid - put.ask) / 2
            gaps.append((abs(gap), strike + gap))
    if gaps:
        return median(f for _, f in sorted(gaps)[:PARITY])
    return level


def build(
    name: str,
    expiry: date,
    snapshot: Snapshot | None,
    last: Callable[[str], Tick | None],
    listed: list[float],
    now: datetime,
) -> Board | None:
    """None when there is no price of anything yet."""
    held = snapshot.quotes if snapshot else {}
    quotes: dict[str, Quote] = {}
    by: dict[tuple[float, str], Quote] = {}
    for strike in listed:
        for right in ("CE", "PE"):
            key = f"OPT:{name}:{expiry.isoformat()}:{strike:g}:{right}"
            quote = newest(held.get(key), last(key))
            if quote is not None:
                quotes[key] = by[strike, right] = quote
    level = snapshot.level if snapshot else None
    forward = _forward(by, level)
    if forward is None or not quotes:
        return None
    years = years_left(expiry, now)
    vols = {}
    for (strike, right), quote in by.items():
        price = quote.middle
        vols[f"OPT:{name}:{expiry.isoformat()}:{strike:g}:{right}"] = (
            implied_vol(
                price=price,
                forward=forward,
                strike=strike,
                years=years,
                discount=1.0,
                right=Right(right),
            )
            if price
            else None
        )
    near = min((s for s, _ in by), key=lambda s: abs(s - forward))
    pair = [vols.get(f"OPT:{name}:{expiry.isoformat()}:{near:g}:{r}") for r in ("CE", "PE")]
    solved = [v for v in pair if v is not None]
    return Board(
        name=name,
        expiry=expiry,
        level=level or forward,
        forward=forward,
        vol=sum(solved) / len(solved) if solved else None,
        near=near,
        quotes=quotes,
        vols=vols,
        now=now,
    )


def _cell(board: Board, key: str) -> dict[str, Any] | None:
    quote = board.quotes.get(key)
    if quote is None:
        return None
    _, _, _, strike, right = key.split(":")
    vol = board.vols.get(key)
    found = greeks(
        forward=board.forward,
        strike=float(strike),
        years=years_left(board.expiry, board.now),
        vol=vol or 0.0,
        discount=1.0,
        right=Right(right),
    )
    interest, before = quote.open_interest, quote.interest_before
    return {
        "key": key,
        "bid": quote.bid,
        "ask": quote.ask,
        "last": quote.last,
        "close": quote.previous_close,
        "oi": interest,
        "oi_change": interest - before if interest is not None and before is not None else None,
        "volume": quote.volume,
        "iv": vol,
        "delta": found and found.delta,
        "gamma": found and found.gamma,
        "theta": found and found.theta / 365,
        "vega": found and found.vega / 100,
    }


def view(board: Board, around: int) -> dict[str, Any]:
    """`around` strikes either side of the money, and what the whole chain adds up to."""
    strikes = board.strikes
    middle = strikes.index(board.near)
    shown = strikes[max(0, middle - around) : middle + around + 1] if around else strikes
    calls = {s: board.quotes.get(board.key(s, "CE")) for s in strikes}
    puts = {s: board.quotes.get(board.key(s, "PE")) for s in strikes}
    interest = {
        side: {s: (q.open_interest or 0.0) if q else 0.0 for s, q in held.items()}
        for side, held in (("CE", calls), ("PE", puts))
    }
    total = {side: sum(rows.values()) for side, rows in interest.items()}
    pair = [q.middle if q else None for q in (calls[board.near], puts[board.near])]
    straddle = pair[0] + pair[1] if pair[0] and pair[1] else None
    return {
        "level": board.level,
        "forward": board.forward,
        "vol": board.vol,
        "near": board.near,
        "days": years_left(board.expiry, board.now) * 365,
        "straddle": straddle,
        "put_call": total["PE"] / total["CE"] if total["CE"] else None,
        "pain": _pain(interest) if any(total.values()) else None,
        "rows": [
            {
                "strike": s,
                "call": _cell(board, board.key(s, "CE")),
                "put": _cell(board, board.key(s, "PE")),
            }
            for s in shown
        ],
        "strikes": strikes,
    }


def _pain(interest: Mapping[str, Mapping[float, float]]) -> float:
    """The settlement at which everything written would pay out least."""
    calls, puts = interest["CE"], interest["PE"]

    def paid(level: float) -> float:
        return sum(n * max(level - s, 0) for s, n in calls.items()) + sum(
            n * max(s - level, 0) for s, n in puts.items()
        )

    return min(calls, key=paid)
