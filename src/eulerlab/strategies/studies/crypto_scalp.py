"""Five BTC minute-level scalping rules, check year first (research 235, H-0370 to H-0374).

| Card | Rule | Exit |
|---|---|---|
| C1 H-0370 | 1m bar of 5 sigma on 5x volume: fade | back to the bar's open, stop 1x the move, 15 min |
| C2 H-0371 | 1m bar of 4x range closing at its extreme on 3x volume: follow | 2R, stop the bar's other end, 30 min |
| C3 H-0372 | 2-sigma first minute of a quarter hour: follow | stop the bar's other end, end of the quarter |
| C4 H-0373 | 1m close 3 sd from its 20-minute mean: resting limit order to fade | the mean, stop 2x, 15 min |
| C5 H-0374 | 2.5-sigma first five minutes of a UTC hour: follow | stop the range's other end, end of the hour |

Step 1 runs every card on the check year (the last 365 days); step 2 runs
2021-2025 only for cards net positive at their primary cost. The operator
asked for 1 h and 4 h holds if nothing works: step 3 re-runs every card's
entry with those holds (stop 1.5 x the 1h ATR, no target) through steps 1
and 2. `make crypto-scalp CSV="old new"` runs all of it.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
from collections.abc import Callable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol, overload

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_reversion as rev
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import crypto_sr_swing as swing

MINUTE_MS = sr.MINUTE_MS
HOUR_MS = 3_600_000
MIN_STOP = 0.0010
MIN_TARGET = 0.0015
MAKER_WAIT_MIN = 3
SEED = 235
HORIZONS_MIN = (1, 5, 15, 60, 240)
# ASSUMPTION: A-187. Maker entry (0.0236% with GST), taker exit (0.059%):
# 0.0413% a side on average; 0.5 bp slippage on average, 2 bp on stops.
MAKER_IN_TAKER_OUT = sr.Costs("delta maker in, taker out", 0.000413, 0.00005, 0.0002, 0.0003)
COSTS = (*swing.COSTS, MAKER_IN_TAKER_OUT)

Tick = rev.Tick
Signal = five.Signal
Rule = Callable[[Tick], Signal | None]


@dataclass
class Minutes:
    """The 1-minute arrays every card reads, each value known at that minute's close."""

    bars: sr.Bars
    r: np.ndarray
    sigma1: np.ndarray
    vol60: np.ndarray
    range60: np.ndarray
    sma20: np.ndarray
    sd20: np.ndarray
    h1: sr.Bars
    atr1h: np.ndarray

    @classmethod
    def of(cls, minutes: sr.Bars) -> Minutes:
        r = np.log(minutes.c / minutes.o)
        rng = minutes.h - minutes.low
        h1 = sr.resample(minutes, 60)
        return cls(
            minutes,
            r,
            rev._rolling_std(r, 1440, shift=1),
            _rolling_mean(minutes.v, 60, shift=1),
            _rolling_mean(rng, 60, shift=1),
            _rolling_mean(minutes.c, 20, shift=0),
            rev._rolling_std(minutes.c, 20, shift=0),
            h1,
            sr.atr(h1),
        )

    def tick(self, i: int) -> Tick:
        return Tick(int(self.bars.close_ms[i]), float(self.bars.c[i]), "1m", i)

    def atr1h_at(self, now_ms: int) -> float:
        k = sr.last_closed(self.h1.close_ms, now_ms)
        return float(self.atr1h[k]) if k >= 0 else math.nan


def _rolling_mean(x: np.ndarray, n: int, shift: int) -> np.ndarray:
    """Mean of x over the n values ending `shift` bars before each index (NaN until full)."""
    c = np.r_[0.0, np.cumsum(x)]
    out = np.full(len(x), np.nan)
    end = np.arange(len(x)) + 1 - shift
    good = end - n >= 0
    out[good] = (c[end[good]] - c[end[good] - n]) / n
    return out


class HasTicks(Protocol):
    def tick(self, i: int) -> Tick: ...


