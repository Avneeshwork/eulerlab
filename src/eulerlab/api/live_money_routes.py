"""Real money from the workbench: H-0194 on Angel One (ADR-162, `deploy/live_money.py`).

    GET  /api/live-money          the deploy, today's picks, orders, P&L, the kill switch
    POST /api/live-money/preview  sizing for an amount and leverage; sends nothing
    POST /api/live-money/funds    Angel's available cash (logs in; read-only)
    POST /api/live-money/dry-run  today's picks on live quotes; sends nothing
    POST /api/live-money/deploy   arm the next session; needs confirm == "DEPLOY" and a
                                  running trading process (`make live-trader`)
    POST /api/live-money/stop     disarm before the entry; refused once positions are open
    POST /api/live-money/kill     trip the kill switch, close today's positions, disarm

Clearing a tripped kill switch is deliberately not here: it needs the switch's
own reset credential, named only in `oms/killswitch.py` (CLAUDE.md: kill
switches have separate credentials), so a button on the same screen that sends
orders cannot undo it.
"""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.deploy import live_money as lm
from eulerlab.deploy.live_desk import AngelReader
from eulerlab.oms import deadman

router = APIRouter(prefix="/api/live-money")
_DRY = threading.Lock()


class SizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    capital: float = Field(gt=0, allow_inf_nan=False)
    leverage: float = Field(default=1.0, ge=1.0, le=lm.MAX_LEVERAGE)
    loss_cap: float = Field(gt=0, allow_inf_nan=False)


class DeployRequest(SizeRequest):
    confirm: str = ""


class KillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(default="operator pressed Kill on the workbench", max_length=200)


def _settings(body: SizeRequest) -> lm.Settings:
    return lm.Settings(capital=body.capital, leverage=body.leverage, loss_cap=body.loss_cap)


@router.get("")
def live_status() -> dict[str, Any]:
    return lm.status()


@router.post("/preview")
def preview(body: SizeRequest) -> dict[str, Any]:
    settings = _settings(body)
    sized = lm.size(settings)
    return {
        "what_if": lm.what_if(settings),
        "exposure": sized.exposure,
        "names": sized.names,
        "per_name": sized.per_name,
        "refused": sized.refused,
        "notes": list(sized.notes),
        "for_session": lm.next_session(lm.now_ist()).isoformat(),
    }


@router.post("/funds")
def funds() -> dict[str, Any]:
    try:
        return {"available": AngelReader().funds()}
    except Exception as exc:
        raise HTTPException(502, f"Angel One: {type(exc).__name__}: {exc}") from exc


@router.post("/dry-run")
def dry_run(body: SizeRequest) -> dict[str, Any]:
    if not _DRY.acquire(blocking=False):
        raise HTTPException(409, "a dry run is already running")
    try:
        return lm.dry_run(_settings(body))
    finally:
        _DRY.release()


@router.post("/deploy")
def deploy(body: DeployRequest) -> dict[str, Any]:
    if not lm.trader()["alive"]:
        raise HTTPException(
            400, "the trading process is not running: start `make live-trader`, then deploy"
        )
    if not deadman.watching():
        raise HTTPException(
            400, "the dead-man switch is not running: start `make live-trader`, then deploy"
        )
    result = lm.arm(_settings(body), body.confirm)
    if result.get("status") != "armed":
        raise HTTPException(400, result.get("why", "refused"))
    return result


@router.post("/stop")
def stop() -> dict[str, Any]:
    if lm.holding():
        raise HTTPException(
            409, "positions are open: they close at 15:10, or press Kill to close them now"
        )
    return lm.disarm("operator pressed Stop on the workbench")


@router.post("/kill")
def kill(body: KillRequest) -> dict[str, Any]:
    return lm.kill(body.reason)
