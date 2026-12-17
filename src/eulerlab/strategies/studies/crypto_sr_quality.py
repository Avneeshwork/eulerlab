"""How good are support/resistance levels? Seven ways to draw them, scored against shuffled prices (research 233).

Rounds 1 and 2 (research 231, 232) traded levels and lost. This study asks the
question the papers ask first: does price respect a level more often than
chance, and is the move after a touch large enough to pay for a trade?

### The test (Garzarelli et al. 2014; Chung and Bellotti 2021)

Prices are sampled every `scale` minutes (the last 1-minute close of each
bucket). A level of price L has a zone L +/- w, where w is the mean absolute
change per bar over the previous day, Chung and Bellotti's gamma. From the
moment the level is known, the path is read as a sequence of states: above
the zone, inside it, below it. Each visit to the zone ends either on the side
it came from (a bounce) or on the other side (a break, which ends the level).
A bar that jumps across the zone in one step is a break. A level lives one
day (one week at the 60-minute scale) unless broken first.

For each exit we record `b_prev`, the level's bounces before it, so
p(bounce | b_prev) can be compared with the same estimate on a **null**: the
same prices with their 1-minute returns shuffled within each UTC day (volume
moves with its return), which keeps each day's volatility and destroys any
memory. The economic test is the move after a zone entry, in the bounce
direction (up from support, down from resistance), at 15, 60 and 240 minutes,
in bps, with t-statistics clustered by day.

### The seven level methods (all causal)

- `M1 window extreme` — Chung and Bellotti: a bar that is the lowest (highest)
  of the previous 60 bars and the next 3; known 3 bars later.
- `M2 swing pivot` — a fractal: the extreme of 3 bars each side; known 3 later.
- `M3 kernel extreme` — Lo, Mamaysky and Wang (2000): extrema of a Gaussian
  kernel smooth (sigma 3 bars, centred, so known 12 bars later), placed at the
  raw extreme within 3 bars.
- `M4 volume node` — the three highest peaks of volume at price over the last
  day (week at 60 minutes), rebuilt every 24 bars.
- `M5 round 1000` — Osler (2003), Urquhart (2017): multiples of 1,000 USD
  within 5% of price, re-issued each UTC day.
- `M6 prior day/week` — the previous UTC day's high, low and open and the
  previous week's high and low, issued at 00:00 UTC.
- `M7 time node` — as M4 but weighted by time at price (market profile).

Discovery only: 2021-10-01 to 2025-12-14. The last year is not read here.
"""

from __future__ import annotations

import argparse
import json
import math
from array import array
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import crypto_sr_swing as swing

F64 = NDArray[np.float64]
I64 = NDArray[np.int64]

SCALES_MIN = (1, 5, 15, 60)
HORIZONS_MIN = (15, 60, 240)
SEED = 233
WINDOW = 60
K = 3
TOP_NODES = 3
NODE_EVERY = 24
B_PREV_CAP = 3


@dataclass(frozen=True)
class Series:
    """Closes (and volume) sampled every `scale` minutes; `t` is each sample's close time."""

    scale: int
    t: I64
    x: F64
    v: F64
    w: F64
    """Zone half-width known at each bar: mean |dx| over the previous day."""

    @property
    def bars_per_day(self) -> int:
        return 1440 // self.scale


