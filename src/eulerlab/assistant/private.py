"""What never goes to Google or NVIDIA: your trading accounts, your logins and your keys (ADR-269).

Google's free Gemini tier may keep what it is sent, let people read it and train on it
(research 298). The operator accepted that on 2026-12-25 for everything except accounts.
So strategies, research, paper books and agents' work may go; these may not:

    an account's balance, margin, holdings, positions, orders and profit
    a live book (`mode: live`): its money, holdings, trades and name
    a login, a password, a one-time code, a key
    an email address, a phone, PAN, Aadhaar or card number

Four locks, for a provider marked `no_accounts` in `config/llm.yaml`:

1. **The question.** `about` finds an account in what was typed, said before or shown on
   the page. The request is not sent, and the next model, which keeps nothing, answers.
2. **The lookups.** Inside `withheld`, live books are left out of every answer.
3. **What was said before.** `talk` reads the whole talk, not only the last turns. While a
   live book exists, an earlier answer may hold its figures, so a follow-up is not sent.
4. **The way out.** `check` reads the whole request just before it is sent, whoever
   wrote it, agents included, for all of the above and for the name of any strategy that
   runs a live book. `.env` values are scrubbed there too (`redact.scrub`).

A refusal costs nothing: the question goes to Groq or a local model.

NVIDIA's free endpoints are the same case: requests are kept 30 days and may train its models
(ADR-283). The operator allowed them for research, strategy and coding work on 2026-12-26.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

HOST = "generativelanguage.googleapis.com"
NVIDIA = "integrate.api.nvidia.com"
KEEPERS = {HOST: "Google", NVIDIA: "NVIDIA"}
"""Hosts that keep and learn from what they are sent: refused without `no_accounts`."""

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

BROKERS = re.compile(
    r"\b(?:zerodha|kite|dhan|fyers|upstox|groww|angel(?! (?:invest|tax|fund|round))|smart ?api"
    r"|delta (?:exchange|india|mein|me)|interactive brokers|ibkr)\b"
    r"|जेरोधा|जीरोधा|काइट|धन ऐप|फायर्स|अपस्टॉक्स|ग्रो ऐप|एंजेल|एंजल|डेल्टा",
    re.IGNORECASE,
)
"""A broker named in a question is taken for a question about the account there."""

OWN = re.compile(
    r"\b(?:i|we)(?: am|'m| have|'ve)? (?:own|hold|holding|bought|sold|invested|put in|earned|lost)\b"
    r"|\bi(?: have|'ve)(?: got)?\b.{0,30}(?:₹|\brs\b|\d|lakh|crore|rupee|share|stock|lots?\b)"
    r"|\b(?:i|we) (?:\w+ )?(?:put|got|made|paid|deposited|withdrew|owe)\b"
    r"|\bam i (?:\w+ )?(?:up|down|in (?:profit|loss|the)|making|losing)\b"
    r"|\b(?:cash|money|balance|funds?) (?:is |are )?left\b"
    r"|\b(?:kitna|check|show|current) balance\b|\bbalance (?:kitna|kya|check|batao|dikha\w*)\b"
    r"|\bkitn[aei] pais[ae] (?:laga|lage|bach|hai)|\bpais[ae] kitn[aei]\b|\bmaine\b|\bmujhe kitn[aei]\b"
    r"|\b(?:do|did|have) (?:i|we) (?:own|hold|have|buy|sell|make|lose|earn|bought|sold|made|lost)\b"
    r"|\bmy (?:\w+ )?(?:money|cash|savings?|salary|income|tax(?:es)?|loans?|shares?|stocks?|portfolio"
    r"|investments?|capital|profits?|loss(?:es)?|gains?|earnings|login|pin|pan|bank|demat|net worth|username|2fa|client|code)\b"
    r"|\b(?:mere|mera|meri|mujhe|hamare|hamara|apne|apna|apni) (?:\w+ ){0,4}(?:paas|pas|paisa|paise|profit|loss|ghata|kamai|client|code|number"
    r"|shares?|stocks?|portfolio|munafa|nuksaan|nuksan|fayda|nivesh|invest\w*|login|pin|pan)\b"
    r"|(?:मेर[ाीे]|मुझे|हमार[ाीे]|अपन[ाीे])\s+(?:\S+\s+){0,4}(?:पास|पैस|शेयर|स्टॉक|पोर्टफोलियो|निवेश"
    r"|मुनाफ|नुकसान|फायद|घाट|कमा|प्रॉफिट|लॉस|नंबर|कोड|लॉगिन|पिन|पैन)"
    r"|मैंने|मैने|मुझे कितन|खाता नंबर|पैस[ाे] (?:बच|लग)",
    re.IGNORECASE,
)
"""Your own money, shares or login, in English, Hinglish and Hindi. "My paper book" is not."""

FIGURE = r".{0,60}?(?:₹|\brs\.?|\binr\b|\$|\busdt?\b)\s*-?\d"
STATED = re.compile(
    rf"(?:{ACCOUNT.pattern}|\bavailable cash\b|\bcash available\b){FIGURE}", re.IGNORECASE
)
"""An account's figure written down: read in lookups and instructions, where the words
alone are common ("a password is never stored")."""

PAPER = re.compile(r"\bpaper\b|पेपर", re.IGNORECASE)
LIVE_BOOK = re.compile(
    r"\blive-[\w-]+-\d{4}-\d{2}-\d{2}-[0-9a-f]{6}\b|\bmode\W{1,4}live\b"
    r"|\(live\)|\bLIVE · |\blive book [\w-]+ \(₹"
)
"""A live book's own id (`deployments.create`), its mode, or how the agents and the
Telegram answers name one. Read in the whole request."""

PERSONAL = re.compile(
    r"[\w.+-]+@[\w-]+\.[a-z]{2,}"  # an email address
    r"|\b[A-Z]{5}\d{4}[A-Z]\b"  # PAN
    r"|(?<![\d.,])\d{4}[ -]\d{4}[ -]\d{4}(?:[ -]\d{4})?(?![\d.,])"  # Aadhaar or a card
    r"|(?:\+91[ -]?|\b(?:mobile|phone|call me on)\W{1,3})[6-9]\d{4}[ -]?\d{5}\b"
    r"|\b(?:sk-|gsk_|ghp_|github_pat_|AIza|AKIA|xox[bp]-)[\w-]{12,}"  # keys
    r"|\beyJ[\w-]{10,}\.[\w-]{10,}\.|\b\d{8,10}:AA[\w-]{30,}|PRIVATE KEY-----"
)
"""A person's own details, or a key that is not in `.env`. Read in the whole request."""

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
    # ज़ and ज are the same letter to a hurried typist, so the dot below is dropped.
    plain = unicodedata.normalize("NFD", text).replace("\u093c", "")
    return any(
        not PAPER.search(m.group()) for p in (ACCOUNT, BROKERS, OWN) for m in p.finditer(plain)
    )


