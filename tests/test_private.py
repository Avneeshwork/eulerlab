"""What may go to Google and what never does (ADR-269). No test makes a network call."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from eulerlab.agents import runtime
from eulerlab.assistant import chat, figures, private
from eulerlab.deploy import deployments
from eulerlab.llm import client, usage

CONFIG = client.load_config(Path("config/llm.yaml"))
FLASH = CONFIG.get("gemini-flash")
first_choices = chat.first_choices  # before conftest switches it off


@pytest.fixture
def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-value-for-unit-tests")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_value_for_unit_tests")
    monkeypatch.setenv(chat.ZDR_ENV, "1")
    monkeypatch.setattr(client, "load_config", lambda *a, **k: CONFIG)
    monkeypatch.setattr(chat, "first_choices", first_choices)
    monkeypatch.setattr(chat, "_LAST_GOOD", [])


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    opened: list[str] = []

    def urlopen(request: Any, timeout: float) -> Any:
        opened.append(request.full_url)
        raise TimeoutError

    monkeypatch.setattr(chat.urllib.request, "urlopen", urlopen)  # type: ignore[attr-defined]
    return opened


ACCOUNTS = [
    "what is my account balance?",
    "how much margin is free in my Delta account",
    "show my positions",
    "what is my available margin",
    "did my live orders fill?",
    "mera account balance kitna hai",
    "mere khate mein kitna paisa hai",
    "khate mein kitne paise hain",
    "मेरे खाते में कितना पैसा है?",
    "मेरी होल्डिंग दिखाओ",
    "my zerodha password is hunter22",
    "the OTP is 123456",
    "how is the real money book doing",
    "how is my live book doing",
]
OPEN = [
    "what is nifty's PE",
    "which strategy made the most in 2024",
    "how is my paper book doing",
    "show the holdings of the paper book",
    "India's current account deficit",
    "Reliance operating margin last quarter",
    "FII cash selling this month",
    "sabse achhi strategy kaun si hai",
    "निफ्टी आज कितना गिरा?",
    "what does cash balance mean for a company",
    "why did you drop H-0198",
]


@pytest.mark.parametrize("text", ACCOUNTS)
def test_a_question_about_an_account_never_reaches_google(
    text: str, keys: None, no_network: list[str]
) -> None:
    with pytest.raises(chat.KeptBack):
        chat._send(FLASH, {"model": "m", "messages": [{"role": "user", "content": text}]})
    assert no_network == []


@pytest.mark.parametrize("text", OPEN)
def test_everything_else_may_go(text: str) -> None:
    assert private.check({"messages": [{"role": "user", "content": text}]}) == ""


def test_the_standing_instructions_and_lookups_are_not_taken_for_an_account() -> None:
    for system in (chat.SYSTEM, chat.instructions(), figures.ABOUT, runtime.SHARED_RULES):
        assert private.check({"messages": [{"role": "system", "content": system}]}) == ""


@pytest.mark.parametrize(
    "text",
    [
        "live-swing-2026-12-01-ab12cd: 5,00,000",
        '{"mode": "live", "equity": 500000}',
        "swing (live) is halted",
        "1. LIVE · Swing\n   ₹5,00,000",
        "live book swing (₹500,000) fell 2%",
    ],
)
@pytest.mark.parametrize("role", ["system", "tool", "user"])
def test_a_live_book_is_stopped_whoever_put_it_there(role: str, text: str) -> None:
    assert private.check({"messages": [{"role": role, "content": text}]})


def test_an_account_said_earlier_keeps_the_whole_talk_back() -> None:
    talk = [
        {"role": "user", "content": "what is my account balance?"},
        {"role": "assistant", "content": "It is Rs 5,00,000."},
        {"role": "user", "content": "and yesterday?"},
    ]
    assert private.check({"messages": talk})


def test_lookups_for_google_leave_live_books_out(monkeypatch: pytest.MonkeyPatch) -> None:
    def book(mode: str) -> Any:
        return SimpleNamespace(
            id=f"{mode}-x", strategy_id="x", mode=mode, status="active", capital=1.0,
            start=date(2026, 1, 1),
        )  # fmt: skip

    monkeypatch.setattr(deployments, "all_deployments", lambda: [book("paper"), book("live")])
    monkeypatch.setattr(deployments, "read_state", lambda d: {})
    monkeypatch.setattr("eulerlab.deploy.signals.title_of", lambda s: s)
    monkeypatch.setattr(figures, "_BUILT", {})
    sql = "SELECT mode FROM books"
    assert "live" in figures.query(sql)
    with private.withheld():
        assert "live" not in figures.query(sql), "nor from the table kept a moment ago"
    assert "live" in figures.query(sql)


def test_figures_on_an_account_page_stay_here(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deployments, "all_deployments", list)
    assert private.page_facts("Live charts", "BTC 5 lots") == ""
    assert private.page_facts("Books", "Swing: made 4%") == "Swing: made 4%"
    live = SimpleNamespace(mode="live")
    monkeypatch.setattr(deployments, "all_deployments", lambda: [live])
    assert private.page_facts("Books", "Swing: made 4%") == ""
    assert private.page_facts("Library", "Best: 21% a year") == "Best: 21% a year"


# --- who is asked, and in what order ------------------------------------------


def _panel(question: str, refuse: set[str]) -> tuple[chat.Answer, list[str]]:
    asked: list[str] = []

    def post(chosen: client.Provider, payload: dict[str, Any]) -> dict[str, Any]:
        asked.append(chosen.name)
        if chosen.no_accounts and private.check(payload):
            raise chat.KeptBack("account")
        if chosen.name in refuse:
            raise chat.ModelUnavailable("busy")
        return {"choices": [{"message": {"content": "answered"}}]}

    return chat.ask_any([{"role": "user", "content": question}], post=post), asked


@pytest.mark.usefixtures("keys")
def test_gemini_is_asked_first_then_its_sisters_then_groq() -> None:
    assert _panel("nifty PE?", set())[1] == ["gemini-flash"]
    gemini = {"gemini-flash", "gemini-helium", "gemini-lite"}
    answer, asked = _panel("nifty PE?", gemini)
    assert answer.provider == "groq"
    assert asked == ["gemini-flash", "gemini-helium", "gemini-lite", "groq"]


@pytest.mark.usefixtures("keys")
def test_an_account_question_goes_straight_to_groq() -> None:
    answer, asked = _panel("what is my account balance?", set())
    assert answer.provider == "groq" and asked == ["gemini-flash", "groq"]


@pytest.mark.usefixtures("keys")
def test_a_model_whose_day_is_used_up_is_passed_over() -> None:
    for _ in range(FLASH.requests_per_day or 0):
        usage.record(FLASH.name, FLASH.model, {})
    assert [p.name for p in chat.first_choices()] == ["gemini-helium", "gemini-lite"]


@pytest.mark.usefixtures("keys")
def test_agents_reach_gemini_when_groq_cannot_answer() -> None:
    names = [p.name for p in chat._alternatives(CONFIG.get("groq"))]
    assert {"gemini-flash", "gemini-helium", "gemini-lite"} <= set(names)


@pytest.mark.usefixtures("keys")
def test_google_is_refused_without_the_mark_that_keeps_accounts_back() -> None:
    unmarked = FLASH.model_copy(update={"no_accounts": False})
    config = CONFIG.model_copy(update={"providers": [unmarked]})
    with pytest.raises(chat.Refused, match="no_accounts"):
        chat.provider(config, "gemini-flash")
    with pytest.raises(client.LLMUnavailable, match="keeps accounts back"):
        client.complete("s", "u", provider=FLASH)
    google = [p for p in CONFIG.providers if chat.host_of(p) == private.HOST]
    assert len(google) == 3 and all(p.no_accounts for p in google)
