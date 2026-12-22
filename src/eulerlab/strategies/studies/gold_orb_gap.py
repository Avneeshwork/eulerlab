"""The operator's gold rule: opening range, fair value gap, retest (research 241, H-0390).

Each weekday, UTC: the range is the candle bodies of 11:00 to 11:30. A 5-minute
close outside it arms that side. A strong candle that leaves a gap between its
neighbours' bodies sets a zone; a pullback to the zone's middle places a limit
order there. One order a day, flat at 16:00. Settings are the "Optimized"
column of the operator's document and are not tuned here.

Two windows: the one the document's backtest never saw (Binance gold futures)
and the document's own five years (PAXG, a gold-backed token).
`make gold-orb-gap DIR=folder`.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_flush_versions as flush
from eulerlab.strategies.studies import crypto_sr_five as five
from eulerlab.strategies.studies import low_fee_scalps as lf

MINUTE_MS = sr.MINUTE_MS
BAR_MIN = 5
OPEN_MIN, RANGE_END_MIN, FLAT_MIN = 11 * 60, 11 * 60 + 30, 16 * 60
RANGE_BARS = (RANGE_END_MIN - OPEN_MIN) // BAR_MIN
DOJI_ATR = 0.05
BODY_SHARE, BODY_ATR = 0.60, 1.0
EMA_BARS = 300
STOP_ATR, STOP_FLOOR, TARGET_ATR = 0.8, 0.004, 3.5
RISK = 0.01
SEED, DRAWS, NEEDS_T = 241, 20, 2.0
# ASSUMPTION: A-195. The document's own round-trip cost, dollars an ounce.
DOCUMENT_COST = 0.42

UNSEEN = (date(2026, 4, 30), lf.LAST)
DOCUMENT = (date(2021, 4, 30), date(2026, 4, 29))


@dataclass(frozen=True)
class Order:
    """A limit order live from `live_ms`; `edge` is the side of the gap that cancels it."""

    side: int
    live_ms: int
    flat_ms: int
    limit: float
    edge: float
    stop: float
    target: float


@dataclass(frozen=True)
class Deal:
    trade: sr.Trade
    order: Order
    row: lf.Row

    @property
    def stop_share(self) -> float:
        """Distance from fill to stop as a fraction of the fill price."""
        return abs(self.trade.entry - self.order.stop) / self.trade.entry

    @property
    def document_net(self) -> float:
        return self.row.gross - DOCUMENT_COST / self.trade.entry


@dataclass(frozen=True)
class Chart:
    """5-minute bars with body edges and the two indicators, each known at the bar's close."""

    bars: sr.Bars
    top: sr.F64
    bottom: sr.F64
    atr: sr.F64
    ema: sr.F64

    @classmethod
    def of(cls, minutes: sr.Bars) -> Chart:
        b = sr.resample(minutes, BAR_MIN)
        return cls(b, np.maximum(b.o, b.c), np.minimum(b.o, b.c), sr.atr(b), sr.ema(b.c, EMA_BARS))


def gold_hours(minutes: sr.Bars) -> sr.Bars:
    """Drop minutes when spot gold is shut: 17:00-18:00 New York daily and the weekend."""
    hours = minutes.t // (60 * MINUTE_MS)
    unique, back = np.unique(hours, return_inverse=True)
    keep = np.asarray([_is_open(int(h)) for h in unique], dtype=bool)[back]
    return sr.Bars(
        minutes.t[keep],
        minutes.o[keep],
        minutes.h[keep],
        minutes.low[keep],
        minutes.c[keep],
        minutes.v[keep],
        minutes.width_ms,
    )


def _is_open(epoch_hour: int) -> bool:
    ny = datetime.fromtimestamp(epoch_hour * 3600, UTC).astimezone(lf.NEW_YORK)
    day, hour = ny.weekday(), ny.hour
    if day == 5 or hour == 17:
        return False
    return hour >= 18 if day == 6 else not (day == 4 and hour > 17)


# --- the rule ----------------------------------------------------------------


