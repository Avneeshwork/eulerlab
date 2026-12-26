"""The free models' limits are kept across programs (`llm/limits.py`). No network."""

from __future__ import annotations

import urllib.error
import urllib.request
from email.message import Message
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest

from eulerlab.assistant import chat
from eulerlab.llm import client, limits, usage

CONFIG = client.load_config(Path(__file__).resolve().parents[1] / "config" / "llm.yaml")
HELIUM = CONFIG.get("gemini-helium")
START = 1_798_266_000.0  # 26 December 2026, 11:50 IST


class Clock:
    def __init__(self) -> None:
        self.at = START
        self.slept: list[float] = []

    def now(self) -> float:
        return self.at

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.at += seconds


def _take(clock: Clock, chosen: client.Provider = HELIUM) -> None:
    limits.take(chosen, now=clock.now, sleep=clock.sleep)


def test_every_free_model_has_a_limit_a_minute() -> None:
    assert [p.name for p in CONFIG.providers if p.free and not p.requests_per_minute] == []


def test_a_full_minute_waits_and_then_goes_on() -> None:
    clock = Clock()
    for _ in range(5):
        _take(clock)
        clock.at += 6
    assert clock.slept == []
    _take(clock)
    assert sum(clock.slept) == pytest.approx(limits.MINUTE - 30)


def test_a_long_queue_goes_to_the_next_model_instead() -> None:
    clock = Clock()
    for _ in range(5):
        _take(clock)
    with pytest.raises(limits.Limited, match="this minute"):
        _take(clock)
    assert limits.sent_today(HELIUM, now=clock.now) == 5


def test_the_day_counts_requests_that_got_no_answer() -> None:
    clock = Clock()
    for _ in range(20):
        _take(clock)
        clock.at += 60
    with pytest.raises(limits.Limited, match="20 requests in 24 hours"):
        _take(clock)
    clock.at += limits.DAY
    _take(clock)


def test_a_used_up_day_at_google_is_left_alone_until_its_midnight() -> None:
    clock = Clock()
    detail = '{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}'
    limits.refused(HELIUM, detail, now=clock.now)
    with pytest.raises(limits.Limited, match="13:30 IST"):
        _take(clock)
    _take(clock, CONFIG.get("gemini-lite"))
    clock.at += 2 * 3600
    _take(clock)


def test_a_refusal_is_remembered_and_the_next_request_is_not_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-value-for-unit-tests")
    sent: list[Any] = []

    def busy(request: Any, timeout: float) -> Any:
        sent.append(request)
        body = BytesIO(b'{"retryDelay": "90s"}')
        raise urllib.error.HTTPError("https://x", 429, "Too Many Requests", Message(), body)

    monkeypatch.setattr(urllib.request, "urlopen", busy)
    payload = {"model": HELIUM.model, "messages": [{"role": "user", "content": "What is beta?"}]}
    with pytest.raises(chat.ModelUnavailable):
        chat._send(HELIUM, payload)
    with pytest.raises(chat.RateLimited, match="limit is reached"):
        chat._send(HELIUM, payload)
    assert len(sent) == 1 and usage.day_requests(HELIUM.name, HELIUM.model) == 0
