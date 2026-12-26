"""The public reader and the budget safeguards (ADR-264). No test makes a network call."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab import constitution, health
from eulerlab.assistant import anthropic_api, chat
from eulerlab.llm import alerts, client, spend, usage
from eulerlab.research import paper_agent, public_reader
from eulerlab.research.paper_search import Candidate

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 21, 4, 0, tzinfo=UTC)
CONFIG = client.load_config(REPO / "config" / "llm.yaml")
HELIUM = CONFIG.get("gemini-helium")
NEMOTRON = CONFIG.get("nvidia-nemotron")
NOTES = "The paper sorts stocks on overnight return and holds to the close. " * 10


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(REPO)
    for name in ("GEMINI_API_KEY", "GROQ_API_KEY", "ANTHROPIC_API_KEY", "NVIDIA_API_SECRET"):
        monkeypatch.setenv(name, "test-value-for-unit-tests")
    monkeypatch.setenv(chat.ZDR_ENV, "1")
    monkeypatch.setattr(client, "load_config", lambda *a, **k: CONFIG)


def _paper() -> Candidate:
    return Candidate(
        source="arxiv",
        source_id="1",
        title="Overnight returns",
        authors=["A. Author"],
        year=2025,
        url="https://arxiv.org/abs/1",
        abstract="An abstract.",
        fetched_at="2026-12-25",
    )


def _answers(monkeypatch: pytest.MonkeyPatch, reply: Any) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    def send(chosen: client.Provider, payload: dict[str, Any]) -> dict[str, Any]:
        sent.append(payload)
        if isinstance(reply, Exception):
            raise reply
        return {"choices": [{"message": {"content": reply}, "finish_reason": "stop"}]}

    monkeypatch.setattr(public_reader, "_send", send)
    return sent


# --- what the reader is sent ----------------------------------------------------


def test_the_request_is_the_paper_and_a_fixed_instruction() -> None:
    body = public_reader.request_for(HELIUM, _paper(), "The body of the paper.")
    assert [m["content"] for m in body["messages"]] == [
        public_reader.INSTRUCTIONS,
        "Title: Overnight returns\nYear: 2025\n\n<<<\nThe body of the paper.\n>>>",
    ]
    assert "eulerlab" not in json.dumps(body).lower()


def test_a_reader_that_is_elsewhere_is_not_used() -> None:
    elsewhere = HELIUM.model_copy(update={"base_url": "https://example.com/v1"})
    said: list[str] = []
    config = CONFIG.model_copy(update={"providers": [elsewhere], "public_reader_backup": None})
    assert public_reader.from_config(said.append, config) is None
    assert "not used" in said[0]


# --- reading ------------------------------------------------------------------


def test_a_spent_allowance_stops_the_asking_and_the_paper_is_still_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _answers(monkeypatch, public_reader.Unread("HTTP 429", stop=True))
    said: list[str] = []
    read = public_reader.from_config(said.append)
    assert read is not None
    assert [read(_paper(), "text"), read(_paper(), "text")] == ["", ""]
    assert [body["model"] for body in sent] == [HELIUM.model, NEMOTRON.model]
    assert len(said) == 2


def test_nemotron_reads_the_paper_when_heliums_day_is_used_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _answers(monkeypatch, NOTES)
    for _ in range(HELIUM.requests_per_day or 0):
        usage.record(HELIUM.name, HELIUM.model, {})
    read = public_reader.from_config(print)
    assert read is not None
    assert read(_paper(), "text") == NOTES.strip()
    assert sent == [public_reader.request_for(NEMOTRON, _paper(), "text")]


def test_nemotron_is_next_after_helium_for_every_hard_agent() -> None:
    from eulerlab.agents.runtime import research_first

    for agent in CONFIG.hard_agents:
        assert research_first(agent, hard=True)[:2] == [HELIUM.name, NEMOTRON.name]


def test_the_days_free_requests_are_not_passed(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = _answers(monkeypatch, NOTES)
    for _ in range(HELIUM.requests_per_day or 0):
        usage.record(HELIUM.name, HELIUM.model, {})
    with pytest.raises(public_reader.Unread, match="free requests"):
        public_reader.notes(HELIUM, _paper(), "text")
    assert sent == []


def test_the_drafting_model_gets_the_notes_or_its_share_of_the_paper() -> None:
    whole = "x" * 40_000
    with_notes = paper_agent._user_message(_paper(), whole[: paper_agent.DRAFT_CHARS], NOTES)
    assert NOTES in with_notes and "xxx" not in with_notes
    assert "by another model" in with_notes
    assert "Full text (first part)" in paper_agent._user_message(_paper(), "x" * 100)


# --- the backup's share of the month ------------------------------------------


def _spend(provider: str, inr: float) -> None:
    entry = CONFIG.get(provider)
    budget = constitution.load().budget
    price = budget.prices_usd_per_mtok[entry.model].input * budget.usd_inr
    tokens = int(inr / price * 1e6) + 1
    usage.record(provider, entry.model, {"input_tokens": tokens}, now=NOW - timedelta(days=1))


def test_the_stronger_models_cannot_use_the_backups_share() -> None:
    _spend("claude-sonnet", 790)
    spend.refuse_if_spent("claude-sonnet", NOW)
    _spend("claude-opus", 15)
    for name in ("claude-sonnet", "claude-opus"):
        with pytest.raises(spend.MonthBudgetSpent, match="kept for the backup"):
            spend.refuse_if_spent(name, NOW)
    spend.refuse_if_spent("claude-haiku", NOW)
    _spend("claude-haiku", 200)
    with pytest.raises(spend.MonthBudgetSpent, match="1,000"):
        spend.refuse_if_spent("claude-haiku", NOW)


# --- the alerts ---------------------------------------------------------------


@pytest.fixture
def told(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sent: list[str] = []
    monkeypatch.setattr(alerts, "tell", sent.append)
    return sent


def test_no_credit_is_said_once_until_a_paid_answer_comes_back(
    told: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise anthropic_api.Refusal("no API credit left", retryable=False, no_credit=True)

    haiku = CONFIG.get("claude-haiku")
    monkeypatch.setattr(anthropic_api, "post", refuse)
    for _ in range(2):
        with pytest.raises(chat.Refused):
            chat._send(haiku, {"messages": []})
    assert len(told) == 1 and "no API credit" in told[0]
    assert health.models(tmp_path)["status"] == "bad"
    monkeypatch.setattr(anthropic_api, "post", lambda *a, **k: {"usage": {}})
    chat._send(haiku, {"messages": []})
    assert alerts.no_credit_since() == "" and health.models(tmp_path)["status"] == "ok"
    alerts.no_credit()
    assert len(told) == 2


def test_the_month_is_mentioned_once_at_80_percent(told: list[str]) -> None:
    _spend("claude-sonnet", 780)
    alerts.paid_answer(NOW)
    assert told == []
    _spend("claude-haiku", 30)
    alerts.paid_answer(NOW)
    alerts.paid_answer(NOW)
    assert len(told) == 1 and "of Rs 1,000" in told[0]


# --- time to answer -----------------------------------------------------------


def test_the_stronger_models_get_longer_and_haiku_does_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waited: dict[str, float] = {}

    def post(chosen: client.Provider, payload: Any, *, timeout: float) -> dict[str, Any]:
        waited[chosen.name] = timeout
        return {"usage": {}}

    monkeypatch.setattr(anthropic_api, "post", post)
    for name in ("claude-opus", "claude-sonnet", "claude-haiku"):
        chat._send(CONFIG.get(name), {"messages": []})
    assert waited == {"claude-opus": 240, "claude-sonnet": 240, "claude-haiku": 60}
