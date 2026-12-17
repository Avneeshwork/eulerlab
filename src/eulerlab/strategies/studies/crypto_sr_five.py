"""Five BTC intraday support/resistance rules: 1h and 15m levels, 5m entries, 1m exits (research 231).

Pre-registered as H-0353 to H-0357 before the first run; the numbers below
are those cards' numbers and are not tuned here.

| Card | Rule | Exit model |
|---|---|---|
| S1 H-0353 | Bounce at a 1h zone touched 2+ times | Structural: stop past the zone, target the next opposing 1h level (>= 1.5R) else 2R, 24 h |
| S2 H-0354 | 1h breakout through a level, enter the 5m retest | ATR chandelier trail (3 x ATR 15m), 48 h |
| S3 H-0355 | 5m sweep through a 1h/15m level that closes back | Triple barrier: stop past the sweep, 1.5 sigma(6 h) target, 6 h |
| S4 H-0356 | 5m close through a 1,000-dollar round number | Fixed: 1 ATR(1h) target, stop 0.5 ATR(1h) back past the number, 2 h |
| S5 H-0357 | 1h trend, pullback to a 15m level | Carr-Lopez de Prado optimal trading rule from an OU fitted on the warm-up |

`make crypto-sr` runs all five on `CSV=` (an exported minute file) or on the
repo's crypto store (`SYMBOL=`). Each rule's trades are also replayed from
random entry times with the same exits (seeded), to see whether the S/R entry
adds anything over the exit alone.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

import numpy as np

from eulerlab.intraday import crypto_sr as sr

HOUR_MS = 3_600_000
YEAR_DAYS = 365
WARMUP_DAYS = 44
"""The operator asked for the last year (2026-12-17): signals at 5-minute closes in the
365 days before the data's last full UTC day ends; the 44 days before that warm up the
levels, ATR and the S5 fit. Read from the data, not written as dates (ADR-228)."""


@dataclass(frozen=True)
class Window:
    warmup_ms: int
    start_ms: int
    end_ms: int

    @classmethod
    def last_year(cls, minutes: sr.Bars) -> Window:
        end = int(minutes.t[-1] + sr.MINUTE_MS) // sr.DAY_MS * sr.DAY_MS
        start = end - YEAR_DAYS * sr.DAY_MS
        return cls(start - WARMUP_DAYS * sr.DAY_MS, start, end)


MIN_STOP = 0.0025
MIN_TARGET = 0.0040
"""Skip a trade whose stop is nearer than 0.25% or whose fixed target is nearer than 0.40%
(twice the 0.20% spot round trip): the cards' common rule."""

ROUND_STEP = 1000.0
OTR_GRID = tuple(0.5 * i for i in range(1, 21))
OTR_PATHS = 20_000
OTR_STEPS = 288
SEED = 231


@dataclass
class Context:
    """Everything a rule may read at one 5-minute close, all known by then."""

    now_ms: int
    o: float
    h: float
    low: float
    c: float
    prev_closes: list[float]
    atr1h: float
    sigma5: float
    ema1h: float
    ema1h_6ago: float
    close1h: float
    prev_close1h: float
    hour_close: bool
    levels1h: list[sr.Level]
    levels15: list[sr.Level]
    x_dev: float


@dataclass
class Signal:
    plan: sr.Plan
    signal_close: float
    x_dev: float


Rule = Callable[[Context], Signal | None]


class Snapshot(Protocol):
    """What the shared runners read from any rule's context."""

    @property
    def now_ms(self) -> int: ...

    @property
    def c(self) -> float: ...


def _accept(plan: sr.Plan, price: float, min_stop: float, min_target: float) -> bool:
    if abs(price - plan.stop) / price < min_stop:
        return False
    return plan.target is None or abs(plan.target - price) / price >= min_target


# --- S1: zone bounce --------------------------------------------------------


