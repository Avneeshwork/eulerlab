"""The live book's desk: quotes in, orders out, all through the order manager (ADR-239).

    AngelReader   log in, quotes, tick sizes, funds. Cannot send.
    LiveDesk      orders through `oms.OMS`, with its journal, over any broker adapter
    AngelDesk     the two together, on Angel One

`live_money.py` decides what to trade; this file is how it reaches the broker.
An order is written to the journal before it is sent, so a crash can neither
lose one nor send it twice, and on every start the broker is asked about each
order that was still open (`OMS.recover`).

**One writer.** The journal takes one writing process. `book_lock` is held by
whoever owns the book: the trader (`deploy/live_trader.py`) for as long as it
runs, or the Kill button when no trader does. Build an `AngelDesk` only under it.
"""

from __future__ import annotations

import fcntl
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any

from eulerlab import constitution
from eulerlab.backtest.events import Order
from eulerlab.costs.schedule import Side
from eulerlab.oms.broker import BrokerOrderView
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.oms.oms import OMS
from eulerlab.oms.states import Event, OrderState, is_terminal

BOOK_LAG = 20.0
# ASSUMPTION: A-219 — an order Angel accepted is in its order book within 20 s of the
# send. An unanswered send that is still missing after that is taken as never sent.
_RESTED = (Event.ACK, Event.PARTIAL_FILL, Event.FILL, Event.QUERY_FOUND_FILLED)
_REFUSED = (Event.REJECT, Event.QUERY_FOUND_REJECTED)


