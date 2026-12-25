"""One Delta Exchange India account: signed requests, and the order adapter (ADR-265).

There are two accounts and they never mix. Each has its own address and its own
key names, tied together in `ACCOUNTS`, so the demo key can only ever be sent to
Delta's demo address and the real key only to the real one. Redirects are
refused, because following one would hand the key to another address.

Endpoints, fields and signing are research 297 and 299. Not one of the private
ones has been answered yet: `docs/STUBS.md` S-084 says what is still to be seen.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from eulerlab.backtest.events import Order
from eulerlab.env import current
from eulerlab.ingest import delta
from eulerlab.oms.broker import (
    BrokerOrderView,
    BrokerRejected,
    BrokerUnreachable,
    DuplicateOrder,
)

Name = Literal["demo", "real"]
DEMO_HOST = "https://cdn-ind.testnet.deltaex.org"
USER_AGENT = "eulerlab/1.0"
TIMEOUT_S = 10.0
PAGE = 100


@dataclass(frozen=True)
class Account:
    name: str
    host: str
    key: str
    secret: str
    """The names in `.env`, never the values."""

    def missing(self) -> list[str]:
        return [n for n in (self.key, self.secret) if not current(n)]


ACCOUNTS: dict[Name, Account] = {
    "demo": Account("demo", DEMO_HOST, "Delta_Demo_Key", "Delta_Demo_Secret"),
    "real": Account("real", delta.BASE, "Delta_Exchange_Key", "Delta_Exchange_Secret"),
}
STOP = Account("real", delta.BASE, "Delta_Stop_Key", "Delta_Stop_Secret")
"""The emergency stop's own key to the real account (`deploy/delta_stop.py`)."""


class Refusal(BrokerRejected):
    """Delta read the request and said no. `code` is its own word for why."""

    def __init__(self, code: str, context: dict[str, Any], status: int) -> None:
        self.code, self.context, self.status = code, context, status
        super().__init__(_words(code, context))


def _words(code: str, context: dict[str, Any]) -> str:
    known = {
        "insufficient_margin": "Delta says there is not enough free margin for that",
        "order_size_exceed_available": "Delta says there is not enough on offer for that size",
        "risk_limits_breached": "Delta says that is past its risk limit for the coin",
        "immediate_liquidation": "Delta says that position would be closed at once by its margin",
        "max_leverage_exceeded": "Delta does not allow that much leverage here",
        "out_of_bankruptcy": "Delta says that price is past where the margin runs out",
        "invalid_api_key": "Delta does not know this key. Copy it from your Delta Exchange India account into .env",
        "Signature Mismatch": "Delta says the secret does not match the key",
        "SignatureExpired": "Delta says the request came late. Check this computer's clock",
        "UnauthorizedApiAccess": "Delta says this key may not do that. It needs trading allowed",
    }
    if code == "ip_not_whitelisted_for_api_key":
        address = str(context.get("client_ip") or "this computer's internet address")
        return f"Delta refused the key. Add {address} to the key's allowed addresses at Delta"
    if most := context.get("max_allowed_order_size"):
        return f"Delta allows at most {most} contracts in one order here"
    return known.get(code, f"Delta refused it: {code.replace('_', ' ')}")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


Answer = tuple[int, str]
Send = Callable[[str, str, dict[str, str], bytes | None], Answer]
"""(method, address, headers, body) to (status, text). Raises `OSError` when
there was no whole answer."""


def _send(method: str, address: str, headers: dict[str, str], body: bytes | None) -> Answer:
    request = urllib.request.Request(address, data=body, headers=headers, method=method)
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT_S) as reply:
            return reply.status, reply.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


