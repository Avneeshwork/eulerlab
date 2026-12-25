"""Paper orders from the chart (ADR-249): what fills, at what price, and what is refused."""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eulerlab import accounts
from eulerlab.api import manual_routes
from eulerlab.config import load_manual_trading
from eulerlab.costs.schedule import Side
from eulerlab.ingest import delta
from eulerlab.live import options
from eulerlab.live.hub import Hub
from eulerlab.live.ticks import Tick
from eulerlab.manual import book, desk, instruments
from eulerlab.manual.book import Limits, ManualBook, Refused, own
from eulerlab.manual.instruments import Instrument, NotTradable
from eulerlab.oms import journal
from eulerlab.oms.journal import verify_replay
from eulerlab.oms.killswitch import KillSwitch

SHARE = "NSE:TCS"
OPTION = "OPT:NIFTY:2026-12-29:26000:CE"
COIN = "DELTA:BTCUSD"
TERMS = {
    SHARE: Instrument(SHARE, tick=0.1),
    OPTION: Instrument(OPTION, tick=0.05, lot=65),
    COIN: Instrument(
        COIN,
        tick=0.5,
        multiplier=0.001,
        rate=85.0,
        leverages=(1, 10, 25, 50, 100, 150, 200),
        maintenance=0.0025,
        liquidation_fee=0.0005,
        margin_flat_to=100_000.0,
        funding_s=28_800,
    ),
}


class Market:
    """One book, a clock, and prices handed to it by the test."""

    def __init__(self, root: Path, at: datetime) -> None:
        self.root, self.at = root, at
        self.volume = 1000.0
        self.seen: dict[str, Tick] = {}
        self.tickets = 0
        self.funding: dict[int, tuple[float, float]] = {}
        self.open()

    def open(self) -> None:
        hub = Hub({})
        hub.last = self.seen.get  # type: ignore[method-assign, assignment]
        self.book = ManualBook(
            hub,
            root=self.root,
            kill_switch=KillSwitch(self.root / "KILL", self.root / "kill.jsonl"),
            look_up=TERMS.__getitem__,
            now=lambda: self.at,
            funding_paid=lambda _symbol, at: self.funding.get(at),
        )

    def price(
        self,
        last: float,
        *,
        key: str = SHARE,
        gap: float = 0.1,
        size: float = 1000,
        trade: bool = True,
        wait: float = 1.0,
        mark: float | None = None,
    ) -> None:
        """A second later: a trade at `last`, with a bid and an offer `gap` away."""
        self.at += timedelta(seconds=wait)
        if trade:
            self.volume += 10
        bids, asks = ((round(last - gap, 2), size),), ((round(last + gap, 2), size),)
        tick = Tick(key, last, self.at, self.at, 10.0, self.volume, bids=bids, asks=asks, mark=mark)
        self.seen[key] = tick
        self.book.on_tick(tick)

    def order(self, side: str, quantity: int, kind: str = "now", **more: Any) -> str:
        self.tickets += 1
        key = more.pop("key", SHARE)
        return self.book.place(f"ticket-{self.tickets}", key, side, quantity, kind, **more)

    def held(self, key: str = SHARE) -> int:
        position = self.book.ledger().positions.get(key)
        return position.quantity if position else 0

    def waiting(self, role: str) -> list[tuple[float, int]]:
        rows = self.book.view()["orders"]
        return [(o["price"], o["quantity"]) for o in rows if o["role"] == role]


@pytest.fixture
def market(tmp_path: Path) -> Market:
    made = Market(tmp_path / "book", datetime(2026, 12, 24, 5, 0, tzinfo=UTC))  # 10:30 IST
    made.price(100.0)
    return made


# --- what fills ----------------------------------------------------------------------------


def test_buy_now_takes_the_offer_and_no_more_than_the_cap(market: Market) -> None:
    market.order("buy", 10)
    position = market.book.ledger().positions[SHARE]
    assert (position.quantity, position.average) == (10, 100.1)
    assert market.book.ledger().costs > 0


