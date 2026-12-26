"""Everyday questions, answered from what is held here, with no model (ADR-260).

    a question ─► sure()  is the market open, is it a holiday, what day is it
                  held()  index levels, one stock, your books, late data, the agents, a term,
                          the luck bar, stocks on both lists, what moved and what papers said
                  direct()  either of them, when the question asks for the fact and no more
                  now_line()  the same clock facts, for a model's instructions

`direct` answers only when it knows every word of the question. "Which strategy made the most
in 2024" was read the best strategy of all years, because only "2024" was not understood
(ADR-267). `direct` is asked before any model: a model took 80 seconds and five searches to find
whether it was a holiday, and 20 to 30 to repeat a figure it had been handed. For a longer
question `held` goes to the model, so it need not look, and is the answer itself when no
model can be reached. Both give "" for anything they do not recognise. **A near miss is worse than
nothing**: the operator asked whether the market was closed and was read the page's note
on the trend, because both held the word "market".

A question in Hindi or Hinglish is read in English words first (`hindi.english`), and its
answer is given in the asker's language when that has a fixed form (ADR-270).

Everything here reads. The words about books, prices and data are the Telegram bot's own.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any

from eulerlab.assistant import days, hindi, library
from eulerlab.ingest import holidays
from eulerlab.last_seen import IST

OPENS, CLOSES = time(9, 15), time(15, 30)
"""NSE's normal session (docs/METRICS/structure/trading-sessions.md)."""

CAN = (
    "market hours and holidays, index levels, a stock's price, how your paper books are "
    "doing, which strategy did best or worst, why a stock is on a list, which data is behind, what the agents did and what a "
    "term means"
)
"""What is still answered with no model, for the reply that says a question was not."""

LONGEST = 16
"""Words in a question about the clock. A longer one asks for more than a fact."""

_HELLO = re.compile(
    r"^(?:\s*(?:hello|hi|hey|namaste|good (?:morning|afternoon|evening)|ok(?:ay)?|so|please"
    r"|(?:can|could|would|will) you(?: please)?(?= (?:tell|say|check|show|explain))"
    r"|(?:tell|show) me|say|check|i want to know|do you know"
    r"|(?:tara|kabir|ved|noor|arjun|dev|meera|zoya))\b[\s,.!]*)+",
    re.IGNORECASE,
)

_PLACE = r"\b(?:markets?|nse|bse|(?:stock )?exchange)\b"
_STATE = r"\b(?:open(?:s|ing)?|clos(?:e|es|ed|ing)|shut|holidays?|hours|timings?|working)\b"
_DAY_OFF = r"\bholidays?\b|\btrading (?:day|hours)\b|\b(?:is|any) (?:there )?(?:any )?trading (?:today|tomorrow|on)\b"
_MORE = re.compile(
    # another market, whose hours are not NSE's
    r"\b(?:us|usa|american?|new york|nasdaq|dow|london|europe\w*|asian?|japan\w*|chin\w+"
    r"|crypto\w*|bitcoin|btc|forex|currency|commodit\w+|mcx|gold|crude|gift"
    # or a question about prices, trades or reasons that a clock does not hold
    r"|should|buy|sell|strateg\w+|backtest\w*|prices?|levels?|higher|lower|up|down|green|red"
    r"|flat|strong\w*|weak\w*|gain\w*|fell|fall\w*|rise|rose|rall\w+|crash\w*|happen\w*|news"
    r"|average|gaps?|before|after|interest|orders?|positions?|if|effect|returns?|did)\b",
    re.IGNORECASE,
)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_WEEK = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def bare(question: str) -> str:
    """The question without its greeting and "can you tell me". Whole words only: "Highest
    annual return" lost its "Hi" and nothing knew what a "ghest" was (ADR-260)."""
    return " ".join(_HELLO.sub("", question).split()).rstrip(" ?.!")


# --- the clock ------------------------------------------------------------------------


def _day(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B}"


def _named() -> Mapping[date, str]:
    return holidays.load_named(holidays.REFERENCE)


def _known(day: date, off: Mapping[date, str]) -> bool:
    """NSE lists one year at a time, so a weekday of another year may be a holiday."""
    return day.weekday() >= 5 or any(d.year == day.year for d in off)


def _next(day: date, off: Mapping[date, str]) -> date:
    day += timedelta(days=1)
    while not holidays.is_session(day, frozenset(off)):
        day += timedelta(days=1)
    return day


def _left(now: datetime, at: time) -> str:
    minutes = (at.hour * 60 + at.minute) - (now.hour * 60 + now.minute)
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if hours else f"{rest} min"


def _why_shut(day: date, off: Mapping[date, str]) -> str:
    if day in off:
        name = off[day].strip(" *")
        # NSE stars a day it has a note on: Diwali has had a short evening session.
        note = ". NSE's list has a note on this day, so check for a special session"
        return f"an NSE holiday{f' ({name})' if name else ''}{note if '*' in off[day] else ''}"
    return f"a {day:%A}"


def _unsure(day: date, off: Mapping[date, str]) -> str:
    if _known(day, off):
        return ""
    return (
        f" NSE's holiday list for {day.year} is not held here yet, so I cannot rule out a "
        "holiday (`make holidays` fetches it)."
    )


def _reopens(day: date, off: Mapping[date, str]) -> str:
    after = _next(day, off)
    return f"It opens next on {_day(after)} at 09:15.{_unsure(after, off)}"


