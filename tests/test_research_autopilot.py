"""The research autopilot (ADR-150): the rule engine, the card writer and the loop.

Synthetic sessions, so each rule's events and each step of the loop are pinned
without market data. The engine's match with research 176's published numbers
needs the real panel and takes about three minutes: `make rule-engine-check`
(or RULE_ENGINE_REPRO=1 for the test at the bottom).
"""

from __future__ import annotations

import contextlib
import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from eulerlab.agents.workers import autopilot as writer
from eulerlab.intraday import rule_engine as engine
from eulerlab.research import novelty
from eulerlab.strategies.studies import daily_universe as du

# --- synthetic data ---------------------------------------------------------------------


def _sessions(n: int, start: date = date(2022, 1, 3)) -> list[date]:
    out: list[date] = []
    day = start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def _data(
    closes: dict[str, list[float]],
    opens: dict[str, list[float]] | None = None,
    *,
    delivery: dict[str, dict[date, float]] | None = None,
    buys: dict[str, dict[date, float]] | None = None,
) -> engine.Data:
    n = len(next(iter(closes.values())))
    sessions = _sessions(n)
    data = object.__new__(engine.Data)
    data.panel = {
        s: {d: du.Bar((opens or {}).get(s, c)[i], c[i], 1e9) for i, d in enumerate(sessions)}
        for s, c in closes.items()
    }
    data.sessions = sessions
    data.index = {d: i for i, d in enumerate(sessions)}
    data.liquid = {d: frozenset(closes) for d in sessions}
    data.delivery = delivery or {}
    data.t2t = {d: frozenset() for d in sessions}
    data.buys, data.sells = buys or {}, {}
    data.results = {}
    data.__dict__["promoters"] = {}
    return data


GAP_FADE = {
    "kind": "intraday",
    "side": "against",
    "direction_of": {"signal": "gap"},
    "when": [{"signal": "gap", "op": ">=", "value": 0.03, "absolute": True}],
    "rank_by": {"signal": "gap", "absolute": True, "order": "desc"},
}


# --- the spec ---------------------------------------------------------------------------


def test_a_close_read_on_the_entry_day_does_not_parse() -> None:
    with pytest.raises(ValidationError, match="lag must be >= 1"):
        engine.RuleSpec.model_validate(
            {**GAP_FADE, "when": [{"signal": "ret", "lag": 0, "op": ">", "value": 0}]}
        )


def test_swing_rules_are_long_only_and_hold_two_or_more_sessions() -> None:
    with pytest.raises(ValidationError, match="long only"):
        engine.RuleSpec.model_validate({**GAP_FADE, "kind": "swing", "hold": 5, "side": "short"})
    with pytest.raises(ValidationError, match="2 to 60"):
        engine.RuleSpec.model_validate({**GAP_FADE, "kind": "swing", "hold": 0})


def test_against_needs_a_direction() -> None:
    body = {k: v for k, v in GAP_FADE.items() if k != "direction_of"}
    with pytest.raises(ValidationError, match="direction_of"):
        engine.RuleSpec.model_validate(body)


def test_the_window_is_the_datas_not_the_cards() -> None:
    assert engine.RuleSpec.model_validate(GAP_FADE).first == engine.FIRST
    bulk = engine.reference_specs()["H-0166"]
    assert bulk.first == engine.REPORTS_FIRST


def test_fingerprint_ignores_condition_order() -> None:
    a = engine.reference_specs()["H-0164"]
    body = a.model_dump(mode="json")
    body["when"] = list(reversed(body["when"]))
    assert engine.RuleSpec.model_validate(body).fingerprint() == a.fingerprint()
    assert len({s.fingerprint() for s in engine.reference_specs().values()}) == 10


# --- look-ahead: the entries for a day are the same on data cut at its open (ADR-200) ---


