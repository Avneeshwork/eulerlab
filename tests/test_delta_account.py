"""Trading a Delta account by hand (ADR-265), against a pretend Delta that keeps
its own orders, positions and wallet."""

from __future__ import annotations

import json
import os
import time
import urllib.parse
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eulerlab.api import manual_routes
from eulerlab.broker import delta_account, http
from eulerlab.broker.delta_account import ACCOUNTS, DEMO_HOST, DeltaClient, Refusal, priced
from eulerlab.deploy import delta_stop
from eulerlab.llm import usage
from eulerlab.manual import account_check, desk
from eulerlab.manual import real as real_book
from eulerlab.manual.account import TESTED, AccountBook
from eulerlab.manual.book import Limits, Refused
from eulerlab.manual.real import PHRASE, Asked
from eulerlab.oms.broker import BrokerUnreachable
from eulerlab.oms.ems import Governor
from eulerlab.oms.killswitch import KillSwitch

KEY = "DELTA:BTCUSD"
PRODUCT = 84


class FakeDelta:
    """Answers as research 299 says Delta does."""

    def __init__(self) -> None:
        self.price = 50_000.0
        self.orders: dict[int, dict[str, Any]] = {}
        self.size, self.entry = 0, 0.0
        self.lever, self.margin_mode = 10, "isolated"
        self.balance = 1_000.0
        self.payments: list[dict[str, Any]] = []
        self.calls: list[tuple[str, str]] = []
        self.hosts: set[str] = set()
        self.keys: set[str] = set()
        self.down = False
        self.drops_guards = True
        self.lose: str = ""
        self.refuse: tuple[int, dict[str, Any]] | None = None
        self.next = 1

    def __call__(
        self, method: str, address: str, headers: dict[str, str], raw: bytes | None
    ) -> tuple[int, str]:
        parts = urllib.parse.urlsplit(address)
        self.hosts.add(f"{parts.scheme}://{parts.netloc}")
        self.calls.append((method, parts.path))
        if "api-key" in headers:
            self.keys.add(headers["api-key"])
            if self.refuse:
                return self.refuse[0], json.dumps(self.refuse[1])
        if self.down:
            msg = "no route"
            raise OSError(msg)
        body = json.loads(raw) if raw else {}
        try:
            result = self.answer(
                method, parts.path, body, dict(urllib.parse.parse_qsl(parts.query))
            )
        except KeyError as exc:
            return 404, json.dumps({"success": False, "error": {"code": exc.args[0]}})
        except ValueError as exc:
            return 400, json.dumps({"success": False, "error": {"code": str(exc)}})
        if self.lose == method + parts.path:
            self.lose = ""
            msg = "timed out"
            raise TimeoutError(msg)
        return 200, json.dumps({"success": True, "result": result, "meta": {"after": None}})

    def answer(self, method: str, path: str, body: dict[str, Any], query: dict[str, str]) -> Any:
        waiting = [o for o in self.orders.values() if o["state"] in ("open", "pending")]
        match (method, path):
            case ("GET", "/v2/products/BTCUSD"):
                return LISTED
            case ("GET", "/v2/tickers/BTCUSD"):
                return {
                    "close": self.price,
                    "mark_price": str(self.price),
                    "timestamp": int(time.time() * 1e6),
                    "quotes": {"best_bid": str(self.price - 0.5), "best_ask": str(self.price)},
                }
            case ("GET", "/v2/wallet/balances"):
                return [
                    {
                        "asset_symbol": "USD",
                        "balance": str(self.balance),
                        "available_balance": str(self.balance - self.margin()),
                    }
                ]
            case ("GET", "/v2/wallet/transactions"):
                return self.payments[::-1]
            case ("GET", "/v2/profile"):
                return {"id": 5112346, "margin_mode": "cross"}  # whatever the truth is
            case ("GET", "/v2/positions/margined"):
                return [self.position()] if self.size else []
            case ("PUT", "/v2/users/margin_mode"):
                if body.get("subaccount_user_id") != "5112346":
                    raise ValueError("bad_schema")
                if self.margin_mode == body["margin_mode"]:
                    raise ValueError("same_margin_mode")
                if self.margin_mode != "portfolio":
                    self.margin_mode = body["margin_mode"]
                return {"id": "5112346", "margin_mode": self.margin_mode}
            case ("GET", "/v2/products/84/orders/leverage"):
                return {"leverage": str(self.lever)}
            case ("POST", "/v2/products/84/orders/leverage"):
                self.lever = body["leverage"]
                return {}
            case ("GET", "/v2/orders"):
                return waiting
            case ("GET", "/v2/orders/history"):
                return [o for o in self.orders.values() if o not in waiting][::-1]
            case ("POST", "/v2/orders"):
                return dict(self.take(body))
            case ("POST", "/v2/orders/bracket"):
                for part, kind in (
                    ("stop_loss_order", "stop_loss_order"),
                    ("take_profit_order", "take_profit_order"),
                ):
                    if part in body:
                        self.child(kind, body[part]["stop_price"])
                return {}
            case ("PUT", "/v2/orders/bracket") | ("PUT", "/v2/orders"):
                order = self.find(body["id"])
                order.update({k: v for k, v in body.items() if k not in ("id", "product_id")})
                return order
            case ("DELETE", "/v2/orders"):
                order = self.find(body["id"])
                order.update(state="cancelled", cancellation_reason="cancelled_by_user")
                return order
        if path.startswith("/v2/orders/client_order_id/"):
            name = path.rpartition("/")[2]
            for order in self.orders.values():
                if order.get("client_order_id") == name:
                    return order
            raise KeyError("open_order_not_found")
        raise AssertionError(f"{method} {path} is not an address Delta has")

    def find(self, number: int) -> dict[str, Any]:
        order = self.orders.get(number)
        if order is None or order["state"] not in ("open", "pending"):
            raise KeyError("open_order_not_found")
        return order

    def margin(self) -> float:
        return abs(self.size) * self.entry * 0.001 / self.lever

    def position(self) -> dict[str, Any]:
        way = 1 if self.size > 0 else -1
        return {
            "product_id": PRODUCT,
            "product_symbol": "BTCUSD",
            "size": self.size,
            "entry_price": str(self.entry),
            "margin": str(self.margin()),
            "mark_price": str(self.price),
            "liquidation_price": str(self.entry * (1 - way * (1 / self.lever - 0.0025))),
            "realized_funding": "0",
        }

    def record(self, **fields: Any) -> dict[str, Any]:
        order = {
            "id": self.next,
            "product_id": PRODUCT,
            "product_symbol": "BTCUSD",
            "state": "open",
            "stop_order_type": None,
            "reduce_only": False,
            "created_at": datetime.now(UTC).isoformat(),
            "average_fill_price": None,
            "margin_mode": self.margin_mode,
            **fields,
        }
        order["unfilled_size"] = order["size"]
        self.orders[self.next] = order
        self.next += 1
        return order

    def child(self, kind: str, price: str) -> None:
        self.record(
            size=abs(self.size),
            side="sell" if self.size > 0 else "buy",
            order_type="market_order",
            stop_order_type=kind,
            stop_price=price,
            reduce_only=True,
            bracket_order=True,
            state="pending",
        )

    def take(self, body: dict[str, Any]) -> dict[str, Any]:
        if (
            self.lever * self.balance < body["size"] * self.price * 0.001
            and not body["reduce_only"]
        ):
            raise ValueError("insufficient_margin")
        if "stop_price" in body and self.drops_guards:  # seen on the demo exchange
            body = {k: v for k, v in body.items() if not k.startswith("bracket")}
        order = self.record(**body)
        way = 1 if body["side"] == "buy" else -1
        reach = body["order_type"] == "market_order" or (
            way * (float(body["limit_price"]) - self.price) >= 0 and "stop_price" not in body
        )
        if "stop_price" in body:
            order["state"] = "pending"
        elif reach:
            self.fill(order, body["size"], self.price)
        elif body["time_in_force"] == "ioc":
            order.update(state="cancelled", cancellation_reason="ioc")
        return order

    def fill(self, order: dict[str, Any], size: int, price: float) -> None:
        way = 1 if order["side"] == "buy" else -1
        if str(order["reduce_only"]).lower() == "true":
            size = min(size, max(0, -way * self.size))
        order["unfilled_size"] -= size
        order["average_fill_price"] = str(price)
        order["state"] = "closed" if not order["unfilled_size"] else order["state"]
        was = self.size
        self.size += way * size
        fee = size * price * 0.001 * 0.0005
        order["paid_commission"] = str(float(order.get("paid_commission") or 0) + fee)
        order["updated_at"] = datetime.now(UTC).isoformat()
        self.pay("commission", -fee)
        if was * way < 0:
            made = -way * size * (price - self.entry) * 0.001
            order["meta_data"] = {
                "entry_price": str(self.entry),
                "avg_exit_price": str(price),
                "exit_price_with_size": [{"price": str(price), "size": str(size)}],
                "fills_pnl_with_margin": [
                    {"margin": str(size * self.entry * 0.001 / self.lever), "pnl": str(made)}
                ],
                "pnl": str(made),
            }
            self.pay("pnl", made)
        else:
            self.entry = (self.entry * abs(was) + price * size) / abs(self.size)
        if not self.size:
            for other in self.orders.values():
                if other.get("bracket_order") and other["state"] == "pending":
                    other.update(state="cancelled", cancellation_reason="position_closed")
        elif not was:
            for kind, name in (
                ("stop_loss_order", "stop_loss"),
                ("take_profit_order", "take_profit"),
            ):
                if price_ := order.get(f"bracket_{name}_price"):
                    self.child(kind, price_)

    def pay(self, kind: str, amount: float) -> None:
        self.balance += amount
        self.payments.append(
            {
                "uuid": f"u{len(self.payments)}",
                "transaction_type": kind,
                "amount": str(amount),
                "created_at": datetime.now(UTC).isoformat(),
            }
        )

    def moves_to(self, price: float) -> None:
        self.price = price
        for order in list(self.orders.values()):
            if order["state"] != "pending" or (not self.size and order["reduce_only"]):
                continue
            up = (order["stop_order_type"] == "stop_loss_order") == (order["side"] == "buy")
            if (price - float(order["stop_price"])) * (1 if up else -1) >= 0:
                self.fill(order, order["unfilled_size"], price)


