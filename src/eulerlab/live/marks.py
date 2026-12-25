"""What a strategy did, and is doing, on the symbol a chart shows (ADR-253).

Three sources, kept apart because they are different evidence:

- **past**: the trades stored with the strategy's latest backtest report;
- **paper**: the fills of its paper deployments;
- **live**: the minute rules' own code (`paper_scan.first_plan`, `bracket.run`),
  run on the venue's finished one-minute candles.

A live signal carries no win rate. Scoring a rule on whichever symbol is on
screen would be a backtest nobody counted, so only stored results are scored.
"""

from __future__ import annotations

import json
import re
import threading
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from statistics import fmean
from typing import Any

from eulerlab import forward, reports, results, trades
from eulerlab.deploy import analysis, deployments, intraday_book
from eulerlab.deploy.signals import title_of
from eulerlab.filecache import FileMemo, stamp
from eulerlab.intraday import bracket, paper_scan, store
from eulerlab.intraday.tweezer import Candle, Plan, Rules
from eulerlab.live import history
from eulerlab.live.feeds import AngelSession
from eulerlab.live.ticks import IST, IST_SHIFT_S, display_key, market_open, utc_now
from eulerlab.paths import data_path
from eulerlab.strategies import REGISTRY, archive
from eulerlab.strategies.intraday.crypto import CRYPTO_SIGNALS
from eulerlab.strategies.intraday.india import INDIA_SIGNALS
from eulerlab.workspace import Workspace

COUNTS = data_path("derived/chart_trade_counts.json")
SESSIONS = 5
"""Sessions of live signals drawn: what a one-minute chart shows."""
EQUITY = 1_000_000.0
"""What the rules size on, as in their backtests. No size is shown."""
SETTLE_S = 4
"""Wait after a minute ends before asking the venue for its candle."""
STILL_OPEN = 1 << 30
"""A last-candle index never reached, so an unfinished session closes nothing."""
CONTRACTS = {
    "NIFTY 50": r"NIFTY(?![A-Z]| BANK| NEXT| MID)",
    "NIFTY BANK": r"(BANKNIFTY|NIFTY BANK)",
    "SENSEX": r"SENSEX(?![A-Z])",
}
"""An index's futures and options trades are drawn on the index's own chart."""


def _names(key: str) -> tuple[re.Pattern[str], bool]:
    """Matches the stored names of a charted symbol; and whether it is a coin."""
    venue, _, symbol = key.partition(":")
    if venue == "DELTA":  # tested on Binance, whose BTCUSDT is Delta's BTCUSD
        return re.compile(re.escape(symbol) + r"T?\Z"), True
    if venue == "NSE" and symbol in CONTRACTS:
        return re.compile(CONTRACTS[symbol]), False
    return re.compile(re.escape(symbol if venue == "NSE" else key) + r"\Z"), False


def _fits(asset_class: str, coin: bool) -> bool:
    """A US ticker can be spelled like an NSE one, so the market has to agree."""
    return asset_class == "crypto" if coin else asset_class not in ("crypto", "us", "fx")


# --- past ------------------------------------------------------------------------


def _latest_reports(tenant: Workspace) -> dict[str, Path]:
    """Each strategy's report that the library is showing."""
    out = {}
    for log in sorted(tenant.results.glob("*.jsonl")):
        run = results.latest(tenant, log.stem)
        path = run and reports._path(tenant, log.stem, run.configuration)
        if path and path.exists():
            out[log.stem] = path
    return out