def _today(now: datetime, off: Mapping[date, str]) -> tuple[bool, str]:
    """(open now, the sentences that say so)."""
    day, clock = now.date(), now.time()
    if not holidays.is_session(day, frozenset(off)):
        shut = f"The market is closed today, {_day(day)}: it is {_why_shut(day, off)}."
        return False, f"{shut} {_reopens(day, off)}"
    if clock < OPENS:
        return False, (
            f"The market is not open yet. Today, {_day(day)}, is a trading day: it opens at "
            f"09:15, in {_left(now, OPENS)}, and closes at 15:30.{_unsure(day, off)}"
        )
    if clock < CLOSES:
        return True, (
            f"The market is open now. It closes at 15:30, in {_left(now, CLOSES)}."
            f"{_unsure(day, off)}"
        )
    done = f"The market has closed for the day: {_day(day)} was a trading day until 15:30."
    return False, f"{done} {_reopens(day, off)}"


def _other(day: date, today: date, off: Mapping[date, str]) -> tuple[bool, str]:
    is_, closed = ("was", "was closed") if day < today else ("is", "is closed")
    if holidays.is_session(day, frozenset(off)):
        return True, f"{_day(day)} {is_} a trading day, 09:15 to 15:30.{_unsure(day, off)}"
    said = f"The market {closed} on {_day(day)}: it {is_} {_why_shut(day, off)}."
    return False, said if day < today else f"{said} {_reopens(day, off)}"


def _asked_day(text: str, today: date) -> date | None:
    """The day a question names; today when it names none; None for one it cannot read."""
    if "tomorrow" in text:
        return today + timedelta(days=1)
    if "yesterday" in text:
        return today - timedelta(days=1)
    months = "|".join(_MONTHS)
    found = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({months})[a-z]*\b", text)
    turned = re.search(rf"\b({months})[a-z]* (\d{{1,2}})(?:st|nd|rd|th)?\b", text)
    if found or turned:
        number, month = found.groups() if found else turned.groups()[::-1]  # type: ignore[union-attr]
        year = re.search(r"\b(20\d\d)\b", text)
        try:
            named = date(
                int(year[1]) if year else today.year, _MONTHS.index(month) + 1, int(number)
            )
        except ValueError:
            return None
        return named if year or named >= today else named.replace(year=today.year + 1)
    for i, name in enumerate(_WEEK):
        if re.search(rf"\b{name}\b", text):
            return today + timedelta(days=(i - today.weekday()) % 7)
    if re.search(r"\b(?:week|weekend|month|year|\d+)\b", text) and "today" not in text:
        return None
    return today


def now_line(now: datetime | None = None) -> str:
    """The date and the market's state, for a model that knows neither."""
    now = (now or datetime.now(IST)).astimezone(IST)
    off = _named()
    state = _today(now, off)[1]
    said = f"It is {_day(now.date())} {now.year}, {now:%H:%M} in India. NSE and BSE: {state}"
    more = days.told(now, _quiet_newest(), _shut_yesterday(now, off))
    return f"{said} {more}" if more else said


def _quiet_newest() -> date | None:
    try:
        return days.newest()
    except (OSError, ValueError):
        return None


def _shut_yesterday(now: datetime, off: Mapping[date, str]) -> str:
    """That the market was closed yesterday too, and why; "" when it traded."""
    before = now.date() - timedelta(days=1)
    is_open, said = _other(before, now.date(), off)
    return "" if is_open else said


def opened(now: datetime) -> bool:
    """Whether NSE has opened on this day (IST)."""
    return holidays.is_session(now.date(), frozenset(_named())) and now.time() >= OPENS


def right_day(text: str, now: datetime | None = None) -> str:
    """An answer whose price moves are on the day they happened (`days.right`)."""
    now = (now or datetime.now(IST)).astimezone(IST)
    return days.right(text, now, _quiet_newest(), opened(now))


def sure(question: str, now: datetime | None = None) -> str:
    """The answer to a plain question about the date or NSE's hours, or ""."""
    text = bare(question).lower()
    now = (now or datetime.now(IST)).astimezone(IST)
    if len(text.split()) > LONGEST:
        return ""
    if re.fullmatch(
        r"(?:what(?:'s| is)? )?(?:the |today'?s? |current )*(?:date|day|time)"
        r"(?: is it| is today)?(?: today| now)?(?: in india)?",
        text,
    ):
        return f"It is {_day(now.date())} {now.year}, {now:%H:%M} in India."
    asked = re.search(_PLACE, text) and re.search(_STATE, text)
    if not (asked or re.search(_DAY_OFF, text)) or _MORE.search(text):
        return ""
    off = _named()
    if re.search(r"\b(?:next|upcoming|coming)\b.*\bholidays?\b", text):
        ahead = sorted(d for d in off if d > now.date())
        if ahead:
            return f"The next NSE holiday is {_day(ahead[0])}: {off[ahead[0]].strip(' *') or 'not named'}."
        return (
            f"NSE's list for {now.year} has no more holidays. The list for {now.year + 1} is "
            "not held here yet (`make holidays` fetches it)."
        )
    day = _asked_day(text, now.date())
    if day is None:
        return ""
    if re.search(r"\btoday\b", text) and re.search(r"\byesterday\b", text):
        return f"{_today(now, off)[1]} {_other(day, now.date(), off)[1]}"
    is_open, said = _today(now, off) if day == now.date() else _other(day, now.date(), off)
    if re.match(r"(?:when|what time|what are)\b|.*\b(?:hours|timings?)\b", text):
        return f"NSE trades from 09:15 to 15:30 India time on trading days. {said}"
    if re.match(r"(?:why|when|how|what|which)\b", text):
        return said
    # "Is it a trading day" is about the whole day, not this minute.
    if re.search(r"\btrading day\b", text):
        is_open = holidays.is_session(day, frozenset(off))
    wants_shut = re.search(r"\b(?:closed?|shut|holidays?)\b", text) is not None
    return f"{'Yes' if is_open != wants_shut else 'No'}. {said}"