def s1_bounce(ctx: Context) -> Signal | None:
    a, c = ctx.atr1h, ctx.c
    for level in sorted(ctx.levels1h, key=lambda lv: abs(lv.price - c)):
        lv = level.price
        if (
            all(p > lv + 0.25 * a for p in ctx.prev_closes)
            and ctx.low <= lv + 0.25 * a
            and ctx.low >= lv - 0.5 * a
            and c > lv + 0.1 * a
            and c > ctx.o
        ):
            stop = lv - 0.5 * a
            risk = c - stop
            above = sorted(x.price for x in ctx.levels1h if x.price - c >= 1.5 * risk)
            target = above[0] if above else c + 2.0 * risk
            return Signal(sr.Plan(1, stop, target, 24 * HOUR_MS), c, ctx.x_dev)
        if (
            all(p < lv - 0.25 * a for p in ctx.prev_closes)
            and ctx.h >= lv - 0.25 * a
            and ctx.h <= lv + 0.5 * a
            and c < lv - 0.1 * a
            and c < ctx.o
        ):
            stop = lv + 0.5 * a
            risk = stop - c
            below = sorted(
                (x.price for x in ctx.levels1h if c - x.price >= 1.5 * risk), reverse=True
            )
            target = below[0] if below else c - 2.0 * risk
            return Signal(sr.Plan(-1, stop, target, 24 * HOUR_MS), c, ctx.x_dev)
    return None


# --- S2: breakout and retest ------------------------------------------------


@dataclass
class Armed:
    level: float
    side: int
    until_ms: int


@dataclass
class BreakoutRetest:
    armed: list[Armed] = field(default_factory=list)

    def arm(self, ctx: Context) -> None:
        """Called at every 5-minute close; arms only at an hour close."""
        self.armed = [x for x in self.armed if x.until_ms > ctx.now_ms]
        if not ctx.hour_close:
            return
        a = ctx.atr1h
        for level in ctx.levels1h:
            lv = level.price
            if ctx.prev_close1h < lv and ctx.close1h > lv + 0.25 * a and ctx.close1h > ctx.ema1h:
                self.armed.append(Armed(lv, 1, ctx.now_ms + 12 * HOUR_MS))
            if ctx.prev_close1h > lv and ctx.close1h < lv - 0.25 * a and ctx.close1h < ctx.ema1h:
                self.armed.append(Armed(lv, -1, ctx.now_ms + 12 * HOUR_MS))

    def __call__(self, ctx: Context) -> Signal | None:
        a, c = ctx.atr1h, ctx.c
        for x in self.armed:
            if x.side > 0 and ctx.low <= x.level + 0.2 * a and c > x.level:
                self.armed.remove(x)
                plan = sr.Plan(1, x.level - 0.6 * a, None, 48 * HOUR_MS, trail_atr=3.0)
                return Signal(plan, c, ctx.x_dev)
            if x.side < 0 and ctx.h >= x.level - 0.2 * a and c < x.level:
                self.armed.remove(x)
                plan = sr.Plan(-1, x.level + 0.6 * a, None, 48 * HOUR_MS, trail_atr=3.0)
                return Signal(plan, c, ctx.x_dev)
        return None


# --- S3: liquidity sweep ----------------------------------------------------


def s3_sweep(ctx: Context) -> Signal | None:
    a, c = ctx.atr1h, ctx.c
    prev = ctx.prev_closes[-1]
    band = ctx.sigma5 * math.sqrt(72.0)
    for level in sorted(ctx.levels1h + ctx.levels15, key=lambda lv: abs(lv.price - c)):
        lv = level.price
        if prev > lv and lv - a < ctx.low < lv - 0.1 * a and c > lv:
            plan = sr.Plan(1, ctx.low - 0.1 * a, c * math.exp(1.5 * band), 6 * HOUR_MS)
            return Signal(plan, c, ctx.x_dev)
        if prev < lv and lv + 0.1 * a < ctx.h < lv + a and c < lv:
            plan = sr.Plan(-1, ctx.h + 0.1 * a, c * math.exp(-1.5 * band), 6 * HOUR_MS)
            return Signal(plan, c, ctx.x_dev)
    return None


# --- S4: round-number cascade -----------------------------------------------


def s4_round(ctx: Context) -> Signal | None:
    a, c = ctx.atr1h, ctx.c
    top, bottom = max(ctx.prev_closes), min(ctx.prev_closes)
    up = math.floor(c / ROUND_STEP) * ROUND_STEP
    if top < up and c > up + 0.1 * a:
        return Signal(sr.Plan(1, up - 0.5 * a, c + a, 2 * HOUR_MS), c, ctx.x_dev)
    down = math.ceil(c / ROUND_STEP) * ROUND_STEP
    if bottom > down and c < down - 0.1 * a:
        return Signal(sr.Plan(-1, down + 0.5 * a, c - a, 2 * HOUR_MS), c, ctx.x_dev)
    return None


