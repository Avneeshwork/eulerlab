"""The operator's inbox: every agent item that waits for a decision.

An item marked `needs_approval` stays here until the operator approves or
dismisses it. The decision is appended to `data/agents/decisions.jsonl` and
to the agent log; the item itself is never edited.

**Approving records a decision; it does not act.** Approving a research draft
does not register it, approving a data request does not download anything,
and approving a trade ticket does not send an order. Each of those stays the
operator's own command (`make paper-agent-approve`, the Instruments page, the
trade desk), so the inbox can never become a way for an agent to act through
a click the operator did not read.

**One row per matter (ADR-242).** The data agent runs every two hours and said
"MCX iCOMDEX minute bars (Kite) is not updating" 130 times in two weeks, each a
new item to dismiss. Items about the same thing (`matter`) are now one row that
says how often and since when. A decision covers every copy made before it, and
the same matter then stays quiet for `QUIET_DAYS`. Nothing critical is ever kept
quiet: it comes back with the next run that finds it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from eulerlab.agents import log
from eulerlab.agents.runtime import Item, outputs
from eulerlab.agents.spec import home, load_specs

Decision = Literal["approved", "dismissed"]

# ASSUMPTION: A-223 — chosen by hand, like the guardian's thresholds.
QUIET_DAYS = 7
"""Days a decided matter stays out of the inbox when the same thing is found again."""


@dataclass(frozen=True)
class Recorded:
    item: str
    agent: str
    decision: Decision
    note: str
    at: str
    matter: str = ""
    """What was decided on (`matter`); empty on decisions made before ADR-242."""


def matter(agent: str, item: Item) -> str:
    """What an item is about: two items with the same answer are one row.

    An alert is its key or title and what it points at. Anything else (a draft,
    a proposal, a lab survivor) must also carry the same data, so two different
    fixes or cards can never hide behind one title."""
    parts = [agent, item.kind, item.key or " ".join(item.title.split()), item.ref]
    if item.kind != "alert":
        parts.append(json.dumps(item.data, sort_keys=True, default=str))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _path(root: Path) -> Path:
    return root / "decisions.jsonl"


def decisions(root: Path | None = None) -> dict[str, Recorded]:
    root = home(root)
    path = _path(root)
    out: dict[str, Recorded] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            recorded = Recorded(
                item=str(row["item"]),
                agent=str(row["agent"]),
                decision=row["decision"],
                note=str(row.get("note", "")),
                at=str(row["at"]),
                matter=str(row.get("matter", "")),
            )
            out[recorded.item] = recorded
    return out


def _settled(at: str, severity: str, decided_at: str) -> bool:
    """Whether an item found at `at` is covered by a decision on the same matter."""
    found, decided = datetime.fromisoformat(at), datetime.fromisoformat(decided_at)
    if found <= decided:
        return True
    return severity != "critical" and found - decided < timedelta(days=QUIET_DAYS)


def pending(root: Path | None = None, names: list[str] | None = None) -> list[dict[str, Any]]:
    """What waits for the operator, newest first, one row per matter.

    Each row is the newest item, with `repeats` (how many of the agent's last
    runs said it) and `first_at` (the oldest of those)."""
    root = home(root)
    decided = decisions(root)
    last: dict[str, str] = {}
    for d in decided.values():
        if d.matter:
            last[d.matter] = max(d.at, last.get(d.matter, ""))
    rows: list[dict[str, Any]] = []
    for name in names if names is not None else sorted(load_specs()):
        mine: dict[str, dict[str, Any]] = {}
        for output in outputs(name, root, limit=10):
            for item in output.items:
                if not item.needs_approval or item.id in decided:
                    continue
                about = matter(name, item)
                if about in last and _settled(output.started, item.severity, last[about]):
                    continue
                if about in mine:  # an older copy: outputs come newest first
                    mine[about]["repeats"] += 1
                    mine[about]["first_at"] = output.started
                    continue
                mine[about] = {
                    "agent": name,
                    "run": output.run_id,
                    "at": output.started,
                    "repeats": 1,
                    "first_at": output.started,
                    **item.model_dump(),
                }
        rows.extend(mine.values())
    rows.sort(key=lambda r: str(r["at"]), reverse=True)
    return rows


def find(
    item_id: str, root: Path | None = None, names: list[str] | None = None
) -> tuple[str, Item] | None:
    root = home(root)
    for name in names if names is not None else sorted(load_specs()):
        for output in outputs(name, root, limit=50):
            for item in output.items:
                if item.id == item_id:
                    return name, item
    return None


def decide(
    item_id: str,
    decision: Decision,
    *,
    note: str = "",
    root: Path | None = None,
    names: list[str] | None = None,
) -> Recorded:
    root = home(root)
    found = find(item_id, root, names)
    if found is None:
        msg = f"no agent item {item_id!r}"
        raise KeyError(msg)
    agent, item = found
    if not item.needs_approval:
        msg = f"{item_id} does not wait for a decision"
        raise ValueError(msg)
    if item_id in decisions(root):
        msg = f"{item_id} was already decided"
        raise ValueError(msg)
    recorded = Recorded(
        item=item_id,
        agent=agent,
        decision=decision,
        note=note.strip()[:500],
        at=datetime.now(UTC).isoformat(timespec="seconds"),
        matter=matter(agent, item),
    )
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(recorded)) + "\n")
    log.append("decision", agent, {"item": item_id, "decision": decision}, root=root)
    return recorded
