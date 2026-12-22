"""Five event-day stock rules, 09:20 to 15:10, and leverage on what passes (research 242).

| Card | Event | Side |
|---|---|---|
| L1 H-0391 | first session anchor investors can sell a new listing | short |
| L2 H-0392 | session after a QIP launch is filed | short |
| L3 H-0393 | last session before a Nifty 50 / Next 50 change | buy additions, short deletions |
| L4 H-0394 | gapped with a rival's results, no news of its own | against the gap |
| L5 H-0395 | moved 1% in five minutes after a press release | against the move |

Reads exported files, not the store: `make event-day-rules DIR=folder`.
Sessions on or after each card's `holdout.starts` are refused by the loaders.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import gzip
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from eulerlab.intraday import india_papers as ip
from eulerlab.intraday.fill_price import bucket_half_spread, impact_bps
from eulerlab.intraday.screen_common import daily_stats, round_trip_cost
from eulerlab.research.library_reports import holdout_start
from eulerlab.strategies.studies import earnings_reaction as reaction
from eulerlab.strategies.studies.news import IST, parse_time
from eulerlab.strategies.studies.onex import ADMIN, had_news

RUPEES = 100_000.0
MAX_A_DAY = 10
MIN_PRICE = 20.0
MIN_PRICE_PRESS = 100.0
NEAR = 10
"""Control sessions: the same stock within this many sessions of its event."""
UNLOCK_DAYS = 30
QIP_QUIET_DAYS = 90
REACTOR_GAP = 0.05
PEER_GAP = 0.015
FIRST = {
    "H-0391": date(2018, 11, 1),
    "H-0392": date(2021, 7, 1),
    "H-0393": date(2018, 11, 1),
    "H-0394": date(2021, 7, 1),
    "H-0395": date(2018, 11, 1),
}
PLACEMENT = re.compile(r"\bqip\b|qualified\s+institution", re.IGNORECASE)
LAUNCH = re.compile(
    r"floor\s+price|opening\s+of\s+the\s+issue|issue\s+(?:has\s+)?open", re.IGNORECASE
)

Bar = tuple[float, float, float, float, float]
"""open, high, low, close, volume"""
Sessions = dict[str, dict[date, dict[int, Bar]]]
"""symbol, session, minutes after 09:15 -> bar."""


@dataclass(frozen=True)
class Event:
    symbol: str
    day: date
    side: int


@dataclass(frozen=True)
class Fill:
    symbol: str
    day: date
    side: int
    entry: float
    exit: float
    gross: float
    cost: float
    nifty: float
    """The Nifty's move over the same minutes, in the trade's direction."""

    @property
    def net(self) -> float:
        return self.gross - self.cost


@dataclass(frozen=True)
class Daily:
    close: float
    prev_close: float
    value: float
    series: str


def rows(path: Path) -> Iterator[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def load_sessions(path: Path, before: date) -> Sessions:
    out: Sessions = defaultdict(lambda: defaultdict(dict))
    for r in rows(path):
        day = date.fromisoformat(r["day"])
        if day >= before:
            continue
        minute = (int(r["time"][:2]) - 9) * 60 + int(r["time"][3:5]) - 15
        if 0 <= minute < ip.MINUTES:
            volume = float(r.get("volume") or 0)  # the index file has no volume
            out[r.get("symbol") or "NIFTY 50"][day][minute] = (
                float(r["open"] or 0),
                float(r["high"] or 0),
                float(r["low"] or 0),
                float(r["close"] or 0),
                volume,
            )
    return out


def load_daily(path: Path, before: date) -> dict[str, dict[date, Daily]]:
    out: dict[str, dict[date, Daily]] = defaultdict(dict)
    for r in rows(path):
        day = date.fromisoformat(r["day"])
        if day < before:
            bar = Daily(float(r["close"]), float(r["prev_close"]), float(r["value"]), r["series"])
            held = out[r["symbol"]].get(day)
            if held is None or r["series"] == "EQ":
                out[r["symbol"]][day] = bar
    return out


def first_open(session: Mapping[int, Bar], minute: int) -> float | None:
    """The first traded open within five minutes of `minute`."""
    return next((session[m][0] for m in range(minute, minute + 6) if m in session), None)


class Market:
    """Prices, liquidity and the Nifty for one card's window."""

    def __init__(
        self, bars: Sessions, daily: Mapping[str, Mapping[date, Daily]], nifty: Sessions
    ) -> None:
        self.bars, self.daily = bars, daily
        self.nifty = nifty.get("NIFTY 50", {})
        self.days = sorted({d for by_day in daily.values() for d in by_day})
        self._own = {s: sorted(v) for s, v in daily.items()}

    def session_from(self, day: date) -> date | None:
        i = bisect.bisect_left(self.days, day)
        return self.days[i] if i < len(self.days) else None

    def previous(self, day: date) -> date | None:
        i = bisect.bisect_left(self.days, day)
        return self.days[i - 1] if i else None

    def slippage(self, symbol: str, day: date, order: float = RUPEES) -> float | None:
        """Bps a side from the sessions before `day`; None with under three of them."""
        own = self._own.get(symbol, [])
        window = own[max(0, bisect.bisect_left(own, day) - 20) : bisect.bisect_left(own, day)]
        if len(window) < 3:
            return None
        found = [self.daily[symbol][d] for d in window]
        mean = statistics.fmean(b.value for b in found)
        vol = statistics.stdev(b.close / b.prev_close - 1 for b in found if b.prev_close > 0)
        return max(2.0, bucket_half_spread(mean) + impact_bps(order, mean, vol))

    def fill(
        self, e: Event, start: int = 5, end: int = 355, floor: float = MIN_PRICE
    ) -> Fill | None:
        """`floor` is on the exchange's raw previous close: old minute bars are split-scaled."""
        session = self.bars.get(e.symbol, {}).get(e.day, {})
        bar = self.daily.get(e.symbol, {}).get(e.day)
        index = self.nifty.get(e.day, {})
        entry, leave = first_open(session, start), first_open(session, end)
        n0, n1 = first_open(index, start), first_open(index, end)
        slip = self.slippage(e.symbol, e.day)
        if entry is None or leave is None or n0 is None or n1 is None or slip is None:
            return None
        if bar is None or bar.series != "EQ" or bar.prev_close < floor:
            return None
        quantity = max(1, int(RUPEES / entry))
        cost = round_trip_cost(entry, leave, quantity, e.day, e.side, slippage_bps=slip)
        return Fill(
            e.symbol,
            e.day,
            e.side,
            entry,
            leave,
            e.side * (leave / entry - 1),
            cost / (entry * quantity),
            e.side * (n1 / n0 - 1),
        )

    def near(self, e: Event) -> list[Event]:
        """The control: the same side on the stock's other sessions around the event."""
        i = bisect.bisect_left(self.days, e.day)
        around = self.days[max(0, i - NEAR) : i + NEAR + 1]
        return [Event(e.symbol, d, e.side) for d in around if d != e.day]


