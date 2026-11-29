"""`/api/india-macro`: the Economy tab's data (ADR-225).

Read-only, as of the request time, through `india_macro.dashboard`, so nothing
published after the request can appear. Its own route, like `/api/fii-dii`, so
the tab can change without touching the other bands.

The answer is kept for five minutes: building it reads the whole store (about
two seconds), and nothing in it changes faster than a release a day.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter

from eulerlab.india_macro import dashboard

router = APIRouter(prefix="/api")
KEEP_S = 300.0
_held: tuple[float, dict[str, Any]] | None = None


@router.get("/india-macro")
def india_macro() -> dict[str, Any]:
    global _held
    now = time.monotonic()
    if _held is None or now - _held[0] > KEEP_S:
        _held = (now, dashboard.payload(datetime.now(UTC)))
    return _held[1]
