"""Five BTC swing support/resistance rules: daily and 4h levels, 1h entries, 1m exits (research 232).

Round 2, after the 1h/15m/5m rules of research 231 all failed on costs.
Pre-registered as H-0358 to H-0362 before the first run, numbers fixed:

| Card | Rule | Exit model |
|---|---|---|
| W1 H-0358 | 1h rejection at a daily or 4h level (2+ touches) | Structural: stop 0.5 ATR(d) past it, next opposing level (>= 1.5R) else 2R, 10 days |
| W2 H-0359 | Daily close through a daily level in the daily trend, 1h retest | Chandelier trail 3 ATR(4h) at 4h closes, 30 days |
| W3 H-0360 | 4h bar pierces a daily level and closes back inside | Triple barrier: sweep stop, 1.5 sigma_d sqrt(3), 3 days |
| W4 H-0361 | Daily trend, 1h rejection at a 4h level | Kaminski-Lo: stop 1.5 ATR(d), no target, 5 days |
| W5 H-0362 | 1h rejection at a 30-day volume-profile node | Symmetric triple barrier 1.0 sigma_d sqrt(3), 3 days |

Discovery: signals from 2021-01-01 up to the check year. Check: the last 365
days of the data, the same year as research 231, run once for every card.
Primary costs are Delta Exchange India futures (operator, 2026-12-17).
`make crypto-sr-swing CSV="old.csv.gz new.csv.gz"`.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_sr_five as five

HOUR_MS = 3_600_000
DISCOVERY_FROM = date(2021, 10, 1)
"""The store starts at 2021-08-01 (BTC files before it are absent); two months warm up the levels."""
CHECK_DAYS = 365
MIN_DISTANCE = 0.01
"""Skip a trade whose stop or fixed target is nearer than 1% (about 5x a spot round trip)."""

SEED = 232
HORIZONS_MIN = (240, 1440, 4320, 7200)
COSTS = (
    sr.GROSS,
    sr.DELTA_MAKER,
    sr.DELTA_TAKER,
    sr.DELTA_TAKER.scaled(2.0, "delta taker x2"),
    sr.SPOT,
)
PRIMARY = sr.DELTA_TAKER


@dataclass
class SwingContext:
    """Everything a rule may read at one 1h close, all known by then."""

    now_ms: int
    o: float
    h: float
    low: float
    c: float
    prev_closes: list[float]
    atr4: float
    atrd: float
    sigma_d: float
    ema_d: float
    ema_d_5ago: float
    close_d: float
    prev_close_d: float
    day_close: bool
    four_close: bool
    bar4: tuple[float, float, float, float]
    prev_close4: float
    levels_d: list[sr.Level]
    levels_4h: list[sr.Level]
    nodes: list[float]


SwingRule = Callable[[SwingContext], five.Signal | None]


def _signal(plan: sr.Plan, ctx: SwingContext) -> five.Signal:
    return five.Signal(plan, ctx.c, 0.0)


def _rejection(ctx: SwingContext, price: float) -> int:
    """+1 a bounce up off `price` as support, -1 down off it as resistance, 0 neither (W1, W5)."""
    a4, ad, c = ctx.atr4, ctx.atrd, ctx.c
    if (
        all(p > price + 0.25 * a4 for p in ctx.prev_closes)
        and price - 0.5 * ad <= ctx.low <= price + 0.25 * a4
        and c > price + 0.1 * a4
        and c > ctx.o
    ):
        return 1
    if (
        all(p < price - 0.25 * a4 for p in ctx.prev_closes)
        and price - 0.25 * a4 <= ctx.h <= price + 0.5 * ad
        and c < price - 0.1 * a4
        and c < ctx.o
    ):
        return -1
    return 0


def w1_bounce(ctx: SwingContext) -> five.Signal | None:
    levels = [lv.price for lv in ctx.levels_d + ctx.levels_4h]
    c, ad = ctx.c, ctx.atrd
    for price in sorted(levels, key=lambda p: abs(p - c)):
        side = _rejection(ctx, price)
        if side == 0:
            continue
        stop = price - side * 0.5 * ad
        risk = abs(c - stop)
        beyond = sorted(
            (p for p in levels if side * (p - c) >= 1.5 * risk), key=lambda p: abs(p - c)
        )
        target = beyond[0] if beyond else c + side * 2.0 * risk
        return _signal(sr.Plan(side, stop, target, 10 * sr.DAY_MS), ctx)
    return None


@dataclass
class W2Breakout:
    armed: list[five.Armed] = field(default_factory=list)

    def arm(self, ctx: SwingContext) -> None:
        self.armed = [x for x in self.armed if x.until_ms > ctx.now_ms]
        if not ctx.day_close:
            return
        ad = ctx.atrd
        for level in ctx.levels_d:
            lv = level.price
            if ctx.prev_close_d < lv and ctx.close_d > lv + 0.25 * ad and ctx.close_d > ctx.ema_d:
                self.armed.append(five.Armed(lv, 1, ctx.now_ms + 5 * sr.DAY_MS))
            if ctx.prev_close_d > lv and ctx.close_d < lv - 0.25 * ad and ctx.close_d < ctx.ema_d:
                self.armed.append(five.Armed(lv, -1, ctx.now_ms + 5 * sr.DAY_MS))

    def __call__(self, ctx: SwingContext) -> five.Signal | None:
        ad, c = ctx.atrd, ctx.c
        for x in self.armed:
            touched = ctx.low <= x.level + 0.25 * ad if x.side > 0 else ctx.h >= x.level - 0.25 * ad
            if touched and x.side * (c - x.level) > 0:
                self.armed.remove(x)
                plan = sr.Plan(
                    x.side, x.level - x.side * 0.75 * ad, None, 30 * sr.DAY_MS, trail_atr=3.0
                )
                return _signal(plan, ctx)
        return None


def w3_failed_break(ctx: SwingContext) -> five.Signal | None:
    if not ctx.four_close:
        return None
    _o4, h4, l4, c4 = ctx.bar4
    ad = ctx.atrd
    band = ctx.sigma_d * math.sqrt(3.0)
    for level in sorted(ctx.levels_d, key=lambda lv: abs(lv.price - c4)):
        lv = level.price
        if ctx.prev_close4 > lv and lv - ad < l4 < lv - 0.1 * ad and c4 > lv:
            plan = sr.Plan(1, l4 - 0.1 * ad, ctx.c * math.exp(1.5 * band), 3 * sr.DAY_MS)
            return _signal(plan, ctx)
        if ctx.prev_close4 < lv and lv + 0.1 * ad < h4 < lv + ad and c4 < lv:
            plan = sr.Plan(-1, h4 + 0.1 * ad, ctx.c * math.exp(-1.5 * band), 3 * sr.DAY_MS)
            return _signal(plan, ctx)
    return None


def w4_trend_pullback(ctx: SwingContext) -> five.Signal | None:
    a4, ad, c = ctx.atr4, ctx.atrd, ctx.c
    up = ctx.close_d > ctx.ema_d and ctx.ema_d > ctx.ema_d_5ago
    down = ctx.close_d < ctx.ema_d and ctx.ema_d < ctx.ema_d_5ago
    for level in ctx.levels_4h:
        lv = level.price
        if up and lv < c and ctx.low <= lv + 0.25 * a4 and c > ctx.o:
            return _signal(sr.Plan(1, c - 1.5 * ad, None, 5 * sr.DAY_MS), ctx)
        if down and lv > c and ctx.h >= lv - 0.25 * a4 and c < ctx.o:
            return _signal(sr.Plan(-1, c + 1.5 * ad, None, 5 * sr.DAY_MS), ctx)
    return None


def w5_volume_node(ctx: SwingContext) -> five.Signal | None:
    c = ctx.c
    band = ctx.sigma_d * math.sqrt(3.0)
    for price in sorted(ctx.nodes, key=lambda p: abs(p - c)):
        side = _rejection(ctx, price)
        if side == 0:
            continue
        plan = sr.Plan(side, c * math.exp(-side * band), c * math.exp(side * band), 3 * sr.DAY_MS)
        return _signal(plan, ctx)
    return None


# --- volume profile ----------------------------------------------------------


def volume_nodes(
    h1: sr.Bars, upto: int, bin_width: float, days: int = 30, top: int = 3
) -> list[float]:
    """The `top` highest local peaks of volume by price over the 1h bars before index `upto`.

    Each bar's volume is spread evenly over the bins from its low to its high.
    """
    first = max(0, upto - days * 24)
    lows, highs, vols = h1.low[first:upto], h1.h[first:upto], h1.v[first:upto]
    if len(lows) < 24 or not math.isfinite(bin_width) or bin_width <= 0:
        return []
    base = float(lows.min())
    nbins = int((float(highs.max()) - base) / bin_width) + 1
    hist = np.zeros(nbins + 2)
    lo_idx = ((lows - base) / bin_width).astype(np.int64) + 1
    hi_idx = ((highs - base) / bin_width).astype(np.int64) + 1
    for a, b, v in zip(lo_idx.tolist(), hi_idx.tolist(), vols.tolist(), strict=True):
        hist[a : b + 1] += v / (b - a + 1)
    peaks = [i for i in range(1, nbins + 1) if hist[i] > hist[i - 1] and hist[i] >= hist[i + 1]]
    peaks.sort(key=lambda i: -hist[i])
    return [base + (i - 1 + 0.5) * bin_width for i in peaks[:top]]


# --- the run ----------------------------------------------------------------


@dataclass
class SwingFrames:
    minutes: sr.Bars
    h1: sr.Bars
    h4: sr.Bars
    d1: sr.Bars
    atr4: np.ndarray
    atrd: np.ndarray
    ema_d: np.ndarray
    sigma_d: np.ndarray

    @classmethod
    def of(cls, minutes: sr.Bars) -> SwingFrames:
        h1, h4, d1 = sr.resample(minutes, 60), sr.resample(minutes, 240), sr.resample(minutes, 1440)
        returns = np.r_[0.0, np.diff(np.log(d1.c))]
        var = np.empty_like(returns)
        acc = float(np.var(returns[1:31])) if len(returns) > 31 else 0.0
        alpha = 2.0 / 31.0
        for i, r in enumerate(returns.tolist()):
            acc = alpha * r * r + (1.0 - alpha) * acc
            var[i] = acc
        return cls(minutes, h1, h4, d1, sr.atr(h4), sr.atr(d1), sr.ema(d1.c, 50), np.sqrt(var))


def swing_contexts(frames: SwingFrames, start_ms: int, end_ms: int) -> list[SwingContext]:
    """One context per 1h close in [start_ms, end_ms); books advance from the data's start."""
    h1, h4, d1 = frames.h1, frames.h4, frames.d1
    book_d = sr.LevelBook(sr.pivots(d1, 3), d1.close_ms, frames.atrd, 0.5, 90 * sr.DAY_MS)
    book_4 = sr.LevelBook(sr.pivots(h4, 3), h4.close_ms, frames.atr4, 0.5, 30 * sr.DAY_MS)
    nodes: list[float] = []
    nodes_day = -1
    out: list[SwingContext] = []
    closes = h1.close_ms
    for k in range(24, len(h1)):
        now = int(closes[k])
        if now >= end_ms:
            break
        book_d.advance(now)
        book_4.advance(now)
        i_d = sr.last_closed(d1.close_ms, now)
        i_4 = sr.last_closed(h4.close_ms, now)
        if i_d < 6 or i_4 < 1:
            continue
        atrd, atr4 = float(frames.atrd[i_d]), float(frames.atr4[i_4])
        if not (math.isfinite(atrd) and math.isfinite(atr4)):
            continue
        if i_d != nodes_day:
            nodes = volume_nodes(h1, k + 1, 0.1 * atrd)
            nodes_day = i_d
        if now < start_ms:
            continue
        out.append(
            SwingContext(
                now_ms=now,
                o=float(h1.o[k]),
                h=float(h1.h[k]),
                low=float(h1.low[k]),
                c=float(h1.c[k]),
                prev_closes=h1.c[k - 24 : k].tolist(),
                atr4=atr4,
                atrd=atrd,
                sigma_d=float(frames.sigma_d[i_d]),
                ema_d=float(frames.ema_d[i_d]),
                ema_d_5ago=float(frames.ema_d[i_d - 5]),
                close_d=float(d1.c[i_d]),
                prev_close_d=float(d1.c[i_d - 1]),
                day_close=now % sr.DAY_MS == 0,
                four_close=now % (4 * HOUR_MS) == 0,
                bar4=(float(h4.o[i_4]), float(h4.h[i_4]), float(h4.low[i_4]), float(h4.c[i_4])),
                prev_close4=float(h4.c[i_4 - 1]),
                levels_d=[
                    sr.Level(x.price, x.touches, x.born_ms, x.last_ms) for x in book_d.strong(2)
                ],
                levels_4h=[
                    sr.Level(x.price, x.touches, x.born_ms, x.last_ms) for x in book_4.strong(2)
                ],
                nodes=list(nodes),
            )
        )
    return out


