"""`make india-macro` (part) — India's daily power demand, from Grid-India's daily PSP reports.

Grid-India (the national load despatch centre) posts a Power Supply Position
report for every day, the next morning, as a PDF (and an Excel copy since
2022). Its website is a JavaScript app; the files behind it come from a JSON
API the app calls (`webapi.grid-india.in/api/v1/file`, posting `_source`,
`_type=DAILY_PSP_REPORT`, the financial year and month), found in the app's
own script on 2026-11-29 (research 212). Reports run from 2013-14.

The all-India summary at the top of page two is read: evening-peak demand met
(MW), peak shortage (MW), energy met (MU, million units) and, from 2018, the
day's maximum demand met (MW). The row labels are drawn as images, so rows are
read by position (the same order in every year checked: 2014, 2017, 2019,
2022, 2026), and each value is checked against a plausible range.

Timing: a day's report is known from Grid-India's own upload stamp when that is
within three days of the day (recent years), else from the rule: the next day
at 17:30 IST (A-175). The report is uploaded at about 11:30; the rule errs late.
Older reports were re-uploaded in bulk in 2025, so their stamps are not
publication times. The stamp is kept in each landing's `inner_name`.

A month's energy met (`grid_india:all_india/energy_met_month:mu`) is the sum of
its days, written only once every day of the month is held, and known when the
last of them was. That is the series the demand signal reads.
"""

from __future__ import annotations

import argparse
import calendar
import json
import re
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro import dated
from eulerlab.india_macro.release import AFTER_CLOSE, IST
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

TREE = "grid_india"
DEFAULT_LANDING = data_path("landing") / TREE
API = "https://webapi.grid-india.in/api/v1/"
FILES = "https://webcdn.grid-india.in/"
SOURCE_KEY = "GRDW"
FILE_TYPE = "DAILY_PSP_REPORT"
FIRST_FY = 2013
STAMP_WITHIN = timedelta(days=3)
REGIONS = ("NR", "WR", "SR", "ER", "NER", "TOTAL")
ROWS = (
    ("evening_peak_demand_met", "MW", (40_000.0, 400_000.0)),
    ("peak_shortage", "MW", (0.0, 40_000.0)),
    ("energy_met", "MU", (1_000.0, 9_000.0)),
)
MAX_DEMAND = ("max_demand_met", "MW", (40_000.0, 400_000.0))
_TITLE = re.compile(r"(\d{2})\.(\d{2})\.(\d{2})")


def fy_label(start: int) -> str:
    return f"{start}-{(start + 1) % 100:02d}"


def current_fy(today: date) -> int:
    return today.year if today.month >= 4 else today.year - 1


def report_day(item: dict[str, Any]) -> date | None:
    """The day a listed file reports on, from its title (`28.11.26_NLDC_PSP`)."""
    found = _TITLE.search(str(item.get("Title_", "")))
    if not found:
        return None
    try:
        return date(2000 + int(found.group(3)), int(found.group(2)), int(found.group(1)))
    except ValueError:
        return None


def uploaded(item: dict[str, Any]) -> datetime | None:
    """Grid-India's upload stamp (`29-11-2026 11:22`, IST)."""
    try:
        return datetime.strptime(str(item.get("CreatedOn", "")), "%d-%m-%Y %H:%M").replace(
            tzinfo=IST
        )
    except ValueError:
        return None


def pdf_files(listing: bytes) -> dict[date, dict[str, Any]]:
    """Day → the PDF listed for it (the newest upload when a day has two)."""
    parsed = json.loads(listing)
    out: dict[date, dict[str, Any]] = {}
    for item in parsed.get("retData") or []:
        if "pdf" not in str(item.get("MimeType", "")).lower():
            continue
        day = report_day(item)
        if day is None:
            continue
        held = out.get(day)
        if held is None or str(item.get("CreatedOn", "")) > str(held.get("CreatedOn", "")):
            out[day] = item
    return out


def _numbers(line: str) -> list[float] | None:
    tokens = line.split()
    values = []
    for token in tokens:
        if re.fullmatch(r"-+", token):
            values.append(float("nan"))
            continue
        try:
            values.append(float(token.replace(",", "")))
        except ValueError:
            return None
    return values


def summary(text: str) -> dict[str, float]:
    """All-India figures from the summary block under the `NR WR SR ER NER TOTAL` header."""
    lines = [ln.strip() for ln in text.splitlines()]
    for i, line in enumerate(lines):
        if re.fullmatch(r"NR\s+WR\s+SR\s+ER\s+NER\s+(TOTAL|Total)", line):
            block = lines[i + 1 : i + 12]
            break
    else:
        return {}
    out: dict[str, float] = {}
    rows = [_numbers(b) for b in block]
    for (key, _, (low, high)), values in zip(ROWS, rows, strict=False):
        if values is None or len(values) != len(REGIONS):
            return out
        total = values[-1]
        if not low <= total <= high:
            return out
        out[key] = total
    # The day's maximum demand is the six-number row just above the row of times.
    for j, raw in enumerate(block):
        if re.fullmatch(r"(\d{1,2}:\d{2}\s+){5}\d{1,2}:\d{2}", raw) and j > 0:
            values = rows[j - 1]
            low, high = MAX_DEMAND[2]
            if values and len(values) == len(REGIONS) and low <= values[-1] <= high:
                out[MAX_DEMAND[0]] = values[-1]
            break
    return out


