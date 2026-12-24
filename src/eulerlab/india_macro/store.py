"""The India macro store: observations with release-time stamps, read only as of a time.

One table, `data/derived/india_macro/<source>.jsonl`, one JSON row per
observation version, append-only and sorted when rebuilt:

    series          "cpi_2024:combined/cpi_general:yoy"  (query : path : measure)
    dataset, base   "cpi", "2024"
    period          "2026-10"
    value, unit
    event_time      end of the period, IST
    knowledge_time  when a reader could first have known this value
    time_basis      "observed": the landing in which we first saw it
                    "rule": published before capture began; the release
                    calendar's time (`release.py`)
    vintage         "first_seen", "revision" (the value changed in a later
                    landing) or "backfill_latest" (rule-timed, and the value is
                    today's revised one, not the first print)
    landing         the landed file it came from

`build_mospi` adds rows from landings not yet read (its state file lists them)
and `rebuild=True` writes the table again from every landing, byte-identical
for the same files. Reads go through `history`, `latest` and `observations`,
which all take a required `as_of` and sit on `bitemporal.BitemporalStore`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from eulerlab.bitemporal.store import BitemporalStore, Record
from eulerlab.india_macro.release import IST, period_end, release_time
from eulerlab.ingest import mospi
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

DERIVED = data_path("derived/india_macro")
MONTHS = {
    name: number
    for number, name in enumerate(
        (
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
        ),
        start=1,
    )
}


@dataclass(frozen=True)
class Point:
    """One parsed number from one landed record."""

    series: str
    year: int
    month: int
    value: float
    unit: str


def slug(text: object) -> str:
    """Lower case, words joined by `_`. `"Food and Beverages-Overall"` → `food_and_beverages_overall`."""
    out = re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")
    return out or "_"


def number(value: object) -> float | None:
    """A numeric field, or None for null, `"-"`, `"NA"` and the like.

    Never zero for a missing value: a zero inflation print is a claim, a
    missing one is not (the null-rendered-as-zero hazard, TASKS T-3331).
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip().replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def year_month(record: Mapping[str, object]) -> tuple[int, int] | None:
    """Calendar (year, month). A financial year `"2025-26"` puts April-December in 2025."""
    month = MONTHS.get(str(record.get("month", "")).strip().lower())
    raw = str(record.get("year", "")).strip()
    if month is None or not raw:
        return None
    fy = re.fullmatch(r"(\d{4})-(\d{2,4})", raw)
    if fy:
        start = int(fy.group(1))
        return (start if month >= 4 else start + 1), month
    if raw.isdigit():
        return int(raw), month
    return None


QUARTER_END = {"Q1": 6, "Q2": 9, "Q3": 12, "Q4": 3}
"""India's financial year starts in April: Q1 ends in June, Q4 in March of the next year."""


def quarter_end(record: Mapping[str, object]) -> tuple[int, int] | None:
    """The calendar (year, month) a financial-year quarter ends in: 2026-27 Q1 → (2026, 6)."""
    month = QUARTER_END.get(str(record.get("quarter", "")).strip().upper())
    fy = re.fullmatch(r"(\d{4})-\d{2,4}", str(record.get("year", "")).strip())
    if month is None or fy is None:
        return None
    start = int(fy.group(1))
    return (start + 1 if month == 3 else start), month


def _path(*parts: object) -> str:
    return "/".join(slug(p) for p in parts if p not in (None, ""))


WPI_LEVELS = (
    "majorgroup",
    "major_group",
    "group",
    "subgroup",
    "sub_group",
    "sub_subgroup",
    "sub_sub_group",
    "item",
)
"""The 2011-12 base spells the levels `majorgroup`, `subgroup`, `sub_subgroup`; 2022-23
spells them `major_group`, `sub_group`, `sub_sub_group`. A record carries one set."""
RBI_SKIP = {"indicator", "year", "month", "value", "unit", "quarter", "period"}


