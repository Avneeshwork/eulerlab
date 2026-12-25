"""Shares and funds at Dhan, Zerodha and Angel One, said in one way (ADR-281).

A `Port` is one broker: it asks and sends in that broker's own words and answers
in ours. `ShareBroker` puts any of them behind the order manager's `BrokerAdapter`.

Every port keeps the order manager's rule: `BrokerRejected` only when the broker
said no, `BrokerUnreachable` for everything that leaves the outcome unknown.
Only limit orders and stops with a limit are sent (ADR-238), for the day.

What the three answer for a real account has not been seen yet: the field names
are from their documents and libraries (S-086, research 310).
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, Protocol

from eulerlab.backtest.events import Order
from eulerlab.broker import kite_session
from eulerlab.broker.dhan import DhanClient
from eulerlab.broker.dhan import Product as DhanProduct
from eulerlab.costs.model import Brokerage
from eulerlab.live import options
from eulerlab.live.feeds import AngelSession, FeedError
from eulerlab.live.ticks import IST
from eulerlab.oms.broker import (
    BrokerError,
    BrokerOrderView,
    BrokerRejected,
    BrokerUnreachable,
    DuplicateOrder,
)

Name = Literal["dhan", "zerodha", "angel"]
INTRADAY, DELIVERY = "intraday", "delivery"
WAITING, DONE, CANCELLED, REJECTED = "waiting", "complete", "cancelled", "rejected"
FRESH_S = 1.0
"""An order list this young answers for every order in it."""


@dataclass(frozen=True)
class ShareOrder:
    """One of today's orders, whoever sent it."""

    id: str
    tag: str
    """Our own number, or whatever another program put there."""
    symbol: str
    side: str
    quantity: int
    filled: int
    average: float
    product: str
    """`intraday`, `delivery`, or the broker's own word for something else."""
    price: float
    trigger: float
    """0 for an order that is not a stop."""
    state: str
    reason: str = ""
    at: str = ""
    """Indian time, ISO. Empty when the broker did not say."""
    variety: str = ""

    @property
    def left(self) -> int:
        return self.quantity - self.filled


@dataclass(frozen=True)
class Held:
    symbol: str
    product: str
    quantity: int
    """Below zero when sold first."""
    average: float
    last: float = 0.0
    """The broker's last price, when it gives one."""
    net: int = 0
    """The part bought less sold today, as the broker's positions have it."""


@dataclass(frozen=True)
class Money:
    free: float
    used: float


@dataclass(frozen=True)
class Terms:
    symbol: str
    side: str
    quantity: int
    product: str
    price: float
    trigger: float | None = None


class Port(Protocol):
    name: Name
    who: str
    fees: Brokerage
    dp: float
    """Rupees with GST for each delivery sale."""

    def missing(self) -> list[str]:
        """What stops this account from being read, in words."""
        ...

    def orders(self) -> list[ShareOrder]: ...
    def held(self) -> list[Held]: ...
    def money(self) -> Money: ...
    def margin(self, terms: Terms) -> float:
        """What the broker itself would set aside for this order."""
        ...

    def send(self, tag: str, terms: Terms) -> str: ...
    def change(self, row: ShareOrder, *, quantity: int, price: float, trigger: float) -> None:
        """Only for an order with nothing filled: the brokers differ on what the
        quantity means after that."""
        ...

    def drop(self, row: ShareOrder) -> None: ...


# --- helpers ----------------------------------------------------------------------------