# --- S5: trend pullback with the optimal trading rule -----------------------


@dataclass(frozen=True)
class OTR:
    """Profit-take and stop in log-price units, per side."""

    long_pt: float
    long_sl: float
    short_pt: float
    short_sl: float
    phi: float
    mu: float
    sigma: float
    long_x0: float
    short_x0: float
    long_sharpe: float
    short_sharpe: float


def s5_touch(ctx: Context) -> int:
    """+1 / -1 when the S5 entry pattern is present, else 0 (exits not attached)."""
    a, c = ctx.atr1h, ctx.c
    up = ctx.close1h > ctx.ema1h and ctx.ema1h > ctx.ema1h_6ago
    down = ctx.close1h < ctx.ema1h and ctx.ema1h < ctx.ema1h_6ago
    for level in ctx.levels15:
        lv = level.price
        if up and lv < c and ctx.low <= lv + 0.2 * a and c > ctx.o:
            return 1
        if down and lv > c and ctx.h >= lv - 0.2 * a and c < ctx.o:
            return -1
    return 0


def fit_otr(x: np.ndarray, long_x0: float, short_x0: float, round_trip: float) -> OTR:
    """Carr and Lopez de Prado (2014): fit x' = a + b x + e by OLS, simulate, pick the best pair.

    Paths start at the typical entry deviation for each side; P&L is the
    change in x (a log return), net of `round_trip`; each (profit-take, stop)
    pair on the grid, in units of the residual sigma, is scored by the Sharpe
    of its simulated trades. A fixed seed makes it reproducible.
    """
    prev, nxt = x[:-1], x[1:]
    design = np.column_stack([np.ones_like(prev), prev])
    (alpha, phi), *_ = np.linalg.lstsq(design, nxt, rcond=None)
    sigma = float(np.std(nxt - design @ np.array([alpha, phi]), ddof=2))
    mu = float(alpha / (1.0 - phi)) if phi < 1.0 else float(np.mean(x))
    rng = np.random.default_rng(SEED)
    shocks = rng.standard_normal((OTR_PATHS, OTR_STEPS)) * sigma

    def best(x0: float, side: int) -> tuple[float, float, float]:
        paths = np.empty_like(shocks)
        level = np.full(OTR_PATHS, x0)
        for step in range(OTR_STEPS):
            level = alpha + phi * level + shocks[:, step]
            paths[:, step] = level
        pnl = side * (paths - x0)
        never = OTR_STEPS
        pt_hit = {g: _first(pnl >= g * sigma, never) for g in OTR_GRID}
        sl_hit = {g: _first(pnl <= -g * sigma, never) for g in OTR_GRID}
        last = pnl[:, -1]
        top = (-math.inf, 0.0, 0.0)
        for gp in OTR_GRID:
            for gs in OTR_GRID:
                tp, ts = pt_hit[gp], sl_hit[gs]
                out = np.where(ts <= tp, -gs * sigma, gp * sigma)
                out = np.where((tp == never) & (ts == never), last, out) - round_trip
                sd = float(out.std())
                score = float(out.mean()) / sd if sd > 0 else -math.inf
                if score > top[0]:
                    top = (score, gp * sigma, gs * sigma)
        return top

    long_s, long_pt, long_sl = best(long_x0, 1)
    short_s, short_pt, short_sl = best(short_x0, -1)
    return OTR(
        long_pt,
        long_sl,
        short_pt,
        short_sl,
        float(phi),
        mu,
        sigma,
        long_x0,
        short_x0,
        long_s,
        short_s,
    )


def _first(hits: np.ndarray, never: int) -> np.ndarray:
    any_hit = hits.any(axis=1)
    return np.where(any_hit, hits.argmax(axis=1), never)


