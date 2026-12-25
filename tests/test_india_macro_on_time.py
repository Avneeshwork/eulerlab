"""The release-day job asks for a number when it is out, again if need be, and says when it is late."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from eulerlab.india_macro import dashboard, on_time
from eulerlab.ingest import filelock, mospi, ppac, rbi
from eulerlab.ingest.landing import Landing
from eulerlab.jobs import JOBS
from eulerlab.scheduler import slots
from test_india_macro import Pages, _fetcher, _fixture
from test_india_macro_rbi import PPAC_FIXTURE, FakeRbi

IST = on_time.IST
CPI = "cpi_2024:combined/cpi_general:yoy"
IIP = "iip_2022:general/general:index"
GDP = "nas_2022_gdp:gross_domestic_product:real"
FOREX = "rbi_wss:forex/total:usd_mn"
POWER = "grid_india:all_india/energy_met:mu"


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=IST)


def keys(now: str, held: dict[str, str], **more: object) -> list[str]:
    return [m.key for m in on_time.missing(at(now), held, **more)]  # type: ignore[arg-type]


# --- what is missing, on the dates that were missed ---------------------------------------


def test_november_cpi_is_asked_for_from_four_on_its_day() -> None:
    held = {CPI: "2026-10"}
    assert keys("2026-12-14T15:35", held) == []  # the 12th was a Saturday
    assert keys("2026-12-14T16:05", held) == ["CPI 2026-11"]
    assert keys("2026-12-14T16:05", {CPI: "2026-11"}) == []


def test_september_quarter_gdp_is_asked_for_on_30_november() -> None:
    assert keys("2026-11-30T15:35", {GDP: "2026-06"}) == []
    assert keys("2026-11-30T16:05", {GDP: "2026-06"}) == ["GDP 2026-09"]


def test_the_oldest_missing_number_is_named() -> None:
    (found,) = on_time.missing(at("2026-12-29T10:05"), {IIP: "2026-09"})
    assert found.period == "2026-10" and found.due.date() == date(2026, 11, 30)


def test_rbi_weekly_on_a_holiday_friday_is_asked_for_early_and_due_the_next_session() -> None:
    holidays = frozenset({date(2026, 12, 25)})
    held = {FOREX: "2026-12-11"}
    assert keys("2026-12-25T16:05", held, holidays=holidays) == []
    (found,) = on_time.missing(at("2026-12-25T16:35"), held, holidays=holidays)
    assert found.period == "2026-12-18" and found.due == at("2026-12-28T17:30")


def test_policy_decision_and_a_moved_meeting() -> None:
    held = {"rbi_mpc:policy_repo:pct": "2026-10-07"}
    days = [date(2026, 10, 7), date(2026, 12, 4), date(2027, 2, 5)]
    assert keys("2026-12-04T09:35", held, decisions=days) == []
    assert keys("2026-12-04T10:05", held, decisions=days) == ["RBI policy decision 2026-12-04"]
    assert keys("2026-12-20T10:05", held, decisions=days) == []


def test_daily_power_is_late_after_three_days_not_one() -> None:
    (found,) = on_time.missing(at("2026-12-25T10:05"), {POWER: "2026-12-23"})
    assert found.period == "2026-12-24"
    assert not found.late(at("2026-12-27T23:35")) and found.late(at("2026-12-28T09:05"))


def test_a_series_never_held_is_left_to_the_backfill() -> None:
    assert keys("2026-12-25T10:05", {}) == []


def test_asks_spread_out() -> None:
    (cpi,) = on_time.missing(at("2026-12-14T16:05"), {CPI: "2026-10"})
    last = {cpi.key: at("2026-12-14T23:05").isoformat()}
    assert on_time.to_ask([cpi], last, at("2026-12-14T23:25")) == [cpi]  # six hours from 17:30
    assert on_time.to_ask([cpi], last, at("2026-12-14T23:35")) == []
    assert on_time.to_ask([cpi], last, at("2026-12-15T08:05")) == [cpi]
    gaps = [on_time.pause(cpi.due + timedelta(hours=h), cpi.due) for h in (1, 10, 72, 200)]
    assert gaps == sorted(gaps) and gaps[0] == timedelta(0) and gaps[-1] == timedelta(days=1)


# --- one look ----------------------------------------------------------------------------


def _row(series: str, period: str, known: str) -> str:
    row = {"series": series, "dataset": "cpi", "base": "", "period": period, "value": 5.0}
    row |= {"unit": "%", "event_time": known, "knowledge_time": known, "time_basis": "observed"}
    return json.dumps(row | {"vintage": "first_seen", "source": "t", "landing": "x"}) + "\n"


class World:
    """A store, a source that publishes when told to, and what was sent."""

    def __init__(self, root: Path) -> None:
        self.root, self.published = root, False
        self.calls: list[tuple[str, list[str]]] = []
        self.sent: list[str] = []
        self.code = 0
        root.mkdir()
        self.table = root / "mospi.jsonl"
        self.table.write_text(_row(CPI, "2026-10", "2026-11-12T17:30:00+05:30"))
        on_time.write_state({"swept_at": at("2026-12-13T20:35").isoformat()}, root)

    def run(self, source: str, args: Sequence[str]) -> int:
        self.calls.append((source, list(args)))
        if self.published and source == "mospi":
            known = datetime.now(IST).isoformat()
            with self.table.open("a") as handle:
                handle.write(_row(CPI, "2026-11", known))
        return self.code

    def send(self, text: str) -> bool:
        self.sent.append(text)
        return True

    def look(self, now: str) -> list[str]:
        return on_time.look(
            at(now),
            root=self.root,
            run=self.run,
            send=self.send,
            mirror=lambda trees: 0,
            log=lambda _: None,
        )


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(filelock, "LOCK_DIR", tmp_path / "locks")
    return World(tmp_path / "derived")


def test_nothing_due_asks_nobody(world: World) -> None:
    assert world.look("2026-12-14T12:05") == [] and world.calls == []
    assert on_time.read_state(world.root)["checked_at"].startswith("2026-12-14T12:05")


def test_a_release_is_asked_for_until_it_lands(world: World) -> None:
    world.look("2026-12-14T16:05")
    world.published = True
    world.look("2026-12-14T16:35")
    world.look("2026-12-14T17:05")
    assert world.calls == [("mospi", ["--again", "--only", "cpi_2024"])] * 2
    assert world.sent == []


def test_one_message_the_next_morning(world: World) -> None:
    state = on_time.read_state(world.root)
    for now in ("2026-12-14T16:05", "2026-12-15T08:35", "2026-12-15T09:05", "2026-12-15T11:05"):
        state = on_time.read_state(world.root)
        on_time.write_state(state | {"swept_at": at(now).isoformat()}, world.root)
        world.look(now)
    assert len(world.sent) == 1 and "CPI for 2026-11, due 14 Dec 17:30" in world.sent[0]


def test_the_daily_sweep_asks_everyone_once(world: World) -> None:
    assert world.look("2026-12-14T20:35") == list(on_time.TREES)
    assert ("mospi", ["--again", "--only", "cpi_2024"]) in world.calls
    assert ("mospi", []) in world.calls and ("oea", []) in world.calls
    world.calls.clear()
    world.look("2026-12-14T21:05")
    assert [c[0] for c in world.calls] == ["mospi"]


def test_a_sweep_with_no_network_is_tried_again(world: World) -> None:
    world.code = 1
    world.look("2026-12-14T20:35")
    assert set(on_time.read_state(world.root)["problems"]) == set(on_time.TREES)
    world.code = 0
    assert world.look("2026-12-14T21:05") == list(on_time.TREES)
    assert on_time.read_state(world.root)["problems"] == {}


def test_a_running_feed_is_left_alone(world: World) -> None:
    with filelock.exclusive("feed"):
        assert world.look("2026-12-14T16:05") == []
    assert world.calls == [] and world.look("2026-12-14T16:35") == ["mospi"]


# --- asking twice in a day -----------------------------------------------------------------


def test_the_afternoon_iip_lands_beside_the_morning_one(tmp_path: Path) -> None:
    root, day = tmp_path / "mospi", date(2026, 12, 28)
    old = _fixture("iip_2022_2026-09.json")
    new = old.replace(b"{", b'{"changed": 1, ', 1)

    def ask(body: bytes, again: bool = True) -> int:
        pages = _fetcher(Pages({1: (200, body)}))
        got = mospi.capture(
            pages, Landing(root), today=day, names=["iip_2022"], again=again, log=False
        )
        return got["landed"]

    assert [ask(old, again=False), ask(new, again=False)] == [1, 0]  # the miss this fixes
    assert [ask(old), ask(new), ask(new)] == [0, 1, 0]
    files = sorted(p.name for p in root.rglob("*.jsonl") if p.name != "manifest.jsonl")
    assert files == ["2026-12-28_pages-2.jsonl", "2026-12-28_pages.jsonl"]
    assert Landing(root).verify() == []


def test_ppac_is_asked_again_and_lands_only_a_change(tmp_path: Path) -> None:
    body = PPAC_FIXTURE.read_bytes()
    root, day = tmp_path / "ppac", date(2026, 12, 8)

    def ask(answer: bytes) -> int:
        return ppac.capture(
            lambda u, f: answer, Landing(root), today=day, again=True, log=lambda _: None
        )

    assert ask(body) == 4
    assert ask(body) == 0
    assert ask(body + b"\n") == 1


def test_rbi_finds_a_release_listed_after_the_morning_look(tmp_path: Path) -> None:
    class Morning(FakeRbi):
        def post(self, url: str, form: dict[str, str]) -> bytes:
            super().post(url, form)
            return b"<a href='x?prid=3'>Resolution of the Monetary Policy Committee</a>"

    root, day = tmp_path / "rbi", date(2026, 11, 28)

    def ask(client: FakeRbi, again: bool) -> dict[str, int]:
        return rbi.capture(
            client, Landing(root), today=day, first=(2026, 11), again=again, log=lambda _: None
        )

    assert ask(Morning(), False)["wss"] == 0
    assert ask(FakeRbi(), False)["wss"] == 0
    evening = ask(FakeRbi(), True)
    assert evening["wss"] == 1 and evening["lists"] == 1
    assert ask(FakeRbi(), True)["lists"] == 0
    assert Landing(root).verify() == []


# --- the page and the schedule --------------------------------------------------------------


def test_the_tab_keeps_an_overdue_release(world: World) -> None:
    def tab(now: str) -> list[tuple[str, str, str]]:
        got = dashboard.payload(at(now), root=world.root)
        return [(o["release"], o["period"], o["status"]) for o in got["overdue"]]

    assert tab("2026-12-14T17:00") == []
    assert tab("2026-12-14T18:00") == [("CPI", "2026-11", "waiting")]
    assert tab("2026-12-15T09:00") == [("CPI", "2026-11", "late")]
    world.look("2026-12-15T09:05")
    checks = dashboard.payload(at("2026-12-15T09:10"), root=world.root)["checks"]
    assert checks["at"].startswith("2026-12-15T09:05") and checks["problems"] == []


def test_a_holiday_friday_shows_on_the_next_session(world: World) -> None:
    closed = frozenset({date(2026, 12, 25)})
    due = dashboard.upcoming(at("2026-12-28T10:00"), days=5, root=world.root, holidays=closed)
    weekly = [u["due"][:10] for u in due if u["release"] == "RBI weekly statistics"]
    assert weekly == ["2026-12-28", "2027-01-01"]


def test_the_job_looks_every_half_hour() -> None:
    found = slots(JOBS["economy"], at("2026-12-28T12:00"))
    assert len(found) == 32 and found[0] == at("2026-12-28T08:05")
    assert at("2026-12-28T16:35") in found and found[-1] == at("2026-12-28T23:35")
