"""The 3D video tool (ADR-257): what may be on screen, how takes fit, and that it stays here."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import wave
from array import array
from collections.abc import Callable
from pathlib import Path
from typing import get_args

import pytest
from fastapi import HTTPException

from eulerlab.agents import content_desk as desk
from eulerlab.agents import inbox, runtime
from eulerlab.agents.spec import effective, load_specs
from eulerlab.api import film_routes
from eulerlab.film import checks, render, sound, store
from eulerlab.film import plan as film_plan

CLOSING = "For education only. This is not investment advice, and I am not registered with SEBI."
SCRIPT = (
    "[Hook] A backtest can look perfect and still be luck.\n\n"
    "[Point] Prices fall and jump. Halts come at 10%, 15% and 20% index moves.\n\n"
    f"[Close] {CLOSING}"
)


def _answer(*rows: dict[str, object]) -> Callable[[str, str], str]:
    body = json.dumps({"shots": [{"n": i, **row} for i, row in enumerate(rows, start=1)]})
    return lambda _system, _user: f"Here it is:\n```json\n{body}\n```"


def _plan(ask: Callable[[str, str], str] | None = None) -> film_plan.Plan:
    return film_plan.build("content-1", "Luck", SCRIPT, frozenset({"TCS"}), ask)


def test_the_narration_is_the_script_word_for_word() -> None:
    lines = [line for _, line in film_plan.split(SCRIPT)]
    assert " ".join(lines) == " ".join(
        SCRIPT.replace("[Hook]", "").replace("[Point]", "").replace("[Close]", "").split()
    )
    assert lines[-1] == CLOSING
    long = film_plan.split("One two three four five six seven eight. " * 9)
    assert len(long) > 3 and all(len(line.split()) <= film_plan.SHOT_WORDS for _, line in long)
    with pytest.raises(ValueError, match="nothing to say"):
        film_plan.build("x", "x", "[Hook]", frozenset())


def test_with_no_model_every_shot_still_has_a_scene() -> None:
    plan = _plan()
    assert plan.by == "rules" and plan.shots[0].scene == "presenter"
    assert plan.shots[1].scene == "chart" and plan.shots[1].shape == "fall"


@pytest.mark.parametrize(
    "bad",
    [
        {"scene": "chart", "title": "It returned 20% a year"},
        {"scene": "chart", "title": "You should buy now"},
        {"scene": "chart", "title": "Why TCS fell"},
        {"scene": "chart", "title": "Halts at 35%"},
        {"scene": "board", "title": "Returns", "labels": ["20% index", "moves"]},
        {"scene": "scales", "labels": ["only one"]},
        {"scene": "spaceship"},
        {"scene": "chart", "title": "x" * 60},
    ],
)
def test_a_direction_that_breaks_a_rule_is_replaced(bad: dict[str, object]) -> None:
    said: list[str] = []
    good: dict[str, object] = {"scene": "dice", "gesture": "shrug", "title": "Still luck"}
    plan = film_plan.build("d", "Luck", SCRIPT, frozenset({"TCS"}), _answer(good, bad), said.append)
    assert plan.shots[0].scene == "dice" and plan.by == "model"
    assert (
        plan.shots[1].model_dump(exclude={"say", "chapter"})
        == film_plan.fixed(plan.shots[1].say, 1).model_dump()
    )
    assert said and said[0].startswith("Shot 2 uses the fixed direction")


def test_an_answer_that_is_not_json_leaves_the_fixed_shots() -> None:
    for text in ("no", "{", '{"shots": 3}', "[]"):
        assert _plan(lambda *_, text=text: text) == _plan()


def _take(path: Path, seconds: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tone = array("h", (int(9000 * math.sin(i / 20)) for i in range(int(seconds * store.RATE))))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(store.RATE)
        out.writeframes(tone.tobytes())


def test_the_film_is_as_long_as_your_takes_and_the_sound_matches_to_the_frame(
    tmp_path: Path,
) -> None:
    plan = _plan()
    silent = store.reel(plan, tmp_path)["shots"]
    _take(store.take(plan, plan.shots[1], tmp_path), 7.3)
    reel = store.reel(plan, tmp_path)["shots"]
    assert reel[1]["voiced"] and reel[1]["frames"] == math.ceil((7.3 + 0.5) * store.FPS)
    assert max(reel[1]["mouth"]) == 1.0 and reel[0]["mouth"] == []
    assert reel[0]["frames"] == silent[0]["frames"], "the other shots keep their length"
    sound.soundtrack(plan, tmp_path / "all.wav", tmp_path)
    heard = store.samples(tmp_path / "all.wav")
    assert max(heard[: store.RATE * 2]) > 500, "music where nobody speaks"
    assert abs(heard[-1]) < 60, "it fades out"
    assert store.seconds(tmp_path / "all.wav") == sum(s["frames"] for s in reel) / store.FPS


def test_a_take_belongs_to_its_words(tmp_path: Path) -> None:
    plan = _plan()
    edited = film_plan.build("content-1", "Luck", SCRIPT.replace("perfect", "great"), frozenset())
    assert store.take(plan, plan.shots[0], tmp_path) != store.take(
        edited, edited.shots[0], tmp_path
    )
    assert store.take(plan, plan.shots[1], tmp_path) == store.take(
        edited, edited.shots[1], tmp_path
    )


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_a_recording_is_cleaned_and_an_empty_one_refused(tmp_path: Path) -> None:
    plan = _plan()
    _take(tmp_path / "raw.wav", 1.5)
    kept = render.record(plan, plan.shots[0], (tmp_path / "raw.wav").read_bytes(), tmp_path)
    assert 1.0 < store.seconds(kept) < 1.7
    with pytest.raises(ValueError, match="nothing was heard"):
        render.record(plan, plan.shots[0], b"not a sound", tmp_path)
    assert [p.name for p in kept.parent.iterdir()] == [kept.name], "the last good take stays"


def test_a_finished_video_is_never_overwritten(tmp_path: Path) -> None:
    plan = _plan()
    assert store.next_video(plan, tmp_path).name == "luck-v1.mp4"
    (tmp_path / "luck").mkdir()
    for n in (1, 2, 10):
        (tmp_path / "luck" / f"luck-v{n}.mp4").touch()
    (tmp_path / "luck" / "luck-v11.part.mp4").touch()
    assert store.next_video(plan, tmp_path).name == "luck-v11.mp4"


def test_it_only_opens_a_page_on_this_computer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EULERLAB_UI", raising=False)
    assert render.ui_origin("http://localhost:3055") == "http://localhost:3055"
    for elsewhere in (
        "https://example.com",
        "http://127.0.0.1.example.com",
        "http://127.0.0.1:3000/x",
        "",
    ):
        assert render.ui_origin(elsewhere) == "http://127.0.0.1:3000"


def test_a_nearly_full_disk_stops_it_before_it_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(render, "_tool", lambda *_: "/bin/echo")
    monkeypatch.setattr(render, "free_gb", lambda _: 1.0)
    with pytest.raises(render.Failed, match="under 3 GB"):
        render.render(_plan(), root=tmp_path, base=tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """A script draft in a scratch records folder, as the content agent leaves it."""
    from eulerlab.agents import spec

    root = tmp_path / "agents"
    monkeypatch.setattr(spec, "ROOT", root)
    monkeypatch.setattr(render, "speak", lambda *_: 0)
    item = runtime.Item(
        kind="draft",
        title="Video script: Luck",
        body=SCRIPT,
        needs_approval=True,
        data={"form": "script"},
    )
    _run(root, worker=lambda _: runtime.WorkerResult("drafted", [item]))
    return str(desk.drafts()[0]["id"])


def _run(root: Path, model: Callable[..., str] | None = None, **more: object) -> runtime.Output:
    spec = load_specs(Path(__file__).parent.parent / "config/agents")["content"]
    if model is None:
        spec = spec.model_copy(update={"uses_model": False})
    return runtime.run(
        "content",
        root=root,
        agents={"content": effective(spec, None)},
        asker=model,
        **more,  # type: ignore[arg-type]
    )


def test_from_script_to_shots_to_your_change(script: str, tmp_path: Path) -> None:
    root = tmp_path / "agents"
    assert film_routes.film(script)["reel"] is None
    out = _run(root, args={"film": script})
    assert out.status == "ok" and out.items == [], out.summary
    film = film_routes.film(script)
    assert film["reel"]["title"] == "Luck" and not film["stale"]

    mine = [film_plan.Direction(title="Pure luck"), film_plan.Direction()]
    assert film_routes.film_shots(script, film_routes.ShotsEdit(shots=mine))["ok"]
    assert film_routes.film(script)["reel"]["shots"][0]["title"] == "Pure luck"
    mine[0] = film_plan.Direction(title="Guaranteed")
    assert "promises" in film_routes.film_shots(script, film_routes.ShotsEdit(shots=mine))["error"]

    assert film["reel"]["style"] == "flat"
    assert film_routes.film_style(script, film_routes.StyleEdit(style="3d"))["ok"]
    assert film_routes.film_style(script, film_routes.StyleEdit(captions=False))["ok"]
    now = store.load(script)
    assert now and (now.style, now.captions) == ("3d", False), "one choice leaves the other alone"
    assert store.reel(now)["captions"] is False
    assert _run(root, args={"film": script}).status == "ok"
    assert film_routes.film(script)["reel"]["style"] == "3d", "planning again keeps your style"
    assert film_routes.film(script)["reel"]["captions"] is False, "and your choice of subtitles"

    desk.save(script, text=f"{SCRIPT} More.")
    assert film_routes.film(script)["stale"]
    with pytest.raises(HTTPException, match="changed since"):
        film_routes.film_shots(script, film_routes.ShotsEdit(shots=mine))


def test_a_script_that_breaks_a_rule_or_was_rejected_makes_no_film(
    script: str, tmp_path: Path
) -> None:
    root = tmp_path / "agents"
    desk.save(script, text="Guaranteed. You should buy now.")
    refused = _run(root, args={"film": script})
    assert refused.status == "refused" and "promises" in refused.summary
    desk.save(script, text=SCRIPT)
    inbox.decide(script, "dismissed")
    assert "rejected" in _run(root, args={"film": script}).summary
    assert _run(root, args={"film": "../../etc"}).status == "refused"
    with pytest.raises(HTTPException):
        film_routes.film("nope")


def test_a_long_script_is_wide_has_chapters_and_asks_in_parts(tmp_path: Path) -> None:
    body = "\n\n".join(
        f"[Chapter {c}: Part {c}]\n"
        + "Prices move when people disagree about what they mean. " * 24
        for c in range(1, 4)
    )
    asked: list[str] = []

    def ask(_system: str, user: str) -> str:
        asked.append(user)
        if len(asked) == 2:
            raise film_plan.NoAnswer
        first = int(user.split(".")[0])
        return json.dumps({"shots": [{"n": first, "scene": "crowd", "title": "Disagree"}]})

    script = f"[Hook] A price is an argument.\n\n{body}\n\n[Close] {CLOSING}"
    plan = film_plan.build("d", "Luck", script, frozenset(), ask, wide=True)
    assert len(plan.shots) > film_plan.BATCH and len(asked) == 2, (
        "it stops asking once none answers"
    )
    assert plan.shots[0].scene == "crowd" and plan.by == "model"
    assert (
        list(dict.fromkeys(s.chapter for s in plan.shots)) == ["", "Part 1", "Part 2", "Part 3"][:4]
    )
    assert plan.shots[-1].chapter == "" and store.reel(plan, tmp_path)["wide"]
    assert store.next_video(plan, tmp_path).name == "luck-long-v1.mp4", (
        "beside the Short, not over it"
    )
    with pytest.raises(ValueError, match="too long"):
        film_plan.build("d", "x", "\n\n".join(["One line."] * 200), frozenset())


def test_the_mac_reads_what_you_have_not_and_such_a_video_is_a_draft(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan()
    read: list[str] = []

    def run(command: list[str], **more: object) -> object:
        read.append(bytes(more["input"]).decode())  # type: ignore[call-overload]
        slow = 1.5 if len(read) % 3 == 1 else 1.0  # the first reading of each line is off
        _take(Path(command[command.index("-o") + 1]), 2.0 * slow)
        return type("Done", (), {"returncode": 0})()

    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(render, "_cleaned", lambda raw, out: bool(raw.replace(out)))
    monkeypatch.setattr(store, "mac_voice", lambda _root=None: "Tara")
    _take(store.take(plan, plan.shots[0], tmp_path), 1.0)
    assert render.speak(plan, tmp_path) == 2
    assert read == [s.say for s in plan.shots[1:] for _ in range(3)], "again until two agree"
    assert render.speak(plan, tmp_path) == 0, "a line is read once"
    shots = store.reel(plan, tmp_path)["shots"]
    assert [s["voiced"] for s in shots] == [True, False, False] and all(s["mouth"] for s in shots)
    assert store.guided(plan, tmp_path) == 2
    assert store.next_video(plan, tmp_path, draft=True).name == "luck-v1-draft.mp4"
    (tmp_path / "luck").mkdir()
    (tmp_path / "luck" / "luck-v1-draft.mp4").touch()
    assert store.next_video(plan, tmp_path).name == "luck-v2.mp4"
    solid = plan.model_copy(update={"style": "3d"})
    (tmp_path / "luck" / "luck-v2-3d-draft.mp4").touch()
    assert store.next_video(solid, tmp_path).name == "luck-v3-3d.mp4", "one count for every style"
    taught = plan.model_copy(update={"style": "professor"})
    assert store.next_video(taught, tmp_path, draft=True).name == "luck-v3-professor-draft.mp4"
    (tmp_path / "luck" / "luck-v3-professor-draft.mp4").touch()
    assert [p.name for p in store.finished(plan, tmp_path)][-1] == "luck-v3-professor-draft.mp4"
    assert store.next_video(plan, tmp_path).name == "luck-v4.mp4"
    (tmp_path / "luck" / "luck-v4-royal-draft.mp4").touch()
    assert store.next_video(plan, tmp_path).name == "luck-v5.mp4", "an old style's videos count"
    old = film_plan.Plan.model_validate({**plan.model_dump(), "style": "royal"})
    assert old.style == "professor", "a plan saved before the rename still opens"
    his = plan.model_copy(update={"style": "creator"})
    (tmp_path / "luck" / "luck-v5-creator.mp4").touch()
    assert store.next_video(his, tmp_path).name == "luck-v6-creator.mp4"
    _take(store.take(plan, plan.shots[1], tmp_path), 1.0)
    assert store.guided(plan, tmp_path) == 1, "your take always wins"


def test_the_disclaimer_is_not_read_out_in_a_video() -> None:
    plan = film_plan.build("d", "Luck", SCRIPT, frozenset(), leave_out=CLOSING)
    assert plan.script == SCRIPT and all("SEBI" not in shot.say for shot in plan.shots)


@pytest.mark.parametrize("scene", [*film_plan.SCENES, *film_plan.OWN_SCENES])
def test_effects_stay_inside_their_shot(scene: str) -> None:
    shot = film_plan.Shot.model_validate(
        {"say": "x subscribe crore AI theory", "scene": scene, "labels": ["a", "b", "c"]}
    )
    for long in (2.2, 9.0):
        assert all(0 <= at < long for at, _, _ in sound.cues(shot, long, first=False))


def test_only_the_creator_is_offered_his_own_scenes() -> None:
    assert set(get_args(film_plan.Scene)) == {*film_plan.SCENES, *film_plan.OWN_SCENES}
    assert "- farm:" in film_plan.prompt(3, False, "creator")
    assert "- farm:" not in film_plan.prompt(3, False, "stick")
    page = (Path(__file__).parents[1] / "web/lib/film.ts").read_text()
    for name, scenes in (("SCENES", film_plan.SCENES), ("OWN_SCENES", film_plan.OWN_SCENES)):
        listed = re.search(rf"const {name} = \{{(.+?)\}} as const", page, re.DOTALL)
        assert listed and set(re.findall(r"^  (\w+):", listed[1], re.MULTILINE)) == set(scenes)


def test_the_page_offers_every_style_there_is() -> None:
    page = (Path(__file__).parents[1] / "web/lib/film.ts").read_text()
    offered = re.search(r"STYLES = \{(.+?)\}", page)
    assert offered
    assert set(re.findall(r"'?(\w+)'?: '", offered[1])) == set(get_args(film_plan.Style))


def _phrase(path: Path, seconds: float) -> None:
    """A take that starts and stops in silence, as one cut on a pause does."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count, quiet = int(seconds * store.RATE), int(0.05 * store.RATE)
    tone = array(
        "h",
        (int(9000 * math.sin(i / 20)) if quiet <= i < count - quiet else 0 for i in range(count)),
    )
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(store.RATE)
        out.writeframes(tone.tobytes())


