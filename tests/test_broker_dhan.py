"""The Dhan client (ADR-280), against answers written as Dhan's documents show them."""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest

from eulerlab.broker.dhan import DhanClient, DhanRefused
from eulerlab.live import options
from eulerlab.oms.broker import BrokerUnreachable

_CLAIMS = base64.urlsafe_b64encode(json.dumps({"dhanClientId": "1100"}).encode()).decode()
TOKEN = f"x.{_CLAIMS}.x"


class Net:
    def __init__(self, status: int = 200, reply: Any = None) -> None:
        self.status, self.reply = status, reply
        self.sent: list[tuple[str, str, dict[str, str], Any]] = []

    def __call__(
        self, method: str, address: str, headers: dict[str, str], raw: bytes | None
    ) -> tuple[int, str]:
        self.sent.append((method, address, headers, json.loads(raw) if raw else None))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.status, self.reply if isinstance(self.reply, str) else json.dumps(self.reply)


def client(status: int = 200, reply: Any = None) -> tuple[DhanClient, Net]:
    net = Net(status, reply)
    return DhanClient(send=net, token=lambda: TOKEN), net


def order(dhan: DhanClient, **changes: Any) -> str:
    asked: dict[str, Any] = {
        "security_id": 49081,
        "segment": "NSE_FNO",
        "side": "BUY",
        "quantity": 75,
        "product": "MARGIN",
        "kind": "LIMIT",
        "price": 101.5,
        "own_id": "a" * 40,
    }
    return dhan.place(**{**asked, **changes})


def test_an_order_carries_what_was_asked() -> None:
    dhan, net = client(reply={"orderId": "112", "orderStatus": "TRANSIT"})
    assert order(dhan) == "112"
    method, address, headers, body = net.sent[0]
    assert (method, address) == ("POST", "https://api.dhan.co/v2/orders")
    assert headers["access-token"] == TOKEN
    assert body["dhanClientId"] == "1100"
    assert body["securityId"] == "49081"
    assert body["exchangeSegment"] == "NSE_FNO"
    assert body["productType"] == "MARGIN"
    assert body["orderType"] == "LIMIT"
    assert body["correlationId"] == "a" * 30


def test_a_stop_names_its_trigger_and_nothing_else_may() -> None:
    dhan, net = client(reply={"orderId": "1"})
    order(dhan, kind="STOP_LOSS", side="SELL", price=99.0, trigger=100.0)
    assert net.sent[0][3]["triggerPrice"] == 100.0
    for wrong in ({"kind": "STOP_LOSS"}, {"trigger": 5.0}, {"price": 0}, {"quantity": 0}):
        with pytest.raises(DhanRefused, match="not sent"):
            order(dhan, **wrong)
    assert len(net.sent) == 1


@pytest.mark.parametrize(
    ("status", "reply"),
    [
        (0, TimeoutError()),
        (200, "<html>"),
        (502, {}),
        (403, {}),
        (400, {"errorCode": "DH-908"}),
        (200, {"orderStatus": "TRANSIT"}),
    ],
)
def test_what_is_not_known_is_never_called_a_refusal(status: int, reply: Any) -> None:
    dhan, _ = client(status, reply)
    with pytest.raises(BrokerUnreachable):
        order(dhan)


def test_a_refusal_says_why() -> None:
    dhan, _ = client(400, {"errorCode": "DH-906", "errorMessage": "Lot size is wrong"})
    with pytest.raises(DhanRefused, match="Lot size is wrong") as caught:
        order(dhan)
    assert caught.value.code == "DH-906"
    dhan, _ = client(400, {"errorCode": "DH-911", "errorMessage": "Invalid IP"})
    with pytest.raises(DhanRefused, match="address registered"):
        order(dhan)


def test_no_login_means_nothing_was_sent() -> None:
    def none() -> str:
        raise options.DhanError("Dhan_token is not set in .env")

    net = Net()
    with pytest.raises(DhanRefused, match="Dhan_token is not set"):
        DhanClient(send=net, token=none).orders()
    assert not net.sent


def test_find_is_by_our_own_number() -> None:
    dhan, net = client(reply=[{"correlationId": "a" * 30, "orderId": "7"}])
    found = dhan.find("a" * 40)
    assert found is not None
    assert found["orderId"] == "7"
    assert dhan.find("b") is None
    net.reply = {"odd": True}
    with pytest.raises(BrokerUnreachable):
        dhan.find("a")


def test_changing_and_cancelling_name_the_order() -> None:
    dhan, net = client(reply={"orderId": "7"})
    dhan.modify("7", quantity=10, kind="LIMIT", price=5.0)
    dhan.cancel("7")
    assert [(m, a.rpartition("/v2")[2]) for m, a, _, _ in net.sent] == [
        ("PUT", "/orders/7"),
        ("DELETE", "/orders/7"),
    ]


def test_an_account_without_shares_has_no_holdings() -> None:
    dhan, _ = client(500, {"errorCode": "DHOLDING"})
    with pytest.raises(BrokerUnreachable):
        dhan.holdings()
    dhan, _ = client(400, {"errorCode": "DH-1111", "errorMessage": "No holdings available"})
    assert dhan.holdings() == []


def test_the_addresses_registered() -> None:
    dhan, _ = client(reply={"primaryIP": "1.2.3.4", "secondaryIP": None})
    assert dhan.addresses() == ["1.2.3.4"]


def test_addresses_that_could_not_be_told_are_not_none() -> None:
    dhan, _ = client(reply=[{"message": "Something went wrong", "status": "ERROR"}])
    with pytest.raises(BrokerUnreachable, match="could not say"):
        dhan.addresses()


def test_an_error_page_names_its_status() -> None:
    dhan, _ = client(502, "<html>Bad Gateway</html>")
    with pytest.raises(BrokerUnreachable, match="HTTP 502"):
        dhan.orders()
