"""An engine card's paper book looks back far enough, and reads new disclosures (ADR-271)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab.deploy import daily_books, delivery_fade_book, engine_book, runner
from eulerlab.features.panel import PanelRow
from eulerlab.ingest import landing_reader, trade_for_trade
from eulerlab.intraday import rule_engine
from eulerlab.strategies.studies import daily_universe as du
from eulerlab.strategies.studies import nse_reports as rep
from eulerlab.strategies.studies import other_data as od

HOLDOUT = date(2026, 10, 17)
START = date(2026, 11, 17)
END = date(2026, 12, 24)
RISER = "RISER"


def _weekdays(first: date, last: date) -> list[date]:
    span = (last - first).days + 1
    return [d for d in (first + timedelta(days=i) for i in range(span)) if d.weekday() < 5]


DAYS = _weekdays(date(2025, 1, 1), END)


@pytest.fixture
def market(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Two years of one stock that closes higher every day, and disclosures landed as files."""
    panel = {RISER: {d: du.Bar(100.0 + i * 0.1, 100.05 + i * 0.1, 1e8) for i, d in enumerate(DAYS)}}
    seen: dict[str, Any] = {"files": {}, "results_since": None}

    def load_panel(*, start: date, end: date) -> dict[str, dict[date, du.Bar]]:
        seen["prices_from"] = start
        return {s: {d: b for d, b in m.items() if start <= d <= end} for s, m in panel.items()}

    def results(*, since: date, through: date) -> dict[str, Any]:
        seen["results_since"] = since
        return {}

    monkeypatch.setattr(du, "load_panel", load_panel)
    monkeypatch.setattr(du, "fund_symbols", frozenset)
    monkeypatch.setattr(od, "delivery_ratios", lambda *, since: {})
    monkeypatch.setattr(trade_for_trade, "build", lambda: 0)
    monkeypatch.setattr(trade_for_trade, "load", lambda: {d: frozenset() for d in DAYS})
    monkeypatch.setattr(daily_books, "results_times", results)
    monkeypatch.setattr(delivery_fade_book, "surveillance_lists", lambda: {HOLDOUT: frozenset()})
    monkeypatch.setattr(rep, "MANIFEST", tmp_path / "manifest.jsonl")
    monkeypatch.setattr(landing_reader, "read", lambda path: seen["files"][path])
    rep.MANIFEST.write_text("")
    return seen


def _land(market: dict[str, Any], segment: str, day: date, body: str) -> None:
    path = f"{segment}/{day}.raw"
    market["files"][f"nse_reports/{path}"] = body.encode()
    with rep.MANIFEST.open("a") as out:
        row = {"segment": segment, "path": path, "trade_date": day.isoformat()}
        out.write(json.dumps(row) + "\n")


def _promoter(market: dict[str, Any], day: date) -> None:
    row = {
        "symbol": RISER,
        "promoterType": "Y",
        "acqSaleType": "Acquisition",
        "timestamp": day.strftime("%d-%b-%Y 18:00"),
        "totAcqShare": "1.5",
    }
    _land(market, "sast", day, json.dumps({"data": [row]}))


def _trades(monkeypatch: pytest.MonkeyPatch, **spec: Any) -> list[dict[str, Any]]:
    rule = rule_engine.RuleSpec.model_validate(spec)
    monkeypatch.setattr(rule_engine, "card_spec", lambda h: rule)
    found, _ = engine_book.trades("H-0999", start=START, through=END, since=HOLDOUT, capital=1e5)
    return found


HIGH = {"signal": "at_high", "lag": 1, "n": 250}


def test_a_250_session_high_trades_on_the_first_day(
    market: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _trades(
        monkeypatch, kind="intraday", side="short", when=[HIGH], rank_by={"signal": "gap"}
    )
    assert [t["day"] for t in found] == [d for d in DAYS if d >= START]
    assert market["prices_from"] < HOLDOUT
    assert market["results_since"] == HOLDOUT, "events still come only from the forward period"


def test_entries_before_the_start_do_not_fill_the_ten_places(
    market: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every day before the start signals too; the first position is the start's own."""
    found = _trades(
        monkeypatch, kind="swing", hold=5, side="long", when=[HIGH], rank_by={"signal": "gap"}
    )
    assert found and min(t["entry_day"] for t in found) == START


def test_a_promoter_purchase_after_the_research_window_is_traded(
    market: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _promoter(market, date(2026, 10, 16))  # before the holdout end: not read
    _promoter(market, date(2026, 11, 20))
    when = [{"signal": "promoter_buy", "op": ">", "value": 0.0}]
    found = _trades(
        monkeypatch, kind="intraday", side="long", when=when, rank_by={"signal": "promoter_buy"}
    )
    assert [t["day"] for t in found] == [date(2026, 11, 23)]


def test_a_bulk_sale_after_the_research_window_is_traded(
    market: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    head = "Symbol,Client Name,Buy / Sell,Quantity Traded,Trade Price / Wght. Avg. Price\n"
    _land(market, "bulk_deals", date(2026, 12, 1), f"{head}{RISER},A FUND,SELL,1000,100\n")
    when = [{"signal": "bulk_sell", "op": ">", "value": 0.0}]
    found = _trades(
        monkeypatch, kind="intraday", side="long", when=when, rank_by={"signal": "bulk_sell"}
    )
    assert [t["day"] for t in found] == [date(2026, 12, 2)]


def test_a_ranking_book_loads_as_much_history_as_its_rule_needs() -> None:
    """H-0028 ranks over 504 sessions and was given 400, so it never held anything."""
    days = _weekdays(date(2023, 1, 2), END)
    rows = [PanelRow(d, RISER, 100.0, 1.0, 100.0) for d in days]
    _, usual = runner._rows_for(rows, START)
    _, longer = runner._rows_for(rows, START, 514)
    assert (usual, longer) == (runner.HISTORY_BUFFER, 514)
