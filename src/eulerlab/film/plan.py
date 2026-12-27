"""The shot list: what is said, and what is on screen while it is said (ADR-257).

Code cuts the script into shots, so what is spoken is the draft's own words and
nothing else. A model may only pick each shot's scene, gesture, title and labels
from fixed lists, and every word it puts on screen passes the content agent's
check (`content_rules`). A direction that fails is replaced by the fixed one for
that shot, so there is always a film to make.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from eulerlab.agents import content_rules

Scene = Literal[
    "presenter",
    "chart",
    "bars",
    "coins",
    "dice",
    "scales",
    "board",
    "calendar",
    "search",
    "warning",
    "gears",
    "crowd",
    "nametag",
    "campus",
    "office",
    "farm",
    "agents",
    "stairs",
    "topics",
    "live",
    "schedule",
    "community",
    "subscribe",
]
Gesture = Literal["talk", "point", "think", "cheer", "shrug", "warn"]
Shape = Literal["rise", "fall", "calm", "wild", "gap", "spike"]

SCENES: dict[Scene, str] = {
    "presenter": "the host alone, close up",
    "chart": "a 3D candle chart of made-up prices; set shape",
    "bars": "two to four 3D columns to compare; labels name them, first is tallest",
    "coins": "a stack of coins that costs eat away, one label per cost",
    "dice": "rolling dice, for luck and chance",
    "scales": "a balance weighing two things; exactly two labels",
    "board": "a board with two to four short lines ticked off; labels are the lines",
    "calendar": "a calendar turning its pages, for time, dates and holidays",
    "search": "a magnifier over papers, for checking and evidence",
    "warning": "a warning sign, for traps and mistakes",
    "gears": "turning gears, for how something works or was built",
    "crowd": "several people, for buyers, sellers and the market",
}
OWN_SCENES: dict[Scene, str] = {
    "nametag": "the host says hello and his name slides in; one label, the name",
    "campus": "a college campus at sunset; a plane's trail turns into a price chart",
    "office": "a city office at night; two labels, one for each job or idea",
    "farm": "a farm in the morning; two labels, the name on the sign and a number that counts up",
    "agents": "small robots working round a trading screen, for AI agents",
    "stairs": "steps that rise from low to high; two labels, the bottom and the top",
    "topics": "two to four cards that flip in, one label for each subject",
    "live": "the host at his desk with code and a chart; one label, a book that gets crossed out",
    "schedule": "a calendar where every second day lights up",
    "community": "a hall that fills with people",
    "subscribe": "a Subscribe button and a bell, for the end",
}
"""Scenes only the `creator` style can draw. The other styles show a plain scene in their place."""
NEEDS: dict[Scene, tuple[int, int]] = {
    "bars": (2, 4),
    "scales": (2, 2),
    "board": (2, 4),
    "nametag": (1, 1),
    "office": (2, 2),
    "farm": (2, 2),
    "stairs": (2, 2),
    "topics": (2, 4),
    "live": (0, 1),
    "subscribe": (0, 1),
}
"""How few and how many labels a scene needs to make sense."""

SHOT_WORDS = 22
"""A shot is cut after about this many words: 9 seconds aloud."""
TITLE_CHARS = 44
LABEL_CHARS = 24


class Direction(BaseModel):
    """What is on screen in one shot."""

    model_config = ConfigDict(extra="forbid")

    scene: Scene = "presenter"
    gesture: Gesture = "talk"
    shape: Shape = "rise"
    title: str = Field(default="", max_length=TITLE_CHARS)
    labels: list[str] = Field(default_factory=list, max_length=4)


class Shot(Direction):
    say: str = Field(min_length=1)
    chapter: str = ""
    """The part of the script it belongs to. Shown in a long video only."""


MAX_SHOTS = 160
"""About 20 minutes."""


class NoAnswer(Exception):
    """No model can be asked any more: the shots left take the fixed directions."""


Style = Literal["flat", "stick", "professor", "3d", "creator"]
"""How a film is drawn: clean flat drawings, a stickman trader among painted
screens and city streets, a professor in a storybook lecture hall, 3D people and objects, or the 3D creator
in his studio."""


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    draft: str
    title: str
    script: str
    """The draft's text this was cut from; a later edit makes the plan stale."""
    by: str = "rules"
    style: Style = "flat"
    wide: bool = False
    """A long video, 1920 by 1080 with chapters. Otherwise a Short, 1080 by 1920."""
    captions: bool = True
    """Whether the spoken words are written along the bottom. Titles and labels stay either way."""
    shots: list[Shot] = Field(min_length=1, max_length=MAX_SHOTS)

    @field_validator("style", mode="before")
    @classmethod
    def _renamed(cls, style: object) -> object:
        return "professor" if style == "royal" else style


