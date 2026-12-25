"""Real-money share trading at the three Indian brokers (ADR-281), each against the
same pretend exchange. Nothing here reaches a broker."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any, get_args

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eulerlab.api import manual_routes
from eulerlab.broker import shares as broker_shares
from eulerlab.broker.shares import AngelPort, KitePort, Name, ShareBroker, Terms
from eulerlab.deploy.broker_stop import empty
from eulerlab.live import options
from eulerlab.manual import broker_check, desk, shares
from eulerlab.manual.book import Limits, Refused
from eulerlab.manual.instruments import Instrument, NotTradable
from eulerlab.manual.real import PHRASE, Asked
from eulerlab.manual.shares import ShareBook
from eulerlab.oms.broker import BrokerRejected, BrokerUnreachable
from eulerlab.oms.ems import Governor
from eulerlab.oms.killswitch import KillSwitch
from fake_shares import NUMBERS, AngelWords, Exchange, Prices, Row, port_for

KEY = "NSE:SBIN"
_COUNT = iter(range(10_000_000, 99_999_999))


def look_up(key: str) -> Instrument:
    name = key.partition(":")[2]
    if name not in NUMBERS:
        msg = f"{name} is not on the list"
        raise NotTradable(msg)
    return Instrument(key, 0.05, fund=name.endswith("BEES"))


@pytest.fixture
def x() -> Exchange:
    return Exchange()


@pytest.fixture(autouse=True)
def _ready(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every login is there, and Dhan's list knows the pretend shares."""
    for port in (broker_shares.DhanPort, broker_shares.KitePort, broker_shares.AngelPort):
        monkeypatch.setattr(port, "missing", lambda self: [])

    def contract(key: str) -> options.Contract | None:
        number = NUMBERS.get(key.partition(":")[2])
        return options.Contract(number, "NSE_EQ", "ES", 1, 0.05) if number else None

    monkeypatch.setattr(options, "contract", contract)


def make(name: Name, x: Exchange, root: Path) -> ShareBook:
    folder = root / name
    folder.mkdir(exist_ok=True)
    (folder / shares.CHECKED).write_text("{}")
    return ShareBook(
        name,
        root=folder,
        hub=Prices(x),
        port=port_for(name, x),
        kill_switch=KillSwitch(folder / "KILL", folder / "kill.jsonl"),
        governor=Governor(1000),
        look_up=look_up,
        now=lambda: x.now,
        sleep=lambda _: None,
    )


@pytest.fixture(params=["dhan", "zerodha", "angel"])
def book(request: pytest.FixtureRequest, x: Exchange, tmp_path: Path) -> Iterator[ShareBook]:
    book = make(request.param, x, tmp_path)
    book.switch_on(PHRASE)
    yield book


def turn(book: ShareBook, times: int = 1) -> None:
    """What the thread does when a reading is due."""
    for _ in range(times):
        book._soon = True
        book.step()


def send(book: ShareBook, side: str = "buy", size: int = 10, kind: str = "now", **more: Any) -> str:
    more.setdefault("product", "intraday")
    told = book.review(Asked(KEY, side, size, kind, **more))
    return book.place(f"ticket-{next(_COUNT)}", told["pass"])


def said(book: ShareBook) -> str:
    return " | ".join(n["text"] for n in book.notes)


# --- opening ----------------------------------------------------------------------------------


def test_a_buy_fills_and_shows_as_a_position(book: ShareBook, x: Exchange) -> None:
    send(book)
    [row] = x.rows
    assert (row.side, row.quantity, row.product, row.trigger) == ("buy", 10, "intraday", 0)
    assert 800 < row.price <= 800 * 1.002  # a capped limit, never a market order
    [held] = book.view()["positions"]
    assert (held["key"], held["quantity"], held["product"]) == (KEY, 10, "intraday")
    assert held["average"] == pytest.approx(800)
    assert not book._odd


def test_nothing_opens_until_the_phrase_is_typed(x: Exchange, tmp_path: Path) -> None:
    book = make("dhan", x, tmp_path)
    with pytest.raises(Refused, match="switched off"):
        send(book)
    with pytest.raises(Refused, match="Type REAL MONEY"):
        book.switch_on("yes")
    book.checked.unlink()
    with pytest.raises(Refused, match="broker-check BROKER=dhan"):
        book.switch_on(PHRASE)
    assert not x.rows


