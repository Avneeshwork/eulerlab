"""Hand trading of Indian shares and funds with real money, at Dhan, Zerodha or
Angel One (ADR-281).

One `ShareBook` is one broker's account. The switch, the two presses, the limits
and the kill switch are `real.RealBook`'s, as for Delta. The broker is the source
of truth for what is held and what waits. What differs from Delta:

- **None of the three holds a stop and a target for a share the way Delta does.**
  So the broker holds only the stop, sent once the order has filled, and this book
  watches for the target. A target therefore needs the workbench running; a stop
  does not. Both end with the day, because these brokers' orders do.
- **Never two orders that could both close the same shares.** A sale first cancels
  the stop and waits until the broker says it is gone. Two would sell twice, and
  for a same-day trade that opens a new one the other way.
- **A stop is sized only when the broker's orders and positions agree**, since the
  positions can lag a fill.
- "Close everything" closes same-day trades and never sells shares held for longer.
- The loss limit counts what was opened today, not what older shares do.
"""

from __future__ import annotations

import contextlib
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime
from datetime import time as dtime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from eulerlab import constitution
from eulerlab.broker.shares import (
    DELIVERY,
    INTRADAY,
    WAITING,
    Held,
    Money,
    Name,
    Port,
    ShareBroker,
    ShareOrder,
    Terms,
    nets,
)
from eulerlab.broker.shares import port as port_of
from eulerlab.costs.model import cost_of_trade
from eulerlab.costs.schedule import Side
from eulerlab.live.hub import Hub, Watcher
from eulerlab.live.ticks import IST, Tick, market_open, utc_now
from eulerlab.manual.book import CLOSE, ENTRY, STOP, TARGET, Ledger, ManualBook, Plan, Refused
from eulerlab.manual.instruments import SEGMENTS, Instrument, NotTradable, instrument
from eulerlab.manual.real import ABSENT_S, IN_USE_S, Asked, RealBook
from eulerlab.oms import ems
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.oms.limit_price import through_touch, to_tick
from eulerlab.oms.states import OrderState

CHECKED = "check-1.json"
"""Left by `make broker-check`. The number goes up when what it looks at changes."""
# ASSUMPTION: A-247 — the waits and the hour below are chosen by hand, not measured.
READ_S = 5.0
FAST_S = 1.5
"""Between readings while an order should fill at once."""
MONEY_S = 60.0
ENTRY_S = 5.0
"""An order at the market that has not filled by then is cancelled."""
CHASE_S = 3.0
"""A close that has not filled by then is priced further away."""
MOST_TRIES = 15
LAST_INTRADAY = dtime(15, 10)
"""The brokers begin to close same-day trades themselves from about 3:15 pm."""

Slot = tuple[str, str]
"""A symbol's key and `intraday` or `delivery`: the two are separate positions."""


