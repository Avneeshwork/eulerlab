"""One pretend exchange, answered in Dhan's, Zerodha's and Angel One's own words.

The words are from the brokers' documents and libraries (research 310). What a
real account answers has not been seen (S-086)."""

from __future__ import annotations

import base64
import json
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar

from eulerlab.broker.dhan import DhanClient
from eulerlab.broker.shares import AngelPort, DhanPort, KitePort, Name, Port
from eulerlab.live.hub import Hub, Watcher
from eulerlab.live.ticks import Tick

NUMBERS = {"SBIN": 3045, "TCS": 11536, "NIFTYBEES": 10576}
_CLAIMS = base64.urlsafe_b64encode(json.dumps({"dhanClientId": "1100"}).encode()).decode()


@dataclass
class Row:
    id: str
    tag: str
    symbol: str
    side: str
    quantity: int
    product: str
    price: float
    trigger: float = 0.0
    filled: int = 0
    average: float = 0.0
    state: str = "waiting"
    reason: str = ""


class Exchange:
    """Fills a limit that crosses the price, wakes a stop when it is reached."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)  # Monday, 10:30 am in India
        self.bid, self.ask = 799.95, 800.0
        self.rows: list[Row] = []
        self.holdings: dict[str, tuple[int, float]] = {}
        self.others: list[str] = []
        self.free = 1_000_000.0
        self.most: int | None = None
        """Shares there to trade against. None: enough."""
        self.refuse = ""
        self.refuse_stops = ""
        self.lose = False
        """Take the next order and lose the answer."""
        self.down = False
        self.slow_positions = False
        self._seen: dict[tuple[str, str], tuple[int, float]] = {}
        self.sent = 0

    # --- what a broker does with an order

    def take(self, row: Row) -> str:
        self.sent += 1
        if self.refuse or (self.refuse_stops and row.trigger):
            raise No(self.refuse or self.refuse_stops)
        row.id = str(1000 + len(self.rows))
        self.rows.append(row)
        self.match()
        if self.lose:
            self.lose = False
            raise TimeoutError
        return row.id

    def find(self, number: str) -> Row:
        row = next(r for r in self.rows if r.id == str(number))
        if row.state != "waiting":
            raise No("the order is not open")
        return row

    def price(self, bid: float) -> None:
        self.bid, self.ask = bid, round(bid + 0.05, 2)
        self.match()

    def match(self) -> None:
        for r in self.rows:
            if r.state != "waiting":
                continue
            buys = r.side == "buy"
            touch = self.ask if buys else self.bid
            if r.trigger:
                if (touch < r.trigger) if buys else (touch > r.trigger):
                    continue
                r.trigger = 0.0
            if (r.price < touch) if buys else (r.price > touch):
                continue
            size = r.quantity - r.filled
            if self.most is not None:
                size = min(size, self.most)
                self.most -= size
            if size:
                r.average = (r.average * r.filled + touch * size) / (r.filled + size)
                r.filled += size
            if r.filled == r.quantity:
                r.state = "complete"

    def nets(self) -> dict[tuple[str, str], tuple[int, float]]:
        if self.slow_positions:
            return self._seen
        out: dict[tuple[str, str], list[float]] = {}
        for r in self.rows:
            line = out.setdefault((r.symbol, r.product), [0, 0.0, 0, 0.0])
            at = 0 if r.side == "buy" else 2
            line[at] += r.filled
            line[at + 1] += r.filled * r.average
        self._seen = {}
        for key, (b, paid, s, got) in out.items():
            net = int(b - s)
            if net:
                self._seen[key] = (net, paid / b if net > 0 else got / s)
        return self._seen

    def held(self, symbol: str = "SBIN", product: str = "intraday") -> int:
        net = self.nets().get((symbol, product), (0, 0.0))[0]
        return net + (self.holdings.get(symbol, (0, 0.0))[0] if product == "delivery" else 0)

    def waiting(self) -> list[Row]:
        return [r for r in self.rows if r.state == "waiting"]


class No(Exception):
    """A definite refusal, to be put in the broker's words."""


# --- the three brokers' words --------------------------------------------------------------


