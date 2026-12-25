"""The test real money waits for: the whole order path on Delta's DEMO account.

    make delta-demo-check        pretend money, about two minutes

It drives the same `AccountBook` the page uses, one step after another, on
BTCUSD. It starts only when the demo account has nothing open in BTCUSD, and it
closes only what it opened. When every step passes it leaves the file real money
looks for (`account.TESTED`). It has no way to reach the real account.
"""

from __future__ import annotations

import contextlib
import json
import sys
import tempfile
import time
import urllib.error
from collections.abc import Callable
from pathlib import Path
from typing import Any

from eulerlab.broker.delta_account import ACCOUNTS, DeltaClient
from eulerlab.broker.http import send as over_the_net
from eulerlab.deploy.delta_stop import empty
from eulerlab.live.ticks import utc_now
from eulerlab.manual.account import TESTED, TRADING, AccountBook
from eulerlab.manual.book import Refused
from eulerlab.manual.desk import folder_of, switch_of
from eulerlab.manual.real import Asked
from eulerlab.oms.broker import BrokerError
from eulerlab.oms.ems import Governor

KEY = "DELTA:BTCUSD"
STOP_WAIT_S = 120.0


class Lossy:
    """The network, which can lose an answer after the request has arrived."""

    def __init__(self, send: Any = over_the_net) -> None:
        self.send, self.lose = send, False

    def __call__(self, method: str, address: str, headers: dict[str, str], body: Any) -> Any:
        reply = self.send(method, address, headers, body)
        if self.lose and method == "POST" and address.endswith("/v2/orders"):
            self.lose = False
            msg = "the answer was lost on purpose"
            raise urllib.error.URLError(msg)
        return reply


