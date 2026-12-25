"""Everyday questions are answered from our own data, or not at all (ADR-260)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from eulerlab.api import assistant_routes as routes
from eulerlab.assistant import chat, everyday
from eulerlab.ingest import holidays
from eulerlab.last_seen import IST

LIST = {
    "CM": [
        {"tradingDate": "26-Jan-2026", "description": "Republic Day"},
        {"tradingDate": "08-Nov-2026", "description": "Diwali Laxmi Pujan*"},
        {"tradingDate": "10-Nov-2026", "description": "Diwali-Balipratipada"},
        {"tradingDate": "25-Dec-2026", "description": "Christmas"},
    ]
}
CHRISTMAS = datetime(2026, 12, 25, 14, 33, tzinfo=IST)
THURSDAY = datetime(2026, 12, 24, 11, 0, tzinfo=IST)


@pytest.fixture(autouse=True)
def listed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    holidays.save_holidays(tmp_path, json.dumps(LIST).encode())
    monkeypatch.setattr(holidays, "REFERENCE", tmp_path)


@pytest.mark.parametrize(
    ("question", "now", "starts", "holds"),
    [
        (
            "Hello Tara can you tell me is market closed today",
            CHRISTMAS,
            "Yes. The market is closed today, Friday 25 December",
            "(Christmas). It opens next on Monday 28 December at 09:15.",
        ),
        ("Is the market open today?", CHRISTMAS, "No. ", "Christmas"),
        ("why is the market closed today", CHRISTMAS, "The market is closed", "Christmas"),
        ("Is today a holiday?", CHRISTMAS, "Yes. ", "Christmas"),
        ("is today a trading day", CHRISTMAS, "No. ", "Christmas"),
        ("When does the market open?", CHRISTMAS, "NSE trades from 09:15", "Monday 28 December"),
        ("Is the market open tomorrow?", CHRISTMAS, "No. ", "a Saturday"),
        ("is there trading on monday", CHRISTMAS, "Yes. ", "Monday 28 December is a trading day"),
        ("Is the market open now?", THURSDAY, "Yes. The market is open now", "in 4 h 30 min"),
        ("Is the market closed?", THURSDAY, "No. ", "open now"),
        ("is tomorrow a holiday", THURSDAY, "Yes. ", "Christmas"),
        ("When is the next market holiday?", THURSDAY, "The next NSE holiday is Friday", "Christmas"),
        ("Was the market open yesterday?", CHRISTMAS, "Yes. ", "was a trading day"),
        ("is 26 january a trading holiday", THURSDAY, "", "not held here yet"),
        ("What is today's date?", CHRISTMAS, "It is Friday 25 December 2026", "14:33"),
        ("what time is it", CHRISTMAS, "It is Friday", "14:33 in India"),
    ],
)  # fmt: skip
def test_the_clock(question: str, now: datetime, starts: str, holds: str) -> None:
    said = everyday.sure(question, now)
    assert said.startswith(starts) and holds in said


@pytest.mark.parametrize(
    ("at", "asked", "said"),
    [
        ((9, 0), "is the market open", "No. The market is not open yet."),
        ((9, 15), "is the market open", "Yes. The market is open now."),
        ((15, 30), "is the market open", "No. The market has closed for the day"),
        ((16, 0), "is today a trading day", "Yes. The market has closed for the day"),
    ],
)
def test_the_minutes_that_decide(at: tuple[int, int], asked: str, said: str) -> None:
    assert everyday.sure(asked, THURSDAY.replace(hour=at[0], minute=at[1])).startswith(said)


@pytest.mark.parametrize(
    "question",
    [
        "Is the US market open?",
        "Is bitcoin trading open on holidays?",
        "Why did the market close lower today?",
        "Should I buy when the market opens?",
        "What is the opening gap strategy?",
        "What does open interest tell me?",
        "How did stocks do after the market holiday?",
        "Which strategies beat the luck bar?",
        "What is a stop order?",
        "How is the market today?",
        "",
    ],
)
def test_a_question_that_only_shares_a_word_is_left_alone(question: str) -> None:
    assert everyday.sure(question, CHRISTMAS) == ""


def test_a_year_with_no_list_is_not_claimed_to_be_open() -> None:
    new_year = datetime(2027, 1, 1, 10, 0, tzinfo=IST)
    assert "cannot rule out a holiday" in everyday.sure("is the market open", new_year)
    assert "2027 is not held" in everyday.sure("when is the next holiday", CHRISTMAS)


def test_a_term_is_explained_only_by_its_own_page() -> None:
    sharpe = everyday.held("What does Sharpe mean?")
    assert sharpe.startswith("Sharpe ratio: ") and "Higher is better" in sharpe
    assert "**" not in sharpe and "It does not tell you: Drawdown size" in sharpe
    assert everyday.held("what is implied volatility?").startswith("Implied volatility")
    assert everyday.held("What is VaR?").startswith("Value at risk")
    assert everyday.held("What does open interest tell me?") == ""
    assert everyday.held("What is XIRR?") == ""


def _ask(question: str, **more: Any) -> dict[str, Any]:
    turn = routes.Turn(role="user", content=question)
    return routes.assistant_chat(routes.ChatRequest(messages=[turn], **more))


def _closes(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab import market_context
    from eulerlab.live import headlines

    days = (date(2026, 12, 23), date(2026, 12, 24))
    moves = {"Nifty 50": 0.99, "Nifty IT": 0.97, "Nifty FMCG": 0.98, "Nifty Bank": 1.01}
    moves |= {"Nifty Auto": 1.02}
    rows = {
        name: [
            market_context.IndexDay(day, close, None, None, None)
            for day, close in zip(days, (100.0, 100.0 * to), strict=True)
        ]
        for name, to in moves.items()
    }
    monkeypatch.setattr(market_context, "indices", lambda: rows)
    at = "2026-12-24T10:30:00+00:00"
    told = [
        {"title": title, "publisher": "a.com", "topics": ["Markets"], "at": when}
        for title, when in (
            ("Nifty falls as IT slides", at),
            ("Sensex, Nifty fall 1% before Christmas", at),
            ("New SEBI rule", at),
            ("Sensex, Nifty fall nearly 3 percent", at),
            ("Sensex jumps, Nifty reclaims 24,000", at),
            ("Nifty falls below 25,700", at),
            ("Nifty falls again", "2026-12-23T10:30:00+00:00"),
        )
    ]
    monkeypatch.setattr(headlines.HEADLINES, "latest", lambda: {"items": told})

    class Friday(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return CHRISTMAS

    monkeypatch.setattr(everyday, "datetime", Friday)


def test_why_the_market_moved_claims_no_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    _closes(monkeypatch)
    said = everyday.direct("Why did Nifty fall on Thursday?")
    assert said.startswith("No data here proves why") and "-1.00% on the day" in said
    assert "Best sectors: Auto +2.00%, Bank +1.00%. Worst: IT -3.00%, FMCG -2.00%." in said
    assert said.split("(their words, not checked):\n")[1].splitlines() == [
        "- Nifty falls as IT slides (a.com)",
        "- Sensex, Nifty fall 1% before Christmas (a.com)",
    ], "the session's date, its direction and its size"
    for other in ("Why did Nifty fall on Monday?", "Why did the market fall last month?"):
        assert everyday.held(other) == "", "these figures are of the last session only"


def test_how_is_the_market_starts_with_open_or_shut(monkeypatch: pytest.MonkeyPatch) -> None:
    _closes(monkeypatch)
    said = everyday.direct("How is the market today?")
    assert said.startswith("The market is closed today") and "Nifty 50: 99.00" in said


def test_a_price_on_a_holiday_is_not_called_now(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab import telegram_words

    _closes(monkeypatch)
    monkeypatch.setattr(telegram_words, "_names", lambda: {"INFY": "Infosys Limited"})
    monkeypatch.setattr(telegram_words, "price", lambda _: "INFY\nNow 1,500.00 · angel")
    assert everyday.direct("What is the price of infosys?") == "INFY\nLast price 1,500.00 · angel"


def test_the_luck_bar_is_the_library_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.api import server

    def row(title: str, sharpe: float, verdict: str, **more: Any) -> dict[str, Any]:
        table = {"verdict": verdict, "period": ["2016-01-01", "2026-01-01"]}
        return {"id": title[:6], "title": title, "sharpe": sharpe, "table": table, **more}

    rows = [
        row("H-0001 · Gap", 1.9, "beats_bar"),
        row("Dead", 3.0, "beats_bar", gate_verdict="KILL"),
        row("Momentum", 1.2, "positive"),
    ]
    monkeypatch.setattr(server, "fleet", lambda: {"bar": 1.55, "strategies": rows})
    said = everyday.direct("Which strategies beat the luck bar?")
    assert said.startswith("1 of 2 backtested strategies beat the luck bar, a Sharpe of 1.55.")
    assert "- Gap: Sharpe 1.90" in said and "Dead" not in said
    rows.append(row("Put away", -9.0, "loses", archived=True))
    worst = everyday.direct("What is my worst strategy?")
    assert worst.startswith("Momentum has the worst Sharpe of the 2 backtested strategies ")
    assert everyday.direct("Why is my worst strategy losing?") == "", "a model explains"
    assert everyday.held("Why is my worst strategy losing?") == worst, "but not which one"


def test_improving_a_strategy_is_not_left_to_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.api import server
    from eulerlab.research import knowledge, realistic_sharpe

    table = {"verdict": "loses", "period": ["2016-01-01", "2026-01-01"]}
    row = {"id": "H-0001", "title": "H-0001 · Gap", "sharpe": -1.5, "table": table}
    monkeypatch.setattr(server, "fleet", lambda: {"bar": 1.5, "strategies": [row]})
    line = {"path": "", "verdict": "", "why": "net Sharpe 1.03", "claim": "", "paper": ""}
    near = [
        {**line, "card": card, "title": title, "outcome": outcome}
        for card, title, outcome in [
            ("H-0001", "Gap", "passed"),
            ("H-0002", "Gap that recovers.", "failed"),
            ("H-0003", "Gap never priced", "passed"),
        ]
    ]
    monkeypatch.setattr(knowledge, "tried_near", lambda *_, **__: near)
    fills = {
        card: realistic_sharpe.Figure(id=card, sharpe=-0.53, basis="gated", label="", window="")
        for card in ("H-0001", "H-0002")
    }
    fills["H-0002"].coverage = 0.6
    monkeypatch.setattr(realistic_sharpe, "load", lambda: fills)
    said = everyday.direct("How would I improve my worst strategy?")
    assert said.startswith("I would not adjust it. Your worst strategy is Gap: Sharpe -1.50, ")
    assert "3.00 below the luck bar" in said and "another trial" in said
    assert "- Gap that recovers: Sharpe -0.53 (priced on 60% of its trades), dropped by" in said
    assert "never priced" not in said, "no figure at real fills, so nothing to say"
    assert everyday.direct("my worst strategy, how do I improve it?") == said
    assert everyday.direct("Should I change to my best strategy?") == ""

    record = knowledge.answer("tried_near", "gap")
    assert "SHARPE TO QUOTE, at fills an order could get: -0.53" in record


@pytest.mark.parametrize(
    "question",
    [
        "Should I stop the book that is losing the most?",
        "What does Sharpe mean for my worst book?",
        "Compare my books with Nifty",
        "How would I improve my worst book?",
    ],
)
def test_a_question_that_wants_thought_goes_to_a_model(question: str) -> None:
    assert everyday.direct(question) == ""


def test_market_hours_never_wait_for_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any, **__: Any) -> chat.Answer:
        raise AssertionError("a model was asked")

    monkeypatch.setattr(chat, "ask_any", never)
    said = _ask("is market closed today")
    assert said["ok"] and said["ours"] and "market" in said["text"]


def test_with_no_model_our_data_answers_or_it_says_it_cannot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def down(*_: Any, **__: Any) -> chat.Answer:
        raise chat.Refused("Today's free requests are used up.")

    monkeypatch.setattr(chat, "ask_any", down)
    assert _ask("What does Sharpe mean?")["why"] == "", "no model was asked"
    known = _ask("How would I explain my books?")
    assert known["ours"] and "used up" in known["why"]
    desk = _ask("What are you doing now?", desk="operations")
    assert desk["ok"] and desk["ours"], "about its own work, from its own records"
    unknown = _ask("Why did gold fall?", desk="market_brief", page="Today", facts="Trend: up")
    assert not unknown["ok"]
    assert unknown["error"].startswith("I can't answer that right now. Today's free requests")


def test_the_model_is_given_the_clock_and_what_we_hold() -> None:
    told = chat.instructions("Nifty 50: 25,280.40", "Today", "Fear: calm")
    assert "It is " in told and "NSE and BSE: " in told
    assert "Nifty 50: 25,280.40" in told and "Fear: calm" in told


@pytest.mark.parametrize(
    ("question", "whole"),
    [
        ("How are my paper books doing?", True),
        ("which paper book is losing the most", True),
        ("am i up or down today", True),
        ("what do I hold", True),
        ("which data is behind?", True),
        ("what did the agents do today", True),
        ("which sector do my paper books hold the most of?", False),
        ("which stock is held by the most books", False),
        ("how much have the paper books paid in costs so far", False),
        ("how many trades did the paper books do in december", False),
        ("how many paper books are in profit and how many in loss", False),
        ("what is my biggest losing position in rupees", False),
        ("which agent did the most runs today", False),
    ],
)
def test_a_ready_answer_is_given_only_to_the_whole_question(
    monkeypatch: pytest.MonkeyPatch, question: str, whole: bool
) -> None:
    """A word the answer does not take in may be the one that matters (ADR-266)."""
    ours = {f: (lambda _: "OURS") for f in everyday._KNOWN}
    known = {ours[f]: words for f, words in everyday._KNOWN.items()}
    routes_now = tuple((p, ours.get(f, f)) for p, f in everyday._ROUTES)
    monkeypatch.setattr(everyday, "_KNOWN", known)
    monkeypatch.setattr(everyday, "_ROUTES", routes_now)
    assert everyday.direct(question) == ("OURS" if whole else "")
    # With no model to ask, it is still the nearest thing held, and says so.
    assert everyday.held(question) == ("OURS" if whole else f"{everyday.NEAR}\nOURS")


def test_a_price_at_another_time_is_not_the_last_price() -> None:
    assert everyday.direct("how did reliance do over the last 60 sessions") == ""
    assert everyday.direct("what was the price of infosys in 2020") == ""


def test_not_held_with_a_reason_after_it_is_still_no_answer() -> None:
    assert everyday.blank("not held. I looked for the number of paper books running now.")
    assert not everyday.blank("not held: option chains. The nearest held is Nifty, at 25,280.")


def test_a_near_miss_is_kept_from_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def model(*_: Any, held: str, **__: Any) -> chat.Answer:
        seen.append(held)
        raise chat.Refused("quota")

    monkeypatch.setattr(chat, "ask_any", model)
    monkeypatch.setattr(everyday, "direct", lambda _: "")
    for ours in (f"{everyday.NEAR}\nThe books made 2%.", "The books made 2%."):
        monkeypatch.setattr(everyday, "held", lambda _, ours=ours: ours)
        assert ours in _ask("what did the books pay in costs")["text"], "shown when no model can"
    assert seen == ["", "The books made 2%."]
