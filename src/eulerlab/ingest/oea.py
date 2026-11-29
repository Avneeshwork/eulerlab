"""`make india-macro` (part) — the Index of Eight Core Industries, from OEA's press releases.

The Office of the Economic Adviser (DPIIT) publishes the core-sector index each
month as a PDF press release: coal, crude oil, natural gas, refinery products,
fertilizers, steel, cement, electricity (and iron ore from the 2022-23 base),
with the overall index, for the last 13 months, index and growth on a year
before. Every release since April 2011 is kept on its archive page
(`ici_press_release_archive.asp`, files `IPR_YYYY_MM.pdf` named by the data
month); the newest is linked from the home page (`Press_Release_ICI_YYYYMMDD.pdf`,
named by its release date). Found 2026-11-29 (research 212).

Why it failed before: the server sends its certificate without the Let's
Encrypt intermediate (YR1), so a strict client cannot build the chain and the
connection looked dead (research 004, 210). The intermediate is kept at
`config/certs/lets-encrypt-yr1.crt` and trusted for this host only.

Each release lands once under `landing/oea/`, keyed by its data month. A
number is known from the release's own date: the embargo hour when it says
one (17:00), else its "Dated:" line at 17:30, else the calendar rule (the last
day of the next month until 2025, A-173). Its reference month is a first
print; the twelve months before it are revisions where they changed.
"""

from __future__ import annotations

import argparse
import io
import re
import ssl
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from eulerlab.india_macro import dated
from eulerlab.india_macro.release import AFTER_CLOSE, IST, next_session
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

TREE = "oea"
DEFAULT_LANDING = data_path("landing") / TREE
SITE = "https://eaindustry.nic.in/"
ARCHIVE = SITE + "ici_press_release_archive.asp"
CERT = Path(__file__).resolve().parents[3] / "config" / "certs" / "lets-encrypt-yr1.crt"
EMBARGO = time(17, 0)
MONTHS = {
    m: i
    for i, m in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}
