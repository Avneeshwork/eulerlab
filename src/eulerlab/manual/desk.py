"""The books this process runs, and the threads that keep them: the paper one, one
for each Delta account, and one for each Indian broker (ADR-249, ADR-265, ADR-281)."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, get_args

from eulerlab.broker.delta_account import Name
from eulerlab.broker.shares import Name as Broker
from eulerlab.live import hub
from eulerlab.manual import account, book, shares
from eulerlab.oms.killswitch import KillSwitch

_BOOK: book.ManualBook | None = None
_ACCOUNTS: dict[Name, account.AccountBook] = {}
_SHARES: dict[Broker, shares.ShareBook] = {}
_NOT_RUNNING = "The order book is not running"
_WHY: dict[str, str] = {}


class _Runs(Protocol):
    def run(self, stop: threading.Event) -> None: ...


class NotRunning(RuntimeError):
    """There is no book to act on, and why."""


def start(stop: threading.Event) -> None:
    """Open the books and keep them until `stop`."""
    if os.environ.get("EULERLAB_MANUAL", "1") == "0":
        return
    threading.Thread(target=_paper, args=(stop,), daemon=True, name="manual-paper").start()
    for name in get_args(Name):
        threading.Thread(
            target=_account, args=(name, stop), daemon=True, name=f"manual-{name}"
        ).start()
    for broker in get_args(Broker):
        threading.Thread(
            target=_share_book, args=(broker, stop), daemon=True, name=f"manual-{broker}"
        ).start()


def keep(
    name: str,
    stop: threading.Event,
    folder: Path,
    make: Callable[[], _Runs],
    done: Callable[[], object],
) -> None:
    while (held := book.own(folder)) is None:
        _WHY[name] = "Another copy of the workbench is running this order book"
        if stop.wait(2):
            return
    with held:
        try:
            running = make()
        except Exception as exc:
            _WHY[name] = f"The order book did not open: {str(exc)[:200]}"
            raise
        hub.HUB.nudge()
        try:
            running.run(stop)
        finally:
            done()


def _paper(stop: threading.Event) -> None:
    def make() -> book.ManualBook:
        global _BOOK
        _BOOK = book.ManualBook(hub.HUB, root=book.ROOT)
        return _BOOK

    def done() -> None:
        global _BOOK
        _BOOK = None

    keep("paper", stop, book.ROOT, make, done)


def folder_of(name: Name) -> Path:
    return book.ROOT / f"delta-{name}"


def switch_of(name: Name) -> KillSwitch:
    """Real money stops with the whole machine. The demo account has a switch of its
    own, so a practice stop cannot stop anything else."""
    if name == "real":
        return KillSwitch()
    folder = folder_of(name)
    return KillSwitch(folder / "KILL_SWITCH", folder / "killswitch_log.jsonl")


def _account(name: Name, stop: threading.Event) -> None:
    folder = folder_of(name)

    def make() -> account.AccountBook:
        _ACCOUNTS[name] = account.AccountBook(
            name, root=folder, kill_switch=switch_of(name), changed=hub.HUB.nudge
        )
        return _ACCOUNTS[name]

    keep(name, stop, folder, make, lambda: _ACCOUNTS.pop(name, None))


def why(name: str) -> str:
    """Why a book is not there."""
    return _WHY.get(name, _NOT_RUNNING)


def shares_folder(name: Broker) -> Path:
    return book.ROOT / f"shares-{name}"


def _share_book(name: Broker, stop: threading.Event) -> None:
    folder = shares_folder(name)

    def make() -> shares.ShareBook:
        _SHARES[name] = shares.ShareBook(
            name, root=folder, hub=hub.HUB, kill_switch=KillSwitch(), changed=hub.HUB.nudge
        )
        return _SHARES[name]

    _keep(name, stop, folder, make, lambda: _SHARES.pop(name, None))


def broker(name: Broker) -> shares.ShareBook:
    if name not in _SHARES:
        raise NotRunning(_WHY.get(name, _NOT_RUNNING))
    return _SHARES[name]


def current() -> book.ManualBook:
    if _BOOK is None:
        raise NotRunning(why("paper"))
    return _BOOK


def delta(name: Name) -> account.AccountBook:
    if name not in _ACCOUNTS:
        raise NotRunning(why(name))
    return _ACCOUNTS[name]


def version() -> int:
    """Changes whenever one of the books does. -1 while there is no paper book."""
    return (_BOOK.version if _BOOK else -1) + sum(
        a.version for a in [*_ACCOUNTS.values(), *_SHARES.values()]
    )
