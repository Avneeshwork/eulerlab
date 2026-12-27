"""Every stored figure the pages show, as tables one read-only SQL SELECT can ask (ADR-267).

    the model writes a SELECT ─► only the tables it names are built, in memory
                              ─► up to MAX_ROWS rows come back as text

The assistant had one lookup for each kind of answer, so a question nobody had planned for
("which strategy did best in 2024", "do I hold any bank stocks at a loss") was "not held"
while the figure was on a page. Working the answer out is now the database's job and never
the model's: it adds, averages and ranks, and the model only words the result.

**It cannot write.** The tables are copies in a new in-memory database for each question, and
SQLite's own authorizer refuses everything but reading them. Nothing is run and nothing counts
as a trial: these are figures already stored.
"""

from __future__ import annotations

import difflib
import math
import re
import sqlite3
import statistics
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from eulerlab.assistant import market_tables, more_tables, private

MAX_ROWS = 40
MAX_CHARS = 3200
"""Under the tools' own cut (`tools.MAX_CHARS`), which does not say how many rows there were."""
COUNTED = 5000
MAX_SECONDS = 5.0
FRESH_S = 60.0
"""A table is built again after this long, so a follow-up question does not wait for it."""

Value = str | int | float | None
Rows = list[tuple[Value, ...]]


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    about: str
    build: Callable[[], Rows]
    by_name: bool = False
    """Only its name goes to a model with little room (`described`)."""


def _pct(share: float | None) -> float | None:
    return round(share * 100, 2) if share is not None else None


def _round(value: Any, digits: int = 2) -> float | None:
    return round(float(value), digits) if isinstance(value, int | float) else None


# --- strategies -----------------------------------------------------------------------


def _strategies() -> Rows:
    from collections import Counter

    from eulerlab.assistant import library
    from eulerlab.deploy import deployments

    _, every = library.rows()
    books = Counter(d.strategy_id for d in deployments.all_deployments() if d.status == "active")
    out: Rows = []
    for r in every:
        why = library.why_not(r)
        nifty = None
        if r.nifty is not None and r.years > 0:
            nifty = _pct((1 + r.nifty) ** (1 / r.years) - 1)
        annual, fall = _pct(r.annual), _pct(r.fall)
        out.append(
            (
                r.id, r.title, r.market, r.kind, None if why else annual,
                None if why else fall, round(r.sharpe, 2), _pct(r.wins), r.trades,
                r.start.isoformat() if r.start else None, r.end.isoformat() if r.end else None,
                round(r.years, 1), nifty, int(r.beats), books[r.id], annual if why else None, why,
            )
        )  # fmt: skip
    return out


def _by_month(day_values: Iterable[tuple[str, float]]) -> list[tuple[str, float]]:
    """Each month's return: its last value over the last of the month before."""
    last: dict[str, float] = {}
    first = None
    for day, value in day_values:
        first = value if first is None else first
        last[day[:7]] = value
    out, before = [], first
    for month, value in last.items():
        if before:
            out.append((month, round((value / before - 1) * 100, 2)))
        before = value
    return out


def _curve_months(path: Path) -> list[tuple[str, float]]:
    import json

    held = json.loads(path.read_text(encoding="utf-8")).get("equity") or {}
    return _by_month(zip(held.get("days") or [], held.get("values") or [], strict=False))


_MONTHS: Any = None


def _strategy_months() -> Rows:
    from eulerlab import reports, workspace
    from eulerlab.assistant import library
    from eulerlab.filecache import FileMemo

    global _MONTHS
    if _MONTHS is None:
        _MONTHS = FileMemo(_curve_months)
    home = workspace.resolve(None)
    out: Rows = []
    for r in library.rows()[1]:
        if r.run and not library.why_not(r):
            path = reports.path_of(home, r.id, r.run)
            if path is not None:
                out += [(r.id, r.title, m, int(m[:4]), made) for m, made in _MONTHS(path)]
    return out


LEAST_FALLING = 12
"""Fewer falling months than this with a position say little about a falling market."""


