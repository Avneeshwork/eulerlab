"""What is kept of a film: its shot list, your takes, and the finished videos (ADR-257).

    data/agents/content/films/<draft>/plan.json
    data/agents/content/films/<draft>/voice/<hash of the line>.wav
    data/agents/content/films/<draft>/spoken/<hash of voice and line>.wav
    ~/Movies/EulerLab-videos/<title>/<title>-v1.mp4     (the `videos` option)

`spoken` is the Mac's own voice, a guide for lines you have not recorded. Apple's
licence keeps it private, so a video with any of it ends in `-draft.mp4`.

A take is filed under the words it says, so editing one line of a script loses
only that line's take. A finished video is never overwritten.
"""

from __future__ import annotations

import hashlib
import math
import re
import wave
from array import array
from functools import lru_cache
from pathlib import Path
from typing import Any

from eulerlab.agents import content_desk
from eulerlab.agents.spec import all_effective, home
from eulerlab.film.plan import Plan, Shot

FPS = 30
RATE = 48_000
LEAD_S = 0.15
"""Silence before a take, so a cut never clips the first word."""
TAIL_S = 0.35
WORDS_A_SECOND = 2.5
"""How long a line without a take is on screen; the same pace `size()` shows for a script."""


def draft_of(draft: str, root: Path | None = None) -> dict[str, Any]:
    """The script this film is of. KeyError when there is none by that id."""
    found = next((d for d in content_desk.drafts(root) if d["id"] == draft), None)
    if found is None:
        raise KeyError(f"no draft {draft!r}")
    return found


FORMS = {"script": False, "long": True}
"""The drafts that become videos, and whether the picture is wide."""


def refused(draft: dict[str, Any]) -> str:
    """Why this draft may not become a film, or "". A film has no "approve anyway"."""
    if draft["form"] not in FORMS:
        return "only a video script can become a video"
    if draft["state"] == "dismissed":
        return "you rejected this script"
    if draft["problems"]:
        return f"the script {'; '.join(draft['problems'])}"
    return ""


def folder(draft: str, root: Path | None = None) -> Path:
    if not re.fullmatch(r"[\w\-]{1,80}", draft):
        raise KeyError(f"no draft {draft!r}")
    return home(root) / content_desk.AGENT / "films" / draft


def load(draft: str, root: Path | None = None) -> Plan | None:
    path = folder(draft, root) / "plan.json"
    return Plan.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def save(plan: Plan, root: Path | None = None) -> None:
    path = folder(plan.draft, root) / "plan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(plan.model_dump_json(indent=1), encoding="utf-8")
    part.replace(path)


def take(plan: Plan, shot: Shot, root: Path | None = None) -> Path:
    """Where the recording of this shot's line is, or would be."""
    name = hashlib.sha256(shot.say.encode()).hexdigest()[:12]
    return folder(plan.draft, root) / "voice" / f"{name}.wav"


def mac_voice(root: Path | None = None) -> str:
    """The macOS voice that reads lines you have not recorded; "" for none."""
    return str(all_effective(root)[content_desk.AGENT].spec.options.get("mac_voice") or "")


def spoken(plan: Plan, shot: Shot, voice: str, root: Path | None = None) -> Path:
    """Where the Mac's reading of this shot's line is, or would be."""
    name = hashlib.sha256(f"{voice}\n{shot.say}".encode()).hexdigest()[:12]
    return folder(plan.draft, root) / "spoken" / f"{name}.wav"


def heard(plan: Plan, shot: Shot, voice: str, root: Path | None = None) -> Path | None:
    """What is heard over a shot: your take, else the Mac's reading, else nothing."""
    either = (take(plan, shot, root), spoken(plan, shot, voice, root) if voice else None)
    return next((p for p in either if p is not None and p.exists()), None)


def guided(plan: Plan, root: Path | None = None) -> int:
    """How many lines are in the Mac's voice. Any at all, and the video is not for publishing."""
    voice = mac_voice(root)
    paths = [heard(plan, shot, voice, root) for shot in plan.shots]
    return sum(p is not None and p.parent.name == "spoken" for p in paths)


def seconds(path: Path) -> float:
    with wave.open(str(path)) as sound:
        return float(sound.getnframes() / sound.getframerate())


def samples(path: Path) -> array[int]:
    with wave.open(str(path)) as sound:
        return array("h", sound.readframes(sound.getnframes()))


def _mouth(samples: array[int]) -> list[float]:
    """How open the host's mouth is on each frame of the take, 0 to 1."""
    step = RATE // FPS
    loud = [
        math.sqrt(sum(x * x for x in samples[i : i + step : 8]) / (step / 8))
        for i in range(0, len(samples), step)
    ]
    top = sorted(loud)[int(len(loud) * 0.95)] if loud else 0.0
    return [round(min(x / top, 1.0) if top > 0 else 0.0, 2) for x in loud]


@lru_cache(maxsize=400)
def _heard(path: Path, _changed: int) -> tuple[float, ...]:
    """A take's mouth movement, worked out once: a long film has a hundred takes."""
    return tuple(_mouth(samples(path)))


def frames_of(shot: Shot, voice: float | None) -> int:
    if voice is not None:
        return math.ceil((LEAD_S + voice + TAIL_S) * FPS)
    return math.ceil(max(2.2, len(shot.say.split()) / WORDS_A_SECOND + 0.5) * FPS)


def reel(plan: Plan, root: Path | None = None) -> dict[str, Any]:
    """The film as the screen draws it: every shot with its length and mouth movement."""
    shots = []
    voice = mac_voice(root)
    for shot in plan.shots:
        path = heard(plan, shot, voice, root)
        changed = path.stat().st_mtime_ns if path else 0
        shots.append(
            {
                **shot.model_dump(),
                "frames": frames_of(shot, seconds(path) if path else None),
                "voiced": path is not None and path.parent.name == "voice",
                "take": f"{path.stem}-{changed}" if path else "",
                "mouth": list(_heard(path, changed)) if path else [],
            }
        )
    return {
        "fps": FPS,
        "lead": LEAD_S,
        "title": plan.title,
        "wide": plan.wide,
        "style": plan.style,
        "captions": plan.captions,
        "pictures": 2 if not plan.wide else 1,
        "shots": shots,
    }


def videos(root: Path | None = None) -> Path:
    """The folder finished videos go to, from the content agent's options."""
    options = all_effective(root)[content_desk.AGENT].spec.options
    return Path(str(options.get("videos") or "~/Movies/EulerLab-videos")).expanduser()


def slug(plan: Plan) -> str:
    words = re.findall(r"[a-z0-9]+", plan.title.lower())
    name = "-".join(words)[:60].strip("-") or "film"
    return f"{name}-long" if plan.wide else name


def _versions(plan: Plan, base: Path) -> list[tuple[int, Path]]:
    name = slug(plan)
    found = [
        (re.fullmatch(rf"{name}-v(\d+)(?:-[a-z0-9]+)?(?:-draft)?\.mp4", p.name), p)
        for p in (base / name).glob("*.mp4")
    ]
    return sorted((int(m[1]), p) for m, p in found if m)


def finished(plan: Plan, base: Path) -> list[Path]:
    """This film's videos, newest version last."""
    return [p for _, p in _versions(plan, base)]


def next_video(plan: Plan, base: Path, draft: bool = False) -> Path:
    last = max((n for n, _ in _versions(plan, base)), default=0)
    marks = ("" if plan.style == "flat" else f"-{plan.style}") + ("-draft" if draft else "")
    return base / slug(plan) / f"{slug(plan)}-v{last + 1}{marks}.mp4"
