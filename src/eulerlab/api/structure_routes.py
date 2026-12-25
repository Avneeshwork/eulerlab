"""The live option chain and the structures traded from it (ADR-282).

Under /api/manual/, so only the operator's own workspace reaches it."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.live import options
from eulerlab.live.hub import HUB
from eulerlab.live.ticks import IST, tradable, utc_now
from eulerlab.manual.book import Refused
from eulerlab.manual.desk import NotRunning
from eulerlab.manual.instruments import NotTradable, instrument
from eulerlab.structures import desk
from eulerlab.structures.board import Board, build, view
from eulerlab.structures.book import Limits, Money, StructureBook, Wish, leg_of, round_trip
from eulerlab.structures.look import look
from eulerlab.structures.ready import SHAPES, NoStrikes, place
from eulerlab.structures.value import Leg

router = APIRouter(prefix="/api/manual/structures")

Amount = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LegAsked(_Body):
    key: str = Field(max_length=80, pattern=r"^OPT:[^:]+:\d{4}-\d\d-\d\d:[0-9.]+:(CE|PE)$")
    side: Literal[1, -1]
    lots: int = Field(ge=1, le=10_000)

    def wish(self) -> Wish:
        return Wish(self.key, self.side, self.lots)


Legs = Annotated[list[LegAsked], Field(min_length=1, max_length=8)]


class Looked(_Body):
    legs: Legs


class NewStructure(_Body):
    name: str = Field(min_length=1, max_length=40)
    legs: Legs
    keep: bool = False
    before_expiry: bool = False


class Pressed(_Body):
    ticket: str = Field(min_length=8, max_length=64)
    token: str = Field(max_length=64)


class Which(_Body):
    id: str = Field(max_length=64)
    leg: str | None = Field(default=None, max_length=80)


class Exits(_Body):
    id: str = Field(max_length=64)
    stop: Amount | None
    target: Amount | None
    before_expiry: bool


class Settle(_Body):
    id: str = Field(max_length=64)
    level: Amount


class NewLimits(_Body):
    """None means no limit."""

    loss: Amount | None
    risk: Amount | None
    count: int | None = Field(ge=1, le=10_000)


class Phrase(_Body):
    phrase: str = Field(max_length=40)


def _board(name: str, expiry: str) -> tuple[Board | None, str]:
    """The chain now, and what is wrong with it."""
    try:
        listed = options.chain(name).get(expiry)
    except options.DhanError as exc:
        return None, str(exc)
    if not listed:
        return None, f"Dhan lists no {name} options for {expiry}"
    snapshot, problem = desk.CHAINS.get(name, expiry)
    day = date.fromisoformat(expiry)
    return build(name, day, snapshot, HUB.last, listed, utc_now()), problem


@router.get("/expiries")
def expiries(name: str) -> dict[str, Any]:
    try:
        found = list(options.chain(name.strip().upper()))
    except options.DhanError as exc:
        return {"ok": False, "error": str(exc), "expiries": []}
    return {"ok": True, "expiries": found}


@router.get("/board")
def board(name: str, expiry: str, around: int = 10) -> dict[str, Any]:
    name = name.strip().upper()
    held, problem = _board(name, expiry)
    if held is None:
        return {"ok": False, "error": problem or "No option prices have arrived yet"}
    sample = held.key(held.near, "CE")
    newest = max(q.at for q in held.quotes.values())
    listed = options.contract(sample)
    return {
        "ok": True,
        "name": name,
        "expiry": expiry,
        "open": tradable(sample),
        "age": (utc_now() - newest).total_seconds(),
        "problem": problem,
        "lot": listed.lot if listed else 0,
        **view(held, max(0, min(around, 200))),
    }


@router.get("/ready")
def ready(shape: str, name: str, expiry: str) -> dict[str, Any]:
    """One ready-made structure on today's strikes."""
    if shape not in SHAPES:
        raise HTTPException(404, "no such structure")
    held, problem = _board(name.strip().upper(), expiry)
    if held is None:
        raise HTTPException(409, problem or "No option prices have arrived yet")
    try:
        legs = place(SHAPES[shape], held)
    except NoStrikes as exc:
        raise HTTPException(409, str(exc)) from exc
    return {
        "name": SHAPES[shape].name,
        "legs": [{"key": key, "side": side, "lots": 1} for key, side in legs],
    }


@router.get("/shapes")
def shapes() -> dict[str, Any]:
    return {"shapes": [{"id": k, "name": s.name, "view": s.view} for k, s in SHAPES.items()]}


