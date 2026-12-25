"""`make rbi` — RBI's weekly statistics, policy decisions and current rates from rbi.org.in.

RBI's website disclaimer prohibits caching its content. The operator read that
and chose to collect anyway (2026-11-28, ADR-224), as with NSE (ADR-006). So
this module is polite: one request every three seconds, only press-release
pages and the home page, each landed once.

Three things are landed under `landing/rbi/`:

* **Month listings** of press releases (`pr-list-YYYY-MM`), fetched by the
  page's own form post. A past month is fetched once; the current and the
  previous month every run, since releases keep arriving.
* **Weekly Statistical Supplement extracts** (`wss`, landed under their
  release date): forex reserves for the week, scheduled banks' deposits and
  credit and money stock (M3) for the fortnight. First prints, dated by RBI.
* **Monetary policy resolutions** (`mpc`, under their date): the policy repo
  rate decided.
* **The home page** (`home`, daily): the current policy rates, CRR, SLR and
  T-bill cut-offs. A capture-only source, like NSE's FII/DII figure.

`build` turns them into rows of `derived/india_macro/rbi.jsonl`, the same
shape as MoSPI's (`india_macro.store`). A WSS or MPC number is known from its
release date (`time_basis="release_date"`, a first print); a home-page rate
from its landing time.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import ssl
import time as clock
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Protocol

from eulerlab.india_macro.release import AFTER_CLOSE, IST
from eulerlab.ingest.landing import Landing, ManifestEntry
from eulerlab.paths import data_path

TREE = "rbi"
DEFAULT_LANDING = data_path("landing") / TREE
DERIVED = data_path("derived/india_macro/rbi.jsonl")
SCHEDULE = data_path("derived/india_macro/mpc_schedule.json")
"""Every scheduled policy decision day, from RBI's schedule releases (`schedule`)."""
PRESS = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"
HOME = "https://www.rbi.org.in/home.aspx"
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) EulerLab research"
MIN_INTERVAL_S = 3.0
FIRST_MONTH = (2012, 1)
MPC_TIME = time(12, 0)
"""ASSUMPTION: a policy decision is public by 12:00 IST on its date (A-168). The
statement is released at 10:00 or 11:00; noon errs late."""


class Client(Protocol):
    def get(self, url: str) -> bytes: ...

    def post(self, url: str, form: dict[str, str]) -> bytes: ...


class RbiError(RuntimeError):
    """A page that could not be fetched after retries."""


class NotFound(RbiError):
    """The server answered 404: the address holds nothing, and asking again will not help."""