LISTED = {
    "id": PRODUCT,
    "symbol": "BTCUSD",
    "contract_type": "perpetual_futures",
    "notional_type": "vanilla",
    "tick_size": "0.1",
    "contract_value": "0.001",
    "default_leverage": "10.0",
    "initial_margin": "0.5",
    "maintenance_margin": "0.25",
    "max_leverage_notional": "100000",
    "ui_config": {"leverage_slider_values": [1, 10, 25, 50, 100]},
    "product_specs": {"isolated_liq_penalty_factor": 0.0005, "rate_exchange_interval": 28800},
}


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(delta_account, "current", lambda n: os.environ.get(n, ""))
    for one in (*ACCOUNTS.values(), delta_account.STOP):
        monkeypatch.setenv(one.key, f"key-of-{one.key}")
        monkeypatch.setenv(one.secret, "not-a-secret")


@pytest.fixture
def exchange() -> FakeDelta:
    return FakeDelta()


def make(name: Any, exchange: FakeDelta, tmp_path: Path) -> AccountBook:
    return AccountBook(
        name,
        root=tmp_path / f"delta-{name}",
        client=DeltaClient(ACCOUNTS[name], send=exchange),
        kill_switch=KillSwitch(tmp_path / "KILL", tmp_path / "kill.jsonl"),
        governor=Governor(1000),
    )


