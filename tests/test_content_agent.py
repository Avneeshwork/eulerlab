"""The content agent (ADR-248): what it may not say, what it writes from, and what you can do with a draft."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from eulerlab.agents import content_desk as desk
from eulerlab.agents import content_rules, inbox, runtime
from eulerlab.agents.spec import effective, load_specs
from eulerlab.agents.workers import content
from eulerlab.api import agent_routes as r

STOCKS = frozenset({"RELIANCE", "TCS"})
OPTIONS: dict[str, Any] = load_specs()["content"].options
CLOSING = OPTIONS["closing"]


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("You should buy the dip this week.", "advice"),
        ("Traders should avoid expiry day.", "advice"),
        ("Our target price is near.", "advice"),
        ("A multibagger hides in this list.", "advice"),
        ("Join our Telegram for more.", "advice"),
        ("DM me for the list.", "advice"),
        ("Returns here are guaranteed.", "promises"),
        ("This proven strategy works in any market.", "promises"),
        ("It beats the market.", "promises"),
        ("How to make money in your sleep.", "promises"),
        ("The rule returned 23% last year.", "performance"),
        ("Its Sharpe ratio was 1.8.", "performance"),
        ("It made ₹12,000 a day.", "performance"),
        ("The win rate is 62 percent.", "performance"),
        ("Max drawdown stayed under 8%.", "performance"),
        ("See H-0042 for the rule.", "internal"),
        ("The code is in src/eulerlab/gates.py now.", "internal"),
        ("We call it card_spec inside.", "internal"),
        ("Write to someone@example.com for access.", "private"),
        ("My portfolio is up.", "private"),
        ("Each card trades ₹1 lakh a position.", "private"),
        ("RELIANCE moved first.", "listed stock"),
    ],
)
def test_a_line_that_may_not_go_out_is_named(text: str, why: str) -> None:
    assert any(why in p for p in content_rules.sentence_problems(text, STOCKS)), text


@pytest.mark.parametrize(
    "text",
    [
        "Implied volatility is the move that option prices expect.",
        "NSE closes at 15:30, and the last minute is an auction.",
        "Most ideas we tested lost to their own trading costs.",
        "Market-wide halts come at 10%, 15% and 20% index moves.",
        "We held 11 years of prices and still had a hole on one day.",
        "A good backtest can still be luck.",
        CLOSING,
    ],
)
def test_plain_teaching_passes(text: str) -> None:
    assert content_rules.sentence_problems(text, STOCKS) == []


def test_length_and_invented_numbers_are_caught() -> None:
    assert "post 2 is over 280 characters" in content_rules.problems(
        "Short.\n\n" + "word " * 70, "thread"
    )
    assert "over the 2,800" in content_rules.problems("word " * 700, "post")[0]
    wrong = content_rules.problems("Halts come at 35% moves.", "post", ["Halts come at 10%."])
    assert wrong == ["not in the source: 35%"]
    assert content_rules.problems("10/11 Halts come at 10%.", "thread", ["at 10%."]) == []


PAGE = """# Circuit breakers

**In one line.** Market-wide halts at 10%, 15% and 20% index moves (ADR-9999).

**How to read it.** A stock at its circuit cannot be traded through (the exchange stops it).

**Traps.**
- Rules change, so check the exchange first.
- You should buy before the halt.
- It returned 14% a year.
"""
HISTORY = """# History

## 2026-11-08 — the option feed stopped and nobody saw

Believed: the option data was fresh every day.
True: the job had not run for two weeks, and the page showed only its last line.
A check now compares the last day held with the calendar.

## 2026-10-01 — our best rule was found by luck

