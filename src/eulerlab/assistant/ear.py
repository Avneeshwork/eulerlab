"""What was said to the microphone, in words, whichever language it was said in (ADR-285).

A browser hears one language at a time, chosen beforehand, so Hindi said to its English ear
came out as "Hello kitten but that's activities". Whisper hears the language by itself.
It runs at Groq, the host that already answers account questions: it keeps nothing once
Zero Data Retention is on, and `chat.provider` refuses it until then. The sound is not
saved here either. Two models, each with its own free day (research 314).
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
import uuid
from typing import Any

from eulerlab.assistant import chat
from eulerlab.llm import client, limits

MODELS = ("whisper-large-v3", "whisper-large-v3-turbo")
"""The more accurate first. ASSUMPTION: A-258, 10 requests a minute and 100 a day for each."""

MOST_BYTES = 5_000_000
"""About five minutes of speech as a browser records it."""

TIMEOUT = 30
USER_AGENT = "voice-client/1.0"
NAMES = "यहाँ Nifty, Bank Nifty, SBI, paper book और strategy की बात हिंदी और English दोनों में होती है।"
"""What the talk is like: it spells what it hears the same way. A list of English names alone
made it drop "कल" and hear "भाई" as "हाई" (research 314)."""

KINDS = {"audio/webm": "webm", "audio/mp4": "mp4", "audio/ogg": "ogg", "audio/wav": "wav"}
SILENCE = 0.6
"""Whisper makes up words for silence ("Thank you."), and says how sure it is there were none."""

SPOKEN = frozenset({"english", "hindi", "en", "hi"})
NEAR_HINDI = frozenset(
    {
        "urdu",
        "nepali",
        "marathi",
        "punjabi",
        "gujarati",
        "sanskrit",
        "ur",
        "ne",
        "mr",
        "pa",
        "gu",
        "sa",
    }
)
"""Hindi is sometimes taken for one of these. Any other language was a noise: a quiet room was
heard as Portuguese for "thank you" (2026-12-26)."""

_FOREIGN = re.compile(r"[^\W\d_a-zA-Z\u00c0-\u024f\u0900-\u097f]")
"""Letters neither English nor Hindi. Spoken Hindi is sometimes written down as Urdu."""


class Unheard(RuntimeError):
    """No words came back; the message says why. `off` when the browser's own ear should be used."""

    def __init__(self, message: str, *, off: bool = False) -> None:
        super().__init__(message)
        self.off = off


def _form(fields: dict[str, str], audio: bytes, kind: str) -> tuple[bytes, str]:
    edge = uuid.uuid4().hex
    parts = [
        f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    head = f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="said.{KINDS[kind]}"'
    parts += [
        f"{head}\r\nContent-Type: {kind}\r\n\r\n".encode(),
        audio,
        f"\r\n--{edge}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={edge}"


def _send(chosen: client.Provider, audio: bytes, kind: str, language: str) -> dict[str, Any]:
    limits.take(chosen)
    fields = {"model": chosen.model, "response_format": "verbose_json", "temperature": "0"}
    fields |= {"prompt": NAMES} | ({"language": language} if language else {})
    body, form = _form(fields, audio, kind)
    request = urllib.request.Request(
        f"{chosen.base_url.rstrip('/')}/audio/transcriptions",
        data=body,
        headers={
            "Content-Type": form,
            "Authorization": f"Bearer {client._api_key(chosen)}",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            heard = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        if exc.code == 429:
            limits.refused(chosen, detail, exc.headers.get("retry-after"))
        if "model_permission_blocked" in detail:
            # Seen 2026-12-26: a Groq account can have its speech models switched off.
            raise Unheard(
                f"Your Groq account has {chosen.model} switched off. Allow it at "
                "console.groq.com/settings/limits, then speak again.",
                off=True,
            ) from exc
        raise
    return heard if isinstance(heard, dict) else {}


def _words(heard: dict[str, Any]) -> str:
    """What was said, less the stretches where nobody spoke."""
    parts = heard.get("segments")
    if not isinstance(parts, list) or not parts:
        return str(heard.get("text") or "").strip()
    said = [
        str(p.get("text") or "").strip()
        for p in parts
        if isinstance(p, dict) and float(p.get("no_speech_prob") or 0) < SILENCE
    ]
    words = " ".join(part for part in said if part)
    # Over noise it can give back the words it was told to expect.
    return "" if words.strip(" ।.") in NAMES and len(words.split()) > 3 else words


def hear(audio: bytes, kind: str) -> str:
    """The words in a recording, in the language and script they were said in."""
    kind = kind.split(";")[0].strip().lower()
    if kind not in KINDS:
        raise Unheard("This browser records sound in a form that is not read here.", off=True)
    if not audio or len(audio) > MOST_BYTES:
        raise Unheard("That was too long to write down. Ask it in under five minutes.")
    try:
        groq = chat.provider(name=client.load_config().assistant or "groq")
    except (chat.Refused, client.LLMUnavailable) as exc:
        raise Unheard(str(exc), off=True) from exc
    if chat.host_of(groq) not in chat.CONFIRM_ZDR:
        raise Unheard("The assistant's own model is not at the host that hears speech.", off=True)
    why, blocked = "", None
    for model in MODELS:
        chosen = groq.model_copy(
            update={"name": f"groq-{model}", "model": model, "requests_per_minute": 10}
            | {"requests_per_day": 100, "tokens_per_minute": None, "tokens_per_day": None}
        )
        try:
            heard = _send(chosen, audio, kind, "")
            tongue, words = str(heard.get("language") or "").lower(), _words(heard)
            if tongue in NEAR_HINDI or _FOREIGN.search(words):
                words = _words(_send(chosen, audio, kind, "hi"))
            elif tongue and tongue not in SPOKEN:
                words = ""
        except Unheard as exc:
            blocked = blocked or exc
        except limits.Limited as exc:
            why = str(exc)
        except urllib.error.HTTPError as exc:
            why = f"the service that writes down speech answered {exc.code}"
        except (OSError, http.client.HTTPException, ValueError) as exc:
            why = f"the service that writes down speech could not be reached ({type(exc).__name__})"
        else:
            if words:
                return words
            raise Unheard("Nothing was heard. Press the microphone and speak.")
    if blocked:
        raise blocked
    raise Unheard(f"I could not write that down: {why}", off=True)
