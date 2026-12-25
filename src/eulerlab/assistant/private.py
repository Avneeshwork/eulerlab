"""What never goes to Google: your trading accounts, your logins and your keys (ADR-269).

Google's free Gemini tier may keep what it is sent, let people read it and train on it
(research 298). The operator accepted that on 2026-12-25 for everything except accounts.
So strategies, research, paper books and agents' work may go; these may not:

    an account's balance, margin, holdings, positions, orders and profit
    a live book (`mode: live`): its money, holdings, trades and name
    a login, a password, a one-time code, a key

Three locks, for a provider marked `no_accounts` in `config/llm.yaml`:

1. **The question.** `about` finds an account in what was typed, said before or shown on
   the page. The request is not sent, and the next model, which keeps nothing, answers.
2. **The lookups.** Inside `withheld`, live books are left out of every answer.
3. **The way out.** `check` reads the whole request just before it is sent, whoever
   wrote it, agents included. `.env` values are scrubbed there too (`redact.scrub`).

A refusal costs nothing: the question goes to Groq or a local model.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

HOST = "generativelanguage.googleapis.com"

_WITHHELD: ContextVar[bool] = ContextVar("accounts_withheld", default=False)

ACCOUNT = re.compile(
    r"\b(?:my|mera|meri|mere|our|trading|broker(?:age)?|demat|real|live|delta|kite|zerodha|dhan"
    r"|angel(?: one)?|fyers)\s+(?:\w+\s+)?(?:accounts?|balance|wallet|margin|funds|money|cash"
    r"|positions?|holdings?|orders?|trades?|p&l|pnl|khat[ae])\b"
    r"|\b(?:live|real)(?:[ -]money)? books?\b|\breal money\b"
    r"|\b(?:account|wallet|available|free|used) (?:balance|margin|cash|funds|equity|value)\b"
    r"|\b(?:khat[ae] (?:mein|me)|unrealised p&l|unrealized pnl|liquidation price)\b"
    r"|\b(?:password|passcode|otp|totp|one-time code|api[ _-]?key|secret key|access token"
    r"|client id|user id|pan number|aadhaar|account number)\b"
    r"|(?:मेर[ाीे]|ब्रोकर|डीमैट|असली|लाइव)\s+(?:खात[ाे]|बैलेंस|पैस[ाे]|होल्डिंग|पोजीशन|पोज़ीशन|ऑर्डर)"
    r"|(?:खाते में|पासवर्ड|ओटीपी)",
    re.IGNORECASE,
)
"""An account or a login in someone's own words. Read in the question, the talk so far and
the page. "Current account deficit" and "operating margin" are not accounts."""

PAPER = re.compile(r"\bpaper\b|पेपर", re.IGNORECASE)
LIVE_BOOK = re.compile(
    r"\blive-[\w-]+-\d{4}-\d{2}-\d{2}-[0-9a-f]{6}\b|\bmode\W{1,4}live\b"
    r"|\(live\)|\bLIVE · |\blive book [\w-]+ \(₹"
)
"""A live book's own id (`deployments.create`), its mode, or how the agents and the
Telegram answers name one. Read in the whole request."""

ACCOUNT_PAGES = frozenset({"trade", "live charts", "broker logins"})
"""Pages whose figures may be an account's: what is on them is never sent."""
BOOK_PAGES = frozenset({"portfolio", "books", "performance", "risk", "orders"})
"""Pages that show paper and live books together: kept back while a live book exists."""


@contextmanager
def withheld(on: bool = True) -> Iterator[None]:
    """Lookups inside the block leave every live book out."""
    before = _WITHHELD.set(on)
    try:
        yield
    finally:
        _WITHHELD.reset(before)


def hidden(mode: object) -> bool:
    """Whether a book of this mode is left out of the answer being made now."""
    return _WITHHELD.get() and mode != "paper"


def about(text: str) -> bool:
    """Whether the words are about an account or a login. A paper book is neither."""
    return any(not PAPER.search(m.group()) for m in ACCOUNT.finditer(text))


def page_facts(page: str, facts: str) -> str:
    """What is on screen, or "" when it may be an account's."""
    name = page.strip().lower()
    if name in ACCOUNT_PAGES or about(facts) or (name in BOOK_PAGES and _live_books()):
        return ""
    return facts


def _live_books() -> bool:
    from eulerlab.deploy import deployments

    return any(d.mode != "paper" for d in deployments.all_deployments())


def check(payload: Mapping[str, Any]) -> str:
    """Why this request may not be sent, or ""."""
    for message in payload.get("messages") or []:
        text = str(message.get("content") or "")
        if message.get("role") in ("user", "assistant") and about(text):
            return "it is about a trading account or a login"
        if LIVE_BOOK.search(text):
            return "it holds a live book"
    return ""
