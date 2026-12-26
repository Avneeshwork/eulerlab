"""An answer read by this Mac's own voice, as a sound the page plays (ADR-286).

A browser reads through a voice engine it does not report on well: on 2026-12-26 an answer
stopped part way and nothing said so. `say` writes the whole sound first, so what plays is
whole. Nothing leaves this computer.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

RATE = 22_050
MOST = 1_000
"""Letters in one reading. The page sends an answer in pieces (`pieces` in `voice.ts`)."""

_LISTED = re.compile(r"^(?P<name>.+?)\s+(?P<lang>[a-z]{2,3}_[A-Z0-9]+)\s+#", re.MULTILINE)
_HINDI = re.compile(r"[\u0900-\u097f]")
_FULLER = re.compile(r"premium|enhanced", re.IGNORECASE)
_KNOWN = ("Lekha", "Rishi")
"""The plain voices the page used before, picked over the others of their language."""


@lru_cache(maxsize=1)
def _listed(say: str) -> tuple[tuple[str, str], ...]:
    done = subprocess.run([say, "-v", "?"], capture_output=True, text=True, timeout=20, check=False)
    return tuple((m["name"].strip(), m["lang"]) for m in _LISTED.finditer(done.stdout))


def pick(voices: tuple[tuple[str, str], ...], text: str) -> str:
    """A Hindi voice for Hindi script, else Indian English. "" for none: never a voice of the
    other language, which would read only the figures."""
    wanted = "hi_IN" if _HINDI.search(text) else "en_IN"
    names = [name for name, lang in voices if lang == wanted]
    names.sort(key=lambda n: (not _FULLER.search(n), n not in _KNOWN))
    return names[0] if names else ""


def read(text: str) -> bytes:
    """The text spoken, as a WAV. b"" where this computer cannot: the browser reads instead."""
    say = shutil.which("say")
    if not say or not text.strip():
        return b""
    try:
        voice = pick(_listed(say), text)
        if not voice:
            return b""
        with tempfile.TemporaryDirectory() as folder:
            sound = Path(folder) / "said.wav"
            # The words go in on stdin, so a line that starts with "-" is never an option.
            command = [say, "-v", voice, "-o", str(sound), "--file-format=WAVE"]
            command += [f"--data-format=LEI16@{RATE}", "-f", "-"]
            # Without a UTF-8 locale `say` may misread Hindi letters.
            done = subprocess.run(
                command,
                input=text.encode(),
                capture_output=True,
                timeout=30,
                check=False,
                env={**os.environ, "LC_ALL": "en_US.UTF-8"},
            )
            return sound.read_bytes() if done.returncode == 0 and sound.exists() else b""
    except (OSError, subprocess.SubprocessError):
        return b""
