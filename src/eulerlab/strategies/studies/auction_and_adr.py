"""Two Indian stock rules on events new to this project (research 238, H-0375 and H-0378).

| Card | Rule | Hold |
|---|---|---|
| N1 H-0375 | The closing auction prints 1%+ below its reference: buy there | to 09:20 next session |
| N4 H-0378 | 09:20 price is 0.5%+ from the price the ADR implies: trade toward it | to 10:15 |

Reads the exported files, not the store: `make auction-adr DIR=folder`.
N1 stops at 2026-12-04 and N4 at 2024-11-30; later sessions are each card's
holdout and are refused by the loader.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import itertools
import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from eulerlab.costs.router import dp_charges
from eulerlab.costs.schedule import Side
from eulerlab.intraday.screen_common import daily_stats, round_trip_cost
from eulerlab.research.library_reports import holdout_start
from eulerlab.strategies.studies.other_data import delivery_fee

SEED = 238
SLIPPAGE_BPS = 2.0
AUCTION_FIRST, AUCTION_LAST = date(2026, 8, 3), date(2026, 12, 4)
SPECIAL_SESSION = date(2026, 11, 8)
"""Diwali Muhurat trading, a Sunday hour with its own clock (research 183)."""
NEW_HOURS = date(2026, 12, 7)
DIP = 0.01
AUCTION_RUPEES = 100_000.0
ADR_FIRST = date(2021, 10, 1)
ADR_OF = {"INFY": "INFY", "WIPRO": "WIT", "HDFCBANK": "HDB", "ICICIBANK": "IBN", "DRREDDY": "RDY"}
ADR_GAP = 0.005
ADR_DAYS = 20
ADR_RUPEES = 500_000.0

Minutes = dict[str, dict[date, dict[str, tuple[float, float, float, float, float]]]]
"""symbol, session, "HH:MM" -> open, high, low, close, volume."""


@dataclass(frozen=True)
class Trade:
    symbol: str
    day: date
    side: int
    entry: float
    exit: float
    gross: float
    net: float
    net_2x: float


def _rows(path: Path) -> Iterator[dict[str, str]]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def load_minutes(path: Path, last: date) -> Minutes:
    out: Minutes = defaultdict(lambda: defaultdict(dict))
    for r in _rows(path):
        day = date.fromisoformat(r["day"])
        if day <= last:
            bar = tuple(float(r[k]) for k in ("open", "high", "low", "close", "volume"))
            out[r["symbol"]][day][r["time"][:5]] = bar  # type: ignore[assignment]
    return out


def load_closes(path: Path, last: date, column: str = "close") -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = defaultdict(dict)
    for r in _rows(path):
        day = date.fromisoformat(r["day"])
        if day <= last:
            out[r["symbol"]][day] = float(r[column])
    return out


# --- N1: the closing auction -------------------------------------------------


def reference(session: Mapping[str, tuple[float, float, float, float, float]], day: date) -> float:
    """The auction's reference: volume-weighted typical price of the last 15 minutes before it.

    # ASSUMPTION: A-189. Rebuilt from minute bars; the 15:00-15:14 window
    # before 7 December 2026 is inferred, not read in a circular.
    """
    hour = "15:15" if day >= NEW_HOURS else "15:00"
    until = "15:30" if day >= NEW_HOURS else "15:15"
    value = volume = 0.0
    for at, (_o, h, low, c, v) in session.items():
        if hour <= at < until:
            value += (h + low + c) / 3 * v
            volume += v
    return value / volume if volume > 0 else math.nan


@dataclass(frozen=True)
class Night:
    """One stock from the auction to 09:20 the next session."""

    symbol: str
    day: date
    next_day: date
    away: float
    """Auction close against the reference: -0.01 is 1% below."""
    close: float
    morning: float

    @property
    def move(self) -> float:
        return self.morning / self.close - 1.0


def nights(
    minutes: Minutes,
    closes: Mapping[str, Mapping[date, float]],
    ex: set[tuple[str, date]],
    listed: Callable[[str, date], bool] = lambda _s, _d: True,
) -> list[Night]:
    """Every stock-night with a reference, an official close and a 09:20 price, ex-dates dropped.

    Sessions come from the exchange's daily files, so a day whose minute bars
    are missing drops its nights instead of stretching one across it.
    """
    sessions = sorted({d for by_day in closes.values() for d in by_day})
    following = dict(itertools.pairwise(sessions))
    out: list[Night] = []
    for symbol, by_day in sorted(minutes.items()):
        for day, session in sorted(by_day.items()):
            nxt = following.get(day)
            close = closes.get(symbol, {}).get(day)
            if day < AUCTION_FIRST or nxt is None or close is None or (symbol, nxt) in ex:
                continue
            if day == SPECIAL_SESSION or not listed(symbol, day):
                continue
            morning = by_day.get(nxt, {}).get("09:20")
            ref = reference(session, day)
            if morning is not None and math.isfinite(ref):
                out.append(Night(symbol, day, nxt, close / ref - 1.0, close, morning[0]))
    return out


def auction_trade(n: Night) -> Trade:
    quantity = max(1, int(AUCTION_RUPEES / n.close))
    with dp_charges():
        fees = delivery_fee(n.close, quantity, Side.BUY, n.day)
        fees += delivery_fee(n.morning, quantity, Side.SELL, n.next_day)
    cost = fees / (n.close * quantity) + SLIPPAGE_BPS / 1e4 * n.morning / n.close
    return Trade(n.symbol, n.day, 1, n.close, n.morning, n.move, n.move - cost, n.move - 2 * cost)


# --- N4: the ADR gap ---------------------------------------------------------


def implied_prices(nse: Mapping[date, float], adr: Mapping[date, float]) -> dict[date, float]:
    """For each NSE date, the next session's price implied by that evening's ADR close.

    The mean ratio uses the 20 shared dates before this one, so it knows
    nothing of tonight; the rupee and the usual premium sit inside it.
    """
    shared = sorted(set(nse) & set(adr))
    ratio = [adr[d] / nse[d] for d in shared]
    return {
        d: adr[d] / statistics.fmean(ratio[i - ADR_DAYS : i])
        for i, d in enumerate(shared)
        if i >= ADR_DAYS
    }


@dataclass(frozen=True)
class Morning:
    symbol: str
    day: date
    gap: float
    entry: float
    exit: float


def mornings(
    symbol: str,
    by_day: Mapping[date, Mapping[str, tuple[float, float, float, float, float]]],
    nse: Mapping[date, float],
    adr: Mapping[date, float],
) -> list[Morning]:
    implied = implied_prices(nse, adr)
    days = sorted(nse)
    out: list[Morning] = []
    for before, day in itertools.pairwise(days):
        session = by_day.get(day, {})
        if day < ADR_FIRST or before not in implied:
            continue
        if any(at not in session for at in ("09:19", "09:20", "10:15")):
            continue
        gap = implied[before] / session["09:19"][3] - 1.0
        out.append(Morning(symbol, day, gap, session["09:20"][0], session["10:15"][0]))
    return out


def adr_trade(m: Morning, side: int) -> Trade:
    quantity = max(1, int(ADR_RUPEES / m.entry))
    gross = side * (m.exit / m.entry - 1.0)
    cost = round_trip_cost(m.entry, m.exit, quantity, m.day, side, slippage_bps=SLIPPAGE_BPS)
    cost /= m.entry * quantity
    return Trade(m.symbol, m.day, side, m.entry, m.exit, gross, gross - cost, gross - 2 * cost)


# --- summary -----------------------------------------------------------------


def _daily(trades: Sequence[Trade], values: Sequence[float]) -> list[float]:
    by_day: dict[date, list[float]] = defaultdict(list)
    for t, v in zip(trades, values, strict=True):
        by_day[t.day].append(v)
    return [statistics.fmean(v) for _d, v in sorted(by_day.items())]


def _t(values: Sequence[float]) -> float:
    if len(values) < 3 or statistics.stdev(values) == 0:
        return 0.0
    return statistics.fmean(values) / statistics.stdev(values) * math.sqrt(len(values))


def _bps(values: Sequence[float]) -> float:
    return round(statistics.fmean(values) * 1e4, 1) if values else 0.0


def judge(
    trades: Sequence[Trade], control_bps: float, first: date, last: date
) -> dict[str, object]:
    """The card's pre-registered bar. Raw move against cost first, every condition shown."""
    if not trades:
        return {"trades": 0, "pass": False}
    mid = first + (last - first) / 2
    net = [t.net for t in trades]
    gross_bps = _bps([t.gross for t in trades])
    cost_bps = _bps([t.gross - t.net for t in trades])
    halves = [
        _bps([t.net for t in trades if t.day < mid]),
        _bps([t.net for t in trades if t.day >= mid]),
    ]
    daily = _daily(trades, net)
    checks = {
        "raw_move_beats_cost": gross_bps > cost_bps,
        "net_positive": _bps(net) > 0,
        "both_halves": min(halves) > 0,
        "net_positive_2x": _bps([t.net_2x for t in trades]) > 0,
        "t_of_days_2": _t(daily) >= 2,
        "beats_control": gross_bps > control_bps,
    }
    return {
        "trades": len(trades),
        "days": len(daily),
        "win_rate": round(sum(n > 0 for n in net) / len(net), 3),
        "gross_bps": gross_bps,
        "cost_bps": cost_bps,
        "net_bps": _bps(net),
        "median_net_bps": round(statistics.median(net) * 1e4, 1),
        "net_2x_bps": _bps([t.net_2x for t in trades]),
        "halves_net_bps": halves,
        "gross_t_of_days": round(_t(_daily(trades, [t.gross for t in trades])), 2),
        "net_t_of_days": round(_t(daily), 2),
        "worst_net_bps": round(min(net) * 1e4, 1),
        "control_gross_bps": control_bps,
        "daily_net": daily_stats(daily),
        "checks": checks,
        "pass": all(checks.values()),
    }