# --- events ------------------------------------------------------------------


def unlock_events(ipos: Iterable[Mapping[str, str]], market: Market) -> list[tuple[Event, bool]]:
    """(event, whether the allotment date was found rather than estimated).

    # ASSUMPTION: A-196. Anchor shares can first be sold on the first session on
    # or after allotment + 30 days; allotment is two sessions before listing
    # where no record gives it.
    """
    out = []
    for r in ipos:
        if r.get("anchor_book", "").lower() == "no":
            continue
        found = bool(r.get("allotment_date"))
        if found:
            allotted = date.fromisoformat(r["allotment_date"])
        else:
            i = bisect.bisect_left(market.days, date.fromisoformat(r["listing_date"]))
            if i < 2:
                continue
            allotted = market.days[i - 2]
        day = market.session_from(allotted + timedelta(days=UNLOCK_DAYS))
        if day is not None:
            out.append((Event(r["symbol"], day, -1), found))
    return out


def next_open(when: datetime, market: Market) -> date | None:
    """The session that follows an out-of-hours filing; None for one made in hours."""
    if when.time() < time(9, 15):
        return market.session_from(when.date())
    day = market.session_from(when.date())
    if day == when.date() and when.time() < time(15, 30):
        return None
    return market.session_from(when.date() + timedelta(days=1))


