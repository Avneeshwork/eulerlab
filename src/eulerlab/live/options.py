"""Which options exist, and how to log in to Dhan to read them.

A chart names a contract the way a person does, `OPT:NIFTY:2026-12-29:26000:CE`.
Dhan's own number for it stays inside this file: it is looked up in Dhan's
public instrument list, re-read once a day because contracts come and go.
"""

from __future__ import annotations

import base64
import csv
import io
import json
import os
import threading
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import astuple, dataclass
from datetime import UTC, date, datetime
from typing import Any

from eulerlab.live.ticks import IST, utc_now
from eulerlab.paths import data_path

INSTRUMENTS = "https://images.dhan.co/api-data/api-scrip-master-detailed.csv"
"""Dhan's public list, no login. The address is the one its own package uses."""
CACHE = data_path("cache/dhan_instruments.json")
LAYOUT = 2
"""Goes up when `Contract` changes, so a list kept earlier in the day is read again."""
TOKEN_CACHE = data_path("cache/dhan_token.json")
"""Where the options download on the Mac keeps the token it renewed."""
TOKEN_NAMES = ("Dhan_token", "DHAN_ACCESS_TOKEN")
KINDS = ("OPTIDX", "OPTSTK")
SHARES = ("ES", "ETF")


class DhanError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Contract:
    security_id: int
    segment: str
    """`NSE_FNO`, `BSE_FNO`, `NSE_EQ` for a share, or `IDX_I` for an index."""
    kind: str
    """`OPTIDX`, `OPTSTK`, `ES` for a share, `ETF` for a fund, `INDEX`."""
    lot: int
    tick: float = 0.0
    """The smallest price step, in rupees. Dhan lists it in paise."""
    freeze: int = 0
    """The exchange refuses an option order of this many units or more: 1756 for NIFTY,
    whose largest order is 27 lots of 65 (research 303). 0: unknown."""


# --- login ------------------------------------------------------------------------------


def _claims(token: str) -> dict[str, Any]:
    body = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return claims if isinstance(claims, dict) else {}


def client_id(token: str) -> str:
    return str(_claims(token).get("dhanClientId") or os.environ.get("DHAN_CLIENT_ID", ""))


def token(now: datetime | None = None) -> str:
    """The longest-lived token held. Never renews one: Dhan drops the old token
    when it gives a new one, which would cut off the options download."""
    from dotenv import dotenv_values

    from eulerlab.env import ENV_FILENAME, find_repo_root

    root = find_repo_root()
    env = {**os.environ, **(dotenv_values(root / ENV_FILENAME) if root else {})}
    held = [str(env[name]).strip() for name in TOKEN_NAMES if env.get(name)]
    if TOKEN_CACHE.exists():
        held.append(str(json.loads(TOKEN_CACHE.read_text(encoding="utf-8"))["token"]))
    if not held:
        msg = "Dhan_token is not set in .env"
        raise DhanError(msg)
    try:
        best = max(held, key=lambda t: float(_claims(t)["exp"]))
        ends = datetime.fromtimestamp(float(_claims(best)["exp"]), UTC)
    except (KeyError, IndexError, ValueError) as exc:
        msg = "Dhan_token in .env is not a Dhan access token"
        raise DhanError(msg) from exc
    if ends <= (now or utc_now()):
        msg = "the Dhan token has expired; paste a new Dhan_token into .env"
        raise DhanError(msg)
    return best


# --- the contracts --------------------------------------------------------------------------


