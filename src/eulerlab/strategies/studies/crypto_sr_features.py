"""Support/resistance as model features: a walk-forward ridge forecast of BTC's next 4 hours (research 233, H-0363).

Research 233's level lab found that swing pivots and time-at-price nodes are
respected more often than chance, but that neither bounces nor breaks move far
enough to pay Delta Exchange India costs as stand-alone rules. Chan et al.
(2022) used S/R levels as inputs to a model instead. This study asks whether
they add anything to a price-only forecast, and whether the forecast can be
traded.

At every 1h close: baseline features (1h, 4h and 24h log returns, 24h realised
volatility, hour of day) and S/R features from three level sets of research
233 (M2 swing pivots on 15m and 60m closes, M7 time nodes on 60m): signed
distance to the nearest live level above and below in zone widths, its bounce
count and age, a break in the last hour, and the distance to the nearest
1,000 USD in 1h ATRs. Ridge regression on standardised features, refit each
month on every row whose 4h target ended before the month began.
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import crypto_sr_quality as q
from eulerlab.strategies.studies import crypto_sr_swing as swing

F64 = NDArray[np.float64]
HOUR_MS = 3_600_000
HOLD_MS = 4 * HOUR_MS
LAMBDA = 10.0
MIN_TRAIN_MONTHS = 6
CAP_DISTANCE = 10.0
CAP_AGE_H = 168.0

BASELINE = ("ret_1h", "ret_4h", "ret_24h", "vol_24h", "hour_sin", "hour_cos")


@dataclass
class LiveLevel:
    price: float
    w: float
    known_ms: int
    end_ms: int
    bounce_ms: list[int]
    break_ms: int | None
    break_dir: int


def level_lives(s: q.Series, levels: q.Levels) -> list[LiveLevel]:
    """Each level's life in time: when known, each bounce, and its break or expiry."""
    prices, known = levels
    life = s.bars_per_day * (7 if s.scale >= 60 else 1)
    out: list[LiveLevel] = []
    n = len(s.x)
    for price, a in zip(prices.tolist(), known.tolist(), strict=True):
        if a >= n - 1:
            continue
        w = float(s.w[a])
        if not math.isfinite(w) or w <= 0:
            continue
        b = min(a + life, n)
        exits, broke = q.walk_level(s.x, a, b, price, w)
        bounces = [int(s.t[leave]) for _e, _s, _b, ok, leave in exits if ok]
        if broke:
            _e, side, _b, _ok, leave = exits[-1]
            end = int(s.t[leave])
            out.append(LiveLevel(price, w, int(s.t[a]), end, bounces, end, -side))
        else:
            out.append(LiveLevel(price, w, int(s.t[a]), int(s.t[b - 1]), bounces, None, 0))
    out.sort(key=lambda lv: lv.known_ms)
    return out


@dataclass
class LevelSweep:
    """Live levels at successive times, swept forward once."""

    lives: list[LiveLevel]
    active: list[LiveLevel] = field(default_factory=list)
    _next: int = 0

    def at(self, now_ms: int) -> tuple[list[LiveLevel], int]:
        """Live levels at `now_ms` and the net direction of breaks in the last hour."""
        while self._next < len(self.lives) and self.lives[self._next].known_ms <= now_ms:
            self.active.append(self.lives[self._next])
            self._next += 1
        breaks = sum(
            lv.break_dir
            for lv in self.active
            if lv.break_ms is not None and now_ms - HOUR_MS < lv.break_ms <= now_ms
        )
        self.active = [lv for lv in self.active if lv.end_ms > now_ms - HOUR_MS]
        live = [lv for lv in self.active if lv.end_ms > now_ms]
        return live, int(np.sign(breaks))


def sr_features(live: Sequence[LiveLevel], price: float, now_ms: int, breaks: int) -> list[float]:
    """Distance above and below (zone widths), bounce counts, ages (hours), break direction."""
    above = [lv for lv in live if lv.price > price]
    below = [lv for lv in live if lv.price <= price]
    out: list[float] = []
    for group, nearest in ((above, min), (below, max)):
        if group:
            lv = nearest(group, key=lambda x: x.price)
            out += [
                min(abs(lv.price - price) / lv.w, CAP_DISTANCE),
                float(sum(1 for t in lv.bounce_ms if t <= now_ms)),
                min((now_ms - lv.known_ms) / HOUR_MS, CAP_AGE_H),
            ]
        else:
            out += [CAP_DISTANCE, 0.0, CAP_AGE_H]
    return [*out, float(breaks)]


