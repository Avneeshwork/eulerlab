"""Hand trading on a Delta Exchange India account: the demo one or the real one (ADR-265).

The same code runs both, so what is tried on the demo account is what runs with
real money. Delta is the source of truth: positions, waiting orders, history and
balance shown here are its own answers, read again every `EVERY_S`. This book
keeps only what Delta cannot know: which press was which order, the operator's
limits, and what the day began with.

**What stands between a press and real money.**

- The real account is switched off until the operator types `PHRASE`. That lasts
  until midnight, lives in memory only, and ends with a restart or when the
  operator's own loss limit is reached. Switched off, nothing new can be opened;
  closing, cancelling and moving a stop always work. Moving the price of an order
  that would open something counts as opening.
- An order that opens anything takes two presses: `review` works out what it
  means and gives a pass, `place` spends it. The pass fits that one order.
- No agent or strategy may switch it on or place an order.
- New orders wait while Delta is not answering, or while what became of an
  earlier order is not known.

Stops and targets are set only when the operator asks. Delta holds them.
"""

from __future__ import annotations

import contextlib
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from eulerlab import constitution
from eulerlab.broker.delta_account import (
    ACCOUNTS,
    STOP,
    Ask,
    DeltaBroker,
    DeltaClient,
    Name,
    closing,
    ended,
    moment,
    priced,
)
from eulerlab.broker.delta_account import role as role_of
from eulerlab.costs.schedule import Side
from eulerlab.live.ticks import IST, utc_now
from eulerlab.manual.book import CLOSE, ENTRY, TARGET, ManualBook, Refused
from eulerlab.manual.book import STOP as STOP_ROLE
from eulerlab.manual.instruments import CARRY, Instrument, NotTradable, coin
from eulerlab.manual.real import Asked, RealBook
from eulerlab.oms import ems
from eulerlab.oms.broker import BrokerError
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.oms.limit_price import through_touch, to_tick
from eulerlab.oms.states import OrderState

TESTED = "check-1.json"
"""The number goes up when the way orders are sent changes, so the test is run again."""
MONEY_S = 30.0
"""Between readings of the wallet's payments when nothing has changed."""
TRADING = frozenset(
    {
        "pnl",
        "cashflow",
        "commission",
        "commission_rebate",
        "trading_fee_credit_paid",
        "funding",
        "perpetual_futures_funding",
        "liquidation_fee",
        "settlement",
    }
)
# ASSUMPTION: A-243 — which of Delta's payment names are trading results.


@dataclass(frozen=True)
class Coin:
    inst: Instrument
    product: int


@dataclass
class Reading:
    """The account as Delta last described it."""

    positions: list[dict[str, Any]] = field(default_factory=list)
    orders: list[dict[str, Any]] = field(default_factory=list)
    done: list[dict[str, Any]] = field(default_factory=list)
    marks: dict[str, float] = field(default_factory=dict)
    balance: float = 0.0
    free: float = 0.0
    """Both in dollars."""


