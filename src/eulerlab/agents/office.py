"""The office: what every desk is doing, at this moment or at any moment of a past day (ADR-243).

    data/agents/<agent>/<run>/progress.jsonl, output.json   what each desk did, step by step
    data/agents/tasks.jsonl                                 work handed from desk to desk
    data/agents/controls.jsonl                              what you did
    data/agents/autopilot/gates.jsonl                       what the gate said
    data/derived/llm_usage.jsonl                            what it cost
        -> view(at)   every room, desk, hand-off and the day's cost, as of `at`
        -> desk(name, at)   one desk in full, for its panel

**It only reads, and everything it shows is a record.** A desk is lit because a run has
started and not finished. A folder crosses the room because a task event says so. Nothing
is drawn for show, so an empty office means nothing ran.

**Live and replay are the same function.** `at` cuts every record at that moment: a run
that finished later is still running, a task sent back later is not yet sent back. That is
what lets a test replay a day and compare each desk with its own log.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.agents import calendar as agent_calendar
from eulerlab.agents import controls, guardian, inbox, org, runtime, skills, tasks
from eulerlab.agents.spec import CEO, Effective, all_effective, home
from eulerlab.filecache import FileMemo, stamp
from eulerlab.llm import spend, usage

GATE = "gate"
STALE_AFTER_S = 15 * 60
"""A run with no output whose last step is older than this has stopped without finishing
(the process died, or the Mac slept). Longer than any single model request (10 minutes)."""
STEPS_SHOWN = 40
HANDOFFS_SHOWN = 60


def _read_output(path: Path) -> runtime.Output | None:
    try:
        return runtime.Output.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


_OUTPUT = FileMemo(_read_output, size=2048)
_STEPS = FileMemo(lambda path: runtime.progress(path.parent, 2000), size=512)


def _when(text: str) -> datetime:
    moment = datetime.fromisoformat(text)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(), tzinfo=runtime.IST).astimezone(UTC)
    return start, start + timedelta(days=1)


# --- runs --------------------------------------------------------------------------------


@dataclass
class Run:
    """One run as it stood at the moment asked about."""

    agent: str
    run_id: str
    started: datetime
    steps: list[dict[str, str]]
    state: str
    """working, held, stopped, or the finished run's own status."""
    output: runtime.Output | None = None
    """Only once it had finished."""

    @property
    def live(self) -> bool:
        return self.state in ("working", "held")


PULSE_LOST_S = 6 * runtime.PULSE_S


def alive(folder: Path, trail: list[dict[str, str]], now: datetime) -> str:
    """What a run with no output is doing now: working, held (you paused it) or stopped.

    Its pulse says so. A run from before the pulse existed is judged by its last step."""
    beat = stamp(folder / runtime.PULSE)
    if beat is not None and now.timestamp() - beat[0] / 1e9 > PULSE_LOST_S:
        return "stopped"
    if beat is not None:
        return "held" if _waiting(trail) else "working"
    return lasting(trail, now)


def _waiting(trail: list[dict[str, str]]) -> bool:
    return bool(trail) and trail[-1]["kind"] == "hold" and trail[-1]["text"].startswith("Waiting")


def lasting(trail: list[dict[str, str]], now: datetime) -> str:
    """The same, from the steps alone."""
    if not trail:
        return "working"
    quiet = (now - _when(trail[-1]["at"])).total_seconds()
    if _waiting(trail):
        return "held" if quiet < 60 * runtime.HOLD_MINUTES + STALE_AFTER_S else "stopped"
    return "working" if quiet < STALE_AFTER_S else "stopped"