def _falling_market() -> Rows:
    """Research 300's figures (`make falling-market`), so every answer uses one definition."""
    import json

    from eulerlab.assistant import library
    from eulerlab.paths import data_path

    path = data_path("derived", "falling_market.json")
    if not path.exists():
        return []
    held = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["strategies"]}
    return [
        (
            r.id, r.title, f["market"], _pct(f["falling"]), _pct(f["rest"]), f["months"],
            f["won"], _pct(f["worst"]), _pct(f["market_falling"]),
        )
        for r in library.rows()[1]
        # Measured on another run than the page now shows: not this strategy's figure.
        if (f := held.get(r.id)) and f["configuration"] == r.run
        and f["active"] >= LEAST_FALLING and not library.why_not(r)
    ]  # fmt: skip


# --- paper and live books -------------------------------------------------------------


def _states() -> list[tuple[int, Any, dict[str, Any], str]]:
    from eulerlab import telegram_bot
    from eulerlab.deploy import deployments
    from eulerlab.deploy.signals import title_of

    # The numbers the Telegram bot and the other answers use.
    return [
        (n, d, deployments.read_state(d) or {}, title_of(d.strategy_id))
        for n, d in enumerate(telegram_bot._deployments(), start=1)
    ]


def _books() -> Rows:
    from eulerlab import telegram_words

    made = {row.number: row for row in telegram_words.book_rows()[0]}
    out: Rows = []
    for n, d, state, title in _states():
        row = made.get(n)
        out.append(
            (
                n, title, d.strategy_id, d.mode, d.status, d.start.isoformat(),
                _round(d.capital), _round(state.get("equity")), _round(row.made) if row else None,
                _pct(row.total) if row else None, _round(state.get("cash")),
                _round(state.get("costs")), state.get("traded_through"),
                str(state.get("next_rebalance") or ""),
            )
        )  # fmt: skip
    return out


def _book_days() -> Rows:
    return [
        (n, title, str(day), _round(value))
        for n, _, state, title in _states()
        for day, value in state.get("curve") or []
    ]


def _holdings() -> Rows:
    out: Rows = []
    for n, d, state, title in _states():
        for h in state.get("book") or []:
            count, paid, last = h.get("quantity"), h.get("average_price"), h.get("last_price")
            made = share = None
            if all(isinstance(x, int | float) for x in (count, paid, last)) and paid:
                made, share = round((last - paid) * count, 2), _pct(last / paid - 1)
                share = -share if share is not None and count < 0 else share
            out.append(
                (
                    n, title, d.mode, h.get("symbol"), count, _round(paid), _round(last),
                    _round(h.get("value")), made, share, _pct(h.get("weight")),
                )
            )  # fmt: skip
    return out


def _orders() -> Rows:
    return [
        (
            n, title, f.get("day"), f.get("symbol"), f.get("side"), f.get("quantity"),
            _round(f.get("price")), _round(f.get("cost")),
        )
        for n, _, state, title in _states()
        for f in state.get("fills") or []
    ]  # fmt: skip


# --- the market -----------------------------------------------------------------------


def _index_days() -> Rows:
    from eulerlab import market_context

    out: Rows = []
    for name, days in market_context.indices().items():
        before: float | None = None
        for d in days:
            change = round((d.close / before - 1) * 100, 2) if before else None
            out.append((name, d.day.isoformat(), d.close, change, d.pe, d.pb, d.dy))
            before = d.close
    return out


def _index_months() -> Rows:
    from eulerlab import market_context

    return [
        (name, month, int(month[:4]), made)
        for name, days in market_context.indices().items()
        for month, made in _by_month((d.day.isoformat(), d.close) for d in days)
    ]


def _last_closes() -> dict[str, tuple[float, float | None, str]]:
    """symbol -> newest close held, its change on the day before, and its day."""
    from eulerlab.api.panels import PANEL

    held: dict[str, tuple[float, float | None, str]] = {}
    for r in PANEL.rows(20):
        was = held.get(r.symbol)
        held[r.symbol] = (r.close, r.close / was[0] - 1 if was and was[0] else None, str(r.day))
    return held


def _price_day(page: dict[str, Any]) -> str:
    """The session a snapshot's prices are from. The broker quotes on a closed day too, so the
    moment it was asked is a price's day only once that day has opened."""
    fresh = page.get("freshness") or {}
    if fresh.get("live") and fresh.get("taken_at"):
        from eulerlab.assistant import everyday
        from eulerlab.last_seen import IST

        at = datetime.fromisoformat(str(fresh["taken_at"])).astimezone(IST)
        if everyday.opened(at):
            return at.date().isoformat()
    return str(page.get("as_of") or "")[:10]


