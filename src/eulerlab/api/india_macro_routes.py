"""`/api/india-macro`: the Economy tab's data (ADR-225).

Read-only, as of the request time, through `india_macro.dashboard`, so nothing
published after the request can appear. Its own route, like `/api/fii-dii`, so
the tab can change without touching the other bands.

The answer is kept while no store file changes and for at most five minutes:
building it reads the whole store (about two seconds). A file rewritten by
the nightly run or "Update all data" is a new answer on the next request, so
the tab (which asks every five minutes) shows a release without a restart
(ADR-226). `?fresh=1` builds it again regardless.
"""

from __future__ import annotations

import time
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Any

from fastapi import APIRouter

from eulerlab.india_macro import dashboard
from eulerlab.india_macro.store import DERIVED
from eulerlab.ingest import holidays

router = APIRouter(prefix="/api")
KEEP_S = 300.0
_held: tuple[float, tuple[tuple[str, float], ...], dict[str, Any]] | None = None


def _stamp() -> tuple[tuple[str, float], ...]:
    """Name and modification time of every file the answer is built from."""
    if not DERIVED.exists():
        return ()
    return tuple(
        (p.name, p.stat().st_mtime)
        for p in sorted(DERIVED.iterdir())
        if p.suffix in {".jsonl", ".json"}
    )


@lru_cache(maxsize=1)
def _closed(day: date) -> frozenset[date]:
    """NSE's holidays, read once a day: the list may have to come from the bucket."""
    return holidays.load_holidays(holidays.REFERENCE)


@router.get("/india-macro")
def india_macro(fresh: int = 0) -> dict[str, Any]:
    global _held
    now = time.monotonic()
    stamp = _stamp()
    if fresh or _held is None or now - _held[0] > KEEP_S or _held[1] != stamp:
        at = datetime.now(UTC)
        _held = (now, stamp, dashboard.payload(at, holidays=_closed(at.date())))
    return _held[2]
