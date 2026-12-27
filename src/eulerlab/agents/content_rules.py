"""What a public draft may not say, checked by code before anyone reads it (ADR-248).

The content agent writes for people outside this project, so its mistakes are a
different kind from a wrong number on a screen. In India a person who is not
registered with SEBI may not give advice on securities or make claims about
returns or performance, and an educator may not use the last 30 days' prices to
hint at what a stock will do (research 292). The project also has things it must
keep to itself: which rules passed the gate, its own money, its files.

These are pattern checks. They are strict on purpose and they are not a lawyer:
they catch the plain cases, and a person approves every draft.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

from eulerlab.agents import grounding
from eulerlab.filecache import FileMemo
from eulerlab.paths import data_path

SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")

ADVICE = re.compile(
    r"\b(?:you|we|i|investors|traders) (?:should|must|need to|ought to) (?:\w+ )?(?:buy|sell|short|hold|invest|exit|avoid)\b"
    r"|\b(?:buy|sell|short|accumulate|exit) (?:now|today|tomorrow|this (?:stock|share|dip)|these (?:stocks|shares)|before|at ₹|at rs|above|below)\b"
    r"|\b(?:target price|price target|stop[- ]?loss (?:at|of)|must[- ]buy|multibagger|hot tip|stock tips?|sure[- ]?shot|jackpot)\b"
    r"|\b(?:recommend|recommended|recommends|recommendation)\b (?:\w+ ){0,3}(?:buy|sell|stock|share|fund)"
    r"|\b(?:invest in|add) (?:this|these|our)\b"
    r"|\b(?:dm|message|whatsapp) (?:me|us)\b|\bjoin (?:our|my) (?:telegram|whatsapp|channel|group)\b",
    re.IGNORECASE,
)
PROMISE = re.compile(
    r"\b(?:guarantee[ds]?|risk[- ]?free returns?|assured|no[- ]loss|never lose|can(?:no|')t lose|"
    r"double your money|get rich|passive income|easy money|high returns?|proven (?:strategy|system|edge)|"
    r"beats? the market|beating the market|make money|makes money|financial freedom)\b",
    re.IGNORECASE,
)
PERFORMANCE = re.compile(
    r"\b(?:returns?|returned|profits?|profitable|sharpe|cagr|alpha|win rate|hit rate|drawdown|gains?|gained|"
    r"earned|earns|made|makes|lost|loses|outperform\w*|net|edge|a trade|per trade|a year|p&l|t-stat|auc)\b",
    re.IGNORECASE,
)
FIGURE = re.compile(
    r"[-+\u2212]?\d[\d,.]*\s?(?:%|per ?cent|percent|bps|basis points|x\b)|(?:₹|rs\.? ?)\s?\d|"
    r"\b(?:half|a third|a quarter|two[- ]thirds) (?:of )?(?:its|their|the) (?:value|money|capital)\b|"
    r"\b(?:sharpe|t|auc)\b(?: ratio)?(?: \w+){0,2} [-\u2212]?\d",
    re.IGNORECASE,
)
INTERNAL = re.compile(
    r"\b(?:H|ADR|T|A|S)-\d{3,4}\b|\b[\w\-./]+\.(?:md|py|yaml|yml|json|jsonl|parquet|toml|sh|tsx?)\b"
    r"|\b[a-z]+_[a-z_]+\b|\bmake [a-z]+-[a-z\-]+\b|(?:^|\s)/(?:Users|home|tmp|mnt)/|\bdata/[a-z_]+",
)
PRIVATE = re.compile(
    r"[\w.+\-]+@[\w\-]+\.\w+|\b(?:api|secret|access)[ _-]?(?:key|token)s?\b|\bpassword\b"
    r"|\bmy (?:account|capital|portfolio)\b|\bour (?:account|capital|live book|live money)\b"
    r"|₹[^.;]{0,40}\b(?:position|capital|book|account)s?\b"
    r"|\b(?:position|capital|book|account)s?\b[^.;]{0,40}₹"
    r"|\bpromoted\b|\bpassed the gate\b|\boperator\b",
    re.IGNORECASE,
)
NOT_STOCKS = frozenset(
    {"NSE", "BSE", "MCX", "CDSL", "NSDL", "SEBI", "RBI", "ETF", "IPO", "IEX", "CAMS"}
)
"""Tickers that in a sentence nearly always mean the exchange, the index or the thing."""

MASTER = data_path("master/instruments.jsonl")

LIMITS = {"post": 2800, "thread": 280, "article": 22_000, "script": 1500, "long": 12_000}
"""Characters: a LinkedIn post, one post of an X thread, an article, a 60 to 90 second
script, a script of up to about 13 minutes."""


def _tickers(path: Path) -> frozenset[str]:
    found: set[str] = set()
    if not path.exists():
        return frozenset()
    for line in path.read_text(encoding="utf-8").splitlines():
        for ticker in json.loads(line).get("tickers") or [] if line.strip() else []:
            value = str(ticker.get("value") or "")
            if ticker.get("to") is None and len(value) >= 3 and value.isalnum():
                found.add(value)
    return frozenset(found - NOT_STOCKS)


tickers: FileMemo[frozenset[str]] = FileMemo(_tickers, size=2)


def sentence_problems(text: str, stocks: Iterable[str] = ()) -> list[str]:
    """What is wrong with one sentence, in words a person can act on."""
    out: list[str] = []
    if found := ADVICE.search(text):
        out.append(f'reads as advice: "{found.group(0).strip()}"')
    if found := PROMISE.search(text):
        out.append(f'promises a result: "{found.group(0).strip()}"')
    if PERFORMANCE.search(text) and (found := FIGURE.search(text)):
        out.append(f'gives a return or performance figure: "{found.group(0).strip()}"')
    if found := INTERNAL.search(text):
        out.append(f'names an internal file or id: "{found.group(0).strip()}"')
    if found := PRIVATE.search(text):
        out.append(f'says something private: "{found.group(0).strip()}"')
    known = stocks if isinstance(stocks, frozenset) else frozenset(stocks)
    if named := sorted(set(re.findall(r"\b[A-Z][A-Z0-9]{2,}\b", text)) & known):
        out.append(f"names a listed stock: {', '.join(named)}")
    return out


def allowed(text: str, stocks: Iterable[str] = ()) -> bool:
    return not sentence_problems(text, stocks)


def problems(
    text: str, form: str, facts: Iterable[str] | None = None, stocks: Iterable[str] = ()
) -> list[str]:
    """Everything to fix in a draft before it can go out. Empty means it passed.

    `facts` turns on the check that every number was in what the draft was written
    from; left out for the operator's own edit, whose words are theirs."""
    out: list[str] = []
    for sentence in SENTENCE.split(text):
        out.extend(p for p in sentence_problems(sentence, stocks) if p not in out)
    limit = LIMITS[form]
    if form == "thread":
        long = [i for i, p in enumerate(thread_posts(text), start=1) if len(p) > limit]
        if long:
            out.append(f"post {', '.join(map(str, long))} is over {limit} characters")
    elif len(text) > limit:
        out.append(f"{len(text):,} characters, over the {limit:,} for a {form}")
    if facts is not None:
        wrong = grounding.check(text, facts).unsupported
        # A thread numbers its own posts ("3/7"), and those are not claims.
        wrong = [
            w for w in wrong if not (form == "thread" and re.search(rf"(?m)^{re.escape(w)}/", text))
        ]
        if wrong:
            out.append(f"not in the source: {', '.join(wrong)}")
    return out


def thread_posts(text: str) -> list[str]:
    """A thread is written with a blank line between posts."""
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
