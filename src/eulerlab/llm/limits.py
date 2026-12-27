"""One count of what each free model was sent, shared by every program on this machine.

The agents, the app and the tests run as separate processes on the same free keys. Each
knew only its own requests, only answered ones were counted, and nothing kept to a limit on
requests a minute (operator, 2026-12-26: "respect the rate limit on gemini helium and other
models"). `take` is called before every request. It waits for a turn when the minute is
full, and raises `Limited` when the day is, or when the host has just said so.

Every request sent is counted, answered or not, because no host says a failed one is free.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from eulerlab.ingest import filelock
from eulerlab.llm import client, usage

DAY = 86_400.0
MINUTE = 65.0
"""A little over a minute, since a request arrives later than it was sent."""

WAIT = 45.0
"""Longest an agent waits for a turn before the next model is asked, in seconds."""

WAIT_YOURS = 15.0
"""The same for a question you typed."""

PER_DAY = re.compile(r"per[ _]?day", re.IGNORECASE)
_RETRY_DELAY = re.compile(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"')


class Limited(RuntimeError):
    """This model may not be asked now. The message says why and until when."""


def _key(chosen: client.Provider) -> str:
    return f"{chosen.base_url} {chosen.model}"


def _read() -> dict[str, Any]:
    try:
        held = json.loads(usage.LOG.with_name("llm_limits.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return held if isinstance(held, dict) else {}


def _write(held: dict[str, Any]) -> None:
    path = usage.LOG.with_name("llm_limits.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".tmp")
    fresh.write_text(json.dumps(held), encoding="utf-8")
    fresh.replace(path)


def _clock(at: float) -> str:
    return datetime.fromtimestamp(at, ZoneInfo("Asia/Kolkata")).strftime("%H:%M IST")


def sent_today(chosen: client.Provider, *, now: Callable[[], float] = time.time) -> int:
    """How many requests this model was sent in the last 24 hours, answered or not."""
    sent = _read().get(_key(chosen), {}).get("sent", [])
    return sum(1 for at in sent if at > now() - DAY)


def take(
    chosen: client.Provider,
    *,
    now: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Count one request to `chosen`, first waiting for a free place in the minute."""
    if not (chosen.requests_per_minute or chosen.requests_per_day):
        return
    give_up = now() + (WAIT_YOURS if usage.is_yours() else WAIT)
    while True:
        with filelock.exclusive("llm_limits"):
            at = now()
            held = _read()
            mine = held.setdefault(_key(chosen), {})
            sent = [t for t in mine.get("sent", []) if t > at - DAY]
            if (until := float(mine.get("closed_until", 0))) > at:
                raise Limited(f"{chosen.name} said its limit is reached, until {_clock(until)}.")
            if chosen.requests_per_day:
                # Answers logged before this file existed count too.
                used = max(len(sent), usage.day_requests(chosen.name, chosen.model))
                if used >= chosen.requests_per_day:
                    raise Limited(
                        f"{chosen.name} was sent {used} requests in 24 hours, its free limit."
                    )
            recent = [t for t in sent if t > at - MINUTE]
            limit = chosen.requests_per_minute
            if not limit or len(recent) < limit:
                mine["sent"] = [*sent, at]
                _write(held)
                return
            ready = recent[-limit] + MINUTE
        if ready > give_up:
            raise Limited(f"{chosen.name} has had its {limit} requests this minute.")
        sleep(max(ready - at, 0.05))


def refused(
    chosen: client.Provider,
    detail: str,
    retry_after: str | None = None,
    *,
    now: Callable[[], float] = time.time,
) -> None:
    """Remember a "too many requests" reply, so no program asks again until it is over."""
    at = now()
    named = _RETRY_DELAY.search(detail)
    try:
        wait = float(retry_after or (named.group(1) if named else ""))
    except ValueError:
        wait = 0.0
    until = at + max(wait, MINUTE)
    if PER_DAY.search(detail) and "googleapis.com" in chosen.base_url:
        # Google's day starts again at midnight in California (research 313).
        there = datetime.fromtimestamp(at, ZoneInfo("America/Los_Angeles"))
        midnight = (there + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        until = max(until, midnight.timestamp())
    with filelock.exclusive("llm_limits"):
        held = _read()
        held.setdefault(_key(chosen), {})["closed_until"] = until
        _write(held)


REST_BACKOFF_CAP = 1800.0
"""Escalating rest stops at DEAD_SECONDS (30 minutes)."""


def rest(chosen: client.Provider, seconds: float, *, now: Callable[[], float] = time.time) -> None:
    """Remember that this model failed, for every program and over a restart (ADR-288).

    Consecutive failures within a rest window double the rest duration each time,
    capped at REST_BACKOFF_CAP. A model that recovers (its rest expires without
    another failure) resets to the base duration on the next failure.
    """
    t = now()
    with filelock.exclusive("llm_limits"):
        held = _read()
        entry = held.setdefault(_key(chosen), {})
        prev_until = float(entry.get("rest_until", 0))
        prev_base = float(entry.get("rest_base", 0))
        if prev_until > t and prev_base > 0:
            escalated = min(prev_base * 2, REST_BACKOFF_CAP)
        else:
            escalated = seconds
        entry["rest_until"] = t + escalated
        entry["rest_base"] = escalated
        entry["rest_reason"] = entry.get("rest_reason", "")
        _write(held)


def rest_with_reason(
    chosen: client.Provider, seconds: float, reason: str, *, now: Callable[[], float] = time.time
) -> float:
    """Like `rest`, but records why and returns the actual rest duration used."""
    t = now()
    with filelock.exclusive("llm_limits"):
        held = _read()
        entry = held.setdefault(_key(chosen), {})
        prev_until = float(entry.get("rest_until", 0))
        prev_base = float(entry.get("rest_base", 0))
        if prev_until > t and prev_base > 0:
            escalated = min(prev_base * 2, REST_BACKOFF_CAP)
        else:
            escalated = seconds
        entry["rest_until"] = t + escalated
        entry["rest_base"] = escalated
        entry["rest_reason"] = reason[:200]
        _write(held)
    return escalated


def resting(chosen: client.Provider, *, now: Callable[[], float] = time.time) -> bool:
    return float(_read().get(_key(chosen), {}).get("rest_until", 0)) > now()


def rest_info(chosen: client.Provider, *, now: Callable[[], float] = time.time) -> dict[str, Any]:
    """The current rest state of a model: remaining seconds, base, and reason."""
    entry = _read().get(_key(chosen), {})
    until = float(entry.get("rest_until", 0))
    t = now()
    return {
        "resting": until > t,
        "remaining_s": max(0.0, until - t),
        "base_s": float(entry.get("rest_base", 0)),
        "reason": str(entry.get("rest_reason", "")),
    }