# --- what else is held ------------------------------------------------------------------


_INDEX_WORDS = {
    "bank nifty": "Nifty Bank",
    "banknifty": "Nifty Bank",
    "vix": "India VIX",
    "midcap": "Nifty Midcap 150",
    "smallcap": "Nifty Smallcap 250",
    "small cap": "Nifty Smallcap 250",
}


def _live_index(name: str, now: datetime) -> tuple[float, str] | None:
    """The index's last five-minute price, while the market is open."""
    from eulerlab.live import history
    from eulerlab.live.hub import ANGEL

    if not _today(now, _named())[0]:
        return None
    try:
        since = now - timedelta(hours=1)
        bars = history.recent(f"NSE:{name.upper()}", 5, ANGEL, since=since)
        return (float(bars[-1]["close"]), "now") if bars else None
    except Exception:  # not signed in, or the broker is down: the settled close still stands
        return None


def _index_line(name: str, now: datetime) -> str:
    from eulerlab import market_context

    rows = market_context.indices().get(name) or []
    if len(rows) < 2:
        return ""
    last, before = rows[-1], rows[-2].close
    live = _live_index(name, now)
    if live is not None and last.day < now.date():
        return f"{name}: {live[0]:,.2f} now, {live[0] / last.close - 1:+.2%} on the last close."
    return (
        f"{name}: {last.close:,.2f} at the close of {_day(last.day)}, "
        f"{last.close / before - 1:+.2%} on the day."
    )


def _sectors() -> str:
    """The best and worst sectors of the last session."""
    from eulerlab import market_context as mc

    held = mc.indices()
    last = max((rows[-1].day for rows in held.values() if rows), default=None)
    moves = sorted(
        (rows[-1].close / rows[-2].close - 1, name.removeprefix("Nifty ").removesuffix(" Index"))
        for name in mc.SECTORS
        if len(rows := held.get(name) or []) > 1 and rows[-1].day == last
    )
    if len(moves) < 4:
        return ""
    worst, best = (
        ", ".join(f"{name} {move:+.2%}" for move, name in part)
        for part in (moves[:2], moves[:-3:-1])
    )
    return f"Best sectors: {best}. Worst: {worst}."


def market(now: datetime | None = None, asked: str = "") -> str:
    """Open or shut, then where the main indices are. Asked about yesterday, whether that day
    traded comes first."""
    now = (now or datetime.now(IST)).astimezone(IST)
    off = _named()
    about = (
        _other(now.date() - timedelta(days=1), now.date(), off)[1]
        if "yesterday" in asked
        else _today(now, off)[1]
    )
    lines = [_index_line(name, now) for name in ("Nifty 50", "Nifty Bank", "India VIX")]
    return "\n".join(ln for ln in (about, *lines, _sectors()) if ln)


_WHY = (
    r"^why (?:(?:did|is|are|was|were|has|have)\b.*)?\b(?:markets?|nifty|sensex|stocks|shares)\b.*"
    r"\b(?:f[ae]ll\w*|down|drop\w*|slip\w*|crash\w*|ros?e|rising|risen|up|gain\w*|rall\w+|jump\w*)\b"
)


_FELL = re.compile(
    r"\b(?:f[ae]ll\w*|drop\w*|slip\w*|slump\w*|tumbl\w*|crash\w*|shed\w*|down|low\w*)\b",
    re.IGNORECASE,
)
_ROSE = re.compile(
    r"\b(?:ros?e|ris\w+|jump\w*|surg\w*|rall\w+|gain\w*|soar\w*|zoom\w*|up|reclaim\w*)\b",
    re.IGNORECASE,
)


def _about(title: str, at: str, day: date, before: float, close: float) -> bool:
    """Whether a headline can be about that session: its date, its direction, its figures.

    Some publishers put today's date on an old story, so on 2026-12-25 "Nifty reclaims
    24,000" stood beside a close of 25,280."""
    if datetime.fromisoformat(at).astimezone(IST).date() != day:
        return False
    if not re.search(r"\b(?:nifty|sensex|markets?|d-street|dalal)\b", title, re.IGNORECASE):
        return False
    right, wrong = (_FELL, _ROSE) if close < before else (_ROSE, _FELL)
    if not right.search(title) or wrong.search(title):
        return False
    move = abs(close / before - 1) * 100
    said = re.findall(r"(\d+(?:\.\d+)?) ?(?:%|per ?cent)", title)
    levels = [
        float(n.replace(",", ""))
        for n in re.findall(r"nifty\D{0,30}(\d\d,\d{3})", title, re.IGNORECASE)
    ]
    low, high = min(before, close) * 0.995, max(before, close) * 1.005
    return all(abs(float(n) - move) <= 0.5 for n in said) and all(low <= n <= high for n in levels)


