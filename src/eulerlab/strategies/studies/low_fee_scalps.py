"""Six rules on Delta's low-fee gold, silver and US-stock contracts (research 240, H-0384 to H-0389).

| Card | Rule | Prices |
|---|---|---|
| L1 H-0384 | Fade a 1%+ weekend move in a US-stock contract | Binance futures |
| L2 H-0385 | Trade the XAUT-PAXG gap back to its daily mean | Delta candles |
| L3 H-0386 | Follow gold's weekend move into the Sunday reopening | Binance spot PAXG |
| L4 H-0387 | H-0374's hour-open follow, gold and silver | Binance futures |
| L5 H-0388 | Flush fade in units of the metal's own volatility | Binance futures |
| L6 H-0389 | Hold gold 18:00 to 02:00 New York | Binance spot PAXG |

Each card's raw move is compared with its cost and a random control first; the
other checks only decide a card that clears both. t is taken from cluster
means (days or weekends). `make low-fee-scalps DIR=folder`.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import random
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import numpy as np

from eulerlab.ingest import crypto
from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_fast_window as fast
from eulerlab.strategies.studies import crypto_flush_versions as flush
from eulerlab.strategies.studies import crypto_reversion as rev
from eulerlab.strategies.studies import crypto_scalp as scalp
from eulerlab.strategies.studies import crypto_sr_five as five

NEW_YORK = ZoneInfo("America/New_York")
MINUTE_MS = sr.MINUTE_MS
SEED = 240
DRAWS = 20
NEEDS_T = 2.6
LAST = date(2026, 12, 14)
FUTURES_FROM, SPOT_FROM, DELTA_FROM = date(2025, 12, 1), date(2020, 9, 1), date(2026, 4, 17)
SPOT_ARCHIVE = "https://data.binance.vision/data/spot"
DELTA = "https://api.india.delta.exchange/v2/history/candles"

STOCKS = (
    "AAOI", "AAPL", "AMD", "AMZN", "ARM", "AVGO", "BABA", "BE", "COHR", "CRWV", "DELL", "DRAM",
    "GOOGL", "HOOD", "INTC", "LITE", "META", "MRNA", "MRVL", "MSFT", "MU", "NBIS", "NVDA", "ORCL",
    "PLTR", "QQQ", "RKLB", "SNDK", "SPY", "TSLA", "TSM", "WDC",
)  # fmt: skip
METALS = ("XAUUSDT", "XAGUSDT")
GOLD_PAIR = ("XAUTUSD", "PAXGUSD")
# ASSUMPTION: A-194. New York Stock Exchange holidays on a Monday or Friday of 2026.
HOLIDAYS = frozenset(
    date(2026, m, d) for m, d in ((1, 19), (2, 16), (4, 3), (5, 25), (6, 19), (7, 3), (9, 7))
)

# ASSUMPTION: A-193. Delta's fees with GST from its public product feed; slippage guessed
# from one spread snapshot (research 240).
GOLD = sr.Costs("gold", 0.000118, 0.00005, 0.0001, 0.0003)
SILVER = sr.Costs("silver", 0.000118, 0.0003, 0.0006, 0.0003)
STOCK = sr.Costs("stock contract", 0.000236, 0.0003, 0.0006, 0.0003)

WEEKEND_STOCK, WEEKEND_GOLD = 0.01, 0.003
GAP_BPS, GAP_SIGMAS, GAP_LOOKBACK, GAP_HOLD_MIN = 0.0010, 3.0, 1440, 240
FLUSH_SIGMAS, FLUSH_VOLUME, FLUSH_HOLD_MIN = 6.0, 5.0, 29
NIGHT_HOURS = 8
STAKE, MAX_OPEN = 0.10, 10


@dataclass(frozen=True)
class Row:
    """One trade. `worst` is the largest move against it while open, as a fraction."""

    symbol: str
    cluster: str
    entry_ms: int
    exit_ms: int
    side: int
    gross: float
    net: float
    net_2x: float
    worst: float


@dataclass(frozen=True)
class Found:
    """A card's evidence: every signal's raw move, its trades, and the control's gross moves."""

    raw: list[float]
    rows: list[Row]
    control: list[float]


