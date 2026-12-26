"""Talking with a desk: you ask, the agent answers from its own records (ADR-245).

    the office page ─► ask(desk, question)
        a plain question our data answers whole (`everyday.direct`): that, no model (ADR-260)
        records: what it is doing, its last runs, its tasks, its job, the rest of the office,
                 and what our own data says about the question (`everyday.held`)
        ─► the desk's own model (then the backup, ADR-242), under the shared rules
        ─► every figure checked against those records (`grounding.check`)
        ─► data/agents/talk.jsonl: your question and the answer, append-only

**A chat is words, not work.** The answer cannot start a run, change a task or a limit,
or reach an order: no tool is offered to the model. To make a desk do something you
leave it an instruction, which is a note (`controls.note`) its next request carries.

**The answer is to the question, or it says it is not one.** On an outage, a spent
allowance or a figure the records do not hold, a question about the desk's own work gets
the plain account written here by code, a question our data answers gets that, and any
other is told that it cannot be answered now and why. It used to get the plain account
whatever was asked. A desk that runs on fixed rules has no model for its work, so its
chats use the assistant's.

**It does not eat the desk's work.** Chats have their own allowance a day, so ten
questions in the morning do not leave the idea lab without a request at night. A paid
model stays inside the month's budget like every other request (ADR-171).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eulerlab.agents import controls, grounding, log, office, runtime
from eulerlab.agents.spec import CEO, all_effective, home
from eulerlab.assistant import chat, corrections, everyday, hindi
from eulerlab.filecache import FileMemo
from eulerlab.llm.client import Provider

FILE = "talk.jsonl"
MAX_QUESTION = 1000
TURNS_KEPT = 6
"""Earlier lines of this chat the model is given."""
# ASSUMPTION: A-225 — chosen by hand.
ASKS_A_DAY = 60
"""Questions a model may answer a day, all desks together. After that, plain accounts."""

SYSTEM = """You are {title} at a small quant research fund, sitting at your desk. The CEO has walked over and is talking to you.
Your job: {job}
Answer exactly what was asked, in the first sentence, in plain words, in at most 90 of them. Say "I" only for your own work: the books are the CEO's ("your books"), and FIIs, not you, buy and sell. Do not report on your work unless asked about it. No headings, no lists, no jargon, no file names unless asked.
Use your records below for your own work, and the tools for everything else; you may explain a common trading or finance term (a stop order, a dividend) from general knowledge, with no figures. When neither holds the answer, say what is missing and give the nearest figure held. Never guess a number.
This is a conversation: you cannot start work, change a limit or a task, or trade from it. If the CEO asks you to do something, say in one sentence how you would go about it, and that pressing "Give as instruction" puts it into your work."""

Asker = Callable[[str, str], str]


def _parse(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("desk") and row.get("text"):
            rows.append({k: str(v) for k, v in row.items()})
    return rows


_ROWS: FileMemo[list[dict[str, str]]] = FileMemo(_parse)


def rows(root: Path | None = None) -> list[dict[str, str]]:
    path = home(root) / FILE
    return _ROWS(path) if path.exists() else []


def history(desk: str, root: Path | None = None, limit: int = 40) -> list[dict[str, str]]:
    """The last lines said between you and one desk, oldest first."""
    return [r for r in rows(root) if r["desk"] == desk][-limit:]


def _say(root: Path, desk: str, by: str, text: str, how: str = "") -> dict[str, str]:
    at = datetime.now(UTC).isoformat(timespec="milliseconds")
    row = {
        "id": "t-" + hashlib.sha256(f"{desk}|{by}|{at}|{text}".encode()).hexdigest()[:12],
        "desk": desk,
        "at": at,
        "by": by,
        "text": text,
        "how": how,
    }
    path = root / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def _asked_today(root: Path, now: datetime) -> int:
    day = runtime.ist_day(now)
    return sum(
        1
        for r in rows(root)
        if r.get("how") == "model" and runtime.ist_day(datetime.fromisoformat(r["at"])) == day
    )


def _when(at: str) -> str:
    return f"{datetime.fromisoformat(at).astimezone(runtime.IST):%d %b %H:%M} IST"


def _last_runs(name: str, seen: dict[str, Any], root: Path) -> list[str]:
    """Today's runs, and the newest before them when today has fewer than three."""
    lines = [
        f"- {_when(r['started'])}, {r['state']}: {r['summary'] or 'no summary yet'}"
        for r in seen["runs"][:4]
    ]
    known = {r["run"] for r in seen["runs"]}
    older = [o for o in runtime.outputs(name, root, limit=8) if o.run_id not in known]
    lines += [f"- {_when(o.started)}, {o.status}: {o.summary}" for o in older][: 5 - len(lines)]
    return lines


