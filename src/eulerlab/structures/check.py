"""The look at Dhan that real option money waits for. It only reads.

    make dhan-options-check

It reads a live chain, the money, today's orders and what is held, and asks what margin
an iron condor needs, through the same code the Options page uses. It never sends an
order, so it cannot prove that orders are let through: the first supervised structure of
one lot does that. It prints no amounts.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from eulerlab.broker import dhan_options
from eulerlab.broker.dhan import DhanClient
from eulerlab.live import options
from eulerlab.live.ticks import utc_now
from eulerlab.oms.broker import BrokerError
from eulerlab.structures import desk
from eulerlab.structures.board import Board, Chains, build
from eulerlab.structures.book import CHECKED

ON = "NIFTY"


def look(client: DhanClient, chains: Chains, say: Callable[[str], None] = print) -> list[str]:
    """What is wrong, in words. Empty when everything reads as it should."""
    options.token()  # says at once, in its own words, when it has run out
    wrong = []
    listed = options.chain(ON)
    expiry = next(iter(listed))
    snapshot, problem = chains.get(ON, expiry)
    if snapshot is None:
        return [problem or "Dhan gave no chain"]
    quotes = snapshot.quotes.values()
    say(
        f"  read  the {ON} chain for {expiry}: {len(quotes)} options, {ON} at {snapshot.level:,.2f}"
    )
    say(f"        {sum(bool(q.bid and q.ask) for q in quotes)} have a bid and an offer")
    if not any(q.last for q in quotes) or not any(q.open_interest for q in quotes):
        wrong.append("the chain came without prices or open interest")
    known = {k for k in snapshot.quotes if options.contract(k)}
    if len(known) < len(snapshot.quotes):
        wrong.append("the chain names options that are not on Dhan's own list")
    now = utc_now()
    held = build(ON, date.fromisoformat(expiry), snapshot, _none, listed[expiry], now)
    legs = _condor(held) if held else []
    if not legs:
        say("  note  too few strikes have a bid and an offer now, so the margin was not asked for")
        say("        Run this again in market hours")
    if held and legs:
        wants = []
        for key, side in legs:
            seen, listing = held.quotes[key], options.contract(key)
            wants.append((key, side * (listing.lot if listing else 0), seen.middle or 0.05))
        needs = dhan_options.margin(client, wants)
        say("  read  the margin of an iron condor, one lot")
        if needs <= 0:
            wrong.append("Dhan's margin for an iron condor is nothing")
    if "availabelBalance" not in client.funds():
        wrong.append("the money there came without its free balance")
    broker = dhan_options.DhanOptions(client)
    say(
        f"  read  {len(broker.positions())} options held, {len(broker.open_orders())} orders waiting"
    )
    found = client.addresses()
    if found:
        say(f"  read  the addresses Dhan takes orders from: {', '.join(found)}")
        say("        Orders work only if this computer's address is one of them")
    else:
        wrong.append("no internet address is registered at Dhan, so it would refuse every order")
    if not legs:
        wrong.append("the margin was not checked")
    return wrong


def _condor(board: Board) -> list[tuple[str, int]]:
    """(option, +1 or -1): calls and puts sold two strikes out, protected four out."""
    middle = board.strikes.index(board.near)
    out = []
    for steps, right, side in ((-4, "PE", 1), (-2, "PE", -1), (2, "CE", -1), (4, "CE", 1)):
        if not 0 <= middle + steps < len(board.strikes):
            return []
        key = board.key(board.strikes[middle + steps], right)
        quote = board.quotes.get(key)
        if not (quote and quote.bid and quote.ask):
            return []
        out.append((key, side))
    return out


def _none(_key: str) -> None:
    return None


def check(client: DhanClient, chains: Chains, folder: Path) -> int:
    print("Dhan options. This only reads. No order is sent.")
    try:
        wrong = look(client, chains)
    except (BrokerError, options.DhanError) as exc:
        wrong = [str(exc)]
    if wrong:
        print(f"FAILED: {'; '.join(wrong)}")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    (folder / CHECKED).write_text(json.dumps({"at": utc_now().isoformat()}), encoding="utf-8")
    print("PASSED. Real money can now be switched on from the Options page.")
    return 0


if __name__ == "__main__":
    sys.exit(check(desk.CLIENT, desk.CHAINS, desk.ROOT / "real"))
