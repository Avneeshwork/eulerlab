"""`make india-macro` — CPI, IIP, WPI and RBI monthly tables from MoSPI's open API.

MoSPI's eSankhyiki API (`api.mospi.gov.in`) answers JSON with no key. The
endpoint list comes from MoSPI's own open-source client (`nso-india/
esankhyiki-mcp`, `mospi/client.py`); every query below was tried by hand on
2026-11-28 (research 210). Data published by a Government of India ministry is
open under GODL-India with attribution; the API's own terms page was not found.

What one run does:

* **Closed bases** (CPI 2012, IIP 2011-12, WPI 2011-12) are fetched once, ever.
  They stopped when the 2026 rebases began.
* **Open bases** are fetched again so revisions are seen: the small whole
  queries (IIP 2022-23) every run, monthly ones (CPI 2024, WPI 2022-23) for the
  newest months held plus two before them, since a provisional month is
  finalised a month later.
* **Quarterly national accounts** (GDP, GVA by industry, investment and
  consumption, 2022-23 and 2011-12 bases), one query per indicator: the
  endpoint refuses a list of indicators.
* **RBI tables** (MoSPI republishes them) at most once a week.

Each query's pages land as one file: one line per page, each line the exact
bytes the server sent (`Landing`, immutable). The API allows at most 200
records a page; pages are fetched 1.5 s apart (`FetchPolicy`).

Parsing to observations and the knowledge-time rule live in
`eulerlab.india_macro.store`.
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from eulerlab.ingest.fetch import Fetcher, FetchPolicy, Outcome, UrllibTransport
from eulerlab.ingest.landing import Landing
from eulerlab.paths import data_path

BASE_URL = "https://api.mospi.gov.in"
TREE = "mospi"
DEFAULT_LANDING = data_path("landing") / TREE
PAGE_LIMIT = 200
"""Most endpoints refuse more: `"Limit cannot be greater than 200"`. CPI 2024's
refuses more than 100 (both 2026-11-28), so a query can lower it."""
MAX_PAGES = 400
"""A guard, not a limit anything reaches: the largest query is 66 pages."""
IST = ZoneInfo("Asia/Kolkata")
REVISION_MONTHS = 2
RBI_EVERY_DAYS = 7


@dataclass(frozen=True)
class Query:
    """One MoSPI request family. `monthly` ones are asked month by month."""

    name: str
    dataset: str
    base: str
    path: str
    params: tuple[tuple[str, str], ...]
    monthly: bool = False
    first_month: tuple[int, int] | None = None
    last_month: tuple[int, int] | None = None
    closed: bool = False
    every_days: int = 0
    """0: every run. Otherwise skip when landed within this many days."""
    page_limit: int = PAGE_LIMIT


QUERIES: tuple[Query, ...] = (
    Query(
        "cpi_2012",
        "cpi",
        "2012",
        "/api/cpi/getCPIIndex",
        (("base_year", "2012"), ("series", "Current"), ("state_code", "99")),
        closed=True,
    ),
    Query(
        "cpi_2024",
        "cpi",
        "2024",
        "/api/cpi/getCPIData",
        (("base_year", "2024"), ("series", "Current"), ("state_code", "1")),
        monthly=True,
        first_month=(2025, 1),
        page_limit=100,
    ),
    Query(
        "iip_2011",
        "iip",
        "2011-12",
        "/api/iip/getIipData",
        (("base_year", "2011-12"), ("frequency", "Monthly")),
        closed=True,
    ),
    Query(
        "iip_2022",
        "iip",
        "2022-23",
        "/api/iip/getIipData",
        (("base_year", "2022-23"), ("frequency", "Monthly")),
    ),
    Query(
        "wpi_2011",
        "wpi",
        "2011-12",
        "/api/wpi/getWpiRecords",
        (("base_year", "2011-12"),),
        monthly=True,
        first_month=(2012, 4),
        last_month=(2026, 4),
        closed=True,
    ),
    Query(
        "wpi_2022",
        "wpi",
        "2022-23",
        "/api/wpi/getWpiRecords",
        (("base_year", "2022-23"),),
        monthly=True,
        first_month=(2023, 4),
    ),
    Query(
        "nas_2022_gdp",
        "nas",
        "2022-23",
        "/api/nas/getNASData",
        (
            ("base_year", "2022-23"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "5"),
            ("Format", "JSON"),
        ),
    ),
    Query(
        "nas_2022_gva",
        "nas",
        "2022-23",
        "/api/nas/getNASData",
        (
            ("base_year", "2022-23"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "1"),
            ("Format", "JSON"),
        ),
    ),
    Query(
        "nas_2022_gfcf",
        "nas",
        "2022-23",
        "/api/nas/getNASData",
        (
            ("base_year", "2022-23"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "9"),
            ("Format", "JSON"),
        ),
    ),
    Query(
        "nas_2022_pfce",
        "nas",
        "2022-23",
        "/api/nas/getNASData",
        (
            ("base_year", "2022-23"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "10"),
            ("Format", "JSON"),
        ),
    ),
    Query(
        "nas_2022_gfce",
        "nas",
        "2022-23",
        "/api/nas/getNASData",
        (
            ("base_year", "2022-23"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "11"),
            ("Format", "JSON"),
        ),
    ),
    Query(
        "nas_2011_gdp",
        "nas",
        "2011-12",
        "/api/nas/getNASData",
        (
            ("base_year", "2011-12"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "5"),
            ("Format", "JSON"),
        ),
        closed=True,
    ),
    Query(
        "nas_2011_gva",
        "nas",
        "2011-12",
        "/api/nas/getNASData",
        (
            ("base_year", "2011-12"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "1"),
            ("Format", "JSON"),
        ),
        closed=True,
    ),
    Query(
        "nas_2011_gfcf",
        "nas",
        "2011-12",
        "/api/nas/getNASData",
        (
            ("base_year", "2011-12"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "9"),
            ("Format", "JSON"),
        ),
        closed=True,
    ),
    Query(
        "nas_2011_pfce",
        "nas",
        "2011-12",
        "/api/nas/getNASData",
        (
            ("base_year", "2011-12"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "10"),
            ("Format", "JSON"),
        ),
        closed=True,
    ),
    Query(
        "nas_2011_gfce",
        "nas",
        "2011-12",
        "/api/nas/getNASData",
        (
            ("base_year", "2011-12"),
            ("series", "Current"),
            ("frequency_code", "2"),
            ("indicator_code", "11"),
            ("Format", "JSON"),
        ),
        closed=True,
    ),
    Query(
        "rbi_forex_reserves",
        "rbi",
        "",
        "/api/rbi/getRbiRecords",
        (("sub_indicator_code", "47"),),
        every_days=RBI_EVERY_DAYS,
    ),
    Query(
        "rbi_usd_sale_purchase",
        "rbi",
        "",
        "/api/rbi/getRbiRecords",
        (("sub_indicator_code", "28"),),
        every_days=RBI_EVERY_DAYS,
    ),
    Query(
        "rbi_foreign_trade_usd",
        "rbi",
        "",
        "/api/rbi/getRbiRecords",
        (("sub_indicator_code", "12"),),
        every_days=RBI_EVERY_DAYS,
    ),
    Query(
        "rbi_nri_deposits",
        "rbi",
        "",
        "/api/rbi/getRbiRecords",
        (("sub_indicator_code", "40"),),
        every_days=RBI_EVERY_DAYS,
    ),
)
BY_NAME = {q.name: q for q in QUERIES}


class MospiTransport(UrllibTransport):
    """The shared transport without the NSE referer it sends by default."""

    def _headers(self) -> dict[str, str]:
        return {"User-Agent": self.user_agent, "Accept": "application/json"}


def url(query: Query, *, page: int, month: tuple[int, int] | None = None) -> str:
    params = list(query.params)
    if month is not None:
        params += [("year", str(month[0])), ("month_code", str(month[1]))]
    params += [("limit", str(query.page_limit)), ("page", str(page))]
    return f"{BASE_URL}{query.path}?{urllib.parse.urlencode(params)}"


def segment(query: Query, month: tuple[int, int] | None = None) -> str:
    return query.name if month is None else f"{query.name}-{month[0]:04d}-{month[1]:02d}"


class PageError(ValueError):
    """A page that is not the API's success shape: never landed."""