def launch_events(filings: Iterable[Mapping[str, str]], market: Market) -> list[Event]:
    timed = sorted(
        (when, r["symbol"])
        for r in filings
        for text in [f"{r.get('desc', '')} {r.get('attchmntText', '')} {r.get('pdf_text', '')}"]
        if PLACEMENT.search(text) and LAUNCH.search(text)
        for when in [parse_time(r)]
        if when is not None
    )
    last: dict[str, datetime] = {}
    out = []
    for when, symbol in timed:
        if symbol in last and when - last[symbol] < timedelta(days=QIP_QUIET_DAYS):
            continue
        last[symbol] = when
        day = next_open(when, market)
        if day is not None:
            out.append(Event(symbol, day, -1))
    return out


def index_events(changes: Iterable[Mapping[str, str]], market: Market) -> list[Event]:
    by_key: dict[tuple[str, date], dict[str, int]] = defaultdict(dict)
    for r in changes:
        effective = date.fromisoformat(r["effective_date"])
        day = market.previous(effective)
        told = r.get("announced_date")
        if day is None or not told:
            continue
        i = bisect.bisect_right(market.days, date.fromisoformat(told))
        if bisect.bisect_left(market.days, effective) - i < 3:
            continue
        side = 1 if r["action"].lower().startswith("add") else -1
        by_key[(r["symbol"], day)][
            "50" if r["index"].strip().endswith(" 50") and "ext" not in r["index"] else "next"
        ] = side
    return [Event(s, d, v.get("50", v.get("next", 0))) for (s, d), v in sorted(by_key.items())]


def gap(symbol: str, day: date, market: Market) -> float | None:
    """09:19 close over the previous official close, on the minute bars' price basis.

    Old minute bars are scaled for later splits and the daily file is not, so
    the previous close is scaled by the median 15:10-to-close ratio of the five
    sessions before; a ratio that moves by over 3% inside them drops the day.
    """
    session = market.bars.get(symbol, {}).get(day, {})
    i = bisect.bisect_left(market.days, day)
    before = market.days[max(0, i - 5) : i]
    if 4 not in session or not before or before[-1] not in market.daily.get(symbol, {}):
        return None
    ratios = []
    for d in before:
        late = first_open(market.bars[symbol].get(d, {}), 355)
        bar = market.daily[symbol].get(d)
        if late is not None and bar is not None and bar.close > 0:
            ratios.append(late / bar.close)
    if len(ratios) < 3 or max(ratios) / min(ratios) > 1.03:
        return None
    base = statistics.median(ratios) * market.daily[symbol][before[-1]].close
    return session[4][3] / base - 1


