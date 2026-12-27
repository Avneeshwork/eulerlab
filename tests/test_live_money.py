"""The H-0194 real-money book (ADR-162): sizing, arming, picks, the loss cap, exits.

No test reaches Angel One or the machine's kill switch: a fake broker and a kill
switch under tmp_path stand in for both. Everything between them is the real
thing: the order manager, its journal and the desk.
"""

from __future__ import annotations

import errno
import os
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from eulerlab import disk
from eulerlab.backtest.events import Order
from eulerlab.broker.angel_check import AngelError
from eulerlab.costs.schedule import Side
from eulerlab.deploy import live_money as lm
from eulerlab.deploy.live_desk import LiveDesk, book_lock
from eulerlab.deploy.live_trader import Trader
from eulerlab.oms import ems
from eulerlab.oms.broker import BrokerOrderView, BrokerRejected, BrokerUnreachable, DuplicateOrder
from eulerlab.oms.journal import Journal
from eulerlab.oms.killswitch import KillSwitch, KillSwitchTripped
from eulerlab.oms.oms import OMS

IST = timezone(timedelta(hours=5, minutes=30))
DAY = date(2026, 11, 10)


@pytest.fixture
def switch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> KillSwitch:
    s = KillSwitch(tmp_path / "KILL", tmp_path / "kill.log")
    monkeypatch.setattr(lm, "_switch", lambda: s)
    monkeypatch.setattr(lm, "is_session", lambda d: d.weekday() < 5)
    # Time passes only while it sleeps. By the wall clock a busy machine ran out of the exit
    # window between two passes, and a closed book read "positions still open" (2026-12-27).
    ticks = [0.0]
    monkeypatch.setattr(lm, "_sleep", lambda s: ticks.__setitem__(0, ticks[0] + s))
    monkeypatch.setattr(lm, "clock", SimpleNamespace(monotonic=lambda: ticks[0]))
    monkeypatch.setattr(lm, "_tell", lambda _t: None)
    monkeypatch.setattr(lm, "ENTRY_WAIT", 0.0)  # what does not fill at once is cancelled
    monkeypatch.setattr(lm, "EXIT_WAIT", 0.0)
    monkeypatch.setattr(lm, "EXIT_LOOP", 10.0)
    return s


def settings(**kw: Any) -> lm.Settings:
    return lm.Settings(**{"capital": 1000.0, "leverage": 5.0, "loss_cap": 150.0, **kw})


def quote(open_: float, bid: float, ask: float) -> dict[str, Any]:
    return {
        "ohlc": {"open": open_},
        "last_price": (bid + ask) / 2,
        "depth": {"buy": [{"price": bid}], "sell": [{"price": ask}]},
    }


class FakeBroker:
    """A broker that keeps its own book, so it outlives a crash of ours.

    `fills` says what an order does by symbol: a share count fills that much and
    rests, "reject" is taken and then refused, "lost" lands but never answers,
    "drop" never lands and never answers. The default is a full fill.
    """

    name = "fake"
    order_book_is_daily = True

    def __init__(self) -> None:
        self.quotes = dict(QUOTES)  # a test may move a price; QUOTES stays shared
        self.book: dict[str, dict[str, Any]] = {}
        self.sent: list[tuple[str, str, bool, int]] = []
        self.stops: list[dict[str, Any]] = []
        self.fills: dict[str, int | str] = {}
        self.stop_fills: int | str = 0
        self.limits: list[float] = []
        self.by_hand: dict[str, int] = {}

    def _take(self, order: Order, does: int | str, price: float) -> dict[str, Any]:
        if does == "drop":
            raise BrokerUnreachable("timed out")
        if order.client_order_id in self.book:
            raise DuplicateOrder(order.client_order_id)
        filled = does if isinstance(does, int) else order.quantity if does != "reject" else 0
        status = "rejected" if does == "reject" else "open"
        if filled:
            status = "complete" if filled == order.quantity else "partial"
        row = {"order": order, "status": status, "filled": filled, "price": price}
        self.book[order.client_order_id] = row
        if does == "lost":
            raise BrokerUnreachable("timed out")
        return row

    def place(self, order: Order, *, price: float | None = None) -> str:
        assert price is not None
        buy = order.side is Side.BUY
        self.sent.append((order.client_order_id, order.symbol, buy, order.quantity))
        self.limits.append(price)
        quote = self.quotes[order.symbol]["depth"]["sell" if buy else "buy"][0]["price"]
        assert price >= quote if buy else price <= quote
        self._take(order, self.fills.get(order.symbol, "fill"), quote)
        return f"B{len(self.sent)}"

    def place_stop(self, order: Order, *, trigger: float, price: float) -> str:
        if self.stop_fills == "refuse":
            raise BrokerRejected("trigger beyond the last price")
        row = self._take(order, self.stop_fills, trigger)
        self.stops.append({"symbol": order.symbol, "trigger": trigger, "limit": price, **row})
        return f"S{len(self.stops)}"

    def query(self, client_order_id: str) -> BrokerOrderView | None:
        row = self.book.get(client_order_id)
        if row is None:
            return None
        return BrokerOrderView(client_order_id, "B", row["status"], row["filled"], row["price"])

    def cancel(self, client_order_id: str) -> None:
        row = self.book.get(client_order_id)
        if row and row["status"] in ("open", "partial"):
            row["status"] = "cancelled"

    def positions(self) -> dict[str, int]:
        out = dict(self.by_hand)
        for row in self.book.values():
            order = row["order"]
            signed = row["filled"] if order.side is Side.BUY else -row["filled"]
            out[order.symbol] = out.get(order.symbol, 0) + signed
        return {s: q for s, q in out.items() if q}

    def open_orders(self) -> list[BrokerOrderView]:
        return []

    def working(self) -> list[str]:
        return [r["order"].symbol for r in self.book.values() if r["status"] in ("open", "partial")]


