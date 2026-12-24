"""The trading process: the one that holds the broker login and the live book (ADR-240).

    make live-trader        run it (docker compose starts it as `trader`)

Until 2026-12-24 the live book ran on a thread inside the API server, ticked
every 20 seconds and logged in to Angel again on each step. Now it is a process
of its own: a workbench restart no longer touches an open position, the login is
kept, and while a book is armed for today it steps once a second.

It does nothing unless the operator armed a session from the Live tab
(`live_money.arm`). It never clears a tripped kill switch.
"""

from __future__ import annotations

import contextlib
import time
import traceback
from collections.abc import Callable
from datetime import date, datetime
from datetime import time as dtime
from pathlib import Path

from eulerlab.deploy import live_money as lm
from eulerlab.deploy.live_desk import LiveDesk, book_lock

ACTIVE_EVERY = 1.0
IDLE_EVERY = 20.0
AFTER_ERROR = 5.0
ACTIVE_FROM, ACTIVE_TO = dtime(9, 4), dtime(15, 31)


class Trader:
    """`live_money.tick` on a clock, with one desk kept between ticks."""

    def __init__(
        self,
        *,
        root: Path = lm.ROOT,
        make_desk: Callable[[], LiveDesk] = lm.angel_desk,
    ) -> None:
        self.root = root
        self.make_desk = make_desk
        self.last = "starting"
        self._desk: LiveDesk | None = None
        self._desk_day: date | None = None

    def desk(self, today: date | None = None) -> LiveDesk:
        """The logged-in desk. A new one each day (Angel's login lasts a day), after
        an error, and when the broker keeps refusing reads."""
        today = today or lm.now_ist().date()
        if self._desk is None or self._desk_day != today or not self._desk.healthy:
            self._desk = None
            self._desk = self.make_desk()
            self._desk_day = today
        return self._desk

    def beat(self) -> None:
        with contextlib.suppress(OSError):
            lm.beat(self.last, self.root)

    def step(self, at: datetime | None = None) -> float:
        """One tick. Returns the seconds to wait before the next."""
        at = at or lm.now_ist()
        try:
            self.last = lm.tick(at, root=self.root, desk_factory=lambda: self.desk(at.date()))
            pause = ACTIVE_EVERY if self.active(at) else IDLE_EVERY
        except Exception as exc:
            self.last = f"error: {type(exc).__name__}: {exc}"
            self._desk = None  # log in again and ask the broker what is open
            pause = AFTER_ERROR
            with contextlib.suppress(OSError):
                lm.log(at.date(), "tick error", self.root, error=traceback.format_exc()[-1500:])
        self.beat()
        return pause

    def active(self, at: datetime) -> bool:
        return ACTIVE_FROM <= at.time() <= ACTIVE_TO and (
            lm.armed_for(at.date(), self.root) is not None
        )

    def run(self) -> None:
        lm.on_wait = self.beat  # an exit that takes 15 s must not look like a dead process
        while True:
            time.sleep(self.step())


def main() -> int:
    with book_lock(lm.ROOT) as mine:
        if not mine:
            print("live-trader: another process already runs the live book")
            return 1
        print(f"live-trader: running {lm.STRATEGY}; it trades only a session armed on the Live tab")
        with contextlib.suppress(KeyboardInterrupt):
            Trader().run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