def points(query: mospi.Query, record: Mapping[str, object]) -> Iterator[Point]:
    """The numbers in one record, named. Unknown shapes yield nothing."""
    ym = quarter_end(record) if query.dataset == "nas" else year_month(record)
    if ym is None:
        return
    pairs: list[tuple[str, object, str]] = []
    if query.dataset == "nas":
        path = _path(
            *(
                record.get(k)
                for k in ("indicator", "industry", "subindustry", "institutional_sector")
            )
        )
        unit = str(record.get("unit") or "")
        pairs = [
            (f"{path}:real", record.get("constant_price"), unit),
            (f"{path}:nominal", record.get("current_price"), unit),
        ]
    elif query.dataset == "cpi" and query.base == "2012":
        path = _path(record.get("sector"), record.get("subgroup") or record.get("group"))
        pairs = [
            (f"{path}:index", record.get("index"), "index"),
            (f"{path}:yoy", record.get("inflation"), "%"),
        ]
    elif query.dataset == "cpi":
        names = [record.get(k) for k in ("division", "group", "class", "sub_class", "item")]
        deepest = next((n for n in reversed(names) if n), None)
        code = record.get("code")
        leaf = f"{code} {deepest}" if code else deepest
        path = _path(record.get("sector"), leaf)
        pairs = [
            (f"{path}:index", record.get("index"), "index"),
            (f"{path}:yoy", record.get("inflation"), "%"),
        ]
    elif query.dataset == "iip":
        path = _path(record.get("type"), record.get("category"), record.get("sub_category"))
        pairs = [
            (f"{path}:index", record.get("index"), "index"),
            (f"{path}:yoy", record.get("growth_rate"), "%"),
        ]
    elif query.dataset == "wpi":
        path = _path(*(record.get(k) for k in WPI_LEVELS))
        pairs = [(f"{path}:index", record.get("index_value"), "index")]
    elif query.dataset == "rbi":
        dims = sorted(k for k in record if k not in RBI_SKIP)
        path = _path(*(record.get(k) for k in dims))
        pairs = [(f"{path}:value", record.get("value"), str(record.get("unit") or ""))]
    for name, raw, unit in pairs:
        value = number(raw)
        if value == 0 and name.endswith(":index"):
            # MoSPI prints an index of 0 for "not available": a fruit out of
            # season, CPI housing in April 2020. No price index is ever zero.
            value = None
        if value is not None:
            yield Point(f"{query.name}:{name}", ym[0], ym[1], value, unit)


def _iso(moment: datetime) -> str:
    return moment.astimezone(IST).isoformat()


@dataclass(frozen=True)
class Source:
    """A landed source this store reads: which landings, and the numbers in each."""

    name: str
    """Also the table's file name: `<name>.jsonl`."""
    tree: str
    wanted: Callable[[ManifestEntry], bool]
    parse: Callable[[ManifestEntry, bytes], Iterable[tuple[str, str, Point]]]
    """(dataset, base, point) for every number in one landed file."""


def _mospi_points(entry: ManifestEntry, payload: bytes) -> Iterator[tuple[str, str, Point]]:
    query = mospi.BY_NAME[entry.inner_name]
    for record in mospi.records(payload):
        for point in points(query, record):
            yield query.dataset, query.base, point


MOSPI = Source("mospi", mospi.TREE, lambda e: e.inner_name in mospi.BY_NAME, _mospi_points)


def rows_from(
    source: Source,
    entries: Iterable[ManifestEntry],
    read: Callable[[ManifestEntry], bytes],
    *,
    capture_start: Mapping[str, datetime],
    last: dict[tuple[str, str], float],
    holidays: frozenset[date] = frozenset(),
) -> list[dict[str, Any]]:
    """New observation rows from these landings, given what is already held.

    `last` maps (series, period) to the value held now and is updated in
    place, so landings can be fed one batch at a time. `capture_start` is the
    first landing of each `inner_name`: a number whose release time falls
    before it was published before we watched, and is timed by the rule.
    """
    out: list[dict[str, Any]] = []
    for entry in entries:
        landed = datetime.fromisoformat(entry.knowledge_time)
        start = capture_start[entry.inner_name]
        seen_here: set[tuple[str, str]] = set()
        for dataset, base, point in source.parse(entry, read(entry)):
            period = f"{point.year:04d}-{point.month:02d}"
            key = (point.series, period)
            if key in seen_here:
                continue  # the same number twice in one landing: keep the first
            seen_here.add(key)
            held = last.get(key)
            if held is not None and held == point.value:
                continue
            event = period_end(point.year, point.month)
            if held is None:
                rule = release_time(dataset, base, point.year, point.month, holidays)
                if rule < start:
                    known, basis, vintage = max(rule, event), "rule", "backfill_latest"
                else:
                    known, basis, vintage = landed, "observed", "first_seen"
            else:
                known, basis, vintage = landed, "observed", "revision"
            last[key] = point.value
            out.append(
                {
                    "series": point.series,
                    "dataset": dataset,
                    "base": base,
                    "period": period,
                    "value": point.value,
                    "unit": point.unit,
                    "event_time": _iso(event),
                    "knowledge_time": _iso(max(known, event)),
                    "time_basis": basis,
                    "vintage": vintage,
                    "source": source.name,
                    "landing": f"{source.tree}/{entry.path}",
                }
            )
    return out


