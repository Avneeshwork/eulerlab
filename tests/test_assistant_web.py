"""The public web for what our own data does not hold (ADR-268)."""

from __future__ import annotations

import io
import json
import urllib.parse
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

import pytest

from eulerlab.assistant import chat, tools, web
from eulerlab.ingest import market_news, news
from eulerlab.llm.client import Provider

SEARCH = market_news.search_rss
"""Kept before `conftest` takes it offline: what it asks is under test here."""


def _rss(*titles: str) -> bytes:
    at = format_datetime(datetime.now(UTC) - timedelta(days=3))
    items = "".join(
        f"<item><title>{t} - Mint</title><pubDate>{at}</pubDate><link>https://x/{i}</link>"
        f"<source>Mint</source></item>"
        for i, t in enumerate(titles)
    )
    return f"<rss><channel>{items}</channel></rss>".encode()


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    urls: list[str] = []

    def rss(url: str, **_: Any) -> bytes:
        urls.append(urllib.parse.unquote(url))
        return _rss("RBI holds repo rate at 5.25%", "RBI holds repo rate at 5.25%")

    def wiki(request: Any, timeout: int = 0) -> io.BytesIO:
        urls.append(urllib.parse.unquote_plus(request.full_url))
        page = {"title": "Repo rate", "index": 1, "extract": "The rate at which the RBI lends."}
        return io.BytesIO(json.dumps({"query": {"pages": {"1": page}}}).encode())

    monkeypatch.setattr(market_news, "search_rss", SEARCH)
    monkeypatch.setattr(news, "_open", rss)
    monkeypatch.setattr("urllib.request.urlopen", wiki)
    return urls


def test_a_story_comes_with_its_publisher_and_its_day(asked: list[str]) -> None:
    said = web.search("RBI repo rate")
    assert said.count("Mint: RBI holds repo rate at 5.25%") == 1
    assert "not checked here" in said and "Repo rate: The rate at which" in said
    assert any("RBI repo rate when:30d" in url for url in asked)


def test_a_key_never_leaves_in_a_search(asked: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "eulerlab.assistant.web.redact.scrub", lambda text: text.replace("sk-secret-1", "[removed]")
    )
    web.search("what is sk-secret-1 " + "word " * 40)
    assert len(asked) == 2 and not any("sk-secret" in url or "word " * 13 in url for url in asked)


def test_a_dead_line_is_said_and_costs_nothing_else(
    asked: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: Any, **__: Any) -> bytes:
        raise OSError("no route")

    monkeypatch.setattr(news, "_open", down)
    said = web.search("RBI repo rate")
    assert "could not be reached (OSError)" in said and "Repo rate: The rate" in said


def test_the_panel_and_the_desks_offer_it() -> None:
    assert "web" in chat.PANEL_TOOLS and "web" in tools.TOOLS


def test_not_held_is_looked_for_outside(monkeypatch: pytest.MonkeyPatch) -> None:
    local = Provider(name="ollama", base_url="http://localhost:11434/v1", model="m")
    said = iter(["not held", "The RBI held its repo rate, says Mint."])
    asked: list[str] = []

    def post(_: Any, payload: dict[str, Any]) -> dict[str, Any]:
        asked.append(str(payload["messages"][0]["content"]))
        return {"choices": [{"message": {"content": next(said)}}]}

    turns = [{"role": "user", "content": "what did RBI do"}]
    answer = chat.ask_any(turns, first=local, post=post, system="S")
    assert answer.text.endswith("says Mint.")
    assert "Call `web`" not in asked[0] and "Call `web`" in asked[1]


def test_when_the_second_try_fails_the_first_reply_stands(monkeypatch: pytest.MonkeyPatch) -> None:
    local = Provider(name="ollama", base_url="http://localhost:11434/v1", model="m")
    replies = iter([{"choices": [{"message": {"content": "not held"}}]}])

    def post(*_: Any) -> dict[str, Any]:
        try:
            return next(replies)
        except StopIteration:
            raise chat.ModelUnavailable("used up") from None

    monkeypatch.setattr(chat, "_alternatives", lambda _: [])
    turns = [{"role": "user", "content": "what did RBI do"}]
    assert chat.ask_any(turns, first=local, post=post, system="S").text == "not held"


@pytest.mark.parametrize(
    ("asked_for", "leaves"),
    [
        ("Tata Motors news December 2026", "Tata Motors news December 2026"),
        ("RBI repo rate 6% Union Budget 2027", "RBI repo rate 6% Union Budget 2027"),
        ("news for my 250 shares of TCS worth ₹4,52,700", "news for my of TCS worth"),
        ("is Rs 5.2 lakh in Infosys safe", "is in Infosys safe"),
        ("call 9876543210 me@example.com margin rule", "call margin rule"),
        ("order 1234-5678-90 TCS", "order TCS"),
        ("why india_sharpe_momentum_opt H-0198 failed", "why failed"),
        ("a1b2c3d4e5f6 delta exchange", "delta exchange"),
    ],
)
def test_nothing_about_the_operator_is_searched_for(asked_for: str, leaves: str) -> None:
    assert web.fit_to_leave(asked_for) == leaves


@pytest.mark.parametrize("words", ["my Zerodha account balance", "मेरे खाते में कितना पैसा है"])
def test_an_account_is_never_searched_for(asked: list[str], words: str) -> None:
    assert "Nothing was sent" in web.search(words)
    assert asked == []
