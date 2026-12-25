"""Several option orders sent as one structure (ADR-282).

Dhan has no single order for a structure, so its legs go one by one, and only some of
them may fill. The rules, for opening and for closing:

- Nothing is sent until every leg has a bid and an offer.
- What is bought goes first, and what is sold only once all of it has filled. Opening,
  that means the protection is there before the option it protects against. Closing, that
  sold options are bought back before their protection is given up.
- An order not filled in `chase_s` is cancelled, and priced again from the market.
- An opening order never goes past the worst price shown at the review. If the rest does
  not fill in time the job stops, and the book decides what becomes of the filled legs.
  Closing has no such limit and does not give up.
- A leg larger than the exchange takes in one order is cut into several.

Every order goes through the `OMS`: its number is worked out from the job, so a restart
cannot send one twice, and what filled is read from the journal, never remembered here.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from eulerlab.backtest.events import Order, client_order_id
from eulerlab.config import StructuresConfig, load_execution
from eulerlab.costs.schedule import Side
from eulerlab.live.ticks import IST, Tick
from eulerlab.oms.ems import RateLimitExceeded
from eulerlab.oms.killswitch import KillSwitchTripped
from eulerlab.oms.limit_price import through_touch, to_tick
from eulerlab.oms.oms import OMS, Execution
from eulerlab.oms.states import OrderState, is_terminal

WORKING, STOPPING, DONE, SHORT = "working", "stopping", "done", "short"
"""`short` ended with something left unfilled."""
WIDEST = 4
AGAIN_S = 15.0
"""A closing order the broker refused is tried again after this long."""


@dataclass
class Want:
    key: str
    side: int
    """+1 to buy, -1 to sell."""
    quantity: int
    lot: int
    tick: float
    freeze: int = 0
    worst: float | None = None
    """An opening order's price may not pass this."""

    @property
    def largest(self) -> int:
        """The most one order may ask for, in whole lots."""
        most = (self.freeze - 1) // self.lot * self.lot if self.freeze else self.quantity
        return max(self.lot, most)


@dataclass
class Sent:
    leg: int
    turn: int
    """How many times this leg had been priced before."""
    coid: str
    quantity: int
    limit: float
    at: str


@dataclass
class Job:
    id: str
    opens: bool
    wants: list[Want]
    started: str
    phase: str = WORKING
    why: str = ""
    first_fill: str = ""
    refused: str = ""
    """When the broker last refused a closing order."""
    sent: list[Sent] = field(default_factory=list)

    @property
    def active(self) -> bool:
        return self.phase in (WORKING, STOPPING)

    @classmethod
    def read(cls, saved: dict[str, Any]) -> Job:
        wants = [Want(**w) for w in saved["wants"]]
        return cls(**{**saved, "wants": wants, "sent": [Sent(**s) for s in saved["sent"]]})


