"""Draws a film on this computer and saves it as a video (ADR-257).

    the screen's own `/studio` page, in a hidden Chrome
      -> draws frame 0, 1, 2 ... with the code the preview uses
      -> hands each to a small server here, on this computer only
      -> straight into ffmpeg with your voice: no frame is ever kept on disk

Nothing is uploaded. The server listens on 127.0.0.1, on a port picked for the
run, behind a path nobody else can guess, and ends with it.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from eulerlab.disk import free_gb
from eulerlab.film import checks, store
from eulerlab.film.plan import Plan, Shot
from eulerlab.film.sound import soundtrack

CHROME = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
    "/opt/pw-browsers/chromium",
)
ROOM_GB = 3.0
"""A film stops before the disk has less than this left."""
STALL_S = 60.0
"""No frame for this long, and the run has failed."""
MAX_FRAME = 20_000_000


MAX_TAKE_S = 60
CLEAN = (
    "highpass=f=70,"
    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
    "loudnorm=I=-16:TP=-1.5"
)
"""Rumble out, silence off both ends, every take equally loud."""


class Failed(RuntimeError):
    """The film could not be made; the text says why, for a person."""


def _tool(names: tuple[str, ...], what: str) -> str:
    for name in names:
        found = name if Path(name).is_file() else shutil.which(name)
        if found:
            return found
    raise Failed(f"{what} is not installed on this computer")


def _cleaned(raw: Path, out: Path) -> bool:
    """`raw` as an even, trimmed recording at `out`. False when nothing is heard in it."""
    part = out.with_suffix(".part.wav")
    command = [_tool(("ffmpeg",), "ffmpeg"), "-v", "error", "-y", "-i", str(raw), "-af", CLEAN]
    command += ["-t", str(MAX_TAKE_S), "-ac", "1", "-ar", str(store.RATE)]
    command += ["-c:a", "pcm_s16le", str(part)]
    try:
        done = subprocess.run(command, capture_output=True, timeout=60, check=False)
        if done.returncode or not part.exists() or store.seconds(part) < 0.3:
            return False
        part.replace(out)
        return True
    finally:
        part.unlink(missing_ok=True)


def record(plan: Plan, shot: Shot, sound: bytes, root: Path | None = None) -> Path:
    """Keep a take, cleaned. ValueError when it cannot be read or nothing is heard in it."""
    path = store.take(plan, shot, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A file, not a pipe: Safari's recordings cannot be read without going back in them.
    raw = path.with_suffix(".raw")
    raw.write_bytes(sound)
    try:
        if not _cleaned(raw, path):
            msg = "nothing was heard in that recording; check the microphone and try again"
            raise ValueError(msg)
    finally:
        raw.unlink(missing_ok=True)
    return path


def _steady(command: list[str], line: str, raw: Path) -> bool:
    """Read a line until two readings in a row are as long as each other.

    On a busy Mac `say` now and then reads a line half as fast again, or slower, and says
    nothing about it (measured 2026-12-25: 6.9 seconds for a line that takes 4.2)."""
    before = 0.0
    for _ in range(4):
        done = subprocess.run(
            command, input=line.encode(), capture_output=True, timeout=60, check=False
        )
        if done.returncode or not raw.exists():
            return False
        now = store.seconds(raw)
        if abs(now - before) <= 0.03 * now:
            break
        before = now
    return True


def speak(plan: Plan, root: Path | None = None, stop: threading.Event | None = None) -> int:
    """Have the Mac read every line you have not recorded. Returns how many it read.

    0 where there is no `say` (any computer but a Mac) or no such voice: the film then
    has music only, as it had before."""
    voice, say = store.mac_voice(root), shutil.which("say")
    made = 0
    for shot in plan.shots if voice and say else ():
        if store.heard(plan, shot, voice, root) or (stop is not None and stop.is_set()):
            continue
        out = store.spoken(plan, shot, voice, root)
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = out.with_suffix(".raw.wav")
        # The words go in on stdin, so a line that starts with "-" is never an option.
        command = [str(say), "-v", voice, "-r", "172", "-o", str(raw), "-f", "-"]
        command.append(f"--data-format=LEI16@{store.RATE}")
        try:
            if not _steady(command, shot.say, raw):
                break
            made += _cleaned(raw, out)
        finally:
            raw.unlink(missing_ok=True)
    return made


def ui_origin(wanted: str = "") -> str:
    """Where the screens are served. Only ever this computer."""
    for origin in (wanted, os.environ.get("EULERLAB_UI", ""), "http://127.0.0.1:3000"):
        if re.fullmatch(r"http://(?:127\.0\.0\.1|localhost)(?::\d+)?", origin):
            return origin
    raise AssertionError


def _encoder(ffmpeg: str) -> list[str]:
    listed = subprocess.run(
        [ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True, check=False
    )
    if "h264_videotoolbox" in listed.stdout:
        return ["-c:v", "h264_videotoolbox", "-q:v", "68", "-profile:v", "high"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "19"]


def render(
    plan: Plan,
    *,
    origin: str = "",
    root: Path | None = None,
    base: Path | None = None,
    progress: Callable[[int, int], None] = lambda _done, _total: None,
    stop: threading.Event | None = None,
    checked: Callable[[checks.Report], None] = lambda _report: None,
) -> Path:
    """Make the film and return where it is. Raises `Failed` with a reason, leaving no half video.

    Takes cut in the middle of a sound stop it before it starts (ADR-297). When it is done,
    `checked` is given the measurements and the contact sheet of the finished video."""
    ffmpeg = _tool(("ffmpeg",), "ffmpeg")
    chrome = _tool(CHROME, "Google Chrome")
    site = ui_origin(origin)
    folder = base or store.videos(root)
    if free_gb(folder) < ROOM_GB:
        raise Failed(f"under {ROOM_GB:.0f} GB is free on the disk; make room and try again")
    speak(plan, root, stop)
    if bad := checks.cut_problems(plan, root):
        raise Failed("; ".join(bad) + ". Cut your recording on the pauses between lines.")
    out = store.next_video(plan, folder, draft=store.guided(plan, root) > 0)
    reel = store.reel(plan, root)
    pictures: int = reel.get("pictures", 1)
    total = sum(int(s["frames"]) for s in reel["shots"]) * pictures
    key = f"/{secrets.token_urlsafe(18)}"
    lock = threading.Lock()
    state: dict[str, Any] = {"next": 0, "at": time.monotonic(), "error": ""}
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part.mp4")

    with tempfile.TemporaryDirectory(
        prefix="eulerlab-film-", ignore_cleanup_errors=True
    ) as scratch:
        sound = Path(scratch) / "sound.wav"
        soundtrack(plan, sound, root)
        command = [ffmpeg, "-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg"]
        command += ["-framerate", str(store.FPS * pictures), "-i", "pipe:0", "-i", str(sound)]
        command += [
            *_encoder(ffmpeg),
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        ]
        command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
        command += [
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(part),
        ]
        errors = (Path(scratch) / "ffmpeg.txt").open("w+b")
        coder = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors)
        assert coder.stdin is not None
        pipe = coder.stdin

        class Desk(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                return

            def _reply(self, code: int, body: bytes = b"") -> None:
                self.send_response(code)
                self.send_header("Access-Control-Allow-Origin", site)
                self.send_header("Access-Control-Allow-Headers", "*")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self) -> None:
                self._reply(204)

            def do_GET(self) -> None:
                if self.path == f"{key}/reel":
                    self._reply(200, json.dumps(reel).encode())
                else:
                    self._reply(404)

            def do_POST(self) -> None:
                size = int(self.headers.get("Content-Length") or 0)
                if size > MAX_FRAME:
                    self._reply(413)
                    return
                body = self.rfile.read(size)
                if self.path == f"{key}/error":
                    state["error"] = body.decode(errors="replace")[:300] or "the page failed"
                    self._reply(200)
                    return
                with lock:
                    if self.path != f"{key}/frame/{state['next']}" or state["next"] >= total:
                        self._reply(409)
                        return
                    try:
                        pipe.write(body)
                    except (OSError, ValueError):
                        state["error"] = "ffmpeg stopped"
                    state["next"] += 1
                    state["at"] = time.monotonic()
                self._reply(200)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Desk)
        threading.Thread(target=server.serve_forever, name="film-frames", daemon=True).start()
        page = f"{site}/studio#http://127.0.0.1:{server.server_port}{key}"
        flags = [
            "--headless=new",
            f"--user-data-dir={scratch}/chrome",
            "--no-first-run",
            "--mute-audio",
        ]
        flags += ["--disable-extensions", "--disable-sync", "--disable-background-networking"]
        flags += [f"--window-size={'1920,1080' if plan.wide else '1080,1920'}", "--hide-scrollbars"]
        # It signs in nowhere, so it must never ask for the keychain (it did, 2026-12-25).
        flags += ["--use-mock-keychain", "--password-store=basic"]
        if os.uname().sysname == "Darwin":
            flags.append("--use-angle=metal")
        else:
            flags += ["--no-sandbox", "--enable-unsafe-swiftshader"]
        browser = subprocess.Popen(
            [chrome, *flags, page], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        if caffeinate := shutil.which("caffeinate"):
            # A long film takes minutes; the Mac stays awake while its browser is open.
            subprocess.Popen([caffeinate, "-i", "-w", str(browser.pid)])
        try:
            while state["next"] < total:
                time.sleep(0.25)
                progress(state["next"], total)
                if stop is not None and stop.is_set():
                    raise Failed("stopped by you")
                if state["error"]:
                    raise Failed(state["error"])
                if browser.poll() is not None:
                    raise Failed("the hidden browser closed before the film was done")
                if time.monotonic() - state["at"] > STALL_S:
                    raise Failed(
                        f"no picture came from {site}/studio for a minute; are the screens running?"
                    )
                if free_gb(out) < ROOM_GB:
                    raise Failed(f"the disk fell under {ROOM_GB:.0f} GB free")
            pipe.close()
            if coder.wait(timeout=120):
                errors.seek(0)
                raise Failed(f"ffmpeg failed: {errors.read()[-300:].decode(errors='replace')}")
            part.rename(out)
            progress(total, total)
        finally:
            for process in (browser, coder):
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            server.shutdown()
            server.server_close()
            errors.close()
            part.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                out.parent.rmdir()  # only when a failed first try left it empty
    checked(checks.check(out, plan, root))
    return out
