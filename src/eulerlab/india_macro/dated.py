"""A store table for sources that say when each number was published (ADR-226).

MoSPI's API gives today's revised values and no dates, so `store.build` times a
number by our landing or by the release calendar. Three later sources carry a
date of their own: OEA's core-sector press releases (dated, with an embargo
hour), GSTN's monthly revenue reports (one per month, released on the 1st) and
Grid-India's daily power reports (one per day, uploaded the next morning).
Their readings come with a knowledge time already, so this builder only has
to decide first print against revision and write the rows.

The table is `derived/india_macro/<name>.jsonl`, the same row shape as every
other India macro table, so `store`, `signals` and the dashboard read it with
no change. Parsing a PDF is slow (Grid-India has a file a day since 2013), so
each landing is parsed once and its readings kept in `<name>.readings.cache`
(not `.jsonl`: `store` reads every `*.jsonl` here as a table);
the rows are recomputed from every kept reading on each build, which makes the
table byte-identical for the same landings whatever order they arrived in.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro.release import IST, period_end
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

DERIVED = data_path("derived/india_macro")


@dataclass(frozen=True)
class Reading:
    """One number from one landed file, with when it became public."""

    series: str
    period: str
    """`YYYY-MM` for a month, `YYYY-MM-DD` for a day."""
    value: float
    unit: str
    known: str
    """ISO time with zone: when a reader could first have had this number."""
    basis: str
    """`release_date` (the document's own date), `observed` (our landing or the
    publisher's upload stamp) or `rule` (the release calendar, erring late)."""
    first_print: bool = True
    """False for a number this document repeats from an earlier one (a year-ago
    column): if it is the first we hold of that period, it is not a first print."""


@dataclass(frozen=True)
class DatedSource:
    name: str
    """The table's file name and the rows' `source`."""
    tree: str
    """The landing tree under `data/landing/`."""
    dataset: str
    wanted: Callable[[ManifestEntry], bool]
    readings: Callable[[ManifestEntry, bytes], Iterable[Reading]]
    derive: Callable[[list[Reading]], list[Reading]] | None = None
    """Readings made from all the others (a month's total from its days)."""


def event_time(period: str) -> datetime:
    """The last moment of the period the number is about, IST."""
    if len(period) == 7:
        return period_end(int(period[:4]), int(period[5:7]))
    return datetime.combine(date.fromisoformat(period), time(23, 59, 59), tzinfo=IST)


def rows(source: DatedSource, readings: Iterable[tuple[str, Reading]]) -> list[dict[str, Any]]:
    """Store rows from (landing path, reading) pairs, deterministic for the same set.

    Per (series, period), readings are taken in knowledge order: the first is the
    first print (or `backfill_latest` when it is a repeated column), each later
    different value a revision, an unchanged one nothing.
    """
    ordered = sorted(
        readings,
        key=lambda pr: (pr[1].series, pr[1].period, pr[1].known, pr[0], pr[1].value),
    )
    out: list[dict[str, Any]] = []
    last: dict[tuple[str, str], float] = {}
    for path, r in ordered:
        key = (r.series, r.period)
        held = last.get(key)
        if held is not None and held == r.value:
            continue
        if held is None:
            vintage = "first_seen" if r.first_print else "backfill_latest"
        else:
            vintage = "revision"
        last[key] = r.value
        event = event_time(r.period)
        known = datetime.fromisoformat(r.known)
        out.append(
            {
                "series": r.series,
                "dataset": source.dataset,
                "base": "",
                "period": r.period,
                "value": r.value,
                "unit": r.unit,
                "event_time": event.isoformat(),
                "knowledge_time": max(known, event).astimezone(IST).isoformat(),
                "time_basis": r.basis,
                "vintage": vintage,
                "source": source.name,
                "landing": f"{source.tree}/{path}" if path else "",
            }
        )
    return sorted(out, key=lambda row: (row["series"], row["period"], row["knowledge_time"]))


def _write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def build(
    source: DatedSource,
    landing: Landing,
    *,
    now: datetime,
    root: Path = DERIVED,
    rebuild: bool = False,
    read: Callable[[ManifestEntry], bytes] | None = None,
    log: Callable[[str], None] = print,
) -> int:
    """Parse landings not parsed yet, then write the table. Returns rows in it.

    `rebuild=True` parses every landing again (after a parser fix). A landing
    whose file cannot be read is skipped and tried again on the next build.
    """
    cache = root / f"{source.name}.readings.cache"
    table = root / f"{source.name}.jsonl"
    held: dict[str, list[Reading]] = {}
    if cache.exists() and not rebuild:
        for line in cache.read_text(encoding="utf-8").splitlines():
            if line.strip():
                raw = json.loads(line)
                held[raw["landing"]] = [Reading(**r) for r in raw["readings"]]
    from eulerlab.india_macro import store

    reader = read or store._reader(landing, source.tree)
    for entry in sorted(landing.landings(), key=lambda e: e.path):
        if entry.path in held or not source.wanted(entry):
            continue
        try:
            payload = reader(entry)
        except Exception as exc:  # a pruned file B2 cannot serve now: next build
            log(f"  {entry.path}: not read ({type(exc).__name__}: {exc})")
            continue
        held[entry.path] = list(source.readings(entry, payload))
    pairs = [(path, r) for path in sorted(held) for r in held[path]]
    if source.derive is not None:
        pairs += [("", r) for r in source.derive([r for _, r in pairs])]
    out = rows(source, pairs)
    for row in out:
        if datetime.fromisoformat(row["knowledge_time"]) > now + timedelta(minutes=5):
            msg = f"{row['series']} {row['period']}: known {row['knowledge_time']}, after the build at {now}"
            raise ValueError(msg)
    root.mkdir(parents=True, exist_ok=True)
    _write(
        cache,
        "".join(
            json.dumps(
                {"landing": path, "readings": [asdict(r) for r in held[path]]}, sort_keys=True
            )
            + "\n"
            for path in sorted(held)
        ),
    )
    _write(table, "".join(json.dumps(r, sort_keys=True) + "\n" for r in out))
    store._cached.cache_clear()
    return len(out)


def known_at(day: date, at: time) -> str:
    return datetime.combine(day, at, tzinfo=IST).isoformat()