class Check:
    def __init__(
        self, root: Path, *, send: Any = over_the_net, sleep: Callable[[float], None] = time.sleep
    ) -> None:
        self.root, self.sleep = root, sleep
        self.line = Lossy(send)
        self.client = DeltaClient(ACCOUNTS["demo"], send=self.line)
        self.passed: list[str] = []
        self.count = 0
        self.stamp = str(int(time.time()))
        self.open()

    def open(self) -> None:
        self.book = AccountBook(
            "demo",
            root=self.root,
            strategy=f"check-{self.stamp}",  # never an order number the page has used
            client=self.client,
            kill_switch=switch_of("demo"),
            governor=Governor(),
        )

    def step(self, name: str, *, true: bool) -> None:
        if not true:
            raise AssertionError(name)
        self.passed.append(name)
        print(f"  passed  {name}")

    def order(self, side: str, size: int, kind: str, **more: Any) -> dict[str, Any]:
        """Both presses. Returns Delta's record of the order."""
        self.count += 1
        ticket = f"check-{self.stamp}-{self.count}"
        said = self.book.review(Asked(KEY, side, size, kind, **more))
        coid = self.book.place(ticket, said["pass"])
        if self.book.place(ticket, "spent") != coid:
            raise AssertionError("one press made two orders")
        return self.book.broker.find(coid) or {}

    def held(self) -> int:
        self.book.refresh()
        return sum(int(p["size"]) for p in self.book.reading.positions)

    def waits(self, is_so: Callable[[], bool], seconds: float = 10.0) -> bool:
        for _ in range(int(seconds)):
            self.book.refresh()
            if is_so():
                return True
            self.sleep(1.0)
        return False

    def waiting(self, role: str) -> list[dict[str, Any]]:
        return [o for o in self.book.view()["orders"] if o["role"] == role]

    def run(self) -> None:
        book = self.book
        book.refresh()
        self.step(
            "the account can be read" + (f": {book.problem}" if book.problem else ""),
            true=not book.problem,
        )
        if book.reading.positions or book.reading.orders:
            raise Refused("The demo account already has orders or a position in dollar perpetuals")
        product = book._coin(KEY).product
        try:
            self._orders()
            self._position()
            self._trouble(product)
        finally:
            empty(self.client, only=product, sleep=self.sleep)

    def _orders(self) -> None:
        book = self.book
        _, _, last = book._market(book.terms(KEY))
        lever = self.client.leverage(book._coin(KEY).product)
        lever = 10 if lever != 10 else 5  # so that a change is seen to work
        sent = self.order(
            "buy",
            2,
            "limit",
            price=last * 0.97,
            stop=last * 0.95,
            target=last * 1.03,
            leverage=lever,
        )
        number = str(sent["id"])
        self.step("a limit order waits at Delta", true=sent["state"] == "open")
        self.step("it is on isolated margin", true=sent["margin_mode"] == "isolated")
        self.step(
            "the leverage is what was asked",
            true=self.client.leverage(book._coin(KEY).product) == lever,
        )
        self.lever = lever

        def shown() -> dict[str, Any]:
            return next((o for o in self.waiting("entry") if o["id"] == number), {})

        self.step(
            "it carries its stop and target",
            true=bool(shown().get("stop") and shown().get("target")),
        )
        target = shown()["target"]
        book.move(number, price=last * 0.96)
        self.step(
            "its price moves and the stop stays",
            true=self.waits(
                lambda: abs(shown().get("price", 0) / last - 0.96) < 1e-4 and bool(shown()["stop"])
            ),
        )
        book.move(number, stop=last * 0.94)
        self.step(
            "its stop moves and the target stays",
            true=self.waits(
                lambda: (
                    abs(shown().get("stop", 0) / last - 0.94) < 1e-4 and shown()["target"] == target
                )
            ),
        )
        book.cancel(number)
        self.step("it cancels", true=self.waits(lambda: not shown()))
        more = {"price": last * 1.02, "leverage": lever}
        waits = self.order("buy", 1, "stop", **more)
        self.step("a stop order waits", true=waits["state"] == "pending")
        book.cancel(str(waits["id"]))
        try:
            kept = self.order("buy", 1, "stop", stop=last, **more)
            what, true = "keeps its own stop", bool(kept.get("bracket_stop_loss_price"))
        except Refused as exc:
            what, true = "is not left without its own stop", "was cancelled" in str(exc)
        self.step(f"a stop order {what}", true=true and self.held() == 0)
        for row in list(book.reading.orders):
            book.cancel(str(row["id"]))

    def _position(self) -> None:
        book = self.book
        self.order("buy", 3, "now", leverage=self.lever)
        self.step("an order at the market fills", true=self.waits(lambda: self.held() == 3))
        position = book.view()["positions"][0]
        self.step(
            "Delta names the margin and the liquidation price",
            true=position["margin"] > 0 and 0 < position["liquidation"] < position["average"],
        )
        mark = position["mark"]
        book.protect(KEY, "stop", mark * 0.97)
        self.step(
            "a stop rests on the position", true=self.waits(lambda: len(self.waiting("stop")) == 1)
        )
        book.protect(KEY, "target", mark * 1.03)
        both = self.waits(
            lambda: len(self.waiting("target")) == 1 and len(self.waiting("stop")) == 1
        )
        self.step("a target rests beside it", true=both)
        book.protect(KEY, "stop", mark * 0.96)
        moved = self.waits(lambda: abs(self.waiting("stop")[0]["price"] / mark - 0.96) < 1e-4)
        self.step("the stop moves", true=moved)
        book.protect(KEY, "target", None)
        gone = self.waits(lambda: not self.waiting("target") and len(self.waiting("stop")) == 1)
        self.step("the target comes off and the stop stays", true=gone)
        self.order("sell", 1, "now")
        self.step("part of it closes", true=self.waits(lambda: self.held() == 2))
        self.open()
        self.step(
            "a restart finds the position", true=self.held() == 2 and bool(self.waiting("stop"))
        )
        book = self.book
        self.step("a stop that is hit closes the position", true=self._stopped())
        self.step("and nothing is left waiting", true=self.waits(lambda: not book.reading.orders))
        names = {str(r.get("transaction_type")) for r in book._paid.values()}
        print(
            f"  Delta's names for payments: {sorted(names)}, not known: {sorted(names - TRADING)}"
        )
        self.step(
            "the fills are paid for in the wallet", true=self.waits(lambda: bool(book._settled()))
        )

    def _stopped(self) -> bool:
        """Keep the stop a hair under the price until the price comes to it."""
        for _ in range(int(STOP_WAIT_S / 10)):
            if not self.held():
                return True
            with contextlib.suppress(Refused):  # the price passed it meanwhile
                self.book.protect(KEY, "stop", self.book.view()["positions"][0]["mark"] * 0.9999)
            if self.waits(lambda: self.held() == 0):
                return True
        return False

    def _trouble(self, product: int) -> None:
        book = self.book
        self.line.lose = True
        try:
            self.order("buy", 1, "now", leverage=self.lever)
            unsure = False
        except Refused:
            unsure = True
        self.step("a lost answer is not taken for a refusal", true=unsure or self.held() == 1)
        self.step(
            "what became of it is found out",
            true=self.waits(lambda: self.held() == 1 and not book.oms.unresolved(), 30),
        )
        _, _, last = book._market(book.terms(KEY))
        self.order("buy", 1, "limit", price=last * 0.97, leverage=self.lever)
        empty(self.client, only=product, sleep=self.sleep)
        self.step(
            "the emergency stop leaves nothing",
            true=self.waits(lambda: self.held() == 0 and not book.reading.orders),
        )


def main() -> int:
    if missing := ACCOUNTS["demo"].missing():
        print(f"FAILED. Not in .env: {', '.join(missing)}")
        return 1
    print(f"Delta's demo account, {ACCOUNTS['demo'].host}. Pretend money only.")
    with tempfile.TemporaryDirectory() as folder:
        check = Check(Path(folder))
        try:
            check.run()
        except (AssertionError, BrokerError, Refused) as exc:
            print(f"FAILED at: {exc}")
            return 1
    done = folder_of("demo") / TESTED
    done.parent.mkdir(parents=True, exist_ok=True)
    done.write_text(json.dumps({"at": utc_now().isoformat(), "passed": check.passed}))
    print(
        f"PASSED, {len(check.passed)} steps. Real money can now be switched on from the Trade page."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