class DeltaClient:
    """Signed requests to one account."""

    def __init__(self, account: Account, *, send: Send = _send) -> None:
        self.account = account
        self._send = send

    def call(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        signed: bool = True,
        page: bool = False,
    ) -> Any:
        """Delta's `result`, or the whole reply when `page`.

        `Refusal` when it said no, `BrokerUnreachable` when what happened is not
        known: no answer, a server error, or an answer that is not Delta's.
        """
        asked = "?" + urllib.parse.urlencode(query) if query else ""
        text = json.dumps(body, separators=(",", ":")) if body is not None else ""
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if signed:
            headers |= self._sign(method, path + asked, text)
        try:
            status, reply = self._send(
                method, self.account.host + path + asked, headers, text.encode() or None
            )
            answer = json.loads(reply)
        except (OSError, ValueError) as exc:
            msg = f"Delta did not answer: {type(exc).__name__}"
            raise BrokerUnreachable(msg) from exc
        if status >= 500 or not isinstance(answer, dict):
            msg = f"Delta answered with an error of its own ({status})"
            raise BrokerUnreachable(msg)
        if status >= 400 or not answer.get("success"):
            error = answer.get("error")
            if isinstance(error, dict):
                context = error.get("context")
                raise Refusal(
                    str(error.get("code", status)),
                    context if isinstance(context, dict) else {},
                    status,
                )
            raise Refusal(str(error or status), {}, status)
        return answer if page else answer.get("result")

    def _sign(self, method: str, path: str, text: str) -> dict[str, str]:
        if missing := self.account.missing():
            msg = f"{' and '.join(missing)} not set in .env"
            raise Refusal(msg, {}, 0)
        at = str(int(time.time()))
        secret = current(self.account.secret).encode()
        signature = hmac.new(secret, (method + at + path + text).encode(), hashlib.sha256)
        return {
            "api-key": current(self.account.key),
            "timestamp": at,
            "signature": signature.hexdigest(),
        }

    # --- reading ---------------------------------------------------------------------

    def product(self, symbol: str) -> dict[str, Any]:
        """This account's own listing: product numbers and terms differ on the demo."""
        return dict(self.call("GET", f"/v2/products/{symbol}", signed=False))

    def ticker(self, symbol: str) -> dict[str, Any]:
        return dict(self.call("GET", f"/v2/tickers/{symbol}", signed=False))

    def balances(self) -> list[dict[str, Any]]:
        return list(self.call("GET", "/v2/wallet/balances"))

    def positions(self) -> list[dict[str, Any]]:
        rows = self.call("GET", "/v2/positions/margined") or []
        return [p for p in rows if int(p.get("size") or 0)]

    def working(self) -> list[dict[str, Any]]:
        """Every order still waiting, stops included."""
        return self._pages("/v2/orders", {"states": "open,pending"})

    def finished(self, product: int | None = None) -> list[dict[str, Any]]:
        """The newest finished orders, one page."""
        query: dict[str, Any] = {"page_size": PAGE}
        if product is not None:
            query["product_ids"] = product
        return list(self.call("GET", "/v2/orders/history", query=query))

    def finished_before(self, known: set[int]) -> list[dict[str, Any]]:
        """Finished orders not in `known`, newest first, up to twenty pages back."""
        out: list[dict[str, Any]] = []
        after = None
        for _ in range(20):
            query = {"page_size": PAGE} | ({"after": after} if after else {})
            reply = self.call("GET", "/v2/orders/history", query=query, page=True)
            fresh = [r for r in reply.get("result") or [] if int(r["id"]) not in known]
            out += fresh
            after = (reply.get("meta") or {}).get("after")
            if not fresh or not after:
                break
        return out

    def _pages(self, path: str, query: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        after = None
        for _ in range(20):
            asked = {**query, "page_size": PAGE} | ({"after": after} if after else {})
            reply = self.call("GET", path, query=asked, page=True)
            out += reply.get("result") or []
            after = (reply.get("meta") or {}).get("after")
            if not after:
                return out
        msg = "Delta's list did not end"
        raise BrokerUnreachable(msg)

    def money_moves(self, *, known: set[str], since: float) -> list[dict[str, Any]]:
        """Wallet entries made after `since` that are not in `known`, newest first."""
        out: list[dict[str, Any]] = []
        after = None
        for _ in range(20):
            query = {"page_size": PAGE} | ({"after": after} if after else {})
            reply = self.call("GET", "/v2/wallet/transactions", query=query, page=True)
            for row in reply.get("result") or []:
                if str(row.get("uuid")) in known or moment(row.get("created_at")) < since:
                    return out
                out.append(row)
            after = (reply.get("meta") or {}).get("after")
            if not after:
                return out
        msg = "Delta's list of payments did not end"
        raise BrokerUnreachable(msg)

    def leverage(self, product: int) -> int:
        found = self.call("GET", f"/v2/products/{product}/orders/leverage")
        return int(float(found["leverage"]))

    # --- changing ----------------------------------------------------------------------

    def isolate(self) -> None:
        """Isolated margin for the account. Asking for it is the only way to know:
        the profile's own `margin_mode` stays at "cross" after a change (research 299)."""
        own = str(self.call("GET", "/v2/profile")["id"])  # refused as "bad schema" without it
        body = {"margin_mode": "isolated", "subaccount_user_id": own}
        try:
            now = (self.call("PUT", "/v2/users/margin_mode", body=body) or {}).get("margin_mode")
        except Refusal as exc:
            if exc.code != "same_margin_mode":
                raise
            now = "isolated"
        if now != "isolated":
            msg = "Delta did not change the account to isolated margin"
            raise BrokerRejected(msg)

    def set_leverage(self, product: int, leverage: int) -> None:
        body = {"leverage": leverage}
        self.call("POST", f"/v2/products/{product}/orders/leverage", body=body)

    def drop(self, order: int, product: int) -> None:
        self.call("DELETE", "/v2/orders", body={"id": order, "product_id": product})

    def change(self, order: int, product: int, **fields: Any) -> None:
        self.call("PUT", "/v2/orders", body={"id": order, "product_id": product, **fields})

    def change_guards(self, order: int, product: int, **fields: Any) -> None:
        """The stop and target a waiting order will get."""
        body = {"id": order, "product_id": product, **fields}
        self.call("PUT", "/v2/orders/bracket", body=body)

    def guard(self, product: int, role: Literal["stop", "target"], price: str) -> None:
        """A stop or target on an open position. It covers the whole position,
        and Delta holds it whether or not this program runs."""
        part = {"stop": "stop_loss_order", "target": "take_profit_order"}[role]
        body = {
            "product_id": product,
            part: {"order_type": "market_order", "stop_price": price},
            "bracket_stop_trigger_method": "mark_price",
        }
        self.call("POST", "/v2/orders/bracket", body=body)

    def reduce(self, product: int, size: int) -> dict[str, Any]:
        """Close `size` (its sign is the position's) at the market. Delta itself
        refuses to let a reduce-only order open anything."""
        body = {
            "product_id": product,
            "size": abs(size),
            "side": "sell" if size > 0 else "buy",
            "order_type": "market_order",
            "reduce_only": True,
        }
        return dict(self.call("POST", "/v2/orders", body=body))


def moment(stamp: Any) -> float:
    """Seconds since 1970, from either of the two ways Delta writes a time."""
    from datetime import datetime

    text = str(stamp or 0)
    if text.isdigit():
        return int(text) / 1e6
    return datetime.fromisoformat(text).timestamp()


def closing(row: dict[str, Any], paid_in: float = 0.0) -> dict[str, Any] | None:
    """What a finished order closed, in dollars, in the names the paper book uses. None
    when it only opened. `paid_in` is the fee for getting in, which Delta counts apart."""
    told = row.get("meta_data") or {}
    if not told.get("avg_exit_price"):
        return None
    parts = told.get("exit_price_with_size") or []
    kind = role(row)
    return {
        "id": str(row["id"]),
        "way": "long" if row["side"] == "sell" else "short",
        "quantity": sum(int(p["size"]) for p in parts) or int(row["size"]),
        "entry": float(told["entry_price"]),
        "exit": float(told["avg_exit_price"]),
        "closed": ended(row),
        "how": "liquidation"
        if row.get("stop_order_type") == "liquidation_order"
        else "close"
        if kind == "entry"
        else kind,
        "reason": "",
        "made": float(told.get("pnl") or 0),
        "costs": float(row.get("paid_commission") or 0) + paid_in,
        "margin": sum(float(p["margin"]) for p in told.get("fills_pnl_with_margin") or []),
    }


def ended(row: dict[str, Any]) -> float:
    return moment(row.get("updated_at") or row.get("created_at"))


def priced(price: float, tick: float) -> str:
    """A price as Delta wants it: text, with no more decimals than its step."""
    step = Decimal(str(tick)).normalize()
    return f"{Decimal(str(price)).quantize(step):f}"


@dataclass(frozen=True)
class Ask:
    """What `Order` has no room for."""

    product: int
    tick: float
    now: bool = False
    """Fill at once at the limit or better, and cancel what is left."""
    market: bool = False
    reduces: bool = False
    stop: float | None = None
    target: float | None = None
    """Held by Delta from the moment the order fills."""


class DeltaBroker:
    """`BrokerAdapter` and `StopAdapter` over one account."""

    order_book_is_daily = False

    def __init__(self, client: DeltaClient) -> None:
        self.client = client
        self.name = f"delta-{client.account.name}"
        self.asks: dict[str, Ask] = {}
        """Filled in just before `OMS.submit` for the same order number."""

    def place(self, order: Order, *, price: float | None = None) -> str:
        return self._place(order, price, None)

    def place_stop(self, order: Order, *, trigger: float, price: float) -> str:
        return self._place(order, price, trigger)

    def _place(self, order: Order, price: float | None, trigger: float | None) -> str:
        ask = self.asks.pop(order.client_order_id)
        body: dict[str, Any] = {
            "product_id": ask.product,
            "size": order.quantity,
            "side": order.side.value,
            "client_order_id": order.client_order_id,
            "reduce_only": ask.reduces,
        }
        if ask.market:
            body["order_type"] = "market_order"
        elif price is None:
            msg = "a limit order needs a price"
            raise BrokerRejected(msg)
        else:
            body["order_type"] = "limit_order"
            body["limit_price"] = priced(price, ask.tick)
            body["time_in_force"] = "ioc" if ask.now else "gtc"
        if trigger is not None:
            body["stop_order_type"] = "stop_loss_order"
            body["stop_price"] = priced(trigger, ask.tick)
            body["stop_trigger_method"] = "last_traded_price"
        if ask.stop is not None:
            body["bracket_stop_loss_price"] = priced(ask.stop, ask.tick)
        if ask.target is not None:
            body["bracket_take_profit_price"] = priced(ask.target, ask.tick)
        if ask.stop is not None or ask.target is not None:
            body["bracket_stop_trigger_method"] = "mark_price"
        try:
            return str(self.client.call("POST", "/v2/orders", body=body)["id"])
        except Refusal as exc:
            if "client_order_id" in exc.code and ("exist" in exc.code or "duplicate" in exc.code):
                raise DuplicateOrder(str(exc)) from exc
            raise

    def find(self, client_order_id: str) -> dict[str, Any] | None:
        """Delta's own record of an order. None only when both its look-up and its
        list of finished orders answered, and neither has it."""
        try:
            return dict(self.client.call("GET", f"/v2/orders/client_order_id/{client_order_id}"))
        except Refusal as exc:
            if exc.status != 404 and "not_found" not in exc.code:
                raise BrokerUnreachable(str(exc)) from exc
        try:
            rows = self.client.finished()
        except Refusal as exc:
            raise BrokerUnreachable(str(exc)) from exc
        return next((r for r in rows if r.get("client_order_id") == client_order_id), None)

    def query(self, client_order_id: str) -> BrokerOrderView | None:
        row = self.find(client_order_id)
        return None if row is None else seen(row)

    def cancel(self, client_order_id: str) -> None:
        row = self.find(client_order_id)
        if row is not None and row.get("state") in ("open", "pending"):
            self.client.drop(int(row["id"]), int(row["product_id"]))

    def positions(self) -> dict[str, int]:
        return {f"DELTA:{p['product_symbol']}": int(p["size"]) for p in self.client.positions()}

    def open_orders(self) -> list[BrokerOrderView]:
        return [seen(row) for row in self.client.working()]


def seen(row: dict[str, Any]) -> BrokerOrderView:
    size, left = int(row["size"]), int(row.get("unfilled_size") or 0)
    filled = size - left
    state = str(row["state"])
    if state in ("open", "pending"):
        status = "partial" if filled else "open"
    else:
        status = "complete" if state == "closed" and not left else "cancelled"
    return BrokerOrderView(
        client_order_id=str(row.get("client_order_id") or ""),
        broker_order_id=str(row["id"]),
        status=status,
        filled_quantity=filled,
        average_price=float(row.get("average_fill_price") or 0),
        reason=str(row.get("cancellation_reason") or ""),
    )


def role(row: dict[str, Any]) -> str:
    """What an order at Delta is for. A stop order that can open is an entry."""
    kind = {"stop_loss_order": "stop", "take_profit_order": "target"}.get(
        str(row.get("stop_order_type"))
    )
    # An entry that will get a stop may be marked as a bracket too: it names the prices.
    child = row.get("bracket_order") is True and not (
        row.get("bracket_stop_loss_price") or row.get("bracket_take_profit_price")
    )
    if str(row.get("reduce_only")).lower() == "true" or (kind and child):
        return kind or "close"
    return "entry"