def _why(text: str) -> str:
    """What moved and what the headlines say. The cause is not ours to state."""
    from eulerlab import market_context
    from eulerlab.live import headlines

    rows = market_context.indices().get("Nifty 50") or []
    today = datetime.now(IST).date()
    if len(rows) < 2 or re.search(r"\b(?:week|month|year|20\d\d)\b", text):
        return ""
    asked = _asked_day(text, today)
    named = next((i for i, name in enumerate(_WEEK) if name in text), None)
    last = rows[-1].day
    # "On Thursday" is the last one, and these figures are of the last session only.
    if (named is not None and named != last.weekday()) or (
        named is None and asked not in (last, today)
    ):
        return ""
    told = [
        f"- {r['title']} ({r['publisher']})"
        for r in headlines.HEADLINES.latest()["items"]
        if {"Markets", "Flows"} & set(r["topics"])
        and _about(str(r["title"]), str(r["at"]), last, rows[-2].close, rows[-1].close)
    ][:4]
    return "\n".join(
        ln
        for ln in (
            "No data here proves why, so I will not claim a cause. What moved:",
            _index_line("Nifty 50", datetime.now(IST)),
            _sectors(),
            f"What headlines of {_day(last)} say (their words, not checked):" if told else "",
            *told,
        )
        if ln
    )


def _index(text: str) -> str:
    from eulerlab import market_context

    now = datetime.now(IST)
    for word, name in _INDEX_WORDS.items():
        if word in text:
            return _index_line(name, now)
    names = sorted(market_context.indices(), key=len, reverse=True)
    name = next((n for n in names if n.lower() in text), "Nifty 50")
    return _index_line(name, now)


_NOT_A_STOCK = re.compile(
    r"\b(?:gold|silver|crude|oil|gas|copper|dollar|rupee|bitcoin|btc|eth\w*|options?|futures?)\b"
)
"""Things with a price whose name also sits inside some company's name."""


def _stock(text: str) -> str:
    """A price, when the question names one stock we hold."""
    from eulerlab import telegram_words

    found = re.search(
        r"\b(?:price|quote) (?:of|for) (?:the )?(.+?)(?: (?:stock|share|shares|now|today))*$", text
    ) or re.search(
        r"^(?:what is |what's |whats )?(?:the )?(.+?)(?:'s)? (?:share |stock )?price\b", text
    )
    named = found[1] if found else ""
    if _NOT_A_STOCK.search(named) or _THEN.search(text):
        return ""
    if not named:
        doing = re.search(r"^how (?:is|are|did) (.+?) (?:doing|do|trading|performing)\b", text)
        if doing is None or doing[1].upper() not in telegram_words._names():
            return ""
        named = doing[1]
    return _prices(named)


def _prices(named: str) -> str:
    """The price of the company named so, or of each when two or three may be meant."""
    from eulerlab import telegram_words

    symbol, say = telegram_words._symbol(named, "price")
    if say:
        near = telegram_words.named_like(named)
        return "\n".join(map(_prices, near)) if 1 < len(near) <= 3 else say
    if symbol not in telegram_words._names():
        return ""
    said = telegram_words.price(symbol)
    # A broker still quotes on a holiday. "Now" would read as live trading.
    is_open = _today(datetime.now(IST), _named())[0]
    return said if is_open else said.replace("\nNow ", "\nLast price ", 1)


def _only_a_name(text: str) -> str:
    """The price, when all that was said is a company's name: "Metata motor"."""
    from eulerlab import telegram_words

    names, words = telegram_words._names(), text.split()
    if text.upper() in names:
        return _prices(text)
    if not 1 < len(words) < 5 or re.search(rf"\b(?:{_COMMON}|strategy|book|market)\b", text):
        return ""
    return _prices(text) if 0 < len(telegram_words.named_like(text)) <= 3 else ""


_RISER = (
    r"^(?=.*\b(?:appreciate|rise|go up|grow|gain|jump|increase)\b)(?=.*\b(?:day|week|month)\b)"
    r"(?=.*\b(?:stocks?|shares?)\b).*?\b(\d+) ?(?:%|per ?cent)"
)
_SPANS = {"day": 1, "week": 5, "month": 21}
_TRADED = 1e7
"""Rupees traded that day, so that a price nobody could buy at does not count."""


def _riser(text: str) -> str:
    """ "A stock that will go up 30 percent in a week": how often one does, then today's lists.

    It was only told that nobody can predict that, which is true and no help."""
    from eulerlab.api.panels import PANEL

    found = re.search(_RISER, text)
    if found is None:
        return ""
    want = int(found[1])
    span = next(word for word in ("day", "week", "month") if re.search(rf"\b{word}\b", text))
    step = _SPANS[span]
    paths: dict[str, list[tuple[date, float, float]]] = {}
    for row in PANEL.rows(260):
        paths.setdefault(row.symbol, []).append((row.day, row.close, row.turnover))
    seen, rose = 0, 0
    for path in paths.values():
        for before, after in zip(path[::step], path[step::step], strict=False):
            if before[2] >= _TRADED and before[1] > 0:
                seen += 1
                rose += after[1] / before[1] - 1 >= want / 100
    if not seen:
        return ""
    often = f"about 1 time in {round(seen / rose):,}" if rose else "never"
    listed = _ideas("lists")
    return "\n".join(
        [
            f"Nobody can know which stock will rise {want}% in a {span}, and I will not guess one.",
            f"Over the last year an actively traded NSE stock did that {often}. The ones that "
            "can rise that fast can fall as fast.",
            *(["What we do have is today's tested lists, not promises:", listed] if listed else []),
        ]
    )