def records(name: str, root: Path | None = None, *, brief: bool = False) -> str:
    """Everything the desk may answer from about itself, as plain lines. `brief`: who it is."""
    base = home(root)
    seen, whole = office.desk(name, base), office.view(base)
    now = datetime.now(runtime.IST)
    parts = [
        f"Now: {now:%A %d %B %Y, %H:%M} IST.",
        f"You are: {office_word(seen)}. {seen['line']}",
        f"Your schedule: {seen['schedule'] or 'on demand'}",
        f"Today: {seen['runs_today']} runs, {seen['requests']} of {seen['daily_requests']} model requests.",
        "You may never: " + "; ".join(seen["never"]) if seen["never"] else "",
        "Your runs, newest first:\n" + ("\n".join(_last_runs(name, seen, base)) or "- none"),
    ]
    if brief:
        return "\n\n".join(parts[:3])
    if seen["runs"]:
        steps = [s["text"] for s in seen["runs"][0]["steps"][-12:]]
        parts.append("Steps of your newest run today:\n" + "\n".join(f"- {s}" for s in steps))
        found = [f"- {i['title']}: {i['body'][:300]}" for i in seen["runs"][0]["items"][:6]]
        if found:
            parts.append("What that run handed on:\n" + "\n".join(found))
    waiting = [
        f"- {t['title']} ({t['status']}): {(t['last'] or t['summary'])[:220]}"
        for t in seen["tasks"][:10]
    ]
    parts.append("Tasks on your desk:\n" + ("\n".join(waiting) or "- none"))
    parts.append(
        "The rest of the office now:\n"
        + "\n".join(
            f"- {d['title']}: {office_word(d)}. {d['line'][:120]}"
            for room in whole["rooms"]
            for d in room["desks"]
            if d["name"] != name
        )
    )
    return "\n\n".join(p for p in parts if p)


WORDS = {
    "working": "at work",
    "paused": "paused by the CEO",
    "waiting": "waiting for the CEO",
    "problem": "in trouble: the last run did not finish",
    "late": "late: the scheduled time passed and nothing started",
    "done": "done for now",
    "idle": "not started today",
    "off": "off today",
}


def office_word(desk: dict[str, Any]) -> str:
    return WORDS.get(str(desk["state"]), str(desk["state"]))


SPOKEN = {
    "working": "I am working on this now",
    "paused": "I am holding my work",
    "waiting": "I am waiting for you",
    "problem": "My last run went wrong",
    "late": "I am late",
    "done": "I have finished for now",
    "idle": "I have not worked today",
    "off": "I am off today",
}


def _sentence(text: str, limit: int = 190) -> str:
    """One tidy sentence: cut at a word, one full stop, no "Refused:" from the code."""
    text = " ".join(text.replace("the agent refused: ", "").replace("Refused: ", "").split())
    if len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0] + "…"
    return text if text.endswith((".", "…", "!", "?")) else text + "."


