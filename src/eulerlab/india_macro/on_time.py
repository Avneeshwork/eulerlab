"""`make india-macro-due` — fetch each official number soon after it is released (ADR-259).

`make india-macro` asks every source once a night, so a 16:00 release was held
at 19:50 at best, and days late when a night was missed (November 2026's CPI by
a day, the September quarter's GDP by five). This runs every half hour and asks
a source only when the release calendar says one of its numbers should be out
and the store does not hold it.

One look:

1. `missing` compares the newest period held of each headline series with the
   release calendar (`release.release_time`, RBI's weekly statistics and
   meeting schedule, the daily power report).
2. A missing number is asked for from shortly before its release. Asks get
   further apart the longer it is overdue (`pause`): each look for six hours,
   then two hours apart, then six, then a day.
3. `again=True` lets a source be asked twice in one day. A second answer that
   differs lands beside the first in its own file; the same bytes land nothing.
4. A number not held at 09:00 the day after it was due is late: one Telegram
   message, and the Economy tab says so.
5. Once a day from 20:30 every source is asked once as `make india-macro` does,
   for revisions and for what has no release date (daily rates, monthly tables).

It takes the `feed` lock, and skips the look when `make daily` or the refresh
button holds it. With nothing due it makes no request and takes no lock.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.india_macro import release
from eulerlab.india_macro.store import DERIVED
from eulerlab.ingest import rbi

IST = release.IST
STATE = "on_time.state.json"
SWEEP_AT = time(20, 30)
LATE_AT = time(9, 0)
POLICY_TIME = time(10, 0)
"""The governor's statement starts at 10:00 IST on the decision day."""
FORGET_DECISION = timedelta(days=10)
"""A decision day this old with no resolution was a meeting RBI moved."""
TREES = {
    "mospi": "mospi",
    "rbi": "rbi",
    "ppac": "ppac",
    "oea": "oea",
    "gstn": "gstn",
    "grid_india": "grid_india",
}
"""Each source module under `eulerlab.ingest` and its landing tree, in the order they run."""
AGAIN = {"mospi", "rbi", "ppac"}
"""Sources that ask once a day unless told `--again`; the others ask for what is not held."""


@dataclass(frozen=True)
class Release:
    label: str
    source: str
    series: str
    """The headline series: when it holds a period, the release has landed."""
    signal: str
    """The number the Economy tab puts on its chart for this release."""
    dataset: str = ""
    base: str = ""
    every: str = "month"
    """`month`, `quarter`, `week` (RBI, Fridays), `decision` (policy) or `day` (power)."""
    lead: timedelta = timedelta(0)
    """How long before the calendar's stamp to start asking; the stamps err late."""
    late_days: int = 1
    """Days after the due date, at 09:00, that a missing number is called late."""
    queries: tuple[str, ...] = ()
    """MoSPI query names to ask for; empty asks the source as a whole."""