def _stocks() -> Rows:
    from eulerlab import telegram_words
    from eulerlab.features import company

    page = telegram_words._snapshot()
    tiles = {t["symbol"]: t for t in (page.get("map") or {}).get("tiles", [])}
    # Without its day a price was read out as today's, on a holiday (2026-12-26).
    day, closes = _price_day(page), _last_closes()
    names, held = telegram_words._names(), company.load_digest()
    out: Rows = []
    for symbol in sorted(tiles.keys() | held.keys()):
        t, c = tiles.get(symbol, {}), held.get(symbol)
        price, move, when = closes.get(symbol, (None, None, None))
        if t and day:
            price, move, when = t.get("close"), t.get("return"), day
        cap = (c.market_cap if c else None) or t.get("market_cap")
        out.append(
            (
                symbol, names.get(symbol, ""), (c.sector if c else None) or t.get("sector"),
                (c.industry if c else None) or t.get("industry"),
                _round(price), _pct(move), when,
                round(cap / 1e7) if cap else None, c.pe if c else t.get("pe"),
                c.roce if c else None, c.roe if c else None, c.dividend_yield if c else None,
                round(t["turnover"] / 1e7, 1) if t.get("turnover") else None,
            )
        )  # fmt: skip
    return out


def _stock_ideas() -> Rows:
    from eulerlab import screener

    page = screener.today()
    return [
        (
            "long term" if m["kind"] == "long" else "swing", m["title"], place, i["symbol"],
            i["rating"], page["as_of"],
            "; ".join(f"{r['label'].lower()}: {r['value']}" for r in i["reasons"])[:200],
        )
        for m in page.get("models", [])
        for place, i in enumerate(m["ideas"], 1)
    ]  # fmt: skip


def _flows() -> Rows:
    from eulerlab.paths import data_path

    path = data_path("derived", "fii_dii_cash.jsonl")
    if not path.exists():
        return []
    import json

    days = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            days[row["day"]] = (row["day"], row.get("fii_net"), row.get("dii_net"))
    return [days[d] for d in sorted(days)]


def _economy() -> Rows:
    from eulerlab.api import india_macro_routes

    out: Rows = []
    for group in india_macro_routes.india_macro().get("groups") or []:
        for card in group.get("cards") or []:
            history = card.get("history") or {}
            pairs = zip(history.get("periods") or [], history.get("values") or [], strict=False)
            seen = [(str(p), _round(v, 4)) for p, v in pairs if v is not None]
            if not seen and card.get("value") is not None:
                seen = [(str(card.get("period") or ""), _round(card["value"], 4))]
            out += [(group["label"], card["label"], card.get("unit"), p, v) for p, v in seen]
    return out


# --- the platform ---------------------------------------------------------------------


def _datasets() -> Rows:
    from eulerlab.ingest import coverage

    return [(r.name, r.group, r.status, r.last or None, r.behind) for r in coverage.table()]


def _agents() -> Rows:
    from eulerlab.agents import office

    return [
        (
            d["title"], d["state"], d["line"], d["runs_today"], d["tasks"], d["asks"],
            int(d["paused"]), d["requests"], _round(d["inr"]),
        )
        for room in office.view()["rooms"]
        for d in room["desks"]
    ]  # fmt: skip


def _holidays() -> Rows:
    from eulerlab.ingest import holidays

    named = holidays.load_named(holidays.REFERENCE)
    return [(day.isoformat(), f"{day:%A}", name) for day, name in sorted(named.items())]


