"""The structure books this process runs, paper and real, and the chains they share."""

from __future__ import annotations

import os
import threading
from typing import Any, get_args

from eulerlab.broker.dhan import DhanClient
from eulerlab.live import hub
from eulerlab.manual import desk
from eulerlab.paths import data_path
from eulerlab.structures.board import Chains
from eulerlab.structures.book import Money, StructureBook

ROOT = data_path("structures")
CLIENT = DhanClient()


def _ask(path: str, body: dict[str, Any]) -> dict[str, Any]:
    return dict(CLIENT.call("POST", path, body=body))


CHAINS = Chains(_ask)
_BOOKS: dict[Money, StructureBook] = {}


def start(stop: threading.Event) -> None:
    if os.environ.get("EULERLAB_MANUAL", "1") == "0":
        return
    for money in get_args(Money):
        threading.Thread(
            target=_keep, args=(money, stop), daemon=True, name=f"structures-{money}"
        ).start()


def _keep(money: Money, stop: threading.Event) -> None:
    def make() -> StructureBook:
        _BOOKS[money] = StructureBook(
            money, hub.HUB, CHAINS, root=ROOT / money, client=CLIENT, changed=hub.HUB.nudge
        )
        return _BOOKS[money]

    name = f"structures-{money}"
    desk.keep(name, stop, ROOT / money, make, lambda: _BOOKS.pop(money, None))


def current(money: Money) -> StructureBook:
    if money not in _BOOKS:
        raise desk.NotRunning(desk.why(f"structures-{money}"))
    return _BOOKS[money]


def version() -> int:
    """Changes whenever one of the books does."""
    return sum(b.version for b in list(_BOOKS.values()))
