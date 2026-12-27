"""Answers worded to be heard, and speech written down in any language (ADR-285). No network."""

from __future__ import annotations

import urllib.error
import urllib.request
from email.message import Message
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from eulerlab.api import assistant_routes
from eulerlab.assistant import chat, ear, hindi, mac_voice, private, spoken
from eulerlab.llm import client

CONFIG = client.load_config()
STIFF = (
    "Nifty 50 closed at 25,280.40, down 0.96%. Bank Nifty fell 0.71% to 54,102.35. "
    "Midcap 150 lost 0.54%, India VIX rose 4.2% to 12.66 and 1,069 stocks advanced."
)
HUMAN = "The market had a weak day. Nifty fell about 1% and ended near 25,280."


@pytest.fixture
def says(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What each model replies, by name; `asked` lists who was asked."""
    talk: dict[str, Any] = {"asked": []}
    names = ("gemini-lite", "groq")

    def complete(system: str, user: str, *, chosen: client.Provider) -> chat.Answer:
        talk["asked"].append(chosen.name)
        said = talk.get(chosen.name)
        if said is None:
            raise chat.ModelUnavailable("busy")
        return chat.Answer(said, chosen.name, chosen.model, "")

    monkeypatch.setattr(chat, "complete", complete)
    monkeypatch.setattr(chat, "quick_choices", lambda: [CONFIG.get(names[0])])
    monkeypatch.setattr(chat, "provider", lambda *_a, **_k: CONFIG.get(names[1]))
    monkeypatch.setattr(private, "_live_books", list)
    return talk


def test_a_list_of_figures_is_said_again_and_a_good_answer_is_left_alone(says: Any) -> None:
    says["gemini-lite"] = HUMAN
    assert spoken.human(STIFF, "how was the market", "en", aloud=True) == HUMAN
    assert spoken.human(HUMAN, "how was the market", "en", aloud=True) == HUMAN
    assert spoken.human(STIFF, "how was the market", "en", aloud=False) == STIFF, "on a screen"
    assert says["asked"] == ["gemini-lite"]


def test_a_changed_figure_is_never_spoken(says: Any) -> None:
    says["gemini-lite"] = "Nifty fell 1.2% yesterday."
    assert spoken.human(STIFF, "how was the market", "en", aloud=True) == STIFF
    says["groq"] = HUMAN
    assert spoken.human(STIFF, "how was the market", "en", aloud=True) == HUMAN


def test_an_english_answer_to_a_hindi_question_is_put_in_hindi(says: Any) -> None:
    says["gemini-lite"] = "कल मार्केट थोड़ा कमज़ोर रहा, निफ्टी करीब 1% गिरा।"
    for aloud in (True, False):
        assert "मार्केट" in spoken.human(HUMAN, "कल मार्केट कैसा था?", hindi.HI, aloud=aloud)


def test_a_live_books_figures_are_worded_only_by_who_keeps_nothing(
    says: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(private, "_live_books", lambda: ["one"])
    says["gemini-lite"] = says["groq"] = HUMAN
    assert spoken.human(STIFF, "how was the market", "en", aloud=True) == HUMAN
    assert says["asked"] == ["groq"]


@pytest.mark.parametrize(
    ("said", "tongue"),
    [
        ("tell me in hindi how is the market", "hi"),
        ("केवल हिंदी में जवाब दो", "hi"),
        ("nifty kaisa hai, answer in english", "en"),
        ("simple hindi mein samjhao yeh kya hai", "hinglish"),
        ("how is the market", "en"),
    ],
)
def test_the_language_is_the_one_asked_for_else_the_one_spoken(said: str, tongue: str) -> None:
    assert hindi.of_talk([{"role": "user", "content": said}]) == tongue


# --- hearing ----------------------------------------------------------------------------------


def _part(text: str, silent: float = 0.0) -> dict[str, Any]:
    return {"text": text, "no_speech_prob": silent}


@pytest.fixture
def groq(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-value-for-unit-tests")
    monkeypatch.setenv(chat.ZDR_ENV, "1")


@pytest.mark.usefixtures("groq")
def test_speech_is_written_in_its_own_language(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[tuple[str, str]] = []

    def send(chosen: client.Provider, _: bytes, __: str, language: str) -> dict[str, Any]:
        asked.append((chosen.model, language))
        text = "निफ्टी कैसा है" if language else "نفٹی کیسا ہے"
        return {"segments": [_part(text), _part("Thank you.", 0.9)]}

    monkeypatch.setattr(ear, "_send", send)
    assert ear.hear(b"sound", "audio/webm;codecs=opus") == "निफ्टी कैसा है", "not in Urdu letters"
    assert asked == [(ear.MODELS[0], ""), (ear.MODELS[0], "hi")]


@pytest.mark.usefixtures("groq")
@pytest.mark.parametrize("part", [_part("Thank you.", 0.9), _part(ear.NAMES)])
def test_silence_is_not_a_question(monkeypatch: pytest.MonkeyPatch, part: Any) -> None:
    monkeypatch.setattr(ear, "_send", lambda *_: {"segments": [part]})
    with pytest.raises(ear.Unheard, match="Nothing was heard") as caught:
        ear.hear(b"sound", "audio/webm")
    assert not caught.value.off


@pytest.mark.usefixtures("groq")
def test_a_noise_heard_as_portuguese_is_not_a_question(monkeypatch: pytest.MonkeyPatch) -> None:
    heard = {"language": "Portuguese", "segments": [_part("Obrigado.", 0.03)]}
    monkeypatch.setattr(ear, "_send", lambda *_: heard)
    with pytest.raises(ear.Unheard, match="Nothing was heard"):
        ear.hear(b"sound", "audio/webm")
    heard["language"] = "English"
    assert ear.hear(b"sound", "audio/webm") == "Obrigado."


def test_no_sound_leaves_until_groq_keeps_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-value-for-unit-tests")
    monkeypatch.delenv(chat.ZDR_ENV, raising=False)
    monkeypatch.setattr(ear, "_send", lambda *_: pytest.fail("sent"))
    with pytest.raises(ear.Unheard, match="Zero Data Retention") as caught:
        ear.hear(b"sound", "audio/webm")
    assert caught.value.off


def test_the_form_holds_the_sound_and_no_name_of_ours() -> None:
    body, kind = ear._form({"model": "m"}, b"\x00sound", "audio/webm")
    assert b"\x00sound" in body and kind.split("boundary=")[1].encode() in body
    assert "euler" not in (ear.USER_AGENT + ear.NAMES).lower()


@pytest.mark.usefixtures("groq")
def test_a_switched_off_speech_model_says_where_to_allow_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tried: list[str] = []

    def blocked(request: Any, timeout: float) -> Any:
        tried.append(request.full_url)
        body = BytesIO(b'{"error": {"code": "model_permission_blocked_org"}}')
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", Message(), body)

    monkeypatch.setattr(urllib.request, "urlopen", blocked)
    with pytest.raises(
        ear.Unheard, match=r"whisper-large-v3 switched off.*settings/limits"
    ) as said:
        ear.hear(b"sound", "audio/webm")
    assert said.value.off and len(tried) == 2, "the other model may be allowed"


def test_somebody_waiting_to_hear_is_not_kept_by_a_busy_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    both = [CONFIG.get("gemini-flash"), CONFIG.get("gemini-lite")]
    monkeypatch.setattr(chat, "first_choices", lambda **_: both)
    ready = chat.quick_choices()
    assert [p.name for p in ready] == ["gemini-lite", "gemini-flash"]
    assert max(p.timeout_seconds for p in ready) == chat.QUICK_SECONDS


# --- reading aloud ----------------------------------------------------------------------------


def test_a_voice_never_reads_the_other_language() -> None:
    listed = (
        "Aman                en_IN    # Hello\nRishi  en_IN    # Hello\nLekha   hi_IN    # नमस्ते\n"
    )
    voices = tuple((m["name"], m["lang"]) for m in mac_voice._LISTED.finditer(listed))
    assert mac_voice.pick(voices, "24 दिसंबर") == "Lekha"
    assert mac_voice.pick(voices, "Nifty fell") == "Rishi"
    assert mac_voice.pick(voices[:2], "24 दिसंबर") == "", "it would read only the 24"
    assert mac_voice.pick((*voices, ("Tara (Premium)", "en_IN")), "Nifty") == "Tara (Premium)"


def test_the_mac_makes_the_whole_sound(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = tmp_path / "say"
    fake.write_text(
        '#!/bin/sh\nif [ "$2" = "?" ]; then echo "Lekha   hi_IN    # x"; exit; fi\ncat > "$4"\n'
    )
    fake.chmod(0o755)
    mac_voice._listed.cache_clear()
    monkeypatch.setattr("shutil.which", lambda _: str(fake))
    said = assistant_routes.assistant_say(assistant_routes.SayRequest(text="-v आज छुट्टी है।"))
    assert bytes(said.body).decode() == "-v आज छुट्टी है।" and said.media_type == "audio/wav"
    monkeypatch.setattr("shutil.which", lambda _: None)
    none = assistant_routes.assistant_say(assistant_routes.SayRequest(text="आज"))
    assert none.status_code == 204
    mac_voice._listed.cache_clear()
