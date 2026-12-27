"""What the content agent writes from, how it writes without a model, and what became of each draft.

**Stories** come only from this project's own documents: a metric page
(explainer), a mistake it recorded (lesson), a research note, a decision. Each
is cut into plain points and every sentence that `content_rules` would refuse is
dropped here, so neither a model nor the fixed template ever sees it. A story
that names a hypothesis the gate has promoted is not told at all: which rules
work is the one thing this project does not publish.

**The record of a draft** is the agent's output (what it wrote), the inbox's
decision (yours), and `drafts.jsonl` here (your edits, and that you posted it).
Nothing in this module can send anything anywhere.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from eulerlab.agents import content_rules, inbox
from eulerlab.agents.spec import home
from eulerlab.research import library

AGENT = "content"
EDITS = "drafts.jsonl"

Kind = Literal["explainer", "lesson", "research", "build", "strategy"]
KINDS: tuple[Kind, ...] = ("explainer", "lesson", "research", "build")
"""What the week plan may ask for. A `strategy` is told only when you name the topic."""
FORMS = ("post", "thread", "article", "script", "long")
FORM_NAMES = {
    "post": "LinkedIn post",
    "thread": "X thread",
    "article": "Article",
    "script": "Video script",
    "long": "Long video script",
}

HISTORY = Path("docs/HISTORY.md")
FOLDERS: dict[Kind, tuple[str, str]] = {
    "explainer": ("docs/METRICS", "*/*.md"),
    "research": ("docs/RESEARCH", "[0-9]*.md"),
    "build": ("docs/DECISIONS", "ADR-*.md"),
}
LABELS: dict[Kind, dict[str, str]] = {
    "explainer": {
        "In one line": "In one line",
        "How to read it": "How to read it",
        "What it does not tell you": "What it does not tell you",
        "Traps": "Where people go wrong",
    },
    "research": {"Findings": "What we found", "Decision": "What we did about it"},
    "build": {"Context": "The problem", "Choice": "What we chose", "Why": "Why"},
    "lesson": {},
    "strategy": {},
}
MIN_POINTS = 2
MAX_CHARS = 24_000
"""The longest edit kept: an article of about 2,000 words and its references."""
POINT_CHARS = 260


@dataclass(frozen=True)
class Story:
    key: str
    """The document it comes from, plus the heading for one of many in a file."""
    kind: Kind
    title: str
    points: tuple[tuple[str, str], ...]
    """(what this part is, one or more plain sentences)"""
    day: str = ""
    papers: tuple[str, ...] = ()
    """Ids in the paper library that this must credit: where a rule comes from."""

    def facts(self) -> str:
        return "\n".join([self.title, *(f"{label}: {text}" for label, text in self.points)])


def plain(text: str) -> str:
    """Markdown, tables, headings, references and code marks out; one line."""
    text = re.sub(r"(?m)^\s*(?:\||#{1,6} ).*$", "", text)
    text = re.sub(r"\s*\([^()]*\bbranch\b[^()]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(
        r"\s*\((?:see )?(?:(?:ADR|T|H|A|S)-\d|research \d|HISTORY|issue)[^()]*\)", "", text
    )
    text = re.sub(r"[*`]|(?<!\w)_|_(?!\w)", "", text)
    text = re.sub(r"\s*—\s*|\s+--\s+", ", ", text)
    return re.sub(r"\s+", " ", text).strip()


def told(text: str, stocks: frozenset[str]) -> str:
    """The sentences of `text` that may be published, joined."""
    kept: list[str] = []
    for sentence in content_rules.SENTENCE.split(plain(text)):
        if len(sentence) > 15 and content_rules.allowed(sentence, stocks):
            kept.append(sentence if sentence[-1] in ".!?" else f"{sentence}.")
    return " ".join(kept)


def _bold_sections(text: str) -> dict[str, str]:
    """`**Name.** body` and `**Name:** body` blocks, as metric pages and decisions are written."""
    marks = list(re.finditer(r"(?m)^\*\*([^*\n]+?)[.:]\*\*\s*", text))
    out: dict[str, str] = {}
    for at, mark in enumerate(marks):
        end = marks[at + 1].start() if at + 1 < len(marks) else len(text)
        out[mark.group(1)] = re.split(r"(?m)^## ", text[mark.end() : end])[0]
    return out


def _headed_sections(text: str) -> dict[str, str]:
    parts = re.split(r"(?m)^## +(.+)$", text)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def _points(label: str, body: str, stocks: frozenset[str]) -> list[tuple[str, str]]:
    """One point per bullet or numbered line, else the whole text as one."""
    lines = re.split(r"(?m)^\s*(?:[-*]|\d+\.)\s+", body)
    found = [told(line, stocks) for line in (lines[1:] if len(lines) > 1 else lines)]
    # Checked again as it will be read: joined sentences can say what neither said alone.
    return [
        (label, text)
        for text in found
        if text and not content_rules.problems(f"{label}: {text}", "article", stocks=stocks)
    ]


def _headline(text: str, stocks: frozenset[str]) -> str:
    title = re.sub(r"^(?:ADR-\d+|\d{3})\s*(?:—|-|:)\s*", "", text.lstrip("# ").strip())
    title = plain(title).rstrip(".")
    return title[:1].upper() + title[1:] if content_rules.allowed(title, stocks) else ""


def _document(path: Path, kind: Kind, base: Path, stocks: frozenset[str]) -> Story | None:
    text = path.read_text(encoding="utf-8", errors="replace")
    title = _headline(text.splitlines()[0] if text else "", stocks)
    sections = _headed_sections(text) if kind == "research" else _bold_sections(text)
    points = [
        point
        for name, label in LABELS[kind].items()
        for point in _points(label, sections.get(name, ""), stocks)
    ]
    if not title or len(points) < MIN_POINTS:
        return None
    dated = re.search(r"\*\*Date:\*\* (\d{4}-\d\d-\d\d)", text)
    where = path.relative_to(base).as_posix()
    return Story(where, kind, title, tuple(points), dated.group(1) if dated else "")


def _lessons(base: Path, stocks: frozenset[str], secret: re.Pattern[str] | None) -> list[Story]:
    path = base / HISTORY
    if not path.exists():
        return []
    out: list[Story] = []
    for heading, body in _headed_sections(path.read_text(encoding="utf-8")).items():
        found = re.match(r"(\d{4}-\d\d-\d\d)\s*—\s*(.+)", heading)
        title = _headline(found.group(2), stocks) if found else ""
        if found is None or not title or (secret and secret.search(heading + body)):
            continue
        halves = re.split(r"\bTrue\b(?:, [^:.]*)?[:.]\s*", body, maxsplit=1)
        if len(halves) < 2:
            continue
        believed = re.sub(r"^\s*Believed[^:]*:\s*", "", halves[0])
        points = [
            *_points("What we believed", believed, stocks),
            *_points("What was true", halves[1], stocks),
        ]
        if len(points) >= MIN_POINTS:
            out.append(
                Story(f"{HISTORY.as_posix()}#{heading}", "lesson", title, tuple(points), found[1])
            )
    return out


def stories(
    base: Path = Path(), *, promoted: list[str] | None = None, stocks: frozenset[str] = frozenset()
) -> list[Story]:
    """Every story that may be told, newest first inside its kind."""
    secret = re.compile(rf"\b(?:{'|'.join(map(re.escape, promoted))})\b") if promoted else None
    found = _lessons(base, stocks, secret)
    for kind, (folder, pattern) in FOLDERS.items():
        for path in sorted((base / folder).glob(pattern)):
            if secret and secret.search(path.read_text(encoding="utf-8", errors="replace")):
                continue
            story = _document(path, kind, base, stocks)
            if story is not None:
                found.append(story)
    return sorted(found, key=lambda s: (s.day, s.key), reverse=True)


CARDS = Path("hypotheses")
HELD_FOR = {"long": "our long-term strategy", "swing": "our swing strategy"}


def strategies(stocks: frozenset[str] = frozenset()) -> list[Story]:
    """The Ideas page's models as stories: how each picks stocks, how it was tested, its weak
    points. Told only when you ask for them by topic (operator, 2026-12-27: an article on the
    long-term strategy "which can be published publically"). No result and no verdict is here."""
    from eulerlab.research import idea_models

    out: list[Story] = []
    for model in idea_models.models():
        name = HELD_FOR[model.kind]
        origin = _origin(model.books)
        said = [
            ("What it is", f"{model.title} is {name}, the way it selects stocks. {model.what}"),
            *(
                [
                    (
                        "Where it comes from",
                        f"We did not invent the rule; we coded a published one for Indian stocks: {origin.authors}.",
                    )
                ]
                if origin
                else []
            ),
            *(("How it selects stocks", line) for line in model.how),
            *(("How the backtest was done", line) for line in _tested(model.books)),
            *(("Where it is weak", line) for line in model.weak),
        ]
        points = [(label, text) for label, line in said if (text := told(line, stocks))]
        out.append(
            Story(
                f"config/screener.yaml#{model.id}",
                "strategy",
                f"{model.title}, {name}",
                tuple(points),
                papers=(origin.id,) if origin else (),
            )
        )
    return out


def _origin(books: list[str]) -> library.Paper | None:
    """The published work a strategy's card was written from, when the library holds it."""
    for book in books:
        path = CARDS / f"{book}.yaml"
        if path.exists():
            card = yaml.safe_load(path.read_text(encoding="utf-8"))
            if found := library.load(str((card.get("source") or {}).get("paper") or "")):
                return found
    return None