def test_an_order_larger_than_the_offer_fills_what_is_shown_then_waits(market: Market) -> None:
    market.price(100.0, size=4)
    market.order("buy", 10)
    assert market.held() == 4
    assert market.waiting("entry") == [(100.3, 10)]  # 20 bps past the offer, on the price step
    market.price(100.0, size=50)
    assert market.held() == 10


def test_a_resting_order_waits_until_the_market_passes_it(market: Market) -> None:
    market.order("buy", 10, "limit", price=99.0)
    market.price(99.0)  # a trade at our price says nothing about our place in the queue
    assert market.held() == 0
    market.price(98.8, trade=False, gap=0.5)
    assert market.held() == 0  # quotes moved, nobody traded and no offer reached us
    market.price(98.8, gap=0.5)
    assert market.book.ledger().positions[SHARE].average == 99.0


def test_a_stop_that_is_jumped_over_fills_at_the_worse_price(market: Market) -> None:
    market.order("buy", 10, stop=98.0)
    assert market.waiting("stop") == [(98.0, 10)]
    market.price(97.5)
    assert market.held() == 0
    sold = next(d for d in market.book.view()["done"] if d["role"] == "stop")
    assert sold["average"] == 97.4


def test_a_stop_the_price_ran_past_is_chased_until_it_fills(market: Market) -> None:
    market.order("buy", 10, stop=98.0)
    market.price(90.0)  # past the stop's own limit of 97
    assert market.held() == 10
    market.price(90.0, wait=4)
    market.book.step()
    assert market.held() == 0


def test_a_target_fill_cancels_the_stop(market: Market) -> None:
    market.order("buy", 10, stop=98.0, target=103.0)
    market.price(103.5)
    assert market.held() == 0
    assert market.book.view()["orders"] == []
    market.price(97.0)
    assert market.held() == 0


def test_the_stop_and_target_follow_the_size_of_the_position(market: Market) -> None:
    market.order("buy", 10, stop=98.0, target=103.0)
    market.order("buy", 5)
    assert market.waiting("stop") == [(98.0, 15)]
    market.order("sell", 6)
    assert market.held() == 9
    assert market.waiting("stop") == [(98.0, 9)]
    assert market.waiting("target") == [(103.0, 9)]


def test_a_closing_order_can_never_open_a_position(market: Market) -> None:
    market.order("buy", 10)
    market.order("sell", 10, "limit", price=102.0)
    market.book.close(SHARE)
    assert market.held() == 0
    market.price(103.0)
    assert market.held() == 0


def test_closing_leaves_other_entries_and_closing_everything_does_not(market: Market) -> None:
    market.order("buy", 10, stop=95.0)
    market.order("buy", 10, "limit", price=98.0)
    market.book.close(SHARE)
    assert market.held() == 0
    assert market.waiting("entry") == [(98.0, 10)]
    market.order("buy", 10)
    market.book.close_all()
    assert (market.held(), market.book.view()["orders"]) == (0, [])


def test_the_same_press_sent_twice_is_one_order(market: Market) -> None:
    first = market.book.place("same-press", SHARE, "buy", 10, "now")
    assert market.book.place("same-press", SHARE, "buy", 10, "now") == first
    assert market.held() == 10


# --- changing an order -----------------------------------------------------------------------


def test_dragging_an_order_moves_it_and_keeps_its_stop(market: Market) -> None:
    placed = market.order("buy", 10, "limit", price=99.0, stop=97.0)
    moved = market.book.move(placed, price=99.53)
    assert market.waiting("entry") == [(99.5, 10)]
    market.price(99.2)
    assert market.held() == 10
    assert market.waiting("stop") == [(97.0, 10)]
    with pytest.raises(Refused, match="no longer waiting"):
        market.book.move(moved, price=99.0)