@contextmanager
def book_lock(root: Path) -> Iterator[bool]:
    """Own the live book, or learn that another process does (yields False)."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / "trader.lock").open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


class LiveDesk:
    """Orders for one book. Every one goes through the OMS and its journal."""

    def __init__(self, oms: OMS, book_id: str) -> None:
        self.oms = oms
        self.book_id = book_id
        self.recovery = oms.recover()

    def send(
        self,
        coid: str,
        session: date,
        symbol: str,
        buy: bool,
        quantity: int,
        *,
        price: float,
        trigger: float | None = None,
        reduces: bool = False,
    ) -> dict[str, Any]:
        """`reduces=True` only for exits and stops: closing is what a tripped
        switch wants done. Raises when the switch or the rate limit stops it."""
        constitution.refuse_agents("live_account", "send a live order")
        order = Order(
            client_order_id=coid,
            strategy_id=self.book_id,
            signal_day=session,
            symbol=symbol,
            side=Side.BUY if buy else Side.SELL,
            quantity=quantity,
        )
        self._ready(symbol)
        self.oms.submit(order, price=price, trigger=trigger, reduces=reduces, confirm=False)
        sent = self.oms.history(coid)[1]  # 0 is the intent, 1 is what the send did
        return {
            "event": sent.event.value,
            "broker_order_id": sent.detail.get("broker_order_id", ""),
            "detail": sent.detail.get("detail", "") or sent.detail.get("reason", ""),
        }

    def order(self, coid: str) -> dict[str, Any] | None:
        """The broker's account of one order, journaled. None: no answer, or no trace."""
        return _as_dict(self.oms.poll(coid))

    def cancel(self, coid: str) -> dict[str, Any] | None:
        return _as_dict(self.oms.cancel(coid))

    def state(self, coid: str) -> OrderState | None:
        return self.oms.state(coid)

    def working(self, coid: str) -> bool:
        """At the broker, or possibly so: it can still fill."""
        state = self.oms.state(coid)
        return state is not None and not is_terminal(state)

    def fills(self, session: date) -> dict[str, dict[str, float]]:
        """Shares and rupees bought and sold today, by symbol, from the journal."""
        out: dict[str, dict[str, float]] = {}
        for e in self.oms.executions():
            if e.day != session:
                continue
            row = out.setdefault(e.symbol, {"bought": 0, "sold": 0, "paid": 0.0, "received": 0.0})
            buy = e.side is Side.BUY
            row["bought" if buy else "sold"] += e.quantity
            row["paid" if buy else "received"] += e.quantity * e.price
        return out

    def net(self, session: date) -> dict[str, int]:
        """What this book holds by its own fills."""
        net = {s: int(r["bought"] - r["sold"]) for s, r in self.fills(session).items()}
        return {s: q for s, q in net.items() if q}

    def activity(self, session: date) -> dict[str, int]:
        """Today's counts for the kill switch's limits, from the journal."""
        mine: dict[str, OrderState] = {}
        refused = 0
        for entry in self.oms.journal.read():
            coid = entry.client_order_id
            if entry.event is Event.CREATED:
                if entry.detail.get("signal_day") != session.isoformat():
                    continue
            elif coid not in mine:
                continue
            mine[coid] = entry.state
            if entry.event in _REFUSED:
                refused += 1
            elif entry.event in _RESTED:
                refused = 0
        return {
            "orders_today": len(mine),
            "consecutive_rejections": refused,
            "unresolved_orders": sum(1 for s in mine.values() if s is OrderState.UNKNOWN),
        }

    def positions(self) -> dict[str, int]:
        return dict(self.oms.adapter.positions())

    # What a concrete desk supplies.

    def quotes(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        raise NotImplementedError

    def ticks(self, symbols: Sequence[str]) -> dict[str, float]:
        raise NotImplementedError

    def prepare(self, symbols: Sequence[str]) -> None:
        """Look up tokens and tick sizes before 09:20, so the entry waits on neither."""

    def _ready(self, symbol: str) -> None:
        """Last chance to look up what the adapter needs to send `symbol`."""

    @property
    def healthy(self) -> bool:
        return True


def _as_dict(view: BrokerOrderView | None) -> dict[str, Any] | None:
    if view is None:
        return None
    return {
        "status": view.status,
        "filled": view.filled_quantity,
        "average_price": view.average_price,
        "reason": view.reason,
    }


class AngelReader:
    """A logged-in Angel One session that can only read."""

    def __init__(self) -> None:
        from eulerlab.broker import angel_check

        constitution.refuse_agents("live_account", "log in to the live broker account")
        self.client, _ = angel_check.login()

    def quotes(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        from eulerlab.broker import angel_check

        return angel_check.quotes(symbols, self.client)

    def ticks(self, symbols: Sequence[str]) -> dict[str, float]:
        from eulerlab.broker import angel_check

        return angel_check.ticks_for(symbols)

    def funds(self) -> float | None:
        reply = self.client.rmsLimit()
        cash: Any = ((reply or {}).get("data") or {}).get("availablecash")
        try:
            return float(cash)
        except (TypeError, ValueError):
            return None


class AngelDesk(AngelReader, LiveDesk):
    """Angel One, intraday product (MIS), the live governor and the live journal."""

    def __init__(self, book_id: str, journal: Path, switch: KillSwitch) -> None:
        from eulerlab.broker.smartapi import SmartAPIBroker
        from eulerlab.oms import ems
        from eulerlab.oms.journal import Journal

        AngelReader.__init__(self)
        self._broker = SmartAPIBroker(self.client, symbol_tokens={}, product_type="INTRADAY")
        oms = OMS(
            self._broker,
            journal=Journal(journal),
            governor=ems.live_governor(),
            kill_switch=switch,
            absent_after=BOOK_LAG,
        )
        LiveDesk.__init__(self, oms, book_id)

    def _tokens(self, symbols: Sequence[str]) -> None:
        from eulerlab.broker import angel_check

        missing = [s for s in symbols if s not in self._broker.symbol_tokens]
        if missing:
            found: Mapping[str, str] = angel_check.tokens_for(self.client, missing)
            self._broker.symbol_tokens.update(found)

    def prepare(self, symbols: Sequence[str]) -> None:
        self.ticks(symbols)
        self._tokens(symbols)

    def _ready(self, symbol: str) -> None:
        self._tokens([symbol])

    @property
    def healthy(self) -> bool:
        """False after three refused reads in a row: the login is probably dead."""
        return self._broker.failures < 3
