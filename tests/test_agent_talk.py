"""Talking with a desk: it answers from its records, and a chat starts nothing (ADR-245)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from eulerlab.agents import controls, log, office, runtime, talk, tasks
from eulerlab.agents.runtime import Context, WorkerResult
from eulerlab.api import office_routes


@pytest.fixture
def ran(tmp_path: Path) -> Path:
    def worker(ctx: Context) -> WorkerResult:
        ctx.step("reading 37 papers on banks")
        return WorkerResult("Read 37 papers, 2 worth a card")

    runtime.run("research", root=tmp_path, worker=worker)
    return tmp_path


def test_the_model_gets_the_desks_records_and_the_talk_is_kept(ran: Path) -> None:
    seen: list[tuple[str, str]] = []

    def model(system: str, user: str) -> str:
        seen.append((system, user))
        return "I read 37 papers today and 2 are worth a card."

    first = talk.ask("research", "What did you find?", ran, asker=model)
    assert first["answer"]["how"] == "model" and "37 papers" in first["answer"]["text"]
    talk.ask("research", "And tomorrow?", ran, asker=model)
    system, user = seen[1]
    assert "Research agent" in system and runtime.SHARED_RULES in system
    assert "Read 37 papers, 2 worth a card" in system and "CEO: What did you find?" in user
    assert [r["by"] for r in talk.history("research", ran)] == ["ceo", "research"] * 2
    assert talk.history("lab", ran) == []


def test_a_figure_the_records_do_not_hold_is_not_passed_on(ran: Path) -> None:
    said = talk.ask("research", "How good is it?", ran, asker=lambda *_: "A Sharpe of 2.41.")
    assert said["answer"]["how"] == "records" and "2.41" in said["why"]
    assert "2.41" not in said["answer"]["text"]
    assert said["answer"]["text"].startswith("I can't answer that right now.")
    about = talk.ask("research", "What did you find last?", ran, asker=lambda *_: "Sharpe 2.41.")
    assert "Read 37 papers" in about["answer"]["text"], "its own work, from its own records"


def test_an_outage_still_gets_the_desks_own_account(ran: Path) -> None:
    def down(*_: str) -> str:
        raise RuntimeError("quota")

    assert "Read 37 papers" in talk.ask("research", "hello", ran, asker=down)["answer"]["text"]
    quiet = talk.ask("operations", "hello", ran, asker=down)
    assert quiet["answer"]["how"] == "records" and "quota" in quiet["why"]
    assert "16:15" in quiet["answer"]["text"]


def test_a_desk_on_fixed_rules_answers_with_the_assistants_model(ran: Path) -> None:
    said = talk.ask(
        "operations", "What is a stop order?", ran, asker=lambda *_: "An order that waits."
    )
    assert said["answer"]["how"] == "model" and said["answer"]["text"] == "An order that waits."


def test_a_question_that_is_not_about_the_desk_never_gets_its_report(ran: Path) -> None:
    def down(*_: str) -> str:
        raise RuntimeError("quota")

    said = talk.ask("research", "Why did gold fall?", ran, asker=down)["answer"]["text"]
    assert "Read 37 papers" not in said and said.startswith("I can't answer that right now.")
    assert "quota" in said


def test_any_desk_knows_whether_the_market_is_open_and_asks_no_model(ran: Path) -> None:
    def never(*_: str) -> str:
        raise AssertionError("a model was asked")

    for desk in ("research", "operations", "lab"):
        said = talk.ask(desk, "Hello, can you tell me is market closed today", ran, asker=never)
        assert "market" in said["answer"]["text"] and said["why"] == ""


def test_nobody_asks_a_model_while_all_staff_are_stopped(ran: Path) -> None:
    controls.stop_all("holiday", ran)
    said = talk.ask("research", "hello", ran, asker=lambda *_: "I was asked")
    assert said["answer"]["how"] == "records" and "stopped" in said["why"]


def test_a_paused_desk_can_still_tell_you_what_it_was_doing(ran: Path) -> None:
    controls.pause("research", "one moment", ran)
    assert talk.ask("research", "why?", ran, asker=lambda *_: "You paused me.")["why"] == ""


def test_chats_have_their_own_allowance(ran: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(talk, "ASKS_A_DAY", 1)
    talk.ask("research", "one", ran, asker=lambda *_: "fine")
    assert "used up" in talk.ask("research", "two", ran, asker=lambda *_: "fine")["why"]
    today = runtime.ist_day(datetime.now(UTC))
    assert log.requests_on("research", today, ran) == 0, "the desk's own requests are untouched"


def test_a_chat_starts_nothing_and_changes_no_task(ran: Path) -> None:
    before = office.desk("research", ran)
    talk.ask("research", "Start a new study now", ran, asker=lambda *_: "I would begin with banks.")
    after = office.desk("research", ran)
    assert after["runs_today"] == before["runs_today"] and after["said"] == before["said"]
    assert tasks.load(ran) == {}
    assert log.verify(ran)[0]


def test_the_page_can_ask_and_can_tell_everyone() -> None:
    asked = office_routes.office_ask(office_routes.Question(desk="operations", text="hello"))
    assert asked["ok"] and office_routes.office_desk("operations")["talk"][-1] == asked["answer"]
    nobody = office_routes.office_ask(office_routes.Question(desk="nobody", text="hello"))
    assert nobody == {"ok": False, "error": "no desk named 'nobody'"}
    told = office_routes.office_control(
        office_routes.Control(action="note", desk="all", reason="Only liquid stocks this week")
    )
    assert told["ok"] and "desks read this" in told["said"]
    assert controls.state().desk("lab").notes[0].text == "Only liquid stocks this week"
    assert not controls.state().desk("operations").notes, "fixed rules cannot read a note"
