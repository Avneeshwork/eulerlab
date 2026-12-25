"""Sockets that stay connected, one class per venue.

`SocketFeed` owns the thread, the reconnecting and the list of wanted symbols. A
venue supplies its address, how to ask for a symbol, and how to read a message.

The Angel and Dhan byte layouts were read from the brokers' own Python packages
(`smartapi-python` 1.5.5, `dhanhq` 2.3.0; research 290). Delta's were read off its
live socket on 2026-12-24. Angel's package is not
used for the socket: it switches certificate checks off (`ssl.CERT_NONE`) on a
connection that carries the login.
"""

from __future__ import annotations

import json
import os
import struct
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode

from eulerlab.ingest import delta
from eulerlab.live import options
from eulerlab.live.ticks import IST, Levels, Tick, utc_now

BACKOFF_S = (1.0, 2.0, 5.0, 10.0, 30.0)
REFUSED_S = (30.0, 120.0, 600.0)
"""Waits after a refused login or a plan that is not active. Longer, because
repeated wrong logins can lock a broker account."""


class FeedError(RuntimeError):
    """A reason the operator can act on. Shown on the chart as written."""


def _ca_file() -> str | None:
    """The certificate list. A Mac's Python may have none of its own."""
    for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
        if os.environ.get(name):
            return os.environ[name]
    try:
        import certifi
    except ImportError:
        return None
    return certifi.where()


class SocketFeed:
    venue = ""
    ping_every = 10.0

    def __init__(self, publish: Callable[[Tick], None], changed: Callable[[], None]) -> None:
        self._publish = publish
        self._changed = changed
        self._lock = threading.RLock()
        self._wanted: set[str] = set()
        self._asked: set[str] = set()
        self._app: Any = None
        self._live = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._problems: dict[str, str] = {}
        self.state = "off"
        """off, connecting, live or down."""
        self.detail = ""

    # --- what a venue supplies --------------------------------------------------------

    def connect(self) -> tuple[str, dict[str, str]]:
        """(address, headers). Raises FeedError when the login is missing or refused."""
        raise NotImplementedError

    def request(self, keys: Sequence[str], *, on: bool) -> list[str]:
        """The messages that start or stop these symbols."""
        raise NotImplementedError

    def read(self, message: str | bytes) -> list[Tick]:
        raise NotImplementedError

    # --- wanted symbols -----------------------------------------------------------------

    def want(self, keys: set[str]) -> None:
        """Watch exactly these. Starts the thread on the first, stops it on none."""
        with self._lock:
            self._wanted = set(keys)
            self._problems = {k: v for k, v in self._problems.items() if k in keys}
            if keys and (self._thread is None or not self._thread.is_alive()):
                self._stop = threading.Event()
                self._thread = threading.Thread(
                    target=self._run, args=(self._stop,), name=f"live-{self.venue}", daemon=True
                )
                self._thread.start()
        if keys:
            self._sync()
        else:
            self.stop()

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            app, self._thread = self._app, None
        if app is not None:
            app.close()
        self._set("off")

    def problem(self, key: str) -> str:
        return self._problems.get(key, "")

    def _refuse(self, key: str, why: str) -> None:
        self._problems[key] = why
        self._changed()

    def _sync(self) -> None:
        """Bring the socket's subscriptions in line with what is wanted."""
        with self._lock:
            if not self._live or self._app is None:
                return
            add, drop = self._wanted - self._asked, self._asked - self._wanted
            app = self._app
            self._asked = set(self._wanted)
            messages = [
                *(self.request(sorted(drop), on=False) if drop else []),
                *(self.request(sorted(add), on=True) if add else []),
            ]
            for message in messages:
                app.send(message)

    def _set(self, state: str, detail: str = "") -> None:
        if (state, detail) != (self.state, self.detail):
            self.state, self.detail = state, detail
            self._changed()

    # --- the thread -----------------------------------------------------------------------

    def _run(self, stop: threading.Event) -> None:
        failures = 0
        while not stop.is_set():
            started = time.monotonic()
            waits: tuple[float, ...] = BACKOFF_S
            self._set("connecting", self.detail)
            try:
                why = self._session(stop) or "the connection closed"
            except FeedError as exc:
                why, waits = str(exc), REFUSED_S
            except Exception as exc:  # a login library can raise anything; the chart says what
                why = f"{type(exc).__name__}: {str(exc)[:160]}"
            if stop.is_set():
                return
            failures = 0 if time.monotonic() - started > 60 else failures + 1
            self._set("down", why)
            stop.wait(waits[min(failures, len(waits) - 1)])

    def _session(self, stop: threading.Event) -> str:
        """One connection, from opening to closing. Returns why it ended."""
        url, headers = self.connect()

        import websocket

        ended: list[str] = []
        refused: list[FeedError] = []

        def opened(app: Any) -> None:
            with self._lock:
                self._live, self._asked = True, set()
            self._set("live")
            try:
                self._sync()
            except Exception as exc:
                ended.append(f"{type(exc).__name__}: {str(exc)[:160]}")
                app.close()

        def message(app: Any, data: str | bytes) -> None:
            try:
                ticks = self.read(data)
            except FeedError as exc:
                refused.append(exc)
                app.close()
                return
            for tick in ticks:
                self._publish(tick)

        def error(_app: Any, exc: Exception) -> None:
            ended.append(f"{type(exc).__name__}: {str(exc)[:160]}")

        app = websocket.WebSocketApp(
            url, header=headers, on_open=opened, on_message=message, on_error=error
        )
        with self._lock:
            if stop.is_set():
                return ""
            self._app = app
        try:
            app.run_forever(
                sslopt={"ca_certs": ca} if (ca := _ca_file()) else None,
                ping_interval=self.ping_every,
                ping_timeout=self.ping_every * 0.8,
            )
        finally:
            with self._lock:
                if self._app is app:  # not a newer connection's
                    self._live, self._app = False, None
        if refused:
            raise refused[0]
        return ended[0] if ended else ""


