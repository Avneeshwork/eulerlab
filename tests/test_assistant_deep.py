"""A hard question is looked up by the light model and thought through by the strongest (ADR-289)."""

from __future__ import annotations

from typing import Any

import pytest

from eulerlab.assistant import chat, deep, tools
from eulerlab.llm import client


@pytest.mark.parametrize(
    "question",
    [
        "Why did Nifty fall this week?",
        "Compare TCS and Infosys",
        "should i keep the momentum book",
        "nifty kyu gira",
        "रिलायंस क्यों गिरा",
        "How do I fix the engineering agent?",
    ],
)
def test_a_question_that_needs_thought_is_noticed(question: str) -> None:
    assert deep.hard(question)


@pytest.mark.parametrize(
    "question", ["TCS price", "what did nifty close at yesterday?", "tcs ka bhav kya hai", "hello"]
)
def test_an_everyday_question_stays_quick(question: str) -> None:
    assert not deep.hard(question)


def _one(name: str, a_day: int, *, private: bool = True) -> client.Provider:
    return client.Provider(
        name=name, base_url="http://localhost:1/v1", model=f"{name}-1", no_accounts=private,
        requests_per_day=a_day, free=True, max_tokens=100,
    )  # fmt: skip


LIGHT, FLASH, STRONG = _one("light", 500), _one("flash", 20), _one("strong", 20)


def _asked(
    monkeypatch: pytest.MonkeyPatch, final: str | Exception, question: str = "Why did it fall?", **how: Any
) -> tuple[str, list[tuple[str, str]]]:  # fmt: skip
    monkeypatch.setattr(
        chat, "first_choices", lambda hard=False: [*([STRONG] if hard else []), FLASH, LIGHT]
    )
    monkeypatch.setattr(chat, "provider", lambda *a, **k: LIGHT)
    monkeypatch.setattr(tools, "call", lambda name, arguments: "close 101.5")
    seen: list[tuple[str, str]] = []

    def post(chosen: client.Provider, payload: dict[str, Any]) -> dict[str, Any]:
        seen.append((chosen.name, payload["messages"][0]["content"]))
        if chosen.name == "strong":
            if isinstance(final, Exception):
                raise final
            return {"choices": [{"message": {"content": final}}]}
        if payload.get("tools") and payload["messages"][-1]["role"] != "tool":
            call = {"id": "1", "function": {"name": "figures", "arguments": "{}"}}
            return {"choices": [{"message": {"tool_calls": [call]}}]}
        return {"choices": [{"message": {"content": f"{chosen.name}: 101.5"}}]}

    answer = chat.ask_any([{"role": "user", "content": question}], post=post, **how)
    return answer.text, seen


def test_the_light_model_collects_and_the_strong_one_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said, seen = _asked(monkeypatch, "It fell to 101.5 because of X.")
    assert said == "It fell to 101.5 because of X."
    assert [name for name, _ in seen] == ["light", "light", "strong"]
    assert "close 101.5" in seen[-1][1] and "light: 101.5" in seen[-1][1]


def test_a_figure_nobody_looked_up_does_not_replace_the_first_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _asked(monkeypatch, "It fell 47.25% to 88.3.")[0] == "light: 101.5"


def test_a_strong_model_that_is_down_is_passed_over(monkeypatch: pytest.MonkeyPatch) -> None:
    said, seen = _asked(monkeypatch, chat.ModelUnavailable("busy"))
    assert said == "light: 101.5"
    # The stand-in has requests to spare, so it looks up what was missed.
    assert [n for n, _ in seen] == ["light", "light", "strong", "light", "light"]


def test_a_plain_question_is_only_checked_and_a_spoken_one_not_even_that(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The light model only checks what the other one wrote.
    seen = [n for n, _ in _asked(monkeypatch, "x", "TCS price")[1]]
    assert seen == ["flash", "flash", "light"]
    assert {n for n, _ in _asked(monkeypatch, "x", quick=True)[1]} == {"light"}


def test_an_answer_from_a_model_that_may_see_accounts_goes_no_further(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(chat, "first_choices", lambda hard=False: [STRONG, LIGHT])
    draft = chat.Answer("Your account holds X.", "groq", "gpt", "api.groq.com", [], ["X"])

    def never(*_: Any) -> dict[str, Any]:
        raise AssertionError("sent")

    turns = [{"role": "user", "content": "why?"}]
    assert chat._thought_through(turns, never, "why?", draft, lambda c, more: more) is draft


def _checked(
    monkeypatch: pytest.MonkeyPatch, verdict: str, second: str = "right: 101.5"
) -> tuple[str, list[str]]:
    monkeypatch.setattr(chat, "first_choices", lambda hard=False: [LIGHT, FLASH])
    monkeypatch.setattr(chat, "provider", lambda *a, **k: LIGHT)
    monkeypatch.setattr(tools, "call", lambda name, arguments: "close 101.5")
    steps: list[str] = []

    def post(chosen: client.Provider, payload: dict[str, Any]) -> dict[str, Any]:
        told = payload["messages"][0]["content"]
        if told.startswith(deep.CHECK[:40]):
            assert "SELECT 1" in told and "close 101.5" in told and "wrong: 101.5" in told
            steps.append("check")
            return {"choices": [{"message": {"content": verdict}}]}
        if "found wrong" in told:
            steps.append("again")
            return {"choices": [{"message": {"content": second}}]}
        steps.append("first")
        if payload["messages"][-1]["role"] != "tool":
            call = {"id": "1", "function": {"name": "figures", "arguments": "SELECT 1"}}
            return {"choices": [{"message": {"tool_calls": [call]}}]}
        return {"choices": [{"message": {"content": "wrong: 101.5"}}]}

    answer = chat.ask_any([{"role": "user", "content": "TCS close"}], post=post)
    return answer.text, steps


def test_an_answer_found_wrong_is_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    said, steps = _checked(monkeypatch, "WRONG: the filter is missing.")
    assert said == "right: 101.5" and steps == ["first", "first", "check", "again"]


def test_a_right_answer_or_a_muddled_check_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    for verdict in ("OK", "It looks wrong to me", ""):
        assert _checked(monkeypatch, verdict) == ("wrong: 101.5", ["first", "first", "check"])


def test_a_second_answer_with_a_made_up_figure_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _checked(monkeypatch, "WRONG: no.", "It is 99.75.")[0] == "wrong: 101.5"