def split(script: str) -> list[tuple[str, str]]:
    """The spoken lines, each with its chapter: whole sentences, `[Hook]` marks out, about
    `SHOT_WORDS` words each."""
    out: list[tuple[str, str]] = []
    chapter = ""
    for part in re.split(r"(\[[^\]\n]{1,80}\])|\n\s*\n", script):
        if not part:
            continue
        if part.startswith("[") and part.endswith("]"):
            name = re.sub(r"^chapter(?: \d+)?\s*:\s*", "", part[1:-1].strip(), flags=re.IGNORECASE)
            chapter = "" if name.lower() in PARTS else name
            continue
        line = ""
        for sentence in content_rules.SENTENCE.split(part.strip()):
            words = sentence.split()
            if not words:
                continue
            if line and len(line.split()) + len(words) > SHOT_WORDS:
                out.append((chapter, line))
                line = ""
            line = f"{line} {' '.join(words)}".strip()
        if line:
            out.append((chapter, line))
    return out


PARTS = {"hook", "point", "close"}
"""Marks for the writer, not names of chapters."""


WORDS: list[tuple[Scene, Gesture, str]] = [
    (
        "warning",
        "warn",
        r"wrong|mistake|trap|careful|danger|fail\w*|broke\w*|not investment advice",
    ),
    ("coins", "point", r"costs?|fees?|charges?|tax\w*|brokerage|spread|slippage|money"),
    ("dice", "shrug", r"luck\w*|chance|random\w*|odds|probab\w*"),
    ("scales", "think", r"$^"),
    ("calendar", "point", r"days?|weeks?|months?|years?|dates?|holidays?|expir\w*|calendar"),
    ("search", "think", r"check\w*|test\w*|evidence|source|data|measur\w*|look\w*|found|research"),
    ("crowd", "talk", r"buyers?|sellers?|people|investors|traders|everyone"),
    ("gears", "point", r"systems?|rules?|works?|built|build|computers?|code|machine|process"),
    ("chart", "point", r"prices?|markets?|index|volatil\w*|moves?|trend\w*|chart|candles?|volume"),
]


def fixed(say: str, at: int = 0, last: bool = False) -> Direction:
    """A direction from the words alone: no model needed."""
    if at == 0 or last:
        return Direction(gesture="talk" if last else "point")
    for scene, gesture, pattern in WORDS:
        if re.search(rf"\b(?:{pattern})\b", say, re.IGNORECASE):
            low = say.lower()
            shape: Shape = "rise"
            for word, found in (
                ("fall", "fall"),
                ("gap", "gap"),
                ("volatil", "wild"),
                ("calm", "calm"),
                ("spike", "spike"),
            ):
                if word in low:
                    shape = found  # type: ignore[assignment]
            return Direction(scene=scene, gesture=gesture, shape=shape)
    return Direction()


def problems(shot: Direction, say: str, script: str, stocks: frozenset[str]) -> list[str]:
    """What is wrong with the words a shot puts on screen. They may claim no more than the script."""
    out: list[str] = []
    least, most = NEEDS.get(shot.scene, (0, 4))
    if not least <= len(shot.labels) <= most:
        out.append(f"{shot.scene} needs {least} to {most} labels")
    if any(not label.strip() or len(label) > LABEL_CHARS for label in shot.labels):
        out.append(f"a label is empty or over {LABEL_CHARS} characters")
    # Read alone and together: a label can finish a claim the title starts.
    shown = [shot.title, *shot.labels]
    for text in [*shown, " ".join(t for t in shown if t)]:
        if text.strip():
            found = content_rules.problems(text, "article", [script, say], stocks)
            out.extend(p for p in found if p not in out)
    return out