def day_order(chart: Chart, day: date) -> tuple[Order | None, str]:
    """The day's one order, and how far the day got."""
    start = sr.utc_ms(day)
    t = chart.bars.t
    lo, mid, hi = (
        int(i)
        for i in np.searchsorted(
            t, [start + m * MINUTE_MS for m in (OPEN_MIN, RANGE_END_MIN, FLAT_MIN)]
        )
    )
    if mid - lo < RANGE_BARS or hi <= mid or not np.isfinite(chart.atr[mid]):
        return None, "no data"
    body = float(chart.bars.c[mid - 1] - chart.bars.o[lo])
    if abs(body) < DOJI_ATR * chart.atr[mid]:
        return None, "doji"
    high, low = float(chart.top[lo:mid].max()), float(chart.bottom[lo:mid].min())
    found = [_side_order(chart, side, high if side > 0 else low, mid, hi) for side in (1, -1)]
    orders = [o for o, _ in found if o is not None]
    if orders:
        return min(orders, key=lambda o: o.live_ms), "order"  # long is first on a tie
    return None, max((stage for _, stage in found), key=STAGES.index)


STAGES = ("no breakout", "no gap", "no retest", "gap broken", "wrong side of EMA")


def _side_order(
    chart: Chart, side: int, edge: float, mid: int, hi: int
) -> tuple[Order | None, str]:
    b = chart.bars
    broke = next((k for k in range(mid, hi) if side * (float(b.c[k]) - edge) > 0), None)
    if broke is None:
        return None, "no breakout"
    gap = next(
        (z for k in range(broke + 2, hi) if (z := _gap(chart, side, k)) is not None),
        None,
    )
    if gap is None:
        return None, "no gap"
    last, near, far = gap  # `near` is the edge price meets first on the way back
    middle = (near + far) / 2
    for k in range(last + 1, hi):
        close = float(b.c[k])
        if side * (close - far) < 0:
            return None, "gap broken"
        reached = float(chart.bottom[k] if side > 0 else chart.top[k])
        if side * (reached - middle) > 0:
            continue
        if side * (close - float(chart.ema[k])) < 0:
            return None, "wrong side of EMA"
        flat_ms = int(b.t[k]) // sr.DAY_MS * sr.DAY_MS + FLAT_MIN * MINUTE_MS
        live_ms = int(b.t[k]) + b.width_ms
        if live_ms >= flat_ms:
            break
        atr = float(chart.atr[k])
        stop = middle - side * max(STOP_ATR * atr, STOP_FLOOR * middle)
        target = middle + side * TARGET_ATR * atr
        return Order(side, live_ms, flat_ms, middle, far, stop, target), "order"
    return None, "no retest"


def _gap(chart: Chart, side: int, k: int) -> tuple[int, float, float] | None:
    """The gap completed by bar k (its index, near edge, far edge), if bar k-1 was strong."""
    b = chart.bars
    first, third = (chart.top, chart.bottom) if side > 0 else (chart.bottom, chart.top)
    far, near = float(first[k - 2]), float(third[k])
    body = abs(float(b.c[k - 1] - b.o[k - 1]))
    span = float(b.h[k - 1] - b.low[k - 1])
    strong = span > 0 and body >= BODY_SHARE * span and body >= BODY_ATR * chart.atr[k - 1]
    return (k, near, far) if strong and side * (near - far) > 0 else None


# --- fills -------------------------------------------------------------------


def fill(market: sr.Market, order: Order) -> sr.Trade | None:
    """Fill the limit, or None if it is cancelled first. In the fill minute only the stop counts."""
    side = order.side
    first = market.minute_at(order.live_ms)
    for j in range(first, len(market.t)):
        t = market.t[j]
        if t >= order.flat_ms:
            return None
        ended = t // (BAR_MIN * MINUTE_MS) != market.t[j - 1] // (BAR_MIN * MINUTE_MS)
        if j > first and ended and side * (market.c[j - 1] - order.edge) < 0:
            return None
        extreme = market.low[j] if side > 0 else market.h[j]
        if side * (market.o[j] - order.limit) <= 0:
            entry = market.o[j]
        elif side * (extreme - order.limit) < 0:
            entry = order.limit
        else:
            continue
        if side * (extreme - order.stop) <= 0:
            out = min(order.stop, entry) if side > 0 else max(order.stop, entry)
            return sr.Trade(side, t, entry, t + MINUTE_MS, out, "stop", True)
        if j + 1 >= len(market.t) or market.t[j + 1] >= order.flat_ms:
            return sr.Trade(side, t, entry, t + MINUTE_MS, market.c[j], "time", False)
        hold = order.flat_ms - market.t[j + 1]
        rest = sr.walk(market, sr.Plan(side, order.stop, order.target, hold), j + 1)
        if rest is None:
            return None
        return sr.Trade(side, t, entry, rest.exit_ms, rest.exit, rest.reason, rest.stop_fill)
    return None


def weekdays(first: date, last: date) -> list[date]:
    days = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return [d for d in days if d.weekday() < 5]


