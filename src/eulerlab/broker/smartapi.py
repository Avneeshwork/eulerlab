"""Angel One SmartAPI broker adapter and historical candle client.

The SDK client is injected so the order and candle paths can be exercised
without account credentials or network access. SmartAPI orders do not expose
an idempotency guarantee through the SDK; the adapter sends a deterministic
``ordertag`` and treats ambiguous sends as unreachable so callers reconcile
before retrying.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo

from eulerlab.backtest.events import Order
from eulerlab.costs.schedule import Side
from eulerlab.oms.broker import (
    BrokerError,
    BrokerOrderView,
    BrokerRejected,
    BrokerUnreachable,
    DuplicateOrder,
)

SMARTAPI_TAG_LENGTH = 20
"""SmartAPI ordertag length used for the deterministic client id marker."""

INTERVAL_MAX_DAYS: dict[str, int] = {
    "ONE_MINUTE": 30,
    "THREE_MINUTE": 60,
    "FIVE_MINUTE": 100,
    "TEN_MINUTE": 100,
    "FIFTEEN_MINUTE": 200,
    "THIRTY_MINUTE": 200,
    "ONE_HOUR": 400,
    "ONE_DAY": 2000,
}
BOOK_PAUSE = 1.05
"""Seconds between `orderBook` calls: Angel allows one a second (research 293)."""

_CASH_SERIES = ("-EQ", "-BE")
_INDIA = ZoneInfo("Asia/Kolkata")


def _local_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("SmartAPI candle datetimes must include a timezone")
    return value.astimezone(_INDIA)


class SmartAPIClient(Protocol):
    """Methods used from Angel One's ``SmartConnect`` client."""

    def placeOrderFullResponse(self, orderparams: dict[str, Any]) -> Any: ...
    def orderBook(self) -> Any: ...
    def position(self) -> Any: ...
    def cancelOrder(self, order_id: str, variety: str) -> Any: ...
    def getCandleData(self, historicDataParams: dict[str, str]) -> Any: ...


def _data(response: Any, operation: str) -> Any:
    """Unwrap a SmartAPI response, preserving failures for the caller."""
    if not isinstance(response, Mapping):
        raise BrokerUnreachable(f"{operation} returned an invalid response")
    if response.get("status") is not True:
        message = response.get("message") or response.get("errorcode") or "request failed"
        raise BrokerUnreachable(f"SmartAPI {operation}: {message}")
    return response.get("data")


def _order_tag(client_order_id: str) -> str:
    """Encode the full engine id into SmartAPI's bounded tag field."""
    return hashlib.sha256(client_order_id.encode("utf-8")).hexdigest()[:SMARTAPI_TAG_LENGTH]


def _tag(row: Mapping[str, Any]) -> str:
    return str(row.get("ordertag") or row.get("tag") or "")


def _view(row: Mapping[str, Any], client_order_id: str | None = None) -> BrokerOrderView:
    raw_status = str(row.get("orderstatus") or row.get("status") or "").upper()
    filled = int(row.get("filledshares") or row.get("filled_quantity") or 0)
    status = {
        "COMPLETE": "complete",
        "COMPLETED": "complete",
        "CANCELLED": "cancelled",
        "REJECTED": "rejected",
    }.get(raw_status, "partial" if filled else "open")
    return BrokerOrderView(
        client_order_id=client_order_id or _tag(row),
        broker_order_id=str(row.get("orderid") or row.get("order_id") or ""),
        status=status,
        filled_quantity=filled,
        average_price=float(row.get("averageprice") or row.get("average_price") or 0.0),
        reason=str(row.get("text") or row.get("statusmessage") or ""),
    )


