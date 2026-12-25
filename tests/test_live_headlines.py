"""Indian headlines on Today (ADR-258)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from eulerlab.ingest import market_news
from eulerlab.live import headlines

NOW = datetime(2026, 12, 24, 8, 0, tzinfo=UTC)


def row(title: str, topic: str, minutes: int, publisher: str = "Mint") -> dict[str, Any]:
    return {
        "title": title,
        "link": "https://news.google.com/rss/articles/x",
        "publisher": publisher,
        "symbols": [topic],
        "event_time": (NOW - timedelta(minutes=minutes)).isoformat(),
    }


def test_stories_are_newest_first_and_said_once() -> None:
    out = headlines.tidy(
        [
            row("Nifty ends higher", "Markets", 30),
            row("FII buying returns", "Flows", 10),
            row("Nifty Ends Higher!", "Flows", 5),
            row("From tomorrow", "Markets", -60),
        ],
        NOW,
    )
    assert [r["title"] for r in out] == ["Nifty Ends Higher!", "FII buying returns"]
    assert out[0]["topics"] == ["Flows", "Markets"]


def test_a_busy_topic_leaves_room_for_a_quiet_one() -> None:
    busy = [row(f"Rates story {i}", "Economy", i) for i in range(80)]
    out = headlines.tidy([*busy, row("Paytm shares fall", "Companies", 900)], NOW)
    assert len(out) == headlines.SHARE + 1
    assert out[0]["title"] == "Rates story 0" and out[-1]["topics"] == ["Companies"]


def test_a_failed_search_costs_only_its_topic(monkeypatch: pytest.MonkeyPatch) -> None:
    def ask(topic: str, words: str, now: datetime) -> list[dict[str, Any]]:
        if topic == "Flows":
            raise OSError("unreachable")
        return [row(f"{topic} story", topic, 60 * 24 * 400)]

    feed = headlines.Headlines(ask)
    feed.refresh()
    got = feed.latest()
    assert got["live"] is True and got["problem"] == ""
    assert {t for r in got["items"] for t in r["topics"]} == {*headlines.TOPICS} - {"Flows"}


def test_the_page_is_answered_before_google_is(monkeypatch: pytest.MonkeyPatch) -> None:
    asked, go = threading.Event(), threading.Event()

    def ask(topic: str, words: str, now: datetime) -> list[dict[str, Any]]:
        asked.set()
        go.wait(5)
        raise OSError("no route to Google")

    held = [
        row("RBI holds rates", "policy", 60) | {"matched": True},
        row("Fed minutes", "global", 50) | {"matched": True},
    ]
    monkeypatch.setattr(market_news, "held", lambda: held)
    feed = headlines.Headlines(ask)
    first = feed.latest()
    assert first["live"] is False and first["refreshing"] is True
    assert [r["title"] for r in first["items"]] == ["RBI holds rates"], "India stories only"
    assert asked.wait(5)
    go.set()
    for t in threading.enumerate():
        if t.name == "headlines":
            t.join(5)
    again = feed.latest()
    assert "no route to Google" in again["problem"] and again["refreshing"] is False


@pytest.mark.parametrize(
    ("title", "news"),
    [
        ("How To Trade (DII.A) (DII.A:CA)", False),
        ("Infosys (INFY:NSE) wins an order", True),
        ("LTM Share Price, Stock Price Today - NSE/BSE Live", False),
        ("CARLSBERG INDIA LTD. Stock/Share price , NSE/BSE Forecast News and Live Quotes", False),
        ("LEAP INDIA LIMITED Share Price", False),
        ("CONCOR Trading Window Closed Ahead of Q3 FY27 Results", False),
        ("Compare with KRITI INDUS.", False),
        ("REVRG to INR: Evergy Tokenized Stock (Reality) Price in Indian Rupee", False),
        ("Auction Tracker IPL 2018: Purse, Rules & Format Explained", False),
        ("GMDC share price today: Shares surge 7.5% on massive volume spike", True),
        ("Yes Bank shares jump nearly 7% as SMFG keeps door open to higher stake", True),
    ],
)
def test_price_pages_and_shares_abroad_are_not_news(title: str, news: bool) -> None:
    assert headlines.is_news(title) is news


def test_google_is_asked_for_its_india_edition(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    rss = (
        "<rss><channel>"
        "<item><title>Sensex jumps 1,502 points - DD News</title><link>https://n/1</link>"
        "<pubDate>Thu, 24 Dec 2026 07:51:27 GMT</pubDate><source url='https://d'>DD News</source></item>"
        "<item><title>Cricket team wins - DD News</title><link>https://n/2</link>"
        "<pubDate>Thu, 24 Dec 2026 07:51:27 GMT</pubDate><source url='https://d'>DD News</source></item>"
        "<item><title>How To Trade (DII.A) (DII.A:CA) - Stock Traders Daily</title>"
        "<link>https://n/3</link><pubDate>Thu, 24 Dec 2026 07:51:27 GMT</pubDate>"
        "<source url='https://s'>Stock Traders Daily</source></item>"
        "</channel></rss>"
    )

    def search(s: market_news.Search, rules: market_news.Setup, now: datetime) -> list[Any]:
        seen.append(s.country)
        return market_news.parse_rss(rss.encode(), s, rules, now)

    monkeypatch.setattr(market_news, "search_rss", search)
    out = headlines.tidy(headlines.ask("Markets", "Nifty OR Sensex", NOW), NOW)
    assert seen == ["IN"]
    assert [(r["title"], r["publisher"]) for r in out] == [("Sensex jumps 1,502 points", "DD News")]