def s5_rule(otr: OTR) -> Rule:
    def rule(ctx: Context) -> Signal | None:
        side = s5_touch(ctx)
        c = ctx.c
        if side > 0:
            plan = sr.Plan(1, c * math.exp(-otr.long_sl), c * math.exp(otr.long_pt), 24 * HOUR_MS)
            return Signal(plan, c, ctx.x_dev)
        if side < 0:
            plan = sr.Plan(
                -1, c * math.exp(otr.short_sl), c * math.exp(-otr.short_pt), 24 * HOUR_MS
            )
            return Signal(plan, c, ctx.x_dev)
        return None

    return rule


# --- the run ----------------------------------------------------------------


@dataclass
class Frames:
    minutes: sr.Bars
    m5: sr.Bars
    m15: sr.Bars
    h1: sr.Bars
    atr1h: np.ndarray
    ema1h: np.ndarray
    sigma5: np.ndarray
    x_dev: np.ndarray

    @classmethod
    def of(cls, minutes: sr.Bars) -> Frames:
        m5, m15, h1 = sr.resample(minutes, 5), sr.resample(minutes, 15), sr.resample(minutes, 60)
        ema1h = sr.ema(h1.c, 50)
        returns = np.r_[0.0, np.diff(np.log(m5.c))]
        var = np.empty_like(returns)
        acc = 0.0
        alpha = 2.0 / 289.0
        for i, r in enumerate(returns.tolist()):
            acc = alpha * r * r + (1.0 - alpha) * acc
            var[i] = acc
        hour_idx = np.searchsorted(h1.close_ms, m5.close_ms, side="right") - 1
        ema_at = np.where(hour_idx >= 0, ema1h[np.clip(hour_idx, 0, None)], np.nan)
        x_dev = np.log(m5.c) - np.log(ema_at)
        return cls(minutes, m5, m15, h1, sr.atr(h1), ema1h, np.sqrt(var), x_dev)


def contexts(frames: Frames, start_ms: int, end_ms: int) -> list[Context]:
    """One context per 5-minute close in [start_ms, end_ms), levels advanced to each close."""
    m5, h1, m15 = frames.m5, frames.h1, frames.m15
    book1h = sr.LevelBook(sr.pivots(h1, 3), h1.close_ms, frames.atr1h, 0.5, 14 * sr.DAY_MS)
    book15 = sr.LevelBook(sr.pivots(m15, 3), m15.close_ms, sr.atr(m15), 0.5, 3 * sr.DAY_MS)
    closes = m5.close_ms
    out: list[Context] = []
    for k in range(12, len(m5)):
        now = int(closes[k])
        if now < start_ms or now >= end_ms:
            continue
        book1h.advance(now)
        book15.advance(now)
        i1 = sr.last_closed(h1.close_ms, now)
        if i1 < 6 or not math.isfinite(frames.atr1h[i1]) or not math.isfinite(frames.x_dev[k]):
            continue
        out.append(
            Context(
                now_ms=now,
                o=float(m5.o[k]),
                h=float(m5.h[k]),
                low=float(m5.low[k]),
                c=float(m5.c[k]),
                prev_closes=m5.c[k - 12 : k].tolist(),
                atr1h=float(frames.atr1h[i1]),
                sigma5=float(frames.sigma5[k]),
                ema1h=float(frames.ema1h[i1]),
                ema1h_6ago=float(frames.ema1h[i1 - 6]),
                close1h=float(h1.c[i1]),
                prev_close1h=float(h1.c[i1 - 1]),
                hour_close=now % HOUR_MS == 0,
                levels1h=[
                    sr.Level(x.price, x.touches, x.born_ms, x.last_ms) for x in book1h.strong(2)
                ],
                levels15=[
                    sr.Level(x.price, x.touches, x.born_ms, x.last_ms) for x in book15.strong(2)
                ],
                x_dev=float(frames.x_dev[k]),
            )
        )
    return out


@dataclass
class Fill:
    trade: sr.Trade
    signal: Signal