RELEASES: tuple[Release, ...] = (
    Release(
        "CPI",
        "mospi",
        "cpi_2024:combined/cpi_general:yoy",
        "cpi_yoy",
        "cpi",
        "2024",
        lead=timedelta(minutes=90),  # out at 16:00, stamped 17:30
        queries=("cpi_2024",),
    ),
    Release(
        "WPI",
        "mospi",
        "wpi_2022:wholesale_price_index:index",
        "wpi_yoy",
        "wpi",
        "2022-23",
        queries=("wpi_2022",),
    ),
    Release(
        "IIP",
        "mospi",
        "iip_2022:general/general:index",
        "iip_yoy",
        "iip",
        "2022-23",
        lead=timedelta(minutes=90),
        queries=("iip_2022",),
    ),
    Release(
        "GDP",
        "mospi",
        "nas_2022_gdp:gross_domestic_product:real",
        "gdp_real_yoy",
        "nas",
        "2022-23",
        every="quarter",
        lead=timedelta(minutes=90),
        queries=("nas_2022_gdp", "nas_2022_gva", "nas_2022_gfcf", "nas_2022_pfce", "nas_2022_gfce"),
    ),
    # PPAC has no fixed day: October's was up on the 6th, against the rule's 10th (A-170).
    Release(
        "Fuel demand",
        "ppac",
        "ppac:consumption/hsd:kt",
        "diesel_demand_yoy",
        "ppac",
        lead=timedelta(days=5),
    ),
    Release(
        "Core sector",
        "oea",
        "ici_2022:overall:index",
        "core_yoy",
        "ici",
        lead=timedelta(minutes=30),  # out at 17:00
    ),
    Release(
        "GST collections",
        "gstn",
        "gst:gross_total:inr_cr",
        "gst_gross_yoy",
        "gst",
        lead=timedelta(hours=8),  # `gstn.capture` looks from noon
    ),
    Release(
        "Power demand (month)",
        "grid_india",
        "grid_india:all_india/energy_met_month:mu",
        "power_demand_yoy",
        "power",
        lead=timedelta(hours=7),
    ),
    Release(
        "RBI weekly statistics",
        "rbi",
        "rbi_wss:forex/total:usd_mn",
        "fx_reserves_usd",
        every="week",
        lead=timedelta(minutes=60),
    ),
    Release("RBI policy decision", "rbi", "rbi_mpc:policy_repo:pct", "repo_rate", every="decision"),
    Release(
        "Daily power report",
        "grid_india",
        "grid_india:all_india/energy_met:mu",
        "power_demand_yoy",
        every="day",
        lead=timedelta(hours=2),
        late_days=3,
    ),
)


@dataclass(frozen=True)
class Missing:
    """The oldest number of one release that could be out and is not held."""

    release: Release
    period: str
    due: datetime

    @property
    def key(self) -> str:
        return f"{self.release.label} {self.period}"

    @property
    def late_from(self) -> datetime:
        day = self.due.astimezone(IST).date() + timedelta(days=self.release.late_days)
        return datetime.combine(day, LATE_AT, tzinfo=IST)

    def late(self, now: datetime) -> bool:
        return now >= self.late_from


# --- what is held, and what should be ------------------------------------------------


def newest_held(now: datetime, root: Path = DERIVED) -> dict[str, str]:
    """Newest period known by `now` of each headline series.

    Reads the lines that name one of the series, not the whole store: the
    MoSPI table alone is 140 MB and this runs every half hour.
    """
    out: dict[str, str] = {}
    for source in {r.source for r in RELEASES}:
        path = root / f"{source}.jsonl"
        if not path.exists():
            continue
        names = [r.series for r in RELEASES if r.source == source]
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if not any(name in line for name in names):
                    continue
                row = json.loads(line)
                series, period = str(row["series"]), str(row["period"])
                if series not in names or period <= out.get(series, ""):
                    continue
                if datetime.fromisoformat(str(row["knowledge_time"])) <= now:
                    out[series] = period
    return out


def _after(
    item: Release, held: str, holidays: frozenset[date], decisions: Sequence[date]
) -> Iterator[tuple[str, datetime, datetime]]:
    """(period, due, ask from) for each period after `held`, oldest first."""
    if item.every in {"month", "quarter"}:
        step = 3 if item.every == "quarter" else 1
        year, month = int(held[:4]), int(held[5:7])
        while True:
            year, month = release._add_months(year, month, step)
            due = release.release_time(item.dataset, item.base, year, month, holidays)
            yield f"{year:04d}-{month:02d}", due, due - item.lead
    elif item.every == "week":
        # Published on Fridays, as on the Friday before. On a holiday it comes
        # a session later or a day early, so asking still starts that Friday.
        as_on = date.fromisoformat(held)
        while True:
            as_on += timedelta(days=7)
            friday = as_on + timedelta(days=7)
            due = datetime.combine(
                release.next_session(friday, holidays), release.AFTER_CLOSE, tzinfo=IST
            )
            start = datetime.combine(friday, release.AFTER_CLOSE, tzinfo=IST) - item.lead
            yield as_on.isoformat(), due, start
    elif item.every == "decision":
        for day in sorted(decisions):
            if day.isoformat() > held:
                due = datetime.combine(day, POLICY_TIME, tzinfo=IST)
                yield day.isoformat(), due, due - item.lead
    else:
        day = date.fromisoformat(held)
        while True:
            day += timedelta(days=1)
            due = datetime.combine(day + timedelta(days=1), time(12, 0), tzinfo=IST)
            yield day.isoformat(), due, due - item.lead