TABLES: dict[str, Table] = {
    "strategies": Table(
        (
            "strategy_id", "name", "market", "kind", "annual_return_pct", "worst_fall_pct", "sharpe",
            "win_rate_pct", "trades", "tested_from", "tested_to", "years", "nifty_annual_pct",
            "beats_luck_bar", "paper_books", "unreliable_return_pct", "why_unreliable",
        ),
        "one row a backtested strategy, after costs, over its whole test and never one year; "
        "worst_fall_pct is positive, 39 means it once "
        "fell 39%; a NULL annual return has its reason in why_unreliable; a style such as "
        "momentum is in the name, not in kind",
        _strategies,
    ),
    "strategy_months": Table(
        ("strategy_id", "name", "month", "year", "return_pct"), "backtest by month, 2024-03; join several with compound, never sum",
        _strategy_months
    ),
    "falling_market": Table(
        (
            "strategy_id", "name", "index_name", "falling_month_pct", "other_month_pct", "falling_months",
            "falling_months_won", "worst_falling_month_pct", "index_falling_month_pct",
        ),
        "each strategy's average month when its own index fell; use it for any question about a "
        "falling market, and strategy_months with index_months only if it holds nothing",
        _falling_market,
    ),
    "books": Table(
        (
            "book", "name", "strategy_id", "mode", "status", "started", "capital", "value",
            "profit", "return_pct", "cash", "costs", "traded_through", "next_rebalance",
        ),
        "paper and live trading books now, rupees",
        _books,
    ),
    "book_days": Table(("book", "name", "day", "value"), "each book's value by day", _book_days),
    "holdings": Table(
        (
            "book", "name", "mode", "symbol", "quantity", "average_price", "last_price", "value",
            "profit", "profit_pct", "weight_pct",
        ),
        "what the books hold now",
        _holdings,
    ),
    "orders": Table(
        ("book", "name", "day", "symbol", "side", "quantity", "price", "cost"),
        "trades, side buy or sell",
        _orders,
    ),
    "index_days": Table(
        ("name", "day", "close", "change_pct", "pe", "pb", "dividend_yield"),
        "'Nifty 50', 'Nifty Bank' (never Bank Nifty), 'India VIX' and the sector indices",
        _index_days,
    ),
    "index_months": Table(
        ("name", "month", "year", "return_pct"), "the same by month", _index_months
    ),
    "stocks": Table(
        (
            "symbol", "company", "sector", "industry", "price", "day_change_pct", "price_day", "market_cap_cr",
            "pe", "roce", "roe", "dividend_yield", "turnover_cr",
        ),
        "NSE stocks at the close of price_day; sector is broad ('Financial Services'), industry is narrow "
        "('Banks')",
        _stocks,
    ),
    "stock_ideas": Table(
        ("list", "model", "place", "symbol", "rating", "as_of", "reasons"),
        "the Ideas page, list is 'long term' or 'swing'",
        _stock_ideas,
    ),
    "flows": Table(("day", "fii_net_bought_cr", "dii_net_bought_cr"), "net cash buying; below 0 is selling", _flows),
    "economy": Table(
        ("topic", "name", "unit", "period", "value"), "CPI, GDP, repo rate and so on", _economy
    ),
    "datasets": Table(
        ("name", "topic", "status", "last_day", "sessions_behind"),
        "status ok, behind, stale or missing",
        _datasets,
    ),
    "agents": Table(
        (
            "name", "state", "doing", "runs_today", "tasks", "asks_you", "paused",
            "model_requests_today", "cost_inr_today",
        ),
        "our desks",
        _agents,
    ),
    "holidays": Table(("day", "weekday", "name"), "NSE trading holidays", _holidays),
    "us_days": Table(("symbol", "sector", "day", "close", "change_pct"), "S&P 500 shares", market_tables.us_days),
    "world_prices": Table(("name", "kind", "price", "change_pct", "day", "taken"), "S&P 500, BITCOIN, GOLD, US 10Y; it moved on day", market_tables.world_prices),
    "crypto_days": Table(("symbol", "day", "close", "change_pct"), "BTCUSD", market_tables.crypto_days),
    "fx_days": Table(("pair", "day", "close", "change_pct"), "EURUSD", market_tables.fx_days),
    "mutual_funds": Table(("name", "nav", "day"), "direct plans", market_tables.mutual_funds, by_name=True),
    "nifty_fno": Table(("day", "expiry", "strike", "kind", "close", "volume", "open_interest"), "FUT, CE, PE", market_tables.nifty_fno, by_name=True),
    "index_futures_held": Table(("day", "who", "long_pct"), "FII, DII, Pro, Client", market_tables.index_futures_held, by_name=True),
    "delivery": Table(("symbol", "day", "delivered_pct"), "5 sessions", market_tables.delivery, by_name=True),
    "nse_reports": Table(("report", "day", "symbol", "who", "side", "value", "unit"), "the largest deals, insider trades, pledges, shorts, bans, IPOs", market_tables.nse_reports),
}  # fmt: skip
TABLES |= {
    name: Table(columns, about, build, by_name=True)
    for name, (columns, about, build) in more_tables.TABLES.items()
}