def known_for(day: date, stamp: datetime | None) -> tuple[datetime, str]:
    if (
        stamp is not None
        and day < stamp.date()
        and stamp - datetime.combine(day, time(23, 59), tzinfo=IST) <= STAMP_WITHIN
    ):
        return stamp, "observed"
    # ASSUMPTION: a day's report is public by 17:30 IST the next day (A-175).
    return datetime.combine(day + timedelta(days=1), AFTER_CLOSE, tzinfo=IST), "rule"


UNITS = {key: unit for key, unit, _ in (*ROWS, MAX_DEMAND)}


def readings_for(day: date, text: str, stamp: datetime | None) -> list[dated.Reading]:
    known, basis = known_for(day, stamp)
    return [
        dated.Reading(
            series=f"grid_india:all_india/{key}:{UNITS[key].lower()}",
            period=day.isoformat(),
            value=value,
            unit=UNITS[key],
            known=known.isoformat(),
            basis=basis,
        )
        for key, value in sorted(summary(text).items())
    ]


def _parse(entry: ManifestEntry, payload: bytes) -> list[dated.Reading]:
    from eulerlab.ingest.oea import text_of

    day = date.fromisoformat(entry.trade_date)
    stamp = datetime.fromisoformat(entry.inner_name) if entry.inner_name[:2] == "20" else None
    return readings_for(day, text_of(payload), stamp)


def monthly(readings: list[dated.Reading]) -> list[dated.Reading]:
    """A month's energy met, once all its days are held, known with the last of them."""
    by_month: dict[str, list[dated.Reading]] = {}
    for r in readings:
        if r.series == "grid_india:all_india/energy_met:mu":
            by_month.setdefault(r.period[:7], []).append(r)
    out = []
    for month, days in sorted(by_month.items()):
        year, number = int(month[:4]), int(month[5:7])
        if len({r.period for r in days}) != calendar.monthrange(year, number)[1]:
            continue
        latest = max(days, key=lambda r: r.known)
        out.append(
            dated.Reading(
                series="grid_india:all_india/energy_met_month:mu",
                period=month,
                value=round(sum(r.value for r in days), 2),
                unit="MU",
                known=latest.known,
                basis="observed" if all(r.basis == "observed" for r in days) else "rule",
            )
        )
    return out


SOURCE = dated.DatedSource(
    "grid_india", TREE, "power", lambda e: e.segment == "psp", _parse, derive=monthly
)


def capture(
    post_json: Callable[[str, dict[str, str]], bytes],
    get: Callable[[str], bytes],
    landing: Landing,
    *,
    today: date,
    first_fy: int = FIRST_FY,
    last_fy: int | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Land each day's PDF not held, financial year by year. Counts landed and failed."""
    counts = {"landed": 0, "failed": 0, "unread": 0}
    held = {day for day, seg in landing.entries() if seg == "psp"}
    for start in range(first_fy, (last_fy or current_fy(today)) + 1):
        try:
            listing = post_json(
                API + "file",
                {
                    "_source": SOURCE_KEY,
                    "_type": FILE_TYPE,
                    "_fileDate": fy_label(start),
                    "_month": "00",
                },
            )
            files = pdf_files(listing)
        except Exception as exc:
            counts["failed"] += 1
            log(f"  {fy_label(start)}: listing FAILED {type(exc).__name__}: {exc}")
            continue
        new = 0
        for day, item in sorted(files.items()):
            if day.isoformat() in held or day >= today:
                continue
            url = FILES + str(item["FilePath"])
            try:
                body = get(url)
            except Exception as exc:
                counts["failed"] += 1
                log(f"  {day}: FAILED {type(exc).__name__}: {exc}")
                continue
            from eulerlab.ingest.oea import text_of

            found = summary(text_of(body))
            if not found:
                counts["unread"] += 1  # landed all the same: a later parser may read it
            stamp = uploaded(item)
            landing.write(
                trade_date=day,
                segment="psp",
                file_format="pdf",
                url=url,
                payload=body,
                rows=len(found),
                inner_name=stamp.isoformat() if stamp else "psp",
                suffix="pdf",
            )
            held.add(day.isoformat())
            counts["landed"] += 1
            new += 1
        log(f"  {fy_label(start)}: {len(files)} days listed, {new} landed")
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.ingest.rbi import HttpClient

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument(
        "--from-fy", type=int, default=None, help=f"first financial year, e.g. {FIRST_FY}"
    )
    parser.add_argument(
        "--to-fy", type=int, default=None, help="last financial year (default: current)"
    )
    parser.add_argument("--rebuild", action="store_true", help="parse every landing again")
    parser.add_argument("--build-only", action="store_true", help="no requests")
    args = parser.parse_args(argv)
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    print(f"== Grid-India daily power ({today}) ==", flush=True)
    failed = 0
    if not args.build_only:
        client = HttpClient(interval_s=1.0)
        # A nightly run looks at this year and last; a backfill names its years.
        first = args.from_fy if args.from_fy is not None else current_fy(today) - 1
        counts = capture(
            client.post_json,
            client.get,
            landing,
            today=today,
            first_fy=first,
            last_fy=args.to_fy,
            log=lambda s: print(s, flush=True),
        )
        failed = counts["failed"]
        print(f"  {counts}")
    rows = dated.build(SOURCE, Landing(args.landing), now=datetime.now(UTC), rebuild=args.rebuild)
    print(f"  store: {rows} rows")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
