"""`make india-macro-study` — how much the market moves on India's macro release days.

For each release (CPI, WPI, IIP, GDP, fuel demand, RBI's weekly statistics and
policy decisions), every print inside the research window (`constitution.
research_window`, ADR-184) is matched to its **reaction session**: the first
session whose 15:30 close comes after the print became public. On that
session:

* the size of Nifty 50's and Nifty Bank's close-to-close move, against the
  same on every other session (a ratio above 1 means the release day moves
  more than a normal day);
* the same ratio for each NSE sector index (`SECTOR_INDICES`): which sectors
  a release moves (T-4739);
* India VIX's change in points;
* Nifty 50's mean move when the print rose against the one before and when it
  fell (or, for policy, a hike, a cut, a hold), with a t-statistic.

This is description, not a strategy: nothing is traded, no rule is fitted, so
it adds no trial to the ledger. A print's "rose" is against the previous
print, not against a forecast; consensus forecasts are not held (research
004), so this is not a surprise study. Results: research 211, and the
dashboard's Economy tab reads `derived/india_macro/release_moves.json`.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import statistics
from collections.abc import Sequence
from datetime import UTC, date, datetime, time
from itertools import pairwise
from pathlib import Path
from typing import Any

from eulerlab import constitution, market_history
from eulerlab.india_macro import signals
from eulerlab.india_macro.release import IST
from eulerlab.india_macro.store import DERIVED, all_rows

CLOSE = time(15, 30)
RELEASES: tuple[tuple[str, str], ...] = (
    ("CPI", "cpi_yoy"),
    ("WPI", "wpi_yoy"),
    ("IIP", "iip_yoy"),
    ("GDP", "gdp_real_yoy"),
    ("Fuel demand", "diesel_demand_yoy"),
    ("RBI weekly statistics", "fx_reserves_usd"),
    ("Core sector", "core_yoy"),
    ("GST collections", "gst_gross_yoy"),
    ("Power demand", "power_demand_yoy"),
)
INDICES = ("Nifty 50", "Nifty Bank")
SECTOR_INDICES = (
    "Nifty Auto",
    "Nifty Bank",
    "Nifty Energy",
    "Nifty Financial Services",
    "Nifty FMCG",
    "Nifty Infrastructure",
    "Nifty IT",
    "Nifty Media",
    "Nifty Metal",
    "Nifty Pharma",
    "Nifty PSU Bank",
    "Nifty Realty",
)
VIX = "India VIX"
OUT = DERIVED / "release_moves.json"


def _returns(closes: list[tuple[date, float]]) -> dict[date, float]:
    out: dict[date, float] = {}
    for (_, before), (day, after) in pairwise(closes):
        if before > 0:
            out[day] = after / before - 1.0
    return out


def reaction_session(known: datetime, sessions: Sequence[date]) -> date | None:
    """The first session whose close is after `known`."""
    local = known.astimezone(IST)
    day = local.date() if local.time() < CLOSE else None
    start = bisect.bisect_left(sessions, local.date())
    for candidate in sessions[start:]:
        if candidate > local.date() or candidate == day:
            return candidate
    return None


def _t(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    sd = statistics.stdev(values)
    return None if sd == 0 else statistics.mean(values) / (sd / math.sqrt(len(values)))


def _side(values: list[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "mean_pct": round(100 * statistics.mean(values), 3) if values else None,
        "t": None if (t := _t(values)) is None else round(t, 2),
    }


def summarise(
    events: list[tuple[date, str]],
    returns: dict[str, dict[date, float]],
    vix: dict[date, float],
) -> dict[str, Any]:
    """Stats for one release's (reaction session, direction) list."""
    days = {d for d, _ in events}
    out: dict[str, Any] = {"events": len(events)}
    sectors: dict[str, Any] = {}
    for name, series in returns.items():
        on = [abs(series[d]) for d in days if d in series]
        off = [abs(v) for d, v in series.items() if d not in days]
        if not on or not off:
            continue
        ratio = statistics.mean(on) / statistics.mean(off)
        # The same weekdays without a release: RBI's Friday-evening statistics
        # react on Mondays, which move more after a weekend anyway.
        weekdays = {d.weekday() for d in days}
        alike = [abs(v) for d, v in series.items() if d not in days and d.weekday() in weekdays]
        target = out if name in INDICES else sectors
        target[name] = {
            "mean_abs_pct": round(100 * statistics.mean(on), 3),
            "normal_abs_pct": round(100 * statistics.mean(off), 3),
            "ratio": round(ratio, 2),
            "ratio_same_weekdays": round(statistics.mean(on) / statistics.mean(alike), 2)
            if alike
            else None,
            "share_over_1pct": round(sum(v > 0.01 for v in on) / len(on), 3),
        }
    if sectors:
        out["sectors"] = sectors
    nifty = returns.get("Nifty 50", {})
    by_side: dict[str, list[float]] = {}
    for day, side in events:
        if day in nifty:
            by_side.setdefault(side, []).append(nifty[day])
    out["nifty_by_direction"] = {side: _side(v) for side, v in sorted(by_side.items())}
    changes = [vix[d] for d in days if d in vix]
    out["vix_change_pts"] = round(statistics.mean(changes), 3) if changes else None
    return out


