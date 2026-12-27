"""Talking to a language model, without betting the project on any one vendor.

**Provider-agnostic by construction.** Every endpoint here speaks the same
shape — `POST {base_url}/chat/completions` with `{"model": ..., "messages":
[...]}` — which is the interface OpenAI defined and which Ollama, llama.cpp,
vLLM, OpenRouter, Groq and Together all implement. So "which model" is a line
in a config file, not a code change, and a free tier disappearing costs one
edit rather than a rewrite.

**The default is local and genuinely free.** Ollama runs on the machine, needs
no key, has no quota and sends nothing anywhere. That matters more here than
model quality, because of what the model is actually asked to do: it does not
decide anything. It drafts a strategy specification which is then validated by
code, shown to the operator, and only run if they say so. A weaker local model
produces a worse first draft; it cannot produce a wrong *result*.

**No key is ever written to disk by this module.** Keys come from the
environment via `.env`, which is gitignored, and the config file names the
variable rather than holding the value.

**On "unlimited free models".** Several hosted providers do offer free tiers,
and the ones listed in `config/llm.yaml` are there because they speak this
protocol — not because their limits have been verified. Free-tier quotas change
without notice and are recorded as an unverified assumption (A-019). The only
option here with no quota at all is the local one, because it is your own
computer.

`CLAUDE.md` forbids inventing API endpoints. The request shape above is the
documented OpenAI-compatible interface these servers publish; the specific
per-provider limits are not claimed.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

LLM_CONFIG_PATH = Path("config/llm.yaml")
TIMEOUT_SECONDS = 180


class LLMUnavailable(RuntimeError):
    """The model could not be reached, and the message says what to do.

    A distinct type because the interface treats it as an ordinary condition,
    not a crash: there is no model configured, or the local server is not
    running, and both have a one-line fix the operator can act on.
    """


class Provider(BaseModel):
    """One OpenAI-compatible endpoint."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    base_url: str
    model: str
    api_key_var: str | None = None
    """The *name* of an environment variable, never a key. A key in this file
    would be a secret in the repository, which `CLAUDE.md` forbids outright."""
    spare_key_vars: list[str] = Field(default_factory=list)
    """Names of keys to use once the host says the one before is no longer a key
    (`key_rejected`). Never for a used-up limit: the terms forbid going round it (ADR-290)."""

    free: bool = False
    note: str = ""
    max_tokens: int = Field(default=2048, gt=0)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    """Low by default. The model is drafting a specification that has to
    parse, not writing prose, and creativity here shows up as invalid output.
    Not sent to Anthropic, which rejects sampling parameters."""

    api: Literal["openai", "anthropic"] = "openai"
    """The request shape. `anthropic` is Claude's Messages API through the
    official SDK (`assistant/anthropic_api.py`, ADR-095); only the assistant's
    path speaks it, so the strategy translator cannot be pointed at Claude."""

    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    """Claude only: how hard the model thinks. Unset is the model's default."""

    refusal_fallback: bool = False
    """Claude only: re-run a declined request on Anthropic's recommended
    fallback model. Must stay off for Claude Haiku 5.5, which has none."""

    tokens_per_minute: int | None = Field(default=None, gt=0)
    """The host's tokens-a-minute limit for this model, if it has one. The
    assistant waits before a request that would go over it, instead of being
    refused (`assistant/chat.pace`, research 143). Unset: no pacing."""

    no_accounts: bool = False
    """The host may keep, read and learn from what it is sent. The operator allows that
    for everything except trading accounts, logins and keys (ADR-269), so each request
    passes `assistant/private.py` first. Google's host is refused without this flag, and
    `complete` below, which has no such check, refuses a provider with it."""

    not_for_research: bool = False
    """Too weak for the research agents, who have stronger free models. It is kept for what
    may only go to a host that keeps nothing (ADR-283)."""

    timeout_seconds: int = Field(default=60, gt=0)
    """How long one request may take. The stronger Claude models think before they
    answer and were cut off at 60 seconds (ADR-264)."""

    requests_per_minute: int | None = Field(default=None, gt=0)
    """The host's requests-a-minute limit. Every program on this machine shares one count
    of it, and waits for its turn (`llm/limits.py`)."""

    requests_per_day: int | None = Field(default=None, gt=0)
    tokens_per_day: int | None = Field(default=None, gt=0)
    """The host's requests-a-day limit for this model, if it has one. Agents stop
    short of it, so your own questions still get an answer (ADR-250)."""


class LLMConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    default: str
    providers: list[Provider]
    assistant: str | None = None
    """The provider the in-app assistant uses (`assistant/chat.py`, ADR-064).
    Named apart from `default` because the assistant sends the operator's own
    numbers, so its host must be one whose data terms were read."""

    research_agent: str | None = None
    """The provider the paper agent drafts with (`research/paper_agent.py`,
    ADR-084). It goes through the assistant's locks, so it must also name an
    approved host. Kept apart from `assistant` so the strongest free model can
    serve the long, structured drafting task without changing the chat panel."""

    chat_first: list[str] = Field(default_factory=list)
    """Free providers asked before `assistant` for a question you typed, in this order
    (ADR-269). One with no key, or none of its day left, is passed over."""

    agent_backup: str | None = None
    """The provider an agent asks when its own cannot answer (ADR-242). It may be
    paid: `agents.runtime.backup_for` checks the month's budget first. The
    assistant panel never uses it."""

    agent_backup_reserve_inr: float = Field(default=0.0, ge=0.0)
    """Rupees of the constitution's monthly budget only the backup may spend, so a
    dearer model cannot use up the month and leave the agents with none (ADR-264)."""

    agent_rescue: str | None = None
    """The paid model for a request the backup was asked and could not do (ADR-292).
    `llm/paid.py` allows one a run and `agent_rescue_a_month` in all."""

    agent_rescue_a_month: int = Field(default=0, ge=0)
    """Requests a month all agents together may send to `agent_rescue`."""

    public_reader: str | None = None
    """The Gemini provider that reads published papers for the research agent
    (`research/public_reader.py`, ADR-264). Unset: Groq reads them, as before."""

    public_reader_backup: str | None = None
    """Reads a paper `public_reader` could not, before the drafting model does (ADR-283)."""

    research_agents: list[str] = Field(default_factory=list)
    """Agents whose work is research, strategies or code. Only they may use `research_first`
    (operator, 2026-12-26, ADR-283); `chat._send` refuses anyone else."""

    research_first: list[str] = Field(default_factory=list)
    """Models those agents ask before their own, in this order. One with no key, or that
    failed in the last few minutes, is passed over."""

    agents_first: list[str] = Field(default_factory=list)
    """What every other agent asks before its own model (operator, 2026-12-26, ADR-284).
    `private.check` refuses a request about an account, which then goes to its own."""

    hard_agents: list[str] = Field(default_factory=list)
    """Research agents whose single requests need the most thought: a new rule, an attack on a
    result, a code fix (operator, 2026-12-26: models "optimized for level of task")."""

    hard_first: list[str] = Field(default_factory=list)
    """Models asked before `research_first` for those requests. Strong, slow and few a day, so
    never for a tool loop, which asks many times."""

    offered: list[str] | None = None
    """The providers the assistant panel and Research Library list, in order.
    Unset lists every provider. Set 2026-10-29 at the operator's request, so
    the pickers show only the models they asked for; others stay in the file
    for the translator, the audit and the paper agent."""

    def get(self, name: str | None = None) -> Provider:
        wanted = name or self.default
        for provider in self.providers:
            if provider.name == wanted:
                return provider
        available = ", ".join(p.name for p in self.providers)
        msg = f"no provider named {wanted!r}. Configured: {available}"
        raise LLMUnavailable(msg)


def load_config(path: Path = LLM_CONFIG_PATH) -> LLMConfig:
    if not path.exists():
        msg = f"no {path}. Copy the example or add a provider."
        raise LLMUnavailable(msg)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return LLMConfig.model_validate(raw)


@dataclass(frozen=True)
class Reply:
    text: str
    provider: str
    model: str


KEY_REJECTED = re.compile(
    r"API_KEY_INVALID|api key (?:not valid|expired|not found)|key was reported as leaked",
    re.IGNORECASE,
)
_REJECTED: set[str] = set()
"""Keys a host has said are not valid, kept in memory only and never written down."""


def key_rejected(provider: Provider, code: int, detail: str) -> bool:
    """Whether to send again with a spare: the host refused the key itself and one is left.

    A used-up limit (429), a busy host or a blocked project is not that. The daily count is
    kept for the model, not the key, so a spare does not start a new day."""
    if not provider.spare_key_vars or code not in (400, 401, 403):
        return False
    if KEY_REJECTED.search(detail) is None:
        return False
    if key := _api_key(provider):
        _REJECTED.add(key)
    return _api_key(provider) not in _REJECTED