# --- Angel One: NSE stocks and indices ------------------------------------------------------

ANGEL_SOCKET = "wss://smartapisocket.angelone.in/smart-stream"
ANGEL_SNAP = 3
ANGEL_EXCHANGES = {"NSE": 1, "BSE": 3}
_HEAD = struct.Struct("<BB25sqqq")
_QUOTE = struct.Struct("<qqqddqqqq")
_LEVEL = struct.Struct("<Hqqh")
_PAISE = 100.0


def read_angel(data: bytes, keys: Mapping[str, str], received: datetime) -> Tick | None:
    """One SnapQuote packet. Prices arrive as whole paise, times as milliseconds."""
    if len(data) < _HEAD.size:
        return None
    mode, _exchange, raw_token, _sequence, stamp, last = _HEAD.unpack_from(data)
    key = keys.get(raw_token.split(b"\0", 1)[0].decode("ascii", "replace"))
    if key is None or last <= 0:
        return None
    base: dict[str, Any] = {
        "key": key,
        "price": last / _PAISE,
        "event_time": datetime.fromtimestamp(stamp / 1000, UTC),
        "knowledge_time": received,
    }
    if mode != ANGEL_SNAP or len(data) < 347:
        return Tick(**base)
    quantity, _average, volume, _buying, _selling, *day = _QUOTE.unpack_from(data, 51)
    opened, high, low, close = (price / _PAISE or None for price in day)
    (interest,) = struct.unpack_from("<q", data, 131)
    bids: list[tuple[float, float]] = []
    asks: list[tuple[float, float]] = []
    for at in range(147, 347, _LEVEL.size):
        side, size, price, _orders = _LEVEL.unpack_from(data, at)
        if price > 0:
            (bids if side == 1 else asks).append((price / _PAISE, float(size)))
    return Tick(
        **base,
        quantity=float(quantity),
        day_volume=float(volume),
        day_open=opened,
        day_high=high,
        day_low=low,
        previous_close=close,
        open_interest=float(interest) or None,
        bids=tuple(bids),
        asks=tuple(asks),
    )


