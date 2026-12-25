"""Tells the operator, once, when paid models run out of credit or near the month's budget.

Anthropic refused every request from 19 November 2026 for lack of credit, and the only
sign was a line in the agents' run notes (research 298). Two messages go to Telegram,
each once: the credit is gone (again only after a paid answer has come back since), and
`WARN_AT` of the month's rupees is spent (once an IST month). `make health` shows the
first for as long as it lasts.

Never raises: a message that cannot be sent must not fail the request it is about.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from eulerlab import constitution, notify
from eulerlab.llm import spend
from eulerlab.paths import data_path

STATE = data_path("derived/ai_alerts.json")
WARN_AT = 0.8
"""The share of the month's budget that is worth a message (operator's yes, 2026-12-25)."""


def _load() -> dict[str, Any]:
    try:
        held = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def _save(state: dict[str, Any]) -> bool:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
    except OSError:
        return False
    return True


def tell(text: str) -> None:
    """One Telegram message. Tests replace this, so none reaches the operator's phone."""
    notify.send(text)


def no_credit_since() -> str:
    """When Anthropic first refused for lack of credit, or "" while it is answering."""
    return str(_load().get("no_credit_since") or "")


def no_credit(now: datetime | None = None) -> None:
    """A paid request was refused because the account is empty."""
    state = _load()
    if state.get("no_credit_since"):
        return
    state["no_credit_since"] = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    if _save(state):  # unsaved, it would be sent again on every request
        tell(
            "Claude has no API credit left, so the agents have no backup model. Groq still "
            "answers. Add credit: https://platform.claude.com/spending/billing"
        )


def paid_answer(now: datetime | None = None) -> None:
    """A paid model answered and its cost is recorded: credit is back, and is the month nearly spent?"""
    at = now or datetime.now(UTC)
    state = _load()
    if state.pop("no_credit_since", None):
        _save(state)
    month = spend.month_start(at).astimezone(spend.IST).strftime("%Y-%m")
    if state.get("budget_month") == month:
        return
    try:
        allowed = constitution.load().budget.monthly_ai_inr
        spent = spend.month_spend_inr(at)
    except (OSError, ValueError):
        return
    if spent < WARN_AT * allowed:
        return
    state["budget_month"] = month
    if _save(state):
        tell(
            f"AI spending this month is Rs {spent:,.0f} of Rs {allowed:,.0f}. The agents stop "
            "using paid models at the limit; your own questions do not."
        )
