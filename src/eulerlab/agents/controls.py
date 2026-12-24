"""Stepping in: what the operator does to a desk while the office works (ADR-243).

    the office page or `make agents-stop`
        -> one line in data/agents/controls.jsonl (append-only, with your reason)
        -> the same line in the hash-chained agent log, kind "control"
        -> read by every run at its next step, whichever process it is in

    pause / resume       one desk stops after its current step, then carries on
    stop_all / start_all every desk, at once
    note / unsay         words for one desk, read before its next model request
    today / today_over   a tighter rule for one desk that ends at midnight IST
    drop                 a run stops because you took its task over

**A control is a file, not a message.** Agents run in the API's process, in a
launchd job and in a terminal, so a switch in memory would reach only some of them.

**It can only narrow.** A today-only rule may keep a desk off, or give it fewer
model requests than its definition; it is applied with `min` in `spec.all_effective`,
so a larger number changes nothing. Nothing here touches the gate, the mandate, an
order or a kill switch: open paper books keep their own loss limits, and real money
has its own switch on the Live & Risk page (`oms/killswitch.py`).

**Not the guardian's halt.** The guardian stops agents that misbehave and only
`make agents-resume` lifts that (ADR-152). Your stop is yours to lift, and lifting it
does not lift the guardian's.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import threading
from collections.abc import Iterator, Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, get_args

from eulerlab.agents import log
from eulerlab.agents.spec import CEO, home
from eulerlab.filecache import FileMemo

FILE = "controls.jsonl"
EVERYONE = "all"
MAX_TEXT = 1000

Action = Literal[
    "pause",
    "resume",
    "stop_all",
    "start_all",
    "note",
    "unsay",
    "heard",
    "today",
    "today_over",
    "drop",
]
ACTIONS: tuple[str, ...] = get_args(Action)


class Refused(ValueError):
    """The control does not fit, in words the page shows."""


@dataclass(frozen=True)
class Event:
    """One thing you did, or a desk reading what you wrote."""

    id: str
    at: str
    agent: str
    action: str
    by: str
    reason: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Note:
    """Words you left at a desk."""

    id: str
    text: str
    at: str
    run: str = ""
    """The run that read it, empty while it waits."""
    read_at: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "text": self.text,
            "at": self.at,
            "run": self.run,
            "read_at": self.read_at,
        }


@dataclass
class Desk:
    paused: Event | None = None
    today: Event | None = None
    notes: list[Note] = field(default_factory=list)
    dropped: set[str] = field(default_factory=set)


@dataclass
class State:
    """Every control in force at one moment."""

    stopped: Event | None = None
    desks: dict[str, Desk] = field(default_factory=dict)

    def desk(self, agent: str) -> Desk:
        return self.desks.setdefault(agent, Desk())


def _day(at: datetime) -> str:
    return (at.astimezone(UTC) + timedelta(hours=5, minutes=30)).date().isoformat()


def _parse(path: Path) -> list[Event]:
    if not path.exists():
        return []
    out: list[Event] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            out.append(
                Event(
                    **{k: row[k] for k in ("id", "at", "agent", "action", "by", "reason", "data")}
                )
            )
        except (ValueError, KeyError, TypeError):
            continue  # a line cut short by a crash; the ones around it still count
    return out


_READ = FileMemo(_parse, size=16)


def events(root: Path | None = None) -> list[Event]:
    """Every control, oldest first."""
    return list(_READ(home(root) / FILE))


def state(root: Path | None = None, at: datetime | None = None) -> State:
    """The controls in force now, or as they stood at `at` (the replay)."""
    moment = at or datetime.now(UTC)
    day = _day(moment)
    out = State()
    for e in events(root):
        if at is not None and datetime.fromisoformat(e.at) > at:
            break
        if e.action == "stop_all":
            out.stopped = e
        elif e.action == "start_all":
            out.stopped = None
        elif e.action == "pause":
            out.desk(e.agent).paused = e
        elif e.action == "resume":
            out.desk(e.agent).paused = None
        elif e.action == "note":
            out.desk(e.agent).notes.append(Note(e.id, str(e.data.get("text", "")), e.at))
        elif e.action == "unsay":
            desk = out.desk(e.agent)
            desk.notes = [n for n in desk.notes if n.run or n.id != e.data.get("note")]
        elif e.action == "heard":
            for n in out.desk(e.agent).notes:
                if n.id in (e.data.get("notes") or []):
                    n.run, n.read_at = str(e.data.get("run", "")), e.at
        elif e.action == "today":
            out.desk(e.agent).today = e if e.data.get("day") == day else None
        elif e.action == "today_over":
            out.desk(e.agent).today = None
        elif e.action == "drop":
            out.desk(e.agent).dropped.add(str(e.data.get("task", "")))
    return out


def record(
    action: Action,
    agent: str = EVERYONE,
    *,
    reason: str = "",
    data: dict[str, Any] | None = None,
    by: str = CEO,
    root: Path | None = None,
    now: datetime | None = None,
) -> Event:
    """Append one control. The page's checks are in `apply`; this only writes."""
    root = home(root)
    at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    payload = dict(data or {})
    body = json.dumps([at, agent, action, by, reason, payload], sort_keys=True, default=str)
    event = Event(
        id="c-" + hashlib.sha256(body.encode()).hexdigest()[:12],
        at=at,
        agent=agent,
        action=action,
        by=by,
        reason=" ".join(reason.split())[:300],
        data=payload,
    )
    root.mkdir(parents=True, exist_ok=True)
    with (root / FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event.__dict__, sort_keys=True, default=str) + "\n")
    log.append(
        "control",
        agent,
        {"control": event.id, "action": action, "by": by, "reason": event.reason, **payload},
        root=root,
        at=now,
    )
    return event