def _worded(text: str) -> str:
    """A card's own shorthand as a reader would say it."""
    text = re.sub(r" *[(][^()]*[)]", "", text).replace("DP charge", "depository (DP) charge")
    text = text.replace("delivery charges from the cost router", "all delivery trading charges")
    return re.sub(
        r"\b(\d{4})-(\d\d)-(\d\d)\b",
        lambda d: f"{int(d[3])} {date(int(d[1]), int(d[2]), int(d[3])):%B %Y}",
        text,
    )


FILLS = [
    "The backtest decides at one day's close and trades at the next day's close.",
    "The backtest does not count slippage: the gap between that price and the one a real order gets.",
]
"""How every portfolio backtest here trades (`backtest.vector.APPROXIMATIONS`)."""


def _tested(books: list[str]) -> list[str]:
    """The period, the stocks and the charges of the test, from the strategy's own card."""
    for book in books:
        path = CARDS / f"{book}.yaml"
        if not path.exists():
            continue
        card = yaml.safe_load(path.read_text(encoding="utf-8"))
        test = (card.get("configurations") or [{}])[0]
        named = {
            "window": "The backtest covers",
            "universe": "The stocks it chose from:",
            "costs": "Costs taken off in the backtest:",
        }
        lines = [
            f"{start} {_worded(str(test[key]))}." for key, start in named.items() if test.get(key)
        ]
        if test.get("shape") == "portfolio_strategy":
            lines += FILLS
        if lines:
            return lines
    return []