def _capture_start(entries: Iterable[ManifestEntry]) -> dict[str, datetime]:
    out: dict[str, datetime] = {}
    for entry in entries:
        landed = datetime.fromisoformat(entry.knowledge_time)
        name = entry.inner_name
        if name not in out or landed < out[name]:
            out[name] = landed
    return out


def _reader(landing: Landing, tree: str) -> Callable[[ManifestEntry], bytes]:
    def read(entry: ManifestEntry) -> bytes:
        local = landing.root / entry.path
        if local.exists():
            return local.read_bytes()
        from eulerlab.ingest import landing_reader  # a pruned file is read from B2

        return landing_reader.read(f"{tree}/{entry.path}")

    return read


def build(
    source: Source,
    landing: Landing,
    *,
    now: datetime,
    root: Path = DERIVED,
    rebuild: bool = False,
    read: Callable[[ManifestEntry], bytes] | None = None,
    holidays: frozenset[date] = frozenset(),
) -> int:
    """Add rows for landings not yet read. Returns rows added.

    `now` is only checked against: no row may be known after the build that
    wrote it, which would mean a landing stamped in the future.
    """
    table = root / f"{source.name}.jsonl"
    state_path = root / f"{source.name}.state.json"
    entries = sorted(
        (e for e in landing.landings() if source.wanted(e)),
        key=lambda e: (e.knowledge_time, e.path),
    )
    reader = read or _reader(landing, source.tree)
    if rebuild or not table.exists() or not state_path.exists():
        done: set[str] = set()
        last: dict[tuple[str, str], float] = {}
        held_rows: list[dict[str, Any]] = []
    else:
        done = set(json.loads(state_path.read_text(encoding="utf-8")).get("read", []))
        held_rows = _load(table)
        last = {}
        for row in held_rows:  # held rows are in knowledge order per key
            last[(row["series"], row["period"])] = float(row["value"])
    new = [e for e in entries if e.path not in done]
    added = rows_from(
        source, new, reader, capture_start=_capture_start(entries), last=last, holidays=holidays
    )
    for row in added:
        if datetime.fromisoformat(row["knowledge_time"]) > now:
            msg = f"{row['series']} {row['period']}: known {row['knowledge_time']}, after the build at {now}"
            raise ValueError(msg)
    rows = sorted(held_rows + added, key=_row_order)
    root.mkdir(parents=True, exist_ok=True)
    _write(table, rows)
    state = {"read": sorted(done | {e.path for e in new})}
    _write_text(state_path, json.dumps(state, indent=1) + "\n")
    _cached.cache_clear()
    return len(added)


def build_mospi(
    landing: Landing,
    *,
    now: datetime,
    root: Path = DERIVED,
    rebuild: bool = False,
    read: Callable[[ManifestEntry], bytes] | None = None,
    holidays: frozenset[date] = frozenset(),
) -> int:
    """`build` for MoSPI's landings."""
    return build(MOSPI, landing, now=now, root=root, rebuild=rebuild, read=read, holidays=holidays)