def test_a_position_can_be_given_a_stop_later_and_lose_it(market: Market) -> None:
    market.order("sell", 10)
    market.book.protect(SHARE, stop=102.0)
    market.book.protect(SHARE, stop=101.0)
    assert market.waiting("stop") == [(101.0, 10)]
    with pytest.raises(Refused, match="already past"):
        market.book.protect(SHARE, stop=99.0)
    market.book.protect(SHARE, stop=None)
    assert market.waiting("stop") == []


def test_dragging_cannot_go_round_the_size_limit(market: Market) -> None:
    market.book.set_limits(Limits(position=500_000))
    placed = market.order("buy", 4990, "limit", price=99.0)
    market.price(110.0)
    with pytest.raises(Refused, match="in one symbol"):
        market.book.move(placed, price=109.0)


# --- what is refused ---------------------------------------------------------------------------


def test_late_prices_stop_entries_but_not_a_close(market: Market) -> None:
    market.order("buy", 10)
    market.at += timedelta(seconds=30)
    with pytest.raises(Refused, match="late"):
        market.order("buy", 10, "limit", price=99.0)
    market.book.close(SHARE)
    assert market.held() == 10  # no price to fill at yet
    market.price(99.0, wait=30)
    market.price(99.0, wait=4)
    market.book.step()
    assert market.held() == 0


@pytest.mark.parametrize(
    ("order", "why"),
    [
        ({"side": "sell", "quantity": 1, "product": "delivery"}, "Delivery"),
        ({"side": "buy", "quantity": 1, "kind": "stop", "price": 99.0}, "above the price"),
        ({"side": "buy", "quantity": 1, "stop": 101.0}, "stop goes below"),
        ({"side": "sell", "quantity": 1, "target": 101.0}, "target goes below"),
        ({"side": "buy", "quantity": 1, "kind": "limit"}, "Give a price"),
    ],
)
def test_orders_that_make_no_sense(market: Market, order: dict[str, Any], why: str) -> None:
    with pytest.raises(Refused, match=why):
        market.order(order.pop("side"), order.pop("quantity"), order.pop("kind", "now"), **order)
    assert market.book.view()["orders"] == []


def test_options_trade_in_whole_lots(market: Market) -> None:
    market.price(150.0, key=OPTION)
    with pytest.raises(Refused, match="multiple of 65"):
        market.order("buy", 60, key=OPTION)
    market.order("buy", 130, key=OPTION)
    assert market.held(OPTION) == 130


def test_the_kill_switch_stops_entries_but_not_a_close(market: Market) -> None:
    market.order("buy", 10)
    market.book.oms.kill_switch.trip("test")
    with pytest.raises(Refused, match="kill switch"):
        market.order("buy", 10)
    market.book.close(SHARE)
    assert market.held() == 0


def test_the_kill_switch_cancels_a_waiting_entry_and_keeps_the_stop(market: Market) -> None:
    market.order("buy", 10, stop=95.0)
    market.order("buy", 10, kind="limit", price=90.0)
    market.book.oms.kill_switch.trip("test")
    market.book.step()
    assert [o["role"] for o in market.book.view()["orders"]] == ["stop"]
    assert market.held() == 10


def test_closed_trades_add_up_to_the_books_result(market: Market) -> None:
    market.price(50_000, key=COIN, gap=0.5)
    market.order("buy", 4, key=COIN, leverage=10)
    held = market.book.ledger().positions[COIN]
    paid_in = held.costs
    market.book.funding.append(  # the journal stamps fills by the real clock
        {
            "key": COIN,
            "at": datetime.now(UTC).isoformat(),
            "rate": 0,
            "price": 0,
            "quantity": 4,
            "rupees": -8.0,
        }
    )
    market.price(51_000, key=COIN, gap=0.5)
    market.order("sell", 1, key=COIN)
    market.price(49_000, key=COIN, gap=0.5)
    market.book.close(COIN)
    rest, part = market.book.closed()
    assert (part["way"], part["quantity"], rest["quantity"]) == ("long", 1, 3)
    assert part["opened"] == rest["opened"] < part["closed"] < rest["closed"]
    assert (part["funding"], rest["funding"]) == (-2.0, -6.0)
    assert part["costs"] > paid_in / 4
    assert part["made"] > 0 > rest["made"]
    assert part["margin"] * 3 == pytest.approx(rest["margin"])
    assert part["net"] + rest["net"] == pytest.approx(market.book.total())


