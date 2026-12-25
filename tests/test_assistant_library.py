"""Which strategy is best, worst, highest or lowest on a figure (ADR-260)."""

from __future__ import annotations

from typing import Any

import pytest

from eulerlab.agents import talk
from eulerlab.api import assistant_routes as routes
from eulerlab.api import server
from eulerlab.assistant import chat, everyday, library, tools

TEN = ["2016-01-01", "2026-01-01"]


def _row(title: str, annual: float, fall: float, sharpe: float, **more: Any) -> dict[str, Any]:
    table = {
        "verdict": "positive",
        "period": more.pop("period", TEN),
        "annual_return": annual,
        "win_rate": more.pop("wins", 0.5),
        "trades": more.pop("trades", 100),
        "nifty_return": 2.0,
    }
    result = {"max_drawdown": -fall, "cost_mode": more.pop("cost_mode", "realistic")}
    return {"id": title, "title": title, "sharpe": sharpe, "table": table, "result": result, **more}


@pytest.fixture(autouse=True)
def _library(monkeypatch: pytest.MonkeyPatch) -> None:
    opening = {"sharpe": 0.005, "basis": "0925_1510_spread_impact", "coverage": 0.36}
    rows = [
        _row("Steady", 0.12, 0.10, 1.4, wins=0.7),
        _row("Momentum", 0.35, 0.39, 1.2, trades=900),
        _row("Quiet", 0.05, 0.60, 0.3),
        _row("Gap fade", 0.77, 0.02, 7.5, realistic=opening),
        _row("Three months", 0.90, 0.01, 2.0, period=["2026-05-29", "2026-08-20"]),
        _row("Before costs", 0.80, 0.20, 1.0, cost_mode="gross"),
        _row("Broke", 0.60, 1.02, 0.8),
        _row("Put away", 0.95, 0.01, 9.0, archived=True),
        _row("Killed", 0.95, 0.01, 9.0, gate_verdict="KILL"),
    ]
    monkeypatch.setattr(server, "fleet", lambda: {"bar": 1.72, "strategies": rows})


@pytest.mark.parametrize(
    ("question", "first", "words"),
    [
        ("which strategy have best annual return", "Momentum", "best annual return of the 3"),
        ("Highest annual return", "Momentum", "best annual return"),
        ("And which strategy have best return", "Momentum", "best annual return"),
        ("strategy with the highest CAGR?", "Momentum", "best annual return"),
        ("which strategy lost the most", "Quiet", "worst annual return"),
        ("which strategy has the lowest drawdown", "Steady", "smallest fall"),
        ("which is the riskiest strategy?", "Quiet", "largest fall"),
        ("highest win rate strategy", "Steady", "best win rate"),
        ("which strategy won most often", "Steady", "best win rate"),
        ("strategy that wins most often", "Steady", "best win rate"),
        ("which strategy won the most trades", "Steady", "best win rate"),
        ("lowest win rate strategy", "Momentum", "worst win rate"),
        ("which strategy trades the most", "Momentum", "most trades"),
        ("best risk-adjusted return strategy", "Three months", "best Sharpe"),
    ],
)
def test_a_ranking_is_answered_from_the_library(question: str, first: str, words: str) -> None:
    said = everyday.direct(question)
    assert said.startswith(f"{first} has the ") and words in said


def test_the_answer_says_what_the_figure_does_not() -> None:
    said = everyday.direct("which strategy has the best annual return?")
    assert "35.0% a year after costs, worst fall 39%, Sharpe 1.20" in said
    assert "tested January 2016 to January 2026" in said
    assert "Nifty made 11.6% a year over the same time." in said
    assert "does not beat the luck bar, a Sharpe of 1.72" in said
    assert "shows 77.0% for Gap fade" in said and "its Sharpe is 0.01" in said
    assert "2. Steady" in said and "4 are left out" in said
    assert "Killed" not in said and "Put away" not in said


@pytest.mark.parametrize(
    "question",
    [
        "what is the most common trading strategy",
        "which strategy made the most money this month",
        "which stock has the highest annual return",
        "what is annual return",
        "why is my best strategy good?",
        # A word it does not know may be the one that matters.
        "which strategy made the most in 2024",
        "which strategy lost the most in 2018?",
        "best strategy when nifty falls",
    ],
)
def test_a_near_miss_is_left_to_the_model(question: str) -> None:
    assert everyday.direct(question) == ""


@pytest.mark.parametrize(
    "question",
    ["what is the best strategy for a falling market", "best strategy when nifty falls"],
)
def test_one_kind_of_market_is_worked_out_by_the_model(question: str) -> None:
    assert everyday.direct(question) == ""


def test_a_part_not_understood_is_said() -> None:
    said = everyday.held("what is the most common trading strategy")
    assert said.startswith("This may not be what you asked for. It is on Sharpe.")


def test_the_model_can_rank_too() -> None:
    assert "35.0% a year" in tools.call("strategy_results", "{}")
    worst = tools.call("strategy_results", '{"rank_by": "worst_fall", "worst_first": true}')
    assert worst.startswith("Quiet has the largest fall")
    assert "must be one of" in tools.call("strategy_results", '{"rank_by": "alpha"}')


def test_a_greeting_is_a_whole_word() -> None:
    assert everyday.bare("Hi Ved, highest annual return?") == "highest annual return"
    assert everyday.bare("Some strategies") == "Some strategies"


@pytest.mark.parametrize("said", ["not held", "Not held.", "It is not held.", "", "**not held**"])
def test_not_held_is_never_the_whole_answer(monkeypatch: pytest.MonkeyPatch, said: str) -> None:
    assert everyday.blank(said)
    reply = chat.Answer(said, "groq", "m", "h", [], [])
    monkeypatch.setattr(chat, "ask_any", lambda *_, **__: reply)
    turn = routes.Turn(role="user", content="How would the fund do in a flood?")
    answer = routes.assistant_chat(routes.ChatRequest(messages=[turn]))
    assert not answer["ok"] and "did not find it" in answer["error"]


def test_a_desk_does_not_say_only_not_held(tmp_path: Any) -> None:
    out = talk.ask("research", "What about floods?", tmp_path, asker=lambda *_: "not held")
    assert "did not find it" in out["answer"]["text"]


def test_a_real_answer_may_hold_the_words() -> None:
    assert not everyday.blank("The 2015 figures are not held. From 2016 it made 12% a year.")
    assert library.asked("how is the market today") is None
