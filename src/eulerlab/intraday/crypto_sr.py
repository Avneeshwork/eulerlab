"""Support and resistance on crypto minute bars: levels, exits and a minute-level simulator (research 231).

Crypto trades 24/7, so every timeframe here is anchored to UTC epoch
boundaries (an hour bar is 00:00-00:59 UTC), not to a session open as
`intraday.store.resample` is for NSE.

### No look-ahead, by construction

- A bar's values are known at its **close**: `close_ms = open_ms + width`.
- A swing pivot at bar i needs `k` bars on each side, so it is known only at
  the close of bar i + k (`Pivot.known_ms`). `LevelBook.advance(now)` admits a
  pivot only once `known_ms <= now`.
- `last_closed(close_ms, now)` returns the last bar whose close is at or
  before `now`; indicators are read through it.
- A signal at a 5-minute close fills at the next 1-minute open. Exits are
  walked minute by minute; when one minute touches both the stop and the
  target the stop is taken (the conservative reading of an OHLC bar). Trailing
  stops move only at 15-minute closes and apply from the next minute.
"""

from __future__ import annotations

import csv
import gzip
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from eulerlab.features import indicators

MINUTE_MS = 60_000
DAY_MS = 86_400_000

F64 = NDArray[np.float64]
I64 = NDArray[np.int64]


@dataclass(frozen=True)
class Bars:
    """OHLCV bars of one width; `t` is each bar's UTC open in epoch ms."""

    t: I64
    o: F64
    h: F64
    low: F64
    c: F64
    v: F64
    width_ms: int

    def __len__(self) -> int:
        return int(self.t.shape[0])

    @property
    def close_ms(self) -> I64:
        return self.t + self.width_ms


def load_csv(path: Path) -> Bars:
    """Minute bars from a `open_time_ms,open,high,low,close,volume,...` CSV (gzip or plain)."""
    opener = gzip.open if path.suffix == ".gz" else open
    rows: list[tuple[int, float, float, float, float, float]] = []
    with opener(path, "rt", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                (
                    int(row["open_time_ms"]),
                    float(row["open"]),
                    float(row["high"]),
                    float(row["low"]),
                    float(row["close"]),
                    float(row["volume"]),
                )
            )
    return from_rows(rows)


def load_store(symbol: str, start: date, end: date) -> Bars:
    """Minute bars through the repo's crypto reader (B2 or local landing)."""
    from eulerlab.intraday import crypto_store

    candles = crypto_store.fetch(symbol, start=start, end=end)
    rows = [
        (
            int(c.ts.astimezone(UTC).timestamp() * 1000),
            c.open,
            c.high,
            c.low,
            c.close,
            c.volume,
        )
        for c in candles
    ]
    return from_rows(rows)


def from_rows(rows: list[tuple[int, float, float, float, float, float]]) -> Bars:
    rows = sorted({r[0]: r for r in rows}.values())
    arr = np.asarray(rows, dtype=np.float64).reshape(-1, 6)
    return Bars(
        t=arr[:, 0].astype(np.int64),
        o=arr[:, 1],
        h=arr[:, 2],
        low=arr[:, 3],
        c=arr[:, 4],
        v=arr[:, 5],
        width_ms=MINUTE_MS,
    )


def resample(minutes: Bars, width_minutes: int) -> Bars:
    """Roll minute bars up into UTC-anchored bars of `width_minutes`.

    A bucket with missing minutes still forms a bar from what it has; the
    archive this reads has none missing over the study window (research 231).
    """
    width = width_minutes * MINUTE_MS
    bucket = minutes.t // width
    starts = np.flatnonzero(np.r_[True, bucket[1:] != bucket[:-1]])
    ends = np.r_[starts[1:], len(minutes)] - 1
    return Bars(
        t=(bucket[starts] * width).astype(np.int64),
        o=minutes.o[starts],
        h=np.maximum.reduceat(minutes.h, starts),
        low=np.minimum.reduceat(minutes.low, starts),
        c=minutes.c[ends],
        v=np.add.reduceat(minutes.v, starts),
        width_ms=width,
    )


def atr(bars: Bars, period: int = 14) -> F64:
    """Wilder ATR (`features.indicators.atr`), NaN while warming up."""
    values = indicators.atr(bars.h.tolist(), bars.low.tolist(), bars.c.tolist(), period)
    return np.asarray([math.nan if x is None else x for x in values], dtype=np.float64)


def ema(values: F64, span: int) -> F64:
    """Exponential moving average with alpha 2/(span+1), seeded on the first value."""
    alpha = 2.0 / (span + 1.0)
    out = np.empty_like(values)
    acc = float(values[0])
    for i, x in enumerate(values.tolist()):
        acc = alpha * x + (1.0 - alpha) * acc
        out[i] = acc
    return out


def last_closed(close_ms: I64, now_ms: int) -> int:
    """Index of the last bar closed at or before `now_ms`; -1 if none."""
    return int(np.searchsorted(close_ms, now_ms, side="right")) - 1


# --- levels -----------------------------------------------------------------


