"""Only this machine's own pages may use the API (ADR-255)."""

from __future__ import annotations

import pytest

from eulerlab.api import origin

HERE = {"host": "127.0.0.1:8000"}


def refused(method: str = "POST", path: str = "/api/live-money/stop", **headers: str) -> bool:
    named = {k.replace("_", "-"): v for k, v in headers.items()}
    return bool(origin.refusal({**HERE, **named}, method, path))


def test_the_workbench_and_the_command_line_work() -> None:
    assert not refused()
    assert not refused(
        x_forwarded_host="localhost:3000",
        origin="http://localhost:3000",
        sec_fetch_site="same-origin",
    )
    assert not refused(host="[::1]:8000")
    assert not refused(host="api:8000")


def test_another_sites_page_is_refused() -> None:
    assert refused(origin="https://evil.example")
    assert refused(origin="null")  # a sandboxed frame
    assert refused(sec_fetch_site="cross-site")
    assert refused("GET", sec_fetch_site="cross-site")


def test_a_site_that_points_its_name_here_is_refused() -> None:
    assert refused("GET", host="evil.example:8000")
    assert refused("GET", x_forwarded_host="evil.example:3000")
    assert refused("GET", x_forwarded_host="localhost, evil.example")
    assert refused("GET", host="localhost.evil.example")


def test_a_broker_login_may_send_the_browser_back() -> None:
    assert not refused("GET", "/api/kite/callback", sec_fetch_site="cross-site")
    assert refused("POST", "/api/kite/callback", sec_fetch_site="cross-site")


def test_a_server_may_name_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    assert refused(host="lab.example")
    monkeypatch.setenv(origin.ENV_VAR, "lab.example, other.example")
    assert not refused(host="lab.example", origin="https://lab.example")


def test_the_server_uses_it_first() -> None:
    server = pytest.importorskip("eulerlab.api.server")
    assert server.app.user_middleware[0].cls is origin.SameMachine