def spillover_events(
    market: Market,
    industry: Mapping[str, str],
    results: Mapping[str, Sequence[datetime]],
    news: Mapping[str, Sequence[datetime]],
    nifty_close: Mapping[date, float],
    first: date,
) -> tuple[list[Event], list[Event]]:
    """(peers to fade, control: the same gaps where no rival reported)."""
    chosen: list[Event] = []
    control: list[Event] = []
    for before, day in zip(market.days, market.days[1:], strict=False):
        index = market.nifty.get(day, {})
        if day < first or 4 not in index or before not in nifty_close:
            continue
        nifty_gap = index[4][3] / nifty_close[before] - 1
        start = datetime.combine(before, time(15, 30), tzinfo=IST)
        end = datetime.combine(day, time(9, 15), tzinfo=IST)
        gaps = {
            s: g - nifty_gap
            for s in market.bars
            if s in industry
            for g in [gap(s, day, market)]
            if g is not None
        }
        reactors = {
            s
            for s, g in gaps.items()
            if abs(g) >= REACTOR_GAP and had_news(results.get(s, ()), start, end)
        }
        signs: dict[str, set[int]] = defaultdict(set)
        for s in reactors:
            signs[industry[s]].add(1 if gaps[s] > 0 else -1)
        found: list[tuple[float, str, bool]] = []
        for s, g in gaps.items():
            if abs(g) < PEER_GAP or s in reactors:
                continue
            if had_news(news.get(s, ()), start, end) or had_news(results.get(s, ()), start, end):
                continue
            rivals = signs.get(industry[s])
            if not rivals:
                found.append((abs(g), s, False))
            elif rivals == {1 if g > 0 else -1}:
                found.append((abs(g), s, True))
        found.sort(key=lambda x: (-x[0], x[1]))
        for want, into in ((True, chosen), (False, control)):
            names = [s for _, s, rival in found if rival is want][:MAX_A_DAY]
            into += [Event(s, day, -1 if gaps[s] > 0 else 1) for s in names]
    return chosen, control


def press_fills(
    market: Market, filings: Mapping[str, Sequence[datetime]], first: date
) -> tuple[list[Fill], list[Fill]]:
    """(fades of post-release moves, the same fade at that minute on days with no release)."""
    picked: list[tuple[int, Fill]] = []
    control: list[Fill] = []
    for symbol, times in sorted(filings.items()):
        by_day = market.bars.get(symbol, {})
        full = ip.days_from_rows({d.isoformat(): b for d, b in by_day.items()})
        days = {d.day: d for d in full}
        released = {t.date() for t in times}
        done: set[date] = set()
        for when in sorted(times):
            minute = (when.hour - 9) * 60 + when.minute - 15
            session = days.get(when.date())
            if not reaction.FIRST <= minute <= reaction.LAST or session is None:
                continue
            if when.date() < first or when.date() in done:
                continue
            made = _fade(market, symbol, session, minute)
            if made is None:
                continue
            done.add(when.date())
            picked.append((minute, made))
            for other in full:
                if other.day not in released:
                    same = _fade(market, symbol, other, minute)
                    if same is not None:
                        control.append(same)
    by_date: dict[date, list[tuple[int, str, Fill]]] = defaultdict(list)
    for minute, made in picked:
        by_date[made.day].append((minute, made.symbol, made))
    kept = [
        f for d in sorted(by_date) for *_, f in sorted(by_date[d], key=lambda x: x[:2])[:MAX_A_DAY]
    ]
    return kept, control


def _fade(market: Market, symbol: str, session: ip.Day, minute: int) -> Fill | None:
    mark = reaction.mark(session, minute)
    if mark is None:
        return None
    side = -1 if mark.reaction > 0 else 1
    return market.fill(Event(symbol, session.day, side), mark.entry_minute, 355, MIN_PRICE_PRESS)


# --- the bar -----------------------------------------------------------------


def bps(values: Sequence[float]) -> float:
    return round(statistics.fmean(values) * 1e4, 1) if values else 0.0


def by_day_t(fills: Sequence[Fill], value: Callable[[Fill], float]) -> float:
    found: dict[date, list[float]] = defaultdict(list)
    for f in fills:
        found[f.day].append(value(f))
    means = [statistics.fmean(v) for v in found.values()]
    if len(means) < 3 or statistics.stdev(means) == 0:
        return 0.0
    return round(statistics.fmean(means) / statistics.stdev(means) * math.sqrt(len(means)), 2)


