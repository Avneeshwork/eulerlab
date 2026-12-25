"""The book of option structures: what was opened together, what it is worth, and how it
is closed together (ADR-282).

The same code runs paper and real money. Only the broker behind the order manager
differs: `PaperExchange`, which fills from live bids and offers, or the operator's Dhan
account. Every order is in the journal, and what is held is worked out from it.

**What stands between a press and real money**, as for crypto (ADR-265):

- Off until `make dhan-options-check` has passed and the operator types `PHRASE`. That lasts until midnight and ends with a
  restart, the operator's own loss limit, or the kill switch.
- A structure that opens takes two presses: `review` says what it means and gives a pass,
  `place` spends it. No leg may go past the worst price the review showed.
- No agent or strategy may switch it on or open anything.
- Closing always works, and never closes more than Dhan says is held.

No limit is set until the operator sets one (ADR-262).
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from eulerlab import constitution, disk
from eulerlab.broker import dhan_options
from eulerlab.broker.dhan import DhanClient
from eulerlab.config import StructuresConfig, load_manual_trading, load_structures
from eulerlab.costs.model import cost_of_exercise
from eulerlab.costs.schedule import Side
from eulerlab.live import options
from eulerlab.live.hub import Hub, Watcher
from eulerlab.live.ticks import IST, Tick, tradable, utc_now
from eulerlab.manual.book import Refused
from eulerlab.manual.exchange import PaperExchange
from eulerlab.manual.instruments import CARRY, Instrument, NotTradable, instrument
from eulerlab.manual.real import PHRASE
from eulerlab.master.derivatives import Right
from eulerlab.oms import ems
from eulerlab.oms.broker import BrokerError
from eulerlab.oms.journal import Journal
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.oms.oms import OMS, Execution
from eulerlab.structures.board import Chains, Quote, newest
from eulerlab.structures.sender import DONE, SHORT, Job, Sender, Want, worst_price
from eulerlab.structures.value import ENDS, Leg, ends_at, pays, summarise

Money = Literal["paper", "real"]
CHECKED = "checked.json"
"""Written by `make dhan-options-check` when it passes."""
PASS_S = 60.0
READ_S = 5.0
"""Between readings of the Dhan account."""
ABSENT_S = 20.0
"""An order Dhan does not list may still be on its way until this old."""
SETTLED_AFTER = timedelta(minutes=10)
"""After the last trade, before the index's closing level is taken as final."""
MOST_LEGS = 8


@dataclass
class Limits:
    """The operator's, in rupees. None: no limit."""

    loss: float | None = None
    """In one day, after charges, counting what is open."""
    risk: float | None = None
    """The most one structure may lose at expiry. One without a limit is then refused."""
    count: int | None = None
    """New structures in one day."""


@dataclass
class Held:
    """One leg, with the exchange's terms on the day it was opened."""

    key: str
    side: int
    quantity: int
    inst: Instrument
    freeze: int
    settled: float | None = None
    """What one unit paid at expiry."""

    @property
    def expiry(self) -> date:
        return date.fromisoformat(self.key.split(":")[2])

    @property
    def strike(self) -> float:
        return float(self.key.split(":")[3])

    @property
    def right(self) -> Right:
        return Right(self.key.split(":")[4])


@dataclass
class Structure:
    id: str
    name: str
    underlying: str
    legs: list[Held]
    at: str
    level: float
    """The index or share when it was opened."""
    keep: bool = False
    """Keep the legs that filled when the others did not."""
    before_expiry: bool = False
    stop: float | None = None
    target: float | None = None
    """Rupees lost or made, for the whole structure, at which it is closed."""
    jobs: list[Job] = field(default_factory=list)
    closed: str = ""
    why: str = ""

    @property
    def job(self) -> Job | None:
        return self.jobs[-1] if self.jobs and self.jobs[-1].active else None


@dataclass(frozen=True)
class LegBook:
    """What one leg's fills add up to."""

    bought: int = 0
    sold: int = 0
    paid: float = 0.0
    got: float = 0.0
    costs: float = 0.0

    @property
    def held(self) -> int:
        return self.bought - self.sold


@dataclass(frozen=True)
class Wish:
    """One leg as the page asks for it."""

    key: str
    side: int
    lots: int


@dataclass(frozen=True)
class Reviewed:
    name: str
    wants: list[Want]
    keep: bool
    before_expiry: bool
    level: float