class AngelSession:
    """One Angel login for the socket and the candles, renewed each IST day."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: Any = None
        self._day: date | None = None

    def signed_in(self) -> bool:
        """Whether today's login is held. Never logs in."""
        return self._client is not None and self._day == utc_now().astimezone(IST).date()

    def client(self, *, fresh: bool = False) -> Any:
        from eulerlab.broker import angel_check

        today = utc_now().astimezone(IST).date()
        with self._lock:
            if fresh or self._client is None or self._day != today:
                try:
                    self._client, _ = angel_check.login()
                except angel_check.AngelError as exc:
                    raise FeedError(str(exc)) from exc
                self._day = today
            return self._client

    def lines(self, symbols: Sequence[str]) -> dict[str, tuple[str, str]]:
        """symbol -> (exchange, token), leaving out what Angel does not list."""
        from eulerlab.broker import angel_check
        from eulerlab.ingest import angel_minute

        indices = [s for s in symbols if s in angel_minute.INDEX_LINES]
        found = angel_minute.index_lines() if indices else {}
        out = {s: found[s] for s in indices if s in found}
        stocks = [s for s in symbols if s not in angel_minute.INDEX_LINES]
        if stocks:
            tokens = angel_check.tokens_for(self.client(), stocks)
            out.update({s: ("NSE", t) for s, t in tokens.items()})
        return out


class AngelFeed(SocketFeed):
    venue = "NSE"

    def __init__(
        self,
        publish: Callable[[Tick], None],
        changed: Callable[[], None],
        session: AngelSession,
    ) -> None:
        super().__init__(publish, changed)
        self.session = session
        self._lines: dict[str, tuple[str, str]] = {}
        self._keys: dict[str, str] = {}
        self._refused = False

    def connect(self) -> tuple[str, dict[str, str]]:
        # After a failed session the login may be the reason: make a new one.
        client = self.session.client(fresh=self._refused)
        self._refused = True
        jwt = str(client.access_token or "")
        headers = {
            "Authorization": jwt if jwt.startswith("Bearer ") else f"Bearer {jwt}",
            "x-api-key": str(client.api_key),
            "x-client-code": str(client.userId),
            "x-feed-token": str(client.feed_token),
        }
        return ANGEL_SOCKET, headers

    def request(self, keys: Sequence[str], *, on: bool) -> list[str]:
        if on:
            names = {k: k.partition(":")[2] for k in keys}
            lines = self.session.lines(list(names.values()))
            for key, name in names.items():
                if name in lines:
                    self._lines[key] = lines[name]
                    self._keys[lines[name][1]] = key
                else:
                    self._refuse(key, f"Angel One does not list {name}")
        groups: dict[int, list[str]] = {}
        for key in keys:
            if key in self._lines:
                exchange, token = self._lines[key]
                groups.setdefault(ANGEL_EXCHANGES[exchange], []).append(token)
        if not groups:
            return []
        wanted = [{"exchangeType": e, "tokens": t} for e, t in sorted(groups.items())]
        params = {"mode": ANGEL_SNAP, "tokenList": wanted}
        return [json.dumps({"correlationID": "eulerlab", "action": int(on), "params": params})]

    def read(self, message: str | bytes) -> list[Tick]:
        if isinstance(message, str):
            return []  # "pong", or an error reply in words
        self._refused = False
        tick = read_angel(message, self._keys, utc_now())
        return [tick] if tick else []


# --- Delta Exchange India: crypto --------------------------------------------------------------

DELTA_SOCKET = "wss://public-socket.india.delta.exchange"