def ranked(held: list[Story], words: list[str], told_already: set[str]) -> list[Story]:
    """Stories not told yet, the ones about the reader's subjects first, then the newest."""
    wanted = {w.lower() for w in words}

    def score(story: Story) -> int:
        title = set(re.findall(r"[a-z]+", story.title.lower()))
        body = set(re.findall(r"[a-z]+", story.facts().lower()))
        return 2 * len(wanted & title) + len(wanted & body)

    left = [s for s in held if s.key not in told_already]
    return sorted(left, key=lambda s: (score(s), s.day, s.key), reverse=True)


# --- writing without a model -----------------------------------------------------------


def _short(text: str, limit: int) -> str:
    """Whole sentences up to `limit`; the first cut at a word if even it is longer."""
    out = ""
    for sentence in content_rules.SENTENCE.split(text):
        if len(out) + len(sentence) + 1 > limit:
            break
        out = f"{out} {sentence}".strip()
    return out or text[: limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


OPENING: dict[Kind, str] = {
    "explainer": "{title}: what it tells you, and what it does not.",
    "lesson": "We got this wrong: {title}.",
    "research": "A question we had to answer: {title}",
    "build": "A choice from building a trading research lab: {title}.",
    "strategy": "How it works, and where it is weak: {title}.",
}


def template(story: Story, form: str, closing: str) -> str:
    """A plain draft from the points alone. Correct and dull: what you get with no model."""
    opening = OPENING[story.kind].format(title=story.title)
    points = list(story.points)
    if form == "thread":
        room = content_rules.LIMITS["thread"] - 8
        posts = [_short(opening, room), *(_short(f"{a}: {b}", room) for a, b in points[:6])]
        posts.append(_short(closing, room))
        return "\n\n".join(f"{i}/{len(posts)} {p}" for i, p in enumerate(posts, start=1))
    if form == "article":
        blocks: list[str] = [f"# {story.title}", opening]
        for label in dict.fromkeys(a for a, _ in points):
            blocks += [f"## {label}", *(b for a, b in points if a == label)]
        return "\n\n".join([*blocks, closing])
    end = [f"[Close] {closing}"] if closing else []
    if form == "script":
        lines = [f"[Hook] {opening}", *(f"[{a}] {_short(b, 180)}" for a, b in points[:4])]
        return "\n\n".join([*lines, *end])
    if form == "long":
        parts: list[str] = [f"[Hook] {opening}"]
        for label in dict.fromkeys(a for a, _ in points):
            parts += [f"[{label[:78]}]", *(b for a, b in points if a == label)]
        text = "\n\n".join(parts)
        room = content_rules.LIMITS["long"] - len(closing) - 20
        while len(text) > room:  # whole paragraphs off the end
            parts.pop()
            text = "\n\n".join(parts)
        return "\n\n".join([text, *end])
    bullets = [f"• {a}: {_short(b, POINT_CHARS)}" for a, b in points[:5]]
    return "\n\n".join([opening, *bullets, closing])


# --- what became of a draft ------------------------------------------------------------


def _edits(root: Path) -> dict[str, dict[str, Any]]:
    path = root / AGENT / EDITS
    out: dict[str, dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            out.setdefault(str(row["item"]), {}).update(row)
    return out


def drafts(root: Path | None = None, limit: int = 60) -> list[dict[str, Any]]:
    """Every draft, newest first, as it stands now: your edit if there is one, and its state."""
    from eulerlab.agents.runtime import outputs

    root = home(root)
    decided, edited = inbox.decisions(root), _edits(root)
    rows: list[dict[str, Any]] = []
    for output in outputs(AGENT, root, limit=limit):
        for item in output.items:
            if item.kind != "draft":
                continue
            edit = edited.get(item.id, {})
            decision = decided[item.id].decision if item.id in decided else ""
            state = "posted" if edit.get("posted") else (decision or "waiting")
            text = str(edit.get("text") or item.body)
            rows.append(
                {
                    "id": item.id,
                    "at": output.started,
                    "title": item.title,
                    "text": text,
                    "edited": bool(edit.get("text")),
                    "state": state,
                    "source": item.ref,
                    "form": str(item.data.get("form") or "post"),
                    "kind": str(item.data.get("kind") or ""),
                    "by": str(item.data.get("by") or ""),
                    "facts": str(item.data.get("facts") or ""),
                    "request": str(item.data.get("request") or ""),
                    "notes": [str(n) for n in item.data.get("notes") or []],
                    "style": str(item.data.get("style") or ""),
                    "problems": check(text, str(item.data.get("form") or "post")),
                }
            )
    return rows


def check(text: str, form: str) -> list[str]:
    return content_rules.problems(text, form, stocks=content_rules.tickers(content_rules.MASTER))


def used(root: Path | None = None) -> set[str]:
    """Stories already told or turned down, so the next draft is a new one."""
    from eulerlab.agents.runtime import outputs

    return {
        str(i.data.get("story"))
        for o in outputs(AGENT, home(root), limit=400)
        for i in o.items
        if i.kind == "draft"
    }


def save(
    item_id: str, *, text: str | None = None, posted: bool | None = None, root: Path | None = None
) -> dict[str, Any]:
    """Keep your edit of a draft, or that you posted it. Returns the draft as it now stands."""
    root = home(root)
    if not any(d["id"] == item_id for d in drafts(root)):
        msg = f"no draft {item_id!r}"
        raise KeyError(msg)
    row: dict[str, Any] = {"item": item_id, "at": datetime.now(UTC).isoformat(timespec="seconds")}
    if text is not None:
        row["text"] = text.strip()[:MAX_CHARS]
    if posted is not None:
        row["posted"] = posted
    path = root / AGENT / EDITS
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    return next(d for d in drafts(root) if d["id"] == item_id)


def week_of(day: date, week: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """The five slots of `day`'s week, from the agent's own options."""
    names = ("monday", "tuesday", "wednesday", "thursday", "friday")
    monday = day.toordinal() - day.weekday()
    return [
        {"day": date.fromordinal(monday + i).isoformat(), "weekday": name, **week[name]}
        for i, name in enumerate(names)
        if name in week
    ]