def _ideas(text: str) -> str:
    """The two models' lists: why a stock is there, two compared, what is on both."""
    from eulerlab import screener
    from eulerlab.research import idea_models

    page = screener.today()
    if not page:
        return ""
    if re.search(r"\b(?:both|more than one|two|several|multiple)\b", text):
        return idea_models.say_both(page)
    listed = {i["symbol"] for m in page["models"] for i in m["ideas"]}
    named = [w for w in re.findall(r"[A-Z0-9&-]+", text.upper()) if w in listed]
    if len(named) > text.startswith("compare"):
        return "\n".join(idea_models.say_stock(page, s) for s in dict.fromkeys(named))
    # "Why is X on the list" about a stock that is on neither: X is not looked up here.
    return "" if text.startswith(("why", "compare")) else idea_models.say_lists(page)


def _rupees(value: float) -> str:
    return f"{'-' if value < 0 else '+'}₹{abs(value):,.0f}"


def _books(text: str) -> str:
    """Your paper books: the total first, or the one asked for and those next to it."""
    from eulerlab import telegram_words

    rows, totals = telegram_words.book_rows()
    if not rows:
        return "You have no active paper books."
    worst = re.search(r"\b(?:los\w+|worst)\b", text)
    ranked = worst or re.search(r"\b(?:best|most|top|winning)\b", text)
    rows.sort(key=lambda r: r.made if worst else -r.made)
    # A rule's title is its name, then its formula. The name is what one says.
    shown = [
        f"{r.title.split(': ')[0] if '(' in r.title.split(': ')[-1] else r.title} "
        f"(book {r.number}): {_rupees(r.made)}, {r.total:+.2%}"
        for r in rows
    ]
    if ranked:
        return "\n".join([f"{'Worst' if worst else 'Best'} is {shown[0]}.", *shown[1:3]])
    whole = [
        re.sub(r"₹([+-])", r"\1₹", t.replace("PAPER in all:", "All your paper books:"))
        for t in totals
    ]
    if len(rows) < 2:
        return "\n".join([*whole, shown[0]])
    return "\n".join([*whole, f"Best: {shown[0]}", f"Worst: {shown[-1]}"])


def _holdings(_: str) -> str:
    """What is open: the orders you placed on the chart, then what each paper book holds."""
    from eulerlab import telegram_bot
    from eulerlab.deploy import deployments as store
    from eulerlab.manual import desk

    lines = []
    try:
        mine = desk.current().ledger().positions
        lines = [f"{key}: {p.quantity:+,} at {p.average:,.2f}" for key, p in mine.items()]
        lines = [f"Your own paper orders hold {len(lines)}:", *lines[:8]] if lines else []
        lines = lines or ["Your own paper orders hold nothing open."]
    except desk.NotRunning:
        pass
    books = [(store.read_state(d) or {}).get("book") or [] for d in telegram_bot._deployments()]
    holding = [b for b in books if b]
    if holding:
        lines.append(
            f"{len(holding)} of {len(books)} paper books hold "
            f"{sum(len(b) for b in holding)} positions. The Portfolio page lists them."
        )
    return "\n".join(lines) or "Nothing is open in your paper books."


def _agents(text: str) -> str:
    from eulerlab.agents import office

    desks = [d for room in office.view()["rooms"] for d in room["desks"]]
    if re.search(r"\b(?:fail\w*|stuck|wrong|problems?|late|broken|error\w*)\b", text):
        seen = [d for d in desks if d["state"] in ("problem", "late") or "stuck" in d["line"]]
        if not seen:
            return "Nothing is failing: no agent is in trouble, late or stuck."
    else:
        seen = [d for d in desks if d["runs_today"]]
        if not seen:
            return "No agent has worked today."
    return "\n".join(f"{d['title']}: {str(d['line'])[:140]}" for d in seen[:8])


def _inbox(_: str) -> str:
    from eulerlab.agents import inbox

    waiting = inbox.pending()
    if not waiting:
        return "Nothing is waiting for you."
    # Newest first; the same words twice are one matter to the person reading.
    titles = list(dict.fromkeys(str(r["title"]).removeprefix("Needs you — ") for r in waiting))
    more = [f"and {len(titles) - 5} more"] if len(titles) > 5 else []
    head = f"{len(waiting)} {'item waits' if len(waiting) == 1 else 'items wait'} for you:"
    lines = [f"- {t[:110]}{'…' if len(t) > 110 else ''}" for t in titles[:5]]
    return "\n".join([head, *lines, *more, "Decide them on the Office page."])


def _luck(_: str) -> str:
    """Which strategies beat the luck bar, as the Library page counts them."""
    bar, ran, _left = library.ranked("sharpe")
    beat = [r for r in ran if r.beats]
    lines = [f"- {r.title}: Sharpe {r.sharpe:.2f}" for r in (beat or ran)[:5]]
    more = [f"and {len(beat) - 5} more"] if len(beat) > 5 else []
    count = f"{len(beat)} of {len(ran)}" if beat else f"None of the {len(ran)}"
    return "\n".join(
        [
            f"{count} backtested strategies beat the luck bar, a Sharpe of {bar:.2f}.",
            *([] if beat else ["The closest:"]),
            *lines,
            *more,
        ]
    )