def test_there_is_no_limit_until_the_operator_sets_one(market: Market) -> None:
    market.order("buy", 60_000)  # ₹60,00,000
    market.price(50.0)
    market.book.step()
    market.order("buy", 1)
    assert set(market.book.view()["limits"].values()) == {None}


def test_the_operators_limits_hold_and_can_be_changed(market: Market) -> None:
    market.book.set_limits(Limits(order=1_000, position=1_500, orders=3))
    market.open()  # they are kept
    with pytest.raises(Refused, match="Your limit is ₹1,000"):
        market.order("buy", 11)
    market.order("buy", 9)
    with pytest.raises(Refused, match="in one symbol"):
        market.order("buy", 9)
    market.order("sell", 9)  # closing is not counted
    market.order("buy", 1)
    market.order("buy", 1)
    with pytest.raises(Refused, match="3 new orders a day"):
        market.order("buy", 1)
    market.book.set_limits(Limits())
    market.order("buy", 1000)


def test_a_day_stopped_by_a_loss_goes_on_when_the_limit_is_raised(market: Market) -> None:
    market.book.set_limits(Limits(loss=1_000))
    market.order("buy", 1000)
    market.price(98.0)
    with pytest.raises(Refused, match="loss limit of ₹1,000"):
        market.order("buy", 1)
    market.book.set_limits(Limits(loss=1_500))  # still past it
    assert market.book.view()["stopped"]
    market.book.set_limits(Limits(loss=50_000))
    market.order("buy", 1)


def test_the_daily_loss_limit_ends_the_day_and_not_the_next(market: Market) -> None:
    market.book.set_limits(Limits(loss=10_000))
    market.order("buy", 2000)
    market.order("buy", 10, "limit", price=90.0)
    market.price(94.0)
    market.book.step()
    assert market.book.view()["stopped"]
    assert market.waiting("entry") == []
    with pytest.raises(Refused, match="loss limit"):
        market.order("buy", 1)
    market.book.close(SHARE)
    market.price(94.0)
    assert market.held() == 0
    market.at += timedelta(days=4)  # the 25th is a holiday, then a weekend
    market.price(94.0)
    market.order("buy", 1)
    assert market.held() == 1


# --- the clock ------------------------------------------------------------------------------------


def test_intraday_closes_itself_and_delivery_does_not(market: Market) -> None:
    market.order("buy", 10)
    market.price(100.0, key="NSE:TCS")
    market.at = datetime(2026, 12, 24, 9, 56, tzinfo=UTC)  # 15:26 IST
    market.price(100.0)
    market.book.step()
    assert market.held() == 0
    with pytest.raises(Refused, match="Too late"):
        market.order("buy", 10)
    market.order("buy", 10, product="delivery")
    market.price(100.0)
    market.book.step()
    assert market.held() == 10


def test_a_days_order_ends_with_the_day_and_a_stop_does_not(market: Market) -> None:
    market.order("buy", 10, product="delivery", stop=95.0)
    market.order("buy", 10, "limit", price=98.0)
    market.at = datetime(2026, 12, 24, 10, 5, tzinfo=UTC)  # 15:35 IST
    market.book.step()
    assert market.waiting("entry") == []
    assert market.waiting("stop") == [(95.0, 10)]


