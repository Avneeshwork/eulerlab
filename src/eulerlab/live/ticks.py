"""One price update, whichever venue sent it, and the clock the chart draws by."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
IST_SHIFT_S = 19_800
"""The charts label their axis in UTC, so times are sent as IST wall-clock written
as UTC seconds, as `/api/history/intraday` already does. A display key only."""

Levels = tuple[tuple[float, float], ...]
"""Best first: (price, quantity)."""


@dataclass(frozen=True, slots=True)
class Tick:
    key: str
    """`NSE:RELIANCE`, `DELTA:BTCUSD`, `OPT:NIFTY:2026-12-29:26000:CE`."""
    price: float
    event_time: datetime
    """The venue's clock."""
    knowledge_time: datetime
    """When this machine received it."""
    quantity: float = 0.0
    day_volume: float | None = None
    """Traded so far today. Candle volume is the difference between two of these,
    so an update that was never sent does not lose its volume."""
    day_open: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    previous_close: float | None = None
    open_interest: float | None = None
    bids: Levels = ()
    asks: Levels = ()
    mark: float | None = None
    """The venue's fair price, which decides a liquidation. Only Delta sends one."""

    def wire(self) -> dict[str, Any]:
        """The compact form sent to the browser. Times are epoch milliseconds."""
        out: dict[str, Any] = {
            "k": self.key,
            "p": self.price,
            "t": int(self.event_time.timestamp() * 1000),
            "r": round(self.knowledge_time.timestamp() * 1000, 3),
        }
        optional = {
            "q": self.quantity or None,
            "v": self.day_volume,
            "o": self.day_open,
            "h": self.day_high,
            "l": self.day_low,
            "c": self.previous_close,
            "oi": self.open_interest,
            "b": self.bids or None,
            "a": self.asks or None,
            "m": self.mark,
        }
        out.update({name: value for name, value in optional.items() if value is not None})
        return out


def utc_now() -> datetime:
    return datetime.now(UTC)


def display_key(at: datetime) -> int:
    return int(at.timestamp()) + IST_SHIFT_S


@lru_cache(maxsize=8)
def _trading_day(day: date) -> bool:
    from eulerlab.deploy.live_money import is_session

    return is_session(day)


def market_open(venue: str, now: datetime | None = None) -> bool:
    """Whether `venue` should be sending prices. A chart that is quiet while this
    is true is broken; one that is quiet while it is false is not."""
    if venue == "DELTA":
        return True
    local = (now or utc_now()).astimezone(IST)
    # Options trade past the index's 15:30 since December 2026 (research 290).
    return dtime(9, 15) <= local.time() < dtime(15, 30) and _trading_day(local.date())


def tradable(key: str, now: datetime | None = None) -> bool:
    """Whether an order for this symbol can fill now."""
    venue, now = key.partition(":")[0], now or utc_now()
    if market_open(venue, now):
        return True
    # Options trade to 15:45, except those that expire that day (research 294).
    local = now.astimezone(IST)
    return (
        venue == "OPT"
        and key.split(":")[2] != local.date().isoformat()
        and local.time() >= dtime(15, 30)
        and market_open(venue, now - timedelta(minutes=15))
    )