def drop_scaled(minutes: Minutes, opens: Mapping[str, Mapping[date, float]]) -> list[str]:
    """Remove stock-days whose minute bars sit on another price basis than the exchange's file.

    The vendor scales old bars for some dividends and bonuses; the auction
    close is raw, and a mismatch would look like a move in the auction.
    """
    dropped: list[str] = []
    for symbol, by_day in minutes.items():
        for day in list(by_day):
            first, raw = by_day[day].get("09:15"), opens.get(symbol, {}).get(day)
            if first is None or raw is None or abs(first[0] / raw - 1.0) > 0.005:
                del by_day[day]
                dropped.append(f"{symbol} {day}")
    return dropped


def load_listed(path: Path) -> Callable[[str, date], bool]:
    """Was the stock in F&O, and so in the closing auction, on that day?"""
    spans: dict[tuple[str, str], tuple[date, date]] = {
        (r["symbol"], r["month"][:7]): (
            date.fromisoformat(r["first_day"]),
            date.fromisoformat(r["last_day"]),
        )
        for r in _rows(path)
    }

    def listed(symbol: str, day: date) -> bool:
        span = spans.get((symbol, day.isoformat()[:7]))
        return span is not None and span[0] <= day <= span[1]

    return listed


def run_auction(folder: Path) -> dict[str, object]:
    minutes = load_minutes(folder / "cas_minutes.csv.gz", AUCTION_LAST)
    daily = folder / "cas_daily.csv.gz"
    closes = load_closes(daily, AUCTION_LAST)
    dropped = drop_scaled(minutes, load_closes(daily, AUCTION_LAST, "open"))
    ex = {
        (r["symbol"], date.fromisoformat(r["ex_date"])) for r in _rows(folder / "cas_exdates.csv")
    }
    every = nights(minutes, closes, ex, load_listed(folder / "cas_universe.csv"))
    dips = [n for n in every if n.away <= -DIP]
    hit = {n.day for n in dips}
    same_nights = [n.move for n in every if n.day in hit]
    monthly: dict[str, list[float]] = defaultdict(list)
    for n in every:
        monthly[n.day.isoformat()[:7]].append(abs(n.away))
    buckets = (-1.0, -0.01, -0.005, -0.0025, 0.0, 0.0025, 0.005, 0.01, 1.0)
    return {
        "stock_nights": len(every),
        "stock_days_dropped_for_price_basis": len(dropped),
        "stocks": len({n.symbol for n in every}),
        "sessions": len({n.day for n in every}),
        "mean_distance_from_reference_pct": {
            k: round(statistics.fmean(v) * 100, 3) for k, v in sorted(monthly.items())
        },
        "next_morning_bps_by_distance": {
            f"{lo:+.2%} to {hi:+.2%}": [len(v), _bps(v)]
            for lo, hi in itertools.pairwise(buckets)
            for v in [[n.move for n in every if lo < n.away <= hi]]
        },
        "result": judge(
            [auction_trade(n) for n in dips], _bps(same_nights), AUCTION_FIRST, AUCTION_LAST
        ),
    }


