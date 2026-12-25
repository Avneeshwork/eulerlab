"""The Stop button on the Data page (ADR-258)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from eulerlab import timings
from eulerlab.api import server
from eulerlab.ingest import daily_feed


@pytest.fixture(autouse=True)
def _apart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(timings, "record", lambda *a, **k: None)


def _steps(
    monkeypatch: pytest.MonkeyPatch, *steps: tuple[str, Callable[[], str]]
) -> threading.Event:
    monkeypatch.setattr(daily_feed, "STEPS", steps)
    return threading.Event()


def test_a_download_stops_between_files_and_nothing_follows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files: list[int] = []

    def download() -> str:
        for i in range(100):
            files.append(i)
            if i == 2:
                stop.set()
            try:
                print(f"file {i}")
            except Exception:  # a source that carries on after errors must still stop
                continue
        return "all"

    monkeypatch.setattr(daily_feed, "_mirror", lambda **k: pytest.fail("mirrored"))
    stop = _steps(
        monkeypatch,
        ("first", lambda: "ok"),
        ("files", download),
        ("later", lambda: pytest.fail("ran after Stop")),
    )
    run = daily_feed.refresh(stop=stop)
    assert files == [0, 1, 2]
    assert run.stopped and [s.name for s in run.steps] == ["first"]
    assert run.summary == "stopped after 1 of 3 sources; what landed is kept"


def test_a_table_being_rebuilt_is_finished_first(monkeypatch: pytest.MonkeyPatch) -> None:
    def rebuild() -> str:
        stop.set()
        print("day 1")
        return "rebuilt"

    stop = _steps(monkeypatch, ("price panel", rebuild), ("later", lambda: "no"))
    run = daily_feed.refresh(sync=False, stop=stop)
    assert run.stopped and [(s.name, s.detail) for s in run.steps] == [("price panel", "rebuilt")]


def test_a_stopped_step_does_not_stop_the_next_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def prints() -> str:
        print("file")
        return "done"

    _steps(monkeypatch, ("a", prints))
    gone = threading.Event()
    gone.set()
    assert daily_feed.refresh(sync=False, stop=gone).stopped
    assert daily_feed.refresh(sync=False).summary == "all 1 sources updated"


def test_the_page_can_stop_its_run_and_the_books_are_left_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    began = threading.Event()

    def download() -> str:
        for i in range(2000):
            began.set()
            print(i)
            time.sleep(0.005)
        return "all"

    _steps(monkeypatch, ("files", download), (server.BOOKS_STEP, lambda: pytest.fail("ran")))
    monkeypatch.setattr(server, "JOBS", {})
    assert server.data_feed_stop() == {"ok": False, "error": "no data fetch is running"}
    started = server.data_feed()
    job = server.JOBS[started["job"]]
    assert began.wait(5)
    assert server.data_feed_stop() == {"ok": True, "job": job.id}
    for _ in range(500):
        if job.status == "done":
            break
        time.sleep(0.01)
    assert job.status == "done" and job.result["stopped"] is True
    assert "paper books" not in server.data_feed_plan()["sources"]


def test_a_finished_run_brings_the_books_forward(monkeypatch: pytest.MonkeyPatch) -> None:
    from eulerlab.deploy import autoupdate

    ran: list[str] = []

    def books() -> str:
        ran.append("step")
        return "x"

    _steps(monkeypatch, ("a", lambda: "ok"), (server.BOOKS_STEP, books))
    monkeypatch.setattr(autoupdate, "enabled", lambda: True)
    monkeypatch.setattr(autoupdate, "catch_up_apart", lambda: ran.append("caught up"))
    server._run_feed(server.Job(id="1"), None, mirror=False)
    assert ran == ["caught up"], "not a step of the data run, but done right after it"
    server._run_feed(server.Job(id="2"), [server.BOOKS_STEP], mirror=False)
    assert ran == ["caught up", "step", "caught up"], "Paper trading's own Update button"