def _random_data(seed: int, n: int = 80) -> engine.Data:
    import random

    rng = random.Random(seed)
    names = [f"S{i:02d}" for i in range(12)]
    closes, opens = {}, {}
    for s in names:
        c, o, price = [], [], 100.0
        for _ in range(n):
            o.append(price * (1 + rng.uniform(-0.05, 0.05)))
            price = o[-1] * (1 + rng.uniform(-0.04, 0.04))
            c.append(price)
        closes[s], opens[s] = c, o
    days = _sessions(n)
    delivery = {s: {d: rng.uniform(0.3, 2.5) for d in days} for s in names}
    buys = {s: {d: rng.uniform(1e6, 1e8) for d in days if rng.random() < 0.1} for s in names}
    data = _data(closes, opens, delivery=delivery, buys=buys)
    for s in names:  # traded value varies, so the liquid universe has something to rank
        data.panel[s] = {
            d: du.Bar(b.open, b.close, rng.uniform(1e7, 1e9)) for d, b in data.panel[s].items()
        }
    data.liquid = du.liquid_sets(data.panel, data.sessions)
    data.end = days[-1]
    return data


LOOKAHEAD_SPECS = [
    GAP_FADE,
    {
        "kind": "intraday",
        "side": "short",
        "when": [
            {"signal": "gap", "op": ">=", "value": 0.01},
            {"signal": "delivery_ratio", "lag": 1, "op": "<=", "value": 1.0},
        ],
        "rank_by": {"signal": "gap", "order": "desc"},
    },
    {
        "kind": "swing",
        "side": "long",
        "hold": 5,
        "when": [{"signal": "ret", "n": 3, "lag": 1, "op": "<", "value": 0.0}],
        "rank_by": {"signal": "value_ratio", "lag": 1, "order": "desc"},
    },
    {
        "kind": "intraday",
        "side": "long",
        "when": [{"signal": "bulk_buy", "op": ">", "value": 0.0}],
        "rank_by": {"signal": "bulk_buy", "order": "desc"},
    },
]


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_a_days_entries_need_nothing_after_its_open(seed: int) -> None:
    import math

    data = _random_data(seed)
    full = engine.Engine(data)
    checked = 0
    for day in data.sessions[30::7]:
        cut = engine.as_of_open(data, day)
        assert max(cut.sessions) == day
        assert all(max(bars) <= day for bars in cut.panel.values())
        assert all(math.isnan(bars[day].close) for bars in cut.panel.values() if day in bars)
        early = engine.Engine(cut)
        for body in LOOKAHEAD_SPECS:
            spec = engine.RuleSpec.model_validate(body)
            want = full.events_on(spec, day)
            assert early.events_on(spec, day) == want, (day, body)
            checked += len(want)
    assert checked > 0  # the test saw entries, not only empty days


def test_a_rule_that_read_the_close_would_fail_the_cut() -> None:
    """The cut must hide what a leak would read: the day's close and traded value."""
    data = _random_data(3)
    day = data.sessions[40]
    cut = engine.as_of_open(data, day)
    s = next(iter(cut.panel))
    assert cut.panel[s][day].open == data.panel[s][day].open
    assert cut.panel[s][day].close != data.panel[s][day].close  # NaN
    assert day not in next(iter(cut.delivery.values()))


# --- the engine -------------------------------------------------------------------------


def test_gap_fade_trades_against_the_gap_at_the_open() -> None:
    closes = {"AAA": [100.0] * 30, "BBB": [100.0] * 30}
    opens = {"AAA": [100.0] * 30, "BBB": [100.0] * 30}
    opens["AAA"][25] = 104.0  # gap up 4%: short
    opens["BBB"][26] = 95.0  # gap down 5%: long
    data = _data(closes, opens)
    events = engine.Engine(data).events(engine.RuleSpec.model_validate(GAP_FADE))
    assert [(d, s, side) for d, s, side, _ in events] == [
        (data.sessions[25], "AAA", -1),
        (data.sessions[26], "BBB", 1),
    ]


def test_a_swing_rule_drops_the_short_side() -> None:
    closes = {"AAA": [100.0] * 30}
    opens = {"AAA": [100.0] * 30}
    opens["AAA"][25] = 104.0
    data = _data(closes, opens)
    spec = engine.RuleSpec.model_validate({**GAP_FADE, "kind": "swing", "hold": 3})
    assert engine.Engine(data).events(spec) == []


def test_at_high_matches_a_plain_scan() -> None:
    closes = {"AAA": [100 + (i % 7) * (1 if i % 11 else -3) for i in range(60)]}
    data = _data({"AAA": [float(c) for c in closes["AAA"]]})
    n = 10
    hits = data.extremes(n, high=True)["AAA"]
    c = data.panel["AAA"]
    days = data.sessions
    plain = {
        days[k]
        for k in range(n, len(days))
        if c[days[k]].close >= max(c[d].close for d in days[k - n : k])
    }
    assert hits == plain


