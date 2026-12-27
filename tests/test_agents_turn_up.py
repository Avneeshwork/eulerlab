"""Agents that turn up when a model does not (ADR-242): the spend meter, the
backup model, tasks that wait, one row per problem, and clearing stuck tasks.

No test here makes a network call: `anthropic_api.post` and `chat.complete` are
replaced, and the replies have the shape Anthropic documents.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eulerlab.agents import doctor, inbox, runtime, tasks, tidy, work
from eulerlab.agents.runtime import MODEL_DOWN, Context, Item, WorkerResult
from eulerlab.agents.spec import AgentSpec, Effective, all_effective, effective
from eulerlab.agents.workers import engineering, manager, watchdog
from eulerlab.assistant import anthropic_api, chat
from eulerlab.devtools import fixer
from eulerlab.llm import client, spend, usage
from eulerlab.llm.client import LLMConfig, Provider

NOW = datetime(2026, 12, 21, 4, 0, tzinfo=UTC)  # 09:30 IST, a Monday
GROQ = Provider(
    name="groq",
    base_url="https://api.groq.com/openai/v1",
    model="gpt-oss",
    api_key_var="GROQ_API_KEY",
    free=True,
)
HAIKU = Provider(
    name="claude-haiku",
    base_url="https://api.anthropic.com",
    api="anthropic",
    model="claude-haiku-5-5",
    api_key_var="ANTHROPIC_API_KEY",
)
DOWN = chat.Refused("No model could answer; 1 tried. groq: HTTP 503")


@pytest.fixture
def two_models(monkeypatch: pytest.MonkeyPatch) -> LLMConfig:
    config = LLMConfig(
        default="groq", assistant="groq", agent_backup="claude-haiku", providers=[GROQ, HAIKU]
    )
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_value_for_unit_tests")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-value-for-unit-tests")
    monkeypatch.setenv(chat.ZDR_ENV, "1")
    monkeypatch.setattr(client, "load_config", lambda *a, **k: config)
    monkeypatch.setattr(chat, "_LAST_GOOD", [])
    return config


def _reply(**more: Any) -> dict[str, Any]:
    return {
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": "yes"}],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1_000_000, "output_tokens": 100_000},
        **more,
    }


# --- the spend meter ---------------------------------------------------------


@pytest.mark.usefixtures("two_models")
def test_a_paid_request_is_charged_for_the_tokens_it_used(monkeypatch: pytest.MonkeyPatch) -> None:
    # HISTORY 2026-12-24: 63 paid requests were logged as 0 tokens, so the cap saw nothing.
    monkeypatch.setattr(
        anthropic_api, "post", lambda c, p, timeout: anthropic_api.to_chat_body(_reply())
    )
    chat._send(HAIKU, {"messages": []})
    row = usage.rows()[-1]
    assert (row["model"], row["prompt"], row["completion"]) == (
        "claude-haiku-5-5",
        1_000_000,
        100_000,
    )
    assert spend.month_spend_inr(free=frozenset({"groq"})) > 0


def test_each_model_that_ran_is_charged_at_its_own_price() -> None:
    body = anthropic_api.to_chat_body(
        _reply(
            model="claude-opus-4-8",
            usage={
                "input_tokens": 10,
                "output_tokens": 5,
                "iterations": [
                    {"model": "claude-opus-5-5-20261001", "input_tokens": 10, "output_tokens": 1},
                    {
                        "model": "claude-opus-4-8",
                        "input_tokens": 10,
                        "cache_read_input_tokens": 7,
                        "output_tokens": 5,
                    },
                ],
            },
        )
    )
    paid = anthropic_api.charges(body["usage"], "claude-opus-5-5")
    assert [(m, a["prompt_tokens"], a["completion_tokens"]) for m, a in paid] == [
        ("claude-opus-5-5", 10, 1),
        ("claude-opus-4-8", 17, 5),
    ]
    assert body["usage"]["prompt_tokens"] == 27


@pytest.mark.usefixtures("two_models")
def test_a_refusal_is_charged_too(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(c: Provider, p: dict[str, Any], timeout: float) -> dict[str, Any]:
        return anthropic_api.to_chat_body(_reply(stop_reason="refusal", content=[]))

    monkeypatch.setattr(anthropic_api, "post", post)
    with pytest.raises(chat.ModelUnavailable):
        chat._send(HAIKU, {"messages": []})
    assert usage.rows()[-1]["prompt"] == 1_000_000


# --- the backup model --------------------------------------------------------


def _models(monkeypatch: pytest.MonkeyPatch, up: set[str]) -> list[str]:
    asked: list[str] = []

    def complete(system: str, user: str, *, chosen: Provider) -> chat.Answer:
        asked.append(chosen.name)
        if chosen.name not in up:
            raise chat.ModelUnavailable(f"{chosen.name} HTTP 503")
        return chat.Answer("fine", chosen.name, chosen.model, "host")

    monkeypatch.setattr(chat, "complete", complete)
    return asked


def _demo() -> dict[str, Effective]:
    spec = AgentSpec(
        name="demo",
        title="Demo agent",
        job="does one small thing for a test",
        worker="eulerlab.agents.workers.data",
        uses_model=True,
        daily_requests=5,
        provider="groq",
    )
    return {"demo": effective(spec, None)}


def _asks(ctx: Context) -> WorkerResult:
    return WorkerResult(ctx.ask("s", "u"))


@pytest.mark.usefixtures("two_models")
def test_the_backup_answers_when_groq_does_not_and_the_run_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _models(monkeypatch, {"claude-haiku"})
    out = runtime.run("demo", root=tmp_path, agents=_demo(), worker=_asks)
    assert out.status == "ok" and asked == ["groq", "claude-haiku"]
    assert out.model == "claude-haiku"
    assert "groq did not answer; claude-haiku did" in out.notes
    assert chat._LAST_GOOD == [], "a paid answer must not become another caller's fallback"


@pytest.mark.usefixtures("two_models")
def test_the_backup_is_not_asked_once_the_months_budget_is_spent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    usage.record("claude-haiku", "claude-haiku-5-5", {"prompt_tokens": 10**10})
    asked = _models(monkeypatch, {"claude-haiku"})
    out = runtime.run("demo", root=tmp_path, agents=_demo(), worker=_asks)
    assert asked == ["groq"]
    assert out.status == "failed" and runtime.model_was_down(out)


@pytest.mark.usefixtures("two_models")
def test_the_assistant_panel_still_never_falls_back_to_a_paid_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = _models(monkeypatch, {"claude-haiku"})
    with pytest.raises(chat.Refused):
        chat.complete_any("s", "u", name="groq")
    assert asked == ["groq"]


@pytest.mark.usefixtures("two_models")
def test_a_tool_conversation_starts_again_with_the_backup_only_on_an_outage() -> None:
    tried: list[str] = []

    def attempt(error: Exception) -> Any:
        def ask(chosen: Provider) -> str:
            tried.append(chosen.name)
            if chosen.name == "groq":
                raise error
            return "answered"

        return ask

    assert runtime.with_backup("groq", attempt(DOWN)) == "answered"
    assert tried == ["groq", "claude-haiku"]
    tried.clear()
    with pytest.raises(chat.Unanswered):
        runtime.with_backup("groq", attempt(chat.Unanswered("kept asking for data")))
    assert tried == ["groq"]


SMALL = GROQ.model_copy(update={"name": "groq-small", "model": "gpt-oss-small"})


@pytest.fixture
def three_models(two_models: LLMConfig) -> LLMConfig:
    two_models.providers.append(SMALL)
    return two_models


@pytest.mark.usefixtures("three_models")
def test_a_tool_conversation_reaches_the_free_models_when_the_backup_has_no_credit() -> None:
    # 14 December: Sonnet and Haiku had no credit, and the research loop never asked Groq.
    tried: list[str] = []

    def ask(chosen: Provider) -> str:
        tried.append(chosen.name)
        if chosen.name != "groq-small":
            raise chat.Refused(f"{chosen.name}: no")
        return "answered"

    assert runtime.with_backup("groq", ask) == "answered"
    assert tried == ["groq", "claude-haiku", "groq-small"]


@pytest.mark.usefixtures("three_models")
def test_when_nothing_answers_the_first_reason_is_the_one_given() -> None:
    def ask(chosen: Provider) -> str:
        raise chat.Refused(f"{chosen.name} said no")

    with pytest.raises(chat.Refused, match="groq said no"):
        runtime.with_backup("groq", ask)


def _tool_call(name: str) -> dict[str, Any]:
    call = {"id": "c1", "type": "function", "function": {"name": name, "arguments": "{}"}}
    return {"choices": [{"message": {"content": "", "tool_calls": [call]}}]}


class _Box:
    def schemas(self, names: Any = None) -> list[dict[str, Any]]:
        return []

    def call(self, name: str, raw_arguments: str) -> str:
        return "looked up: 42"


@pytest.mark.usefixtures("three_models")
def test_a_loop_refused_halfway_goes_on_with_the_sister_model_and_keeps_its_lookups() -> None:
    sent: list[tuple[str, str]] = []
    said: list[str] = []

    def post(chosen: Provider, payload: dict[str, Any]) -> dict[str, Any]:
        sent.append((chosen.name, payload["model"]))
        if chosen.name == "groq" and len(sent) > 1:
            raise chat.ModelUnavailable("quota used up")
        if len(sent) == 1:
            return _tool_call("figures")
        assert any("looked up: 42" in str(m.get("content")) for m in payload["messages"])
        return {"choices": [{"message": {"content": "42"}}]}

    answer = chat.ask(
        [{"role": "user", "content": "how many?"}],
        chosen=GROQ,
        post=chat.carrying_on(post, said.append),
        toolbox=_Box(),
    )
    assert answer.text == "42"
    assert sent == [("groq", "gpt-oss"), ("groq", "gpt-oss"), ("groq-small", "gpt-oss-small")]
    assert said and "groq-small carries on" in said[0]


@pytest.mark.usefixtures("three_models")
def test_a_paid_loop_is_not_moved_to_another_host_halfway() -> None:
    def post(chosen: Provider, payload: dict[str, Any]) -> dict[str, Any]:
        raise chat.ModelUnavailable(f"{chosen.name} busy")

    with pytest.raises(chat.ModelUnavailable, match="claude-haiku busy"):
        chat.carrying_on(post)(HAIKU, {"messages": []})


def test_tokens_a_day_are_kept_for_you_as_well_as_requests() -> None:
    model = GROQ.model_copy(update={"requests_per_day": 100, "tokens_per_day": 200_000})
    usage.record("groq", "gpt-oss", {"prompt_tokens": 139_000, "completion_tokens": 0})
    with usage.asking("research", "r1"):
        chat.leave_some(model)
    usage.record("groq", "gpt-oss", {"prompt_tokens": 1_000, "completion_tokens": 0})
    with usage.asking("research", "r1"), pytest.raises(chat.KeptForYou, match="140,000 tokens"):
        chat.leave_some(model)
    chat.leave_some(model)  # your own question still goes


@pytest.mark.usefixtures("three_models")
def test_an_agent_out_of_its_share_does_not_switch_the_model_off_for_you(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def complete(system: str, user: str, *, chosen: Provider) -> chat.Answer:
        if usage.agent_run()[0]:
            raise chat.KeptForYou("kept")
        return chat.Answer("fine", chosen.name, chosen.model, "host")

    monkeypatch.setattr(chat, "complete", complete)
    with usage.asking("research", "r1"), pytest.raises(chat.Refused):
        chat.complete_any("s", "u", name="groq")
    assert chat.complete_any("s", "u", name="groq").provider == "groq"


def test_the_committed_backup_is_offered_paid_and_priced() -> None:
    from eulerlab import constitution

    config = client.load_config(Path("config/llm.yaml"))
    assert config.agent_backup is not None
    chosen = config.get(config.agent_backup)
    assert not chosen.free and chosen.model in constitution.load().budget.prices_usd_per_mtok


# --- tasks that wait ---------------------------------------------------------


def _task(root: Path, now: datetime = NOW, **more: Any) -> tasks.Task:
    given: dict[str, Any] = {
        "title": "Fix src/eulerlab/x.py",
        "owner": "engineering",
        "department": "platform",
        "created_by": "doctor",
        "kind": "fix_code",
        "args": {"file": "src/eulerlab/x.py"},
    }
    return tasks.create(**{**given, **more}, root=root, now=now)


def _finish(root: Path, tid: str, status: str, now: datetime) -> tasks.Task:
    tasks.record(tid, "started", "engineering", root=root, now=now)
    data = {"run_id": "r", "run_status": status, "summary": "No model could answer"}
    done = tasks.record(tid, "finished", "engineering", data, root=root, now=now)
    return manager.check(done, "head_platform", root, now)


def test_a_task_waits_longer_each_time_then_needs_you(tmp_path: Path) -> None:
    task, now, gaps = _task(tmp_path), NOW, []
    for _ in range(tasks.MAX_WAITS):
        task = _finish(tmp_path, task.id, MODEL_DOWN, now)
        assert task.status == "assigned" and task.returns == 0
        until = datetime.fromisoformat(task.not_before)
        gaps.append(int((until - now).total_seconds() // 3600))
        now = until
    assert gaps == [1, 4, 12, 24, 24, 24, 24, 24]
    task = _finish(tmp_path, task.id, MODEL_DOWN, now)
    assert task.status == "blocked" and "Groq key" in tasks.last_word(task)
    again = tasks.reopen(task.id, "ceo", "credit added", root=tmp_path, now=now)
    assert again.waits == 0 and again.not_before == ""


def test_the_runner_leaves_a_waiting_task_until_its_time(tmp_path: Path) -> None:
    task = _finish(tmp_path, _task(tmp_path).id, MODEL_DOWN, NOW)
    agents = all_effective(tmp_path)
    known = {task.id: task}
    assert work.runnable(known, agents, "2026-12-21", NOW + timedelta(minutes=59)) == []
    ready = work.runnable(known, agents, "2026-12-21", NOW + timedelta(minutes=61))
    assert [t.id for t in ready] == [task.id]


@pytest.mark.parametrize(
    ("error", "down"),
    [(DOWN, True), (chat.Unanswered("kept asking"), False), (KeyError("turnover"), False)],
)
def test_only_an_unreachable_model_marks_the_run(
    tmp_path: Path, error: Exception, down: bool
) -> None:
    def ask(system: str, user: str, accept: object) -> str:
        raise error

    out = runtime.run("demo", root=tmp_path, agents=_demo(), asker=ask, worker=_asks)
    assert out.status == "failed" and runtime.model_was_down(out) is down


def test_a_fix_no_model_could_try_stays_in_the_queue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doctor.treat(
        [doctor.Problem("code_error", "lab", "r1", "KeyError", file="src/eulerlab/version.py")],
        tmp_path,
    )

    def fix(file: str, error: str, ask: fixer.Ask, **_: object) -> fixer.Attempt:
        ask("system", "user")
        raise AssertionError("the model answered")

    def ask(system: str, user: str, accept: object) -> str:
        raise DOWN

    monkeypatch.setattr(fixer, "fix", fix)
    out = runtime.run("engineering", args={"mode": "fix"}, root=tmp_path, asker=ask, now=NOW)
    assert runtime.model_was_down(out), out.summary
    assert "no model answered" in out.summary
    assert [p.file for p in doctor.queued(tmp_path)] == ["src/eulerlab/version.py"]


def test_the_next_fix_model_is_tried_when_the_first_is_unreachable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    doctor.treat(
        [doctor.Problem("code_error", "lab", "r1", "KeyError", file="src/eulerlab/version.py")],
        tmp_path,
    )
    monkeypatch.setattr(engineering, "models", lambda ctx, size: ["groq", "claude-opus"])
    monkeypatch.setattr(engineering, "_use", lambda ctx, p: setattr(ctx, "model", p))
    ctx = Context(
        agent=all_effective(tmp_path)["engineering"],
        brief="",
        brief_ids=[],
        out_dir=tmp_path,
        root=tmp_path,
        now=NOW,
        budget_left=5,
    )

    def fix(file: str, error: str, ask: fixer.Ask, **_: object) -> fixer.Attempt:
        if ctx.model == "groq":
            raise DOWN
        return fixer.Attempt(id="1", file=file, outcome="checks failed")

    monkeypatch.setattr(fixer, "fix", fix)
    (item,) = engineering.fixes(ctx, limit=3)
    assert MODEL_DOWN not in item.data and doctor.queued(tmp_path) == []


def test_a_fix_task_that_names_no_file_says_it_cannot_be_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One written before tasks had to name their file; a new one is refused at once.
    monkeypatch.setattr(tasks, "REQUIRED_ARGS", {})
    task = _task(tmp_path, created_by="head_platform", title="Add retry logic", args={})
    out = runtime.run("engineering", args={"mode": "fix", "task": task.id}, root=tmp_path, now=NOW)
    assert out.status == "refused" and "names no file" in out.summary


def test_a_dropped_connection_is_not_queued_as_a_bug() -> None:
    out = runtime.Output(
        agent="research",
        run_id="r",
        started=NOW.isoformat(),
        finished=NOW.isoformat(),
        status="failed",
        summary="ConnectionResetError: [Errno 54] Connection reset by peer",
        notes=['File "/a/src/eulerlab/research/paper_search.py", line 205, in fetch'],
    )
    assert [p.kind for p in doctor.examine(out)] == ["offline"]


# --- one row per problem -----------------------------------------------------


def test_the_same_problem_is_one_task_that_says_it_came_up_again(tmp_path: Path) -> None:
    given: dict[str, Any] = {
        "title": "Watchdog: lab run failed",
        "owner": "head_research",
        "department": "research",
        "created_by": "watchdog",
        "root": tmp_path,
    }
    first = tasks.raise_once(**given, key="w|1", detail="KeyError", now=NOW)
    for _ in range(2):  # the second time is a re-run of the same check
        again = tasks.raise_once(**given, key="w|2", detail="KeyError", now=NOW + timedelta(days=1))
    assert again.id == first.id and len(tasks.load(tmp_path)) == 1
    assert [h["event"] for h in again.history] == ["created", "note"]
    tasks.record(first.id, "cancelled", "ceo", root=tmp_path, now=NOW + timedelta(days=2))
    new = tasks.raise_once(**given, key="w|3", now=NOW + timedelta(days=3))
    assert new.id != first.id


def _says(severity: str, key: str = "", title: str = "bars are not updating") -> Any:
    item = Item(kind="alert", title=title, key=key, severity=severity, needs_approval=True)
    return lambda ctx: WorkerResult("said", [item.model_copy()])


def _waiting(root: Path) -> list[dict[str, Any]]:
    return inbox.pending(root, names=["demo"])


def test_the_inbox_shows_a_repeated_alert_once_and_a_decision_covers_every_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def say(day: int, severity: str = "warn") -> None:
        runtime.run(
            "demo",
            root=tmp_path,
            agents=_demo(),
            worker=_says(severity, key="bars", title=f"worded differently {day}"),
            now=NOW + timedelta(days=day),
        )

    for day in range(3):
        say(day)
    (row,) = _waiting(tmp_path)
    assert row["repeats"] == 3 and row["title"] == "worded differently 2"
    assert row["first_at"] < row["at"]

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return NOW + timedelta(days=2, hours=1)

    monkeypatch.setattr(inbox, "datetime", Clock)
    inbox.decide(row["id"], "dismissed", root=tmp_path, names=["demo"])
    assert _waiting(tmp_path) == []
    say(4)
    assert _waiting(tmp_path) == [], "quiet for a week"
    say(5, "critical")
    assert len(_waiting(tmp_path)) == 1, "nothing critical is kept quiet"


def test_two_different_proposals_with_one_title_stay_two_rows() -> None:
    a = Item(kind="proposal", title="fix x.py", data={"branch": "a"})
    b = Item(kind="proposal", title="fix x.py", data={"branch": "b"})
    assert inbox.matter("engineering", a) != inbox.matter("engineering", b)


def test_an_outage_is_one_problem_however_many_agents_it_hit(tmp_path: Path) -> None:
    def ask(system: str, user: str, accept: object) -> str:
        raise DOWN

    for minute in range(3):
        runtime.run(
            "demo",
            root=tmp_path,
            agents=_demo(),
            asker=ask,
            worker=_asks,
            now=NOW + timedelta(minutes=minute),
        )
    problems, _ = watchdog.check_runs(
        _demo(), now=NOW + timedelta(hours=1), root=tmp_path, options={}
    )
    assert [(p.kind, p.severity) for p in problems] == [("model_down", "critical")]
    assert "3 run(s)" in problems[0].body


def test_a_scheduled_run_that_found_no_model_is_run_again_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It belongs to no task, so nothing else would run it again that day."""

    def ask(system: str, user: str, accept: object) -> str:
        raise DOWN

    runtime.run("demo", root=tmp_path, agents=_demo(), asker=ask, worker=_asks, now=NOW)
    again: list[str] = []

    def run(name: str, *, root: Path) -> runtime.Output:
        again.append(name)
        return runtime.outputs("demo", tmp_path, limit=1)[0]

    monkeypatch.setattr(runtime, "run", run)
    agent = _demo()["demo"]
    agent.spec.options["rerun_ok"] = ["demo"]
    ctx = Context(
        agent=agent, brief="", brief_ids=[], out_dir=tmp_path / "w", root=tmp_path, now=NOW
    )
    assert watchdog.remedy(ctx, [])[0] == ["demo"] == again
    late = Context(
        agent=agent, brief="", brief_ids=[], out_dir=tmp_path / "w", root=tmp_path,
        now=NOW + timedelta(days=2),
    )  # fmt: skip
    assert watchdog.remedy(late, [])[0] == []