def test_one_press_is_one_order(book: ShareBook, x: Exchange) -> None:
    told = book.review(Asked(KEY, "buy", 1, "now", product="intraday"))
    first = book.place("the-same-press", told["pass"])
    assert book.place("the-same-press", told["pass"]) == first
    with pytest.raises(Refused, match="too old"):
        book.place("another-press", told["pass"])
    assert x.sent == 1


def test_a_lost_answer_is_looked_up_and_not_sent_again(book: ShareBook, x: Exchange) -> None:
    x.lose = True
    send(book)  # the list read straight after shows it
    assert x.sent == 1 and x.held() == 10


def test_new_orders_wait_while_one_is_unknown(
    book: ShareBook, x: Exchange, monkeypatch: pytest.MonkeyPatch
) -> None:
    x.lose = True
    orders = book.port.orders
    monkeypatch.setattr(book.port, "orders", list)
    with pytest.raises(Refused, match="Do not send it again"):
        send(book)
    with pytest.raises(Refused, match="has not said yet"):
        send(book)
    monkeypatch.setattr(book.port, "orders", orders)
    turn(book)
    assert not book._unsure() and x.sent == 1


def test_yesterdays_unknown_order_does_not_hold_up_today(book: ShareBook, x: Exchange) -> None:
    x.lose = True
    orders, book.port.orders = book.port.orders, list  # type: ignore[method-assign]
    with pytest.raises(Refused):
        send(book)
    book.port.orders = orders  # type: ignore[method-assign]
    x.rows.clear()
    x.now += timedelta(days=1)
    turn(book)
    book.switch_on(PHRASE)
    send(book)
    assert x.held() == 10


@pytest.mark.parametrize(
    ("asked", "why"),
    [
        (Asked(KEY, "sell", 5, "now", product="delivery"), "cannot sell shares you do not hold"),
        (Asked(KEY, "buy", 5, "now", product="carry"), "not offered"),
        (Asked(KEY, "buy", 5, "now", leverage=5, product="intraday"), "decides the margin"),
        (Asked(KEY, "buy", 5000, "now", product="delivery"), "free there"),
        (Asked(KEY, "buy", 5, "stop", price=700, product="intraday"), "goes above the price"),
        (Asked(KEY, "buy", 5, "now", stop=900, product="intraday"), "below the entry"),
        (Asked("DELTA:BTCUSD", "buy", 5, "now", product="intraday"), "Only NSE"),
        (Asked("OPT:NIFTY:2026-12-29:26000:CE", "buy", 75, "now"), "Only NSE"),
    ],
)
def test_what_is_refused_before_it_is_sent(
    book: ShareBook, x: Exchange, asked: Asked, why: str
) -> None:
    with pytest.raises(Refused, match=why):
        book.review(asked)
    assert x.sent == 0


def test_closed_market_and_late_prices(book: ShareBook, x: Exchange) -> None:
    book.hub.late = True  # type: ignore[attr-defined]
    with pytest.raises(Refused, match="Prices are late"):
        send(book)
    x.now += timedelta(hours=4, minutes=45)  # 3:15 pm
    book.hub.late = False  # type: ignore[attr-defined]
    with pytest.raises(Refused, match="Too late for an intraday trade"):
        send(book)
    send(book, product="delivery")
    x.now += timedelta(hours=1)
    for side in ("buy", "sell"):
        with pytest.raises(Refused, match="market is closed"):
            send(book, side, product="delivery")
    with pytest.raises(Refused, match="market is closed"):
        book.close(KEY)


def test_the_operators_limits(book: ShareBook, x: Exchange) -> None:
    assert book.limits == Limits()  # none is preset
    book.set_limits(Limits(order=5000))
    with pytest.raises(Refused, match="Your limit is ₹5,000"):
        send(book)
    book.set_limits(Limits(position=12_000))
    send(book, "buy", 10)
    with pytest.raises(Refused, match="in one symbol"):
        send(book, "buy", 10)
    book.set_limits(Limits(orders=1))
    with pytest.raises(Refused, match="1 new orders a day"):
        send(book)
    send(book, "sell", 10)  # a close is never counted
    assert x.held() == 0


