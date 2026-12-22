"""Three crypto rules held inside Delta's free-close window (research 238, H-0376, H-0377, H-0379).

| Card | Rule | Hold |
|---|---|---|
| N2 H-0376 | 5m bar of 1.5%+ on 5x volume (H-0366's entry): fade | 29 min ETH, 14 min others |
| N3 H-0377 | Large 16:00-16:30 New York move: fade | 29 min, no stop |
| N5 H-0379 | BTC jumps over 3 minutes, a coin has not followed: follow BTC | 14 min, stop 1.5x 1h ATR |

Delta waives the closing fee on a future closed within 30 minutes (BTC, ETH)
or 15 minutes (others), so every rule is out before that.

Step 0 measures the mean raw move of every signal at the card's hold. A card
goes on only if that beats the offer round trip and random entries. Step 1
backtests the check year; step 2 runs 2021-2025 only if step 1 is net
positive. `make crypto-fast-window DIR=folder` runs all of it.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_reversion as rev
from eulerlab.strategies.studies import crypto_scalp as scalp
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import crypto_sr_swing as swing

MINUTE_MS = sr.MINUTE_MS
NEW_YORK = ZoneInfo("America/New_York")
SEED = 238
CONTROL_DRAWS = 20
HORIZONS_MIN = (1, 5, 14, 29, 60, 240)
FREE_CLOSE_MIN = {"BTCUSDT": 29, "ETHUSDT": 29}
OTHER_FREE_CLOSE_MIN = 14
# ASSUMPTION: A-188. Delta's Scalper Offer: taker in (0.059% with GST), no fee to
# close inside the window, so half the taker fee a side. It may have ended.
OFFER = sr.Costs("delta scalper offer", 0.000295, 0.0001, 0.0002, 0.0003)
OFFER_ROUND_TRIP_BPS = (2 * OFFER.fee + 2 * OFFER.slip) * 1e4
COSTS = (sr.GROSS, OFFER, sr.DELTA_TAKER, sr.DELTA_TAKER.scaled(2.0, "delta taker x2"))
NO_STOP = 0.5

Entries = list[tuple[scalp.Tick, five.Signal]]


def hold_minutes(symbol: str) -> int:
    return FREE_CLOSE_MIN.get(symbol, OTHER_FREE_CLOSE_MIN)


def _signal(side: int, stop: float, minutes: int, close: float) -> five.Signal:
    return five.Signal(sr.Plan(side, stop, None, minutes * MINUTE_MS), close, 0.0)


# --- N2: flush fade ----------------------------------------------------------


def flush_entries(symbol: str, minutes: sr.Bars) -> Entries:
    """H-0366's entry and stop, unchanged; its target dropped and its hold shortened."""
    frames = rev.Frames.of(minutes)
    rule = rev.r3_flush(frames)
    out: Entries = []
    m5 = frames.m5
    big = np.abs(m5.c / m5.o - 1.0) >= 0.0149  # a cheap first cut; the rule decides
    for k in np.flatnonzero(big).tolist():
        tick = rev.Tick(int(m5.t[k]) + m5.width_ms, float(m5.c[k]), "5m", k)
        found = rule(tick)
        if found is not None:
            plan = found.plan
            out.append((tick, _signal(plan.side, plan.stop, hold_minutes(symbol), tick.c)))
    return out


# --- N3: the last half-hour before the CME break -----------------------------


def close_reversal_entries(minutes: sr.Bars) -> Entries:
    """Fade the 16:00-16:30 New York move when it is 1.5x its own 60-day spread or more."""
    at = {int(t): i for i, t in enumerate(minutes.t.tolist())}
    day = datetime.fromtimestamp(int(minutes.t[0]) / 1000, tz=UTC).date()
    last = datetime.fromtimestamp(int(minutes.t[-1]) / 1000, tz=UTC).date()
    moves: list[float] = []
    out: Entries = []
    while day <= last:
        start = datetime.combine(day, time(16, 0), tzinfo=NEW_YORK)
        first = at.get(int(start.timestamp() * 1000))
        final = at.get(int(start.timestamp() * 1000) + 29 * MINUTE_MS)
        day += timedelta(days=1)
        if first is None or final is None:
            continue
        move = math.log(float(minutes.c[final]) / float(minutes.o[first]))
        past = moves[-60:]
        moves.append(move)
        if len(past) < 60 or abs(move) < 1.5 * float(np.std(past, ddof=1)):
            continue
        close = float(minutes.c[final])
        side = -1 if move > 0 else 1
        tick = scalp.Tick(int(minutes.t[final]) + MINUTE_MS, close, "1m", final)
        out.append((tick, _signal(side, close * (1 - side * NO_STOP), 29, close)))
    return out


# --- N5: coins that lag a BTC jump -------------------------------------------


def _window_sums(x: np.ndarray, n: int, skip: int) -> np.ndarray:
    """Sum of x over the n values ending `skip` bars before each index (NaN until full)."""
    c = np.r_[0.0, np.cumsum(x)]
    end = np.arange(len(x)) + 1 - skip
    out = np.full(len(x), np.nan)
    good = end - n >= 0
    out[good] = c[end[good]] - c[end[good] - n]
    return out