def page_info(body: bytes) -> tuple[int, int]:
    """(records on this page, total pages). Raises on anything but success.

    An empty `data` with `"No Data Found"` is a month not yet published: zero
    records, zero pages, and the caller lands nothing.
    """
    try:
        parsed = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise PageError(f"not JSON: {exc}") from exc
    if not isinstance(parsed, dict) or parsed.get("statusCode") is not True:
        raise PageError(f"not a success page: {str(parsed)[:120]}")
    data = parsed.get("data")
    if not isinstance(data, list):
        raise PageError("data is not a list")
    meta = parsed.get("meta_data") or {}
    pages = int(meta.get("totalPages", 0)) if isinstance(meta, dict) else 0
    return len(data), pages if data else 0


def fetch_pages(fetcher: Fetcher, query: Query, month: tuple[int, int] | None) -> list[bytes]:
    """Every page of one query, in order. [] when the query holds no records.

    Raises `PageError` on a failed or malformed page: a query is landed whole
    or not at all, so a half-fetched month cannot pass for a complete one.
    """
    bodies: list[bytes] = []
    page, total = 1, 1
    while page <= total:
        result = fetcher.get(url(query, page=page, month=month))
        if result.outcome is not Outcome.OK or result.payload is None:
            raise PageError(
                f"{segment(query, month)} page {page}: {result.outcome} {result.detail}"
            )
        if b"\n" in result.payload.strip():
            raise PageError(f"{segment(query, month)} page {page}: body has a newline")
        count, pages = page_info(result.payload)
        if count == 0:
            return bodies
        total = min(pages, MAX_PAGES)
        bodies.append(result.payload.strip())
        page += 1
    return bodies


