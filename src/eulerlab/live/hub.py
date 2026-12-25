"""Who is watching what. One socket per venue, however many charts are open."""

from __future__ import annotations

import asyncio
import threading
from collections import Counter, deque
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from typing import Any

from eulerlab.live.feeds import AngelFeed, AngelSession, DeltaFeed, DhanFeed, SocketFeed
from eulerlab.live.ticks import Tick, market_open

LINGER_S = 60.0
"""Stay connected this long after the last chart closes, so changing symbol or
reloading the page does not log in again."""
BACKLOG = 5000
"""Prices kept for a browser that has stopped reading. Older ones are dropped."""


@dataclass(eq=False)
class Watcher:
    """One open page. Prices arrive on a feed's thread, and are read on the event
    loop, or by a thread waiting on `bell` when there is no loop."""

    keys: frozenset[str]
    loop: asyncio.AbstractEventLoop | None = None
    bell: threading.Event = field(default_factory=threading.Event)
    ready: asyncio.Event = field(default_factory=asyncio.Event)
    ticks: deque[Tick] = field(default_factory=lambda: deque(maxlen=BACKLOG))

    def wake(self) -> None:
        self.bell.set()
        if self.loop is not None and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.ready.set)

    def take(self) -> list[Tick]:
        out = []
        while self.ticks:
            out.append(self.ticks.popleft())
        return out


Make = Callable[[Callable[[Tick], None], Callable[[], None]], SocketFeed]


class Hub:
    def __init__(self, feeds: Mapping[str, Make], *, linger: float = LINGER_S) -> None:
        self._lock = threading.RLock()
        self._watchers: set[Watcher] = set()
        self._linger = linger
        self._last: dict[str, Tick] = {}
        self.feeds = {venue: make(self._publish, self.nudge) for venue, make in feeds.items()}

    def _publish(self, tick: Tick) -> None:
        with self._lock:
            self._last[tick.key] = tick
            watching = [w for w in self._watchers if tick.key in w.keys]
        for watcher in watching:
            watcher.ticks.append(tick)
            watcher.wake()

    def last(self, key: str) -> Tick | None:
        """The newest price of a symbol somebody is watching."""
        with self._lock:
            return self._last.get(key)

    def nudge(self) -> None:
        """Wake every open page: something other than a price has changed."""
        with self._lock:
            watching = list(self._watchers)
        for watcher in watching:
            watcher.wake()

    def open(self, keys: Collection[str], loop: asyncio.AbstractEventLoop | None = None) -> Watcher:
        """Blocks while a new symbol is looked up: call it off the event loop."""
        unknown = [k for k in keys if k.partition(":")[0] not in self.feeds]
        if unknown:
            msg = f"no live feed for {', '.join(sorted(unknown))}"
            raise ValueError(msg)
        watcher = Watcher(frozenset(keys), loop)
        with self._lock:
            self._watchers.add(watcher)
            watcher.ticks.extend(self._last[k] for k in sorted(keys) if k in self._last)
        self._apply()
        return watcher

    def close(self, watcher: Watcher) -> None:
        with self._lock:
            self._watchers.discard(watcher)
        timer = threading.Timer(self._linger, self._apply)
        timer.daemon = True
        timer.start()

    def _apply(self) -> None:
        with self._lock:
            counts = Counter(k for w in self._watchers for k in w.keys)
            self._last = {k: t for k, t in self._last.items() if k in counts}
        for venue, feed in self.feeds.items():
            wanted = {k for k in counts if k.partition(":")[0] == venue}
            if wanted or feed.state != "off":
                feed.want(wanted)

    def stop(self) -> None:
        for feed in self.feeds.values():
            if feed.state != "off":
                feed.stop()

    def status(self, keys: Collection[str]) -> dict[str, Any]:
        """Per symbol: whether its market is open, and what its connection is doing."""
        out = {}
        for key in sorted(keys):
            venue = key.partition(":")[0]
            feed = self.feeds[venue]
            out[key] = {
                "state": feed.state,
                "detail": feed.problem(key) or feed.detail,
                "open": market_open(venue),
            }
        return out


ANGEL = AngelSession()
HUB = Hub(
    {
        "NSE": lambda publish, changed: AngelFeed(publish, changed, ANGEL),
        "DELTA": DeltaFeed,
        "OPT": DhanFeed,
    }
)