def test_the_brokers_refusal_is_told(book: ShareBook, x: Exchange) -> None:
    x.refuse = "order from an address that is not registered"
    with pytest.raises(Refused, match="not registered"):
        send(book)
    assert not book._unsure()


def test_what_does_not_fill_at_once_is_cancelled(book: ShareBook, x: Exchange) -> None:
    x.most = 4
    send(book)
    x.now += timedelta(seconds=6)
    turn(book, 2)
    assert x.held() == 4 and not x.waiting()
    assert "not all of the order filled" in said(book)


# --- the stop and the target -------------------------------------------------------------------


def test_the_stop_goes_to_the_broker_once_it_fills(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0, target=820.0)
    turn(book)
    [stop] = x.waiting()
    assert (stop.side, stop.quantity, stop.trigger) == ("sell", 10, 790)
    assert stop.price < 790  # room past the trigger, so that it fills
    roles = {o["role"]: o for o in book.view()["orders"]}
    assert roles["stop"]["price"] == 790 and roles["target"]["price"] == 820
    x.price(789.0)
    turn(book, 2)
    assert x.held() == 0 and not x.waiting() and not book.guards
    assert "Stop hit. Sold 10 SBIN" in said(book)


def test_the_target_takes_the_stop_off_before_it_sells(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0, target=820.0)
    turn(book)
    x.price(820.0)
    book.step()
    assert x.held() == 0 and not x.waiting()
    assert [r.state for r in x.rows] == ["complete", "cancelled", "complete"]
    turn(book, 2)
    assert "Target hit. Sold 10 SBIN at 820" in said(book)
    assert not book.guards and x.sent == 3


