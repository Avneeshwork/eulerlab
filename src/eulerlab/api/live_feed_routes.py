"""Live prices to the browser (ADR-241).

`GET /api/live/stream` stays open and sends each price as it arrives. It is
server-sent events over plain HTTP, not a WebSocket, because the traffic is one
way and because the login check (`accounts.middleware`) guards HTTP requests only.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from eulerlab import workspace
from eulerlab.live import headlines, history, marks, options
from eulerlab.live.feeds import FeedError
from eulerlab.live.hub import ANGEL, HUB, Watcher
from eulerlab.manual import desk
from eulerlab.structures import desk as structures_desk

router = APIRouter(prefix="/api/live")

MAX_KEYS = 200
"""A chain of twenty strikes either side of the money is 82, beside a page of charts."""
BATCH_S = 0.01
"""Prices that arrive together are sent together. Shorter than one screen refresh
(17 ms), so the wait is never the reason a price is drawn a frame late."""
STATUS_S = 5.0
"""A status line at least this often, which also shows the browser the line is up."""


def _event(name: str, body: Any) -> str:
    return f"event: {name}\ndata: {json.dumps(body, separators=(',', ':'))}\n\n"


async def _events(watcher: Watcher) -> AsyncIterator[str]:
    try:
        said: dict[str, Any] = {}
        at = 0.0
        orders = -1
        while True:
            status = HUB.status(watcher.keys)
            if status != said or time.monotonic() - at >= STATUS_S:
                said, at = status, time.monotonic()
                yield _event("status", status)
            if (now := desk.version() + structures_desk.version()) != orders:
                orders = now
                yield _event("orders", now)
            ticks = watcher.take()
            if ticks:
                yield _event("ticks", [t.wire() for t in ticks])
                await asyncio.sleep(BATCH_S)
            watcher.ready.clear()
            if not watcher.ticks:
                try:
                    await asyncio.wait_for(watcher.ready.wait(), STATUS_S)
                except TimeoutError:
                    continue
    finally:
        HUB.close(watcher)


@router.get("/stream")
async def stream(keys: str) -> StreamingResponse:
    wanted = {k.strip() for k in keys.split(",") if k.strip()}
    if not wanted or len(wanted) > MAX_KEYS:
        raise HTTPException(400, f"give 1 to {MAX_KEYS} symbols")
    try:
        watcher = await asyncio.to_thread(HUB.open, wanted, asyncio.get_running_loop())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return StreamingResponse(
        _events(watcher),
        media_type="text/event-stream",
        # no-transform: the UI's proxy would otherwise hold prices back to compress them.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/recent")
def recent(key: str, minutes: int = 1, since: int = 0, held: bool = False) -> dict[str, Any]:
    """The venue's own candles up to now. `since` is epoch seconds. `held` answers at once
    with what was kept from the last look, so a chart has something to draw."""
    start = datetime.fromtimestamp(since, UTC) if since else None
    try:
        return {"ok": True, "bars": history.recent(key, minutes, ANGEL, since=start, held=held)}
    except FeedError as exc:
        return {"ok": False, "error": str(exc), "bars": []}
    except Exception as exc:  # the broker's library and network raise many kinds
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}", "bars": []}


@router.get("/headlines")
def india_headlines() -> dict[str, Any]:
    """Indian market news from Google News, newest first (ADR-258)."""
    return headlines.HEADLINES.latest()


@router.get("/options")
def option_chain(underlying: str) -> dict[str, Any]:
    """Expiry -> strikes on Dhan's list."""
    try:
        return {"ok": True, "expiries": options.chain(underlying.strip().upper())}
    except options.DhanError as exc:
        return {"ok": False, "error": str(exc), "expiries": {}}


MAX_STRATEGIES = 12


def _picked(ids: str) -> list[str]:
    return list(dict.fromkeys(i for i in ids.split(",") if i))[:MAX_STRATEGIES]


@router.get("/strategies")
def strategies(key: str) -> dict[str, Any]:
    """Every strategy with trades or signals to draw on this symbol (ADR-253)."""
    return {"strategies": marks.choices(key, workspace.resolve(None))}


@router.get("/trades")
def strategy_trades(key: str, ids: str) -> dict[str, Any]:
    """These strategies' stored trades on this symbol."""
    return {"strategies": marks.stored(key, _picked(ids), workspace.resolve(None))}


@router.get("/signals")
def strategy_signals(key: str, ids: str) -> dict[str, Any]:
    """What the minute rules among these say now, from finished candles."""
    try:
        return {"signals": marks.live(key, _picked(ids), ANGEL), "problem": ""}
    except FeedError as exc:
        return {"signals": {}, "problem": str(exc)}
    except Exception as exc:  # the broker's library and network raise many kinds
        return {"signals": {}, "problem": f"{type(exc).__name__}: {str(exc)[:160]}"}