def described(whole: bool = False) -> str:
    """Every table and its columns, for the model's instructions. Unless `whole`, the
    `by_name` ones are names only: Groq takes 8,000 tokens a minute (ADR-288)."""
    listed = {n: t for n, t in TABLES.items() if whole or not t.by_name}
    lines = [f"{n}({', '.join(t.columns)}): {t.about}" for n, t in listed.items()]
    if rest := [n for n in TABLES if n not in listed]:
        lines.append(f"More (SELECT * LIMIT 2 shows columns): {', '.join(rest)}")
    return "\n".join(lines)


def about(whole: bool = False) -> str:
    """What a model is told of `figures`, sized to its room."""
    return f"""Any figure the platform holds, by one SQLite SELECT over these tables. Join, filter, group and rank as needed; let the SELECT do the arithmetic. Also: alike(name, 'words') is 0 to 1 and forgives spelling, use > 0.6 for any name; compound(return_pct) turns monthly returns into one; median, stdev, corr(a, b). Dates are text, 2024-03-31. At most {MAX_ROWS} rows come back.
{described(whole)}
Examples.
One year: SELECT name, compound(return_pct) r FROM strategy_months WHERE year = 2024 GROUP BY strategy_id ORDER BY r DESC LIMIT 3
One strategy: SELECT * FROM strategies WHERE alike(name, 'quality momentum') > 0.6
When Nifty rises: SELECT s.name, avg(s.return_pct) r, count(*) n FROM strategy_months s JOIN index_months i ON i.month = s.month AND i.name = 'Nifty 50' WHERE i.return_pct > 0 GROUP BY s.strategy_id HAVING n >= 12 ORDER BY r DESC LIMIT 3"""


ABOUT = about()


# --- one question ---------------------------------------------------------------------

_BUILT: dict[tuple[str, bool], tuple[float, Rows]] = {}
"""By table, and by whether live books were left out of it (`private.withheld`)."""


SLOW = ("stocks", "crypto_days", "fx_days", "option_chain", "fno_day", "announcements", "nifty50_members", "mcx_days")  # fmt: skip
"""Read from the bucket or the network: built when the server starts, and in the background."""

PATIENCE = 20.0
"""Longest one question waits for a `SLOW` table, in seconds. It is still built, for the next."""

RECENT_S = 600.0

_BUILDING: dict[str, Future[Rows]] = {}
_BUILDERS = ThreadPoolExecutor(4, thread_name_prefix="figures")


class StillReading(RuntimeError):
    """The table is being read for the first time. Ask again in a minute."""


def _slow_rows(name: str, held: tuple[float, Rows] | None) -> Rows:
    """A `SLOW` table, read apart: a question gets rows a few minutes old while newer ones are
    read, and never waits without end."""

    def build() -> Rows:
        try:
            rows = TABLES[name].build()
            _BUILT[name, False] = _BUILT[name, True] = (time.monotonic(), rows)
            return rows
        finally:
            _BUILDING.pop(name, None)

    going = _BUILDING.get(name)
    if going is None:
        going = _BUILDING[name] = _BUILDERS.submit(build)
    recent = held is not None and time.monotonic() - held[0] < RECENT_S
    try:
        return going.result(timeout=0.5 if recent else PATIENCE)
    except Exception as exc:
        if held:
            return held[1]
        if isinstance(exc, TimeoutError) and not going.done():
            raise StillReading(f"{name} is still being read") from None
        raise


def _rows(name: str) -> Rows:
    key = (name, private.hidden("live"))
    held = _BUILT.get(key)
    if held is not None and time.monotonic() - held[0] <= FRESH_S:
        return held[1]
    if name in SLOW:  # public market data: no live book to leave out
        return _slow_rows(name, held)
    _BUILT[key] = (time.monotonic(), TABLES[name].build())
    return _BUILT[key][1]