def test_lag_reads_the_session_before_entry() -> None:
    closes = {"AAA": [100.0] * 30}
    closes["AAA"][20] = 104.0  # +4% close-to-close on session 20
    data = _data(closes)
    spec = engine.RuleSpec.model_validate(
        {
            "kind": "intraday",
            "side": "long",
            "when": [{"signal": "ret", "lag": 1, "op": ">=", "value": 0.03}],
            "rank_by": {"signal": "ret", "lag": 1},
        }
    )
    assert [e[0] for e in engine.Engine(data).events(spec)] == [data.sessions[21]]


def test_a_rule_that_never_fires_is_flagged() -> None:
    data = _data({"AAA": [100.0] * 40})
    out = engine.Engine(data).screen(engine.RuleSpec.model_validate(GAP_FADE))
    assert out["count"] == 0
    assert not out["clean"]
    assert any(c["check"] == "enough trades" and c["flag"] for c in out["checks"])


# --- the card writer --------------------------------------------------------------------


def test_parse_reads_a_fenced_answer_and_ignores_prose() -> None:
    answer = 'Here:\n```json\n{"cards": [{"title": "x", "engine": {}}]}\n```'
    assert writer.parse(answer) == [{"title": "x", "engine": {}}]
    assert writer.parse("no json") == []


def test_accept_drops_invalid_specs_and_repeats() -> None:
    known = {engine.reference_specs()["H-0168"].fingerprint(): "H-0168"}
    raw = [
        {"title": "the H-0168 again", "engine": engine.REFERENCE["H-0168"]},
        {
            "title": "lookahead",
            "engine": {**GAP_FADE, "when": [{"signal": "ret", "op": ">", "value": 0}]},
        },
        {
            "title": "new",
            "engine": {
                **GAP_FADE,
                "when": [{"signal": "gap", "op": ">=", "value": 0.05, "absolute": True}],
            },
        },
    ]
    kept, dropped = writer.accept(raw, known)
    assert [c["title"] for c in kept] == ["new"]
    assert any("repeats H-0168" in d for d in dropped)
    assert any("lookahead" in d for d in dropped)


def test_accept_drops_a_tried_idea_with_other_numbers() -> None:
    tried = novelty.Seen()
    tried.add(novelty.rule_key(engine.RuleSpec.model_validate(GAP_FADE)), "H-0900")
    tuned = {
        **GAP_FADE,
        "when": [{"signal": "gap", "op": ">", "value": 0.045, "absolute": True}],
        "rank_by": {"signal": "gap", "absolute": False, "order": "asc"},
    }
    other = {**GAP_FADE, "side": "with"}
    raw = [
        {"title": "tuned", "engine": tuned},
        {"title": "follow", "engine": other},
        {"title": "follow again", "engine": {**other, "when": tuned["when"]}},
    ]
    kept, dropped = writer.accept(raw, {}, tried)
    assert [c["title"] for c in kept] == ["follow"]
    assert any(d.startswith("tuned: the same idea as H-0900") for d in dropped)
    assert any(d.startswith("follow again: the same idea as follow") for d in dropped)


def test_fallback_writes_no_variant_to_make_up_the_number() -> None:
    known = engine.known_fingerprints(Path("/nonexistent"))
    first = writer.fallback(6, 7, known)
    tried = novelty.Seen()
    for c in first:
        tried.add(novelty.rule_key(c["spec"]), c["title"])
    again = writer.fallback(6, 7, known, tried)
    assert not {novelty.rule_key(c["spec"]) for c in again} & set(tried.keys)


def test_fallback_writes_new_rules_half_intraday_half_swing() -> None:
    known = engine.known_fingerprints(Path("/nonexistent"))
    out = writer.fallback(6, 7, known)
    assert len(out) == 6
    kinds = [c["spec"].kind for c in out]
    assert kinds.count("intraday") == 3 and kinds.count("swing") == 3
    assert len({c["spec"].fingerprint() for c in out}) == 6
    assert not {c["spec"].fingerprint() for c in out} & set(known)