SECTORS = (
    ("coal", "Coal"),
    ("crude_oil", "Crude Oil"),
    ("natural_gas", "Natural Gas"),
    ("refinery_products", "Refinery Products"),
    ("fertilizers", "Fertilizers"),
    ("steel", "Steel"),
    ("cement", "Cement"),
    ("electricity", "Electricity"),
    ("iron_ore", "Iron Ore"),
    ("overall", "Overall"),
)
_MONTH_ROW = re.compile(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-' ]?(\d{2})\b")
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def context() -> ssl.SSLContext:
    """The default trust store plus the Let's Encrypt intermediate OEA's server leaves out.

    Partial-chain verification lets that intermediate stand as the anchor; the
    host name and the signature on the server's certificate are still checked.
    """
    ctx = ssl.create_default_context()
    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
    except ImportError:  # pragma: no cover - certifi ships with the project's HTTP stack
        pass
    ctx.load_verify_locations(str(CERT))
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return ctx


# --- parsing -----------------------------------------------------------------------


def text_of(payload: bytes) -> str:
    """The PDF's text, page by page. Empty for a scanned release with no text layer."""
    import pypdf

    try:
        reader = pypdf.PdfReader(io.BytesIO(payload))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:  # a damaged file reads as no text, and lands no numbers
        return ""


def _month(word: str) -> int | None:
    return MONTHS.get(word.strip().lower()[:3])


def release_moment(text: str) -> tuple[datetime, str] | None:
    """When the release says it was published, and how sure: its embargo hour or its date."""
    flat = re.sub(r"\s+", " ", text)
    embargo = re.search(
        r"till\s*5[.:]\s*00\s*(?:PM|P\.M\.)[^0-9]{0,25}(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s*(\d{4})",
        flat,
        re.IGNORECASE,
    )
    if embargo:
        month = _month(embargo.group(2))
        if month:
            day = date(int(embargo.group(3)), month, int(embargo.group(1)))
            return datetime.combine(day, EMBARGO, tzinfo=IST), "embargo"
    stamped = re.search(
        r"Dated?\s*:?\s*([A-Za-z]+)\s*(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})", flat, re.IGNORECASE
    )
    if stamped:
        month = _month(stamped.group(1))
        if month:
            try:
                day = date(int(stamped.group(3)), month, int(stamped.group(2)))
            except ValueError:
                return None
            return datetime.combine(day, AFTER_CLOSE, tzinfo=IST), "dated"
    return None


def rule_moment(year: int, month: int) -> datetime:
    """ASSUMPTION: an undated release came out by the last day of the next month (A-173).

    The calendar moved to the 20th of the next month in 2025; every release
    since carries an embargo line, so this rule only times older, undated ones,
    and the last day errs late.
    """
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    end = (date(ny + 1, 1, 1) if nm == 12 else date(ny, nm + 1, 1)) - timedelta(days=1)
    return datetime.combine(next_session(end), AFTER_CLOSE, tzinfo=IST)


def base_of(text: str) -> str:
    """`2004`, `2011` or `2022`: the base year the release's tables are on."""
    found = re.search(r"Base(?:\s*Year)?\s*:?\s*(\d{4})\s*-\s*\d{2}", text, re.IGNORECASE)
    return found.group(1) if found else ""


def _header(line: str) -> list[str] | None:
    """The sector columns of a table header, in order; None if this is not one."""
    if not line.lower().startswith("sector"):
        return None
    found = []
    lower = re.sub(r"\s+", " ", line.lower())
    for key, label in SECTORS:
        at = lower.find(label.lower())
        if at >= 0:
            found.append((at, key))
    names = [key for _, key in sorted(found)]
    return names if len(names) >= 8 else None


def tables(text: str) -> Iterator[tuple[str, int, int, list[str], list[float]]]:
    """(measure, year, month, sector keys, values) for each month row of each monthly table.

    `measure` is `index` or `yoy`, from the header and the line before it. A
    month label printed on its own line with "(P)" under it is joined with
    the numbers that follow.
    """
    lines = [ln.strip() for ln in text.splitlines()]
    names: list[str] | None = None
    measure = "index"
    recent = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lower().startswith("sector"):
            # Older releases break the header over several lines: join it up to
            # the weights row.
            k = i
            while (
                k + 1 < len(lines) and k - i < 12 and not lines[k + 1].lower().startswith("weight")
            ):
                k += 1
            joined = " ".join(lines[i : k + 1])
            header = _header(joined)
            if header is not None:
                names = header
                words = (recent + " " + joined).lower()
                measure = "yoy" if ("growth" in words or "yoy" in words) else "index"
                i = k + 1
                continue
        found = _MONTH_ROW.match(line) if names else None
        if names is not None and found:
            rest = line[found.end() :]
            j = i
            values = [float(v) for v in _NUMBER.findall(re.sub(r"\(P\)|\*", " ", rest))]
            while len(values) < len(names) and j + 1 < len(lines):
                nxt = lines[j + 1]
                if _MONTH_ROW.match(nxt) or nxt.lower().startswith("sector"):
                    break
                j += 1
                values += [float(v) for v in _NUMBER.findall(re.sub(r"\(P\)|\*", " ", nxt))]
            if len(values) == len(names):
                month = MONTHS[found.group(1).lower()]
                yield measure, 2000 + int(found.group(2)), month, names, values
            i = j + 1
            continue
        if line and not line.lower().startswith("weight"):
            recent = line
            if names and not found and not line[:1].isdigit():
                names = names if line.lower().startswith(("(p)", "*", "data for")) else None
        i += 1


def readings(text: str, *, fallback: tuple[int, int] | None = None) -> list[dated.Reading]:
    """Every number in one release, timed by the release, newest month a first print."""
    base = base_of(text)
    rows = list(tables(text))
    if not base or not rows:
        return []
    reference = max((y, m) for _, y, m, _, _ in rows)
    moment = release_moment(text)
    if moment is not None:
        known, basis = moment[0], "release_date"
    else:
        ry, rm = fallback or reference
        known, basis = rule_moment(ry, rm), "rule"
    out: list[dated.Reading] = []
    seen: set[tuple[str, str]] = set()
    for measure, year, month, names, values in rows:
        period = f"{year:04d}-{month:02d}"
        for key, value in zip(names, values, strict=True):
            series = f"ici_{base}:{key}:{measure}"
            if (series, period) in seen:
                continue
            seen.add((series, period))
            out.append(
                dated.Reading(
                    series=series,
                    period=period,
                    value=value,
                    unit="%" if measure == "yoy" else "index",
                    known=known.isoformat(),
                    basis=basis,
                    first_print=(year, month) == reference,
                )
            )
    return out


def _data_month(entry: ManifestEntry) -> tuple[int, int] | None:
    found = re.fullmatch(r"ici-(\d{4})-(\d{2})", entry.segment)
    return (int(found.group(1)), int(found.group(2))) if found else None


def _parse(entry: ManifestEntry, payload: bytes) -> list[dated.Reading]:
    return readings(text_of(payload), fallback=_data_month(entry))


SOURCE = dated.DatedSource("oea", TREE, "ici", lambda e: e.segment.startswith("ici-"), _parse)


# --- capture -----------------------------------------------------------------------


def archive_links(page: str) -> dict[tuple[int, int], str]:
    """(year, month) → URL of every archived release on the archive page."""
    out: dict[tuple[int, int], str] = {}
    for path, year, month in re.findall(
        r'href="(archive_data/ici_press_release/IPR_(\d{4})_(\d{2})\.pdf)"', page
    ):
        out[(int(year), int(month))] = SITE + path
    return out


def current_link(page: str) -> tuple[date, str] | None:
    """The newest release linked from a page: its release date and URL."""
    found = sorted(re.findall(r'href="(eight_core_infra/Press_Release_ICI_(\d{8})\.pdf)"', page))
    if not found:
        return None
    path, stamp = found[-1]
    return datetime.strptime(stamp, "%Y%m%d").replace(tzinfo=IST).date(), SITE + path


def reference_month(text: str) -> tuple[int, int] | None:
    rows = list(tables(text))
    return max((y, m) for _, y, m, _, _ in rows) if rows else None


def capture(
    get: Callable[[str], bytes],
    landing: Landing,
    *,
    today: date,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Land the newest release and every archived one not held. Counts landed and failed."""
    counts = {"landed": 0, "failed": 0}
    held = {seg for _, seg in landing.entries()}
    candidates: list[tuple[tuple[int, int] | None, str]] = []
    for page_url in (SITE, ARCHIVE):
        try:
            page = get(page_url).decode("utf-8", "replace")
        except Exception as exc:
            counts["failed"] += 1
            log(f"  {page_url}: FAILED {type(exc).__name__}: {exc}")
            continue
        newest = current_link(page)
        if newest is not None:
            candidates.append((None, newest[1]))
        if page_url == ARCHIVE:
            candidates += sorted(archive_links(page).items())
    seen: set[str] = set()
    for month, url in candidates:
        if url in seen:
            continue
        seen.add(url)
        if month is not None and f"ici-{month[0]:04d}-{month[1]:02d}" in held:
            continue
        try:
            body = get(url)
        except Exception as exc:
            counts["failed"] += 1
            log(f"  {url}: FAILED {type(exc).__name__}: {exc}")
            continue
        text = text_of(body)
        found = reference_month(text) or month
        if found is None:
            log(f"  {url}: no month table (not landed)")
            continue
        segment = f"ici-{found[0]:04d}-{found[1]:02d}"
        if segment in held:
            continue
        moment = release_moment(text)
        day = moment[0].date() if moment else rule_moment(*found).date()
        landing.write(
            trade_date=min(day, today),
            segment=segment,
            file_format="pdf",
            url=url,
            payload=body,
            rows=len(readings(text, fallback=found)),
            inner_name="ici",
            suffix="pdf",
        )
        held.add(segment)
        counts["landed"] += 1
        log(f"  {segment}: landed ({url.rsplit('/', 1)[-1]})")
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.ingest.rbi import HttpClient

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument("--rebuild", action="store_true", help="parse every landing again")
    parser.add_argument("--build-only", action="store_true", help="no requests")
    args = parser.parse_args(argv)
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    print(f"== OEA core industries ({today}) ==", flush=True)
    failed = 0
    if not args.build_only:
        client = HttpClient(interval_s=2.0, context=context())
        counts = capture(client.get, landing, today=today, log=lambda s: print(s, flush=True))
        failed = counts["failed"]
        print(f"  {counts}")
    rows = dated.build(SOURCE, Landing(args.landing), now=datetime.now(UTC), rebuild=args.rebuild)
    print(f"  store: {rows} rows")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
