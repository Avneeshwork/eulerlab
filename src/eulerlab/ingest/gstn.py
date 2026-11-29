"""`make india-macro` (part) — monthly GST collections, from GSTN's revenue reports.

Since mid-2024 the government publishes GST collections as a PDF report from
the GST Network on the 1st of each month, not as a PIB release. The reports
sit on GSTN's file server, `tutorial.gst.gov.in/downloads/news/`, which answers
plain requests. The page that links them (`gst.gov.in/download/gststatistics`)
is behind a bot challenge, and we do not get past bot checks, so the reports
are found by their file names instead: GSTN has used about a dozen naming
patterns (`revenue_report_oct24.pdf`, `approved_monthly_gst_data_for_publishing_june_2025.pdf`,
`gst_revenue_report_final_for_publishing_oct_2026.pdf`, ...), listed in
`PATTERNS` (research 212). A month none of them finds is a gap, logged, and
asked again on later runs while it is recent; a URL can be added by hand with
`--url`.

Page one of a report holds the month against the same month a year before:
gross domestic and import revenue, gross total, refunds and net revenue, in
₹ crore. The month is a first print; the year-ago column is today's value of
an older month (`backfill_latest` if it is the first we hold of it).

A month's number is known from the 1st of the next month at 20:00 IST
(A-174, `release.release_time`), or from our landing when we landed it within ten days of that
(nightly capture), which is later and so never early.
"""

from __future__ import annotations

import argparse
import re
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from eulerlab.india_macro import dated, release
from eulerlab.india_macro.release import IST
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.ingest.oea import MONTHS, text_of
from eulerlab.paths import data_path

TREE = "gstn"
DEFAULT_LANDING = data_path("landing") / TREE
BASE = "https://tutorial.gst.gov.in/downloads/news/"
FIRST_MONTH = (2024, 4)
"""The first month GSTN's own report replaced PIB's release (A-174)."""
OBSERVED_WITHIN = timedelta(days=10)
RECENT_MONTHS = 3
"""Months still searched every run; older gaps are searched once per `--backfill`."""
FULL = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
PATTERNS = (
    "revenue_report_{m3}{yy}",
    "revenue_report_{mfull}{yy}",
    "approved_monthly_gst_data_for_publishing_{m3}_{yyyy}",
    "approved_monthly_gst_data_for_publishing_{mfull}_{yyyy}",
    "for_publishing_monthly_gst_data_for_{m3}_{yyyy}",
    "for_publishing_monthly_gst_data_for_{mfull}_{yyyy}",
    "final_monthly_gst_data_for_{mfull}_{yyyy}_for_publishing",
    "final_monthly_gst_data_for_{m3}_{yyyy}_for_publishing",
    "final_for_publishing_{mfull}_{yyyy}_monthly_gst_revenue_report",
    "final_for_publishing_{m3}_{yyyy}_monthly_gst_revenue_report",
    "{m3}_{yyyy}_gst_revenue_report_final_for_publishing_monthly",
    "{mfull}_{yyyy}_gst_revenue_report_final_for_publishing_monthly",
    "final_gst_revenue_report_for_publishing_monthly_{m3}_{yyyy}",
    "final_gst_revenue_report_for_publishing_monthly_{mfull}_{yyyy}",
    "gst_revenue_report_final_for_publishing_{m3}_{yyyy}",
    "gst_revenue_report_final_for_publishing_{mfull}_{yyyy}",
    "net_revvenue_gst_{m3}_{yyyy}",
    "net_revenue_gst_{m3}_{yyyy}",
)
ROWS = (
    ("gross_domestic", r"Gross Domestic Revenue"),
    ("gross_import", r"Gross Imports? Revenue"),
    ("gross_total", r"Total Gross GST Revenue"),
    ("refund_total", r"Total Refund(?!\s*\()"),
    ("net_total", r"Total Net GST Revenue"),
)
_AMOUNT = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{2,3})*(?:\.\d+)?(?![\d%.])")
_MONTH_WORD = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"


def names(year: int, month: int) -> list[str]:
    """Every file name GSTN might have used for one month's report, most likely first."""
    full = FULL[month - 1]
    short = "sep" if month == 9 else full[:3]
    values = {"m3": short, "mfull": full, "yy": f"{year % 100:02d}", "yyyy": f"{year:04d}"}
    out: list[str] = []
    for pattern in PATTERNS:
        name = pattern.format(**values) + ".pdf"
        if name not in out:
            out.append(name)
    if month == 9:  # "sept" has been seen in other GSTN file names
        out += [n.replace("_sep_", "_sept_") for n in out if "_sep_" in n]
    return out


def _amount(text: str) -> float:
    return float(text.replace(",", ""))


def reference(text: str) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """(year-ago month, report month) from the "GST Collections" header."""
    found = re.search(
        rf"GST Collections\s+{_MONTH_WORD}[-' ]*(\d{{2,4}})\s+{_MONTH_WORD}[-' ]*(\d{{2,4}})",
        text,
        re.IGNORECASE,
    )
    if not found:
        return None

    def year(raw: str) -> int:
        return int(raw) if len(raw) == 4 else 2000 + int(raw)

    before = (year(found.group(2)), MONTHS[found.group(1).lower()])
    now = (year(found.group(4)), MONTHS[found.group(3).lower()])
    return before, now


