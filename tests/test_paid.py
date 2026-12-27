"""The paid-request rules (ADR-292): one Sonnet a run, 50 a month, no waste."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.llm import paid
from eulerlab.llm.client import LLMConfig, Provider

HAIKU = Provider(
    name="claude-haiku",
    base_url="https://api.anthropic.com",
    api="anthropic",
    model="claude-haiku-5-5",
)
SONNET = Provider(
    name="claude-sonnet",
    base_url="https://api.anthropic.com",
    api="anthropic",
    model="claude-sonnet-5-6",
)
GROQ = Provider(
    name="groq",
    base_url="https://api.groq.com/openai/v1",
    model="llama-3.3-70b-versatile",
    api_key_var="GROQ_API_KEY",
    free=True,
)
CONFIG = LLMConfig(
    default="groq",
    providers=[GROQ, HAIKU, SONNET],
    agent_backup="claude-haiku",
    agent_rescue="claude-sonnet",
    agent_rescue_a_month=3,
)
NOW = datetime(2026, 12, 15, 10, tzinfo=UTC)
PAYLOAD = {"messages": [{"role": "user", "content": "fix the test"}]}


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from eulerlab.llm import usage

    monkeypatch.setattr(usage, "LOG", tmp_path / "usage.jsonl")
    monkeypatch.setattr(usage, "agent_run", lambda: ("engineering", "run-1"))
    monkeypatch.setattr(usage, "is_yours", lambda: False)
    monkeypatch.setattr("eulerlab.llm.client.load_config", lambda *a, **kw: CONFIG)
    monkeypatch.setattr(paid, "_log", lambda: tmp_path / "paid_rescues.jsonl")
    monkeypatch.setattr(paid, "_answers", lambda: tmp_path / "paid_answers")
    return tmp_path


def test_free_model_always_allowed(env: Path) -> None:
    assert paid.before(GROQ, PAYLOAD, now=NOW) is None


def test_haiku_allowed_no_limit(env: Path) -> None:
    assert paid.before(HAIKU, PAYLOAD, now=NOW) is None


def test_rescue_allowed_once(env: Path) -> None:
    assert paid.before(SONNET, PAYLOAD, now=NOW) is None


def test_rescue_refused_twice_same_run(env: Path) -> None:
    paid.before(SONNET, PAYLOAD, now=NOW)
    with pytest.raises(paid.NotWorthIt, match="this run has had its one"):
        paid.before(SONNET, PAYLOAD, now=NOW)


def test_rescue_refused_same_request_in_month(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    paid.before(SONNET, PAYLOAD, now=NOW)
    monkeypatch.setattr(usage, "agent_run", lambda: ("autopilot", "run-2"))
    with pytest.raises(paid.NotWorthIt, match="already this month"):
        paid.before(SONNET, PAYLOAD, now=NOW)


def test_rescue_refused_after_limit(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    for i in range(3):
        monkeypatch.setattr(usage, "agent_run", lambda _i=i: (f"agent-{_i}", f"run-{_i}"))
        paid.before(SONNET, {"messages": [{"role": "user", "content": f"q{i}"}]}, now=NOW)
    monkeypatch.setattr(usage, "agent_run", lambda: ("agent-9", "run-9"))
    with pytest.raises(paid.NotWorthIt, match="3 requests are used"):
        paid.before(SONNET, {"messages": [{"role": "user", "content": "q9"}]}, now=NOW)


def test_rescue_refused_for_eval(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    monkeypatch.setattr(usage, "agent_run", lambda: ("eval-skills", "run-1"))
    with pytest.raises(paid.NotWorthIt, match="tests of an agent"):
        paid.before(SONNET, PAYLOAD, now=NOW)


def test_same_answer_reused_within_24h(env: Path) -> None:
    paid.before(HAIKU, PAYLOAD, now=NOW)
    body = {"content": [{"text": "the fix is x"}]}
    paid.after(HAIKU, PAYLOAD, body, now=NOW)
    held = paid.before(HAIKU, PAYLOAD, now=NOW + timedelta(hours=12))
    assert held == body


def test_same_answer_expired_after_24h(env: Path) -> None:
    paid.before(HAIKU, PAYLOAD, now=NOW)
    body = {"content": [{"text": "the fix is x"}]}
    paid.after(HAIKU, PAYLOAD, body, now=NOW)
    held = paid.before(HAIKU, PAYLOAD, now=NOW + timedelta(hours=25))
    assert held is None


def test_month_resets(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    for i in range(3):
        monkeypatch.setattr(usage, "agent_run", lambda _i=i: (f"agent-{_i}", f"run-{_i}"))
        paid.before(SONNET, {"messages": [{"role": "user", "content": f"q{i}"}]}, now=NOW)
    next_month = datetime(2027, 1, 2, 10, tzinfo=UTC)
    monkeypatch.setattr(usage, "agent_run", lambda: ("agent-9", "run-9"))
    assert (
        paid.before(SONNET, {"messages": [{"role": "user", "content": "q9"}]}, now=next_month)
        is None
    )


def test_your_own_question_bypasses(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    monkeypatch.setattr(usage, "is_yours", lambda: True)
    assert paid.before(SONNET, PAYLOAD, now=NOW) is None


def test_unknown_paid_model_refused(env: Path) -> None:
    opus = Provider(
        name="claude-opus",
        base_url="https://api.anthropic.com",
        api="anthropic",
        model="claude-opus-5-5",
    )
    with pytest.raises(paid.NotWorthIt, match="agents do not use claude-opus"):
        paid.before(opus, PAYLOAD, now=NOW)


def test_rescue_left_true_when_available(env: Path) -> None:
    assert paid.rescue_left(NOW)


def test_rescue_left_false_after_limit(env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.llm import usage

    for i in range(3):
        monkeypatch.setattr(usage, "agent_run", lambda _i=i: (f"agent-{_i}", f"run-{_i}"))
        paid.before(SONNET, {"messages": [{"role": "user", "content": f"q{i}"}]}, now=NOW)
    monkeypatch.setattr(usage, "agent_run", lambda: ("agent-9", "run-9"))
    assert not paid.rescue_left(NOW)
