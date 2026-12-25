"""Indian market headlines for the Today page, from Google News as they appear (ADR-258).

The page showed the stored tape, which is mostly US company stories. This asks
Google News' India edition five questions and keeps the answers in memory.

**For reading only.** Nothing is written to disk, and no backtest or brief reads
it: those use `ingest/market_news.py`, which stamps each story with the time we
first saw it. A headline here has no such record.

**The page never waits for Google.** `latest()` returns what is held at once and
refreshes behind the answer when that is over `FRESH_S` old. Until the first
answer comes, or when Google cannot be reached, it returns the India stories of
the stored table and says so.
"""

from __future__ import annotations

import re
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from eulerlab.ingest import market_news, news

# ASSUMPTION: A-237, Google states no limit; this asks five searches at most this often.
FRESH_S = 300.0
SHARE = 15
"""Stories kept for each topic. The newest overall would be all economy on a holiday: company
stories come out in market hours."""
PER_TOPIC = 30

SEARCHES: tuple[tuple[str, str], ...] = (
    ("Markets", "Nifty OR Sensex"),
    (
        "Companies",
        '"shares jump" OR "shares surge" OR "shares fall" OR "shares slump" OR "order win" (NSE OR BSE)',
    ),
    ("Economy", "India RBI OR GDP OR inflation OR GST"),
    ("Flows", 'FII OR FPI OR "DII data" OR "foreign investors" India'),
    ("Rupee and oil", 'rupee OR "crude oil" India'),
)
TOPICS = tuple(topic for topic, _ in SEARCHES)
STORED = {
    "india_market": "Markets",
    "policy": "Economy",
    "currency": "Rupee and oil",
    "commodities": "Rupee and oil",
}
"""The stored table's India topics, by the names shown here."""

ELSEWHERE = re.compile(r"\([A-Z][A-Z0-9.]*:(?!IN\b|NS\b|BO\b|NSE\b|BSE\b)[A-Z]{2,4}\)")
"""A share listed abroad, as in "(DII.A:CA)", a Canadian one that a search for DII found."""

PAGE = re.compile(
    r"(share|stock)([/ ]+(share|stock))? price\b.*(nse|bse|live|today|forecast|quote)"
    r"|(share|stock) price\W*$|trading window|^compare with|^news by .* on tradingview"
    r"|\bto inr\b|^auction tracker",
    re.IGNORECASE,
)
"""A price page or a filing notice that Google lists as a story."""
MOVED = re.compile(
    r"\b(surg|jump|rall|ris|gain|fall|drop|slump|slip|tumbl|zoom|soar|crash)", re.IGNORECASE
)
"""A story may carry the same words: "GMDC share price today: Shares surge 7.5%"."""


def is_news(title: str) -> bool:
    return not ELSEWHERE.search(title) and (not PAGE.search(title) or bool(MOVED.search(title)))


Row = dict[str, Any]
Ask = Callable[[str, str, datetime], list[Row]]


def ask(topic: str, words: str, now: datetime) -> list[Row]:
    """One Google News search, India edition, last day."""
    rules = market_news.setup().model_copy(update={"page_size": PER_TOPIC})
    search = market_news.Search(topic=topic, keywords=words, country="IN")
    noise = market_news._words(rules.ignore)
    return [
        r
        for r in market_news.search_rss(search, rules, now)
        if not noise.search(r["title"]) and is_news(r["title"])
    ]


def tidy(rows: Iterable[Row], now: datetime) -> list[Row]:
    """Newest first, one row a story, with every topic that found it, and a share for each."""
    by: dict[str, Row] = {}
    for r in sorted(rows, key=lambda r: str(r["event_time"]), reverse=True):
        title = str(r["title"])
        if news.formulaic(title) or datetime.fromisoformat(str(r["event_time"])) > now:
            continue
        key = re.sub(r"\W+", " ", title.lower()).strip()
        topics = [str(t) for t in r["symbols"]]
        if key in by:
            by[key]["topics"] = sorted({*by[key]["topics"], *topics})
            continue
        by[key] = {
            "title": title,
            "link": str(r["link"]),
            "publisher": re.sub(r"^www\.", "", str(r["publisher"])),
            "at": str(r["event_time"]),
            "topics": topics,
        }
    kept: Counter[str] = Counter()
    out = []
    for r in by.values():
        if any(kept[t] < SHARE for t in r["topics"]):
            kept.update(r["topics"])
            out.append(r)
    return out


def stored(now: datetime) -> list[Row]:
    """The India stories the last data run kept, for when Google has not answered."""
    rows = []
    for r in market_news.held():
        topics = [STORED[t] for t in r.get("symbols", []) if t in STORED]
        if topics and r.get("matched"):
            rows.append(r | {"symbols": sorted(set(topics))})
    return tidy(rows, now)


class Headlines:
    def __init__(self, asked: Ask = ask) -> None:
        self._ask = asked
        self._lock = threading.Lock()
        self._rows: list[Row] = []
        self._at: datetime | None = None
        self._tried = float("-inf")
        self._busy = False
        self._problem = ""

    def refresh(self) -> None:
        """Ask every question. One that fails costs its own topic, not the others."""
        now = datetime.now(UTC)
        failed: list[str] = []

        def one(search: tuple[str, str]) -> list[Row]:
            try:
                return self._ask(*search, now)
            except market_news.NETWORK_ERRORS as exc:
                failed.append(f"{type(exc).__name__}: {str(exc)[:120]}")
                return []

        try:
            with ThreadPoolExecutor(len(SEARCHES), thread_name_prefix="headlines") as pool:
                found = [row for rows in pool.map(one, SEARCHES) for row in rows]
            rows = tidy(found, now)
            with self._lock:
                if rows:
                    self._rows, self._at = rows, now
                self._problem = failed[0] if failed and not rows else ""
        finally:
            with self._lock:
                self._busy = False
                self._tried = time.monotonic()

    def latest(self) -> dict[str, Any]:
        with self._lock:
            due = not self._busy and time.monotonic() - self._tried > FRESH_S
            if due:
                self._busy = True
            rows, at, problem = self._rows, self._at, self._problem
            busy = self._busy
        if due:
            threading.Thread(target=self.refresh, daemon=True, name="headlines").start()
        now = datetime.now(UTC)
        return {
            "live": bool(rows),
            "as_of": at.isoformat(timespec="seconds") if at else "",
            "refreshing": busy,
            "problem": problem,
            "topics": list(TOPICS),
            "items": rows or stored(now),
        }


HEADLINES = Headlines()
