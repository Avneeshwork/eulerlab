"""Tests for the four agent reliability fixes: backoff, proxy detection, task validation, quality."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.ingest.fetch import (
    Fetcher,
    FetchPolicy,
    Outcome,
    ProxyBlocked,
)

# ---------------------------------------------------------------------------
# Fix 1: Exponential backoff in limits.rest
# ---------------------------------------------------------------------------


def test_rest_escalates_on_consecutive_failures() -> None:
    from eulerlab.llm import client, limits

    config = client.load_config(Path(__file__).resolve().parents[1] / "config" / "llm.yaml")
    model = config.get("gemini-helium")
    t = 1_000_000.0

    def clock() -> float:
        return t

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["resting"]
    assert info["base_s"] == 300.0

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["base_s"] == 600.0

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["base_s"] == 1200.0

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["base_s"] == limits.REST_BACKOFF_CAP


def test_rest_resets_after_expiry() -> None:
    from eulerlab.llm import client, limits

    config = client.load_config(Path(__file__).resolve().parents[1] / "config" / "llm.yaml")
    model = config.get("gemini-helium")
    t = 2_000_000.0

    def clock() -> float:
        return t

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["base_s"] == 300.0

    t += 400.0
    assert not limits.resting(model, now=clock)

    limits.rest(model, 300.0, now=clock)
    info = limits.rest_info(model, now=clock)
    assert info["base_s"] == 300.0


def test_rest_with_reason_records_reason() -> None:
    from eulerlab.llm import client, limits

    config = client.load_config(Path(__file__).resolve().parents[1] / "config" / "llm.yaml")
    model = config.get("gemini-helium")
    t = 3_000_000.0

    def clock() -> float:
        return t

    actual = limits.rest_with_reason(model, 300.0, "ModelUnavailable: server error", now=clock)
    assert actual == 300.0
    info = limits.rest_info(model, now=clock)
    assert info["reason"] == "ModelUnavailable: server error"


# ---------------------------------------------------------------------------
# Fix 2: Proxy detection in fetch
# ---------------------------------------------------------------------------


@dataclass
class FakeTransport:
    script: list[tuple[int, bytes] | Exception]
    calls: list[str] = field(default_factory=list)

    def get(self, url: str, *, timeout: float) -> tuple[int, bytes]:
        self.calls.append(url)
        step = self.script[min(len(self.calls) - 1, len(self.script) - 1)]
        if isinstance(step, Exception):
            raise step
        return step


@dataclass
class Clock:
    now: float = 0.0
    slept: list[float] = field(default_factory=list)

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds

    def time(self) -> float:
        return self.now


def _fetcher(
    script: list[tuple[int, bytes] | Exception], **policy: float | int
) -> tuple[Fetcher, FakeTransport, Clock]:
    transport = FakeTransport(script)
    clock = Clock()
    fetcher = Fetcher(
        transport,
        FetchPolicy(**policy),  # type: ignore[arg-type]
        sleep=clock.sleep,
        clock=clock.time,
    )
    return fetcher, transport, clock


def test_proxy_blocked_returns_failed_without_retrying() -> None:
    fetcher, transport, _ = _fetcher(
        [ProxyBlocked("proxy refused www.nseindia.com (not in network allowlist)")]
    )
    result = fetcher.get("https://www.nseindia.com/api/reports")
    assert result.outcome is Outcome.FAILED
    assert "proxy blocked" in result.detail
    assert "local machine" in result.detail
    assert len(transport.calls) == 1


def test_proxy_block_detected_from_403_body() -> None:
    body = b"[agent-proxy] Host not in allowlist: www.nseindia.com"
    fetcher, transport, _ = _fetcher([(403, body)])
    result = fetcher.get("https://www.nseindia.com/api/reports")
    assert result.outcome is Outcome.FAILED
    assert "proxy blocked" in result.detail
    assert len(transport.calls) == 1


def test_normal_403_is_not_treated_as_proxy() -> None:
    fetcher, _transport, _ = _fetcher([(403, b"Forbidden")])
    result = fetcher.get("https://www.nseindia.com/api/reports")
    assert result.outcome is Outcome.FAILED
    assert "proxy" not in result.detail.lower()


# ---------------------------------------------------------------------------
# Fix 3: Task validation
# ---------------------------------------------------------------------------


def test_fix_code_task_requires_file_arg(tmp_path: Path) -> None:
    from eulerlab.agents import tasks

    with pytest.raises(tasks.Refused, match="fix_code tasks must name the file"):
        tasks.create(
            title="Fix something",
            owner="engineering",
            department="platform",
            created_by="test",
            kind="fix_code",
            args={},
            root=tmp_path,
        )


def test_fix_code_task_with_file_arg_succeeds(tmp_path: Path) -> None:
    from eulerlab.agents import tasks

    task = tasks.create(
        title="Fix myfile.py",
        owner="engineering",
        department="platform",
        created_by="test",
        kind="fix_code",
        args={"file": "src/myfile.py"},
        root=tmp_path,
    )
    assert task.args["file"] == "src/myfile.py"


def test_code_feature_task_requires_feature_arg(tmp_path: Path) -> None:
    from eulerlab.agents import tasks

    with pytest.raises(tasks.Refused, match="code_feature tasks must name the feature"):
        tasks.create(
            title="Code a thing",
            owner="engineering",
            department="platform",
            created_by="test",
            kind="code_feature",
            args={},
            root=tmp_path,
        )


def test_other_kinds_have_no_args_requirement(tmp_path: Path) -> None:
    from eulerlab.agents import tasks

    task = tasks.create(
        title="Research something",
        owner="research",
        department="research",
        created_by="test",
        kind="research_topic",
        args={},
        root=tmp_path,
    )
    assert task.kind == "research_topic"


# ---------------------------------------------------------------------------
# Fix 4: Quality checks
# ---------------------------------------------------------------------------


def test_summary_coherence_check_passes_when_target_mentioned() -> None:
    from eulerlab.agents import tasks
    from eulerlab.agents.workers.manager import _summary_mentions_target

    task = tasks.Task(
        id="T-test1",
        title="Fix auth.py",
        detail="",
        owner="engineering",
        department="platform",
        created_by="doctor",
        created="2026-12-27",
        due="2026-12-27",
        kind="fix_code",
        args={"file": "src/auth.py"},
        summary="Fixed a type error in src/auth.py, added missing return",
    )
    assert _summary_mentions_target(task)


def test_summary_coherence_check_fails_when_target_missing() -> None:
    from eulerlab.agents import tasks
    from eulerlab.agents.workers.manager import _summary_mentions_target

    task = tasks.Task(
        id="T-test2",
        title="Fix auth.py",
        detail="",
        owner="engineering",
        department="platform",
        created_by="doctor",
        created="2026-12-27",
        due="2026-12-27",
        kind="fix_code",
        args={"file": "src/auth.py"},
        summary="Done, everything looks good now",
    )
    assert not _summary_mentions_target(task)


def test_summary_coherence_ignores_non_tracked_kinds() -> None:
    from eulerlab.agents import tasks
    from eulerlab.agents.workers.manager import _summary_mentions_target

    task = tasks.Task(
        id="T-test3",
        title="Run quality checks",
        detail="",
        owner="engineering",
        department="platform",
        created_by="head",
        created="2026-12-27",
        due="2026-12-27",
        kind="quality",
        args={},
        summary="All clean",
    )
    assert _summary_mentions_target(task)


def test_repeat_offender_detected(tmp_path: Path) -> None:
    from eulerlab.agents import tasks
    from eulerlab.agents.workers.manager import _is_repeat_offender

    now = datetime(2026, 12, 27, tzinfo=UTC)
    for i in range(3):
        t = tasks.create(
            title=f"Task {i}",
            owner="engineering",
            department="platform",
            created_by="test",
            kind="quality",
            root=tmp_path,
            now=now + timedelta(minutes=i),
        )
        tasks.record(t.id, "started", "runner", {}, root=tmp_path, now=now + timedelta(minutes=i))
        tasks.record(
            t.id,
            "finished",
            "engineering",
            {"run_id": f"run-{i}", "run_status": "ok", "summary": "done"},
            root=tmp_path,
            now=now + timedelta(minutes=i, seconds=30),
        )
        tasks.record(
            t.id,
            "sent_back",
            "head_platform",
            {"note": "failed: something"},
            root=tmp_path,
            now=now + timedelta(minutes=i, seconds=45),
        )

    result = _is_repeat_offender("engineering", tmp_path)
    assert "engineering" in result
    assert "3" in result


def test_no_repeat_offender_when_some_pass(tmp_path: Path) -> None:
    from eulerlab.agents import tasks
    from eulerlab.agents.workers.manager import _is_repeat_offender

    now = datetime(2026, 12, 27, tzinfo=UTC)
    for i in range(3):
        t = tasks.create(
            title=f"Task {i}",
            owner="engineering",
            department="platform",
            created_by="test",
            kind="quality",
            root=tmp_path,
            now=now + timedelta(minutes=i),
        )
        tasks.record(t.id, "started", "runner", {}, root=tmp_path, now=now + timedelta(minutes=i))
        tasks.record(
            t.id,
            "finished",
            "engineering",
            {"run_id": f"run-{i}", "run_status": "ok", "summary": "done"},
            root=tmp_path,
            now=now + timedelta(minutes=i, seconds=30),
        )
        status: tasks.Event = "accepted" if i == 1 else "sent_back"
        tasks.record(
            t.id,
            status,
            "head_platform",
            {"note": "ok" if status == "accepted" else "failed"},
            root=tmp_path,
            now=now + timedelta(minutes=i, seconds=45),
        )

    result = _is_repeat_offender("engineering", tmp_path)
    assert result == ""