class AccountBook(RealBook):
    who = "Delta"

    def __init__(
        self,
        name: Name,
        *,
        root: Path,
        strategy: str = "",
        client: DeltaClient | None = None,
        kill_switch: KillSwitch | None = None,
        governor: ems.Governor | None = None,
        now: Callable[[], datetime] = utc_now,
        changed: Callable[[], None] = lambda: None,
    ) -> None:
        self.client = client or DeltaClient(ACCOUNTS[name])
        self.broker = DeltaBroker(self.client)
        super().__init__(
            name,
            root=root,
            strategy=strategy or f"manual-{name}",
            broker=self.broker,
            kill_switch=kill_switch,
            governor=governor,
            now=now,
            changed=changed,
        )
        self.reading = Reading()
        self._coins: dict[str, tuple[str, Coin]] = {}
        self._paid: dict[str, dict[str, Any]] = {}
        self._paid_at = 0.0
        self._catch_up = 1
        """Readings left that also ask for history and payments, which can lag."""
        self._history: dict[int, dict[str, Any]] = {}
        self._history_lock = threading.Lock()
        self._is_isolated = False
        self.tested = root.parent / "delta-demo" / TESTED
        """Written by `account_check` once every step has passed on the demo account."""

    # --- the switch -----------------------------------------------------------------------

    def missing(self) -> list[str]:
        """What must be done before a real order can be sent, in words."""
        out = [f"{name} in .env" for name in self.client.account.missing()]
        if self.name == "real":
            out += [f"{name} in .env" for name in STOP.missing()]
            if not self.tested.exists():
                out.append("a passed test on the demo account (make delta-demo-check)")
        return out

    def _readable(self) -> bool:
        return not self.client.account.missing()

    @property
    def on(self) -> bool:
        """The demo account always may open something new."""
        return self.name == "demo" or super().on

    def switch_on(self, phrase: str) -> None:
        if self.name != "real":
            raise Refused("The demo account has no switch")
        super().switch_on(phrase)

    def _before_on(self) -> None:
        self._isolated()

    def _isolated(self) -> None:
        """So that one position cannot use up the whole wallet. The page says that
        switching real money on does this."""
        self._did("isolated margin")
        self._ask(self.client.isolate)
        self._is_isolated = True

    # --- reading Delta ------------------------------------------------------------------------

    def coin(self, symbol: str) -> Coin:
        """This account's terms for a coin, asked for once a day. Yesterday's
        serve until Delta answers."""
        today = self.now().astimezone(IST).date().isoformat()
        day, held = self._coins.get(symbol, ("", None))
        if held is None or day != today:
            try:
                listed = self.client.product(symbol)
            except BrokerError:
                if held is None:
                    raise
                return held
            kind = (listed.get("contract_type"), listed.get("notional_type"))
            if kind != ("perpetual_futures", "vanilla"):
                msg = f"{symbol} is not a dollar perpetual, the only Delta contract traded here"
                raise NotTradable(msg)
            held = Coin(coin(symbol, listed), int(listed["id"]))
            self._coins[symbol] = (today, held)
        return held

    def _coin(self, key: str) -> Coin:
        venue, _, symbol = key.partition(":")
        if venue != "DELTA":
            raise Refused("Only Delta's coins can be traded on this account")
        return self._ask(self.coin, symbol)

    def terms(self, key: str) -> Instrument:
        return self._coin(key).inst

    def _shape(self) -> Any:
        r = self.reading
        marks = r.marks if self.name == "demo" else None
        return (
            self.problem,
            r.positions,
            r.orders,
            r.done,
            r.balance,
            r.free,
            marks,
            self._paid.keys(),
        )

    def _look(self) -> None:
        old = self.reading
        positions = self.client.positions()
        orders = self.client.working()
        wallet = _dollars(self.client.balances())
        fresh = Reading(
            positions=[p for p in positions if self._ours(p)],
            orders=[o for o in orders if self._ours(o)],
            balance=float(wallet.get("balance") or 0),
            free=float(wallet.get("available_balance") or 0),
        )
        moved = (fresh.positions, fresh.orders) != (old.positions, old.orders)
        if moved:
            self._catch_up = 3
        fresh.done = old.done
        if self._catch_up:
            fresh.done = [o for o in self.client.finished() if self._ours(o)]
        fresh.marks = {p["product_symbol"]: float(p["mark_price"]) for p in fresh.positions}
        if self._catch_up or time.monotonic() - self._paid_at >= MONEY_S:
            self._read_payments()
        self._catch_up = max(0, self._catch_up - 1)
        self._settle_orders(fresh)
        first, self.read_at = not self.read_at, time.monotonic()
        self.reading = fresh
        self._roll()
        if self.day.get("open") != bool(positions or orders):
            self.day["open"] = bool(positions or orders)
            self._save()
        if not first:
            self._announce(old, fresh)
        self._enforce()

    def _ours(self, row: dict[str, Any]) -> bool:
        """Dollar perpetuals only: options and spot are not traded or shown here."""
        try:
            self.coin(str(row.get("product_symbol")))
        except NotTradable:
            return False
        return True

    def _settle_orders(self, fresh: Reading) -> None:
        """Bring the journal up to what Delta says. An order still listed with
        nothing new in it is not asked about one by one."""
        if not self._recovered:
            self.oms.recover()
            self._recovered = True
        listed = {
            str(o.get("client_order_id")): int(o["size"]) - int(o.get("unfilled_size") or 0)
            for o in fresh.orders
        }
        for coid, state in self.oms.in_flight().items():
            if state is OrderState.ACKNOWLEDGED and listed.get(coid) == 0:
                continue
            self.oms.poll(coid)

    def _announce(self, old: Reading, fresh: Reading) -> None:
        known = {o["id"] for o in old.done}
        for o in fresh.done:
            size = int(o["size"]) - int(o.get("unfilled_size") or 0)
            if o["id"] in known or not size:
                continue
            lead = {STOP_ROLE: "Stop hit. ", TARGET: "Target hit. "}.get(role_of(o), "")
            if o.get("stop_order_type") == "liquidation_order":
                lead = "Delta closed it: its margin ran out. "
            word = "Bought" if o["side"] == "buy" else "Sold"
            at = float(o.get("average_fill_price") or 0)
            self._say(f"{lead}{word} {size} {o['product_symbol']} at {at:,.10g}")

    # --- the day's result ------------------------------------------------------------------------

    def _read_payments(self) -> None:
        start = self._midnight().timestamp()
        self._paid = {k: r for k, r in self._paid.items() if moment(r["created_at"]) >= start}
        for row in self.client.money_moves(known=set(self._paid), since=start):
            self._paid[str(row["uuid"])] = row
        self._paid_at = time.monotonic()

    def _floating(self) -> float:
        """Rupees made or lost so far on what is open, at Delta's mark price."""
        return sum(
            self.coin(p["product_symbol"]).inst.value(
                self.reading.marks[p["product_symbol"]] - float(p["entry_price"]), int(p["size"])
            )
            for p in self.reading.positions
        )

    def _roll(self) -> None:
        midnight = self._midnight().date()
        today = midnight.isoformat()
        if self.day.get("date") != today:
            # Not read yesterday: what is open counts from its entry price.
            watched = self.day.get("seen") == (midnight - timedelta(days=1)).isoformat()
            carried = self._floating() if watched else 0.0
            self.day = {**self.day, "date": today, "floating": carried, "stopped": False}
            self._save()

    def _settled(self) -> float:
        """Today's rupees without what open positions have made since they opened.
        A payment with an unknown name counts only when it is a loss."""
        rows = self._paid.values()
        paid = sum(
            float(r["amount"])
            for r in rows
            if r.get("transaction_type") in TRADING or (float(r["amount"]) < 0 and not _transfer(r))
        )
        return paid * self.config.usd_inr - float(self.day.get("floating", 0.0))

    def _enforce(self) -> None:
        """The loss limit and the kill switch: nothing waiting may still open."""
        loss, killed = self.limits.loss, self.oms.kill_switch.is_tripped()
        if killed:
            self.switch_off("the kill switch is on")
        over = loss is not None and self._settled() + self._floating() <= -loss
        if over and not self.day.get("stopped"):
            self.day["stopped"] = True
            self._save()
            self.switch_off("the loss limit was reached")
            self._say(
                "Your loss limit for today is reached. New orders are off until tomorrow.", "bad"
            )
        if not killed and not self.day.get("stopped"):
            return
        # At every reading, so one that would not cancel is tried again.
        for row in [o for o in self.reading.orders if role_of(o) == ENTRY]:
            with contextlib.suppress(Refused):
                self._drop(row)
                self.reading.orders.remove(row)

    # --- opening: review, then place -------------------------------------------------------------

    def review(self, asked: Asked) -> dict[str, Any]:
        """The first press: what this order would mean, and the pass to send it."""
        with self._lock:
            self._begin()
            terms = self._coin(asked.key)
            asked, reduces = self._check(asked, terms)
            if not reduces and not self._is_isolated:
                self._isolated()  # the losses worked out below hold for nothing else
            inst, price = terms.inst, asked.price or 0.0
            way = 1 if asked.side == Side.BUY.value else -1
            day = self.now().astimezone(IST).date()
            fee = inst.cost(Side(asked.side), price, asked.quantity, day, CARRY)
            margin = 0.0 if reduces else inst.value(price, asked.quantity) / asked.leverage
            # Worst when the stop, if there is one, comes before the margin runs out.
            most = margin
            if asked.stop is not None:
                most = min(margin, inst.value(abs(price - asked.stop), asked.quantity))
            alone = not reduces and self._held(asked.key) is None
            return {
                "pass": self._give_pass(asked),
                "asked": asdict(asked),
                "reduces": reduces,
                "value": inst.value(price, asked.quantity),
                "margin": margin,
                "fee": fee,
                "worst": most + 2 * fee,
                "liquidation": price * (1 - way * (1 / asked.leverage - inst.maintenance))
                if alone
                else None,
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
            terms = self._coin(asked.key)
            fresh, reduces = self._check(asked, terms)
            if fresh.kind == "now":  # never past the price that was looked at
                fresh = replace(fresh, price=asked.price)
            if not reduces:
                self._set_leverage(terms, fresh)
            coid = self._submit(ticket, fresh, terms, reduces=reduces)
            if fresh.kind == "now" and self.oms.state(coid) is OrderState.CANCELLED:
                self._say("The price moved away, so not all of the order filled.", "bad")
            return coid

    def _held(self, key: str) -> dict[str, Any] | None:
        symbol = key.partition(":")[2]
        return next((p for p in self.reading.positions if p["product_symbol"] == symbol), None)

    def _check(self, asked: Asked, terms: Coin) -> tuple[Asked, bool]:
        """The order with its prices on Delta's grid, and whether it only closes."""
        inst = terms.inst
        ManualBook._check(inst, asked.side, asked.quantity, asked.kind, CARRY)
        way = 1 if asked.side == Side.BUY.value else -1
        held = self._held(asked.key)
        have = int(held["size"]) * way if held else 0
        if have < 0 and asked.quantity > -have:
            raise Refused(
                f"You hold {-have} the other way. Close them first, then open the new side"
            )
        reduces = have < 0
        if not reduces:
            self._check_open()
            self._check_count()
            if asked.leverage not in range(1, max(inst.leverages) + 1):
                raise Refused(f"Delta allows up to {max(inst.leverages)}x here")
        price, last = asked.price, None
        if asked.kind != "limit":
            bid, ask, last = self._market(inst)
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
            self._check_size(terms, way, asked.quantity, price)
        return replace(asked, price=price, stop=stop, target=target), reduces

    def _check_size(
        self, terms: Coin, way: int, quantity: int, price: float, besides: int = 0
    ) -> None:
        """Against the operator's limits, and the value Delta's margin terms hold to."""
        inst, symbol = terms.inst, terms.inst.key.partition(":")[2]
        held = self._held(inst.key)
        now = max(0, int(held["size"]) * way) if held else 0
        waiting = sum(
            int(o.get("unfilled_size") or 0)
            for o in self.reading.orders
            if o["product_symbol"] == symbol
            and role_of(o) == ENTRY
            and (o["side"] == "buy") == (way > 0)
            and o["id"] != besides
        )
        total = inst.value(price, now + waiting + quantity)
        self._check_worth(inst.value(price, quantity), total)
        if total > inst.margin_flat_to * inst.rate:
            raise Refused(
                f"Above ${inst.margin_flat_to:,.0f} in this coin Delta asks for more margin, "
                "and the liquidation price shown here would be wrong"
            )

    def _market(self, inst: Instrument) -> tuple[float, float, float]:
        """Best bid, best offer and last price at this account's own exchange."""
        ticker = self._ask(self.client.ticker, inst.key.partition(":")[2])
        quotes = ticker.get("quotes") or {}
        age = self.now().timestamp() - moment(ticker.get("timestamp"))
        if not quotes.get("best_bid") or not quotes.get("best_ask"):
            raise Refused("No bid and offer at Delta, so there is no price to trade at now")
        if age > self.config.late_after_s:
            raise Refused("Delta's price is late, so new orders wait. You can still close")
        return float(quotes["best_bid"]), float(quotes["best_ask"]), float(ticker["close"])

    def _set_leverage(self, terms: Coin, asked: Asked) -> None:
        """At Delta leverage belongs to the coin, not to the order."""
        now = self._ask(self.client.leverage, terms.product)
        if now == asked.leverage:
            return
        symbol = asked.key.partition(":")[2]
        waiting = any(o["product_symbol"] == symbol for o in self.reading.orders)
        if self._held(asked.key) or waiting:
            raise Refused(
                f"{symbol} is at {now}x while you have a position or an order in it. "
                f"Use {now}x, or close them first"
            )
        self._did("leverage", key=asked.key, was=now, now=asked.leverage)
        self._ask(self.client.set_leverage, terms.product, asked.leverage)

    def _submit(self, ticket: str, asked: Asked, terms: Coin, *, reduces: bool) -> str:
        order = self._write_ticket(ticket, asked, reduces=reduces)
        coid = order.client_order_id
        market = asked.kind == "market"
        price, trigger = None if market else asked.price, None
        if asked.kind == "stop" and asked.price is not None:
            sign = 1 if asked.side == Side.BUY.value else -1
            slack = 1 + sign * self.caps.stop_slack_bps / 1e4
            price = to_tick(asked.price * slack, terms.inst.tick, up=sign > 0)
            trigger = asked.price
        self.broker.asks[coid] = Ask(
            product=terms.product,
            tick=terms.inst.tick,
            now=asked.kind == "now",
            market=market,
            reduces=reduces,
            stop=asked.stop,
            target=asked.target,
        )
        try:
            self._hand_over(order, price=price, trigger=trigger, reduces=reduces)
        finally:
            self.broker.asks.pop(coid, None)
        self._catch_up = 3
        self.refresh()
        self._known(coid)
        if not reduces:
            self._as_asked(coid, asked)
        return coid

    def _as_asked(self, coid: str, asked: Asked) -> None:
        """Delta can take an order and leave out its stop without a word (research
        299), or hold it on cross margin if that was changed at Delta meanwhile. One
        that still waits is then cancelled; what filled gets its stop now."""
        try:
            row = self._ask(self.broker.find, coid) or {}
        except Refused as exc:
            raise Refused(f"The order was sent. Check that its stop is there. {exc}") from exc
        lost: list[tuple[Literal["stop", "target"], float]] = []
        if asked.stop is not None and not row.get("bracket_stop_loss_price"):
            lost.append(("stop", asked.stop))
        if asked.target is not None and not row.get("bracket_take_profit_price"):
            lost.append(("target", asked.target))
        cross = row.get("margin_mode") == "cross"
        if cross:
            self._is_isolated = False
        if not lost and not cross:
            return
        names = " and ".join(name for name, _ in lost)
        waited = row.get("state") in ("open", "pending")
        if waited:
            self._drop(row)
            after = self._ask(self.broker.find, coid)  # it may have filled meanwhile
            row = after or row
        self.refresh()
        if int(row.get("unfilled_size") or 0) < int(row.get("size") or 0):
            symbol = asked.key.partition(":")[2]
            there = {role_of(o) for o in self.reading.orders if o["product_symbol"] == symbol}
            try:
                for role, price in lost:
                    if role not in there:
                        self.protect(asked.key, role, price)
            except Refused as exc:
                raise Refused(f"The order filled WITHOUT its {names}. Set it now. {exc}") from exc
            if cross:
                raise Refused(
                    "The order filled on CROSS margin, which was set at Delta. It can lose more "
                    "than was shown: close it, or set a stop"
                )
        elif waited and cross:
            raise Refused(
                "Your Delta account was changed to cross margin, so the order was cancelled. "
                "Send it again: the account is set back to isolated first"
            )
        elif waited:
            raise Refused(
                f"Delta does not hold a {names} for this kind of order, so it was cancelled. "
                f"Send it without, and set the {names} once it fills"
            )

    # --- changing and closing: always allowed ---------------------------------------------------------

    def _find(self, order: str) -> dict[str, Any]:
        self._begin()
        row = next((o for o in self.reading.orders if str(o["id"]) == order), None)
        if row is None:
            raise Refused("That order is no longer waiting")
        return row

    def _drop(self, row: dict[str, Any]) -> None:
        self._catch_up = 3
        self._did("cancel", order=row["id"])
        self._ask(self.client.drop, int(row["id"]), int(row["product_id"]))

    def cancel(self, order: str) -> None:
        with self._lock:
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
            row = self._find(order)
            role, terms = role_of(row), self._coin(f"DELTA:{row['product_symbol']}")
            inst, number = terms.inst, int(row["id"])
            way = 1 if row["side"] == "buy" else -1
            level = "limit_price" if not row.get("stop_order_type") else "stop_price"
            now = float(row[level])
            at = now if price is None else ManualBook._to_grid(price, inst)
            if role in (ENTRY, CLOSE):
                guards = {
                    name: None
                    if name in clear
                    else ManualBook._to_grid(new, inst)
                    if new is not None
                    else _number(row.get(field_))
                    for name, new, field_ in (
                        ("stop", stop, "bracket_stop_loss_price"),
                        ("target", target, "bracket_take_profit_price"),
                    )
                }
                ManualBook._check_guards(way, at, guards["stop"], guards["target"])
            if price is not None:
                fields = {level: priced(at, inst.tick)}
                if role == ENTRY:
                    self._check_open()  # a new price can fill at once; it is no new order
                    self._check_size(terms, way, int(row["unfilled_size"]), at, besides=number)
                    if level == "stop_price":
                        sign = 1 if way > 0 else -1
                        slack = 1 + sign * self.caps.stop_slack_bps / 1e4
                        edge = to_tick(at * slack, inst.tick, up=sign > 0)
                        fields["limit_price"] = priced(edge, inst.tick)
                self._did("move", order=number, **fields)
                self._ask(self.client.change, number, terms.product, **fields)
            if stop is not None or target is not None or clear:
                # Both are always named, so changing one cannot drop the other.
                self._did("guards", order=number, **guards)
                self._ask(
                    self.client.change_guards,
                    number,
                    terms.product,
                    bracket_stop_loss_price=_text(guards["stop"], inst.tick),
                    bracket_take_profit_price=_text(guards["target"], inst.tick),
                    bracket_stop_trigger_method="mark_price",
                )
            self.refresh()
            return order

    def protect(self, key: str, role: Literal["stop", "target"], price: float | None) -> None:
        """Set, move or remove the stop or target of an open position."""
        with self._lock:
            self._begin()
            terms, held = self._coin(key), self._held(key)
            if held is None:
                raise Refused("There is no position to protect")
            there = [
                o
                for o in self.reading.orders
                if o["product_symbol"] == held["product_symbol"] and role_of(o) == role
            ]
            if price is None:
                for row in there:
                    self._drop(row)
            else:
                at = ManualBook._to_grid(price, terms.inst)
                way = 1 if int(held["size"]) > 0 else -1
                side = -way if role == "stop" else way
                mark = self.reading.marks[held["product_symbol"]]
                if side * (at - mark) <= 0:
                    where = "above" if side > 0 else "below"
                    raise Refused(f"The {role} goes {where} the price now")
                text = priced(at, terms.inst.tick)
                self._did(role, key=key, price=text)
                if there:
                    self._ask(
                        self.client.change, int(there[0]["id"]), terms.product, stop_price=text
                    )
                else:
                    self._ask(self.client.guard, terms.product, role, text)
            self.refresh()

    def close(self, key: str) -> None:
        """Close a position at the market. Only ever reduces."""
        constitution.refuse_agents("live_account", "close a position")
        with self._lock:
            self._begin()
            held = self._held(key)
            if held is None:
                return
            size = int(held["size"])
            side = (Side.SELL if size > 0 else Side.BUY).value
            asked = Asked(key, side, abs(size), "market")
            self._submit(f"close-{secrets.token_hex(8)}", asked, self._coin(key), reduces=True)
            if self._held(key) is None:
                # A stop left behind would close the next position instead.
                for row in list(self.reading.orders):
                    if row["product_symbol"] == held["product_symbol"] and role_of(row) != ENTRY:
                        self._drop(row)
                self.refresh()

    def close_all(self) -> None:
        """Cancel what could still open, then close everything. One failure does not
        stop the rest, and is said at the end."""
        with self._lock:
            self._begin()
            failed: list[str] = []
            for row in list(self.reading.orders):
                if role_of(row) == ENTRY:
                    try:
                        self._drop(row)
                    except Refused as exc:
                        failed.append(str(exc))
            for p in list(self.reading.positions):
                try:
                    self.close(f"DELTA:{p['product_symbol']}")
                except Refused as exc:
                    failed.append(f"{p['product_symbol']}: {exc}")
            self.refresh()
            if failed:
                raise Refused(". ".join(failed))

    def closed(self) -> list[dict[str, Any]]:
        """Every closed trade, or closed part of one, that Delta still lists, newest
        first. Funding is not in it: Delta keeps that by payment, not by trade."""
        with self._history_lock:
            for row in self._ask(self.client.finished_before, set(self._history)):
                self._history[int(row["id"])] = row
            rows = sorted(self._history.values(), key=ended)
        out: list[dict[str, Any]] = []
        held: dict[str, tuple[int, float, float]] = {}  # contracts, fees to get in, since
        rate = self.config.usd_inr
        for row in rows:
            size = int(row["size"]) - int(row.get("unfilled_size") or 0)
            if not size or not self._ours(row):
                continue
            symbol = str(row["product_symbol"])
            had, paid, since = held.get(symbol, (0, 0.0, 0.0))
            told = closing({**row, "size": size})
            if told is None:
                fee = float(row.get("paid_commission") or 0)
                held[symbol] = (had + size, paid + fee, since if had else ended(row))
                continue
            share = min(1.0, told["quantity"] / had) if had else 0.0
            told["costs"] += paid * share
            left = max(0, had - told["quantity"])
            held[symbol] = (left, paid * (1 - share), since)
            inst = self.coin(symbol).inst
            money = {k: told[k] * rate for k in ("made", "costs", "margin")}
            out.append(
                {
                    **told,
                    **money,
                    "key": inst.key,
                    "opened": _iso(since) if had else None,
                    "closed": _iso(told["closed"]),
                    "product": CARRY,
                    "lot": inst.lot,
                    "tick": inst.tick,
                    "funding": None,
                    "net": money["made"] - money["costs"],
                }
            )
        return out[::-1]

    # --- what the page shows --------------------------------------------------------------------------------

    def view(self) -> dict[str, Any]:
        self.want()
        r, rate = self.reading, self.config.usd_inr
        missing = self.missing()
        return {
            "ok": True,
            "version": self.version,
            "positions": [self._position(p) for p in r.positions],
            "orders": [self._order(o) for o in r.orders],
            "done": [self._order(o) for o in r.done[:60]],
            "settled": self._settled(),
            "wallet": {
                "money": r.balance * rate,
                "margin": (r.balance - r.free) * rate,
                "free": r.free * rate,
            },
            "limits": asdict(self.limits),
            "stopped": bool(self.day.get("stopped")),
            "killed": self.oms.kill_switch.reason() if self.oms.kill_switch.is_tripped() else "",
            "notes": list(self.notes),
            "account": {
                "name": self.name,
                "on": self.on,
                "until": self._until.isoformat() if self._until and self.on else None,
                "missing": missing,
                "problem": self.problem,
                "read": bool(self.read_at),
                "unsure": len(self.oms.unresolved()),
            },
        }

    def _position(self, p: dict[str, Any]) -> dict[str, Any]:
        symbol = str(p["product_symbol"])
        inst = self.coin(symbol).inst
        return {
            "key": inst.key,
            "quantity": int(p["size"]),
            "average": float(p["entry_price"]),
            "product": CARRY,
            "worth": inst.multiplier * inst.rate,
            "lot": inst.lot,
            "tick": inst.tick,
            "mark": self.reading.marks[symbol],
            "margin": float(p.get("margin") or 0) * inst.rate,
            "liquidation": float(p.get("liquidation_price") or 0),
            "opened": _iso(moment(p["created_at"])) if p.get("created_at") else None,
            "funding": float(p.get("realized_funding") or 0) * inst.rate,
            "expired": False,
            "own": self.name == "demo",
        }

    def _order(self, o: dict[str, Any]) -> dict[str, Any]:
        inst = self.coin(str(o["product_symbol"])).inst
        size, left = int(o["size"]), int(o.get("unfilled_size") or 0)
        trigger = o.get("stop_order_type")
        market = o.get("order_type") == "market_order" or o.get("time_in_force") == "ioc"
        kind = "stop" if trigger else "now" if market else "limit"
        return {
            "id": str(o["id"]),
            "key": inst.key,
            "side": o["side"],
            "quantity": size,
            "filled": size - left,
            "average": float(o.get("average_fill_price") or 0),
            "kind": kind,
            "role": "liquidation" if trigger == "liquidation_order" else role_of(o),
            "product": CARRY,
            "price": float(o.get("stop_price" if trigger else "limit_price") or 0),
            "stop": _number(o.get("bracket_stop_loss_price")),
            "target": _number(o.get("bracket_take_profit_price")),
            "at": _iso(moment(o.get("created_at"))),
            "state": str(o["state"]),
            "reason": str(o.get("cancellation_reason") or "").replace("_", " "),
            "lot": inst.lot,
            "tick": inst.tick,
            "leverage": 1,
        }


def _dollars(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The dollar wallet, which margins every contract traded here."""
    named = [r for r in rows if r.get("asset_symbol") in ("USD", "USDT")]
    return max(named or rows, key=lambda r: float(r.get("balance") or 0), default={})


def _transfer(row: dict[str, Any]) -> bool:
    name = str(row.get("transaction_type"))
    return any(word in name for word in ("deposit", "withdraw", "conversion", "transfer"))


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, IST).isoformat()


def _number(value: Any) -> float | None:
    return float(value) if value not in (None, "") else None


def _text(price: float | None, tick: float) -> str | None:
    return None if price is None else priced(price, tick)
