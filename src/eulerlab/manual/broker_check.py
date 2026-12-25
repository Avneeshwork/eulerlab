"""The look at a broker account that real money waits for. It only reads.

    make broker-check BROKER=dhan        or zerodha, or angel

It signs in, reads the money, the orders and what is held, and asks what one share
would need, through the same code the Trade page uses. It never sends an order, so
it cannot prove that orders are let through: that is what the first single share
is for (`docs/RUNBOOKS/share-real-money.md`). It prints no amounts.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import get_args

from eulerlab.broker.shares import WAITING, DhanPort, Name, Port, Terms, port
from eulerlab.live.ticks import utc_now
from eulerlab.manual.desk import shares_folder
from eulerlab.manual.shares import CHECKED
from eulerlab.oms.broker import BrokerError

ONE = Terms("SBIN", "buy", 1, "delivery", 500.0)
"""Only asked about, never sent."""


def look(broker: Port, say: Callable[[str], None] = print) -> list[str]:
    """What is wrong, in words. Empty when the account reads as it should."""
    wrong: list[str] = []
    money, orders, held = broker.money(), broker.orders(), broker.held()
    say(f"  read  the money there ({'some' if money.free > 0 else 'none'} is free)")
    say(f"  read  {len(orders)} orders of today, {sum(o.state == WAITING for o in orders)} waiting")
    say(f"  read  {len(held)} positions and holdings")
    for o in orders:
        if not (o.id and o.symbol and o.quantity and o.side in ("buy", "sell")):
            wrong.append("an order came without its number, name, side or size")
        if o.filled and o.average <= 0:
            wrong.append("a filled order came without its price")
    if any(not h.symbol for h in held):
        wrong.append("something held came without its name")
    needs = broker.margin(ONE)
    say("  read  what one share would need")
    if needs <= 0:
        wrong.append(f"{broker.who} did not say what an order needs")
    if isinstance(broker, DhanPort):
        wrong += _dhan(broker, say)
    return sorted(set(wrong))


def _dhan(broker: DhanPort, say: Callable[[str], None]) -> list[str]:
    """What only Dhan tells: its registered addresses, and the approval to sell."""
    known = broker.client.addresses()
    if str(broker.client.profile().get("ddpi", "")).lower() not in ("active", "true", "y", "yes"):
        say("  note  DDPI is not on, so selling shares you hold needs a code from CDSL each day")
    if not known:
        return ["no internet address is registered at Dhan, so it would refuse every order"]
    say(f"  read  the addresses Dhan takes orders from: {', '.join(known)}")
    say("        Orders work only if this computer's address is one of them")
    return []


def check(broker: Port, folder: Path) -> int:
    if missing := broker.missing():
        print(f"FAILED. Still needed: {', '.join(missing)}")
        return 1
    print(f"{broker.who}. This only reads. No order is sent.")
    try:
        wrong = look(broker)
    except BrokerError as exc:
        wrong = [str(exc)]
    if wrong:
        print(f"FAILED: {'; '.join(wrong)}")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    (folder / CHECKED).write_text(json.dumps({"at": utc_now().isoformat()}), encoding="utf-8")
    print(f"PASSED. Real money at {broker.who} can now be switched on from the Trade page.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read a broker account once.")
    parser.add_argument("--broker", choices=get_args(Name), default="dhan")
    name: Name = parser.parse_args(argv).broker
    return check(port(name), shares_folder(name))


if __name__ == "__main__":
    sys.exit(main())