class Desk(LiveDesk):
    """The real desk over the fake broker, with its journal under tmp_path."""

    def __init__(self, broker: FakeBroker, switch: KillSwitch, folder: Path) -> None:
        self.broker = broker
        oms = OMS(
            broker,
            journal=Journal(folder / "orders.jsonl"),
            governor=ems.Governor(1000),
            kill_switch=switch,
            absent_after=0.0,
        )
        super().__init__(oms, lm.BOOK_ID)

    def quotes(self, symbols: list[str]) -> dict[str, dict[str, Any]]:
        return {s: self.broker.quotes[s] for s in symbols if s in self.broker.quotes}

    def ticks(self, symbols: Sequence[str]) -> dict[str, float]:
        return dict.fromkeys(symbols, 0.05)


# --- sizing -----------------------------------------------------------------------------------


def test_small_amount_cuts_names_never_oversizes() -> None:
    one = lm.size(settings())
    assert (one.names, one.per_name, one.exposure) == (1, 5000.0, 5000.0)
    many = lm.size(settings(capital=100_000, leverage=1))
    assert many.names == 10 and many.per_name == 10_000
    assert lm.size(settings(capital=12_000, leverage=1)).names == 2


def test_any_amount_that_buys_one_share_trades_one_name() -> None:
    sized = lm.size(settings(capital=500, leverage=1))
    assert (sized.names, sized.per_name, sized.refused) == (1, 500.0, "")
    assert any("Warning" in n for n in sized.notes)  # ₹10 brokerage is 200 bps of ₹500
    assert lm.size(settings(capital=300, leverage=5)).names == 1


def test_below_one_share_is_refused_with_the_amount_needed() -> None:
    sized = lm.size(settings(capital=50, leverage=1))
    assert sized.names == 0 and "at least ₹100" in sized.refused


def test_leverage_is_capped_at_five() -> None:
    with pytest.raises(ValueError):
        settings(leverage=6)


# --- arming -----------------------------------------------------------------------------------


def test_deploy_needs_the_word_and_a_clear_switch(tmp_path: Path, switch: KillSwitch) -> None:
    at = datetime(2026, 11, 9, 14, 0, tzinfo=IST)
    assert lm.arm(settings(), "yes", at=at, root=tmp_path)["status"] == "refused"
    switch.trip("test")
    assert (
        "kill switch"
        in lm.arm(settings(), "DEPLOY", at=at, root=tmp_path, tripped=switch.is_tripped)["why"]
    )


def test_deploy_after_the_open_arms_the_next_session(tmp_path: Path, switch: KillSwitch) -> None:
    body = lm.arm(settings(), "DEPLOY", at=datetime(2026, 11, 9, 14, 0, tzinfo=IST), root=tmp_path)
    assert body["status"] == "armed" and body["for_session"] == "2026-11-10"
    early = lm.arm(settings(), "DEPLOY", at=datetime(2026, 11, 10, 8, 0, tzinfo=IST), root=tmp_path)
    assert early["for_session"] == "2026-11-10"
    friday = lm.arm(
        settings(), "DEPLOY", at=datetime(2026, 11, 13, 16, 0, tzinfo=IST), root=tmp_path
    )
    assert friday["for_session"] == "2026-11-16"


# --- picks ------------------------------------------------------------------------------------


