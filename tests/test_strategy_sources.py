"""Where a strategy came from: links that open, and the note itself (HISTORY, 2026-12-24)."""

from __future__ import annotations

from pathlib import Path

import pytest

from eulerlab.api import research_routes
from eulerlab.research import library, sources


@pytest.fixture(autouse=True)
def folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for name, target, attr in (
        ("notes", sources, "NOTES"),
        ("cards", sources, "CARDS"),
        ("papers", library, "ROOT"),
    ):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(target, attr, tmp_path / name)
    (tmp_path / "notes" / "045-a-note.md").write_text(
        "# 045 — A note\n\nSee https://example.org/a.pdf, and (https://example.org/b).\n"
    )
    return tmp_path


def urls(found: dict[str, object]) -> list[str]:
    return [link["url"] for link in found["links"]]  # type: ignore[attr-defined]


def test_a_note_opens_with_its_own_links_instead_of_a_search() -> None:
    found = sources.of("x", "[paper] research 45; its note lists the sources")
    assert found["note"]["number"] == "045" and found["note"]["title"] == "045 — A note"
    assert urls(found) == ["https://example.org/a.pdf", "https://example.org/b"]


def test_ids_inside_a_citation_become_links() -> None:
    found = sources.of("x", "[paper] Mesfin (2025) arXiv:2501.01234 §3; Raju (2023), SSRN 4587697")
    assert urls(found) == [
        "https://arxiv.org/abs/2501.01234",
        "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4587697",
    ]


def test_a_repository_that_was_deleted_is_not_linked() -> None:
    assert sources.of("x", "abeer555/Trend-Radar `mansfield.py` (GitHub)")["links"] == []


def test_a_card_leads_to_its_paper(folders: Path) -> None:
    library.save(
        library.Paper(
            id="p-one",
            title="A paper",
            year=2020,
            source_url="https://doi.org/10.1/x",
            summary="s",
            trade_idea="t",
            implementation="i",
        )
    )
    (folders / "cards" / "H-0174.yaml").write_text(
        "source:\n  research: autopilot\n  paper: p-one\n"
    )
    found = sources.of("H-0174", "research autopilot")
    assert found["links"] == [{"label": "A paper (2020)", "url": "https://doi.org/10.1/x"}]
    assert found["note"] is None


def test_only_a_bare_citation_falls_back_to_a_search() -> None:
    assert sources.of("x", "Banz (1981)")["links"][0]["label"] == "Search for this paper"
    assert sources.of("x", "Hand-written")["links"] == []


def test_the_route_answers_for_a_real_strategy_and_refuses_another() -> None:
    assert research_routes.strategy_sources("fifty_two_week_high")["links"]
    assert research_routes.strategy_sources("../secrets")["ok"] is False


def test_a_gated_card_offers_no_backtest_and_says_why() -> None:
    """Its button always failed with "unknown strategy"; a real run would read the holdout."""
    from dataclasses import replace

    from eulerlab.api import server
    from eulerlab.strategies import REGISTRY

    card = replace(REGISTRY["momentum_12_1"], id="H-0001")
    assert server._run_blocker(card) == server.GATE_TESTED
    assert server._run_blocker(REGISTRY["momentum_12_1"]) == ""