def missing(
    now: datetime,
    held: Mapping[str, str],
    *,
    holidays: frozenset[date] = frozenset(),
    decisions: Sequence[date] = (),
) -> list[Missing]:
    """Each release whose next number could be out by `now` and is not held.

    A series with nothing held at all is a backfill's business, not this one's.
    """
    out = []
    for item in RELEASES:
        newest = held.get(item.series)
        if newest is None:
            continue
        for period, due, start in _after(item, newest, holidays, decisions):
            if start > now:
                break
            if item.every == "decision" and now - due > FORGET_DECISION:
                continue
            out.append(Missing(item, period, due))
            break
    return out


def pause(now: datetime, due: datetime) -> timedelta:
    """How long to leave between two asks for a number due at `due`."""
    overdue = now - due
    if overdue < -timedelta(days=1):
        return timedelta(hours=12)
    if overdue < timedelta(hours=6):
        return timedelta(0)
    if overdue < timedelta(days=2):
        return timedelta(hours=2)
    if overdue < timedelta(days=7):
        return timedelta(hours=6)
    return timedelta(days=1)


def to_ask(found: Sequence[Missing], asked: Mapping[str, str], now: datetime) -> list[Missing]:
    """The missing numbers whose pause since the last ask is over."""
    slack = timedelta(minutes=5)  # a look a few seconds early still counts as the next one
    return [
        m
        for m in found
        if m.key not in asked
        or now - datetime.fromisoformat(asked[m.key]) >= pause(now, m.due) - slack
    ]


def sweep_due(now: datetime, swept: str) -> bool:
    """Whether the once-a-day ask of every source has not run since the last 20:30."""
    local = now.astimezone(IST)
    slot = datetime.combine(local.date(), SWEEP_AT, tzinfo=IST)
    if slot > local:
        slot -= timedelta(days=1)
    return not swept or datetime.fromisoformat(swept) < slot


# --- one look ------------------------------------------------------------------------