def run_adr(folder: Path) -> dict[str, object]:
    last = holdout_start("H-0378") - timedelta(days=1)
    minutes = load_minutes(folder / "adr_nse_minutes.csv.gz", last)
    # Last traded minute, not the official close: the minute bars carry vendor
    # dividend adjustments the daily file lacks, and the gap must be measured on
    # one price basis (INFY and WIPRO differ by 2% and 4%).
    nse = {
        s: {d: bars[max(bars)][3] for d, bars in by_day.items() if max(bars) >= "15:20"}
        for s, by_day in minutes.items()
    }
    us = load_closes(folder / "adr_us_daily.csv", last, "close_adj")
    rng = random.Random(SEED)
    trades: list[Trade] = []
    control: list[float] = []
    by_stock: dict[str, object] = {}
    seen = 0
    for symbol, ticker in ADR_OF.items():
        every = mornings(symbol, minutes[symbol], nse[symbol], us[ticker])
        seen += len(every)
        mine = [adr_trade(m, 1 if m.gap > 0 else -1) for m in every if abs(m.gap) >= ADR_GAP]
        for t in mine:
            for _ in range(20):
                control.append(adr_trade(rng.choice(every), t.side).gross)
        by_stock[symbol] = {"trades": len(mine), "gross_bps": _bps([t.gross for t in mine])}
        trades += mine
    return {
        "stock_mornings": seen,
        "by_stock": by_stock,
        "result": judge(trades, _bps(control), ADR_FIRST, last),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of exported files")
    parser.add_argument("--out", type=Path, default=Path("logs/auction-adr"))
    args = parser.parse_args()
    report: dict[str, object] = {}
    if (args.dir / "cas_minutes.csv.gz").exists():
        report["N1 H-0375 closing auction"] = run_auction(args.dir)
    if (args.dir / "adr_us_daily.csv").exists():
        report["N4 H-0378 ADR gap"] = run_adr(args.dir)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
