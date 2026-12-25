"""The venue's own recent candles: what a chart shows before the first live price.

Also how a finished candle is corrected. A live feed is a series of samples, so a
candle built from it can miss a brief high or low; the chart asks here again
just after each candle closes and takes the venue's figures. What was already given is
kept (`shelf`), so a chart opens at once and only the newest day is asked for again.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.request
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

from eulerlab.ingest import delta
from eulerlab.intraday import store
from eulerlab.intraday.tweezer import Candle
from eulerlab.live import options, shelf
from eulerlab.live.feeds import AngelSession, FeedError
from eulerlab.live.ticks import IST, display_key, utc_now

DAY = 1440
MINUTES = (1, 5, 15, 30, 60, 240, DAY)
DAYS = {1: 5, 5: 30, 15: 60, 30: 120, 60: 250, 240: 400, DAY: 1900}
"""Calendar days shown per candle size, within each venue's limit for one request."""

ANGEL = {
    1: "ONE_MINUTE",
    5: "FIVE_MINUTE",
    15: "FIFTEEN_MINUTE",
    30: "THIRTY_MINUTE",
    60: "ONE_HOUR",
    240: "ONE_HOUR",
    DAY: "ONE_DAY",
}
DELTA = {1: "1m", 5: "5m", 15: "15m", 30: "30m", 60: "1h", 240: "4h", DAY: "1d"}
DELTA_PAGE = 2000
"""Candles Delta returns in one reply at most (its API page, research 290)."""
ANGEL_GAP_S = 1.0
"""Seconds between candle requests to Angel One. Three charts asking together had one
refused 7 times in 8 (operator's Mac, 2026-12-25); 1 s holds (`angel_minute`)."""
ANGEL_TRIES = 3
_angel_turn = threading.Lock()
_angel_last = [0.0]
DHAN_DAYS = 89
"""Dhan serves 90 days of minute candles a request."""
DHAN_CANDLES = "https://api.dhan.co/v2/charts/intraday"
DHAN = {1: 1, 5: 5, 15: 15, 30: 15, 60: 60, 240: 60}


def _wire(candles: Iterable[Candle], minutes: int) -> list[dict[str, Any]]:
    """`time` is a date for daily candles, else the display key (`ticks.display_key`)."""
    return [
        {
            "time": c.ts.date().isoformat() if minutes == DAY else display_key(c.ts),
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
        }
        for c in candles
    ]


def _angel_waits() -> None:
    """One request at a time, `ANGEL_GAP_S` apart."""
    with _angel_turn:
        time.sleep(max(0.0, _angel_last[0] + ANGEL_GAP_S - time.monotonic()))
        _angel_last[0] = time.monotonic()


def _angel(symbol: str, minutes: int, start: datetime, session: AngelSession) -> list[Candle]:
    from eulerlab.broker.smartapi import SmartAPIBroker
    from eulerlab.oms.broker import BrokerUnreachable

    line = session.lines([symbol]).get(symbol)
    if line is None:
        msg = f"Angel One does not list {symbol}"
        raise FeedError(msg)
    broker = SmartAPIBroker(session.client(), symbol_tokens={})
    for attempt in range(1, ANGEL_TRIES + 1):
        _angel_waits()
        try:
            rows = broker.candles(
                symbol_token=line[1],
                exchange=line[0],
                start=start,
                end=utc_now(),
                interval=ANGEL[minutes],
            )
            break
        except BrokerUnreachable as exc:
            # The words of its "exceeding access rate" page; anything else is final.
            if attempt == ANGEL_TRIES or "access" not in str(exc).lower():
                raise
    out = [Candle(datetime.fromisoformat(str(r[0])), *(float(x) for x in r[1:6])) for r in rows]
    return store.resample(out, 240) if minutes == 240 else out


def _delta(symbol: str, minutes: int, start: datetime) -> list[Candle]:
    begin, end = int(start.timestamp()), int(utc_now().timestamp())
    page = DELTA_PAGE * minutes * 60

    def one(at: int) -> list[Candle]:
        rows, error = delta.candles(
            symbol, resolution=DELTA[minutes], start=at, end=min(at + page - 1, end)
        )
        if error:
            raise FeedError(f"Delta Exchange: {error}")
        return [
            Candle(
                datetime.fromtimestamp(r["time"], UTC),
                r["open"],
                r["high"],
                r["low"],
                r["close"],
                volume=r["volume"],
            )
            for r in rows
        ]

    # Side by side: five pages one after another were 1.5 s of a 1.7 s open.
    with ThreadPoolExecutor(max_workers=5) as pool:
        return [c for some in pool.map(one, range(begin, end, page)) for c in some]


def _dhan(key: str, minutes: int, start: datetime) -> list[Candle]:
    if minutes == DAY:
        raise FeedError("options are charted up to 4 hours a candle")
    try:
        token, contract = options.token(), options.contract(key)
    except options.DhanError as exc:
        raise FeedError(str(exc)) from exc
    if contract is None:
        raise FeedError("Dhan does not list this contract")
    now = utc_now()
    start = max(start, now - timedelta(days=DHAN_DAYS))
    body = {
        "securityId": str(contract.security_id),
        "exchangeSegment": contract.segment,
        "instrument": contract.kind,
        "interval": str(DHAN[minutes]),
        "oi": False,
        "fromDate": start.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
        "toDate": now.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
    }
    request = urllib.request.Request(
        DHAN_CANDLES,
        data=json.dumps(body).encode(),
        headers={"access-token": token, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        reply = json.loads(response.read())
    out = [
        Candle(datetime.fromtimestamp(t, IST), o, h, low, c, volume=float(v))
        for t, o, h, low, c, v in zip(
            *(reply[n] for n in ("timestamp", "open", "high", "low", "close", "volume")),
            strict=True,
        )
    ]
    return store.resample(out, minutes) if minutes != DHAN[minutes] else out


def recent(
    key: str,
    minutes: int,
    session: AngelSession,
    *,
    since: datetime | None = None,
    held: bool = False,
) -> list[dict[str, Any]]:
    """Candles for `key`, oldest first, up to now. `since` asks for less; `held` gives
    what is kept from last time without asking the venue."""
    if minutes not in MINUTES:
        raise FeedError(f"minutes must be one of {MINUTES}")
    oldest = utc_now() - timedelta(days=DAYS[minutes])
    start = oldest if since is None else max(oldest, since)
    if held:
        return _wire(shelf.held(key, minutes, start), minutes)
    venue, _, symbol = key.partition(":")

    def fetch(at: datetime) -> list[Candle]:
        if venue == "NSE":
            return _angel(symbol, minutes, at, session)
        if venue == "DELTA":
            return _delta(symbol, minutes, at)
        if venue == "OPT":
            return _dhan(key, minutes, at)
        raise FeedError(f"no live feed for {key}")

    return _wire(shelf.candles(key, minutes, start, fetch, oldest=oldest), minutes)