# --- clearing stuck tasks ----------------------------------------------------


def test_tidy_clears_copies_and_old_checks_and_never_your_own(tmp_path: Path) -> None:
    old = NOW - timedelta(days=20)

    def block(task: tasks.Task, note: str) -> str:
        tasks.record(task.id, "blocked", "head_platform", {"note": note}, root=tmp_path, now=old)
        return task.id

    down = "the run refused: No model could answer"
    head = {"owner": "head_platform", "kind": "", "args": {}}
    copies = [
        block(
            _task(tmp_path, old, title="Data problem: bars", created_by="data", key=k, **head), "x"
        )
        for k in ("1", "2")
    ]
    child = block(
        _task(tmp_path, old, title="Add retries", created_by="head_platform", parent=copies[1]),
        down,
    )
    mine = block(_task(tmp_path, old, title="Mine", created_by="ceo", **head), "needs a decision")
    mine_down = block(_task(tmp_path, old, title="Mine too", created_by="ceo", **head), down)
    fix = block(_task(tmp_path, old), down)
    doctor.treat(
        [doctor.Problem("code_error", "lab", "r", "KeyError", file="src/eulerlab/x.py")], tmp_path
    )

    steps = tidy.plan(tmp_path, NOW)
    assert {s.task: s.do for s in steps} == {
        copies[0]: "cancel",
        copies[1]: "cancel",
        child: "cancel",
        mine: "keep",
        mine_down: "retry",
        fix: "retry",
    }
    assert tasks.load(tmp_path)[fix].status == "blocked", "the plan changes nothing"
    assert tidy.apply(steps, tmp_path, NOW) == 5
    after = tasks.load(tmp_path)
    assert after[fix].status == "assigned" and after[mine].status == "blocked"
    assert [s.do for s in tidy.plan(tmp_path, NOW) if s.do == "cancel"] == []