SR_SETS: tuple[tuple[str, int, Callable[[q.Series], q.Levels]], ...] = (
    ("m2_15", 15, q.m2_swing_pivot),
    ("m2_60", 60, q.m2_swing_pivot),
    ("m7_60", 60, q.m7_time_node),
)
SR_PARTS = ("dist_up", "bounces_up", "age_up", "dist_down", "bounces_down", "age_down", "breaks")
SR_NAMES = (*(f"{tag}_{part}" for tag, _s, _m in SR_SETS for part in SR_PARTS), "round_atr")


@dataclass
class Rows:
    t: NDArray[np.int64]
    base: F64
    sr: F64
    y: F64
    entry: F64
    exit: F64


def build(minutes: sr.Bars) -> Rows:
    """One row per 1h close, every feature known at that close; target from the next open."""
    h1 = sr.resample(minutes, 60)
    atr1h = sr.atr(h1)
    logc = np.log(h1.c)
    sweeps = []
    for _tag, scale, method in SR_SETS:
        series = q.sample(minutes, scale)
        sweeps.append(LevelSweep(level_lives(series, method(series))))
    market_t = minutes.t
    rows_t: list[int] = []
    base: list[list[float]] = []
    srf: list[list[float]] = []
    ys: list[float] = []
    entries: list[float] = []
    exits: list[float] = []
    r1 = np.r_[0.0, np.diff(logc)]
    for k in range(24, len(h1)):
        now = int(h1.close_ms[k])
        i_in = int(np.searchsorted(market_t, now))
        i_out = int(np.searchsorted(market_t, now + HOLD_MS)) - 1
        if i_out >= len(market_t) or i_in >= len(market_t) or i_out <= i_in:
            continue
        if market_t[i_in] != now or market_t[i_out] != now + HOLD_MS - sr.MINUTE_MS:
            continue  # an exchange outage inside the window (S-027)
        price = float(h1.c[k])
        hour = (now // HOUR_MS) % 24
        base.append(
            [
                float(logc[k] - logc[k - 1]),
                float(logc[k] - logc[k - 4]),
                float(logc[k] - logc[k - 24]),
                float(np.std(r1[k - 23 : k + 1])),
                math.sin(2 * math.pi * hour / 24),
                math.cos(2 * math.pi * hour / 24),
            ]
        )
        feats: list[float] = []
        for sweep in sweeps:
            live, breaks = sweep.at(now)
            feats += sr_features(live, price, now, breaks)
        a = float(atr1h[k]) if math.isfinite(atr1h[k]) else float("nan")
        nearest = round(price / 1000.0) * 1000.0
        feats.append((price - nearest) / a if a > 0 else 0.0)
        srf.append(feats)
        entry, out = float(minutes.o[i_in]), float(minutes.c[i_out])
        rows_t.append(now)
        ys.append(math.log(out / entry))
        entries.append(entry)
        exits.append(out)
    return Rows(
        np.asarray(rows_t, dtype=np.int64),
        np.asarray(base),
        np.asarray(srf),
        np.asarray(ys),
        np.asarray(entries),
        np.asarray(exits),
    )


def ridge_fit(x: F64, y: F64, lam: float = LAMBDA) -> tuple[F64, F64, F64, float]:
    """Standardise, then solve (X'X + lam I) b = X'y. Returns mean, sd, coefficients, intercept."""
    mu = np.nanmean(x, axis=0)
    sd = np.nanstd(x, axis=0)
    sd[sd == 0] = 1.0
    z = np.nan_to_num((x - mu) / sd)
    ym = float(y.mean())
    beta = np.linalg.solve(z.T @ z + lam * np.eye(z.shape[1]), z.T @ (y - ym))
    return mu, sd, beta, ym


def ridge_predict(x: F64, fit: tuple[F64, F64, F64, float]) -> F64:
    mu, sd, beta, ym = fit
    result: F64 = np.nan_to_num((x - mu) / sd) @ beta + ym
    return result


def _month(ms: int) -> int:
    d = datetime.fromtimestamp(ms / 1000, tz=UTC)
    return d.year * 12 + d.month - 1


def walk_forward(rows: Rows, x: F64, first_ms: int, end_ms: int) -> F64:
    """Monthly refits on every row whose target ended before the month started."""
    pred = np.full(len(rows.y), np.nan)
    months = np.asarray([_month(int(t)) for t in rows.t])
    first = _month(first_ms)
    for m in sorted(set(months.tolist())):
        if m < first:
            continue
        start = datetime(int(m) // 12, int(m) % 12 + 1, 1, tzinfo=UTC)
        start_ms = int(start.timestamp() * 1000)
        if start_ms >= end_ms:
            break
        train = rows.t + HOLD_MS <= start_ms
        test = (months == m) & (rows.t < end_ms)
        if train.sum() < 1000 or not test.any():
            continue
        fit = ridge_fit(x[train], rows.y[train])
        pred[test] = ridge_predict(x[test], fit)
    return pred


def monthly_ic(rows: Rows, pred: F64) -> dict[int, float]:
    months = np.asarray([_month(int(t)) for t in rows.t])
    out: dict[int, float] = {}
    for m in sorted(set(months[np.isfinite(pred)].tolist())):
        sel = (months == m) & np.isfinite(pred)
        if sel.sum() > 20:
            out[m] = float(np.corrcoef(pred[sel], rows.y[sel])[0, 1])
    return out


def trades(rows: Rows, pred: F64, costs: sr.Costs) -> list[sr.Trade]:
    """At each 4h boundary, the forecast's side when it clears the round trip; hold 4h."""
    threshold = 2 * costs.fee + 2 * costs.slip + costs.funding_per_day * HOLD_MS / sr.DAY_MS
    out: list[sr.Trade] = []
    for i in np.flatnonzero(np.isfinite(pred) & (rows.t % HOLD_MS == 0)).tolist():
        if abs(pred[i]) <= threshold:
            continue
        side = 1 if pred[i] > 0 else -1
        t = int(rows.t[i])
        out.append(
            sr.Trade(side, t, float(rows.entry[i]), t + HOLD_MS, float(rows.exit[i]), "time", False)
        )
    return out


def evaluate(rows: Rows, first_ms: int, start_ms: int, end_ms: int) -> dict[str, object]:
    sel = rows.t < end_ms
    base_pred = walk_forward(rows, rows.base, first_ms, end_ms)
    full = np.hstack([rows.base, rows.sr])
    sr_pred = walk_forward(rows, full, first_ms, end_ms)
    window = sel & (rows.t >= start_ms)
    base_pred[~window] = np.nan
    sr_pred[~window] = np.nan
    ic_b, ic_s = monthly_ic(rows, base_pred), monthly_ic(rows, sr_pred)
    common = sorted(set(ic_b) & set(ic_s))
    diff = np.asarray([ic_s[m] - ic_b[m] for m in common])
    paired_t = (
        float(diff.mean() / (diff.std(ddof=1) / math.sqrt(len(diff))))
        if len(diff) > 2
        else math.nan
    )
    report: dict[str, object] = {
        "months": len(common),
        "ic_baseline_mean": round(float(np.mean([ic_b[m] for m in common])), 4),
        "ic_sr_mean": round(float(np.mean([ic_s[m] for m in common])), 4),
        "ic_paired_t": round(paired_t, 2),
    }
    for name, pred in (("baseline", base_pred), ("sr", sr_pred)):
        tr = trades(rows, pred, sr.DELTA_TAKER)
        report[f"trades_{name}"] = {
            cs.name: _summary(tr, cs, start_ms, end_ms)
            for cs in (
                sr.GROSS,
                sr.DELTA_MAKER,
                sr.DELTA_TAKER,
                sr.DELTA_TAKER.scaled(2.0, "delta taker x2"),
            )
        }
    return report


def _summary(tr: list[sr.Trade], cs: sr.Costs, start_ms: int, end_ms: int) -> dict[str, object]:
    s = sr.summarise(tr, cs, start_ms, end_ms)
    return {
        "trades": s.trades,
        "longs": s.longs,
        "mean_bps": round(s.mean_bps, 2),
        "t": round(s.t_stat, 2),
        "total": round(s.total_return, 4),
        "sharpe": round(s.sharpe, 2),
        "halves_bps": [round(s.first_half_bps, 1), round(s.second_half_bps, 1)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--csv", type=Path, nargs="+", required=True, help="minute files, oldest first"
    )
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-sr-features"))
    args = parser.parse_args()
    minutes = swing.merge([sr.load_csv(p) for p in args.csv])
    rows = build(minutes)
    check = five.Window.last_year(minutes)
    train_from = sr.utc_ms(swing.DISCOVERY_FROM)
    keep = rows.t >= train_from
    rows = Rows(
        rows.t[keep],
        rows.base[keep],
        rows.sr[keep],
        rows.y[keep],
        rows.entry[keep],
        rows.exit[keep],
    )
    first_forecast = int(datetime(2022, 4, 1, tzinfo=UTC).timestamp() * 1000)
    report = {
        "rows": len(rows.y),
        "features": [*BASELINE, *SR_NAMES],
        "discovery": evaluate(rows, first_forecast, first_forecast, check.start_ms),
        "check": evaluate(rows, check.start_ms, check.start_ms, check.end_ms),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "features.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    print(json.dumps(report, indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