def _behind(price: float | str | None, size: float | str | None, deep: Levels, way: int) -> Levels:
    """The best level, then the known ones that are worse than it."""
    if not price or size is None:
        return ()
    best = float(price)
    return ((best, float(size)), *(level for level in deep if way * (level[0] - best) > 0))


class DeltaFeed(SocketFeed):
    """Trades, the best bid and ask, and the fifteen levels behind them. The best
    changes about ten times a second even when a coin does not trade for minutes, so
    it also shows the line is alive. The rest comes about twice a second."""

    venue = "DELTA"

    def __init__(self, publish: Callable[[Tick], None], changed: Callable[[], None]) -> None:
        super().__init__(publish, changed)
        self._last: dict[str, Tick] = {}

    def connect(self) -> tuple[str, dict[str, str]]:
        return DELTA_SOCKET, {}

    def request(self, keys: Sequence[str], *, on: bool) -> list[str]:
        known = []
        for key in keys:
            symbol = key.partition(":")[2]
            if on:
                # The socket accepts any name in silence, so REST says whether it exists.
                trade = delta.last_trade(symbol)
                if trade is None:
                    self._refuse(key, f"Delta Exchange does not list {symbol}")
                    continue
                at = datetime.fromtimestamp(trade[1], UTC)
                self._last[key] = Tick(key, trade[0], at, utc_now())
                self._publish(self._last[key])
            known.append(symbol)
        if not known:
            return []
        channels = [{"name": name, "symbols": known} for name in ("trades", "ob_l1", "ob_l2")]
        channels.append({"name": "mark_price", "symbols": [f"MARK:{name}" for name in known]})
        kind = "subscribe" if on else "unsubscribe"
        return [json.dumps({"type": kind, "payload": {"channels": channels}})]

    def read(self, message: str | bytes) -> list[Tick]:
        row = json.loads(message)
        kind = row.get("type")
        if kind == "subscriptions":
            refused = [c["error"] for c in row["channels"] if c.get("error")]
            if refused:
                raise FeedError(f"Delta Exchange: {refused[0]}")
        last = self._last.get(f"DELTA:{str(row.get('sy')).removeprefix('MARK:')}")
        if last is None:
            return []
        if kind == "trades":
            tick = replace(
                last,
                price=float(row["p"]),
                quantity=float(row["s"]),
                event_time=datetime.fromtimestamp(row["t"] / 1e6, UTC),
                knowledge_time=utc_now(),
            )
        elif kind == "mark_price":
            # Goes out with the next quote: a mark does not make an old quote fresh.
            self._last[last.key] = replace(last, mark=float(row["p"]))
            return []
        elif kind == "ob_l1":
            # The price and its time stay the last trade's: a quote is not a trade.
            tick = replace(
                last,
                quantity=0.0,
                knowledge_time=utc_now(),
                bids=_behind(row.get("bp"), row.get("bs"), last.bids, -1),
                asks=_behind(row.get("ap"), row.get("as"), last.asks, 1),
            )
        elif kind == "ob_l2":
            # Goes out with the next quote, which is a tenth of a second away. The best
            # stays the faster channel's.
            books = [tuple((float(p), float(s)) for p, s in row.get(side) or ()) for side in "ba"]
            sides = (last.bids, books[0], -1), (last.asks, books[1], 1)
            bids, asks = (
                _behind(*best[0], deep, way) if best else deep for best, deep, way in sides
            )
            self._last[last.key] = replace(last, bids=bids, asks=asks)
            return []
        else:
            return []
        self._last[last.key] = tick
        return [tick]


# --- Dhan: index and stock options ---------------------------------------------------------------