def _priced(asked: Sequence[LegAsked]) -> tuple[list[tuple[Leg, str]], dict[date, Board]]:
    """Each leg at what it costs to buy, or brings when sold, right now."""
    boards: dict[date, Board] = {}
    legs = []
    for leg in asked:
        _, name, expiry, _, _ = leg.key.split(":")
        day = date.fromisoformat(expiry)
        if day not in boards:
            held, problem = _board(name, expiry)
            if held is None:
                raise HTTPException(409, problem or "No option prices have arrived yet")
            boards[day] = held
        quote = boards[day].quotes.get(leg.key)
        price = (quote.ask if leg.side > 0 else quote.bid) if quote else None
        price = price or (quote.last if quote else None)
        listed = options.contract(leg.key)
        if price is None or listed is None:
            raise HTTPException(409, "One of these options has no price now")
        legs.append((leg_of(leg.key, leg.side * leg.lots * listed.lot, price), leg.key))
    return legs, boards


@router.post("/look")
def looked(body: Looked) -> dict[str, Any]:
    """The payoff of these legs. Sends nothing."""
    if len({leg.key.split(":")[1] for leg in body.legs}) != 1:
        raise HTTPException(409, "All legs must be on the same index or share")
    legs, boards = _priced(body.legs)
    day = utc_now().astimezone(IST).date()
    try:
        costs = sum(round_trip(instrument(key), leg, day) for leg, key in legs)
    except NotTradable as exc:
        raise HTTPException(409, str(exc)) from exc
    return {
        **look(legs, boards, costs),
        "prices": [leg.price for leg, _ in legs],
        "vols": [boards[leg.expiry].vols.get(key) for leg, key in legs],
    }


@router.post("/margin")
def margin(body: Looked) -> dict[str, Any]:
    """What Dhan would set aside for them together. Sends no order."""
    legs, _ = _priced(body.legs)
    found, why = _book("paper").margin_for([(key, x.quantity, x.price) for x, key in legs])
    return {"margin": found, "why": why}


# --- the books ------------------------------------------------------------------------------


def _book(money: Money) -> StructureBook:
    try:
        return desk.current(money)
    except NotRunning as exc:
        raise HTTPException(503, str(exc)) from exc


def _done(money: Money, run: Callable[[StructureBook], object]) -> dict[str, Any]:
    book = _book(money)
    try:
        run(book)
    except (Refused, NotTradable) as exc:
        raise HTTPException(409, str(exc)) from exc
    return book.view()


@router.get("/{money}/book")
def book(money: Money) -> dict[str, Any]:
    return _book(money).view()


@router.post("/{money}/review")
def review(money: Money, body: NewStructure) -> dict[str, Any]:
    """The first press. Sends nothing."""
    legs = [leg.wish() for leg in body.legs]
    try:
        return _book(money).review(
            body.name, legs, keep=body.keep, before_expiry=body.before_expiry
        )
    except (Refused, NotTradable) as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{money}/open")
def open_it(money: Money, body: Pressed) -> dict[str, Any]:
    """The second press. This sends the orders."""
    return _done(money, lambda b: b.place(body.ticket, body.token))


@router.post("/{money}/close")
def close(money: Money, body: Which) -> dict[str, Any]:
    return _done(money, lambda b: b.close(body.id, leg=body.leg))


@router.post("/{money}/close-all")
def close_all(money: Money) -> dict[str, Any]:
    return _done(money, lambda b: b.close_all())


@router.post("/{money}/finish")
def finish(money: Money, body: Which) -> dict[str, Any]:
    return _done(money, lambda b: b.finish(body.id))


@router.post("/{money}/forget")
def forget(money: Money, body: Which) -> dict[str, Any]:
    return _done(money, lambda b: b.forget(body.id))


@router.post("/{money}/exits")
def exits(money: Money, body: Exits) -> dict[str, Any]:
    fields = body.model_dump(exclude={"id"})
    return _done(money, lambda b: b.set_exits(body.id, **fields))


@router.post("/{money}/settle")
def settle(money: Money, body: Settle) -> dict[str, Any]:
    return _done(money, lambda b: b.settle(body.id, body.level))


@router.post("/{money}/limits")
def limits(money: Money, body: NewLimits) -> dict[str, Any]:
    return _done(money, lambda b: b.set_limits(Limits(**body.model_dump())))


@router.post("/{money}/on")
def on(money: Money, body: Phrase) -> dict[str, Any]:
    return _done(money, lambda b: b.switch_on(body.phrase))


@router.post("/{money}/off")
def off(money: Money) -> dict[str, Any]:
    return _done(money, lambda b: b.switch_off())