Believed: H-0042 worked.
True: it did not work out of sample at all, not even once.
"""


@pytest.fixture
def records(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    base = tmp_path / "repo"
    (base / "docs/METRICS/structure").mkdir(parents=True)
    (base / "docs/METRICS/structure/circuit-breakers.md").write_text(PAGE)
    (base / "docs/HISTORY.md").write_text(HISTORY)
    (base / "config").symlink_to(Path(__file__).parent.parent / "config")
    monkeypatch.chdir(base)
    monkeypatch.setattr("eulerlab.validation.verdicts.promoted", lambda: ["H-0042"])
    monkeypatch.setattr(content_rules, "MASTER", tmp_path / "none.jsonl")
    return base


def test_stories_leave_out_what_may_not_be_said_and_every_passed_rule(records: Path) -> None:
    held = {s.kind: s for s in desk.stories(records, promoted=["H-0042"])}
    assert set(held) == {"explainer", "lesson"}
    facts = held["explainer"].facts()
    assert "ADR" not in facts and "buy" not in facts and "14%" not in facts
    assert "(the exchange stops it)" in facts and "20% index moves" in facts
    assert held["lesson"].title == "The option feed stopped and nobody saw"


def test_every_fixed_draft_from_the_real_records_breaks_no_rule() -> None:
    held = desk.stories(promoted=[])
    assert len(held) > 100
    for story in held:
        for form in desk.FORMS:
            text = desk.template(story, form, CLOSING)
            assert content_rules.problems(text, form, [story.facts(), CLOSING]) == [], story.key
            assert CLOSING in text
            if form in ("script", "long"):
                assert "[Close]" not in desk.template(story, form, "")


def _run(
    tmp_path: Path, model: Callable[..., str] | None = None, hour: int = 11, **args: str
) -> runtime.Output:
    spec = load_specs(Path(__file__).parent.parent / "config/agents")["content"]
    if model is None:
        spec = spec.model_copy(update={"uses_model": False})
    return runtime.run(
        "content",
        args=dict(args),
        root=tmp_path / "agents",
        agents={"content": effective(spec, None)},
        asker=model,
        now=datetime(2026, 12, 21, hour, tzinfo=UTC),  # a Monday: a post that explains
    )


def test_without_a_model_the_week_plan_still_gets_its_draft(records: Path, tmp_path: Path) -> None:
    out = _run(tmp_path)
    assert out.status == "ok", out.summary
    (item,) = out.items
    assert item.kind == "draft" and item.needs_approval and item.data["by"] == "template"
    assert item.data["form"] == "post" and item.data["kind"] == "explainer"
    second = _run(tmp_path, hour=12)
    assert second.items[0].data["story"] != item.data["story"], "a story is told once"
    assert _run(tmp_path, hour=13).status == "skipped", "nothing left to tell"


def test_a_model_draft_is_sent_back_once_then_replaced(records: Path, tmp_path: Path) -> None:
    good = "Markets stop by rule.\n\nThe whole market halts when the index moves 10%, 15% or 20%."
    answers = iter(["The rule returned 23% a year. You should buy.", good])
    asked: list[str] = []

    def model(system: str, user: str, accept: object = None) -> str:
        asked.append(user)
        return next(answers)

    out = _run(tmp_path, model)
    assert out.items[0].body == f"{good}\n\n{CLOSING}" and out.items[0].data["by"] != "template"
    assert "performance figure" in asked[1]

    stubborn = _run(tmp_path, lambda *_: "Guaranteed. It halts at 99%.", topic="circuit halts")
    assert stubborn.items[0].data["by"] == "template" and "99%" not in stubborn.items[0].body
    assert stubborn.requests == 2


def test_a_topic_it_holds_nothing_on_and_a_bad_format_are_refused(
    records: Path, tmp_path: Path
) -> None:
    assert _run(tmp_path, topic="cooking pasta").status == "refused"
    assert _run(tmp_path, form="billboard").status == "refused"
    assert _run(tmp_path, topic="option feed", form="thread").items[0].body.startswith("1/")


def test_the_week_plan_names_a_story_only_for_days_to_come(records: Path, tmp_path: Path) -> None:
    week = content.plan(OPTIONS, date(2026, 12, 22), tmp_path)
    assert week[0]["weekday"] == "monday" and len(week) == 5
    assert week[0]["title"] == "" and week[1]["title"] == "The option feed stopped and nobody saw"
    assert week[3]["title"] == "Circuit breakers", "each story is planned once"
    assert week[4]["title"] == ""
    with pytest.raises(ValidationError):
        content.Options.model_validate({**OPTIONS, "week": {"monday": {"form": "x"}}})


def test_you_can_edit_approve_and_mark_a_draft_as_posted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, records: Path
) -> None:
    from eulerlab.agents import spec

    monkeypatch.setattr(spec, "ROOT", tmp_path / "agents")
    out = _run(tmp_path)
    draft = desk.drafts()[0]
    assert draft["id"] == out.items[0].id and draft["state"] == "waiting" and not draft["edited"]
    edited = r.content_draft_save(draft["id"], r.DraftEdit(text="My words. Guaranteed."))["draft"]
    assert edited["edited"] and edited["text"] == "My words. Guaranteed."
    assert edited["problems"] == ['promises a result: "Guaranteed"']
    inbox.decide(draft["id"], "approved")
    assert desk.drafts()[0]["state"] == "approved"
    assert r.content_draft_save(draft["id"], r.DraftEdit(posted=True))["draft"]["state"] == "posted"
    assert desk.drafts()[0]["text"] == "My words. Guaranteed.", "marking keeps your edit"
    assert r.content_draft_save("nope", r.DraftEdit(posted=True))["ok"] is False