def in_year(year: int) -> tuple[list[tuple[str, float]], float | None]:
    """Each strategy tested in all 12 months of the year with what it made in percent, best
    first, and what Nifty 50 made."""
    names: dict[str, str] = {}
    made: dict[str, _Compound] = {}
    for one, name, _month, when, pct in _rows("strategy_months"):
        if when == year:
            names[str(one)] = str(name)
            made.setdefault(str(one), _Compound()).step(pct)
    whole = [(names[i], c.finalize() or 0.0) for i, c in made.items() if len(c.seen) == 12]
    nifty = _Compound()
    for name, _month, when, pct in _rows("index_months"):
        if name == "Nifty 50" and when == year:
            nifty.step(pct)
    return (
        sorted(whole, key=lambda r: r[1], reverse=True),
        nifty.finalize() if len(nifty.seen) == 12 else None,
    )


class _Median:
    def __init__(self) -> None:
        self.seen: list[float] = []

    def step(self, value: Any) -> None:
        if isinstance(value, int | float):
            self.seen.append(float(value))

    def finalize(self) -> float | None:
        return statistics.median(self.seen) if self.seen else None


class _Stdev(_Median):
    def finalize(self) -> float | None:
        return statistics.stdev(self.seen) if len(self.seen) > 1 else None


def _corr(values: Sequence[tuple[float, float]]) -> float | None:
    try:
        return statistics.correlation([a for a, _ in values], [b for _, b in values])
    except statistics.StatisticsError:
        return None


class _Compound(_Median):
    """Several periods' returns in percent as one, also in percent."""

    def finalize(self) -> float | None:
        return (
            round((math.prod(1 + r / 100 for r in self.seen) - 1) * 100, 2) if self.seen else None
        )


class _Corr:
    def __init__(self) -> None:
        self.seen: list[tuple[float, float]] = []

    def step(self, a: Any, b: Any) -> None:
        if isinstance(a, int | float) and isinstance(b, int | float):
            self.seen.append((float(a), float(b)))

    def finalize(self) -> float | None:
        return _corr(self.seen)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def alike(name: Any, asked: Any) -> float:
    """0 to 1: how much of what was asked is in the name, spelling mistakes allowed."""
    have, want = _words(str(name or "")), _words(str(asked or ""))
    if not have or not want:
        return 0.0
    best = [max(difflib.SequenceMatcher(None, w, h).ratio() for h in have) for w in want]
    return round(sum(b if b >= 0.75 else 0.0 for b in best) / len(want), 3)


_ALLOWED = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}


