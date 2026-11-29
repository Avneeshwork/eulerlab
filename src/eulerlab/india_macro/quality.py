"""`make india-macro-check` — is the India macro store late, impossible or gappy?

Four checks over the stored rows, each finding one fact about one series:

* `late`      the release calendar says a month should be out by now (plus
              three days' grace) and the open series does not hold it.
              WARN: MoSPI sometimes slips; a month later it is an ERROR.
* `range`     a signal's source series outside what it has ever plausibly
              printed (inflation beyond -20..40 %, IIP growth beyond
              -100..200 %: April 2020's capital goods printed -92.7 %), or
              any index at or below zero. ERROR: a parsing or unit bug.
* `gap`       a month missing between a monthly signal source's first and last.
* `revision`  a stored revision larger than the series' tolerance. INFO: real
              revisions happen; large ones are worth knowing before trusting
              a first print.

Uses the shared `quality.findings` types so the output reads like the other
data-quality reports.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

from eulerlab.india_macro import release, signals
from eulerlab.india_macro.store import DERIVED, all_rows
from eulerlab.quality.findings import Finding, Severity

GRACE = timedelta(days=3)
VERY_LATE = timedelta(days=35)
OPEN_HEADLINES: dict[str, tuple[str, str]] = {
    "cpi_2024:combined/cpi_general:yoy": ("cpi", "2024"),
    "iip_2022:general/general:index": ("iip", "2022-23"),
    "wpi_2022:wholesale_price_index:index": ("wpi", "2022-23"),
    "ici_2022:overall:index": ("ici", ""),
    "gst:gross_total:inr_cr": ("gst", ""),
    "grid_india:all_india/energy_met_month:mu": ("power", ""),
}
"""The open series whose lateness is checked: one per dataset is enough, since a
query lands all of a month's series together."""
WEEKLY_HEADLINES = {
    "rbi_wss:forex/total:usd_mn": timedelta(days=12),
    "grid_india:all_india/energy_met:mu": timedelta(days=4),
}
"""Dated series and how old their newest observation may be (forex: weekly, as on the Friday before)."""
REVISION_TOLERANCE = {"cpi": 0.5, "iip": 3.0, "wpi": 1.5, "rbi": float("inf")}
"""Absolute change (index points or percentage points) before a revision is noted."""


def _range_problem(series: str, value: float) -> str:
    measure = series.rsplit(":", 1)[-1]
    if measure == "index" and value <= 0:
        return f"index {value} is not positive"
    if measure == "yoy":
        # Output measures fell further than prices ever moved: April 2020's
        # core sector printed -37.9 %, its cement -86 %.
        low, high = (-100.0, 200.0) if series.startswith(("iip", "ici")) else (-20.0, 40.0)
        if not low <= value <= high:
            return f"growth {value}% is outside {low}..{high}"
    return ""


def _months(first: str, last: str) -> list[str]:
    out = []
    year, month = int(first[:4]), int(first[5:7])
    while f"{year:04d}-{month:02d}" <= last:
        out.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def _expected(dataset: str, base: str, now: datetime) -> str | None:
    """The newest month whose release time plus grace is before `now`."""
    year, month = now.astimezone(release.IST).year, now.astimezone(release.IST).month
    for back in range(4):
        index = year * 12 + month - 1 - back
        y, m = index // 12, index % 12 + 1
        if release.release_time(dataset, base, y, m) + GRACE <= now:
            return f"{y:04d}-{m:02d}"
    return None


def check(rows: Iterable[Mapping[str, Any]], *, now: datetime) -> list[Finding]:
    by_series: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_series[str(row["series"])].append(row)
    findings: list[Finding] = []
    headline_sources = {source for s in signals.SIGNALS for source in s.sources} | set(
        OPEN_HEADLINES
    )
    for series, held in sorted(by_series.items()):
        dataset = str(held[0]["dataset"])
        for row in held:
            # Items move far more than aggregates (coconut copra +47 %), so the
            # inflation bounds hold the series signals are made from; any index
            # must still be positive.
            problem = _range_problem(series, float(row["value"]))
            if series not in headline_sources and not problem.startswith("index"):
                problem = ""
            if problem:
                findings.append(
                    Finding(
                        "range",
                        Severity.ERROR,
                        f"{series} {row['period']}: {problem}",
                        "india_macro",
                    )
                )
        versions: dict[str, list[float]] = defaultdict(list)
        for row in sorted(held, key=lambda r: str(r["knowledge_time"])):
            versions[str(row["period"])].append(float(row["value"]))
        for period, values in sorted(versions.items()):
            for old, new in pairwise(values):
                if abs(new - old) > REVISION_TOLERANCE.get(dataset, float("inf")):
                    findings.append(
                        Finding(
                            "revision",
                            Severity.INFO,
                            f"{series} {period}: {old} -> {new}",
                            "india_macro",
                        )
                    )
    for series in sorted(headline_sources & set(by_series)):
        periods = sorted({str(r["period"]) for r in by_series[series]})
        if len(periods[0]) != 7 or series.startswith("nas_"):
            continue  # weekly and quarterly series have no month grid
        missing = sorted(set(_months(periods[0], periods[-1])) - set(periods))
        if missing:
            findings.append(
                Finding(
                    "gap",
                    Severity.WARN,
                    f"{series}: {len(missing)} month(s) missing, first {missing[0]}",
                    "india_macro",
                )
            )
    for series, (dataset, base) in sorted(OPEN_HEADLINES.items()):
        expected = _expected(dataset, base, now)
        held_periods = {str(r["period"]) for r in by_series.get(series, [])}
        if expected is None or expected in held_periods:
            continue
        newest = max(held_periods) if held_periods else "nothing"
        due = release.release_time(dataset, base, int(expected[:4]), int(expected[5:7]))
        first_missing = _months(newest, expected)[1] if held_periods else expected
        first_due = release.release_time(
            dataset, base, int(first_missing[:4]), int(first_missing[5:7])
        )
        severity = Severity.ERROR if now - first_due > VERY_LATE else Severity.WARN
        findings.append(
            Finding(
                "late",
                severity,
                f"{series}: {expected} was due {due.date()}, newest held {newest}",
                "india_macro",
                day=due.date(),
            )
        )
    for series, allowed in sorted(WEEKLY_HEADLINES.items()):
        dates = sorted(str(r["period"]) for r in by_series.get(series, []))
        if not dates:
            continue
        age = now.astimezone(release.IST).date() - datetime.fromisoformat(dates[-1]).date()
        if age > allowed:
            findings.append(
                Finding(
                    "late",
                    Severity.WARN,
                    f"{series}: newest {dates[-1]}, {age.days} days old",
                    "india_macro",
                )
            )
    return findings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DERIVED)
    args = parser.parse_args(argv)
    rows = all_rows(args.root)
    if not rows:
        print(f"india macro store at {args.root} is empty: run `make india-macro`")
        return 1
    findings = check(rows, now=datetime.now(UTC))
    for finding in findings:
        print(finding.line())
    errors = sum(f.severity is Severity.ERROR for f in findings)
    print(
        f"{len(rows)} rows, {len({r['series'] for r in rows})} series; {len(findings)} finding(s), {errors} error(s)"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
