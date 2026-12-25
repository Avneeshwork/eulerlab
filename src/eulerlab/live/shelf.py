"""Candles a chart was already given, kept so the next open does not download them again.

Every open of the Trade page asked the venue for the whole window: 30 days per chart,
about 1 s each at Angel One and 1.7 s at Delta (operator's Mac, 2026-12-25). Now a chart
is drawn at once from what is kept here, and the venue is asked only from the last day.

It is a cache and nothing more: no backtest reads it, and deleting the folder costs one
slow open. The whole window is asked for again on the first look of each IST day, because
a split or a bonus makes the venue restate its old prices overnight.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from eulerlab.intraday.tweezer import Candle
from eulerlab.live.ticks import IST, utc_now
from eulerlab.paths import data_path

ROOT = data_path("derived/live_candles")
KEEP = 60
"""Charts kept, newest used first. A finished option contract is dropped this way."""
FRESH = timedelta(seconds=2)
"""Two charts of one symbol opening together make one request."""
AGAIN = timedelta(days=1)
"""How far before the newest candle to ask again: the venue corrects recent ones."""

Fetch = Callable[[datetime], list[Candle]]


@dataclass
class Shelf:
    start: datetime
    asked: datetime
    whole: datetime
    """When the full window was last fetched."""
    rows: list[Candle]


@dataclass
class _Slot:
    lock: threading.Lock = field(default_factory=threading.Lock)
    shelf: Shelf | None = None
    read: bool = False


_slots: dict[tuple[str, int], _Slot] = {}
_guard = threading.Lock()


def _path(key: str, minutes: int) -> Path:
    return ROOT / f"{re.sub(r'[^A-Za-z0-9]+', '_', key)}_{minutes}.json"


def _slot(key: str, minutes: int) -> _Slot:
    with _guard:
        slot = _slots.pop((key, minutes), None) or _Slot()
        _slots[key, minutes] = slot  # the newest used is last
        while len(_slots) > KEEP:
            _slots.pop(next(iter(_slots)))
    if not slot.read:
        slot.shelf = _load(_path(key, minutes))
        slot.read = True
    return slot


def _load(path: Path) -> Shelf | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        rows = [
            Candle(datetime.fromtimestamp(t, IST), o, h, low, c, v)
            for t, o, h, low, c, v in raw["rows"]
        ]
        start, asked, whole = (
            datetime.fromtimestamp(raw[name], IST) for name in ("start", "asked", "whole")
        )
        return Shelf(start, asked, whole, rows)
    except (OSError, ValueError, KeyError, TypeError):  # missing or half a file: ask the venue
        return None


def _save(path: Path, shelf: Shelf) -> None:
    body = {
        **{name: getattr(shelf, name).timestamp() for name in ("start", "asked", "whole")},
        "rows": [[c.ts.timestamp(), c.open, c.high, c.low, c.close, c.volume] for c in shelf.rows],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{threading.get_ident()}.partial")
    tmp.write_text(json.dumps(body, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)
    kept = sorted(path.parent.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in kept[KEEP:]:
        old.unlink(missing_ok=True)


def held(key: str, minutes: int, start: datetime) -> list[Candle]:
    """What is kept from `start` on, without asking anybody."""
    shelf = _slot(key, minutes).shelf
    return [c for c in shelf.rows if c.ts >= start] if shelf else []


def candles(
    key: str, minutes: int, start: datetime, fetch: Fetch, *, oldest: datetime
) -> list[Candle]:
    """The candles from `start` to now, asking the venue only for what may have changed.
    `oldest` is as far back as a chart of this candle size goes."""
    slot = _slot(key, minutes)
    with slot.lock:
        now, shelf = utc_now(), slot.shelf
        # The window slides forward a little between two asks for the same thing.
        covers = shelf is not None and shelf.start <= start + AGAIN and bool(shelf.rows)
        today = shelf is not None and (
            shelf.whole.astimezone(IST).date() == now.astimezone(IST).date()
        )
        if shelf is not None and covers and today:
            if now - shelf.asked >= FRESH:
                newest = shelf.rows[-1].ts - (AGAIN * 5 if minutes >= 1440 else AGAIN)
                since = newest.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
                fresh = fetch(max(since, shelf.start))
                if fresh:
                    old = [c for c in shelf.rows if c.ts < fresh[0].ts]
                    shelf = Shelf(shelf.start, now, shelf.whole, old + fresh)
        else:
            # A short ask must not shrink what is kept: renew the whole of it.
            begin = max(shelf.start, oldest) if shelf is not None and covers else start
            rows = fetch(begin)
            if not rows:
                return []
            shelf = Shelf(begin, now, now, rows)
        if shelf is not slot.shelf:
            _save(_path(key, minutes), shelf)
            slot.shelf = shelf
        return [c for c in shelf.rows if c.ts >= start]