class MinuteTicks(Sequence[Tick]):
    """Every minute close in a window, built on demand (the random control samples from it)."""

    def __init__(self, m: HasTicks, lo: int, hi: int) -> None:
        self.m, self.lo, self.hi = m, lo, hi

    def __len__(self) -> int:
        return self.hi - self.lo

    @overload
    def __getitem__(self, i: int) -> Tick: ...
    @overload
    def __getitem__(self, i: slice) -> Sequence[Tick]: ...
    def __getitem__(self, i: int | slice) -> Tick | Sequence[Tick]:
        if isinstance(i, slice):
            return [self.m.tick(j) for j in range(self.lo, self.hi)[i]]
        return self.m.tick(self.lo + i)

    def __iter__(self) -> Iterator[Tick]:
        return (self.m.tick(j) for j in range(self.lo, self.hi))


def _plan(side: int, stop: float, target: float | None, minutes: int, c: float) -> Signal:
    return Signal(sr.Plan(side, stop, target, minutes * MINUTE_MS), c, 0.0)


# --- candidate minutes (vectorised) and the rules that turn them into plans --


def c1_candidates(m: Minutes) -> np.ndarray:
    with np.errstate(invalid="ignore"):
        hit = (np.abs(m.r) >= 5 * m.sigma1) & (m.bars.v >= 5 * m.vol60)
    return np.flatnonzero(hit)


def c1_spike_fade(m: Minutes) -> Rule:
    b = m.bars

    def rule(t: Tick) -> Signal:
        i = t.k
        side = -1 if b.c[i] > b.o[i] else 1
        span = abs(b.c[i] - b.o[i])
        return _plan(side, t.c - side * span, float(b.o[i]), 15, t.c)

    return rule


def c2_candidates(m: Minutes) -> np.ndarray:
    b = m.bars
    rng = b.h - b.low
    with np.errstate(invalid="ignore", divide="ignore"):
        pos = (b.c - b.low) / np.where(rng > 0, rng, np.nan)
        hit = (rng >= 4 * m.range60) & (b.v >= 3 * m.vol60) & ((pos >= 0.8) | (pos <= 0.2))
    return np.flatnonzero(hit)


def c2_expansion(m: Minutes) -> Rule:
    b = m.bars

    def rule(t: Tick) -> Signal:
        i = t.k
        side = 1 if (b.c[i] - b.low[i]) >= 0.8 * (b.h[i] - b.low[i]) else -1
        stop = float(b.low[i] if side > 0 else b.h[i])
        return _plan(side, stop, t.c + side * 2 * abs(t.c - stop), 30, t.c)

    return rule


def c3_candidates(m: Minutes) -> np.ndarray:
    first = m.bars.t % (15 * MINUTE_MS) == 0
    with np.errstate(invalid="ignore"):
        hit = first & (np.abs(m.r) >= 2 * m.sigma1)
    return np.flatnonzero(hit)


def c3_quarter_hour(m: Minutes) -> Rule:
    b = m.bars

    def rule(t: Tick) -> Signal:
        i = t.k
        side = 1 if b.c[i] > b.o[i] else -1
        stop = float(b.low[i] if side > 0 else b.h[i])
        return _plan(side, stop, None, 14, t.c)

    return rule


def c4_candidates(m: Minutes) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        z = (m.bars.c - m.sma20) / m.sd20
        far = np.abs(m.bars.c / m.sma20 - 1.0) >= 0.0015
        hit = (np.abs(z) >= 3) & far
    return np.flatnonzero(hit)


def c4_maker(m: Minutes) -> Rule:
    def rule(t: Tick) -> Signal:
        mean = float(m.sma20[t.k])
        side = 1 if t.c < mean else -1
        return _plan(side, t.c - side * 2 * abs(mean - t.c), mean, 15, t.c)

    return rule


