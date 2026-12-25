"""Orders from the chart. The paper ones cannot reach a broker (ADR-249); those under
`/delta/` go to a Delta account, demo or real (ADR-265)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.broker.delta_account import Name
from eulerlab.costs.schedule import Side
from eulerlab.live.ticks import IST
from eulerlab.manual import desk
from eulerlab.manual.account import AccountBook, Asked
from eulerlab.manual.book import Limits, ManualBook, Refused
from eulerlab.manual.instruments import Instrument, NotTradable, instrument

router = APIRouter(prefix="/api/manual")

Price = Annotated[float, Field(gt=0, allow_inf_nan=False)]


def _book() -> ManualBook:
    try:
        return desk.current()
    except desk.NotRunning as exc:
        raise HTTPException(503, str(exc)) from exc


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewOrder(_Body):
    ticket: str = Field(min_length=8, max_length=64)
    """Made by the page once per press, so a request sent twice is one order."""
    key: str = Field(max_length=80)
    side: Literal["buy", "sell"]
    quantity: int = Field(gt=0, le=10_000_000)
    kind: Literal["now", "limit", "stop"]
    price: Price | None = None
    product: Literal["intraday", "delivery", "carry"] | None = None
    stop: Price | None = None
    target: Price | None = None
    leverage: int = Field(default=1, ge=1, le=1000)


class Change(_Body):
    id: str
    price: Price | None = None
    stop: Price | None = None
    target: Price | None = None
    clear: tuple[Literal["stop", "target"], ...] = ()


class Guard(_Body):
    key: str
    role: Literal["stop", "target"]
    price: Price | None = None
    """None removes it."""


class NewLimits(_Body):
    """None means no limit."""

    loss: Price | None
    order: Price | None
    position: Price | None
    orders: int | None = Field(ge=1, le=100_000)


class Which(_Body):
    id: str


class Symbol(_Body):
    key: str


class Settle(_Body):
    key: str
    price: float = Field(ge=0, allow_inf_nan=False)


def _said(exc: Exception) -> HTTPException:
    return HTTPException(409, str(exc))


@router.get("/book")
def view() -> dict[str, Any]:
    return _book().view()


@router.get("/closed")
def closed() -> dict[str, Any]:
    """Every closed trade, asked for only while the list is open."""
    return {"trades": _book().closed()}


@router.get("/instrument")
def terms(key: str) -> dict[str, Any]:
    """What the order ticket needs to know about a symbol."""
    try:
        return _terms(instrument(key))
    except NotTradable as exc:
        return {"ok": False, "error": str(exc)}


def _terms(inst: Instrument) -> dict[str, Any]:
    return {
        "ok": True,
        "key": inst.key,
        "tick": inst.tick,
        "lot": inst.lot,
        "multiplier": inst.multiplier,
        "rate": inst.rate,
        "products": inst.products,
        "leverages": inst.leverages,
        "maintenance": inst.maintenance,
    }


@router.get("/cost")
def cost(
    key: str, side: Literal["buy", "sell"], quantity: int, price: float, product: str
) -> dict[str, Any]:
    """Brokerage, taxes and fees on this order and on closing it at the same price."""
    try:
        inst = instrument(key)
    except NotTradable as exc:
        raise _said(exc) from exc
    if product not in inst.products or quantity <= 0 or price <= 0:
        raise HTTPException(400, "nothing to work out a cost for")
    day = datetime.now(IST).date()
    here = Side(side)
    back = Side.SELL if here is Side.BUY else Side.BUY
    return {
        "cost": inst.cost(here, price, quantity, day, product),
        "round_trip": sum(inst.cost(s, price, quantity, day, product) for s in (here, back)),
        "value": inst.value(price, quantity),
    }


@router.post("/order")
def place(body: NewOrder) -> dict[str, Any]:
    try:
        coid = _book().place(
            body.ticket,
            body.key,
            body.side,
            body.quantity,
            body.kind,
            **body.model_dump(include={"price", "product", "stop", "target", "leverage"}),
        )
    except (Refused, NotTradable) as exc:
        raise _said(exc) from exc
    return {"id": coid, **_book().view()}


@router.post("/move")
def move(body: Change) -> dict[str, Any]:
    try:
        coid = _book().move(body.id, **body.model_dump(exclude={"id"}))
    except Refused as exc:
        raise _said(exc) from exc
    return {"id": coid, **_book().view()}


@router.post("/protect")
def protect(body: Guard) -> dict[str, Any]:
    try:
        _book().protect(body.key, **{body.role: body.price})
    except Refused as exc:
        raise _said(exc) from exc
    return _book().view()


@router.post("/cancel")
def cancel(body: Which) -> dict[str, Any]:
    try:
        _book().cancel(body.id)
    except Refused as exc:
        raise _said(exc) from exc
    return _book().view()


@router.post("/close")
def close(body: Symbol) -> dict[str, Any]:
    _book().close(body.key)
    return _book().view()


@router.post("/close-all")
def close_all() -> dict[str, Any]:
    _book().close_all()
    return _book().view()


@router.post("/limits")
def limits(body: NewLimits) -> dict[str, Any]:
    _book().set_limits(Limits(**body.model_dump()))
    return _book().view()


@router.post("/settle")
def settle(body: Settle) -> dict[str, Any]:
    try:
        _book().settle(body.key, body.price)
    except Refused as exc:
        raise _said(exc) from exc
    return _book().view()


# --- a Delta account: demo or real money (ADR-265) --------------------------------------
# Under /api/manual/, so only the operator's own workspace reaches it.


class NewReview(_Body):
    key: str = Field(max_length=80)
    side: Literal["buy", "sell"]
    quantity: int = Field(gt=0, le=10_000_000)
    kind: Literal["now", "limit", "stop"]
    price: Price | None = None
    stop: Price | None = None
    target: Price | None = None
    leverage: int = Field(default=1, ge=1, le=1000)


class Reviewed(_Body):
    ticket: str = Field(min_length=8, max_length=64)
    token: str = Field(max_length=64)


class Phrase(_Body):
    phrase: str = Field(max_length=40)


def _account(name: Name) -> AccountBook:
    try:
        return desk.delta(name)
    except desk.NotRunning as exc:
        raise HTTPException(503, str(exc)) from exc


def _done(name: Name, run: Callable[[AccountBook], object]) -> dict[str, Any]:
    book = _account(name)
    try:
        run(book)
    except (Refused, NotTradable) as exc:
        raise _said(exc) from exc
    return book.view()


@router.get("/delta/{name}/book")
def account_view(name: Name) -> dict[str, Any]:
    return _account(name).view()


@router.get("/delta/{name}/closed")
def account_closed(name: Name) -> dict[str, Any]:
    try:
        return {"trades": _account(name).closed()}
    except Refused as exc:
        raise _said(exc) from exc


@router.get("/delta/{name}/instrument")
def account_terms(name: Name, key: str) -> dict[str, Any]:
    """As `terms`, from the account's own exchange: the demo one differs."""
    try:
        return _terms(_account(name).terms(key))
    except (Refused, NotTradable) as exc:
        return {"ok": False, "error": str(exc)}


