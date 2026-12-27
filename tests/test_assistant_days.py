"""Every price is said on its own day, and the desks can look up all the market data (ADR-287)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from eulerlab.assistant import days, everyday, figures, market_tables, tools
from eulerlab.last_seen import IST

SATURDAY = datetime(2026, 12, 26, 14, 6, tzinfo=IST)
THURSDAY = date(2026, 12, 24)


def _right(text: str) -> str:
    return days.right(text, SATURDAY, THURSDAY, opened_today=False)


@pytest.mark.parametrize(
    ("said", "right"),
    [
        # What the desk said on Saturday 26 December 2026, a day after a holiday.
        (
            "Eicher Motors का मूल्य 8335 रुपये है और आज \u20110.82 % गिरा है।",
            "Eicher Motors का मूल्य 8335 रुपये है और गुरुवार को \u20110.82 % गिरा है।",
        ),
        ("मतलब आज इसका दाम थोड़ा नीचे गया।", "मतलब गुरुवार को इसका दाम थोड़ा नीचे गया।"),
        ("कल के मार्केट में निफ्टी 1% गिरा।", "गुरुवार के मार्केट में निफ्टी 1% गिरा।"),
        ("Aaj Nifty 1% gira.", "Thursday ko Nifty 1% gira."),
        ("Today, Nifty fell about 1%.", "On Thursday, Nifty fell about 1%."),
        ("Today's price is 8,335.", "Thursday's price is 8,335."),
        ("Nifty closed at 25,280 yesterday.", "Nifty closed at 25,280 on Thursday."),
    ],
)
def test_a_move_is_put_on_the_day_it_happened(said: str, right: str) -> None:
    assert _right(said) == right


@pytest.mark.parametrize(
    "said",
    [
        "The market is closed today, and Nifty fell 1% on Thursday.",
        "आज मार्केट बंद है क्योंकि शनिवार है, और गुरुवार को निफ्टी 1% गिरा था।",
        "कल क्रिसमस की छुट्टी थी।",
        "Bitcoin rose 6% today.",
        "The agents did 12 runs today.",
        "Your best strategy today makes 24% a year.",
    ],
)
def test_what_is_right_stays(said: str) -> None:
    assert _right(said) == said


def test_today_stays_once_the_market_has_opened() -> None:
    monday = datetime(2026, 12, 28, 11, 0, tzinfo=IST)
    assert days.right("Nifty fell 1% today.", monday, THURSDAY, True) == "Nifty fell 1% today."
    before = days.right("Nifty fell 1% today.", monday, THURSDAY, False)
    assert before == "Nifty fell 1% on Thursday."


def test_a_model_is_told_both_closed_days(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(days, "newest", lambda: THURSDAY)
    monkeypatch.setattr(everyday, "_named", lambda: {date(2026, 12, 25): "Christmas"})
    line = everyday.now_line(SATURDAY)
    assert "closed on Friday 25 December: it was an NSE holiday (Christmas)" in line
    assert "from Thursday 24 December, 2 days ago" in line and "never today" in line
    asked = everyday.market(SATURDAY, "how was the market yesterday")
    assert asked.startswith("The market was closed on Friday 25 December")


def test_a_stock_price_comes_with_its_day() -> None:
    columns = figures.TABLES["stocks"].columns
    assert columns.index("price_day") == columns.index("day_change_pct") + 1


def test_us_shares_coins_and_currencies_have_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    held: dict[str, market_tables.Rows] = {
        "us_days": [
            ("AAPL", "Technology", "2026-12-23", 200.0, None),
            ("AAPL", "Technology", "2026-12-24", 210.0, 5.0),
        ],
        "crypto_days": [("DOTUSD", "2026-12-23", 4.0, None)],
        "fx_days": [("EURUSD", "2026-12-18", 1.07, 0.3)],
    }
    monkeypatch.setattr(figures, "_rows", lambda name: held[name])
    monkeypatch.setattr(tools, "_panel_rows", lambda *_: [])
    said = tools.call("prices", '{"symbol": "AAPL"}')
    assert "US share" in said and "2026-12-24,210" in said and "+5.0%" in said
    assert "coin" in tools.call("prices", '{"symbol": "DOT"}')
    assert "currency pair" in tools.call("prices", '{"symbol": "EUR/USD"}')
    assert "not an NSE" in tools.call("prices", '{"symbol": "NOPE"}')


def test_the_evening_reports_are_one_table(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from eulerlab import market_reports

    deal = {"date": "24-DEC-2026", "kind": "block", "symbol": "TCS", "client": "A FUND",
            "side": "BUY", "value_cr": 12.5}  # fmt: skip
    page = {
        "deals": {"available": True, "today": [deal], "largest": [deal]},
        "ban": {"available": True, "as_of": "2026-12-24", "symbols": ["SAIL"]},
        "ipos": {"available": True, "open": [], "listed": [{"symbol": "NEW", "company": "New Ltd", "listed": "2026-12-20", "price": "100"}]},
        "mtf": {"available": False, "reason": "x"},
    }  # fmt: skip
    out = tmp_path / "market_reports.json"
    out.write_text(json.dumps(page), encoding="utf-8")
    monkeypatch.setattr(market_reports, "OUT", out)
    rows = market_tables.nse_reports()
    assert ("block deal", "2026-12-24", "TCS", "A FUND", "BUY", 12.5, "crore") in rows
    assert len(rows) == 3 and rows[1][:3] == ("f&o ban", "2026-12-24", "SAIL")


def test_nifty_futures_and_options_are_read_from_the_last_sessions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from eulerlab.options import nifty_history

    day = {"d": "2026-12-24", "fut": [["2026-12-29", 25300.0, 25290.0, 10.0, 5.0, 65]],
           "opt": [["2026-12-29", 25300.0, "CE", 80.0, 81.0, 9.0, 4.0, 65]]}  # fmt: skip
    path = tmp_path / "nifty.jsonl"
    path.write_text(json.dumps(day) + "\n", encoding="utf-8")
    monkeypatch.setattr(nifty_history, "OUT", path)
    assert [r[3] for r in market_tables.nifty_fno()] == ["FUT", "CE"]


def test_a_broker_price_on_a_closed_day_is_the_last_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The broker quoted on Saturday, and Thursday's close was dated Saturday."""
    monkeypatch.setattr(everyday, "_named", lambda: {date(2026, 12, 25): "Christmas"})
    page = {"as_of": "2026-12-24", "freshness": {"live": True, "taken_at": "2026-12-26T09:10:00Z"}}
    assert figures._price_day(page) == "2026-12-24"
    page["freshness"] = {"live": True, "taken_at": "2026-12-28T06:00:00Z"}
    assert figures._price_day(page) == "2026-12-28"


