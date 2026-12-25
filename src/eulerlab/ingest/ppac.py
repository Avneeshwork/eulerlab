"""`make india-macro` (part) — India's fuel demand, monthly, from PPAC.

The Petroleum Planning & Analysis Cell (Ministry of Petroleum) publishes
domestic consumption of each product (LPG, petrol, diesel, ATF, bitumen and
others, in thousand tonnes) by financial year. Its products-wise page fills
its table from a JSON endpoint, `AjaxController/getConsumptionPetroleumProductsData`
(form post: `financialYear=2026-2027`, `reportBy=1`, `pageId=43`), found in
the page's own script on 2026-11-28 (research 210). It answers for 2023-24
onwards; older years are in a historical Excel file, not read here (T-4735).

Diesel (HSD) and petrol (MS) demand track trucking and mobility, bitumen road
building, ATF air travel: activity signals that print a month after the
month, sooner than IIP.

Each financial year's answer lands as served under `landing/ppac/`. The
current year is fetched every run (a month's figure is provisional and
revised); a past year once. Rows go to `derived/india_macro/ppac.jsonl` through
`india_macro.store.build`, timed like MoSPI's: by our landing, or before
capture began by the release rule (the 10th of the next month, A-170).
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime
from pathlib import Path

from eulerlab.india_macro import store
from eulerlab.india_macro.release import IST
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

TREE = "ppac"
DEFAULT_LANDING = data_path("landing") / TREE
URL = "https://ppac.gov.in/AjaxController/getConsumptionPetroleumProductsData"
FIRST_FY = 2023
FY_MONTHS = (
    ("april", 4),
    ("may", 5),
    ("june", 6),
    ("july", 7),
    ("august", 8),
    ("september", 9),
    ("october", 10),
    ("november", 11),
    ("december", 12),
    ("january", 1),
    ("february", 2),
    ("march", 3),
)


def fy_label(start: int) -> str:
    return f"{start}-{start + 1}"


def current_fy(today: date) -> int:
    return today.year if today.month >= 4 else today.year - 1


def form(start: int) -> dict[str, str]:
    return {"financialYear": fy_label(start), "reportBy": "1", "pageId": "43"}


def products(payload: bytes) -> list[dict[str, object]]:
    """The product rows of one answer: the ones with a `title` and month fields.

    The table's footnotes come back as rows too (title only); they are left out.
    """
    parsed = json.loads(payload)
    result = parsed.get("result") if isinstance(parsed, dict) else None
    rows = result.values() if isinstance(result, dict) else []
    return [r for r in rows if isinstance(r, dict) and "april" in r and r.get("title")]


def points(start: int, payload: bytes) -> Iterator[store.Point]:
    for row in products(payload):
        name = store.slug(re.sub(r"<[^>]+>", "", str(row["title"])))
        for field, month in FY_MONTHS:
            value = store.number(row.get(field))
            if value is None:
                continue
            year = start if month >= 4 else start + 1
            yield store.Point(f"ppac:consumption/{name}:kt", year, month, value, "'000 tonnes")


def _parse(entry: ManifestEntry, payload: bytes) -> Iterator[tuple[str, str, store.Point]]:
    start = int(entry.segment.removeprefix("consumption-")[:4])
    for point in points(start, payload):
        yield "ppac", "", point


SOURCE = store.Source("ppac", TREE, lambda e: e.segment.startswith("consumption-"), _parse)


def capture(
    post: Callable[[str, dict[str, str]], bytes],
    landing: Landing,
    *,
    today: date,
    again: bool = False,
    log: Callable[[str], None] = print,
) -> int:
    """Land each financial year not yet held, and the current one again. Returns files landed.

    `again` asks for the current year even when it landed today, and lands it
    only if the answer changed (ADR-259).
    """
    held = {(day, seg) for day, seg in landing.entries()}
    segments = {seg for _, seg in held}
    landed = 0
    now_fy = current_fy(today)
    for start in range(FIRST_FY, now_fy + 1):
        seg = f"consumption-{fy_label(start)}"
        if ((today.isoformat(), seg) in held and not again) or (seg in segments and start < now_fy):
            continue
        body = post(URL, form(start))
        if not products(body):
            log(f"  {seg}: no products in the answer (not landed)")
            continue
        write = landing.write_if_new if again else landing.write
        entry = write(
            trade_date=today,
            segment=seg,
            file_format="json",
            url=f"{URL}?{urllib.parse.urlencode(form(start))}",
            payload=body,
            rows=len(products(body)),
            inner_name="consumption",
            suffix="json",
        )
        if entry is None:
            log(f"  {seg}: unchanged")
            continue
        landed += 1
        log(f"  {seg}: {len(products(body))} products")
    return landed


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.ingest.rbi import HttpClient

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument(
        "--again", action="store_true", help="ask even if it landed today; land only what differs"
    )
    args = parser.parse_args(argv)
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    print(f"== PPAC fuel consumption ({today}) ==", flush=True)
    failed = 0
    try:
        capture(HttpClient(interval_s=2.0).post, landing, today=today, again=args.again)
    except Exception as exc:  # one source failing must not stop the nightly run
        failed = 1
        print(f"  FAILED {type(exc).__name__}: {exc}")
    added = store.build(SOURCE, Landing(args.landing), now=datetime.now(UTC), rebuild=args.rebuild)
    print(f"  store: {added} new observation(s)")
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
