"""The video of a content agent script: its shots, your takes, making it (ADR-257).

Everything stays on this computer. There is no route here that sends a video anywhere.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.accounts import carry
from eulerlab.agents import content_rules
from eulerlab.disk import free_gb
from eulerlab.film import plan as film_plan
from eulerlab.film import render, store

router = APIRouter()

MAX_SOUND = 20_000_000

_LOCK = threading.Lock()
_JOB: dict[str, Any] = {}
"""The film being made, or the last one: one at a time, since each fills the graphics chip."""
_STOP = threading.Event()


class ShotsEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shots: list[film_plan.Direction] = Field(min_length=1, max_length=film_plan.MAX_SHOTS)


class StyleEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    style: film_plan.Style | None = None
    captions: bool | None = None


def _held(draft: str) -> film_plan.Plan:
    """The draft's plan, if it has one that still matches its script."""
    try:
        now = store.draft_of(draft)
        plan = store.load(draft)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    if plan is None:
        raise HTTPException(409, "plan the shots first")
    if wrong := store.refused(now):
        raise HTTPException(409, wrong)
    if plan.script != now["text"]:
        raise HTTPException(409, "the script has changed since; plan the shots again")
    return plan


def _shot(plan: film_plan.Plan, number: int) -> film_plan.Shot:
    if not 1 <= number <= len(plan.shots):
        raise HTTPException(404, f"no shot {number}")
    return plan.shots[number - 1]


@router.get("/api/agents/content/film/{draft}")
def film(draft: str) -> dict[str, Any]:
    try:
        now = store.draft_of(draft)
        plan = store.load(draft)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    made = store.finished(plan, store.videos()) if plan else []
    return {
        "ok": True,
        "refused": store.refused(now),
        "stale": plan is not None and plan.script != now["text"],
        "by": plan.by if plan else "",
        "reel": store.reel(plan) if plan else None,
        "job": dict(_JOB) if _JOB.get("draft") == draft else None,
        "busy": bool(_JOB.get("running")) and _JOB.get("draft") != draft,
        "videos": [
            {"name": p.name, "path": str(p), "mb": round(p.stat().st_size / 1e6, 1)} for p in made
        ],
        "free_gb": round(free_gb(store.videos()), 1),
    }


@router.post("/api/agents/content/film/{draft}/shots")
def film_shots(draft: str, request: ShotsEdit) -> dict[str, Any]:
    """Your choice of scenes. The words you put on screen are checked like the agent's."""
    plan = _held(draft)
    if len(request.shots) != len(plan.shots):
        raise HTTPException(409, "the shots have changed; open the film again")
    stocks = content_rules.tickers(content_rules.MASTER)
    changed: list[film_plan.Shot] = []
    for number, (old, new) in enumerate(zip(plan.shots, request.shots, strict=True), start=1):
        if wrong := film_plan.problems(new, old.say, plan.script, stocks):
            return {"ok": False, "error": f"Shot {number}: {'; '.join(wrong)}"}
        changed.append(film_plan.Shot(say=old.say, chapter=old.chapter, **new.model_dump()))
    store.save(plan.model_copy(update={"shots": changed}))
    return {"ok": True}


@router.post("/api/agents/content/film/{draft}/style")
def film_style(draft: str, request: StyleEdit) -> dict[str, Any]:
    """The style, and subtitles or none. The shots, the words and your takes stay as they are."""
    store.save(_held(draft).model_copy(update=request.model_dump(exclude_none=True)))
    return {"ok": True}


@router.post("/api/agents/content/film/{draft}/voice/{number}")
async def film_voice(draft: str, number: int, request: Request) -> dict[str, Any]:
    """Your take of one line, as the browser recorded it."""
    import anyio

    sound = bytearray()
    async for chunk in request.stream():
        sound += chunk
        if len(sound) > MAX_SOUND:
            raise HTTPException(413, "that recording is too long")

    def keep() -> dict[str, Any]:
        plan = _held(draft)
        try:
            render.record(plan, _shot(plan, number), bytes(sound))
        except (ValueError, OSError, render.Failed) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    return await anyio.to_thread.run_sync(keep)


@router.post("/api/agents/content/film/{draft}/voice/{number}/remove")
def film_voice_remove(draft: str, number: int) -> dict[str, Any]:
    plan = _held(draft)
    store.take(plan, _shot(plan, number)).unlink(missing_ok=True)
    return {"ok": True}


@router.get("/api/agents/content/film/{draft}/voice/{number}")
def film_voice_play(draft: str, number: int) -> FileResponse:
    plan = _held(draft)
    path = store.heard(plan, _shot(plan, number), store.mac_voice())
    if path is None:
        raise HTTPException(404, "nobody has said this line yet")
    return FileResponse(path, media_type="audio/wav")


@router.post("/api/agents/content/film/{draft}/make")
def film_make(draft: str, request: Request) -> dict[str, Any]:
    """Start making the video in the background; `film` reports how far it is."""
    plan = _held(draft)
    origin = request.headers.get("origin", "")
    with _LOCK:
        if _JOB.get("running"):
            return {"ok": False, "error": "a video is being made already"}
        _STOP.clear()
        _JOB.clear()
        _JOB.update(draft=draft, running=True, done=0, total=0, error="", path="", check=None)

    def told(done: int, total: int) -> None:
        _JOB.update(done=done, total=total)

    def work() -> None:
        try:
            path = render.render(
                plan,
                origin=origin,
                progress=told,
                stop=_STOP,
                checked=lambda report: _JOB.update(check=report.model_dump()),
            )
            _JOB.update(path=str(path))
        except render.Failed as exc:
            _JOB.update(error=str(exc))
        except Exception as exc:  # the screen must hear of it, whatever it was
            _JOB.update(error=f"{type(exc).__name__}: {str(exc)[:200]}")
        finally:
            _JOB.update(running=False)

    threading.Thread(target=carry(work), name="film", daemon=True).start()
    return {"ok": True}


@router.post("/api/agents/content/film/{draft}/stop")
def film_stop(draft: str) -> dict[str, Any]:
    if _JOB.get("draft") == draft:
        _STOP.set()
    return {"ok": True}


@router.get("/api/agents/content/film/{draft}/video/{name}")
def film_video(draft: str, name: str) -> FileResponse:
    """A finished video, to watch on the page. Only this film's own files."""
    try:
        plan = store.load(draft)
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0])) from exc
    found: Path | None = next(
        (p for p in (store.finished(plan, store.videos()) if plan else []) if p.name == name), None
    )
    if found is None:
        raise HTTPException(404, "no such video")
    return FileResponse(found, media_type="video/mp4")