class ShareBook(RealBook):
    every_s = 0.5
    stale_s = 20.0

    def __init__(
        self,
        name: Name,
        *,
        root: Path,
        hub: Hub,
        port: Port | None = None,
        kill_switch: KillSwitch | None = None,
        governor: ems.Governor | None = None,
        look_up: Callable[[str], Instrument] = instrument,
        now: Callable[[], datetime] = utc_now,
        changed: Callable[[], None] = lambda: None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.port = port or port_of(name)
        self.who = self.port.who
        self.broker = ShareBroker(self.port)
        super().__init__(
            name,
            root=root,
            strategy=f"manual-{name}",
            broker=self.broker,
            kill_switch=kill_switch,
            governor=governor,
            now=now,
            changed=changed,
        )
        self.hub, self.look_up, self.sleep = hub, look_up, sleep
        self.guards: dict[str, dict[str, Any]] = self._read().get("guards", {})
        """The stop and target wanted for a position, by `key|product`."""
        self.orders: list[ShareOrder] = []
        self.held: dict[Slot, Held] = {}
        self.others: list[str] = []
        """Held at the broker, but not among the shares and funds traded here."""
        self.money = Money(0.0, 0.0)
        self._money_at = float("-inf")
        self._terms: dict[str, tuple[str, Instrument | None]] = {}
        self._odd: dict[Slot, float] = {}
        """Since when a slot's orders and positions have not agreed."""
        self._watcher: Watcher | None = None
        self._soon = False
        self._read_try = float("-inf")
        self.checked = root / CHECKED
        self._fills = root / "fills.jsonl"
        self._kept = {(r["day"], r["id"]) for r in self._filled_rows()}

    # --- its own files and the switch --------------------------------------------------------

    def _more(self) -> dict[str, Any]:
        return {"guards": self.guards}

    def missing(self) -> list[str]:
        out = self.port.missing()
        if not self.checked.exists():
            out.append(f"a passed look at the account (make broker-check BROKER={self.name})")
        return out

    def _readable(self) -> bool:
        return not self.port.missing()

    # --- symbols and prices ----------------------------------------------------------------------

    def terms(self, key: str) -> Instrument:
        """Today's terms of a share or fund."""
        if key.partition(":")[0] != "NSE":
            raise Refused(f"Only NSE shares and funds are traded at {self.who} here")
        today = self._today()
        day, held = self._terms.get(key, ("", None))
        if held is None or day != today:
            held = self.look_up(key)
            self._terms[key] = (today, held)
        return held

    def _listed(self, symbol: str) -> bool:
        try:
            self.terms(f"NSE:{symbol}")
        except NotTradable as exc:
            if exc.__cause__ is not None:
                raise  # the list itself could not be had, which says nothing about this one
            return False
        return True

    def _today(self) -> str:
        return self._midnight().date().isoformat()

    def _open(self) -> bool:
        return market_open("NSE", self.now())

    def _check_market(self) -> None:
        if not self._open():
            raise Refused("The market is closed. It opens at 9:15 am on the next trading day")

    def _fresh(self, key: str) -> Tick | None:
        tick = self.hub.last(key)
        if tick is None or not self._open():
            return None
        age = (self.now() - tick.knowledge_time).total_seconds()
        return tick if age <= self.config.late_after_s else None

    def _mark(self, slot: Slot) -> float:
        tick, held = self.hub.last(slot[0]), self.held.get(slot)
        if tick is not None:
            return tick.price
        return (held.last or held.average) if held else 0.0

    def _touch(self, key: str) -> tuple[float, float, float]:
        """Best bid, best offer and last price, for a new order."""
        tick = self._fresh(key)
        if tick is None:
            raise Refused("Prices are late, so new orders wait. You can still close")
        if not tick.bids or not tick.asks:
            raise Refused("No live bid and offer, so there is no price to trade at now")
        return tick.bids[0][0], tick.asks[0][0], tick.price

    def _way_out(self, slot: Slot, side: str, tries: int) -> float:
        """The limit of a close: past the best price, further with each try. The
        broker's own last price serves when the live ones are late."""
        tick = self._fresh(slot[0])
        if tick is not None and tick.bids and tick.asks:
            bid, ask = tick.bids[0][0], tick.asks[0][0]
        else:
            held = self.held.get(slot)
            bid = ask = tick.price if tick else (held.last if held else 0.0) or self._mark(slot)
        if bid <= 0:
            raise Refused(f"There is no price to close at. Close it at {self.who}")
        return through_touch(
            buy=side == Side.BUY.value,
            bid=bid,
            ask=ask,
            tick=self.terms(slot[0]).tick,
            cap_bps=self.caps.exit_cap_bps * min(4, 1 + tries),
        )

    def cost(self, key: str, side: str, quantity: int, price: float, product: str) -> float:
        return self._charge(self.terms(key), side, price, quantity, product)

    def _charge(self, inst: Instrument, side: str, price: float, size: int, product: str) -> float:
        """This broker's brokerage, taxes and fees on one order, in rupees."""
        if price <= 0 or size <= 0:
            return 0.0
        cost = cost_of_trade(
            trade_date=self._midnight().date(),
            segment=SEGMENTS[product],
            side=Side(side),
            price=Decimal(str(round(price, 2))),
            quantity=size,
            brokerage=self.port.fees,
            fund_unit=inst.fund,
        )
        out = product == DELIVERY and side == Side.SELL.value
        return float(cost.total) + (self.port.dp if out else 0.0)

    # --- reading the account -----------------------------------------------------------------------

    def _shape(self) -> Any:
        return (self.problem, self.orders, self.held, self.others, self.money, str(self.guards))

    def _look(self) -> None:
        old, first = self.orders, not self.read_at
        orders = self.broker.orders()
        held = self.port.held()
        if time.monotonic() - self._money_at >= MONEY_S or orders != old:
            self.money = self.port.money()
            self._money_at = time.monotonic()
        kinds = (INTRADAY, DELIVERY)
        ours = [o for o in orders if o.product in kinds and self._listed(o.symbol)]
        listed = {(f"NSE:{h.symbol}", h.product): h for h in held if self._listed(h.symbol)}
        # All at once: a list that could not be read leaves everything as it was.
        before, self.held, self.orders = self.held, listed, ours
        self.others = sorted({h.symbol for h in held} - {h.symbol for h in listed.values()})
        self._settle_orders()
        self.read_at = time.monotonic()
        self._compare()
        self._roll()
        self._keep_fills(before)
        busy = bool(self._waiting() or self.guards) or any(p == INTRADAY for _, p in self.held)
        if self.day.get("open") != busy:
            self.day["open"] = busy
            self._save()
        if not first:
            self._announce(old)
        self._enforce()

    def _settle_orders(self) -> None:
        """Bring the journal up to what the broker says about today's orders."""
        if not self._recovered:
            self.oms.recover()
            self._recovered = True
        today = {t["id"] for t in self.tickets.values() if t["day"] == self._today()}
        listed = {o.tag: o for o in self.orders}
        for coid, state in self.oms.in_flight().items():
            row = listed.get(coid)
            still = row is not None and row.state == WAITING and not row.filled
            if coid in today and not (still and state is OrderState.ACKNOWLEDGED):
                self.oms.poll(coid)

    def _unsure(self) -> list[str]:
        """An order of an earlier day is over, whatever became of it, and the
        positions show what it did. Only today's can still surprise."""
        today = {t["id"] for t in self.tickets.values() if t["day"] == self._today()}
        return [coid for coid in self.oms.unresolved() if coid in today]

    def _slot(self, row: ShareOrder) -> Slot:
        return f"NSE:{row.symbol}", row.product

    def _ticket(self, tag: str) -> dict[str, Any] | None:
        return next((t for t in self.tickets.values() if tag and t["id"] == tag), None)

    def _role(self, row: ShareOrder) -> str:
        """What an order is for. One sent from the broker's own app is judged by
        whether it can only close."""
        if ticket := self._ticket(row.tag):
            return str(ticket["role"])
        held = self.held.get(self._slot(row))
        way = 1 if row.side == Side.BUY.value else -1
        sells = row.product == DELIVERY and way < 0
        closes = held is not None and held.quantity * way < 0 and row.left <= abs(held.quantity)
        return CLOSE if sells or closes else ENTRY

    def _waiting(self, slot: Slot | None = None, *roles: str) -> list[ShareOrder]:
        return [
            o
            for o in self.orders
            if o.state == WAITING
            and (slot is None or self._slot(o) == slot)
            and (not roles or self._role(o) in roles)
        ]

    def _compare(self) -> None:
        """Whether today's fills add up to today's positions, slot by slot."""
        fills = {
            (f"NSE:{symbol}", product): n for (symbol, product), n in nets(self.orders).items()
        }
        both = dict.fromkeys(self.held, 0) | fills
        now = time.monotonic()
        self._odd = {
            slot: self._odd.get(slot, now)
            for slot, net in both.items()
            if net != (self.held[slot].net if slot in self.held else self._gone_net(slot, net))
        }

    def _gone_net(self, slot: Slot, net: int) -> int:
        """Nothing is held: right for a day that came out even, and for delivery
        shares that were all sold, which cannot be told from the positions."""
        return net if slot[1] == DELIVERY and net < 0 else 0

    def _agrees(self, slot: Slot) -> bool:
        since = self._odd.get(slot)
        return since is None or time.monotonic() - since > ABSENT_S

    def _announce(self, old: list[ShareOrder]) -> None:
        over = {o.id for o in old if o.state != WAITING}
        for o in self.orders:
            if o.state == WAITING or o.id in over:
                continue
            ticket = self._ticket(o.tag) or {}
            if o.filled:
                lead = {STOP: "Stop hit. ", TARGET: "Target hit. "}.get(
                    str(ticket.get("why") or self._role(o)), ""
                )
                word = "Bought" if o.side == Side.BUY.value else "Sold"
                self._say(f"{lead}{word} {o.filled} {o.symbol} at {o.average:,.10g}")
            elif o.state == "rejected" and ticket and ticket["role"] != STOP:
                self._say(f"{self.who} refused the order in {o.symbol}: {o.reason}", "bad")

    # --- the day's result ---------------------------------------------------------------------------

    def _results(self) -> tuple[float, float, dict[Slot, tuple[int, float]]]:
        """Of what was opened today: rupees made on what is closed again, today's
        charges, and what is still open as (shares, average). A sale of shares
        from before today is no result of today."""
        sums: dict[tuple[Slot, str], tuple[int, float]] = {}
        costs = 0.0
        for o in self.orders:
            if not o.filled:
                continue
            slot = self._slot(o)
            costs += self._charge(self.terms(slot[0]), o.side, o.average, o.filled, slot[1])
            size, worth = sums.get((slot, o.side), (0, 0.0))
            sums[slot, o.side] = (size + o.filled, worth + o.filled * o.average)
        made, still = 0.0, {}
        for slot in {s for s, _ in sums}:
            bought, paid = sums.get((slot, Side.BUY.value), (0, 0.0))
            sold, got = sums.get((slot, Side.SELL.value), (0, 0.0))
            both = min(bought, sold)
            if both:
                made += both * (got / sold - paid / bought)
            if bought > sold:
                still[slot] = (bought - sold, paid / bought)
            elif sold > bought and slot[1] == INTRADAY:
                still[slot] = (bought - sold, got / sold)
        return made, costs, still

    def _settled(self) -> float:
        made, costs, _ = self._results()
        return made - costs

    def _result(self) -> float:
        made, costs, still = self._results()
        return (
            made - costs + sum(n * (self._mark(s) - average) for s, (n, average) in still.items())
        )

    def _roll(self) -> None:
        today = self._today()
        if self.day.get("date") == today:
            return
        for slot in self.guards:
            key, _, product = slot.partition("|")
            if (key, product) in self.held:
                self._say(
                    f"The stop and target on {key.partition(':')[2]} ended with the last market "
                    "day. Set them again if you want them",
                    "bad",
                )
        self.guards = {}
        self.day = {"date": today, "stopped": False, "open": self.day.get("open", False)}
        self._save()

    def _enforce(self) -> None:
        """The loss limit and the kill switch: nothing waiting may still open."""
        loss, killed = self.limits.loss, self.oms.kill_switch.is_tripped()
        if killed:
            self.switch_off("the kill switch is on")
        if loss is not None and not self.day.get("stopped") and self._result() <= -loss:
            self.day["stopped"] = True
            self._save()
            self.switch_off("the loss limit was reached")
            self._say(
                "Your loss limit for today is reached. New orders are off until tomorrow.", "bad"
            )
        if killed or self.day.get("stopped"):
            for row in self._waiting(None, ENTRY):  # at every reading, until it is gone
                with contextlib.suppress(Refused):
                    self._drop(row)

    # --- opening: review, then place ------------------------------------------------------------------

    def review(self, asked: Asked) -> dict[str, Any]:
        """The first press: what this order would mean, and the pass to send it."""
        with self._lock:
            self._money_at = float("-inf")
            self._begin()
            inst = self.terms(asked.key)
            asked, reduces = self._check(asked, inst)
            price = asked.price or 0.0
            worth = inst.value(price, asked.quantity)
            margin = 0.0
            if not reduces:
                margin = self._ask(
                    self.port.margin,
                    Terms(
                        asked.key.partition(":")[2],
                        asked.side,
                        asked.quantity,
                        asked.product,
                        price,
                        price if asked.kind == "stop" else None,
                    ),
                )
                if margin > self.money.free:
                    raise Refused(
                        f"{self.who} wants ₹{margin:,.0f} for this. "
                        f"₹{self.money.free:,.0f} is free there"
                    )
            back = (Side.SELL if asked.side == Side.BUY.value else Side.BUY).value
            fee = self._charge(inst, asked.side, price, asked.quantity, asked.product)
            both = fee + self._charge(inst, back, price, asked.quantity, asked.product)
            if asked.stop is not None:
                worst: float | None = inst.value(abs(price - asked.stop), asked.quantity) + both
            else:  # a share can go to nothing, but one sold first can rise without end
                worst = worth + both if asked.side == Side.BUY.value else None
            return {
                "pass": self._give_pass(asked),
                "asked": asdict(asked),
                "reduces": reduces,
                "value": worth,
                "margin": margin,
                "fee": fee,
                "both": both,
                "worst": 0.0 if reduces else worst,
                "liquidation": None,
                "lot": inst.lot,
                "tick": inst.tick,
            }

    def place(self, ticket: str, token: str) -> str:
        """The second press. The same `ticket` twice is one order."""
        constitution.refuse_agents("live_account", "place an order")
        with self._lock:
            if ticket in self.tickets:
                return str(self.tickets[ticket]["id"])
            asked = self._spend_pass(token)
            self._begin()
            inst = self.terms(asked.key)
            fresh, reduces = self._check(asked, inst)
            if fresh.kind == "now":  # never past the price that was looked at
                fresh = replace(fresh, price=asked.price)
            if reduces and fresh.kind == "now":
                slot = (asked.key, asked.product)
                leave = abs(self.held[slot].quantity) - asked.quantity
                return self._exit(slot, leave, ticket=ticket)
            return self._submit(ticket, fresh, role=CLOSE if reduces else ENTRY)

    def _check(self, asked: Asked, inst: Instrument) -> tuple[Asked, bool]:
        """The order with its prices on the exchange's grid, and whether it only closes."""
        ManualBook._check(inst, asked.side, asked.quantity, asked.kind, asked.product)
        if asked.leverage != 1:
            raise Refused(f"{self.who} decides the margin here. There is no leverage to choose")
        self._check_market()
        slot = (asked.key, asked.product)
        way = 1 if asked.side == Side.BUY.value else -1
        held = self.held.get(slot)
        have = held.quantity * way if held else 0
        reduces = have < 0
        if reduces and asked.quantity > -have:
            raise Refused(
                f"You hold {-have} here. "
                + ("That is the most you can sell" if way < 0 else "Close them first, then buy")
            )
        if reduces and asked.kind != "now":
            self._check_free(slot, asked.quantity)
        if not reduces:
            self._check_new(asked, way)
        price, last = asked.price, None
        if asked.kind == "now" and reduces:
            price = self._way_out(slot, asked.side, 0)
        elif asked.kind != "limit":
            bid, ask, last = self._touch(asked.key)
            if asked.kind == "now":
                price = through_touch(
                    buy=way > 0, bid=bid, ask=ask, tick=inst.tick, cap_bps=self.caps.entry_cap_bps
                )
        if price is None or price <= 0:
            raise Refused("Give a price")
        price = ManualBook._to_grid(price, inst)
        if last and asked.kind == "stop" and way * (price - last) <= 0:
            where = "above" if way > 0 else "below"
            raise Refused(f"A stop order to {'buy' if way > 0 else 'sell'} goes {where} the price")
        stop, target = (
            None if p is None or reduces else ManualBook._to_grid(p, inst)
            for p in (asked.stop, asked.target)
        )
        ManualBook._check_guards(way, price, stop, target)
        if not reduces:
            self._check_size(inst, way, asked.quantity, price)
        return replace(asked, price=price, stop=stop, target=target), reduces

    def _check_new(self, asked: Asked, way: int) -> None:
        self._check_open()
        self._check_count()
        if asked.product == DELIVERY and way < 0:
            raise Refused("Delivery cannot sell shares you do not hold. Use intraday to sell first")
        if asked.product == INTRADAY and self.now().astimezone(IST).time() >= LAST_INTRADAY:
            raise Refused(
                f"Too late for an intraday trade: {self.who} closes these itself soon. Use delivery"
            )

    def _check_free(self, slot: Slot, quantity: int) -> None:
        """A sale that waits, beside a stop or another one, could sell twice."""
        if (self.guards.get("|".join(slot)) or {}).get("stop"):
            raise Refused(
                "This has a stop at the broker, and a second sale waiting beside it could sell "
                "twice. Set a target instead, or take the stop off first"
            )
        held = self.held.get(slot)
        up = sum(o.left for o in self._waiting(slot, STOP, TARGET, CLOSE))
        if held is None or quantity > abs(held.quantity) - up:
            raise Refused("An order to close this is already waiting. Cancel it first")

    def _check_size(
        self, inst: Instrument, way: int, quantity: int, price: float, besides: str = ""
    ) -> None:
        now = sum(max(0, h.quantity * way) for (key, _), h in self.held.items() if key == inst.key)
        waiting = sum(
            o.left
            for o in self._waiting(None, ENTRY)
            if self._slot(o)[0] == inst.key
            and (o.side == Side.BUY.value) == (way > 0)
            and o.id != besides
        )
        self._check_worth(inst.value(price, quantity), inst.value(price, now + waiting + quantity))

    def _submit(
        self, ticket: str, asked: Asked, *, role: str, why: str = "", tries: int = 0
    ) -> str:
        """Write it down, send it once, and read the account again."""
        price, trigger = asked.price, None
        if asked.kind == "stop" and price is not None:
            price, trigger = self._beyond(asked.key, asked.side, price), price
        order = self._write_ticket(
            ticket,
            asked,
            reduces=role != ENTRY,
            role=role,
            product=asked.product,
            kind=asked.kind,
            stop=asked.stop,
            target=asked.target,
            why=why,
            tries=tries,
            at=self.now().isoformat(),
        )
        coid = order.client_order_id
        self.broker.products[coid] = asked.product
        try:
            self._hand_over(order, price=price, trigger=trigger, reduces=role != ENTRY)
        finally:
            self.broker.products.pop(coid, None)
        self._again()
        self.refresh()
        self._known(coid)
        if self.oms.state(coid) is OrderState.REJECTED:
            row = next((o for o in self.orders if o.tag == coid), None)
            raise Refused(f"{self.who} refused it: {row.reason if row else 'no reason given'}")
        return coid

    def _beyond(self, key: str, side: str, trigger: float) -> float:
        """How far past its trigger a stop may still fill."""
        sign = 1 if side == Side.BUY.value else -1
        slack = 1 + sign * self.caps.stop_slack_bps / 1e4
        return to_tick(trigger * slack, self.terms(key).tick, up=sign > 0)

    def _again(self) -> None:
        """Something was changed: read the account again without waiting."""
        self._soon = True
        self._bell.set()

    # --- the stop and target of a position ----------------------------------------------------------------

    def protect(
        self,
        key: str,
        role: Literal["stop", "target"],
        price: float | None,
        product: str | None = None,
    ) -> None:
        """Set, move or remove the stop or target of a position."""
        with self._lock:
            self._begin()
            slot = self._which(key, product)
            if slot is None:
                raise Refused("There is no position to protect")
            held, name = self.held[slot], "|".join(slot)
            guard = {"stop": None, "target": None, **self.guards.get(name, {})}
            if price is not None:
                self._check_market()
                price = ManualBook._to_grid(price, self.terms(key))
                way = 1 if held.quantity > 0 else -1
                side = -way if role == "stop" else way
                if side * (price - self._mark(slot)) <= 0:
                    raise Refused(
                        f"The {role} goes {'above' if side > 0 else 'below'} the price now"
                    )
                if self._waiting(slot, CLOSE):
                    raise Refused("An order to close this is already waiting. Cancel it first")
            self._did(role, key=key, product=slot[1], price=price)
            guard[role] = price
            guard.pop("lost", None)
            guard["size"] = None
            self._set_guard(name, guard)
            if role == "stop":
                self._tend(slot)
                if lost := self.guards.get(name, {}).get("lost"):
                    raise Refused(str(lost))
            self._changed()

    def _set_guard(self, name: str, guard: dict[str, Any]) -> None:
        if guard.get("stop") is None and guard.get("target") is None:
            # Kept until the stop at the broker is gone: `_tend` removes it.
            guard = {**guard, "off": True}
        else:
            guard.pop("off", None)
        self.guards[name] = guard
        self._save()

    def _arm(self) -> None:
        """An entry that filled, even in part, gets the stop and target asked for."""
        for o in self.orders:
            ticket = self._ticket(o.tag)
            if not ticket or ticket["role"] != ENTRY or o.filled <= ticket.get("armed", 0):
                continue
            slot, name = self._slot(o), "|".join(self._slot(o))
            if not self._agrees(slot) or slot not in self.held:
                continue
            new = {k: ticket[k] for k in ("stop", "target") if ticket[k] is not None}
            more, ticket["armed"] = o.filled - ticket.get("armed", 0), o.filled
            old = self.guards.get(name)
            if new and (old is None or old.get("off")):
                older = abs(self.held[slot].quantity) > more
                guard = {"stop": None, "target": None, "size": more if older else None, **new}
                self._set_guard(name, guard)
            elif new and old is not None:
                size = old.get("size")
                self._set_guard(name, {**old, **new, "size": None if size is None else size + more})
            self._save()

    def _covered(self, slot: Slot, guard: dict[str, Any]) -> int:
        """Shares the stop and target are for: all that is held and not already up
        for sale, or only those bought with them when older ones were there."""
        free = abs(self.held[slot].quantity) - sum(o.left for o in self._waiting(slot, CLOSE))
        return free if guard.get("size") is None else min(free, int(guard["size"]))

    def _uncovered(self, slot: Slot, guard: dict[str, Any]) -> int:
        return abs(self.held[slot].quantity) - self._covered(slot, guard)

    def _tend(self, slot: Slot) -> None:
        """Make the stop at the broker what it should be: one, at the wanted price,
        for exactly what is held and not already on its way out."""
        name = "|".join(slot)
        guard = self.guards.get(name)
        if guard is None or not self._agrees(slot) or not self._open():
            return
        held, stops = self.held.get(slot), self._waiting(slot, STOP)
        wanted = self._covered(slot, guard) if held else 0
        way = 1 if held and held.quantity > 0 else -1
        turned = held is not None and guard.setdefault("way", way) != way
        if held is None or turned or guard.get("off"):
            for row in stops:
                self._drop(row)
            if not stops:
                del self.guards[name]
                self._save()
            return
        if guard["stop"] is None or wanted <= 0:
            for row in stops:
                self._drop(row)
            return
        if self._unsettled(slot):
            return
        side = (Side.SELL if way > 0 else Side.BUY).value
        if not stops:
            self._send_stop(slot, guard, side, wanted)
            return
        for row in stops[1:]:
            self._drop(row)
        row = stops[0]
        if not row.filled and (row.left, row.trigger) != (wanted, guard["stop"]):
            edge = self._beyond(slot[0], side, guard["stop"])
            self._alter(row, quantity=wanted, price=edge, trigger=guard["stop"])

    def _send_stop(self, slot: Slot, guard: dict[str, Any], side: str, size: int) -> None:
        """One try. A stop the broker will not hold is said loudly, and not sent
        again and again."""
        if guard.get("lost"):
            return
        last = next((o for o in self.orders if o.tag and o.tag == guard.get("sent")), None)
        if last is not None and last.state == "complete":
            guard["off"] = True  # it did its work; what is left was never covered by it
            self._save()
            return
        symbol = slot[0].partition(":")[2]
        try:
            if last is not None:  # it was there, and we did not take it off
                raise Refused(last.reason or f"it was cancelled at {self.who}")
            asked = Asked(slot[0], side, size, "stop", guard["stop"], product=slot[1])
            guard["sent"] = self._submit(f"stop-{secrets.token_hex(8)}", asked, role=STOP)
        except Refused as exc:
            if self._unsettled(slot):
                return  # not known yet, which is not the same as refused
            guard["lost"] = f"{symbol} has NO STOP at {self.who}: {exc}"
            self._say(guard["lost"], "bad")
        self._save()

    def _unsettled(self, slot: Slot) -> bool:
        """An order of ours in this slot whose fate is not known."""
        unsure = set(self._unsure())
        return any(
            t["id"] in unsure and (t["key"], t["product"]) == slot for t in self.tickets.values()
        )

    # --- changing and closing: always allowed ---------------------------------------------------------------

    def _drop(self, row: ShareOrder) -> None:
        self._did("cancel", order=row.id)
        for guard in self.guards.values():
            if guard.get("sent") and guard["sent"] == row.tag:
                guard.pop("sent")  # so that its end is not taken for the broker's doing
                self._save()
        self.broker.changed()
        self._again()
        self._ask(self.port.drop, row)

    def _alter(self, row: ShareOrder, *, quantity: int, price: float, trigger: float) -> None:
        self._did("move", order=row.id, quantity=quantity, price=price, trigger=trigger)
        self.broker.changed()
        self._again()
        self._ask(self.port.change, row, quantity=quantity, price=price, trigger=trigger)

    def _take_off(self, slot: Slot) -> None:
        """Cancel every order that could close this, and wait until the broker says
        each is gone. Without that word nothing else may be sent for it."""
        rows = self._waiting(slot, STOP, TARGET, CLOSE)
        for row in rows:
            with contextlib.suppress(Refused):  # it may have filled; the list below says
                self._drop(row)
        for turn in range(8 if rows else 0):
            if turn:
                self.sleep(0.5)
            self.refresh()
            if not self.problem and not self._waiting(slot, STOP, TARGET, CLOSE):
                return
        if rows:
            raise Refused(
                f"{self.who} has not confirmed that the stop is off, so nothing was sold: both "
                "could have filled. Try again in a moment"
            )

    def _exit(
        self,
        slot: Slot,
        leave: int = 0,
        *,
        why: str = "",
        tries: int = 0,
        ticket: str = "",
    ) -> str:
        """Get out at the market until `leave` shares are left. Counting what stays,
        and not what goes, means a fill on the way can never sell too many."""
        self._check_market()
        if self._unsettled(slot):
            raise Refused(
                f"{self.who} has not said yet what became of an earlier order in this. "
                "It is being looked up"
            )
        self._take_off(slot)
        for _ in range(4):
            if self._agrees(slot):
                break
            self.sleep(0.5)  # a stop may have filled as it was cancelled
            self.refresh()
        else:
            raise Refused(f"{self.who} is still adding up a fill in this. Try again in a moment")
        held = self.held.get(slot)
        size = abs(held.quantity) - leave if held else 0
        if held is None or size <= 0:
            return ""
        side = (Side.SELL if held.quantity > 0 else Side.BUY).value
        price = self._way_out(slot, side, tries)
        asked = Asked(slot[0], side, size, "now", price, product=slot[1])
        ticket = ticket or f"close-{secrets.token_hex(8)}"
        return self._submit(ticket, asked, role=CLOSE, why=why, tries=tries)

    def _which(self, key: str, product: str | None) -> Slot | None:
        there = [s for s in self.held if s[0] == key and product in (None, s[1])]
        if len(there) > 1:
            raise Refused("You hold this both for the day and for delivery. Say which")
        return there[0] if there else None

    def close(self, key: str, product: str | None = None) -> None:
        constitution.refuse_agents("live_account", "close a position")
        with self._lock:
            self._begin()
            if (slot := self._which(key, product)) is not None:
                self._exit(slot)

    def close_all(self) -> None:
        """Cancel what could still open, and close same-day trades. Shares held for
        delivery are never sold here. One failure does not stop the rest."""
        constitution.refuse_agents("live_account", "close every position")
        with self._lock:
            self._begin()
            failed: list[str] = []
            for row in self._waiting(None, ENTRY):
                try:
                    self._drop(row)
                except Refused as exc:
                    failed.append(str(exc))
            for slot in [s for s in self.held if s[1] == INTRADAY]:
                try:
                    self._exit(slot)
                except Refused as exc:
                    failed.append(f"{slot[0].partition(':')[2]}: {exc}")
            self.refresh()
            if failed:
                raise Refused(". ".join(failed))

    def _find(self, order: str) -> ShareOrder:
        self._begin()
        row = next((o for o in self._waiting() if o.id == order), None)
        if row is None:
            raise Refused("That order is no longer waiting")
        return row

    def _guarded(self, order: str) -> tuple[Slot, Literal["stop", "target"]] | None:
        """The position and guard an order on the page stands for, if it is one."""
        if order.startswith("target|"):
            _, key, product = order.split("|")
            return (key, product), "target"
        row = self._find(order)
        mine = "|".join(self._slot(row)) in self.guards
        return (self._slot(row), "stop") if mine and self._role(row) == STOP else None

    def cancel(self, order: str) -> None:
        with self._lock:
            if guarded := self._guarded(order):
                (key, product), role = guarded
                self.protect(key, role, None, product)
                return
            self._drop(self._find(order))
            self.refresh()

    def move(
        self,
        order: str,
        *,
        price: float | None = None,
        stop: float | None = None,
        target: float | None = None,
        clear: tuple[str, ...] = (),
    ) -> str:
        """Change a waiting order's price, or the stop and target it will get."""
        with self._lock:
            if guarded := self._guarded(order):
                (key, product), role = guarded
                if price is None:
                    raise Refused("Give a price")
                self.protect(key, role, price, product)
                return order
            row = self._find(order)
            inst, role_ = self.terms(self._slot(row)[0]), self._role(row)
            way = 1 if row.side == Side.BUY.value else -1
            level = row.trigger or row.price
            at = level if price is None else ManualBook._to_grid(price, inst)
            ticket = self._ticket(row.tag)
            if role_ == ENTRY and ticket is not None:
                guards = {
                    name: None
                    if name in clear
                    else ticket[name]
                    if new is None
                    else ManualBook._to_grid(new, inst)
                    for name, new in (("stop", stop), ("target", target))
                }
                ManualBook._check_guards(way, at, guards["stop"], guards["target"])
            elif stop is not None or target is not None:
                raise Refused(f"This order was sent from {self.who}. Set a stop once it fills")
            if price is not None:
                if row.filled:
                    raise Refused("Part of it has filled. Cancel the rest and send a new one")
                if role_ == ENTRY:
                    self._check_open()
                    self._check_size(inst, way, row.left, at, besides=row.id)
                edge = self._beyond(inst.key, row.side, at) if row.trigger else at
                self._alter(
                    row, quantity=row.quantity, price=edge, trigger=at if row.trigger else 0.0
                )
            if role_ == ENTRY and ticket is not None:
                ticket.update(guards)
                self._save()
            self.refresh()
            self._changed()
            return order

    def want(self) -> None:
        if not self.read_at and not self.problem:
            self._soon = True
        super().want()

    # --- the clock's work ----------------------------------------------------------------------------------------

    def step(self) -> None:
        """Every half second: watch for targets, and read the account when it is due."""
        self._watch()
        with self._lock:
            if self.read_at and self._open():
                self._attempt(self._at_target)
        pace = FAST_S if self._hurried() else READ_S
        if not self._soon and time.monotonic() - self._read_try < pace:
            return
        self._soon, self._read_try = False, time.monotonic()
        super().step()
        with self._lock:
            if self.read_at < self._read_try or self.problem:
                return  # nobody needed it, or it could not be read
            self._arm()
            if not self._open():
                return
            self._attempt(self._late_entries)
            for name in list(self.guards):
                key, _, product = name.partition("|")
                self._attempt(lambda s=(key, product): self._tend(s))  # type: ignore[misc]
            self._attempt(self._chase)
            self._near_the_end()

    def _attempt(self, run: Callable[[], None]) -> None:
        """Nobody is there to read an error, so it is said as a note, once."""
        try:
            run()
        except (Refused, NotTradable) as exc:
            if not self.notes or self.notes[-1]["text"] != str(exc):
                self._say(str(exc), "bad")
                self._changed()

    def _own(self, role: str, kind: str) -> list[tuple[ShareOrder, dict[str, Any]]]:
        rows = [(o, self._ticket(o.tag)) for o in self._waiting(None, role)]
        return [(o, t) for o, t in rows if t and t["kind"] == kind]

    def _hurried(self) -> bool:
        waits = self._own(ENTRY, "now") or self._own(CLOSE, "now")
        return bool(waits or self._odd or self._unsure())

    def _age(self, ticket: dict[str, Any]) -> float:
        return (self.now() - datetime.fromisoformat(ticket["at"])).total_seconds()

    def _late_entries(self) -> None:
        for row, ticket in self._own(ENTRY, "now"):
            if self._age(ticket) >= ENTRY_S:
                self._drop(row)
                self._say("The price moved away, so not all of the order filled.", "bad")

    def _at_target(self) -> None:
        """Sell when the best bid reaches the target (buy at the offer, if sold first)."""
        for name, guard in list(self.guards.items()):
            key, _, product = name.partition("|")
            slot, held = (key, product), self.held.get((key, product))
            tick = self._fresh(key)
            if guard.get("target") is None or guard.get("off") or held is None or tick is None:
                continue
            way = 1 if held.quantity > 0 else -1
            side = tick.bids if way > 0 else tick.asks
            if not side or way * (side[0][0] - guard["target"]) < 0:
                continue
            if self._waiting(slot, CLOSE) or self._unsettled(slot) or not self._agrees(slot):
                continue
            now = self.now().timestamp()
            if now - guard.get("tried", 0.0) < CHASE_S:
                continue
            guard["tried"] = now
            self._exit(slot, self._uncovered(slot, guard), why=TARGET)
            guard["off"] = True
            self._save()

    def _chase(self) -> None:
        """A close, or a stop the price has run past, must not sit unfilled."""
        for row, ticket in self._own(CLOSE, "now"):
            if self._age(ticket) < CHASE_S or ticket["tries"] >= MOST_TRIES:
                continue
            slot = self._slot(row)
            ticket["tries"] += 1
            ticket["at"] = self.now().isoformat()
            self._save()
            if ticket["tries"] == MOST_TRIES:
                self._say(
                    f"{row.symbol} is still not closed after {MOST_TRIES} tries. It may be locked "
                    f"at its price limit. Look at {self.who}",
                    "bad",
                )
                continue
            if row.filled:
                held = self.held.get(slot)
                leave = abs(held.quantity) - row.left if held else 0
                self._exit(slot, leave, why=ticket["why"], tries=ticket["tries"])
                return
            price = self._way_out(slot, row.side, ticket["tries"])
            way = 1 if row.side == Side.BUY.value else -1
            if way * (price - row.price) > 0:
                self._alter(row, quantity=row.quantity, price=price, trigger=0.0)
        for row in self._waiting(None, STOP):
            slot, tick = self._slot(row), self._fresh(f"NSE:{row.symbol}")
            way = 1 if row.side == Side.BUY.value else -1
            if tick and way * (tick.price - row.price) > 0:
                self._exit(slot, why=STOP, tries=1)
                return

    def _near_the_end(self) -> None:
        late = self.now().astimezone(IST).time() >= LAST_INTRADAY
        if late and not self.day.get("warned") and any(p == INTRADAY for _, p in self.held):
            self.day["warned"] = True
            self._save()
            self._say(
                f"{self.who} closes same-day trades itself from about 3:15 pm and may charge for "
                "it. Close them now if you want to do it yourself.",
                "bad",
            )
            self._changed()

    def _watch(self) -> None:
        """Have live prices sent for what is held or waiting."""
        in_use = time.monotonic() - self._wanted < IN_USE_S
        with self._lock:
            keys = {self._slot(o)[0] for o in self._waiting()}
            keys |= {n.partition("|")[0] for n in self.guards}
            keys |= {key for key, product in self.held if product == INTRADAY or in_use}
            keys = keys if self._open() else set()
        if keys == (self._watcher.keys if self._watcher else frozenset()):
            return
        old, self._watcher = self._watcher, self.hub.open(keys) if keys else None
        if old:
            self.hub.close(old)

    # --- history ----------------------------------------------------------------------------------------------------

    def _filled_rows(self) -> list[dict[str, Any]]:
        if not self._fills.exists():
            return []
        with self._fills.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def _keep_fills(self, before: dict[Slot, Held]) -> None:
        """The brokers list only today, so each finished order is written down here."""
        for o in self.orders:
            mark = (self._today(), o.id)
            if o.state == WAITING or not o.filled or mark in self._kept:
                continue
            held = before.get(self._slot(o)) or self.held.get(self._slot(o))
            ticket = self._ticket(o.tag) or {}
            line = {
                "day": mark[0],
                "id": o.id,
                "key": self._slot(o)[0],
                "product": o.product,
                "side": o.side,
                "quantity": o.filled,
                "price": o.average,
                "at": o.at or self.now().astimezone(IST).isoformat(),
                "how": ticket.get("why") or self._role(o),
                "held_at": held.average if held else None,
            }
            with self._fills.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(line) + "\n")
            self._kept.add(mark)

    def closed(self) -> list[dict[str, Any]]:
        """Every closed trade this book has seen, newest first. Shares bought before
        it began are counted from the broker's average price."""
        with self._lock:
            rows = sorted(self._filled_rows(), key=lambda r: str(r["at"]))
        books = {INTRADAY: Ledger(), DELIVERY: Ledger()}
        for r in rows:
            book, inst = books[r["product"]], self._known_terms(r["key"])
            way = 1 if r["side"] == Side.BUY.value else -1
            plan = Plan("", inst, r["side"], r["quantity"], "", r["how"], r["product"], 0.0, "")
            have = book.positions.get(r["key"])
            short = r["quantity"] - (have.quantity if have else 0)
            if r["product"] == DELIVERY and way < 0 and short > 0:
                paid = r["held_at"] or r["price"]
                ManualBook._book(book, "", replace(plan, side="buy"), short, paid, "", 0.0)
            cost = self._charge(inst, r["side"], r["price"], r["quantity"], r["product"])
            number = f"{r['day']}-{r['id']}"
            ManualBook._book(book, number, plan, way * r["quantity"], r["price"], r["at"], cost)
        out = [row for book in books.values() for row in book.closed.values()]
        for row in out:
            row |= {"opened": row["opened"] or None, "funding": None}
            row["net"] = row["made"] - row["costs"]
        return sorted(out, key=lambda r: str(r["closed"]), reverse=True)

    def _known_terms(self, key: str) -> Instrument:
        try:
            return self.terms(key)
        except NotTradable:  # delisted or renamed since
            return Instrument(key, 0.05)

    # --- what the page shows ----------------------------------------------------------------------------------------------

    def view(self) -> dict[str, Any]:
        self.want()
        with self._lock:
            still = self._results()[2]
            done = [o for o in self.orders if o.state != WAITING]
            killed = self.oms.kill_switch.is_tripped()
            return {
                "ok": True,
                "version": self.version,
                "positions": [self._position(s, h, still.get(s)) for s, h in self.held.items()],
                "orders": [self._order(o) for o in self._waiting()] + self._targets(),
                "done": [self._order(o) for o in sorted(done, key=lambda o: o.at)[::-1][:60]],
                "settled": self._settled(),
                "wallet": {
                    "money": self.money.free + self.money.used,
                    "margin": self.money.used,
                    "free": self.money.free,
                },
                "limits": asdict(self.limits),
                "stopped": bool(self.day.get("stopped")),
                "killed": self.oms.kill_switch.reason() if killed else "",
                "notes": list(self.notes),
                "account": {
                    "name": self.name,
                    "on": self.on,
                    "until": self._until.isoformat() if self._until and self.on else None,
                    "missing": self.missing(),
                    "problem": self.problem,
                    "read": bool(self.read_at),
                    "unsure": len(self._unsure()),
                    "others": self.others,
                },
            }

    def _position(self, slot: Slot, h: Held, today: tuple[int, float] | None) -> dict[str, Any]:
        inst = self.terms(slot[0])
        return {
            "key": inst.key,
            "quantity": h.quantity,
            "average": h.average,
            "product": slot[1],
            "worth": 1.0,
            "lot": inst.lot,
            "tick": inst.tick,
            "mark": self._mark(slot),
            "margin": inst.value(h.average, abs(h.quantity)),
            "liquidation": None,
            "opened": None,
            "funding": 0.0,
            "expired": False,
            "own": False,
            "today": {"quantity": today[0], "average": today[1]} if today else None,
            "no_stop": (self.guards.get("|".join(slot)) or {}).get("lost"),
        }

    def _targets(self) -> list[dict[str, Any]]:
        """The targets this book watches, drawn like the orders they stand for."""
        out = []
        for name, guard in self.guards.items():
            key, _, product = name.partition("|")
            held = self.held.get((key, product))
            if held is None or guard.get("target") is None:
                continue
            side = (Side.SELL if held.quantity > 0 else Side.BUY).value
            out.append(
                {
                    **self._line(key, side, self._covered((key, product), guard), product),
                    "id": f"target|{name}",
                    "kind": "limit",
                    "role": TARGET,
                    "price": guard["target"],
                }
            )
        return out

    def _line(self, key: str, side: str, quantity: int, product: str) -> dict[str, Any]:
        inst = self.terms(key)
        return {
            "key": key,
            "side": side,
            "quantity": quantity,
            "filled": 0,
            "average": 0.0,
            "product": product,
            "stop": None,
            "target": None,
            "at": "",
            "state": WAITING,
            "reason": "",
            "lot": inst.lot,
            "tick": inst.tick,
            "leverage": 1,
        }

    def _order(self, o: ShareOrder) -> dict[str, Any]:
        ticket = self._ticket(o.tag) or {}
        entry = self._role(o) == ENTRY
        return {
            **self._line(f"NSE:{o.symbol}", o.side, o.quantity, o.product),
            "id": o.id,
            "filled": o.filled,
            "average": o.average,
            "kind": "stop" if o.trigger else str(ticket.get("kind") or "limit"),
            "role": self._role(o),
            "price": o.trigger or o.price,
            "stop": ticket.get("stop") if entry else None,
            "target": ticket.get("target") if entry else None,
            "at": o.at,
            "state": o.state,
            "reason": o.reason,
        }