def align(a: sr.Bars, b: sr.Bars) -> tuple[sr.Bars, sr.Bars]:
    """Both series on the minutes they share."""
    _, ia, ib = np.intersect1d(a.t, b.t, assume_unique=True, return_indices=True)

    def take(x: sr.Bars, i: np.ndarray) -> sr.Bars:
        return sr.Bars(x.t[i], x.o[i], x.h[i], x.low[i], x.c[i], x.v[i], x.width_ms)

    return take(a, ia), take(b, ib)


def laggard_entries(btc: sr.Bars, coin: sr.Bars) -> Entries:
    """BTC moved 4 sigma in 3 minutes and the coin is 15 bps or more behind its beta."""
    btc, coin = align(btc, coin)
    n, span = 1440, 3
    x = np.log(btc.c / btc.o)
    y = np.log(coin.c / coin.o)
    sx, sy, sxx, sxy = (_window_sums(v, n, span) for v in (x, y, x * x, x * y))
    var = sxx / n - (sx / n) ** 2
    with np.errstate(invalid="ignore", divide="ignore"):
        beta = (sxy / n - (sx / n) * (sy / n)) / var
        sigma = np.sqrt(np.maximum(var, 0.0))
        jump, own = _window_sums(x, span, 0), _window_sums(y, span, 0)
        side = np.sign(jump)
        lag = side * (beta * jump - own)
        whole = np.r_[
            np.full(span - 1, False), btc.t[span - 1 :] - btc.t[: -(span - 1)] == 2 * MINUTE_MS
        ]
        hit = whole & (np.abs(jump) >= 4 * sigma * math.sqrt(span)) & (beta > 0) & (lag >= 0.0015)
    h1 = sr.resample(coin, 60)
    h1_close, atr = h1.close_ms, sr.atr(h1)
    out: Entries = []
    for i in np.flatnonzero(hit).tolist():
        now, close = int(coin.t[i]) + MINUTE_MS, float(coin.c[i])
        k = sr.last_closed(h1_close, now)
        width = float(atr[k]) if k >= 0 else math.nan
        if math.isfinite(width):
            s = int(side[i])
            tick = scalp.Tick(now, close, "1m", i)
            out.append((tick, _signal(s, close - s * 1.5 * width, OTHER_FREE_CLOSE_MIN, close)))
    return out


# --- steps -------------------------------------------------------------------


@dataclass
class Coin:
    symbol: str
    minutes: sr.Bars
    market: sr.Market

    @classmethod
    def of(cls, symbol: str, minutes: sr.Bars) -> Coin:
        return cls(symbol, minutes, sr.Market.of(minutes, sr.resample(minutes, 60)))

    def tick(self, i: int) -> scalp.Tick:
        return scalp.Tick(int(self.minutes.t[i]) + MINUTE_MS, float(self.minutes.c[i]), "1m", i)

    def closes(self, start_ms: int, end_ms: int) -> scalp.MinuteTicks:
        lo, hi = (int(i) for i in np.searchsorted(self.minutes.close_ms, [start_ms, end_ms]))
        return scalp.MinuteTicks(self, lo, hi)


@dataclass(frozen=True)
class Card:
    key: str
    title: str
    coins: tuple[str, ...]
    entries: Callable[[str, Mapping[str, Coin]], Entries]


ALTS = ("ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT")
CARDS = (
    Card("N2", "H-0376 flush fade", ALTS, lambda s, c: flush_entries(s, c[s].minutes)),
    Card(
        "N3",
        "H-0377 New York close reversal",
        ("BTCUSDT", "ETHUSDT"),
        lambda s, c: close_reversal_entries(c[s].minutes),
    ),
    Card(
        "N5",
        "H-0379 BTC jump laggards",
        ALTS,
        lambda s, c: laggard_entries(c["BTCUSDT"].minutes, c[s].minutes),
    ),
)


def _moves(coin: Coin, entries: Entries, minutes: int | None) -> list[float]:
    """Side-signed move from the next open, overlapping signals included, no stop, no cost."""
    n, out = len(coin.market.t), []
    for tick, signal in entries:
        start = coin.market.minute_at(tick.now_ms)
        hold = minutes if minutes is not None else signal.plan.hold_ms // MINUTE_MS
        end = start + hold - 1
        if end < n:
            out.append(signal.plan.side * (coin.market.c[end] / coin.market.o[start] - 1.0))
    return out


def _stats(values: Sequence[float]) -> dict[str, float]:
    if len(values) < 2:
        return {"n": len(values), "bps": 0.0, "t": 0.0}
    arr = np.asarray(values)
    sd = float(arr.std(ddof=1))
    return {
        "n": len(values),
        "bps": round(float(arr.mean()) * 1e4, 1),
        "t": round(float(arr.mean()) / sd * math.sqrt(len(arr)), 2) if sd else 0.0,
    }


