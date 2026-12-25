"""Nothing from `.env` leaves the machine inside a question.

The assistant sends text to a hosted model (ADR-064). The tools it can call
return book values and research text, not credentials, so a secret should
never be in a request. This is the second lock: every request body is scrubbed
of every value `.env` holds before it is sent, whatever put it there.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import dotenv_values

from eulerlab.env import ENV_FILENAME, find_repo_root

MIN_LENGTH = 6
"""Shorter values (a `0` switch, a port) are not secrets, and replacing every
`0` in a table of numbers would destroy the answer."""

PRIVATE_NAME = re.compile(r"(?:^|_)(?:M?PIN|PASSWORD|PASSCODE|SECRET|TOTP|TOKEN)(?:_|$)")
"""`.env` names whose value is a login however short it is, such as a broker PIN."""
MIN_LOGIN = 3

MARK = "[redacted]"


def secrets(path: Path | None = None) -> list[str]:
    """Every value in `.env`, and what the environment holds under those names."""
    if path is None:
        root = find_repo_root()
        path = (root / ENV_FILENAME) if root else Path(ENV_FILENAME)
    if not path.exists():
        return []
    found: set[str] = set()
    for key, value in dotenv_values(path).items():
        for candidate in (value or "", os.environ.get(key, "")):
            text = candidate.strip()
            if len(text) >= (MIN_LOGIN if PRIVATE_NAME.search(key.upper()) else MIN_LENGTH):
                found.add(text)
    # Longest first, so a secret that contains another is replaced whole.
    return sorted(found, key=len, reverse=True)


def scrub(text: str, values: list[str] | None = None) -> str:
    """`text` with every secret replaced by `[redacted]`."""
    for value in secrets() if values is None else values:
        if len(value) >= MIN_LENGTH:
            text = text.replace(value, MARK)
        else:  # a PIN, but not the same digits inside a longer number.
            # In JSON a line break is the two letters \n, which the PIN may follow.
            text = re.sub(
                rf"(?:(?<![\w.,])|(?<=\\[nrt])){re.escape(value)}(?![\w]|[.,]\d)", MARK, text
            )
    return text
