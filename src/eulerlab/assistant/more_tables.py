"""The rest of the market data as tables for `figures` (ADR-288): news, results dates, notices,
every future and option of the last session, option chain snapshots, order depth, MCX indices,
yearly results, fair values and the index forecast.

Everything here is public market data or our own model's output; no account, book or order is
read. The FII/DII copies from Groww and StockeZee are left out: their terms bar copying (ADR-099),
and NSE's own figures are in `flows`.
"""

from __future__ import annotations

import contextlib
import gzip
import io
import json
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

from eulerlab.assistant.market_tables import Rows, _moves
from eulerlab.last_seen import IST

if TYPE_CHECKING:
    from eulerlab.intraday.tweezer import Candle

NEWS_DAYS = 14
ANNOUNCED_DAYS = 7
MCX_DAYS = 90
TEXT = 240


def _json_lines(path: Path) -> Iterable[dict[str, Any]]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except ValueError:  # a line being written now
                continue
            if isinstance(row, dict):
                yield row


def _ist(stamp: object) -> str:
    """A stored time as Indian time, 2026-12-24 17:40; as it stands when it is not one."""
    try:
        at = datetime.fromisoformat(str(stamp))
    except ValueError:
        return str(stamp or "")
    return f"{at.astimezone(IST) if at.tzinfo else at:%Y-%m-%d %H:%M}"


def _day(text: object) -> str:
    """NSE's 19-01-2027 or 19-Jan-2027 as 2027-01-19, which sorts."""
    for fmt in ("%d-%m-%Y", "%d-%b-%Y"):
        with contextlib.suppress(ValueError):
            return datetime.strptime(str(text), fmt).replace(tzinfo=IST).date().isoformat()
    return str(text or "")


def news() -> Rows:
    """The stored headlines, newest first, with the tone our scorer gave them."""
    from eulerlab.ingest import market_news

    since = f"{datetime.now(IST) - timedelta(days=NEWS_DAYS):%Y-%m-%d}"
    out: Rows = []
    for r in _json_lines(market_news.DERIVED):
        at, tone = _ist(r.get("event_time")), r.get("tone")
        if at < since:
            continue
        score = tone.get("score") if isinstance(tone, dict) else None
        out.append(
            (
                at, ", ".join(map(str, r.get("symbols") or [])), r.get("title"),
                str(r.get("description") or "")[:TEXT], r.get("publisher"),
                round(score, 2) if isinstance(score, int | float) else None,
            )
        )  # fmt: skip
    return sorted(out, key=lambda r: str(r[0]), reverse=True)


def announcements() -> Rows:
    """What companies told NSE in the last week."""
    from eulerlab.ingest import landing_reader
    from eulerlab.strategies.studies.news import parse_time

    # A file a day, 2026-12-25_2026-12-25.json, after older ones of a quarter.
    files = landing_reader.available("nse_announcements", "*.json")
    files = sorted(files, key=lambda p: Path(p).stem.partition("_")[2])[-ANNOUNCED_DAYS:]
    held = [(parse_time(r), r) for f in files for r in json.loads(landing_reader.read(f))]
    timed = sorted(((at, r) for at, r in held if at), key=lambda p: p[0], reverse=True)
    if not timed:
        return []
    since = timed[0][0] - timedelta(days=ANNOUNCED_DAYS)
    return [
        (
            f"{at:%Y-%m-%d %H:%M}", r.get("symbol"), r.get("sm_name"), r.get("desc"),
            str(r.get("attchmntText") or "")[:TEXT],
        )
        for at, r in timed
        if at >= since
    ]  # fmt: skip


def board_meetings() -> Rows:
    """Board meetings by their day; `for_results` is 1 when results are to be approved."""
    from eulerlab.ingest import board_meetings as held

    names = held.symbols_by_name()
    return sorted(
        (
            r.get("meeting"), r.get("symbol") or names.get(held._key(str(r.get("company"))), ""),
            r.get("company"), int(bool(r.get("results"))), str(r.get("purpose") or "")[:TEXT],
        )
        for r in held.held()
    )  # fmt: skip


