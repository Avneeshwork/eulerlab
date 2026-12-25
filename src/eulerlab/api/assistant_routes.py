"""The assistant's two routes: can it answer, and answer this.

Our own data goes first (ADR-260): a plain question it answers whole (`everyday.direct`)
gets that at once, with no model. For the rest, what `everyday.held`
or the desk's own records say goes to the model, and is the answer when no model can be
reached; `why` then says what went wrong.

The work is in `assistant/chat.py`. A refusal (no key, retention not confirmed,
quota used up) is an ordinary reply with `ok: false` and the reason, because
the panel shows the reason to the operator instead of a failed request.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.agents import talk
from eulerlab.assistant import chat, everyday
from eulerlab.llm import client
from eulerlab.llm.client import LLMUnavailable

router = APIRouter(prefix="/api/assistant")


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[Turn] = Field(min_length=1, max_length=40)
    provider: str = Field(default="", max_length=80)
    model: str = Field(default="", max_length=160)
    """A name from the status route's `choices`. Empty uses the default."""
    page: str = Field(default="", max_length=60)
    facts: str = Field(default="", max_length=2_000)
    """What is on the operator's screen, so a question about it needs no lookup."""
    desk: str = Field(default="", max_length=60)
    """The agent at this page's desk, for a question about its own work."""


@router.get("/status")
def assistant_status(provider: str = "", model: str = "") -> dict[str, Any]:
    return chat.status(provider, model)


@router.get("/models")
def assistant_models() -> dict[str, Any]:
    """Fetch the current free OpenRouter models with ZDR endpoints.

    None when `offered` in config/llm.yaml leaves OpenRouter out: the operator chose
    that, so it is an empty list and not an error (ADR-250)."""
    try:
        offered = client.load_config().offered
        if offered is not None and "openrouter-private" not in offered:
            return {"ok": True, "models": []}
        return {"ok": True, "models": chat.openrouter_zdr_models()}
    except (chat.Refused, LLMUnavailable) as exc:
        return {"ok": False, "models": [], "error": str(exc)}


def _ours(text: str, why: str = "") -> dict[str, Any]:
    """An answer from our own data: no model, host or tool to name."""
    return {
        "ok": True,
        "text": text,
        "provider": "",
        "model": "",
        "host": "",
        "used": [],
        "ours": True,
        "why": why,
    }


@router.post("/chat")
def assistant_chat(request: ChatRequest) -> dict[str, Any]:
    question = request.messages[-1].content
    if known := everyday.direct(question):
        return _ours(known)
    held = everyday.held(question) or talk.own(request.desk, question)
    sure = "" if everyday.near(held) else held
    try:
        turns = [turn.model_dump() for turn in request.messages]
        if request.provider or request.model:
            chosen = chat.selected_provider(name=request.provider, model=request.model)
            system = chat.instructions(sure, request.page, request.facts)
            answer = chat.ask(turns, chosen=chosen, system=system, tool_names=chat.PANEL_TOOLS)
        else:
            answer = chat.ask_any(turns, page=request.page, facts=request.facts, held=sure)
    except (chat.Refused, LLMUnavailable) as exc:
        if held:
            return _ours(held, str(exc))
        return {"ok": False, "error": everyday.cannot(str(exc))}
    if everyday.blank(answer.text):
        why = "I looked and did not find it in our stored results"
        return _ours(held, why) if held else {"ok": False, "error": everyday.cannot(why)}
    return {
        "ok": True,
        "text": answer.text,
        "provider": answer.provider,
        "model": answer.model,
        "host": answer.host,
        "used": answer.used,
    }
