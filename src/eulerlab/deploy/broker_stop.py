"""The emergency stop for the Indian brokers, as a program of its own (ADR-269).

    make broker-stop                   all three
    make broker-stop BROKER=zerodha    one

It shares no process with the workbench, but it does share its logins: none of
the three gives one account a second key (S-087). It trips the machine's kill
switch first. Then, at each broker, it cancels every waiting order except a sale
of delivery shares, and closes every same-day trade. **It never sells shares held
for delivery**, and it leaves their stops alone.

It goes round again until the broker says nothing is left, and says so plainly
when it could not get there.
"""

from __future__ import annotations

import argparse
import secrets
import sys
import time
from collections.abc import Callable, Sequence
from typing import get_args

from eulerlab.broker.shares import (
    INTRADAY,
    WAITING,
    Held,
    Name,
    Port,
    ShareOrder,
    Terms,
    nets,
    port,
)
from eulerlab.config import load_execution
from eulerlab.manual.instruments import Instrument, NotTradable, instrument
from eulerlab.oms.broker import BrokerError
from eulerlab.oms.killswitch import KillSwitch
from eulerlab.oms.limit_price import through_touch

ROUNDS = 12
WAIT_S = 1.5
LAG_ROUNDS = 6
"""Positions can lag a fill. After this many rounds they are believed anyway."""


def _tick(symbol: str, look_up: Callable[[str], Instrument]) -> float:
    try:
        return look_up(f"NSE:{symbol}").tick
    except NotTradable:
        return 0.05


def empty(
    broker: Port,
    *,
    say: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
    look_up: Callable[[str], Instrument] = instrument,
) -> bool:
    """Cancel and close until nothing is left. One failure never stops the rest:
    the next round tries it again."""
    cap = load_execution().exit_cap_bps * 4

    def attempt(what: str, run: Callable[[], object]) -> None:
        try:
            run()
            say(f"{broker.who}: {what}")
        except BrokerError as exc:
            say(f"{broker.who}: {what}: not done. {exc}")

    def drop(row: ShareOrder) -> None:
        attempt(f"cancel {row.side} {row.left} {row.symbol}", lambda: broker.drop(row))

    def close(h: Held) -> None:
        if h.last <= 0:
            say(f"{broker.who}: no price for {h.symbol}. Close it in the broker's app")
            return
        buy = h.quantity < 0
        price = through_touch(
            buy=buy, bid=h.last, ask=h.last, tick=_tick(h.symbol, look_up), cap_bps=cap
        )
        side = "buy" if buy else "sell"
        terms = Terms(h.symbol, side, abs(h.quantity), INTRADAY, price)
        attempt(
            f"close {h.quantity} {h.symbol}",
            lambda: broker.send(f"stop{secrets.token_hex(6)}", terms),
        )

    for turn in range(ROUNDS):
        if turn:
            sleep(WAIT_S)
        try:
            orders = broker.orders()
            held = [h for h in broker.held() if h.product == INTRADAY]
        except BrokerError as exc:
            say(f"{broker.who}: the account could not be read: {exc}")
            continue
        # A sale of delivery shares, a stop included, can only sell what is held.
        waits = [
            o
            for o in orders
            if o.state == WAITING and not (o.product == "delivery" and o.side == "sell")
        ]
        done = nets(orders)
        agree = all(done.get((h.symbol, INTRADAY), 0) == h.quantity for h in held) and all(
            not net or any((h.symbol, h.product) == slot for h in held)
            for slot, net in done.items()
            if slot[1] == INTRADAY
        )
        if waits:  # first, and looked for again: two closing orders would sell twice
            for row in waits:
                drop(row)
        elif held and (agree or turn >= LAG_ROUNDS):
            for h in held:
                close(h)
        elif not held and (agree or turn >= LAG_ROUNDS):
            return True
    return False


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cancel orders and close same-day trades.")
    parser.add_argument("--broker", choices=(*get_args(Name), "all"), default="all")
    chosen = parser.parse_args(argv).broker
    KillSwitch().trip("emergency stop of the Indian brokers", by="operator")
    print("The kill switch is on: nothing new can be opened.")
    failed = []
    for name in get_args(Name) if chosen == "all" else (chosen,):
        broker = port(name)
        if missing := broker.missing():
            print(f"{broker.who}: NOT LOOKED AT. Still needed: {', '.join(missing)}")
            failed.append(broker.who)
        elif empty(broker):
            print(f"{broker.who}: no same-day trade and no order that could open one is left.")
        else:
            print(f"{broker.who}: NOT EMPTY. Something is still open.")
            failed.append(broker.who)
    if failed:
        print(f"Look in the app now: {', '.join(failed)}.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