def test_a_take_cut_in_the_middle_of_a_sound_stops_the_film_before_it_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plan = _plan()
    _phrase(store.take(plan, plan.shots[0], tmp_path), 2.0)
    assert checks.cut_problems(plan, tmp_path) == []
    _take(store.take(plan, plan.shots[1], tmp_path), 2.0)
    assert checks.cut_problems(plan, tmp_path) == [
        "shot 2: the take starts and stops in the middle of a sound"
    ]
    monkeypatch.setattr(render, "_tool", lambda *_: "/bin/echo")
    monkeypatch.setattr(render, "free_gb", lambda _: 100.0)
    monkeypatch.setattr(render, "speak", lambda *_: 0)
    with pytest.raises(render.Failed, match=r"shot 2.*Cut your recording on the pauses"):
        render.render(plan, root=tmp_path, base=tmp_path / "out")
    assert not (tmp_path / "out").exists()


def _movie(path: Path, seconds: float, sound: bool = True) -> None:
    ffmpeg = str(shutil.which("ffmpeg"))
    command = [
        ffmpeg,
        "-v",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=blue:s=216x384:r=30:d={seconds}",
    ]
    if sound:
        command += ["-f", "lavfi", "-i", f"sine=frequency=440:d={seconds}", "-c:a", "aac"]
    subprocess.run([*command, "-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(path)], check=True)


@pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="needs ffmpeg"
)
def test_a_finished_video_is_measured_and_gets_a_contact_sheet(tmp_path: Path) -> None:
    plan = _plan()
    planned = sum(s["frames"] for s in store.reel(plan, tmp_path)["shots"]) / store.FPS
    _movie(tmp_path / "right.mp4", planned)
    report = checks.check(tmp_path / "right.mp4", plan, tmp_path)
    assert report.problems == [] and abs(report.video_s - planned) < 0.3
    assert Path(report.sheet).stat().st_size > 1000, "one picture per shot, in one grid"
    _movie(tmp_path / "long.mp4", planned + 3)
    assert any(
        "shots add up to" in p for p in checks.check(tmp_path / "long.mp4", plan, tmp_path).problems
    )
    _movie(tmp_path / "mute.mp4", planned, sound=False)
    assert "the video has no sound" in checks.check(tmp_path / "mute.mp4", plan, tmp_path).problems
    (tmp_path / "broken.mp4").write_bytes(b"not a video")
    broken = checks.check(tmp_path / "broken.mp4", plan, tmp_path)
    assert broken.problems and broken.sheet == "", (
        "a video that cannot be read is reported, not raised"
    )