class DhanWords:
    products: ClassVar = {"INTRADAY": "intraday", "CNC": "delivery"}

    def __init__(self, x: Exchange) -> None:
        self.x = x

    def __call__(
        self, method: str, address: str, headers: dict[str, str], raw: bytes | None
    ) -> tuple[int, str]:
        if self.x.down:
            raise TimeoutError
        path = address.partition("/v2")[2]
        try:
            return 200, json.dumps(self.answer(method, path, json.loads(raw or b"{}")))
        except No as exc:
            return 400, json.dumps({"errorCode": "DH-906", "errorMessage": str(exc)})

    def answer(self, method: str, path: str, body: dict[str, Any]) -> Any:
        x, back = self.x, {v: k for k, v in self.products.items()}
        names = {str(n): s for s, n in NUMBERS.items()}
        match (method, path.split("/")[1]):
            case "GET", "orders":
                words = {"waiting": "PENDING", "complete": "TRADED"}
                return [
                    {
                        "orderId": r.id,
                        "correlationId": r.tag,
                        "tradingSymbol": r.symbol,
                        "transactionType": r.side.upper(),
                        "quantity": r.quantity,
                        "filledQty": r.filled,
                        "averageTradedPrice": r.average,
                        "productType": back[r.product],
                        "price": r.price,
                        "triggerPrice": r.trigger,
                        "orderType": "STOP_LOSS" if r.trigger else "LIMIT",
                        "orderStatus": words.get(r.state, r.state.upper()),
                        "omsErrorDescription": r.reason,
                        "exchangeSegment": "NSE_EQ",
                        "createTime": "2026-12-28 10:30:00",
                        "updateTime": f"2026-12-28 10:30:{i % 60:02d}",
                    }
                    for i, r in enumerate(x.rows)
                ]
            case "POST", "orders":
                row = Row(
                    "",
                    body["correlationId"],
                    names[body["securityId"]],
                    body["transactionType"].lower(),
                    body["quantity"],
                    self.products[body["productType"]],
                    body["price"],
                    body["triggerPrice"],
                )
                return {"orderId": x.take(row), "orderStatus": "TRANSIT"}
            case "PUT", "orders":
                row = x.find(path.rpartition("/")[2])
                row.quantity, row.price = body["quantity"], body["price"]
                row.trigger = body["triggerPrice"]
                x.match()
                return {}
            case "DELETE", "orders":
                x.find(path.rpartition("/")[2]).state = "cancelled"
                return {}
            case "GET", "positions":
                return [
                    {
                        "tradingSymbol": s,
                        "exchangeSegment": "NSE_EQ",
                        "productType": back[p],
                        "netQty": net,
                        "buyAvg": avg,
                        "sellAvg": avg,
                        "unrealizedProfit": (x.bid - avg) * net,
                    }
                    for (s, p), (net, avg) in x.nets().items()
                ]
            case "GET", "holdings":
                if not x.holdings and not x.others:
                    raise No("No holdings available")
                return [
                    {"tradingSymbol": s, "totalQty": n, "avgCostPrice": a}
                    for s, (n, a) in [
                        *x.holdings.items(),
                        *((o, (5, 1.0)) for o in x.others),
                    ]
                ]
            case "GET", "fundlimit":
                return {"availabelBalance": x.free, "utilizedAmount": 0}
            case "POST", "margincalculator":
                share = 5 if body["productType"] == "INTRADAY" else 1
                return {"totalMargin": body["price"] * body["quantity"] / share}
        raise AssertionError((method, path))


def _kite_error(name: str, code: int, words: str) -> Exception:
    exc: Exception = type(name, (Exception,), {"code": code})(words)
    return exc