def _only_reads(action: int, _one: Any, two: Any, *_: Any) -> int:
    if action not in _ALLOWED or (action == sqlite3.SQLITE_FUNCTION and two == "load_extension"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _said(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return (
            f"{value:.0f}"
            if abs(value) >= 1e5
            else f"{value:.4g}"
            if abs(value) < 1
            else f"{value:.2f}"
        )
    return str(value)


def _named(sql: str) -> list[str]:
    words = set(re.findall(r"[a-z_0-9]+", sql.lower()))
    return [name for name in TABLES if name in words]


PARTS = re.compile(r"'(?:[^']|'')*'|\"[^\"]*\"|\border\s+by\b|\w+|\s+|.", re.IGNORECASE | re.DOTALL)
ENDS_ORDER = {"limit", "rows", "range", "groups"}


def nulls_last(sql: str) -> str:
    """Every ORDER BY with the missing values last. SQLite puts them first, so "the worst
    book" was one that had never traded."""
    out: list[str] = []
    # One entry an open bracket: where the ORDER BY term being read starts in `out`, or None.
    terms: list[int | None] = [None]

    def close() -> None:
        start = terms[-1]
        if start is not None:
            term = "".join(out[start:])
            if term.strip() and not re.search(r"\bnulls\b", term, re.IGNORECASE):
                out[start:] = [term.rstrip(), " NULLS LAST", " " if term[-1:].isspace() else ""]

    for part in PARTS.findall(sql):
        word = part.lower()
        if part == "(":
            out.append(part)
            terms.append(None)
            continue
        if part == ")" and len(terms) > 1:
            close()
            terms.pop()
        elif part == ",":
            close()
        elif word in ENDS_ORDER:
            close()
            terms[-1] = None
        out.append(part)
        if re.fullmatch(r"order\s+by", word) or (part == "," and terms[-1] is not None):
            terms[-1] = len(out)
    close()
    return "".join(out).rstrip()


ALIKE = re.compile(r"\balike\(\s*(?:\w+\.)?(\w+)\s*,\s*'((?:[^']|\'\')*)'\s*\)", re.IGNORECASE)
LIKE = re.compile(r"((?:\w+\.)?name)\s+like\s+'%?((?:[^'%_]|\'\')+)%?'", re.IGNORECASE)


MONTH_NUMBER = re.compile(r"((?:\b\w+\.)?\bmonth) *= *'?(\d{1,2})'?(?![\d-])", re.IGNORECASE)
"""`month = 12`, though the column holds 2026-12: a model lost two lookups to it."""


def _meant(words: str, values: Iterable[str]) -> set[str]:
    """The values meant by these words: the closest, and of those the one named just so.

    "Quality momentum" is also in the name of a blend that holds some of it, and "volatility
    adjusted momentum" is two thirds alike with "risk adjusted momentum". A model took either
    without a word (ADR-267). One word, such as momentum, may mean every value that has it."""
    scores = {v: alike(v, words) for v in values}
    top = max(scores.values(), default=0.0)
    if top <= 0:
        return set()
    best = {v for v, score in scores.items() if score == top}
    count = len(_words(words))
    just_so = {v for v in best if len(_words(v)) == count}
    return just_so if count > 1 and just_so else best


def _resolve(sql: str, names: list[str]) -> tuple[str, dict[str, set[str]]]:
    """The SELECT with each LIKE on several words of a name read as `alike`, and what each
    `alike` in it means."""

    def spoken(found: re.Match[str]) -> str:
        if len(_words(found[2])) < 2:
            return found[0]
        return f"alike({found[1]}, '{found[2]}') > 0.6"

    sql = LIKE.sub(spoken, sql)
    sql = MONTH_NUMBER.sub(lambda m: f"substr({m[1]}, 6, 2) = '{int(m[2]):02d}'", sql)
    meant: dict[str, set[str]] = {}
    for column, words in ALIKE.findall(sql):
        words = words.replace("''", "'")
        values = {
            str(row[TABLES[name].columns.index(column.lower())])
            for name in names
            if column.lower() in TABLES[name].columns
            for row in _rows(name)
        }
        meant[words] = _meant(words, values) | meant.get(words, set())
    return sql, meant


def _nothing(sql: str, names: list[str]) -> str:
    """No row matched: the values the text columns it filtered on really hold."""
    hints = []
    for name in names:
        table = TABLES[name]
        for i, column in enumerate(table.columns):
            if not re.search(rf"\b{column}\b\W{{0,3}}(?:=|like|in\b|glob)", sql, re.IGNORECASE):
                continue
            values = sorted({str(r[i]) for r in _rows(name) if isinstance(r[i], str)})
            if values and len(values) <= 40:
                hints.append(f"{name}.{column} holds: {', '.join(v[:40] for v in values)}")
            elif values:
                hints.append(
                    f"{name}.{column} has {len(values)} values; try alike({column}, '...') > 0.6"
                )
    return "No row matched.\n" + "\n".join(hints)


OVER_A_YEAR = re.compile(r"\btested_(?:from|to)\b\W{1,6}'?(20\d\d)", re.IGNORECASE)
"""Asked for the best of 2024, a model took the best of all years among those tested then."""


def _fair_in_words(sql: str) -> str:
    """The fair value of each company the query names, said as a person would."""
    named = set(re.findall(r"[A-Z0-9&-]+", sql.upper()))
    said = []
    for row in TABLES["fair_values"].build():
        symbol, day, price, fair, low, high, _, confidence = row[:8]
        if symbol in named and price and fair:
            side = "above" if float(price) > float(fair) else "below"
            spread = f", which could be {low:,.0f} to {high:,.0f}" if low and high else ""
            said.append(
                f" {symbol}: Rs {price:,.2f} on {day}, {side} our estimate of Rs {fair:,.0f}"
                f"{spread}; confidence {confidence}."
            )
    return "".join(said[:5])


def query(sql: str) -> str:
    """The rows a SELECT returns, as text, or what was wrong with it."""
    sql = sql.strip().rstrip(";").strip()
    if not re.match(r"(?:select|with)\b", sql, re.IGNORECASE):
        return "Send one SQLite SELECT."
    names = _named(sql)
    if not names:
        return f"Name a table: {', '.join(TABLES)}."
    try:
        sql, meant = _resolve(sql, names)
    except Exception:  # an unreadable table is said below, beside the ones that could be read
        meant = dict[str, set[str]]()
    base = sqlite3.connect(":memory:")
    try:
        empty = []
        for name in names:
            table = TABLES[name]
            base.execute(f"CREATE TABLE {name} ({', '.join(table.columns)})")
            try:
                rows = _rows(name)
            except StillReading:
                empty.append(f"{name} is still being read: say so, and to ask again in a minute")
                continue
            except Exception as exc:  # one missing file must not hide the other tables
                empty.append(f"{name} could not be read ({type(exc).__name__})")
                continue
            if not rows:
                empty.append(f"{name} holds nothing on this machine")
            marks = ", ".join("?" * len(table.columns))
            base.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
        base.create_function(
            "alike",
            2,
            lambda v, w: alike(v, w) if w not in meant or str(v) in meant[w] else 0.0,
            deterministic=True,
        )
        base.create_function(
            "sqrt", 1, lambda v: math.sqrt(v) if v is not None and v >= 0 else None
        )
        base.create_aggregate("median", 1, _Median)  # type: ignore[arg-type]
        base.create_aggregate("compound", 1, _Compound)  # type: ignore[arg-type]
        base.create_aggregate("stdev", 1, _Stdev)  # type: ignore[arg-type]
        base.create_aggregate("corr", 2, _Corr)  # type: ignore[arg-type]
        base.set_authorizer(_only_reads)
        until = time.monotonic() + MAX_SECONDS
        base.set_progress_handler(lambda: int(time.monotonic() > until), 10_000)
        try:
            cursor = base.execute(nulls_last(sql))
            found = cursor.fetchmany(COUNTED)
        except (sqlite3.Error, sqlite3.Warning) as exc:
            columns = "\n".join(f"{n}({', '.join(TABLES[n].columns)})" for n in names)
            return f"That SELECT failed: {exc}. The columns are:\n{columns}"
        heads = [d[0] for d in cursor.description or []]
    finally:
        base.close()
    notes = [f"Note: {e}." for e in empty]
    for words, those in meant.items():
        if len(those) > 1:
            shown = "; ".join(f"'{v[:80]}'" for v in sorted(those)[:5])
            notes.append(f"Note: '{words}' matched {len(those)}: {shown}. Say so, or name one.")
    if "fair_values" in names:
        notes.append(
            "Note: these are rough. Tell all of this: the price and its day, whether it is above or "
            "below our estimate (never a negative upside), the range from low to high, and the "
            "confidence. In past years it did not predict which shares rose." + _fair_in_words(sql)
        )
    if "strategy_months" not in names and (year := OVER_A_YEAR.search(sql)):
        notes.append(
            "Note: the strategies table is about the whole test, not one year. For one year ask: "
            f"SELECT name, compound(return_pct) r FROM strategy_months WHERE year = {year[1]} "
            "GROUP BY strategy_id ORDER BY r DESC LIMIT 3"
        )
    # A sum or an average over no rows is one empty row, which looked like an answer.
    if all(v is None for row in found for v in row):
        return "\n".join([_nothing(sql, names), *notes])
    lines = [" | ".join(heads)]
    for row in found[:MAX_ROWS]:
        line = " | ".join(_said(v) for v in row)
        if sum(map(len, lines)) + len(lines) + len(line) > MAX_CHARS:
            break
        lines.append(line)
    if len(lines) - 1 < len(found):
        # First, so that a model never counts a list that was cut.
        many = f"{COUNTED} or more" if len(found) == COUNTED else str(len(found))
        lines.insert(0, f"{many} rows in all. The first {len(lines) - 1}:")
    return "\n".join([*lines, *notes])