def plain(name: str, root: Path | None = None) -> str:
    """The desk's own account of itself, written by code from its records."""
    base = home(root)
    seen = office.desk(name, base)
    line = str(seen["line"])
    start = SPOKEN.get(str(seen["state"]), "Here is where I stand")
    parts = [_sentence(f"{start}: {line[:1].lower()}{line[1:]}")]
    last = next(iter(runtime.outputs(name, base, limit=1)), None)
    if last is not None and last.summary and last.summary not in seen["line"]:
        parts.append(_sentence(f"My last run ended {_when(last.finished)}: {last.summary}"))
    stuck = [t for t in seen["tasks"] if t["status"] == "blocked"]
    if stuck:
        many = "One task is stuck" if len(stuck) == 1 else f"{len(stuck)} tasks are stuck, first"
        parts.append(_sentence(f"{many}: {stuck[0]['title']}. {stuck[0]['last']}"))
    if seen["state"] in ("late", "idle", "off", "done"):
        parts.append(_sentence(f"My hours: {seen['schedule'] or 'whenever you ask'}"))
    return " ".join(parts)


ABOUT_DESK = re.compile(
    r"\b(?:who are you|what do you do|(?:are|were|did|have|do) you (?:doing|working|do|find|"
    r"finish\w*|found|learn\w*|need|run|ok|okay|busy|stuck|free|done|start\w*|read|make|made)"
    r"|your (?:\w+ )?(?:work|job|runs?|tasks?|day|schedule|hours|findings?|results?|status)"
    r"|(?:anything|are you|you) (?:is )?stuck|is anything stuck|how are you|status)\b",
    re.IGNORECASE,
)


WHO = re.compile(r"\b(?:who are you|what do you do|what is your (?:job|work))\b", re.IGNORECASE)


def own(name: str, question: str, root: Path | None = None) -> str:
    """The desk's plain account when the question is about its own work, or a greeting."""
    asked = everyday.bare(hindi.english(question))
    agents = all_effective(home(root))
    if name not in agents or (asked and not ABOUT_DESK.search(asked)):
        return ""
    if WHO.search(asked):
        spec = agents[name].spec
        return f"I am the {spec.title}. {' '.join(spec.job.split())}"
    return plain(name, root)


def _look_up(
    name: str,
    provider: str,
    chat_id: str,
    system: str,
    turns: list[dict[str, str]],
    told: Callable[[Provider], str],
    aloud: bool = False,
) -> tuple[str, list[str]]:
    """The desk's answer, and what its lookups returned.

    A desk could only read its own records, so a question about anything else on a page
    was "not held" (ADR-267). It looks things up as the panel does now."""
    from eulerlab.llm import usage

    with usage.asking(name, chat_id, yours=True):
        try:
            said = chat.ask_any(
                turns,
                first=chat.selected_provider(name=provider),
                system=system,
                corrected=told,
                quick=aloud,
            )
        except chat.Refused as exc:
            backup = runtime.backup_for(provider) if exc.outage else ""
            if not backup:
                raise
            stand_in = chat.selected_provider(name=backup)
            said = chat.ask(
                turns,
                chosen=stand_in,
                system=f"{system}\n\n{told(stand_in)}",
                rounds=chat.PANEL_ROUNDS,
                tool_names=chat.PANEL_TOOLS,
            )
    return said.text, said.evidence