def parse(rows: Iterable[Mapping[str, str]]) -> dict[str, Contract]:
    """Chart key -> contract, for every listed option, NSE share and index. An index
    is `IDX:NIFTY`: it has a number but cannot be traded. Refuses a list without the
    columns it reads, rather than returning none."""
    out: dict[str, Contract] = {}
    for row in rows:
        try:
            if row["INSTRUMENT"] == "INDEX":
                if row["EXCH_ID"] in ("NSE", "BSE"):
                    number = int(row["SECURITY_ID"])
                    out[f"IDX:{row['UNDERLYING_SYMBOL']}"] = Contract(number, "IDX_I", "INDEX", 1)
                continue
            if row["INSTRUMENT"] == "EQUITY":
                if row["EXCH_ID"] != "NSE" or row["SERIES"] != "EQ":
                    continue
                if row["INSTRUMENT_TYPE"] in SHARES:
                    out[f"NSE:{row['UNDERLYING_SYMBOL']}"] = Contract(
                        security_id=int(row["SECURITY_ID"]),
                        segment="NSE_EQ",
                        kind=row["INSTRUMENT_TYPE"],
                        lot=1,
                        tick=float(row["TICK_SIZE"]) / 100,
                    )
                continue
            if row["INSTRUMENT"] not in KINDS or row["OPTION_TYPE"] not in ("CE", "PE"):
                continue
            if row["EXCH_ID"] not in ("NSE", "BSE"):  # commodity index options
                continue
            if row["INSTRUMENT"] == "OPTSTK" and row["EXCH_ID"] == "BSE":
                continue  # the same shares under the same names, and hardly traded
            strike = float(row["STRIKE_PRICE"])
            expiry = row["SM_EXPIRY_DATE"][:10]
            key = f"OPT:{row['UNDERLYING_SYMBOL']}:{expiry}:{strike:g}:{row['OPTION_TYPE']}"
            out[key] = Contract(
                security_id=int(row["SECURITY_ID"]),
                segment=f"{row['EXCH_ID']}_FNO",
                kind=row["INSTRUMENT"],
                lot=int(float(row["LOT_SIZE"])),
                tick=float(row["TICK_SIZE"]) / 100,
                freeze=int(float(row["SM_FREEZE_QTY"] or 0)),
            )
        except KeyError as exc:
            msg = f"Dhan's instrument list has no {exc} column; its layout has changed"
            raise DhanError(msg) from exc
    return out


def _download() -> dict[str, Contract]:
    request = urllib.request.Request(INSTRUMENTS, headers={"User-Agent": "eulerlab"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return parse(csv.DictReader(io.TextIOWrapper(response, encoding="utf-8")))


_LOCK = threading.Lock()
_HELD: tuple[date, dict[str, Contract]] | None = None


def contracts() -> dict[str, Contract]:
    """Today's list: from memory, then the day's file, then Dhan."""
    global _HELD
    today = utc_now().astimezone(IST).date()
    with _LOCK:
        if _HELD and _HELD[0] == today:
            return _HELD[1]
        found: dict[str, Contract] = {}
        if CACHE.exists():
            saved = json.loads(CACHE.read_text(encoding="utf-8"))
            if (saved.get("day"), saved.get("layout")) == (today.isoformat(), LAYOUT):
                found = {k: Contract(*v) for k, v in saved["contracts"].items()}
        if not found:
            try:
                found = _download()
            except OSError as exc:
                msg = f"Dhan's instrument list did not download: {str(exc)[:120]}"
                raise DhanError(msg) from exc
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            rows = {k: [*astuple(c)] for k, c in found.items()}
            CACHE.write_text(
                json.dumps({"day": today.isoformat(), "layout": LAYOUT, "contracts": rows})
            )
        _HELD = (today, found)
        return found


def contract(key: str) -> Contract | None:
    return contracts().get(key)


def underlying_of(name: str) -> Contract | None:
    """The index or share that options named `name` are on."""
    return contract(f"IDX:{name}") or contract(f"NSE:{name}")


def chain(underlying: str) -> dict[str, list[float]]:
    """Expiry -> strikes, soonest first, leaving out expiries already past."""
    today = utc_now().astimezone(IST).date().isoformat()
    out: dict[str, set[float]] = {}
    for key in contracts():
        if not key.startswith("OPT:"):
            continue
        _, name, expiry, strike, _right = key.split(":")
        if name == underlying and expiry >= today:
            out.setdefault(expiry, set()).add(float(strike))
    return {expiry: sorted(out[expiry]) for expiry in sorted(out)}