# --- data --------------------------------------------------------------------


def _names(symbol: str, start: date) -> list[str]:
    """Whole months, then the days of the last part month."""
    month = LAST.replace(day=1)
    out = [
        f"monthly/klines/{symbol}/1m/{symbol}-1m-{m}.zip"
        for m in crypto.months_between(start, month - timedelta(days=1))
    ]
    days = [month + timedelta(days=i) for i in range((LAST - month).days + 1)]
    return out + [f"daily/klines/{symbol}/1m/{symbol}-1m-{d}.zip" for d in days]


def _delta_days() -> list[date]:
    return [DELTA_FROM + timedelta(days=i) for i in range((LAST - DELTA_FROM).days + 1)]


def _land_delta(folder: Path) -> None:
    def one(key: tuple[str, date]) -> None:
        symbol, day = key
        path = folder / "delta" / symbol / f"{day}.json"
        if path.exists():
            return
        start = sr.utc_ms(day) // 1000
        query = urlencode(
            {"resolution": "1m", "symbol": symbol, "start": start, "end": start + 86_340}
        )
        payload = crypto._fetch(f"{DELTA}?{query}", user_agent="python-urllib")
        if not json.loads(payload).get("success"):
            msg = f"{symbol} {day}: Delta refused the request"
            raise RuntimeError(msg)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".partial")
        partial.write_bytes(payload)
        partial.replace(path)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, [(s, d) for s in GOLD_PAIR for d in _delta_days()]))


def fetch(folder: Path) -> list[str]:
    futures = [f for s in (*(f"{x}USDT" for x in STOCKS), *METALS) for f in _names(s, FUTURES_FROM)]
    missing = flush.land(folder / "futures", flush.ARCHIVE, futures)
    missing += flush.land(folder / "spot", SPOT_ARCHIVE, _names("PAXGUSDT", SPOT_FROM))
    _land_delta(folder)
    return missing


def fetch_gold(folder: Path) -> list[str]:
    """Only the two gold series that `gold_orb_gap` reads."""
    missing = flush.land(folder / "futures", flush.ARCHIVE, _names("XAUUSDT", FUTURES_FROM))
    return missing + flush.land(folder / "spot", SPOT_ARCHIVE, _names("PAXGUSDT", SPOT_FROM))


def load_binance(folder: Path, market: str, symbol: str) -> sr.Bars:
    start = SPOT_FROM if market == "spot" else FUTURES_FROM
    paths = [folder / market / n for n in _names(symbol, start)]
    return flush.read_bars([p for p in paths if p.exists()])


def load_delta(folder: Path, symbol: str) -> sr.Bars:
    """Minutes in which the contract traded; Delta fills the others with flat candles."""
    rows: list[tuple[int, float, float, float, float, float]] = []
    for day in _delta_days():
        for r in json.loads((folder / "delta" / symbol / f"{day}.json").read_text())["result"]:
            if float(r["volume"]) > 0:
                prices = (float(r[k]) for k in ("open", "high", "low", "close", "volume"))
                rows.append((int(r["time"]) * 1000, *prices))  # type: ignore[arg-type]
    return sr.from_rows(rows)


# --- timed holds (L1, L3, L6) ------------------------------------------------


def _ny_ms(day: date, hour: int, minute: int) -> int:
    return int(datetime.combine(day, time(hour, minute), tzinfo=NEW_YORK).timestamp()) * 1000


def hold(
    bars: sr.Bars, symbol: str, cluster: str, side: int, start: int, end: int, costs: sr.Costs
) -> Row | None:
    """In at the open of minute `start`, out at the open of minute `end`; None if either is missing."""
    i, j = (int(k) for k in np.searchsorted(bars.t, [start, end]))
    if j >= len(bars.t) or bars.t[i] != start or bars.t[j] != end:
        return None
    entry, exit_ = float(bars.o[i]), float(bars.o[j])
    trade = sr.Trade(side, start, entry, end, exit_, "time", False)
    against = float(bars.low[i:j].min() if side > 0 else bars.h[i:j].max())
    return _row(symbol, cluster, trade, costs, against)


