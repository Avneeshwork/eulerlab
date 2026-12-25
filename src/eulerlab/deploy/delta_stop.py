"""The emergency stop for a Delta account, as a program of its own (ADR-264).

    make delta-stop                    the real account
    make delta-stop ACCOUNT=demo       the demo one

It shares no process with the workbench and, for the real account, not its key
either: `Delta_Stop_Key` is a second one, so it works when the workbench is hung
or its key is refused. It trips the machine's kill switch first (real account
only), then cancels every order that could open something, closes every
position, and only then cancels the stops. It goes round again until Delta says
the account is empty, and says so plainly when it could not get there.

It closes everything in the account, including what was opened in Delta's app.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Sequence
from typing import Any

from eulerlab.broker.delta_account import ACCOUNTS, STOP, DeltaClient, role
from eulerlab.oms.broker import BrokerError
from eulerlab.oms.killswitch import KillSwitch

ROUNDS = 10
WAIT_S = 1.0


def empty(
    client: DeltaClient,
    *,
    only: int | None = None,
    say: Callable[[str], None] = print,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Cancel and close until nothing is left. `only` keeps it to one contract.
    One failure never stops the rest: the next round tries it again."""

    def mine(row: dict[str, Any]) -> bool:
        return only is None or row.get("product_id") == only

    def attempt(what: str, run: Callable[[], Any]) -> None:
        try:
            run()
            say(what)
        except BrokerError as exc:
            say(f"{what}: not done. {exc}")

    for turn in range(ROUNDS):
        if turn:
            sleep(WAIT_S)
        try:
            for o in [o for o in client.working() if mine(o)]:
                if role(o) == "entry":
                    number, product = int(o["id"]), int(o["product_id"])
                    attempt(f"Cancel order {number}", lambda n=number, p=product: client.drop(n, p))  # type: ignore[misc]
            for p in [p for p in client.positions() if mine(p)]:
                size, product = int(p["size"]), int(p["product_id"])
                name = p.get("product_symbol", product)
                attempt(f"Close {size} {name}", lambda n=size, p=product: client.reduce(p, n))  # type: ignore[misc]
            if any(mine(p) for p in client.positions()):
                continue  # its stop stays until it is closed
            left = [o for o in client.working() if mine(o)]
            if not left:
                return True
            for o in left:
                number, product = int(o["id"]), int(o["product_id"])
                attempt(f"Cancel order {number}", lambda n=number, p=product: client.drop(n, p))  # type: ignore[misc]
        except BrokerError as exc:
            say(f"The account could not be read: {exc}")
    return False


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cancel every order and close every position.")
    parser.add_argument("--account", choices=("real", "demo"), default="real")
    chosen = parser.parse_args(argv).account
    account = STOP if chosen == "real" else ACCOUNTS["demo"]
    if chosen == "real":
        KillSwitch().trip("emergency stop of the Delta account", by="operator")
        print("The kill switch is on: nothing new can be opened.")
        if account.missing():
            print("The emergency stop has no key of its own, so it uses the trading key.")
            account = ACCOUNTS["real"]
    if missing := account.missing():
        print(
            f"NOT STOPPED. Not in .env: {', '.join(missing)}. Close everything in Delta's app now."
        )
        return 1
    if empty(DeltaClient(account)):
        print("Done. Delta shows no position and no waiting order.")
        return 0
    print("NOT EMPTY. Something is still open. Close it in Delta's app now.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
