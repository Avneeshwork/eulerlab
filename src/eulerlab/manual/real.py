"""What every real-money book does the same way, whoever the broker is (ADR-265, ADR-281).

A book is one account at one broker. This part keeps its files, its switch, its
limits, its passes, and the thread that reads the account again. What the account
holds, what an order means there and how it is sent is the subclass's:
`account.AccountBook` for Delta, `shares.ShareBook` for the Indian brokers.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
import traceback
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab import constitution, disk
from eulerlab.backtest.events import Order, client_order_id
from eulerlab.config import load_execution, load_manual_trading
from eulerlab.costs.schedule import Side
from eulerlab.live.ticks import IST, utc_now
from eulerlab.manual.book import Limits, Refused
from eulerlab.manual.instruments import CARRY, NotTradable
from eulerlab.oms import ems
from eulerlab.oms.broker import BrokerAdapter, BrokerError
from eulerlab.oms.journal import Journal
from eulerlab.oms.killswitch import KillSwitch, KillSwitchTripped
from eulerlab.oms.oms import OMS
from eulerlab.oms.states import OrderState

PHRASE = "REAL MONEY"
# ASSUMPTION: A-242 — the waits below are chosen by hand, not measured.
IN_USE_S = 30.0
"""With no page asking and nothing open, reading stops after this long."""
PASS_S = 60.0
ABSENT_S = 20.0
"""An order the broker does not list may still be on its way until this old."""


@dataclass(frozen=True)
class Asked:
    """One order as the operator asked for it."""

    key: str
    side: str
    quantity: int
    kind: str
    price: float | None = None
    stop: float | None = None
    target: float | None = None
    leverage: int = 1
    product: str = CARRY


class RealBook:
    who = "The broker"
    every_s = 2.0
    """Between readings of the account while it is in use."""
    stale_s = 10.0
    """An account not read for this long takes no new order."""

    def __init__(
        self,
        name: str,
        *,
        root: Path,
        strategy: str,
        broker: BrokerAdapter,
        kill_switch: KillSwitch | None = None,
        governor: ems.Governor | None = None,
        now: Callable[[], datetime] = utc_now,
        changed: Callable[[], None] = lambda: None,
    ) -> None:
        self.name = name
        self.strategy = strategy
        self.root = root
        self.now = now
        self.caps = load_execution()
        self.config = load_manual_trading()
        self._tell = changed
        self.version = 0
        self.problem = ""
        self.notes: deque[dict[str, Any]] = deque(maxlen=30)
        self.read_at = 0.0
        """When the account last answered, on this machine's own clock. 0: never."""
        self._lock = threading.RLock()
        self._bell = threading.Event()
        self._wanted = 0.0
        self._until: datetime | None = None
        self._passes: dict[str, tuple[Asked, float]] = {}
        self._recovered = False
        root.mkdir(parents=True, exist_ok=True)
        saved = self._read()
        self.tickets: dict[str, dict[str, Any]] = saved.get("tickets", {})
        self.limits = Limits(**saved.get("limits", {}))
        self.day: dict[str, Any] = saved.get("day", {})
        self.oms = OMS(
            broker,
            journal=Journal(root / "orders.jsonl"),
            governor=governor or ems.live_governor(),
            kill_switch=kill_switch,
            absent_after=ABSENT_S,
        )

    # --- what each broker's book answers for itself ------------------------------------------

    def missing(self) -> list[str]:
        """What must be done before a real order can be sent, in words."""
        raise NotImplementedError

    def _readable(self) -> bool:
        """Whether the account can be asked at all."""
        raise NotImplementedError

    def _look(self) -> None:
        """Read the account and set `read_at`."""
        raise NotImplementedError

    def _shape(self) -> Any:
        """What the page shows of it, so that a change is noticed."""
        raise NotImplementedError

    def _enforce(self) -> None:
        """The loss limit and the kill switch."""
        raise NotImplementedError

    def _unsure(self) -> list[str]:
        """Orders whose fate is not known, which hold back new ones."""
        return self.oms.unresolved()

    def _before_on(self) -> None:
        """The last thing done before real money is on."""

    # --- its own files -------------------------------------------------------------------

    def _read(self) -> dict[str, Any]:
        path = self.root / "book.json"
        return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}

    def _save(self) -> None:
        body = {
            "tickets": self.tickets,
            "limits": asdict(self.limits),
            "day": self.day,
            **self._more(),
        }
        tmp = self.root / "book.tmp"
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(body, handle)
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(self.root / "book.json")

    def _more(self) -> dict[str, Any]:
        """What else belongs in the saved file."""
        return {}

    def _did(self, what: str, **fields: Any) -> None:
        """Everything changed at the broker besides new orders, which have the journal.
        Written before it is asked for."""
        line = {"at": self.now().isoformat(), "what": what, **fields}
        with (self.root / "changes.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def _changed(self) -> None:
        self.version += 1
        self._tell()

    def _say(self, text: str, tone: str = "") -> None:
        at = self.now().isoformat()
        self.notes.append(
            {"id": f"{self.name}-{at}-{len(text)}", "at": at, "text": text, "tone": tone}
        )

    # --- the switch ----------------------------------------------------------------------

    @property
    def on(self) -> bool:
        """Whether something new may be opened."""
        return self._until is not None and self.now() < self._until

    def switch_on(self, phrase: str) -> None:
        constitution.refuse_agents("live_account", "switch real money on")
        if phrase != PHRASE:
            raise Refused(f"Type {PHRASE} to switch real money on")
        if missing := self.missing():
            raise Refused(f"Still needed: {', '.join(missing)}")
        with self._lock:
            self._no_switch()
            if disk.free_gb(self.root) < disk.TRADE_GB:
                raise Refused("The disk is almost full, and every order must be written down first")
            self.refresh()
            if self.problem:
                raise Refused(self.problem)
            self._no_loss()
            self._before_on()
            self._until = self._midnight() + timedelta(days=1)
            self._did("switched on", until=self._until.isoformat())
            self._changed()

    def switch_off(self, why: str = "by you") -> None:
        with self._lock:
            if self._until is None:
                return
            self._until = None
            self._passes.clear()
            self._did("switched off", why=why)
            self._changed()

    def _no_switch(self) -> None:
        if self.oms.kill_switch.is_tripped():
            raise Refused(
                f"The kill switch is on: {self.oms.kill_switch.reason()}. You can still close"
            )

    # --- reading the account -------------------------------------------------------------

    def _ask[T](self, run: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """The broker's answer, or its reason in words for the page."""
        try:
            return run(*args, **kwargs)
        except BrokerError as exc:
            raise Refused(str(exc)) from exc

    def refresh(self) -> None:
        """Read the account again. Afterwards `problem` says why it could not be."""
        with self._lock:
            before = self._shape()
            try:
                self._look()
                self.problem = ""
            except (BrokerError, NotTradable) as exc:
                self.problem = str(exc)
            if self._shape() != before:
                self._changed()

    def _midnight(self) -> datetime:
        return self.now().astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)

    def _begin(self) -> None:
        self.refresh()
        if self.problem:
            raise Refused(self.problem)

    # --- what an order must pass ---------------------------------------------------------

    def _no_loss(self) -> None:
        if self.day.get("stopped"):
            raise Refused(
                f"Your loss limit of ₹{self.limits.loss or 0:,.0f} a day is reached. "
                "You can still close, or change the limit"
            )

    def _check_count(self) -> None:
        most = self.limits.orders
        today = self._midnight().date().isoformat()
        sent = sum(t["day"] == today and not t["reduces"] for t in self.tickets.values())
        if most is not None and sent >= most:
            raise Refused(f"Your limit of {most} new orders a day is reached")

    def _check_open(self) -> None:
        if not self.on:
            raise Refused("Real money is switched off. You can still close")
        self._no_switch()
        self._no_loss()
        if self.read_at < time.monotonic() - self.stale_s:
            raise Refused(f"{self.who} has not answered for a while, so new orders wait")
        if self._unsure():
            raise Refused(
                f"{self.who} has not said yet what became of your last order, so new ones wait. "
                "You can still close"
            )

    def set_limits(self, limits: Limits) -> None:
        with self._lock:
            self.limits = limits
            self.day["stopped"] = False
            self._save()
            if self.read_at:
                self._enforce()
            self._changed()

    def _give_pass(self, asked: Asked) -> str:
        token = secrets.token_urlsafe(16)
        self._passes[token] = (asked, time.monotonic() + PASS_S)
        return token

    def _spend_pass(self, token: str) -> Asked:
        asked, until = self._passes.pop(token, (None, 0.0))
        if asked is None or time.monotonic() > until:
            raise Refused("That review is too old. Look at the order again")
        return asked

    def _check_worth(self, order: float, total: float) -> None:
        """Rupees of this order, and of the symbol with it, against the operator's limits."""
        if self.limits.order is not None and order > self.limits.order:
            raise Refused(
                f"That order is worth ₹{order:,.0f}. Your limit is ₹{self.limits.order:,.0f}"
            )
        if self.limits.position is not None and total > self.limits.position:
            raise Refused(
                f"That would make ₹{total:,.0f} in one symbol. "
                f"Your limit is ₹{self.limits.position:,.0f}"
            )

    def _write_ticket(self, ticket: str, asked: Asked, *, reduces: bool, **more: Any) -> Order:
        """The order for one press, on disk before it is sent."""
        day = self._midnight().date()
        seq = sum(t["key"] == asked.key for t in self.tickets.values())
        coid = client_order_id(self.strategy, day, asked.key, seq)
        self.tickets[ticket] = {
            "id": coid,
            "key": asked.key,
            "day": day.isoformat(),
            "reduces": reduces,
            **more,
        }
        self._save()
        return Order(coid, self.strategy, day, asked.key, Side(asked.side), asked.quantity)

    def _hand_over(
        self, order: Order, *, price: float | None, trigger: float | None, reduces: bool
    ) -> None:
        """Send it once. A definite no is `Refused`; not knowing is not an error here."""
        try:
            state = self.oms.submit(
                order, price=price, trigger=trigger, reduces=reduces, confirm=False
            )
        except KillSwitchTripped as exc:
            raise Refused(f"The kill switch is on: {self.oms.kill_switch.reason()}") from exc
        except ems.RateLimitExceeded as exc:
            raise Refused("Too many orders in one second. Try again") from exc
        if state is OrderState.REJECTED:
            told = self.oms.history(order.client_order_id)[-1].detail
            raise Refused(str(told.get("detail")))

    def _known(self, coid: str) -> None:
        if self.oms.state(coid) is OrderState.UNKNOWN:
            raise Refused(
                f"{self.who} did not answer, so the order may or may not be there. "
                "It is being looked up. Do not send it again"
            )

    # --- the thread ----------------------------------------------------------------------

    def want(self) -> None:
        """A page is looking at this account."""
        self._wanted = time.monotonic()
        if not self.read_at:
            self._bell.set()

    def step(self) -> None:
        if self._until is not None and not self.on:
            self.switch_off("the day ended")
            self._say("Real money switched itself off for the night.")
        # `open` is remembered, so after a restart the account is watched at once.
        busy = self.day.get("open") or self.oms.in_flight() or self._until is not None
        wanted = time.monotonic() - self._wanted < IN_USE_S
        if (busy or wanted) and self._readable():
            self.refresh()
            today = self._midnight().date().isoformat()
            if self.day.get("seen") != today and not self.problem:
                with self._lock:
                    self.day["seen"] = today
                    self._save()

    def run(self, stop: threading.Event) -> None:
        said = ""
        while not stop.is_set():
            self._bell.wait(self.every_s)
            self._bell.clear()
            try:
                self.step()
            except Exception as exc:  # one bad answer must not end the watching
                self.problem = f"The account could not be read: {type(exc).__name__}"
                if str(exc) != said:
                    said = str(exc)
                    traceback.print_exc()
