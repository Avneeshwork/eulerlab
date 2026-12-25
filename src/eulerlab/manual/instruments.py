"""What can be traded by hand: price step, lot, currency, and what a fill costs."""

from __future__ import annotations

import threading
import urllib.error
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from typing import Any

from eulerlab.config import load_manual_trading
from eulerlab.costs.delta_exchange import GST_RATE
from eulerlab.costs.router import dp_charges, fill_cost
from eulerlab.costs.schedule import Segment, Side
from eulerlab.ingest import delta
from eulerlab.ingest.angel_minute import INDEX_LINES
from eulerlab.live import options
from eulerlab.live.ticks import IST, utc_now

INTRADAY, DELIVERY, CARRY = "intraday", "delivery", "carry"
SEGMENTS = {
    INTRADAY: Segment.EQUITY_INTRADAY,
    DELIVERY: Segment.EQUITY_DELIVERY,
    CARRY: Segment.OPTIONS,
}


class NotTradable(RuntimeError):
    """In words the operator can act on."""


@dataclass(frozen=True, slots=True)
class Instrument:
    """The terms on the day, kept with each order: a contract leaves the
    exchange's list when it expires, and lot sizes change."""

    key: str
    tick: float
    lot: int = 1
    """Orders are whole multiples of this. Quantities are shares, option units
    (lots times lot size) or Delta contracts."""
    multiplier: float = 1.0
    """Coins in one Delta contract."""
    rate: float = 1.0
    """Rupees for one unit of the price's currency."""
    fund: bool = False
    leverages: tuple[int, ...] = ()
    """Delta's own choices for this coin, smallest first. Empty: bought in full."""
    maintenance: float = 0.0
    """Share of a position's value that must be left, or Delta closes it."""
    liquidation_fee: float = 0.0
    """Share of the value Delta charges for closing it, before GST."""
    margin_flat_to: float = 0.0
    """Dollars of value up to which these terms hold. Above it Delta asks for more."""
    funding_s: int = 0
    """Seconds between funding payments."""

    def __post_init__(self) -> None:
        object.__setattr__(self, "leverages", tuple(self.leverages))  # a list, from a file

    @property
    def venue(self) -> str:
        return self.key.partition(":")[0]

    @property
    def products(self) -> tuple[str, ...]:
        return (INTRADAY, DELIVERY) if self.venue == "NSE" else (CARRY,)

    def value(self, price: float, quantity: int) -> float:
        """In rupees."""
        return price * quantity * self.multiplier * self.rate

    def cost(self, side: Side, price: float, quantity: int, day: date, product: str) -> float:
        """Brokerage, taxes and fees on one order, in rupees."""
        crypto = self.venue == "DELTA"
        with dp_charges():
            charge = fill_cost(
                venue="crypto" if crypto else "equity",
                price=price * self.multiplier,
                quantity=quantity,
                side=side,
                day=day,
                segment=SEGMENTS[product],
                fund_unit=self.fund,
            )
        return charge * self.rate

    def liquidation_charge(self, price: float, quantity: int) -> float:
        """What Delta takes for closing a position itself, in rupees with GST."""
        return self.value(price, quantity) * self.liquidation_fee * (1 + float(GST_RATE))


_LOCK = threading.Lock()


@lru_cache(maxsize=256)
def _coin(symbol: str, _day: date) -> Instrument:
    try:
        listed = delta.product(symbol)
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        msg = f"Delta Exchange did not answer: {str(exc)[:100]}"
        raise NotTradable(msg) from exc
    if listed is None:
        msg = f"Delta Exchange does not list {symbol}"
        raise NotTradable(msg)
    # Only this kind is worth price times size in dollars.
    if (listed.get("contract_type"), listed.get("notional_type")) != (
        "perpetual_futures",
        "vanilla",
    ):
        msg = f"{symbol} is not a dollar perpetual, the only Delta contract traded here"
        raise NotTradable(msg)
    return coin(symbol, listed)


def coin(symbol: str, listed: dict[str, Any]) -> Instrument:
    """Delta's own terms for one perpetual. A missing one is an error, not a guess."""
    specs = listed["product_specs"]
    # Not `default_leverage`: on the demo exchange that is only what a new account starts with.
    most = int(round(100 / float(str(listed["initial_margin"])), 6))
    offered = {int(x) for x in listed["ui_config"].get("leverage_slider_values") or ()}
    return Instrument(
        key=f"DELTA:{symbol}",
        tick=float(str(listed["tick_size"])),
        multiplier=float(str(listed["contract_value"])),
        rate=load_manual_trading().usd_inr,
        leverages=tuple(sorted({1, most} | {x for x in offered if 1 <= x <= most})),
        maintenance=float(str(listed["maintenance_margin"])) / 100,
        liquidation_fee=float(specs["isolated_liq_penalty_factor"]),
        margin_flat_to=float(str(listed["max_leverage_notional"])),
        funding_s=int(specs["rate_exchange_interval"]),
    )


def instrument(key: str) -> Instrument:
    """Today's terms. Blocks on the first look-up of the day."""
    venue, _, name = key.partition(":")
    if venue == "DELTA":
        with _LOCK:
            return _coin(name, utc_now().astimezone(IST).date())
    if venue == "NSE" and name in INDEX_LINES:
        msg = "An index cannot be bought or sold. Trade one of its options, or a fund"
        raise NotTradable(msg)
    try:
        listed = options.contract(key)
    except options.DhanError as exc:
        raise NotTradable(str(exc)) from exc
    if listed is None or listed.tick <= 0:
        msg = f"{name.replace(':', ' ')} is not on today's list of shares and options"
        raise NotTradable(msg)
    return Instrument(key=key, tick=listed.tick, lot=listed.lot, fund=listed.kind == "ETF")