def c5_candidates(m: Minutes) -> np.ndarray:
    b = m.bars
    fifth = np.flatnonzero(b.t % HOUR_MS == 4 * MINUTE_MS)
    fifth = fifth[fifth >= 4]
    whole = b.t[fifth - 4] == b.t[fifth] - 4 * MINUTE_MS  # the hour's first 5 minutes all present
    fifth = fifth[whole]
    move = np.log(b.c[fifth] / b.o[fifth - 4])
    with np.errstate(invalid="ignore"):
        keep = np.abs(move) >= 2.5 * m.sigma1[fifth] * math.sqrt(5)
    return np.asarray(fifth[keep], dtype=np.int64)


def c5_hour_open(m: Minutes) -> Rule:
    b = m.bars

    def rule(t: Tick) -> Signal:
        i = t.k
        side = 1 if b.c[i] > b.o[i - 4] else -1
        lo, hi = float(b.low[i - 4 : i + 1].min()), float(b.h[i - 4 : i + 1].max())
        return _plan(side, lo if side > 0 else hi, None, 55, t.c)

    return rule


@dataclass(frozen=True)
class Card:
    key: str
    title: str
    candidates: Callable[[Minutes], np.ndarray]
    rule: Callable[[Minutes], Rule]
    maker: bool = False

    @property
    def primary(self) -> sr.Costs:
        return MAKER_IN_TAKER_OUT if self.maker else sr.DELTA_TAKER


CARDS = (
    Card("C1", "H-0370 one-minute spike fade", c1_candidates, c1_spike_fade),
    Card("C2", "H-0371 one-minute range expansion", c2_candidates, c2_expansion),
    Card("C3", "H-0372 quarter-hour first minute", c3_candidates, c3_quarter_hour),
    Card("C4", "H-0373 maker micro-reversion", c4_candidates, c4_maker, maker=True),
    Card("C5", "H-0374 hour-open momentum", c5_candidates, c5_hour_open),
)


def held(m: Minutes, rule: Rule, hours: int) -> Rule:
    """Step 3: the card's entry and side, stop 1.5 x the 1h ATR, no target, a fixed hold."""

    def wrapped(t: Tick) -> Signal | None:
        s = rule(t)
        a = m.atr1h_at(t.now_ms)
        if s is None or not math.isfinite(a):
            return None
        return _plan(s.plan.side, t.c - s.plan.side * 1.5 * a, None, hours * 60, t.c)

    return wrapped


# --- fills -------------------------------------------------------------------


def maker_fill(market: sr.Market, plan: sr.Plan, limit: float, start: int) -> sr.Trade | None:
    """A resting limit at `limit`, live MAKER_WAIT_MIN minutes from `start`, filled only on a trade-through.

    In the fill minute only the stop can trigger (the target may have printed
    before the fill); the walk proper starts at the next minute.
    """
    n = len(market.t)
    side = plan.side
    for j in range(start, min(start + MAKER_WAIT_MIN, n)):
        through = market.low[j] < limit if side > 0 else market.h[j] > limit
        if not through:
            continue
        fill_ms = market.t[j]
        hit_stop = market.low[j] <= plan.stop if side > 0 else market.h[j] >= plan.stop
        if hit_stop:
            return sr.Trade(side, fill_ms, limit, fill_ms + MINUTE_MS, plan.stop, "stop", True)
        held_ms = plan.hold_ms - MINUTE_MS
        rest = sr.walk(market, dataclasses.replace(plan, hold_ms=held_ms), j + 1)
        if rest is None:
            return None
        return dataclasses.replace(rest, entry_ms=fill_ms, entry=limit)
    return None


def run_maker(rule: Rule, ticks: Sequence[Tick], market: sr.Market) -> list[five.Fill]:
    """One position at a time; an unfilled order frees the book when it expires."""
    fills: list[five.Fill] = []
    busy_until = 0
    for t in ticks:
        if t.now_ms < busy_until:
            continue
        signal = rule(t)
        if signal is None or not five._accept(signal.plan, t.c, MIN_STOP, MIN_TARGET):
            continue
        trade = maker_fill(market, signal.plan, t.c, market.minute_at(t.now_ms))
        if trade is None:
            busy_until = t.now_ms + MAKER_WAIT_MIN * MINUTE_MS
            continue
        fills.append(five.Fill(trade, signal))
        busy_until = trade.exit_ms
    return fills