@dataclass(frozen=True)
class Pivot:
    known_ms: int
    price: float
    is_high: bool


def pivots(bars: Bars, k: int) -> list[Pivot]:
    """Swing highs and lows with `k` bars each side, stamped when they become known.

    A high at bar i is the highest high of bars i-k..i+k (ties go to the first),
    so it can only be known at the close of bar i+k.
    """
    out: list[Pivot] = []
    h, lo, close_ms = bars.h, bars.low, bars.close_ms
    for i in range(k, len(bars) - k):
        window_h = h[i - k : i + k + 1]
        window_l = lo[i - k : i + k + 1]
        known = int(close_ms[i + k])
        if h[i] == window_h.max() and int(np.argmax(window_h)) == k:
            out.append(Pivot(known, float(h[i]), True))
        if lo[i] == window_l.min() and int(np.argmin(window_l)) == k:
            out.append(Pivot(known, float(lo[i]), False))
    out.sort(key=lambda p: p.known_ms)
    return out


@dataclass
class Level:
    price: float
    touches: int
    born_ms: int
    last_ms: int


@dataclass
class LevelBook:
    """Price zones built from pivots as they become known.

    A new pivot within `tolerance x ATR` of a live level is another touch of
    it (the level moves to the mean of its touches); otherwise it starts a new
    level. A level not touched for `expiry_ms` is dropped. Chung and Bellotti
    (2021) find bounce odds rise with prior touches and fall with age, which
    is what `touches` and the expiry carry.
    """

    pivots: Sequence[Pivot]
    atr_close_ms: I64
    atr_values: F64
    tolerance: float
    expiry_ms: int
    levels: list[Level] = field(default_factory=list)
    _next: int = 0

    def advance(self, now_ms: int) -> None:
        while self._next < len(self.pivots) and self.pivots[self._next].known_ms <= now_ms:
            pivot = self.pivots[self._next]
            self._next += 1
            index = last_closed(self.atr_close_ms, pivot.known_ms)
            width = self.atr_values[index] if index >= 0 else math.nan
            if not math.isfinite(width):
                continue
            nearest: Level | None = None
            for level in self.levels:
                if abs(level.price - pivot.price) <= self.tolerance * width and (
                    nearest is None
                    or abs(level.price - pivot.price) < abs(nearest.price - pivot.price)
                ):
                    nearest = level
            if nearest is None:
                self.levels.append(Level(pivot.price, 1, pivot.known_ms, pivot.known_ms))
            else:
                nearest.price = (nearest.price * nearest.touches + pivot.price) / (
                    nearest.touches + 1
                )
                nearest.touches += 1
                nearest.last_ms = pivot.known_ms
        self.levels = [lv for lv in self.levels if now_ms - lv.last_ms <= self.expiry_ms]

    def strong(self, min_touches: int) -> list[Level]:
        return [lv for lv in self.levels if lv.touches >= min_touches]


# --- trades -----------------------------------------------------------------


@dataclass(frozen=True)
class Costs:
    """Per-side costs as fractions of price."""

    name: str
    fee: float
    slip: float
    stop_slip: float
    funding_per_day: float = 0.0
    """Charged for every day a position is held, whatever its side (A-187)."""

    def scaled(self, factor: float, name: str) -> Costs:
        return Costs(
            name,
            self.fee * factor,
            self.slip * factor,
            self.stop_slip * factor,
            self.funding_per_day * factor,
        )


GROSS = Costs("gross", 0.0, 0.0, 0.0)
# ASSUMPTION: A-186. Binance spot regular-user fee 0.10% a side; slippage 1 bp,
# 2 bps on stop fills, for BTCUSDT (research 231).
SPOT = Costs("spot 0.10%", 0.0010, 0.0001, 0.0002)
# ASSUMPTION: A-186. Binance USDT-M futures regular-user taker 0.05%.
FUTURES = Costs("futures 0.05%", 0.0005, 0.0001, 0.0002)
# ASSUMPTION: A-187. Delta Exchange India futures: taker 0.05%, maker 0.02%, each
# plus 18% GST; no 1% TDS on futures; funding 0.01% per 8 hours held (research 232).
DELTA_TAKER = Costs("delta taker", 0.00059, 0.0001, 0.0002, 0.0003)
DELTA_MAKER = Costs("delta maker", 0.000236, 0.0, 0.0002, 0.0003)


@dataclass(frozen=True)
class Plan:
    """What a signal asks for. Prices are absolute; `trail_atr` is a chandelier multiple."""

    side: int
    stop: float
    target: float | None
    hold_ms: int
    trail_atr: float | None = None


@dataclass(frozen=True)
class Trade:
    side: int
    entry_ms: int
    entry: float
    exit_ms: int
    exit: float
    reason: str
    stop_fill: bool

    @property
    def gross(self) -> float:
        return self.side * (self.exit - self.entry) / self.entry

    def net(self, costs: Costs) -> float:
        exit_slip = costs.stop_slip if self.stop_fill else costs.slip
        days = (self.exit_ms - self.entry_ms) / DAY_MS
        return self.gross - 2.0 * costs.fee - costs.slip - exit_slip - costs.funding_per_day * days


