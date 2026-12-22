"""New versions of the flush fade on coins it has never seen (research 239, H-0380 to H-0383).

| Card | What changes against H-0376 |
|---|---|
| F1 H-0380 | Only when Binance open interest fell 2%+ during the bar; filled one minute later |
| F2 H-0381 | Only 5-minute moves of 3% or more |
| F3 H-0382 | A limit order at the signal close, live 3 minutes, instead of a market order |
| F4 H-0383 | Buy 3%+ falls only, on 20 other coins ranked before the window (`--crash`) |

Prices are Binance USDT-M futures minutes, open interest is Binance's 5-minute
`metrics` file; both from data.binance.vision. `--fetch` lands the raw zips in
DIR (a landed file is never fetched again). Each card runs once, on
2021-12-15 to 2026-12-14. Leverage is only tried on a card that is net
positive at Delta's normal fees. `make crypto-flush-versions DIR=folder`.
"""

from __future__ import annotations

import argparse
import dataclasses
import io
import json
import zipfile
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

from eulerlab.ingest import crypto
from eulerlab.intraday import crypto_sr as sr
from eulerlab.strategies.studies import crypto_fast_window as fast
from eulerlab.strategies.studies import crypto_reversion as rev
from eulerlab.strategies.studies import crypto_scalp as scalp
from eulerlab.strategies.studies import crypto_sr_five as five

COINS = ("DOGEUSDT", "LINKUSDT", "LTCUSDT", "ADAUSDT", "AVAXUSDT", "TRXUSDT")
# The 20 most traded in November 2021, before the window, less the coins already used.
CRASH_COINS = tuple(
    f"{s}USDT"
    for s in [
        "SAND",
        "1000SHIB",
        "MANA",
        "GALA",
        "LRC",
        "DOT",
        "FTM",
        "CHR",
        "IOTX",
        "AXS",
        "LUNA",
        "OMG",
        "ALICE",
        "MATIC",
        "TLM",
        "CHZ",
        "ENJ",
        "FIL",
        "ALGO",
        "EOS",
    ]
)
FIRST, LAST = date(2021, 12, 15), date(2026, 12, 14)
WARMUP = timedelta(days=14)
ARCHIVE = "https://data.binance.vision/data/futures/um"
SEED = 239
HOLD_MIN = 14
OI_DROP = 0.02
BIG_MOVE = 0.03
NEEDS_T = 2.4
CRASH_NEEDS_T = 2.0
FIVE_MIN_MS = 5 * sr.MINUTE_MS

# Limit in, market out. `fee` is the mean of the two sides; 1 bp slippage falls on
# the exit only, 2 bps on a stop, so the entry's share is taken off here.
MAKER_IN = sr.Costs("delta maker in, taker out", (0.000236 + 0.00059) / 2, 0.00005, 0.00015, 0.0003)
MAKER_IN_OFFER = sr.Costs("maker in, scalper offer out", 0.000236 / 2, 0.00005, 0.00015, 0.0003)

# ASSUMPTION: A-192. 5 bps slippage a side and 10 on a stop, in the minutes after a crash.
CRASH = sr.Costs("delta taker, crash slippage", 0.00059, 0.0005, 0.0010, 0.0003)

LEVERAGE = (1, 2, 3, 5, 10)
# ASSUMPTION: A-191. Isolated margin, 1% maintenance margin on every coin.
MAINTENANCE = 0.01

OpenInterest = dict[int, float]
"""UTC ms of the snapshot -> open interest in coins."""


# --- data --------------------------------------------------------------------


def _files(symbol: str) -> list[str]:
    """Archive paths: whole months of minutes, days for the last part month, days of metrics."""
    start = FIRST - WARMUP
    month = LAST.replace(day=1)
    out = [
        f"monthly/klines/{symbol}/1m/{symbol}-1m-{m}.zip"
        for m in crypto.months_between(start, month - timedelta(days=1))
    ]
    days = [start + timedelta(days=i) for i in range((LAST - start).days + 1)]
    out += [f"daily/klines/{symbol}/1m/{symbol}-1m-{d}.zip" for d in days if d >= month]
    if symbol in COINS:  # only F1 reads open interest
        out += [f"daily/metrics/{symbol}/{symbol}-metrics-{d}.zip" for d in days if d >= FIRST]
    return out