def raw_move(
    coins: Mapping[str, Coin],
    found: Mapping[str, Entries],
    ticks: Mapping[str, Sequence[scalp.Tick]],
) -> dict[str, object]:
    """Step 0: do the signals, before any exit rule, move further than the trade costs?"""
    rng = random.Random(SEED)
    at_hold: list[float] = []
    control: list[float] = []
    for s, entries in found.items():
        at_hold += _moves(coins[s], entries, None)
        for _ in range(CONTROL_DRAWS):
            drawn = [(rng.choice(ticks[s]), signal) for _tick, signal in entries]
            control += _moves(coins[s], drawn, None)
    signal, rand = _stats(at_hold), _stats(control)
    return {
        "at_hold": signal,
        "random_entries": rand,
        "by_coin": {s: _stats(_moves(coins[s], e, None)) for s, e in found.items()},
        "by_horizon": {
            f"{h}m": _stats([m for s, e in found.items() for m in _moves(coins[s], e, h)])
            for h in HORIZONS_MIN
        },
        "needs_bps": round(OFFER_ROUND_TRIP_BPS, 1),
        "pass": signal["bps"] > OFFER_ROUND_TRIP_BPS and signal["bps"] > rand["bps"],
    }


def backtest(
    coins: Mapping[str, Coin],
    found: Mapping[str, Entries],
    ticks: Mapping[str, Sequence[scalp.Tick]],
    start_ms: int,
    end_ms: int,
) -> dict[str, object]:
    """One position a coin at a time; coins pooled in time order."""
    trades: list[sr.Trade] = []
    control: list[sr.Trade] = []
    by_coin: dict[str, object] = {}
    for number, (s, entries) in enumerate(found.items()):
        plans = dict(entries)
        fills = five.run_rule(plans.get, list(plans), coins[s].market, None, scalp.MIN_STOP, 0.0)
        mine = [f.trade for f in fills]
        trades += mine
        control += five.random_control(fills, ticks[s], coins[s].market, SEED + number)
        by_coin[s] = asdict(sr.summarise(mine, OFFER, start_ms, end_ms))
    trades.sort(key=lambda t: t.entry_ms)
    return {
        "by_cost": {c.name: asdict(sr.summarise(trades, c, start_ms, end_ms)) for c in COSTS},
        "random_gross": asdict(sr.summarise(control, sr.GROSS, start_ms, end_ms)),
        "by_coin_offer": by_coin,
        "by_year_offer": swing._by_year(trades, OFFER),
        "exits": five.exit_reasons(trades),
        "worst_trade_bps": round(min((t.gross for t in trades), default=0.0) * 1e4, 1),
        "net_positive_offer": sr.summarise(trades, OFFER, start_ms, end_ms).mean_bps > 0,
        "bar_offer": swing.passes(trades, control, start_ms, end_ms, OFFER),
        "bar_normal": swing.passes(trades, control, start_ms, end_ms, sr.DELTA_TAKER),
    }


def _within(entries: Entries, start_ms: int, end_ms: int) -> Entries:
    return [e for e in entries if start_ms <= e[0].now_ms < end_ms]


def run(bars: Mapping[str, sr.Bars], out: Path) -> dict[str, object]:
    coins = {s: Coin.of(s, b) for s, b in bars.items()}
    check = five.Window.last_year(coins["BTCUSDT"].minutes)
    disc_ms = sr.utc_ms(swing.DISCOVERY_FROM)
    windows = {
        "check": (check.start_ms, check.end_ms),
        "discovery": (disc_ms, check.start_ms),
    }
    ticks = {
        name: {s: c.closes(lo, hi) for s, c in coins.items()} for name, (lo, hi) in windows.items()
    }
    report: dict[str, object] = {
        name: [five.utc_day(lo), five.utc_day(hi)] for name, (lo, hi) in windows.items()
    }
    for card in CARDS:
        whole = {s: card.entries(s, coins) for s in card.coins}
        steps: dict[str, object] = {"title": card.title}
        lo, hi = windows["check"]
        found = {s: _within(e, lo, hi) for s, e in whole.items()}
        step0 = raw_move(coins, found, ticks["check"])
        steps["step0_raw_move"] = step0
        if step0["pass"]:
            step1 = backtest(coins, found, ticks["check"], lo, hi)
            steps["step1_check_year"] = step1
            if step1["net_positive_offer"]:
                lo, hi = windows["discovery"]
                found = {s: _within(e, lo, hi) for s, e in whole.items()}
                steps["step2_raw_move"] = raw_move(coins, found, ticks["discovery"])
                steps["step2_discovery"] = backtest(coins, found, ticks["discovery"], lo, hi)
        report[card.key] = steps
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of crypto_SYMBOL.csv.gz")
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-fast-window"))
    args = parser.parse_args()
    symbols = ("BTCUSDT", *ALTS)
    report = run({s: sr.load_csv(args.dir / f"crypto_{s}.csv.gz") for s in symbols}, args.out)
    print(json.dumps(report, indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
