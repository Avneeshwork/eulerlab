"""The marketing and content agent: one public draft a day, for you to edit and post (ADR-248).

    today's slot in the week plan, or your topic
      -> a story from the project's own records (`content_desk.stories`)
      -> the model writes it, code checks it, one more try with what was wrong
      -> no clean answer: the fixed template, which needs no model
      -> a draft in the inbox and on the Content screen

It has no way to post: it holds no account, and `agents/boundaries.py` keeps
every other route out of its reach. The check (`content_rules`) is code, so a
persuasive model cannot argue its way past it.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from eulerlab.agents import content_desk as desk
from eulerlab.agents import content_rules, knowledge_index
from eulerlab.agents.runtime import BudgetSpent, Context, Item, WorkerResult, untrusted
from eulerlab.filecache import stamp

SYSTEM = """You write for the public about how a small trading research project works.

Write one {name}. {shape}
Voice: {voice}
Reader: {audience}.

- Use only the facts in the story. Do not add a number, name, date, source or event that is not in it.
- Open with the most surprising or useful thing in the story, not with a greeting or a question to the reader.
- Explain any market or software word a beginner would not know, in a few words.
- Teach how something works. Never say what to buy, sell or hold, and never name a company or stock.
- Never state a return, profit, win rate or any performance figure, and never promise a result.
- Do not mention file names, ids, internal tools or private money.
- Do not write a disclaimer; one is added for you.
- Reply with the text only."""

SHAPES = {
    "post": "120 to 220 words in short paragraphs, plain text, no headings.",
    "thread": "5 to 8 posts with a blank line between posts, each under 250 characters, one idea each. Do not number them.",
    "article": "500 to 800 words in Markdown: a # title, then 3 to 5 ## sections.",
    "script": "130 to 190 words to be read aloud in about a minute. Put [Hook], [Point] and [Close] before the parts. The close is one sentence worth remembering.",
    "long": "900 to 1400 words to be read aloud in 6 to 9 minutes. Start with [Hook]. Then 5 to 8 chapters, each opened by its name in square brackets on its own line, such as [Why costs matter]. End with [Close] and one sentence worth remembering. Give each idea one plain example. If the story is short, write less; never pad.",
}


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid")

    closing: str
    mac_voice: str = ""
    voice: str
    audience: str
    words: list[str] = []
    videos: str = ""
    week: dict[str, dict[str, str]]

    @field_validator("week")
    @classmethod
    def _known(cls, week: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        for day, slot in week.items():
            if slot.get("form") not in desk.FORMS or slot.get("kind") not in desk.KINDS:
                msg = f"{day}: form is one of {desk.FORMS} and kind one of {desk.KINDS}"
                raise ValueError(msg)
        return week


@lru_cache(maxsize=1)
def _read_stories(promoted: tuple[str, ...], _stamps: tuple[object, ...]) -> list[desk.Story]:
    return desk.stories(promoted=list(promoted), stocks=content_rules.tickers(content_rules.MASTER))


def _all_stories() -> list[desk.Story]:
    """Every story, read again when a document is added or HISTORY changes (a third of a second)."""
    from eulerlab.validation import verdicts

    watched = [desk.HISTORY, content_rules.MASTER, *(Path(f) for f, _ in desk.FOLDERS.values())]
    stamps = tuple(stamp(p) for p in watched)
    return list(_read_stories(tuple(verdicts.promoted()), (Path.cwd(), *stamps)))


def _found(topic: str, held: list[desk.Story]) -> list[desk.Story]:
    """Stories about `topic`, best first."""
    entries = [knowledge_index.Entry(s.kind, s.key, s.title, s.facts(), 0.0) for s in held]
    by_key = {s.key: s for s in held}
    return [by_key[hit["path"]] for hit in knowledge_index.search(topic, entries, limit=5)]


RELATED = 3


def _wider(story: desk.Story, held: list[desk.Story]) -> desk.Story:
    """The story with the ones nearest to it as further chapters: one page is a minute, not ten."""
    others = [s for s in _found(story.title, held) if s.key != story.key][:RELATED]
    more = tuple((s.title, " ".join(text for _, text in s.points)) for s in others)
    safe = tuple(p for p in more if content_rules.allowed(f"{p[0]}: {p[1]}"))
    return replace(story, points=(*story.points, *safe))


def plan(options: dict[str, Any], day: date, root: Path | None = None) -> list[dict[str, str]]:
    """This week's five drafts: what each weekday is, and the story it would tell."""
    wanted = Options.model_validate(options)
    left = desk.ranked(_all_stories(), wanted.words, desk.used(root))
    out: list[dict[str, str]] = []
    for slot in desk.week_of(day, wanted.week):
        ahead = slot["day"] >= day.isoformat()
        story = next((s for s in left if s.kind == slot["kind"]), None) if ahead else None
        if story is not None:
            left.remove(story)
        out.append({**slot, "title": story.title if story else ""})
    return out


def _with_closing(text: str, form: str, closing: str) -> str:
    text = text.strip().replace(" — ", ", ").replace("—", ", ")
    if not closing:
        return text
    text = text if closing in text else f"{text}\n\n{closing}"
    if form != "thread":
        return text
    posts = content_rules.thread_posts(text)
    return "\n\n".join(f"{i}/{len(posts)} {p}" for i, p in enumerate(posts, start=1))


