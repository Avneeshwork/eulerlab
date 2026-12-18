"""Six BTC mean-reversion and fair value gap rules, check year first (research 234, H-0364 to H-0369).

| Card | Rule | Exit |
|---|---|---|
| R1 H-0364 | 1h return beyond 3 sigma (30 days): fade | stop 1.5x the move, 4 h |
| R2 H-0365 | 1h close 2.5 sd from the 24h VWAP: fade | target the VWAP, stop at 4 sd, 12 h |
| R3 H-0366 | 5m bar of 1.5%+ on 5x volume: fade | 50% retrace, stop 1x the move, 6 h |
| R4a H-0367 | Return into a 15m/1h fair value gap that holds: follow | gap edge stop, displacement high or 2R, 24 h |
| R4b H-0368 | Fair value gap just formed: fade toward its far edge | far edge, stop past bar k, 24 h |
| R5 H-0369 | 1h RSI(2) extreme in the daily trend | SMA(5) target, 2 ATR stop, 24 h |

The operator asked for the check year first (the last 365 days) and the
2021-2025 discovery run only for cards net positive there. `make
crypto-reversion CSV="old new"` runs both steps and records which cards
reached step 2.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from eulerlab.features import indicators
from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import crypto_sr_swing as swing

HOUR_MS = 3_600_000
MIN_DISTANCE = 0.0025
SEED = 234
HORIZONS_MIN = (60, 240, 720, 1440)
COSTS = swing.COSTS
PRIMARY = sr.DELTA_TAKER


@dataclass(frozen=True)
class Tick:
    """A bar close: the runners read `now_ms` and `c`; rules look the rest up by index."""

    now_ms: int
    c: float
    tf: str
    k: int


Signal = five.Signal
Rule = Callable[[Tick], Signal | None]
Pre = Callable[[Tick], None]


def _arr(values: list[float | None]) -> np.ndarray:
    return np.asarray([math.nan if v is None else v for v in values], dtype=np.float64)


@dataclass
class Frames:
    m5: sr.Bars
    m15: sr.Bars
    h1: sr.Bars
    d1: sr.Bars
    r1_sigma: np.ndarray
    vwap_dev: np.ndarray
    vwap: np.ndarray
    vwap_sd: np.ndarray
    vol288: np.ndarray
    atr15: np.ndarray
    atr1h: np.ndarray
    rsi2: np.ndarray
    sma5: np.ndarray
    ema_d: np.ndarray

    @classmethod
    def of(cls, minutes: sr.Bars) -> Frames:
        m5, m15, h1, d1 = (sr.resample(minutes, w) for w in (5, 15, 60, 1440))
        r1 = np.r_[np.nan, np.diff(np.log(h1.c))]
        r1_sigma = _rolling_std(r1, 720, shift=1)
        typical = (h1.h + h1.low + h1.c) / 3.0
        pv = np.convolve(typical * h1.v, np.ones(24), "full")[: len(h1)]
        vv = np.convolve(h1.v, np.ones(24), "full")[: len(h1)]
        vwap = np.where(np.arange(len(h1)) >= 23, pv / np.where(vv > 0, vv, np.nan), np.nan)
        dev = np.log(h1.c / vwap)
        vwap_sd = _rolling_std(dev, 720, shift=0)
        vol288 = np.r_[np.nan, np.convolve(m5.v, np.ones(288), "full")[: len(m5) - 1] / 288]
        vol288[:289] = np.nan
        sma5 = np.convolve(h1.c, np.ones(5), "full")[: len(h1)] / 5
        sma5[:4] = np.nan
        return cls(
            m5, m15, h1, d1, r1_sigma, dev, vwap, vwap_sd, vol288,
            sr.atr(m15), sr.atr(h1), _arr(indicators.rsi(h1.c.tolist(), 2)), sma5, sr.ema(d1.c, 50),
        )  # fmt: skip


def _rolling_std(x: np.ndarray, n: int, shift: int) -> np.ndarray:
    """Std of x over the n values ending `shift` bars before each index (NaN until full)."""
    out = np.full(len(x), np.nan)
    clean = np.nan_to_num(x)
    ok = np.isfinite(x).astype(np.float64)
    c1 = np.r_[0.0, np.cumsum(clean)]
    c2 = np.r_[0.0, np.cumsum(clean * clean)]
    cn = np.r_[0.0, np.cumsum(ok)]
    for_end = np.arange(len(x)) + 1 - shift
    start = for_end - n
    good = start >= 0
    s, e = start[good], for_end[good]
    cnt = cn[e] - cn[s]
    mean = (c1[e] - c1[s]) / np.maximum(cnt, 1)
    var = (c2[e] - c2[s]) / np.maximum(cnt, 1) - mean * mean
    out[good] = np.where(cnt >= n * 0.9, np.sqrt(np.maximum(var, 0.0)), np.nan)
    return out


def ticks(fr: Frames, start_ms: int, end_ms: int) -> list[Tick]:
    out: list[Tick] = []
    for tf, bars in (("5m", fr.m5), ("15m", fr.m15), ("1h", fr.h1)):
        close = bars.close_ms
        for k in np.flatnonzero((close >= start_ms) & (close < end_ms)).tolist():
            out.append(Tick(int(close[k]), float(bars.c[k]), tf, k))
    out.sort(key=lambda t: (t.now_ms, {"5m": 0, "15m": 1, "1h": 2}[t.tf]))
    return out


def _plan(side: int, stop: float, target: float | None, hours: float, c: float) -> Signal:
    return Signal(sr.Plan(side, stop, target, int(hours * HOUR_MS)), c, 0.0)


def r1_big_move(fr: Frames) -> Rule:
    def rule(t: Tick) -> Signal | None:
        if t.tf != "1h" or t.k < 1:
            return None
        r = math.log(fr.h1.c[t.k] / fr.h1.c[t.k - 1])
        sig = fr.r1_sigma[t.k]
        if not math.isfinite(sig) or abs(r) <= 3 * sig:
            return None
        side = -1 if r > 0 else 1
        stop = t.c * math.exp(-side * 1.5 * abs(r))
        return _plan(side, stop, None, 4, t.c)

    return rule


def r2_vwap(fr: Frames) -> Rule:
    def rule(t: Tick) -> Signal | None:
        if t.tf != "1h":
            return None
        dev, sd, vwap = fr.vwap_dev[t.k], fr.vwap_sd[t.k], fr.vwap[t.k]
        if not (math.isfinite(dev) and math.isfinite(sd)) or sd <= 0 or abs(dev) < 2.5 * sd:
            return None
        side = -1 if dev > 0 else 1
        stop = vwap * math.exp(-side * 4 * sd)
        return _plan(side, stop, float(vwap), 12, t.c)

    return rule


def r3_flush(fr: Frames) -> Rule:
    m5 = fr.m5

    def rule(t: Tick) -> Signal | None:
        if t.tf != "5m":
            return None
        k = t.k
        move = m5.c[k] / m5.o[k] - 1.0
        avg = fr.vol288[k]
        if abs(move) < 0.015 or not math.isfinite(avg) or m5.v[k] < 5 * avg:
            return None
        side = -1 if move > 0 else 1
        span = abs(m5.c[k] - m5.o[k])
        target = t.c + side * 0.5 * span
        stop = t.c - side * span
        return _plan(side, stop, target, 6, t.c)

    return rule


@dataclass
class Gap:
    side: int
    near: float
    far: float
    disp_extreme: float
    bar_k_extreme: float
    atr: float
    tf: str
    born: int
    until: int


def gaps(bars: sr.Bars, atr: np.ndarray, tf: str) -> dict[int, list[Gap]]:
    """Gaps known at each bar index k: bullish when low[k] > high[k-2] after a 1.5-ATR displacement."""
    out: dict[int, list[Gap]] = {}
    for k in range(2, len(bars)):
        a = atr[k - 1]
        if not math.isfinite(a) or bars.h[k - 1] - bars.low[k - 1] < 1.5 * a:
            continue
        if bars.low[k] > bars.h[k - 2]:
            g = Gap(1, float(bars.low[k]), float(bars.h[k - 2]), float(bars.h[k - 1]),
                    float(bars.h[k]), float(a), tf, k, k + 48)  # fmt: skip
            out.setdefault(k, []).append(g)
        elif bars.h[k] < bars.low[k - 2]:
            g = Gap(-1, float(bars.h[k]), float(bars.low[k - 2]), float(bars.low[k - 1]),
                    float(bars.low[k]), float(a), tf, k, k + 48)  # fmt: skip
            out.setdefault(k, []).append(g)
    return out


@dataclass
class GapWatch:
    """Live gaps per timeframe, advanced at every bar close (also while a trade is open)."""

    fr: Frames
    found: dict[str, dict[int, list[Gap]]]
    live: dict[str, list[Gap]]
    hit: dict[str, Gap | None]

    @classmethod
    def of(cls, fr: Frames) -> GapWatch:
        found = {"15m": gaps(fr.m15, fr.atr15, "15m"), "1h": gaps(fr.h1, fr.atr1h, "1h")}
        return cls(fr, found, {"15m": [], "1h": []}, {"15m": None, "1h": None})

    def observe(self, t: Tick) -> None:
        if t.tf not in self.live:
            return
        b = self.fr.m15 if t.tf == "15m" else self.fr.h1
        k = t.k
        keep: list[Gap] = []
        hit: Gap | None = None
        for g in self.live[t.tf]:
            if k > g.until or g.side * (b.c[k] - g.far) < 0:
                continue  # expired, or closed through its far edge
            touched = b.low[k] <= g.near if g.side > 0 else b.h[k] >= g.near
            if touched:
                hit = hit or g  # a touched gap is used once, traded or not
                continue
            keep.append(g)
        self.live[t.tf] = keep + self.found[t.tf].get(k, [])
        self.hit[t.tf] = hit

    def __call__(self, t: Tick) -> Signal | None:
        g = self.hit.get(t.tf)
        if g is None:
            return None
        side = g.side
        stop = g.far - side * 0.25 * g.atr
        risk = abs(t.c - stop)
        if side * (g.disp_extreme - t.c) >= 1.5 * risk:
            target = g.disp_extreme
        else:
            target = t.c + side * 2 * risk
        return _plan(side, stop, target, 24, t.c)


def r4a_continuation(fr: Frames) -> tuple[Rule, Pre | None]:
    watch = GapWatch.of(fr)
    return watch, watch.observe


def r4b_fill(fr: Frames) -> Rule:
    found = {"15m": gaps(fr.m15, fr.atr15, "15m"), "1h": gaps(fr.h1, fr.atr1h, "1h")}

    def rule(t: Tick) -> Signal | None:
        if t.tf not in found:
            return None
        formed = found[t.tf].get(t.k)
        if not formed:
            return None
        g = formed[0]
        side = -g.side
        stop = g.bar_k_extreme + g.side * 0.5 * g.atr
        return _plan(side, stop, g.far, 24, t.c)

    return rule


def r5_rsi2(fr: Frames) -> Rule:
    def rule(t: Tick) -> Signal | None:
        if t.tf != "1h":
            return None
        i_d = sr.last_closed(fr.d1.close_ms, t.now_ms)
        rsi, a, sma = fr.rsi2[t.k], fr.atr1h[t.k], fr.sma5[t.k]
        if i_d < 50 or not (math.isfinite(rsi) and math.isfinite(a) and math.isfinite(sma)):
            return None
        up = fr.d1.c[i_d] > fr.ema_d[i_d]
        if up and rsi < 5:
            return _plan(1, t.c - 2 * a, float(sma), 24, t.c)
        if not up and rsi > 95:
            return _plan(-1, t.c + 2 * a, float(sma), 24, t.c)
        return None

    return rule


def _plain(make: Callable[[Frames], Rule]) -> Callable[[Frames], tuple[Rule, Pre | None]]:
    def both(fr: Frames) -> tuple[Rule, Pre | None]:
        return make(fr), None

    return both


def _with_pre(rule: Rule, pre: Pre | None) -> Rule:
    if pre is None:
        return rule

    def both(t: Tick) -> Signal | None:
        pre(t)
        return rule(t)

    return both


RULES: tuple[tuple[str, str, Callable[[Frames], tuple[Rule, Pre | None]]], ...] = (
    ("R1", "H-0364 big-move fade", _plain(r1_big_move)),
    ("R2", "H-0365 VWAP stretch", _plain(r2_vwap)),
    ("R3", "H-0366 liquidation flush", _plain(r3_flush)),
    ("R4a", "H-0367 FVG continuation", r4a_continuation),
    ("R4b", "H-0368 FVG fill", _plain(r4b_fill)),
    ("R5", "H-0369 RSI(2) in the daily trend", _plain(r5_rsi2)),
)


def period(
    fr: Frames, market: sr.Market, start_ms: int, end_ms: int, keys: set[str], out: Path, tag: str
) -> dict[str, object]:
    tk = ticks(fr, start_ms, end_ms)
    report: dict[str, object] = {}
    for key, title, make in RULES:
        if key not in keys:
            continue
        rule, pre = make(fr)
        fills = five.run_rule(rule, tk, market, pre, MIN_DISTANCE, MIN_DISTANCE)
        trades = [f.trade for f in fills]
        control = five.random_control(fills, tk, market, SEED + len(key) + ord(key[-1]))
        report[key] = {
            "title": title,
            "by_cost": {
                cs.name: asdict(sr.summarise(trades, cs, start_ms, end_ms)) for cs in COSTS
            },
            "random_entry_same_exits_gross": asdict(
                sr.summarise(control, sr.GROSS, start_ms, end_ms)
            ),
            "by_year_primary_bps": swing._by_year(trades, PRIMARY),
            "exits": five.exit_reasons(trades),
            "signals_forward_gross_bps": five.event_study(
                _with_pre(*make(fr)), tk, market, HORIZONS_MIN
            ),
            "bar": swing.passes(trades, control, start_ms, end_ms),
        }
        five.write_trades(out / f"{tag}_{key}_trades.csv", trades)
    return report


def run(minutes: sr.Bars, out: Path) -> dict[str, object]:
    fr = Frames.of(minutes)
    market = sr.Market.of(minutes, fr.h1)
    check = five.Window.last_year(minutes)
    out.mkdir(parents=True, exist_ok=True)
    first = period(
        fr, market, check.start_ms, check.end_ms, {k for k, _t, _m in RULES}, out, "check"
    )
    positive = {k for k, v in first.items() if v["by_cost"][PRIMARY.name]["mean_bps"] > 0}  # type: ignore[index]
    disc_ms = sr.utc_ms(swing.DISCOVERY_FROM)
    second = period(fr, market, disc_ms, check.start_ms, positive, out, "discovery")
    report: dict[str, object] = {
        "check_utc": [five.utc_day(check.start_ms), five.utc_day(check.end_ms)],
        "discovery_utc": [five.utc_day(disc_ms), five.utc_day(check.start_ms)],
        "step1_check_year": first,
        "step2_positive_in_check": sorted(positive),
        "step2_discovery": second,
    }
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="minute files, oldest first"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-reversion"))
    args = parser.parse_args()
    report = run(swing.merge([sr.load_csv(p) for p in args.csv]), args.out)
    print(json.dumps(report, indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
