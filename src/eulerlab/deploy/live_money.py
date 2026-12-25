"""Real money: H-0194 (fade a 3% no-news opening gap) on Angel One, run from the workbench (ADR-162).

The operator enters an amount and a leverage on the Live tab and presses Deploy.
That arms **one session**. Nothing else in this file sends an order.

    evening / before 09:15   plan     tomorrow's watchlist from tonight's data: the liquid
                                      500 less ETFs, ASM/GSM, trade-for-trade and stocks a
                                      position cannot buy one share of
    09:20                    enter    Angel quotes for the watchlist; gap = open / previous
                                      close - 1; keep |gap| >= 3% with no NSE filing since
                                      15:30 yesterday and a spread <= 50 bps; largest gap
                                      first; MIS limit orders just past the touch, against
                                      the gap; a stop at the broker as each one fills
    to 15:09                 watch    P&L every few seconds against the loss cap and the
                                      kill switch's limits; at either, close everything
    15:10                    exit     close every position this book opened; the deploy ends

**Why 09:20, not the open.** The backtest fills at the official opening print. On
F&O stocks with minute data the edge from 09:20 is about half of it (research 180):
that is what this book can get.

**Sizing.** Exposure = amount x leverage. A name gets at least `min_per_name`, so
a small amount trades fewer names, never a bigger one (`size`). Brokerage on Angel
is ₹20 or 0.1% per order, minimum ₹5 (A-131), so below ~₹20,000 a name it costs
about 20 bps a round trip, most of the edge.

**Fail closed.** No plan, no quotes, no filings list, a tripped kill switch or a
deploy not armed for today: nothing is sent, and the reason is written down.

**What is held is worked out, not remembered.** Orders go through the order
manager and its journal (`live_desk.py`, ADR-239), so every step here can be run
again after a crash: it asks what the broker did and carries on from there.
Client order ids are `hash(strategy, session, symbol, seq)`: 0 is the entry, 1
and up the exits, 100 the stop.

The steps are functions of files and a desk. The process that runs them by the
clock is `deploy/live_trader.py`; the API only arms, reads and trips.
"""

from __future__ import annotations

import json
import math
import os
import time as clock
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

from eulerlab import constitution, disk
from eulerlab.config import load_execution
from eulerlab.costs.schedule import Side
from eulerlab.deploy.live_desk import AngelDesk, AngelReader, LiveDesk, book_lock
from eulerlab.oms.journal import Journal
from eulerlab.oms.limit_price import on_grid, stop_for, through_touch
from eulerlab.oms.states import Event, OrderState
from eulerlab.paths import data_path

ROOT = data_path("live_money")
DEPLOY_FILE = ROOT / "deploy.json"
STRATEGY = "H-0194"
BOOK_ID = "H-0194-live"
IST = timedelta(hours=5, minutes=30)

GAP = 0.03
"""H-0194: |open / previous close - 1| >= 3%."""
MAX_SPREAD_BPS = 50.0
# ASSUMPTION: A-132 — a bid-ask spread wider than 50 bps at 09:20 would eat the
# ~30 bps edge left after costs; not measured, chosen as a guard.
MIN_PRICE = 100.0
"""As the research universe (`cross_section.MIN_PRICE`)."""
EDGE_BPS = 30.0
# ASSUMPTION: A-132 — H-0194 keeps about 30-50 bps gross from 09:20 (research 184);
# the low end is used to warn when brokerage alone would exceed it.
MAX_LEVERAGE = 5.0
# ASSUMPTION: A-133 — Angel One's intraday (MIS) list shows a 5.0 multiplier for
# 1,871 NSE names (`make angel-readonly`, 2026-11-09); SEBI's peak-margin rule caps
# equity intraday at 5x (20% margin). Angel's per-stock margin can be lower.

ENTER_AT = time(9, 20)
ENTER_UNTIL = time(9, 35)
"""After this the 09:20 premise is gone; a late tick does not enter."""
EXIT_AT = time(15, 10)
MARKET_OPEN = time(9, 15)
PREPARE_AT = time(9, 5)
"""Log in and read tokens and tick sizes, so 09:20 waits on none of them."""
FILINGS_AT = time(9, 17)
"""Fetch the filings early too: the window they are judged on closed at 09:15."""

# ASSUMPTION: A-220 — the four waits below are chosen by hand, not measured.
ENTRY_WAIT = 20.0
"""Seconds an entry may rest before what is left of it is cancelled."""
EXIT_WAIT = 3.0
"""Seconds an exit may rest before it is cancelled and priced again, wider."""
EXIT_LOOP = 15.0
"""Longest one call of `exit_all` works before it hands back; the next tick goes on."""
WATCH_EVERY = 5.0
STOP_SEQ = 100
MAX_STOP = 0.10
"""A stop is never further than this from the entry, however large the loss cap."""
BROKER_FLAT = 30.0
"""Seconds the broker must show no position before the book believes someone else
closed it (the operator in the Angel app, or Angel's own square-off)."""


class Settings(BaseModel):
    """What the operator enters. Persisted with the deploy, never edited by code."""

    model_config = ConfigDict(extra="forbid")

    capital: float = Field(gt=0, description="Rupees in the Angel account for this book")
    leverage: float = Field(default=1.0, ge=1.0, le=MAX_LEVERAGE)
    loss_cap: float = Field(gt=0, description="Rupees lost in a day that close everything")
    max_names: int = Field(default=10, ge=1, le=10)
    min_per_name: float = Field(default=5_000.0, ge=1_000.0)


@dataclass(frozen=True)
class Sizing:
    exposure: float
    names: int
    per_name: float
    refused: str
    """Why nothing can trade at this size, or ''."""
    notes: tuple[str, ...]


