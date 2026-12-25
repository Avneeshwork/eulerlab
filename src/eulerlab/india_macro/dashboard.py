"""What the dashboard's India → Economy tab shows: signals grouped, a regime read, the release calendar.

Everything comes from `signals` as of the request time, so the page shows only
what was public then. The regime read is description, not a signal: nothing
here has passed the gate. The one fixed reference is RBI's inflation target,
4% CPI with a 2-6% band (the flexible inflation targeting framework, A-171).

`release_moves` adds the study of how much Nifty moves on release days, when
`make india-macro-study` has written it (research 211).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro import on_time, release, signals
from eulerlab.india_macro.store import DERIVED, all_rows
from eulerlab.ingest import rbi

# ASSUMPTION: RBI's target, 4% CPI inflation within 2-6% (A-171).
TARGET, BAND_LOW, BAND_HIGH = 4.0, 2.0, 6.0
HISTORY_POINTS = 400
"""Months (or, for weekly and daily series, observations) behind each chart: ten
years of a monthly series, over a year of a daily one, so the big chart's ranges
have data. Was 120, which left a daily series four months long."""
STUDY = DERIVED / "release_moves.json"


def _months_after(period: str, months: int) -> tuple[int, int]:
    year, month = int(period[:4]), int(period[5:7])
    index = year * 12 + month - 1 + months
    return index // 12, index % 12 + 1


def overdue(
    now: datetime, *, root: Path = DERIVED, holidays: frozenset[date] = frozenset()
) -> list[on_time.Missing]:
    """Releases past their due time and not held, the ones the half-hourly job is asking for.

    The daily power report is left out until it is late: a few hours without
    yesterday's is every day, not news."""
    found = on_time.missing(
        now,
        on_time.newest_held(now, root),
        holidays=holidays,
        decisions=rbi.scheduled_decisions(root / rbi.SCHEDULE.name),
    )
    return [m for m in found if m.late(now) or (m.due <= now and m.release.every != "day")]


def upcoming(
    now: datetime,
    *,
    days: int = 35,
    root: Path = DERIVED,
    holidays: frozenset[date] = frozenset(),
) -> list[dict[str, str]]:
    """Releases due from `now` to `days` ahead, by the release calendar.

    The next period of each dataset after the newest one held, RBI's weekly
    statistics every Friday, and each policy decision RBI's meeting schedule
    names (`rbi.scheduled_decisions`, the last day of each meeting, 10:00 IST).
    """
    out: list[dict[str, str]] = []
    horizon = now + timedelta(days=days)
    dated = [r for r in on_time.RELEASES if r.dataset]
    held = signals.snapshot(as_of=now, names=[r.signal for r in dated], root=root)
    for r in dated:
        item = held.get(r.signal, {})
        if not item.get("available"):
            continue
        step = 3 if r.every == "quarter" else 1
        for ahead in (step, 2 * step):
            year, month = _months_after(str(item["period"]), ahead)
            due = release.release_time(r.dataset, r.base, year, month, holidays)
            if now < due <= horizon:
                out.append(
                    {
                        "release": r.label,
                        "period": f"{year:04d}-{month:02d}",
                        "due": due.isoformat(),
                        "signal": r.signal,
                    }
                )
    # From the last Friday, whose release a holiday may have moved past today.
    day = now.astimezone(release.IST).date() - timedelta(days=6)
    while datetime.combine(day, release.AFTER_CLOSE, tzinfo=release.IST) <= horizon:
        friday = day + timedelta(days=(4 - day.weekday()) % 7)
        out_on = release.next_session(friday, holidays)
        due = datetime.combine(out_on, release.AFTER_CLOSE, tzinfo=release.IST)
        if now < due <= horizon:
            out.append(
                {
                    "release": "RBI weekly statistics",
                    "period": "",
                    "due": due.isoformat(),
                    "signal": "fx_reserves_usd",
                }
            )
        day = friday + timedelta(days=1)
    for decided in rbi.scheduled_decisions(root / rbi.SCHEDULE.name):
        due = datetime.combine(decided, on_time.POLICY_TIME, tzinfo=release.IST)
        if now < due <= horizon:
            out.append(
                {
                    "release": "RBI policy decision",
                    "period": "",
                    "due": due.isoformat(),
                    "signal": "repo_rate",
                }
            )
    return sorted(out, key=lambda row: (row["due"], row["release"]))


