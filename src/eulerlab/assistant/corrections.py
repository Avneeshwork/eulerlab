"""What you told an agent it got wrong: remembered, found again, and tested from then on (ADR-283).

    an answer ─► "Wrong?" ─► add(question, answer, right)     data/agents/corrections.jsonl
    a new question like it ─► near() ─► block() in the instructions of whoever answers
    make ask-eval CORRECTIONS=1 ─► cases(): each is asked again and scored by code

A correction is matched by the words of its question, the way the records are searched
(`agents/knowledge_index.asked`), so one made in Hindi is found from English. It reaches the
panel and every desk. It is what you said on that day: the model is told to look a figure up
again and to say so when the two differ.

**It cannot carry an account to a company that keeps what it is sent.** One that is about an
account or a login (`private.about`) is left out of a request to such a model.

Append-only, like the lessons: taking one back adds a row, and nothing is edited.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eulerlab.agents import grounding, knowledge_index
from eulerlab.agents.spec import home
from eulerlab.assistant import private
from eulerlab.llm.client import Provider

FILE = "corrections.jsonl"
SHOWN = 3
"""Corrections one request may carry."""
ALIKE = 0.6
"""Share of a corrected question's words a new one must hold to be taken for the same."""

_ASKING_WORDS = """what which who when where why how is am are was were do does did has have had the a an of in on
    at to for from my me i we us it its this that show tell give explain about please any there be
    much many hai kya and or with"""
_ASKING = frozenset(_ASKING_WORDS.split())


@dataclass(frozen=True)
class Correction:
    id: str
    at: str
    question: str
    answer: str
    """What was said."""
    right: str
    """What it should have said, in your words."""
    desk: str = ""


def _path(root: Path | None) -> Path:
    return home(root) / FILE


def load(root: Path | None = None) -> list[Correction]:
    """Every correction still held, oldest first."""
    try:
        lines = _path(root).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    held: dict[str, Correction] = {}
    for line in lines:
        try:
            row = json.loads(line)
        except json.JSONDecodeError:  # a line cut short by a full disk
            continue
        if row.get("event") == "taken back":
            held.pop(str(row.get("id")), None)
        else:
            held[str(row["id"])] = Correction(**{k: str(row.get(k, "")) for k in FIELDS})
    return list(held.values())


FIELDS = tuple(Correction.__dataclass_fields__)


def _write(row: dict[str, Any], root: Path | None) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def add(
    question: str,
    answer: str,
    right: str,
    *,
    desk: str = "",
    root: Path | None = None,
    now: datetime | None = None,
) -> Correction:
    question, right = " ".join(question.split())[:2000], " ".join(right.split())[:1000]
    if not question or not right:
        msg = "say what the answer should have been"
        raise ValueError(msg)
    at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    key = hashlib.sha256(f"{question}|{right}".encode()).hexdigest()[:8]
    made = Correction(f"C-{key}", at, question, answer.strip()[:2000], right, desk)
    _write(asdict(made), root)
    return made


def take_back(which: str, root: Path | None = None) -> bool:
    if which not in {c.id for c in load(root)}:
        return False
    at = datetime.now(UTC).isoformat(timespec="seconds")
    _write({"event": "taken back", "id": which, "at": at}, root)
    return True


def _words(text: str) -> frozenset[str]:
    return frozenset(w for w in knowledge_index.asked(text) if w not in _ASKING)


def near(question: str, root: Path | None = None) -> list[Correction]:
    """The corrections of questions like this one, the most alike first, then the newest."""
    wanted = _words(question)
    found = []
    for age, held in enumerate(load(root)):
        words = _words(held.question)
        shared = len(words & wanted)
        # Years and names must agree: "return in 2023" is not "return in 2022".
        if {w for w in words ^ wanted if w.isdigit()}:
            continue
        if words and shared / len(words) >= ALIKE and shared / len(wanted) >= ALIKE / 2:
            found.append((shared / len(words | wanted), age, held))
    return [held for _, _, held in sorted(found, key=lambda f: f[:2], reverse=True)[:SHOWN]]


def block(found: Iterable[Correction], *, kept_by_host: bool = False) -> str:
    """The lines a model is given, or "". `kept_by_host`: the model's company keeps what it is sent."""
    lines = [
        f'- On {c.at[:10]} "{c.question[:300]}" was answered wrongly. They said: {c.right}'
        for c in found
        if not (kept_by_host and private.about(f"{c.question}\n{c.right}"))
    ]
    if not lines:
        return ""
    return (
        "The operator corrected earlier answers to questions like this one. Do not repeat the "
        "mistake. A figure in a correction was right on its date: look it up again, and say so if "
        "it has changed.\n" + "\n".join(lines)
    )


def teller(question: str, root: Path | None = None) -> Callable[[Provider], str]:
    """What each model is told about a question, by whether its company keeps what it is sent."""
    found = near(question, root)
    return lambda chosen: block(found, kept_by_host=chosen.no_accounts)


def cases(root: Path | None = None) -> list[dict[str, Any]]:
    """Each correction as a question for `ask_eval`. The figures and names in it must be in the
    answer. One with neither is marked for a person to read."""
    out = []
    for c in load(root):
        said = grounding.NUMBER.findall(c.right)
        quoted = re.findall(r'["“]([^"”]{2,60})["”]', c.right)
        named = re.findall(r"\b(?:H-\d{4}|ADR-\d{3}|[A-Z]{3,})\b", c.right)
        must = list(dict.fromkeys([*said, *quoted, *named]))
        case: dict[str, Any] = {"id": c.id, "desk": c.desk or "research", "ask": c.question}
        case["expect"] = [rf"(?<![\d.]){re.escape(w)}(?!\d)" for w in must]
        if not must:
            case["judge"] = "read"
        out.append(case)
    return out


def main() -> int:
    held = load()
    for c in held:
        print(
            f"{c.id}  {c.at[:10]}  {c.question}\n    said:   {c.answer[:160]}\n    right:  {c.right}"
        )
    print(f"{len(held)} correction(s). They are asked again by `make ask-eval CORRECTIONS=1`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