def verdict(
    fills: Sequence[Fill], control: Sequence[Fill], first: date, before: date
) -> dict[str, Any]:
    """Every pre-registered condition, shown whether it passes or not."""
    if not fills:
        return {"trades": 0, "pass": False}
    middle = first + (before - first) / 2
    net = [f.net for f in fills]
    halves = [
        bps([f.net for f in fills if f.day < middle]),
        bps([f.net for f in fills if f.day >= middle]),
    ]
    checks = {
        "net_positive": bps(net) > 0,
        "both_halves": min(halves) > 0,
        "net_positive_2x_costs": bps([f.net - f.cost for f in fills]) > 0,
        "beats_nifty": bps([f.net - f.nifty for f in fills]) > 0,
        "t_of_days_2": by_day_t(fills, lambda f: f.net) >= 2,
        "gross_above_control": bps([f.gross for f in fills]) > bps([f.gross for f in control]),
    }
    years: dict[int, list[float]] = defaultdict(list)
    for f in fills:
        years[f.day.year].append(f.net)
    longs = [f.gross for f in fills if f.side > 0]
    shorts = [f.gross for f in fills if f.side < 0]
    return {
        "trades": len(fills),
        "days": len({f.day for f in fills}),
        "stocks": len({f.symbol for f in fills}),
        "win_rate": round(sum(v > 0 for v in net) / len(net), 3),
        "gross_bps": bps([f.gross for f in fills]),
        "cost_bps": bps([f.cost for f in fills]),
        "net_bps": bps(net),
        "median_net_bps": round(statistics.median(net) * 1e4, 1),
        "net_2x_bps": bps([f.net - f.cost for f in fills]),
        "net_less_nifty_bps": bps([f.net - f.nifty for f in fills]),
        "halves_net_bps": halves,
        "gross_t": by_day_t(fills, lambda f: f.gross),
        "net_t": by_day_t(fills, lambda f: f.net),
        "control_gross_bps": bps([f.gross for f in control]),
        "control_trades": len(control),
        "worst_net_bps": round(min(net) * 1e4, 1),
        "best_five_removed_net_bps": bps(sorted(net)[:-5]),
        "long_short_gross_bps": [bps(longs), bps(shorts)],
        "by_year": {y: [len(v), bps(v)] for y, v in sorted(years.items())},
        "checks": checks,
        "pass": all(checks.values()),
    }


# --- leverage ----------------------------------------------------------------


@dataclass(frozen=True)
class Position:
    """A trade with the prices it passed through, for the leverage run."""

    symbol: str
    day: date
    side: int
    entry: float
    exit: float
    slippage_bps: float
    path: tuple[float, ...]


MARGIN = 0.10
CLOSE_OUT = 0.80
"""# ASSUMPTION: A-197. The broker closes a position once its loss reaches 80% of its margin."""


def leverage_run(
    trades: Sequence[Position], leverage: float, balance: float, sessions: Sequence[date]
) -> dict[str, Any]:
    """Compounded growth with 10% of the balance as margin a trade, ten open at most."""
    by_day: dict[date, list[Position]] = defaultdict(list)
    for t in trades:
        by_day[t.day].append(t)
    start = balance
    daily: list[float] = []
    closed = skipped = 0
    for day in sessions:
        change = 0.0
        for t in by_day.get(day, ())[:MAX_A_DAY]:
            quantity = int(balance * MARGIN * leverage / t.entry)
            if quantity < 1:
                skipped += 1
                continue
            leave = t.exit
            for price in t.path:
                if -t.side * (price / t.entry - 1) * leverage >= CLOSE_OUT:
                    leave = price
                    closed += 1
                    break
            change += t.side * (leave - t.entry) * quantity
            change -= round_trip_cost(
                t.entry, leave, quantity, day, t.side, slippage_bps=t.slippage_bps
            )
        daily.append(max(-1.0, change / balance) if balance > 0 else 0.0)
        balance = max(0.0, balance + change)
    stats = daily_stats(daily)
    years = len(sessions) / 252
    return {
        "leverage": leverage,
        "start": start,
        "end": round(balance),
        "yearly_growth": round((balance / start) ** (1 / years) - 1, 4) if years else None,
        "sharpe": stats["sharpe"],
        "max_drawdown": stats["max_drawdown"],
        "worst_day": round(min(daily), 4) if daily else None,
        "closed_out": closed,
        "too_small_to_buy": skipped,
    }