def test_an_option_that_expired_unseen_is_settled_by_hand(market: Market) -> None:
    market.price(150.0, key=OPTION)
    market.order("buy", 65, key=OPTION)
    with pytest.raises(Refused, match="expired"):
        market.book.settle(OPTION, 80)
    market.at = datetime(2026, 12, 30, 5, 0, tzinfo=UTC)
    market.seen.clear()
    assert market.book.view()["positions"][0]["expired"]
    market.book.settle(OPTION, 80)
    assert market.held(OPTION) == 0
    assert market.book.ledger().realised == pytest.approx((80 - 150.1) * 65)


# --- money ----------------------------------------------------------------------------------------


def test_a_coin_is_counted_in_contracts_and_rupees(market: Market) -> None:
    market.price(60_000.0, key=COIN, gap=0.5)
    market.order("buy", 10, key=COIN)
    market.price(61_000.0, key=COIN, gap=0.5)
    market.order("sell", 10, key=COIN)
    ledger = market.book.ledger()
    assert ledger.realised == pytest.approx((60_999.5 - 60_000.5) * 0.01 * 85)
    turnover = (60_999.5 + 60_000.5) * 0.01 * 85
    assert ledger.costs == pytest.approx(turnover * 0.0005 * 1.18, rel=1e-3)


def test_an_order_filled_in_parts_pays_one_brokerage(market: Market) -> None:
    whole = TERMS[OPTION]
    market.price(150.0, key=OPTION, size=65)
    market.order("buy", 130, key=OPTION)
    market.price(150.0, key=OPTION)
    ledger = market.book.ledger()
    average = ledger.positions[OPTION].average
    side = Side.BUY
    assert ledger.costs == pytest.approx(whole.cost(side, average, 130, market.at.date(), "carry"))


# --- crypto with leverage ------------------------------------------------------------------------------


def coin_at(market: Market, price: float, mark: float | None = None) -> None:
    market.price(price, key=COIN, gap=0.5, size=100_000, mark=mark or price)


def test_leverage_sets_aside_a_share_of_the_value(market: Market) -> None:
    coin_at(market, 50_000.0)
    market.order("buy", 10, key=COIN, leverage=10)
    (held,) = market.book.view()["positions"]
    value = 50_000.5 * 0.01 * 85
    assert held["margin"] == pytest.approx(value / 10)
    assert held["liquidation"] == pytest.approx(50_000.5 * (1 - 0.1 + 0.0025))
    wallet = market.book.wallet()
    assert wallet["money"] == pytest.approx(100_000 - value * 0.0005 * 1.18)
    assert wallet["free"] == pytest.approx(wallet["money"] - value / 10)
    market.order("sell", 5, key=COIN)
    assert market.book.view()["positions"][0]["margin"] == pytest.approx(value / 20)
    market.order("sell", 5, key=COIN)
    assert market.book.wallet()["margin"] == 0


def test_no_stop_or_target_is_ever_added(market: Market) -> None:
    coin_at(market, 50_000.0)
    market.order("buy", 1, key=COIN, leverage=200)
    assert market.book.view()["orders"] == []


def test_leverage_and_margin_are_deltas(market: Market) -> None:
    coin_at(market, 50_000.0)
    with pytest.raises(Refused, match="up to 200x"):
        market.order("buy", 1, key=COIN, leverage=201)
    market.price(100.0)
    with pytest.raises(Refused, match="No leverage"):
        market.order("buy", 1, leverage=2)
    coin_at(market, 50_000.0)
    with pytest.raises(Refused, match="wallet has"):
        market.order("buy", 30, key=COIN)  # ₹127,500 in full
    waiting = market.order("buy", 30, "limit", price=49_000.0, key=COIN, leverage=2)
    assert market.book.wallet()["margin"] == pytest.approx(49_000 * 0.03 * 85 / 2)
    with pytest.raises(Refused, match="wallet has"):
        market.order("buy", 30, "limit", price=49_000.0, key=COIN, leverage=2)
    market.book.move(waiting, price=49_500.0)  # its own margin does not count twice
    market.book.cancel(next(o["id"] for o in market.book.view()["orders"]))
    assert market.book.wallet()["free"] == 100_000


