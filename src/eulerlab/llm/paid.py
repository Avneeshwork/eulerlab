"""What an agent may spend money on (ADR-292, operator, 2026-12-27).

    any agent's request to a paid model
        not the backup or the rescue model?      ─▶ refused
        same request answered in the last day?   ─▶ that answer again, free
        the rescue model (Sonnet)?
            a test of an agent                   ─▶ refused
            this run already had its one         ─▶ refused
            the same request sent this month     ─▶ refused
            the month's 50 are used              ─▶ refused
        otherwise                                ─▶ written down, then sent

"50 sonnet request per month and unlimited haiku but ensure no useless task". In
December 2026 the data agent sent Groq the same request again within a day 29 times
after it had been answered; on a paid model each would have been bought twice.

`chat._send` calls `before` and `after`, so every road to a paid model passes here. What
you ask yourself is never refused, counted or answered from here. The rupee limit is
`llm/spend.py`'s and still applies.

A request is written down before it is sent: one that fails may have cost money, and two
programs at once cannot both take the last one. If the count cannot be read or written,
Sonnet is not asked.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab.ingest import filelock
from eulerlab.llm import client, spend, usage

SAME_ANSWER = timedelta(hours=24)
"""How long an answer is used again for the very same request."""

TESTS = "eval-"
"""Agent tests ask the same thing again on purpose, so they get fresh answers."""


class NotWorthIt(RuntimeError):
    """This request may not be paid for. The message says why."""


def _log() -> Path:
    return usage.LOG.with_name("paid_rescues.jsonl")


def _answers() -> Path:
    return usage.LOG.with_name("paid_answers")


def key_of(chosen: client.Provider, payload: dict[str, Any]) -> str:
    body = json.dumps({**payload, "model": chosen.model}, sort_keys=True, default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def rescues(now: datetime | None = None) -> list[dict[str, Any]]:
    """The rescue requests sent this IST month. Raises `OSError` or `ValueError` when the
    record cannot be read: a broken count must not look like an unused one."""
    path = _log()
    if not path.exists():
        return []
    since = spend.month_start(now or datetime.now(UTC))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [r for r in rows if datetime.fromisoformat(r["at"]) >= since]


def _why_not(rows: list[dict[str, Any]], limit: int, agent: str, run: str, key: str) -> str:
    if agent.startswith(TESTS):
        return "tests of an agent do not use it"
    if any(r["agent"] == agent and r["run"] == run for r in rows):
        return "this run has had its one request"
    if key and any(r["key"] == key for r in rows):
        return "it was asked exactly this already this month"
    if len(rows) >= limit:
        return f"the month's {limit} requests are used"
    return ""


def rescue_left(now: datetime | None = None) -> bool:
    """Whether the agent run asking now may still use the rescue model."""
    agent, run = usage.agent_run()
    try:
        return not _why_not(
            rescues(now), client.load_config().agent_rescue_a_month, agent, run, key=""
        )
    except (OSError, ValueError, KeyError):
        return False


def before(
    chosen: client.Provider, payload: dict[str, Any], *, now: datetime | None = None
) -> dict[str, Any] | None:
    """An answer already paid for, or None when the request may be sent. Raises `NotWorthIt`."""
    agent, run = usage.agent_run()
    if chosen.free or not agent or usage.is_yours():
        return None
    at = now or datetime.now(UTC)
    loaded = client.load_config()
    if chosen.name not in (loaded.agent_backup, loaded.agent_rescue):
        raise NotWorthIt(f"agents do not use {chosen.name}, only {loaded.agent_backup}")
    key = key_of(chosen, payload)
    if not agent.startswith(TESTS) and (held := _held(key, at)) is not None:
        return held
    if chosen.name == loaded.agent_rescue:
        try:
            path = _log()
            path.parent.mkdir(parents=True, exist_ok=True)
            with filelock.exclusive(path.name, directory=path.parent):
                why = _why_not(rescues(at), loaded.agent_rescue_a_month, agent, run, key)
                if not why:
                    row = {"at": at.isoformat(), "agent": agent, "run": run, "key": key}
                    with path.open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(row) + "\n")
        except (OSError, ValueError, KeyError) as exc:
            why = f"its count cannot be read or written ({type(exc).__name__})"
        if why:
            raise NotWorthIt(f"{chosen.name} not asked: {why}")
    return None


def _held(key: str, at: datetime) -> dict[str, Any] | None:
    try:
        row = json.loads((_answers() / f"{key}.json").read_text(encoding="utf-8"))
        if at - datetime.fromisoformat(row["at"]) < SAME_ANSWER:
            return dict(row["body"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def after(
    chosen: client.Provider,
    payload: dict[str, Any],
    body: dict[str, Any],
    *,
    now: datetime | None = None,
) -> None:
    """Keep an agent's paid answer for a day. Never raises: the answer is already here."""
    agent, _ = usage.agent_run()
    if chosen.free or not agent or usage.is_yours() or agent.startswith(TESTS):
        return
    at = now or datetime.now(UTC)
    folder = _answers()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.json"):
            if at.timestamp() - old.stat().st_mtime > SAME_ANSWER.total_seconds():
                old.unlink(missing_ok=True)
        text = json.dumps({"at": at.isoformat(), "body": body})
        (folder / f"{key_of(chosen, payload)}.json").write_text(text, encoding="utf-8")
    except (OSError, TypeError, ValueError):
        return