def test_a_written_card_reads_back_as_the_same_rule(tmp_path: Path) -> None:
    spec = engine.RuleSpec.model_validate(GAP_FADE)
    text = writer.card_yaml(
        "H-0999",
        {"title": "t", "claim": "c", "spec": spec},
        day=date(2026, 11, 7),
        model="claude-sonnet",
        tried_count=173,
    )
    (tmp_path / "H-0999.yaml").write_text(text)
    raw = yaml.safe_load(text)
    assert raw["holdout"] == {
        "starts": "2026-08-07",  # 3 months before the day it was written
        "status": "unread",
        "first_tested": "2026-11-07",
    }
    assert engine.card_spec("H-0999", tmp_path) == spec
    from eulerlab.validation import holdout

    assert holdout.load(tmp_path / "H-0999.yaml").id == "H-0999"


def test_next_ids_follow_the_highest_card(tmp_path: Path) -> None:
    (tmp_path / "H-0173.yaml").write_text("id: H-0173\n")
    assert writer.next_ids(2, tmp_path) == ["H-0174", "H-0175"]


# --- the loop ---------------------------------------------------------------------------


class _Ctx:
    """Enough of `runtime.Context` for the loop."""

    def __init__(self, root: Path, answer: str, options: dict[str, Any] | None = None) -> None:
        self.root = root
        self.out_dir = root / "autopilot" / "run"
        self.now = datetime(2026, 11, 7, 12, tzinfo=UTC)
        self.options = {"cards": 2, **(options or {})}
        self.notes: list[str] = []
        self.steps: list[str] = []
        self.model = "claude-sonnet"
        self.requests = 0
        self._answer = answer

    def can_ask(self) -> bool:
        return True

    def unbroken(self) -> contextlib.AbstractContextManager[None]:
        return contextlib.nullcontext()

    def ask(self, system: str, user: str, accept: Any = None) -> str:
        self.requests += 1
        return self._answer

    def step(self, text: str, kind: str = "step") -> None:
        self.steps.append(text)


def _answer() -> str:
    swing = {**GAP_FADE, "kind": "swing", "hold": 3, "side": "with"}
    intraday = {
        **GAP_FADE,
        "when": [{"signal": "gap", "op": ">=", "value": 0.03, "absolute": True}],
    }
    return json.dumps(
        {
            "cards": [
                {"title": "gap fade", "claim": "c", "rationale": "r", "engine": intraday},
                {"title": "gap follow", "claim": "c", "rationale": "r", "engine": swing},
            ]
        }
    )


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hypotheses").mkdir()
    (tmp_path / "docs" / "RESEARCH").mkdir(parents=True)
    (tmp_path / "research" / "papers").mkdir(parents=True)
    (tmp_path / "hypotheses" / "H-0173.yaml").write_text("id: H-0173\ntitle: old\n")
    (tmp_path / "config").mkdir()
    rules = Path(__file__).parents[1] / "config" / "constitution.yaml"
    (tmp_path / "config" / "constitution.yaml").write_text(rules.read_text())
    monkeypatch.setenv("EULERLAB_DATA_DIR", str(tmp_path / "data"))
    return tmp_path


def _gappy() -> engine.Data:
    closes = {s: [100.0] * 80 for s in ("AAA", "BBB")}
    opens = {s: [100.0] * 80 for s in ("AAA", "BBB")}
    for i in range(5, 75, 3):
        opens["AAA"][i] = 104.0
    return _data(closes, opens)


