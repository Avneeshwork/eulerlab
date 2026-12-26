"""Search by meaning: each passage of the records as a list of numbers, near ones alike (ADR-283).

    after the close  ─► catch_up(entries)   new and changed passages are read by a small model on
                                            this machine; data/agents/knowledge/vectors.npz
    a question       ─► nearest(query)      read by the same model, then compared with all of them

Words find a card by its name. Meaning finds a runbook written in English from a question in
Hindi, which words cannot. `knowledge_index.find` joins the two lists, and words answer alone
when the model is not here (no `news` extra, or never downloaded).

**Nothing leaves this machine.** The model is multilingual-e5-small (MIT licence, 0.5 GB, 100
languages), pinned to one revision and run with the PyTorch the news tone already needs
(ADR-134). It is fetched once, by `catch_up`; a question never starts a download. It leaves
memory after ten quiet minutes, since this Mac has 8 GB. Why this one: research 312.
"""

from __future__ import annotations

import gc
import hashlib
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from eulerlab.agents.spec import home

if TYPE_CHECKING:
    from eulerlab.agents.knowledge_index import Entry

MODEL = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
MODEL_ID = f"{MODEL}@{REVISION[:7]}"
BATCH = 16
SAVE_EVERY = 40
"""Batches between saves, so a run cut short keeps most of its work."""
TOKENS = 512
"""The model reads no further. A passage of 1,500 characters is about 400."""
QUIET_S = 600

Rows = np.ndarray[Any, np.dtype[np.float32]]
Embed = Callable[[Sequence[str], str], Rows]
"""(texts, "passage" or "query") -> one row of numbers for each, each of length 1."""


class Unavailable(RuntimeError):
    """The model is not on this machine."""


_LOCK = threading.Lock()
_MODEL: list[tuple[Any, Any]] = []
_TIMER: list[threading.Timer] = []


def _forget() -> None:
    with _LOCK:
        _MODEL.clear()
    gc.collect()


def _loaded(fetch: bool) -> tuple[Any, Any]:
    """(tokenizer, model), kept until `QUIET_S` after the last use. Call with the lock held."""
    if not _MODEL:
        try:
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:
            msg = "PyTorch is not installed (`make install-news`)"
            raise Unavailable(msg) from exc
        only = {"revision": REVISION, "local_files_only": not fetch}
        try:
            words = AutoTokenizer.from_pretrained(MODEL, **only)  # type: ignore[no-untyped-call, unused-ignore]
            model = AutoModel.from_pretrained(MODEL, use_safetensors=True, **only)
        except OSError as exc:
            msg = "the search model is not downloaded yet"
            raise Unavailable(msg) from exc
        _MODEL.append((words, model.eval()))
    for old in _TIMER:
        old.cancel()
    _TIMER[:] = [threading.Timer(QUIET_S, _forget)]
    _TIMER[0].daemon = True
    _TIMER[0].start()
    return _MODEL[0]


def embed(texts: Sequence[str], kind: str) -> Rows:
    with _LOCK:
        words, model = _loaded(fetch=kind == "passage")
        import torch

        # The model was trained with these two words in front (its own model card).
        asked = [f"{kind}: {t}" for t in texts]
        read = words(asked, padding=True, truncation=True, max_length=TOKENS, return_tensors="pt")
        with torch.inference_mode():
            out = model(**read).last_hidden_state
        mask = read["attention_mask"].unsqueeze(-1)
        mean = (out * mask).sum(1) / mask.sum(1)
        rows: Rows = torch.nn.functional.normalize(mean, dim=1).numpy()
    return rows


def words_of(entry: Entry) -> str:
    return f"{entry.title}\n{entry.text}"


def key_of(entry: Entry) -> str:
    return hashlib.sha256(words_of(entry).encode()).hexdigest()[:16]


# --- the store ------------------------------------------------------------------------------