# --- what a run asks ---------------------------------------------------------------------


def _said(event: Event, words: str) -> str:
    return f"{words}: {event.reason}" if event.reason else words


def held(agent: str, root: Path | None = None) -> str:
    """Why this desk must stop at its next step, or ''."""
    now = state(root)
    if now.stopped is not None:
        return _said(now.stopped, "you stopped all staff")
    paused = now.desk(agent).paused
    return _said(paused, "you paused this desk") if paused is not None else ""


def dropped(agent: str, task: str, root: Path | None = None) -> bool:
    """Whether you took over the task this run is for."""
    return bool(task) and task in state(root).desk(agent).dropped


def barred(agent: str, root: Path | None = None) -> str:
    """Why this desk may not start a run now, or ''. The guardian's halt counts too."""
    from eulerlab.agents import guardian

    halted = guardian.halted(root)
    if halted:
        return f"every agent is halted by the guardian: {halted}"
    why = held(agent, root)
    if why:
        return why
    rule = state(root).desk(agent).today
    if rule is not None and rule.data.get("off"):
        return _said(rule, "you gave this desk the day off")
    return ""


def words_for_today(agent: str, root: Path | None = None) -> str:
    rule = state(root).desk(agent).today
    return str(rule.data.get("words", "")) if rule is not None else ""


def take_notes(agent: str, run: str, root: Path | None = None) -> list[Note]:
    """The notes this desk has not read. Reading them is recorded against the run."""
    waiting = [n for n in state(root).desk(agent).notes if not n.run]
    if waiting:
        record(
            "heard", agent, data={"notes": [n.id for n in waiting], "run": run}, by=agent, root=root
        )
    return waiting


_SLOT: ContextVar[threading.Semaphore | None] = ContextVar("agent_slot", default=None)


@contextlib.contextmanager
def in_turn(slot: threading.Semaphore) -> Iterator[None]:
    """Hold the page's one-run-at-a-time slot, so a paused run can lend it out."""
    with slot:
        token = _SLOT.set(slot)
        try:
            yield
        finally:
            _SLOT.reset(token)