def ask(
    name: str,
    question: str,
    root: Path | None = None,
    *,
    asker: Asker | None = None,
    aloud: bool = False,
) -> dict[str, Any]:
    """Your question and the desk's answer, both saved. `asker` replaces the model (tests).
    `aloud`: it will be read out, so it is worded as speech (ADR-285)."""
    from eulerlab.assistant import spoken as speech

    base = home(root)
    agents = all_effective(base)
    if name not in agents:
        msg = f"no desk named {name!r}"
        raise controls.Refused(msg)
    question = question.strip()[:MAX_QUESTION]
    if not question:
        msg = "say something first"
        raise controls.Refused(msg)
    spec = agents[name].spec
    before = history(name, base, TURNS_KEPT)
    turns = [
        {"role": "user" if r["by"] == CEO else "assistant", "content": r["text"]}
        for r in [*before, {"by": CEO, "text": question}]
    ]
    script = hindi.of_talk(turns)
    mine = _say(base, name, CEO, question)
    mine_own = own(name, question, base)
    alone = not everyday.follows(turns)
    taught = corrections.near(question, base)
    # An answer you corrected is not given again by the code that gave it (ADR-283).
    known = everyday.direct(question, script) if alone and not mine_own and not taught else ""
    ours = known or mine_own or (everyday.held(question) if alone else "")
    answer, why, spoken = "", "" if known else _no_model(name, base), ""
    if not known and not why:
        # What the desk is doing now is long, and says nothing about a strategy or a stock.
        lately = [r["text"] for r in before[-4:] if r["by"] == CEO]
        about = any(ABOUT_DESK.search(everyday.bare(hindi.english(t))) for t in [*lately, question])
        held = records(name, base, brief=not about)
        if ours:
            held += f"\n\nWhat our data says about this question:\n{ours}"
        talk = "\n".join(f"{'CEO' if r['by'] == CEO else 'You'}: {r['text']}" for r in before)
        system = "\n\n".join(
            [
                SYSTEM.format(title=spec.title, job=spec.job.strip()),
                chat.LOOKING_UP,
                runtime.SHARED_RULES,
                everyday.now_line(),
                runtime.untrusted("your records", held),
            ]
        )
        found: list[str] = []
        try:
            if asker is not None:
                system = f"{system}\n\n{corrections.block(taught)}"
                said = asker(system, f"{talk}\nCEO: {question}").strip()
            else:
                provider = runtime.resolve_provider(runtime.routed_provider(spec))
                teller = corrections.teller(question, base)
                how_to_say = speech.rules(script, aloud=aloud)

                def told(chosen: Provider) -> str:
                    return "\n\n".join(p for p in (teller(chosen), how_to_say) if p)

                said, found = _look_up(name, provider, mine["id"], system, turns, told, aloud)
                said = said.strip()
        except Exception as exc:
            why = f"no model could answer: {str(exc)[:160]}"
        else:
            sources = [held, talk, corrections.block(taught), *found]
            loose = grounding.check(said, sources, question).unsupported
            if everyday.blank(said):
                why = "I looked and did not find it in our stored results" if said else ""
                why = why or "the model sent an empty answer"
            elif not loose:
                answer = said[:2000]
            else:
                why = "its answer used figures its records do not hold: " + ", ".join(loose[:5])
                # The figure is for the log. Saying it here would pass it on.
                spoken = "My answer used a figure my records do not hold, so I am not giving it"
    how = "model" if answer else "records"
    fallback = known or everyday.shown(ours, script) or everyday.cannot(spoken or why, script)
    final = answer or fallback
    if asker is None and (answer or ours):
        final = speech.human(final, question, script, aloud=aloud)
    reply = _say(base, name, name, final, how)
    # The log keeps that you talked and how it was answered; the words are in `FILE`.
    log.append("talk", name, {"question": mine["id"], "answer": reply["id"], "how": how}, root=base)
    return {"ok": True, "question": mine, "answer": reply, "why": why}


def _no_model(name: str, root: Path) -> str:
    """Why the desk's model may not be asked now, or ''."""
    from eulerlab.agents import guardian

    agent = all_effective(root)[name]
    if guardian.halted(root):
        return "the guardian has halted every agent"
    if controls.state(root).stopped:
        return "all staff are stopped"
    if not agent.enabled:
        return "this desk is switched off"
    if _asked_today(root, datetime.now(UTC)) >= ASKS_A_DAY:
        return f"today's {ASKS_A_DAY} chat answers are used up"
    return ""