def _band(cpi: float | None) -> str:
    if cpi is None:
        return "unknown"
    if cpi > BAND_HIGH:
        return "above"
    if cpi < BAND_LOW:
        return "below"
    return "inside"


def _trend(change: float | None, flat: float = 0.1) -> str:
    if change is None:
        return "unknown"
    return "rising" if change > flat else "falling" if change < -flat else "steady"


def regime(snap: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Four tiles, each a reading with its numbers. Description only."""

    def value(name: str) -> float | None:
        item = snap.get(name, {})
        return float(item["value"]) if item.get("available") else None

    def change(name: str) -> float | None:
        item = snap.get(name, {})
        got = item.get("change_3m") if item.get("available") else None
        return None if got is None else float(got)

    cpi, repo, wpi = value("cpi_yoy"), value("repo_rate"), value("wpi_yoy")
    credit, deposits = value("bank_credit_yoy"), value("deposit_growth_yoy")
    reserves, reserves_3m = value("fx_reserves_usd"), change("fx_reserves_usd")
    return {
        "inflation": {
            "cpi": cpi,
            "band": _band(cpi),
            "trend": _trend(change("cpi_yoy")),
            "target": TARGET,
            "band_low": BAND_LOW,
            "band_high": BAND_HIGH,
            "wpi_minus_cpi": None if cpi is None or wpi is None else round(wpi - cpi, 2),
        },
        "growth": {
            "gdp": value("gdp_real_yoy"),
            "iip": value("iip_yoy"),
            "trend": _trend(change("iip_yoy"), flat=0.5),
            "capex": value("iip_capital_goods_yoy"),
        },
        "money": {
            "repo": repo,
            "real_repo": None if repo is None or cpi is None else round(repo - cpi, 2),
            "credit": credit,
            "deposits": deposits,
            "credit_minus_deposits": None
            if credit is None or deposits is None
            else round(credit - deposits, 2),
        },
        "external": {
            "reserves_usd_bn": None if reserves is None else round(reserves / 1000.0, 1),
            "reserves_3m_usd_bn": None if reserves_3m is None else round(reserves_3m / 1000.0, 1),
            "trend": _trend(reserves_3m, flat=2000.0),
        },
    }


def _history(name: str, now: datetime, root: Path) -> dict[str, list[Any]]:
    held = signals.history(name, as_of=now, root=root)[-HISTORY_POINTS:]
    return {"periods": [p for p, _, _ in held], "values": [round(v, 4) for _, v, _ in held]}


def release_moves(path: Path = STUDY) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return loaded


def _late(m: on_time.Missing, now: datetime) -> dict[str, str]:
    return {
        "release": m.release.label,
        "period": m.period,
        "due": m.due.isoformat(),
        "signal": m.release.signal,
        "status": "late" if m.late(now) else "waiting",
    }


def payload(
    now: datetime,
    *,
    root: Path = DERIVED,
    names: Sequence[str] = (),
    holidays: frozenset[date] = frozenset(),
) -> dict[str, Any]:
    """The whole tab, as of `now`."""
    if not all_rows(root):
        return {
            "available": False,
            "reason": "the India macro store is empty: run `make india-macro`",
        }
    snap = signals.snapshot(as_of=now, names=names, root=root)
    state = on_time.read_state(root)
    groups = []
    order = list(signals.GROUP_LABELS)
    order += sorted({s.group for s in signals.SIGNALS} - set(order))
    for key in order:
        cards = []
        for signal in signals.SIGNALS:
            item = snap.get(signal.name)
            if signal.group != key or item is None:
                continue
            cards.append(
                {
                    "name": signal.name,
                    **item,
                    "label": signal.label or signal.name,
                    "sectors": signal.sectors,
                    "good": signal.good,
                    "history": _history(signal.name, now, root)
                    if item.get("available")
                    else {"periods": [], "values": []},
                }
            )
        if cards:
            groups.append(
                {"key": key, "label": signals.GROUP_LABELS.get(key, key.title()), "cards": cards}
            )
    return {
        "available": True,
        "as_of": now.astimezone(release.IST).isoformat(),
        "regime": regime(snap),
        "groups": groups,
        "overdue": [_late(m, now) for m in overdue(now, root=root, holidays=holidays)],
        "upcoming": upcoming(now, root=root, holidays=holidays),
        "checks": {
            "at": state.get("checked_at"),
            "problems": sorted(state.get("problems", {})),
        },
        "release_moves": release_moves(root / STUDY.name),
    }
