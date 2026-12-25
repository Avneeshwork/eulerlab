"""One Dhan account over DhanHQ's REST API, version 2 (ADR-280, research 310).

Shares, funds and options all go through here: the caller names Dhan's segment
and its number for the instrument. A refusal is `DhanRefused`. Anything that
leaves the outcome unknown is `BrokerUnreachable`, and must be looked up with
`find`, never sent again.

The login is the token `live/options.py` already reads. Dhan takes orders only
from an address registered with it; reading works from anywhere.
"""

from __future__ import annotations

import json
import urllib.parse
from collections.abc import Callable
from typing import Any, Literal

from eulerlab.broker.http import USER_AGENT, Send, send
from eulerlab.live import options
from eulerlab.oms.broker import BrokerRejected, BrokerUnreachable

HOST = "https://api.dhan.co/v2"
OWN_ID_LENGTH = 30
"""Dhan cuts a longer `correlationId`."""

Segment = Literal["NSE_EQ", "NSE_FNO", "BSE_EQ", "BSE_FNO"]
Way = Literal["BUY", "SELL"]
Product = Literal["CNC", "INTRADAY", "MARGIN"]
"""Delivery shares, closed the same day, and derivatives carried overnight."""
Kind = Literal["LIMIT", "STOP_LOSS"]
"""No market orders: Dhan turns one into a limit of its own choosing, and ours is
a limit just past the best price (ADR-238)."""

_NOT_KNOWN = ("DH-908", "DH-909", "DH-910")
"""Dhan's own trouble. Whether it acted first is not said."""
_WORDS = {
    "DH-901": "Dhan does not accept the login. Paste a new Dhan_token into .env",
    "DH-902": "Dhan says this account may not use that part of its API",
    "DH-903": "Dhan says this part of your account is not switched on",
    "DH-904": "Dhan says there were too many requests. Try again in a moment",
    "DH-911": "Dhan takes orders only from the internet address registered there. "
    "Add this computer's at web.dhan.co, Profile, Trading APIs",
}


class DhanRefused(BrokerRejected):
    """Dhan read the request and said no. `code` is its own, such as DH-906."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        super().__init__(_WORDS.get(code) or f"Dhan refused it: {detail or code}")


class DhanClient:
    def __init__(self, *, send: Send = send, token: Callable[[], str] = options.token) -> None:
        self._send = send
        self._token = token

    def call(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> Any:
        """Dhan's answer. The account number is added to every body."""
        try:
            token = self._token()
        except options.DhanError as exc:
            raise DhanRefused("", str(exc)) from exc
        account = options.client_id(token)
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "access-token": token,
            "client-id": account,
        }
        asked = "?" + urllib.parse.urlencode(query) if query else ""
        raw = None if body is None else json.dumps({"dhanClientId": account, **body}).encode()
        try:
            status, text = self._send(method, HOST + path + asked, headers, raw)
        except (OSError, ValueError) as exc:
            msg = f"Dhan did not answer: {type(exc).__name__}"
            raise BrokerUnreachable(msg) from exc
        try:
            answer = json.loads(text) if text.strip() else {}
        except ValueError as exc:  # a web page, such as "502 Bad Gateway"
            msg = f"Dhan's answer cannot be read (HTTP {status})"
            raise BrokerUnreachable(msg) from exc
        if status < 400:
            return answer
        told = answer if isinstance(answer, dict) else {}
        code = str(told.get("errorCode") or "")
        if status >= 500 or not code or code in _NOT_KNOWN:
            msg = f"Dhan answered with an error of its own ({code or status})"
            raise BrokerUnreachable(msg)
        raise DhanRefused(code, str(told.get("errorMessage") or ""))

    def _list(self, path: str) -> list[dict[str, Any]]:
        rows = self.call("GET", path)
        if not isinstance(rows, list):
            msg = f"Dhan's answer to {path} is not a list"
            raise BrokerUnreachable(msg)
        return [row for row in rows if isinstance(row, dict)]

    # --- reading ------------------------------------------------------------------------

    def orders(self) -> list[dict[str, Any]]:
        """Every order of today, finished ones included."""
        return self._list("/orders")

    def positions(self) -> list[dict[str, Any]]:
        return self._list("/positions")

    def holdings(self) -> list[dict[str, Any]]:
        try:
            return self._list("/holdings")
        except DhanRefused as exc:
            # ASSUMPTION: A-244 — an account with none is answered as an error.
            if "no holdings" in str(exc).lower():
                return []
            raise

    def funds(self) -> dict[str, Any]:
        return dict(self.call("GET", "/fundlimit"))

    def profile(self) -> dict[str, Any]:
        """`ddpi` says whether shares sell without a code from the depository."""
        return dict(self.call("GET", "/profile"))

    def addresses(self) -> list[str]:
        """The internet addresses Dhan takes orders from."""
        told = self.call("GET", "/ip/getIP")
        # Seen 2026-12-25: HTTP 200 with a list holding one row of status ERROR.
        if not isinstance(told, dict) or str(told.get("status")).upper() == "ERROR":
            raise BrokerUnreachable("Dhan could not say which addresses are registered")
        return [str(told[k]) for k in ("primaryIP", "secondaryIP") if told.get(k)]

    def find(self, own_id: str) -> dict[str, Any] | None:
        """One of today's orders by our own number. None only when Dhan's list
        came back whole without it."""
        wanted = own_id[:OWN_ID_LENGTH]
        return next((o for o in self.orders() if o.get("correlationId") == wanted), None)

    # --- changing: only from a registered address --------------------------------------------

    def place(
        self,
        *,
        security_id: int,
        segment: Segment,
        side: Way,
        quantity: int,
        product: Product,
        kind: Kind,
        price: float,
        trigger: float | None = None,
        own_id: str = "",
    ) -> str:
        """Send an order for the day. Returns Dhan's number for it, which says it was
        taken in, not that the exchange accepted it."""
        body = {
            "correlationId": own_id[:OWN_ID_LENGTH],
            "transactionType": side,
            "exchangeSegment": segment,
            "productType": product,
            "securityId": str(security_id),
            **_terms(quantity, kind, price, trigger),
        }
        answer = self.call("POST", "/orders", body=body)
        number = answer.get("orderId") if isinstance(answer, dict) else None
        if not number:
            msg = "Dhan returned no order number"
            raise BrokerUnreachable(msg)
        return str(number)

    def modify(
        self,
        order_id: str,
        *,
        quantity: int,
        kind: Kind,
        price: float,
        trigger: float | None = None,
    ) -> None:
        """`quantity` is the whole order's, the filled part included."""
        body = {"orderId": order_id, **_terms(quantity, kind, price, trigger)}
        self.call("PUT", f"/orders/{urllib.parse.quote(order_id)}", body=body)

    def cancel(self, order_id: str) -> None:
        self.call("DELETE", f"/orders/{urllib.parse.quote(order_id)}")


def _terms(quantity: int, kind: Kind, price: float, trigger: float | None) -> dict[str, Any]:
    if price <= 0 or quantity <= 0:
        raise DhanRefused("", "not sent: an order needs a size and a limit price")
    if (kind == "STOP_LOSS") != (trigger is not None):
        raise DhanRefused("", "not sent: a stop needs a trigger, and nothing else has one")
    return {
        "orderType": kind,
        "validity": "DAY",
        "quantity": quantity,
        "price": price,
        "triggerPrice": trigger or 0,
        "disclosedQuantity": 0,
        "afterMarketOrder": False,
    }