def run(
    *,
    root: Path = DERIVED,
    now: datetime | None = None,
) -> dict[str, Any]:
    first, last = constitution.research_window()
    cutoff = datetime.combine(last, time(23, 59), tzinfo=IST)
    names = tuple(dict.fromkeys((*INDICES, *SECTOR_INDICES, VIX)))
    closes = {name: market_history.index_series(name) for name in names}
    sessions = sorted(d for d, _ in closes["Nifty 50"] if first <= d <= last)
    returns = {
        name: {d: r for d, r in _returns(closes[name]).items() if first <= d <= last}
        for name in names
        if name != VIX and closes.get(name)
    }
    vix_closes = closes[VIX]
    vix = {
        day: after - before
        for (_, before), (day, after) in pairwise(vix_closes)
        if first <= day <= last
    }
    out: dict[str, Any] = {
        "generated_at": (now or datetime.now(UTC)).astimezone(IST).isoformat(),
        "window": [first.isoformat(), last.isoformat()],
        "sessions": len(sessions),
        "releases": {},
    }
    for label, name in RELEASES:
        held = signals.history(name, as_of=cutoff, root=root)
        # A new base publishes years of back data on one day; only the newest
        # period of a release is news, so one event per release time and day.
        newest = {known: i for i, (_, _, known) in enumerate(held)}
        events: list[tuple[date, str]] = []
        seen: set[date] = set()
        for index in sorted(newest.values()):
            if index == 0:
                continue
            value, known, before = held[index][1], held[index][2], held[index - 1][1]
            day = reaction_session(datetime.fromisoformat(known), sessions)
            if day is not None and day not in seen:
                seen.add(day)
                events.append(
                    (day, "rose" if value > before else "fell" if value < before else "flat")
                )
        out["releases"][label] = summarise(events, returns, vix)
    # Policy: each MPC decision, hike, cut or hold against the rate before it.
    decisions = sorted(
        (datetime.fromisoformat(r["knowledge_time"]), float(r["value"]))
        for r in all_rows(root)
        if r["series"] == "rbi_mpc:policy_repo:pct"
    )
    events = []
    for (_, before), (decided, rate) in pairwise(decisions):
        if decided > cutoff:
            break
        day = reaction_session(decided, sessions)
        if day is not None:
            events.append((day, "hike" if rate > before else "cut" if rate < before else "hold"))
    out["releases"]["RBI policy"] = summarise(events, returns, vix)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    result = run()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"window {result['window'][0]} to {result['window'][1]}, {result['sessions']} sessions")
    for label, item in result["releases"].items():
        nifty = item.get("Nifty 50", {})
        print(
            f"  {label:<22} {item['events']:>4} prints  Nifty |move| {nifty.get('mean_abs_pct')}% "
            f"vs {nifty.get('normal_abs_pct')}% (x{nifty.get('ratio')})  by direction {item['nifty_by_direction']}"
        )
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