class Sender:
    """Moves a job on by one look at the market. Call `step` often."""

    def __init__(
        self,
        oms: OMS,
        config: StructuresConfig,
        strategy: str,
        *,
        quote: Callable[[str], Tick | None],
        fills: Callable[[], dict[str, Execution]],
        save: Callable[[], None],
        now: Callable[[], datetime],
    ) -> None:
        self.oms = oms
        self.config = config
        self.caps = load_execution()
        self.strategy = strategy
        self.quote = quote
        self.fills = fills
        self.save = save
        self.now = now

    def filled(self, job: Job, leg: int) -> int:
        done = self.fills()
        return sum(done[s.coid].quantity for s in job.sent if s.leg == leg and s.coid in done)

    def left(self, job: Job) -> dict[int, int]:
        got = {i: w.quantity - self.filled(job, i) for i, w in enumerate(job.wants)}
        return {i: n for i, n in got.items() if n > 0}

    def waiting(self, job: Job) -> list[Sent]:
        """Orders that could still fill."""
        states = self.oms.states()
        return [s for s in job.sent if s.coid in states and not is_terminal(states[s.coid])]

    def step(self, job: Job) -> None:
        if not job.active:
            return
        for sent in self.waiting(job):
            self.oms.poll(sent.coid)
        if job.opens and not job.first_fill and any(s.coid in self.fills() for s in job.sent):
            job.first_fill = self.now().isoformat()
        if job.phase == WORKING:
            self._work(job)
        if job.phase == STOPPING:
            self._settle(job)

    def halt(self, job: Job, why: str) -> None:
        """Send nothing more. Ends once nothing sent can still fill."""
        if job.phase == WORKING:
            job.phase, job.why = STOPPING, why
            self.save()

    def _settle(self, job: Job) -> None:
        for sent in self.waiting(job):
            if self.oms.state(sent.coid) is not OrderState.UNKNOWN:
                self.oms.cancel(sent.coid)
        if not self.waiting(job):
            job.phase = SHORT if self.left(job) else DONE
            self.save()

    def _seconds(self, since: str) -> float:
        return (self.now() - datetime.fromisoformat(since)).total_seconds()

    def _late(self, job: Job) -> str:
        if not job.opens:
            return ""
        if not job.first_fill:
            waited = self._seconds(job.started) > self.config.start_within_s
            return "The prices moved away, so nothing was bought or sold" if waited else ""
        orders = sum(math.ceil(w.quantity / w.largest) for w in job.wants)
        most = self.config.complete_within_s + orders - len(job.wants)
        return "Not every leg filled in time" if self._seconds(job.first_fill) > most else ""

    def _work(self, job: Job) -> None:
        left = self.left(job)
        if not left:
            job.phase = DONE
            self.save()
            return
        if why := self._late(job):
            self.halt(job, why)
            return
        if job.opens and self.oms.kill_switch.is_tripped():
            self.halt(job, "The kill switch is on")
            return
        if job.refused and self._seconds(job.refused) < AGAIN_S:
            return
        if job.opens and not job.sent and not all(self._both(w.key) for w in job.wants):
            return
        bought = [i for i in left if job.wants[i].side > 0]
        if bought and not self._legs(job, bought, left):
            return
        left = self.left(job)
        if not any(job.wants[i].side > 0 for i in left):
            self._legs(job, list(left), left)
            if not self.left(job):
                job.phase = DONE
                self.save()

    def _legs(self, job: Job, legs: list[int], left: dict[int, int]) -> bool:
        """False once the job should send nothing more for now."""
        for i in legs:
            self._leg(job, i, left[i])
            if job.phase != WORKING or job.refused:
                return False
        return True

    def _both(self, key: str) -> Tick | None:
        tick = self.quote(key)
        return tick if tick and tick.bids and tick.asks else None

    def _limit(self, job: Job, want: Want, turn: int) -> float | None:
        """Just past the other side. None while the market is beyond the worst price."""
        tick, buy = self.quote(want.key), want.side > 0
        if tick is None:
            return None
        there = tick.asks if buy else tick.bids
        if not there or (job.opens and not (tick.bids and tick.asks)):
            return None
        bid = tick.bids[0][0] if tick.bids else tick.asks[0][0]
        ask = tick.asks[0][0] if tick.asks else bid
        cap = self.caps.exit_cap_bps * min(turn + 1, WIDEST)
        limit = through_touch(buy=buy, bid=bid, ask=ask, tick=want.tick, cap_bps=cap)
        limit = max(limit, want.tick)
        if want.worst is None:
            return limit
        if (ask > want.worst) if buy else (bid < want.worst):
            return None
        return min(limit, want.worst) if buy else max(limit, want.worst)

    def _leg(self, job: Job, leg: int, left: int) -> None:
        want = job.wants[leg]
        waiting = [s for s in self.waiting(job) if s.leg == leg]
        if waiting:
            for sent in waiting:
                old = self._seconds(sent.at) >= self.config.chase_s
                if old and self.oms.state(sent.coid) is not OrderState.UNKNOWN:
                    self.oms.cancel(sent.coid)
            return  # priced again at the next step, once nothing of it can fill
        turn = 1 + max((s.turn for s in job.sent if s.leg == leg), default=-1)
        limit = self._limit(job, want, turn)
        if limit is None:
            return
        while left > 0:
            quantity = min(left, want.largest)
            left -= quantity
            if not self._send(job, leg, turn, quantity, limit):
                return

    def _send(self, job: Job, leg: int, turn: int, quantity: int, limit: float) -> bool:
        want, now = job.wants[leg], self.now()
        day = datetime.fromisoformat(job.started).astimezone(IST).date()
        coid = client_order_id(self.strategy, day, f"{job.id}|{want.key}", len(job.sent))
        job.sent.append(Sent(leg, turn, coid, quantity, limit, now.isoformat()))
        self.save()  # before it goes: a restart then knows whose it is
        side = Side.BUY if want.side > 0 else Side.SELL
        order = Order(coid, self.strategy, day, want.key, side, quantity)
        try:
            state = self.oms.submit(order, price=limit, reduces=not job.opens, confirm=False)
        except KillSwitchTripped:
            self.halt(job, "The kill switch is on")
            return False
        except RateLimitExceeded:
            return False  # written down as not sent; the next step tries again
        if state is OrderState.REJECTED:
            said = str(self.oms.history(coid)[-1].detail.get("detail") or "no reason given")
            if job.opens:
                self.halt(job, f"Refused: {said}")
            else:
                job.why, job.refused = f"Refused: {said}", now.isoformat()
                self.save()
            return False
        job.refused = ""
        self.oms.poll(coid)
        return True


def worst_price(side: int, bid: float, ask: float, tick: float, config: StructuresConfig) -> float:
    """The furthest an opening order may go from the prices at the review."""
    touch = ask if side > 0 else bid
    slack = max(touch * config.slack_share, tick * config.slack_ticks)
    return max(tick, to_tick(touch + side * slack, tick, up=side < 0))
