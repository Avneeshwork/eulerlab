"""The stock screener's lists, as built by `make screener` (ADR-136)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from eulerlab import screener

router = APIRouter(prefix="/api")


@router.get("/screener")
def lists() -> dict[str, Any]:
    if not screener.OUT.exists():
        return {
            "ok": False,
            "error": "No screener built yet: `make screener` builds it after the daily data.",
        }
    try:
        return {"ok": True, **json.loads(screener.OUT.read_text(encoding="utf-8"))}
    except (OSError, ValueError) as exc:
        return {
            "ok": False,
            "error": f"The screener file could not be read ({type(exc).__name__}).",
        }


@router.get("/stock-research")
def stock_ideas() -> dict[str, Any]:
    """The stock research agent's ranked ideas with evidence (ADR-222)."""
    from eulerlab.research import stock_research

    try:
        found = stock_research.latest()
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"The ideas file could not be read ({type(exc).__name__})."}
    if not found:
        return {
            "ok": False,
            "error": "No stock ideas yet: `make stock-research` ranks them after the daily data.",
        }
    return {"ok": True, **found}
