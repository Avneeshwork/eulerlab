"""Stepping in: pause, resume, notes, today's rules, taking over and stopping everyone (ADR-243)."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab.agents import controls, lessons, log, runtime, tasks, work
from eulerlab.agents.runtime import Context, WorkerResult
from eulerlab.agents.spec import AgentSpec, Effective, Skill, all_effective, effective, home
from eulerlab.agents.workers import manager
from eulerlab.api import agent_routes, office_routes

SPEC = AgentSpec(
    name="demo",
    title="Demo agent",
    reports_to="research",
    job="does one small thing for a test",
    worker="eulerlab.agents.workers.data",
    uses_model=True,
    daily_requests=9,
    can_do=[Skill(kind="do_thing", what="does the thing", words=["thing"])],
)
AGENTS: dict[str, Effective] = {"demo": effective(SPEC, None)}


def _steps(out: runtime.Output, root: Path) -> list[str]:
    return [s["text"] for s in runtime.progress(root / out.agent / out.run_id, 100)]


def _three_steps(asked: list[str]) -> Any:
    """A worker that pays for three answers, one per step."""

    def worker(ctx: Context) -> WorkerResult:
        said = []
        for n in (1, 2, 3):
            ctx.step(f"step {n}")
            said.append(ctx.ask("system", f"question {n}"))
        return WorkerResult(" ".join(said))

    return worker


def _pausing_asker(asked: list[str], root: Path, after: int) -> Any:
    """Answers, and pauses the desk while it answers question `after`."""

    def ask(system: str, user: str, accept: Any) -> str:
        asked.append(user)
        if len(asked) == after:
            controls.pause("demo", "let me read this", root)
        return f"answer to {user}"

    return ask


def test_a_paused_run_waits_after_its_step_and_carries_on_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_POLL_S", 0.01)
    asked: list[str] = []
    done: list[runtime.Output] = []

    def go() -> None:
        done.append(
            runtime.run(
                "demo",
                root=tmp_path,
                agents=AGENTS,
                worker=_three_steps(asked),
                asker=_pausing_asker(asked, tmp_path, after=2),
            )
        )

    thread = threading.Thread(target=go)
    thread.start()
    until = time.monotonic() + 10
    while time.monotonic() < until:
        folder = runtime.latest_run_dir("demo", tmp_path)
        if folder and any(s["kind"] == "hold" for s in runtime.progress(folder)):
            break
        time.sleep(0.01)
    time.sleep(0.05)
    assert asked == ["question 1", "question 2"], "it must not go past the step it was on"
    controls.resume("demo", root=tmp_path)
    thread.join(timeout=10)
    (out,) = done
    assert out.status == "ok" and out.requests == 3
    assert asked == ["question 1", "question 2", "question 3"], "nothing asked twice"
    said = _steps(out, tmp_path)
    waiting = next(i for i, s in enumerate(said) if s.startswith("Waiting here"))
    assert "let me read this" in said[waiting] and said[waiting + 1] == "Carrying on from here"


def test_a_long_pause_ends_the_run_and_the_next_one_pays_for_nothing_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)
    asked: list[str] = []
    asker = _pausing_asker(asked, tmp_path, after=2)

    def go() -> runtime.Output:
        return runtime.run(
            "demo", root=tmp_path, agents=AGENTS, worker=_three_steps(asked), asker=asker
        )

    first = go()
    assert first.status == "paused" and first.requests == 2
    barred = go()
    assert barred.status == "skipped" and "you paused this desk" in barred.summary
    controls.resume("demo", root=tmp_path)
    # The refused start above is newer than the paused run, and must not hide it.
    second = go()
    assert second.status == "ok" and second.requests == 1
    assert asked == ["question 1", "question 2", "question 3"]
    assert second.summary == "answer to question 1 answer to question 2 answer to question 3"


def test_other_work_does_not_borrow_a_paused_runs_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)
    asked: list[str] = []
    asker = _pausing_asker(asked, tmp_path, after=1)
    worker = _three_steps(asked)
    runtime.run("demo", root=tmp_path, agents=AGENTS, worker=worker, asker=asker)
    controls.resume("demo", root=tmp_path)
    other = runtime.run(
        "demo", root=tmp_path, agents=AGENTS, worker=worker, asker=asker, args={"topic": "x"}
    )
    assert other.requests == 3


def test_a_stretch_that_must_finish_is_not_cut_in_half(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)
    reached: list[str] = []

    def worker(ctx: Context) -> WorkerResult:
        with ctx.unbroken():
            controls.pause("demo", "", tmp_path)
            ctx.step("spending a trial")
            reached.append("recorded the trial")
            assert ctx.asked_to_stop() == "you paused this desk"
        ctx.step("the next thing")
        reached.append("too far")
        return WorkerResult("done")

    out = runtime.run("demo", root=tmp_path, agents=AGENTS, worker=worker)
    assert out.status == "paused" and reached == ["recorded the trial"]


def test_a_workers_own_error_handling_cannot_swallow_a_pause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)

    def worker(ctx: Context) -> WorkerResult:
        controls.pause("demo", "", tmp_path)
        try:
            ctx.step("next")
        except Exception:
            return WorkerResult("carried on regardless")
        return WorkerResult("carried on")

    assert runtime.run("demo", root=tmp_path, agents=AGENTS, worker=worker).status == "paused"


def test_a_note_is_read_before_the_next_question_and_after_that_every_time(tmp_path: Path) -> None:
    rules: list[str] = []

    def asker(system: str, user: str, accept: Any) -> str:
        rules.append(system)
        if len(rules) == 1:
            controls.note("demo", "look at banks only", tmp_path)
        return "fine"

    out = runtime.run("demo", root=tmp_path, agents=AGENTS, worker=_three_steps([]), asker=asker)
    assert ["look at banks only" in r for r in rules] == [False, True, True]
    (note,) = controls.state(tmp_path).desk("demo").notes
    assert note.run == out.run_id and note.read_at
    assert "Read your note: look at banks only" in _steps(out, tmp_path)
    rules.clear()
    rules.append("a later run")
    runtime.run("demo", root=tmp_path, agents=AGENTS, worker=_three_steps([]), asker=asker)
    assert not any("banks" in r for r in rules[1:]), "a note is for the work it was left on"


def test_a_note_can_be_taken_back_until_it_is_read(tmp_path: Path) -> None:
    left = controls.note("demo", "never mind", tmp_path)
    controls.unsay("demo", left.id, tmp_path)
    assert controls.take_notes("demo", "r1", tmp_path) == []
    with pytest.raises(controls.Refused, match="already read"):
        controls.unsay("demo", left.id, tmp_path)


# --- today only --------------------------------------------------------------------------


def test_a_rule_for_today_tightens_and_ends_at_midnight_ist(tmp_path: Path) -> None:
    specs = {"demo": SPEC}
    evening = datetime(2026, 12, 24, 17, 0, tzinfo=UTC)  # 22:30 IST
    controls.today(
        "demo", reason="quiet day", ceiling=9, daily_requests=2, root=tmp_path, now=evening
    )
    until_midnight = controls.state(tmp_path, evening + timedelta(minutes=89))
    after = controls.state(tmp_path, evening + timedelta(minutes=91))
    assert until_midnight.desk("demo").today is not None and after.desk("demo").today is None

    controls.today("demo", reason="quiet day", ceiling=9, daily_requests=2, root=tmp_path)
    assert all_effective(tmp_path, specs)["demo"].daily_requests == 2
    with pytest.raises(controls.Refused, match="only tighten"):
        controls.today("demo", reason="", ceiling=9, daily_requests=10, root=tmp_path)
    # Even a line written by hand cannot loosen: the lower number wins.
    controls.record("today", "demo", data={**_rule_today(), "daily_requests": 500}, root=tmp_path)
    assert all_effective(tmp_path, specs)["demo"].daily_requests == 9


def _rule_today() -> dict[str, Any]:
    return {"day": runtime.ist_day(datetime.now(UTC)), "off": False, "words": ""}


def test_a_day_off_starts_nothing_and_its_words_reach_the_model(tmp_path: Path) -> None:
    controls.today("demo", reason="holiday", ceiling=9, off=True, root=tmp_path)
    out = runtime.run("demo", root=tmp_path, agents=AGENTS, worker=_three_steps([]))
    assert out.status == "skipped" and "day off" in out.summary
    controls.today_over("demo", tmp_path)
    controls.today("demo", reason="", ceiling=9, words="no small caps", root=tmp_path)
    rules: list[str] = []

    def asker(system: str, user: str, accept: Any) -> str:
        rules.append(system)
        return "fine"

    runtime.run("demo", root=tmp_path, agents=AGENTS, worker=_three_steps([]), asker=asker)
    assert all("for today only:\nno small caps" in r for r in rules)


# --- everyone ----------------------------------------------------------------------------


def test_stop_all_staff_stops_every_desk_and_needs_a_reason(tmp_path: Path) -> None:
    with pytest.raises(controls.Refused, match="say why"):
        controls.stop_all("  ", tmp_path)
    controls.stop_all("going to sleep", tmp_path)
    out = runtime.run("demo", root=tmp_path, agents=AGENTS, worker=_three_steps([]))
    assert out.status == "skipped" and "going to sleep" in out.summary
    assert work.runnable(_task(tmp_path), AGENTS, "2100-01-01", root=tmp_path) == []
    controls.start_all(root=tmp_path)
    assert controls.barred("demo", tmp_path) == ""


def test_lifting_your_stop_does_not_lift_the_guardians_halt(tmp_path: Path) -> None:
    (tmp_path / "HALT").write_text("a protected file changed", encoding="utf-8")
    controls.stop_all("me too", tmp_path)
    controls.start_all(root=tmp_path)
    assert "guardian" in controls.barred("demo", tmp_path)


def test_every_control_is_in_the_hash_chained_log_with_its_reason(tmp_path: Path) -> None:
    controls.pause("demo", "too noisy", tmp_path)
    controls.resume("demo", "fixed", tmp_path)
    entries = [e for e in log.read(tmp_path) if e.kind == "control"]
    assert [(e.detail["action"], e.detail["reason"]) for e in entries] == [
        ("pause", "too noisy"),
        ("resume", "fixed"),
    ]
    assert log.verify(tmp_path)[0]
    with (tmp_path / controls.FILE).open("a", encoding="utf-8") as handle:
        handle.write('{"action": "stop_a')  # a line cut short by a crash
    assert controls.state(tmp_path).stopped is None


# --- tasks -------------------------------------------------------------------------------


def _task(root: Path) -> dict[str, tasks.Task]:
    made = tasks.create(
        title="Do the thing",
        owner="demo",
        department="research",
        created_by="head_research",
        kind="do_thing",
        root=root,
    )
    return {made.id: made}


def test_a_task_whose_run_was_paused_goes_back_in_the_queue_unjudged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)
    (tid,) = _task(tmp_path)

    def worker(ctx: Context) -> WorkerResult:
        controls.pause("demo", "", tmp_path)
        ctx.step("next")
        return WorkerResult("done")

    held = work.run_one(tid, root=tmp_path, agents=AGENTS, worker=worker)
    assert held.status == "assigned" and held.returns == 0 and held.history[-1]["event"] == "held"
    assert work.runnable(tasks.load(tmp_path), AGENTS, "2100-01-01", root=tmp_path) == []
    with pytest.raises(tasks.Refused, match="you paused"):
        work.run_one(tid, root=tmp_path, agents=AGENTS, worker=worker)
    controls.resume("demo", root=tmp_path)
    ready = work.runnable(tasks.load(tmp_path), AGENTS, "2100-01-01", root=tmp_path)
    assert [t.id for t in ready] == [tid]


def test_taking_over_stops_the_run_and_the_task_is_yours_to_finish(tmp_path: Path) -> None:
    (tid,) = _task(tmp_path)

    def worker(ctx: Context) -> WorkerResult:
        tasks.take_over(tid, "I will do this", root=tmp_path)
        ctx.step("next")
        raise AssertionError("the run went on after you took its task")

    mine = work.run_one(tid, root=tmp_path, agents=AGENTS, worker=worker)
    assert mine.owner == "ceo" and mine.status == "assigned" and mine.taken_from == "demo"
    # The desk is free for other work at once.
    assert controls.barred("demo", tmp_path) == ""
    with pytest.raises(tasks.Refused, match="say what you did"):
        tasks.finish_yours(tid, " ", root=tmp_path)
    done = tasks.finish_yours(tid, "Did it by hand", root=tmp_path)
    assert done.status == "closed" and done.summary == "Did it by hand"


def test_a_step_you_did_yourself_lets_its_parent_finish(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    parent = tasks.create(
        title="A bigger job",
        owner="head_research",
        department="research",
        created_by="ceo",
        root=tmp_path,
    )
    step = tasks.create(
        title="One step",
        owner="demo",
        department="research",
        created_by="head_research",
        parent=parent.id,
        kind="do_thing",
        root=tmp_path,
    )
    tasks.take_over(step.id, root=tmp_path)
    assert manager.roll_up("head_research", tmp_path, now) == []
    tasks.finish_yours(step.id, "done by hand", root=tmp_path)
    manager.roll_up("head_research", tmp_path, now)
    assert tasks.load(tmp_path)[parent.id].status == "closed"


def test_a_task_you_hand_back_returns_to_whoever_had_it(tmp_path: Path) -> None:
    (tid,) = _task(tmp_path)
    tasks.take_over(tid, root=tmp_path)
    back = tasks.hand_back(tid, root=tmp_path)
    assert (back.owner, back.status, back.taken_from) == ("demo", "assigned", "")
    head = tasks.create(
        title="Split me",
        owner="head_research",
        department="research",
        created_by="ceo",
        root=tmp_path,
    )
    tasks.take_over(head.id, root=tmp_path)
    assert tasks.hand_back(head.id, root=tmp_path).status == "open", "a head splits open tasks only"


# --- the page's route --------------------------------------------------------------------


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What the page would start, without starting it."""
    keys: list[str] = []

    def background(key: str, job: Any) -> bool:
        keys.append(key)
        return True

    monkeypatch.setattr(agent_routes, "_background", background)
    return keys


