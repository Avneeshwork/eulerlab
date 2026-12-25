"""Option structures (ADR-282): what they are worth, how their legs are sent, and what
happens when only some of them fill."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from eulerlab.broker import dhan, dhan_options
from eulerlab.live import options, ticks
from eulerlab.live.hub import Hub
from eulerlab.live.ticks import Tick
from eulerlab.manual.book import Refused
from eulerlab.manual.instruments import Instrument
from eulerlab.manual.real import PHRASE
from eulerlab.master.derivatives import Right
from eulerlab.oms.broker import BrokerUnreachable
from eulerlab.oms.ems import Governor
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.structures import board, book, check
from eulerlab.structures.board import Chains, build
from eulerlab.structures.book import Limits, StructureBook, Wish
from eulerlab.structures.ready import SHAPES, NoStrikes, place
from eulerlab.structures.value import Leg, curve, ends_at, profit, sensitivities, summarise
from pretend_dhan import EXPIRY, STRIKES, PretendDhan, contracts, key

DAY = date(2026, 12, 29)
NOW = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)  # Monday 10:30 in India
CALL, PUT = Right.CALL, Right.PUT


def leg(strike: float, right: Right, quantity: int, price: float, vol: float | None = None) -> Leg:
    return Leg(strike, right, DAY, quantity, price, vol)


# --- what they are worth ---------------------------------------------------------------------


def test_a_spread_has_exact_ends_and_one_break_even() -> None:
    at = summarise(
        [leg(26_000, CALL, 65, 100), leg(26_200, CALL, -65, 30)], 26_000, vol=0.12, now=NOW
    )
    assert (at.most, at.least) == (65 * 130, -65 * 70)
    assert at.breakevens == [26_070]
    assert at.chance is not None and 0.2 < at.chance < 0.5
    assert at.exact


def test_what_can_run_away_is_called_unlimited() -> None:
    straddle = [leg(26_000, CALL, -65, 100), leg(26_000, PUT, -65, 90)]
    at = summarise(straddle, 26_000, vol=0.12, now=NOW)
    assert (at.most, at.least) == (65 * 190, None)
    assert at.breakevens == [25_810, 26_190]
    bought = summarise([leg(26_000, CALL, 65, 100)], 26_000, vol=0.12, now=NOW)
    assert (bought.most, bought.least) == (None, -6500)
    # A sold put stops losing at zero, so its worst is a number, however large.
    put = summarise([leg(26_000, PUT, -65, 90)], 26_000, vol=0.12, now=NOW)
    assert (put.most, put.least) == (65 * 90, 65 * (90 - 26_000))


def test_the_chances_of_a_structure_and_its_mirror_add_to_one() -> None:
    legs = [leg(25_800, PUT, -65, 20), leg(26_200, CALL, -65, 22), leg(26_400, CALL, 65, 5)]
    mirror = [leg(x.strike, x.right, -x.quantity, x.price) for x in legs]
    one, other = (summarise(x, 26_000, vol=0.12, now=NOW).chance for x in (legs, mirror))
    assert one is not None and other is not None
    assert math.isclose(one + other, 1.0, abs_tol=1e-6)


def test_before_expiry_an_option_is_worth_its_price_here_and_its_ends_there() -> None:
    from eulerlab.options.iv import implied_vol
    from eulerlab.structures.value import years_left

    vol = implied_vol(
        price=120, forward=26_000, strike=26_000, years=years_left(DAY, NOW), discount=1, right=CALL
    )
    held = [leg(26_000, CALL, 65, 120, vol)]
    assert abs(profit(held, 26_000, NOW)) < 0.01
    points = {x: (end, now) for x, end, now in curve(held, 26_000, NOW, {}, 0.02)}
    assert points[26_000.0][0] == -65 * 120  # a corner is a point of its own
    assert all(now >= end - 1e-6 for end, now in points.values())
    feel = sensitivities(held, 26_000, NOW, {})
    assert 0.4 * 65 < feel["delta"] < 0.6 * 65
    assert feel["theta"] < 0 < feel["vega"]


def test_a_calendar_is_looked_at_on_its_first_expiry_and_says_it_is_a_model() -> None:
    later = Leg(26_000, CALL, date(2027, 1, 25), 65, 400, 0.12)
    at = summarise([leg(26_000, CALL, -65, 110, 0.12), later], 26_000, vol=0.12, now=NOW)
    assert not at.exact
    assert at.least is not None and at.most is not None
    assert at.least >= -65 * 290 - 1 and at.most > 0
    assert len(at.breakevens) == 2


# --- the chain ----------------------------------------------------------------------------------


@pytest.fixture
def pretend(monkeypatch: pytest.MonkeyPatch) -> PretendDhan:
    made = PretendDhan(NOW)
    monkeypatch.setattr(options, "contracts", contracts)
    monkeypatch.setattr(options, "token", lambda: "x")
    monkeypatch.setattr(options, "client_id", lambda _token: "11")
    monkeypatch.setattr(ticks, "_trading_day", lambda day: day.weekday() < 5)
    monkeypatch.setattr(board, "EVERY_S", 0.0)
    return made


def the_board(pretend: PretendDhan) -> board.Board:
    snap = board.read(
        "NIFTY", EXPIRY, pretend.chain({"UnderlyingScrip": 13, "Expiry": EXPIRY}), NOW
    )
    made = build("NIFTY", DAY, snap, lambda _key: None, STRIKES, NOW)
    assert made is not None
    return made


def test_the_board_finds_the_volatility_the_prices_were_made_with(pretend: PretendDhan) -> None:
    made = the_board(pretend)
    assert abs(made.forward - 26_000) < 1
    assert made.near == 26_000
    assert made.vol is not None and abs(made.vol - 0.12) < 0.002
    shown = board.view(made, 5)
    assert len(shown["rows"]) == 11
    middle = shown["rows"][5]
    assert middle["strike"] == 26_000
    assert abs(middle["call"]["delta"] - 0.5) < 0.02 and abs(middle["put"]["delta"] + 0.5) < 0.02
    assert middle["call"]["oi_change"] == middle["call"]["oi"] - 60_000


def test_the_later_of_feed_and_chain_is_shown(pretend: PretendDhan) -> None:
    name = key(26_000, "CE")
    snap = board.read(
        "NIFTY", EXPIRY, pretend.chain({"UnderlyingScrip": 13, "Expiry": EXPIRY}), NOW
    )
    after, before = NOW + timedelta(seconds=1), NOW - timedelta(seconds=1)
    for at, expected in ((after, 7.0), (before, snap.quotes[name].bid)):
        tick = ticks.Tick(name, 8.0, at, at, bids=((7.0, 65),), asks=((9.0, 65),))
        got = board.newest(snap.quotes[name], tick)
        assert got is not None and got.bid == expected
        assert got.open_interest == snap.quotes[name].open_interest


def test_a_chain_is_not_asked_for_again_too_soon(
    pretend: PretendDhan, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(board, "EVERY_S", 60.0)
    asked = []

    def ask(_path: str, body: dict[str, Any]) -> dict[str, Any]:
        asked.append(body)
        return pretend.chain(body)

    chains = Chains(ask, now=lambda: NOW)
    for _ in range(3):
        snap, problem = chains.get("NIFTY", EXPIRY)
        assert snap is not None and problem == ""
    assert asked == [{"UnderlyingScrip": 13, "UnderlyingSeg": "IDX_I", "Expiry": EXPIRY}]


def test_when_dhan_fails_the_last_chain_stays_and_the_reason_is_told(pretend: PretendDhan) -> None:
    broken = False

    def ask(_path: str, body: dict[str, Any]) -> dict[str, Any]:
        if broken:
            raise dhan.DhanRefused("DH-902", "")
        return pretend.chain(body)

    chains = Chains(ask, now=lambda: NOW)
    first, _ = chains.get("NIFTY", EXPIRY)
    broken = True
    again, problem = chains.get("NIFTY", EXPIRY)
    assert again is first and "Dhan says this account may not" in problem


# --- ready-made ------------------------------------------------------------------------------------


@pytest.mark.parametrize("shape", SHAPES)
def test_every_ready_structure_lands_on_strikes_that_make_sense(
    shape: str, pretend: PretendDhan
) -> None:
    made = the_board(pretend)
    legs = place(SHAPES[shape], made)
    assert len({k for k, _ in legs}) == len(SHAPES[shape].legs)
    priced = []
    for name, side in legs:
        quote = made.quotes[name]
        price = quote.ask if side > 0 else quote.bid
        assert price
        priced.append(book.leg_of(name, side * 65, price))
    at = summarise(priced, 26_000, vol=0.12, now=NOW)
    assert at.breakevens
    naked = shape in ("short-straddle", "short-strangle")
    assert (at.least is None) == naked


def test_a_ready_structure_needs_prices(pretend: PretendDhan) -> None:
    pretend.no_offers = {k for k in contracts() if k.endswith("CE")}
    with pytest.raises(NoStrikes):
        place(SHAPES["straddle"], the_board(pretend))


# --- the book ---------------------------------------------------------------------------------------


class Room:
    """A book, a clock, and a pretend Dhan."""

    def __init__(self, root: Path, pretend: PretendDhan, money: book.Money) -> None:
        self.root, self.dhan, self.money = root, pretend, money
        self.tickets = 0
        self.gone: set[str] = set()
        self.before = 0
        self.open()

    def open(self) -> None:
        client = dhan.DhanClient(send=self.dhan.send, token=lambda: "x")

        def ask(path: str, body: dict[str, Any]) -> dict[str, Any]:
            return dict(client.call("POST", path, body=body))

        self.chains = Chains(ask, now=lambda: self.dhan.at)
        self.book = StructureBook(
            self.money,
            Hub({}),
            self.chains,
            root=self.root,
            client=client,
            kill_switch=KillSwitch(self.root / "KILL", self.root / "kill.jsonl"),
            governor=Governor(1000),
            look_up=lambda k: Instrument(k, tick=0.05, lot=65),
            now=lambda: self.dhan.at,
        )
        self.book.sender.quote = self._quote

    def _quote(self, name: str) -> Tick | None:
        return (
            None if name in self.gone and len(self.sides()) > self.before else self.book.quote(name)
        )

    def wait(self, seconds: float = 1.0, *, level: float | None = None) -> None:
        self.dhan.at += timedelta(seconds=seconds)
        if level is not None:
            self.dhan.level = level
        for held in self.chains._held.values():
            held.asked = -math.inf
        self.chains.get("NIFTY", EXPIRY)
        self.book.account = self.book.oms.adapter.positions() if self.money == "real" else {}
        self.book.step()

    def send(
        self, *legs: tuple[float, str, int], lots: int = 1, gone: Any = (), **more: Any
    ) -> str:
        """Both presses. Nobody trades what is in `gone` once the first order is out."""
        self.gone, self.before = set(gone), len(self.sides())
        self.chains.get("NIFTY", EXPIRY)
        wishes = [Wish(key(s, r), side, lots) for s, r, side in legs]
        asked = {"keep": False, "before_expiry": False, **more}
        found = self.book.review("Test", wishes, **asked)
        self.tickets += 1
        return self.book.place(f"ticket-{self.tickets}", found["pass"])

    def row(self, number: str) -> dict[str, Any]:
        seen = self.book.view()
        return next(r for r in seen["open"] + seen["closed"] if r["id"] == number)

    def sides(self) -> list[tuple[str, str]]:
        """Every order that was sent, in order."""
        sent = [e.detail for e in self.book.oms.journal.read() if e.event == "created"]
        return [(str(d["side"]).upper(), str(d["symbol"])) for d in sent]


CONDOR = ((25_700, "PE", 1), (25_800, "PE", -1), (26_200, "CE", -1), (26_300, "CE", 1))


@pytest.fixture
def paper(tmp_path: Path, pretend: PretendDhan) -> Room:
    return Room(tmp_path / "paper", pretend, "paper")


@pytest.fixture
def real(tmp_path: Path, pretend: PretendDhan) -> Room:
    room = Room(tmp_path / "real", pretend, "real")
    assert check.check(room.book.client, room.chains, room.root) == 0
    pretend.asked.clear()
    room.book.switch_on(PHRASE)
    return room


def test_what_is_bought_goes_first_and_what_is_bought_back_first(paper: Room) -> None:
    number = paper.send(*CONDOR)
    paper.wait()
    assert paper.row(number)["state"] == "open"
    assert [side for side, _ in paper.sides()] == ["BUY", "BUY", "SELL", "SELL"]
    paper.book.close(number)
    paper.wait()
    assert [side for side, _ in paper.sides()[4:]] == ["BUY", "BUY", "SELL", "SELL"]
    row = paper.row(number)
    assert row["state"] == "closed" and not any(x["held"] for x in row["legs"])
    # In and out at once costs the gap on four legs, and charges.
    assert row["made"] == pytest.approx(-4 * 0.5 * 65 - row["costs"], abs=0.5)


def test_the_books_worst_and_best_are_the_payoffs_less_charges(paper: Room) -> None:
    number = paper.send(*CONDOR)
    paper.wait()
    row = paper.row(number)
    credit = sum(-x["side"] * x["entry"] * 65 for x in row["legs"])
    assert row["most"] == pytest.approx(credit - row["costs"], abs=0.01)
    assert row["least"] == pytest.approx(credit - 100 * 65 - row["costs"], abs=0.01)


def test_when_a_sold_leg_does_not_fill_the_bought_ones_are_closed(paper: Room) -> None:
    number = paper.send(*CONDOR, gone={key(26_200, "CE")})
    paper.wait()
    assert paper.row(number)["state"] == "opening"
    for _ in range(9):
        paper.wait(3)
    row = paper.row(number)
    assert row["state"] == "closed" and "Not every leg filled in time" in row["why"]
    assert not any(x["held"] for x in row["legs"])


def test_the_operator_may_keep_what_filled_and_finish_it_later(paper: Room) -> None:
    number = paper.send(*CONDOR, keep=True, gone={key(26_200, "CE")})
    for _ in range(10):
        paper.wait(3)
    assert paper.row(number)["state"] == "part"
    assert [x["held"] for x in paper.row(number)["legs"]] == [65, -65, 0, 65]
    paper.gone = set()
    paper.book.finish(number)
    paper.wait()
    assert paper.row(number)["state"] == "open"


def test_nothing_is_sent_past_the_worst_price_of_the_review(paper: Room) -> None:
    paper.chains.get("NIFTY", EXPIRY)
    found = paper.book.review(
        "Test", [Wish(key(26_000, "CE"), 1, 1)], keep=False, before_expiry=False
    )
    paper.dhan.level = 26_100  # the call is far dearer when the second press comes
    paper.dhan.at += timedelta(seconds=1)
    paper.chains._held["NIFTY", EXPIRY].asked = -math.inf
    paper.chains.get("NIFTY", EXPIRY)
    number = paper.book.place("ticket-1", found["pass"])
    for _ in range(12):
        paper.wait(3)
    row = paper.row(number)
    assert row["never"] and "moved away" in row["why"]
    assert paper.sides() == []


def test_a_large_leg_is_cut_at_the_exchanges_limit(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1), lots=60)
    paper.wait()
    assert paper.book.paper is not None
    sizes = [o["quantity"] for o in paper.book.paper._state["orders"].values()]
    assert sizes == [27 * 65, 27 * 65, 6 * 65]
    assert paper.row(number)["legs"][0]["filled"] == 60 * 65


def test_a_pass_works_once_and_a_ticket_is_one_structure(paper: Room) -> None:
    paper.chains.get("NIFTY", EXPIRY)
    wish = [Wish(key(26_000, "CE"), 1, 1)]
    token = paper.book.review("Test", wish, keep=False, before_expiry=False)["pass"]
    assert paper.book.place("ticket-1", token) == paper.book.place("ticket-1", token)
    assert len(paper.book.structures) == 1
    with pytest.raises(Refused, match="too old"):
        paper.book.place("ticket-2", token)


def test_a_stop_on_the_whole_structure_must_hold_for_a_moment(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1))
    paper.wait()
    paper.book.set_exits(number, stop=2000, target=None, before_expiry=False)
    paper.wait(level=25_900)
    paper.wait(1, level=26_000)  # an odd price, gone a second later
    paper.wait(5)
    assert paper.row(number)["state"] == "open"
    paper.wait(level=25_900)
    paper.wait(4)
    paper.wait(1)
    row = paper.row(number)
    assert row["state"] == "closed" and "Your stop" in row["why"]


def test_no_limit_is_set_until_the_operator_sets_one(paper: Room) -> None:
    assert paper.book.limits == Limits(None, None, None)
    paper.book.set_limits(Limits(risk=5000))
    with pytest.raises(Refused, match="without a limit"):
        paper.send((26_000, "CE", -1), (26_000, "PE", -1))
    with pytest.raises(Refused, match="Your limit is ₹5,000"):
        paper.send((26_000, "CE", 1), lots=5)
    paper.book.set_limits(Limits(count=1))
    paper.send((26_000, "CE", 1))
    with pytest.raises(Refused, match="limit of 1"):
        paper.send((26_000, "PE", 1))


def test_the_loss_limit_stops_new_ones_and_leaves_open_ones(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1))
    paper.wait()
    paper.book.set_limits(Limits(loss=2000))
    paper.wait(level=25_800)
    assert paper.row(number)["state"] == "open"
    with pytest.raises(Refused, match="loss limit"):
        paper.send((26_000, "PE", 1))
    paper.book.close(number)
    paper.wait()
    assert paper.row(number)["state"] == "closed"


def test_the_kill_switch_stops_an_opening_and_still_lets_it_close(paper: Room) -> None:
    number = paper.send(*CONDOR, gone={key(26_200, "CE"), key(25_800, "PE")})
    paper.book.oms.kill_switch.trip("test")
    paper.wait()
    paper.wait()
    paper.wait()
    row = paper.row(number)
    assert row["state"] == "closed" and not any(x["held"] for x in row["legs"])


def test_at_expiry_it_is_settled_at_the_closing_level(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1), (26_200, "CE", -1))
    paper.wait()
    paper.dhan.at = ends_at(DAY) + timedelta(minutes=5)
    paper.wait(level=26_150)
    assert paper.row(number)["state"] == "open"  # too soon after the close
    paper.wait(400)
    row = paper.row(number)
    assert row["state"] == "closed" and "26,150" in row["why"]
    paid = sum(x["side"] * x["entry"] * 65 for x in row["legs"])
    tax = 0.0015 * 150 * 65 + 23.6
    assert row["made"] == pytest.approx(150 * 65 - paid - row["costs"] - tax, abs=0.05)


def test_one_that_expired_unseen_waits_for_the_operators_figure(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1))
    paper.wait()
    with pytest.raises(Refused, match="Only an expired"):
        paper.book.settle(number, 26_100)
    paper.dhan.at += timedelta(days=3)
    paper.book.step()
    assert paper.row(number)["legs"][0]["expired"]
    paper.book.settle(number, 25_900)
    assert paper.row(number)["state"] == "closed"


def test_close_before_expiry_happens_when_asked(paper: Room) -> None:
    number = paper.send((26_000, "CE", 1), before_expiry=True)
    paper.wait()
    paper.dhan.at = datetime(2026, 12, 29, 9, 44, tzinfo=UTC)
    paper.wait()
    assert paper.row(number)["state"] == "open"
    paper.wait(90)
    paper.wait()
    assert paper.row(number)["state"] == "closed"


def test_refusals_before_anything_is_sent(paper: Room) -> None:
    paper.chains.get("TCS", EXPIRY)
    ask = {"keep": False, "before_expiry": False}
    both = [Wish(key(26_000, "CE"), 1, 1), Wish(key(26_000, "CE", "TCS"), 1, 1)]
    with pytest.raises(Refused, match="same index or share"):
        paper.book.review("x", both, **ask)
    with pytest.raises(Refused, match="there twice"):
        paper.book.review("x", [both[0], both[0]], **ask)
    paper.dhan.at = datetime(2026, 12, 29, 5, 0, tzinfo=UTC)
    with pytest.raises(Refused, match="delivery"):
        paper.book.review("x", [both[1]], **ask)
    paper.dhan.at = datetime(2026, 12, 27, 5, 0, tzinfo=UTC)
    with pytest.raises(Refused, match="market is closed"):
        paper.book.review("x", [both[0]], **ask)


def test_a_restart_keeps_what_is_open_and_drops_what_was_opening(paper: Room) -> None:
    held = paper.send((26_000, "CE", 1))
    paper.wait()
    half = paper.send(*CONDOR, gone={key(25_800, "PE"), key(26_200, "CE")})
    paper.wait()
    orders = len(paper.sides())
    paper.open()
    paper.wait()
    paper.wait()
    assert paper.row(held)["state"] == "open"
    row = paper.row(half)
    assert row["state"] == "closed" and not any(x["held"] for x in row["legs"])
    assert len(paper.sides()) == orders + 2  # the two bought ones sold again, nothing twice


# --- real money ----------------------------------------------------------------------------------------


def test_real_money_is_off_until_its_words_are_typed(tmp_path: Path, pretend: PretendDhan) -> None:
    room = Room(tmp_path / "real", pretend, "real")
    with pytest.raises(Refused, match="switched off"):
        room.send((26_000, "CE", 1))
    with pytest.raises(Refused, match="Type REAL MONEY"):
        room.book.switch_on("yes")
    pretend.address = ""
    with pytest.raises(Refused, match="fixed internet address"):
        room.book.switch_on(PHRASE)
    pretend.address = "203.0.113.7"
    with pytest.raises(Refused, match="make dhan-options-check"):
        room.book.switch_on(PHRASE)
    assert check.check(room.book.client, room.chains, room.root) == 0
    room.book.switch_on(PHRASE)
    room.dhan.at += timedelta(days=1)
    assert not room.book.on
    assert not any(path == "/orders" and method == "POST" for method, path, _ in pretend.asked)


def test_the_check_fails_when_dhan_reads_differently(
    tmp_path: Path, pretend: PretendDhan, capsys: pytest.CaptureFixture[str]
) -> None:
    room = Room(tmp_path / "real", pretend, "real")
    pretend.margin, pretend.address = 0, ""
    assert check.check(room.book.client, room.chains, room.root) == 1
    said = capsys.readouterr().out
    assert "condor is nothing" in said and "no internet address" in said
    assert not (room.root / book.CHECKED).exists()
    assert all(method == "GET" or "orders" not in path for method, path, _ in pretend.asked)


def test_a_real_structure_is_sent_as_limits_with_our_own_numbers(real: Room) -> None:
    number = real.send(*CONDOR)
    real.wait()
    real.wait()
    assert real.row(number)["state"] == "open"
    sent = real.dhan.orders
    assert [o["transactionType"] for o in sent] == ["BUY", "BUY", "SELL", "SELL"]
    assert {(o["orderType"], o["productType"], o["exchangeSegment"]) for o in sent} == {
        ("LIMIT", "MARGIN", "NSE_FNO")
    }
    assert len({o["correlationId"] for o in sent}) == 4
    asked = next(b for _, path, b in real.dhan.asked if path == "/margincalculator/multi")
    assert [x["transactionType"] for x in asked["scripList"]] == ["BUY", "SELL", "SELL", "BUY"]


def test_a_refused_sold_leg_closes_the_bought_ones(real: Room) -> None:
    real.dhan.refuse = {key(25_800, "PE")}
    number = real.send(*CONDOR)
    for _ in range(4):
        real.wait()
    row = real.row(number)
    assert row["state"] == "closed" and "margin shortfall" in row["why"]
    assert not any(real.dhan.netted.values())


def test_an_order_whose_answer_was_lost_is_looked_up_and_never_sent_again(real: Room) -> None:
    real.dhan.silent = True
    number = real.send((26_000, "CE", 1))
    real.dhan.silent = False
    for _ in range(3):
        real.wait()
    assert len(real.dhan.orders) == 1
    assert real.row(number)["state"] == "open"


def test_a_position_dhan_shows_late_is_still_closed(real: Room) -> None:
    real.dhan.refuse = {key(25_800, "PE")}
    real.dhan.late = True  # its position list has not caught up with the fills
    number = real.send(*CONDOR)
    real.wait()
    assert real.row(number)["state"] == "part"
    real.dhan.late = False
    real.book._read_at = -math.inf
    real.wait()
    real.wait()
    assert real.row(number)["state"] == "closed"
    assert not any(real.dhan.netted.values())


def test_it_never_closes_more_than_dhan_holds(real: Room) -> None:
    number = real.send((26_000, "CE", 1), lots=2)
    real.wait()
    security = contracts()[key(26_000, "CE")].security_id
    real.dhan.netted[security] = 65  # one lot was sold in Dhan's own app
    real.book._read_at = -math.inf
    real.book.close(number)
    real.wait()
    assert real.dhan.netted[security] == 0
    real.book._read_at = -math.inf
    with pytest.raises(Refused, match="nothing left"):
        real.book.close(number)
    real.book.forget(number)
    assert real.row(number)["state"] == "closed"


def test_too_little_money_is_told_before_anything_is_sent(real: Room) -> None:
    real.dhan.margin = 900_000
    with pytest.raises(Refused, match="needs ₹900,000"):
        real.send(*CONDOR)
    assert real.dhan.orders == []


def test_an_unfilled_real_order_is_cancelled_before_another_goes(real: Room) -> None:
    real.dhan.fill = False
    number = real.send((26_000, "CE", 1))
    for _ in range(3):
        real.wait(4)
        waiting = [o for o in real.dhan.orders if o["orderStatus"] == "PENDING"]
        assert len(waiting) <= 1
    for _ in range(9):
        real.wait(4)
    assert real.row(number)["never"]
    assert {o["orderStatus"] for o in real.dhan.orders} == {"CANCELLED"}


def test_an_agent_cannot_open_or_switch_on(real: Room, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.constitution import NotAllowed
    from eulerlab.llm import usage

    monkeypatch.setattr(usage, "agent_run", lambda: ("scout", "run-1"))
    with pytest.raises(NotAllowed):
        real.send((26_000, "CE", 1))
    with pytest.raises(NotAllowed):
        real.book.switch_on(PHRASE)
    json.dumps(real.book.view())


# --- Dhan's own words, and the page's address ------------------------------------------------------


@pytest.mark.parametrize(
    ("said", "filled", "status"),
    [
        ("TRANSIT", 0, "open"),
        ("PENDING", 65, "partial"),
        ("PART_TRADED", 65, "partial"),
        ("TRADED", 130, "complete"),
        ("REJECTED", 0, "rejected"),
        ("CANCELLED", 0, "cancelled"),
        ("EXPIRED", 0, "cancelled"),
    ],
)
def test_dhans_order_states_in_ours(said: str, filled: int, status: str) -> None:
    row = {"orderStatus": said, "filledQty": filled, "correlationId": "a", "orderId": "7"}
    assert dhan_options.seen(row).status == status


def test_an_order_state_we_do_not_know_is_not_guessed() -> None:
    with pytest.raises(BrokerUnreachable, match="SOMETHING"):
        dhan_options.seen({"orderStatus": "SOMETHING"})


@pytest.fixture
def page(tmp_path: Path, pretend: PretendDhan, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from eulerlab.api import structure_routes
    from eulerlab.structures import desk

    room = Room(tmp_path / "paper", pretend, "paper")
    monkeypatch.setattr(desk, "CHAINS", room.chains)
    monkeypatch.setattr(desk, "_BOOKS", {"paper": room.book})
    monkeypatch.setattr(structure_routes, "utc_now", lambda: pretend.at)
    app = FastAPI()
    app.include_router(structure_routes.router)
    return TestClient(app)


def test_the_page_reads_a_chain_builds_from_it_and_opens_on_paper(page: TestClient) -> None:
    root = "/api/manual/structures"
    where = {"name": "nifty", "expiry": EXPIRY}
    seen = page.get(f"{root}/board", params={**where, "around": 3}).json()
    assert seen["ok"] and len(seen["rows"]) == 7 and seen["lot"] == 65
    ready = page.get(f"{root}/ready", params={**where, "shape": "condor"}).json()
    looked = page.post(f"{root}/look", json={"legs": ready["legs"]}).json()
    assert looked["net"] > 0 > looked["least"] and len(looked["prices"]) == 4
    margin = page.post(f"{root}/margin", json={"legs": ready["legs"]}).json()
    assert margin == {"margin": 90_000.0, "why": ""}
    body = {"name": ready["name"], "legs": ready["legs"]}
    found = page.post(f"{root}/paper/review", json=body).json()
    pressed = {"ticket": "ticket-1", "token": found["pass"]}
    book = page.post(f"{root}/paper/open", json=pressed).json()
    assert [s["name"] for s in book["open"]] == ["Iron condor"]
    late = page.post(f"{root}/paper/open", json={**pressed, "ticket": "ticket-2"})
    assert late.status_code == 409 and "too old" in late.json()["detail"]


def test_the_page_is_told_when_something_is_not_there(page: TestClient) -> None:
    root = "/api/manual/structures"
    assert not page.get(f"{root}/board", params={"name": "NIFTY", "expiry": "2026-01-01"}).json()[
        "ok"
    ]
    assert page.get(f"{root}/real/book").status_code == 503
    assert page.get(f"{root}/demo/book").status_code == 422
    mixed = [{"key": key(26_000, "CE", on), "side": 1, "lots": 1} for on in ("NIFTY", "TCS")]
    assert page.post(f"{root}/look", json={"legs": mixed}).status_code == 409


def test_the_workbench_sends_these_addresses_here_and_not_to_the_share_books() -> None:
    from eulerlab.api.server import app

    client = TestClient(app, base_url="http://127.0.0.1:8000")
    # 503 is ours: no book runs in this test. The share books' address would answer 422.
    assert client.get("/api/manual/structures/paper/book").status_code == 503
    assert client.post("/api/manual/structures/real/close", json={"id": "x"}).status_code == 503