def control(deals: Sequence[Deal], market: sr.Market, days: Sequence[date]) -> list[float]:
    """The same side, clock minute, stop and target distances on random other days."""
    rng = random.Random(SEED)
    out: list[float] = []
    for d in deals:
        clock = d.trade.entry_ms % sr.DAY_MS
        own = five.utc_day(d.trade.entry_ms)
        for _ in range(DRAWS):
            day = rng.choice(days)
            start = sr.utc_ms(day) + clock
            j = market.minute_at(start)
            if str(day) == own or j >= len(market.t) or market.t[j] != start:
                continue
            scale = market.o[j] / d.trade.entry
            hold = sr.utc_ms(day) + FLAT_MIN * MINUTE_MS - start
            plan = sr.Plan(d.order.side, d.order.stop * scale, d.order.target * scale, hold)
            trade = sr.walk(market, plan, j)
            if trade is not None:
                out.append(float(trade.gross))
    return out


# --- report ------------------------------------------------------------------


def risk_account(deals: Sequence[Deal], nets: Sequence[float]) -> dict[str, float]:
    """The document's sizing: lose 1% of the balance at the stop, whatever position that takes."""
    balance = peak = 1.0
    drawdown = 0.0
    for d, net in zip(deals, nets, strict=True):
        balance *= 1.0 + RISK / d.stop_share * net
        peak = max(peak, balance)
        drawdown = min(drawdown, balance / peak - 1.0)
    return {"end_of_100": round(100 * balance, 1), "max_drawdown": round(drawdown, 3)}


def trades(minutes: sr.Bars, symbol: str, days: Sequence[date]) -> tuple[list[Deal], Counter[str]]:
    chart = Chart.of(minutes)
    market = sr.Market.of(minutes, chart.bars)
    deals: list[Deal] = []
    stages: Counter[str] = Counter()
    for day in days:
        order, stage = day_order(chart, day)
        trade = fill(market, order) if order is not None else None
        stages["filled" if trade is not None else "not filled" if order is not None else stage] += 1
        if order is not None and trade is not None:
            against = flush.worst_price(market, trade)
            deals.append(Deal(trade, order, lf._row(symbol, str(day), trade, lf.GOLD, against)))
    return deals, stages


def study(
    folder: Path, market_name: str, symbol: str, window: tuple[date, date]
) -> Mapping[str, object]:
    minutes = gold_hours(lf.load_binance(folder, market_name, symbol))
    days = weekdays(*window)
    deals, stages = trades(minutes, symbol, days)
    market = sr.Market.of(minutes, sr.resample(minutes, BAR_MIN))
    rows = [d.row for d in deals]
    found = lf.Found([r.gross for r in rows], rows, control(deals, market, days))
    document = [d.document_net for d in deals]
    targets = [abs(d.order.target - d.order.limit) / d.order.limit for d in deals]
    return {
        "days": dict(sorted(stages.items())),
        **lf.judge(found, needs_t=NEEDS_T),
        "exits": five.exit_reasons([d.trade for d in deals]),
        "longs": sum(d.order.side > 0 for d in deals),
        "by_side_net_bps": {
            name: lf._bps([d.row.net for d in deals if d.order.side == side])
            for name, side in (("long", 1), ("short", -1))
        },
        "target_nearer_than_stop": sum(
            x < d.stop_share for x, d in zip(targets, deals, strict=True)
        ),
        "median_target_bps": round(float(np.median(targets)) * 1e4, 1),
        "document_cost_net_bps": lf._bps(document),
        "balance_10pct": lf.account(rows, 1),
        "balance_1pct_risk": risk_account(deals, [r.net for r in rows]),
        "balance_1pct_risk_document_cost": risk_account(deals, document),
    }


def run(folder: Path, out: Path) -> Mapping[str, object]:
    unseen = study(folder, "futures", "XAUUSDT", UNSEEN)
    repeat = study(folder, "spot", "PAXGUSDT", DOCUMENT)
    checks = repeat["checks"]
    assert isinstance(checks, dict)
    report = {
        "unseen": unseen,
        "document window": repeat,
        "H-0390 pass": bool(unseen["pass"]) and bool(checks["net_positive"]),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of landed files")
    parser.add_argument("--out", type=Path, default=Path("logs/gold-orb-gap"))
    parser.add_argument("--fetch", action="store_true", help="download missing files first")
    args = parser.parse_args()
    if args.fetch:
        lf.fetch_gold(args.dir)
    print(json.dumps(run(args.dir, args.out), indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
