"""The market data only the pages and backtests could read, as tables for `figures` (ADR-287).

Asked about the S&P 500, the desk said "US data is not in here" beside a page showing 498 of
its stocks (2026-12-26). Each function gives the rows of one table, newest prices with their
day, so no answer has to guess which day a figure is from. Everything here is public market
data; no account, book or order is read.
"""

from __future__ import annotations

import gzip
import json
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab.paths import data_path

Value = str | int | float | None
Rows = list[tuple[Value, ...]]

US_SESSIONS = 260
CRYPTO_DAYS = 90
FX_DAYS = 30
FNO_SESSIONS = 5
FX_CACHE = data_path("cache/fx_daily.json")
"""One small row a landed file. A landed file never changes, so neither does its row."""


def _moves(rows: Iterable[tuple[str, date, float]]) -> list[tuple[str, date, float, float | None]]:
    """(name, day, close, change in percent on the day held before it), oldest first."""
    out, before = [], dict[str, float]()
    for name, day, close in sorted(rows):
        was = before.get(name)
        out.append((name, day, close, round((close / was - 1) * 100, 2) if was else None))
        before[name] = close
    return out


def us_days() -> Rows:
    from eulerlab.features import us_panel

    sectors = us_panel.sectors()
    held = us_panel.last_sessions(US_SESSIONS)
    return [
        (symbol, sectors.get(symbol), day.isoformat(), close, move)
        for symbol, day, close, move in _moves((r.symbol, r.day, r.close) for r in held)
    ]


def _coins() -> list[str]:
    """The crypto universe by Delta's names. Where Delta lists a thousand of a small coin as one
    contract, that one is asked for too."""
    from eulerlab.ingest import crypto

    listed = crypto.UNIVERSE_FILE.read_text(encoding="utf-8").splitlines()
    coins = [s.strip().removesuffix("USDT") for s in listed if s.strip() and s[0] != "#"]
    return [f"{c}USD" for c in coins] + ["1000PEPEUSD"]


def _coin_days(symbol: str) -> list[tuple[str, date, float]]:
    from eulerlab.ingest import delta

    now = int(time.time())
    bars, _ = delta.candles(symbol, start=now - CRYPTO_DAYS * 86_400, end=now)
    return [
        (symbol, datetime.fromtimestamp(b["time"], UTC).date(), b["close"])
        for b in bars
        if b["close"]
    ]


def crypto_days() -> Rows:
    """Delta's daily bars, asked for as needed: one request a coin, and today is in them. The
    landed minutes were 7,263 files and 12 minutes for the first question (2026-12-26)."""
    with ThreadPoolExecutor(8) as pool:
        held = [bar for bars in pool.map(_coin_days, _coins()) for bar in bars]
    return [(symbol, day.isoformat(), close, move) for symbol, day, close, move in _moves(held)]


def _fx_close(relative: str) -> float | None:
    from eulerlab.ingest import fx, landing_reader

    try:
        lines = gzip.decompress(landing_reader.read(relative, cache=False)).splitlines()
        return fx.Bar.from_row(json.loads(next(ln for ln in reversed(lines) if ln.strip()))).close
    except Exception:  # an unreadable day is left out, and tried again next time
        return None


def fx_days(cache: Path = FX_CACHE) -> Rows:
    from eulerlab.ingest import landing_reader

    since = (datetime.now(UTC).date() - timedelta(days=FX_DAYS)).isoformat()
    listed = [
        p
        for p in landing_reader.available("fx", "*/*/*.jsonl.gz", stale_ok=True)
        if Path(p).name[:10] >= since
    ]
    try:
        held: dict[str, float] = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        held = {}
    missing = [p for p in listed if p not in held]
    if missing:
        with ThreadPoolExecutor(8) as pool:
            for path, close in zip(missing, pool.map(_fx_close, missing), strict=True):
                if close is not None:
                    held[path] = close
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(held, indent=0, sort_keys=True), encoding="utf-8")
    closes = (
        (p.split("/")[1], date.fromisoformat(Path(p).name[:10]), held[p])
        for p in listed
        if p in held
    )
    return [(pair, day.isoformat(), close, move) for pair, day, close, move in _moves(closes)]