def _number(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _when(value: Any) -> str:
    """The brokers write Indian time without saying so."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or IST).isoformat()
    for form in ("%Y-%m-%d %H:%M:%S", "%d-%b-%Y %H:%M:%S"):
        with contextlib.suppress(TypeError, ValueError):
            return datetime.strptime(str(value), form).replace(tzinfo=IST).isoformat()
    return ""


def _delivery(
    holdings: Mapping[str, tuple[int, float, float]], today: Mapping[str, tuple[int, float, float]]
) -> list[Held]:
    """Shares carried into the day and today's net, by symbol: (quantity, average, last)."""
    out = []
    for symbol in sorted({*holdings, *today}):
        had, paid, last = holdings.get(symbol, (0, 0.0, 0.0))
        net, average, now = today.get(symbol, (0, 0.0, 0.0))
        total = max(0, had + net)
        if not total:
            continue
        if net > 0:
            paid = (paid * had + average * net) / (had + net)
        out.append(Held(symbol, DELIVERY, total, paid, now or last, net))
    return out


def _ours(product: Any, names: Mapping[str, str]) -> str:
    word = str(product or "").upper()
    return next((ours for ours, theirs in names.items() if theirs == word), word or "unknown")


def _state(status: Any, words: Mapping[str, str]) -> str:
    """A word nobody has seen before means it is still waiting, never that it is done."""
    return words.get(str(status or "").upper(), WAITING)


# --- Dhan ---------------------------------------------------------------------------------


class DhanPort:
    name: Name = "dhan"
    who = "Dhan"
    fees = Brokerage()
    dp = 14.75
    names: Mapping[str, DhanProduct] = {INTRADAY: "INTRADAY", DELIVERY: "CNC"}
    states: Mapping[str, str] = {
        "TRADED": DONE,
        "CANCELLED": CANCELLED,
        "EXPIRED": CANCELLED,
        "REJECTED": REJECTED,
    }

    def __init__(self, client: DhanClient | None = None) -> None:
        self.client = client or DhanClient()

    def missing(self) -> list[str]:
        try:
            options.token()
        except options.DhanError as exc:
            return [str(exc)]
        return []

    def orders(self) -> list[ShareOrder]:
        return [
            ShareOrder(
                id=str(o.get("orderId") or ""),
                tag=str(o.get("correlationId") or ""),
                symbol=str(o.get("tradingSymbol") or ""),
                side=str(o.get("transactionType") or "").lower(),
                quantity=int(_number(o.get("quantity"))),
                filled=int(_number(o.get("filledQty"))),
                average=_number(o.get("averageTradedPrice")),
                product=_ours(o.get("productType"), self.names),
                price=_number(o.get("price")),
                trigger=_number(o.get("triggerPrice"))
                if str(o.get("orderType")).startswith("STOP_LOSS")
                else 0.0,
                state=_state(o.get("orderStatus"), self.states),
                reason=str(o.get("omsErrorDescription") or ""),
                at=_when(o.get("updateTime") or o.get("createTime")),
            )
            for o in self.client.orders()
            if o.get("exchangeSegment") == "NSE_EQ"
        ]

    def held(self) -> list[Held]:
        today: dict[str, tuple[int, float, float]] = {}
        out: list[Held] = []
        for p in self.client.positions():
            symbol, net = str(p.get("tradingSymbol") or ""), int(_number(p.get("netQty")))
            product = _ours(p.get("productType"), self.names)
            if not net or product not in self.names or p.get("exchangeSegment") != "NSE_EQ":
                continue
            average = _number(p.get("buyAvg" if net > 0 else "sellAvg"))
            # Dhan gives no last price, but what the position has made so far.
            last = average + _number(p.get("unrealizedProfit")) / net
            if product == INTRADAY:
                out.append(Held(symbol, INTRADAY, net, average, last, net))
            else:
                today[symbol] = (net, average, last)
        # ASSUMPTION: A-245 — `totalQty` is what was carried in, and a sale today
        # shows only in the positions.
        carried = {
            str(h.get("tradingSymbol") or ""): (
                int(_number(h.get("totalQty"))),
                _number(h.get("avgCostPrice")),
                _number(h.get("lastTradedPrice")),
            )
            for h in self.client.holdings()
        }
        return out + _delivery(carried, today)

    def money(self) -> Money:
        told = self.client.funds()
        # Dhan spells it this way. The right spelling is read too, for the day they fix it.
        free = told.get("availabelBalance", told.get("availableBalance"))
        if free is None:
            msg = "Dhan's answer has no balance in it"
            raise BrokerUnreachable(msg)
        return Money(_number(free), _number(told.get("utilizedAmount")))

    def _security(self, symbol: str) -> int:
        try:
            listed = options.contract(f"NSE:{symbol}")
        except options.DhanError as exc:
            raise BrokerRejected(str(exc)) from exc
        if listed is None:
            msg = f"{symbol} is not on Dhan's list today"
            raise BrokerRejected(msg)
        return listed.security_id

    def margin(self, terms: Terms) -> float:
        body = {
            "exchangeSegment": "NSE_EQ",
            "transactionType": terms.side.upper(),
            "quantity": terms.quantity,
            "productType": self.names[terms.product],
            "securityId": str(self._security(terms.symbol)),
            "price": terms.price,
            "triggerPrice": terms.trigger or 0,
        }
        return _number(self.client.call("POST", "/margincalculator", body=body).get("totalMargin"))

    def send(self, tag: str, terms: Terms) -> str:
        return self.client.place(
            security_id=self._security(terms.symbol),
            segment="NSE_EQ",
            side="BUY" if terms.side == "buy" else "SELL",
            quantity=terms.quantity,
            product=self.names[terms.product],
            kind="STOP_LOSS" if terms.trigger else "LIMIT",
            price=terms.price,
            trigger=terms.trigger,
            own_id=tag,
        )

    def change(self, row: ShareOrder, *, quantity: int, price: float, trigger: float) -> None:
        self.client.modify(
            row.id,
            quantity=quantity,
            kind="STOP_LOSS" if trigger else "LIMIT",
            price=price,
            trigger=trigger or None,
        )

    def drop(self, row: ShareOrder) -> None:
        self.client.cancel(row.id)


# --- Zerodha --------------------------------------------------------------------------------


KITE_LOGIN = "Zerodha's login for today: Broker logins page, Log in to Kite"
_KITE_NO = ("Token", "Input", "Margin", "Permission", "Holding", "User")
"""Kinds of answer that say no. Any other kind may have come after it acted."""


def _kite() -> Any:
    from kiteconnect import KiteConnect

    from eulerlab import quotes

    session = kite_session.load()
    if session is None or not kite_session.is_fresh(session):
        msg = f"Still needed: {KITE_LOGIN}"
        raise BrokerRejected(msg)
    return KiteConnect(
        api_key=quotes._env("ZERODHA_API_KEY"), access_token=session.access_token, timeout=10
    )


class KitePort:
    name: Name = "zerodha"
    who = "Zerodha"
    fees = Brokerage()
    dp = 15.34
    names: Mapping[str, str] = {INTRADAY: "MIS", DELIVERY: "CNC"}
    states: Mapping[str, str] = {
        "COMPLETE": DONE,
        "CANCELLED": CANCELLED,
        "CANCELLED AMO": CANCELLED,
        "REJECTED": REJECTED,
    }

    def __init__(self, client: Callable[[], Any] = _kite) -> None:
        self._client = client
        """Made anew for each request, so a new login is used at once."""

    def missing(self) -> list[str]:
        from eulerlab import quotes

        out = [] if quotes._env("ZERODHA_API_KEY") else ["ZERODHA_API_KEY in .env"]
        return out if kite_session.is_fresh(kite_session.load()) else [*out, KITE_LOGIN]

    def _ask(self, what: str, *args: Any, **kwargs: Any) -> Any:
        client = self._client()
        try:
            return getattr(client, what)(*args, **kwargs)
        except Exception as exc:  # the library and the network raise many kinds
            kind = type(exc).__name__.removesuffix("Exception")
            code = int(getattr(exc, "code", 0) or 0)
            if kind == "Token":
                raise BrokerRejected(f"Still needed: {KITE_LOGIN}") from exc
            if kind == "Holding" or code == 428:
                msg = (
                    "Zerodha needs your approval to sell shares you hold. Approve it in Kite "
                    f"for today, or set up DDPI once. ({exc})"
                )
                raise BrokerRejected(msg) from exc
            if kind in _KITE_NO or (kind == "Order" and 400 <= code < 500):
                raise BrokerRejected(f"Zerodha refused it: {exc}") from exc
            raise BrokerUnreachable(f"Zerodha did not answer: {type(exc).__name__}") from exc

    def orders(self) -> list[ShareOrder]:
        return [
            ShareOrder(
                id=str(o.get("order_id") or ""),
                tag=str(o.get("tag") or ""),
                symbol=str(o.get("tradingsymbol") or ""),
                side=str(o.get("transaction_type") or "").lower(),
                quantity=int(_number(o.get("quantity"))),
                filled=int(_number(o.get("filled_quantity"))),
                average=_number(o.get("average_price")),
                product=_ours(o.get("product"), self.names),
                price=_number(o.get("price")),
                trigger=_number(o.get("trigger_price"))
                if str(o.get("order_type")).startswith("SL")
                else 0.0,
                state=_state(o.get("status"), self.states),
                reason=str(o.get("status_message") or ""),
                at=_when(o.get("exchange_update_timestamp") or o.get("order_timestamp")),
                variety=str(o.get("variety") or "regular"),
            )
            for o in self._ask("orders") or []
            if o.get("exchange") == "NSE"
        ]

    def held(self) -> list[Held]:
        today: dict[str, tuple[int, float, float]] = {}
        out: list[Held] = []
        for p in (self._ask("positions") or {}).get("net") or []:
            symbol, net = str(p.get("tradingsymbol") or ""), int(_number(p.get("quantity")))
            product = _ours(p.get("product"), self.names)
            if not net or product not in self.names or p.get("exchange") != "NSE":
                continue
            line = (net, _number(p.get("average_price")), _number(p.get("last_price")))
            if product == INTRADAY:
                out.append(Held(symbol, INTRADAY, *line, net))
            else:
                today[symbol] = line
        # `opening_quantity` is what was carried in; a sale today does not change it
        # (`KiteBroker.positions`, research 139).
        carried = {
            str(h.get("tradingsymbol") or ""): (
                int(_number(h.get("opening_quantity"))),
                _number(h.get("average_price")),
                _number(h.get("last_price")),
            )
            for h in self._ask("holdings") or []
        }
        return out + _delivery(carried, today)

    def money(self) -> Money:
        told = (self._ask("margins") or {}).get("equity") or {}
        if "net" not in told:
            msg = "Zerodha's answer has no balance in it"
            raise BrokerUnreachable(msg)
        return Money(_number(told["net"]), _number((told.get("utilised") or {}).get("debits")))

    def _terms(self, terms: Terms) -> dict[str, Any]:
        return {
            "variety": "regular",
            "exchange": "NSE",
            "tradingsymbol": terms.symbol,
            "transaction_type": terms.side.upper(),
            "quantity": terms.quantity,
            "product": self.names[terms.product],
            "order_type": "SL" if terms.trigger else "LIMIT",
            "price": terms.price,
            "trigger_price": terms.trigger,
        }

    def margin(self, terms: Terms) -> float:
        told = self._ask(
            "order_margins", [{**self._terms(terms), "trigger_price": terms.trigger or 0}]
        )
        if not told:
            msg = "Zerodha did not say what this order needs"
            raise BrokerUnreachable(msg)
        return _number(told[0].get("total"))

    def send(self, tag: str, terms: Terms) -> str:
        number = self._ask("place_order", **self._terms(terms), validity="DAY", tag=tag)
        if not number:
            msg = "Zerodha returned no order number"
            raise BrokerUnreachable(msg)
        return str(number)

    def change(self, row: ShareOrder, *, quantity: int, price: float, trigger: float) -> None:
        self._ask(
            "modify_order",
            variety=row.variety,
            order_id=row.id,
            quantity=quantity,
            price=price,
            order_type="SL" if trigger else "LIMIT",
            trigger_price=trigger or None,
        )

    def drop(self, row: ShareOrder) -> None:
        self._ask("cancel_order", variety=row.variety, order_id=row.id)


# --- Angel One --------------------------------------------------------------------------------


# ASSUMPTION: A-246 — what Angel's error numbers mean.
_ANGEL_LOGIN = ("AG8001", "AG8002", "AG8003", "AB1010", "AB8050", "AB8051")
_ANGEL_NOT_KNOWN = ("", "AB1004", "AB2000", "AB2001")


class AngelPort:
    name: Name = "angel"
    who = "Angel One"
    fees = Brokerage(
        delivery_pct=Decimal("0.001"),
        delivery_cap=Decimal(20),
        intraday_pct=Decimal("0.001"),
        minimum=Decimal(5),
    )
    dp = 23.60
    names: Mapping[str, str] = {INTRADAY: "INTRADAY", DELIVERY: "DELIVERY"}
    states: Mapping[str, str] = {
        "COMPLETE": DONE,
        "COMPLETED": DONE,
        "CANCELLED": CANCELLED,
        "REJECTED": REJECTED,
    }

    def __init__(
        self,
        session: AngelSession,
        *,
        token: Callable[[Any, str], str] | None = None,
        pause: float = 1.05,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._session = session
        self._token = token or _angel_token
        self._pause, self._sleep = pause, sleep
        self._asked: dict[str, float] = {}

    def missing(self) -> list[str]:
        from eulerlab import quotes

        keys = ("ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET")
        return [f"{key} in .env" for key in keys if not quotes._env(key)]

    def _login(self, *, fresh: bool = False) -> Any:
        try:
            return self._session.client(fresh=fresh)
        except FeedError as exc:
            raise BrokerRejected(str(exc)) from exc
        except Exception as exc:  # the library and the network raise many kinds
            raise BrokerRejected(f"Angel One login failed: {type(exc).__name__}") from exc

    def _ask(self, what: str, *args: Any, reads: bool = False) -> Any:
        """`reads`: changes nothing, so it is asked again after a new login. Angel
        takes one of each kind a second (research 293)."""
        if reads and (wait := self._asked.get(what, 0.0) + self._pause - time.monotonic()) > 0:
            self._sleep(wait)
        for turn in range(2):
            client = self._login(fresh=turn > 0)
            self._asked[what] = time.monotonic()
            try:
                told = getattr(client, what)(*args)
            except Exception as exc:
                raise BrokerUnreachable(f"Angel One did not answer: {type(exc).__name__}") from exc
            if not isinstance(told, Mapping):
                msg = "Angel One's answer could not be read"
                raise BrokerUnreachable(msg)
            if told.get("status") is True:
                return told.get("data")
            code = str(told.get("errorcode") or told.get("errorCode") or "")
            if code in _ANGEL_LOGIN and reads and not turn:
                self._sleep(self._pause)
                continue
            if code in _ANGEL_NOT_KNOWN:
                msg = f"Angel One answered with an error of its own ({code or 'no number'})"
                raise BrokerUnreachable(msg)
            break
        if code in _ANGEL_LOGIN:
            self._login(fresh=True)
            msg = "Angel One's login had ended. It is renewed now: try again"
            raise BrokerRejected(msg)
        raise BrokerRejected(f"Angel One refused it: {told.get('message') or code}")

    def orders(self) -> list[ShareOrder]:
        return [
            ShareOrder(
                id=str(o.get("orderid") or ""),
                tag=str(o.get("ordertag") or ""),
                symbol=str(o.get("tradingsymbol") or "").removesuffix("-EQ"),
                side=str(o.get("transactiontype") or "").lower(),
                quantity=int(_number(o.get("quantity"))),
                filled=int(_number(o.get("filledshares"))),
                average=_number(o.get("averageprice")),
                product=_ours(o.get("producttype"), self.names),
                price=_number(o.get("price")),
                trigger=_number(o.get("triggerprice"))
                if str(o.get("ordertype")).startswith("STOPLOSS")
                else 0.0,
                state=_state(o.get("orderstatus") or o.get("status"), self.states),
                reason=str(o.get("text") or ""),
                at=_when(o.get("exchorderupdatetime") or o.get("updatetime")),
                variety=str(o.get("variety") or "NORMAL"),
            )
            for o in self._ask("orderBook", reads=True) or []
            if o.get("exchange") == "NSE"
        ]

    def held(self) -> list[Held]:
        today: dict[str, tuple[int, float, float]] = {}
        out: list[Held] = []
        for p in self._ask("position", reads=True) or []:
            symbol = str(p.get("tradingsymbol") or "").removesuffix("-EQ")
            net, product = int(_number(p.get("netqty"))), _ours(p.get("producttype"), self.names)
            if not net or product not in self.names or p.get("exchange") != "NSE":
                continue
            average = _number(p.get("buyavgprice" if net > 0 else "sellavgprice"))
            line = (net, average, _number(p.get("ltp")))
            if product == INTRADAY:
                out.append(Held(symbol, INTRADAY, *line, net))
            else:
                today[symbol] = line
        carried = {  # ASSUMPTION: A-245, as at Dhan
            str(h.get("tradingsymbol") or "").removesuffix("-EQ"): (
                int(_number(h.get("quantity"))),
                _number(h.get("averageprice")),
                _number(h.get("ltp")),
            )
            for h in self._ask("holding", reads=True) or []
        }
        return out + _delivery(carried, today)

    def money(self) -> Money:
        told = self._ask("rmsLimit", reads=True) or {}
        if "availablecash" not in told:
            msg = "Angel One's answer has no balance in it"
            raise BrokerUnreachable(msg)
        return Money(_number(told["availablecash"]), _number(told.get("utiliseddebits")))

    def margin(self, terms: Terms) -> float:
        line = {
            "exchange": "NSE",
            "qty": terms.quantity,
            "price": terms.price,
            "productType": self.names[terms.product],
            "token": self._token(self._login(), terms.symbol),
            "tradeType": terms.side.upper(),
        }
        told = self._ask("getMarginApi", {"positions": [line]}, reads=True) or {}
        return _number(told.get("totalMarginRequired"))

    def send(self, tag: str, terms: Terms) -> str:
        stop = terms.trigger is not None
        told = self._ask(
            "placeOrderFullResponse",
            {
                "variety": "STOPLOSS" if stop else "NORMAL",
                "tradingsymbol": f"{terms.symbol}-EQ",
                "symboltoken": self._token(self._login(), terms.symbol),
                "transactiontype": terms.side.upper(),
                "exchange": "NSE",
                "ordertype": "STOPLOSS_LIMIT" if stop else "LIMIT",
                "producttype": self.names[terms.product],
                "duration": "DAY",
                "price": f"{terms.price:.2f}",
                "triggerprice": f"{terms.trigger or 0:.2f}",
                "squareoff": "0",
                "stoploss": "0",
                "quantity": str(terms.quantity),
                "ordertag": tag,
            },
        )
        number = told.get("orderid") if isinstance(told, Mapping) else None
        if not number:
            msg = "Angel One returned no order number"
            raise BrokerUnreachable(msg)
        return str(number)

    def change(self, row: ShareOrder, *, quantity: int, price: float, trigger: float) -> None:
        self._ask(
            "modifyOrder",
            {
                "variety": row.variety,
                "orderid": row.id,
                "ordertype": "STOPLOSS_LIMIT" if trigger else "LIMIT",
                "producttype": self.names[row.product],
                "duration": "DAY",
                "price": f"{price:.2f}",
                "triggerprice": f"{trigger:.2f}",
                "quantity": str(quantity),
                "tradingsymbol": f"{row.symbol}-EQ",
                "symboltoken": self._token(self._login(), row.symbol),
                "exchange": "NSE",
            },
        )

    def drop(self, row: ShareOrder) -> None:
        self._ask("cancelOrder", row.id, row.variety)


def _angel_token(client: Any, symbol: str) -> str:
    from eulerlab.broker import angel_check

    found = angel_check.tokens_for(client, [symbol]).get(symbol)
    if not found:
        msg = f"Angel One does not list {symbol}"
        raise BrokerRejected(msg)
    return found


def port(name: Name) -> Port:
    if name == "dhan":
        return DhanPort()
    if name == "zerodha":
        return KitePort()
    from eulerlab.live.hub import ANGEL

    return AngelPort(ANGEL)


def nets(orders: Iterable[ShareOrder]) -> dict[tuple[str, str], int]:
    """Bought less sold today, by symbol and product, from the orders alone."""
    out: dict[tuple[str, str], int] = {}
    for o in orders:
        way = 1 if o.side == "buy" else -1
        out[o.symbol, o.product] = out.get((o.symbol, o.product), 0) + way * o.filled
    return out


# --- for the order manager ----------------------------------------------------------------------


class ShareBroker:
    """`BrokerAdapter` and `StopAdapter` over any of the three."""

    order_book_is_daily = True
    """None of the three lists yesterday's orders."""

    def __init__(self, port: Port) -> None:
        self.port = port
        self.name: str = port.name
        self.products: dict[str, str] = {}
        """Filled in just before `OMS.submit` for the same order number."""
        self.book: list[ShareOrder] = []
        self._read_at = float("-inf")

    def orders(self) -> list[ShareOrder]:
        """Today's orders, asked for now."""
        self.book = self.port.orders()
        self._read_at = time.monotonic()
        return self.book

    def find(self, client_order_id: str) -> ShareOrder | None:
        young = time.monotonic() - self._read_at < FRESH_S
        rows = self.book if young else self.orders()
        return next((o for o in rows if o.tag == client_order_id), None)

    def place(self, order: Order, *, price: float | None = None) -> str:
        return self._send(order, price, None)

    def place_stop(self, order: Order, *, trigger: float, price: float) -> str:
        return self._send(order, price, trigger)

    def _send(self, order: Order, price: float | None, trigger: float | None) -> str:
        product = self.products.pop(order.client_order_id)
        if price is None or price <= 0:
            msg = "not sent: a live order needs a limit price (ADR-238)"
            raise BrokerRejected(msg)
        # None of the three refuses a second order with the same number, so it is
        # looked for here. A list that cannot be read means nothing is sent.
        try:
            there = next((o for o in self.orders() if o.tag == order.client_order_id), None)
        except BrokerError as exc:
            raise BrokerRejected(f"Not sent. {exc}") from exc
        if there is not None:
            msg = f"already at {self.port.who} as order {there.id}; not sent again"
            raise DuplicateOrder(msg)
        symbol = order.symbol.partition(":")[2]
        terms = Terms(symbol, order.side.value, order.quantity, product, price, trigger)
        self.changed()
        return self.port.send(order.client_order_id, terms)

    def changed(self) -> None:
        """The list last read is out of date."""
        self._read_at = float("-inf")

    def query(self, client_order_id: str) -> BrokerOrderView | None:
        try:
            row = self.find(client_order_id)
        except BrokerRejected as exc:  # a refused question answers nothing
            raise BrokerUnreachable(str(exc)) from exc
        return None if row is None else seen(row)

    def cancel(self, client_order_id: str) -> None:
        row = self.find(client_order_id)
        if row is not None and row.state == WAITING:
            self.changed()
            self.port.drop(row)

    def positions(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for h in self.port.held():
            key = f"NSE:{h.symbol}"
            out[key] = out.get(key, 0) + h.quantity
        return {key: quantity for key, quantity in out.items() if quantity}

    def open_orders(self) -> list[BrokerOrderView]:
        return [seen(o) for o in self.orders() if o.state == WAITING]


def seen(row: ShareOrder) -> BrokerOrderView:
    waits = "partial" if row.filled else "open"
    return BrokerOrderView(
        client_order_id=row.tag,
        broker_order_id=row.id,
        status=waits if row.state == WAITING else row.state,
        filled_quantity=row.filled,
        average_price=row.average,
        reason=row.reason,
    )