def months_between(first: tuple[int, int], last: tuple[int, int]) -> Iterator[tuple[int, int]]:
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _previous_month(today: date) -> tuple[int, int]:
    return (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)


def held_segments(landing: Landing) -> dict[str, date]:
    """Segment → the latest day it landed."""
    out: dict[str, date] = {}
    for day, seg in landing.entries():
        landed = date.fromisoformat(day)
        if seg not in out or out[seg] < landed:
            out[seg] = landed
    return out


def plan(
    query: Query, held: dict[str, date], *, today: date, backfill: bool, again: bool = False
) -> list[tuple[int, int] | None]:
    """The months (or `[None]` for a whole query) this run should fetch.

    `again` asks for an open query even when it landed today: a morning run
    must not hide the 16:00 release (ADR-259)."""
    if not query.monthly:
        last = held.get(query.name)
        if last is None:
            return [None]
        if query.closed or (last == today and not again):
            return []
        if query.every_days and (today - last).days < query.every_days:
            return []
        return [None]
    assert query.first_month is not None
    end = query.last_month or _previous_month(today)
    months = list(months_between(query.first_month, end))
    have = [m for m in months if segment(query, m) in held]
    missing = [m for m in months if segment(query, m) not in held]
    if query.closed:
        return list(missing) if backfill or not have else []
    if backfill or not have:
        wanted = set(missing)
    else:
        # Newer than anything held, plus the last few held months again.
        newest = max(have)
        wanted = {m for m in missing if m > newest}
        wanted |= set(sorted(have)[-(REVISION_MONTHS + 1) :])
    return [m for m in months if m in wanted and (again or held.get(segment(query, m)) != today)]


def capture(
    fetcher: Fetcher,
    landing: Landing,
    *,
    today: date,
    names: Sequence[str] = (),
    backfill: bool = False,
    again: bool = False,
    log: bool = True,
) -> dict[str, int]:
    """Fetch and land what `plan` asks for. Counts of landed, empty and failed.

    With `again`, an answer already held is not landed a second time."""
    counts = {"landed": 0, "empty": 0, "failed": 0}
    held = held_segments(landing)
    for query in QUERIES:
        if names and query.name not in names:
            continue
        for month in plan(query, held, today=today, backfill=backfill, again=again):
            seg = segment(query, month)
            try:
                bodies = fetch_pages(fetcher, query, month)
            except PageError as exc:
                counts["failed"] += 1
                if log:
                    print(f"  {seg}: FAILED {exc}")
                continue
            if not bodies:
                counts["empty"] += 1
                continue
            write = landing.write_if_new if again else landing.write
            entry = write(
                trade_date=today,
                segment=seg,
                file_format="pages",
                url=url(query, page=1, month=month),
                payload=b"\n".join(bodies) + b"\n",
                rows=sum(page_info(b)[0] for b in bodies),
                inner_name=query.name,
                suffix="jsonl",
            )
            if entry is None:
                if log:
                    print(f"  {seg}: unchanged")
                continue
            counts["landed"] += 1
            if log:
                print(f"  {seg}: {len(bodies)} page(s)")
    return counts


def records(payload: bytes) -> Iterator[dict[str, object]]:
    """The records of one landed file, page by page."""
    for line in payload.splitlines():
        if line.strip():
            data = json.loads(line).get("data") or []
            for record in data:
                if isinstance(record, dict):
                    yield record


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument("--backfill", action="store_true", help="every month not yet held")
    parser.add_argument("--only", nargs="*", default=[], help="query names, e.g. cpi_2024")
    parser.add_argument(
        "--again", action="store_true", help="ask even if it landed today; land only what differs"
    )
    parser.add_argument("--no-build", action="store_true", help="land only; skip the store build")
    parser.add_argument(
        "--rebuild", action="store_true", help="rebuild the store from every landing"
    )
    parser.add_argument(
        "--build-only", action="store_true", help="no requests; build from what is landed"
    )
    args = parser.parse_args(argv)
    unknown = [n for n in args.only if n not in BY_NAME]
    if unknown:
        parser.error(f"unknown query: {', '.join(unknown)}; known: {', '.join(BY_NAME)}")
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    counts = {"failed": 0}
    if not args.build_only:
        fetcher = Fetcher(MospiTransport(), FetchPolicy())
        print(f"== MoSPI ({today}{', backfill' if args.backfill else ''}) ==", flush=True)
        counts = capture(
            fetcher, landing, today=today, names=args.only, backfill=args.backfill, again=args.again
        )
        print(
            f"  landed {counts['landed']}, not yet published {counts['empty']}, failed {counts['failed']}"
        )
    if not args.no_build:
        from eulerlab.india_macro import store
        from eulerlab.ingest import holidays

        known = holidays.load_holidays(holidays.REFERENCE)
        added = store.build_mospi(
            landing, now=datetime.now(UTC), rebuild=args.rebuild, holidays=known
        )
        print(f"  store: {added} new observation(s)")
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