def run_rule[C: Snapshot](
    rule: Callable[[C], Signal | None],
    ctxs: Sequence[C],
    market: sr.Market,
    pre: Callable[[C], None] | None = None,
    min_stop: float = MIN_STOP,
    min_target: float = MIN_TARGET,
) -> list[Fill]:
    """One position at a time: each accepted signal is walked to its exit before the next."""
    fills: list[Fill] = []
    busy_until = 0
    for ctx in ctxs:
        if pre is not None:
            pre(ctx)
        if ctx.now_ms < busy_until:
            continue
        signal = rule(ctx)
        if signal is None or not _accept(signal.plan, ctx.c, min_stop, min_target):
            continue
        trade = sr.walk(market, signal.plan, market.minute_at(ctx.now_ms))
        if trade is None:
            continue
        fills.append(Fill(trade, signal))
        busy_until = trade.exit_ms
    return fills


HORIZONS_MIN = (15, 60, 240, 720, 1440)


def event_study[C: Snapshot](
    rule: Callable[[C], Signal | None],
    ctxs: Sequence[C],
    market: sr.Market,
    horizons_min: Sequence[int] = HORIZONS_MIN,
) -> dict[str, list[float]]:
    """Every signal, overlapping or not: side-signed forward return from the next open, gross.

    Separates the entry's information from the exit model: if these are near
    zero at every horizon, no stop or target can make the rule pay.
    """
    rows: dict[int, list[float]] = {h: [] for h in horizons_min}
    n = len(market.t)
    for ctx in ctxs:
        signal = rule(ctx)
        if signal is None:
            continue
        start = market.minute_at(ctx.now_ms)
        if start >= n:
            continue
        entry = market.o[start]
        for h in horizons_min:
            end = start + h - 1
            if end < n:
                rows[h].append(signal.plan.side * (market.c[end] / entry - 1.0))
    out: dict[str, list[float]] = {}
    for h, values in rows.items():
        arr = np.asarray(values)
        if len(arr) > 1:
            out[f"{h}m"] = [
                len(arr),
                round(float(arr.mean()) * 1e4, 1),
                round(float(arr.mean() / arr.std(ddof=1) * math.sqrt(len(arr))), 2),
            ]
    return out


def random_control(
    fills: list[Fill], ctxs: Sequence[Snapshot], market: sr.Market, seed: int
) -> list[sr.Trade]:
    """Each trade's exits, as distances from the signal close, replayed from a random 5-minute close."""
    rng = random.Random(seed)
    out: list[sr.Trade] = []
    for fill in fills:
        ctx = ctxs[rng.randrange(len(ctxs))]
        plan, ref = fill.signal.plan, fill.signal.signal_close
        scale = ctx.c / ref
        moved = sr.Plan(
            plan.side,
            plan.stop * scale,
            None if plan.target is None else plan.target * scale,
            plan.hold_ms,
            plan.trail_atr,
        )
        trade = sr.walk(market, moved, market.minute_at(ctx.now_ms))
        if trade is not None:
            out.append(trade)
    return out