def results_dates() -> Rows:
    """Only the meetings that approve results, each once. Asked "whose results are next", a model
    read `board_meetings` and named two companies meeting on other business (2026-12-27)."""
    return sorted({r[:3] for r in board_meetings() if r[3]}, key=lambda r: tuple(map(str, r)))


def notices() -> Rows:
    """SEBI's, RBI's and NSE's notices, newest first."""
    from eulerlab.metrics_library import regwatch

    rows: Rows = [
        (
            r.get("published") or None, str(r.get("feed")), r.get("title"),
            str(r.get("summary") or "")[:TEXT], r.get("link"),
        )
        for r in regwatch.seen().values()
    ]  # fmt: skip
    return sorted(rows, key=lambda r: str(r[0] or ""), reverse=True)


def fno_day() -> Rows:
    """Every future and option NSE lists, on the last session held: indices and shares."""
    from eulerlab.ingest import landing_reader
    from eulerlab.master.derivatives import ContractType
    from eulerlab.options.chain import quotes_from_fo_bhavcopy

    files = landing_reader.available("fo", f"{datetime.now(IST):%Y}/*/*_udiff.zip")
    files = files or landing_reader.available("fo", "*/*/*_udiff.zip")
    if not files:
        return []
    day = Path(files[-1]).name[:10]
    return [
        (
            q.underlying, day, q.expiry.isoformat(),
            "FUT" if q.contract_type is ContractType.FUTURE else str(q.right),
            float(q.strike) if q.strike is not None else None,
            q.price, q.volume, q.open_interest, q.open_interest_change, q.lot_size,
        )
        for q in quotes_from_fo_bhavcopy(landing_reader.read(files[-1]))
        if q.volume or q.open_interest
    ]  # fmt: skip


def _newest_chains(listed: Sequence[str]) -> list[str]:
    """The last snapshot of each index and expiry on the index's newest day."""
    newest: dict[tuple[str, str], str] = {}
    last: dict[str, str] = {}
    for path in sorted(listed):
        _, index, day, name = path.split("/")
        last[index] = max(day, last.get(index, ""))
        newest[index, name.partition("_")[2]] = path
    return [p for (index, _), p in newest.items() if p.split("/")[2] == last[index]]


def option_chain() -> Rows:
    """The four indices' option chains as last recorded, with bid, ask and implied volatility."""
    from eulerlab.ingest import landing_reader

    paths = _newest_chains(landing_reader.available("option_chain", "*/*/*.jsonl.gz"))
    if not paths:
        return []

    def rows(path: str) -> Rows:
        try:
            lines = gzip.decompress(landing_reader.read(path)).splitlines()
        except Exception:  # one unreadable expiry must not hide the others
            return []
        held = [json.loads(line) for line in lines if line.strip()]
        expiry = Path(path).name.split(".")[0].partition("_")[2]  # NSE leaves some legs without
        return [
            (
                r["underlying"], _ist(r["event_time"]), _day(r["expiry"] or expiry), r["strike"], r["right"],
                r["last_price"], r["bid"], r["ask"], r["implied_volatility"], r["open_interest"],
                r["change_in_open_interest"], r["volume"], r["underlying_price"],
            )
            for r in held
        ]  # fmt: skip

    with ThreadPoolExecutor(8) as pool:
        return [r for found in pool.map(rows, paths) for r in found]


DEPTH_PARTS = 5
"""Each part is a minute of the recorder; a quiet share may miss one."""