def _started(run_id: str) -> datetime:
    return datetime.strptime(run_id[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def _run_at(agent: str, folder: Path, at: datetime, replay: bool) -> Run:
    trail = [s for s in _STEPS(folder / runtime.PROGRESS) if s["at"] and _when(s["at"]) <= at]
    output = _OUTPUT(folder / "output.json")
    state: str
    if output is not None and _when(output.finished) <= at:
        state = "stopped" if output.data.get("closed_by") == "doctor" else output.status
        return Run(agent, folder.name, _started(folder.name), trail, state, output)
    if output is not None and output.data.get("closed_by") != "doctor":
        state = "held" if _waiting(trail) else "working"  # it finished later, so it was going on
    else:
        state = lasting(trail, at) if replay else alive(folder, trail, at)
    return Run(agent, folder.name, _started(folder.name), trail, state)


def runs(agent: str, day: date, at: datetime, root: Path, *, replay: bool = False) -> list[Run]:
    """The day's runs up to `at`, oldest first, and one begun the day before if it still went on."""
    folder = root / agent
    if not folder.is_dir():
        return []
    start, end = _day_bounds(day)
    ids = sorted(p.name for p in folder.iterdir() if runtime.RUN_ID.fullmatch(p.name))
    today = [i for i in ids if start <= _started(i) < end and _started(i) <= at]
    found = [_run_at(agent, folder / i, at, replay) for i in today]
    before = [i for i in ids if _started(i) < start]
    if before:
        last = _run_at(agent, folder / before[-1], at, replay)
        if last.live:
            found.insert(0, last)
    return found


# --- hand-offs ---------------------------------------------------------------------------


@dataclass
class Handoff:
    """Work that moved from one place to another. `sender` or `to` may be you or the gate."""

    id: str
    at: str
    sender: str
    to: str
    what: str
    title: str
    task: str = ""
    run: str = ""
    note: str = ""

    def as_dict(self) -> dict[str, str]:
        row = dict(self.__dict__)
        row["from"] = row.pop("sender")
        return row


MOVES = {
    "finished": "handed in for checking",
    "sent_back": "sent back to be redone",
    "blocked": "stuck, passed to you",
    "passed_up": "passed up, finished",
    "reopened": "given back to be redone",
    "taken_over": "taken over by you",
    "handed_back": "handed back by you",
}


def _head_of(department: str, chart: org.Org) -> str:
    return next((d.head.name for d in chart.departments if d.id == department), "")


def _task_moves(
    known: dict[str, tasks.Task], chart: org.Org, start: datetime, at: datetime
) -> Iterable[Handoff]:
    for task in known.values():
        owner = task.owner
        for mark in task.history:
            event, by = str(mark.get("event", "")), str(mark.get("by", ""))
            if event == "created":
                owner = str(mark.get("owner") or task.owner)
            before, owner = owner, str(mark.get("owner") or owner)
            moment = str(mark.get("at") or "")
            if not moment or not start <= _when(moment) <= at:
                continue
            head = _head_of(task.department, chart)
            if event == "created" or (event == "assigned" and before != owner):
                ends = (by, owner, "given")
            elif event == "finished":
                ends = (owner, head, MOVES[event])
            elif event in ("blocked", "passed_up"):
                ends = (by if by != CEO else owner, CEO, MOVES[event])
            elif event == "taken_over":
                ends = (before, CEO, MOVES[event])
            elif event in MOVES:
                ends = (by, owner, MOVES[event])
            else:
                continue
            if not ends[0] or not ends[1] or ends[0] == ends[1]:
                continue
            yield Handoff(
                id=hashlib.sha256(f"{task.id}|{moment}|{event}".encode()).hexdigest()[:12],
                at=moment,
                sender=ends[0],
                to=ends[1],
                what=ends[2],
                title=task.title,
                task=task.id,
                run=str(mark.get("run_id") or ""),
                note=str(mark.get("note") or mark.get("summary") or "")[:400],
            )


def _gate_moves(root: Path, start: datetime, at: datetime) -> Iterable[Handoff]:
    path = root / "autopilot" / "gates.jsonl"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            moment = str(row["at"])
        except (ValueError, KeyError):
            continue
        if start <= _when(moment) <= at:
            card, verdict = str(row.get("hypothesis", "")), str(row.get("verdict", ""))
            yield Handoff(f"g-{card}-{moment}", moment, "autopilot", GATE, verdict, card)


def _run_moves(found: Iterable[Run]) -> Iterable[Handoff]:
    """Things a run left on your desk to decide."""
    for run in found:
        for item in run.output.items if run.output else []:
            if item.needs_approval and run.output:
                yield Handoff(
                    id=item.id,
                    at=run.output.finished,
                    sender=run.agent,
                    to=CEO,
                    what="asks you to decide",
                    title=item.title,
                    run=run.run_id,
                    note=item.body[:400],
                )


def _your_moves(root: Path, start: datetime, at: datetime) -> Iterable[Handoff]:
    for e in controls.events(root):
        if e.action == "note" and start <= _when(e.at) <= at:
            yield Handoff(e.id, e.at, CEO, e.agent, "your note", str(e.data.get("text", ""))[:200])


# --- what waits for you, and what it costs ------------------------------------------------


def _your_items(root: Path, everyone: dict[str, list[Run]], at: datetime | None) -> dict[str, int]:
    """Decisions waiting for you, by the desk that asks."""
    out: dict[str, int] = {}
    if at is None:
        for row in inbox.pending(root):
            out[str(row["agent"])] = out.get(str(row["agent"]), 0) + 1
        return out
    decided = inbox.decisions(root)
    for name, found in everyone.items():
        open_then = {
            inbox.matter(name, item)
            for run in found
            for item in (run.output.items if run.output else [])
            if item.needs_approval and (item.id not in decided or _when(decided[item.id].at) > at)
        }
        if open_then:
            out[name] = len(open_then)
    return out


_COST: dict[tuple[Any, ...], dict[str, dict[str, float]]] = {}


def cost(day: date, at: datetime | None) -> dict[str, dict[str, float]]:
    """Requests, tokens and rupees by agent on one IST day, up to `at`."""
    from eulerlab import constitution

    key = (str(usage.LOG), stamp(usage.LOG), day, at)
    if key in _COST:
        return _COST[key]
    start, end = _day_bounds(day)
    until = min(at or end, end)
    out: dict[str, dict[str, float]] = {}
    found = usage.rows(since=start)
    if found:
        budget, free = constitution.load().budget, spend.free_providers()
        for row in found:
            if _when(str(row["at"])) > until:
                continue
            mine = out.setdefault(
                str(row.get("agent") or "assistant"), {"requests": 0, "tokens": 0, "inr": 0.0}
            )
            mine["requests"] += 1
            mine["tokens"] += int(row.get("total") or 0)
            mine["inr"] += spend.cost_inr(row, budget, free)
    _COST.clear()
    _COST[key] = out
    return out


# --- the timetable -----------------------------------------------------------------------

_MAKEFILE = FileMemo(lambda path: path.read_text(encoding="utf-8"), size=2)


def timetable(day: date) -> dict[str, list[datetime]]:
    """When each agent's scheduled jobs start it on one IST day."""
    from eulerlab import jobs as job_table

    try:
        makefile = _MAKEFILE(Path("Makefile"))
    except OSError:
        return {}
    out: dict[str, list[datetime]] = {}
    for job in job_table.JOBS.values():
        if job.weekdays and day.isoweekday() not in job.weekdays:
            continue
        at = datetime(day.year, day.month, day.day, job.hour, job.minute, tzinfo=runtime.IST)
        for name in agent_calendar.agents_in_job(job.command, makefile):
            out.setdefault(name, []).append(at)
    return {name: sorted(times) for name, times in out.items()}


def _clock(at: datetime) -> str:
    return at.astimezone(runtime.IST).strftime("%H:%M")


# --- one desk ----------------------------------------------------------------------------


@dataclass
class Moment:
    """Everything read once for a view, so each desk is judged on the same records."""

    root: Path
    at: datetime
    replay: bool
    day: date
    agents: dict[str, Effective]
    chart: org.Org
    controls: controls.State
    known: dict[str, tasks.Task]
    runs: dict[str, list[Run]] = field(default_factory=dict)
    asks: dict[str, int] = field(default_factory=dict)
    spent: dict[str, dict[str, float]] = field(default_factory=dict)
    times: dict[str, list[datetime]] = field(default_factory=dict)
    skills: dict[str, dict[str, Any]] = field(default_factory=dict)
    """Each agent's newest skill score (ADR-283)."""

    @classmethod
    def read(cls, root: Path | None, at: datetime | None) -> Moment:
        base = home(root)
        moment = (at or datetime.now(UTC)).astimezone(UTC)
        day = moment.astimezone(runtime.IST).date()
        out = cls(
            root=base,
            at=moment,
            replay=at is not None,
            day=day,
            agents=all_effective(base),
            chart=org.load_org(),
            controls=controls.state(base, at),
            known=tasks.load(base, until=at),
        )
        out.runs = {
            name: runs(name, day, moment, base, replay=at is not None) for name in out.agents
        }
        out.asks = _your_items(base, out.runs, at)
        out.spent = cost(day, at)
        out.times = timetable(day)
        out.skills = skills.latest()
        return out

    def handoffs(self) -> list[Handoff]:
        start, _ = _day_bounds(self.day)
        found = [
            *_task_moves(self.known, self.chart, start, self.at),
            *_gate_moves(self.root, start, self.at),
            *_run_moves(run for mine in self.runs.values() for run in mine),
            *_your_moves(self.root, start, self.at),
        ]
        return sorted(found, key=lambda h: (_when(h.at), h.id))

    def stuck(self, name: str) -> list[tasks.Task]:
        return [t for t in self.known.values() if t.owner == name and t.status == "blocked"]


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _doing(run: Run) -> dict[str, str] | None:
    """The step it is on. A model's answer is part of a step, not a step of its own."""
    named = [s for s in run.steps if s.get("kind") == "step"]
    steps = named or run.steps
    return steps[-1] if steps else None


def _state(name: str, m: Moment) -> tuple[str, str]:
    """(state, the one line under the desk)."""
    agent, desk, mine = m.agents[name], m.controls.desk(name), m.runs.get(name, [])
    now = next((r for r in reversed(mine) if r.live), None)
    step = _doing(now) if now else None
    doing = step["text"] if step else "Starting"
    stop = m.controls.stopped or desk.paused
    if stop is not None:
        if now is not None and now.state == "working":
            return "working", f"Stops after this step: {doing}"
        words = "Stopped by you" if m.controls.stopped else "Paused by you"
        return "paused", f"{words}: {stop.reason}" if stop.reason else words
    if now is not None:
        return ("paused" if now.state == "held" else "working"), doing
    if not agent.enabled:
        return "off", "Switched off"
    if desk.today is not None and desk.today.data.get("off"):
        return "off", "Day off, given by you"
    last = mine[-1] if mine else None
    if last is not None and last.state in ("failed", "refused", "over_budget", "stopped"):
        said = last.output.summary if last.output and last.state != "stopped" else ""
        return "problem", said or "Stopped without finishing: the Mac slept or the app closed"
    asks, stuck = m.asks.get(name, 0), len(m.stuck(name))
    if asks or stuck:
        parts = [_count(asks, "decision for you", "decisions for you")] if asks else []
        parts += [_count(stuck, "stuck task", "stuck tasks")] if stuck else []
        return "waiting", ", ".join(parts)
    ahead = next((t for t in m.times.get(name, []) if t > m.at), None)
    if last is not None:
        ended = _clock(_when(last.output.finished)) if last.output else _clock(last.started)
        if last.state in ("skipped", "paused"):
            return "off", f"{ended}: {last.output.summary if last.output else ''}"
        return "done", f"Done at {ended}" + (f", next at {_clock(ahead)}" if ahead else "")
    missed = next((t for t in reversed(m.times.get(name, [])) if t <= m.at), None)
    if missed is not None and m.at - missed > agent_calendar.EARLY:
        return "late", f"Was due at {_clock(missed)} and has not started"
    if missed is not None or ahead is not None:
        return "idle", f"Starts at {_clock(missed or ahead or m.at)}"
    return "idle", (agent.spec.schedule[:1].upper() + agent.spec.schedule[1:]) or "Works when asked"


def _row(name: str, m: Moment) -> dict[str, Any]:
    agent, desk, mine = m.agents[name], m.controls.desk(name), m.runs.get(name, [])
    state, line = _state(name, m)
    now = next((r for r in reversed(mine) if r.live), None)
    spent = m.spent.get(name, {})
    since = ""
    if now is not None:
        step = _doing(now)
        since = step["at"] if step else now.started.isoformat(timespec="seconds")
    return {
        "name": name,
        "title": agent.spec.title,
        "state": state,
        "seated": now is not None,
        "line": " ".join(line.split())[:220],
        "since": since,
        "run": now.run_id if now else (mine[-1].run_id if mine else ""),
        "runs_today": len(mine),
        "asks": m.asks.get(name, 0) + len(m.stuck(name)),
        "notes": sum(1 for n in desk.notes if not n.run),
        "paused": desk.paused is not None,
        "today": bool(desk.today),
        "requests": int(spent.get("requests", 0)),
        "inr": round(float(spent.get("inr", 0.0)), 2),
        "skill": m.skills.get(name),
        "tasks": sum(1 for t in m.known.values() if t.owner == name and t.status in tasks.ACTIVE),
    }


def _marks(m: Moment) -> list[str]:
    """Every moment of the day something changed: a step, a folder, or a control of yours."""
    start, _ = _day_bounds(m.day)
    steps = {
        s["at"]
        for mine in m.runs.values()
        for run in mine
        for s in run.steps
        if s["kind"] != "model" and _when(s["at"]) >= start
    }
    moved = {h.at for h in m.handoffs()}
    yours = {e.at for e in controls.events(m.root) if start <= _when(e.at) <= m.at}
    return sorted(steps | moved | yours, key=_when)[-2000:]


def view(root: Path | None = None, at: datetime | None = None) -> dict[str, Any]:
    """The whole office, now or as it stood at `at`."""
    m = Moment.read(root, at)
    desks = {name: _row(name, m) for name in m.agents}
    moves = m.handoffs()
    yours = [t for t in m.known.values() if t.owner == CEO and t.status in tasks.ACTIVE]
    # A replay steps through the whole day, so it is told what comes after `at` too.
    whole = Moment.read(root, _day_bounds(m.day)[1] - timedelta(seconds=1)) if m.replay else m
    due = [t for times in m.times.values() for t in times if t <= m.at]
    ran = sum(len(mine) for mine in m.runs.values())
    return {
        "ok": True,
        "at": m.at.isoformat(timespec="seconds"),
        "day": m.day.isoformat(),
        "replay": m.replay,
        "stopped": m.controls.stopped.reason or "stopped by you" if m.controls.stopped else "",
        "halted": "" if m.replay else guardian.halted(m.root),
        "rooms": [
            {
                "id": room.id,
                "title": room.title,
                "desks": [desks[name] for name in room.desks if name in desks],
                "open": list(room.open),
            }
            for room in m.chart.office
        ],
        "you": {
            "decisions": sum(m.asks.values()),
            "stuck": sum(1 for t in m.known.values() if t.status == "blocked"),
            "yours": [{"id": t.id, "title": t.title, "from": t.taken_from} for t in yours],
        },
        "gate": [h.as_dict() for h in moves if h.to == GATE],
        "handoffs": [h.as_dict() for h in moves[-HANDOFFS_SHOWN:]],
        "working": sum(1 for d in desks.values() if d["state"] == "working"),
        "requests": sum(d["requests"] for d in desks.values()),
        "inr": round(sum(float(d["inr"]) for d in desks.values()), 2),
        "runs": ran,
        "nothing_ran": not ran and bool(due),
        "marks": _marks(whole),
    }


def _task_row(task: tasks.Task) -> dict[str, Any]:
    return {
        "id": task.id,
        "title": task.title,
        "detail": task.detail,
        "status": task.status,
        "owner": task.owner,
        "created_by": task.created_by,
        "kind": task.kind,
        "due": task.due,
        "run": task.run_id,
        "summary": task.summary,
        "last": tasks.last_word(task),
        "taken_from": task.taken_from,
        "parent": task.parent,
    }


def _run_row(run: Run, traced: bool) -> dict[str, Any]:
    out = run.output
    return {
        "run": run.run_id,
        "started": run.started.isoformat(timespec="seconds"),
        "finished": out.finished if out else "",
        "state": run.state,
        "summary": out.summary if out else "",
        "steps": run.steps[-STEPS_SHOWN:],
        "requests": out.requests if out else 0,
        "model": out.model if out else "",
        "tokens": out.tokens if out else 0,
        "notes": [n.splitlines()[-1][:300] for n in out.notes if n.strip()][-8:] if out else [],
        "traces": list(out.traces) if out and traced else [],
        "items": [
            {
                "id": i.id,
                "kind": i.kind,
                "severity": i.severity,
                "title": i.title,
                "body": i.body[:3000],
                "ref": i.ref,
                "needs_approval": i.needs_approval,
            }
            for i in (out.items if out else [])
        ],
    }


def desk(name: str, root: Path | None = None, at: datetime | None = None) -> dict[str, Any]:
    """One desk in full: today's runs step by step, its tasks, its folders, and your controls."""
    m = Moment.read(root, at)
    if name not in m.agents:
        msg = f"no agent named {name!r}"
        raise KeyError(msg)
    agent, mine = m.agents[name], m.controls.desk(name)
    day = m.day.isoformat()
    owned = [
        t
        for t in m.known.values()
        if t.owner == name and (t.status in tasks.ACTIVE or t.updated[:10] == day)
    ]
    return {
        "ok": True,
        **_row(name, m),
        "job": agent.spec.job,
        "duties": list(agent.spec.duties),
        "never": list(agent.spec.never),
        "schedule": agent.spec.schedule,
        "uses_model": agent.spec.uses_model,
        "cli_only": bool(agent.spec.options.get("cli_only")),
        "enabled": agent.enabled,
        "daily_requests": agent.daily_requests,
        "reports_to": _head_of(agent.spec.reports_to, m.chart) or CEO,
        "paused_for": mine.paused.reason if mine.paused else "",
        "rule": {**mine.today.data, "reason": mine.today.reason} if mine.today else None,
        "said": [n.as_dict() for n in mine.notes[-10:]],
        "runs": [_run_row(r, traced=True) for r in reversed(m.runs.get(name, []))][:12],
        "tasks": [_task_row(t) for t in sorted(owned, key=lambda t: t.updated, reverse=True)][:30],
        "folders": [h.as_dict() for h in m.handoffs() if name in (h.sender, h.to)][-20:][::-1],
        "replay": m.replay,
    }


def fingerprint(root: Path | None = None) -> str:
    """Changes when anything `view` reads changes; cheap enough to ask every second."""
    base = home(root)
    files = [base / f for f in (tasks.FILE, controls.FILE, "decisions.jsonl", "settings.json")]
    files += [base / guardian.HALT_FILE, base / "autopilot" / "gates.jsonl", usage.LOG]
    for name in all_effective(base):
        newest = runtime.latest_run_dir(name, base)
        if newest is not None:
            files += [newest / runtime.PROGRESS, newest / "output.json"]
    parts = [str(f.parent.name) + str(stamp(f)) for f in files]
    # A desk becomes late, or a quiet run stops counting as working, with no file changing.
    parts.append(datetime.now(UTC).strftime("%Y%m%d%H%M"))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
