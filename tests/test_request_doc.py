"""An agent's request as a document, and your words with the answer (ADR-295)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml

from eulerlab.agents import controls, inbox
from eulerlab.agents.runtime import Item, Output
from eulerlab.api import agent_routes, request_doc
from eulerlab.validation import ledger

RUN = "20261227T060000Z-abc123"


def _left(root: Path, agent: str, item: Item) -> Path:
    """One finished run of `agent` that left `item` on your desk."""
    folder = root / agent / RUN
    folder.mkdir(parents=True, exist_ok=True)
    out = Output(
        agent=agent,
        run_id=RUN,
        started="2026-12-27T06:00:00+00:00",
        finished="2026-12-27T06:05:00+00:00",
        status="ok",
        summary="one",
        items=[item],
    )
    (folder / "output.json").write_text(out.model_dump_json())
    return folder


def _ask(kind: Any = "proposal", **more: Any) -> Item:
    return Item(**{"id": "x-1", "kind": kind, "title": "do it", "needs_approval": True, **more})


def _doc(
    tmp_path: Path, agent: str, item: Item, git: request_doc.Git = lambda args: ""
) -> request_doc.Document:
    _left(tmp_path / "agents", agent, item)
    return request_doc.build(
        item.id, root=tmp_path / "agents", repo=tmp_path, names=[agent], git=git
    )


def _survivor(tmp_path: Path) -> Item:
    card = tmp_path / "research" / "lab_ideas" / "calm"
    card.mkdir(parents=True)
    (card / "card.yaml").write_text(
        yaml.safe_dump(
            {
                "claim": "Calm stocks beat Nifty.",
                "configurations": [
                    {
                        "shape": "rank_and_hold",
                        "feature": "formula:neg(ts_std(ret(1), 252))",
                        "top_n": 30,
                        "rebalance": 21,
                        "min_turnover": 10_000_000,
                    }
                ],
                "red_flags": ["Not checked on Indian data."],
            }
        )
    )
    (tmp_path / "mandate.yaml").write_text(
        yaml.safe_dump({"mode": "simple", "simple": {"min_full_sample_sharpe": 0.7}})
    )
    return _ask(
        "finding",
        title="calm: 1 configuration(s) survived",
        body="the agent's own words",
        ref="research/lab_ideas/calm/card.yaml",
        data={"card": "calm", "family": "low_volatility", "survivors": 1},
    )


def test_a_strategy_shows_its_idea_results_weak_points_and_the_way_to_the_library(
    tmp_path: Path,
) -> None:
    item = _survivor(tmp_path)
    folder = _left(tmp_path / "agents", "lab", item)
    result = {
        "window": "2015 to 2024",
        "backtests": [
            {
                "survived": True,
                "robust_sharpe": 1.2,
                "annualised": 0.21,
                "max_drawdown": -0.33,
                "excess_sharpe_vs_nifty": 0.4,
                "critical": ["one year carries it"],
            }
        ],
        "curves": [
            {
                "equity": {
                    "days": ["2016-01-01", "2016-12-30", "2017-12-29"],
                    "values": [100, 110, 99],
                }
            }
        ],
    }
    (folder / "calm.json").write_text(json.dumps(result))
    doc = _doc(tmp_path, "lab", item)
    text = doc.markdown
    assert text.startswith("# New strategy: low volatility\n")
    assert "Calm stocks beat Nifty." in text and "`neg(ts_std(ret(1), 252))`" in text
    assert "₹1 crore a day" in text
    assert "| Return a year | +21.0% |" in text and "| Worst fall | -33.0% |" in text
    assert "| 2016 | +10.0% |" in text and "| 2017 | -10.0% |" in text
    assert "- one year carries it" in text and "- Not checked on Indian data." in text
    assert "| 3. Your approval | **Now** |" in text and "| 6. Library | Next |" in text
    assert "a Sharpe of at least 0.7" in text, "the bar is read from the mandate, not written here"
    assert "11:35 IST" in text
    assert doc.approve.startswith("Starts the full test") and "cannot run now" not in text


def test_a_missing_file_is_said_and_a_broken_ledger_is_told_before_you_approve(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = _survivor(tmp_path)
    monkeypatch.setattr(
        ledger, "verify_chain", lambda: ledger.ChainStatus(False, 5, 3, "row 3 does not fit")
    )
    text = _doc(tmp_path, "lab", item).markdown
    assert "The stored results file is missing" in text and "the agent's own words" in text
    assert "**The full test cannot run now.**" in text and "row 3 does not fit" in text


def test_a_rewritten_page_shows_what_changes_and_the_whole_page(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("# A\n\nold line\nsame\n")
    draft = tmp_path / "agents" / "knowledge_keeper" / RUN / "draft-a.md"
    draft.parent.mkdir(parents=True)
    draft.write_text("# A\n\nnew line\nsame, see [b](../b.md)\n")
    item = _ask("draft", ref=str(draft), data={"page": "docs/a.md"})
    doc = _doc(tmp_path, "knowledge_keeper", item)
    assert "-old line" in doc.markdown and "+new line" in doc.markdown
    assert "### A\n\nnew line\nsame, see b" in doc.markdown
    assert doc.next_step.endswith(f"DRAFT={draft}`")


@pytest.mark.parametrize("ref", [".env", "docs/../.env", "/etc/hostname", "docs/link"])
def test_a_request_cannot_point_the_page_at_a_file_outside_its_folders(
    tmp_path: Path, ref: str
) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / ".env").write_text("SECRET=hunter2")
    (tmp_path / "docs" / "link").symlink_to(tmp_path / ".env")
    text = _doc(tmp_path, "knowledge_keeper", _ask("draft", ref=ref)).markdown
    assert "hunter2" not in text and "missing from disk" in text


def test_a_code_change_shows_its_lines_and_never_passes_git_an_option(tmp_path: Path) -> None:
    asked: list[Sequence[str]] = []

    def git(args: Sequence[str]) -> str:
        asked.append(args)
        return "-bad\n+good\n"

    good = _ask(
        ref="agent-fix/1-a",
        data={"fix_id": "1-a"},
        body="Fixed it.\nto merge it: make agent-fix-apply ID=1-a",
    )
    doc = _doc(tmp_path, "engineering", good, git)
    assert "```\n-bad\n+good\n```" in doc.markdown and "ID=1-a" in doc.next_step
    assert asked == [["diff", "HEAD...agent-fix/1-a"]]
    odd = _ask(ref="agent-fix/1 --output=x", body="Fixed it.")
    _doc(tmp_path, "engineering", odd, git)
    assert len(asked) == 1


def test_weights_are_a_table_and_plain_words_keep_every_line(tmp_path: Path) -> None:
    weights = _ask(
        title="weights for 2 promoted strategies",
        body="H-0001: 60.0% (backtest vol 1.3%)\nH-0002 (H-0009): 40.0% (backtest vol 2.0%)\nNot sized: H-0003",
        data={"weights": {"H-0001": 0.6}},
    )
    text = _doc(tmp_path, "portfolio", weights).markdown
    assert "| H-0001 | 60.0% | 1.3% |" in text and "| H-0002 | 40.0% | 2.0% |" in text
    assert "Not sized: H-0003" in text

    alert = _ask(
        "alert",
        title="Needs you",
        body="cause: a | b\nfix: log in\nThen wait.",
        ref="Log in to Kite",
    )
    doc = _doc(tmp_path, "data", alert)
    assert "| Cause | a / b |" in doc.markdown and "Then wait." in doc.markdown
    assert doc.next_step == "Log in to Kite" and "does not fix anything" in doc.approve


def test_your_views_and_next_step_are_kept_and_left_at_the_desk(tmp_path: Path) -> None:
    root = tmp_path / "agents"
    _left(root, "research", _ask("draft"))
    inbox.decide(
        "x-1", "approved", note=" Good idea. ", next_step="Large companies only", root=root
    )
    kept = inbox.decisions(root)["x-1"]
    assert kept.note == "Good idea." and kept.next_step == "Large companies only"
    [note] = controls.state(root).desk("research").notes
    assert "approved by the operator" in note.text and "Good idea." in note.text
    assert "Large companies only" in note.text
    text = request_doc.build("x-1", root=root, repo=tmp_path, git=lambda args: "").markdown
    assert "## Your decision" in text and "Large companies only" in text


def test_a_desk_without_a_model_has_your_words_read_by_its_head(tmp_path: Path) -> None:
    root = tmp_path / "agents"
    _left(root, "portfolio", _ask())
    inbox.decide("x-1", "dismissed", note="Not yet", root=root)
    assert not controls.state(root).desk("portfolio").notes
    [note] = controls.state(root).desk("head_portfolio").notes
    assert note.text.startswith("The portfolio agent's request") and "was dismissed" in note.text
    assert "Not yet" in note.text


def test_an_answer_without_words_leaves_no_note(tmp_path: Path) -> None:
    root = tmp_path / "agents"
    _left(root, "research", _ask("draft"))
    inbox.decide("x-1", "approved", root=root)
    assert not controls.state(root).desk("research").notes


def test_the_route_answers_an_unknown_request_in_words() -> None:
    assert agent_routes.agents_document("nope")["ok"] is False