def rules() -> list[tuple[str, str, SwingRule, Callable[[SwingContext], None] | None]]:
    w2 = W2Breakout()
    return [
        ("W1", "H-0358 daily/4h level bounce", w1_bounce, None),
        ("W2", "H-0359 daily breakout, 1h retest", w2, w2.arm),
        ("W3", "H-0360 4h failed break of a daily level", w3_failed_break, None),
        ("W4", "H-0361 daily-trend pullback to a 4h level", w4_trend_pullback, None),
        ("W5", "H-0362 volume-profile node bounce", w5_volume_node, None),
    ]


def passes(
    trades: Sequence[sr.Trade],
    control: Sequence[sr.Trade],
    start_ms: int,
    end_ms: int,
    primary: sr.Costs = PRIMARY,
) -> dict[str, bool]:
    """The cards' pre-registered discovery bar, every condition shown."""
    s = sr.summarise(trades, primary, start_ms, end_ms)
    x2 = sr.summarise(trades, primary.scaled(2.0, "x2"), start_ms, end_ms)
    gross = sr.summarise(trades, sr.GROSS, start_ms, end_ms)
    rand = sr.summarise(control, sr.GROSS, start_ms, end_ms)
    years = _by_year(trades, primary)
    checks = {
        "net_positive": s.mean_bps > 0,
        "both_halves": s.first_half_bps > 0 and s.second_half_bps > 0,
        "net_positive_2x": x2.mean_bps > 0,
        "three_of_five_years": sum(
            1 for y in ("2021", "2022", "2023", "2024", "2025") if years.get(y, [0, 0.0])[1] > 0
        )
        >= 3,
        "beats_random_gross": gross.mean_bps > rand.mean_bps,
    }
    checks["pass"] = all(checks.values())
    return checks