def amounts(text: str) -> dict[str, tuple[float, float]]:
    """Row → (year-ago month, report month), in ₹ crore, from page one."""
    out: dict[str, tuple[float, float]] = {}
    for key, label in ROWS:
        for line in text.splitlines():
            found = re.match(rf"\s*{label}\s+(.*)$", line, re.IGNORECASE)
            if not found:
                continue
            numbers = _AMOUNT.findall(found.group(1))
            if len(numbers) >= 2:
                out[key] = (_amount(numbers[0]), _amount(numbers[1]))
                break
    return out


def release_rule(year: int, month: int) -> datetime:
    """When a month's report is taken to be public: the release calendar's GST rule (A-174)."""
    return release.release_time("gst", "", year, month)


def readings(text: str, landed: datetime) -> list[dated.Reading]:
    ref = reference(text)
    found = amounts(text)
    if ref is None or "gross_total" not in found:
        return []
    before, now = ref
    rule = release_rule(*now)
    if rule <= landed <= rule + OBSERVED_WITHIN:
        known, basis = landed, "observed"
    else:
        known, basis = rule, "rule"
    out = []
    for key, (old, new) in sorted(found.items()):
        for (year, month), value, first in ((before, old, False), (now, new, True)):
            out.append(
                dated.Reading(
                    series=f"gst:{key}:inr_cr",
                    period=f"{year:04d}-{month:02d}",
                    value=value,
                    unit="₹ crore",
                    known=known.isoformat(),
                    basis=basis,
                    first_print=first,
                )
            )
    return out


def _parse(entry: ManifestEntry, payload: bytes) -> list[dated.Reading]:
    return readings(text_of(payload), datetime.fromisoformat(entry.knowledge_time))


SOURCE = dated.DatedSource("gstn", TREE, "gst", lambda e: e.segment.startswith("gst-"), _parse)


def _months(first: tuple[int, int], last: tuple[int, int]) -> Iterator[tuple[int, int]]:
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _last_report_month(today: date) -> tuple[int, int]:
    return (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)


def capture(
    get: Callable[[str], bytes],
    landing: Landing,
    *,
    today: date,
    backfill: bool = False,
    urls: Sequence[str] = (),
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Find and land each month's report not held. Counts landed, missing and failed.

    Only the last `RECENT_MONTHS` months are searched on a normal run; every
    month from `FIRST_MONTH` with `backfill=True`. `urls` are tried first.
    """
    from eulerlab.ingest.rbi import NotFound

    counts = {"landed": 0, "missing": 0, "failed": 0}
    held = {seg for _, seg in landing.entries()}

    def land(url: str, body: bytes, want: tuple[int, int] | None) -> bool:
        text = text_of(body)
        ref = reference(text)
        if ref is None or not amounts(text):
            log(f"  {url.rsplit('/', 1)[-1]}: not a revenue report (not landed)")
            return False
        if want is not None and ref[1] != want:
            log(f"  {url.rsplit('/', 1)[-1]}: reports {ref[1]}, not {want} (not landed)")
            return False
        segment = f"gst-{ref[1][0]:04d}-{ref[1][1]:02d}"
        if segment in held:
            return True
        landing.write(
            trade_date=today,
            segment=segment,
            file_format="pdf",
            url=url,
            payload=body,
            rows=len(amounts(text)),
            inner_name="gst",
            suffix="pdf",
        )
        held.add(segment)
        counts["landed"] += 1
        log(f"  {segment}: landed ({url.rsplit('/', 1)[-1]})")
        return True

    for url in urls:
        try:
            land(url, get(url), None)
        except Exception as exc:
            counts["failed"] += 1
            log(f"  {url}: FAILED {type(exc).__name__}: {exc}")
    last = _last_report_month(today)
    recent = list(_months(FIRST_MONTH, last))[-RECENT_MONTHS:]
    for year, month in _months(FIRST_MONTH, last):
        if f"gst-{year:04d}-{month:02d}" in held:
            continue
        if not backfill and (year, month) not in recent:
            continue
        if datetime.now(IST) < release_rule(year, month) - timedelta(hours=8):
            continue
        found = False
        for name in names(year, month):
            try:
                body = get(BASE + name)
            except NotFound:
                continue
            except Exception as exc:
                counts["failed"] += 1
                log(f"  {name}: FAILED {type(exc).__name__}: {exc}")
                break
            found = land(BASE + name, body, (year, month))
            if found:
                break
        if not found:
            counts["missing"] += 1
            log(f"  gst-{year:04d}-{month:02d}: no report under any known name")
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.ingest.rbi import HttpClient

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument(
        "--backfill", action="store_true", help=f"search every month from {FIRST_MONTH}"
    )
    parser.add_argument("--url", action="append", default=[], help="a report URL to land")
    parser.add_argument("--rebuild", action="store_true", help="parse every landing again")
    parser.add_argument("--build-only", action="store_true", help="no requests")
    args = parser.parse_args(argv)
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    print(f"== GSTN GST collections ({today}) ==", flush=True)
    failed = 0
    if not args.build_only:
        client = HttpClient(interval_s=1.0)
        counts = capture(
            client.get,
            landing,
            today=today,
            backfill=args.backfill,
            urls=args.url,
            log=lambda s: print(s, flush=True),
        )
        failed = counts["failed"]
        print(f"  {counts}")
    rows = dated.build(SOURCE, Landing(args.landing), now=datetime.now(UTC), rebuild=args.rebuild)
    print(f"  store: {rows} rows")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