_YEAR = re.compile(r"\b(?:20\d\d|last year)\b")


def _year_ranking(text: str) -> str:
    """The best or worst strategies of one calendar year.

    The free model gave the best of 2024 with the return of its whole test, twice (ADR-270).
    """
    from eulerlab.assistant import figures

    years = _YEAR.findall(text)
    rest = _YEAR.sub(" ", text)
    found = library.asked(rest)
    if len(years) != 1 or found is None or not library.plain(rest):
        return ""
    by, worst = found
    if by != "annual_return" and (by != "sharpe" or re.search(r"\bsharpe|risk", rest)):
        return ""
    year = datetime.now(IST).year - 1 if years[0] == "last year" else int(years[0])
    ran, nifty = figures.in_year(year)
    if not ran:
        return ""
    shown = (ran[::-1] if worst else ran)[:3]
    lines = [
        f"{'Worst' if worst else 'Best'} strategy of {year}: {shown[0][0]}, {shown[0][1]:+.2f}% "
        f"after costs, of the {len(ran)} backtested over that whole year.",
        *([f"Nifty 50 made {nifty:+.2f}% in {year}."] if nifty is not None else []),
        *(f"{i}. {name}: {made:+.2f}%" for i, (name, made) in enumerate(shown[1:], start=2)),
        "This is a backtest, and one year is too short to choose a strategy by.",
    ]
    return "\n".join(lines)


def _ranking(text: str) -> str:
    """The strategies at the asked end of the asked figure, and the paper books when none is."""
    if _YEAR.search(text):
        return _year_ranking(text)
    found = library.asked(text)
    if found is None:
        return ""
    by, worst = found
    said = library.answer(by, worst)
    if said and not library.plain(text) and not _THINK.search(text):
        # The part that was not understood may be the part that matters.
        return ""
    if not said or by != "sharpe" or re.search(r"\bsharpe|risk", text):
        return said
    first = _books("worst" if worst else "best").splitlines()[0]
    end = "Worst" if worst else "Best"
    return said + (
        f"\n{end} of your paper books, still running: {first.removeprefix(f'{end} is ')}"
        if "(book" in first
        else ""
    )


def _improve(text: str) -> str:
    """What can honestly be said about improving the worst or best strategy.

    The free model answered this with invented tips and cards that had failed (ADR-260).
    """
    from eulerlab.research import knowledge, realistic_sharpe

    worst = re.search(r"\b(?:worst|weakest)\b", text) is not None
    bar, ran, _ = library.ranked("sharpe", worst)
    if not ran:
        return ""
    sharpe, title, own = ran[0].sharpe, ran[0].title, ran[0].id
    gap = f"{abs(sharpe - bar):.2f} {'above' if sharpe >= bar else 'below'}"
    filled = realistic_sharpe.load()
    near = [
        r
        for r in knowledge.tried_near(title, knowledge.tried(), knowledge.claims())
        if r["card"] != own and r["card"] in filled
    ][:4]
    lines = [
        f"- {str(r['title']).rstrip('.')}: Sharpe {filled[r['card']].sharpe:.2f}"
        + filled[r["card"]].share()
        + (", dropped by our checks" if r["outcome"] == "failed" else "")
        for r in near
    ]
    return "\n".join(
        [
            f"I would not adjust it. Your {'worst' if worst else 'best'} strategy is {title}: "
            f"Sharpe {sharpe:.2f}{filled[own].share() if own in filled else ''}, "
            f"which is {gap} the luck bar of {bar:.2f}.",
            "Changing a rule after seeing its result mostly fits it to luck, and every change "
            "counts as another trial, which raises the bar for all of them.",
            *(["The closest ideas already tried here:", *lines] if lines else []),
            "What can help is a new idea with its own reason to work, tested as a new strategy.",
        ]
    )


def _data(_: str) -> str:
    from eulerlab.ingest import coverage

    late = [r for r in coverage.table() if r.status in ("behind", "stale", "missing")]
    if not late:
        return "No dataset is behind. Everything is up to date."
    head = "One dataset is" if len(late) == 1 else f"{len(late)} datasets are"
    lines = [f"- {r.name}: {r.status}, last {r.last or 'never'}" for r in late[:8]]
    more = [f"and {len(late) - 8} more on the Data page"] if len(late) > 8 else []
    return "\n".join([f"{head} behind:", *lines, *more])


def _movers(_: str) -> str:
    from eulerlab import telegram_words

    return telegram_words.movers()


