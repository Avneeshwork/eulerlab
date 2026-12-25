"""The one paper book this process runs, and the thread that keeps it."""

from __future__ import annotations

import os
import threading

from eulerlab.live import hub
from eulerlab.manual import book

_BOOK: book.ManualBook | None = None
_WHY = "The paper order book is not running"


class NotRunning(RuntimeError):
    """There is no book to act on, and why."""


def start(stop: threading.Event) -> None:
    """Open the book and follow its prices until `stop`."""
    if os.environ.get("EULERLAB_MANUAL", "1") != "0":
        threading.Thread(target=_run, args=(stop,), daemon=True, name="manual-paper").start()


def _run(stop: threading.Event) -> None:
    global _BOOK, _WHY
    while (held := book.own(book.ROOT)) is None:
        _WHY = "Another copy of the workbench is running the paper order book"
        if stop.wait(2):
            return
    with held:
        try:
            _BOOK = book.ManualBook(hub.HUB, root=book.ROOT)
        except Exception as exc:
            _WHY = f"The paper order book did not open: {str(exc)[:200]}"
            raise
        hub.HUB.nudge()
        _BOOK.run(stop)
        _BOOK = None


def current() -> book.ManualBook:
    if _BOOK is None:
        raise NotRunning(_WHY)
    return _BOOK


def version() -> int:
    """Changes whenever the book does. -1 while there is none."""
    return _BOOK.version if _BOOK else -1
