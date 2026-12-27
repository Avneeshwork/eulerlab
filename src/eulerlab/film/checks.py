"""Checks that a film is what it should be: before it is drawn, and after (ADR-297).

The v3 intro Short of 2026-12-27 was drawn from takes cut by word count, so scene changes
fell in the middle of words, and nobody looked at the result. `cut_problems` stops that
before the 12-minute render; `check` measures the finished video and saves a contact
sheet, one picture per shot, so someone can look at it before calling it ready.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel

from eulerlab.film import store
from eulerlab.film.plan import Plan

EDGE_MS = 10
EDGE_DB = -40.0
"""A take's first and last 10 ms may be at most this loud against the whole take.

Measured 2026-12-27: takes cut on a pause are at -54 dB or quieter at their ends; the same
speech cut by word count is at -33 dB or louder, because the cut lands inside a sound."""
LENGTH_SLACK_S = 0.5
SHEET_COLUMNS = 6
SHEET_MAX = 36
"""Shots on a contact sheet; a longer film is sampled evenly."""


class Report(BaseModel):
    video_s: float
    audio_s: float | None
    planned_s: float
    sheet: str
    problems: list[str]


def edge_levels(take: Path) -> tuple[float, float]:
    """Loudness in dB of a take's first and last moment, against the take as a whole."""
    heard = store.samples(take)
    size = max(1, store.RATE * EDGE_MS // 1000)
    whole = math.sqrt(sum(v * v for v in heard) / max(1, len(heard))) or 1.0

    def level(part: list[int]) -> float:
        rms = math.sqrt(sum(v * v for v in part) / max(1, len(part)))
        return 20 * math.log10(max(rms, 1.0) / whole)

    return level(list(heard[:size])), level(list(heard[-size:]))


def cut_problems(plan: Plan, root: Path | None = None) -> list[str]:
    """Takes that start or stop in the middle of a sound. Empty when every cut is clean."""
    found = []
    for number, shot in enumerate(plan.shots, start=1):
        take = store.take(plan, shot, root)
        if not take.exists():
            continue
        first, last = edge_levels(take)
        loud = [word for word, db in (("starts", first), ("stops", last)) if db > EDGE_DB]
        if loud:
            found.append(f"shot {number}: the take {' and '.join(loud)} in the middle of a sound")
    return found


def _probe(video: Path) -> tuple[float, float | None]:
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        raise OSError("ffprobe is missing")
    done = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,duration",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    streams = json.loads(done.stdout or "{}").get("streams", [])
    lengths = {s["codec_type"]: float(s["duration"]) for s in streams if "duration" in s}
    if "video" not in lengths:
        raise ValueError("no picture in the file")
    return lengths["video"], lengths.get("audio")


def _sheet(video: Path, plan: Plan, shots: list[dict[str, object]], out: Path) -> bool:
    """One picture from the middle of each shot, in a grid. False when it could not be made."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return False
    marks, start = [], 0.0
    for shot in shots:
        long = int(str(shot["frames"])) / store.FPS
        marks.append(start + long / 2)
        start += long
    step = math.ceil(len(marks) / SHEET_MAX)
    marks = marks[::step]
    width = 384 if plan.wide else 216
    with tempfile.TemporaryDirectory(prefix="eulerlab-sheet-") as scratch:
        kept = 0
        for mark in marks:
            frame = Path(scratch) / f"f{kept:03d}.jpg"
            cut = [ffmpeg, "-v", "error", "-y", "-ss", f"{mark:.2f}", "-i", str(video)]
            cut += ["-frames:v", "1", "-vf", f"scale={width}:-2", str(frame)]
            subprocess.run(cut, capture_output=True, timeout=60, check=False)
            kept += frame.exists()
        if not kept:
            return False
        rows = math.ceil(kept / SHEET_COLUMNS)
        out.parent.mkdir(parents=True, exist_ok=True)
        grid = [
            ffmpeg,
            "-v",
            "error",
            "-y",
            "-framerate",
            "1",
            "-i",
            str(Path(scratch) / "f%03d.jpg"),
        ]
        grid += [
            "-vf",
            f"tile={SHEET_COLUMNS}x{rows}:padding=6:color=white",
            "-frames:v",
            "1",
            str(out),
        ]
        subprocess.run(grid, capture_output=True, timeout=60, check=False)
    return out.exists()


def check(video: Path, plan: Plan, root: Path | None = None) -> Report:
    """Measure a finished video and save its contact sheet. It never raises: a video that
    cannot be checked is reported as unchecked, not lost."""
    shots = store.reel(plan, root)["shots"]
    planned = sum(int(s["frames"]) for s in shots) / store.FPS
    problems: list[str] = []
    video_s, audio_s = 0.0, None
    try:
        video_s, audio_s = _probe(video)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        problems.append(f"the video could not be measured: {exc}")
    else:
        if audio_s is None:
            problems.append("the video has no sound")
        elif abs(audio_s - video_s) > LENGTH_SLACK_S:
            problems.append(f"the sound is {audio_s:.1f} s and the picture {video_s:.1f} s")
        if abs(video_s - planned) > LENGTH_SLACK_S:
            problems.append(f"the video is {video_s:.1f} s but the shots add up to {planned:.1f} s")
    folder = store.folder(plan.draft, root) / "checks"
    sheet = folder / f"{video.stem}.jpg"
    if not _sheet(video, plan, shots, sheet):
        problems.append("no contact sheet could be made")
    report = Report(
        video_s=round(video_s, 2),
        audio_s=None if audio_s is None else round(audio_s, 2),
        planned_s=round(planned, 2),
        sheet=str(sheet) if sheet.exists() else "",
        problems=problems,
    )
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{video.stem}.json").write_text(report.model_dump_json(indent=1), encoding="utf-8")
    return report