def _by_year(trades: Sequence[sr.Trade], costs: sr.Costs) -> dict[str, list[float]]:
    buckets: dict[str, list[float]] = {}
    for t in trades:
        year = str(datetime.fromtimestamp(t.entry_ms / 1000, tz=UTC).year)
        buckets.setdefault(year, []).append(t.net(costs))
    return {y: [len(v), round(float(np.mean(v)) * 1e4, 1)] for y, v in sorted(buckets.items())}


def _period(
    frames: SwingFrames, market: sr.Market, start_ms: int, end_ms: int, out_dir: Path, tag: str
) -> dict[str, object]:
    ctxs = swing_contexts(frames, start_ms, end_ms)
    report: dict[str, object] = {}
    for key, title, rule, pre in rules():
        fills = five.run_rule(rule, ctxs, market, pre, MIN_DISTANCE, MIN_DISTANCE)
        trades = [f.trade for f in fills]
        control = five.random_control(fills, ctxs, market, SEED + int(key[1]))
        fresh = {k: (r, p) for k, _t, r, p in rules()}[key]
        report[key] = {
            "title": title,
            "by_cost": {
                cs.name: asdict(sr.summarise(trades, cs, start_ms, end_ms)) for cs in COSTS
            },
            "random_entry_same_exits_gross": asdict(
                sr.summarise(control, sr.GROSS, start_ms, end_ms)
            ),
            "by_year_primary_bps": _by_year(trades, PRIMARY),
            "exits": five.exit_reasons(trades),
            "signals_forward_gross_bps": five.event_study(
                _armed(*fresh), ctxs, market, HORIZONS_MIN
            ),
            "discovery_bar": passes(trades, control, start_ms, end_ms),
        }
        five.write_trades(out_dir / f"{tag}_{key}_trades.csv", trades)
    return report