def leverage_table(trades: Sequence[Position], sessions: Sequence[date]) -> list[dict[str, Any]]:
    return [
        leverage_run(trades, lev, balance, sessions)
        for balance in (100_000.0, 1_000_000.0)
        for lev in (1.0, 2.0, 3.0, 4.0)
    ]


def known_books(path: Path) -> dict[str, list[Position]]:
    """The paper-rated rules' own trades, at their research slippage of 2 bps a side."""
    out: dict[str, list[Position]] = defaultdict(list)
    for r in rows(path):
        out[r["card"]].append(
            Position(
                r["symbol"],
                date.fromisoformat(r["day"]),
                int(r["direction"]),
                float(r["entry"]),
                float(r["exit"]),
                2.0,
                tuple(float(x) for x in r["closes_5m"].split(";") if x),
            )
        )
    return out


# --- run ---------------------------------------------------------------------


def read_time(row: Mapping[str, str]) -> datetime | None:
    """`parse_time`, plus the export's own columns: `time` and ISO `knowledge_time`."""
    when = parse_time(row)
    text = row.get("knowledge_time") or row.get("time")
    if when is None and text:
        when = datetime.fromisoformat(text)
        when = when.replace(tzinfo=IST) if when.tzinfo is None else when.astimezone(IST)
    return when


def times(path: Path, *, keep: Callable[[str], bool]) -> dict[str, list[datetime]]:
    out: dict[str, list[datetime]] = defaultdict(list)
    for r in rows(path):
        when = read_time(r)
        if when is not None and keep(r.get("desc", "").strip()):
            out[r["symbol"]].append(when)
    return {s: sorted(v) for s, v in out.items()}


def judged(events: Sequence[Event], market: Market, card: str) -> tuple[dict[str, Any], list[Fill]]:
    cut = holdout_start(card)
    mine = [e for e in events if FIRST[card] <= e.day < cut]
    count: Counter[date] = Counter()
    fills = []
    for e in sorted(mine, key=lambda e: (e.day, e.symbol)):
        made = market.fill(e) if count[e.day] < MAX_A_DAY else None
        if made is not None:
            count[e.day] += 1
            fills.append(made)
    taken = {(e.symbol, e.day) for e in mine}
    near = [
        c
        for f in fills
        for c in market.near(Event(f.symbol, f.day, f.side))
        if (c.symbol, c.day) not in taken
    ]
    control = [f for f in map(market.fill, near) if f is not None]
    result = verdict(fills, control, FIRST[card], cut)
    return {"events": len(mine), **result}, fills


def positions(fills: Sequence[Fill], market: Market) -> list[Position]:
    return [
        Position(
            f.symbol,
            f.day,
            f.side,
            f.entry,
            f.exit,
            market.slippage(f.symbol, f.day) or 2.0,
            tuple(b[3] for m, b in sorted(market.bars[f.symbol][f.day].items()) if 5 <= m < 355),
        )
        for f in fills
    ]