def world_prices() -> Rows:
    """The Today page's world strip: the last sweep (`make world`), with when it was taken.
    Coins never close, so theirs are Delta's prices now; the sweep's stand in when it is away."""
    from eulerlab import indices
    from eulerlab.assistant import more_tables
    from eulerlab.ingest import delta

    page = indices.load() or {}
    at = more_tables.swept(page.get("taken_at"))
    coins = delta.live().tickers
    out: Rows = [
        (c.name, "crypto", c.mark, round(c.change_24h, 2), c.at[:10], "now") for c in coins
    ]
    taken = more_tables._ist(at.isoformat()) if at else ""
    named = {str(r[0]) for r in out}
    kinds = {"world": "index", "crypto": "crypto", "fx": "currency", "commodities": "commodity"}
    for part in (*kinds, "macro"):
        listed = page.get(part)
        for row in listed if isinstance(listed, list) else []:
            # The macro part repeats an index with another source's price.
            if str(row.get("name")) in named:
                continue
            named.add(str(row.get("name")))
            kind = kinds.get(part) or str(row.get("group"))
            name = str(row.get("name"))
            day = taken[:10] if kind == "crypto" or not at else more_tables.world_day(name, at)
            out.append((name, kind, row.get("last"), row.get("change_pct"), day, taken))
    return out


def mutual_funds() -> Rows:
    """Direct growth plans at the newest NAV held."""
    from eulerlab.ingest import landing_reader

    files = sorted(landing_reader.available("mf", "navall/*.jsonl.gz", stale_ok=True))
    if not files:
        return []
    out: Rows = []
    for line in gzip.decompress(landing_reader.read(files[-1])).splitlines():
        row = json.loads(line)
        plan = f"{row.get('plan')} {row.get('option')}".lower()
        if "direct" in plan and "growth" in plan:
            out.append((row["name"], row["nav"], row["event_time"]))
    return out


def nifty_fno() -> Rows:
    """Nifty's futures and options, the last few sessions. The settlement price stands in for a
    contract that did not trade."""
    from eulerlab.market_context import last_lines
    from eulerlab.options.nifty_history import OUT

    out: Rows = []
    for line in last_lines(OUT, FNO_SESSIONS):
        held = json.loads(line)
        for expiry, close, settle, volume, oi, _lot in held["fut"]:
            out.append((held["d"], expiry, None, "FUT", close or settle, volume, oi))
        for expiry, strike, right, close, settle, volume, oi, _lot in held["opt"]:
            out.append((held["d"], expiry, strike, right, close or settle, volume, oi))
    return out


def index_futures_held() -> Rows:
    """Who is long index futures, in percent of what they hold."""
    from eulerlab import market_context

    series = market_context.positioning(market_context.PositionHistory()._load()).get("series", {})
    days = series.get("days") or []
    return [
        (day, who, round(share * 100, 1))
        for who, shares in series.items()
        if who != "days"
        for day, share in zip(days, shares, strict=True)
        if share is not None
    ]


def delivery() -> Rows:
    from eulerlab import market_context

    return [
        (symbol, day.isoformat(), share)
        for day, stocks in market_context.delivery_days()[-5:]
        for symbol, share in stocks.items()
    ]