def _row(symbol: str, cluster: str, t: sr.Trade, costs: sr.Costs, against: float) -> Row:
    worst = max(0.0, -t.side * (against / t.entry - 1.0), -t.gross)
    return Row(
        symbol,
        cluster,
        t.entry_ms,
        t.exit_ms,
        t.side,
        float(t.gross),
        float(t.net(costs)),
        float(t.net(costs.scaled(2.0, "x2"))),
        float(worst),
    )


@dataclass(frozen=True)
class Weekend:
    """Clock times of a weekend rule, New York: reference on Friday, entry on Sunday, then the exit."""

    reference: tuple[int, int]
    entry: tuple[int, int]
    exit_day: int
    exit: tuple[int, int]
    least: float
    follow: bool


STOCK_WEEKEND = Weekend((20, 0), (19, 55), 3, (9, 35), WEEKEND_STOCK, False)
GOLD_WEEKEND = Weekend((17, 0), (17, 55), 2, (18, 55), WEEKEND_GOLD, True)


def _close_before(bars: sr.Bars, ms: int) -> float | None:
    k = int(np.searchsorted(bars.t, ms - MINUTE_MS))
    return float(bars.c[k]) if k < len(bars.t) and bars.t[k] == ms - MINUTE_MS else None


def weekend_trades(
    bars: sr.Bars, symbol: str, rule: Weekend, costs: sr.Costs, skip: frozenset[date]
) -> Found:
    """Every weekend that moved enough; the control replays each side on other weekends."""
    first = datetime.fromtimestamp(int(bars.t[0]) / 1000, tz=NEW_YORK).date()
    friday = first + timedelta(days=(4 - first.weekday()) % 7)
    rows: list[Row] = []
    longs: dict[str, float] = {}
    while friday + timedelta(days=rule.exit_day) <= LAST:
        sunday, last = friday + timedelta(days=2), friday + timedelta(days=rule.exit_day)
        monday = friday + timedelta(days=3)
        cluster = friday.isoformat()
        before = _close_before(bars, _ny_ms(friday, *rule.reference))
        now = _close_before(bars, _ny_ms(sunday, *rule.entry))
        start, end = _ny_ms(sunday, *rule.entry), _ny_ms(last, *rule.exit)
        skipped = friday in skip or monday in skip
        friday += timedelta(days=7)
        if skipped or before is None or now is None:
            continue
        up = hold(bars, symbol, cluster, 1, start, end, costs)
        if up is None:
            continue
        longs[cluster] = up.gross
        move = now / before - 1.0
        if abs(move) < rule.least:
            continue
        side = (1 if move > 0 else -1) * (1 if rule.follow else -1)
        found = hold(bars, symbol, cluster, side, start, end, costs)
        if found is not None:
            rows.append(found)
    rng = random.Random(f"{SEED}{symbol}")
    control: list[float] = []
    for r in rows:
        others = [g for c, g in longs.items() if c != r.cluster]
        control += [r.side * rng.choice(others) for _ in range(DRAWS if others else 0)]
    return Found([r.gross for r in rows], rows, control)


def night_trades(bars: sr.Bars, symbol: str) -> Found:
    """L6. Sunday to Thursday evenings; the control starts at random hours of the same weekdays."""
    rng = random.Random(SEED)
    rows: list[Row] = []
    control: list[float] = []
    day = SPOT_FROM
    while day < LAST:
        if day.weekday() in (6, 0, 1, 2, 3):
            start, end = _ny_ms(day, 18, 0), _ny_ms(day + timedelta(days=1), 2, 0)
            found = hold(bars, symbol, day.isoformat(), 1, start, end, GOLD)
            if found is not None:
                rows.append(found)
                for _ in range(DRAWS):
                    at = start + rng.randrange(-18, 6) * 60 * MINUTE_MS
                    other = hold(bars, symbol, "", 1, at, at + NIGHT_HOURS * 60 * MINUTE_MS, GOLD)
                    if other is not None:
                        control.append(other.gross)
        day += timedelta(days=1)
    return Found([r.gross for r in rows], rows, control)


# --- the gold pair (L2) ------------------------------------------------------