class StructureBook:
    def __init__(
        self,
        money: Money,
        hub: Hub,
        chains: Chains,
        *,
        root: Path,
        client: DhanClient | None = None,
        kill_switch: KillSwitch | None = None,
        governor: ems.Governor | None = None,
        config: StructuresConfig | None = None,
        look_up: Callable[[str], Instrument] = instrument,
        now: Callable[[], datetime] = utc_now,
        changed: Callable[[], None] = lambda: None,
    ) -> None:
        self.money = money
        self.hub = hub
        self.chains = chains
        self.root = root
        self.client = client or DhanClient()
        self.config = config or load_structures()
        self.late_after_s = load_manual_trading().late_after_s
        self.look_up = look_up
        self.now = now
        self._tell = changed
        self.version = 0
        self.notes: deque[dict[str, Any]] = deque(maxlen=30)
        self._lock = threading.RLock()
        self._until: datetime | None = None
        self._passes: dict[str, tuple[Reviewed, float]] = {}
        self._over: dict[str, datetime] = {}
        """Since when a structure has been past its stop or target."""
        self._filled: tuple[int, dict[str, Execution]] | None = None
        self.account: dict[str, int] = {}
        """What Dhan says is held, by option."""
        self.free: float | None = None
        self.problem = ""
        self.missing: list[str] = []
        self._read_at = float("-inf")
        self._read_with = 0
        """How many orders had filled at that reading. One since then makes it old."""
        self._wanted = 0.0
        root.mkdir(parents=True, exist_ok=True)
        saved = self._load()
        self.structures: dict[str, Structure] = {
            s["id"]: _structure(s) for s in saved.get("structures", [])
        }
        self.limits = Limits(**saved.get("limits", {}))
        self.day: dict[str, Any] = saved.get("day", {})
        self.marks: dict[str, float] = saved.get("marks", {})
        self.paper = PaperExchange(root / "exchange.json", self.quote) if money == "paper" else None
        self.oms = OMS(
            self.paper or dhan_options.DhanOptions(self.client),
            journal=Journal(root / "orders.jsonl"),
            governor=governor or (ems.Governor() if self.paper else ems.live_governor()),
            kill_switch=kill_switch,
            absent_after=None if self.paper else ABSENT_S,
        )
        self.sender = Sender(
            self.oms,
            self.config,
            f"structures-{money}",
            quote=self.quote,
            fills=self.fills,
            save=self._save,
            now=now,
        )
        self.oms.recover()
        for one in self.structures.values():
            if one.job and one.job.opens:
                self.sender.halt(one.job, "The workbench stopped while this was being opened")

    # --- its own file -----------------------------------------------------------------------

    def _load(self) -> dict[str, Any]:
        path = self.root / "book.json"
        return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}

    def _save(self) -> None:
        body = {
            "structures": [asdict(s) for s in self.structures.values()],
            "limits": asdict(self.limits),
            "day": self.day,
            "marks": self.marks,
        }
        tmp = self.root / "book.tmp"
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(body, handle)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(self.root / "book.json")

    def _changed(self) -> None:
        self._save()
        self.version += 1
        self._tell()

    def _say(self, text: str, tone: str = "") -> None:
        at = self.now().isoformat()
        number = f"{self.money}-{at}-{len(self.notes)}"
        self.notes.append({"id": number, "at": at, "text": text, "tone": tone})

    # --- prices -------------------------------------------------------------------------------

    def _seen(self, key: str) -> Quote | None:
        _, name, expiry, _, _ = key.split(":")
        snapshot = self.chains.peek(name, expiry)
        old = snapshot.quotes.get(key) if snapshot else None
        return newest(old, self.hub.last(key))

    def quote(self, key: str) -> Tick | None:
        """The bid and offer now, from the feed or the chain, if new enough to trade on."""
        seen, tick = self._seen(key), self.hub.last(key)
        if seen is None or not tradable(key, self.now()):
            return None
        if (self.now() - seen.at).total_seconds() > self.late_after_s:
            return None
        if tick is not None and tick.knowledge_time == seen.at:
            return tick
        return Tick(
            key=key,
            price=seen.last or seen.middle or 0.0,
            event_time=seen.at,
            knowledge_time=seen.at,
            day_volume=seen.volume,
            bids=((seen.bid, seen.bid_size),) if seen.bid else (),
            asks=((seen.ask, seen.ask_size),) if seen.ask else (),
        )

    def mark(self, key: str) -> float | None:
        """Between the bid and the offer, however old: for showing, not for trading."""
        seen = self._seen(key)
        return (seen.middle if seen else None) or self.marks.get(key)

    # --- what the fills add up to ----------------------------------------------------------------

    def fills(self) -> dict[str, Execution]:
        size = len(self.oms.journal.read())
        if self._filled is None or self._filled[0] != size:
            self._filled = (size, {x.client_order_id: x for x in self.oms.executions()})
        return self._filled[1]

    def leg(self, one: Structure, at: int) -> LegBook:
        leg, done = one.legs[at], self.fills()
        bought = sold = 0
        paid = got = costs = 0.0
        for job in one.jobs:
            for sent in job.sent:
                want = job.wants[sent.leg]
                x = done.get(sent.coid)
                if want.key != leg.key or x is None:
                    continue
                day = datetime.fromisoformat(sent.at).astimezone(IST).date()
                costs += leg.inst.cost(x.side, x.price, x.quantity, day, CARRY)
                if x.side is Side.BUY:
                    bought, paid = bought + x.quantity, paid + x.quantity * x.price
                else:
                    sold, got = sold + x.quantity, got + x.quantity * x.price
        return LegBook(bought, sold, paid, got, costs)

    def holds(self, one: Structure) -> dict[int, int]:
        """Leg -> units still held, below zero when sold."""
        out = {i: self.leg(one, i).held for i, x in enumerate(one.legs) if x.settled is None}
        return {i: n for i, n in out.items() if n}

    def made(self, one: Structure) -> float:
        """Rupees since it was opened, after the charges so far, at the middle prices."""
        total = 0.0
        for i, held in enumerate(one.legs):
            fills = self.leg(one, i)
            total += fills.got - fills.paid - fills.costs
            if not fills.held:
                continue
            if held.settled is not None:
                total += fills.held * held.settled - self._expiry_costs(held, fills.held)
            else:
                mark = self.mark(held.key)
                side_price = fills.paid / fills.bought if fills.held > 0 else fills.got / fills.sold
                total += fills.held * (side_price if mark is None else mark)
        return total

    def _expiry_costs(self, leg: Held, held: int) -> float:
        """The tax on a bought option that pays at expiry. Nothing when it is worthless.
        # ASSUMPTION: A-253 — Dhan's Rs 20 and GST on an exercised contract."""
        if not leg.settled:
            return 0.0
        fee = 23.6
        if held < 0:
            return fee
        way = 1 if leg.right is Right.CALL else -1
        tax = cost_of_exercise(
            trade_date=leg.expiry,
            settlement_price=Decimal(str(leg.strike + way * leg.settled)),
            strike=Decimal(str(leg.strike)),
            quantity=held,
            is_call=leg.right is Right.CALL,
        )
        return fee + float(tax.total)

    def total(self) -> float:
        return sum(self.made(s) for s in self.structures.values())

    def today(self) -> float:
        return self.total() - float(self.day.get("opening", 0.0))

    # --- the switch -----------------------------------------------------------------------------

    @property
    def on(self) -> bool:
        return self.paper is not None or (self._until is not None and self.now() < self._until)

    def switch_on(self, phrase: str) -> None:
        constitution.refuse_agents("live_account", "switch real money on")
        if self.paper is not None:
            raise Refused("Paper has no switch")
        if phrase != PHRASE:
            raise Refused(f"Type {PHRASE} to switch real money on")
        with self._lock:
            self._no_switch()
            if disk.free_gb(self.root) < disk.TRADE_GB:
                raise Refused("The disk is almost full, and every order must be written down first")
            self.read_account(0)
            if self.problem:
                raise Refused(self.problem)
            if self.missing:
                raise Refused(f"Still needed: {', '.join(self.missing)}")
            self._no_loss()
            local = self.now().astimezone(IST)
            self._until = local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                days=1
            )
            self._changed()

    def switch_off(self) -> None:
        with self._lock:
            if self._until is not None:
                self._until = None
                self._passes.clear()
                self._changed()

    def _no_switch(self) -> None:
        if self.oms.kill_switch.is_tripped():
            raise Refused(
                f"The kill switch is on: {self.oms.kill_switch.reason()}. You can still close"
            )

    def _no_loss(self) -> None:
        if self.day.get("stopped"):
            raise Refused(
                f"Your loss limit of ₹{self.limits.loss or 0:,.0f} a day is reached. "
                "You can still close, or change the limit"
            )

    def read_account(self, age: float = READ_S) -> None:
        """Positions and money from Dhan, no older than `age` seconds. `problem` says why
        they could not be read."""
        if self.paper is not None or time.monotonic() - self._read_at < age:
            return
        self._read_at, self._read_with = time.monotonic(), len(self.fills())
        before = (self.account, self.free, self.problem, self.missing)
        try:
            self.account = self.oms.adapter.positions()
            # Dhan's own spelling.
            self.free = float(self.client.funds().get("availabelBalance") or 0)
            found = self.client.addresses()
            self.missing = [] if found else ["a fixed internet address registered with Dhan"]
            if not (self.root / CHECKED).exists():
                self.missing.append("a passed `make dhan-options-check`")
            self.problem = ""
        except (BrokerError, options.DhanError) as exc:
            self.problem = str(exc)
        if (self.account, self.free, self.problem, self.missing) != before:
            self.version += 1
            self._tell()

    # --- opening: review, then place -----------------------------------------------------------

    def review(
        self, name: str, wishes: Sequence[Wish], *, keep: bool, before_expiry: bool
    ) -> dict[str, Any]:
        """The first press: what it would mean, and the pass to send it. Sends nothing."""
        self._shape(wishes)
        terms = {w.key: self._terms(w.key) for w in wishes}  # these may ask the network,
        self.read_account(1)  # so they come before the lock the stops need
        with self._lock:
            self._roll()
            self._can_open(wishes)
            wants, legs = [], []
            for wish in wishes:
                inst, freeze = terms[wish.key]
                units = wish.lots * inst.lot
                want, touch = self._want(wish.key, wish.side, units, inst, freeze)
                wants.append(want)
                legs.append(leg_of(wish.key, wish.side * units, touch))
            level = self._level(wishes[0].key) or legs[0].strike
            at = summarise(legs, level, vol=None, now=self.now())
            worst_net = -sum(w.side * w.quantity * (w.worst or 0) for w in wants)
            net = -sum(x.quantity * x.price for x in legs)
            # Worse prices move the whole payoff down by the difference.
            least = None if at.least is None else at.least - (net - worst_net)
            self._check_risk(least)
        margin, why = self.margin_for(
            [(w.key, x.quantity, x.price) for w, x in zip(wants, legs, strict=True)]
        )
        if self.paper is None:
            self._check_money(margin, why, worst_net)
        token = secrets.token_urlsafe(16)
        asked = Reviewed(name, wants, keep, before_expiry, level)
        with self._lock:
            self._passes[token] = (asked, time.monotonic() + PASS_S)
        day = self.now().astimezone(IST).date()
        costs = [round_trip(terms[w.key][0], x, day) for w, x in zip(wants, legs, strict=True)]
        return {
            "pass": token,
            "net": net,
            "worst_net": worst_net,
            "least": least,
            "margin": margin,
            "margin_why": why,
            "costs": sum(costs),
        }

    def _want(
        self, key: str, side: int, quantity: int, inst: Instrument, freeze: int
    ) -> tuple[Want, float]:
        """An opening leg with the worst price it may go to, and the price now."""
        tick = self.quote(key)
        if tick is None or not (tick.bids and tick.asks):
            raise Refused(f"No bid and offer now for {spoken(key)}")
        bid, ask = tick.bids[0][0], tick.asks[0][0]
        worst = worst_price(side, bid, ask, inst.tick, self.config)
        want = Want(key, side, quantity, inst.lot, inst.tick, freeze, worst)
        return want, ask if side > 0 else bid

    def _terms(self, key: str) -> tuple[Instrument, int]:
        try:
            listed = options.contract(key)
        except options.DhanError as exc:
            raise Refused(str(exc)) from exc
        try:
            return self.look_up(key), listed.freeze if listed else 0
        except NotTradable as exc:
            raise Refused(str(exc)) from exc

    @staticmethod
    def _shape(wishes: Sequence[Wish]) -> None:
        if not 1 <= len(wishes) <= MOST_LEGS:
            raise Refused(f"A structure has 1 to {MOST_LEGS} legs")
        if len({w.key for w in wishes}) != len(wishes):
            raise Refused("The same option is there twice. Change its lots instead")
        if any(not w.key.startswith("OPT:") or w.side not in (1, -1) or w.lots < 1 for w in wishes):
            raise Refused("Each leg is an option, bought or sold, of one lot or more")
        if len({w.key.split(":")[1] for w in wishes}) != 1:
            raise Refused("All legs must be on the same index or share")

    def _can_open(self, wishes: Sequence[Wish]) -> None:
        constitution.refuse_agents("live_account", "open a structure")
        if not self.on:
            raise Refused("Real money is switched off. You can still close")
        self._no_switch()
        self._enforce()
        self._no_loss()
        if self.paper is None:
            self.read_account()
            if self.problem:
                raise Refused(self.problem)
            if self.oms.unresolved():
                raise Refused(
                    "Dhan has not said yet what became of an earlier order, so new ones wait. "
                    "You can still close"
                )
        if any(not tradable(w.key, self.now()) for w in wishes):
            raise Refused("The market is closed")
        today = self.now().astimezone(IST).date()
        for wish in wishes:
            listed = options.contract(wish.key)
            if listed and listed.kind == "OPTSTK" and ends_at(_expiry(wish.key)).date() == today:
                raise Refused(
                    "Share options cannot be opened on their expiry day: they end in delivery "
                    "of the shares, and Dhan does not allow it"
                )
        most, held = self.limits.count, today.isoformat()
        opened = sum(
            datetime.fromisoformat(s.at).astimezone(IST).date().isoformat() == held
            for s in self.structures.values()
        )
        if most is not None and opened >= most:
            raise Refused(f"Your limit of {most} new structures a day is reached")

    def _check_risk(self, least: float | None) -> None:
        limit = self.limits.risk
        if limit is None:
            return
        if least is None:
            raise Refused(f"This can lose without a limit. Your limit is ₹{limit:,.0f}")
        if -least > limit:
            raise Refused(f"This can lose ₹{-least:,.0f}. Your limit is ₹{limit:,.0f}")

    def _check_money(self, margin: float | None, why: str, net: float) -> None:
        if margin is None:
            raise Refused(f"Dhan did not say what margin this needs, so it was not sent. {why}")
        need = max(margin, -net)
        if self.free is not None and need > self.free:
            raise Refused(f"This needs ₹{need:,.0f}. Your Dhan account has ₹{self.free:,.0f} free")

    def margin_for(self, legs: Sequence[tuple[str, int, float]]) -> tuple[float | None, str]:
        """Dhan's own figure. Reading it sends no order, so paper asks too."""
        try:
            return dhan_options.margin(self.client, legs), ""
        except (BrokerError, options.DhanError) as exc:
            return None, str(exc)

    def place(self, ticket: str, token: str) -> str:
        """The second press. The same `ticket` twice is one structure."""
        with self._lock:
            if ticket in self.structures:
                return ticket
            asked, until = self._passes.pop(token, (None, 0.0))
            if asked is None or time.monotonic() > until:
                raise Refused("That review is too old. Look at it again")
            self._can_open([Wish(w.key, w.side, w.quantity // w.lot) for w in asked.wants])
            now = self.now().isoformat()
            self.structures[ticket] = one = Structure(
                id=ticket,
                name=asked.name,
                underlying=asked.wants[0].key.split(":")[1],
                legs=[
                    Held(w.key, w.side, w.quantity, self.look_up(w.key), w.freeze)
                    for w in asked.wants
                ],
                at=now,
                level=asked.level,
                keep=asked.keep,
                before_expiry=asked.before_expiry,
            )
            one.jobs.append(Job(f"{ticket}-0", opens=True, wants=asked.wants, started=now))
            self._changed()
            self._advance(one)
            return ticket

    # --- after it is open ----------------------------------------------------------------------

    def _find(self, number: str) -> Structure:
        one = self.structures.get(number)
        if one is None:
            raise Refused("That structure is not in this book")
        return one

    def close(self, number: str, *, leg: str | None = None, why: str = "Closed by you") -> None:
        """Get out of all of it, or of one leg."""
        with self._lock:
            one = self._find(number)
            if one.job and not one.job.opens:
                raise Refused("It is already being closed")
            if one.job:
                one.keep = False
                self.sender.halt(one.job, why)  # what filled is closed when this ends
            else:
                self._start_closing(one, why, leg)
            self._changed()
            self._advance(one)

    def _start_closing(self, one: Structure, why: str, leg: str | None = None) -> None:
        wants = []
        for i, held in self.holds(one).items():
            terms = one.legs[i]
            if leg is not None and terms.key != leg:
                continue
            wants.append(
                Want(
                    terms.key,
                    -1 if held > 0 else 1,
                    self._at_most(terms.key, held),
                    terms.inst.lot,
                    terms.inst.tick,
                    terms.freeze,
                )
            )
        wants = [w for w in wants if w.quantity > 0]
        if not wants:
            raise Refused("There is nothing left in it to close")
        now = self.now().isoformat()
        job = Job(f"{one.id}-{len(one.jobs)}", opens=False, wants=wants, started=now, why=why)
        one.jobs.append(job)

    def _at_most(self, key: str, held: int) -> int:
        """Never more than Dhan says is there: some may have been closed in its own app,
        and closing it twice would open the opposite."""
        if self.paper is not None:
            return abs(held)
        fresh = self._read_with == len(self.fills())
        self.read_account(2 if fresh else 0)
        if self.problem:
            raise Refused(self.problem)
        there = self.account.get(key, 0)
        return min(abs(held), abs(there)) if there * held > 0 else 0

    def finish(self, number: str) -> None:
        """Send the legs that did not fill again, at today's prices."""
        with self._lock:
            one = self._find(number)
            if one.job or one.closed or not self.holds(one):
                raise Refused("There is nothing to finish")
            wants = []
            for i, leg in enumerate(one.legs):
                left = leg.quantity - abs(self.leg(one, i).held)
                if left > 0 and leg.settled is None:
                    wants.append(self._want(leg.key, leg.side, left, leg.inst, leg.freeze)[0])
            if not wants:
                raise Refused("Every leg is filled")
            self._can_open([Wish(w.key, w.side, w.quantity // w.lot) for w in wants])
            now = self.now().isoformat()
            one.jobs.append(Job(f"{one.id}-{len(one.jobs)}", opens=True, wants=wants, started=now))
            self._changed()
            self._advance(one)

    def forget(self, number: str) -> None:
        """For one that was closed in Dhan's own app: what is left counts at its last price."""
        with self._lock:
            one = self._find(number)
            held = self.holds(one)
            if self.paper is not None or one.job or not held:
                raise Refused("Close it instead")
            self.read_account(2)
            if self.problem:
                raise Refused(self.problem)
            if any(self.account.get(one.legs[i].key, 0) for i in held):
                raise Refused("Dhan still holds some of it. Close it instead")
            for i in held:
                leg = one.legs[i]
                leg.settled = self.mark(leg.key) or 0.0
            self._end(one, "Closed outside EulerLab. Its result here is an estimate")
            self._changed()

    def set_exits(
        self, number: str, *, stop: float | None, target: float | None, before_expiry: bool
    ) -> None:
        with self._lock:
            one = self._find(number)
            now = self.made(one)
            if (stop is not None and now <= -stop) or (target is not None and now >= target):
                raise Refused("It is already past that. Close it instead")
            one.stop, one.target, one.before_expiry = stop, target, before_expiry
            self._over.pop(number, None)
            self._changed()

    def set_limits(self, limits: Limits) -> None:
        with self._lock:
            self.limits = limits
            self.day["stopped"] = False
            self._enforce()
            self._changed()

    def close_all(self) -> None:
        with self._lock:
            for one in list(self.structures.values()):
                job = one.job
                if (job and job.opens) or (not job and self.holds(one)):
                    self.close(one.id)

    def settle(self, number: str, level: float) -> None:
        """By hand, for one that expired while the workbench was off."""
        with self._lock:
            one = self._find(number)
            now = self.now()
            due = [i for i in self.holds(one) if now >= ends_at(one.legs[i].expiry)]
            if not due:
                raise Refused("Only an expired option is settled")
            self._settle(one, min(one.legs[i].expiry for i in due), level)

    def _settle(self, one: Structure, expiry: date, level: float) -> None:
        for i in self.holds(one):
            if one.legs[i].expiry == expiry:
                one.legs[i].settled = pays(one.legs[i].strike, one.legs[i].right, level)
        if one.job:  # nothing of it can fill any more
            self.sender.halt(one.job, "It expired")
        self._say(f"{one.underlying} {one.name} settled with {one.underlying} at {level:,.2f}")
        self._end(one, f"Settled at expiry, {one.underlying} at {level:,.2f}")
        self._changed()

    def _end(self, one: Structure, why: str) -> None:
        if not self.holds(one) and not one.closed:
            one.closed, one.why = self.now().isoformat(), why

    # --- the clock ----------------------------------------------------------------------------------

    def _advance(self, one: Structure) -> None:
        """Move its orders on, and deal with a job that has just ended."""
        job = one.job
        if job is None:
            last = one.jobs[-1]
            if last.opens and last.phase == SHORT and not one.keep and self.holds(one):
                self._undo(one, last.why)
            return
        before = (job.phase, len(job.sent), len(self.oms.journal.read()))
        self.sender.step(job)
        if job.active:
            if (job.phase, len(job.sent), len(self.oms.journal.read())) != before:
                self._changed()
            return
        label = f"{one.underlying} {one.name}"
        held = self.holds(one)
        if not job.opens:
            if held:
                self._say(f"{label}: closed that part. The rest is still open")
            else:
                self._say(f"{label} closed. {_result(self.made(one))} after charges")
                self._end(one, job.why)
        elif job.phase == DONE:
            self._say(f"{label} is open: every leg filled")
        elif not held:
            one.closed, one.why = self.now().isoformat(), job.why
            self._say(f"{label} was not opened. {job.why}", "bad")
        elif one.keep:
            self._say(f"{label}: only some legs filled. {job.why}. You asked to keep them", "bad")
        else:
            self._say(f"{label}: {job.why}. Closing the legs that filled", "bad")
            self._undo(one, job.why)
        self._changed()

    def _undo(self, one: Structure, why: str) -> None:
        """Close the legs that filled. Dhan may list them a moment late, or not answer:
        then the next step tries again."""
        try:
            self._start_closing(one, why)
        except Refused as exc:
            why = str(exc)
        if one.why != why:
            one.why = why
            self._changed()

    def _roll(self) -> None:
        today = self.now().astimezone(IST).date().isoformat()
        if self.day.get("date") != today:
            self.day = {"date": today, "opening": self.total(), "stopped": False}
            self._changed()

    def _enforce(self) -> None:
        """The loss limit and the kill switch stop what is still opening. What is open
        stays open: closing it is the operator's choice."""
        killed = self.oms.kill_switch.is_tripped()
        limit = self.limits.loss
        if limit is not None and not self.day.get("stopped") and self.today() <= -limit:
            self.day["stopped"] = True
            self._say(
                "Your loss limit for today is reached. Nothing new opens until tomorrow.", "bad"
            )
            self._changed()
        if killed or self.day.get("stopped"):
            self.switch_off()
            for one in self.structures.values():
                if one.job and one.job.opens:
                    why = "The kill switch is on" if killed else "The loss limit was reached"
                    self.sender.halt(one.job, why)

    def _exits(self, one: Structure) -> None:
        if one.job or not (held := self.holds(one)):
            return
        now = self.now()
        local = now.astimezone(IST)
        first = min(one.legs[i].expiry for i in held)
        if one.before_expiry and local.date() == first and local.time() >= self.config.close_at:
            if local.time() < ENDS:
                self._start_closing(one, "Closed before expiry, as you asked")
                self._changed()
            return
        if one.stop is None and one.target is None:
            return
        if any(self.quote(one.legs[i].key) is None for i in held):
            return  # a price is missing or late, so the total is not known
        made = self.made(one)
        why = ""
        if one.stop is not None and made <= -one.stop:
            why = f"Your stop at -₹{one.stop:,.0f} was reached"
        elif one.target is not None and made >= one.target:
            why = f"Your target of ₹{one.target:,.0f} was reached"
        if not why:
            self._over.pop(one.id, None)
            return
        since = self._over.setdefault(one.id, now)
        if (now - since).total_seconds() >= self.config.hold_s:
            self._over.pop(one.id, None)
            self._say(f"{one.underlying} {one.name}: {why.lower()}. Closing it", "bad")
            self._start_closing(one, why)
            self._changed()

    def _expire(self, one: Structure) -> None:
        """On the day, at the level Dhan gives after the close.
        # ASSUMPTION: A-254 — it stands in for the exchange's settlement price, which is
        the average of the last half hour."""
        now = self.now()
        for i in self.holds(one):
            leg = one.legs[i]
            due = ends_at(leg.expiry) + SETTLED_AFTER
            if now < due or now.astimezone(IST).date() != leg.expiry:
                continue
            _, name, expiry, _, _ = leg.key.split(":")
            snapshot = self.chains.peek(name, expiry)
            if snapshot and snapshot.level and snapshot.at >= due:
                self._settle(one, leg.expiry, snapshot.level)
                return

    def step(self) -> None:
        with self._lock:
            self._roll()
            self._enforce()
            for one in list(self.structures.values()):
                if one.closed:
                    continue
                try:
                    self._exits(one)
                    self._expire(one)
                    self._advance(one)
                except (Refused, BrokerError) as exc:
                    if one.why != str(exc):
                        one.why = str(exc)
                        self._changed()

    def on_tick(self, tick: Tick) -> None:
        if self.paper is not None:
            with self._lock:
                for coid in self.paper.match(tick):
                    self.oms.poll(coid)

    def keys(self) -> set[str]:
        """Every option it must follow."""
        with self._lock:
            out = set()
            for one in self.structures.values():
                if one.closed:
                    continue
                out |= {w.key for w in one.job.wants} if one.job else set()
                out |= {one.legs[i].key for i in self.holds(one)}
            today = self.now().astimezone(IST).date().isoformat()
            return {k for k in out if k.split(":")[2] >= today}

    def run(self, stop: threading.Event) -> None:
        """Follow the prices of what is open, whether or not a page is."""
        threading.Thread(
            target=self._keep_reading,
            args=(stop,),
            daemon=True,
            name=f"structures-{self.money}-read",
        ).start()
        watcher: Watcher | None = None
        said, saved = "", 0.0
        wanted: set[str] = set()
        while not stop.is_set():
            try:
                wanted = self.keys()
                if wanted != (watcher.keys if watcher else frozenset()):
                    fresh = self.hub.open(wanted) if wanted else None
                    if watcher:
                        self.hub.close(watcher)
                    watcher = fresh
                for tick in watcher.take() if watcher else ():
                    self.on_tick(tick)
                self.step()
                if time.monotonic() - saved >= 60:
                    saved = time.monotonic()
                    self._remember()
            except Exception as exc:  # one bad price must not stop the stops
                if str(exc) != said:
                    said = str(exc)
                    traceback.print_exc()
            stop.wait(0.25 if wanted else 1.0)
        if watcher:
            self.hub.close(watcher)
        self._remember()

    def _remember(self) -> None:
        """Keep the last prices, so the profit is right after a restart at night."""
        with self._lock:
            marks = {k: m for k in self.keys() if (m := self.mark(k)) is not None}
            if marks != self.marks:
                self.marks = marks
                self._save()

    def _keep_reading(self, stop: threading.Event) -> None:
        """Dhan's chain and account, asked off the thread that watches the stops."""
        while not stop.wait(0.5):
            try:
                for name, expiry in {tuple(k.split(":")[1:3]) for k in self.keys()}:
                    self.chains.get(name, expiry)
                if self.keys() or time.monotonic() - self._wanted < 30:
                    self.read_account()
            except Exception:  # asked again in half a second
                traceback.print_exc()

    # --- for the page ------------------------------------------------------------------------------

    def _level(self, key: str) -> float | None:
        _, name, expiry, _, _ = key.split(":")
        snapshot = self.chains.peek(name, expiry)
        return snapshot.level if snapshot else None

    def _row(self, one: Structure) -> dict[str, Any]:
        held = self.holds(one)
        books = [self.leg(one, i) for i in range(len(one.legs))]
        legs, left, floating = [], [], 0.0
        for i, (leg, book) in enumerate(zip(one.legs, books, strict=True)):
            opened, value = (book.bought, book.paid) if leg.side > 0 else (book.sold, book.got)
            shut, out = (book.sold, book.got) if leg.side > 0 else (book.bought, book.paid)
            entry = value / opened if opened else 0.0
            if i in held:
                left.append(leg_of(leg.key, held[i], entry))
                floating += held[i] * ((self.mark(leg.key) or entry) - entry)
            legs.append(
                {
                    "key": leg.key,
                    "side": leg.side,
                    "lots": leg.quantity / leg.inst.lot,
                    "lot": leg.inst.lot,
                    "tick": leg.inst.tick,
                    "filled": opened,
                    "held": held.get(i, 0),
                    "entry": entry or None,
                    "exit": leg.settled
                    if leg.settled is not None
                    else out / shut
                    if shut
                    else None,
                    "mark": self.mark(leg.key) if i in held else None,
                    "expired": i in held and self.now() >= ends_at(leg.expiry),
                    "at_dhan": None if self.paper else self.account.get(leg.key, 0),
                }
            )
        live = [x for x in left if self.now() < ends_at(x.expiry)]
        at = summarise(live, one.level, vol=None, now=self.now()) if live else None
        # Charges, and what was made on legs already closed, move the best and the worst.
        kept = self.made(one) - floating
        job = one.job
        full = all(abs(held.get(i, 0)) == x.quantity for i, x in enumerate(one.legs))
        waiting = self.sender.waiting(job) if job else []
        unsure = set(self.oms.unresolved())
        return {
            "id": one.id,
            "name": one.name,
            "underlying": one.underlying,
            "at": one.at,
            "level": one.level,
            "state": "closed"
            if one.closed
            else ("opening" if job.opens else "closing")
            if job
            else "open"
            if full
            else "part",
            "why": (job.why if job else "") or one.why,
            "unsure": any(s.coid in unsure for s in waiting),
            "closed": one.closed or None,
            "never": bool(one.closed) and not any(b.bought or b.sold for b in books),
            "legs": legs,
            "made": self.made(one),
            "costs": sum(b.costs for b in books),
            "most": None if at is None or at.most is None else at.most + kept,
            "least": None if at is None or at.least is None else at.least + kept,
            "bounded": at is not None and at.least is not None,
            "breakevens": at.breakevens if at else [],
            "stop": one.stop,
            "target": one.target,
            "before_expiry": one.before_expiry,
        }

    def view(self) -> dict[str, Any]:
        self._wanted = time.monotonic()
        with self._lock:
            rows = [self._row(s) for s in self.structures.values()]
            killed = self.oms.kill_switch.is_tripped()
            return {
                "ok": True,
                "version": self.version,
                "money": self.money,
                "open": [r for r in rows if r["state"] != "closed"],
                "closed": [r for r in rows if r["state"] == "closed"][::-1][:200],
                "today": self.today(),
                "limits": asdict(self.limits),
                "stopped": bool(self.day.get("stopped")),
                "killed": self.oms.kill_switch.reason() if killed else "",
                "on": self.on,
                "until": self._until.isoformat() if self.on and self._until else None,
                "missing": self.missing,
                "problem": self.problem,
                "free": self.free,
                "notes": list(self.notes),
            }


def _structure(saved: dict[str, Any]) -> Structure:
    legs = [Held(**{**x, "inst": Instrument(**x["inst"])}) for x in saved["legs"]]
    return Structure(**{**saved, "legs": legs, "jobs": [Job.read(j) for j in saved["jobs"]]})


def _result(made: float) -> str:
    return f"{'Lost' if made < 0 else 'Made'} ₹{abs(made):,.0f}"


def _expiry(key: str) -> date:
    return date.fromisoformat(key.split(":")[2])


def leg_of(key: str, quantity: int, price: float, vol: float | None = None) -> Leg:
    _, _, expiry, strike, right = key.split(":")
    return Leg(float(strike), Right(right), date.fromisoformat(expiry), quantity, price, vol)


def round_trip(inst: Instrument, leg: Leg, day: date) -> float:
    size = abs(leg.quantity)
    return sum(inst.cost(side, leg.price, size, day, CARRY) for side in (Side.BUY, Side.SELL))


def spoken(key: str) -> str:
    _, name, expiry, strike, right = key.split(":")
    word = "call" if right == "CE" else "put"
    return f"{name} {strike} {word}, {date.fromisoformat(expiry):%d %b}"