class SmartAPIBroker:
    """``BrokerAdapter`` implementation backed by Angel One SmartAPI.

    ``symbol_tokens`` maps the engine's symbol names to Angel One symbol
    tokens. Futures and options need expiry-specific mappings, so they should
    be refreshed from the Angel One scrip master rather than guessed here.
    """

    name = "smartapi"
    order_book_is_daily = True
    """Angel's order book holds only today's orders, as Kite's does: an order of
    an earlier day that is missing from it was not shown to be unsent (T-4349)."""

    def __init__(
        self,
        client: SmartAPIClient,
        *,
        symbol_tokens: Mapping[str, str],
        exchange: str = "NSE",
        product_type: str = "INTRADAY",
        variety: str = "NORMAL",
        book_pause: float = BOOK_PAUSE,
    ) -> None:
        self._client = client
        self.symbol_tokens = {symbol: str(token) for symbol, token in symbol_tokens.items()}
        self.exchange = exchange.upper()
        self.product_type = product_type.upper()
        self.variety = variety.upper()
        self.book_pause = book_pause
        self.failures = 0
        """Reads refused or lost in a row. A dead login shows up here first."""
        self._book: list[Mapping[str, Any]] | None = None
        self._book_stale = True
        self._asked_at = float("-inf")

    # --- names ------------------------------------------------------------

    def _broker_symbol(self, symbol: str) -> str:
        """Angel names an NSE share by its series: `SBIN-EQ`, not `SBIN`."""
        if self.exchange == "NSE" and not symbol.endswith(_CASH_SERIES):
            return f"{symbol}-EQ"
        return symbol

    # --- sending ----------------------------------------------------------

    def place(self, order: Order, *, price: float | None = None) -> str:
        """Send a limit order for the day. Returns Angel's order id.

        No price, no order: Angel refuses market orders from an algo (ADR-238).
        """
        if price is None or price <= 0:
            raise BrokerRejected("not sent: a live order needs a limit price (ADR-238)")
        return self._send(order, {"ordertype": "LIMIT", "price": f"{price:.2f}"})

    def place_stop(self, order: Order, *, trigger: float, price: float) -> str:
        """Rest a stop-limit at the exchange until the market trades at `trigger`."""
        if trigger <= 0 or price <= 0:
            raise BrokerRejected("not sent: a stop needs a trigger and a limit price")
        return self._send(
            order,
            {
                "variety": "STOPLOSS",
                "ordertype": "STOPLOSS_LIMIT",
                "price": f"{price:.2f}",
                "triggerprice": f"{trigger:.2f}",
            },
        )

    def _send(self, order: Order, terms: Mapping[str, str]) -> str:
        token = self.symbol_tokens.get(order.symbol)
        if not token:
            raise BrokerRejected(f"no SmartAPI symbol token configured for {order.symbol}")
        tag = _order_tag(order.client_order_id)
        # Angel accepts a second order with the same tag, so the duplicate is
        # looked for here: in the last book read, or a fresh one when this
        # process has read none yet (which is the restart case).
        try:
            book = self._book if self._book is not None else self._orders("duplicate check")
        except BrokerUnreachable as exc:
            raise BrokerRejected(f"not sent: could not check for a duplicate first: {exc}") from exc
        for row in book:
            if _tag(row) == tag and _view(row).status != "rejected":
                raise DuplicateOrder(f"tag {tag} is already at Angel as {row.get('orderid')}")
        params: dict[str, Any] = {
            "variety": self.variety,
            "tradingsymbol": self._broker_symbol(order.symbol),
            "symboltoken": token,
            "transactiontype": "BUY" if order.side is Side.BUY else "SELL",
            "exchange": self.exchange,
            "producttype": self.product_type,
            "duration": "DAY",
            "squareoff": "0",
            "stoploss": "0",
            "quantity": str(int(abs(order.quantity))),
            "ordertag": tag,
            **terms,
        }
        self._book_stale = True  # whatever happens next, the last book is out of date
        try:
            response = self._client.placeOrderFullResponse(params)
        except (ValueError, KeyError, TypeError) as exc:
            raise BrokerRejected(f"malformed SmartAPI order: {exc}") from exc
        except Exception as exc:
            raise BrokerUnreachable(
                f"ambiguous SmartAPI send: {type(exc).__name__}: {exc}"
            ) from exc

        # Some SDK versions return the order id directly; FullResponse returns
        # the status/data envelope. Empty or malformed success is ambiguous.
        if isinstance(response, str) and response:
            return response
        if isinstance(response, Mapping):
            if response.get("status") is False:
                message = response.get("message") or response.get("errorcode") or "rejected"
                raise BrokerRejected(f"SmartAPI order: {message}")
            data = response.get("data")
            if isinstance(data, Mapping):
                order_id = data.get("orderid")
                if order_id:
                    return str(order_id)
        raise BrokerUnreachable("SmartAPI returned no order id")

    # --- reading ----------------------------------------------------------

    def _rows(self, call: Callable[[], Any], operation: str) -> list[Mapping[str, Any]]:
        try:
            rows = _data(call(), operation) or []
            if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
                raise BrokerUnreachable(f"SmartAPI {operation} returned invalid data")
        except BrokerError:
            self.failures += 1
            raise
        except Exception as exc:
            self.failures += 1
            raise BrokerUnreachable(f"{operation} failed: {exc}") from exc
        self.failures = 0
        return [row for row in rows if isinstance(row, Mapping)]

    def _orders(self, operation: str) -> list[Mapping[str, Any]]:
        """Today's order book, read at most once per `book_pause` seconds.

        A book read since the last send or cancel is reused inside the pause,
        so following ten orders costs one call. One read before it never is.
        """
        wait = self.book_pause - (time.monotonic() - self._asked_at)
        if wait > 0:
            if self._book is not None and not self._book_stale:
                return self._book
            time.sleep(wait)
        self._asked_at = time.monotonic()
        self._book = self._rows(self._client.orderBook, operation)
        self._book_stale = False
        return self._book

    def _find(self, client_order_id: str, operation: str) -> Mapping[str, Any] | None:
        wanted = _order_tag(client_order_id)
        return next((row for row in self._orders(operation) if _tag(row) == wanted), None)

    def query(self, client_order_id: str) -> BrokerOrderView | None:
        row = self._find(client_order_id, "order lookup")
        return None if row is None else _view(row, client_order_id)

    def cancel(self, client_order_id: str) -> None:
        row = self._find(client_order_id, "order lookup")
        if row is None:
            return
        view = _view(row, client_order_id)
        if not view.broker_order_id or view.status not in ("open", "partial"):
            return
        # A stop is cancelled under its own variety, which the book states.
        variety = str(row.get("variety") or self.variety)
        self._book_stale = True
        try:
            _data(self._client.cancelOrder(view.broker_order_id, variety), "cancel")
        except BrokerError:
            raise
        except Exception as exc:
            raise BrokerUnreachable(f"cancel failed: {exc}") from exc

    def positions(self) -> dict[str, int]:
        """Net quantity by engine symbol, in this adapter's product type only: an
        intraday order cannot close shares the account holds for delivery."""
        result: dict[str, int] = {}
        for row in self._rows(self._client.position, "positions"):
            product = str(row.get("producttype") or self.product_type).upper()
            if product != self.product_type:
                continue
            symbol = str(row.get("tradingsymbol") or "")
            if self.exchange == "NSE" and symbol.endswith(_CASH_SERIES):
                symbol = symbol[:-3]
            quantity = int(row.get("netqty") or row.get("quantity") or 0)
            if symbol and quantity:
                result[symbol] = result.get(symbol, 0) + quantity
        return {s: q for s, q in result.items() if q}

    def open_orders(self) -> list[BrokerOrderView]:
        views = [_view(row) for row in self._orders("open orders")]
        return [view for view in views if view.status in ("open", "partial")]

    def candles(
        self,
        *,
        symbol_token: str,
        start: datetime,
        end: datetime,
        interval: str = "ONE_MINUTE",
        exchange: str | None = None,
    ) -> list[list[Any]]:
        """Fetch one bounded candle range; use ``candle_windows`` to backfill.

        Returned rows are ``[timestamp, open, high, low, close, volume]`` as
        supplied by SmartAPI. Minute requests are also subject to SmartAPI's
        8,000-record cap, so callers may need shorter windows than 30 days.
        """
        normalized = interval.upper()
        if normalized not in INTERVAL_MAX_DAYS:
            raise ValueError(f"unsupported SmartAPI candle interval: {interval}")
        if end < start:
            raise ValueError("candle end must not be before start")
        if end - start > timedelta(days=INTERVAL_MAX_DAYS[normalized]):
            raise ValueError(
                f"{normalized} requests are limited to {INTERVAL_MAX_DAYS[normalized]} days"
            )
        params = {
            "exchange": (exchange or self.exchange).upper(),
            "symboltoken": str(symbol_token),
            "interval": normalized,
            "fromdate": _local_datetime(start).strftime("%Y-%m-%d %H:%M"),
            "todate": _local_datetime(end).strftime("%Y-%m-%d %H:%M"),
        }
        try:
            rows = _data(self._client.getCandleData(params), "historical candles")
        except BrokerError:
            raise
        except Exception as exc:
            raise BrokerUnreachable(f"historical candle request failed: {exc}") from exc
        if rows is None:
            return []
        if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
            raise BrokerUnreachable("SmartAPI candle response returned invalid data")
        return [list(row) for row in rows if isinstance(row, Sequence)]


