"""A question in Hindi or Hinglish is understood, and answered in the same (ADR-270)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

from eulerlab.assistant import chat, everyday, hindi
from eulerlab.last_seen import IST
from eulerlab.llm.client import Provider

LOCAL = Provider(name="ollama", base_url="http://localhost:11434/v1", model="m")


@pytest.mark.parametrize(
    ("said", "script"),
    [
        ("aaj market band hai kya", hindi.HINGLISH),
        ("Reliance ka bhav batao", hindi.HINGLISH),
        ("aur 2023 mein?", hindi.HINGLISH),
        ("आज बाज़ार खुला है क्या?", hindi.HI),
        ("Nifty कितना गिरा", hindi.HI),
        ("is the market open today", hindi.EN),
        ("which strategy is the best to run", hindi.EN),
        ("what are the main risks in my book", hindi.EN),
        ("give me the par value of TCS", hindi.EN),
        ("TCS", ""),
        ("2023?", ""),
        ("main strategy", ""),
    ],
)
def test_the_language_of_a_question(said: str, script: str) -> None:
    assert hindi.language(said) == script


def test_a_follow_up_keeps_the_language_of_the_talk() -> None:
    talk = [{"role": "user", "content": "nifty kitna gira"}, {"role": "assistant", "content": "x"}]
    assert hindi.of_talk([*talk, {"role": "user", "content": "2023?"}]) == hindi.HINGLISH
    assert hindi.of_talk([*talk, {"role": "user", "content": "and which year was worst"}]) == "en"


@pytest.mark.parametrize(
    ("said", "english"),
    [
        ("aaj market band hai kya", "market closed today"),
        ("market kab khulega", "when market open"),
        ("kal market khula tha kya", "market open yesterday"),
        ("kal market khulega?", "market open tomorrow"),
        ("मेरी पेपर बुक्स कैसी चल रही हैं", "how my paper books doing"),
        ("aap kya karte hain", "what do you do"),
        ("tum kya kar rahe ho", "what are you doing"),
        ("आज निफ्टी कितना है", "how much nifty today"),
        ("TCS ka price kitna hai", "tcs price"),
        ("टीसीएस का भाव", "tcs price"),
        ("koi agent atka hai kya", "any agent stuck"),
        ("What do you do?", "What do you do?"),
    ],
)
def test_the_everyday_words_are_read_in_english(said: str, english: str) -> None:
    assert hindi.english(said) == english


@pytest.fixture
def _nse(monkeypatch: pytest.MonkeyPatch) -> None:
    listed = {date(2026, 11, 10): "Diwali *", date(2026, 12, 25): "Christmas"}
    monkeypatch.setattr(everyday, "_named", lambda: listed)


@pytest.mark.usefixtures("_nse")
def test_the_clock_is_answered_in_the_askers_language() -> None:
    christmas = datetime(2026, 12, 25, 11, 0, tzinfo=IST)
    english = everyday.sure("is the market open today", christmas)
    assert "closed today, Friday 25 December" in english
    said = hindi.say(english, hindi.HINGLISH)
    assert said.startswith("Nahi. Aaj, Friday 25 December, market band hai: NSE ki chhutti")
    assert "Monday 28 December" in said
    said = hindi.say(english, hindi.HI)
    assert said.startswith("नहीं। आज, शुक्रवार 25 दिसंबर, मार्केट बंद है")
    assert "सोमवार 28 दिसंबर को 09:15" in said


def _every_clock_answer() -> list[str]:
    asked = ["is the market open", "when does the market open", "next holiday", "what is the date"]
    asked += ["is the market open tomorrow", "was the market open yesterday", "why is nse closed"]
    asked += ["is 26 january a holiday", "is the market open on sunday"]
    times = [datetime(2026, 12, d, h, 5, tzinfo=IST) for d in (23, 25, 26) for h in (8, 11, 17)]
    return [a for q in asked for t in times if (a := everyday.sure(q, t))]


@pytest.mark.usefixtures("_nse")
def test_no_clock_answer_is_left_in_english() -> None:
    answers = _every_clock_answer()
    assert len(answers) > 40
    for answer in answers:
        if "check for a special session" in answer:
            continue
        for script in (hindi.HI, hindi.HINGLISH):
            assert hindi.say(answer, script), answer


def test_an_answer_with_no_fixed_form_is_not_half_translated() -> None:
    mixed = "The market is open now. It closes at 15:30, in 2 h.\nIron ore was quiet."
    assert hindi.say(mixed, hindi.HI) == ""
    assert everyday.shown("Iron ore was quiet.", hindi.HI).endswith("Iron ore was quiet.")
    assert everyday.shown("Iron ore was quiet.", "") == "Iron ore was quiet."


def test_a_figure_is_the_same_in_every_language() -> None:
    line = "Best: Quality momentum (book 4): +₹5,157, +8.98%"
    for script in (hindi.HI, hindi.HINGLISH):
        said = hindi.say(line, script)
        assert "Quality momentum (book 4): +₹5,157, +8.98%" in said


def test_nobody_could_answer_is_said_in_their_language() -> None:
    spent = "The last 30 of 100 requests a day are kept for your own questions"
    assert "limit" in everyday.cannot(spent, hindi.HINGLISH)
    assert "सीमा" in everyday.cannot(spent, hindi.HI)
    assert everyday.cannot(spent).startswith("I can't answer that right now.")


def test_the_model_is_told_which_language_to_answer_in() -> None:
    sent: list[dict[str, Any]] = []

    def post(_: Any, payload: dict[str, Any]) -> dict[str, Any]:
        sent.append(payload)
        return {"choices": [{"message": {"content": "ठीक"}}]}

    def rule(*turns: str) -> str:
        chat.ask(
            [{"role": "user", "content": t} for t in turns], post=post, system="S", chosen=LOCAL
        )
        return str(sent[-1]["messages"][0]["content"])

    assert "Devanagari script" in rule("निफ्टी कितना गिरा")
    assert "never Devanagari" in rule("nifty kitna gira")
    assert rule("how much did nifty fall") == "S"
    assert "in English" in rule("nifty kitna gira", "and which was the worst year")


@pytest.mark.parametrize("said", ["Uh", "um, uh", "Huh", "उह"])
def test_a_noise_is_not_a_question(said: str) -> None:
    assert everyday.unclear(said).startswith("I did not catch that")


def test_a_sentence_cut_off_is_asked_for_again() -> None:
    assert "stopped at" in everyday.direct("I want to get a stock that")
    assert "stopped at" in everyday.direct("Huh should I")
    assert "ruk gaya" in everyday.direct("mujhe aisa stock batao jo")
    for whole in ("what is it for", "2023 mein?", "nifty ka", "which strategy should I run"):
        assert everyday.unclear(whole) == ""


def test_hindi_is_not_counted_six_times_over() -> None:
    text = "मेरी पेपर बुक्स कैसी चल रही हैं और सबसे खराब कौन सी है"
    empty = chat.estimate_tokens({"t": ""})
    assert 15 <= chat.estimate_tokens({"t": text}) - empty <= 45


def test_what_the_panel_was_asked_is_kept_here(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.api import assistant_routes as routes

    monkeypatch.setattr(routes, "home", lambda: tmp_path)
    request = routes.ChatRequest(messages=[routes.Turn(role="user", content="नमस्ते")], page="Today")
    assert routes.assistant_chat(request)["text"].startswith("नमस्ते")
    row = json.loads((tmp_path / routes.ASKED).read_text(encoding="utf-8"))
    assert (row["page"], row["question"], row["by"]) == ("Today", "नमस्ते", "our data")


def test_a_short_follow_up_is_not_read_alone() -> None:
    def talk(*said: str) -> list[dict[str, str]]:
        return [{"role": "user", "content": s} for s in said]

    assert everyday.follows(talk("2023 mein kitna", "aur nifty?"))
    assert everyday.follows(talk("best paper book", "and the worst?"))
    assert not everyday.follows(talk("aur nifty?"))
    assert not everyday.follows(talk("hello", "And which strategy have best return"))
    assert not everyday.follows(talk("best strategy", "aaj nifty kitna hai"))
