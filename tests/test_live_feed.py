"""Live prices (ADR-241): reading each venue's messages, and handing them to open pages."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import socket
import struct
import threading
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab import accounts
from eulerlab.api import live_feed_routes
from eulerlab.ingest import angel_minute
from eulerlab.intraday.tweezer import Candle
from eulerlab.live import history, options, shelf
from eulerlab.live.feeds import (
    AngelFeed,
    DeltaFeed,
    DhanFeed,
    FeedError,
    SocketFeed,
    dhan_time,
    read_angel,
    read_dhan,
)
from eulerlab.live.hub import Hub
from eulerlab.live.ticks import IST, Tick, display_key, market_open
from eulerlab.oms.broker import BrokerUnreachable

NOW = datetime(2026, 12, 24, 5, 0, tzinfo=UTC)  # 10:30 IST, a Thursday
OPTION = "OPT:NIFTY:2026-12-29:26000:CE"


# --- messages ------------------------------------------------------------------------------


def _angel_packet() -> bytes:
    """A SnapQuote packet laid out by byte offset, as Angel's own package reads it."""
    data = bytearray(379)
    data[0], data[1] = 3, 1
    data[2:6] = b"2885"
    ms = int(NOW.timestamp() * 1000)
    struct.pack_into("<qqq", data, 27, 7, ms, 130_055)
    struct.pack_into("<qqq", data, 51, 12, 129_900, 4_000_000)
    struct.pack_into("<qqqq", data, 91, 129_000, 131_000, 128_500, 128_800)
    for i in range(10):
        side = 1 if i < 5 else 0
        price = 130_050 - i * 5 if side else 130_060 + (i - 5) * 5
        struct.pack_into("<Hqqh", data, 147 + i * 20, side, 100 + i, price, 3)
    return bytes(data)


def test_an_angel_packet_is_read_in_rupees_with_both_sides_of_the_book() -> None:
    tick = read_angel(_angel_packet(), {"2885": "NSE:RELIANCE"}, NOW)
    assert tick is not None
    assert (tick.key, tick.price, tick.event_time) == ("NSE:RELIANCE", 1300.55, NOW)
    assert (tick.quantity, tick.day_volume) == (12.0, 4_000_000.0)
    day = (tick.day_open, tick.day_high, tick.day_low, tick.previous_close)
    assert day == (1290.0, 1310.0, 1285.0, 1288.0)
    assert (tick.bids[0], tick.asks[0]) == ((1300.5, 100.0), (1300.6, 105.0))
    assert len(tick.bids) == len(tick.asks) == 5


def test_an_angel_packet_for_another_symbol_or_cut_short_gives_no_price() -> None:
    assert read_angel(_angel_packet(), {}, NOW) is None
    assert read_angel(b"\x03\x01", {"2885": "NSE:RELIANCE"}, NOW) is None


def _dhan_packet(stamp: int) -> bytes:
    data = bytearray(162)
    struct.pack_into("<BHBI", data, 0, 8, 162, 2, 41_234)
    struct.pack_into("<fHIf", data, 8, 151.35, 75, stamp, 150.2)
    struct.pack_into("<IIIIII", data, 22, 900_000, 1, 2, 5_000_000, 0, 0)
    struct.pack_into("<ffff", data, 46, 140.0, 138.5, 160.0, 135.0)
    for i in range(5):
        struct.pack_into("<IIHHff", data, 62 + i * 20, 750, 825, 3, 4, 151.3 - i, 151.4 + i)
    return bytes(data)


def test_a_dhan_packet_is_read_with_open_interest_and_the_book() -> None:
    tick = read_dhan(_dhan_packet(int(NOW.timestamp())), {41_234: OPTION}, NOW)
    assert tick is not None
    assert (tick.price, tick.day_volume, tick.open_interest) == (151.35, 900_000.0, 5_000_000.0)
    day = (tick.day_open, tick.previous_close, tick.day_high, tick.day_low)
    assert day == (140.0, 138.5, 160.0, 135.0)
    assert (tick.bids[0], tick.asks[0]) == ((151.3, 750.0), (151.4, 825.0))