def _written(ctx: Context, story: desk.Story, form: str, options: Options) -> tuple[str, str]:
    """(the draft, who wrote it). The model's only when code finds nothing wrong with it."""
    from eulerlab.assistant import chat
    from eulerlab.film.store import FORMS
    from eulerlab.llm import client

    stocks = content_rules.tickers(content_rules.MASTER)
    # A video says it on every frame, in the banner, so its script does not (ADR-257).
    closing = "" if form in FORMS else options.closing
    facts = [story.facts(), closing]
    system = SYSTEM.format(
        name=desk.FORM_NAMES[form],
        shape=SHAPES[form],
        voice=options.voice,
        audience=options.audience,
    )
    if ctx.brief.strip():
        system += f"\n\nThe operator's brief for this week:\n{ctx.brief.strip()}"
    user = untrusted("story", story.facts())
    for attempt in (1, 2):
        if not ctx.can_ask():
            break
        try:
            text = _with_closing(ctx.ask(system, user), form, closing)
        except (BudgetSpent, chat.Refused, client.LLMUnavailable) as exc:
            ctx.notes.append(f"No model answered: {str(exc)[:160]}")
            break
        wrong = content_rules.problems(text, form, facts, stocks)
        if not wrong:
            return text, ctx.model or "model"
        ctx.notes.append(f"Try {attempt} sent back: {'; '.join(wrong)[:300]}")
        user = (
            f"{untrusted('story', story.facts())}\n\n{untrusted('your last draft', text)}\n\n"
            "The check refused that draft. Write it again without:\n- " + "\n- ".join(wrong)
        )
    return desk.template(story, form, closing), "template"


def _film(ctx: Context, draft_id: str, closing: str) -> WorkerResult:
    """The shot list of a script's video (ADR-257): one request, or the fixed directions."""
    from eulerlab.assistant import chat
    from eulerlab.film import plan as shots
    from eulerlab.film import render, store
    from eulerlab.llm import client

    try:
        draft = store.draft_of(draft_id, ctx.root)
        wrong = store.refused(draft)
    except KeyError as exc:
        return WorkerResult(f"Refused: {exc.args[0]}", status="refused")
    if wrong:
        return WorkerResult(f"Refused: {wrong}", status="refused")
    ctx.step(f"Choosing the scenes for {draft['title']}")

    def ask(system: str, user: str) -> str:
        try:
            return ctx.ask(system, untrusted("narration", user))
        except (BudgetSpent, chat.Refused, client.LLMUnavailable) as exc:
            ctx.notes.append(f"No model answered: {str(exc)[:160]}")
            raise shots.NoAnswer from exc

    stocks = content_rules.tickers(content_rules.MASTER)
    title = str(draft["title"]).removeprefix(f"{desk.FORM_NAMES[draft['form']]}: ")
    wide = store.FORMS[draft["form"]]
    before = store.load(draft_id, ctx.root)
    try:
        made = shots.build(
            draft_id,
            title,
            str(draft["text"]),
            stocks,
            ask=ask if ctx.can_ask() else None,
            say=ctx.notes.append,
            by=lambda: ctx.model or "model",
            wide=wide,
            style=before.style if before else "flat",
            leave_out=closing,
        )
    except ValueError as exc:
        return WorkerResult(f"Refused: {exc}", status="refused")
    store.save(made, ctx.root)
    ctx.step("Reading the lines in the Mac's voice, as a guide")
    try:
        render.speak(made, ctx.root)
    except (render.Failed, OSError) as exc:
        ctx.notes.append(f"No guide voice: {str(exc)[:160]}")
    how = "the fixed directions" if made.by == "rules" else made.by
    return WorkerResult(f"{len(made.shots)} shots ready for the video “{title}” ({how})")


def run(ctx: Context) -> WorkerResult:
    options = Options.model_validate(ctx.options)
    if film := str(ctx.args.get("film") or "").strip():
        return _film(ctx, film, options.closing)
    topic = str(ctx.args.get("topic") or "").strip()
    form = str(ctx.args.get("form") or "").strip()
    if form and form not in desk.FORMS:
        return WorkerResult(f"Refused: form is one of {', '.join(desk.FORMS)}", status="refused")
    today = ctx.now.date()
    slot = next(
        (s for s in desk.week_of(today, options.week) if s["day"] == today.isoformat()), None
    )
    ctx.step("Reading the project's own records for a story")
    held = _all_stories()
    if topic:
        choices = _found(topic, held)
    else:
        kind = slot["kind"] if slot else "explainer"
        left = desk.ranked(held, options.words, desk.used(ctx.root))
        choices = [s for s in left if s.kind == kind] or left
    if not choices:
        about = f"about {topic!r} " if topic else ""
        return WorkerResult(
            f"Nothing {about}in the project's records that may be told in public",
            status="refused" if topic else "skipped",
        )
    story = choices[0]
    form = form or (slot["form"] if slot else "post")
    if form == "long":
        story = _wider(story, held)
    ctx.step(f"Writing a {desk.FORM_NAMES[form]}: {story.title}")
    text, by = _written(ctx, story, form, options)
    draft = Item(
        kind="draft",
        title=f"{desk.FORM_NAMES[form]}: {story.title}"[:200],
        body=text,
        needs_approval=True,
        ref=story.key.split("#")[0],
        data={
            "form": form,
            "kind": story.kind,
            "story": story.key,
            "by": by,
            "facts": story.facts(),
        },
    )
    how = "from the fixed template, no model wrote a clean one" if by == "template" else f"by {by}"
    return WorkerResult(
        f"{desk.FORM_NAMES[form]} drafted on “{story.title}” ({how}). It waits for you.", [draft]
    )
