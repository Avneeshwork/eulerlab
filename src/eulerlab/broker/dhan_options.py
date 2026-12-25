"""Options on a Dhan account: the broker the order manager talks to, and the margin
Dhan would ask for several legs together (ADR-282, research 311)."""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence
from typing import Any

from eulerlab.backtest.events import Order
from eulerlab.broker.dhan import DhanClient, DhanRefused
from eulerlab.costs.schedule import Side
from eulerlab.live import options
from eulerlab.oms.broker import BrokerOrderView, BrokerRejected, BrokerUnreachable

LIST_S = 0.8
"""One reading of the day's orders serves every leg asked about within this long."""
_STATUS = {
    "TRANSIT": "open",
    "PENDING": "open",
    "PART_TRADED": "partial",
    "TRADED": "complete",
    "CANCELLED": "cancelled",
    "EXPIRED": "cancelled",
    "REJECTED": "rejected",
}


def seen(row: dict[str, Any]) -> BrokerOrderView:
    """One of Dhan's orders in the order manager's words."""
    said = str(row.get("orderStatus") or "").upper()
    if said not in _STATUS:
        msg = f"Dhan gives an order a state we do not know: {said or 'none'}"
        raise BrokerUnreachable(msg)
    status, filled = _STATUS[said], int(row.get("filledQty") or 0)
    if status == "open" and filled:
        status = "partial"
    return BrokerOrderView(
        client_order_id=str(row.get("correlationId") or ""),
        broker_order_id=str(row.get("orderId") or ""),
        status=status,
        filled_quantity=filled,
        average_price=float(row.get("averageTradedPrice") or 0),
        reason=str(row.get("omsErrorDescription") or ""),
    )


def _contract(key: str) -> options.Contract:
    try:
        found = options.contract(key)
    except options.DhanError as exc:
        raise BrokerRejected(str(exc)) from exc
    if found is None or found.kind not in options.KINDS:
        msg = f"{key} is not on Dhan's list of options today"
        raise BrokerRejected(msg)
    return found


class DhanOptions:
    """`BrokerAdapter` for options carried overnight. Dhan lists today's orders only."""

    name = "dhan-options"
    order_book_is_daily = True

    def __init__(self, client: DhanClient) -> None:
        self.client = client
        self._lock = threading.Lock()
        self._listed: tuple[float, dict[str, dict[str, Any]]] = (float("-inf"), {})

    def place(self, order: Order, *, price: float | None = None) -> str:
        found = _contract(order.symbol)
        self._forget()
        try:
            return self.client.place(
                security_id=found.security_id,
                segment="NSE_FNO" if found.segment == "NSE_FNO" else "BSE_FNO",
                side="BUY" if order.side is Side.BUY else "SELL",
                quantity=order.quantity,
                product="MARGIN",
                kind="LIMIT",
                price=price or 0.0,
                own_id=order.client_order_id,
            )
        finally:
            self._forget()

    def _forget(self) -> None:
        with self._lock:
            self._listed = (float("-inf"), {})

    def _today(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            at, rows = self._listed
            if time.monotonic() - at > LIST_S:
                try:
                    rows = {str(o.get("correlationId") or ""): o for o in self.client.orders()}
                except BrokerRejected as exc:  # refused to say, which is not "no such order"
                    raise BrokerUnreachable(str(exc)) from exc
                self._listed = (time.monotonic(), rows)
            return rows

    def query(self, client_order_id: str) -> BrokerOrderView | None:
        row = self._today().get(client_order_id)
        return None if row is None else seen(row)

    def cancel(self, client_order_id: str) -> None:
        row = self._today().get(client_order_id)
        if row is not None and seen(row).status in ("open", "partial"):
            self.client.cancel(str(row["orderId"]))
            self._forget()

    def positions(self) -> dict[str, int]:
        """Every option held, by our name for it."""
        names = {
            (c.segment, c.security_id): key
            for key, c in options.contracts().items()
            if c.kind in options.KINDS
        }
        out: dict[str, int] = {}
        for row in self.client.positions():
            place = (str(row.get("exchangeSegment")), int(row.get("securityId") or 0))
            if place in names and int(row.get("netQty") or 0):
                out[names[place]] = out.get(names[place], 0) + int(row["netQty"])
        return out

    def open_orders(self) -> list[BrokerOrderView]:
        views = [seen(row) for row in self._today().values()]
        return [v for v in views if v.status in ("open", "partial")]


def margin(client: DhanClient, legs: Sequence[tuple[str, int, float]]) -> float:
    """Rupees Dhan would set aside for these legs together, given what is already held.
    A leg is its name, its units (below zero when sold), and its price."""
    rows = []
    for key, quantity, price in legs:
        found = _contract(key)
        rows.append(
            {
                "exchangeSegment": found.segment,
                "transactionType": "BUY" if quantity > 0 else "SELL",
                "quantity": abs(quantity),
                "productType": "MARGIN",
                "securityId": str(found.security_id),
                "price": price,
                "triggerPrice": 0,
            }
        )
    # Dhan's page writes the list's name in two ways; its own package sends this one.
    body = {"includePosition": True, "includeOrders": True, "scripList": rows}
    answer = client.call("POST", "/margincalculator/multi", body=body)
    told = answer.get("data", answer) if isinstance(answer, dict) else {}
    # The first is what a real account answered on 2026-12-26; its documents say the second.
    total = told.get("totalMargin", told.get("total_margin")) if isinstance(told, dict) else None
    if total in (None, ""):
        msg = "Dhan's margin answer has no total in it"
        raise DhanRefused("", msg)
    return float(total)