class KiteWords:
    products: ClassVar = {"MIS": "intraday", "CNC": "delivery"}

    def __init__(self, x: Exchange) -> None:
        self.x = x
        self.back = {v: k for k, v in self.products.items()}

    def _up(self) -> Exchange:
        if self.x.down:
            raise TimeoutError
        return self.x

    def orders(self) -> list[dict[str, Any]]:
        words = {"waiting": "OPEN", "complete": "COMPLETE"}
        return [
            {
                "order_id": r.id,
                "tag": r.tag,
                "tradingsymbol": r.symbol,
                "exchange": "NSE",
                "variety": "regular",
                "transaction_type": r.side.upper(),
                "quantity": r.quantity,
                "filled_quantity": r.filled,
                "average_price": r.average,
                "product": self.back[r.product],
                "price": r.price,
                "trigger_price": r.trigger,
                "order_type": "SL" if r.trigger else "LIMIT",
                "status": "TRIGGER PENDING"
                if r.trigger and r.state == "waiting"
                else words.get(r.state, r.state.upper()),
                "status_message": r.reason,
                "order_timestamp": datetime(2026, 12, 28, 10, 30, i % 60),  # noqa: DTZ001 - as Kite
            }
            for i, r in enumerate(self._up().rows)
        ]

    def place_order(self, **o: Any) -> str:
        assert o["validity"] == "DAY" and o["exchange"] == "NSE" and len(o["tag"]) <= 20
        row = Row(
            "",
            o["tag"],
            o["tradingsymbol"],
            o["transaction_type"].lower(),
            o["quantity"],
            self.products[o["product"]],
            o["price"],
            o["trigger_price"] or 0.0,
        )
        try:
            return self._up().take(row)
        except No as exc:
            raise _kite_error("InputException", 400, str(exc)) from exc

    def modify_order(self, **o: Any) -> None:
        row = self._up().find(o["order_id"])
        row.quantity, row.price = o["quantity"], o["price"]
        row.trigger = o["trigger_price"] or 0.0
        self.x.match()

    def cancel_order(self, **o: Any) -> None:
        try:
            self._up().find(o["order_id"]).state = "cancelled"
        except No as exc:
            raise _kite_error("InputException", 400, str(exc)) from exc

    def positions(self) -> dict[str, list[dict[str, Any]]]:
        rows = [
            {
                "tradingsymbol": s,
                "exchange": "NSE",
                "product": self.back[p],
                "quantity": net,
                "average_price": avg,
                "last_price": self.x.bid,
            }
            for (s, p), (net, avg) in self._up().nets().items()
        ]
        return {"net": rows, "day": rows}

    def holdings(self) -> list[dict[str, Any]]:
        held = [*self._up().holdings.items(), *((o, (5, 1.0)) for o in self.x.others)]
        return [
            {"tradingsymbol": s, "opening_quantity": n, "average_price": a, "last_price": 0}
            for s, (n, a) in held
        ]

    def margins(self) -> dict[str, Any]:
        return {"equity": {"net": self._up().free, "utilised": {"debits": 0}}}

    def order_margins(self, asked: list[dict[str, Any]]) -> list[dict[str, Any]]:
        share = 5 if asked[0]["product"] == "MIS" else 1
        return [{"total": asked[0]["price"] * asked[0]["quantity"] / share}]


