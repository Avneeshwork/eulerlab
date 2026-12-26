"""The office page's routes: see every desk, and step in (ADR-243).

    GET  /api/agents/office            the whole office now, or as it stood at ?at=
    GET  /api/agents/office/stream     the same, sent again each time something changes
    GET  /api/agents/office/desk/{n}   one desk in full, for its panel
    POST /api/agents/office/ask        talk with a desk; it answers from its own records
    POST /api/agents/office/control    pause, resume, talk to, send back, take over, ...

Reading is `agents/office.py`, stepping in is `agents/controls.py`; this file only checks
a request against both and starts the run a control asks for. Nothing here can place an
order, reach the gate or loosen a limit.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.accounts import carry
from eulerlab.agents import controls, lessons, office, runtime, talk, tasks, work
from eulerlab.agents.spec import Effective, all_effective, home
from eulerlab.api import agent_routes

router = APIRouter(prefix="/api/agents/office")

LOOK_S = 1.0
"""How often an open page's stream looks for a change. It reads file times only."""
BEAT_S = 15.0
"""A line at least this often, so the browser knows the stream is still up."""


def _at(text: str) -> datetime | None:
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise HTTPException(400, f"at must be an ISO time, not {text!r}") from exc
    return moment.replace(tzinfo=runtime.IST) if moment.tzinfo is None else moment


@router.get("")
def office_view(at: str = "") -> dict[str, Any]:
    return office.view(at=_at(at))


@router.get("/desk/{name}")
def office_desk(name: str, at: str = "") -> dict[str, Any]:
    try:
        seen = office.desk(name, at=_at(at))
    except KeyError as exc:
        return {"ok": False, "error": str(exc.args[0])}
    return {**seen, "talk": [] if at else talk.history(name)}


async def _views() -> AsyncIterator[str]:
    # Whoever opened the page keeps their own workspace's office (ADR-168).
    look, view = carry(office.fingerprint), carry(office.view)
    seen, spoke = "", 0.0
    while True:
        now = await asyncio.to_thread(look)
        if now != seen:
            seen, spoke = now, time.monotonic()
            body = json.dumps(await asyncio.to_thread(view), separators=(",", ":"))
            yield f"event: office\ndata: {body}\n\n"
        elif time.monotonic() - spoke >= BEAT_S:
            spoke = time.monotonic()
            yield ": still here\n\n"
        await asyncio.sleep(LOOK_S)