def _api_key(provider: Provider) -> str | None:
    if not provider.api_key_var:
        return None
    # The operator's key comes from .env; any other workspace's from its own
    # encrypted store, never the server's environment (ADR-170).
    from eulerlab.accounts import secrets

    value = secrets.for_env(provider.api_key_var)
    if value in _REJECTED:
        spares = (secrets.for_env(name) for name in provider.spare_key_vars)
        value = next((v for v in spares if v and v not in _REJECTED), value)
    if not value:
        msg = (
            f"{provider.name} needs {provider.api_key_var} set in .env"
            " (or, in a workspace, by its owner under Settings).\n"
            f"Or switch to a provider that needs no key — `ollama` runs locally."
        )
        raise LLMUnavailable(msg)
    return value


def complete(
    system: str,
    user: str,
    *,
    provider: Provider | None = None,
    config: LLMConfig | None = None,
    provider_name: str | None = None,
) -> Reply:
    """One turn. No history, no tools, no streaming.

    Deliberately the smallest useful surface. Everything this project asks a
    model for is a single translation from a description to a specification,
    and a conversation would only make it harder to say what the model was
    shown when it produced a given answer.
    """
    chosen = provider or (config or load_config()).get(provider_name)
    if chosen.api != "openai":
        msg = f"{chosen.name} speaks the {chosen.api} API, which only the assistant supports."
        raise LLMUnavailable(msg)
    if chosen.no_accounts:
        msg = f"{chosen.name} is asked through the assistant only, which keeps accounts back."
        raise LLMUnavailable(msg)
    key = _api_key(chosen)

    payload = json.dumps(
        {
            "model": chosen.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": chosen.temperature,
            "max_tokens": chosen.max_tokens,
            "stream": False,
        }
    ).encode()

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    request = urllib.request.Request(
        f"{chosen.base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:400]
        msg = f"{chosen.name} returned HTTP {exc.code}: {detail}"
        raise LLMUnavailable(msg) from exc
    except urllib.error.URLError as exc:
        hint = ""
        if "localhost" in chosen.base_url or "127.0.0.1" in chosen.base_url:
            hint = (
                f"\nIs it running? Install from https://ollama.com, then:\n"
                f"  ollama serve\n  ollama pull {chosen.model}"
            )
        msg = f"could not reach {chosen.name} at {chosen.base_url}: {exc.reason}{hint}"
        raise LLMUnavailable(msg) from exc
    except TimeoutError as exc:
        msg = f"{chosen.name} did not reply within {TIMEOUT_SECONDS}s"
        raise LLMUnavailable(msg) from exc

    return Reply(text=_extract(body), provider=chosen.name, model=chosen.model)


def _extract(body: dict[str, Any]) -> str:
    """Pull the message text out, or say plainly that the shape was wrong.

    Servers claiming OpenAI compatibility vary at the edges, and a
    `KeyError: 'choices'` from inside a helper tells the operator nothing about
    which server misbehaved or how.
    """
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        msg = f"reply had no choices: {json.dumps(body)[:300]}"
        raise LLMUnavailable(msg)
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        msg = f"reply had no message content: {json.dumps(body)[:300]}"
        raise LLMUnavailable(msg)
    return content.strip()


def health(config: LLMConfig | None = None) -> list[dict[str, Any]]:
    """Which providers are actually usable right now.

    Checks only what can be checked without spending anything: is the config
    valid, and is the key present. It deliberately does **not** send a probe
    request — on a metered provider that would spend the operator's quota to
    answer a question they did not ask.
    """
    loaded = config or load_config()
    out: list[dict[str, Any]] = []
    for provider in loaded.providers:
        ready, reason = True, ""
        if provider.api_key_var:
            try:
                _api_key(provider)
            except LLMUnavailable as exc:
                ready, reason = False, str(exc).splitlines()[0]
        out.append(
            {
                "name": provider.name,
                "model": provider.model,
                "free": provider.free,
                "needs_key": bool(provider.api_key_var),
                "ready": ready,
                "reason": reason,
                "note": provider.note,
                "is_default": provider.name == loaded.default,
            }
        )
    return out
