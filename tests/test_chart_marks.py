"""Strategies' trades and signals on a chart (`live/marks.py`, ADR-253)."""

from __future__ import annotations

import json
import random
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab import reports, results, workspace
from eulerlab.deploy import deployments, intraday_book
from eulerlab.intraday import paper_scan
from eulerlab.intraday.tweezer import Candle
from eulerlab.live import history, marks
from eulerlab.live.ticks import display_key
from eulerlab.strategies import archive

DAY = datetime(2026, 12, 22, tzinfo=UTC)
COIN = "DELTA:BTCUSD"
SESSION: Any = None


def _candles(days: int = 3) -> list[Candle]:
    noise, price, out = random.Random(7), 98_000.0, []
    for i in range(days * 1440):
        o, price = price, price * (1 + noise.gauss(0, 6e-4))
        low, high = sorted((o, price))
        out.append(
            Candle(
                DAY + timedelta(minutes=i), o, high * 1.0002, low * 0.9998, price, noise.random()
            )
        )
    return out


@pytest.fixture
def venue(monkeypatch: pytest.MonkeyPatch) -> dict[str, datetime]:
    """A venue whose clock the test moves."""
    clock, held = {"now": DAY}, _candles()

    def recent(_key: str, minutes: int, _session: Any, *, since: datetime | None = None) -> Any:
        assert minutes == 1
        return history._wire(
            [c for c in held if c.ts <= clock["now"] and (since is None or c.ts >= since)], 1
        )

    monkeypatch.setattr(history, "recent", recent)
    monkeypatch.setattr(marks, "_LINES", {})
    monkeypatch.setattr(intraday_book, "holdout_end", lambda: date(2026, 10, 17))
    return clock


def _at(minute: int) -> datetime:
    return DAY + timedelta(minutes=minute, seconds=10)


RULES = ["session_momentum", "vwap_reversion", "utc_open_range", "trend_pullback"]


def test_a_live_signal_is_the_backtests_trade(
    venue: dict[str, datetime], monkeypatch: pytest.MonkeyPatch
) -> None:
    venue["now"] = _at(3 * 1440)
    shown = marks.live(COIN, RULES, SESSION, venue["now"])
    monkeypatch.setattr(paper_scan, "candles_for", lambda *_, **__: _candles())
    drawn = 0
    for rule in RULES:
        scan = paper_scan.scan_symbol(
            rule, "BTCUSD", start=DAY.date(), end=DAY.date(), asset_class="crypto"
        )
        assert [s["at"] for s in shown[rule]] == [
            display_key(t.plan.signal_ts) for t in scan.trades
        ]
        for said, trade in zip(shown[rule], scan.trades, strict=True):
            assert said["state"] == ("closed" if trade.filled else "missed")
            if trade.filled:
                assert said["out"] == display_key(trade.exits[-1].ts)
                drawn += 1
    assert drawn >= 3


def test_what_a_signal_said_is_never_taken_back(venue: dict[str, datetime]) -> None:
    first: dict[tuple[str, int], tuple[Any, ...]] = {}
    states = set()
    for minute in range(100, 2 * 1440, 45):
        venue["now"] = _at(minute)
        for rule, signals in marks.live(COIN, RULES, SESSION, venue["now"]).items():
            for one in signals:
                # Nothing is said before its candle has closed.
                assert one["at"] + 60 <= display_key(venue["now"])
                said = (one["entry"], one["at"])
                day = one["at"] // 86_400
                assert first.setdefault((rule, day), said) == said
                states.add(one["state"])
    assert first
    assert {"open", "closed"} <= states


def test_an_open_trade_is_not_closed_at_the_newest_candle(venue: dict[str, datetime]) -> None:
    for minute in range(100, 1440, 5):
        venue["now"] = _at(minute)
        for signals in marks.live(COIN, RULES, SESSION, venue["now"]).values():
            assert all(s["why"] != "session end" for s in signals)


def test_the_holdout_is_never_read(
    venue: dict[str, datetime], monkeypatch: pytest.MonkeyPatch
) -> None:
    venue["now"] = _at(3 * 1440)
    monkeypatch.setattr(intraday_book, "holdout_end", DAY.date)
    marks.live(COIN, RULES, SESSION, venue["now"])
    assert min(marks._LINES[COIN].candles).date() == DAY.date() + timedelta(days=1)
    monkeypatch.setattr(intraday_book, "holdout_end", lambda: None)
    assert marks.live(COIN, RULES, SESSION, venue["now"]) == {}


def test_only_rules_for_that_market_run(venue: dict[str, datetime]) -> None:
    assert marks.live(COIN, ["orb_breakout_in", "nonsense"], SESSION, _at(200)) == {}
    assert marks.live("OPT:NIFTY:2026-12-29:26000:CE", RULES, SESSION, _at(200)) == {}