def _do(**fields: Any) -> dict[str, Any]:
    return office_routes.office_control(office_routes.Control(**fields))


def test_the_page_can_pause_and_a_run_that_ended_paused_starts_again(
    started: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runtime, "HOLD_MINUTES", 0)

    def worker(ctx: Context) -> WorkerResult:
        _do(action="pause", desk="research", reason="wait")
        ctx.step("next")
        return WorkerResult("done")

    runtime.run("research", worker=worker, args={"topic": "momentum"})
    assert _do(action="pause", desk="research")["error"] == "this desk is already paused"
    assert agent_routes.agent_run("research", agent_routes.RunRequest())["ok"] is False
    said = _do(action="resume", desk="research")
    assert said["said"].startswith("It carries on") and started == ["research"]


def test_resuming_a_run_that_still_waits_starts_no_second_one(started: list[str]) -> None:
    said: list[str] = []

    def worker(ctx: Context) -> WorkerResult:
        _do(action="pause", desk="research", reason="wait")
        said.append(_do(action="resume", desk="research")["said"])
        return WorkerResult("done")

    runtime.run("research", worker=worker)
    assert said == ["It carries on from where it stopped"] and started == []


def test_talking_to_a_desk_with_no_model_is_refused_in_words(started: list[str]) -> None:
    refused = _do(action="note", desk="operations", reason="hello")
    assert refused["ok"] is False and "fixed rules" in refused["error"]
    told = _do(action="note", desk="research", reason="try banks", start=True)
    assert told["ok"] and started == ["research"]


