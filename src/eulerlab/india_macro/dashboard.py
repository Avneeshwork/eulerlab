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
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro import release, signals
from eulerlab.india_macro.store import DERIVED, all_rows

# ASSUMPTION: RBI's target, 4% CPI inflation within 2-6% (A-171).
TARGET, BAND_LOW, BAND_HIGH = 4.0, 2.0, 6.0
HISTORY_POINTS = 36
"""Months (or, for weekly series, observations) behind each sparkline."""
STUDY = DERIVED / "release_moves.json"

GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "inflation",
        "Inflation",
        (
            "cpi_yoy",
            "cpi_food_yoy",
            "cpi_rural_yoy",
            "wpi_yoy",
            "wpi_fuel_power_yoy",
            "wpi_manufactured_yoy",
        ),
    ),
    (
        "growth",
        "Growth",
        (
            "gdp_real_yoy",
            "gfcf_real_yoy",
            "pfce_real_yoy",
            "iip_yoy",
            "iip_manufacturing_yoy",
            "iip_capital_goods_yoy",
            "iip_consumer_durables_yoy",
            "diesel_demand_yoy",
            "petrol_demand_yoy",
        ),
    ),
    (
        "money",
        "Money & rates",
        ("repo_rate", "tbill_91d", "bank_credit_yoy", "deposit_growth_yoy", "m3_yoy"),
    ),
    ("external", "External", ("fx_reserves_usd", "rbi_net_usd_purchase", "trade_balance")),
)

SECTORS: dict[str, str] = {
    "cpi_yoy": "Rate-sensitive: banks, NBFCs, real estate, autos",
    "cpi_food_yoy": "Rural demand, FMCG, agri inputs",
    "cpi_rural_yoy": "Rural demand: two-wheelers, FMCG, tractors",
    "wpi_yoy": "Input costs for manufacturers",
    "wpi_fuel_power_yoy": "Oil marketing, airlines, paints, chemicals",
    "wpi_manufactured_yoy": "Pricing power of manufacturers",
    "gdp_real_yoy": "Broad market earnings",
    "gfcf_real_yoy": "Capital goods, cement, steel, infra",
    "pfce_real_yoy": "Consumer staples and discretionary",
    "iip_yoy": "Industrials",
    "iip_manufacturing_yoy": "Manufacturing",
    "iip_capital_goods_yoy": "Capital goods, engineering",
    "iip_consumer_durables_yoy": "Consumer durables, electronics",
    "diesel_demand_yoy": "Logistics, commercial vehicles, OMCs",
    "petrol_demand_yoy": "Two-wheelers, passenger vehicles, OMCs",
    "repo_rate": "Banks, NBFCs, housing finance, real estate",
    "tbill_91d": "Short-term funding costs: NBFCs",
    "bank_credit_yoy": "Banks and NBFCs: loan growth",
    "deposit_growth_yoy": "Banks: funding and margins",
    "m3_yoy": "System liquidity",
    "fx_reserves_usd": "Rupee stability: importers, IT exporters",
    "rbi_net_usd_purchase": "Rupee: RBI buying dollars holds it down",
    "trade_balance": "Rupee and current account",
}
"""Which stocks a signal is usually read for. Context for the reader, written by
hand (A-172); none of these links has been tested here."""

CALENDAR: tuple[tuple[str, str, str, str], ...] = (
    ("CPI", "cpi", "2024", "cpi_yoy"),
    ("WPI", "wpi", "2022-23", "wpi_yoy"),
    ("IIP", "iip", "2022-23", "iip_yoy"),
    ("GDP", "nas", "2022-23", "gdp_real_yoy"),
    ("Fuel demand", "ppac", "", "diesel_demand_yoy"),
)


def _months_after(period: str, months: int) -> tuple[int, int]:
    year, month = int(period[:4]), int(period[5:7])
    index = year * 12 + month - 1 + months
    return index // 12, index % 12 + 1


def upcoming(now: datetime, *, days: int = 35, root: Path = DERIVED) -> list[dict[str, str]]:
    """Releases due from `now` to `days` ahead, by the release calendar.

    The next period of each dataset after the newest one held, plus RBI's
    weekly statistics every Friday. Policy meeting dates are not here: RBI
    announces them a year ahead in a press release this module does not read.
    """
    out: list[dict[str, str]] = []
    horizon = now + timedelta(days=days)
    held = signals.snapshot(as_of=now, names=[c[3] for c in CALENDAR], root=root)
    for label, dataset, base, name in CALENDAR:
        item = held.get(name, {})
        if not item.get("available"):
            continue
        step = 3 if dataset == "nas" else 1
        for ahead in (step, 2 * step):
            year, month = _months_after(str(item["period"]), ahead)
            due = release.release_time(dataset, base, year, month)
            if now < due <= horizon:
                out.append(
                    {
                        "release": label,
                        "period": f"{year:04d}-{month:02d}",
                        "due": due.isoformat(),
                        "signal": name,
                    }
                )
    day = now.astimezone(release.IST).date()
    while datetime.combine(day, release.AFTER_CLOSE, tzinfo=release.IST) <= horizon:
        friday = day + timedelta(days=(4 - day.weekday()) % 7)
        due = datetime.combine(friday, release.AFTER_CLOSE, tzinfo=release.IST)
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
    return sorted(out, key=lambda r: (r["due"], r["release"]))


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


def payload(now: datetime, *, root: Path = DERIVED, names: Sequence[str] = ()) -> dict[str, Any]:
    """The whole tab, as of `now`."""
    if not all_rows(root):
        return {
            "available": False,
            "reason": "the India macro store is empty: run `make india-macro`",
        }
    snap = signals.snapshot(as_of=now, names=names, root=root)
    groups = []
    for key, label, members in GROUPS:
        cards = []
        for name in members:
            item = snap.get(name)
            if item is None:
                continue
            cards.append(
                {
                    "name": name,
                    **item,
                    "sectors": SECTORS.get(name, ""),
                    "history": _history(name, now, root)
                    if item.get("available")
                    else {"periods": [], "values": []},
                }
            )
        groups.append({"key": key, "label": label, "cards": cards})
    return {
        "available": True,
        "as_of": now.astimezone(release.IST).isoformat(),
        "regime": regime(snap),
        "groups": groups,
        "upcoming": upcoming(now, root=root),
        "release_moves": release_moves(root / STUDY.name),
    }