@contextlib.contextmanager
def stepped_aside() -> Iterator[None]:
    """While a paused run waits, another desk may use the slot it holds."""
    slot = _SLOT.get()
    if slot is None:
        yield
        return
    slot.release()
    try:
        yield
    finally:
        slot.acquire()


# --- what the page may do ----------------------------------------------------------------


def _need(text: str, what: str) -> str:
    clean = text.strip()[:MAX_TEXT]
    if not clean:
        raise Refused(what)
    return clean


def pause(agent: str, reason: str, root: Path | None = None) -> Event:
    if state(root).desk(agent).paused is not None:
        raise Refused("this desk is already paused")
    return record("pause", agent, reason=reason, root=root)


def resume(agent: str, reason: str = "", root: Path | None = None) -> Event:
    if state(root).desk(agent).paused is None:
        raise Refused("this desk is not paused")
    return record("resume", agent, reason=reason, root=root)


def stop_all(reason: str, root: Path | None = None) -> Event:
    if state(root).stopped is not None:
        raise Refused("all staff are already stopped")
    return record(
        "stop_all",
        reason=_need(reason, "say why, so the log explains the gap in the day"),
        root=root,
    )


def start_all(reason: str = "", root: Path | None = None) -> Event:
    if state(root).stopped is None:
        raise Refused("all staff are not stopped")
    return record("start_all", reason=reason, root=root)


def note(agent: str, text: str, root: Path | None = None) -> Event:
    return record("note", agent, data={"text": _need(text, "the note is empty")}, root=root)


def unsay(agent: str, note_id: str, root: Path | None = None) -> Event:
    waiting = {n.id for n in state(root).desk(agent).notes if not n.run}
    if note_id not in waiting:
        raise Refused("that note was already read or taken back")
    return record("unsay", agent, data={"note": note_id}, root=root)


def today(
    agent: str,
    *,
    reason: str,
    ceiling: int,
    off: bool = False,
    daily_requests: int | None = None,
    words: str = "",
    root: Path | None = None,
    now: datetime | None = None,
) -> Event:
    """A rule for the rest of this IST day. `ceiling` is what the desk may use now."""
    if daily_requests is not None and daily_requests > ceiling:
        raise Refused(
            f"a rule for today can only tighten: this desk may use {ceiling} requests a day. "
            "A higher limit is a change to its definition file"
        )
    clean = words.strip()[:MAX_TEXT]
    if not off and daily_requests is None and not clean:
        raise Refused("choose a day off, fewer requests, or write the rule in words")
    moment = now or datetime.now(UTC)
    data: dict[str, Any] = {"day": _day(moment), "off": off, "words": clean}
    if daily_requests is not None:
        data["daily_requests"] = daily_requests
    return record("today", agent, reason=reason, data=data, root=root, now=moment)


def today_over(agent: str, root: Path | None = None) -> Event:
    if state(root).desk(agent).today is None:
        raise Refused("this desk has no rule for today")
    return record("today_over", agent, root=root)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="make agents-stop", description="Stop or start all staff."
    )
    parser.add_argument("action", choices=["stop", "start", "status"])
    parser.add_argument("--reason", default="")
    parsed = parser.parse_args(argv)
    try:
        if parsed.action == "stop":
            stop_all(parsed.reason)
            print("All staff stop after their current step. Start them again: make agents-start")
        elif parsed.action == "start":
            start_all(parsed.reason)
            print("All staff may work again. A run that ended while stopped carries on next time.")
    except Refused as exc:
        print(f"Refused: {exc}")
        return 2
    now = state()
    print(_said(now.stopped, "All staff are stopped") if now.stopped else "The office is open.")
    for name, desk in sorted(now.desks.items()):
        if desk.paused is not None:
            print("  " + _said(desk.paused, f"{name} is paused"))
        if desk.today is not None:
            print(f"  {name} has a rule for today: {json.dumps(desk.today.data)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