def _report(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    keep = ("trades", "asset_class", "cost_mode", "period")
    return {name: loaded.get(name) for name in keep} if isinstance(loaded, dict) else {}


_REPORT = FileMemo(_report, size=12)
_COUNTING = threading.Lock()


def _counts(files: Mapping[str, Path]) -> dict[str, tuple[str, dict[str, int]]]:
    """Per strategy: its market, and trades per symbol. Kept on disk, because
    reading every report takes seconds and they rarely change."""
    with _COUNTING:
        try:
            held = json.loads(COUNTS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            held = {}
        now: dict[str, Any] = {}
        for path in files.values():
            at = list(stamp(path) or ())
            now[str(path)] = held.get(str(path))
            if not now[str(path)] or now[str(path)][0] != at:
                report = _report(path)
                rows = Counter(t["symbol"] for t in report.get("trades") or [])
                now[str(path)] = [at, report.get("asset_class") or "equity", rows]
        if any(held.get(name) != row for name, row in now.items()):
            COUNTS.parent.mkdir(parents=True, exist_ok=True)
            tmp = COUNTS.with_suffix(".partial")
            tmp.write_text(json.dumps({**held, **now}), encoding="utf-8")
            tmp.replace(COUNTS)
    return {name: (now[str(path)][1], now[str(path)][2]) for name, path in files.items()}


def _score(rows: Sequence[Mapping[str, Any]], **about: Any) -> dict[str, Any] | None:
    """The small box beside a strategy's name. After costs, unless it says not."""
    if not rows:
        return None
    total = trades.summary(rows)
    closed = [float(t["return_pct"]) for t in rows if not t["open"]]
    return {
        "closed": total["closed"],
        "open": total["open"],
        "win_rate": total["win_rate"],
        "average": round(fmean(closed), 6) if closed else None,
        **about,
    }


def _drawn(trade: Mapping[str, Any], source: str, at: Mapping[Any, str] | None = None) -> Any:
    """One stored trade. A time is a date, or the chart's own key when the
    minute was recorded."""

    def when(end: str) -> str | int | None:
        day = trade[f"{end}_day"]
        clock = (at or {}).get((trade["symbol"], day, trade[f"{end}_price"]))
        return display_key(datetime.fromisoformat(clock)) if clock else day

    return {
        "source": source,
        "symbol": trade["symbol"],
        "side": trade["side"],
        "in": when("entry"),
        "in_price": trade["entry_price"],
        "out": when("exit"),
        "out_price": trade["exit_price"],
        "made": None if trade["open"] else trade["return_pct"],
    }


# --- paper -----------------------------------------------------------------------


def _paper_fills() -> dict[str, list[dict[str, Any]]]:
    """Each strategy's paper fills, from its newest deployment that has any."""
    out: dict[str, list[dict[str, Any]]] = {}
    for one in deployments.all_deployments():  # newest first
        if one.mode == "paper" and one.strategy_id not in out:
            fills = _FILLS(one.folder / "fills.json")
            if fills:
                out[one.strategy_id] = fills
    return out


def _read_fills(path: Path) -> list[dict[str, Any]]:
    try:
        return list(json.loads(path.read_text(encoding="utf-8"))["fills"])
    except (OSError, ValueError, KeyError):
        return []


_FILLS = FileMemo(_read_fills)


# --- live ------------------------------------------------------------------------


@dataclass
class _Session:
    """One rule on one symbol on one day. What it has said is not taken back."""

    seen: datetime | None = None
    """The last candle judged."""
    plan: Plan | None = None
    done: dict[str, Any] | None = None


@dataclass
class _Line:
    """One symbol's one-minute candles, and what each rule made of them."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    candles: dict[datetime, Candle] = field(default_factory=dict)
    archive_day: date | None = None
    minute: int = 0
    sessions: dict[tuple[str, date], _Session] = field(default_factory=dict)


_LINES: dict[str, _Line] = {}


def _rules(key: str) -> Mapping[str, paper_scan._Signal]:
    venue = key.partition(":")[0]
    return CRYPTO_SIGNALS if venue == "DELTA" else INDIA_SIGNALS if venue == "NSE" else {}


def _refresh(line: _Line, key: str, session: AngelSession, now: datetime, first: date) -> None:
    """Finished one-minute candles since `first`: the archive's, then the venue's."""
    venue, _, symbol = key.partition(":")
    zone = UTC if venue == "DELTA" else IST
    minute = int(now.timestamp() - SETTLE_S) // 60
    # Closed for a few minutes, with the last candles already here: nothing to ask.
    closed = not market_open(venue, now - timedelta(minutes=5)) and not market_open(venue, now)
    if minute == line.minute or (line.minute and closed):
        return
    if venue == "NSE" and line.archive_day != now.date():
        line.archive_day = now.date()
        try:
            older = store.fetch(symbol, start=first)
        except (Exception, SystemExit):  # no key (it exits), or out of reach: fewer days
            older = []
        line.candles |= {c.ts: c for c in older}
    last = max(line.candles, default=None)
    since = last - timedelta(minutes=3) if last and line.minute else None
    for row in history.recent(key, 1, session, since=since):
        at = datetime.fromtimestamp(row["time"] - IST_SHIFT_S, zone)
        if at.date() >= first and int(at.timestamp()) // 60 < minute:
            line.candles[at] = Candle(
                at, row["open"], row["high"], row["low"], row["close"], row["volume"]
            )
    line.minute = minute


def _wire(trade: bracket.Trade, running: bool) -> dict[str, Any]:
    plan, held = trade.plan, trade.plan.shares - trade.shares_exited
    left = trade.exits[-1] if trade.exits and held <= 0 else None
    state = "closed" if left else "open" if trade.filled else "waiting" if running else "missed"
    # The rules move the stop to the entry once the first target is taken.
    safe = any(leg.reason == "target 1" for leg in trade.exits)
    return {
        "state": state,
        "at": display_key(plan.signal_ts),
        "entry": round(plan.entry, 4),
        "stop": round(max(plan.stop, trade.entry_price) if safe else plan.stop, 4),
        "target": round(plan.target_2 if safe and plan.shares_2 else plan.target_1, 4),
        "in": display_key(trade.entry_ts) if trade.entry_ts else None,
        "in_price": round(trade.entry_price, 4) if trade.filled else None,
        "out": display_key(left.ts) if left else None,
        "out_price": round(left.price, 4) if left else None,
        "why": left.reason if left else None,
        "made": round(trade.net_pnl() / (trade.entry_price * plan.shares), 6) if left else None,
    }


def _judge(line: _Line, key: str, rule: str, now: datetime) -> list[dict[str, Any]]:
    """The rule's signals over the last sessions, oldest first."""
    coin = key.startswith("DELTA:")
    zone, close = (UTC, dtime(23, 59)) if coin else (IST, dtime(15, 29))
    clock = now.astimezone(zone)
    candles = [line.candles[at] for at in sorted(line.candles)]
    starts = [i for i, c in enumerate(candles) if not i or c.ts.date() != candles[i - 1].ts.date()]
    out = []
    for first, last in list(zip(starts, [*starts[1:], len(candles)], strict=True))[-SESSIONS:]:
        day = candles[first].ts.date()
        running = day == clock.date() and clock.time() <= close
        one = line.sessions.setdefault((rule, day), _Session())
        if one.done is None:
            # Like the backtest, the session's last minute is not judged.
            until = last if running else last - 1
            begin = max(first, paper_scan.WARMUP_BARS)
            while one.seen and begin < until and candles[begin].ts <= one.seen:
                begin += 1
            if one.plan is None and begin < until:
                found = paper_scan.first_plan(
                    _rules(key)[rule],
                    candles,
                    range(begin, until),
                    paper_scan.adopted_rules(rule),
                    EQUITY,
                    {},
                )
                one.plan = found[1] if found else None
                one.seen = candles[until - 1].ts
            if one.plan is not None:
                after = [c for c in candles[first:last] if c.ts > one.plan.signal_ts]
                trade = bracket.run(
                    one.plan,
                    after,
                    Rules(),
                    session_end_index=STILL_OPEN if running else None,
                    asset_class="crypto" if coin else "equity",
                )
                wire = _wire(trade, running)
                if not running:
                    one.done = wire
                out.append(wire)
            elif not running:
                one.done = {}
        elif one.done:
            out.append(one.done)
    return out


def live(
    key: str, wanted: Collection[str], session: AngelSession, now: datetime | None = None
) -> dict[str, list[dict[str, Any]]]:
    """Signals of the minute rules among `wanted`. Raises what the venue raises."""
    rules, now = [r for r in wanted if r in _rules(key)], now or utc_now()
    holdout = intraday_book.holdout_end()
    if not rules or holdout is None:
        return {}
    # Minutes up to the holdout's end are never read here, not even as warm-up.
    first = max(now.date() - timedelta(days=intraday_book.WARMUP_DAYS), holdout + timedelta(days=1))
    line = _LINES.setdefault(key, _Line())
    with line.lock:
        _refresh(line, key, session, now, first)
        return {rule: _judge(line, key, rule, now) for rule in rules}


# --- what the chart asks for -------------------------------------------------------


def _verdict(strategy_id: str, gate: Mapping[str, tuple[str, date]]) -> str:
    """The gate's latest word on it, or nothing."""
    declared = REGISTRY.get(strategy_id)
    subjects = [strategy_id, *(declared.ledger_subjects if declared else [])]
    said = [gate[s] for s in subjects if s in gate]
    return max(said, key=lambda one: one[1])[0].upper() if said else ""


def choices(key: str, tenant: Workspace) -> list[dict[str, Any]]:
    """Every strategy with something to draw on this symbol, less those put away."""
    names, coin = _names(key)
    found: dict[str, Counter[str]] = {}
    for strategy, (market, rows) in _counts(_latest_reports(tenant)).items():
        if (
            n := sum(n for name, n in rows.items() if names.match(name))
            if _fits(market, coin)
            else 0
        ):
            found.setdefault(strategy, Counter())["past"] = n
    for strategy, fills in _paper_fills().items():
        if n := sum(bool(names.match(f["symbol"])) for f in fills):
            found.setdefault(strategy, Counter())["paper"] = n
    for strategy in _rules(key):
        found.setdefault(strategy, Counter())["live"] = 1
    gate, gone = (
        forward.verdicts(tenant.ledger),
        {**archive.read(tenant), **archive.deleted(tenant)},
    )
    out = [
        {
            "id": strategy,
            "title": title_of(strategy),
            "verdict": _verdict(strategy, gate),
            "past": counts["past"],
            "paper": counts["paper"] > 0,
            "live": counts["live"] > 0,
        }
        for strategy, counts in found.items()
        if strategy not in gone
    ]
    order = {"PROMOTE": 0, "PAPER": 1, "": 2}
    return sorted(out, key=lambda s: (order.get(s["verdict"], 3), -s["past"], s["title"]))


def stored(key: str, wanted: Collection[str], tenant: Workspace) -> list[dict[str, Any]]:
    """Past and paper trades of these strategies on this symbol, with their score."""
    names, coin = _names(key)
    files, paper, gate = _latest_reports(tenant), _paper_fills(), forward.verdicts(tenant.ledger)
    out: list[dict[str, Any]] = []
    gone = archive.deleted(tenant)
    for strategy in wanted:
        if strategy in gone or (
            strategy not in files and strategy not in paper and strategy not in REGISTRY
        ):
            continue
        report = _REPORT(files[strategy]) if strategy in files else {}
        past = [t for t in report.get("trades") or [] if names.match(t["symbol"])]
        if not _fits(report.get("asset_class") or "equity", coin):
            past = []
        fills = [f for f in paper.get(strategy, []) if names.match(f["symbol"])]
        at = {(f["symbol"], f["day"], round(f["price"], 4)): f["at"] for f in fills if "at" in f}
        forward_trades = trades.round_trips(analysis.fills_of(fills))
        out.append(
            {
                "id": strategy,
                "title": title_of(strategy),
                "verdict": _verdict(strategy, gate),
                "past": _score(
                    past, period=report.get("period"), costs=report.get("cost_mode") == "realistic"
                ),
                "paper": _score(forward_trades, period=None, costs=True),
                "live": strategy in _rules(key),
                "trades": [_drawn(t, "past") for t in past]
                + [_drawn(t, "paper", at) for t in forward_trades],
            }
        )
    return out
