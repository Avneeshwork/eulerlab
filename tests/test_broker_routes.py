"""The Angel One and Dhan cards on the Broker logins page (ADR-258)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from eulerlab import quotes
from eulerlab.api import broker_routes, server
from eulerlab.live import options
from eulerlab.live.feeds import FeedError
from eulerlab.live.hub import ANGEL

SECRETS = {name: f"secret-{i}" for i, name in enumerate(broker_routes.ANGEL_KEYS)}


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """The `.env` this test has, and nothing from the real one."""
    values: dict[str, str] = {}
    monkeypatch.setattr(quotes, "_env", lambda name: values.get(name, ""))
    monkeypatch.setattr(options, "_env", lambda name: values.get(name, ""), raising=False)
    return values


def _status() -> dict[str, Any]:
    body: dict[str, Any] = (
        TestClient(server.app, base_url="http://127.0.0.1:8000").get("/api/brokers/status").json()
    )
    return body


def test_a_missing_key_is_named(held: dict[str, str]) -> None:
    held.update(SECRETS)
    del held["ANGEL_PIN"]
    angel = _status()["angel"]
    assert angel["configured"] is False
    assert angel["reason"] == "ANGEL_PIN not set in .env"


def test_looking_never_signs_in_and_shows_no_secret(
    held: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    held.update(SECRETS)
    monkeypatch.setattr(ANGEL, "client", lambda **k: pytest.fail("signed in by looking"))
    monkeypatch.setattr(options, "token", lambda: "the-dhan-token")
    monkeypatch.setattr(options, "_claims", lambda token: {"exp": 1_800_000_000})
    body = _status()
    assert body["angel"] == {"configured": True, "fresh": False, "reason": ""}
    assert body["dhan"]["fresh"] is True
    assert body["dhan"]["expires_at"] == "2027-01-15T08:00:00+00:00"
    text = json.dumps(body)
    assert "secret-" not in text and "the-dhan-token" not in text


def test_an_expired_dhan_token_says_so(
    held: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def token() -> str:
        raise options.DhanError("the Dhan token has expired")

    monkeypatch.setattr(options, "token", token)
    dhan = _status()["dhan"]
    assert dhan == {"configured": True, "fresh": False, "reason": "the Dhan token has expired"}


def test_a_refused_sign_in_is_an_answer_not_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**_: Any) -> Any:
        raise FeedError("Angel One refused the PIN")

    monkeypatch.setattr(ANGEL, "client", refuse)
    reply = (
        TestClient(server.app, base_url="http://127.0.0.1:8000")
        .post("/api/brokers/angel/login")
        .json()
    )
    assert reply == {"ok": False, "error": "Angel One refused the PIN"}
