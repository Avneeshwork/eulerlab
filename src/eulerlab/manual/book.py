"""The hand-traded paper book: its orders, positions, limits, and the thread
that follows live prices for it (ADR-249).

One order path: every order goes through the same `OMS` the live pilot uses,
with its own journal, and `PaperExchange` standing in for the broker. Nothing
here can reach a real one. The journal is the record: positions and profit are
worked out from its fills. What the operator meant by an order (its stop, its
target) is kept beside it, in `book.json`, written before the order is sent.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import threading
import traceback
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from typing import Any, TextIO

from eulerlab.backtest.events import Order, client_order_id
from eulerlab.config import ManualTradingConfig, load_execution, load_manual_trading
from eulerlab.costs.schedule import Side
from eulerlab.live.hub import Hub, Watcher
from eulerlab.live.ticks import IST, Tick, market_open, utc_now
from eulerlab.manual.exchange import PaperExchange
from eulerlab.manual.instruments import DELIVERY, INTRADAY, Instrument, instrument
from eulerlab.oms.journal import Journal
from eulerlab.oms.killswitch import KillSwitch, KillSwitchTripped
from eulerlab.oms.limit_price import through_touch, to_tick
from eulerlab.oms.oms import FILL_EVENTS, OMS
from eulerlab.oms.states import OrderState, is_terminal
from eulerlab.paths import data_path

ROOT = data_path("manual")
STRATEGY = "manual-paper"
KINDS = ("now", "limit", "stop")
ENTRY, CLOSE, STOP, TARGET = "entry", "close", "stop", "target"
CHASE_S = 3.0
"""A close not filled this long is priced again, further from the market, as the
live pilot does."""


class Refused(RuntimeError):
    """The order was not taken, in words for the operator."""


@dataclass
class Plan:
    """What an order is for. The order itself is the journal's."""

    ticket: str
    inst: Instrument
    side: str
    quantity: int
    kind: str
    role: str
    product: str
    price: float
    """The limit, or the trigger of a stop."""
    at: str
    stop: float | None = None
    target: float | None = None
    """Placed when the order fills."""
    armed: bool = False
    tries: int = 0
    reason: str = ""


@dataclass
class Position:
    inst: Instrument
    product: str
    quantity: int = 0
    average: float = 0.0
    opened: str = ""


@dataclass
class Ledger:
    """Everything the fills add up to."""

    positions: dict[str, Position] = field(default_factory=dict)
    realised: float = 0.0
    costs: float = 0.0
    """Both in rupees, since the book began."""