PREV = {"UPCO": 100.0, "DOWNCO": 200.0, "FLAT": 300.0, "NEWS": 100.0, "WIDE": 100.0}
QUOTES = {
    "UPCO": quote(105.0, 104.9, 105.0),  # +5%: short
    "DOWNCO": quote(192.0, 191.9, 192.0),  # -4%: buy
    "FLAT": quote(301.0, 300.9, 301.0),
    "NEWS": quote(110.0, 109.9, 110.0),  # +10% but filed
    "WIDE": quote(106.0, 105.0, 107.0),  # spread ~190 bps
}

TICKS = dict.fromkeys(PREV, 0.05)


def test_a_name_whose_prices_are_off_its_tick_is_not_traded() -> None:
    """The tick size comes from Angel's list; if it does not fit the prices it is wrong."""
    sized = lm.size(settings())
    wrong = {**TICKS, "UPCO": 5.0}
    chosen = lm.pick(PREV, QUOTES, frozenset({"NEWS"}), sized, wrong)
    assert [p["symbol"] for p in chosen["picks"]] == ["DOWNCO"] and chosen["skipped"]["tick"] == 1
    assert lm.pick(PREV, QUOTES, frozenset(), sized, {})["picks"] == []


def test_pick_fades_the_gap_skips_news_and_wide_spreads() -> None:
    chosen = lm.pick(
        PREV,
        QUOTES,
        frozenset({"NEWS"}),
        lm.size(settings(capital=20_000, leverage=1)),
        TICKS,
    )
    picks = {p["symbol"]: p for p in chosen["picks"]}
    assert list(picks) == ["UPCO", "DOWNCO"]  # largest gap first
    assert picks["UPCO"]["side"] == -1 and picks["DOWNCO"]["side"] == 1
    assert picks["UPCO"]["quantity"] == int(5_000 / 104.9)  # 4 names of ₹5,000
    assert chosen["skipped"] == {
        "no quote": 0,
        "small gap": 1,
        "filing": 1,
        "spread": 1,
        "tick": 0,
        "size": 0,
    }


def test_one_name_takes_only_the_largest_gap() -> None:
    chosen = lm.pick(PREV, QUOTES, frozenset({"NEWS"}), lm.size(settings()), TICKS)
    assert [p["symbol"] for p in chosen["picks"]] == ["UPCO"]


# --- the day ----------------------------------------------------------------------------------


def _armed(tmp_path: Path, **kw: Any) -> lm.Settings:
    s = settings(capital=20_000, leverage=1, **kw)
    lm.write(
        tmp_path / "deploy.json",
        {"status": "armed", "for_session": DAY.isoformat(), "settings": s.model_dump()},
    )
    lm.write(
        lm.day_dir(DAY, tmp_path) / "plan.json",
        {"status": "ok", "data_through": "2026-11-09", "prev_close": PREV},
    )
    return s


def no_news(_p: date, _s: date, _x: Any) -> frozenset[str]:
    return frozenset({"NEWS"})


