"""Each new strategy's backtest stops 3 months before its first test (ADR-296)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml

from eulerlab import constitution, forward
from eulerlab.api import request_doc
from eulerlab.deploy import intraday_book
from eulerlab.intraday import rule_engine
from eulerlab.research import experiments, forward_shadow, promote
from eulerlab.strategies.studies import daily_more
from eulerlab.validation import holdout

TESTED = date(2026, 12, 27)
CUT = date(2026, 9, 27)
PERIODS = constitution.load().periods


def _write(root: Path, hid: str, **held: Any) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{hid}.yaml"
    path.write_text(yaml.safe_dump({"id": hid, "source": {"day": "2026-12-26"}, "holdout": held}))
    return path


@pytest.fixture
def own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A card with its own cut, in the folder the code reads cards from."""
    _write(tmp_path / "hypotheses", "H-9001", **constitution.holdout_block(TESTED))
    _write(tmp_path / "hypotheses", "H-9002", starts="2024-12-01", status="unread")
    monkeypatch.chdir(tmp_path)
    return "H-9001"


@pytest.mark.parametrize(
    ("tested", "first"),
    [
        (TESTED, CUT),
        (date(2027, 1, 15), date(2026, 10, 15)),  # across a new year
        (date(2027, 5, 31), date(2027, 2, 28)),  # February has no 31st
        (date(2026, 2, 1), date(2026, 1, 1)),  # never before the forward test the file names
    ],
)
def test_the_forward_test_starts_3_months_before_the_first_test(tested: date, first: date) -> None:
    assert PERIODS.forward_from(tested) == first


def test_the_file_cannot_ask_for_less_than_3_months() -> None:
    raw = PERIODS.model_dump()
    with pytest.raises(ValueError, match="forward_months"):
        constitution.Periods.model_validate({**raw, "forward_months": 2})
    fixed = constitution.Periods.model_validate({**raw, "forward_months": None})
    assert fixed.forward_from(TESTED) == PERIODS.forward_start
    assert fixed.research_end(TESTED) == PERIODS.backtest_end


def test_the_cut_is_written_once_and_an_older_card_has_none(own: str) -> None:
    assert holdout.own_cut(own) == CUT
    assert holdout.own_cut("H-9002") is None and holdout.own_cut("orb_breakout_in") is None


def test_a_card_is_backtested_to_the_day_before_its_cut(
    own: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    ends: list[date] = []
    monkeypatch.setattr(daily_more.Context, "__init__", lambda _, end: ends.append(end))
    rule_engine.card_data(own)
    assert ends == [date(2026, 9, 26)]


def test_no_backtest_is_recorded_inside_the_last_3_months(tmp_path: Path) -> None:
    def record(last: date) -> str:
        return experiments.record(
            purpose="gate",
            fingerprint="abc",
            first=date(2024, 1, 1),
            end=last,
            metrics={},
            now=datetime(2026, 12, 27, 6, tzinfo=UTC),
            path=tmp_path / "e.jsonl",
        )

    assert record(date(2026, 9, 26))
    with pytest.raises(experiments.SealedPeriod, match="forward test"):
        record(CUT)


def test_a_paper_book_starts_on_the_cut_and_an_older_ones_after_today(
    own: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(intraday_book, "holdout_end", lambda: date(2026, 10, 17))
    assert intraday_book.paper_window(own, TESTED) == (CUT, date(2026, 9, 26))
    assert intraday_book.paper_window("H-9002", TESTED) == (
        date(2026, 12, 28),
        date(2026, 10, 17),
    )


def _book(strategy: str) -> Any:
    return SimpleNamespace(
        id="p",
        strategy_id=strategy,
        mode="paper",
        status="active",
        start=CUT,
        created_at="2026-12-28T04:00:00+00:00",
        capital=100.0,
    )


def test_the_3_old_months_show_but_do_not_count_towards_real_money(own: str) -> None:
    days = [date(2026, 9, 28 + n) for n in range(3)] + [date(2026, 12, 28 + n) for n in range(4)]
    state = {"capital": 100.0, "curve": [(d.isoformat(), 100.0 + n) for n, d in enumerate(days)]}
    found = forward.report(_book(own), state, tested_sharpe=1.0, rule={"min_days": 5})
    assert found.live_days == 4 < found.days
    assert found.reasons == ["4 trading days of 5 required"]
    older = forward.report(_book("H-9002"), state, tested_sharpe=1.0, rule={"min_days": 5})
    assert older.live_days == older.days


def test_a_book_opened_after_the_gate_is_forward_testing_though_it_starts_before(own: str) -> None:
    gate = {own: ("PROMOTE", TESTED), "H-9002": ("PROMOTE", TESTED)}
    assert forward.stage(own, gate=gate, deployments=[_book(own)]) == "forward_testing"
    assert forward.stage("H-9002", gate=gate, deployments=[_book("H-9002")]) == "promoted"


def test_the_shadow_never_counts_days_a_card_was_backtested_on(
    own: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def begins(hypothesis: str) -> date:
        return forward_shadow._begins(
            SimpleNamespace(hypothesis=hypothesis),  # type: ignore[arg-type]
            date(2026, 1, 1),
        )

    assert begins(own) == CUT
    assert begins("H-9002") == begins("") == date(2026, 1, 1)


def _stopped(tmp_path: Path, hid: str) -> Path:
    folder = tmp_path / "promote"
    folder.mkdir(exist_ok=True)
    row = {"hypothesis": hid, "item": "i", "card": "c", "verdict": promote.STOPPED}
    (folder / f"{hid}.json").write_text(json.dumps(row))
    return folder


@pytest.mark.parametrize(("status", "starts"), [("unread", "2026-09-26"), ("read", "2025-01-01")])
def test_a_stopped_card_gets_its_own_dates_unless_its_withheld_days_were_read(
    tmp_path: Path, status: str, starts: str
) -> None:
    hyps = tmp_path / "h"
    path = _write(hyps, "H-9003", starts="2025-01-01", status=status)

    def run(_: Sequence[str]) -> tuple[int, str]:
        return 1, "stopped again"

    promote.retry(
        folder=_stopped(tmp_path, "H-9003"), run=run, hypotheses=hyps, ledger=tmp_path / "l.jsonl"
    )
    assert str(yaml.safe_load(path.read_text())["holdout"]["starts"]) == starts


def test_a_stopped_card_with_a_result_in_the_ledger_keeps_its_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _write(tmp_path / "h", "H-9004", starts="2025-01-01", status="unread")
    monkeypatch.setattr(promote, "read_ledger", lambda _: [SimpleNamespace(subject="H-9004")])
    promote._redate("H-9004", tmp_path / "h", tmp_path / "l.jsonl")
    assert "first_tested" not in path.read_text()


def test_the_request_says_which_days_are_which() -> None:
    fresh = request_doc._dates({"id": "PENDING", "holdout": constitution.holdout_block(TESTED)})
    assert "Up to 26 September 2026" in fresh and "From 27 September 2026" in fresh
    old = {
        "id": "PENDING",
        "source": {"day": "2026-12-26"},
        "holdout": {"starts": "2025-01-01", "status": "unread"},
    }
    assert "forward test starts on 26 September 2026" in request_doc._dates(old)
    assert "keeps these dates" in request_doc._dates({**old, "id": "H-0100"})
    assert request_doc._dates({}) == ""