def run(minutes: sr.Bars, out_dir: Path) -> dict[str, object]:
    frames = Frames.of(minutes)
    market = sr.Market.of(minutes, frames.m15)
    window = Window.last_year(minutes)
    start_ms, end_ms = window.start_ms, window.end_ms
    warm = contexts(frames, window.warmup_ms, start_ms)
    ctxs = contexts(frames, start_ms, end_ms)

    long_x = [c.x_dev for c in warm if s5_touch(c) > 0]
    short_x = [c.x_dev for c in warm if s5_touch(c) < 0]
    warm_x = frames.x_dev[(frames.m5.close_ms < start_ms) & np.isfinite(frames.x_dev)]
    round_trip = 2 * sr.SPOT.fee + sr.SPOT.slip + sr.SPOT.stop_slip
    otr = fit_otr(
        warm_x,
        float(np.median(long_x)) if long_x else float(np.mean(warm_x)),
        float(np.median(short_x)) if short_x else float(np.mean(warm_x)),
        round_trip,
    )

    s2 = BreakoutRetest()
    rules: list[tuple[str, str, Rule, Callable[[Context], None] | None]] = [
        ("S1", "H-0353 zone bounce", s1_bounce, None),
        ("S2", "H-0354 breakout retest", s2, s2.arm),
        ("S3", "H-0355 liquidity sweep", s3_sweep, None),
        ("S4", "H-0356 round-number cascade", s4_round, None),
        ("S5", "H-0357 trend pullback (OTR)", s5_rule(otr), None),
    ]
    cost_sets = [sr.GROSS, sr.FUTURES, sr.DELTA_TAKER, sr.SPOT, sr.SPOT.scaled(2.0, "spot x2")]
    report: dict[str, object] = {
        "window_utc": [utc_day(window.warmup_ms), utc_day(start_ms), utc_day(end_ms)],
        "bars_1m": len(minutes),
        "otr": asdict(otr),
        "buy_and_hold": _buy_and_hold(frames, start_ms, end_ms),
        "rules": {},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    rule_reports: dict[str, object] = {}
    for key, title, rule, pre in rules:
        fills = run_rule(rule, ctxs, market, pre)
        trades = [f.trade for f in fills]
        control = random_control(fills, ctxs, market, SEED + int(key[1]))
        rule_reports[key] = {
            "title": title,
            "by_cost": {
                cs.name: asdict(sr.summarise(trades, cs, start_ms, end_ms)) for cs in cost_sets
            },
            "random_entry_same_exits": {
                cs.name: asdict(sr.summarise(control, cs, start_ms, end_ms))
                for cs in (sr.GROSS, sr.SPOT)
            },
            "exits": exit_reasons(trades),
            "signals_forward_gross_bps": event_study(_fresh(key, rule, otr), ctxs, market),
            "by_quarter_spot_bps": _quarters(trades, sr.SPOT),
        }
        write_trades(out_dir / f"{key}_trades.csv", trades)
    report["rules"] = rule_reports
    (out_dir / "results.json").write_text(json.dumps(report, indent=2, default=to_json))
    return report


def _fresh(key: str, rule: Rule, otr: OTR) -> Rule:
    """A rule with no state carried from the trading pass (S2 keeps armed levels)."""
    if key != "S2":
        return rule
    fresh = BreakoutRetest()

    def armed(ctx: Context) -> Signal | None:
        fresh.arm(ctx)
        return fresh(ctx)

    return armed


def utc_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).date().isoformat()


def to_json(value: object) -> object:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return str(value)


def exit_reasons(trades: list[sr.Trade]) -> dict[str, int]:
    out: dict[str, int] = {}
    for t in trades:
        out[t.reason] = out.get(t.reason, 0) + 1
    return out


def _quarters(trades: list[sr.Trade], costs: sr.Costs) -> dict[str, list[float]]:
    buckets: dict[str, list[float]] = {}
    for t in trades:
        d = datetime.fromtimestamp(t.entry_ms / 1000, tz=UTC)
        buckets.setdefault(f"{d.year}Q{(d.month - 1) // 3 + 1}", []).append(t.net(costs))
    return {q: [len(v), round(float(np.mean(v)) * 1e4, 1)] for q, v in sorted(buckets.items())}


def _buy_and_hold(frames: Frames, start_ms: int, end_ms: int) -> dict[str, float]:
    m5 = frames.m5
    first = int(np.searchsorted(m5.close_ms, start_ms))
    last = int(np.searchsorted(m5.close_ms, end_ms)) - 1
    return {
        "start": float(m5.c[first]),
        "end": float(m5.c[last]),
        "return": float(m5.c[last] / m5.c[first] - 1),
    }


def write_trades(path: Path, trades: list[sr.Trade]) -> None:
    lines = ["side,entry_ms,entry,exit_ms,exit,reason,gross_bps,spot_net_bps"]
    for t in trades:
        lines.append(
            f"{t.side},{t.entry_ms},{t.entry},{t.exit_ms},{t.exit},{t.reason},"
            f"{t.gross * 1e4:.2f},{t.net(sr.SPOT) * 1e4:.2f}"
        )
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, help="exported minute file (open_time_ms,open,high,low,close,volume)"
    )
    parser.add_argument(
        "--symbol", default="BTCUSDT", help="read from the crypto store when --csv is absent"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-sr"))
    args = parser.parse_args()
    if args.csv:
        minutes = sr.load_csv(args.csv)
    else:
        today = datetime.now(tz=UTC).date()
        minutes = sr.load_store(
            args.symbol, today - timedelta(days=YEAR_DAYS + WARMUP_DAYS + 7), today
        )
    report = run(minutes, args.out)
    print(json.dumps(report, indent=2, default=to_json))


if __name__ == "__main__":
    main()