@pytest.mark.parametrize("side", ["buy", "sell"])
def test_liquidation_follows_the_fair_price_and_costs_no_more_than_the_margin(
    market: Market, side: str
) -> None:
    way = 1 if side == "buy" else -1
    coin_at(market, 50_000.0)
    market.order(side, 10, key=COIN, leverage=50)
    market.order(side, 10, "limit", price=50_000.0 - way * 5_000, key=COIN, leverage=50)
    paid = market.book.ledger().costs
    margin = market.book.ledger().positions[COIN].margin
    coin_at(market, 50_000.0 - way * 1_500, mark=50_000.0)  # one wild trade
    assert market.held(COIN) == 10 * way
    coin_at(market, 50_000.0 - way * 1_500, mark=50_000.0 - way * 900)
    assert market.held(COIN) == 0
    assert market.waiting("entry") == []
    ledger = market.book.ledger()
    assert ledger.costs - paid - ledger.realised == pytest.approx(margin, rel=1e-3)
    assert any(d["role"] == "liquidation" for d in market.book.view()["done"])


def test_a_gentle_liquidation_leaves_what_the_charges_did_not_take(market: Market) -> None:
    coin_at(market, 50_000.0)
    market.order("buy", 10, key=COIN, leverage=10)
    paid = market.book.ledger().costs
    margin = market.book.ledger().positions[COIN].margin
    coin_at(market, 45_120.0)
    ledger = market.book.ledger()
    value = 45_119.5 * 0.01 * 85
    assert ledger.costs - paid == pytest.approx(value * (0.0005 + 0.0005) * 1.18, rel=1e-3)
    assert ledger.costs - paid - ledger.realised < margin


def test_funding_is_paid_once_at_deltas_rate_even_after_a_night_off(
    market: Market, monkeypatch: pytest.MonkeyPatch
) -> None:

    def clock() -> str:
        return market.at.isoformat()

    monkeypatch.setattr(journal, "_now", clock)
    coin_at(market, 50_000.0)
    market.order("sell", 10, key=COIN, leverage=10)
    eight = int(datetime(2026, 12, 24, 8, tzinfo=UTC).timestamp())
    market.book.pay_funding()
    assert market.book.funding == []
    market.at = datetime(2026, 12, 24, 16, 30, tzinfo=UTC)
    market.funding = {eight + 28_800: (0.0002, 51_000.0)}
    market.open()
    market.book.pay_funding()
    assert market.book.funding == []  # the earlier one first
    market.funding[eight] = (0.0001, 50_000.0)
    market.book.pay_funding()
    market.book.pay_funding()
    market.open()
    market.book.pay_funding()
    rows = [(f["rate"], f["rupees"]) for f in market.book.funding]
    assert rows == [
        (0.0001, pytest.approx(50_000 * 0.01 * 85 * 0.0001)),  # short, so it is paid
        (0.0002, pytest.approx(51_000 * 0.01 * 85 * 0.0002)),
    ]
    assert market.book.view()["positions"][0]["funding"] == pytest.approx(sum(r for _, r in rows))


# --- restarts ----------------------------------------------------------------------------------------


def test_a_restart_keeps_everything_and_loses_no_stop(market: Market) -> None:
    market.order("buy", 10, stop=98.0)
    market.order("buy", 10, "limit", price=99.0)
    before = market.book.view()
    market.open()
    after = market.book.view()
    assert after["positions"] == before["positions"]
    assert {o["id"] for o in after["orders"]} == {o["id"] for o in before["orders"]}
    market.price(97.5)
    market.price(97.4)
    assert market.held() == 0
    assert verify_replay(market.book.oms.journal) == []