def test_sending_back_a_run_tells_the_desk_why_and_can_teach_it(started: list[str]) -> None:
    out = runtime.run("research", worker=lambda ctx: WorkerResult("three ideas"))
    assert _do(action="send_back", desk="research", run=out.run_id)["ok"] is False
    done = _do(
        action="send_back",
        desk="research",
        run=out.run_id,
        reason="No source for the second idea",
        lesson=True,
    )
    assert done["ok"] and started == ["research"]
    (note,) = controls.state().desk("research").notes
    assert "three ideas" in note.text and "No source" in note.text
    (learned,) = [x for x in lessons.load(home()) if x.source == "operator"]
    assert learned.agents == ("research",)


def test_only_an_owner_may_step_in() -> None:
    from eulerlab import accounts

    path = "/api/agents/office/control"
    assert accounts.allowed("owner", "POST", path) == ""
    assert "owner" in accounts.allowed("researcher", "POST", path)
    assert accounts.allowed("viewer", "GET", "/api/agents/office") == ""


def test_a_paused_run_lends_its_turn_to_the_next_desk() -> None:
    slot = threading.Semaphore(1)
    with controls.in_turn(slot):
        assert not slot.acquire(blocking=False)
        with controls.stepped_aside():
            assert slot.acquire(blocking=False)
            slot.release()
        assert not slot.acquire(blocking=False)