class HttpClient:
    """GET and form POST with a fixed gap between requests and three tries each."""

    def __init__(
        self,
        *,
        interval_s: float = MIN_INTERVAL_S,
        sleep: Callable[[float], None] = clock.sleep,
        context: ssl.SSLContext | None = None,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.interval_s, self._sleep, self._last = interval_s, sleep, 0.0
        self.context, self.user_agent = context, user_agent

    def _open(self, request: urllib.request.Request) -> bytes:
        problem = ""
        for attempt in range(3):
            wait = self.interval_s - (clock.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
            try:
                with urllib.request.urlopen(request, timeout=60, context=self.context) as response:
                    body: bytes = response.read()
                    return body
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if isinstance(exc, urllib.error.HTTPError) and exc.code == 404:
                    raise NotFound(request.full_url) from exc
                problem = str(exc)
                self._sleep(5.0 * (attempt + 1))
            finally:
                self._last = clock.monotonic()
        raise RbiError(f"{request.full_url}: {problem}")

    def get(self, url: str) -> bytes:
        return self._open(urllib.request.Request(url, headers={"User-Agent": self.user_agent}))

    def post(self, url: str, form: dict[str, str]) -> bytes:
        data = urllib.parse.urlencode(form).encode()
        headers = {
            "User-Agent": self.user_agent,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        return self._open(urllib.request.Request(url, data=data, headers=headers))

    def post_json(self, url: str, payload: dict[str, str]) -> bytes:
        data = json.dumps(payload).encode()
        headers = {"User-Agent": self.user_agent, "Content-Type": "application/json"}
        return self._open(urllib.request.Request(url, data=data, headers=headers))


# --- parsing -----------------------------------------------------------------------


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def _plain(page: str) -> str:
    return _text(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.DOTALL))


def table_rows(page: str) -> list[list[str]]:
    """Every table row of a page as cell texts, in page order."""
    out: list[list[str]] = []
    for table in re.findall(r"<table.*?</table>", page, flags=re.DOTALL):
        for row in re.findall(r"<tr.*?</tr>", table, flags=re.DOTALL):
            out.append([_text(c) for c in re.findall(r"<t[dh].*?</t[dh]>", row, flags=re.DOTALL)])
    return out


def listing(page: str) -> list[tuple[int, str]]:
    """(prid, title) of every press release on a month listing."""
    seen: dict[int, str] = {}
    for prid, title in re.findall(r"prid=(\d+)[^>]*>([^<]{5,300})<", page):
        seen.setdefault(int(prid), html.unescape(title).strip())
    return sorted(seen.items())


def is_wss(title: str) -> bool:
    return "Weekly Statistical Supplement" in title


def is_mpc(title: str) -> bool:
    """A policy decision: the resolution or the statement, not minutes or a notice of one."""
    lower = title.lower()
    if "minutes" in lower or "to be released" in lower or "schedule" in lower or "summary" in lower:
        return False
    return (
        "resolution of the monetary policy committee" in lower
        or "monetary policy statement" in lower
        or ("review of monetary policy" in lower)
    )


def is_mpc_schedule(title: str) -> bool:
    """The year's meeting calendar, or a notice moving one meeting."""
    lower = title.lower()
    return "monetary policy committee" in lower and ("schedule" in lower or "rescheduled" in lower)


_FULL_MONTH = (
    r"(January|February|March|April|May|June|July|August|September|October|November|December)"
)
_MEETING = re.compile(
    rf"{_FULL_MONTH}\s+(\d{{1,2}})((?:\s*(?:,|and|&|\u2013|\u2014|-|to)\s*(?:{_FULL_MONTH}\s+)?\d{{1,2}})*)\s*,\s*(\d{{4}})"
)


def meetings(page: str) -> list[date]:
    """The decision day (the last day) of each meeting a schedule page names.

    A notice that moves a meeting names the old dates before the new; only the
    dates after "rescheduled" count.
    """
    text = _plain(page)
    lower = text.lower()
    start = lower.find("dates of meetings")
    moved = lower.rfind("rescheduled to")
    if moved >= 0:
        text = text[moved:]
    elif start >= 0:
        text = text[start:]
    out: list[date] = []
    for found in _MEETING.finditer(text):
        first_month, first_day, rest, year = (
            found.group(1),
            found.group(2),
            found.group(3),
            found.group(5),
        )
        tail = re.findall(rf"(?:{_FULL_MONTH}\s+)?(\d{{1,2}})", rest or "")
        month, day = first_month, first_day
        if tail:
            month = tail[-1][0] or first_month
            day = tail[-1][1]
        try:
            out.append(
                datetime.strptime(f"{month} {day} {year}", "%B %d %Y").replace(tzinfo=IST).date()
            )
        except ValueError:
            continue
        if moved >= 0:
            break
    return sorted(set(out))


def schedule(pages: Sequence[tuple[date, str]]) -> list[date]:
    """Every scheduled decision day, from schedule pages in release order.

    A reschedule notice replaces the meeting it moves: any decision day within
    three weeks of its new one.
    """
    days: set[date] = set()
    for _, page in sorted(pages, key=lambda p: p[0]):
        found = meetings(page)
        if "rescheduled" in _plain(page).lower() and len(found) == 1:
            new = found[0]
            days = {d for d in days if abs((d - new).days) > 21}
        days.update(found)
    return sorted(days)


def _day(month: str, day: str, year: str) -> date | None:
    """`Nov`, `27`, `2026` → a date, or None for something that is not one."""
    try:
        return datetime.strptime(f"{month} {day} {year}", "%b %d %Y").replace(tzinfo=IST).date()
    except ValueError:
        return None


def release_date(page: str) -> date | None:
    """RBI's own date on a press release: `Date : Nov 27, 2026`."""
    found = re.search(r"Date\s*:\s*([A-Z][a-z]{2})\w*\.?\s+(\d{1,2}),\s*(\d{4})", _plain(page))
    if not found:
        return None
    return _day(found.group(1), found.group(2), found.group(3))


def number(cell: str) -> float | None:
    """`27,981.4`, an en dash before a number for minus, or `-`. A lone dash is no value."""
    text = cell.replace(",", "").replace("\u2013", "-").replace("\u2212", "-").strip()
    try:
        return float(text)
    except ValueError:
        return None


def _date_in(text: str) -> date | None:
    found = re.search(r"([A-Z][a-z]{2})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", text)
    if not found:
        return None
    return _day(found.group(1), found.group(2), found.group(3))


def _section(rows: list[list[str]], heading: str) -> list[list[str]]:
    """The rows from a numbered heading (`2. Foreign Exchange Reserves`) to the next one."""
    start = next((i for i, r in enumerate(rows) if r and r[0].startswith(heading)), None)
    if start is None:
        return []
    out = []
    for row in rows[start + 1 :]:
        if row and len(row) == 1 and re.match(r"\d+\. [A-Z]", row[0]):
            break
        out.append(row)
    return out


def _to_crore(rows: list[list[str]], heading_row: list[str]) -> float:
    """Multiplier to ₹ crore: tables moved from ₹ billion to ₹ crore (2019 vs 2026)."""
    units = " ".join(" ".join(r) for r in rows[:6]) + " ".join(heading_row)
    return 100.0 if ("Billion" in units or "Bn." in units) else 1.0


@dataclass(frozen=True)
class Reading:
    series: str
    as_on: date
    value: float
    unit: str


FOREX_ITEMS = {
    "total reserves": "total",
    "foreign currency assets": "foreign_currency_assets",
    "gold": "gold",
    "sdrs": "sdrs",
    "reserve position in the imf": "imf_reserve_position",
}
BANK_ITEMS = {
    "aggregate deposits": "aggregate_deposits",
    "demand": "demand_deposits",
    "time": "time_deposits",
    "bank credit": "bank_credit",
    "food credit": "food_credit",
    "non-food credit": "non_food_credit",
}
MONEY_ITEMS = {
    "m3": "m3",
    "currency with the public": "currency_with_public",
    "demand deposits with banks": "demand_deposits",
    "time deposits with banks": "time_deposits",
    "net bank credit to government": "bank_credit_to_government",
    "bank credit to commercial sector": "bank_credit_to_commercial_sector",
}


def _item(label: str, names: dict[str, str]) -> str | None:
    """`1.1 Foreign Currency Assets #` → `foreign_currency_assets`."""
    label = label.replace("\u2013", "-").replace("\u2011", "-")
    cleaned = re.sub(r"^[\d.a-z]+\s+", "", label.strip()).rstrip(" #*^").strip().lower()
    return names.get(cleaned)


def wss_readings(page: str) -> list[Reading]:
    """Forex reserves, scheduled banks' business and money stock from one WSS extract."""
    rows = table_rows(page)
    out: list[Reading] = []
    forex = _section(rows, "2. Foreign Exchange Reserves")
    as_on = next((d for r in forex for c in r if "As on" in c and (d := _date_in(c))), None)
    if as_on is not None:
        factor = _to_crore(forex, [])
        for row in forex:
            key = _item(row[0], FOREX_ITEMS) if row else None
            if key is None or len(row) < 3:
                continue
            inr, usd = number(row[1]), number(row[2])
            if usd is not None:
                out.append(Reading(f"rbi_wss:forex/{key}:usd_mn", as_on, usd, "US$ mn"))
            if inr is not None:
                out.append(
                    Reading(f"rbi_wss:forex/{key}:inr_cr", as_on, round(inr * factor, 2), "₹ crore")
                )
    banks = _section(rows, "4. Scheduled Commercial Banks")
    as_on = next(
        (d for r in banks for c in r if "Outstanding as on" in c and (d := _date_in(c))), None
    )
    if as_on is not None:
        factor = _to_crore(banks, [])
        for row in banks:
            key = _item(row[0], BANK_ITEMS) if row else None
            value = number(row[1]) if key and len(row) > 1 else None
            if key and value is not None:
                out.append(
                    Reading(
                        f"rbi_wss:banks/{key}:inr_cr", as_on, round(value * factor, 2), "₹ crore"
                    )
                )
    money = _section(rows, "6. Money Stock")
    as_on = _money_date(money)
    if as_on is not None:
        factor = _to_crore(money, [])
        for row in money:
            key = _item(row[0], MONEY_ITEMS) if row else None
            value = number(row[2]) if key and len(row) > 2 else None
            if key and value is not None:
                out.append(
                    Reading(
                        f"rbi_wss:money/{key}:inr_cr", as_on, round(value * factor, 2), "₹ crore"
                    )
                )
    return out


def _money_date(rows: list[list[str]]) -> date | None:
    """The money-stock table names its latest date in two header rows:
    the years (`2026` or `2018 2019`) and the days (`Mar. 31`, `Nov. 15`)."""
    years = next((r for r in rows if r and re.fullmatch(r"\d{4}", r[0])), None)
    days = next(
        (r for r in rows if len(r) > 1 and re.match(r"[A-Z][a-z]{2}\.? \d{1,2}$", r[0])), None
    )
    if years is None or days is None:
        return None
    year = [c for c in years if re.fullmatch(r"\d{4}", c)][-1]
    return _date_in(f"{days[1].replace('.', '')}, {year}")


def mpc_repo_rate(page: str) -> float | None:
    """The policy repo rate a resolution sets: the first `N per cent` after the phrase."""
    text = _plain(page)
    found = re.search(
        r"policy repo rate.{0,240}?(\d{1,2}(?:\.\d{1,2})?) per ?cent",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return float(found.group(1)) if found else None


HOME_RATES = {
    "Policy Repo Rate": "policy_repo",
    "Standing Deposit Facility Rate": "sdf",
    "Marginal Standing Facility Rate": "msf",
    "Bank Rate": "bank_rate",
    "Fixed Reverse Repo Rate": "fixed_reverse_repo",
    "CRR": "crr",
    "SLR": "slr",
    "91 day T-bills": "tbill_91d",
    "182 day T-bills": "tbill_182d",
    "364 day T-bills": "tbill_364d",
}


def home_rates(page: str) -> dict[str, float]:
    """The rates the home page shows today, by name. Missing ones are left out."""
    text = _plain(page)
    out: dict[str, float] = {}
    for label, key in HOME_RATES.items():
        found = re.search(
            rf"(?<![A-Za-z]){re.escape(label)}\s*:\s*(\d{{1,2}}\.\d{{1,4}})\s*%", text
        )
        if found:
            out[key] = float(found.group(1))
    return out


# --- capture -----------------------------------------------------------------------


def _months(first: tuple[int, int], last: tuple[int, int]) -> Iterator[tuple[int, int]]:
    year, month = first
    while (year, month) <= last:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _form(page: str, year: int, month: int) -> dict[str, str]:
    """The listing's ASP.NET form, set to one month. `hdnMonth` counts 1-12."""
    fields = dict(re.findall(r'name="(__[A-Z]+)" id="[^"]*" value="([^"]*)"', page))
    fields.update(
        {"hdnYear": str(year), "hdnMonth": str(month), "__EVENTTARGET": "", "__EVENTARGUMENT": ""}
    )
    return fields


def capture(
    client: Client,
    landing: Landing,
    *,
    today: date,
    first: tuple[int, int] = FIRST_MONTH,
    again: bool = False,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Land listings, new WSS and MPC pages and today's home page. Counts by kind.

    `again` reads the recent listings even when they landed today, and lands a
    listing a second time only when it named a release not held (ADR-259).
    """
    counts = {"lists": 0, "wss": 0, "mpc": 0, "mpcsched": 0, "home": 0, "failed": 0}
    held = {(day, seg) for day, seg in landing.entries()}
    held_segments = {seg for _, seg in held}
    today_iso = today.isoformat()
    if (today_iso, "home") not in held:
        try:
            page = client.get(HOME)
            if home_rates(page.decode("utf-8", "replace")):
                _land(landing, today, "home", HOME, page, rows=1)
                counts["home"] += 1
        except RbiError as exc:
            counts["failed"] += 1
            log(f"  home: FAILED {exc}")
    recent = {
        (today.year, today.month),
        ((today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)),
    }
    entry_page: str | None = None
    held_prids = _held_prids(landing)
    for year, month in _months(first, (today.year, today.month)):
        seg = f"pr-list-{year:04d}-{month:02d}"
        if seg in held_segments and (year, month) not in recent:
            continue
        listed_today = (today_iso, seg) in held
        if listed_today and not again:
            continue
        try:
            if entry_page is None:
                entry_page = client.get(PRESS).decode("utf-8", "replace")
            body = client.post(PRESS, _form(entry_page, year, month))
        except RbiError as exc:
            counts["failed"] += 1
            log(f"  {seg}: FAILED {exc}")
            continue
        items = listing(body.decode("utf-8", "replace"))
        if not items:
            log(f"  {seg}: no releases listed (not landed)")
            continue
        # The listing lands only after every release it names has landed, so a
        # page that failed is fetched again on the next run (its month is not
        # yet held); pages already held are not.
        complete = True
        new = 0
        for prid, title in items:
            kind = (
                "wss"
                if is_wss(title)
                else "mpc"
                if is_mpc(title)
                else "mpcsched"
                if is_mpc_schedule(title)
                else ""
            )
            if not kind or prid in held_prids:
                continue
            link = f"{PRESS}?prid={prid}"
            try:
                page = client.get(link)
            except RbiError as exc:
                counts["failed"] += 1
                complete = False
                log(f"  prid {prid}: FAILED {exc}")
                continue
            day = release_date(page.decode("utf-8", "replace"))
            if day is None:
                log(f"  prid {prid}: no release date (not landed)")
                continue
            _land(landing, day, f"{kind}-{prid}", link, page, rows=1, inner=kind)
            held_prids.add(prid)
            counts[kind] += 1
            new += 1
        if complete and (new or not listed_today):
            _land(landing, today, seg, PRESS, body, rows=len(items), again=listed_today)
            counts["lists"] += 1
        log(
            f"  {seg}: {len(items)} releases{'' if complete else ' (a page failed; month retried next run)'}"
        )
    return counts


def _held_prids(landing: Landing) -> set[int]:
    out = set()
    for _, seg in landing.entries():
        found = re.fullmatch(r"(?:wss|mpc|mpcsched)-(\d+)", seg)
        if found:
            out.add(int(found.group(1)))
    return out


def _land(
    landing: Landing,
    day: date,
    segment: str,
    url: str,
    payload: bytes,
    *,
    rows: int,
    inner: str = "",
    again: bool = False,
) -> None:
    write = landing.write_if_new if again else landing.write
    write(
        trade_date=day,
        segment=segment,
        file_format="page",
        url=url,
        payload=payload,
        rows=rows,
        inner_name=inner or segment.split("-")[0],
        suffix="html",
    )


def backfill_schedules(
    client: Client,
    landing: Landing,
    read: Callable[[ManifestEntry], bytes],
    *,
    log: Callable[[str], None] = print,
) -> int:
    """Land the meeting-schedule releases named on month listings already held.

    The schedule pages were not collected before 2026-11-29, and a past month's
    listing is not fetched again, so this reads the held listings once.
    """
    held = _held_prids(landing)
    landed = 0
    for entry in sorted(landing.entries().values(), key=lambda e: e.segment):
        if not entry.segment.startswith("pr-list-"):
            continue
        try:
            page = read(entry).decode("utf-8", "replace")
        except Exception as exc:
            log(f"  {entry.segment}: not read ({type(exc).__name__})")
            continue
        for prid, title in listing(page):
            if prid in held or not is_mpc_schedule(title):
                continue
            link = f"{PRESS}?prid={prid}"
            try:
                body = client.get(link)
            except RbiError as exc:
                log(f"  prid {prid}: FAILED {exc}")
                continue
            day = release_date(body.decode("utf-8", "replace"))
            if day is None:
                log(f"  prid {prid}: no release date (not landed)")
                continue
            _land(landing, day, f"mpcsched-{prid}", link, body, rows=1, inner="mpcsched")
            held.add(prid)
            landed += 1
            log(f"  mpcsched-{prid}: {title}")
    return landed


def write_schedule(
    landing: Landing, read: Callable[[ManifestEntry], bytes], path: Path = SCHEDULE
) -> list[date]:
    """Write `mpc_schedule.json` from every schedule page landed. Returns the decision days."""
    pages = [
        (date.fromisoformat(e.trade_date), read(e).decode("utf-8", "replace"))
        for e in landing.entries().values()
        if e.inner_name == "mpcsched"
    ]
    days = schedule(pages)
    payload = {"decisions": [d.isoformat() for d in days], "releases": len(pages)}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    return days


def scheduled_decisions(path: Path = SCHEDULE) -> list[date]:
    """The policy decision days RBI has announced, past and future; empty if not built."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [date.fromisoformat(d) for d in raw.get("decisions", [])]


# --- the store ---------------------------------------------------------------------


def _row(
    series: str,
    period: date,
    value: float,
    unit: str,
    known: datetime,
    basis: str,
    vintage: str,
    path: str,
) -> dict[str, Any]:
    # A decision or a same-day reading happens no later than it is published.
    event = min(datetime.combine(period, time(23, 59, 59), tzinfo=IST), known)
    return {
        "series": series,
        "dataset": "rbi",
        "base": "",
        "period": period.isoformat(),
        "value": value,
        "unit": unit,
        "event_time": event.isoformat(),
        "knowledge_time": max(known, event).astimezone(IST).isoformat(),
        "time_basis": basis,
        "vintage": vintage,
        "source": "rbi.org.in",
        "landing": f"{TREE}/{path}",
    }


def build_rows(
    entries: Sequence[ManifestEntry],
    read: Callable[[ManifestEntry], bytes],
    last: dict[tuple[str, str], float] | None = None,
) -> list[dict[str, Any]]:
    """New rows from these landings, given `last`: (series, period) → value held.

    Deterministic for the same files; `last` is updated in place.
    """
    out: list[dict[str, Any]] = []
    last = {} if last is None else last
    ordered = sorted(
        (e for e in entries if e.inner_name in {"wss", "mpc", "home"}),
        key=lambda e: (e.trade_date, e.knowledge_time, e.path),
    )
    for entry in ordered:
        page = read(entry).decode("utf-8", "replace")
        day = date.fromisoformat(entry.trade_date)
        if entry.inner_name == "home":
            found = [
                (f"rbi_rates:{key}:pct", value, "%")
                for key, value in sorted(home_rates(page).items())
            ]
            stamped = [(s, day, v, u) for s, v, u in found]
            known = datetime.fromisoformat(entry.knowledge_time)
            basis = "observed"
        elif entry.inner_name == "mpc":
            rate = mpc_repo_rate(page)
            stamped = [("rbi_mpc:policy_repo:pct", day, rate, "%")] if rate is not None else []
            known = datetime.combine(day, MPC_TIME, tzinfo=IST)
            basis = "release_date"
        else:
            stamped = [(r.series, r.as_on, r.value, r.unit) for r in wss_readings(page)]
            known = datetime.combine(day, AFTER_CLOSE, tzinfo=IST)
            basis = "release_date"
        for series, period, value, unit in stamped:
            key = (series, period.isoformat())
            held = last.get(key)
            if held == value:
                continue
            vintage = "first_seen" if held is None else "revision"
            last[key] = value
            out.append(_row(series, period, value, unit, known, basis, vintage, entry.path))
    return out


def build(
    landing: Landing,
    *,
    path: Path = DERIVED,
    read: Callable[[ManifestEntry], bytes] | None = None,
    rebuild: bool = False,
) -> int:
    """Add rows for landings not yet read (a state file lists them). Returns rows added.

    `rebuild=True` reads every landing again; a pruned page is read from B2
    (`landing_reader`).
    """

    def default(entry: ManifestEntry) -> bytes:
        local = landing.root / entry.path
        if local.exists():
            return local.read_bytes()
        from eulerlab.ingest import landing_reader

        return landing_reader.read(f"{TREE}/{entry.path}")

    state = path.with_name(path.stem + ".state.json")
    held: list[dict[str, Any]] = []
    done: set[str] = set()
    if not rebuild and path.exists() and state.exists():
        held = [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        done = set(json.loads(state.read_text(encoding="utf-8")).get("read", []))
    last: dict[tuple[str, str], float] = {}
    for row in sorted(held, key=lambda r: (r["series"], r["period"], r["knowledge_time"])):
        last[(row["series"], row["period"])] = float(row["value"])
    entries = [e for e in landing.entries().values() if e.path not in done]
    added = build_rows(entries, read or default, last)
    rows = sorted(held + added, key=lambda r: (r["series"], r["period"], r["knowledge_time"]))
    write_schedule(landing, read or default, path.with_name(SCHEDULE.name))
    path.parent.mkdir(parents=True, exist_ok=True)
    for target, text in (
        (path, "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)),
        (state, json.dumps({"read": sorted(done | {e.path for e in entries})}, indent=1) + "\n"),
    ):
        tmp = target.with_suffix(".part")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(target)
    return len(added)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=DEFAULT_LANDING)
    parser.add_argument(
        "--from", dest="first", default=f"{FIRST_MONTH[0]}-{FIRST_MONTH[1]:02d}", help="YYYY-MM"
    )
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument(
        "--again", action="store_true", help="read the listings even if landed today"
    )
    parser.add_argument("--rebuild", action="store_true", help="read every landing again")
    parser.add_argument(
        "--build-only", action="store_true", help="no requests; build from what is landed"
    )
    parser.add_argument(
        "--schedules", action="store_true", help="land meeting schedules named on held listings"
    )
    args = parser.parse_args(argv)
    first = (int(args.first[:4]), int(args.first[5:7]))
    landing = Landing(args.landing)
    today = datetime.now(IST).date()
    print(f"== RBI ({today}, from {args.first}) ==", flush=True)
    if args.schedules:
        from eulerlab.ingest import landing_reader

        def held_page(entry: ManifestEntry) -> bytes:
            local = landing.root / entry.path
            return (
                local.read_bytes()
                if local.exists()
                else landing_reader.read(f"{TREE}/{entry.path}")
            )

        found = backfill_schedules(
            HttpClient(), landing, held_page, log=lambda s: print(s, flush=True)
        )
        print(f"  schedules landed: {found}")
    counts = (
        capture(
            HttpClient(),
            landing,
            today=today,
            first=first,
            again=args.again,
            log=lambda s: print(s, flush=True),
        )
        if not args.build_only
        else {"failed": 0}
    )
    print(f"  {counts}")
    if not args.no_build:
        print(f"  store: {build(Landing(args.landing))} rows")
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