class ManualBook:
    def __init__(
        self,
        hub: Hub,
        *,
        root: Path = ROOT,
        config: ManualTradingConfig | None = None,
        kill_switch: KillSwitch | None = None,
        look_up: Callable[[str], Instrument] = instrument,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self.hub = hub
        self.root = root
        self.config = config or load_manual_trading()
        self.caps = load_execution()
        self.look_up = look_up
        self.now = now
        self.version = 0
        self.notes: deque[dict[str, Any]] = deque(maxlen=30)
        self._lock = threading.RLock()
        self._bell = threading.Event()
        self._marks: dict[str, Tick] = {}
        self._settling: Tick | None = None
        self._stepped = self._remembered = 0.0
        root.mkdir(parents=True, exist_ok=True)
        saved = self._read()
        self.plans: dict[str, Plan] = {
            coid: Plan(**{**plan, "inst": Instrument(**plan["inst"])})
            for coid, plan in saved.get("plans", {}).items()
        }
        self.day: dict[str, Any] = saved.get("day", {})
        self._marked: dict[str, float] = saved.get("marks", {})
        self.exchange = PaperExchange(root / "exchange.json", self._fresh)
        self.oms = OMS(
            self.exchange, journal=Journal(root / "orders.jsonl"), kill_switch=kill_switch
        )
        self._ledger: tuple[int, Ledger] | None = None
        self.oms.recover()
        for coid in list(self.plans):
            self._after(coid)

    # --- its own file ---------------------------------------------------------------

    def _read(self) -> dict[str, Any]:
        path = self.root / "book.json"
        if not path.exists():
            return {}
        saved = json.loads(path.read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}

    def _save(self) -> None:
        body = {
            "plans": {coid: asdict(plan) for coid, plan in self.plans.items()},
            "day": self.day,
            "marks": self._marked,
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
        self._bell.set()
        self.hub.nudge()

    def _say(self, text: str, tone: str = "") -> None:
        at = self.now().isoformat()
        self.notes.append({"id": f"{at}-{len(text)}", "at": at, "text": text, "tone": tone})

    # --- prices ----------------------------------------------------------------------

    def _tick(self, key: str) -> Tick | None:
        if self._settling and self._settling.key == key:
            return self._settling
        return self.hub.last(key) or self._marks.get(key)

    def _fresh(self, key: str) -> Tick | None:
        """The newest price, if it is recent enough to trade on."""
        tick = self._tick(key)
        if tick is None or tick is self._settling:
            return tick
        age = (self.now() - tick.knowledge_time).total_seconds()
        return tick if age <= self.config.late_after_s and self._open(key) else None

    def _open(self, key: str) -> bool:
        venue = key.partition(":")[0]
        now = self.now()
        if market_open(venue, now):
            return True
        # Options trade to 15:45, except those that expire that day (research 294).
        today = now.astimezone(IST).date().isoformat()
        return (
            venue == "OPT"
            and key.split(":")[2] != today
            and now.astimezone(IST).time() >= dtime(15, 30)
            and market_open(venue, now - timedelta(minutes=15))
        )

    # --- what the fills add up to -------------------------------------------------------

    def ledger(self) -> Ledger:
        entries = self.oms.journal.read()
        if self._ledger and self._ledger[0] == len(entries):
            return self._ledger[1]
        out = Ledger()
        seen: dict[str, tuple[int, float, float]] = {}
        for entry in entries:
            plan = self.plans.get(entry.client_order_id)
            if entry.event not in FILL_EVENTS or plan is None:
                continue
            total = int(entry.detail["filled_quantity"])
            average = float(entry.detail["average_price"])
            had, had_average, paid = seen.get(entry.client_order_id, (0, 0.0, 0.0))
            if total <= had:
                continue
            side = Side(plan.side)
            day = datetime.fromisoformat(plan.at).astimezone(IST).date()
            # Costed on the whole order so far: a broker's fee is per order.
            cost = plan.inst.cost(side, average, total, day, plan.product)
            seen[entry.client_order_id] = (total, average, cost)
            out.costs += cost - paid
            price = (average * total - had_average * had) / (total - had)
            signed = (total - had) * (1 if side is Side.BUY else -1)
            self._book(out, plan, signed, price, entry.at)
        self._ledger = (len(entries), out)
        return out

    @staticmethod
    def _book(out: Ledger, plan: Plan, signed: int, price: float, at: str) -> None:
        key = plan.inst.key
        held = out.positions.setdefault(key, Position(plan.inst, plan.product))
        if held.quantity * signed < 0:
            closed = min(abs(signed), abs(held.quantity))
            way = 1 if held.quantity > 0 else -1
            out.realised += way * held.inst.value(price - held.average, closed)
            held.quantity += closed * (1 if signed > 0 else -1)
            signed -= closed * (1 if signed > 0 else -1)
        if signed:
            if not held.quantity:
                held.inst, held.product, held.opened, held.average = plan.inst, plan.product, at, 0
            total = abs(held.quantity) + abs(signed)
            held.average = (held.average * abs(held.quantity) + price * abs(signed)) / total
            held.quantity += signed
        if not held.quantity:
            del out.positions[key]

    def _mark(self, key: str, held: Position) -> float:
        tick = self._tick(key)
        return tick.price if tick else self._marked.get(key, held.average)

    def total(self) -> float:
        """Profit in rupees since the book began, open positions included."""
        book = self.ledger()
        floating = sum(
            p.inst.value(self._mark(key, p) - p.average, p.quantity)
            for key, p in book.positions.items()
        )
        return book.realised - book.costs + floating

    def _roll(self) -> None:
        """Start the day's profit from zero at Indian midnight."""
        today = self.now().astimezone(IST).date().isoformat()
        if self.day.get("date") != today:
            self.day = {"date": today, "opening": self.total(), "stopped": False}
            self._changed()

    def today(self) -> float:
        return self.total() - float(self.day.get("opening", 0.0))

    # --- orders in play ---------------------------------------------------------------------

    def _working(self, key: str | None = None, *roles: str) -> list[tuple[str, Plan]]:
        states = self.oms.states()
        return [
            (coid, plan)
            for coid, plan in self.plans.items()
            if coid in states
            and not is_terminal(states[coid])
            and (key is None or plan.inst.key == key)
            and (not roles or plan.role in roles)
        ]

    def _filled(self, coid: str) -> int:
        view = self.exchange.query(coid)
        return view.filled_quantity if view else 0

    def _send(self, plan: Plan, *, reduces: bool) -> str:
        """Record what the order is for, send it, and take in the answer."""
        key = plan.inst.key
        day = self.now().astimezone(IST).date()
        coid = next((c for c, p in self.plans.items() if p.ticket == plan.ticket), None)
        if coid is None:
            seq = sum(p.inst.key == key for p in self.plans.values())
            coid = client_order_id(STRATEGY, day, key, seq)
            self.plans[coid] = plan
            self._save()
        order = Order(coid, STRATEGY, day, key, Side(plan.side), plan.quantity)
        limit, trigger = plan.price, None
        if plan.kind == "stop":
            sign = 1 if plan.side == Side.BUY.value else -1
            slack = 1 + sign * self.caps.stop_slack_bps / 1e4
            limit = to_tick(plan.price * slack, plan.inst.tick, up=sign > 0)
            trigger = plan.price
        try:
            state = self.oms.submit(
                order, price=limit, trigger=trigger, reduces=reduces, confirm=False
            )
        except KillSwitchTripped as exc:
            plan.reason = "the kill switch is on"
            self._changed()
            msg = f"The kill switch is on: {self.oms.kill_switch.reason()}. You can still close"
            raise Refused(msg) from exc
        if state is OrderState.REJECTED:
            plan.reason = "refused by the paper exchange"
        self.oms.poll(coid)
        self._after(coid)
        self._changed()
        return coid

    def _drop(self, coid: str, why: str) -> bool:
        """Cancel. False when it filled first."""
        self.oms.cancel(coid)
        if self.oms.state(coid) is OrderState.CANCELLED:
            self.plans[coid].reason = why
            return True
        return False

    def _after(self, coid: str) -> None:
        """An order may have filled: place its stop and target, and make the
        other orders fit the position it left."""
        plan = self.plans[coid]
        if self.oms.state(coid) is None:
            return
        filled = self._filled(coid)
        if filled and plan.role == ENTRY and not plan.armed:
            plan.armed = True
            self._save()
            for role, price in ((STOP, plan.stop), (TARGET, plan.target)):
                if price is not None:
                    self._guard(plan.inst.key, role, price)
        if filled:
            self._fit(plan.inst.key)

    def _guard(self, key: str, role: str, price: float | None) -> None:
        """The one stop, or the one target, that covers a whole position."""
        for coid, _ in self._working(key, role):
            self._drop(coid, "replaced" if price is not None else "removed")
        held = self.ledger().positions.get(key)
        if price is None or held is None:
            return
        self._send(
            Plan(
                ticket=f"{role}-{len(self.plans)}",
                inst=held.inst,
                side=(Side.SELL if held.quantity > 0 else Side.BUY).value,
                quantity=abs(held.quantity),
                kind="stop" if role == STOP else "limit",
                role=role,
                product=held.product,
                price=price,
                at=self.now().isoformat(),
            ),
            reduces=True,
        )

    def _fit(self, key: str) -> None:
        """Stop and target cover exactly what is held. A closing order for more
        than is held is cancelled, so it can never open a position."""
        held = self.ledger().positions.get(key)
        for coid, plan in self._working(key, STOP, TARGET, CLOSE):
            if self.oms.state(coid) in (None, OrderState.CANCELLED, OrderState.FILLED):
                continue  # an earlier turn of this loop dealt with it
            closes = held is not None and (plan.side == Side.SELL.value) == (held.quantity > 0)
            left = plan.quantity - self._filled(coid)
            if held is None or not closes:
                self._drop(coid, "the position is closed")
            elif plan.role == CLOSE:
                if left > abs(held.quantity):
                    self._drop(coid, "the position is smaller now")
            elif left != abs(held.quantity) and not (
                plan.role == STOP and self.exchange.awake(coid)
            ):
                self._guard(key, plan.role, plan.price)

    # --- what the operator can do --------------------------------------------------------------

    def place(
        self,
        ticket: str,
        key: str,
        side: str,
        quantity: int,
        kind: str,
        *,
        price: float | None = None,
        product: str | None = None,
        stop: float | None = None,
        target: float | None = None,
    ) -> str:
        """Take an order. The same `ticket` twice is one order."""
        inst = self.look_up(key)  # may ask the network: before the lock
        with self._lock:
            known = next((c for c, p in self.plans.items() if p.ticket == ticket), None)
            if known is not None:
                return known
            self._roll()
            held = self.ledger().positions.get(key)
            way = 1 if side == Side.BUY.value else -1
            reduces = (
                held is not None and held.quantity * way < 0 and quantity <= abs(held.quantity)
            )
            product = held.product if held else product or inst.products[0]
            self._check(inst, side, quantity, kind, product)
            if not reduces:
                self._check_open(inst.key)
            if kind == "now":
                price = self._now_price(inst, side, closing=reduces)
            if price is None or price <= 0:
                raise Refused("Give a price")
            price = self._to_grid(price, inst)
            if not reduces:
                self._check_entry(inst, way, quantity, kind, price, product)
                stop, target = (
                    None if p is None else self._to_grid(p, inst) for p in (stop, target)
                )
                self._check_guards(way, price, stop, target)
            return self._send(
                Plan(
                    ticket=ticket,
                    inst=inst,
                    side=side,
                    quantity=quantity,
                    kind=kind,
                    role=CLOSE if reduces else ENTRY,
                    product=product,
                    price=price,
                    at=self.now().isoformat(),
                    stop=None if reduces else stop,
                    target=None if reduces else target,
                ),
                reduces=reduces,
            )

    @staticmethod
    def _to_grid(price: float, inst: Instrument) -> float:
        return to_tick(price + inst.tick / 2, inst.tick, up=False)

    @staticmethod
    def _check(inst: Instrument, side: str, quantity: int, kind: str, product: str) -> None:
        if side not in (Side.BUY.value, Side.SELL.value) or kind not in KINDS:
            raise Refused("Unknown kind of order")
        if product not in inst.products:
            raise Refused(f"{product} is not offered here")
        if quantity <= 0 or quantity % inst.lot:
            raise Refused(f"The quantity must be a multiple of {inst.lot}")

    def _now_price(self, inst: Instrument, side: str, *, closing: bool, tries: int = 0) -> float:
        """A limit just past the market: fills like a market order, up to a cap."""
        tick = self._tick(inst.key) if closing else self._fresh(inst.key)
        if tick is None or not tick.bids or not tick.asks:
            if closing and tick is not None:
                bid = ask = tick.price
            else:
                raise Refused("No live bid and offer, so there is no price to trade at now")
        else:
            bid, ask = tick.bids[0][0], tick.asks[0][0]
        cap = self.caps.exit_cap_bps * min(4, 1 + tries) if closing else self.caps.entry_cap_bps
        buy = side == Side.BUY.value
        return through_touch(buy=buy, bid=bid, ask=ask, tick=inst.tick, cap_bps=cap)

    def _check_open(self, key: str) -> None:
        """Whether anything new can be opened now, whatever the order."""
        self._enforce_limit()
        if self.day.get("stopped"):
            limit = self.config.daily_loss_limit
            raise Refused(f"Today's loss limit of ₹{limit:,.0f} is reached. You can still close")
        if not self._open(key):
            raise Refused("The market is closed")
        if self._fresh(key) is None:
            raise Refused("Prices are late, so new orders wait. You can still close")

    def _check_entry(
        self,
        inst: Instrument,
        way: int,
        quantity: int,
        kind: str,
        price: float,
        product: str,
    ) -> None:
        local = self.now().astimezone(IST)
        if product == INTRADAY and local.time() >= self.config.square_off:
            raise Refused("Too late for an intraday trade: these close at 3:25 pm. Use delivery")
        if product == DELIVERY and way < 0:
            raise Refused("Delivery cannot sell shares you do not hold. Use intraday to sell first")
        tick = self._fresh(inst.key)
        if tick and kind == "stop" and way * (price - tick.price) <= 0:
            where = "above" if way > 0 else "below"
            raise Refused(f"A stop order to {'buy' if way > 0 else 'sell'} goes {where} the price")
        self._check_worth(inst, way, quantity, price)

    def _check_worth(
        self, inst: Instrument, way: int, quantity: int, price: float, besides: str = ""
    ) -> None:
        """What is held, waiting and asked for, together, against the limit."""
        held = self.ledger().positions.get(inst.key)
        waiting = sum(
            p.quantity - self._filled(c)
            for c, p in self._working(inst.key, ENTRY)
            if (p.side == Side.BUY.value) == (way > 0) and c != besides
        )
        now = max(0, held.quantity * way) if held else 0
        worth = inst.value(price, now + waiting + quantity)
        if worth > self.config.max_position_value:
            raise Refused(
                f"That would make ₹{worth:,.0f} in one symbol. "
                f"The limit is ₹{self.config.max_position_value:,.0f}"
            )

    @staticmethod
    def _check_guards(way: int, price: float, stop: float | None, target: float | None) -> None:
        long = way > 0
        if stop is not None and way * (price - stop) <= 0:
            raise Refused(f"The stop goes {'below' if long else 'above'} the entry price")
        if target is not None and way * (target - price) <= 0:
            raise Refused(f"The target goes {'above' if long else 'below'} the entry price")

    def move(
        self,
        coid: str,
        *,
        price: float | None = None,
        stop: float | None = None,
        target: float | None = None,
        clear: tuple[str, ...] = (),
    ) -> str:
        """Change a waiting order: its price, or the stop and target it will get.
        A new price is a cancel and a new order, as at a real broker."""
        with self._lock:
            plan = self.plans.get(coid)
            if plan is None or coid not in dict(self._working()):
                raise Refused("That order is no longer waiting")
            if plan.role in (STOP, TARGET):
                if price is None:
                    raise Refused("Give a price")
                self.protect(plan.inst.key, **{plan.role: price})
                return next((c for c, _ in self._working(plan.inst.key, plan.role)), coid)
            inst, way = plan.inst, 1 if plan.side == Side.BUY.value else -1
            at = plan.price if price is None else self._to_grid(price, inst)
            new_stop = (
                None if STOP in clear else plan.stop if stop is None else self._to_grid(stop, inst)
            )
            new_target = (
                None
                if TARGET in clear
                else plan.target
                if target is None
                else self._to_grid(target, inst)
            )
            self._check_guards(way, at, new_stop, new_target)
            if price is None:
                plan.stop, plan.target = new_stop, new_target
                self._changed()
                return coid
            left = plan.quantity - self._filled(coid)
            if plan.role == ENTRY:
                tick = self._fresh(inst.key)
                if tick is None:
                    raise Refused("Prices are late, so the order stays where it is")
                if plan.kind == "stop" and way * (at - tick.price) <= 0:
                    raise Refused("The price has already passed that level")
                self._check_worth(inst, way, left, at, besides=coid)
            if not self._drop(coid, "moved"):
                self._after(coid)
                self._changed()
                raise Refused("It filled before it could be moved")
            left = plan.quantity - self._filled(coid)
            fresh = Plan(
                **{
                    **{name: getattr(plan, name) for name in Plan.__dataclass_fields__},
                    "ticket": f"{plan.ticket}+",
                    "quantity": left,
                    "price": at,
                    "stop": new_stop,
                    "target": new_target,
                    "at": self.now().isoformat(),
                    "reason": "",
                }
            )
            return self._send(fresh, reduces=plan.role == CLOSE)

    def protect(self, key: str, **prices: float | None) -> None:
        """Set, move or (None) remove a position's stop and target."""
        with self._lock:
            held = self.ledger().positions.get(key)
            if held is None:
                raise Refused("There is no position to protect")
            tick = self._tick(key)
            way = 1 if held.quantity > 0 else -1
            for role, asked in prices.items():
                price = None if asked is None else self._to_grid(asked, held.inst)
                if price is not None and tick is not None:
                    ahead = way * (price - tick.price)
                    if (role == STOP and ahead >= 0) or (role == TARGET and ahead <= 0):
                        raise Refused(f"The price is already past that {role}. Close instead")
                self._guard(key, role, price)
            self._changed()

    def cancel(self, coid: str) -> None:
        with self._lock:
            if coid not in dict(self._working()):
                raise Refused("That order is no longer waiting")
            if not self._drop(coid, "cancelled by you"):
                self._after(coid)
                self._changed()
                raise Refused("It filled before it could be cancelled")
            self._changed()

    def close(self, key: str, *, why: str = "closed by you", tries: int = 0) -> None:
        """Get out at the market. Works when prices are late: the order then
        waits for the first price. Orders waiting to open more stay."""
        with self._lock:
            for coid, _ in self._working(key, CLOSE, STOP, TARGET):
                self._drop(coid, why)
            held = self.ledger().positions.get(key)
            if held is None:
                self._changed()
                return
            side = (Side.SELL if held.quantity > 0 else Side.BUY).value
            try:
                price = self._now_price(held.inst, side, closing=True, tries=tries)
            except Refused:  # no price seen since the start: begin from the last one saved
                price = self._to_grid(self._marked.get(key, held.average), held.inst)
            self._send(
                Plan(
                    ticket=f"close-{len(self.plans)}",
                    inst=held.inst,
                    side=side,
                    quantity=abs(held.quantity),
                    kind="now",
                    role=CLOSE,
                    product=held.product,
                    price=price,
                    at=self.now().isoformat(),
                    tries=tries,
                    reason=why,
                ),
                reduces=True,
            )

    def settle(self, key: str, price: float) -> None:
        """Close an option that expired while the workbench was off, at the price
        the exchange settled it. Nobody sends a price for it any more."""
        with self._lock:
            held = self.ledger().positions.get(key)
            if held is None or not self._expired(key):
                raise Refused("Only an expired option is settled by hand")
            price = max(self._to_grid(price, held.inst), held.inst.tick)
            level = ((price, float(abs(held.quantity))),)
            now = self.now()
            self._settling = Tick(key, price, now, now, bids=level, asks=level)
            try:
                self.close(key, why="settled at expiry")
            finally:
                self._settling = None

    def _expired(self, key: str) -> bool:
        today = self.now().astimezone(IST).date().isoformat()
        return key.startswith("OPT:") and key.split(":")[2] < today

    def close_all(self) -> None:
        with self._lock:
            for coid, _ in self._working(None, ENTRY):
                self._drop(coid, "cancelled by you")
            self._changed()
            for key in list(self.ledger().positions):
                self.close(key)

    # --- following prices ------------------------------------------------------------------------

    def keys(self) -> set[str]:
        with self._lock:
            return self.exchange.working() | set(self.ledger().positions)

    def on_tick(self, tick: Tick) -> None:
        with self._lock:
            before_it = self._marks.get(tick.key)
            if before_it and tick.knowledge_time <= before_it.knowledge_time:
                return  # a new watch starts by repeating the last price
            self._marks[tick.key] = tick
            changed = self.exchange.match(tick)
            for coid in changed:
                before = self.oms.state(coid)
                self.oms.poll(coid)
                plan = self.plans.get(coid)
                view = self.exchange.query(coid)
                if plan is None or view is None:
                    continue
                self._after(coid)
                if view.status == "complete" and before is not OrderState.FILLED:
                    word = "Bought" if plan.side == Side.BUY.value else "Sold"
                    lead = {STOP: "Stop hit. ", TARGET: "Target hit. "}.get(plan.role, "")
                    name = tick.key.partition(":")[2].replace(":", " ")
                    self._say(f"{lead}{word} {plan.quantity} {name} at {view.average_price:,.10g}")
            if changed:
                self._changed()

    def step(self) -> None:
        """Once a second: the clock's work, not a price's."""
        with self._lock:
            self._roll()
            self._enforce_limit()
            now = self.now()
            local = now.astimezone(IST)
            for coid, plan in self._working(None, ENTRY, CLOSE):
                stays = plan.role == CLOSE and plan.kind == "now"
                if not self._open(plan.inst.key) and not stays:
                    if self._drop(coid, "the market closed"):
                        self._changed()
                elif plan.role == ENTRY and self._must_close(plan.inst.key, plan.product, local):
                    self._drop(coid, "intraday trading is over")
                    self._changed()
            for key, held in list(self.ledger().positions.items()):
                if not self._fresh(key):
                    continue
                late = held.product == INTRADAY and (
                    datetime.fromisoformat(held.opened).astimezone(IST).date() < local.date()
                )
                closing = self._working(key, CLOSE)
                ends = late or self._must_close(key, held.product, local)
                if ends and not any(p.kind == "now" for _, p in closing):
                    self.close(key, why="closed for the day")
                    self._say(f"{key.partition(':')[2]} closed for the day")
                self._chase(key, now)

    def _must_close(self, key: str, product: str, local: datetime) -> bool:
        ends = product == INTRADAY or (
            key.startswith("OPT:") and key.split(":")[2] == local.date().isoformat()
        )
        return ends and local.time() >= self.config.square_off

    def _chase(self, key: str, now: datetime) -> None:
        """A close, or a stop that has been hit, must not sit unfilled."""
        for coid, plan in self._working(key, CLOSE, STOP):
            urgent = plan.kind == "now" or (plan.role == STOP and self.exchange.awake(coid))
            if not urgent:
                continue
            # A stop was placed long ago, so one that is hit and unfilled is chased at once.
            if (now - datetime.fromisoformat(plan.at)).total_seconds() >= CHASE_S:
                self.close(key, why=plan.reason or "stop hit", tries=plan.tries + 1)
                return

    def _enforce_limit(self) -> None:
        if self.day.get("stopped") or self.today() > -self.config.daily_loss_limit:
            return
        self.day["stopped"] = True
        for coid, _ in self._working(None, ENTRY):
            self._drop(coid, "today's loss limit was reached")
        self._say("Today's loss limit is reached. New orders are off until tomorrow.", "bad")
        self._changed()

    # --- what the page shows ------------------------------------------------------------------------

    def view(self) -> dict[str, Any]:
        with self._lock:
            book = self.ledger()
            states = self.oms.states()
            orders: list[dict[str, Any]] = []
            done: list[dict[str, Any]] = []
            for coid, plan in self.plans.items():
                state = states.get(coid)
                if state is None:
                    continue
                seen = self.exchange.query(coid)
                row = {
                    "id": coid,
                    "key": plan.inst.key,
                    "side": plan.side,
                    "quantity": plan.quantity,
                    "filled": seen.filled_quantity if seen else 0,
                    "average": seen.average_price if seen else 0,
                    "kind": plan.kind,
                    "role": plan.role,
                    "product": plan.product,
                    "price": plan.price,
                    "stop": plan.stop,
                    "target": plan.target,
                    "at": plan.at,
                    "state": state.value,
                    "reason": plan.reason,
                    "lot": plan.inst.lot,
                    "tick": plan.inst.tick,
                }
                (done if is_terminal(state) else orders).append(row)
            positions = [
                {
                    "key": key,
                    "quantity": p.quantity,
                    "average": p.average,
                    "product": p.product,
                    "worth": p.inst.multiplier * p.inst.rate,
                    "lot": p.inst.lot,
                    "tick": p.inst.tick,
                    "mark": self._mark(key, p),
                    "expired": self._expired(key),
                }
                for key, p in book.positions.items()
            ]
            return {
                "ok": True,
                "version": self.version,
                "positions": positions,
                "orders": orders,
                "done": [d for d in done if d["reason"] not in ("moved", "replaced")][-60:][::-1],
                "settled": book.realised - book.costs - float(self.day.get("opening", 0.0)),
                "limit": self.config.daily_loss_limit,
                "stopped": bool(self.day.get("stopped")),
                "killed": self.oms.kill_switch.reason()
                if self.oms.kill_switch.is_tripped()
                else "",
                "notes": list(self.notes),
            }

    # --- the thread ------------------------------------------------------------------------------------

    def run(self, stop: threading.Event) -> None:
        """Follow the prices of everything in play, whether or not a page is open."""
        watcher: Watcher | None = None
        said = ""
        while not stop.is_set():
            try:
                wanted = self.keys()
                if wanted != (watcher.keys if watcher else frozenset()):
                    fresh = self.hub.open(wanted) if wanted else None
                    if watcher:
                        self.hub.close(watcher)
                    watcher = fresh
                bell = watcher.bell if watcher else self._bell
                if bell.wait(0.25 if watcher else 1.0):
                    bell.clear()
                for tick in watcher.take() if watcher else ():
                    self.on_tick(tick)
                self._clock()
            except Exception as exc:  # one bad price must not stop the stops
                if str(exc) != said:
                    said = str(exc)
                    traceback.print_exc()
                stop.wait(1.0)
        if watcher:
            self.hub.close(watcher)
        with self._lock:
            self._remember()

    def _clock(self) -> None:
        now = self.now().timestamp()
        if now - self._stepped < 1.0:
            return
        self._stepped = now
        self.step()
        if now - self._remembered >= 60:
            self._remembered = now
            self._remember()

    def _remember(self) -> None:
        """Keep the last prices, so profit is right after a restart with the
        market closed."""
        with self._lock:
            marks = {k: self._mark(k, p) for k, p in self.ledger().positions.items()}
            if marks != self._marked:
                self._marked = marks
                self._save()


def own(root: Path) -> TextIO | None:
    """The lock that says this process runs the book. None when another does."""
    root.mkdir(parents=True, exist_ok=True)
    handle = (root / "book.lock").open("a+", encoding="utf-8")
    with contextlib.suppress(BlockingIOError):
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    handle.close()
    return None