# --- steps -------------------------------------------------------------------


def _card_rule(m: Minutes, card: Card, variant: str) -> Rule:
    rule = card.rule(m)
    return rule if variant == "scalp" else held(m, rule, int(variant.rstrip("h")))


def evaluate(
    m: Minutes, market: sr.Market, card: Card, variant: str, start_ms: int, end_ms: int, out: Path
) -> dict[str, object]:
    close = m.bars.close_ms
    lo, hi = (int(x) for x in np.searchsorted(close, [start_ms, end_ms]))
    idx = card.candidates(m)
    ticks = [m.tick(int(i)) for i in idx[(idx >= lo) & (idx < hi)]]
    rule = _card_rule(m, card, variant)
    maker = card.maker and variant == "scalp"
    primary = card.primary if variant == "scalp" else sr.DELTA_TAKER
    if maker:
        fills = run_maker(rule, ticks, market)
    else:
        fills = five.run_rule(rule, ticks, market, None, MIN_STOP, MIN_TARGET)
    trades = [f.trade for f in fills]
    salt = sum(map(ord, card.key + variant))
    control = five.random_control(fills, MinuteTicks(m, lo, hi), market, SEED + salt)
    tag = f"{variant}_{card.key}_{five.utc_day(start_ms)}"
    five.write_trades(out / f"{tag}_trades.csv", trades)
    return {
        "title": card.title,
        "primary": primary.name,
        "signals": len(ticks),
        "by_cost": {cs.name: asdict(sr.summarise(trades, cs, start_ms, end_ms)) for cs in COSTS},
        "random_entry_same_exits_gross": asdict(sr.summarise(control, sr.GROSS, start_ms, end_ms)),
        "by_year_primary_bps": swing._by_year(trades, primary),
        "exits": five.exit_reasons(trades),
        "signals_forward_gross_bps": five.event_study(rule, ticks, market, HORIZONS_MIN),
        "bar": swing.passes(trades, control, start_ms, end_ms, primary),
    }


def _positive(step: dict[str, dict[str, object]]) -> set[str]:
    keep: set[str] = set()
    for key, v in step.items():
        by_cost = v["by_cost"]
        assert isinstance(by_cost, dict)
        if by_cost[str(v["primary"])]["mean_bps"] > 0:
            keep.add(key)
    return keep


def variant_steps(
    m: Minutes, market: sr.Market, variant: str, check: five.Window, disc_ms: int, out: Path
) -> dict[str, object]:
    first = {
        c.key: evaluate(m, market, c, variant, check.start_ms, check.end_ms, out) for c in CARDS
    }
    positive = _positive(first)
    second = {
        c.key: evaluate(m, market, c, variant, disc_ms, check.start_ms, out)
        for c in CARDS
        if c.key in positive
    }
    passed = sorted(k for k, v in second.items() if v["bar"]["pass"])  # type: ignore[index]
    return {
        "step1_check_year": first,
        "step2_positive_in_check": sorted(positive),
        "step2_discovery": second,
        "passed": passed,
    }


def run(minutes: sr.Bars, out: Path) -> dict[str, object]:
    m = Minutes.of(minutes)
    market = sr.Market.of(minutes, m.h1)
    check = five.Window.last_year(minutes)
    disc_ms = sr.utc_ms(swing.DISCOVERY_FROM)
    out.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "check_utc": [five.utc_day(check.start_ms), five.utc_day(check.end_ms)],
        "discovery_utc": [five.utc_day(disc_ms), five.utc_day(check.start_ms)],
    }
    scalp = variant_steps(m, market, "scalp", check, disc_ms, out)
    report["scalp"] = scalp
    if not scalp["passed"]:
        for variant in ("1h", "4h"):
            report[f"hold_{variant}"] = variant_steps(m, market, variant, check, disc_ms, out)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="minute files, oldest first"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-scalp"))
    args = parser.parse_args()
    report = run(swing.merge([sr.load_csv(p) for p in args.csv]), args.out)
    print(json.dumps(report, indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