class AngelWords:
    products: ClassVar = {"INTRADAY": "intraday", "DELIVERY": "delivery"}

    def __init__(self, x: Exchange) -> None:
        self.x = x
        self.back = {v: k for k, v in self.products.items()}
        self.logins = 0
        self.ended = False

    def client(self, *, fresh: bool = False) -> AngelWords:
        """Stands for the login as well."""
        if fresh:
            self.logins, self.ended = self.logins + 1, False
        return self

    def _say(self, data: Any) -> dict[str, Any]:
        if self.x.down:
            raise TimeoutError
        if self.ended:
            return {"status": False, "message": "Invalid Token", "errorcode": "AG8001"}
        return {"status": True, "message": "SUCCESS", "errorcode": "", "data": data}

    def _no(self, exc: No) -> dict[str, Any]:
        return {"status": False, "message": str(exc), "errorcode": "AB4036", "data": None}

    def orderBook(self) -> dict[str, Any]:
        rows = [
            {
                "orderid": r.id,
                "ordertag": r.tag,
                "tradingsymbol": f"{r.symbol}-EQ",
                "exchange": "NSE",
                "variety": "STOPLOSS" if r.trigger else "NORMAL",
                "transactiontype": r.side.upper(),
                "quantity": str(r.quantity),
                "filledshares": str(r.filled),
                "averageprice": r.average,
                "producttype": self.back[r.product],
                "price": r.price,
                "triggerprice": r.trigger,
                "ordertype": "STOPLOSS_LIMIT" if r.trigger else "LIMIT",
                "orderstatus": {"waiting": "open"}.get(r.state, r.state),
                "text": r.reason,
                "updatetime": f"28-Dec-2026 10:30:{i % 60:02d}",
            }
            for i, r in enumerate(self.x.rows)
        ]
        return self._say(rows or None)

    def placeOrderFullResponse(self, o: dict[str, Any]) -> dict[str, Any]:
        self._say(None)
        assert o["duration"] == "DAY" and o["ordertype"] in ("LIMIT", "STOPLOSS_LIMIT")
        row = Row(
            "",
            o["ordertag"],
            o["tradingsymbol"].removesuffix("-EQ"),
            o["transactiontype"].lower(),
            int(o["quantity"]),
            self.products[o["producttype"]],
            float(o["price"]),
            float(o["triggerprice"]),
        )
        assert o["symboltoken"] == str(NUMBERS[row.symbol])
        try:
            return self._say({"orderid": self.x.take(row)})
        except No as exc:
            return self._no(exc)

    def modifyOrder(self, o: dict[str, Any]) -> dict[str, Any]:
        row = self.x.find(o["orderid"])
        row.quantity, row.price = int(o["quantity"]), float(o["price"])
        row.trigger = float(o["triggerprice"])
        self.x.match()
        return self._say({"orderid": row.id})

    def cancelOrder(self, number: str, variety: str) -> dict[str, Any]:
        try:
            row = self.x.find(number)
        except No as exc:
            return self._no(exc)
        assert variety == ("STOPLOSS" if row.trigger else "NORMAL")
        row.state = "cancelled"
        return self._say({"orderid": row.id})

    def position(self) -> dict[str, Any]:
        rows = [
            {
                "tradingsymbol": f"{s}-EQ",
                "exchange": "NSE",
                "producttype": self.back[p],
                "netqty": str(net),
                "buyavgprice": str(avg),
                "sellavgprice": str(avg),
                "ltp": str(self.x.bid),
            }
            for (s, p), (net, avg) in self.x.nets().items()
        ]
        return self._say(rows or None)

    def holding(self) -> dict[str, Any]:
        held = [*self.x.holdings.items(), *((o, (5, 1.0)) for o in self.x.others)]
        return self._say(
            [
                {"tradingsymbol": f"{s}-EQ", "quantity": n, "averageprice": a, "ltp": 0}
                for s, (n, a) in held
            ]
        )

    def rmsLimit(self) -> dict[str, Any]:
        return self._say({"availablecash": str(self.x.free), "utiliseddebits": None})

    def getMarginApi(self, asked: dict[str, Any]) -> dict[str, Any]:
        line = asked["positions"][0]
        share = 5 if line["productType"] == "INTRADAY" else 1
        return self._say({"totalMarginRequired": line["price"] * line["qty"] / share})


def port_for(name: Name, x: Exchange) -> Port:
    if name == "dhan":
        return DhanPort(DhanClient(send=DhanWords(x), token=lambda: f"x.{_CLAIMS}.x"))
    if name == "zerodha":
        return KitePort(lambda: KiteWords(x))
    words: Any = AngelWords(x)
    return AngelPort(words, token=lambda _, s: str(NUMBERS[s]), pause=0.0, sleep=lambda _: None)


@dataclass
class Prices(Hub):
    """Live prices straight from the pretend exchange."""

    x: Exchange
    late: bool = False
    watched: list[frozenset[str]] = field(default_factory=list)

    def last(self, key: str) -> Tick | None:
        at = datetime(2026, 12, 28, 4, 0, tzinfo=UTC) if self.late else self.x.now
        return Tick(
            key,
            self.x.bid,
            at,
            at,
            bids=((self.x.bid, 500.0),),
            asks=((self.x.ask, 500.0),),
        )

    def open(self, keys: Collection[str], loop: Any = None) -> Watcher:
        self.watched.append(frozenset(keys))
        return Watcher(frozenset(keys))

    def close(self, watcher: Watcher) -> None: ...

    def nudge(self) -> None: ...