def write_trades(path: Path, card: str, fills: Sequence[Fill]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        for f in fills:
            handle.write(
                f"{card},{f.symbol},{f.day},{f.side},{f.entry},{f.exit},"
                f"{f.gross:.6f},{f.cost:.6f},{f.nifty:.6f}\n"
            )


def run(folder: Path, trades_csv: Path) -> dict[str, Any]:
    trades_csv.write_text("card,symbol,day,side,entry,exit,gross,cost,nifty\n", encoding="utf-8")
    last = date(2024, 12, 1)
    daily = load_daily(folder / "daily.csv.gz", last)
    nifty = load_sessions(folder / "nifty_minutes.csv.gz", last)
    report: dict[str, Any] = {}
    passed: dict[str, tuple[list[Fill], Market]] = {}

    market = Market(load_sessions(folder / "event_minutes.csv.gz", last), daily, nifty)
    unlocks = unlock_events(rows(folder / "ipo_events.csv"), market)
    known = {e for e, found in unlocks if found}
    simple: dict[str, list[Event]] = {
        "H-0391": [e for e, _ in unlocks],
        "H-0392": launch_events(rows(folder / "qip_pdf_text.csv.gz"), market),
        "H-0393": index_events(rows(folder / "index_changes.csv"), market),
    }
    for card, events in simple.items():
        report[card], fills = judged(events, market, card)
        write_trades(trades_csv, card, fills)
        if card == "H-0391":
            split = {(e.symbol, e.day) for e in known}
            for name, want in (("found", True), ("estimated", False)):
                part = [f.net for f in fills if ((f.symbol, f.day) in split) is want]
                report[card][f"allotment_{name}"] = [len(part), bps(part)]
        if report[card]["pass"]:
            passed[card] = (fills, market)

    peers = Market(load_sessions(folder / "stock_minutes_0920.csv.gz", last), daily, nifty)
    closes = {
        date.fromisoformat(r["day"]): float(r["close"]) for r in rows(folder / "nifty_daily.csv")
    }
    industry = {r["symbol"]: r["industry"] for r in rows(folder / "industry.csv") if r["industry"]}
    chosen, other = spillover_events(
        peers,
        industry,
        times(folder / "results_times.csv.gz", keep=lambda _d: True),
        times(folder / "news_times.csv.gz", keep=lambda d: d not in ADMIN),
        closes,
        FIRST["H-0394"],
    )
    fills = [f for f in map(peers.fill, chosen) if f is not None]
    control = [f for f in map(peers.fill, other) if f is not None]
    report["H-0394"] = {
        "events": len(chosen),
        **verdict(fills, control, FIRST["H-0394"], holdout_start("H-0394")),
    }
    big = [f for f in fills if abs(gap(f.symbol, f.day, peers) or 0.0) >= 0.03]
    report["H-0394"]["also_a_3pct_no_news_gap"] = [len(big), bps([f.net for f in big])]
    write_trades(trades_csv, "H-0394", fills)
    if report["H-0394"]["pass"]:
        passed["H-0394"] = (fills, peers)

    if (folder / "press_minutes.csv.gz").exists():
        cut = holdout_start("H-0395")
        press = Market(load_sessions(folder / "press_minutes.csv.gz", cut), daily, nifty)
        filings = times(folder / "old_press_releases.csv.gz", keep=lambda _d: True)
        fills, control = press_fills(press, filings, FIRST["H-0395"])
        write_trades(trades_csv, "H-0395", fills)
        report["H-0395"] = verdict(fills, control, FIRST["H-0395"], cut)
        if report["H-0395"]["pass"]:
            passed["H-0395"] = (fills, press)

    report["leverage_on_passes"] = {
        card: leverage_table(
            positions(f, m), [d for d in m.days if FIRST[card] <= d < holdout_start(card)]
        )
        for card, (f, m) in passed.items()
    }
    trades = folder / "leverage_trades.csv.gz"
    if trades.exists():
        report["leverage_on_known_books"] = {}
        for card, book in sorted(known_books(trades).items()):
            a, b = min(t.day for t in book), max(t.day for t in book)
            sessions = [d for d in market.days if a <= d <= b]
            report["leverage_on_known_books"][card] = leverage_table(book, sessions)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of exported files")
    parser.add_argument("--out", type=Path, default=Path("logs/event-day-rules"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(run(args.dir, args.out / "trades.csv"), indent=2)
    (args.out / "results.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
