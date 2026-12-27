"""Does the fair value agree with the real world? `make fair-value-study` (research 315).

Two questions, kept apart because they have different answers:

1. *Is it believable?* How far each industry's values sit from today's prices,
   beside the single model it replaced. The similar-company estimate is made
   from a fit that left the company out, so it cannot copy its own price.
2. *Did it help in past years?* Each 31 August from 2018, value every company
   from results public by then, and rank them against the next twelve months.

Limits that stay in every table: industry labels are today's, companies that
failed before 2026 are missing, returns leave dividends out, and one bond yield
is used for every year because older ones are not held.
"""

from __future__ import annotations

import csv
import json
import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from eulerlab.fair_value import market, models
from eulerlab.fair_value.inputs import Company
from eulerlab.paths import data_path

OUT = data_path("derived/fair_value_study.json")
TARGETS = Path("config/fair_value_targets.csv")
"""Average analyst targets read off stockanalysis.com and Simply Wall St, each with its day."""
FIRST_YEAR = 2018
FOLDS = 5
MIN_RANKED = 15
Valuer = Callable[[Company], float | None]


def old_model(bond_yield: float) -> Valuer:
    """The single model used until 2026-12: book value plus returns that fade away in ten years."""

    def value(company: Company) -> float | None:
        roe = company.roe()
        if roe is None or company.book <= 0:
            return None
        rate = bond_yield + company.beta * models.INDIA_ERP
        now, held, total = company.eps / company.book, company.book, company.book
        for year in range(1, 11):
            earned = (
                now + (roe - now) * year / 5 if year <= 5 else roe + (rate - roe) * (year - 5) / 5
            )
            total += (earned - rate) * held / (1 + rate) ** year
            held *= 1 + earned * (1 - company.payout())
        return total if total > 0 else None

    return value


def left_out(companies: Sequence[Company], built: market.Market) -> dict[str, float]:
    """Each company's blend from fits that never saw it."""
    out: dict[str, float] = {}
    for fold in range(FOLDS):
        fits = market.fits_for([c for i, c in enumerate(companies) if i % FOLDS != fold])
        held = built.model_copy(update={"fits": fits})
        for i, company in enumerate(companies):
            if i % FOLDS == fold and (fair := market.value(company, held).fair):
                out[company.symbol] = fair
    return out


def agreement(gaps: Sequence[float]) -> dict[str, float | int]:
    return {
        "companies": len(gaps),
        "typical_gap": round(statistics.median(gaps), 3),
        "above_price": round(sum(g > 0 for g in gaps) / len(gaps), 3),
        "within_25": round(sum(abs(g) < 0.25 for g in gaps) / len(gaps), 3),
        "within_50": round(sum(abs(g) < 0.50 for g in gaps) / len(gaps), 3),
    }


def rank_correlation(a: Sequence[float], b: Sequence[float]) -> float:
    ranks = [np.argsort(np.argsort(np.array(side))) for side in (a, b)]
    return float(np.corrcoef(ranks[0], ranks[1])[0, 1])


def later_return(one: market.Listed, day: date) -> float | None:
    """Price change over the next twelve months; None when either close is missing."""

    def close(when: date) -> float | None:
        held = [c for d, c in one.closes if when - timedelta(days=40) < d <= when]
        return held[-1] if held else None

    start, end = close(day), close(day.replace(year=day.year + 1))
    return end / start - 1 if start and end else None


def today(listed: Sequence[market.Listed], day: date, rate: float) -> dict[str, Any]:
    built = market.build(listed, day, rate)
    everyone = market.universe(listed, day, len(listed))
    new, old = left_out(everyone, built), old_model(rate)
    rows: dict[str, dict[str, list[float]]] = {}
    for company in everyone[: market.UNIVERSE]:
        for name in ("All", company.industry.name or "No industry"):
            held = rows.setdefault(name, {"new": [], "old": []})
            if company.symbol in new:
                held["new"].append(new[company.symbol] / company.price - 1)
            if (value := old(company)) is not None:
                held["old"].append(value / company.price - 1)
    return {
        name: {which: agreement(gaps) for which, gaps in held.items() if gaps}
        for name, held in sorted(rows.items())
    }