def order_depth() -> Rows:
    """The last recorded best prices and quantities of the Nifty 50 shares."""
    import pyarrow.parquet as pq

    from eulerlab.ingest import depth_recorder, landing_reader

    levels = range(1, depth_recorder.LEVELS + 1)
    columns = [
        "symbol", "event_time", "last_price", "bid1_price", "ask1_price",
        "buy_quantity", "sell_quantity",
        *(f"{side}{n}_qty" for side in ("bid", "ask") for n in levels),
    ]  # fmt: skip
    listed = landing_reader.available("kite_depth", "*/*.parquet", stale_ok=True)
    last: dict[str, tuple[Any, ...]] = {}
    for name in listed[-DEPTH_PARTS:]:
        table = pq.read_table(io.BytesIO(landing_reader.read(name)), columns=columns)
        for r in table.to_pylist():
            five = [sum(r[f"{side}{n}_qty"] or 0 for n in levels) for side in ("bid", "ask")]
            last[r["symbol"]] = (
                r["symbol"], _ist(r["event_time"]), r["last_price"], r["bid1_price"],
                r["ask1_price"], *five, r["buy_quantity"], r["sell_quantity"],
            )  # fmt: skip
    return [last[symbol] for symbol in sorted(last)]


# --- minute bars that are not shares ----------------------------------------------------

MINUTE_NAMES = {
    "NIFTY": "NIFTY50", "NIFTY 50": "NIFTY50", "BANKNIFTY": "NIFTYBANK", "BANK NIFTY": "NIFTYBANK",
    "NIFTY BANK": "NIFTYBANK", "INDIA VIX": "INDIAVIX", "VIX": "INDIAVIX",
}  # fmt: skip


def _bars(files: Iterable[str]) -> list[Candle]:
    import pyarrow.parquet as pq

    from eulerlab.ingest import landing_reader
    from eulerlab.intraday.tweezer import Candle

    out: dict[datetime, Candle] = {}
    for name in files:
        for r in pq.read_table(io.BytesIO(landing_reader.read(name))).to_pylist():
            if None in (r["ts"], r["open"], r["high"], r["low"], r["close"]):
                continue
            at = datetime.fromisoformat(r["ts"]).astimezone(IST)
            out[at] = Candle(at, r["open"], r["high"], r["low"], r["close"], r["volume"] or 0)
    return [out[at] for at in sorted(out)]


def index_minutes(symbol: str, day: date) -> list[Candle]:
    """One session of Nifty 50, Nifty Bank, India VIX or an MCX index, by minute."""
    from eulerlab.ingest import landing_reader
    from eulerlab.strategies.studies.research import _file_start

    folder = MINUTE_NAMES.get(symbol, symbol)
    if not folder.isalnum():
        return []
    # The saved file list first; a new day's file may be only in a fresh one.
    for tree, saved in (
        (t, s) for s in (True, False) for t in ("kite_index_minute", "mcx_indices")
    ):
        listed = landing_reader.available(tree, f"{folder}/*.parquet", stale_ok=saved)
        files = [f for f in listed if _file_start(f) <= day]
        # Two files can cover a day: a broker's own and one that filled a gap.
        if files and (found := [b for b in _bars(sorted(files)[-2:]) if b.ts.date() == day]):
            return found
    return []


def mcx_days() -> Rows:
    """MCX's commodity indices by day, from their minute bars."""
    from eulerlab.ingest import kite_mcx_indices, landing_reader
    from eulerlab.strategies.studies.research import _file_start

    closes: list[tuple[str, date, float]] = []
    names = {s.symbol: s.name for s in kite_mcx_indices.INDEX_SPECS if s.symbol}
    for symbol, name in names.items():
        files = landing_reader.available("mcx_indices", f"{symbol}/*.parquet")
        if not files:
            continue
        # Some files hold a month and some a day.
        since = max(map(_file_start, files)) - timedelta(days=MCX_DAYS)
        recent = [f for f in sorted(files) if _file_start(f) >= since]
        by_day = {b.ts.date(): b.close for b in _bars(recent)}
        days = sorted(by_day)
        closes += [(name, d, by_day[d]) for d in days if d >= days[-1] - timedelta(days=MCX_DAYS)]
    return [(name, day.isoformat(), close, move) for name, day, close, move in _moves(closes)]


