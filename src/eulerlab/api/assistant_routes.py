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

import json
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.agents import talk
from eulerlab.agents.spec import home
from eulerlab.assistant import chat, corrections, ear, everyday, hindi, mac_voice, spoken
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
    aloud: bool = False
    """The answer will be read aloud, so it is worded as speech (ADR-285)."""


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


@router.post("/hear")
async def assistant_hear(request: Request) -> dict[str, Any]:
    """The words in a recording (`assistant/ear.py`). `off`: use the browser's own ear."""
    if int(request.headers.get("content-length") or 0) > ear.MOST_BYTES:
        return {"ok": False, "error": "That was too long to write down.", "off": False}
    kind = request.headers.get("content-type", "")
    try:
        words = await run_in_threadpool(ear.hear, await request.body(), kind)
    except ear.Unheard as exc:
        return {"ok": False, "error": str(exc), "off": exc.off}
    return {"ok": True, "words": words}


class SayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=mac_voice.MOST)


@router.post("/say")
def assistant_say(request: SayRequest) -> Response:
    """One piece of an answer as sound. Empty (204) where only the browser can read it."""
    sound = mac_voice.read(request.text)
    return Response(sound, media_type="audio/wav") if sound else Response(status_code=204)


@router.post("/chat")
def assistant_chat(request: ChatRequest) -> dict[str, Any]:
    reply = answered(request)
    _remember(request, reply)
    return reply


ASKED = "panel_talk.jsonl"
"""Beside the desks' `talk.jsonl`, on this computer only: what the panel was asked and said.

On 2026-12-25 the operator said the answers were not good enough, and an answer given
without a model had left no trace to read (ADR-270)."""


def _remember(request: ChatRequest, reply: dict[str, Any]) -> None:
    row = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "page": request.page,
        "question": request.messages[-1].content,
        "answer": reply.get("text") or reply.get("error") or "",
        "by": "our data" if reply.get("ours") else reply.get("model") or "nobody",
        "why": reply.get("why") or "",
        "looked": [used["arguments"] for used in reply.get("used") or []],
    }
    path = home() / ASKED
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:  # a full disk must not cost them the answer
        return


class Wrong(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=2_000)
    answer: str = Field(default="", max_length=20_000)
    right: str = Field(min_length=1, max_length=1_000)
    """What it should have said, in the operator's words."""
    desk: str = Field(default="", max_length=60)


@router.get("/corrections")
def corrections_held() -> dict[str, Any]:
    return {"ok": True, "corrections": [asdict(c) for c in reversed(corrections.load())]}


@router.post("/corrections")
def correct(request: Wrong) -> dict[str, Any]:
    """Mark an answer wrong. It is found again for a question like it, and tested (ADR-283)."""
    try:
        made = corrections.add(request.question, request.answer, request.right, desk=request.desk)
    except (ValueError, OSError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "id": made.id}


@router.post("/corrections/{which}/take-back")
def uncorrect(which: str) -> dict[str, Any]:
    if corrections.take_back(which):
        return {"ok": True}
    return {"ok": False, "error": "that correction is not held"}


def answered(request: ChatRequest) -> dict[str, Any]:
    """The panel's answer: our own data first, then a model with its lookups."""
    question = request.messages[-1].content
    turns = [turn.model_dump() for turn in request.messages]
    script = hindi.of_talk(turns)
    alone = not everyday.follows(turns)
    wrong = corrections.near(question)
    # An answer you corrected is not given again by the code that gave it (ADR-283).
    if alone and not wrong and (known := everyday.direct(question, script)):
        return _ours(spoken.human(known, question, script, aloud=request.aloud))
    told = corrections.teller(question)

    def taught(chosen: client.Provider) -> str:
        how = spoken.rules(script, aloud=request.aloud)
        return "\n\n".join(part for part in (told(chosen), how) if part)

    def shown(ours: str) -> str:
        said = everyday.shown(ours, script)
        return spoken.human(said, question, script, aloud=True) if request.aloud else said

    held = (alone and everyday.held(question)) or talk.own(request.desk, question)
    try:
        if request.provider or request.model:
            chosen = chat.selected_provider(name=request.provider, model=request.model)
            system = chat.instructions_for(chosen, held, request.page, request.facts)
            system = "\n\n".join(part for part in (system, taught(chosen)) if part)
            answer = chat.ask(turns, chosen=chosen, system=system, tool_names=chat.PANEL_TOOLS)
        else:
            answer = chat.ask_any(
                turns,
                page=request.page,
                facts=request.facts,
                held=held,
                corrected=taught,
                quick=request.aloud,
            )
    except (chat.Refused, LLMUnavailable) as exc:
        if held:
            return _ours(shown(held), str(exc))
        return {"ok": False, "error": everyday.cannot(str(exc), script)}
    if everyday.blank(answer.text):
        why = "I looked and did not find it in our stored results"
        if held:
            return _ours(shown(held), why)
        return {"ok": False, "error": everyday.cannot(why, script)}
    return {
        "ok": True,
        "text": spoken.human(answer.text, question, script, aloud=request.aloud),
        "provider": answer.provider,
        "model": answer.model,
        "host": answer.host,
        "used": answer.used,
    }