def past(listed: Sequence[market.Listed], day: date, rate: float) -> list[dict[str, Any]]:
    """One row a year and method: rank correlation with the next year, and cheap less dear."""
    by_symbol = {one.symbol: one for one in listed}
    out = []
    for year in range(FIRST_YEAR, day.year):
        when = date(year, 8, 31)
        if when.replace(year=year + 1) > day:
            continue
        built = market.build(listed, when, rate)
        methods: Mapping[str, Valuer] = {
            "new": lambda c, m=built: market.value(c, m).fair,  # type: ignore[misc]
            "old": old_model(rate),
            "plain P/E": lambda c: c.eps if c.eps > 0 else None,
        }
        companies = [
            (c, r)
            for c in market.universe(listed, when)
            if (r := later_return(by_symbol[c.symbol], when)) is not None
        ]
        for name, method in methods.items():
            pairs = [
                (v / c.price, r, c.group) for c, r in companies if (v := method(c)) is not None
            ]
            pairs.sort(key=lambda p: p[0])
            fifth = max(1, len(pairs) // 5)
            groups: dict[str, list[tuple[float, float]]] = {}
            for ratio, later, group in pairs:
                groups.setdefault(group, []).append((ratio, later))
            out.append(
                {
                    "year": year,
                    "method": name,
                    "companies": len(pairs),
                    "rank": round(rank_correlation([p[0] for p in pairs], [p[1] for p in pairs]), 3),
                    "cheap_less_dear": round(
                        statistics.fmean(p[1] for p in pairs[-fifth:])
                        - statistics.fmean(p[1] for p in pairs[:fifth]), 3
                    ),
                    "typical_gap": round(statistics.median(p[0] for p in pairs) - 1, 3),
                    "groups": {
                        g: round(rank_correlation([a for a, _ in held], [b for _, b in held]), 3)
                        for g, held in sorted(groups.items())
                        if len(held) >= MIN_RANKED
                    },
                }
            )  # fmt: skip
    return out


def against_analysts(
    listed: Sequence[market.Listed], day: date, rate: float, path: Path = TARGETS
) -> list[dict[str, Any]]:
    """Our value beside the average published target. A check only: nothing is fitted to it."""
    if not path.exists():
        return []
    everyone = {c.symbol: c for c in market.universe(listed, day, len(listed))}
    built, old = market.build(listed, day, rate), old_model(rate)
    out = []
    for row in csv.DictReader(path.read_text(encoding="utf-8").splitlines()):
        company = everyone.get(row["symbol"])
        if company is None or (got := market.value(company, built)).span is None:
            continue
        out.append(
            {
                "symbol": company.symbol, "price": round(company.price, 2),
                "target": float(row["target"]), "target_day": row["day"],
                "fair": round(got.fair or 0.0, 2), "low": round(got.span[0], 2),
                "high": round(got.span[1], 2), "old": round(old(company) or 0.0, 2),
            }
        )  # fmt: skip
    return out


def run(listed: Sequence[market.Listed], rate: float) -> dict[str, Any]:
    day = market.newest_day(listed)
    return {
        "as_of": day.isoformat(),
        "bond_yield": rate,
        "today": today(listed, day, rate),
        "past": past(listed, day, rate),
        "analysts": against_analysts(listed, day, rate),
    }


def words(result: Mapping[str, Any]) -> str:
    """The result as the page the operator reads."""

    def share(value: float) -> str:
        return f"{100 * value:.0f}%"

    lines = [
        f"Fair value study, prices of {result['as_of']}",
        "",
        "| Industry | Companies | Typical gap to price | Within 25% | Within 50% | Old model's typical gap |",
        "|---|---|---|---|---|---|",
    ]
    for name, row in result["today"].items():
        if "new" in row:
            new, old = row["new"], row.get("old")
            lines.append(
                f"| {name} | {new['companies']} | {share(new['typical_gap'])} | {share(new['within_25'])} "
                f"| {share(new['within_50'])} | {share(old['typical_gap']) if old else 'none'} |"
            )
    lines += [
        "",
        "| Year | Method | Rank correlation | Cheap fifth less dear fifth, next 12 months |",
    ]
    lines += ["|---|---|---|---|"]
    for row in result["past"]:
        lines.append(
            f"| {row['year']} | {row['method']} | {row['rank']:+.2f} | {share(row['cheap_less_dear'])} |"
        )
    for name in ("new", "old", "plain P/E"):
        ranks = [row["rank"] for row in result["past"] if row["method"] == name]
        if len(ranks) > 1:
            error = statistics.stdev(ranks) / math.sqrt(len(ranks))
            lines.append(
                f"| Average | {name} | {statistics.fmean(ranks):+.3f} (error {error:.3f}) | "
                f"{share(statistics.fmean(r['cheap_less_dear'] for r in result['past'] if r['method'] == name))} |"
            )
    if result["analysts"]:
        lines += ["", "| Company | Price | Analysts' target | Our value | Our range | Old model |"]
        lines += ["|---|---|---|---|---|---|"]
        for r in result["analysts"]:
            lines.append(
                f"| {r['symbol']} | {r['price']:,.0f} | {r['target']:,.0f} | {r['fair']:,.0f} "
                f"| {r['low']:,.0f} to {r['high']:,.0f} | {r['old']:,.0f} |"
            )
        inside = sum(r["low"] <= r["target"] <= r["high"] for r in result["analysts"])
        for name, key in (("ours", "fair"), ("the old model's", "old")):
            off = statistics.median(abs(r[key] / r["target"] - 1) for r in result["analysts"])
            lines.append(f"\nMiddle distance from the target, {name}: {share(off)}")
        lines.append(f"\nTargets inside our range: {inside} of {len(result['analysts'])}")
    return "\n".join(lines)


def write(result: Mapping[str, Any], path: Path = OUT) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, sort_keys=True, indent=1), encoding="utf-8")
    return words(result)
