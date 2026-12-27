"""An article by the content agent (ADR-291): your request reaches the model, sources are real, rules hold."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from eulerlab.agents import content_article as article
from eulerlab.agents import content_desk as desk
from eulerlab.agents import content_rules, runtime
from eulerlab.agents.spec import effective, load_specs
from eulerlab.agents.workers import content
from eulerlab.assistant import private
from eulerlab.research.paper_search import Candidate

ASKED = "Write an article on what is our long term strategy, how it select stocks and its backtest report"
NOTE = desk.Story(
    "config/screener.yaml#x",
    "strategy",
    "Stocks on the Move, our long-term strategy",
    (("How it selects stocks", "It looks at the 250 most-traded stocks over 125 sessions."),),
)
PAPERS = [
    Candidate(
        source="library",
        source_id=str(n),
        title=f"Momentum study number {n}",
        authors=["Rao, A."],
        year=2010 + n,
        abstract="Stocks that rose tend to keep rising for some months. " * 4,
        url=f"https://example.org/{n}",
        fetched_at="2026-12-27",
    )
    for n in range(1, 5)
]
PLAN = {
    "title": "A long-term rule that buys what is already climbing",
    "standfirst": "How our long-term strategy picks its stocks, and why we do not fully trust it yet.",
    "takeaways": ["It ranks stocks by trend.", "It checks weekly.", "It has weak years."],
    "sections": [
        {
            "heading": f"Part {n} of the story",
            "job": "Tell the reader how it is done.",
            "sources": [n],
        }
        for n in range(1, 5)
    ],
}


def _prose(seed: int, count: int) -> str:
    """Nonsense in sentences that differ in words and length, so only what a test plants is a fault."""
    chance = random.Random(seed)

    def word() -> str:
        return "".join(chance.choice("bdfglmnprst") + chance.choice("aeiou") for _ in range(3))

    lengths = [4 if i % 2 else 24 + i % 9 for i in range(count * 2)]
    return " ".join(" ".join(word() for _ in range(n)).capitalize() + "." for n in lengths)


def _full(extra: str = "") -> str:
    parts = [
        "# A long-term rule that buys what is already climbing",
        "*How our long-term strategy picks its stocks.*",
        "## In short\n\n- It ranks stocks by trend.\n- It checks weekly.\n- It has weak years.",
        _prose(1, 4),
    ]
    for n in range(1, 5):
        parts += [
            f"## Part {n} of the story",
            _prose(n + 1, 8) + f" Others found much the same [{5 - n}].",
        ]
    parts += [
        "| Step | What it does |\n|---|---|\n| Rank | Finds the steady climbers |",
        "> **An example with made-up numbers.**\n> Say one price goes from 340 to 377 in a straight line.",
        extra,
        "## The bottom line",
        _prose(9, 5),
    ]
    return "\n\n".join(p for p in parts if p)


def _model(edited: str, asked: list[str] | None = None) -> Callable[..., str]:
    def ask(system: str, user: str, accept: Callable[[str], object] | None = None) -> str:
        if asked is not None:
            asked.append(user)
        if '"asks"' in system:
            text = json.dumps(
                {
                    "angle": "What the rule does and why",
                    "asks": ["how it selects"],
                    "notes": [1],
                    "searches": ["momentum stocks"],
                }
            )
        elif '"standfirst"' in system:
            text = json.dumps(PLAN)
        elif "You are the editor" in system:
            text = edited
        else:
            text = "## A part\n\n" + _prose(3, 6)
        if accept is not None:
            accept(text)
        return text

    return ask


def _write(edited: str, asked: list[str] | None = None) -> article.Article:
    return article.write(
        ASKED,
        [NOTE],
        _model(edited, asked),
        voice="v",
        audience="a",
        closing="For education only.",
        today=date(2026, 12, 27),
        search=lambda _: (PAPERS, []),
        stocks=frozenset({"TCS"}),
    )


@pytest.fixture(autouse=True)
def _no_library(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(article, "held_papers", list)


def test_the_request_reaches_every_step_and_the_article_is_dated_with_real_references() -> None:
    asked: list[str] = []
    made = _write(_full(), asked)
    assert len(asked) <= article.REQUESTS and all(ASKED in user for user in asked)
    assert made.notes == [], made.notes
    head, listed = made.text.split("## References")
    assert "\n\n27 December 2026 · " in head and head.startswith("# A long-term rule")
    assert "found much the same [1]" in head, "numbered in the order they are read"
    assert (
        "1. Rao, A. (2014). [Momentum study number 4](https://example.org/4). "
        "Accessed 27 December 2026." in listed
    )
    assert made.text.endswith("*For education only.*")


def test_what_a_rule_refuses_is_taken_out_and_made_up_figures_stay_in_the_example() -> None:
    made = _write(
        _full("It returned 23% a year. TCS led it. We held 4,812 of them. This line may stay here.")
    )
    assert "This line may stay here." in made.text and "from 340 to 377" in made.text
    for gone in ("23%", "TCS", "4,812"):
        assert gone not in made.text
    assert any("taken out" in note for note in made.notes)
    assert content_rules.problems(made.text, "article") == []


def test_a_reference_the_model_invents_never_gets_out() -> None:
    made = _write(_full("A bold claim [9].") + "\n\n## References\n\n1. Nobody (2020). Not real.")
    assert "[9]" not in made.text and "Not real" not in made.text


def test_thin_or_robotic_text_is_named_to_the_editor() -> None:
    text = (
        "# T\n\n"
        + "Moreover, a pivotal day came. "
        + "Volatility means the size of a move here. " * 9
    )
    said = " ".join(article.faults(text, 4))
    for part in (
        "words; it should",
        "fewer than 4",
        "bottom line",
        "no table",
        "chatbot: moreover",
        "only define",
        "same thing twice",
    ):
        assert part in said, part


def test_our_own_notes_are_never_a_published_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    assert article.held_papers()
    assert not [p for p in article.held_papers() if "eulerlab" in " ".join(p.authors).lower()]


def test_hashtags_and_words_from_inside_the_project_are_caught() -> None:
    assert article._undressed("# A title\n\nText.\n\n#Markets #Trends") == "# A title\n\nText."
    text = "# T\n\nI am not registered with SEBI. That is not held here. Once more: SEBI."
    said = " ".join(article.faults(text, 0))
    assert "our insides: not held" in said and "more than once" in said


def test_nothing_it_sends_trips_the_lock_on_accounts() -> None:
    """One note with "live book" in it kept every strong model from writing (2026-12-27)."""
    asked: list[str] = []
    note = desk.Story(
        "docs/x.md", "explainer", "The band", (("In one line", "Where the live book sits."),)
    )

    def ask(system: str, user: str, accept: Callable[[str], object] | None = None) -> str:
        asked.append(f"{system}\n{user}")
        text = _model(_full())(system, user, accept)
        return (
            text
            if text.startswith(("{", "#")) and "{" in text
            else f"{text} My demat account is up. It rose."
        )

    article.write(
        ASKED, [note, NOTE], ask, voice="v", audience="a", closing="",
        today=date(2026, 12, 27), search=lambda _: (PAPERS, []), stocks=frozenset(),
    )  # fmt: skip
    assert len(asked) > 3 and not [a for a in asked if private.about(a)]
    assert "It rose." in asked[-1]


def test_nothing_goes_out_when_too_little_is_left() -> None:
    def lazy(system: str, user: str, accept: Callable[[str], object] | None = None) -> str:
        planned = '"asks"' in system or '"standfirst"' in system
        return _model("no")(system, user, accept) if planned else "Short."

    with pytest.raises(article.Unfit, match="words of it may go out"):
        article.write(
            ASKED,
            [NOTE],
            lazy,
            voice="v",
            audience="a",
            closing="",
            today=date(2026, 12, 27),
            search=lambda _: (PAPERS, []),
        )


def test_our_long_term_strategy_is_the_first_thing_found_and_holds_no_result() -> None:
    models = desk.strategies()
    held = [*models, *content._all_stories()]
    assert content._found(ASKED, held, 12)[0].title == "Stocks on the Move, our long-term strategy"
    facts = models[0].facts()
    assert "1 January 2005 to 29 November 2024" in facts and "half its value" not in facts
    assert "We did not invent the rule" in facts and "Clenow" in facts
    credit = article.sources_for([], None, lambda _: None, credit=models[0].papers)
    assert credit[0].url == "https://github.com/skyte/momentum"
    assert not {s.kind for s in content._all_stories()} & {"strategy"}, "never told unasked"
    for story in models:
        assert content_rules.problems(story.facts(), "article") == []


def _run(root: Path, model: Callable[..., str], **args: str) -> runtime.Output:
    spec = load_specs()["content"]
    spec = spec.model_copy(update={"options": {**spec.options, "papers": []}})
    return runtime.run(
        "content",
        args=dict(args),
        root=root,
        agents={"content": effective(spec, None)},
        asker=model,
        now=datetime(2026, 12, 21, 11, tzinfo=UTC),
    )


def test_an_article_run_keeps_the_request_and_becomes_a_script_in_the_style_you_pick(
    tmp_path: Path,
) -> None:
    out = _run(tmp_path, _model(_full()), form="article", topic=ASKED)
    assert out.status == "ok", out.summary
    draft = desk.drafts(tmp_path)[0]
    assert draft["request"] == ASKED and draft["source"] == "config/screener.yaml"
    assert draft["title"].startswith("Article: A long-term rule")

    script = "[Hook] We buy what climbs.\n\n[Close] Check it weekly."
    asked: list[str] = []

    def writer(_: str, user: str, accept: object = None) -> str:
        asked.append(user)
        return script

    again = _run(tmp_path, writer, draft=draft["id"], form="script", style="stick")
    assert again.status == "ok", again.summary
    assert "Finds the steady climbers" not in asked[0] and "Others found much the same" in asked[0]
    made = next(d for d in desk.drafts(tmp_path) if d["form"] == "script")
    assert made["style"] == "stick" and made["text"] == script
    assert _run(tmp_path, writer, draft="nope", form="script").status == "refused"
    assert _run(tmp_path, writer, draft=draft["id"], form="post").status == "refused"
    assert _run(tmp_path, writer, form="script", style="oil").status == "refused"


def test_no_model_means_no_article_not_a_poor_one(tmp_path: Path) -> None:
    out = _run(tmp_path, lambda *_: "no json here", form="article", topic=ASKED)
    assert out.status == "failed" and not out.items and "could not be read" in out.summary


def test_a_library_summary_says_only_what_its_own_paper_could_know() -> None:
    """A 1996 paper was credited with Indian results for 2002 to 2017 (2026-12-27)."""
    assert article._of_its_day("Drift lasts. India: 2002-2017.", 1996) == "Drift lasts."


def test_an_example_that_lost_a_line_goes_whole_and_the_opening_has_no_heading() -> None:
    text = "One.\n\n> **An example with made-up numbers.**\n> You should buy it now. It adds up to 90.\n\nTwo."
    kept, gone = article.cleaned(text, ["x"], frozenset())
    assert gone and kept == "One.\n\nTwo."
    assert article._undressed("# A title\n\n## Opening\n\nIt starts.") == "# A title\n\nIt starts."
    assert article.LEAK.search("I have been wrong before about an edge.")