@dataclass(frozen=True)
class Market:
    """The minute bars as plain lists (fast scalar reads) plus the ATR a trailing stop moves by."""

    t: list[int]
    o: list[float]
    h: list[float]
    low: list[float]
    c: list[float]
    t_array: I64
    trail_close_ms: I64
    trail_atr: F64
    trail_width_ms: int

    @classmethod
    def of(cls, minutes: Bars, trail: Bars) -> Market:
        """`trail` is the timeframe whose ATR(14) moves a chandelier stop, at its closes."""
        return cls(
            t=minutes.t.tolist(),
            o=minutes.o.tolist(),
            h=minutes.h.tolist(),
            low=minutes.low.tolist(),
            c=minutes.c.tolist(),
            t_array=minutes.t,
            trail_close_ms=trail.close_ms,
            trail_atr=atr(trail),
            trail_width_ms=trail.width_ms,
        )

    def minute_at(self, ms: int) -> int:
        return int(np.searchsorted(self.t_array, ms, side="left"))


def walk(market: Market, plan: Plan, start: int) -> Trade | None:
    """Fill at minute `start`'s open and walk to the exit. None if no data left."""
    n = len(market.t)
    if start >= n:
        return None
    side = plan.side
    entry = market.o[start]
    entry_ms = market.t[start]
    deadline = entry_ms + plan.hold_ms
    stop = plan.stop
    best = entry
    for j in range(start, n):
        tj = market.t[j]
        if plan.trail_atr is not None and j > start and tj % market.trail_width_ms == 0:
            k = last_closed(market.trail_close_ms, tj)
            width = market.trail_atr[k] if k >= 0 else math.nan
            if math.isfinite(width):
                trail = best - side * plan.trail_atr * width
                stop = max(stop, trail) if side > 0 else min(stop, trail)
        o, h, lo, c = market.o[j], market.h[j], market.low[j], market.c[j]
        if side > 0:
            if lo <= stop:
                return Trade(side, entry_ms, entry, tj, min(o, stop), "stop", True)
            if plan.target is not None and h >= plan.target:
                return Trade(side, entry_ms, entry, tj, max(o, plan.target), "target", False)
            best = max(best, h)
        else:
            if h >= stop:
                return Trade(side, entry_ms, entry, tj, max(o, stop), "stop", True)
            if plan.target is not None and lo <= plan.target:
                return Trade(side, entry_ms, entry, tj, min(o, plan.target), "target", False)
            best = min(best, lo)
        if tj + MINUTE_MS >= deadline or j == n - 1:
            return Trade(side, entry_ms, entry, tj + MINUTE_MS, c, "time", False)
    return None


# --- metrics ----------------------------------------------------------------


@dataclass(frozen=True)
class Summary:
    trades: int
    longs: int
    win_rate: float
    mean_bps: float
    t_stat: float
    profit_factor: float
    total_return: float
    max_drawdown: float
    sharpe: float
    first_half_bps: float
    second_half_bps: float


def summarise(trades: Sequence[Trade], costs: Costs, start_ms: int, end_ms: int) -> Summary:
    """Per-trade and daily figures. Sharpe is daily P&L x sqrt(365), no risk-free rate (A-083)."""
    if not trades:
        return Summary(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    nets = np.asarray([t.net(costs) for t in trades])
    wins = nets[nets > 0].sum()
    losses = -nets[nets < 0].sum()
    days = (end_ms - start_ms) // DAY_MS + 1
    daily = np.zeros(int(days))
    equity = 1.0
    peak = 1.0
    drawdown = 0.0
    for trade, r in zip(trades, nets, strict=True):
        daily[min(int((trade.exit_ms - start_ms) // DAY_MS), int(days) - 1)] += r
        equity *= 1.0 + r
        peak = max(peak, equity)
        drawdown = min(drawdown, equity / peak - 1.0)
    mid = start_ms + (end_ms - start_ms) // 2
    first = [r for t, r in zip(trades, nets, strict=True) if t.entry_ms < mid]
    second = [r for t, r in zip(trades, nets, strict=True) if t.entry_ms >= mid]
    sd = float(nets.std(ddof=1)) if len(nets) > 1 else 0.0
    dsd = float(daily.std(ddof=1))
    return Summary(
        trades=len(trades),
        longs=sum(1 for t in trades if t.side > 0),
        win_rate=float((nets > 0).mean()),
        mean_bps=float(nets.mean() * 1e4),
        t_stat=float(nets.mean() / sd * math.sqrt(len(nets))) if sd > 0 else 0.0,
        profit_factor=float(wins / losses) if losses > 0 else math.inf,
        total_return=equity - 1.0,
        max_drawdown=drawdown,
        sharpe=float(daily.mean() / dsd * math.sqrt(365.0)) if dsd > 0 else 0.0,
        first_half_bps=float(np.mean(first) * 1e4) if first else 0.0,
        second_half_bps=float(np.mean(second) * 1e4) if second else 0.0,
    )


def utc_ms(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000)