def candle_windows(
    start: datetime, end: datetime, interval: str = "ONE_MINUTE"
) -> list[tuple[datetime, datetime]]:
    """Split a long history range into SmartAPI's documented maximum windows."""
    normalized = interval.upper()
    if normalized not in INTERVAL_MAX_DAYS:
        raise ValueError(f"unsupported SmartAPI candle interval: {interval}")
    if end < start:
        raise ValueError("candle end must not be before start")
    start = _local_datetime(start)
    end = _local_datetime(end)
    maximum = timedelta(days=INTERVAL_MAX_DAYS[normalized])
    step = {
        "ONE_MINUTE": timedelta(minutes=1),
        "THREE_MINUTE": timedelta(minutes=3),
        "FIVE_MINUTE": timedelta(minutes=5),
        "TEN_MINUTE": timedelta(minutes=10),
        "FIFTEEN_MINUTE": timedelta(minutes=15),
        "THIRTY_MINUTE": timedelta(minutes=30),
        "ONE_HOUR": timedelta(hours=1),
        "ONE_DAY": timedelta(days=1),
    }[normalized]
    windows: list[tuple[datetime, datetime]] = []
    cursor = start
    while cursor < end:
        stop = min(cursor + maximum, end)
        windows.append((cursor, stop))
        cursor = stop + step
    if not windows:
        windows.append((start, end))
    return windows