def read_state(root: Path = DERIVED) -> dict[str, Any]:
    try:
        loaded = json.loads((root / STATE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def write_state(state: Mapping[str, Any], root: Path = DERIVED) -> None:
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / (STATE + ".part")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(root / STATE)


def run_source(source: str, args: Sequence[str]) -> int:
    """Run one source's own command in this process: fetch, land, build its table."""
    from importlib import import_module

    code: int = import_module(f"eulerlab.ingest.{source}").main(list(args))
    return code


def upload(trees: Sequence[str]) -> int:
    """Copy these landing trees to the bucket. Nothing local is deleted here."""
    from eulerlab.ingest import sync_cloud

    return sync_cloud.main(["--only", *trees])


def _telegram(text: str) -> bool:
    from eulerlab import notify

    return notify.send(text).sent


def _message(late: Sequence[Missing]) -> str:
    lines = [
        f"{m.release.label} for {m.period}, due {m.due.astimezone(IST):%-d %b %H:%M}" for m in late
    ]
    return "Economy data is late:\n" + "\n".join(lines) + "\nStill asking for it."


def look(
    now: datetime,
    *,
    root: Path = DERIVED,
    holidays: frozenset[date] = frozenset(),
    run: Callable[[str, Sequence[str]], int] = run_source,
    send: Callable[[str], bool] = _telegram,
    mirror: Callable[[Sequence[str]], int] = upload,
    log: Callable[[str], None] = print,
) -> list[str]:
    """One half-hourly look. Returns the sources asked."""
    from eulerlab.ingest.filelock import Busy, exclusive

    state = read_state(root)
    decisions = rbi.scheduled_decisions(root / rbi.SCHEDULE.name)

    def gone() -> list[Missing]:
        # What has just landed is known from its landing, a moment after `now`.
        held = newest_held(max(now, datetime.now(IST)), root)
        return missing(now, held, holidays=holidays, decisions=decisions)

    found = gone()
    asked = {k: v for k, v in state.get("asked", {}).items() if k in {m.key for m in found}}
    wanted = to_ask(found, asked, now)
    sweep = sweep_due(now, str(state.get("swept_at", "")))
    problems: dict[str, str] = dict(state.get("problems", {}))
    ran: list[str] = []
    if wanted or sweep:
        try:
            with exclusive("feed", wait=False, what="make india-macro-due"):
                for source in TREES:
                    mine = [m for m in wanted if m.release.source == source]
                    if not mine and not sweep:
                        continue
                    failed = _ask(source, mine, sweep=sweep, run=run)
                    ran.append(source)
                    if failed:
                        problems[source] = failed
                        log(f"  {source}: {failed}")
                    else:
                        problems.pop(source, None)
                for m in wanted:
                    asked[m.key] = now.isoformat()
                if sweep and any(s not in problems for s in ran):  # all failed: no network
                    state["swept_at"] = now.isoformat()
                try:
                    if mirror([TREES[s] for s in ran]):
                        log("  not uploaded; the nightly run sends it")
                except (Exception, SystemExit) as exc:  # a dead bucket must not hide the number
                    log(f"  not uploaded: {type(exc).__name__}: {exc}")
        except Busy as exc:
            log(f"  another data run is going, next look in half an hour ({exc})")
    if ran:
        before = {m.key for m in found}
        found = gone()
        for key in sorted(before - {m.key for m in found}):
            log(f"  landed: {key}")
    told = {k: v for k, v in state.get("told", {}).items() if k in {m.key for m in found}}
    late = [m for m in found if m.late(now) and m.key not in told]
    if late and send(_message(late)):
        told.update({m.key: now.isoformat() for m in late})
    state.update(asked=asked, told=told, problems=problems, checked_at=now.isoformat())
    write_state(state, root)
    for m in found:
        log(f"  {'late' if m.late(now) else 'waiting for'}: {m.key}, due {m.due:%Y-%m-%d %H:%M}")
    return ran


def _ask(
    source: str,
    mine: Sequence[Missing],
    *,
    sweep: bool,
    run: Callable[[str, Sequence[str]], int],
) -> str:
    """Run one source for what is missing, and once plainly on the daily sweep. '' when it worked."""
    calls: list[list[str]] = []
    if mine:
        args = ["--again"] if source in AGAIN else []
        queries = [q for m in mine for q in m.release.queries]
        calls.append([*args, *(["--only", *queries] if queries else [])])
    if sweep and (not calls or source in AGAIN):
        calls.append([])
    try:
        codes = [run(source, args) for args in calls]
    except (Exception, SystemExit) as exc:  # one source must not stop the others
        return f"{type(exc).__name__}: {exc}"[:200]
    return "a request failed" if any(codes) else ""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="say what is missing; ask nothing")
    args = parser.parse_args(argv)
    from eulerlab.ingest import holidays

    now = datetime.now(IST)
    known = holidays.load_holidays(holidays.REFERENCE)
    print(f"== India macro releases ({now:%Y-%m-%d %H:%M}) ==", flush=True)
    if args.dry_run:
        found = missing(now, newest_held(now), holidays=known, decisions=rbi.scheduled_decisions())
        for m in found:
            print(f"  {'late' if m.late(now) else 'waiting for'}: {m.key}, due {m.due}")
        print(f"  {len(found)} missing")
        return 0
    asked = look(now, holidays=known, log=lambda s: print(s, flush=True))
    print(f"  asked: {', '.join(asked) or 'nobody, nothing is due'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