def test_dry_run_sends_nothing(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    body = lm.enter(DAY, desk, send=False, root=tmp_path, filings=no_news)
    assert body["status"] == "dry run" and len(body["picks"]) == 2 and desk.broker.sent == []


def test_entry_sends_against_the_gap_with_deterministic_ids(
    tmp_path: Path, switch: KillSwitch
) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    assert [(s, b) for _, s, b, _ in desk.broker.sent] == [("UPCO", False), ("DOWNCO", True)]
    assert desk.broker.sent[0][0] == lm.client_order_id(DAY, "UPCO", 0)


def test_no_filings_list_means_no_trade(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)

    def down(*_a: Any) -> frozenset[str]:
        raise OSError("NSE refused")

    body = lm.enter(DAY, desk, send=True, root=tmp_path, filings=down)
    assert body["status"] == "no filings list" and desk.broker.sent == []


def test_tripped_switch_blocks_entry(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    switch.trip("drill")
    desk = Desk(FakeBroker(), switch, tmp_path)
    body = lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    assert desk.broker.sent == [] and body["orders"][0]["event"] == "not sent"
    with pytest.raises(KillSwitchTripped):
        desk.send("x", DAY, "UPCO", True, 1, price=105.0)


def test_loss_cap_trips_the_switch_and_closes_everything(
    tmp_path: Path, switch: KillSwitch
) -> None:
    s = _armed(tmp_path, loss_cap=100.0)
    desk = Desk(FakeBroker(), switch, tmp_path)
    lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    desk.broker.quotes["UPCO"] = quote(105.0, 107.9, 108.0)  # the short is down ~3%
    marked = lm.watch(DAY, desk, s, root=tmp_path)
    assert marked["net"] < -100 and switch.is_tripped()
    assert desk.positions() == {}  # exits go through with the switch tripped
    assert lm.read(lm.day_dir(DAY, tmp_path) / "close.json")["status"] == "flat"


def test_watch_under_the_cap_does_nothing(tmp_path: Path, switch: KillSwitch) -> None:
    s = _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    lm.watch(DAY, desk, s, root=tmp_path)
    assert not switch.is_tripped() and len(desk.positions()) == 2


def test_exit_is_idempotent(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    lm.exit_all(DAY, desk, "15:10", root=tmp_path)
    sent = len(desk.broker.sent)
    lm.exit_all(DAY, desk, "15:10 again", root=tmp_path)
    assert len(desk.broker.sent) == sent and desk.positions() == {}


def test_tick_runs_the_day_by_the_clock(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    monkeypatch.setattr(lm, "filed_symbols", no_news)

    def run(h: int, m: int) -> str:
        at = datetime(2026, 11, 10, h, m, tzinfo=IST)
        return lm.tick(at, root=tmp_path, desk_factory=lambda: desk)

    assert run(9, 16) == run(9, 18) == run(9, 19) == "waiting for 09:20"
    ready = lm.read(lm.day_dir(DAY, tmp_path) / "ready.json")
    assert ready["filed"] == ["NEWS"] and "desk" in ready  # looked up before 09:20
    assert run(9, 20) == "entered" and len(desk.broker.sent) == 2
    assert run(9, 21) == "watched"
    assert run(15, 10) == "exited" and desk.positions() == {}
    assert desk.broker.working() == []  # no stop left behind
    assert run(15, 11) == "done"
    assert lm.read(tmp_path / "deploy.json")["status"] == "stopped"
    assert run(15, 12) == "idle"


def test_a_late_start_never_enters(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    out = lm.tick(
        datetime(2026, 11, 10, 10, 0, tzinfo=IST), root=tmp_path, desk_factory=lambda: desk
    )
    assert out == "missed" and desk.broker.sent == []


def test_costs_match_angels_schedule() -> None:
    # ₹5,000 a side: ₹5 brokerage each way, STT on the sell, small fees, GST.
    cost = lm.round_trip_cost(500.0, 500.0, 10)
    assert 12.5 < cost < 14.5


def test_preview_follows_the_amount(tmp_path: Path, switch: KillSwitch) -> None:
    _armed(tmp_path)
    lm.enter(DAY, Desk(FakeBroker(), switch, tmp_path), send=False, root=tmp_path, filings=no_news)
    small = lm.what_if(settings(), root=tmp_path)
    assert [p["symbol"] for p in small["positions"]] == ["UPCO"]
    assert small["positions"][0]["quantity"] == int(5_000 / 104.9)
    big = lm.what_if(settings(capital=20_000, leverage=1), root=tmp_path)
    assert [p["symbol"] for p in big["positions"]] == ["UPCO", "DOWNCO"]
    assert big["exposure_used"] > small["exposure_used"] and big["est_cost"] > 0


def test_a_name_too_dear_for_one_share_is_skipped_not_oversized() -> None:
    sized = lm.size(settings(capital=1_000, leverage=5))
    rows = [
        {"symbol": "DEAR", "side": -1, "bid": 9_000.0, "ask": 9_001.0},
        {"symbol": "CHEAP", "side": 1, "bid": 499.0, "ask": 500.0},
    ]
    picks, too_dear = lm.allocate(rows, sized)
    assert [p["symbol"] for p in picks] == ["CHEAP"] and too_dear == 1
    assert picks[0]["quantity"] == 10


# --- orders, stops and crashes (ADR-238 to ADR-240) ---------------------------------------------


def _open(
    tmp_path: Path, switch: KillSwitch, broker: FakeBroker | None = None, **kw: Any
) -> tuple[Desk, lm.Settings]:
    s = _armed(tmp_path, **kw)
    desk = Desk(broker or FakeBroker(), switch, tmp_path)
    lm.enter(DAY, desk, send=True, root=tmp_path, filings=no_news)
    return desk, s


def _file(tmp_path: Path, name: str) -> dict[str, Any]:
    return lm.read(lm.day_dir(DAY, tmp_path) / f"{name}.json")


def test_entries_are_limits_just_past_the_touch(tmp_path: Path, switch: KillSwitch) -> None:
    desk, _ = _open(tmp_path, switch)
    # 20 bps past the bid of 104.9 to sell, past the ask of 192 to buy, on the tick
    assert desk.broker.limits == pytest.approx([104.7, 192.35])


def test_every_fill_gets_a_stop_where_the_name_alone_loses_the_cap(
    tmp_path: Path, switch: KillSwitch
) -> None:
    desk, s = _open(tmp_path, switch)
    held = desk.net(DAY)
    assert set(held) == {"UPCO", "DOWNCO"} == {x["symbol"] for x in desk.broker.stops}
    for stop in desk.broker.stops:
        order = stop["order"]
        entry = {"UPCO": 104.9, "DOWNCO": 192.0}[stop["symbol"]]
        assert order.quantity == abs(held[stop["symbol"]])
        assert (order.side is Side.BUY) == (stop["symbol"] == "UPCO")  # it closes
        loss = abs(stop["trigger"] - entry) * order.quantity
        assert s.loss_cap - 0.05 * order.quantity <= loss <= s.loss_cap


def test_a_refused_stop_closes_the_position(tmp_path: Path, switch: KillSwitch) -> None:
    broker = FakeBroker()
    broker.stop_fills = "refuse"
    desk, s = _open(tmp_path, switch, broker)
    lm.watch(DAY, desk, s, root=tmp_path)
    assert desk.positions() == {} and not switch.is_tripped()


def test_a_stop_refused_after_it_was_taken_also_closes(tmp_path: Path, switch: KillSwitch) -> None:
    """Angel answers with an order id first and refuses in the book a moment later."""
    broker = FakeBroker()
    broker.stop_fills = "reject"
    desk, s = _open(tmp_path, switch, broker)
    lm.watch(DAY, desk, s, root=tmp_path)
    assert desk.positions() == {}


def test_a_stop_that_fired_is_seen_and_not_closed_twice(tmp_path: Path, switch: KillSwitch) -> None:
    desk, s = _open(tmp_path, switch, loss_cap=2_000.0)
    fired = desk.broker.book[lm.client_order_id(DAY, "UPCO", lm.STOP_SEQ)]
    fired.update(status="complete", filled=fired["order"].quantity)
    marked = lm.watch(DAY, desk, s, root=tmp_path)
    row = next(r for r in marked["rows"] if r["symbol"] == "UPCO")
    assert row["closed"] and row["net"] < 0
    sent = len(desk.broker.sent)
    assert lm.exit_all(DAY, desk, "15:10", root=tmp_path)["status"] == "flat"
    assert len(desk.broker.sent) == sent + 1  # DOWNCO only


def test_part_of_an_entry_is_kept_the_rest_cancelled(tmp_path: Path, switch: KillSwitch) -> None:
    broker = FakeBroker()
    broker.fills = {"UPCO": 7, "DOWNCO": 0}
    desk, _ = _open(tmp_path, switch, broker)
    assert desk.net(DAY) == {"UPCO": -7} == broker.positions()
    assert [(x["symbol"], x["order"].quantity) for x in broker.stops] == [("UPCO", 7)]
    assert broker.working() == ["UPCO"]  # the stop; both entries are finished
    assert _file(tmp_path, "open")["status"] == "sent"


def test_a_send_that_never_answered_is_found_by_asking(tmp_path: Path, switch: KillSwitch) -> None:
    broker = FakeBroker()
    broker.fills = {"UPCO": "lost", "DOWNCO": "drop"}
    desk, _ = _open(tmp_path, switch, broker)
    assert desk.net(DAY) == broker.positions() and set(desk.net(DAY)) == {"UPCO"}
    assert len(broker.stops) == 1


@pytest.mark.parametrize("dies_on", ["first send", "second send", "first stop"])
def test_a_crash_in_the_entry_loses_nothing_and_sends_nothing_twice(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch, dies_on: str
) -> None:
    """The process dies right after the broker took the order. Until 2026-12-24 the
    book wrote nothing down until every order was done, so it forgot the position."""

    class Died(BaseException):
        pass

    broker = FakeBroker()
    place, place_stop = broker.place, broker.place_stop

    def dying(order: Order, *, price: float | None = None) -> str:
        out = place(order, price=price)
        if len(broker.sent) == {"first send": 1, "second send": 2}.get(dies_on):
            raise Died
        return out

    def dying_stop(order: Order, *, trigger: float, price: float) -> str:
        place_stop(order, trigger=trigger, price=price)
        raise Died

    _armed(tmp_path)
    monkeypatch.setattr(broker, "place", dying)
    if dies_on == "first stop":
        monkeypatch.setattr(broker, "place_stop", dying_stop)
    with pytest.raises(Died):
        lm.enter(DAY, Desk(broker, switch, tmp_path), send=True, root=tmp_path, filings=no_news)
    monkeypatch.setattr(broker, "place", place)
    monkeypatch.setattr(broker, "place_stop", place_stop)

    desk = Desk(broker, switch, tmp_path)  # a new process: asks about each open order

    def run(h: int, m: int) -> str:
        at = datetime(2026, 11, 10, h, m, tzinfo=IST)
        return lm.tick(at, root=tmp_path, desk_factory=lambda: desk)

    run(9, 45)  # past the entry window: it must finish the entry, not call it missed
    names = [symbol for _, symbol, _, _ in broker.sent]
    assert names == (["UPCO"] if dies_on == "first send" else ["UPCO", "DOWNCO"])
    assert desk.net(DAY) == broker.positions() and set(desk.net(DAY)) == set(names)
    assert sorted(x["symbol"] for x in broker.stops) == sorted(names)
    assert _file(tmp_path, "open")["status"] == "sent"
    assert run(15, 10) == "exited" and broker.positions() == {} and broker.working() == []


def test_a_crash_in_an_exit_does_not_reverse_the_position(
    tmp_path: Path, switch: KillSwitch
) -> None:
    desk, _ = _open(tmp_path, switch)
    lm.exit_all(DAY, desk, "15:10", root=tmp_path)
    close = lm.day_dir(DAY, tmp_path) / "close.json"
    close.unlink()  # died after the exits filled, before writing them down
    again = Desk(desk.broker, switch, tmp_path)
    assert lm.exit_all(DAY, again, "15:10", root=tmp_path)["status"] == "flat"
    assert again.positions() == {}


def test_an_exit_that_does_not_fill_is_repriced_wider_never_doubled(
    tmp_path: Path, switch: KillSwitch
) -> None:
    desk, _ = _open(tmp_path, switch)
    entry = len(desk.broker.sent)
    desk.broker.fills = {"UPCO": 0, "DOWNCO": 5}
    first = lm.exit_all(DAY, desk, "15:10", root=tmp_path)
    assert first["status"] == "positions still open"
    tries = list(zip(desk.broker.sent, desk.broker.limits, strict=True))[entry:]
    up = [limit for (_, symbol, _, _), limit in tries if symbol == "UPCO"]
    assert len(up) >= 3 and up[0] < up[1] < up[2]  # buying back a short: each try pays more
    assert len({coid for (coid, _, _, _), _ in tries}) == len(tries)
    desk.broker.fills = {}
    assert lm.exit_all(DAY, desk, "15:10", root=tmp_path)["status"] == "flat"
    assert desk.positions() == {} and desk.broker.working() == []


def test_a_refused_exit_waits_before_the_next_try(tmp_path: Path, switch: KillSwitch) -> None:
    desk, _ = _open(tmp_path, switch)
    before = len(desk.broker.sent)
    desk.broker.fills = {"UPCO": "reject", "DOWNCO": "reject"}
    lm.exit_all(DAY, desk, "15:10", root=tmp_path)
    assert len(desk.broker.sent) == before + 2


def test_shares_of_the_operators_own_are_not_touched(tmp_path: Path, switch: KillSwitch) -> None:
    broker = FakeBroker()
    broker.by_hand = {"DOWNCO": 50, "OTHER": 9}
    desk, _ = _open(tmp_path, switch, broker)
    assert lm.exit_all(DAY, desk, "15:10", root=tmp_path)["status"] == "flat"
    assert broker.positions() == {"DOWNCO": 50, "OTHER": 9}


def test_a_position_closed_by_hand_is_let_go_and_its_stop_cancelled(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, s = _open(tmp_path, switch)
    desk.broker.by_hand = {"UPCO": -desk.net(DAY)["UPCO"]}  # bought back in the Angel app
    sent = len(desk.broker.sent)
    lm.watch(DAY, desk, s, root=tmp_path)
    assert sorted(desk.broker.working()) == ["DOWNCO", "UPCO"]  # one look is not enough
    monkeypatch.setattr(lm, "BROKER_FLAT", 0.0)
    lm.watch(DAY, desk, s, root=tmp_path)
    lm.watch(DAY, desk, s, root=tmp_path)
    assert desk.broker.working() == ["DOWNCO"] and len(desk.broker.sent) == sent


def test_the_kill_switchs_own_limits_close_the_book(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Until 2026-12-24 `KillSwitch.check` was called by its tests and nothing else."""
    from eulerlab.oms import killswitch

    desk, s = _open(tmp_path, switch)
    limits = killswitch.Limits(max_position_notional=1_000.0)
    monkeypatch.setattr(killswitch, "load_limits", lambda: limits)
    marked = lm.watch(DAY, desk, s, root=tmp_path)
    assert "exceeds limit 1,000" in marked["stopped"] and desk.positions() == {}


def test_a_switch_tripped_by_anyone_closes_the_book_and_ends_the_deploy(
    tmp_path: Path, switch: KillSwitch
) -> None:
    desk, _ = _open(tmp_path, switch)
    switch.trip("the operator, from a shell")
    at = datetime(2026, 11, 10, 11, 0, tzinfo=IST)
    assert lm.tick(at, root=tmp_path, desk_factory=lambda: desk) == "exited"
    assert desk.positions() == {} and desk.broker.working() == []
    assert lm.read(tmp_path / "deploy.json")["status"] == "stopped"


def test_deploy_is_refused_while_positions_are_open_or_over_the_limit(
    tmp_path: Path, switch: KillSwitch
) -> None:
    _open(tmp_path, switch)
    at = datetime(2026, 11, 10, 14, 0, tzinfo=IST)
    why = lm.arm(settings(), "DEPLOY", at=at, root=tmp_path, tripped=lambda: False)["why"]
    assert "still open" in why
    big = settings(capital=600_000, leverage=1, max_names=1)
    fresh = tmp_path / "other"
    assert "limit" in lm.arm(big, "DEPLOY", at=at, root=fresh, tripped=lambda: False)["why"]


# --- the trading process ------------------------------------------------------------------------


def _today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lm, "now_ist", lambda: datetime(2026, 11, 10, 11, 0, tzinfo=IST))


def test_kill_closes_the_book_itself_only_when_no_trader_owns_it(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, _ = _open(tmp_path, switch)
    _today(monkeypatch)
    monkeypatch.setattr(lm, "_age", lambda _row: 99.0)
    with book_lock(tmp_path) as mine:
        assert mine
        lm.beat("watched", tmp_path)
        out = lm.kill("drill", lambda: pytest.fail("a second writer"), root=tmp_path)
        assert "closing the book now" in out["closing"] and switch.is_tripped()
    out = lm.kill("drill", lambda: Desk(desk.broker, switch, tmp_path), root=tmp_path)
    assert out["exit"]["status"] == "flat" and desk.broker.positions() == {}
    assert lm.read(tmp_path / "deploy.json")["status"] == "stopped"


def test_the_trader_keeps_one_login_and_makes_a_new_one_after_an_error(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    _armed(tmp_path)
    monkeypatch.setattr(lm, "filed_symbols", no_news)
    broker = FakeBroker()
    made: list[Desk] = []

    def make() -> Desk:
        made.append(Desk(broker, switch, tmp_path))
        return made[-1]

    trader = Trader(root=tmp_path, make_desk=make)

    def step(h: int, m: int) -> float:
        at = datetime(2026, 11, 10, h, m, tzinfo=IST)
        monkeypatch.setattr(lm, "now_ist", lambda: at)
        return trader.step(at)

    assert step(8, 0) == 20.0 and made == []  # nothing to do yet, no login
    for minute in (10, 18, 20, 21, 22):
        assert step(9, minute) == 1.0
    assert len(made) == 1 and trader.last == "watched"
    monkeypatch.setattr(broker, "positions", lambda: (_ for _ in ()).throw(BrokerUnreachable("x")))
    assert step(9, 25) == 5.0 and trader.last.startswith("error")
    assert lm.read(tmp_path / "heartbeat.json")["last"].startswith("error")
    monkeypatch.setattr(broker, "positions", FakeBroker.positions.__get__(broker))
    assert step(9, 26) == 1.0 and len(made) == 2 and trader.last == "watched"


def test_only_one_process_can_own_the_book(tmp_path: Path) -> None:
    with book_lock(tmp_path) as first, book_lock(tmp_path) as second:
        assert first and not second
    with book_lock(tmp_path) as again:
        assert again


def test_a_silent_trader_reads_as_not_running(tmp_path: Path) -> None:
    assert not lm.trader(tmp_path)["alive"]
    lm.beat("idle", tmp_path)
    assert lm.trader(tmp_path)["alive"]
    old = (lm.now_ist() - timedelta(minutes=5)).isoformat()
    lm.write(tmp_path / "heartbeat.json", {"at": old, "last": "holding"})
    assert not lm.trader(tmp_path)["alive"]


# --- lost files, a full disk and refused logins (ADR-255) ---------------------------------------


def _tick(tmp_path: Path, desk: Desk, hour: int, minute: int) -> str:
    at = datetime(2026, 11, 10, hour, minute, tzinfo=IST)
    return lm.tick(at, root=tmp_path, desk_factory=lambda: desk)


def _damage(path: Path, how: str) -> None:
    body = path.read_text()
    if how == "gone":
        path.unlink()
    else:
        path.write_text("" if how == "empty" else body[: len(body) // 2])


@pytest.mark.parametrize("how", ["empty", "half", "gone"])
def test_a_lost_record_of_the_positions_is_rebuilt_and_they_are_closed(
    tmp_path: Path, switch: KillSwitch, how: str
) -> None:
    desk, _ = _open(tmp_path, switch)
    held, orders = desk.positions(), len(desk.broker.book)
    _damage(lm.day_dir(DAY, tmp_path) / "open.json", how)
    assert lm.holding(tmp_path)  # so Stop and Deploy still refuse
    assert _tick(tmp_path, desk, 11, 0) == "watched"
    assert desk.positions() == held and len(desk.broker.book) == orders  # nothing sent twice
    assert sorted(desk.broker.working()) == sorted(held)  # each still has its stop
    assert _tick(tmp_path, desk, 15, 10) == "exited"
    assert desk.positions() == {} and desk.broker.working() == []


@pytest.mark.parametrize("how", ["empty", "half", "gone"])
def test_a_lost_deploy_file_closes_what_is_open(
    tmp_path: Path, switch: KillSwitch, how: str
) -> None:
    desk, _ = _open(tmp_path, switch)
    _damage(tmp_path / "deploy.json", how)
    assert _tick(tmp_path, desk, 11, 0) == "stopped"
    assert desk.positions() == {} and desk.broker.working() == []
    assert _tick(tmp_path, desk, 11, 1) == "idle"


def test_a_damaged_deploy_file_before_the_entry_trades_nothing(
    tmp_path: Path, switch: KillSwitch
) -> None:
    _armed(tmp_path)
    desk = Desk(FakeBroker(), switch, tmp_path)
    _damage(tmp_path / "deploy.json", "half")
    assert _tick(tmp_path, desk, 9, 20) == "idle" and desk.broker.sent == []


def test_a_disk_that_does_not_answer_is_not_an_empty_book(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, _ = _open(tmp_path, switch)

    def broken(_path: Path) -> dict[str, Any]:
        raise PermissionError("not now")

    monkeypatch.setattr(lm, "load", broken)
    with pytest.raises(PermissionError):
        _tick(tmp_path, desk, 11, 0)
    monkeypatch.undo()
    assert lm.read(tmp_path / "deploy.json")["status"] == "armed"


def test_no_live_session_on_an_almost_full_disk(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(disk, "free_gb", lambda _p: 0.4)
    at = datetime(2026, 11, 9, 14, 0, tzinfo=IST)
    assert "disk" in lm.arm(settings(), "DEPLOY", at=at, root=tmp_path)["why"]
    desk, _ = _open(tmp_path, switch)
    assert desk.broker.sent == [] and _file(tmp_path, "open")["status"] == "disk almost full"


def test_a_full_disk_gives_up_its_reserve_and_the_exit_goes_out(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The disk is full until the reserve is deleted: every durable write fails."""
    desk, _ = _open(tmp_path, switch)
    trader = Trader(root=tmp_path, make_desk=lambda: desk)
    trader.reserve.keep()
    real = os.fsync

    def fsync(fd: int) -> None:
        if trader.reserve.path.exists():
            raise OSError(errno.ENOSPC, "No space left on device")
        real(fd)

    monkeypatch.setattr(os, "fsync", fsync)
    at = datetime(2026, 11, 10, 15, 10, tzinfo=IST)
    trader.step(at)
    assert not trader.reserve.path.exists() and desk.positions() != {}
    trader.step(at)
    assert trader.last == "exited" and desk.positions() == {}
    Journal(tmp_path / "orders.jsonl")  # still readable


def test_a_refused_login_is_not_tried_again_at_once(
    tmp_path: Path, switch: KillSwitch, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, _ = _open(tmp_path, switch)
    tries: list[float] = []
    now = [1000.0]

    def refuse() -> LiveDesk:
        tries.append(now[0])
        if len(tries) < 3:
            raise AngelError("Invalid totp")
        return desk

    monkeypatch.setattr("eulerlab.deploy.live_trader.time.monotonic", lambda: now[0])
    trader = Trader(root=tmp_path, make_desk=refuse)
    for _ in range(30):
        trader.step(datetime(2026, 11, 10, 11, 0, tzinfo=IST))
        assert lm.trader(tmp_path)["alive"]  # waiting is not dead
        now[0] += 5
    assert tries == [1000.0, 1030.0, 1090.0]