def nse_reports() -> Rows:
    """NSE's evening reports, as the Deals & filings tab shows them: the largest of each."""
    from eulerlab import market_reports

    if not market_reports.OUT.exists():
        return []
    page = json.loads(market_reports.OUT.read_text(encoding="utf-8"))
    out: Rows = []

    def add(
        report: str, rows: Sequence[Any], day: Callable[[Any], Any], *keys: str, unit: str
    ) -> None:
        symbol, who, side, value = keys
        for r in rows:
            # "24-Dec-2026 17:40" and "closes 24-Dec-2026" too, or a sort by day is wrong.
            word, _, rest = str(day(r)).rpartition("closes ")
            found = market_reports._date(rest.split(" ")[0])
            when = f"{word and 'closes '}{found}" if found else day(r)
            out.append(
                (report, str(when), r.get(symbol), r.get(who), r.get(side), r.get(value), unit)
            )

    def part(name: str) -> dict[str, Any]:
        held = page.get(name) or {}
        return held if held.get("available") else {}

    deals = part("deals")
    seen: dict[str, Any] = {
        json.dumps(r, sort_keys=True): r
        for r in [*deals.get("today", []), *deals.get("largest", [])]
    }
    for kind in ("bulk", "block"):
        rows = [r for r in seen.values() if r.get("kind") == kind]
        add(f"{kind} deal", rows, lambda r: r["date"], "symbol", "client", "side", "value_cr", unit="crore")  # fmt: skip
    filings = part("filings")
    add("promoter filing", filings.get("sast", []), lambda r: r["time"], "symbol", "who", "side", "pct", unit="% of company")  # fmt: skip
    add("insider trade", filings.get("insider", []), lambda r: r["time"], "symbol", "company", "type", "", unit="")  # fmt: skip
    pledges = part("pledges")
    add("pledge", pledges.get("top", []), lambda r: r["quarter"], "symbol", "company", "", "of_promoter_pct", unit="% of promoter shares")  # fmt: skip
    shorts = part("shorts")
    add("short sold", shorts.get("short_sold", []), lambda _: shorts["as_of"], "symbol", "", "", "qty", unit="shares")  # fmt: skip
    add("lent", shorts.get("lent", []), lambda _: shorts["slbm_as_of"], "symbol", "", "", "qty", unit="shares")  # fmt: skip
    margin = part("mtf")
    add("bought on margin", margin.get("largest", []), lambda _: margin["as_of"], "symbol", "", "", "cr", unit="crore")  # fmt: skip
    ban = part("ban")
    out += [("f&o ban", ban["as_of"], s, None, None, None, "") for s in ban.get("symbols", [])]
    ipos = part("ipos")
    add("ipo open", ipos.get("open") or [], lambda r: f"closes {r['closes']}", "symbol", "company", "price", "subscribed", unit="times subscribed")  # fmt: skip
    add("ipo listed", ipos.get("listed") or [], lambda r: r["listed"], "symbol", "company", "price", "", unit="")  # fmt: skip
    return out


# --- one name's prices, wherever it trades ---------------------------------------------

BARS_A_DAY = 25
"""A session in quarter hours: a day of minutes is 375 lines."""


def elsewhere(symbol: str, days: int, rows: Callable[[str], Rows]) -> str:
    """Recent closes of a US share, a coin or a currency pair; "" when it is none of them.
    `rows` gives a table by its name (`figures._rows`, which keeps it a minute)."""
    plain = symbol.replace("/", "").replace("-", "").upper()
    coin = plain.removesuffix("USDT").removesuffix("USD")
    for table, names, what in (
        ("us_days", {symbol}, "US share, dollars"),
        ("fx_days", {plain}, "currency pair"),
        (
            "crypto_days",
            {plain, f"{coin}USD", f"1000{coin}USD"},
            "coin on Delta, dollars, UTC days, the last still running",
        ),
    ):
        found = [
            (str(r[-3]), float(r[-2]))
            for r in rows(table)
            if r[0] in names and isinstance(r[-2], int | float)
        ]
        if table == "crypto_days" and not found:  # a coin outside the universe
            found = [(day.isoformat(), close) for _, day, close in _coin_days(f"{coin}USD")]
        if found:
            last = found[-days:]
            return "\n".join(
                [
                    f"{symbol}: {what}. {len(last)} days, {last[0][0]} to {last[-1][0]}, close "
                    f"{last[0][1]:g} to {last[-1][1]:g} ({last[-1][1] / last[0][1] - 1:+.1%}).",
                    "date,close",
                    *(f"{day},{close:g}" for day, close in last),
                ]
            )
    return ""


def minutes(symbol: str, day: date) -> str:
    """One session of one NSE share or index, or MCX index, in quarter hours."""
    from eulerlab.assistant import more_tables
    from eulerlab.intraday import store

    minute = more_tables.index_minutes(symbol, day) or store.fetch(symbol, start=day, end=day)
    bars = store.resample(minute, 15)
    if not bars:
        return f"No minute prices are held for {symbol} on {day}."
    return "\n".join(
        [
            f"{symbol} on {day:%A} {day}, each quarter hour, from minute bars.",
            "time,open,high,low,close,volume",
            *(
                f"{b.ts:%H:%M},{b.open:g},{b.high:g},{b.low:g},{b.close:g},{b.volume:.0f}"
                for b in bars[:BARS_A_DAY]
            ),
        ]
    )