SYSTEM = """You direct a {kind} 3D animated explainer about how markets and trading research work.
The narration is fixed. For each numbered shot choose what is on screen.

Scenes:
{scenes}

Gestures of the host: {gestures}. Chart shapes: {shapes}.

- Pick the scene that shows what the line means. Do not use one scene for more than two shots in a row.
- Shot 1 and shot {last} are "presenter".
- title: at most {title} characters, a plain headline for the shot, or "".
- labels: at most 4, each at most {label} characters, only for scenes that use them.
- Use only words and numbers from the narration. No company or stock names, no return or profit figures, no advice.
- Answer with JSON only: {{"shots": [{{"n": 1, "scene": "...", "gesture": "...", "shape": "...", "title": "...", "labels": []}}]}}"""


BATCH = 25
"""Shots in one request. More, and a free model's answer is cut off before its end."""


def prompt(count: int, wide: bool, style: Style = "flat") -> str:
    scenes = SCENES | OWN_SCENES if style == "creator" else SCENES
    return SYSTEM.format(
        kind="long widescreen" if wide else "one-minute vertical",
        last=count,
        scenes="\n".join(f"- {name}: {what}" for name, what in scenes.items()),
        gestures=", ".join(get_args(Gesture)),
        shapes=", ".join(get_args(Shape)),
        title=TITLE_CHARS,
        label=LABEL_CHARS,
    )


def directions(answer: str) -> dict[int, dict[str, Any]]:
    """The model's directions by shot number. Raises ValueError when there is no JSON in it."""
    start, end = answer.find("{"), answer.rfind("}")
    if start < 0 or end < start:
        msg = "no JSON in the answer"
        raise ValueError(msg)
    rows = json.loads(answer[start : end + 1]).get("shots")
    if not isinstance(rows, list):
        msg = "no list of shots in the answer"
        raise ValueError(msg)
    return {int(r["n"]): r for r in rows if isinstance(r, dict) and str(r.get("n", "")).isdigit()}


def build(
    draft: str,
    title: str,
    script: str,
    stocks: frozenset[str],
    ask: Callable[[str, str], str] | None = None,
    say: Callable[[str], None] = lambda _: None,
    by: Callable[[], str] = lambda: "model",
    wide: bool = False,
    style: Style = "flat",
    leave_out: str = "",
) -> Plan:
    """The shot list for a script. `ask` is one model request, for up to `BATCH` shots; without
    it the fixed directions stand. `leave_out` is a sentence not to say: the disclaimer of an
    older script, since the banner on every frame says it."""
    lines = split(script.replace(leave_out, "") if leave_out else script)
    if not lines:
        msg = "the script has nothing to say"
        raise ValueError(msg)
    if len(lines) > MAX_SHOTS:
        msg = f"the script is too long for one video: {len(lines)} shots, over {MAX_SHOTS}"
        raise ValueError(msg)
    chosen: dict[int, dict[str, Any]] = {}
    for start in range(0, len(lines), BATCH) if ask is not None else ():
        assert ask is not None
        numbered = "\n".join(
            f"{i}. {line}" for i, (_, line) in enumerate(lines[start : start + BATCH], start + 1)
        )
        try:
            chosen |= directions(ask(prompt(len(lines), wide, style), numbered))
        except NoAnswer:
            break
        except (ValueError, TypeError, AttributeError) as exc:
            say(f"The model's directions could not be read: {str(exc)[:120]}")
    shots: list[Shot] = []
    used = 0
    for i, (chapter, line) in enumerate(lines, start=1):
        direction = fixed(line, i - 1, last=i == len(lines))
        if i in chosen:
            row = {
                k: v for k, v in chosen[i].items() if k in Direction.model_fields and v is not None
            }
            try:
                wanted = Direction.model_validate(row)
                wrong = problems(wanted, line, script, stocks)
            except ValidationError as exc:
                wrong = [f"{e['loc'][0]}: {e['msg']}" for e in exc.errors()]
            if wrong:
                say(f"Shot {i} uses the fixed direction: {'; '.join(wrong)[:200]}")
            else:
                direction, used = wanted, used + 1
        shots.append(Shot(say=line, chapter=chapter, **direction.model_dump()))
    return Plan(
        draft=draft,
        title=title,
        script=script,
        by=by() if used else "rules",
        wide=wide,
        style=style,
        shots=shots,
    )
