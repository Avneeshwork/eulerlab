"""Clear the tasks that got stuck: `make agents-tidy` prints the plan, `APPLY=1` does it (ADR-242).

By 15 December 2026, 38 of 148 tasks were blocked, most of them copies of two
problems that no model had been up to answer. A head cannot clear them: asking
for help needs the model that was missing. This does, by fixed rules:

    repeat     the same title, owner and author as a newer open task → cancelled
    old        raised by a check (the watchdog, the data agent, on-call) over
               `STALE_DAYS` ago → cancelled, with its subtasks. If the problem is
               still there, the next check raises it again.
    try again  blocked only because no model answered → put back to run
    yours      everything else is left alone and listed for you

A task you created is never cancelled. Nothing is deleted: each change is one
more event in `tasks.jsonl`, and a cancelled task can be reopened on the page.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from eulerlab.agents import doctor, tasks
from eulerlab.agents.spec import home

WHO = "tidy"
STALE_DAYS = 7
"""Days after which a problem a check raised is cancelled; the check raises it again if it is real."""
RAISED_AGAIN = frozenset({"watchdog", "data", "on-call"})
"""Who looks at the same thing every day, so a cancelled task is not a lost problem."""

OUTAGE = re.compile(
    r"No model could answer|free quota is used up|did not answer in \d+ seconds|"
    r"Could not reach|refused within the last half hour|did not answer usably|"
    r"no API credit left|no model has answered"
)
"""How a blocked task's note reads when a model, not the work, was the reason."""

Do = Literal["cancel", "retry", "keep"]


@dataclass(frozen=True)
class Step:
    task: str
    do: Do
    why: str


def _origin(task: tasks.Task, known: dict[str, tasks.Task]) -> tasks.Task:
    """The task this one was split from, all the way up."""
    seen: set[str] = set()
    while task.parent in known and task.id not in seen:
        seen.add(task.id)
        task = known[task.parent]
    return task


def _why_blocked(task: tasks.Task) -> str:
    """The note of the last block itself; a head's diagnosis may follow it."""
    return next(
        (str(e.get("note", "")) for e in reversed(task.history) if e.get("event") == "blocked"), ""
    )


def _fresh(known: dict[str, tasks.Task]) -> dict[tuple[str, str, str], str]:
    """The newest open task of each title, owner and author."""
    out: dict[tuple[str, str, str], str] = {}
    for t in sorted(known.values(), key=lambda t: t.created):
        if t.status in tasks.ACTIVE and not t.parent:
            out[(t.title, t.owner, t.created_by)] = t.id
    return out


def plan(root: Path | None = None, now: datetime | None = None) -> list[Step]:
    """What to do with each open task, parents before their subtasks. Changes nothing."""
    root = home(root)
    now = now or datetime.now(UTC)
    known = tasks.load(root)
    newest = _fresh(known)
    queued = {p.file for p in doctor.queued(root)}
    before = now - timedelta(days=STALE_DAYS)
    steps: dict[str, Step] = {}
    for t in sorted(known.values(), key=lambda t: (bool(t.parent), t.created)):
        if t.status not in tasks.ACTIVE or t.status in ("doing", "review"):
            continue
        top = _origin(t, known)
        above = steps.get(top.id)
        if t.parent and above is not None and above.do != "keep":
            # A retried parent is split afresh, which ends its old subtasks too.
            why = "its parent is cancelled" if above.do == "cancel" else "its parent starts afresh"
            steps[t.id] = Step(t.id, "cancel", why)
            continue
        if t.parent and top.status not in tasks.ACTIVE:
            steps[t.id] = Step(t.id, "cancel", f"its parent {top.id} is already {top.status}")
            continue
        yours = top.created_by == "ceo"
        latest = newest.get((t.title, t.owner, t.created_by))
        old = datetime.fromisoformat(t.created) < before
        if not yours and not t.parent and latest and latest != t.id:
            steps[t.id] = Step(t.id, "cancel", f"the same as {latest}")
        elif top.created_by in RAISED_AGAIN and old:
            steps[t.id] = Step(
                t.id, "cancel", f"over {STALE_DAYS} days old; raised again if it is still there"
            )
        elif t.created_by == "doctor" and t.args.get("file") not in queued:
            steps[t.id] = Step(t.id, "cancel", "its file has left the doctor's queue")
        elif t.status == "blocked" and OUTAGE.search(_why_blocked(t)):
            steps[t.id] = Step(t.id, "retry", "it was blocked only because no model answered")
        else:
            steps[t.id] = Step(t.id, "keep", tasks.last_word(t)[:160] or f"{t.status}, due {t.due}")
    return list(steps.values())


def apply(steps: Sequence[Step], root: Path | None = None, now: datetime | None = None) -> int:
    """Do the plan. Returns how many tasks changed; one that has since moved on is skipped."""
    root = home(root)
    changed = 0
    for step in steps:
        try:
            if step.do == "cancel":
                if tasks.load(root)[step.task].status == "cancelled":
                    continue  # its parent's restart already ended it
                tasks.record(step.task, "cancelled", WHO, {"note": step.why}, root=root, now=now)
            elif step.do == "retry":
                tasks.reopen(step.task, WHO, step.why, root=root, now=now)
            else:
                continue
        except (tasks.Refused, KeyError):
            continue
        changed += 1
    return changed


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="make agents-tidy", description="Clear stuck tasks.")
    parser.add_argument("--apply", action="store_true", help="do it; without this, only print")
    args = parser.parse_args(argv)
    steps = plan()
    known = tasks.load()
    heads = {"cancel": "Cancel", "retry": "Try again", "keep": "Left for you"}
    for do, head in heads.items():
        mine = [s for s in steps if s.do == do]
        print(f"{head}: {len(mine)}")
        for s in mine:
            print(f"  {s.task}  {known[s.task].title[:60]:<60}  {s.why}")
    if args.apply:
        print(f"\n{apply(steps)} task(s) changed.")
    else:
        print("\nNothing changed. `make agents-tidy APPLY=1` does this.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