@router.get("/stream")
async def office_stream() -> StreamingResponse:
    return StreamingResponse(
        _views(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


class Control(BaseModel):
    """One thing you do. `desk` names the agent; the last three fields are for a rule for today."""

    model_config = ConfigDict(extra="forbid")

    action: Literal[
        "pause",
        "resume",
        "stop_all",
        "start_all",
        "note",
        "unsay",
        "today",
        "today_over",
        "send_back",
        "take_over",
        "hand_back",
        "finish",
    ]
    desk: str = Field(default="", max_length=32)
    reason: str = Field(default="", max_length=controls.MAX_TEXT)
    """Your reason, or the words of a note. A note to the desk `all` goes to everyone
    who can read one."""
    task: str = Field(default="", max_length=40)
    run: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=40)
    """A note's id, to take it back before it is read."""
    start: bool = False
    """Start the desk now with this note, instead of leaving it for the next run."""
    lesson: bool = False
    """Keep the reason as a lasting lesson, which every later run of this desk reads."""
    off: bool = False
    daily_requests: int | None = Field(default=None, ge=0, le=1000)


STARTED = "It has started"
CARRIES_ON = "It carries on from where it stopped"


def _start(name: str, args: dict[str, Any], agents: dict[str, Effective]) -> str:
    """Start a desk from the page. Returns what happens next, in words."""
    if agents[name].spec.options.get("cli_only"):
        return f"It works from your terminal: make agent NAME={name}, or its next scheduled run"
    if agent_routes._background(name, lambda: runtime.run(name, args=args)):
        return STARTED
    return "It is already working and reads this at its next step"


def _carry_on(name: str, agents: dict[str, Effective]) -> str:
    """After a pause: a run that ended while it was held starts again where it stood."""
    now = datetime.now(runtime.IST)
    if any(run.live for run in office.runs(name, now.date(), now, home())):
        return CARRIES_ON
    last = runtime.last_paused(name)
    if last is None or controls.barred(name):
        return ""
    args = dict(last.data.get("args") or {})
    task = tasks.load().get(str(args.get("task") or ""))
    if task is not None:
        if task.owner != name or task.status != "assigned":
            return ""
        agent_routes._background(f"task:{task.id}", lambda: work.run_one(task.id, by="ceo"))
        return CARRIES_ON
    said = _start(name, args, agents)
    return CARRIES_ON if said == STARTED else said


def _send_back(request: Control, agents: dict[str, Effective]) -> str:
    """Reject a finished task, or a finished run that had no task, with the reason."""
    reason = request.reason.strip()
    if not reason:
        raise controls.Refused("say what is wrong, so the redo is different")
    if request.task:
        done = agent_routes.agents_task_act(
            request.task, agent_routes.TaskAction(action="send_back", note=reason[:300])
        )
        if not done["ok"]:
            raise controls.Refused(done["error"])
        owner, ref, said = str(done["task"]["owner"]), request.task, "The task is being redone"
    else:
        owner, ref = request.desk, request.run
        run = next((o for o in runtime.outputs(owner, limit=50) if o.run_id == ref), None)
        if run is None:
            raise controls.Refused("only a finished run can be sent back")
        agent_routes._tell_desk(
            owner, f"The CEO sent back your work '{run.summary[:200]}': {reason}. Do it again."
        )
        said = _start(owner, {}, agents)
    if request.lesson:
        lessons.add(reason, source="operator", ref=f"sent back {ref}", agents=(owner,))
        said += ". The reason is now a lasting lesson for this desk"
    return said


def _apply(request: Control) -> str:
    agents = all_effective()
    action, reason, desk = request.action, request.reason, request.desk
    if action == "stop_all":
        controls.stop_all(reason)
        return (
            "Every desk stops after its current step. Open paper books keep their own loss limits"
        )
    if action == "start_all":
        controls.start_all(reason)
        back = [name for name in agents if _carry_on(name, agents)]
        return "The office is open" + (f". Carrying on: {', '.join(back)}" if back else "")
    if action == "take_over":
        tasks.take_over(request.task, reason)
        return "The task is yours. The desk moves on to its next work"
    if action == "hand_back":
        owner = tasks.hand_back(request.task, reason).owner
        if reason.strip():
            agent_routes._tell_desk(owner, reason)
        return "The task is back with the desk"
    if action == "finish":
        tasks.finish_yours(request.task, reason)
        return "Closed, with your note as the result"
    if action == "send_back" and request.task:
        return _send_back(request, agents)
    if action == "note" and desk == controls.EVERYONE:
        told = [n for n, a in agents.items() if a.enabled and a.spec.uses_model]
        for name in told:
            controls.note(name, reason)
        return f"{len(told)} desks read this before their next question to the model"
    if desk not in agents:
        raise controls.Refused(f"no desk named {desk!r}")
    if action == "send_back":
        return _send_back(request, agents)
    if action == "pause":
        controls.pause(desk, reason)
        return "It stops after its current step"
    if action == "resume":
        controls.resume(desk, reason)
        return _carry_on(desk, agents) or "It may work again"
    if action == "today":
        ceiling = agents[desk].daily_requests
        words = reason if agents[desk].spec.uses_model else ""
        controls.today(
            desk,
            reason=reason,
            ceiling=ceiling,
            off=request.off,
            daily_requests=request.daily_requests,
            words=words,
        )
        return "In force until midnight"
    if action == "today_over":
        controls.today_over(desk)
        return "The rule for today has ended"
    if action == "unsay":
        controls.unsay(desk, request.note)
        return "The note is taken back"
    if not agents[desk].spec.uses_model:
        raise controls.Refused(
            f"{agents[desk].spec.title} runs on fixed rules and has no model to read a note. "
            "Give its head a task instead"
        )
    if request.start:
        barred = controls.barred(desk)
        if barred:
            raise controls.Refused(f"it cannot start: {barred}")
    controls.note(desk, reason)
    if request.start:
        return _start(desk, {}, agents)
    return "It reads this before its next question to the model"


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    desk: str = Field(max_length=32)
    text: str = Field(max_length=talk.MAX_QUESTION)
    aloud: bool = False


@router.post("/ask")
def office_ask(question: Question) -> dict[str, Any]:
    """Ask one desk something. It answers in words and starts nothing (ADR-245)."""
    try:
        return talk.ask(question.desk, question.text, aloud=question.aloud)
    except (controls.Refused, OSError) as exc:
        return {"ok": False, "error": str(exc)}


@router.post("/control")
def office_control(request: Control) -> dict[str, Any]:
    try:
        said = _apply(request)
    except (controls.Refused, tasks.Refused, OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "said": said, "at": datetime.now(UTC).isoformat(timespec="seconds")}