def _armed(rule: SwingRule, pre: Callable[[SwingContext], None] | None) -> SwingRule:
    if pre is None:
        return rule

    def both(ctx: SwingContext) -> five.Signal | None:
        pre(ctx)
        return rule(ctx)

    return both


def run(minutes: sr.Bars, out_dir: Path) -> dict[str, object]:
    frames = SwingFrames.of(minutes)
    market = sr.Market.of(minutes, frames.h4)
    check = five.Window.last_year(minutes)
    discovery_ms = sr.utc_ms(DISCOVERY_FROM)
    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "bars_1m": len(minutes),
        "data_utc": [five.utc_day(int(minutes.t[0])), five.utc_day(int(minutes.t[-1]))],
        "discovery_utc": [five.utc_day(discovery_ms), five.utc_day(check.start_ms)],
        "check_utc": [five.utc_day(check.start_ms), five.utc_day(check.end_ms)],
        "buy_and_hold": {
            "discovery": _hold(frames, discovery_ms, check.start_ms),
            "check": _hold(frames, check.start_ms, check.end_ms),
        },
        "discovery": _period(frames, market, discovery_ms, check.start_ms, out_dir, "discovery"),
        "check": _period(frames, market, check.start_ms, check.end_ms, out_dir, "check"),
    }
    (out_dir / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def _hold(frames: SwingFrames, start_ms: int, end_ms: int) -> float:
    h1 = frames.h1
    first = int(np.searchsorted(h1.close_ms, start_ms))
    last = int(np.searchsorted(h1.close_ms, end_ms)) - 1
    return float(h1.c[last] / h1.c[first] - 1.0)


def merge(parts: Sequence[sr.Bars]) -> sr.Bars:
    """Several minute files as one series, later files winning a shared minute."""
    t = np.concatenate([p.t for p in parts])
    order = np.argsort(t, kind="stable")
    t = t[order]
    keep = np.r_[t[1:] != t[:-1], True]  # the last of each run of equal minutes
    pick = order[keep]

    def col(name: str) -> np.ndarray:
        return np.concatenate([getattr(p, name) for p in parts])[pick]

    return sr.Bars(t[keep], col("o"), col("h"), col("low"), col("c"), col("v"), sr.MINUTE_MS)


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="exported minute files, oldest first"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-sr-swing"))
    args = parser.parse_args()
    minutes = merge([sr.load_csv(p) for p in args.csv])
    report = run(minutes, args.out)
    print(json.dumps(report, indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