def pair_trades(xaut: sr.Bars, paxg: sr.Bars) -> Found:
    """Side +1 buys PAXG and shorts XAUT. Returns are in fractions of one leg."""
    xaut, paxg = fast.align(xaut, paxg)
    t, n = xaut.t, len(xaut.t)
    gap = np.log(paxg.c / xaut.c)
    total, squares = np.r_[0.0, np.cumsum(gap)], np.r_[0.0, np.cumsum(gap * gap)]
    k = GAP_LOOKBACK
    mean, sd = np.full(n, np.nan), np.full(n, np.nan)
    mean[k:] = (total[k:n] - total[: n - k]) / k
    sd[k:] = np.sqrt(np.maximum((squares[k:n] - squares[: n - k]) / k - mean[k:] ** 2, 0.0))
    with np.errstate(invalid="ignore"):
        hits = np.flatnonzero(np.abs(gap - mean) >= np.maximum(GAP_BPS, GAP_SIGMAS * sd))

    def result(i: int, j: int, side: int) -> float:
        return side * float(paxg.o[j] / paxg.o[i] - xaut.o[j] / xaut.o[i])

    def leave(i: int, target: float, side: int) -> int | None:
        """Index of the exit minute for a trade opened at minute i."""
        for m in range(i, n - 1):
            if t[m] - t[i] >= GAP_HOLD_MIN * MINUTE_MS:
                return m
            if side * (gap[m] - target) >= 0:
                return m + 1
        return None

    def cost(i: int, j: int, factor: float) -> float:
        c = GOLD.scaled(factor, "pair")
        days = float(t[j] - t[i]) / sr.DAY_MS
        return 2 * (2 * c.fee + 2 * c.slip + c.funding_per_day * days)

    rows: list[Row] = []
    raw: list[float] = []
    control: list[float] = []
    rng = random.Random(SEED)
    free_from = 0
    for s in hits.tolist():
        i = s + 1
        if i >= n or t[i] != t[s] + MINUTE_MS:
            continue
        side = -1 if gap[s] > mean[s] else 1
        late = int(np.searchsorted(t, t[i] + GAP_HOLD_MIN * MINUTE_MS))
        if late < n:
            raw.append(result(i, late, side))
        if i < free_from:
            continue
        j = leave(i, float(mean[s]), side)
        if j is None:
            continue
        free_from = j + 1
        gross = result(i, j, side)
        path = side * (paxg.c[i:j] / paxg.o[i] - xaut.c[i:j] / xaut.o[i])
        worst = max(0.0, -gross, -float(path.min()) if j > i else 0.0)
        rows.append(
            Row(
                "XAUT-PAXG",
                five.utc_day(int(t[i])),
                int(t[i]),
                int(t[j]),
                side,
                gross,
                gross - cost(i, j, 1.0),
                gross - cost(i, j, 2.0),
                worst,
            )
        )
        for _ in range(DRAWS):
            a = rng.randrange(k, n - 1)
            b = int(np.searchsorted(t, t[a] + (t[j] - t[i])))
            if b < n:
                control.append(result(a, b, side))
    return Found(raw, rows, control)


# --- minute rules on metals (L4, L5) -----------------------------------------


def metal_flush(minutes: sr.Bars) -> fast.Entries:
    """L5. A 5-minute bar of 6 sigma on 5x volume, faded; both baselines exclude the bar."""
    m5 = sr.resample(minutes, 5)
    r = np.log(m5.c / m5.o)
    sigma = rev._rolling_std(r, 288, shift=1)
    volume = scalp._rolling_mean(m5.v, 288, shift=1)
    with np.errstate(invalid="ignore"):
        hit = (np.abs(r) >= FLUSH_SIGMAS * sigma) & (m5.v >= FLUSH_VOLUME * volume) & (sigma > 0)
    out: fast.Entries = []
    for k in np.flatnonzero(hit).tolist():
        close = float(m5.c[k])
        side = -1 if r[k] > 0 else 1
        stop = close - side * abs(close - float(m5.o[k]))
        tick = rev.Tick(int(m5.t[k]) + m5.width_ms, close, "5m", k)
        out.append((tick, fast._signal(side, stop, FLUSH_HOLD_MIN, close)))
    return out


