"""A spare key replaces one the host rejects, and never buys more free requests (ADR-290)."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message
from typing import Any

import pytest

from eulerlab.assistant import chat
from eulerlab.llm import client

ONE = client.Provider(
    name="g", base_url="http://localhost:1/v1", model="m", free=True, max_tokens=10,
    api_key_var="FIRST_KEY", spare_key_vars=["SECOND_KEY", "THIRD_KEY"],
)  # fmt: skip
INVALID = (400, "API key not valid. Please pass a valid API key.")


def _keys_used(
    monkeypatch: pytest.MonkeyPatch, refusals: dict[str, tuple[int, str]]
) -> tuple[list[str], str]:
    for name in ("FIRST_KEY", "SECOND_KEY", "THIRD_KEY"):
        monkeypatch.setenv(name, f"value-of-{name}")
    monkeypatch.setattr(client, "_REJECTED", set())
    used: list[str] = []

    def urlopen(request: urllib.request.Request, timeout: float = 0) -> Any:
        name = str(request.get_header("Authorization")).removeprefix("Bearer value-of-")
        used.append(name)
        if name in refusals:
            code, said = refusals[name]
            raise urllib.error.HTTPError("u", code, "no", Message(), io.BytesIO(said.encode()))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "hi"}}]}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    try:
        chat._send(ONE, {"messages": [{"role": "user", "content": "hello"}]})
    except chat.Refused as exc:
        return used, str(exc)
    return used, ""


def test_a_rejected_key_is_replaced_by_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    refusals = {"FIRST_KEY": INVALID, "SECOND_KEY": (400, "API key expired.")}
    assert _keys_used(monkeypatch, refusals) == (["FIRST_KEY", "SECOND_KEY", "THIRD_KEY"], "")
    assert client._api_key(ONE) == "value-of-THIRD_KEY"


def test_no_key_left_says_so_once(monkeypatch: pytest.MonkeyPatch) -> None:
    used, why = _keys_used(
        monkeypatch, dict.fromkeys(("FIRST_KEY", "SECOND_KEY", "THIRD_KEY"), INVALID)
    )
    assert used[:3] == ["FIRST_KEY", "SECOND_KEY", "THIRD_KEY"] and "not valid" in why


@pytest.mark.parametrize(
    "refusal",
    [
        (429, "You exceeded your current quota, please check your plan"),
        (503, "The model is overloaded"),
        (403, "Your project has been denied access"),
    ],
)
def test_a_limit_or_a_blocked_project_never_uses_a_spare(
    monkeypatch: pytest.MonkeyPatch, refusal: tuple[int, str]
) -> None:
    used, why = _keys_used(monkeypatch, {"FIRST_KEY": refusal})
    assert set(used) == {"FIRST_KEY"} and why