@pytest.fixture
def demo(exchange: FakeDelta, tmp_path: Path) -> AccountBook:
    return make("demo", exchange, tmp_path)


@pytest.fixture
def real(exchange: FakeDelta, tmp_path: Path) -> AccountBook:
    book = make("real", exchange, tmp_path)
    book.tested.parent.mkdir(parents=True, exist_ok=True)
    book.tested.write_text("{}")
    return book


count = 0


def send(
    book: AccountBook, side: str = "buy", quantity: int = 3, kind: str = "now", **more: Any
) -> str:
    global count
    count += 1
    said = book.review(Asked(KEY, side, quantity, kind, **{"leverage": 10, **more}))
    return book.place(f"ticket-{count}", said["pass"])


# --- the keys ------------------------------------------------------------------------------


def test_each_key_goes_only_to_its_own_address(
    exchange: FakeDelta, demo: AccountBook, real: AccountBook
) -> None:
    send(demo)
    assert exchange.hosts == {DEMO_HOST}
    assert exchange.keys == {"key-of-Delta_Demo_Key"}
    exchange.hosts.clear()
    exchange.keys.clear()
    real.refresh()
    assert exchange.hosts == {"https://api.india.delta.exchange"}
    assert exchange.keys == {"key-of-Delta_Exchange_Key"}


def test_a_redirect_is_not_followed() -> None:
    handler: Any = http.NoRedirect()
    assert handler.redirect_request(None, None, 302, "", {}, "https://elsewhere.example") is None