DHAN_SOCKET = "wss://api-feed.dhan.co"
DHAN_FULL, DHAN_STOP_FULL = 21, 22
DHAN_BATCH = 100
DHAN_CLOSED = {
    805: "Dhan: too many live connections on this account",
    806: "Dhan: the Data API plan is not active (Rs 499 a month plus tax)",
    807: "Dhan: the access token has expired; paste a new Dhan_token into .env",
    808: "Dhan: the client id was refused",
    809: "Dhan: the login was refused",
}
_DHAN_FULL = struct.Struct("<BHBIfHIfIIIIIIffff")
_DHAN_LEVEL = struct.Struct("<IIHHff")


def dhan_time(stamp: int, received: datetime) -> datetime:
    # ASSUMPTION: A-222 — Dhan's trade time counts seconds from 1970 in IST, not UTC:
    # its own package prints it "as UTC" to show Indian time. A stamp more than an
    # hour ahead of now can only be that, so it is moved back; any other is left.
    at = datetime.fromtimestamp(stamp, UTC)
    if at - received > timedelta(hours=1):
        return at - timedelta(hours=5, minutes=30)
    return at


def read_dhan(data: bytes, keys: Mapping[int, str], received: datetime) -> Tick | None:
    """One Full packet: price, day figures, open interest and five levels each side."""
    if data[:1] == b"\x32":
        code = struct.unpack_from("<H", data, 8)[0] if len(data) >= 10 else 0
        raise FeedError(DHAN_CLOSED.get(code, f"Dhan closed the connection ({code})"))
    if data[:1] != b"\x08" or len(data) < 162:
        return None
    row = _DHAN_FULL.unpack_from(data)
    key = keys.get(row[3])
    if key is None or row[4] <= 0:
        return None
    levels = [_DHAN_LEVEL.unpack_from(data, 62 + i * _DHAN_LEVEL.size) for i in range(5)]
    bids: Levels = tuple((round(x[4], 2), float(x[0])) for x in levels if x[4] > 0)
    asks: Levels = tuple((round(x[5], 2), float(x[1])) for x in levels if x[5] > 0)
    opened, close, high, low = (round(x, 2) or None for x in row[14:18])
    return Tick(
        key=key,
        price=round(row[4], 2),
        event_time=dhan_time(row[6], received),
        knowledge_time=received,
        quantity=float(row[5]),
        day_volume=float(row[8]),
        day_open=opened,
        day_high=high,
        day_low=low,
        previous_close=close,
        open_interest=float(row[11]),
        bids=bids,
        asks=asks,
    )


class DhanFeed(SocketFeed):
    venue = "OPT"

    def __init__(self, publish: Callable[[Tick], None], changed: Callable[[], None]) -> None:
        super().__init__(publish, changed)
        self._keys: dict[int, str] = {}

    def connect(self) -> tuple[str, dict[str, str]]:
        try:
            token = options.token()
        except options.DhanError as exc:
            raise FeedError(str(exc)) from exc
        login = {"version": 2, "token": token, "clientId": options.client_id(token), "authType": 2}
        return f"{DHAN_SOCKET}?{urlencode(login)}", {}

    def request(self, keys: Sequence[str], *, on: bool) -> list[str]:
        rows = []
        for key in keys:
            contract = options.contract(key)
            if contract is None:
                if on:
                    self._refuse(key, "Dhan does not list this contract")
                continue
            self._keys[contract.security_id] = key
            rows.append(
                {"ExchangeSegment": contract.segment, "SecurityId": str(contract.security_id)}
            )
        code = DHAN_FULL if on else DHAN_STOP_FULL
        return [
            json.dumps(
                {
                    "RequestCode": code,
                    "InstrumentCount": len(rows[i : i + DHAN_BATCH]),
                    "InstrumentList": rows[i : i + DHAN_BATCH],
                }
            )
            for i in range(0, len(rows), DHAN_BATCH)
        ]

    def read(self, message: str | bytes) -> list[Tick]:
        if isinstance(message, str):
            return []
        tick = read_dhan(message, self._keys, utc_now())
        return [tick] if tick else []
