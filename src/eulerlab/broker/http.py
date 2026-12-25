"""One request to a broker. Redirects are refused, because following one would
hand the login to another address."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

USER_AGENT = "eulerlab/1.0"
TIMEOUT_S = 10.0

Answer = tuple[int, str]
Send = Callable[[str, str, dict[str, str], bytes | None], Answer]
"""(method, address, headers, body) to (status, text). Raises `OSError` when
there was no whole answer."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: Any, **_kwargs: Any) -> None:
        return None


def send(method: str, address: str, headers: dict[str, str], body: bytes | None) -> Answer:
    request = urllib.request.Request(address, data=body, headers=headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=TIMEOUT_S) as reply:
            return reply.status, reply.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")