def test_dhans_indian_clock_is_moved_back_to_utc() -> None:
    utc = int(NOW.timestamp())
    assert dhan_time(utc + 19_800, NOW) == NOW
    assert dhan_time(utc, NOW) == NOW


def test_dhan_says_in_words_why_it_hung_up() -> None:
    with pytest.raises(FeedError, match="Data API plan is not active"):
        read_dhan(b"\x32" + bytes(7) + struct.pack("<H", 806), {}, NOW)


def test_a_delta_quote_shows_the_line_is_alive_without_faking_a_trade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Messages copied from the live socket on 2026-12-24."""
    trades = {"BNBUSD": (463.62, NOW.timestamp() - 90)}
    monkeypatch.setattr("eulerlab.live.feeds.delta.last_trade", trades.get)
    got: list[Tick] = []
    feed = DeltaFeed(got.append, _still)
    sent = json.loads(feed.request(["DELTA:BNBUSD", "DELTA:NOPE"], on=True)[0])
    assert sent["payload"]["channels"] == [
        {"name": "trades", "symbols": ["BNBUSD"]},
        {"name": "ob_l1", "symbols": ["BNBUSD"]},
        {"name": "ob_l2", "symbols": ["BNBUSD"]},
        {"name": "mark_price", "symbols": ["MARK:BNBUSD"]},
    ]
    assert feed.problem("DELTA:NOPE") == "Delta Exchange does not list NOPE"
    assert [t.price for t in got] == [463.62]

    book = (
        '{"ap":"463.530","as":"419","bp":"463.500","bs":"85","lts":1798122377137077,'
        '"sy":"BNBUSD","ts":1798122377169214,"type":"ob_l1"}'
    )
    # Copied on 2026-12-25, with this coin's name and a price near its own.
    mark = '{"p":"463.51481342","sy":"MARK:BNBUSD","ts":1798190669681911,"type":"mark_price"}'
    assert feed.read(mark) == []  # an old quote stays old
    [quote] = feed.read(book)
    assert quote.mark == 463.51481342
    assert (quote.price, quote.quantity, quote.event_time) == (463.62, 0.0, got[0].event_time)
    assert (quote.bids, quote.asks) == (((463.5, 85.0),), ((463.53, 419.0),))
    # As read on 2026-12-25: prices and sizes in text, best first, fifteen a side.
    deep = (
        '{"a":[["463.530","400"],["463.540","9"],["463.560","20"]],'
        '"b":[["463.500","80"],["463.480","7"]],"sy":"BNBUSD","type":"ob_l2"}'
    )
    assert feed.read(deep) == []
    [quote] = feed.read(book)
    assert quote.bids == ((463.5, 85.0), (463.48, 7.0))  # the best is the faster channel's
    assert quote.asks == ((463.53, 419.0), (463.54, 9.0), (463.56, 20.0))
    [moved] = feed.read(book.replace("463.530", "463.540"))
    assert moved.asks == ((463.54, 419.0), (463.56, 20.0))  # a level that is gone is not shown
    [quote] = feed.read(book)
    trade = (
        '{"p":"463.53","r":"t","s":3.0,"sy":"BNBUSD","t":1798122382679321,'
        '"ts":1798122383002268,"type":"trades"}'
    )
    [tick] = feed.read(trade)
    assert (tick.price, tick.quantity, tick.bids) == (463.53, 3.0, quote.bids)
    assert tick.event_time.isoformat() == "2026-12-24T14:26:22.679321+00:00"
    assert feed.read('{"type":"subscriptions","channels":[{"name":"trades"}]}') == []
    with pytest.raises(FeedError, match="invalid channel"):
        feed.read('{"type":"subscriptions","channels":[{"error":"invalid channel"}]}')


def _quiet(_tick: Tick) -> None: ...
def _still() -> None: ...


def test_subscriptions_name_the_symbol_as_each_venue_does(monkeypatch: pytest.MonkeyPatch) -> None:
    class Session:
        def lines(self, symbols: Sequence[str]) -> dict[str, tuple[str, str]]:
            known = {"RELIANCE": ("NSE", "2885"), "SENSEX": ("BSE", "99919000")}
            return {s: known[s] for s in symbols if s in known}

    angel = AngelFeed(_quiet, _still, Session())  # type: ignore[arg-type]
    asked = json.loads(angel.request(["NSE:RELIANCE", "NSE:SENSEX", "NSE:NOPE"], on=True)[0])
    assert asked["action"] == 1
    assert asked["params"]["tokenList"] == [
        {"exchangeType": 1, "tokens": ["2885"]},
        {"exchangeType": 3, "tokens": ["99919000"]},
    ]
    assert angel.problem("NSE:NOPE") == "Angel One does not list NOPE"

    held = {OPTION: options.Contract(41_234, "NSE_FNO", "OPTIDX", 75)}
    monkeypatch.setattr(options, "contracts", lambda: held)
    dhan = DhanFeed(_quiet, _still)
    sent = json.loads(dhan.request([OPTION, "OPT:NIFTY:2026-12-29:1:CE"], on=True)[0])
    assert (sent["RequestCode"], sent["InstrumentCount"]) == (21, 1)
    assert sent["InstrumentList"] == [{"ExchangeSegment": "NSE_FNO", "SecurityId": "41234"}]
    assert dhan.problem("OPT:NIFTY:2026-12-29:1:CE") == "Dhan does not list this contract"


# --- the connection ----------------------------------------------------------------------------


def _wait(check: Callable[[], bool], seconds: float = 5.0) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "nothing happened in time"
        time.sleep(0.01)


def test_a_refused_login_is_shown_and_not_hammered(monkeypatch: pytest.MonkeyPatch) -> None:
    tries = []

    class Refused(SocketFeed):
        venue = "X"

        def connect(self) -> tuple[str, dict[str, str]]:
            tries.append(1)
            raise FeedError("wrong PIN")

    monkeypatch.setattr("eulerlab.live.feeds.BACKOFF_S", (0.0,))
    feed = Refused(_quiet, _still)
    feed.want({"X:A"})
    _wait(lambda: feed.state == "down")
    time.sleep(0.1)
    assert (feed.detail, len(tries)) == ("wrong PIN", 1)
    feed.want(set())
    assert feed.state == "off"


def _hang_up_then_quote(listener: socket.socket, heard: list[bytes]) -> None:
    """The smallest WebSocket server: closes the first connection once it has been
    asked for something, and sends one price down the second."""
    for price in (None, b"98000"):
        line, _ = listener.accept()
        asked = line.makefile("rb")
        head = {}
        while (row := asked.readline().strip()) != b"":
            name, _, value = row.partition(b": ")
            head[name.lower()] = value
        digest = hashlib.sha1(
            head[b"sec-websocket-key"] + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11",
            usedforsecurity=False,
        ).digest()
        line.sendall(
            b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            b"Sec-WebSocket-Accept: " + base64.b64encode(digest) + b"\r\n\r\n"
        )
        _, size = asked.read(2)
        mask, body = asked.read(4), asked.read(size & 0x7F)
        heard.append(bytes(c ^ mask[i % 4] for i, c in enumerate(body)))
        if price:
            line.sendall(bytes([0x81, len(price)]) + price)
            asked.read(1)  # until the client leaves
        asked.close()
        line.close()


def test_a_real_socket_subscribes_reconnects_and_delivers() -> None:
    pytest.importorskip("websocket")
    heard: list[bytes] = []
    got: list[Tick] = []
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        threading.Thread(target=_hang_up_then_quote, args=(listener, heard), daemon=True).start()

        class Local(SocketFeed):
            venue = "X"

            def connect(self) -> tuple[str, dict[str, str]]:
                return f"ws://127.0.0.1:{port}", {}

            def request(self, keys: Sequence[str], *, on: bool) -> list[str]:
                return [f"{on}:{','.join(keys)}"]

            def read(self, message: str | bytes) -> list[Tick]:
                return [Tick("X:A", float(message), NOW, NOW)]

        feed = Local(got.append, _still)
        feed.want({"X:A"})
        _wait(lambda: bool(got), 10)
        assert (got[0].price, feed.state) == (98_000.0, "live")
        assert heard == [b"True:X:A", b"True:X:A"]
        feed.want(set())


# --- the hub and the page ------------------------------------------------------------------------


class Fake(SocketFeed):
    venue = "NSE"
    asked: list[set[str]]

    def want(self, keys: set[str]) -> None:
        self.asked = [*getattr(self, "asked", []), set(keys)]
        self.state = "live" if keys else "off"


def _tick(key: str = "NSE:TCS", price: float = 4000.0) -> Tick:
    return Tick(key, price, NOW, NOW)


def test_two_charts_share_one_feed_and_each_hears_only_its_own_symbol() -> None:
    async def go() -> None:
        hub = Hub({"NSE": Fake}, linger=0.05)
        feed: Any = hub.feeds["NSE"]
        loop = asyncio.get_running_loop()
        one = hub.open({"NSE:TCS"}, loop)
        two = hub.open({"NSE:TCS", "NSE:INFY"}, loop)
        feed._publish(_tick())
        feed._publish(_tick("NSE:INFY"))
        assert [t.key for t in one.take()] == ["NSE:TCS"]
        assert [t.key for t in two.take()] == ["NSE:TCS", "NSE:INFY"]
        # A chart opened later starts with the newest price already known.
        assert [t.price for t in hub.open({"NSE:TCS"}, loop).take()] == [4000.0]
        with pytest.raises(ValueError, match="no live feed for FOO:X"):
            hub.open({"FOO:X"}, loop)

    asyncio.run(go())


def test_the_feed_stays_up_for_a_reload_and_then_stops() -> None:
    async def go() -> None:
        hub = Hub({"NSE": Fake}, linger=0.1)
        feed: Any = hub.feeds["NSE"]
        watcher = hub.open({"NSE:TCS"}, asyncio.get_running_loop())
        hub.close(watcher)
        assert feed.state == "live"
        await asyncio.sleep(0.4)
        assert (feed.state, feed.asked[-1]) == ("off", set())

    asyncio.run(go())


def test_the_stream_sends_a_status_then_each_price(monkeypatch: pytest.MonkeyPatch) -> None:
    async def go() -> None:
        hub = Hub({"NSE": Fake}, linger=0)
        monkeypatch.setattr(live_feed_routes, "HUB", hub)
        response = await live_feed_routes.stream("NSE:TCS")
        assert response.media_type == "text/event-stream"
        events: Any = response.body_iterator
        first = await anext(events)
        assert first.startswith("event: status\n")
        assert json.loads(first.split("data: ")[1])["NSE:TCS"]["state"] == "live"
        feed: Any = hub.feeds["NSE"]
        feed._publish(_tick(price=4001.0))
        feed._publish(_tick(price=4002.0))
        second = await anext(events)
        assert second.startswith("event: ticks\n")
        assert [t["p"] for t in json.loads(second.split("data: ")[1])] == [4001.0, 4002.0]
        await events.aclose()
        assert not hub._watchers

    asyncio.run(go())


def test_live_prices_are_the_operators_workspace_only() -> None:
    assert any("/api/live/stream".startswith(p) for p in accounts.PLATFORM_ONLY)


def test_the_market_clock() -> None:
    assert market_open("DELTA", datetime(2026, 12, 27, 3, 0, tzinfo=UTC))
    assert market_open("NSE", NOW)
    assert not market_open("NSE", datetime(2026, 12, 24, 10, 1, tzinfo=UTC))  # 15:31 IST
    assert not market_open("NSE", datetime(2026, 12, 27, 5, 0, tzinfo=UTC))  # a Sunday


# --- Dhan's contracts and login ---------------------------------------------------------------------


ROW = {
    "EXCH_ID": "NSE",
    "INSTRUMENT": "OPTIDX",
    "UNDERLYING_SYMBOL": "NIFTY",
    "SM_EXPIRY_DATE": "2026-12-29",
    "STRIKE_PRICE": "26000.00000",
    "OPTION_TYPE": "CE",
    "SECURITY_ID": "41234",
    "LOT_SIZE": "75.0",
    "TICK_SIZE": "5.0000",
    "SM_FREEZE_QTY": "1756",
}


def test_the_instrument_list_becomes_chart_names(monkeypatch: pytest.MonkeyPatch) -> None:
    future = {**ROW, "INSTRUMENT": "FUTIDX", "OPTION_TYPE": "XX"}
    past = {**ROW, "SM_EXPIRY_DATE": "2020-01-02"}
    metal = {**ROW, "EXCH_ID": "MCX", "UNDERLYING_SYMBOL": "MCXBULLDEX"}
    share = {**ROW, "INSTRUMENT": "EQUITY", "UNDERLYING_SYMBOL": "TCS", "TICK_SIZE": "10.0000"}
    share |= {"SERIES": "EQ", "INSTRUMENT_TYPE": "ES"}
    bond = {**share, "UNDERLYING_SYMBOL": "GOLDBOND", "SERIES": "GB", "INSTRUMENT_TYPE": "DBT"}
    found = options.parse([ROW, future, past, metal, share, bond])
    assert found[OPTION] == options.Contract(41_234, "NSE_FNO", "OPTIDX", 75, 0.05, 1756)
    assert found["NSE:TCS"] == options.Contract(41_234, "NSE_EQ", "ES", 1, 0.1)
    assert len(found) == 3
    monkeypatch.setattr(options, "contracts", lambda: found)
    monkeypatch.setattr(options, "utc_now", lambda: NOW)
    assert options.chain("NIFTY") == {"2026-12-29": [26000.0]}
    with pytest.raises(options.DhanError, match="STRIKE_PRICE"):
        options.parse([{k: v for k, v in ROW.items() if k != "STRIKE_PRICE"}])


def _jwt(expires: datetime) -> str:
    body = json.dumps({"exp": expires.timestamp(), "dhanClientId": "11"}).encode()
    return f"h.{base64.urlsafe_b64encode(body).decode().rstrip('=')}.s"


def test_the_longest_lived_dhan_token_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("eulerlab.env.find_repo_root", lambda: None)
    monkeypatch.setattr(options, "TOKEN_CACHE", tmp_path / "token.json")
    for name in options.TOKEN_NAMES:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(options.DhanError, match="not set"):
        options.token(NOW)
    monkeypatch.setenv("Dhan_token", old := _jwt(datetime(2026, 12, 23, tzinfo=UTC)))
    with pytest.raises(options.DhanError, match="expired"):
        options.token(NOW)
    new = _jwt(datetime(2026, 12, 25, tzinfo=UTC))
    options.TOKEN_CACHE.write_text(json.dumps({"token": new}))
    assert options.token(NOW) == new != old
    assert options.client_id(new) == "11"


# --- candles --------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _empty_shelf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shelf, "ROOT", tmp_path / "live_candles")
    monkeypatch.setattr(shelf, "_slots", {})


def _hours(first: datetime, n: int, close: float = 1.0) -> list[Candle]:
    return [Candle(first + timedelta(hours=i), 1.0, 1.0, 1.0, close, 5.0) for i in range(n)]


def test_a_second_open_is_drawn_from_what_was_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 12, 24, 12, 0, tzinfo=IST)
    clock = [now]
    monkeypatch.setattr(shelf, "utc_now", lambda: clock[0].astimezone(UTC))
    asked: list[datetime] = []
    oldest = now - timedelta(days=30)

    def venue(at: datetime) -> list[Candle]:
        asked.append(at)
        hours = int((clock[0] - at) / timedelta(hours=1))
        return _hours(at, hours + 1, close=float(len(asked)))

    first = shelf.candles("NSE:NIFTY 50", 60, oldest, venue, oldest=oldest)
    assert shelf.candles("NSE:NIFTY 50", 60, oldest, venue, oldest=oldest) == first
    assert len(asked) == 1  # two charts of one symbol, one request

    # Later that day only yesterday on is asked for, and the venue's figures win there.
    clock[0] = now + timedelta(hours=1)
    later = shelf.candles("NSE:NIFTY 50", 60, oldest, venue, oldest=oldest)
    assert asked[1] == datetime(2026, 12, 23, tzinfo=IST)
    assert (later[0].close, later[-1].close, later[-1].ts) == (1.0, 2.0, clock[0])
    assert len({c.ts for c in later}) == len(later)

    # After a restart the kept candles are drawn at once, with nobody asked.
    monkeypatch.setattr(shelf, "_slots", {})
    assert shelf.held("NSE:NIFTY 50", 60, oldest) == later

    # The next day everything is asked for again, even by a chart that wants an hour.
    clock[0] = now + timedelta(days=1)
    shelf.candles("NSE:NIFTY 50", 60, now, venue, oldest=oldest)
    assert asked[2] == oldest
    assert shelf.held("NSE:NIFTY 50", 60, oldest)[0].close == 3.0


def test_angel_is_asked_one_chart_at_a_time_and_again_when_it_says_too_fast(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slept: list[float] = []
    monkeypatch.setattr("eulerlab.live.history.time.sleep", slept.append)
    monkeypatch.setattr(history, "_angel_last", [0.0])
    replies: list[Any] = [
        BrokerUnreachable("Couldn't parse the JSON response: b'Access denied"),
        [["2026-12-24T09:15:00+05:30", 1, 2, 0.5, 1.5, 9]],
        BrokerUnreachable("Read timed out"),
    ]

    def candles(self: Any, **_: Any) -> Any:
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    class Session:
        def lines(self, symbols: Any) -> dict[str, tuple[str, str]]:
            return dict.fromkeys(symbols, ("NSE", "1"))

        def client(self) -> object:
            return object()

    monkeypatch.setattr("eulerlab.broker.smartapi.SmartAPIBroker.candles", candles)
    session: Any = Session()
    [bar] = history.recent("NSE:NIFTY 50", 5, session)
    assert bar["close"] == 1.5
    assert slept[1] == pytest.approx(history.ANGEL_GAP_S, abs=0.2)
    with pytest.raises(BrokerUnreachable, match="timed out"):
        history.recent("NSE:NIFTY BANK", 5, session)


def test_recent_candles_carry_the_charts_own_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {"time": int(NOW.timestamp()), "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5}

    def candles(symbol: str, **_: Any) -> tuple[list[dict[str, Any]], None]:
        assert symbol == "BTCUSD"
        return [{**row, "volume": 9.0}], None

    monkeypatch.setattr("eulerlab.live.history.delta.candles", candles)
    monkeypatch.setattr(history, "utc_now", lambda: NOW)
    session: Any = None
    since = datetime(2026, 12, 24, 4, 0, tzinfo=UTC)
    [bar] = history.recent("DELTA:BTCUSD", 1, session, since=since)
    assert (bar["time"], bar["close"], bar["volume"]) == (display_key(NOW), 1.5, 9.0)
    [day] = history.recent("DELTA:BTCUSD", 1440, session, since=since)
    assert day["time"] == "2026-12-24"
    with pytest.raises(FeedError, match="up to 4 hours"):
        history.recent(OPTION, 1440, session)
    with pytest.raises(FeedError, match="minutes must be"):
        history.recent("DELTA:BTCUSD", 7, session)


def test_index_tokens_are_found_once_and_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    master = [
        {"exch_seg": seg, "symbol": line, "token": str(i), "instrumenttype": "AMXIDX"}
        for i, (seg, line) in enumerate(angel_minute.INDEX_LINES.values())
    ]
    monkeypatch.setattr(angel_minute, "download_master", lambda: master)
    path = tmp_path / "index.json"
    first = angel_minute.index_lines(path)
    assert first["SENSEX"] == ("BSE", "3")
    monkeypatch.setattr(angel_minute, "download_master", lambda: pytest.fail("read again"))
    assert angel_minute.index_lines(path) == first