def hour_open(minutes: sr.Bars) -> fast.Entries:
    """L4. H-0374's candidates and rule, unchanged."""
    m = scalp.Minutes.of(minutes)
    rule = scalp.c5_hour_open(m)
    out: fast.Entries = []
    for i in scalp.c5_candidates(m).tolist():
        tick = m.tick(i)
        signal = rule(tick)
        if signal is not None:
            out.append((tick, signal))
    return out


def metal_trades(minutes: sr.Bars, symbol: str, entries: fast.Entries) -> Found:
    costs = GOLD if symbol == "XAUUSDT" else SILVER
    coin = fast.Coin.of(symbol, minutes)
    plans = dict(entries)
    fills = five.run_rule(plans.get, list(plans), coin.market, None, 0.0, 0.0)
    rows = [
        _row(
            symbol,
            five.utc_day(f.trade.entry_ms),
            f.trade,
            costs,
            flush.worst_price(coin.market, f.trade),
        )
        for f in fills
    ]
    ticks = coin.closes(int(minutes.t[0]) + sr.DAY_MS, int(minutes.t[-1]) - sr.DAY_MS)
    control = [
        float(t.gross)
        for d in range(DRAWS)
        for t in five.random_control(fills, ticks, coin.market, SEED + d)
    ]
    return Found(fast._moves(coin, entries, None), rows, control)


# --- verdict -----------------------------------------------------------------


def _clusters(rows: Sequence[Row], less: float = 0.0) -> list[float]:
    """Mean net (or gross less a benchmark, when given) of each day or weekend."""
    groups: dict[str, list[float]] = {}
    for r in rows:
        groups.setdefault(r.cluster, []).append(r.gross - less if less else r.net)
    return [float(np.mean(v)) for v in groups.values()]


def account(rows: Sequence[Row], leverage: int) -> dict[str, float]:
    """10% of the balance as margin a trade, ten open at most, liquidation on the worst move."""
    balance = peak = 1.0
    drawdown, liquidated, taken = 0.0, 0, 0
    open_: list[tuple[int, int, float]] = []

    def settle(until: float) -> None:
        nonlocal balance, peak, drawdown
        while open_ and open_[0][0] <= until:
            balance += heapq.heappop(open_)[2]
            peak = max(peak, balance)
            drawdown = min(drawdown, balance / peak - 1.0)

    for i, r in enumerate(sorted(rows, key=lambda r: (r.entry_ms, r.symbol))):
        settle(r.entry_ms)
        if len(open_) >= MAX_OPEN:
            continue
        gone = r.worst >= 1.0 / leverage - flush.MAINTENANCE
        result = -1.0 if gone else max(-1.0, leverage * r.net)
        liquidated += gone
        taken += 1
        heapq.heappush(open_, (r.exit_ms, i, STAKE * balance * result))
    settle(math.inf)
    return {
        "end_of_100": round(100 * balance, 1),
        "max_drawdown": round(drawdown, 3),
        "liquidated": liquidated,
        "taken": taken,
    }


def _bps(values: Sequence[float]) -> float:
    return round(float(np.mean(values)) * 1e4, 1) if values else 0.0