# --- stored trades ---------------------------------------------------------------


def _trade(symbol: str, made: float) -> dict[str, Any]:
    return {
        "symbol": symbol,
        "side": "long",
        "entry_day": "2024-01-02",
        "entry_price": 100.0,
        "exit_day": "2024-01-09",
        "exit_price": 101.0,
        "net": made * 100,
        "return_pct": made,
        "open": False,
    }


@pytest.fixture
def tenant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> workspace.Workspace:
    monkeypatch.setattr(workspace, "ROOT", tmp_path / "workspaces")
    monkeypatch.setattr(deployments, "ROOT", tmp_path / "deployments")
    monkeypatch.setattr(marks, "COUNTS", tmp_path / "counts.json")
    desk = workspace.Workspace("desk")

    def add(strategy: str, market: str, rows: list[dict[str, Any]]) -> None:
        run = results.Run(strategy, 1.0, 0.1, -0.1, 2, 9, "A", 9, "v1", market, at="2026-12-01")
        results.record(desk, run)
        path = reports._path(desk, strategy, run.configuration)
        path.parent.mkdir(parents=True, exist_ok=True)
        body = {"asset_class": market, "cost_mode": "realistic", "period": ["a", "b"]}
        path.write_text(json.dumps({**body, "trades": rows}))

    add("H-9001", "equity", [_trade("TCS", 0.02), _trade("TCS", -0.01), _trade("INFY", 0.5)])
    add("H-9002", "us", [_trade("TCS", 0.3)])
    add("H-9003", "crypto", [_trade("BTCUSDT", 0.04)])
    add("H-9004", "options", [_trade("NIFTY-FUT-2026-12-29", 0.1), _trade("NIFTYBEES", 0.1)])
    return desk


def _past(key: str, tenant: workspace.Workspace) -> dict[str, int]:
    return {s["id"]: s["past"] for s in marks.choices(key, tenant) if s["past"]}


def test_a_symbol_lists_the_strategies_that_traded_it(tenant: workspace.Workspace) -> None:
    assert _past("NSE:TCS", tenant) == {"H-9001": 2}  # not the US ticker of the same name
    assert _past(COIN, tenant) == {"H-9003": 1}
    assert _past("NSE:NIFTY 50", tenant) == {"H-9004": 1}
    assert _past("NSE:NIFTYBEES", tenant) == {"H-9004": 1}
    live = {s["id"] for s in marks.choices("NSE:TCS", tenant) if s["live"]}
    assert live == {"orb_breakout_in", "gap_continuation_in", "ou_reversion_in", "orb_in_play_in"}


def test_a_strategy_put_away_is_not_offered(tenant: workspace.Workspace) -> None:
    archive.change(tenant, ["H-9001"], archived=True)
    assert _past("NSE:TCS", tenant) == {}
    assert len(marks.stored("NSE:TCS", ["H-9001"], tenant)) == 1  # already on a chart
    archive.delete(tenant, ["H-9001"])
    assert marks.stored("NSE:TCS", ["H-9001"], tenant) == []


def test_the_score_is_this_symbols_alone(tenant: workspace.Workspace) -> None:
    [one] = marks.stored("NSE:TCS", ["H-9001", "../../etc"], tenant)
    assert (one["past"]["closed"], one["past"]["win_rate"]) == (2, 0.5)
    assert one["past"]["average"] == pytest.approx(0.005)
    assert [t["in"] for t in one["trades"]] == ["2024-01-02", "2024-01-02"]
    assert one["paper"] is None


def test_a_paper_trade_is_drawn_at_its_minute(tenant: workspace.Workspace) -> None:
    made = deployments.create(
        "orb_breakout_in", mode="paper", capital=1e5, start=date(2026, 12, 21)
    )
    fill = {"day": "2026-12-22", "symbol": "TCS", "quantity": 5, "cost": 1.0}
    rows = [
        {**fill, "side": "buy", "price": 4000.0, "at": "2026-12-22T10:01:00+05:30"},
        {**fill, "side": "sell", "price": 4040.0, "at": "2026-12-22T11:30:00+05:30"},
    ]
    deployments.write_fills(made, rows)
    assert {s["id"] for s in marks.choices("NSE:TCS", tenant) if s["paper"]} == {"orb_breakout_in"}
    [one] = marks.stored("NSE:TCS", ["orb_breakout_in"], tenant)
    [trade] = one["trades"]
    assert trade["in"] == int(datetime(2026, 12, 22, 10, 1, tzinfo=UTC).timestamp())
    assert (trade["source"], one["paper"]["win_rate"]) == ("paper", 1.0)