def _row_order(row: Mapping[str, Any]) -> tuple[str, str, str]:
    return (str(row["series"]), str(row["period"]), str(row["knowledge_time"]))


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    _write_text(path, "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def _write_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


# --- reading ---------------------------------------------------------------------


@lru_cache(maxsize=4)
def _cached(root: Path, stamp: tuple[tuple[str, float], ...]) -> tuple[dict[str, Any], ...]:
    del stamp  # part of the cache key only: a rewritten table reloads
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.jsonl")):
        rows.extend(_load(path))
    return tuple(rows)


def _stamp(root: Path) -> tuple[tuple[str, float], ...]:
    if not root.exists():
        return ()
    return tuple((p.name, p.stat().st_mtime) for p in sorted(root.glob("*.jsonl")))


def all_rows(root: Path = DERIVED) -> tuple[dict[str, Any], ...]:
    """Every stored row of every source. Not as-of filtered: for builds and checks only."""
    return _cached(root, _stamp(root))


@lru_cache(maxsize=4)
def _cached_by_series(
    root: Path, stamp: tuple[tuple[str, float], ...]
) -> dict[str, tuple[dict[str, Any], ...]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for row in _cached(root, stamp):
        out.setdefault(row["series"], []).append(row)
    return {series: tuple(rows) for series, rows in out.items()}


def series_rows(series: str, root: Path = DERIVED) -> tuple[dict[str, Any], ...]:
    """`all_rows`, for one series. The macro page read every row of every source
    twice per card: 7.7 s to build (2026-12-24)."""
    return _cached_by_series(root, _stamp(root)).get(series, ())


def _aware(as_of: datetime) -> datetime:
    if as_of.tzinfo is None:
        msg = "as_of must carry a time zone"
        raise ValueError(msg)
    return as_of


def observations(
    *,
    as_of: datetime,
    series: str | None = None,
    first_print: bool = False,
    root: Path = DERIVED,
) -> list[dict[str, Any]]:
    """Rows known at `as_of`, oldest knowledge first.

    `first_print=True` leaves out `backfill_latest` rows, whose values are
    today's revised numbers rather than what was printed at the time.
    """
    cutoff = _aware(as_of)
    out = [
        r
        for r in all_rows(root)
        if (series is None or r["series"] == series)
        and datetime.fromisoformat(r["knowledge_time"]) <= cutoff
        and not (first_print and r["vintage"] == "backfill_latest")
    ]
    return sorted(out, key=lambda r: (r["knowledge_time"], r["series"], r["period"]))


def _store(rows: Iterable[Mapping[str, Any]]) -> BitemporalStore:
    return BitemporalStore(
        Record(
            event_time=datetime.fromisoformat(r["event_time"]),
            knowledge_time=datetime.fromisoformat(r["knowledge_time"]),
            key=str(r["period"]),
            value=float(r["value"]),
        )
        for r in rows
    )


def history(
    series: str,
    *,
    as_of: datetime,
    first_print: bool = False,
    root: Path = DERIVED,
) -> list[tuple[str, float, str]]:
    """(period, value, knowledge_time) for one series as a reader at `as_of` saw it.

    For each period, the newest version known by then. Oldest period first.
    """
    cutoff = _aware(as_of)
    rows = [r for r in all_rows(root) if r["series"] == series]
    if first_print:
        rows = [r for r in rows if r["vintage"] != "backfill_latest"]
    store = _store(rows)
    out: list[tuple[str, float, str]] = []
    for period in sorted({str(r["period"]) for r in rows}):
        record = store.latest(as_of=cutoff, key=period)
        if record is not None:
            out.append((period, record.value, record.knowledge_time.astimezone(IST).isoformat()))
    return out


def latest(series: str, *, as_of: datetime, root: Path = DERIVED) -> tuple[str, float, str] | None:
    """The newest period's value known at `as_of`, or None."""
    held = history(series, as_of=as_of, root=root)
    return held[-1] if held else None


def catalog(root: Path = DERIVED) -> list[dict[str, Any]]:
    """One line per series: periods held, first and last period, how timed."""
    by: dict[str, dict[str, Any]] = {}
    for r in all_rows(root):
        entry = by.setdefault(
            r["series"],
            {
                "series": r["series"],
                "dataset": r["dataset"],
                "unit": r["unit"],
                "periods": set(),
                "rule": 0,
                "observed": 0,
            },
        )
        entry["periods"].add(r["period"])
        entry[str(r["time_basis"])] = entry.get(str(r["time_basis"]), 0) + 1
    out = []
    for name in sorted(by):
        entry = by[name]
        periods = sorted(entry.pop("periods"))
        out.append({**entry, "count": len(periods), "first": periods[0], "last": periods[-1]})
    return out