def land(folder: Path, archive: str, names: Sequence[str]) -> list[str]:
    """Land every file not yet there; returns the ones the archive does not have.

    Only a 404 counts as "does not have". Any other failure raises, because a
    study run on a half-landed folder looks complete.
    """

    def one(name: str) -> str | None:
        path = folder / name
        if path.exists():
            return None
        try:
            payload = crypto._fetch(f"{archive}/{name}", user_agent="python-urllib")
        except FileNotFoundError:
            return name
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".partial")
        partial.write_bytes(payload)
        partial.replace(path)
        return None

    with ThreadPoolExecutor(12) as pool:
        return [e for e in pool.map(one, names) if e]


def fetch(folder: Path, coins: Sequence[str] = COINS) -> list[str]:
    return land(folder, ARCHIVE, [f for s in coins for f in _files(s)])


def _lines(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        text = z.read(z.namelist()[0]).decode()
    lines = text.splitlines()
    return lines if lines and lines[0][:1].isdigit() else lines[1:]


def read_bars(paths: Sequence[Path]) -> sr.Bars:
    """Minute bars from archive zips, in order, without repeats."""
    parts = [
        np.loadtxt(io.StringIO("\n".join(_lines(p))), delimiter=",", usecols=range(6), ndmin=2)
        for p in paths
    ]
    rows = np.concatenate(parts)
    # Binance's spot files carry microseconds from January 2025.
    rows[:, 0] = np.where(rows[:, 0] > 1e14, rows[:, 0] // 1000, rows[:, 0])
    _, first = np.unique(rows[:, 0], return_index=True)
    rows = rows[first]
    return sr.Bars(
        t=rows[:, 0].astype(np.int64),
        o=rows[:, 1],
        h=rows[:, 2],
        low=rows[:, 3],
        c=rows[:, 4],
        v=rows[:, 5],
        width_ms=sr.MINUTE_MS,
    )


def load_minutes(folder: Path, symbol: str) -> sr.Bars:
    names = [f for f in _files(symbol) if "/klines/" in f and (folder / f).exists()]
    return read_bars([folder / f for f in names])


def load_open_interest(folder: Path, symbol: str) -> OpenInterest:
    out: OpenInterest = {}
    for name in _files(symbol):
        if "/metrics/" not in name or not (folder / name).exists():
            continue
        with zipfile.ZipFile(folder / name) as z:
            lines = z.read(z.namelist()[0]).decode().splitlines()[1:]
        for line in lines:
            stamp, _symbol, coins = line.split(",")[:3]
            when = datetime.fromisoformat(stamp).replace(tzinfo=UTC)
            if coins and float(coins) > 0:
                out[int(when.timestamp()) * 1000] = float(coins)
    return out


# --- entries -----------------------------------------------------------------


def forced_only(entries: fast.Entries, oi: OpenInterest) -> fast.Entries:
    """F1. The bar's open interest fell 2%+; decided a minute later, once it is out."""
    out: fast.Entries = []
    for tick, signal in entries:
        # ASSUMPTION: A-190. The value stamped at the close is readable a minute later.
        before, after = oi.get(tick.now_ms - FIVE_MIN_MS), oi.get(tick.now_ms)
        if before is None or after is None or after / before - 1.0 > -OI_DROP:
            continue
        out.append((dataclasses.replace(tick, now_ms=tick.now_ms + sr.MINUTE_MS), signal))
    return out


def big_only(entries: fast.Entries, m5: sr.Bars) -> fast.Entries:
    """F2. The bar moved 3%+."""
    return [(t, s) for t, s in entries if abs(m5.c[t.k] / m5.o[t.k] - 1.0) >= BIG_MOVE]


def crashes_only(entries: fast.Entries, m5: sr.Bars) -> fast.Entries:
    """F4. The bar fell 3%+, so the fade is a buy."""
    return [(t, s) for t, s in big_only(entries, m5) if s.plan.side > 0]


def later(entries: fast.Entries) -> fast.Entries:
    """The same signals decided one minute later."""
    return [
        (dataclasses.replace(t, now_ms=t.now_ms + sr.MINUTE_MS), signal) for t, signal in entries
    ]


# --- one coin ----------------------------------------------------------------


@dataclass(frozen=True)
class Placed:
    """A trade with the worst price seen while it was open, for liquidation."""

    symbol: str
    trade: sr.Trade
    worst: float


@dataclass(frozen=True)
class CoinResult:
    symbol: str
    minutes: int
    moves: dict[str, list[float]]
    trades: dict[str, list[Placed]]
    control: dict[str, list[sr.Trade]]


def worst_price(market: sr.Market, trade: sr.Trade) -> float:
    lo, hi = market.minute_at(trade.entry_ms), market.minute_at(trade.exit_ms)
    if trade.side > 0:
        return min([trade.exit, *market.low[lo:hi]])
    return max([trade.exit, *market.h[lo:hi]])


def run_coin(folder: Path, symbol: str, crash: bool = False) -> CoinResult:
    coin = fast.Coin.of(symbol, load_minutes(folder, symbol))
    start, end = sr.utc_ms(FIRST), sr.utc_ms(LAST + timedelta(days=1))
    base = fast._within(fast.flush_entries(symbol, coin.minutes), start, end)
    m5 = rev.Frames.of(coin.minutes).m5
    versions: dict[str, fast.Entries]
    if crash:
        falls = crashes_only(base, m5)
        versions = {"F4": falls, "F4 one minute late": later(falls)}
    else:
        versions = {
            "F1": forced_only(base, load_open_interest(folder, symbol)),
            "F2": big_only(base, m5),
            "F3": base,
        }
    ticks = coin.closes(start, end)
    moves: dict[str, list[float]] = {}
    trades: dict[str, list[Placed]] = {}
    control: dict[str, list[sr.Trade]] = {}
    for number, (key, entries) in enumerate(versions.items()):
        plans = dict(entries)
        if key == "F3":
            fills = scalp.run_maker(plans.get, list(plans), coin.market)
        else:
            fills = five.run_rule(plans.get, list(plans), coin.market, None, scalp.MIN_STOP, 0.0)
        moves[key] = fast._moves(coin, entries, HOLD_MIN)
        trades[key] = [Placed(symbol, f.trade, worst_price(coin.market, f.trade)) for f in fills]
        seed = SEED + 10 * (CRASH_COINS if crash else COINS).index(symbol) + number
        control[key] = five.random_control(fills, ticks, coin.market, seed)
    return CoinResult(symbol, len(coin.minutes), moves, trades, control)


# --- verdict -----------------------------------------------------------------


def daily_t(trades: Sequence[sr.Trade], costs: sr.Costs) -> float:
    """t of the daily means, because coins flush on the same days."""
    days: dict[str, list[float]] = {}
    for t in trades:
        days.setdefault(five.utc_day(t.entry_ms), []).append(t.net(costs))
    return fast._stats([float(np.mean(v)) for v in days.values()])["t"]


def by_year(trades: Sequence[sr.Trade], costs: sr.Costs) -> dict[str, list[float]]:
    """Trades and mean bps in each of the five years that start on 15 December."""
    out: dict[str, list[float]] = {}
    for y in range(FIRST.year, LAST.year):
        lo, hi = sr.utc_ms(date(y, 12, 15)), sr.utc_ms(date(y + 1, 12, 15))
        nets = [t.net(costs) for t in trades if lo <= t.entry_ms < hi]
        out[f"{y}-12 to {y + 1}-12"] = [
            len(nets),
            round(float(np.mean(nets)) * 1e4, 1) if nets else 0.0,
        ]
    return out


def without_best_days(trades: Sequence[sr.Trade], costs: sr.Costs, n: int = 3) -> float:
    """Mean net bps with the n days that earned the most left out."""
    days: dict[str, list[float]] = {}
    for t in trades:
        days.setdefault(five.utc_day(t.entry_ms), []).append(t.net(costs))
    kept = sorted(days.values(), key=sum)[:-n]
    return round(float(np.mean([x for v in kept for x in v])) * 1e4, 1) if kept else 0.0


def levered(
    placed: Sequence[Placed], costs: sr.Costs, leverage: int, coins: int = len(COINS)
) -> dict[str, float]:
    """Compounded balance with an equal share of it, one per coin, as each trade's isolated margin."""
    room = 1.0 / leverage - MAINTENANCE
    balance = peak = 1.0
    drawdown, liquidated = 0.0, 0
    for p in sorted(placed, key=lambda p: (p.trade.exit_ms, p.symbol)):
        t = p.trade
        against = -t.side * (float(p.worst) / t.entry - 1.0)
        if against >= room:
            result = -1.0
            liquidated += 1
        else:
            result = max(-1.0, leverage * float(t.net(costs)))
        balance *= 1.0 + result / coins
        peak = max(peak, balance)
        drawdown = min(drawdown, balance / peak - 1.0)
    return {
        "end_of_100": round(100.0 * balance, 1),
        "max_drawdown": round(drawdown, 3),
        "liquidated": liquidated,
    }


def judge(key: str, coins: Sequence[CoinResult]) -> dict[str, object]:
    crash = key.startswith("F4")
    normal, offer = (MAKER_IN, MAKER_IN_OFFER) if key == "F3" else (sr.DELTA_TAKER, fast.OFFER)
    if crash:
        normal, offer = CRASH, sr.DELTA_TAKER
    start, end = sr.utc_ms(FIRST), sr.utc_ms(LAST + timedelta(days=1))
    placed = sorted(
        (p for c in coins for p in c.trades[key]), key=lambda p: (p.trade.entry_ms, p.symbol)
    )
    trades = [p.trade for p in placed]
    control = [t for c in coins for t in c.control[key]]
    costs = (sr.GROSS, offer, normal, normal.scaled(2.0, "normal x2"))
    s = {c.name: sr.summarise(trades, c, start, end) for c in costs}
    main = s[normal.name]
    rand = sr.summarise(control, sr.GROSS, start, end)
    years = by_year(trades, normal)
    t = daily_t(trades, normal)
    checks = {
        "net_positive": main.mean_bps > 0,
        "both_halves": main.first_half_bps > 0 and main.second_half_bps > 0,
        "net_positive_2x": s["normal x2"].mean_bps > 0,
        "three_of_five_years": sum(bps > 0 for _n, bps in years.values()) >= 3,
        "t_of_days": t >= (CRASH_NEEDS_T if crash else NEEDS_T),
        "beats_random_gross": s["gross"].mean_bps > rand.mean_bps,
    }
    if crash:
        checks["net_without_3_best_days"] = without_best_days(trades, normal) > 0
    return {
        "raw_move_at_hold": fast._stats([m for c in coins for m in c.moves[key]]),
        "by_cost": {name: asdict(x) for name, x in s.items()},
        "gross_t_of_days": daily_t(trades, sr.GROSS),
        "net_t_of_days": t,
        "random_gross_bps": round(rand.mean_bps, 1),
        "by_year_normal": years,
        "by_coin_gross": {
            c.symbol: fast._stats([p.trade.gross for p in c.trades[key]]) for c in coins
        },
        "exits": five.exit_reasons(trades),
        "worst_trade_bps": round(min((x.gross for x in trades), default=0.0) * 1e4, 1),
        "checks": checks,
        "pass": all(checks.values()),
        "leverage": {f"{x}x": levered(placed, normal, x, len(coins)) for x in LEVERAGE}
        if checks["net_positive"]
        else "not run: loses money at normal fees",
    }


def run(folder: Path, out: Path, crash: bool = False) -> Mapping[str, object]:
    symbols = CRASH_COINS if crash else COINS
    n = len(symbols)
    with ProcessPoolExecutor(3) as pool:
        coins = list(pool.map(run_coin, [folder] * n, symbols, [crash] * n))
    report: dict[str, object] = {
        "window": [FIRST.isoformat(), LAST.isoformat()],
        "minutes": {c.symbol: c.minutes for c in coins},
    }
    report |= {key: judge(key, coins) for key in coins[0].trades}
    if crash:
        trades = [p.trade for c in coins for p in c.trades["F4"]]
        report["F4 without 3 best days, bps"] = without_best_days(trades, CRASH)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=2, default=five.to_json))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dir", type=Path, required=True, help="folder of archive files")
    parser.add_argument("--out", type=Path, default=Path("logs/crypto-flush-versions"))
    parser.add_argument("--fetch", action="store_true", help="download missing files first")
    parser.add_argument("--crash", action="store_true", help="run F4 on its own 20 coins")
    args = parser.parse_args()
    if args.fetch:
        missing = fetch(args.dir, CRASH_COINS if args.crash else COINS)
        print(f"{len(missing)} files not landed", *missing[:20], sep="\n")
    print(json.dumps(run(args.dir, args.out, args.crash), indent=2, default=five.to_json))


if __name__ == "__main__":
    main()