def size(s: Settings) -> Sizing:
    """Names and rupees a name. Cut the names, never oversize one."""
    exposure = s.capital * s.leverage
    notes: list[str] = []
    if exposure < MIN_PRICE:
        return Sizing(
            exposure,
            0,
            0.0,
            f"₹{exposure:,.0f} of exposure cannot buy one share: the rule trades stocks of "
            f"₹{MIN_PRICE:,.0f} or more, so put in at least ₹{MIN_PRICE / s.leverage:,.0f} "
            f"at {s.leverage:g}x",
            (),
        )
    # Operator, 2026-11-09: "it should take whatever money I have". Below one name's
    # minimum the whole amount goes into one name, the largest gap a share of which fits.
    names = max(1, min(s.max_names, int(exposure // s.min_per_name)))
    per = exposure / names
    if names < s.max_names:
        notes.append(
            f"{names} name(s), not {s.max_names}: each needs at least ₹{s.min_per_name:,.0f}"
        )
    order_cost = min(20.0, max(5.0, per * 0.001))
    cost_bps = 2 * order_cost / per * 1e4
    notes.append(
        f"Brokerage about ₹{2 * order_cost:,.0f} a round trip a name "
        f"({cost_bps:.0f} bps of ₹{per:,.0f})"
    )
    if cost_bps > EDGE_BPS:
        notes.append(
            f"Warning: costs ({cost_bps:.0f} bps) are more than the edge left from 09:20 "
            f"(about {EDGE_BPS:.0f} bps): at this size the trades are expected to lose a little"
        )
    if s.leverage > 1:
        notes.append(
            f"{s.leverage:g}x: a 3% move against the book is ₹{0.03 * exposure:,.0f}, "
            f"{0.03 * s.leverage:.0%} of the ₹{s.capital:,.0f} put in"
        )
    return Sizing(exposure, names, per, "", tuple(notes))


# --- time and files ---------------------------------------------------------------------------


def now_ist() -> datetime:
    return datetime.now(timezone(IST))


def _naive(at: datetime) -> datetime:
    return at.replace(tzinfo=None)


def day_dir(session: date, root: Path = ROOT) -> Path:
    return root / session.isoformat()


def read(path: Path) -> dict[str, Any]:
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return body if isinstance(body, dict) else {}


class Damaged(RuntimeError):
    """A file that is there and does not hold what was written to it."""


def load(path: Path) -> dict[str, Any]:
    """`read` for a decision about an open book: a missing file is `{}`, a damaged one
    raises `Damaged`, and a disk that will not answer raises, so the step is tried again."""
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise Damaged(str(path)) from exc
    if not isinstance(body, dict) or not body:
        raise Damaged(str(path))
    return body


def write(path: Path, body: Mapping[str, Any]) -> Path:
    """Whole or not at all, a power cut included: on the disk before it takes the name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps(body, indent=2, default=str))
        handle.flush()
        os.fsync(handle.fileno())
    tmp.replace(path)
    return path


def log(session: date, event: str, root: Path = ROOT, **fields: Any) -> None:
    path = day_dir(session, root) / "log.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "event": event, **fields}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, default=str) + "\n")


def is_session(day: date) -> bool:
    from eulerlab.ingest import holidays

    return bool(holidays.is_session(day, holidays.load_holidays(holidays.REFERENCE)))


def next_session(at: datetime) -> date:
    """The session a deploy made at `at` (IST) is for: today if before 09:15 on a
    session day, else the next session."""
    day = at.date()
    if at.time() < MARKET_OPEN and is_session(day):
        return day
    day += timedelta(days=1)
    while not is_session(day):
        day += timedelta(days=1)
    return day


# --- arming -----------------------------------------------------------------------------------


class Tripped(Protocol):
    def __call__(self) -> bool: ...


def _switch() -> Any:
    """The machine's kill switch (`oms/killswitch.py`). A function so tests can swap it."""
    from eulerlab.oms.killswitch import KillSwitch

    return KillSwitch()


def _tell(text: str) -> None:
    """A Telegram message to the operator, when one is configured."""
    from eulerlab import notify

    notify.send(text)


def _tripped() -> bool:
    return bool(_switch().is_tripped())


def arm(
    settings: Settings,
    confirm: str,
    *,
    at: datetime | None = None,
    root: Path = ROOT,
    tripped: Tripped = _tripped,
) -> dict[str, Any]:
    """The operator's go for one session. Refused without `confirm == "DEPLOY"`."""
    constitution.refuse_agents("live_account", "arm a live session")
    at = at or now_ist()
    sized = size(settings)
    if confirm != "DEPLOY":
        return {"status": "refused", "why": "type DEPLOY to confirm: this sends real orders"}
    if sized.refused:
        return {"status": "refused", "why": sized.refused}
    if tripped():
        return {"status": "refused", "why": "the kill switch is tripped; clear it first"}
    if holding(root):
        return {"status": "refused", "why": "today's positions are still open; deploy after 15:10"}
    if (left := disk.free_gb(root)) < disk.TRADE_GB:
        why = f"the disk has {left:.1f} GB free and needs {disk.TRADE_GB:g}: no order can be recorded on a full one"
        return {"status": "refused", "why": why}
    from eulerlab.oms.killswitch import load_limits

    limit = load_limits().max_position_notional
    if sized.per_name > limit:
        why = f"₹{sized.per_name:,.0f} a name is over the kill switch's limit of ₹{limit:,.0f}"
        return {"status": "refused", "why": why}
    session = next_session(at)
    body = {
        "status": "armed",
        "strategy": STRATEGY,
        "for_session": session.isoformat(),
        "armed_at": at.isoformat(timespec="seconds"),
        "settings": settings.model_dump(),
        "sizing": {"exposure": sized.exposure, "names": sized.names, "per_name": sized.per_name},
        "notes": list(sized.notes),
    }
    write(root / "deploy.json", body)
    log(session, "armed", root, settings=settings.model_dump())
    return body


def holding(root: Path = ROOT) -> bool:
    """True from the first order of the armed session until its book is flat. When a
    file that would say so is lost, the order journal answers."""
    deploy = read(root / "deploy.json")
    if deploy.get("status", "armed") != "armed":
        return False
    session = date.fromisoformat(deploy.get("for_session") or now_ist().date().isoformat())
    folder = day_dir(session, root)
    opened = read(folder / "open.json")
    out = opened.get("orders") if opened else sent_today(session, root)
    return bool(out) and read(folder / "close.json").get("status") != "flat"


def disarm(reason: str, *, root: Path = ROOT) -> dict[str, Any]:
    body = read(root / "deploy.json")
    if body.get("status") != "armed":
        return {"status": "not armed"}
    body["status"] = "stopped"
    body["stopped_why"] = reason
    body["stopped_at"] = now_ist().isoformat(timespec="seconds")
    write(root / "deploy.json", body)
    log(date.fromisoformat(body["for_session"]), "disarmed", root, why=reason)
    return body


def armed_for(session: date, root: Path = ROOT) -> Settings | None:
    body = read(root / "deploy.json")
    if body.get("status") != "armed" or body.get("for_session") != session.isoformat():
        return None
    return Settings.model_validate(body["settings"])


# --- evening: the watchlist -------------------------------------------------------------------


def plan(session: date, per_name: float, *, root: Path = ROOT) -> dict[str, Any]:
    """Candidates for `session` from data through the session before it. Places nothing."""
    from eulerlab.deploy import delivery_fade_book as fade
    from eulerlab.intraday import rule_engine
    from eulerlab.strategies.studies import daily_universe as du

    data = rule_engine.LiveData(
        since=session - timedelta(days=60), through=session - timedelta(days=1)
    )
    before = [d for d in data.sessions if d < session]
    if not before:
        return {"status": "no data", "why": "no daily bars before the session"}
    last = before[-1]
    funds = du.fund_symbols()
    watched = fade.latest_on_or_before(fade.surveillance_lists(), last)
    t2t = data.t2t.get(last, frozenset())
    candidates: dict[str, float] = {}
    dropped = {"fund": 0, "surveillance": 0, "t2t": 0, "price": 0}
    for symbol in sorted(data.liquid.get(last, frozenset())):
        bar = data.panel.get(symbol, {}).get(last)
        if bar is None:
            continue
        if symbol in funds:
            dropped["fund"] += 1
        elif watched is not None and symbol in watched:
            dropped["surveillance"] += 1
        elif symbol in t2t:
            dropped["t2t"] += 1
        elif bar.close < MIN_PRICE:
            dropped["price"] += 1  # under ₹100; a name too dear for one share is cut at 09:20
        else:
            candidates[symbol] = bar.close
    body = {
        "status": "ok",
        "for_session": session.isoformat(),
        "data_through": last.isoformat(),
        "made_at": now_ist().isoformat(timespec="seconds"),
        "per_name": per_name,
        "surveillance_list": "missing" if watched is None else f"{len(watched)} symbols",
        "dropped": dropped,
        "prev_close": candidates,
    }
    if watched is None:
        body["status"] = "no surveillance list"
        body["why"] = "the ASM/GSM list is missing: refusing rather than trading blind"
    write(day_dir(session, root) / "plan.json", body)
    return body


def data_ready_for(session: date) -> bool:
    """True when the daily panel holds the session before `session`."""
    from eulerlab.strategies.studies import daily_universe as du

    prev = session - timedelta(days=1)
    while not is_session(prev):
        prev -= timedelta(days=1)
    try:
        return bool(du.load_panel(start=prev, end=prev))
    except Exception:
        return False


# --- 09:20: filings, picks, orders ------------------------------------------------------------


def filed_symbols(prev: date, session: date, symbols: Iterable[str]) -> frozenset[str]:
    """Symbols with a non-administrative NSE filing from 15:30 on `prev` to 09:15 on
    `session` (research 179's rule). Raises when NSE does not answer: fail closed."""
    from eulerlab.ingest import nse_earnings_announcements as ann
    from eulerlab.strategies.studies import onex as onex

    opener = ann._opener()
    rows = json.loads(ann._download(opener, prev, session))
    if isinstance(rows, dict):
        rows = rows.get("data", [])
    if not isinstance(rows, list):
        msg = "NSE announcements reply is not a list"
        raise RuntimeError(msg)
    found = onex.news_times(rows, set(symbols))
    start, end = onex._at(prev, time(15, 30)), onex._at(session, MARKET_OPEN)
    return frozenset(s for s, times in found.items() if onex.had_news(times, start, end))


def pick(
    prev_close: Mapping[str, float],
    quotes: Mapping[str, Mapping[str, Any]],
    filed: frozenset[str],
    sized: Sizing,
    ticks: Mapping[str, float],
) -> dict[str, Any]:
    """Apply the 09:20 conditions; largest gap first; at most `sized.names`."""
    from eulerlab.broker.angel_check import best

    ranked: list[tuple[float, str, dict[str, Any]]] = []
    skipped: dict[str, int] = {"no quote": 0, "small gap": 0, "filing": 0, "spread": 0, "tick": 0}
    skipped["size"] = 0
    for symbol, prev in prev_close.items():
        row = quotes.get(symbol)
        opened = ((row or {}).get("ohlc") or {}).get("open")
        if not row or not isinstance(opened, (int, float)) or opened <= 0 or prev <= 0:
            skipped["no quote"] += 1
            continue
        gap = opened / prev - 1.0
        if abs(gap) < GAP:
            skipped["small gap"] += 1
            continue
        if symbol in filed:
            skipped["filing"] += 1
            continue
        bid, ask = best(row, "buy"), best(row, "sell")
        last = row.get("last_price")
        if not bid or not ask or not isinstance(last, (int, float)) or last <= 0:
            skipped["no quote"] += 1
            continue
        spread = (ask - bid) / ((ask + bid) / 2) * 1e4
        if spread > MAX_SPREAD_BPS:
            skipped["spread"] += 1
            continue
        tick = ticks.get(symbol, 0.0)
        if tick <= 0 or not (on_grid(bid, tick) and on_grid(ask, tick)):
            skipped["tick"] += 1  # no order can be priced for it
            continue
        side = -1 if gap > 0 else 1  # against the gap
        ranked.append(
            (
                -abs(gap),
                symbol,
                {
                    "symbol": symbol,
                    "side": side,
                    "gap": round(gap, 5),
                    "prev_close": prev,
                    "official_open": float(opened),
                    "last": float(last),
                    "bid": bid,
                    "ask": ask,
                    "spread_bps": round(spread, 1),
                    "tick": tick,
                    "band": _band(row),
                },
            )
        )
    ranked.sort(key=lambda x: (x[0], x[1]))
    rows = [r for _, _, r in ranked]
    picks, too_dear = allocate(rows, sized)
    skipped["size"] = too_dear
    return {"picks": picks, "passed": len(rows), "ranked": rows, "skipped": skipped}


def allocate(
    ranked: Sequence[Mapping[str, Any]], sized: Sizing
) -> tuple[list[dict[str, Any]], int]:
    """Size the ranked names: the first `sized.names` whose one share fits `per_name`,
    each bought or shorted at the touch. Returns (positions, names skipped as too dear)."""
    out: list[dict[str, Any]] = []
    too_dear = 0
    for row in ranked:
        if len(out) >= sized.names:
            break
        price = float(row["bid"] if row["side"] < 0 else row["ask"])
        quantity = math.floor(sized.per_name / price)
        if quantity < 1:
            too_dear += 1
            continue
        notional = quantity * price
        out.append(
            {
                **row,
                "price": price,
                "quantity": quantity,
                "notional": round(notional, 2),
                "est_cost": round(round_trip_cost(price, price, quantity), 2),
            }
        )
    return out, too_dear


def _band(quote: Mapping[str, Any]) -> tuple[float, float] | None:
    """The day's price band, when the quote states one."""
    low, high = quote.get("lower_circuit_limit"), quote.get("upper_circuit_limit")
    if isinstance(low, (int, float)) and isinstance(high, (int, float)) and 0 < low < high:
        return float(low), float(high)
    return None


def client_order_id(session: date, symbol: str, seq: int) -> str:
    from eulerlab.backtest.events import client_order_id as coid

    return coid(BOOK_ID, session, symbol, seq)


def angel_desk() -> LiveDesk:
    """The real desk. Only the owner of `book_lock` may build it: it writes the journal."""
    return AngelDesk(BOOK_ID, ROOT / "orders.jsonl", _switch())


def on_wait() -> None:
    """Called in every wait. The trader puts its heartbeat here."""


def _sleep(seconds: float) -> None:
    on_wait()
    clock.sleep(seconds)


def _stamp() -> str:
    return now_ist().isoformat()


def _age(row: Mapping[str, Any]) -> float:
    """Seconds since the row's order was sent."""
    return (now_ist() - datetime.fromisoformat(row["sent_at"])).total_seconds()


def _send(desk: LiveDesk, coid: str, session: date, symbol: str, signed: int, **kw: Any) -> Any:
    """Send, and describe what happened. `signed` shares: buy above zero, sell below."""
    started = clock.monotonic()
    row: dict[str, Any] = {"symbol": symbol, "coid": coid, "sent_at": _stamp()}
    try:
        row.update(desk.send(coid, session, symbol, signed > 0, abs(signed), **kw))
    except Exception as exc:  # the kill switch, or the governor gave up
        row.update(event="not sent", detail=f"{type(exc).__name__}: {exc}")
    row["send_ms"] = round((clock.monotonic() - started) * 1000)
    row["limit"] = kw["price"]
    return row


def enter(
    session: date,
    desk: LiveDesk | AngelReader,
    *,
    send: bool,
    root: Path = ROOT,
    filings: Callable[[date, date, Iterable[str]], frozenset[str]] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """The 09:20 step. With `send=False` it is a dry run: same picks, no orders."""
    path = day_dir(session, root) / ("open.json" if send else "dry_run.json")

    def stopped(status: str, why: str = "") -> dict[str, Any]:
        body = {"status": status, "why": why} if why else {"status": status}
        write(path, body)
        return body

    settings = settings or armed_for(session, root)
    if settings is None:
        return stopped("not armed")
    if send and (left := disk.free_gb(root)) < disk.TRADE_GB:
        return stopped("disk almost full", f"{left:.1f} GB free")
    sized = size(settings)
    planned = read(day_dir(session, root) / "plan.json")
    if planned.get("status") != "ok":
        return stopped("no plan", planned.get("why", "no watchlist for this session"))
    symbols = sorted(planned["prev_close"])
    step = "no filings list"
    try:
        prev = date.fromisoformat(planned["data_through"])
        filed = (filings or filed_symbols)(prev, session, symbols)
        step = "no tick sizes"
        ticks = desk.ticks(symbols)
        step = "no quotes"
        quotes = desk.quotes(symbols)
    except Exception as exc:
        return stopped(step, f"{type(exc).__name__}: {str(exc)[:200]}")
    chosen = pick(planned["prev_close"], quotes, filed, sized, ticks)
    cap = load_execution().entry_cap_bps
    for p in chosen["picks"]:
        p["limit"] = through_touch(
            buy=p["side"] > 0, bid=p["bid"], ask=p["ask"], tick=p["tick"], cap_bps=cap
        )
    body: dict[str, Any] = {
        "status": "dry run",
        "session": session.isoformat(),
        "at": now_ist().isoformat(timespec="seconds"),
        "sizing": {"names": sized.names, "per_name": sized.per_name},
        "filed_today": len(filed),
        **chosen,
        "orders": [],
    }
    if not send or not isinstance(desk, LiveDesk):
        write(path, body)
        return body
    # On disk before the first send: a restart then sees an entry under way and
    # finishes it, instead of starting a second one.
    body["status"] = "entering"
    body["orders"] = [
        {"symbol": p["symbol"], "coid": client_order_id(session, p["symbol"], 0)}
        for p in chosen["picks"]
    ]
    write(path, body)
    for i, p in enumerate(chosen["picks"]):
        row = _send(
            desk,
            body["orders"][i]["coid"],
            session,
            p["symbol"],
            p["side"] * p["quantity"],
            price=p["limit"],
        )
        body["orders"][i] = row
        write(path, body)
        log(session, "entry", root, side=p["side"], quantity=p["quantity"], sent=row)
        if row["event"] == "not sent":
            break
    deadline = clock.monotonic() + ENTRY_WAIT + 10.0
    while not settle(session, desk, settings, root=root):
        if clock.monotonic() >= deadline or _tripped():
            break  # the next tick carries on
        _sleep(0.5)
    return read(path)


def settle(session: date, desk: LiveDesk, settings: Settings, *, root: Path = ROOT) -> bool:
    """Follow the entries to their end and rest a stop behind each fill. One pass;
    True when all are done. Safe to run again after a restart."""
    path = day_dir(session, root) / "open.json"
    body = read(path)
    if body.get("status") != "entering":
        return True
    picks = {p["symbol"]: p for p in body["picks"]}
    for row in body["orders"]:
        if row.get("settled"):
            continue
        coid = row["coid"]
        if desk.state(coid) is None:
            row.update(event="not sent", detail="its turn never came", settled=True)
            continue
        if "sent_at" not in row:  # sent, then the process died before writing it down
            row.update(event="found after a restart", sent_at=_stamp())
        row["view"] = desk.order(coid) or row.get("view")
        if desk.working(coid) and _age(row) > ENTRY_WAIT:
            row["view"] = desk.cancel(coid) or row["view"]
        if desk.working(coid):
            continue
        row["settled"] = _protect(session, desk, settings, picks[row["symbol"]], row, root)
    done = all(row.get("settled") for row in body["orders"])
    if done:
        body["status"] = "sent"
    write(path, body)
    return done


def _protect(
    session: date,
    desk: LiveDesk,
    settings: Settings,
    pick_: Mapping[str, Any],
    row: dict[str, Any],
    root: Path,
) -> bool:
    """Rest a stop behind a finished entry. True once the broker has answered for it.

    It sits where this name alone would lose the day's cap. `watch` closes the
    book at or before that, so the stop only acts when this process cannot.
    """
    symbol = row["symbol"]
    if "stop" not in row:
        held = desk.net(session).get(symbol, 0)
        if not held:
            return True
        fills = desk.fills(session)[symbol]
        long = held > 0
        entry = fills["paid"] / fills["bought"] if long else fills["received"] / fills["sold"]
        trigger, limit = stop_for(
            long=long,
            entry=entry,
            distance=min(settings.loss_cap / abs(held), MAX_STOP * entry),
            tick=pick_["tick"],
            slack_bps=load_execution().stop_slack_bps,
            band=pick_.get("band"),
        )
        coid = client_order_id(session, symbol, STOP_SEQ)
        row["stop"] = {
            **_send(desk, coid, session, symbol, -held, price=limit, trigger=trigger, reduces=True),
            "trigger": trigger,
        }
        log(session, "stop", root, sent=row["stop"])
        if not desk.working(coid):
            return True  # refused: `guard` closes the name
    stop = row["stop"]
    stop["view"] = desk.order(stop["coid"]) or stop.get("view")
    # Angel takes an order first and refuses it a moment later in the book, so
    # "sent" is not yet an answer.
    return desk.state(stop["coid"]) not in (OrderState.SENT, OrderState.UNKNOWN)


# --- the day: watch, exit ---------------------------------------------------------------------


def pnl(session: date, desk: LiveDesk, root: Path = ROOT) -> dict[str, Any]:
    """Mark the book: the broker's fills from the journal, last price from a quote.
    Costs are estimated (brokerage both legs, STT, exchange, GST, stamp), A-131."""
    fills = desk.fills(session)
    held = desk.net(session)
    quotes = desk.quotes(sorted(held)) if held else {}
    rows: list[dict[str, Any]] = []
    unmarked: list[str] = []
    for symbol, f in sorted(fills.items()):
        net = held.get(symbol, 0)
        mark = (quotes.get(symbol) or {}).get("last_price") if net else 0.0
        if not isinstance(mark, (int, float)) or (net and mark <= 0):
            unmarked.append(symbol)
            continue
        opened = read(day_dir(session, root) / "open.json").get("picks", [])
        side = next((p["side"] for p in opened if p["symbol"] == symbol), 1 if net > 0 else -1)
        quantity = int(max(f["bought"], f["sold"]))
        entry = (f["paid"] if side > 0 else f["received"]) / quantity
        closing = f["received"] if side > 0 else f["paid"]
        out = (closing + abs(net) * float(mark)) / quantity
        gross = side * (out - entry) * quantity
        cost = round_trip_cost(entry, out, quantity)
        rows.append(
            {
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "entry": round(entry, 4),
                "mark": round(out, 4),
                "closed": not net,
                "held": net,
                "notional": round(abs(net) * float(mark), 2),
                "gross": round(gross, 2),
                "costs": round(cost, 2),
                "net": round(gross - cost, 2),
            }
        )
    return {"rows": rows, "net": round(sum(r["net"] for r in rows), 2), "unmarked": unmarked}


# ASSUMPTION: A-131 — Angel intraday brokerage ₹20 or 0.1% per executed order, min ₹5
# (angelone.in support page, 2026-11-09); STT 0.025% on the sell; NSE transaction
# 0.00297%; SEBI ₹10 a crore; GST 18% on brokerage and fees; stamp 0.003% on the buy.
def round_trip_cost(entry: float, exit_: float, quantity: int) -> float:
    buy, sell = entry * quantity, exit_ * quantity
    brokerage = sum(min(20.0, max(5.0, v * 0.001)) for v in (buy, sell))
    exchange = (buy + sell) * 0.0000297
    sebi = (buy + sell) * 1e-6
    return (
        brokerage
        + sell * 0.00025
        + exchange
        + sebi
        + 0.18 * (brokerage + exchange + sebi)
        + buy * 0.00003
    )


def _exit_limit(quote: Mapping[str, Any], buy: bool, tick: float, attempt: int) -> float | None:
    """The price of an exit, wider with each attempt. None when there is no price at all."""
    from eulerlab.broker.angel_check import best

    last = quote.get("last_price")
    last = float(last) if isinstance(last, (int, float)) and last > 0 else None
    bid, ask = best(quote, "buy") or last, best(quote, "sell") or last
    if bid is None or ask is None:
        return None
    cap = load_execution().exit_cap_bps * min(attempt, 4)
    price = through_touch(buy=buy, bid=bid, ask=ask, tick=tick, cap_bps=cap)
    band = _band(quote)
    return price if band is None else min(max(price, band[0]), band[1])


def _exit_name(
    session: date,
    desk: LiveDesk,
    row: Mapping[str, Any],
    pick_: Mapping[str, Any],
    exits: list[dict[str, Any]],
    at_broker: int,
    quote: Mapping[str, Any],
    root: Path,
) -> bool:
    """One pass at closing one name. True when nothing of it is held or working.

    Never two orders at once that could both close it: the last exit must be
    finished, and the entry and the stop cancelled, before the next exit goes.
    """
    symbol = row["symbol"]
    mine = [e for e in exits if e["symbol"] == symbol]
    if mine and desk.working(mine[-1]["coid"]):
        last = mine[-1]
        last["view"] = desk.order(last["coid"]) or last.get("view")
        if desk.working(last["coid"]) and _age(last) > EXIT_WAIT:
            last["view"] = desk.cancel(last["coid"]) or last["view"]
        if desk.working(last["coid"]):
            return False
    others = [row["coid"], *([row["stop"]["coid"]] if "stop" in row else [])]
    others = [c for c in others if desk.working(c)]
    for coid in others:
        desk.order(coid)
    held = desk.net(session).get(symbol, 0)
    limit = None
    if held:
        refused = 0
        for e in reversed(mine):
            if desk.state(e["coid"]) not in (OrderState.REJECTED, OrderState.UNSENT):
                break
            refused += 1
        if refused and _age(mine[-1]) < min(30.0, 2.0**refused):
            return False  # refused a moment ago: do not hammer the broker
        limit = _exit_limit(quote, held < 0, pick_["tick"], len(mine) + 1)
        if limit is None:
            return False  # no price: leave the stop where it is and look again
    for coid in others:
        if desk.working(coid):
            desk.cancel(coid)
    if any(desk.working(c) for c in others):
        return False
    held = desk.net(session).get(symbol, 0)  # the cancel may have lost to a fill
    if not held:
        return True
    quantity = min(abs(held), abs(at_broker)) if held * at_broker > 0 else 0
    if not quantity or limit is None:
        return False
    signed = -quantity if held > 0 else quantity
    coid = client_order_id(session, symbol, len(mine) + 1)
    sent = _send(desk, coid, session, symbol, signed, price=limit, reduces=True)
    exits.append(sent)
    log(session, "exit", root, quantity=signed, sent=sent)
    return False


def exit_all(
    session: date,
    desk: LiveDesk,
    reason: str,
    *,
    root: Path = ROOT,
    only: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Close what this book holds (or the names in `only`), pass after pass, until
    flat or `EXIT_LOOP` runs out. Run it again and it closes only what is left."""
    folder = day_dir(session, root)
    path = folder / "close.json"
    body = read(path) or {"session": session.isoformat(), "orders": [], "reasons": []}
    if not body["reasons"] or body["reasons"][-1]["why"] != reason:
        body["reasons"].append({"at": _stamp(), "why": reason})
    opened = read(folder / "open.json")
    picks = {p["symbol"]: p for p in opened.get("picks", [])}
    rows = {o["symbol"]: o for o in opened.get("orders", [])}
    wanted = set(rows) if only is None else set(only)
    gone = body.setdefault("closed_elsewhere", [])
    missing = body.setdefault("missing_since", {})
    deadline = clock.monotonic() + EXIT_LOOP
    left = sorted(wanted - set(gone))
    while left:
        try:
            at_broker = desk.positions()
            quotes = desk.quotes(left)
            body.pop("error", None)
        except Exception as exc:
            body["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"  # the stops stay in place
        else:
            for symbol in list(left):
                seen = at_broker.get(symbol, 0)
                if _exit_name(
                    session,
                    desk,
                    rows[symbol],
                    picks[symbol],
                    body["orders"],
                    seen,
                    quotes.get(symbol) or {},
                    root,
                ):
                    left.remove(symbol)
                elif seen or not desk.net(session).get(symbol):
                    missing.pop(symbol, None)
                elif _age({"sent_at": missing.setdefault(symbol, _stamp())}) >= BROKER_FLAT:
                    gone.append(symbol)
                    left.remove(symbol)
        write(path, body)
        if not left or clock.monotonic() >= deadline:
            break
        _sleep(0.5)
    body["still_held"] = {s: q for s, q in desk.net(session).items() if s not in gone}
    working = [o["symbol"] for o in rows.values() if desk.working(o["coid"])]
    if not body["still_held"] and not working:
        body["status"] = "flat"
    else:
        body["status"] = "positions still open" if only is None else "part closed"
    began = datetime.fromisoformat(body["reasons"][0]["at"])
    if left and not body.get("told") and (now_ist() - began).total_seconds() > 60:
        body["told"] = True
        _tell(f"{BOOK_ID}: still trying to close {', '.join(left)}. Check the Angel app.")
    write(path, body)
    return body


def guard(session: date, desk: LiveDesk, *, root: Path = ROOT) -> list[str]:
    """Follow the resting stops; close any name held without one. Returns those names.

    A name the broker has shown as flat for `BROKER_FLAT` seconds was closed by
    someone else; it is handed over too, so its stop is cancelled. Left resting,
    that stop would open a new position.
    """
    path = day_dir(session, root) / "open.json"
    body = read(path)
    held = desk.net(session)
    gone = read(day_dir(session, root) / "close.json").get("closed_elsewhere", [])
    at_broker = desk.positions() if held else {}
    bare = []
    for row in body.get("orders", []):
        if not row.get("settled") or row["symbol"] in gone:
            continue
        stop = row.get("stop")
        if stop and desk.working(stop["coid"]):
            stop["view"] = desk.order(stop["coid"]) or stop.get("view")
            held = desk.net(session)
        if not held.get(row["symbol"]):
            continue
        if at_broker.get(row["symbol"]):
            row.pop("unseen", None)
        else:
            row.setdefault("unseen", {"sent_at": _stamp()})
        closed = "unseen" in row and _age(row["unseen"]) >= BROKER_FLAT
        if closed or not (stop and desk.working(stop["coid"])):
            bare.append(row["symbol"])
    write(path, body)
    if bare:
        exit_all(
            session,
            desk,
            "no stop at the broker, or closed there by someone else",
            root=root,
            only=bare,
        )
    return bare


def watch(
    session: date, desk: LiveDesk, settings: Settings, *, root: Path = ROOT
) -> dict[str, Any]:
    """Mark the book. At the loss cap, or at any of the kill switch's own limits
    (`config/killswitch.yaml`), trip the switch and close everything."""
    from eulerlab.oms.killswitch import DayState

    guard(session, desk, root=root)
    marked = pnl(session, desk, root)
    marked["at"] = now_ist().isoformat(timespec="seconds")
    marked["loss_cap"] = settings.loss_cap
    switch = _switch()
    if marked["net"] <= -settings.loss_cap:
        why = (
            f"{BOOK_ID}: day loss ₹{-marked['net']:,.0f} reached the cap ₹{settings.loss_cap:,.0f}"
        )
        switch.trip(why, by="live_money")
    switch.check(
        DayState(
            unrealised_pnl=marked["net"],
            largest_position_notional=max((r["notional"] for r in marked["rows"]), default=0.0),
            **desk.activity(session),
        )
    )
    if switch.is_tripped():
        marked["stopped"] = switch.reason()
        _tell(f"{BOOK_ID}: kill switch tripped, closing everything. {marked['stopped']}")
        exit_all(session, desk, marked["stopped"], root=root)
    write(day_dir(session, root) / "watch.json", marked)
    return marked


def kill(
    reason: str,
    desk_factory: Callable[[], LiveDesk] = angel_desk,
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    """The operator's button: trip the switch, close today's positions, disarm.

    The trader does the closing when it runs, within a second or two. When it
    does not, this call takes the book and closes it itself.
    """
    if disk.free_gb(root) < disk.TRADE_GB:
        disk.Reserve(root).release()  # the exits must be written down before they are sent
    _switch().trip(reason, by="operator (workbench)")
    session = now_ist().date()
    out: dict[str, Any] = {"tripped": True}
    with book_lock(root) as mine:
        if not mine:
            out["closing"] = (
                "the trading process is closing the book now"
                if trader(root)["alive"]
                else "the trading process is not answering: square off in the Angel app NOW"
            )
            return out
        if read(day_dir(session, root) / "open.json").get("orders"):
            out["exit"] = exit_all(session, desk_factory(), reason, root=root)
        if not holding(root):
            out["deploy"] = disarm(reason, root=root)
    return out


# --- when a file of the open book is lost -----------------------------------------------------


def sent_today(session: date, root: Path) -> dict[str, dict[str, Any]]:
    """Every order this book has sent for `session`, by client order id: from the order
    journal, which is written before each send and so knows what no other file does."""
    found: dict[str, dict[str, Any]] = {}
    for entry in Journal(root / "orders.jsonl").read():
        if (
            entry.event is Event.CREATED
            and entry.detail.get("signal_day") == session.isoformat()
            and entry.detail.get("strategy_id") == BOOK_ID
        ):
            found[entry.client_order_id] = {**entry.detail, "at": entry.at}
    return found


def rebuild(
    session: date, orders: Mapping[str, Mapping[str, Any]], desk: LiveDesk, root: Path
) -> dict[str, Any]:
    """Write `open.json` again from the journal. Marked "entering", so `settle` looks at
    each entry and its stop once more; both carry the same ids, so neither is sent twice."""
    symbols = sorted({str(o["symbol"]) for o in orders.values()})
    ticks = desk.ticks(symbols)
    picks, rows = [], []
    for symbol in symbols:
        coid = client_order_id(session, symbol, 0)
        if coid not in orders:
            continue
        side = 1 if orders[coid]["side"] == Side.BUY.value else -1
        picks.append({"symbol": symbol, "side": side, "tick": ticks[symbol], "band": None})
        rows.append({"symbol": symbol, "coid": coid, "sent_at": orders[coid]["at"]})
    body = {
        "status": "entering",
        "session": session.isoformat(),
        "rebuilt_at": _stamp(),
        "picks": picks,
        "orders": rows,
    }
    write(day_dir(session, root) / "open.json", body)
    log(session, "open.json was lost; rebuilt from the order journal", root, symbols=symbols)
    _tell(f"{BOOK_ID}: the record of today's positions was lost and has been rebuilt.")
    return body


def _book(session: date, desk_factory: Callable[[], LiveDesk], root: Path) -> dict[str, Any]:
    """`open.json`, rebuilt first when it is lost and orders are out."""
    path = day_dir(session, root) / "open.json"
    try:
        body = load(path)
    except Damaged:
        body = {}
    if body.get("status"):
        return body
    orders = sent_today(session, root)
    return rebuild(session, orders, desk_factory(), root) if orders else {}


def _deploy_lost(today: date, desk_factory: Callable[[], LiveDesk], root: Path) -> str:
    """`deploy.json` is unreadable or gone. Without it nothing says how much may be lost,
    so what the book holds is closed; with nothing sent today there is nothing to do."""
    if not sent_today(today, root):
        return "idle"
    _book(today, desk_factory, root)
    why = "the deploy file was lost"
    if exit_all(today, desk_factory(), why, root=root)["status"] != "flat":
        return "exited"
    stopped = {"status": "stopped", "for_session": today.isoformat(), "stopped_why": why}
    write(root / "deploy.json", stopped)
    _tell(f"{BOOK_ID}: {why}, so today's positions were closed.")
    return "stopped"


# --- the clock --------------------------------------------------------------------------------


def tick(
    at: datetime | None = None,
    *,
    root: Path = ROOT,
    desk_factory: Callable[[], LiveDesk] = angel_desk,
) -> str:
    """One step of the armed deploy, chosen by the time. Safe to call every second."""
    at = at or now_ist()
    try:
        deploy = load(root / "deploy.json")
    except Damaged:
        deploy = {}
    if not deploy.get("status"):
        return _deploy_lost(at.date(), desk_factory, root)
    if deploy["status"] != "armed":
        return "idle"
    session = date.fromisoformat(deploy["for_session"])
    settings = Settings.model_validate(deploy["settings"])
    folder = day_dir(session, root)
    if at.date() > session:
        disarm("the session passed", root=root)
        return "expired"
    now = at.time()
    if read(folder / "plan.json").get("status") != "ok":
        if data_ready_for(session) and (at.date() < session or now < ENTER_AT):
            plan(session, size(settings).per_name, root=root)
            return "planned"
        if at.date() < session:
            return "waiting for tonight's data"
    if at.date() < session:
        return "armed"
    tripped = _tripped()
    opened = _book(session, desk_factory, root)
    if not opened:
        if tripped:
            disarm("the kill switch was tripped before the entry", root=root)
            return "stopped"
        if now < ENTER_AT:
            if now >= PREPARE_AT:
                _prepare(session, now, desk_factory, root)
            return "waiting for 09:20"
        if now < ENTER_UNTIL:
            early = read(folder / "ready.json").get("filed")
            enter(
                session,
                desk_factory(),
                send=True,
                root=root,
                settings=settings,
                filings=None if early is None else lambda *_: frozenset(early),
            )
            return "entered"
        write(folder / "open.json", {"status": "missed", "why": f"no entry by {ENTER_UNTIL}"})
        disarm("missed the 09:20 entry", root=root)
        return "missed"
    if not opened.get("orders"):
        if now >= EXIT_AT:
            disarm("session over, nothing traded", root=root)
        return "nothing open"
    closing = read(folder / "close.json").get("status")
    if tripped or now >= EXIT_AT or closing == "positions still open":
        why = f"kill switch: {_switch().reason()}" if tripped else "15:10 exit"
        if closing == "flat" and not tripped:
            disarm("session done", root=root)
            return "done"
        if exit_all(session, desk_factory(), why, root=root)["status"] == "flat" and tripped:
            disarm(why, root=root)
        return "exited"
    desk = desk_factory()
    if not settle(session, desk, settings, root=root):
        return "entering"
    last = read(folder / "watch.json").get("at", "")
    if last and (_naive(at) - _naive(datetime.fromisoformat(last))).total_seconds() < WATCH_EVERY:
        return "holding"
    watch(session, desk, settings, root=root)
    return "watched"


def _prepare(session: date, now: time, desk_factory: Callable[[], LiveDesk], root: Path) -> None:
    """Do the slow lookups before 09:20. What fails here is tried again at the entry,
    which fails closed; so an error is only written down."""
    folder = day_dir(session, root)
    planned, ready = read(folder / "plan.json"), read(folder / "ready.json")
    if planned.get("status") != "ok" or (ready.get("tried") and _age(ready["tried"]) < 30):
        return
    try:
        if "desk" not in ready:
            desk_factory().prepare(sorted(planned["prev_close"]))
            ready["desk"] = _stamp()
        elif "filed" not in ready and now >= FILINGS_AT:
            prev = date.fromisoformat(planned["data_through"])
            ready["filed"] = sorted(filed_symbols(prev, session, sorted(planned["prev_close"])))
        else:
            return
        ready.pop("tried", None)
    except Exception as exc:
        ready["tried"] = {"sent_at": _stamp(), "why": f"{type(exc).__name__}: {str(exc)[:200]}"}
    write(folder / "ready.json", ready)


TRADER_FRESH = 60.0
"""Seconds. The trader beats every second while a book is armed for today, every 20
otherwise; the dead-man switch acts at 120 (`oms/deadman.STALE`)."""


def beat(last: str, root: Path = ROOT) -> None:
    """The trader's sign of life: read by the dead-man switch and the workbench."""
    write(root / "heartbeat.json", {"at": now_ist().isoformat(timespec="seconds"), "last": last})


def trader(root: Path = ROOT) -> dict[str, Any]:
    """Is the trading process running, and what did it last do?"""
    seen = read(root / "heartbeat.json")
    if not seen.get("at"):
        return {"alive": False, "last": "never started"}
    age = (now_ist() - datetime.fromisoformat(seen["at"])).total_seconds()
    return {"alive": age <= TRADER_FRESH, "last": seen.get("last", ""), "age_s": round(age)}


# --- what the workbench shows -----------------------------------------------------------------


def what_if(settings: Settings, *, root: Path = ROOT) -> dict[str, Any]:
    """The positions `settings` would hold on the latest dry run's or entry's quotes."""
    sized = size(settings)
    for folder in sorted((d for d in root.glob("20*") if d.is_dir()), reverse=True):
        for name in ("open", "dry_run"):
            body = read(folder / f"{name}.json")
            if "ranked" in body:
                positions, too_dear = allocate(body["ranked"], sized) if sized.names else ([], 0)
                return {
                    "from": f"{name.replace('_', ' ')} of {folder.name} at {str(body.get('at', ''))[11:16]}",
                    "passed": len(body["ranked"]),
                    "too_dear": too_dear,
                    "positions": positions,
                    "exposure_used": round(sum(p["notional"] for p in positions), 2),
                    "est_cost": round(sum(p["est_cost"] for p in positions), 2),
                }
    return {"from": "", "positions": [], "why": "no dry run yet: press Dry run to see real stocks"}


def status(*, root: Path = ROOT) -> dict[str, Any]:
    switch = _switch()
    deploy = read(root / "deploy.json")
    session = (
        date.fromisoformat(deploy["for_session"]) if deploy.get("for_session") else now_ist().date()
    )
    today = now_ist().date()
    days = {}
    for day in sorted({session, today}):
        folder = day_dir(day, root)
        days[day.isoformat()] = {
            name: read(folder / f"{name}.json")
            for name in ("plan", "dry_run", "open", "watch", "close")
            if (folder / f"{name}.json").exists()
        }
        for body in days[day.isoformat()].values():
            body.pop("prev_close", None)  # 400 names the panel does not show
    runner = trader(root)
    return {
        "strategy": STRATEGY,
        "deploy": deploy,
        "kill_switch": {"tripped": switch.is_tripped(), "reason": switch.reason()},
        "clock": runner["last"] if runner["alive"] else "NOT RUNNING: start `make live-trader`",
        "trader": runner,
        "now_ist": now_ist().isoformat(timespec="seconds"),
        "days": days,
    }


def main(argv: Sequence[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="H-0194 real-money book (ADR-162).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    dry = sub.add_parser("dry-run", help="plan + picks on live quotes now; sends nothing")
    dry.add_argument("--capital", type=float, required=True)
    dry.add_argument("--leverage", type=float, default=1.0)
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.cmd == "status":
        print(json.dumps(status(), indent=2, default=str))
        return 0
    body = dry_run(Settings(capital=args.capital, leverage=args.leverage, loss_cap=1.0))
    print(json.dumps(body, indent=2, default=str))
    return 0


def dry_run(
    settings: Settings, *, root: Path = ROOT, desk_factory: Callable[[], AngelReader] = AngelReader
) -> dict[str, Any]:
    """Today's picks as if armed: the watchlist from the last session's data, today's open
    from live quotes, today's filings. Sends nothing. Writes `dry_run.json`."""
    today = now_ist().date()
    session = today if is_session(today) else next_session(now_ist())
    sized = size(settings)
    if sized.refused:
        return {"status": "refused", "why": sized.refused}
    planned = plan(session, sized.per_name, root=root)
    if planned.get("status") != "ok":
        return planned
    if session != today or now_ist().time() < MARKET_OPEN:
        return {
            "status": "planned",
            "why": "the market has not opened; picks come at 09:20",
            **planned,
        }
    return enter(session, desk_factory(), send=False, root=root, settings=settings)


if __name__ == "__main__":
    raise SystemExit(main())
