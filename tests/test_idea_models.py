"""The Ideas page's two models: ratings, reasons, H-0162's open book (ADR-261)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from eulerlab import screener
from eulerlab.assistant import everyday, tools
from eulerlab.backtest.strategy import MarketView
from eulerlab.deploy import daily_books
from eulerlab.features.panel import PanelRow
from eulerlab.last_seen import IST
from eulerlab.research import idea_models as im
from eulerlab.strategies.daily.evidence.nse_github_stocks_on_the_move import clenow_score
from eulerlab.strategies.daily.published import BUILDERS
from eulerlab.strategies.studies import daily_universe as du
from eulerlab.strategies.studies import nse_reports as rep


def test_the_settings_file_names_one_long_and_one_swing_model_that_exist() -> None:
    models = im.models()
    assert sorted(m.kind for m in models) == ["long", "swing"]
    for m in models:
        assert m.source == "promoters" or m.id in BUILDERS


def test_two_models_of_one_kind_or_an_unknown_setting_are_refused() -> None:
    entry = im.models()[0].model_dump()
    with pytest.raises(ValidationError, match="at most one model of each kind"):
        im.IdeaModels.model_validate({"models": [entry, entry]})
    with pytest.raises(ValidationError):
        im.IdeaModels.model_validate({"models": [entry | {"sharpe": 2.0}]})


def test_a_rating_is_the_share_of_the_others_it_is_above() -> None:
    assert im.share_below(4, [1, 2, 3, 4]) == 100
    assert im.share_below(1, [1, 2, 3, 4]) == 0
    assert im.share_below(2, [1, 2, 2, 3]) == 50  # a tie counts as half
    assert im.share_below(5, [5]) == 50


def _rows(symbol: str, closes: list[float]) -> list[PanelRow]:
    return [
        PanelRow(
            day=date(2025, 1, 1) + timedelta(days=i),
            symbol=symbol,
            close=c,
            volume=1e6,
            turnover=c * 1e6,
            isin=symbol,
        )
        for i, c in enumerate(closes)
    ]


def test_the_trend_reasons_multiply_to_the_models_own_score() -> None:
    wobble = [100 * 1.002**i * (1.01 if i % 7 == 0 else 1.0) for i in range(140)]
    rows = _rows("AAA", wobble)
    pace, smooth = im.trend(rows)
    assert pace * smooth == pytest.approx(clenow_score(rows))
    assert 0 < smooth < 1


def test_long_ideas_are_best_first_and_rated_against_all_that_qualify() -> None:
    history = {
        s: _rows(s, [100 * (1 + g) ** i for i in range(140)])
        for s, g in (("SLOW", 0.001), ("MID", 0.002), ("FAST", 0.003), ("FALL", -0.001))
    }
    view = MarketView(as_of=history["SLOW"][-1].day, history=history)
    got = im.trend_ideas(view, {"MID": 0.4, "FAST": 0.6})
    # FALL is under its average, so it never qualified and does not lift the others.
    assert [(i["symbol"], i["rating"], i["weight"]) for i in got] == [
        ("FAST", 100, 0.6),
        ("MID", 50, 0.4),
    ]
    assert got[0]["reasons"][0]["label"] == "Trend pace"


# --- H-0162's open book --------------------------------------------------------------------

SESSIONS = [date(2026, 11, 2) + timedelta(days=i) for i in range(60)]


def _panel(symbols: list[str], sessions: list[date]) -> dict[str, dict[date, du.Bar]]:
    return {
        s: {d: du.Bar(100.0 + i, 101.0 + i, 1e7) for i, d in enumerate(sessions)} for s in symbols
    }


def _said(symbol: str, day: date, share: float, hour: int = 18) -> im.Disclosure:
    when = datetime(day.year, day.month, day.day, hour, 0, tzinfo=IST)
    return im.Disclosure(symbol=symbol, when=when, share=share, how="Open Market")


def test_a_disclosure_after_the_last_session_is_a_buy_at_the_next_open() -> None:
    panel = _panel(["AAA", "BBB"], SESSIONS[:40])
    found = [_said("AAA", SESSIONS[39], 1.5), _said("BBB", SESSIONS[34], 0.2)]
    got = im.promoter_book(panel, found)
    assert [(i["symbol"], i["day"]) for i in got] == [("AAA", 0), ("BBB", 5)]
    assert got[0]["bought_on"] is None and got[0]["since"] is None
    # Bought at the open of session 35 (135), last close 140.
    assert got[1]["bought_at"] == 135.0 and got[1]["since"] == round(140 / 135 - 1, 4)
    assert [i["rating"] for i in got] == [100, 0]


def test_a_position_leaves_the_list_once_its_twentieth_close_is_in() -> None:
    found = [_said("AAA", SESSIONS[24], 1.0)]  # bought at session 25, sold at session 45's close
    last_day = im.promoter_book(_panel(["AAA"], SESSIONS[:45]), found)
    assert [(i["symbol"], i["day"]) for i in last_day] == [("AAA", 20)]
    assert im.promoter_book(_panel(["AAA"], SESSIONS[:46]), found) == []


def test_ten_at_once_the_largest_stake_first_and_none_twice() -> None:
    names = [f"S{i:02}" for i in range(12)]
    found = [_said(s, SESSIONS[30], float(i)) for i, s in enumerate(names)]
    found.append(_said("S11", SESSIONS[32], 9.0))
    got = im.promoter_book(_panel(names, SESSIONS[:40]), found)
    assert {i["symbol"] for i in got} == set(names[2:])


def test_the_open_list_becomes_the_trades_the_paper_book_books() -> None:
    """The page and the paper book apply one rule: every trade the book closes was listed here
    from the day it was bought to the day before it was sold."""
    names = [f"S{i:02}" for i in range(14)]
    panel = _panel(names, SESSIONS)
    found = [
        _said(names[i % 14], SESSIONS[21 + i // 2], float((i * 7) % 5), hour=8 + 10 * (i % 2))
        for i in range(30)
    ]
    promoters = rep.promoter_events([(d.symbol, d.when, d.share) for d in found], SESSIONS)
    trades, _ = daily_books.promoter_trades(
        panel, promoters, start=SESSIONS[0], through=SESSIONS[-1], capital=1e6
    )
    booked = {(str(t["symbol"]), t["entry_day"]) for t in trades}
    assert len(booked) >= 10
    listed: set[tuple[str, str]] = set()
    for n in range(22, 61):
        cut = _panel(names, SESSIONS[:n])
        known = [d for d in found if d.when.date() <= SESSIONS[n - 1]]
        listed |= {
            (i["symbol"], i["bought_on"]) for i in im.promoter_book(cut, known) if i["bought_on"]
        }
    done = {(s, d.isoformat()) for s, d in booked}
    closing = {(s, d) for s, d in listed if SESSIONS.index(date.fromisoformat(d)) + 20 < 60}
    assert closing == done


def test_who_bought_and_how_come_from_the_file_and_sales_do_not() -> None:
    row = {
        "symbol": "AAA",
        "promoterType": "Y",
        "acqSaleType": "Acquisition",
        "timestamp": "01-Dec-2026 18:05",
        "totAcqShare": "0.75",
        "acquirerName": " A Promoter ",
        "acquisitionMode": "Gift",
    }
    text = json.dumps({"data": [row, row | {"acqSaleType": "Sale"}]})
    got = im.disclosures(text)
    assert [(d.symbol, d.share, d.who, d.how) for d in got] == [("AAA", 0.75, "A Promoter", "Gift")]


# --- the record ----------------------------------------------------------------------------


def test_each_year_is_measured_from_the_last_day_of_the_one_before() -> None:
    days = ["2024-06-03", "2024-12-31", "2025-12-31", "2026-03-31"]
    nifty = {"2024-06-03": 100.0, "2024-12-30": 110.0, "2025-12-31": 99.0}
    got = im.yearly(days, [102.0, 120.0, 108.0, 108.0], 100.0, nifty)
    assert [(y["year"], y["return"], y["nifty"]) for y in got] == [
        (2024, 0.2, 0.1),
        (2025, -0.1, -0.1),
        (2026, 0.0, 0.0),
    ]
    assert im.yearly(days, [1.0, 1.0, 1.0, 1.0], 1.0, {})[0]["nifty"] is None


def test_a_report_that_is_not_here_is_said_not_guessed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab import workspace

    monkeypatch.setattr(workspace, "ROOT", tmp_path)
    for model in im.models():
        assert all("not stored" in e["error"] for e in im.evidence(model, {}))


# --- the assistant -------------------------------------------------------------------------


@pytest.fixture
def page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    long, swing = im.models()
    reasons = [{"label": "Trend pace", "value": "+80% a year"}]
    built = {
        "as_of": "2026-12-24",
        "models": [
            long.model_dump()
            | {"error": "", "ideas": [{"symbol": "AAA", "rating": 97, "reasons": reasons}]},
            swing.model_dump()
            | {
                "error": "",
                "ideas": [
                    {"symbol": s, "rating": 40, "day": d, "days": 20, "since": 0.02, "reasons": []}
                    for s, d in (("AAA", 0), ("BBB", 3))
                ],
            },
        ],
        "stocks": {"BBB": {"results_on": "2026-12-30"}},
        "caveats": ["Not advice."],
    }
    path = tmp_path / "screener.json"
    path.write_text(json.dumps(built))
    monkeypatch.setattr(screener, "OUT", path)
    return built


@pytest.mark.parametrize(
    ("question", "holds"),
    [
        ("Why is BBB on the list?", "number 2 of 2 on the swing list"),
        ("why is aaa on the long-term list", "Trend pace: +80% a year"),
        ("compare AAA and BBB", "day 3 of 20, +2.0% since it was bought"),
        ("Which stocks are on both lists?", "On both lists of 2026-12-24: AAA."),
        ("What are today's picks?", "Stocks on the Move: AAA 97."),
        ("which stocks are on the swing list", "AAA 40, BBB 40"),
    ],
)
def test_questions_about_the_lists(page: dict[str, Any], question: str, holds: str) -> None:
    assert holds in everyday.held(question)


@pytest.mark.parametrize(
    "question",
    [
        "Why is ZZZ on the list?",
        "Compare the two models",
        "Which strategies are on the watch list?",
        "Why is the market on edge?",
        "What are the picks of the month in crypto?",
    ],
)
def test_a_question_that_is_not_about_a_listed_stock_goes_unanswered(
    page: dict[str, Any], question: str
) -> None:
    assert everyday.held(question) == ""


def test_why_a_stock_is_listed_is_a_fact_and_a_comparison_wants_thought(
    page: dict[str, Any],
) -> None:
    assert "number 2 of 2" in everyday.direct("Why is BBB on the list?")
    assert "AAA" in everyday.direct("Which picks are on more than one list?")
    assert everyday.direct("Compare AAA and BBB") == ""


def test_the_tool_gives_the_lists_or_one_stock(page: dict[str, Any]) -> None:
    said = tools.call("stock_ideas", "{}")
    assert "AAA 97" in said and "Rating:" in said and "Not advice." in said
    assert "results are due on 2026-12-30" in tools.call("stock_ideas", '{"symbol": "bbb"}')
    assert "on neither list" in tools.call("stock_ideas", '{"symbol": "ZZZ"}')


def test_a_file_from_before_the_cut_is_not_shown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "screener.json"
    path.write_text('{"as_of": "2026-12-11", "lists": []}')
    monkeypatch.setattr(screener, "OUT", path)
    assert screener.today() == {}
    assert "not built" in tools.call("stock_ideas", "{}")