def _term(text: str) -> str:
    """What a word means, when a page of docs/METRICS is about exactly that word."""
    from eulerlab.metrics_library import catalog

    found = re.match(
        r"(?:what (?:is|are|does)|what's|explain|define|meaning of)"
        r" (?:an? |the )?(.+?)(?: (?:mean|means|stand for))?$",
        text,
    )
    if found is None:
        return ""
    term = found[1].replace("-", " ")
    best: list[tuple[int, int, str, str]] = []
    for page in catalog.pages():
        called = [page.id, *re.split(r"[(),:&]| / | and ", page.name.lower())]
        names = [n.replace("-", " ").strip() for n in called]
        if term in names:
            best.append((0, names.index(term), f"{page.name}: {page.one_line}", page.text))
        elif any(n.startswith(f"{term} ") for n in names):
            best.append((1, len(page.name), f"{page.name}: {page.one_line}", page.text))
    if not best:
        return ""
    _, _, said, page_text = min(best)
    read = re.search(r"^\*\*How to read it:\*\*\s*(?:- )?(.+)$", page_text, re.MULTILINE)
    limits = re.search(
        r"^\*\*What it does not tell you:\*\*\s*(?:- )?(.+)$", page_text, re.MULTILINE
    )
    return "\n".join(
        [
            said,
            *([f"How to read it: {_unmarked(read[1])}"] if read else []),
            *([f"It does not tell you: {_unmarked(limits[1])}"] if limits else []),
        ]
    )


def _unmarked(text: str) -> str:
    """Markdown's marks taken off, for a plain reply."""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("**", "").replace("`", "").strip()


_MINE = r"\b(?:my|paper|the) (?:\w+ )?(?:books?|portfolio|deployments?|p&l|pnl|profit|loss)\b"
_LISTED = r"^why (?:is|was) \S+ (?:on|in) (?:the|this|your|my) (?:\S+ )?list$"
_END = r"(?:worst|weakest|best|top|strongest) (?:\w+ )?strategy\b"
_BETTER = (
    rf"\b(?:improve|fix|adjust|tune|tweak) (?:my |the |our )?{_END}"
    rf"|\b{_END}.*\b(?:(?:improve|fix|adjust|tune|tweak) it|better)$"
)
_ROUTES: tuple[tuple[str, Callable[[str], str]], ...] = (
    (_WHY, _why),
    (r"\bstrateg\w+\b.*\b(?:beat|above|clear|pass)\w*\b.*\b(?:luck|bar)\b", _luck),
    (_BETTER, _improve),
    (_RISER, _riser),
    (r"\b(?:on|in) (?:more than one|both|two) (?:of the )?(?:lists?|models)\b", _ideas),
    (r"\bneeds? my\b|\bmy (?:decision|approval)\b|\binbox\b|\bwaiting for me\b", _inbox),
    (rf"{_MINE}|\bwhich (?:paper )?book\b|\bam i (?:up|down|making|losing)\b", _books),
    (r"\b(?:positions?|holdings?)\b|\bwhat (?:do i|am i) (?:hold|own|holding)\b", _holdings),
    (r"\bdata(?:sets?)?\b.*\b(?:behind|late|stale|missing|up to date|fresh)\b", _data),
    (
        r"\bagents?\b.*\b(?:today|do|did|done|doing|fail\w*|stuck)\b|\banything (?:failing|stuck)\b",
        _agents,
    ),
    (
        rf"{_LISTED}|^compare "
        r"[\w&-]+(?:(?:,| and| with| to| vs)+ [\w&-]+)+$"
        r"|^(?:what|which) (?:stocks? )?(?:is|are) (?:on )?(?:the |your |today's )*"
        r"(?:(?:swing|long[- ]term|stock) )?(?:list|picks|stock ideas)(?: today)?$",
        _ideas,
    ),
    (r"\b(?:gainers?|losers?|movers?|biggest (?:rise|fall)s?)\b", _movers),
    (
        r"^(?:(?:where|how|what)(?:'s| is| are| did| was)?(?: the)?(?: india)? )?"
        r"(?:\w+ )?(?:nifty|vix)\b"
        r"(?: \w+)?(?: (?:index|level|close|closed|at|now|today|trading|doing))*$",
        _index,
    ),
    (r"^(?:how|what)(?:'s| is| was| did)?\b(?: the)?(?: indian)?(?: stock)? markets?\b"
     r"(?: (?:doing|today|now|looking|like|do|close|yesterday))*$", lambda text: market(asked=text)),
)  # fmt: skip


_NOISE = re.compile(
    r"(?:\s*\b(?:u+h+|u+m+|h+m+|huh|er+|ah+|oh|eh|haa?n|achh?a|ok(?:ay)? google|hey google|उह|उम|हम्म|अं)\b[\s,.?!]*)+",
    re.IGNORECASE,
)
_CUT = re.compile(
    r"\b(?:that|which|which (?:have|has|is|are)|the|an?|and|or|should i|because|whose|jo|aur)$"
    r"|(?:^|\s)(?:जो|और|कि)$",
    re.IGNORECASE,
)


def unclear(question: str) -> str:
    """What to say to a noise, or to a sentence the microphone cut off, or "".

    "I want to get a stock that" and "Uh" each went to a model, which answered the question
    before it once more (heard 2026-12-25)."""
    said = " ".join(question.split()).rstrip(" ?.!।")
    if said and _NOISE.fullmatch(said):
        return "I did not catch that. Please say it again, or type it."
    if len(said.split()) > 1 and _CUT.search(said):
        return f'Your question stopped at "{said[-60:]}". Please say all of it.'
    return ""


_AND = re.compile(
    r"^(?:(?:uh|um|so|ok(?:ay)?|achh?a)[\s,]+)*(?:and|aur|or|then|phir|what about|how about|और|फिर)\s+",
    re.IGNORECASE,
)