def test_the_signature_is_over_what_delta_asks_for(monkeypatch: pytest.MonkeyPatch) -> None:
    import hashlib
    import hmac

    monkeypatch.setattr(time, "time", lambda: 1_700_000_000.9)
    asked: list[Any] = []

    def record(*args: Any) -> tuple[int, str]:
        asked.append(args)
        return 200, '{"success":true,"result":[]}'

    client = DeltaClient(ACCOUNTS["demo"], send=record)
    client.call("DELETE", "/v2/orders", query={"a": 1}, body={"id": 5})
    _, address, headers, body = asked[0]
    assert address == f"{DEMO_HOST}/v2/orders?a=1"
    text = b'DELETE1700000000/v2/orders?a=1{"id":5}'
    assert body == b'{"id":5}'
    assert headers["signature"] == hmac.new(b"not-a-secret", text, hashlib.sha256).hexdigest()


def test_a_key_refused_for_its_address_says_what_to_do(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    code = {"code": "ip_not_whitelisted_for_api_key", "context": {"client_ip": "203.0.113.7"}}
    exchange.refuse = (401, {"success": False, "error": code})
    demo.refresh()
    assert "Add 203.0.113.7 to the key's allowed addresses" in demo.view()["account"]["problem"]


@pytest.mark.parametrize("reply", [(502, "<html>"), (500, '{"success":false}'), (200, "not json")])
def test_an_unclear_answer_is_never_a_refusal(reply: tuple[int, str]) -> None:
    client = DeltaClient(ACCOUNTS["demo"], send=lambda *_: reply)
    with pytest.raises(BrokerUnreachable):
        client.call("POST", "/v2/orders", body={})


def test_prices_are_written_to_the_step() -> None:
    assert priced(50_000.0, 0.1) == "50000.0"
    assert priced(0.00001234, 0.00000001) == "0.00001234"
    assert priced(1234.0, 1.0) == "1234"


# --- the switch ------------------------------------------------------------------------------


def test_real_money_is_off_until_the_phrase_is_typed(
    exchange: FakeDelta, real: AccountBook
) -> None:
    with pytest.raises(Refused, match="switched off"):
        send(real)
    with pytest.raises(Refused, match="Type REAL MONEY"):
        real.switch_on("real money")
    real.switch_on(PHRASE)
    send(real)
    assert exchange.size == 3


def test_a_restart_switches_it_off_and_closing_still_works(
    exchange: FakeDelta, real: AccountBook, tmp_path: Path
) -> None:
    real.switch_on(PHRASE)
    send(real)
    again = make("real", exchange, tmp_path)
    assert not again.on
    again.refresh()
    assert again.view()["positions"][0]["quantity"] == 3
    with pytest.raises(Refused, match="switched off"):
        send(again)
    again.close(KEY)
    assert exchange.size == 0


def test_it_ends_at_midnight_in_india(
    exchange: FakeDelta, tmp_path: Path, real: AccountBook
) -> None:
    now = [datetime(2026, 12, 25, 18, 0, tzinfo=UTC)]  # 11:30 pm
    real.now = lambda: now[0]
    real.switch_on(PHRASE)
    assert real.view()["account"]["on"]
    now[0] = datetime(2026, 12, 25, 18, 30, tzinfo=UTC)
    assert not real.view()["account"]["on"]
    real.step()
    assert "switched itself off" in real.view()["notes"][-1]["text"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda b, x: b.tested.unlink(), "passed test on the demo account"),
        (lambda b, x: setattr(x, "margin_mode", "portfolio"), "isolated"),
        (lambda b, x: b.oms.kill_switch.trip("test"), "kill switch"),
        (lambda b, x: setattr(x, "down", True), "did not answer"),
    ],
)
def test_what_keeps_it_from_switching_on(
    exchange: FakeDelta, real: AccountBook, change: Any, why: str
) -> None:
    change(real, exchange)
    with pytest.raises(Refused, match=why):
        real.switch_on(PHRASE)
    assert not real.on


