"""The office shows what the logs say, now and for any moment of a past day (ADR-243)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab.agents import controls, office, org, runtime, tasks
from eulerlab.agents.spec import load_specs
from eulerlab.llm import usage

DAY = datetime(2026, 12, 21, tzinfo=UTC)  # a Monday


def _at(hhmm: str) -> datetime:
    """A time on the replayed day, given in UTC."""
    hour, minute = map(int, hhmm.split(":"))
    return DAY.replace(hour=hour, minute=minute)


def _run(
    root: Path,
    agent: str,
    steps: list[tuple[str, str]],
    finished: str = "",
    status: str = "ok",
    items: list[dict[str, Any]] | None = None,
    data: dict[str, Any] | None = None,
) -> str:
    """Write one run as the runtime would have left it."""
    start = _at(steps[0][0])
    run_id = f"{start.strftime('%Y%m%dT%H%M%SZ')}-0a1b2c"
    folder = root / agent / run_id
    folder.mkdir(parents=True)
    rows = [{"at": _at(t).isoformat(), "kind": "step", "text": text} for t, text in steps]
    (folder / runtime.PROGRESS).write_text(
        "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"
    )
    if finished:
        out = runtime.Output(
            agent=agent,
            run_id=run_id,
            started=start.isoformat(),
            finished=_at(finished).isoformat(),
            status=status,
            summary=f"{agent} said this",
            items=[runtime.Item(**i) for i in items or []],
            data=data or {},
        )
        (folder / "output.json").write_text(out.model_dump_json(), encoding="utf-8")
    return run_id


@pytest.fixture
def day(tmp_path: Path) -> Path:
    """One day: data works 03:20-03:40, research 11:30-12:30 (asks you something),
    the lab from 12:35 and never finishes, the brief fails at 03:41."""
    root = tmp_path / "agents"
    _run(root, "data", [("03:20", "Grading"), ("03:30", "Checking")], "03:40")
    _run(root, "market_brief", [("03:40", "Gathering")], "03:41", "failed")
    _run(
        root,
        "research",
        [("11:30", "Searching"), ("12:00", "Drafting")],
        "12:30",
        items=[
            {"id": "research-1", "kind": "proposal", "title": "Try this", "needs_approval": True}
        ],
    )
    _run(root, "lab", [("12:35", "Testing a card")])
    made = tasks.create(
        title="Papers on low volatility",
        owner="research",
        department="research",
        created_by="head_research",
        kind="find_papers",
        root=root,
        now=_at("11:00"),
    )
    tasks.record(made.id, "started", "work", {}, root=root, now=_at("11:30"))
    tasks.record(made.id, "finished", "research", {"run_status": "ok"}, root=root, now=_at("12:30"))
    tasks.record(
        made.id, "sent_back", "head_research", {"note": "no source"}, root=root, now=_at("12:31")
    )
    return root


def _desks(root: Path, at: datetime) -> dict[str, dict[str, Any]]:
    seen = office.view(root, at)
    return {d["name"]: d for room in seen["rooms"] for d in room["desks"]}


def test_a_replayed_day_shows_each_desk_as_its_log_has_it(day: Path) -> None:
    """The plan's test for this step: at every minute of the day, every desk's state is
    the one its own run folder records."""
    names = list(load_specs())
    for minute in range(0, 24 * 60, 7):
        at = DAY + timedelta(minutes=minute) - timedelta(hours=5, minutes=30)
        shown = _desks(day, at)
        assert set(shown) == set(names)
        for name in names:
            for out in runtime.outputs(name, day):
                began, ended = map(datetime.fromisoformat, (out.started, out.finished))
                if began <= at < ended:
                    steps = runtime.progress(day / name / out.run_id)
                    doing = [s["text"] for s in steps if datetime.fromisoformat(s["at"]) <= at]
                    assert (shown[name]["state"], shown[name]["line"]) == ("working", doing[-1])
                else:
                    assert shown[name]["state"] != "working", (name, at)
    assert _desks(day, _at("03:50"))["market_brief"]["state"] == "problem"
    assert _desks(day, _at("03:50"))["data"]["state"] == "done"
    assert _desks(day, _at("12:32"))["research"]["state"] == "waiting"


def test_a_quiet_run_with_no_output_is_working_then_stopped(day: Path) -> None:
    assert _desks(day, _at("12:40"))["lab"]["state"] == "working"
    gone = _desks(day, _at("13:00"))["lab"]
    assert gone["state"] == "problem" and "without finishing" in gone["line"]


def test_folders_cross_the_room_only_when_a_record_says_so(day: Path) -> None:
    moves = office.view(day, _at("12:32"))["handoffs"]
    said = [(m["from"], m["to"], m["what"]) for m in moves]
    assert said[0] == ("head_research", "research", "given")
    assert sorted(said[1:3]) == [
        ("research", "ceo", "asks you to decide"),
        ("research", "head_research", "handed in for checking"),
    ]
    assert said[3:] == [("head_research", "research", "sent back to be redone")]
    assert len(office.view(day, _at("11:10"))["handoffs"]) == 1
    assert office.view(day, _at("10:00"))["handoffs"] == []


def test_the_replay_shows_your_controls_as_they_stood(day: Path) -> None:
    controls.record("pause", "data", reason="wait", root=day, now=_at("05:00"))
    controls.record("resume", "data", root=day, now=_at("06:00"))
    controls.record("stop_all", reason="lunch", root=day, now=_at("07:00"))
    assert _desks(day, _at("04:59"))["data"]["state"] == "done"
    paused = _desks(day, _at("05:30"))["data"]
    assert paused["state"] == "paused" and "wait" in paused["line"]
    assert _desks(day, _at("06:30"))["data"]["state"] == "done"
    everyone = office.view(day, _at("07:30"))
    assert everyone["stopped"] == "lunch"
    desks = [d for r in everyone["rooms"] for d in r["desks"]]
    assert {d["state"] for d in desks} == {"paused"}
    assert not any(d["seated"] for d in desks), "a chair is filled only while a run is open"


def test_a_desk_that_missed_its_time_says_so(day: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(office, "timetable", lambda d: {"operations": [_at("03:15")]})
    assert _desks(day, _at("03:00"))["operations"]["line"] == "Starts at 08:45"
    late = _desks(day, _at("04:00"))["operations"]
    assert late["state"] == "late" and late["line"] == "Was due at 08:45 and has not started"
    empty = office.view(day.parent / "nobody", _at("04:00"))
    assert empty["nothing_ran"] is True and empty["working"] == 0


def test_the_panel_holds_the_run_its_evidence_and_its_tasks(day: Path) -> None:
    seen = office.desk("research", day, _at("13:00"))
    (run,) = seen["runs"]
    assert run["summary"] == "research said this" and run["items"][0]["title"] == "Try this"
    assert [s["text"] for s in run["steps"]] == ["Searching", "Drafting"]
    (task,) = seen["tasks"]
    assert task["status"] == "assigned" and task["last"] == "no source"
    assert seen["reports_to"] == "head_research"
    before = office.desk("research", day, _at("11:45"))
    assert before["runs"][0]["summary"] == "" and before["runs"][0]["items"] == []
    with pytest.raises(KeyError):
        office.desk("nobody", day)


def test_a_live_run_with_a_pulse_works_however_long_its_step(
    day: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = day / "lab" / "20261221T123500Z-0a1b2c"
    trail = runtime.progress(folder)
    much_later = datetime.now(UTC) + timedelta(hours=1)
    assert office.alive(folder, trail, _at("16:00")) == "stopped", "no pulse: judged by its steps"
    (folder / runtime.PULSE).touch()
    assert office.alive(folder, trail, datetime.now(UTC)) == "working"
    assert office.alive(folder, trail, much_later) == "stopped"


def test_a_real_run_leaves_a_pulse(tmp_path: Path) -> None:
    out = runtime.run("data", root=tmp_path, worker=lambda ctx: runtime.WorkerResult("fine"))
    assert (tmp_path / "data" / out.run_id / runtime.PULSE).exists()


def test_a_replay_knows_the_moments_still_to_come(day: Path) -> None:
    early, late = office.view(day, _at("03:00")), office.view(day, _at("17:00"))
    assert early["marks"] == late["marks"] and len(early["marks"]) > 5
    assert early["marks"] == sorted(early["marks"], key=datetime.fromisoformat)
    assert len(early["handoffs"]) < len(late["handoffs"])


def test_the_line_is_the_step_not_the_model_answering_inside_it(tmp_path: Path) -> None:
    lines: list[tuple[str, bool]] = []

    def worker(ctx: runtime.Context) -> runtime.WorkerResult:
        ctx.step("reading paper 2")
        ctx.ask("system", "is it any good?")
        shown = _desks(tmp_path, datetime.now(UTC))["research"]
        lines.append((shown["line"], shown["seated"]))
        return runtime.WorkerResult("done")

    runtime.run("research", root=tmp_path, worker=worker, asker=lambda *_: "yes")
    assert lines == [("reading paper 2", True)]


def test_the_days_cost_is_by_desk_and_stops_at_the_moment_shown(
    day: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(usage, "LOG", tmp_path / "usage.jsonl")
    for when in ("11:35", "12:10"):
        with usage.asking("research", "r"):
            usage.record("p", "m", {"prompt_tokens": 1000, "completion_tokens": 0}, now=_at(when))
    assert _desks(day, _at("12:00"))["research"]["requests"] == 1
    late = office.view(day, _at("13:00"))
    assert late["requests"] == 2 and late["inr"] > 0


def test_the_fingerprint_moves_when_a_desk_does(day: Path) -> None:
    before = office.fingerprint(day)
    assert office.fingerprint(day) == before
    controls.pause("data", "", day)
    assert office.fingerprint(day) != before


def test_every_agent_has_exactly_one_desk() -> None:
    chart, specs = org.load_org(), load_specs()
    assert org.problems(chart, specs) == []
    fewer = {k: v for k, v in specs.items() if k != "lab"}
    assert "the office has a desk for 'lab', which is not an agent" in org.problems(chart, fewer)
    rooms = [
        r.model_copy(update={"desks": [d for d in r.desks if d != "lab"]}) for r in chart.office
    ]
    seatless = chart.model_copy(update={"office": rooms})
    assert "agent 'lab' has no desk in the office" in org.problems(seatless, specs)


def test_the_timetable_knows_the_autopilots_own_command() -> None:
    assert "autopilot" in office.timetable(date(2026, 12, 21))