def follows(turns: Sequence[Mapping[str, Any]]) -> bool:
    """Whether the last question leans on the one before it: "aur nifty?" after "2023 mein".

    An answer of ours reads one question alone, and gave today's level (2026-12-25)."""
    if sum(t.get("role") == "user" for t in turns) < 2:
        return False
    question = str(turns[-1].get("content") or "")
    rest = _AND.sub("", question)
    return rest != question and len(rest.split()) <= 4


def held(question: str) -> str:
    """What our own data says about the question, in English, or "" when it is not one of
    these. In whatever language it was asked."""
    return _held(hindi.english(question))


def shown(answer: str, script: str = "") -> str:
    """`held` as the asker reads it, for when no model could word it."""
    return hindi.say(answer, script) or hindi.lead(answer, script)


def _held(question: str) -> str:
    known = sure(question)
    if known:
        return known
    text = bare(question).lower()
    if not text:
        return (
            "Hello. What would you like to know? For example: where is Nifty, how are my paper "
            "books, or which strategy is best."
        )
    if not re.search(f"{_WHY}|{_BETTER}", text) and (ranking := _quietly(_ranking, text)):
        return ranking
    for pattern, answer in _ROUTES:
        if re.search(pattern, text):
            said = _quietly(answer, text)
            return said if _whole(answer, text) else ""
    return _quietly(_stock, text) or _quietly(_term, text) or _quietly(_only_a_name, text)


_COMMON = (
    r"which|what|whats|what's|who|how|is|are|am|was|were|has|have|had|with|the|a|an|my|our|your|i"
    r"|we|you|me|of|in|by|on|to|at|for|and|or|show|tell|give|list|do|does|did|doing|done|today"
    r"|now|right|currently|so far|there|any|anything|all|it|its|that|these|those|this|please|uh"
    r"|um|overall|total|going|been|still|just"
)
_KNOWN = {
    _books: r"paper|books?|portfolio|deployments?|p&l|pnl|profit|loss|losing|making|money|up|down"
    r"|best|worst|most|least|trading|perform\w*|better|biggest|money|well|bad(?:ly)?",
    _holdings: r"paper|books?|portfolio|positions?|holdings?|hold|holding|own|open|many|stocks?",
    _data: r"data|datasets?|behind|late|stale|missing|up|date|fresh|everything",
    _agents: r"agents?|office|team|fail\w*|stuck|work\w*|yesterday|everyone",
}
"""The words each of these answers takes in. Any other word may be the one that matters."""


def _whole(answer: Callable[[str], str], text: str) -> bool:
    """Whether an answer is about the whole question. "What have my books paid in costs" was
    read the books' profit, because it held the word "books" (ADR-267)."""
    if answer not in _KNOWN or _THINK.search(text):
        # "Should I stop the worst book" is for a model, which needs to know the book.
        return True
    known = rf"\b(?:{_COMMON}|{_KNOWN[answer]})\b|[^\w\s]"
    return not re.sub(known, " ", text).strip()


_THINK = re.compile(
    r"\b(?:why|should|could|because|compare\w*|versus|vs|if|how can|how (?:do|would) i|detail\w*"
    r"|better|risk\w*|improve|fix|change|instead|mean for)\b",
    re.IGNORECASE,
)
"""A question that wants thought about the fact, not the fact."""
_THEN = re.compile(
    r"\b(?:last|past|since|ago|over|yesterday|days?|sessions?|weeks?|months?|years?|high|low"
    r"|average|target|20\d\d)\b"
)
"""A price at another time, or another figure of it, than the last one."""
_RISK_NAMED = re.compile(
    r"\brisk[- ]adjusted\b|\briskiest\b|\b(?:least|lowest|most|highest) risky?\b"
)
"""Here risk is the figure asked for."""
_BLANK = re.compile(
    r"^\W*(?:(?:it|this|that|the answer|the data) (?:is|are) )?not held\W*(?:i looked for .*)?$"
    r"|^the model returned nothing\b",
    re.IGNORECASE,
)


def blank(said: str) -> bool:
    """A model's reply that only says "not held". It told the operator nothing (ADR-260)."""
    return not said.strip() or _BLANK.match(said) is not None


def direct(question: str, script: str = "") -> str:
    """The whole answer from our own data, for a plain question; "" for a model to answer.

    In `script`, the language of the talk, or else the question's own. One that has no fixed
    form in Hindi is worded by a model, which is handed the facts."""
    known = unclear(question) or _direct(hindi.english(question))
    return hindi.say(known, script or hindi.language(question) or hindi.EN) if known else ""


def _direct(question: str) -> str:
    text = bare(question).lower()
    if known := sure(question):
        return known
    if len(text.split()) > LONGEST or (
        (
            _THINK.search(_RISK_NAMED.sub("", text))
            or (library.asked(text) and not library.plain(_YEAR.sub(" ", text)))
        )
        and not re.search(f"{_WHY}|{_BETTER}|{_LISTED}|{_RISER}", text)
    ):
        return ""
    return _held(question)


def _quietly(answer: Callable[[str], str], text: str) -> str:
    try:
        return answer(text)
    except Exception:  # missing data is "not held", never a failed question
        return ""


def cannot(why: str, script: str = "") -> str:
    """The reply when nobody could answer: that, the reason, and what still can be."""
    if script in (hindi.HI, hindi.HINGLISH):
        return hindi.cannot(why, script)
    why = why.strip().rstrip(".")
    why = why[:1].upper() + why[1:]
    return f"I can't answer that right now. {why}. I can still tell you about {CAN}."