def test_cards_are_committed_before_anything_is_screened(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.research import autopilot

    calls: list[list[str]] = []

    def fake_git(args: Any) -> tuple[int, str]:
        calls.append(list(args))
        return 0, ""

    screened: list[str] = []
    real = engine.Engine.screen

    def spy(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        screened.append(spec.fingerprint())
        assert any(c[0] == "commit" for c in calls), "screened before the commit"
        return real(self, spec)

    monkeypatch.setattr(engine.Engine, "screen", spy)
    monkeypatch.setattr("eulerlab.agents.runtime.outputs", lambda *a, **k: [])
    ctx = _Ctx(folder / "agents", _answer())
    result = autopilot.pipeline(ctx, run_git=fake_git, data=_gappy())  # type: ignore[arg-type]
    assert len(screened) == 2
    first_commit = next(c for c in calls if c[0] == "commit")
    assert "--only" in first_commit and "hypotheses/H-0174.yaml" in first_commit
    assert result.data["cards"][0]["id"] == "H-0174"
    raw = yaml.safe_load((folder / "hypotheses" / "H-0174.yaml").read_text())
    assert raw["result"].startswith("Autopilot screen 2026-11-07")
    assert list((folder / "docs" / "RESEARCH").glob("001-autopilot-2026-11-07.md"))
    # every screen is in the experiment store with its daily returns (ADR-172)
    from eulerlab.research import experiments

    kept = experiments.rows()
    assert [r["hypothesis"] for r in kept] == ["H-0174", "H-0175"]
    assert all(r["purpose"] == "screen" and r["returns"] for r in kept)
    assert "rules_tried" in kept[0]["metrics"]


def test_a_failed_commit_stops_the_run_before_the_screen(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.research import autopilot

    def broken_git(args: Any) -> tuple[int, str]:
        return (1, "hook failed") if args[0] == "commit" else (0, "")

    def never(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        raise AssertionError("screened without a pre-registration")

    monkeypatch.setattr(engine.Engine, "screen", never)
    ctx = _Ctx(folder / "agents", _answer())
    result = autopilot.pipeline(ctx, run_git=broken_git, data=_gappy())  # type: ignore[arg-type]
    assert result.status == "failed"
    assert "nothing screened" in result.summary


def _battery(monkeypatch: pytest.MonkeyPatch, *, passed: bool = True) -> list[str]:
    """Stand the robustness battery (#158) in with one made-up test; returns the cards it ran on."""
    from eulerlab.validation import robust_battery as rb

    ran: list[str] = []

    def fake(spec: Any, _engine: Any, **kw: Any) -> rb.Battery:
        ran.append(kw["hypothesis"])
        return rb.Battery(spec.fingerprint(), 1.0, (rb.Test("halves", passed, "made up"),))

    monkeypatch.setattr(rb, "run", fake)
    return ran


def test_the_gate_stops_at_the_weeks_allowance(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.research import autopilot

    clean = {"clean": True, "passes_screen": True}

    def fake_screen(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        return {
            **clean,
            "kind": spec.kind,
            "rule": spec.describe(),
            "count": 500,
            "first": "2016-01-01",
            "per_bps": {"net_mean": 10.0},
            "net": {"sharpe": 1.0},
            "halves": {"first": {"sharpe": 1.0}, "second": {"sharpe": 1.0}},
            "net_at_2x_costs": {"sharpe": 0.5},
            "checks": [],
        }

    gated: list[str] = []

    def fake_gate(h: str, out_dir: Path) -> dict[str, Any]:
        gated.append(h)
        return {"hypothesis": h, "verdict": "KILL", "entries": 2}

    monkeypatch.setattr(engine.Engine, "screen", fake_screen)
    _battery(monkeypatch)
    monkeypatch.setattr(autopilot, "gate_one", fake_gate)
    monkeypatch.setattr("eulerlab.agents.runtime.outputs", lambda *a, **k: [])
    ctx = _Ctx(folder / "agents", _answer(), {"gate_entries_per_week": 2})
    result = autopilot.pipeline(ctx, run_git=lambda a: (0, ""), data=_gappy())  # type: ignore[arg-type]
    assert gated == ["H-0174"]
    assert result.data["survivors"] == ["H-0174", "H-0175"]
    assert any("H-0175 waits" in n for n in ctx.notes)
    assert autopilot.entries_this_week(ctx.root, ctx.now) == 2


def test_engine_cards_reach_the_gate_and_the_paper_book(
    folder: Path,
) -> None:
    from eulerlab.deploy import engine_book
    from eulerlab.validation import intraday

    spec = engine.RuleSpec.model_validate(GAP_FADE)
    (folder / "hypotheses" / "H-0999.yaml").write_text(
        writer.card_yaml(
            "H-0999", {"title": "t", "spec": spec}, day=date(2026, 11, 7), model="", tried_count=1
        )
    )
    assert intraday.supported("H-0999")
    assert not intraday.supported("H-0998")
    assert engine_book.is_engine_card("H-0999")


def test_a_run_killed_mid_batch_resumes_without_screening_or_gating_twice(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Issue #136: the rerun finishes; no finished step is repeated, no entry spent twice."""
    from eulerlab import jobrun
    from eulerlab.research import autopilot

    screened: list[str] = []
    gated: list[str] = []
    die = {"at": "H-0175"}

    def fake_screen(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        screened.append(spec.kind)
        return {
            "clean": True,
            "passes_screen": True,
            "kind": spec.kind,
            "rule": spec.describe(),
            "count": 500,
            "first": "2016-01-01",
            "per_bps": {"net_mean": 10.0},
            "net": {"sharpe": 1.0},
            "halves": {"first": {"sharpe": 1.0}, "second": {"sharpe": 1.0}},
            "net_at_2x_costs": {"sharpe": 0.5},
            "checks": [],
        }

    def fake_gate(h: str, out_dir: Path) -> dict[str, Any]:
        if h == die["at"]:
            raise KeyboardInterrupt  # the machine goes down during the second gate
        gated.append(h)
        return {"hypothesis": h, "verdict": "KILL", "entries": 2}

    monkeypatch.setattr(engine.Engine, "screen", fake_screen)
    _battery(monkeypatch)
    monkeypatch.setattr(autopilot, "gate_one", fake_gate)
    monkeypatch.setattr(autopilot, "gate_settled", lambda h, since: None)
    monkeypatch.setattr("eulerlab.agents.runtime.outputs", lambda *a, **k: [])
    ctx = _Ctx(folder / "agents", _answer())
    with pytest.raises(KeyboardInterrupt):
        autopilot.pipeline(ctx, run_git=lambda a: (0, ""), data=_gappy())  # type: ignore[arg-type]
    assert (len(screened), gated) == (2, ["H-0174"])
    cards_before = sorted(p.name for p in (folder / "hypotheses").glob("*.yaml"))

    die["at"] = ""
    again = _Ctx(folder / "agents", _answer())
    result = autopilot.pipeline(again, run_git=lambda a: (0, ""), data=_gappy())  # type: ignore[arg-type]
    assert again.requests == 0, "the cards were not written a second time"
    assert sorted(p.name for p in (folder / "hypotheses").glob("*.yaml")) == cards_before
    assert len(screened) == 2, "no rule was screened a second time"
    assert gated == ["H-0174", "H-0175"]
    assert autopilot.entries_this_week(again.root, again.now) == 4
    assert [g["hypothesis"] for g in result.data["gates"]] == ["H-0174", "H-0175"]
    assert any("not repeated" in n for n in again.notes)
    assert jobrun.status("autopilot")["finished"] is True


@pytest.mark.skipif(not os.environ.get("RULE_ENGINE_REPRO"), reason="needs the panel; ~3 minutes")
def test_engine_reproduces_research_176() -> None:
    legacy = {
        r["hypothesis"]: r
        for r in json.loads(Path("data/derived/daily_more.json").read_text())["runs"]
    }
    eng = engine.Engine(engine.Data())
    for h, spec in engine.reference_specs().items():
        out = eng.screen(spec)
        assert out["count"] == legacy[h].get("trades", legacy[h].get("positions"))
        assert out["net"] == legacy[h]["net"]
        assert out["halves"] == legacy[h]["halves"]


def test_a_pass_reaches_the_inbox_as_a_decision(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.research import autopilot

    def fake_screen(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        return {
            "clean": True,
            "passes_screen": True,
            "kind": spec.kind,
            "rule": spec.describe(),
            "count": 500,
            "first": "2016-01-01",
            "per_bps": {"net_mean": 10.0},
            "net": {"sharpe": 1.0},
            "halves": {"first": {"sharpe": 1.0}, "second": {"sharpe": 1.0}},
            "net_at_2x_costs": {"sharpe": 0.5},
            "checks": [],
        }

    monkeypatch.setattr(engine.Engine, "screen", fake_screen)
    _battery(monkeypatch)
    monkeypatch.setattr(autopilot, "same_bet", lambda *a: None)
    monkeypatch.setattr(autopilot, "peers", lambda *a: {})
    monkeypatch.setattr(
        autopilot, "gate_one", lambda h, d: {"hypothesis": h, "verdict": "PROMOTE", "entries": 2}
    )
    monkeypatch.setattr(autopilot, "keep", lambda h: {"report": "stored", "paper": "paper book x"})
    monkeypatch.setattr("eulerlab.agents.runtime.outputs", lambda *a, **k: [])
    ctx = _Ctx(folder / "agents", _answer())
    result = autopilot.pipeline(ctx, run_git=lambda a: (0, ""), data=_gappy())  # type: ignore[arg-type]
    decisions = [i for i in result.items if i.needs_approval]
    assert [i.title.split()[0] for i in decisions] == ["H-0174", "H-0175"]


def test_correlation_of_identical_and_opposite_returns() -> None:
    from eulerlab.research import autopilot

    days = _sessions(80)
    a = {d: float(i % 5 - 2) for i, d in enumerate(days)}
    assert autopilot.correlation(a, a) == pytest.approx(1.0)
    assert autopilot.correlation(a, {d: -v for d, v in a.items()}) == pytest.approx(-1.0)
    assert autopilot.correlation(a, dict(list(a.items())[:10])) is None


def test_a_rule_that_moves_with_a_pass_is_not_gated() -> None:
    from eulerlab.research import autopilot

    data = _gappy()
    eng = engine.Engine(data)
    spec = engine.RuleSpec.model_validate(GAP_FADE)
    screen = eng.screen(spec)
    screen["clean"] = True
    returns = engine.daily(eng.pieces(spec), eng.window(spec))
    screens = {"H-0999": screen}
    import eulerlab.intraday.rule_engine as re_mod

    original = re_mod.card_spec
    re_mod.card_spec = lambda h, root=None: spec  # type: ignore[assignment]
    try:
        autopilot.same_bet(eng, screens, {"H-0161": returns})
    finally:
        re_mod.card_spec = original
    check = screens["H-0999"]["checks"][-1]
    assert check["check"] == "a new bet" and check["flag"] and check["with"] == "H-0161"
    assert not screens["H-0999"]["clean"]


def test_a_lost_card_is_asked_for_again_within_the_days_requests(folder: Path) -> None:
    intraday = {
        **GAP_FADE,
        "when": [{"signal": "gap", "op": ">=", "value": 0.03, "absolute": True}],
    }
    swing = {**GAP_FADE, "kind": "swing", "hold": 3, "side": "with"}
    answers = [
        json.dumps(
            {
                "cards": [
                    {"title": "a", "engine": intraday},
                    {"title": "a again", "engine": intraday},
                ]
            }
        ),
        json.dumps({"cards": [{"title": "b", "engine": swing}]}),
    ]
    ctx = _Ctx(folder / "agents", "")
    prompts: list[str] = []

    def ask(system: str, user: str, accept: Any = None) -> str:
        prompts.append(user)
        ctx.requests += 1
        ctx.model = f"model-{len(prompts)}"
        return answers[len(prompts) - 1]

    ctx.ask = ask  # type: ignore[method-assign]
    found = writer.write_cards(ctx)  # type: ignore[arg-type]
    assert [c["title"] for c in found["cards"]] == ["a", "b"]
    assert [c["model"] for c in found["cards"]] == ["model-1", "model-2"]
    assert len(prompts) == 2
    assert "Write 1 new rules: 0 intraday and 1 swing" in prompts[1]
    assert "repeats" in prompts[1]


# --- a search's data stops at the discovery end (#152) ----------------------------------


def test_a_cut_drops_every_later_session_and_leaves_the_data_whole() -> None:
    data = _data({"AAA": [100.0 + i for i in range(60)]})
    late = data.sessions[30]
    data.__dict__["promoters"] = {"AAA": {data.sessions[10]: 1.0, data.sessions[40]: 2.0}}
    cut = engine.through(data, late)
    assert cut.sessions == data.sessions[:31] and cut.end == late
    assert max(cut.panel["AAA"]) == late and set(cut.index) == set(cut.sessions)
    assert cut.promoters == {"AAA": {data.sessions[10]: 1.0}}
    assert len(data.sessions) == 60 and len(data.panel["AAA"]) == 60
    assert data.promoters["AAA"][data.sessions[40]] == 2.0


def test_a_survivor_that_fails_the_robustness_battery_is_not_gated(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.research import autopilot

    def fake_screen(self: engine.Engine, spec: engine.RuleSpec) -> dict[str, Any]:
        return {
            "clean": True,
            "passes_screen": True,
            "kind": spec.kind,
            "rule": spec.describe(),
            "count": 500,
            "first": "2016-01-01",
            "per_bps": {"net_mean": 10.0},
            "net": {"sharpe": 1.0},
            "halves": {"first": {"sharpe": 1.0}, "second": {"sharpe": 1.0}},
            "net_at_2x_costs": {"sharpe": 0.5},
            "checks": [],
        }

    gated: list[str] = []
    monkeypatch.setattr(engine.Engine, "screen", fake_screen)
    ran = _battery(monkeypatch, passed=False)

    def fake_gate(h: str, out_dir: Path) -> dict[str, Any]:
        gated.append(h)
        return {}

    monkeypatch.setattr(autopilot, "gate_one", fake_gate)
    monkeypatch.setattr("eulerlab.agents.runtime.outputs", lambda *a, **k: [])
    ctx = _Ctx(folder / "agents", _answer(), {"gate_entries_per_week": 10})
    autopilot.pipeline(ctx, run_git=lambda a: (0, ""), data=_gappy())  # type: ignore[arg-type]
    assert ran == ["H-0174", "H-0175"] and gated == []
    assert any("H-0174 failed the robustness battery" in n for n in ctx.notes)
    card = yaml.safe_load((folder / "hypotheses" / "H-0174.yaml").read_text())
    assert "Robustness battery: failed halves." in card["result"]


def test_a_card_a_hook_tidied_is_committed_on_the_second_try() -> None:
    from eulerlab.research import autopilot

    asked: list[str] = []

    def tidying(args: Any) -> tuple[int, str]:
        asked.append(args[0])
        first = asked.count("commit") == 1
        return (
            (1, "- files were modified by this hook") if args[0] == "commit" and first else (0, "")
        )

    assert autopilot.commit(["a.yaml"], "m", tidying)[0]
    assert asked == ["add", "commit", "add", "commit"]


def test_a_refused_commit_names_the_hook_that_refused_it() -> None:
    from eulerlab.research import autopilot

    out = (
        "[WARNING] Unstaged files detected.\nruff check....(no files to check)Skipped\n"
        "check yaml....Passed\nhygiene....Failed\n- hook id: hygiene\ntwo cards share a number"
    )
    said = autopilot.why_not_committed(out)
    assert said.startswith("hygiene") and "two cards share a number" in said
    assert "Unstaged" not in said
    assert (
        autopilot.why_not_committed("fatal: not a git repository") == "fatal: not a git repository"
    )


def test_the_research_loop_starts_small_enough_for_groq_and_on_its_own_market() -> None:
    """On the Mac its first request was 7,900 of the 8,000 tokens Groq takes a minute, and
    most of the rules it listed as tried were about bitcoin (2026-12-24)."""
    from eulerlab.assistant.chat import estimate_tokens
    from eulerlab.research import agent_tools

    toolbox = agent_tools.ResearchTools(
        asked_by="test", discovery_end=date(2023, 12, 31), now=datetime.now(UTC)
    )
    first = {
        "messages": [writer.EXPLORE_SYSTEM, writer.explore_prompt(date(2026, 12, 24), 10)],
        "tools": toolbox.schemas(None),
    }
    assert estimate_tokens(first) < 5_000
    listed = writer.tried_lately()
    assert "BTC" not in listed and "H-" in listed


def test_the_list_of_tried_ideas_passes_the_privacy_check(tmp_path: Path) -> None:
    from eulerlab.agents.workers import autopilot as writer
    from eulerlab.assistant import private

    (tmp_path / "H-9001.yaml").write_text(
        "title: zerodha-2026-45-dte-straddle-nifty\nresult: KILL\n", encoding="utf-8"
    )
    listed = writer.tried(tmp_path)
    assert "H-9001 published-2026-45-dte-straddle-nifty" in listed
    assert not private.about(listed) and private.about("zerodha-2026")
    every = writer.prompt(date(2026, 12, 26), 10) + writer.tried() + writer.papers(date.min, 9999)
    assert private.check({"messages": [{"role": "user", "content": every}]}) == ""