@router.post("/delta/{name}/on")
def account_on(name: Name, body: Phrase) -> dict[str, Any]:
    return _done(name, lambda b: b.switch_on(body.phrase))


@router.post("/delta/{name}/off")
def account_off(name: Name) -> dict[str, Any]:
    return _done(name, lambda b: b.switch_off())


@router.post("/delta/{name}/review")
def account_review(name: Name, body: NewReview) -> dict[str, Any]:
    """The first press. Sends nothing."""
    try:
        return _account(name).review(Asked(**body.model_dump()))
    except (Refused, NotTradable) as exc:
        raise _said(exc) from exc


@router.post("/delta/{name}/order")
def account_order(name: Name, body: Reviewed) -> dict[str, Any]:
    """The second press. This sends the order."""
    return _done(name, lambda b: b.place(body.ticket, body.token))


@router.post("/delta/{name}/move")
def account_move(name: Name, body: Change) -> dict[str, Any]:
    return _done(name, lambda b: b.move(body.id, **body.model_dump(exclude={"id"})))


@router.post("/delta/{name}/protect")
def account_protect(name: Name, body: Guard) -> dict[str, Any]:
    return _done(name, lambda b: b.protect(body.key, body.role, body.price))


@router.post("/delta/{name}/cancel")
def account_cancel(name: Name, body: Which) -> dict[str, Any]:
    return _done(name, lambda b: b.cancel(body.id))


@router.post("/delta/{name}/close")
def account_close(name: Name, body: Symbol) -> dict[str, Any]:
    return _done(name, lambda b: b.close(body.key))


@router.post("/delta/{name}/close-all")
def account_close_all(name: Name) -> dict[str, Any]:
    return _done(name, lambda b: b.close_all())


@router.post("/delta/{name}/limits")
def account_limits(name: Name, body: NewLimits) -> dict[str, Any]:
    return _done(name, lambda b: b.set_limits(Limits(**body.model_dump())))
