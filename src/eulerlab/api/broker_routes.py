"""The two brokers that need no daily login, for the Broker logins page (ADR-258).

Zerodha and FYERS want the account holder on their own page each day
(`kite_routes`, `fyers_routes`). Angel One signs in by itself from a PIN and a
TOTP seed, and Dhan takes a token pasted into `.env`; the page showed neither, so
nothing said why live prices or option charts had stopped.

No route returns a key, a token or an account number.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter

from eulerlab import quotes
from eulerlab.live import options
from eulerlab.live.feeds import FeedError
from eulerlab.live.hub import ANGEL

router = APIRouter(prefix="/api/brokers")

ANGEL_KEYS = ("ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET")


def _angel() -> dict[str, Any]:
    missing = [name for name in ANGEL_KEYS if not quotes._env(name)]
    if missing:
        return {
            "configured": False,
            "fresh": False,
            "reason": f"{', '.join(missing)} not set in .env",
        }
    return {"configured": True, "fresh": ANGEL.signed_in(), "reason": ""}


def _dhan() -> dict[str, Any]:
    try:
        ends = datetime.fromtimestamp(float(options._claims(options.token())["exp"]), UTC)
    except options.DhanError as exc:
        reason = str(exc)
        return {"configured": "not set" not in reason, "fresh": False, "reason": reason}
    return {
        "configured": True,
        "fresh": True,
        "expires_at": ends.isoformat(timespec="seconds"),
        "reason": "",
    }


@router.get("/status")
def status() -> dict[str, Any]:
    return {"angel": _angel(), "dhan": _dhan()}


@router.post("/angel/login")
def angel_login() -> dict[str, Any]:
    """Sign in to Angel One now. Reads nothing and sends no order."""
    try:
        ANGEL.client()
    except FeedError as exc:
        return {"ok": False, "error": str(exc)}
    except Exception as exc:  # the broker's library and network raise many kinds
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}
    return {"ok": True}