def test_both_closed_days_are_answered(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(everyday, "_named", lambda: {date(2026, 12, 25): "Christmas"})
    said = everyday.sure("but today the market and yesterday also market was closed", SATURDAY)
    assert "Saturday 26 December" in said and "Christmas" in said


def test_coins_are_live_and_an_index_is_listed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab import indices
    from eulerlab.ingest import delta

    coin = delta.Ticker("BTCUSD", "BITCOIN", 49162.0, -1.6, 0, 0, 0, "2026-12-26T09:14:04+00:00")
    row = {"name": "S&P 500", "last": 7434.5, "change_pct": 0.76}
    page = {"taken_at": "2026-12-24T17:09", "world": [row], "macro": [{**row, "last": 7430.8, "group": "risk"}],
            "crypto": [{"name": "BITCOIN", "last": 49760.9}]}  # fmt: skip
    monkeypatch.setattr(indices, "load", lambda: page)
    monkeypatch.setattr(delta, "live", lambda: delta.Live(tickers=[coin]))
    rows = market_tables.world_prices()
    assert [(r[0], r[2]) for r in rows] == [("BITCOIN", 49162.0), ("S&P 500", 7434.5)]
    monkeypatch.setattr(delta, "live", lambda: delta.Live(error="away"))
    assert (
        "BITCOIN",
        "crypto",
        49760.9,
        None,
        "2026-12-24",
        "2026-12-24 22:39",
    ) in market_tables.world_prices()
