"""A model that is new in `config/llm.yaml` is tried before it is trusted (ADR-288).

Operator, 2026-12-27: "ensure that if model changes it adapt quickly". A model's knowledge of
this platform is all in what each request carries, so a new one starts with everything the old
one had. What can differ is whether it calls the lookups, keeps the language and copies the
figure. `due` asks each free model named first for questions two things it can only answer by
looking up, once per model id. One that answers and gets both wrong is passed over
(`failed`) until its id in the config changes. One that does not answer is tried again later.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eulerlab.assistant import chat, figures, hindi
from eulerlab.llm import client
from eulerlab.paths import data_path

ENOUGH = 0.006
"""How far a said price may be from the held one: 8,335 for 8,335.40."""

ASKED = (
    ("What was Apple's (AAPL) latest closing price? Look it up.", "",
     "SELECT close FROM us_days WHERE symbol = 'AAPL' ORDER BY day DESC LIMIT 1"),
    ("रिलायंस के शेयर का भाव क्या है?", hindi.HI,
     "SELECT price FROM stocks WHERE symbol = 'RELIANCE'"),
)  # fmt: skip
"""Question, the language it must be answered in, and where the right figure is."""


def _file() -> Path:
    return data_path("agents", "model_checks.json")


def _key(chosen: client.Provider) -> str:
    return f"{chosen.base_url} {chosen.model}"


def held() -> dict[str, Any]:
    try:
        found = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def failed(chosen: client.Provider) -> bool:
    """Whether this model answered its check and got everything wrong."""
    return bool(held().get(_key(chosen), {}).get("passed") == 0)


def _right(sql: str, answer: str) -> bool | None:
    """Whether the answer has the figure; None when the figure is not held here."""
    try:
        want = float(figures.query(sql).splitlines()[1])
    except (IndexError, ValueError):
        return None
    said = (float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", answer))
    return any(abs(got - want) <= ENOUGH * want for got in said)


def check(chosen: client.Provider, ask: Callable[..., chat.Answer] = chat.ask) -> dict[str, Any]:
    """What this model gets right. Raises `chat.Refused` when it cannot be reached."""
    asked = passed = 0
    said = []
    for question, language, sql in ASKED:
        answer = ask(
            [{"role": "user", "content": question}],
            chosen=chosen,
            system=chat.instructions(),
            rounds=chat.PANEL_ROUNDS,
            tool_names=chat.PANEL_TOOLS,
        )
        right = _right(sql, answer.text)
        if right is None:
            continue
        asked += 1
        passed += right and (not language or hindi.language(answer.text) == language)
        said.append(answer.text[:300])
    return {
        "model": chosen.model,
        "asked": asked,
        "passed": passed,
        "said": said,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def due() -> list[dict[str, Any]]:
    """Check every model that questions go to first and that was never checked."""
    try:
        loaded = client.load_config()
    except client.LLMUnavailable:
        return []
    done = []
    for name in dict.fromkeys([*loaded.chat_first, *loaded.agents_first]):
        try:
            chosen = chat.provider(loaded, name)
            if not chosen.free or _key(chosen) in held():
                continue
            found = check(chosen)
        except (chat.Refused, client.LLMUnavailable):
            continue  # busy or out of requests: next time
        if not found["asked"]:
            continue  # no prices on this machine to compare with
        path = _file()
        path.parent.mkdir(parents=True, exist_ok=True)
        kept = json.dumps({**held(), _key(chosen): found}, ensure_ascii=False, indent=1)
        path.write_text(kept, encoding="utf-8")
        print(f"[model check] {chosen.model}: {found['passed']} of {found['asked']}", flush=True)
        done.append(found)
    return done