# --- companies and the index --------------------------------------------------------------


def nifty50_members() -> Rows:
    from eulerlab.assistant import figures
    from eulerlab.ingest import depth_recorder, landing_reader

    files = landing_reader.available("nse_reports", "nifty50_list/*/*/*_raw.csv")
    if not files:
        return []
    payload = landing_reader.read(files[-1])
    stocks = {r[0]: r for r in figures._rows("stocks")}
    return [
        (s, *(stocks[s][1:3] if s in stocks else (None, None)))
        for s in depth_recorder.parse_constituents(payload)
    ]


YEARLY = ("sales", "op_profit", "net_profit", "eps", "payout", "borrowings", "reserves", "total_assets", "cfo", "roce")  # fmt: skip


def results_by_year() -> Rows:
    from eulerlab.fundamentals import annual

    return [
        (
            r.get("symbol"), str(r.get("fy_end"))[:4], r.get("fy_end"),
            *((r.get("values") or {}).get(key) for key in YEARLY),
        )
        for r in _json_lines(annual.OUT)
    ]  # fmt: skip


FAIR_ESTIMATES = ("industry_model", "similar", "history")


def fair_values() -> Rows:
    """Our model's fair value of the 600 largest companies, and of any other whose page was opened."""
    from eulerlab.fair_value import industry, market, valuation

    out: dict[str, tuple[Any, ...]] = {}
    built = market.load() or market.Market(as_of="")
    for symbol, row in built.values.items():
        named = industry.Industry(*built.industries.get(symbol, ("", "")))
        out[symbol] = (
            symbol, built.as_of, row.price, round(row.fair, 2), round(row.low, 2),
            round(row.high, 2), round(100 * (row.fair / row.price - 1), 1), row.confidence,
            named.name, industry.GROUP_WORDS[named.group],
            *(row.models.get(k) for k in FAIR_ESTIMATES),
        )  # fmt: skip
    stored: dict[str, str] = {}
    for path in valuation.SNAPSHOTS.glob("*/*.json"):
        try:
            held = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        symbol, upside = str(held.get("symbol")), held.get("upside")
        # A value from the model this one replaced is not our estimate any more.
        if held.get("model_version") != valuation.MODEL_VERSION or upside is None:
            continue
        if symbol in out and str(held.get("price_as_of")) < str(out[symbol][1]):
            continue
        if str(held.get("stored_at")) <= stored.get(symbol, ""):
            continue
        stored[symbol] = str(held.get("stored_at"))
        spread = held.get("model_range") or {}
        out[symbol] = (
            symbol, held.get("price_as_of"), held.get("current_price"),
            held.get("fair_value_per_share"), spread.get("low"), spread.get("high"),
            round(upside * 100, 1), held.get("confidence"), held.get("industry"),
            held.get("valuation_method"),
            *((held.get("models") or {}).get(k) for k in FAIR_ESTIMATES),
        )  # fmt: skip
    return [out[symbol] for symbol in sorted(out)]


def index_forecast() -> Rows:
    """The brief's forecast of the next Nifty session, each as it was made before the open."""
    from eulerlab.forecast import next_session

    return [
        (
            r.get("target"), r.get("last_day"), r.get("last_close"),
            round(100 * r["p_up"], 1), round(100 * r["base_up"], 1),
            r.get("band_low"), r.get("band_high"), r.get("expected_open"),
        )
        for r in next_session.logged()
        if "p_up" in r and "base_up" in r
    ]  # fmt: skip


def trade_for_trade() -> Rows:
    """Shares that must be delivered, no day trading, on the last session held."""
    from eulerlab.ingest import trade_for_trade as held

    days = held.load()
    return [(s, max(days).isoformat()) for s in sorted(days[max(days)])] if days else []


