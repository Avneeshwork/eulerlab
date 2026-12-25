"""A paper exchange that fills orders from live prices.

It is a broker adapter like any other: the order manager sends to it, and it
alone decides what fills. The rules never fill better than a real order could:

- An order that meets the other side on arrival takes the bids or offers shown,
  best first, up to its limit. What is left rests.
- A resting order fills at its own price, and only once the market is past it:
  the other side reaches it, or a trade prints **beyond** it. A trade exactly at
  the price is not a fill, because we cannot know our place in the queue.
- A stop wakes on a new trade at or beyond its trigger, then takes what is shown
  like any arriving limit. A price that jumps over it fills at the worse price.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from eulerlab.backtest.events import Order
from eulerlab.costs.schedule import Side
from eulerlab.live.ticks import Tick
from eulerlab.oms.broker import BrokerRejected, DuplicateOrder
from eulerlab.oms.paper_broker import PaperBroker

WORKING = frozenset({"open", "partial"})


class PaperExchange(PaperBroker):
    """`PaperBroker` with resting orders. `quote` gives a price fresh enough to
    trade on, or None."""

    def __init__(self, path: Path, quote: Callable[[str], Tick | None]) -> None:
        super().__init__(path)
        self.quote = quote
        self._volume: dict[str, float] = {}

    def place(self, order: Order, *, price: float | None = None) -> str:
        return self._accept(order, price, None)

    def place_stop(self, order: Order, *, trigger: float, price: float) -> str:
        return self._accept(order, price, trigger)

    def _accept(self, order: Order, limit: float | None, trigger: float | None) -> str:
        orders: dict[str, Any] = self._state["orders"]
        if order.client_order_id in orders:
            raise DuplicateOrder(order.client_order_id)
        if limit is None or limit <= 0 or order.quantity <= 0:
            msg = "an order needs a price and a quantity"
            raise BrokerRejected(msg)
        number = f"PAPER-{self._state['next_id']:06d}"
        self._state["next_id"] = int(self._state["next_id"]) + 1
        record = {
            "client_order_id": order.client_order_id,
            "broker_order_id": number,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "status": "open",
            "filled_quantity": 0,
            "average_price": 0.0,
            "reason": "",
            "limit": limit,
            "trigger": trigger,
            "arriving": True,
        }
        orders[order.client_order_id] = record
        tick = self.quote(order.symbol)
        if tick is not None:
            self._work(record, tick, traded=False)
        self._persist()
        return number

    def working(self) -> set[str]:
        """Symbols with an order that could still fill."""
        return {r["symbol"] for r in self._state["orders"].values() if r["status"] in WORKING}

    def match(self, tick: Tick) -> list[str]:
        """Try every working order in this symbol. Returns the ones that changed."""
        traded = self._traded(tick)
        changed = [
            coid
            for coid, record in self._state["orders"].items()
            if record["symbol"] == tick.key
            and record["status"] in WORKING
            and self._work(record, tick, traded=traded)
        ]
        if changed:
            self._persist()
        return changed

    def _traded(self, tick: Tick) -> bool:
        """Whether this update carries a trade we have not seen. Most only move
        the bids and offers and repeat the last price."""
        if tick.day_volume is None:
            return tick.quantity > 0
        before = self._volume.get(tick.key)
        self._volume[tick.key] = tick.day_volume
        return before is not None and tick.day_volume > before

    def _work(self, record: dict[str, Any], tick: Tick, *, traded: bool) -> bool:
        buy = record["side"] == Side.BUY.value
        sign = 1 if buy else -1  # for a sell, every comparison is mirrored
        trigger = record["trigger"]
        if trigger is not None:
            if not traded or sign * (tick.price - trigger) < 0:
                return False
            record["trigger"] = None
        limit = float(record["limit"])
        shown = [
            (price, int(size))
            for price, size in (tick.asks if buy else tick.bids)
            if price > 0 and size >= 1 and sign * (limit - price) >= 0
        ]
        if record["arriving"]:
            if not (tick.asks if buy else tick.bids):
                return trigger is not None
            record["arriving"] = False
            for price, size in shown:
                self._fill(record, min(size, self._left(record)), price)
            return True
        # ASSUMPTION: A-229 — touched is not filled.
        if shown or (traded and sign * (limit - tick.price) > 0):
            self._fill(record, self._left(record), limit)
            return True
        return trigger is not None

    @staticmethod
    def _left(record: dict[str, Any]) -> int:
        return int(record["quantity"]) - int(record["filled_quantity"])

    def _fill(self, record: dict[str, Any], quantity: int, price: float) -> None:
        if quantity <= 0:
            return
        had = int(record["filled_quantity"])
        record["average_price"] = (record["average_price"] * had + price * quantity) / (
            had + quantity
        )
        record["filled_quantity"] = had + quantity
        record["status"] = "partial" if self._left(record) else "complete"

    def awake(self, client_order_id: str) -> bool:
        """Whether a stop has been triggered (true for any order without one)."""
        record = self._state["orders"].get(client_order_id)
        return bool(record) and record["trigger"] is None