def judge(
    found: Found, beat_control_t: bool = False, needs_t: float = NEEDS_T
) -> dict[str, object]:
    rows = sorted(found.rows, key=lambda r: (r.entry_ms, r.symbol))
    if len(rows) < 2:
        return {"trades": len(rows), "pass": False, "why": "too few trades"}
    nets = [r.net for r in rows]
    cost = _bps([r.gross - r.net for r in rows])
    raw, control = fast._stats(found.raw), _bps(found.control)
    middle = (rows[0].entry_ms + rows[-1].entry_ms) // 2
    halves = [
        _bps([r.net for r in rows if r.entry_ms < middle]),
        _bps([r.net for r in rows if r.entry_ms >= middle]),
    ]
    t = fast._stats(_clusters(rows))["t"]
    checks = {
        "raw_beats_cost": raw["bps"] > cost,
        "raw_beats_control": raw["bps"] > control,
        "net_positive": _bps(nets) > 0,
        "both_halves": min(halves) > 0,
        "net_positive_2x": _bps([r.net_2x for r in rows]) > 0,
        "t_of_clusters": t >= needs_t,
        "beats_control": _bps([r.gross for r in rows]) > control,
    }
    excess = fast._stats(_clusters(rows, float(np.mean(found.control))))["t"]
    if beat_control_t:
        checks["t_over_control_2"] = excess >= 2.0
    symbols = sorted({r.symbol for r in rows})
    return {
        "raw_move": raw,
        "control_bps": control,
        "trades": len(rows),
        "clusters": len({r.cluster for r in rows}),
        "win_rate": round(sum(n > 0 for n in nets) / len(nets), 3),
        "gross_bps": _bps([r.gross for r in rows]),
        "cost_bps": cost,
        "net_bps": _bps(nets),
        "median_net_bps": round(float(np.median(nets)) * 1e4, 1),
        "net_2x_bps": _bps([r.net_2x for r in rows]),
        "halves_net_bps": halves,
        "t_of_clusters": t,
        "t_over_control": excess,
        "worst_net_bps": round(min(nets) * 1e4, 1),
        "by_symbol": {
            s: [len(x), _bps(x)] for s in symbols for x in [[r.net for r in rows if r.symbol == s]]
        },
        "by_year": {
            y: [len(x), _bps(x)]
            for y in sorted({five.utc_day(r.entry_ms)[:4] for r in rows})
            for x in [[r.net for r in rows if five.utc_day(r.entry_ms)[:4] == y]]
        },
        "checks": checks,
        "pass": all(checks.values()),
        "account_10pct": {f"{x}x": account(rows, x) for x in flush.LEVERAGE}
        if checks["net_positive"]
        else "not run: loses money after costs",
    }


# --- run ---------------------------------------------------------------------


def _stock(folder: Path, name: str) -> Found:
    bars = load_binance(folder, "futures", f"{name}USDT")
    return weekend_trades(bars, name, STOCK_WEEKEND, STOCK, HOLIDAYS)


def _metal(folder: Path, symbol: str) -> tuple[Found, Found]:
    bars = load_binance(folder, "futures", symbol)
    return (
        metal_trades(bars, symbol, hour_open(bars)),
        metal_trades(bars, symbol, metal_flush(bars)),
    )


def _spot_gold(folder: Path) -> tuple[Found, Found]:
    bars = load_binance(folder, "spot", "PAXGUSDT")
    return (
        weekend_trades(bars, "PAXG", GOLD_WEEKEND, GOLD, frozenset()),
        night_trades(bars, "PAXG"),
    )


def _pair(folder: Path) -> Found:
    return pair_trades(load_delta(folder, GOLD_PAIR[0]), load_delta(folder, GOLD_PAIR[1]))


def _pool(parts: Sequence[Found]) -> Found:
    return Found(
        [x for p in parts for x in p.raw],
        [x for p in parts for x in p.rows],
        [x for p in parts for x in p.control],
    )


def run(folder: Path, out: Path) -> Mapping[str, object]:
    with ProcessPoolExecutor(4) as pool:
        spot = pool.submit(_spot_gold, folder)
        pair = pool.submit(_pair, folder)
        metals = [pool.submit(_metal, folder, s) for s in METALS]
        stocks = list(pool.map(_stock, [folder] * len(STOCKS), STOCKS))
        weekend, night = spot.result()
        opens, flushes = zip(*(m.result() for m in metals), strict=True)
        report: dict[str, object] = {
            "L1 H-0384 stock weekend fade": judge(_pool(stocks)),
            "L2 H-0385 gold pair": judge(pair.result()),
            "L3 H-0386 gold weekend follow": judge(weekend),
            "L4 H-0387 hour open, metals": judge(_pool(opens)),
            "L5 H-0388 flush fade, metals": judge(_pool(flushes)),
            "L6 H-0389 gold night hold": judge(night, beat_control_t=True),
        }
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of landed files")
    parser.add_argument("--out", type=Path, default=Path("logs/low-fee-scalps"))
    parser.add_argument("--fetch", action="store_true", help="download missing files first")
    args = parser.parse_args()
    if args.fetch:
        print(f"{len(fetch(args.dir))} files are not in the archive")
    print(json.dumps(run(args.dir, args.out), indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