def sample(
    minutes: sr.Bars, scale: int, closes: F64 | None = None, volume: F64 | None = None
) -> Series:
    """Every `scale`-minute close from 1-minute data (optionally shuffled closes)."""
    c = minutes.c if closes is None else closes
    v = minutes.v if volume is None else volume
    width = scale * sr.MINUTE_MS
    bucket = minutes.t // width
    ends = np.r_[np.flatnonzero(bucket[1:] != bucket[:-1]), len(minutes) - 1]
    starts = np.r_[0, ends[:-1] + 1]
    x = c[ends]
    vol = np.add.reduceat(v, starts)
    t = (bucket[ends] + 1) * width
    per_day = max(1, 1440 // scale)
    dx = np.abs(np.diff(x, prepend=x[0]))
    csum = np.cumsum(dx)
    w = np.full_like(x, np.nan)
    if len(x) > per_day:
        w[per_day:] = (csum[per_day - 1 : -1] - np.r_[0.0, csum[: -per_day - 1]]) / per_day
    return Series(scale, t.astype(np.int64), x, vol, w)


def shuffled(minutes: sr.Bars, seed: int) -> tuple[F64, F64]:
    """Closes rebuilt from 1-minute log returns shuffled within each UTC day; volume moves with them."""
    rng = np.random.default_rng(seed)
    r = np.r_[0.0, np.diff(np.log(minutes.c))]
    v = minutes.v.copy()
    day = minutes.t // sr.DAY_MS
    edges = np.r_[0, np.flatnonzero(day[1:] != day[:-1]) + 1, len(day)]
    for a, b in zip(edges[:-1].tolist(), edges[1:].tolist(), strict=True):
        lo = a + 1 if a == 0 else a
        order = rng.permutation(b - lo) + lo
        r[lo:b] = r[order]
        v[lo:b] = v[order]
    return np.exp(np.log(minutes.c[0]) + np.cumsum(r)), v


# --- level methods: each returns (price, known_index) -----------------------


Levels = tuple[F64, I64]


def _pivots(x: F64, left: int, right: int) -> Levels:
    from numpy.lib.stride_tricks import sliding_window_view

    span = left + right + 1
    if len(x) < span:
        return np.empty(0), np.empty(0, dtype=np.int64)
    win = sliding_window_view(x, span)
    centre = win[:, left]
    is_low = (centre == win.min(axis=1)) & (win.argmin(axis=1) == left)
    is_high = (centre == win.max(axis=1)) & (win.argmax(axis=1) == left)
    idx = np.flatnonzero(is_low | is_high) + left
    return x[idx], (idx + right).astype(np.int64)


def m1_window_extreme(s: Series) -> Levels:
    return _pivots(s.x, WINDOW, K)


def m2_swing_pivot(s: Series) -> Levels:
    return _pivots(s.x, K, K)


def m3_kernel_extreme(s: Series) -> Levels:
    sigma = 3.0
    half = int(3 * sigma)
    kernel = np.exp(-0.5 * (np.arange(-half, half + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    smooth = np.convolve(s.x, kernel, mode="same")
    smooth[:half] = np.nan
    smooth[-half:] = np.nan
    _, known = _pivots(np.nan_to_num(smooth, nan=np.nanmean(smooth)), K, K)
    centre = known - K
    keep = (centre >= half + K) & (centre < len(s.x) - half - K)
    centre, known = centre[keep], known[keep] + half
    prices = np.empty(len(centre))
    for j, i in enumerate(centre.tolist()):
        seg = s.x[i - K : i + K + 1]
        is_low = smooth[i] <= np.min(smooth[i - K : i + K + 1])
        prices[j] = seg.min() if is_low else seg.max()
    return prices, known.astype(np.int64)


def _nodes(s: Series, weights: F64, days: int) -> Levels:
    span = s.bars_per_day * days
    prices: list[float] = []
    known: list[int] = []
    for end in range(span, len(s.x), NODE_EVERY):
        w = s.w[end - 1]
        if not math.isfinite(w) or w <= 0:
            continue
        seg, wt = s.x[end - span : end], weights[end - span : end]
        base = float(seg.min())
        idx = ((seg - base) / (2 * w)).astype(np.int64)
        hist = np.bincount(idx, weights=wt)
        padded = np.r_[0.0, hist, 0.0]
        peaks = np.flatnonzero((padded[1:-1] > padded[:-2]) & (padded[1:-1] >= padded[2:]))
        for p in peaks[np.argsort(-hist[peaks])][:TOP_NODES].tolist():
            prices.append(base + (p + 0.5) * 2 * w)
            known.append(end)
    return np.asarray(prices), np.asarray(known, dtype=np.int64)


def m4_volume_node(s: Series) -> Levels:
    return _nodes(s, s.v, 7 if s.scale >= 60 else 1)


def m7_time_node(s: Series) -> Levels:
    return _nodes(s, np.ones_like(s.x), 7 if s.scale >= 60 else 1)


def _day_starts(s: Series) -> I64:
    day = (s.t - 1) // sr.DAY_MS
    return np.flatnonzero(np.r_[True, day[1:] != day[:-1]]).astype(np.int64)


def m5_round(s: Series) -> Levels:
    prices: list[float] = []
    known: list[int] = []
    for i in _day_starts(s).tolist():
        p = s.x[i]
        for level in range(int(p * 0.95 // 1000) + 1, int(p * 1.05 // 1000) + 1):
            prices.append(level * 1000.0)
            known.append(i)
    return np.asarray(prices), np.asarray(known, dtype=np.int64)


def m6_prior_day_week(s: Series) -> Levels:
    starts = _day_starts(s)
    prices: list[float] = []
    known: list[int] = []
    for j in range(1, len(starts)):
        a, b = int(starts[j - 1]), int(starts[j])
        day = s.x[a:b]
        prices += [float(day.max()), float(day.min()), float(s.x[a])]
        known += [b, b, b]
        if j >= 7 and ((s.t[b] - 1) // sr.DAY_MS + 3) % 7 == 0:  # a Monday, UTC
            week = s.x[int(starts[j - 7]) : b]
            prices += [float(week.max()), float(week.min())]
            known += [b, b]
    return np.asarray(prices), np.asarray(known, dtype=np.int64)


METHODS: dict[str, Callable[[Series], Levels]] = {
    "M1 window extreme": m1_window_extreme,
    "M2 swing pivot": m2_swing_pivot,
    "M3 kernel extreme": m3_kernel_extreme,
    "M4 volume node": m4_volume_node,
    "M5 round 1000": m5_round,
    "M6 prior day/week": m6_prior_day_week,
    "M7 time node": m7_time_node,
}


# --- the bounce test ---------------------------------------------------------


@dataclass
class Tally:
    """Exits by b_prev (0..3+) and forward moves after zone entries by b_prev bucket."""

    exits: list[int]
    bounces: list[int]
    days: dict[int, list[array[int]]]
    moves: dict[int, list[array[float]]]
    """horizon -> b_prev bucket -> the entry's UTC day / its signed move"""
    zone: list[array[float]]
    """b_prev bucket -> bounce-direction move from the zone entry to where price leaves the zone"""
    after_break: dict[int, array[float]]
    """horizon -> move in the break direction from the bar price leaves the zone on a break"""

    @classmethod
    def empty(cls) -> Tally:
        cap = B_PREV_CAP + 1
        return cls(
            [0] * cap,
            [0] * cap,
            {h: [array("q") for _ in range(cap)] for h in HORIZONS_MIN},
            {h: [array("d") for _ in range(cap)] for h in HORIZONS_MIN},
            [array("d") for _ in range(cap)],
            {h: array("d") for h in HORIZONS_MIN},
        )


Exit = tuple[int, int, int, bool, int]
"""(entry index, side, b_prev, bounced, exit index)"""


def walk_level(x: F64, a: int, b: int, price: float, w: float) -> tuple[list[Exit], bool]:
    """Exits of one level over bars [a, b), and whether it broke there."""
    seg = x[a:b]
    state = np.where(seg > price + w, 1, np.where(seg < price - w, -1, 0))
    run_start = np.r_[0, np.flatnonzero(np.diff(state)) + 1]
    run_state = state[run_start].tolist()
    starts = run_start.tolist()
    exits: list[Exit] = []
    side = 0
    b_prev = 0
    k = 0
    while k < len(run_state):
        st = run_state[k]
        if side == 0 or st == side:
            side = side or st
            k += 1
            continue
        entry = a + starts[k]
        if st == 0:
            if k + 1 >= len(run_state):
                return exits, False  # still inside at the end of the span
            outcome = run_state[k + 1]
            leave = a + starts[k + 1]
            k += 2
        else:
            outcome = st
            leave = entry
            k += 1
        bounced = outcome == side
        exits.append((entry, side, b_prev, bounced, leave))
        if not bounced:
            return exits, True
        b_prev += 1
    return exits, False


SPANS = (64, 512)


def score(s: Series, levels: Levels, start_ms: int, end_ms: int) -> Tally:
    """Walk every level from when it is known until it breaks or expires.

    Most levels break within a few dozen bars, so each is read over 64 bars
    first, then 512, then its whole life, stopping at the first span it breaks in.
    """
    prices, known = levels
    life = s.bars_per_day * (7 if s.scale >= 60 else 1)
    tally = Tally.empty()
    n = len(s.x)
    x, w_arr, t = s.x, s.w, s.t
    steps = {h: h // s.scale for h in HORIZONS_MIN if h >= s.scale}
    lo_i = int(np.searchsorted(t, start_ms))
    hi_i = int(np.searchsorted(t, end_ms))
    for price, a in zip(prices.tolist(), known.tolist(), strict=True):
        if a < lo_i or a >= hi_i - 1:
            continue
        w = float(w_arr[a])
        if not math.isfinite(w) or w <= 0:
            continue
        end = min(a + life, hi_i)
        exits: list[Exit] = []
        for span in (*SPANS, life):
            b = min(a + span, end)
            exits, broke = walk_level(x, a, b, price, w)
            if broke or b >= end:
                break
        for entry, side, b_prev, bounced, leave in exits:
            bucket = min(b_prev, B_PREV_CAP)
            day = int((t[entry] - 1) // sr.DAY_MS)
            # the zone trade: in at the entry bar, out where price leaves the zone
            origin = entry - 1 if leave == entry else entry
            tally.zone[bucket].append(side * (x[leave] / x[origin] - 1.0))
            if not bounced:
                for h, step in steps.items():
                    if leave + step < n:
                        tally.after_break[h].append(-side * (x[leave + step] / x[leave] - 1.0))
            for h, step in steps.items():
                if entry + step < n:
                    tally.days[h][bucket].append(day)
                    tally.moves[h][bucket].append(side * (x[entry + step] / x[entry] - 1.0))
            tally.exits[bucket] += 1
            tally.bounces[bucket] += int(bounced)
    return tally


def clustered(day: Sequence[int], move: Sequence[float]) -> tuple[int, float, float]:
    """(n, mean bps, t) with the t-statistic from per-day means."""
    if len(move) < 2:
        return len(move), math.nan, math.nan
    moves = np.asarray(move, dtype=np.float64)
    days, inv = np.unique(np.asarray(day), return_inverse=True)
    per_day = np.bincount(inv, weights=moves) / np.bincount(inv)
    mean = float(moves.mean())
    if len(days) < 2:
        return len(moves), mean * 1e4, math.nan
    se = float(per_day.std(ddof=1) / math.sqrt(len(days)))
    return (
        len(moves),
        round(mean * 1e4, 2),
        round(float(per_day.mean()) / se, 2) if se > 0 else math.nan,
    )


@dataclass
class Row:
    method: str
    scale: int
    p_bounce: list[float]
    p_bounce_null: list[float]
    exits: list[int]
    fwd_bps: dict[str, list[float]]
    fwd_bps_null: dict[str, list[float]]
    zone_trade_bps: list[float]
    zone_trade_bps_null: list[float]
    zone_width_bps: float
    after_break_bps: dict[str, float]
    after_break_bps_null: dict[str, float]


def _p(t: Tally) -> list[float]:
    return [round((b + 1) / (e + 2), 4) for b, e in zip(t.bounces, t.exits, strict=True)]


def _fwd(t: Tally) -> dict[str, list[float]]:
    """Per horizon: all entries, then retests (b_prev >= 1): n, mean bps, day-clustered t."""
    out: dict[str, list[float]] = {}
    for h in HORIZONS_MIN:
        days, moves = t.days[h], t.moves[h]
        all_d = [d for bk in days for d in bk]
        if not all_d:
            continue
        all_m = [m for bk in moves for m in bk]
        re_d = [d for bk in days[1:] for d in bk]
        re_m = [m for bk in moves[1:] for m in bk]
        out[f"{h}m"] = [*clustered(all_d, all_m), *clustered(re_d, re_m)]
    return out


def _zone(t: Tally) -> list[float]:
    """Mean bps of the zone trade by b_prev bucket (0, 1, 2, 3+)."""
    return [round(float(np.mean(z)) * 1e4, 2) if len(z) else math.nan for z in t.zone]


def _after(t: Tally) -> dict[str, float]:
    return {f"{h}m": round(float(np.mean(v)) * 1e4, 2) for h, v in t.after_break.items() if len(v)}


def _width_bps(s: Series, start_ms: int, end_ms: int) -> float:
    a, b = int(np.searchsorted(s.t, start_ms)), int(np.searchsorted(s.t, end_ms))
    return round(float(np.nanmedian(s.w[a:b] / s.x[a:b])) * 1e4, 2)


def run(minutes: sr.Bars, start_ms: int, end_ms: int) -> list[Row]:
    null_c, null_v = shuffled(minutes, SEED)
    rows: list[Row] = []
    for scale in SCALES_MIN:
        real = sample(minutes, scale)
        null = sample(minutes, scale, null_c, null_v)
        for name, method in METHODS.items():
            tr = score(real, method(real), start_ms, end_ms)
            tn = score(null, method(null), start_ms, end_ms)
            rows.append(
                Row(
                    name,
                    scale,
                    _p(tr),
                    _p(tn),
                    tr.exits,
                    _fwd(tr),
                    _fwd(tn),
                    _zone(tr),
                    _zone(tn),
                    _width_bps(real, start_ms, end_ms),
                    _after(tr),
                    _after(tn),
                )
            )
            print(
                f"{scale:>3}m {name:20s} exits={sum(tr.exits):8d} p={_p(tr)} null={_p(tn)}",
                flush=True,
            )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="minute files, oldest first"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-sr-quality"))
    args = parser.parse_args()
    minutes = swing.merge([sr.load_csv(p) for p in args.csv])
    check = five.Window.last_year(minutes)
    rows = run(minutes, sr.utc_ms(swing.DISCOVERY_FROM), check.start_ms)
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {
        "discovery_utc": [
            five.utc_day(sr.utc_ms(swing.DISCOVERY_FROM)),
            five.utc_day(check.start_ms),
        ],
        "rows": [asdict(r) for r in rows],
    }
    (args.out / "quality.json").write_text(json.dumps(payload, indent=1, default=five.to_json))


if __name__ == "__main__":
    main()
