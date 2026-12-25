"""Only this machine's own pages may use the API (ADR-255).

The API listens on 127.0.0.1, which keeps other computers out but not other web
pages: a page from anywhere, open in the operator's browser, can send requests
to localhost. With no login on the Mac, the browser's own headers are what tell
such a request apart:

- `Host` (and `X-Forwarded-Host`, which the UI's proxy adds) must name this
  machine. A site that points its own name at 127.0.0.1 still sends its name.
- `Origin`, when present, must name this machine too.
- `Sec-Fetch-Site: cross-site` is refused, except when a broker's login page
  sends the browser back to one of `CALLBACKS`.

A command line tool sends none of these but `Host`, and works as before. A
server reached by another name lists it in `EULERLAB_ALLOWED_HOSTS`.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from eulerlab.accounts.middleware import App, Receive, Scope, Send, _headers, _refuse

ENV_VAR = "EULERLAB_ALLOWED_HOSTS"
LOCAL = frozenset({"localhost", "127.0.0.1", "::1", "api"})
"""`api` is the name the web container calls the API by (docker-compose.yml)."""
CALLBACKS = ("/api/kite/callback", "/api/fyers/callback")


def allowed_hosts() -> frozenset[str]:
    extra = os.environ.get(ENV_VAR, "").lower().split(",")
    return LOCAL | {name.strip() for name in extra if name.strip()}


def _name(address: str) -> str:
    """The host in `host`, `host:port`, `[::1]:port` or `scheme://host:port`; '' if none."""
    try:
        return (urlsplit(address if "://" in address else f"//{address}").hostname or "").lower()
    except ValueError:
        return ""


def refusal(headers: dict[str, str], method: str, path: str) -> str:
    """Why this request is refused, or ''."""
    known = allowed_hosts()
    named = [headers.get("host", ""), *headers.get("x-forwarded-host", "").split(",")]
    for host in (h.strip() for h in named):
        if host and _name(host) not in known:
            return f"not a name of this machine; if it is one, add it to {ENV_VAR}"
    origin = headers.get("origin")
    if origin is not None and _name(origin) not in known:
        return "requests from other sites are refused"
    returning = method == "GET" and path in CALLBACKS
    if headers.get("sec-fetch-site") == "cross-site" and not returning:
        return "requests from other sites are refused"
    return ""


class SameMachine:
    """Outermost, so a refused request reaches no route and no login check."""

    def __init__(self, app: App) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            why = refusal(_headers(scope), str(scope.get("method", "")), str(scope.get("path", "")))
            if why:
                await _refuse(send, 403, why)
                return
        await self.app(scope, receive, send)