# --- the day a world price is from ---------------------------------------------------------

_OPENS = {
    "NIKKEI 225": ("Asia/Tokyo", 9, 0), "HANG SENG": ("Asia/Hong_Kong", 9, 30),
    "FTSE 100": ("Europe/London", 8, 0), "DAX": ("Europe/Berlin", 9, 0),
}  # fmt: skip
_NEW_YORK = ("America/New_York", 9, 30)
_SHUT = {(12, 25), (1, 1)}


def world_day(name: str, at: datetime) -> str:
    """The session a price swept at `at` is from: the sweep ran on a Saturday and its S&P 500
    move was said to be Saturday's (2026-12-27).

    # ASSUMPTION: A-259 - weekends, Christmas and New Year's Day are the only closed days known
    # here; on another country's own holiday this names that holiday and not the day before.
    """
    from zoneinfo import ZoneInfo

    zone, hour, minute = _OPENS.get(name, _NEW_YORK)
    here = at.astimezone(ZoneInfo(zone))
    day = here.date()
    if (here.hour, here.minute) < (hour, minute):
        day -= timedelta(days=1)
    shut = _SHUT - ({(12, 25)} if zone == "Asia/Tokyo" else set())
    while day.weekday() > 4 or (day.month, day.day) in shut:
        day -= timedelta(days=1)
    return day.isoformat()


def swept(text: object) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


Build = Callable[[], Rows]

TABLES: dict[str, tuple[tuple[str, ...], str, Build]] = {
    "news": (("published", "topic", "title", "summary", "publisher", "tone"), "headlines of 14 days; tone -1 to 1", news),
    "announcements": (("time", "symbol", "company", "subject", "text"), "told to NSE, a week", announcements),
    "board_meetings": (("day", "symbol", "company", "for_results", "purpose"), "see results_dates", board_meetings),
    "results_dates": (("day", "symbol", "company"), "whose results are due", results_dates),
    "notices": (("day", "source", "title", "summary", "link"), "source sebi, rbi_press, rbi_notifications or nse_circulars", notices),
    "fno_day": (("underlying", "day", "expiry", "kind", "strike", "close", "volume", "open_interest", "oi_change", "lot"), "every future and option of the last session: shares, BANKNIFTY; kind FUT, CE, PE; oi in shares", fno_day),
    "option_chain": (("underlying", "taken", "expiry", "strike", "kind", "last", "bid", "ask", "implied_volatility", "open_interest", "oi_change", "volume", "index_price"), "the last snapshot of NIFTY, BANKNIFTY, FINNIFTY, MIDCPNIFTY; kind CE, PE; open_interest in contracts", option_chain),
    "order_depth": (("symbol", "taken", "price", "best_bid", "best_ask", "bid_qty_5", "ask_qty_5", "all_buy_qty", "all_sell_qty"), "Nifty 50 shares, as last recorded", order_depth),
    "mcx_days": (("name", "day", "close", "change_pct"), "'MCX iCOMDEX Gold' and the other commodity indices", mcx_days),
    "nifty50_members": (("symbol", "company", "sector"), "the list now", nifty50_members),
    "results_by_year": (("symbol", "year", "year_end", *YEARLY), "Rs crore a financial year, cfo is cash from operations; year is a text", results_by_year),
    "fair_values": (("symbol", "price_day", "price", "fair_value", "low", "high", "upside_pct", "confidence", "industry", "method", "industry_model", "similar_companies", "own_history"), "the blend of three estimates; low and high are the lowest and highest of them; the 600 largest companies and any whose page was opened", fair_values),
    "index_forecast": (("for_day", "made_from", "last_close", "chance_up_pct", "usual_chance_up_pct", "band_low", "band_high", "expected_open"), "our model on the next Nifty session", index_forecast),
    "trade_for_trade": (("symbol", "day"), "shares that cannot be day traded", trade_for_trade),
}  # fmt: skip