def test_a_fill_the_book_did_not_hear_of_still_gets_its_stop(market: Market) -> None:
    """The process died between the exchange's fill and our record of it."""
    market.order("buy", 10, "limit", price=99.0, stop=97.0)
    tick = replace(market.seen[SHARE], price=98.5, day_volume=market.volume + 5)
    assert market.book.exchange.match(tick)
    market.open()
    assert market.held() == 10
    assert market.waiting("stop") == [(97.0, 10)]


def test_one_process_owns_the_book(tmp_path: Path) -> None:
    held = own(tmp_path)
    assert held is not None
    assert own(tmp_path) is None
    held.close()
    again = own(tmp_path)
    assert again is not None
    again.close()


# --- what can be traded --------------------------------------------------------------------------------


def test_the_terms_come_from_the_exchanges_own_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    listed = {
        "NSE:TCS": options.Contract(1, "NSE_EQ", "ES", 1, 0.1),
        "NSE:NIFTYBEES": options.Contract(2, "NSE_EQ", "ETF", 1, 0.01),
    }
    monkeypatch.setattr(options, "contracts", lambda: listed)
    assert instruments.instrument("NSE:TCS") == Instrument("NSE:TCS", tick=0.1)
    assert instruments.instrument("NSE:NIFTYBEES").fund
    with pytest.raises(NotTradable, match="index"):
        instruments.instrument("NSE:NIFTY 50")
    with pytest.raises(NotTradable, match="not on today's list"):
        instruments.instrument("NSE:NOSUCH")
    coin: dict[str, Any] = {"contract_type": "perpetual_futures", "notional_type": "vanilla"}
    coin |= {"tick_size": "0.05", "contract_value": "0.01"}
    coin |= {"initial_margin": "0.5", "maintenance_margin": "0.25"}
    coin |= {
        "max_leverage_notional": "100000",
        "ui_config": {"leverage_slider_values": [1, 50, 200]},
    }
    coin |= {
        "product_specs": {"isolated_liq_penalty_factor": 0.001, "rate_exchange_interval": 28800}
    }
    monkeypatch.setattr(delta, "product", lambda s: coin if s == "ETHUSD" else None)
    instruments._coin.cache_clear()
    rate = load_manual_trading().usd_inr
    assert instruments.instrument("DELTA:ETHUSD") == Instrument(
        "DELTA:ETHUSD",
        tick=0.05,
        multiplier=0.01,
        rate=rate,
        leverages=(1, 50, 200),
        maintenance=0.0025,
        liquidation_fee=0.001,
        margin_flat_to=100_000.0,
        funding_s=28_800,
    )
    with pytest.raises(NotTradable, match="does not list"):
        instruments.instrument("DELTA:NOSUCH")
    instruments._coin.cache_clear()


def test_paper_orders_are_the_operators_workspace_only() -> None:
    assert any("/api/manual/order".startswith(p) for p in accounts.PLATFORM_ONLY)


def test_the_routes_run_one_book_and_say_why_they_refuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = FastAPI()
    app.include_router(manual_routes.router)
    client = TestClient(app)
    assert client.get("/api/manual/book").status_code == 503
    monkeypatch.setattr(book, "ROOT", tmp_path)
    monkeypatch.setenv("EULERLAB_MANUAL", "1")
    monkeypatch.setattr(options, "contracts", dict)
    stop = threading.Event()
    desk.start(stop)
    try:
        for _ in range(200):
            if desk.version() >= 0:
                break
            time.sleep(0.02)
        assert client.get("/api/manual/book").json()["positions"] == []
        order = {"ticket": "12345678", "key": SHARE, "side": "buy", "quantity": 1, "kind": "now"}
        said = client.post("/api/manual/order", json=order)
        assert (said.status_code, said.json()["detail"][:16]) == (409, "TCS is not on to")
        assert client.post("/api/manual/order", json={**order, "price": -1}).status_code == 422
    finally:
        stop.set()
    for _ in range(200):
        if desk.version() < 0:
            break
        time.sleep(0.02)
    assert desk.version() == -1