def test_the_stop_program_needs_its_own_key(
    real: AccountBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("Delta_Stop_Key", "")
    with pytest.raises(Refused, match="Delta_Stop_Key"):
        real.switch_on(PHRASE)


def test_no_agent_can_switch_it_on_or_place(
    real: AccountBook, demo: AccountBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.constitution import NotAllowed

    said = demo.review(Asked(KEY, "buy", 1, "now"))
    monkeypatch.setattr(usage, "agent_run", lambda: ("trader", "run-1"))
    with pytest.raises(NotAllowed):
        real.switch_on(PHRASE)
    with pytest.raises(NotAllowed):
        demo.place("ticket-agent", said["pass"])


# --- orders ------------------------------------------------------------------------------------


def test_the_first_press_sends_nothing(exchange: FakeDelta, demo: AccountBook) -> None:
    said = demo.review(Asked(KEY, "buy", 100, "limit", price=49_000, stop=48_000, leverage=10))
    assert not exchange.orders
    assert said["value"] == pytest.approx(100 * 49 * 85)
    assert said["margin"] == pytest.approx(100 * 4.9 * 85)
    assert said["liquidation"] == pytest.approx(49_000 * (1 - 0.1 + 0.0025))
    assert said["worst"] == pytest.approx(100 * 1.0 * 85 + 2 * said["fee"])


def test_a_pass_works_once_and_not_for_long(
    exchange: FakeDelta, demo: AccountBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    said = demo.review(Asked(KEY, "buy", 1, "now", leverage=10))
    coid = demo.place("ticket-once", said["pass"])
    assert demo.place("ticket-once", said["pass"]) == coid
    with pytest.raises(Refused, match="too old"):
        demo.place("ticket-twice", said["pass"])
    said = demo.review(Asked(KEY, "buy", 1, "now", leverage=10))
    monkeypatch.setattr(real_book, "PASS_S", -1)
    late = demo.review(Asked(KEY, "buy", 1, "now", leverage=10))
    with pytest.raises(Refused, match="too old"):
        demo.place("ticket-late", late["pass"])
    assert exchange.size == 1


def test_no_stop_or_target_unless_asked(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo)
    assert not any("bracket" in k for o in exchange.orders.values() for k in o)
    assert [o["role"] for o in demo.view()["orders"]] == []


def test_delta_holds_the_stop_and_target(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo, stop=49_000, target=52_000)
    shown = {o["role"]: o["price"] for o in demo.view()["orders"]}
    assert shown == {"stop": 49_000, "target": 52_000}
    exchange.moves_to(48_900)
    demo.refresh()
    assert demo.view()["positions"] == []
    assert demo.view()["orders"] == []
    assert demo.view()["notes"][-1]["text"].startswith("Stop hit. Sold 3 BTCUSD")


def test_an_order_is_never_left_without_the_stop_it_was_given(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    with pytest.raises(Refused, match="so it was cancelled"):
        send(demo, kind="stop", price=51_000, stop=50_000)
    assert demo.view()["orders"] == []
    send(demo, kind="stop", price=51_000)
    assert len(demo.view()["orders"]) == 1


def test_a_filled_order_whose_stop_was_dropped_gets_it_at_once(
    exchange: FakeDelta, demo: AccountBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = exchange.take

    def forgetful(body: dict[str, Any]) -> dict[str, Any]:
        return take({k: v for k, v in body.items() if not k.startswith("bracket")})

    monkeypatch.setattr(exchange, "take", forgetful)
    send(demo, stop=49_000)
    assert [(o["role"], o["price"]) for o in demo.view()["orders"]] == [("stop", 49_000)]


def test_a_dropped_stop_leaves_the_stop_of_an_open_position_alone(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    send(demo, stop=49_000)
    with pytest.raises(Refused, match="so it was cancelled"):
        send(demo, kind="stop", price=51_000, stop=50_500)
    assert [(o["role"], o["price"]) for o in demo.view()["orders"]] == [("stop", 49_000)]


def test_the_account_is_on_isolated_margin_before_anything_opens(
    exchange: FakeDelta, demo: AccountBook, real: AccountBook
) -> None:
    exchange.margin_mode = "cross"
    demo.refresh()
    assert exchange.margin_mode == "cross"  # looking changes nothing
    send(demo, kind="limit", price=49_000)
    assert exchange.margin_mode == "isolated"
    exchange.margin_mode = "cross"
    real.refresh()
    assert exchange.margin_mode == "cross"
    real.switch_on(PHRASE)
    assert exchange.margin_mode == "isolated"


def test_an_order_on_cross_margin_does_not_stay(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo, kind="limit", price=49_000)
    exchange.margin_mode = "cross"  # changed at Delta, behind the page
    with pytest.raises(Refused, match="so the order was cancelled"):
        send(demo, kind="limit", price=48_000)
    assert [o["price"] for o in demo.view()["orders"]] == [49_000]
    send(demo, kind="limit", price=48_000)
    exchange.margin_mode = "cross"
    with pytest.raises(Refused, match="CROSS margin"):
        send(demo)


def test_the_kill_switch_cancels_what_could_open_and_keeps_the_stop(
    exchange: FakeDelta, real: AccountBook
) -> None:
    real.switch_on(PHRASE)
    send(real, stop=48_000)
    send(real, kind="limit", price=49_000)
    real.oms.kill_switch.trip("test")
    real.refresh()
    assert not real.on
    assert [o["role"] for o in real.view()["orders"]] == ["stop"]
    assert exchange.size == 3
    real.close(KEY)
    assert exchange.size == 0


def test_closed_trades_come_from_deltas_own_record(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo, quantity=4)
    exchange.moves_to(51_000)
    send(demo, side="sell", quantity=1)
    demo.protect(KEY, "stop", 50_500)
    exchange.moves_to(50_400)
    stopped, part = demo.closed()
    assert (part["way"], part["quantity"], part["how"]) == ("long", 1, "close")
    assert (part["entry"], part["exit"]) == (50_000, 51_000)
    assert part["made"] == pytest.approx(1_000 * 0.001 * 85)
    # Its own fee, and a quarter of what getting in cost.
    assert part["costs"] == pytest.approx((51_000 + 50_000) * 0.001 * 0.0005 * 85)
    assert part["net"] == pytest.approx(part["made"] - part["costs"])
    assert part["margin"] == pytest.approx(5 * 85)
    assert (stopped["quantity"], stopped["how"], stopped["funding"]) == (3, "stop", None)
    assert stopped["opened"] == part["opened"] < part["closed"] <= stopped["closed"]
    before = len(exchange.calls)
    assert demo.closed() == [stopped, part]
    assert len(exchange.calls) == before + 1  # only what is new is asked for


def test_changing_one_guard_of_a_waiting_order_keeps_the_other(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    send(demo, kind="limit", price=49_000, stop=48_000, target=52_000)
    number = demo.view()["orders"][0]["id"]
    demo.move(number, stop=48_500)
    order = demo.view()["orders"][0]
    assert (order["role"], order["stop"], order["target"]) == ("entry", 48_500, 52_000)
    demo.move(number, clear=("target",))
    assert (demo.view()["orders"][0]["stop"], demo.view()["orders"][0]["target"]) == (48_500, None)
    demo.move(number, price=49_100)
    assert demo.view()["orders"][0]["price"] == 49_100
    demo.cancel(number)
    assert demo.view()["orders"] == []


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda b: b.switch_off(), "switched off"),
        (lambda b: b.oms.kill_switch.trip("test"), "no longer waiting"),
        (lambda b: b.day.update(stopped=True), "no longer waiting"),
    ],
)
def test_a_waiting_entry_cannot_be_moved_when_nothing_may_open(
    exchange: FakeDelta, real: AccountBook, change: Any, why: str
) -> None:
    real.switch_on(PHRASE)
    send(real, kind="limit", price=45_000, stop=44_000)
    number = real.view()["orders"][0]["id"]
    change(real)
    with pytest.raises(Refused, match=why):
        real.move(number, price=50_100)
    assert exchange.size == 0
    if why == "no longer waiting":
        return
    assert real.view()["orders"][0]["price"] == 45_000
    real.move(number, stop=44_500)
    assert real.view()["orders"][0]["stop"] == 44_500
    real.cancel(number)
    assert real.view()["orders"] == []


def test_moving_an_order_is_not_a_new_order(exchange: FakeDelta, demo: AccountBook) -> None:
    demo.set_limits(Limits(orders=1))
    send(demo, kind="limit", price=45_000)
    demo.move(demo.view()["orders"][0]["id"], price=45_100)
    assert demo.view()["orders"][0]["price"] == 45_100


def test_a_stop_on_an_open_position_moves_and_comes_off(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    send(demo)
    with pytest.raises(Refused, match="below the price"):
        demo.protect(KEY, "stop", 50_500)
    demo.protect(KEY, "stop", 49_000)
    demo.protect(KEY, "stop", 49_500)
    assert [o["price"] for o in demo.view()["orders"]] == [49_500]
    demo.protect(KEY, "stop", None)
    assert demo.view()["orders"] == []


def test_the_market_order_never_pays_more_than_was_shown(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    said = demo.review(Asked(KEY, "buy", 1, "now", leverage=10))
    exchange.price = 51_000
    demo.place("ticket-moved", said["pass"])
    assert exchange.size == 0
    assert "moved away" in demo.view()["notes"][-1]["text"]


def test_leverage_is_set_at_delta_and_not_changed_under_a_position(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    send(demo, leverage=50)
    assert exchange.lever == 50
    with pytest.raises(Refused, match="is at 50x"):
        send(demo, leverage=10)
    with pytest.raises(Refused, match="up to 200x"):
        send(demo, leverage=201)


def test_closing_only_reduces(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo)
    with pytest.raises(Refused, match="Close them first"):
        send(demo, side="sell", quantity=4)
    send(demo, side="sell", quantity=1)
    assert exchange.size == 2
    demo.close(KEY)
    assert exchange.size == 0
    assert all(o["reduce_only"] for o in exchange.orders.values() if o["side"] == "sell")
    demo.close(KEY)
    assert exchange.size == 0


def test_delta_saying_no_is_shown_in_words(exchange: FakeDelta, demo: AccountBook) -> None:
    exchange.balance = 1.0
    with pytest.raises(Refused, match="not enough free margin"):
        send(demo, quantity=900)


# --- when the answer is lost ----------------------------------------------------------------------


def test_a_lost_answer_is_looked_up_and_never_sent_again(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    exchange.lose = "POST/v2/orders"
    send(demo)
    assert exchange.size == 3
    assert not demo.oms.unresolved()
    assert exchange.calls.count(("POST", "/v2/orders")) == 1


def test_an_order_of_unknown_fate_holds_new_ones_back(
    exchange: FakeDelta, demo: AccountBook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send(demo)
    answer = exchange.answer

    def hidden(method: str, path: str, body: Any, query: Any) -> Any:
        if method == "POST" and path == "/v2/orders" and not body["reduce_only"]:
            raise TimeoutError
        return answer(method, path, body, query)

    monkeypatch.setattr(exchange, "answer", hidden)
    with pytest.raises(Refused, match="Do not send it again"):
        send(demo)
    assert demo.view()["account"]["unsure"] == 1
    with pytest.raises(Refused, match="has not said yet"):
        send(demo)
    demo.close(KEY)
    assert exchange.size == 0
    again = make("demo", exchange, tmp_path)
    again.refresh()
    assert again.oms.unresolved()
    monkeypatch.setattr(again.oms, "absent_after", 0.0)
    again.refresh()
    assert not again.oms.unresolved()


def test_no_new_order_while_delta_is_down(exchange: FakeDelta, demo: AccountBook) -> None:
    said = demo.review(Asked(KEY, "buy", 1, "now", leverage=10))
    exchange.down = True
    with pytest.raises(Refused, match="did not answer"):
        demo.place("ticket-down", said["pass"])


# --- limits -----------------------------------------------------------------------------------------


def test_no_limit_to_begin_with_then_the_operators_own(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    assert set(demo.view()["limits"].values()) == {None}
    demo.set_limits(Limits(order=5_000))
    with pytest.raises(Refused, match="Your limit is ₹5,000"):
        send(demo)
    demo.set_limits(Limits(position=17_000))
    send(demo)
    with pytest.raises(Refused, match="in one symbol"):
        send(demo)
    demo.set_limits(Limits(orders=1))
    with pytest.raises(Refused, match="1 new orders a day"):
        send(demo)


def test_the_loss_limit_switches_real_money_off(exchange: FakeDelta, real: AccountBook) -> None:
    real.switch_on(PHRASE)
    real.set_limits(Limits(loss=400))
    send(real)
    send(real, kind="limit", price=45_000)
    exchange.moves_to(48_000)  # 3 contracts lose $6, or ₹510
    real.refresh()
    assert not real.on
    assert [o for o in real.view()["orders"] if o["role"] == "entry"] == []
    assert exchange.size == 3, "closing is the operator's choice"
    with pytest.raises(Refused, match="loss limit"):
        real.switch_on(PHRASE)
    real.close(KEY)
    assert exchange.size == 0


def test_todays_result_counts_trading_and_not_deposits(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    exchange.pay("deposit", 500.0)
    exchange.pay("withdrawal", -100.0)
    exchange.pay("a_new_credit", 9.0)
    exchange.pay("a_new_charge", -2.0)
    exchange.pay("pnl", 10.0)
    demo.refresh()
    assert demo.view()["settled"] == pytest.approx(8.0 * 85)


def test_a_position_kept_over_midnight_starts_the_day_from_zero(
    exchange: FakeDelta, demo: AccountBook
) -> None:
    now = [datetime.now(UTC)]
    demo.now = lambda: now[0]
    send(demo)
    demo.view()
    demo.step()
    exchange.price = 51_000
    now[0] += timedelta(days=1)
    demo.step()
    held = demo.view()["positions"][0]
    made = (held["mark"] - held["average"]) * held["quantity"] * held["worth"]
    assert made == pytest.approx(3 * 85)
    assert demo.view()["settled"] + made == pytest.approx(0)


# --- the emergency stop -------------------------------------------------------------------------------


def test_the_stop_program_empties_the_account(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo, stop=49_000)
    send(demo, kind="limit", price=45_000)
    client = DeltaClient(delta_account.STOP, send=exchange)
    exchange.keys.clear()
    assert delta_stop.empty(client, sleep=lambda _: None)
    assert exchange.size == 0
    assert exchange.keys == {"key-of-Delta_Stop_Key"}
    demo.refresh()
    assert demo.view()["orders"] == []


def test_the_stop_program_says_when_it_could_not(exchange: FakeDelta, demo: AccountBook) -> None:
    send(demo)
    exchange.down = True
    said: list[str] = []
    client = DeltaClient(ACCOUNTS["demo"], send=exchange)
    assert not delta_stop.empty(client, say=said.append, sleep=lambda _: None)
    assert len(said) == delta_stop.ROUNDS


# --- the test real money waits for ----------------------------------------------------------------------


def test_the_demo_check_passes_on_an_exchange_that_behaves(
    exchange: FakeDelta, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        account_check, "switch_of", lambda _: KillSwitch(tmp_path / "K", tmp_path / "k")
    )
    exchange.margin_mode = "cross"
    check = account_check.Check(
        tmp_path, send=exchange, sleep=lambda _: exchange.moves_to(exchange.price - 1)
    )
    check.run()
    assert exchange.size == 0
    assert exchange.hosts == {DEMO_HOST}
    assert "a stop that is hit closes the position" in check.passed


def test_the_demo_check_leaves_an_account_in_use_alone(
    exchange: FakeDelta, demo: AccountBook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    send(demo)
    monkeypatch.setattr(
        account_check, "switch_of", lambda _: KillSwitch(tmp_path / "K", tmp_path / "k")
    )
    with pytest.raises(Refused, match="already has"):
        account_check.Check(tmp_path / "check", send=exchange, sleep=lambda _: None).run()
    assert exchange.size == 3


# --- the routes -------------------------------------------------------------------------------------------


@pytest.fixture
def web(
    real: AccountBook, demo: AccountBook, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setattr(desk, "_ACCOUNTS", {"real": real, "demo": demo})
    app = FastAPI()
    app.include_router(manual_routes.router)
    with TestClient(app) as client:
        yield client


def test_the_page_reviews_then_places(web: TestClient, exchange: FakeDelta) -> None:
    order = {"key": KEY, "side": "buy", "quantity": 2, "kind": "now", "leverage": 10}
    refused = web.post("/api/manual/delta/real/review", json=order)
    assert refused.status_code == 409
    assert "switched off" in refused.json()["detail"]
    said = web.post("/api/manual/delta/demo/review", json=order).json()
    body = {"ticket": "ticket-web-1", "token": said["pass"]}
    book = web.post("/api/manual/delta/demo/order", json=body).json()
    assert book["positions"][0]["quantity"] == 2
    assert book["account"]["name"] == "demo"
    assert web.get("/api/manual/delta/other/book").status_code == 422
    terms = web.get("/api/manual/delta/demo/instrument", params={"key": KEY}).json()
    assert terms["tick"] == 0.1
    assert not web.get("/api/manual/delta/demo/instrument", params={"key": "NSE:TCS"}).json()["ok"]


def test_no_key_or_secret_reaches_the_page(web: TestClient) -> None:
    for name in ("real", "demo"):
        text = web.get(f"/api/manual/delta/{name}/book").text
        assert "key-of" not in text
        assert "not-a-secret" not in text


def test_a_refusal_keeps_its_code() -> None:
    assert Refusal("some_new_code", {}, 400).code == "some_new_code"
    assert str(Refusal("some_new_code", {}, 400)) == "Delta refused it: some new code"
    assert TESTED.startswith("check-")