def test_nothing_is_sold_while_the_stop_may_still_be_there(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    book.port.drop = lambda row: None  # type: ignore[method-assign]
    with pytest.raises(Refused, match="has not confirmed that the stop is off"):
        book.close(KEY)
    assert x.sent == 2 and x.held() == 10


def test_a_stop_that_fills_as_it_is_cancelled_sells_once(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    drop = book.port.drop

    def late(row: Any) -> None:
        x.price(789.0)
        drop(row)

    book.port.drop = late  # type: ignore[method-assign]
    book.close(KEY)
    assert x.held() == 0 and x.sent == 2


def test_no_stop_is_sent_while_the_positions_lag(book: ShareBook, x: Exchange) -> None:
    send(book)
    book.protect(KEY, "stop", 790.0)
    x.price(789.0)  # it fills, and the positions do not show it yet
    x.nets()
    x.slow_positions, x._seen = True, {("SBIN", "intraday"): (10, 800.0)}
    turn(book, 3)
    assert x.sent == 2  # a second stop here would have opened a short
    x.slow_positions = False
    turn(book, 2)
    assert x.held() == 0 and x.sent == 2 and not book.guards


def test_part_fills_grow_the_stop(book: ShareBook, x: Exchange) -> None:
    x.most = 4
    send(book, kind="limit", price=800.0, stop=790.0)
    turn(book)
    assert [r.quantity for r in x.waiting() if r.trigger] == [4]
    x.most = None
    x.match()
    turn(book, 2)
    assert [r.quantity for r in x.waiting()] == [10]


def test_a_stop_the_broker_refuses_is_said_once_and_loudly(book: ShareBook, x: Exchange) -> None:
    x.refuse_stops = "trigger price is outside the day's range"
    send(book, stop=790.0)
    turn(book, 4)
    assert x.sent == 2
    assert "SBIN has NO STOP" in said(book) and "outside the day's range" in said(book)
    assert "NO STOP" in book.view()["positions"][0]["no_stop"]
    x.refuse_stops = ""
    book.protect(KEY, "stop", 791.0)
    assert [r.trigger for r in x.waiting()] == [791]


def test_a_stop_cancelled_in_the_brokers_app_stays_off(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    x.waiting()[0].state = "cancelled"
    turn(book, 3)
    assert x.sent == 2 and "NO STOP" in said(book)


def test_the_stop_moves_and_comes_off(book: ShareBook, x: Exchange) -> None:
    send(book)
    book.protect(KEY, "stop", 790.0)
    [stop] = x.waiting()
    book.move(stop.id, price=795.0)
    assert (stop.trigger, len(x.waiting())) == (795, 1)
    assert stop.price == pytest.approx(795 * 0.99, abs=0.06)
    with pytest.raises(Refused, match="below the price now"):
        book.protect(KEY, "stop", 900.0)
    book.cancel(stop.id)
    turn(book, 2)
    assert not x.waiting() and not book.guards and x.held() == 10


def test_the_target_moves_and_comes_off(book: ShareBook, x: Exchange) -> None:
    send(book, target=820.0)
    turn(book)
    row = next(o for o in book.view()["orders"] if o["role"] == "target")
    book.move(row["id"], price=830.0)
    assert book.view()["orders"][0]["price"] == 830
    book.cancel(row["id"])
    assert not book.view()["orders"] and not x.waiting()


def test_older_shares_are_not_covered_by_a_new_orders_stop(book: ShareBook, x: Exchange) -> None:
    x.holdings["SBIN"] = (100, 500.0)
    send(book, size=5, product="delivery", stop=790.0, target=820.0)
    turn(book)
    assert [r.quantity for r in x.waiting()] == [5]
    x.price(820.0)
    book.step()
    turn(book, 2)
    assert x.held(product="delivery") == 100 and not x.waiting() and not book.guards


def test_a_stop_ends_with_the_day(book: ShareBook, x: Exchange) -> None:
    send(book, product="delivery", stop=790.0)
    turn(book)
    x.holdings["SBIN"] = (10, 800.0)
    x.rows.clear()
    x.now += timedelta(days=1)
    turn(book, 2)
    assert "ended with the last market day" in said(book)
    assert not book.guards and x.sent == 2


# --- closing -------------------------------------------------------------------------------------


def test_part_of_it_closes_and_the_stop_follows(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    send(book, "sell", 4)
    turn(book, 2)
    assert x.held() == 6
    assert [(r.quantity, r.trigger) for r in x.waiting()] == [(6, 790)]


def test_a_second_sale_may_not_wait_beside_the_stop(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    with pytest.raises(Refused, match="could sell twice"):
        send(book, "sell", 10, "limit", price=820.0)
    book.protect(KEY, "stop", None)
    send(book, "sell", 6, "limit", price=820.0)
    with pytest.raises(Refused, match="already waiting"):
        send(book, "sell", 6, "limit", price=830.0)
    with pytest.raises(Refused, match="already waiting"):
        book.protect(KEY, "stop", 790.0)


def test_a_close_is_priced_again_until_it_fills(book: ShareBook, x: Exchange) -> None:
    send(book)
    x.most = 0
    book.close(KEY)
    [row] = x.waiting()
    first = row.price
    for _ in range(3):
        x.now += timedelta(seconds=4)
        turn(book)
    assert row.price < first
    assert row.price >= x.bid * (1 - 4 * 0.005) - 0.05  # never past the cap
    x.most = None
    x.match()
    turn(book)
    assert x.held() == 0


def test_a_close_that_part_fills_never_sells_too_many(book: ShareBook, x: Exchange) -> None:
    send(book)
    x.most = 3
    send(book, "sell", 6)
    assert x.held() == 7
    x.most = None
    x.price(799.95)
    x.now += timedelta(seconds=4)
    turn(book, 2)
    assert x.held() == 4


def test_closing_works_switched_off_and_with_late_prices(book: ShareBook, x: Exchange) -> None:
    send(book)
    book.switch_off()
    book.oms.kill_switch.trip("test")
    book.hub.late = True  # type: ignore[attr-defined]
    book.close(KEY)
    assert x.held() == 0


def test_close_everything_leaves_delivery_shares_alone(book: ShareBook, x: Exchange) -> None:
    x.holdings["SBIN"] = (100, 500.0)
    send(book, stop=790.0)
    turn(book)
    send(book, kind="limit", price=780.0, product="delivery")
    book.close_all()
    turn(book, 2)
    assert x.held() == 0 and x.held(product="delivery") == 100 and not x.waiting()


def test_the_same_share_held_both_ways(book: ShareBook, x: Exchange) -> None:
    x.holdings["SBIN"] = (100, 500.0)
    send(book)
    with pytest.raises(Refused, match="Say which"):
        book.close(KEY)
    book.close(KEY, "delivery")
    assert x.held(product="delivery") == 0 and x.held() == 10


def test_a_share_sold_first(book: ShareBook, x: Exchange) -> None:
    told = book.review(Asked(KEY, "sell", 10, "now", product="intraday"))
    assert told["worst"] is None  # it can rise without end
    send(book, "sell", stop=810.0, target=780.0)
    turn(book)
    assert [(r.side, r.trigger) for r in x.waiting()] == [("buy", 810)]
    x.price(779.90)
    book.step()
    assert x.held() == 0 and not x.waiting()


# --- limits, kill switch, the day -------------------------------------------------------------------


def test_the_loss_limit_counts_only_what_was_opened_today(book: ShareBook, x: Exchange) -> None:
    x.holdings["TCS"] = (100, 5000.0)  # far under water, and not today's doing
    book.set_limits(Limits(loss=300))
    send(book)
    send(book, kind="limit", price=700.0)
    assert book.on
    x.price(760.0)
    turn(book)
    with pytest.raises(Refused, match="switched off"):
        send(book)
    assert not x.waiting()
    assert "loss limit for today is reached" in said(book)
    assert x.held() == 10  # it stops new orders, it does not sell


def test_the_kill_switch_cancels_what_could_open(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    send(book, kind="limit", price=700.0)
    book.oms.kill_switch.trip("test")
    turn(book)
    assert not book.on and [r.trigger for r in x.waiting()] == [790]


def test_a_warning_before_the_broker_closes_it(book: ShareBook, x: Exchange) -> None:
    send(book)
    x.now += timedelta(hours=4, minutes=41)
    turn(book, 3)
    assert said(book).count("closes same-day trades itself") == 1


def test_a_restart_carries_on(x: Exchange, tmp_path: Path) -> None:
    book = make("zerodha", x, tmp_path)
    book.switch_on(PHRASE)
    send(book, stop=790.0, target=820.0)
    turn(book)
    again = make("zerodha", x, tmp_path)
    assert not again.on
    turn(again, 2)
    assert x.sent == 2 and len(x.waiting()) == 1
    x.price(820.0)
    again.step()
    assert x.held() == 0


def test_the_brokers_silence_is_told_and_nothing_is_lost(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    x.down = True
    turn(book, 2)
    assert "did not answer" in book.view()["account"]["problem"]
    assert book.view()["positions"] and book.guards
    x.down = False
    turn(book)
    assert not book.view()["account"]["problem"] and x.sent == 2


# --- what is shown ------------------------------------------------------------------------------------


def test_the_days_result_and_the_history(book: ShareBook, x: Exchange, tmp_path: Path) -> None:
    x.holdings["SBIN"] = (100, 500.0)
    send(book)
    x.price(810.0)
    book.close(KEY, "intraday")
    send(book, "sell", 20, product="delivery")
    turn(book)
    view = book.view()
    assert -120 < view["settled"] - 100 < 0  # 10 x 10 rupees less charges; not the 20 older ones
    kinds = {r["product"]: r for r in book.closed()}
    assert kinds["intraday"]["made"] == pytest.approx(100)
    assert kinds["delivery"]["entry"] == pytest.approx(500)
    assert kinds["delivery"]["made"] == pytest.approx(310 * 20)
    assert kinds["delivery"]["opened"] is None
    assert kinds["delivery"]["net"] < kinds["delivery"]["made"]
    x.rows.clear()  # the next day the broker has forgotten
    again = make(book.name, x, tmp_path)  # type: ignore[arg-type]
    assert len(again.closed()) == 2


def test_other_things_held_are_named_and_not_touched(book: ShareBook, x: Exchange) -> None:
    x.others = ["SOMEBOND"]
    turn(book)
    book.refresh()
    assert book.view()["account"]["others"] == ["SOMEBOND"]
    assert not book.view()["positions"]


def test_a_list_that_cannot_be_read_forgets_nothing(book: ShareBook, x: Exchange) -> None:
    send(book, stop=790.0)
    turn(book)
    book._terms.clear()

    def broken(key: str) -> Instrument:
        raise NotTradable("the list did not download") from OSError("no network")

    book.look_up = broken
    turn(book, 2)
    assert "did not download" in book.problem
    assert book.held and book.guards and len(x.waiting()) == 1


def test_charges_are_each_brokers_own(x: Exchange, tmp_path: Path) -> None:
    """₹1,00,000 of shares sold from delivery: the charge that differs is the broker's."""
    fees = {}
    for name in get_args(Name):
        book = make(name, x, tmp_path)
        fees[name] = book._charge(look_up(KEY), "sell", 1000.0, 100, "delivery")
    assert fees["zerodha"] - fees["dhan"] == pytest.approx(0.59, abs=0.01)
    assert fees["angel"] - fees["dhan"] == pytest.approx(20 * 1.18 + 23.60 - 14.75, abs=0.02)


# --- the brokers' own words -----------------------------------------------------------------------------


def _raises(name: str, code: int) -> Any:
    def ask(**_: Any) -> None:
        exc = type(name, (Exception,), {})("said")
        exc.code = code
        raise exc

    return type("Client", (), {"place_order": staticmethod(ask)})


@pytest.mark.parametrize(
    ("name", "code", "kind"),
    [
        ("InputException", 400, BrokerRejected),
        ("MarginException", 400, BrokerRejected),
        ("TokenException", 403, BrokerRejected),
        ("OrderException", 400, BrokerRejected),
        ("OrderException", 500, BrokerUnreachable),
        ("NetworkException", 503, BrokerUnreachable),
        ("GeneralException", 500, BrokerUnreachable),
        ("DataException", 502, BrokerUnreachable),
        ("ReadTimeout", 0, BrokerUnreachable),
    ],
)
def test_what_zerodhas_errors_mean(name: str, code: int, kind: type[Exception]) -> None:
    port = KitePort(lambda: _raises(name, code))
    with pytest.raises(kind):
        port.send("tag", Terms("SBIN", "buy", 1, "delivery", 800.0))


def test_zerodha_asks_for_approval_to_sell() -> None:
    port = KitePort(lambda: _raises("HoldingException", 428))
    with pytest.raises(BrokerRejected, match="set up DDPI once"):
        port.send("tag", Terms("SBIN", "sell", 1, "delivery", 800.0))


def test_angels_ended_login_is_renewed_for_a_reading_only(x: Exchange) -> None:
    words: Any = AngelWords(x)
    port = AngelPort(words, token=lambda *_: "3045", pause=0.0, sleep=lambda _: None)
    words.ended = True
    assert port.orders() == [] and words.logins == 1
    words.placeOrderFullResponse = lambda _: {"status": False, "errorcode": "AG8001"}
    with pytest.raises(BrokerRejected, match="try again"):
        port.send("tag", Terms("SBIN", "buy", 1, "delivery", 800.0))
    words.placeOrderFullResponse = lambda _: {"status": False, "errorcode": "AB1004"}
    with pytest.raises(BrokerUnreachable):
        port.send("tag", Terms("SBIN", "buy", 1, "delivery", 800.0))


def test_the_order_manager_sees_the_account(book: ShareBook, x: Exchange) -> None:
    x.holdings["TCS"] = (7, 3000.0)
    send(book, kind="limit", price=700.0)
    broker = ShareBroker(book.port)
    assert broker.positions() == {"NSE:TCS": 7}
    assert [o.status for o in broker.open_orders()] == ["open"]


# --- the programs beside it, and the page's way in --------------------------------------------------------


@pytest.mark.parametrize("name", ["dhan", "zerodha", "angel"])
def test_the_emergency_stop(name: Name, x: Exchange, tmp_path: Path) -> None:
    x.holdings["TCS"] = (100, 500.0)
    book = make(name, x, tmp_path)
    book.switch_on(PHRASE)
    send(book, stop=790.0)
    turn(book)
    send(book, kind="limit", price=700.0, product="delivery")
    x.rows.append(Row("77", "", "TCS", "sell", 100, "delivery", 700.0, 710.0))  # its stop
    lines: list[str] = []
    assert empty(port_for(name, x), say=lines.append, sleep=lambda _: None, look_up=look_up)
    assert x.held() == 0 and x.holdings["TCS"][0] == 100
    assert [r.id for r in x.waiting()] == ["77"]


def test_the_emergency_stop_waits_for_the_positions(x: Exchange, tmp_path: Path) -> None:
    book = make("zerodha", x, tmp_path)
    book.switch_on(PHRASE)
    send(book)
    before = dict(x.nets())
    naps = []

    def nap(_: float) -> None:
        naps.append(1)
        x.slow_positions, x._seen = len(naps) < 4, before if len(naps) < 4 else {}

    assert empty(port_for("zerodha", x), say=lambda _: None, sleep=nap, look_up=look_up)
    assert x.held() == 0 and x.sent == 2  # one buy, one sale


def test_the_emergency_stop_says_when_it_could_not(x: Exchange) -> None:
    x.down = True
    lines: list[str] = []
    assert not empty(port_for("angel", x), say=lines.append, sleep=lambda _: None)
    assert "could not be read" in lines[0]


@pytest.mark.parametrize("name", ["zerodha", "angel"])
def test_the_look_only_reads(
    name: Name, x: Exchange, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    x.holdings["TCS"] = (100, 500.0)
    x.free = 123_456.0
    assert broker_check.check(port_for(name, x), tmp_path / name) == 0
    assert (tmp_path / name / shares.CHECKED).exists() and x.sent == 0
    out = capsys.readouterr().out
    assert "PASSED" in out and "123" not in out


def test_the_look_fails_when_an_answer_is_not_as_expected(
    x: Exchange, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = port_for("zerodha", x)
    monkeypatch.setattr(port, "margin", lambda _: 0.0)
    assert broker_check.check(port, tmp_path) == 1
    x.down = True
    assert broker_check.check(port_for("angel", x), tmp_path) == 1
    assert not (tmp_path / shares.CHECKED).exists()


@pytest.mark.parametrize(("known", "passed"), [(["203.0.113.7"], True), ([], False)])
def test_dhan_needs_an_address(
    x: Exchange, tmp_path: Path, known: list[str], passed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    port = port_for("dhan", x)
    assert isinstance(port, broker_shares.DhanPort)
    monkeypatch.setattr(port.client, "addresses", lambda: known)
    monkeypatch.setattr(port.client, "profile", lambda: {"ddpi": "Deactive"})
    assert (broker_check.check(port, tmp_path) == 0) is passed


def test_the_page_reaches_each_book(
    book: ShareBook, x: Exchange, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    app.include_router(manual_routes.router)
    client = TestClient(app)
    at = f"/api/manual/shares/{book.name}"
    monkeypatch.setattr(desk, "_SHARES", {})
    assert client.get(f"{at}/book").status_code == 503
    monkeypatch.setattr(desk, "_SHARES", {book.name: book})
    assert client.get("/api/manual/shares/real/book").status_code == 404
    assert client.get(f"/api/manual/delta/{book.name}/book").status_code == 404
    asked = {"key": KEY, "side": "buy", "quantity": 10, "kind": "now", "product": "intraday"}
    told = client.post(f"{at}/review", json=asked).json()
    body = {"ticket": "page-press-1", "token": told["pass"]}
    view = client.post(f"{at}/order", json=body).json()
    assert view["positions"][0]["quantity"] == 10
    guard = {"key": KEY, "role": "stop", "price": 790, "product": "intraday"}
    assert client.post(f"{at}/protect", json=guard).json()["orders"][0]["role"] == "stop"
    assert client.get(f"{at}/instrument", params={"key": KEY}).json()["products"]
    query: dict[str, str | int] = {
        "key": KEY,
        "side": "buy",
        "quantity": 10,
        "price": 800,
        "product": "delivery",
    }
    bill = client.get(f"{at}/cost", params=query).json()
    assert 0 < bill["cost"] < bill["round_trip"] and bill["value"] == 8000
    client.post(f"{at}/close", json={"key": KEY, "product": "intraday"})
    assert len(client.get(f"{at}/closed").json()["trades"]) == 1
    assert client.post(f"{at}/review", json={**asked, "key": "NSE:NOPE"}).status_code == 409
