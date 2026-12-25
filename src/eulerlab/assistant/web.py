"""What the public web says, for a question our own data does not hold (ADR-268).

    web(words) ─► Google News, India edition, last 30 days: headline, publisher, date
              ─► Wikipedia: the opening of the closest two articles

Only the words the model searches for leave this computer, after the same redaction as a
model request. Headlines are their publishers' claims and nobody here has checked them, so
each comes with its name and date and the model is told to say whose words they are.
Nothing is stored, and no backtest or signal can read it.
"""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from eulerlab.assistant import private, redact
from eulerlab.ingest import market_news, news
from eulerlab.last_seen import IST
from eulerlab.live import headlines

WIKI = "https://en.wikipedia.org/w/api.php"
DAYS = 30
STORIES = 8
ARTICLES = 2
OPENING = 700
"""Characters of each article: with the headlines, under a page of a tool's answer."""
WORDS = 12
"""Words in one search. A longer one finds nothing, and says more than it needs to."""


def _news(words: str) -> list[str]:
    now = datetime.now(UTC)
    rules = market_news.setup().model_copy(update={"page_size": 40})
    search = market_news.Search(topic="asked", keywords=words, country="IN")
    rows = market_news.search_rss(search, rules, now, days=DAYS)
    # Google's order is by how well a story fits, so the best are taken before the newest.
    fits = [r for r in rows if headlines.is_news(str(r["title"]))][:STORIES]
    lines = []
    for story in headlines.tidy(fits, now):
        day = datetime.fromisoformat(story["at"]).astimezone(IST)
        lines.append(f"- {day.day} {day:%B %Y}, {story['publisher']}: {story['title']}")
    return lines


def _wiki(words: str) -> list[str]:
    asked = urllib.parse.urlencode(
        {
            "action": "query",
            "format": "json",
            "generator": "search",
            "gsrsearch": words,
            "gsrlimit": ARTICLES,
            "prop": "extracts",
            "exintro": 1,
            "explaintext": 1,
            "exchars": OPENING,
            "exlimit": ARTICLES,
        }
    )
    request = urllib.request.Request(f"{WIKI}?{asked}", headers={"User-Agent": news.USER_AGENT})
    with urllib.request.urlopen(request, timeout=15) as response:
        body = json.loads(response.read().decode("utf-8"))
    pages = sorted((body.get("query") or {}).get("pages", {}).values(), key=lambda p: p["index"])
    return [
        f"- {p['title']}: {' '.join(str(p['extract']).split())}" for p in pages if p.get("extract")
    ]


_PLACES: tuple[tuple[str, Callable[[str], list[str]]], ...] = (
    (f"News headlines, last {DAYS} days (each publisher's words, not checked here)", _news),
    ("Wikipedia", _wiki),
)


_PRIVATE = re.compile(
    r"\S*@\S*"  # an address
    r"|(?:₹|\brs\.?|\binr\b|\$)\s?[\d.,]+(?:\s?(?:lakhs?|crores?|cr|k)\b)?"  # an amount
    r"|\b\d[\d.,]*\s?(?:lakhs?|crores?|rupees|shares|lots|units|qty)\b"
    r"|\S*\d,\d\S*|\S*(?:\d[ -]?){4,}\d\S*"  # a sum, a phone, an account or an order number
    r"|\b\w*_\w*\b|\b[HTAS]-\d+\b"  # a rule's or a file's own name
    r"|\b(?=\w*\d)(?=\w*[a-z])\w{10,}\b",  # a key or a client code
    re.IGNORECASE,
)


def fit_to_leave(words: str) -> str:
    """The words of a search without anything that could be about the operator.

    A search goes to Google and Wikipedia whichever model asked for it, so code takes out
    amounts, long numbers, addresses, keys and our own names, and no model is trusted to
    (operator, 2026-12-25: "ensure no sensitive data gets leaked")."""
    kept = _PRIVATE.sub(" ", redact.scrub(words))
    return " ".join(re.sub(r"[^\w\s&.%'-]", " ", kept).split()[:WORDS])


def search(words: str) -> str:
    """Headlines and encyclopedia openings for these words, or what went wrong."""
    if why := private.check({"messages": [{"role": "user", "content": words}]}):
        return f"Not searched, because {why}. Nothing was sent."
    words = fit_to_leave(words)
    if not words:
        return "Give a few words to search for."

    def one(place: tuple[str, Callable[[str], list[str]]]) -> str:
        name, ask = place
        try:
            found = ask(words)
        except market_news.NETWORK_ERRORS as exc:
            return f"{name}: could not be reached ({type(exc).__name__})."
        return f"{name}:\n" + ("\n".join(found) or "nothing found")

    with ThreadPoolExecutor(len(_PLACES)) as pool:
        said = list(pool.map(one, _PLACES))
    return f'Searched the public web for "{words}".\n\n' + "\n\n".join(said)