def _path(root: Path | None) -> Path:
    return home(root) / "knowledge" / "vectors.npz"


_HELD: dict[tuple[str, int], tuple[str, dict[str, int], Rows]] = {}


def load(root: Path | None = None) -> tuple[str, dict[str, int], Rows]:
    """(the model that made them, passage key -> row, the rows)."""
    path = _path(root)
    try:
        stamp = (str(path), path.stat().st_mtime_ns)
        if stamp not in _HELD:
            with np.load(path, allow_pickle=False) as held:
                keys = {str(k): i for i, k in enumerate(held["keys"])}
                _HELD.clear()
                _HELD[stamp] = (str(held["model"]), keys, held["rows"].astype(np.float32))
        return _HELD[stamp]
    except (OSError, ValueError, KeyError):
        return "", {}, np.zeros((0, 0), dtype=np.float32)


def _save(keys: list[str], rows: Rows, root: Path | None) -> None:
    path = _path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_name("vectors.part.npz")
    # Half precision: a quarter of the disk of the numbers as sent, and the same ranking.
    np.savez(fresh, model=np.array(MODEL_ID), keys=np.array(keys), rows=rows.astype(np.float16))
    fresh.replace(path)


def catch_up(
    entries: Sequence[Entry],
    root: Path | None = None,
    *,
    send: Embed = embed,
    say: Callable[[str], None] | None = None,
) -> str:
    """Give every passage its numbers, keeping those already made. Returns what it did.

    What was made is saved even if it stops halfway, and the next run goes on."""
    made_by, held, rows = load(root)
    if made_by != MODEL_ID:
        held = {}
    wanted = {key_of(e): e for e in entries}
    keys = [k for k in wanted if k in held]
    # Passages of one length together: a batch is as slow as its longest.
    todo = sorted((k for k in wanted if k not in held), key=lambda k: len(wanted[k].text))
    parts = [rows[[held[k] for k in keys]]] if keys else []
    changed, stopped = len(keys) < len(held), ""
    for done, at in enumerate(range(0, len(todo), BATCH)):
        batch = todo[at : at + BATCH]
        if done and done % SAVE_EVERY == 0:
            _save(keys, np.concatenate(parts), root)
            if say is not None:
                say(f"Reading passages for search by meaning: {at:,} of {len(todo):,}")
        try:
            parts.append(send([words_of(wanted[k]) for k in batch], "passage"))
        except Unavailable as exc:
            stopped = f"; stopped: {exc}"
            break
        keys += batch
        changed = True
    if parts and changed:
        _save(keys, np.concatenate(parts), root)
    return f"search by meaning holds {len(keys):,} of {len(wanted):,} passages{stopped}"


# --- a question ------------------------------------------------------------------------------


def nearest(
    query: str,
    entries: Sequence[Entry],
    root: Path | None = None,
    *,
    send: Embed = embed,
    limit: int = 60,
) -> list[int]:
    """Places in `entries` of the passages nearest in meaning, best first; [] when it cannot say."""
    made_by, held, rows = load(root)
    if made_by != MODEL_ID or not query.strip():
        return []
    where = _places(entries, held)
    try:
        asked = send([query], "query")[0]
    except Unavailable:
        return []
    scores = rows[[row for _, row in where]] @ asked
    return [where[i][0] for i in np.argsort(-scores, kind="stable")[:limit]]


_PLACES: list[tuple[Sequence[Entry], dict[str, int], list[tuple[int, int]]]] = []


def _places(entries: Sequence[Entry], held: dict[str, int]) -> list[tuple[int, int]]:
    """(place in entries, row) of each passage that has numbers, worked out once per index."""
    if not _PLACES or _PLACES[0][0] is not entries or _PLACES[0][1] is not held:
        found = [(i, held[k]) for i, e in enumerate(entries) if (k := key_of(e)) in held]
        _PLACES[:] = [(entries, held, found)]
    return _PLACES[0][2]