def page_facts(page: str, facts: str) -> str:
    """What is on screen, or "" when it may be an account's."""
    name = page.strip().lower()
    if name in ACCOUNT_PAGES or about(facts) or (name in BOOK_PAGES and _live_books()):
        return ""
    return facts


def _live_books() -> list[Any]:
    from eulerlab.deploy import deployments

    return [d for d in deployments.all_deployments() if d.mode != "paper"]


def own_answer(held: str) -> str:
    """Our own answer for the model to use, or "": it may add up live books with the rest."""
    return "" if _live_books() else held


def talk(messages: Sequence[Mapping[str, Any]]) -> str:
    """Why this talk may not go on with Google, or "". Read before old turns are dropped."""
    if why := check({"messages": messages}):
        return why
    if any(m.get("role") == "assistant" for m in messages) and _live_books():
        return "an earlier answer may hold a live book's figures"
    return ""


def _live_names() -> list[str]:
    from eulerlab.deploy.signals import title_of

    found = {n for d in _live_books() for n in (d.id, d.strategy_id, title_of(d.strategy_id))}
    return [n.lower() for n in found if n]


def check(payload: Mapping[str, Any]) -> str:
    """Why this request may not be sent, or ""."""
    names = _live_names()
    for message in payload.get("messages") or []:
        # Its tool calls too: a lookup's arguments repeat what was asked.
        calls = message.get("tool_calls")
        text = f"{message.get('content') or ''}\n{calls or ''}"
        if message.get("role") in ("user", "assistant") and about(text):
            return "it is about a trading account or a login"
        if STATED.search(text):
            return "it holds an account's figure"
        if LIVE_BOOK.search(text) or any(name in text.lower() for name in names):
            return "it holds a live book"
        if PERSONAL.search(text):
            return "it holds a personal detail or a key"
    return ""
