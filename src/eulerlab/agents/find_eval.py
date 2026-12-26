"""Does the search find the right record? `make find-eval` (ADR-283). No model is asked.

A case passes when one of the first five results is a file its `path` pattern names whose
passage holds what its `says` pattern asks for. Half the questions are in Hindi or Hinglish,
and the held-out half is scored apart. Words alone are scored too, since that is what answers
on a machine without the search model."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from eulerlab.agents import knowledge_index
from eulerlab.agents.evals import CASES, HELD_OUT

FIRST = 5
Find = Callable[[str], list[knowledge_index.Entry]]


def missed(cases: list[dict[str, Any]], find: Find) -> list[str]:
    """The ids of the cases whose record was not among the first five."""
    return [
        str(c["id"])
        for c in cases
        if not any(
            re.search(c["path"], e.path, re.IGNORECASE)
            and re.search(c["says"], f"{e.title}\n{e.text}", re.IGNORECASE)
            for e in find(str(c["ask"]))
        )
    ]


def by_words(root: Path | None = None) -> Find:
    entries = knowledge_index.load(root=root)
    return lambda ask: knowledge_index.whole(ask, FIRST, root, entries=entries)


def main(root: Path | None = None) -> int:
    ways: dict[str, Find] = {
        "words only": by_words(root),
        "words and meaning": lambda ask: knowledge_index.whole(ask, FIRST, root),
    }
    for folder, name in ((CASES, "shown"), (HELD_OUT, "held out")):
        cases = yaml.safe_load((folder / "find.yaml").read_text(encoding="utf-8"))["cases"]
        for way, find in ways.items():
            wrong = missed(cases, find)
            print(
                f"{name:<9} {way:<18} {len(cases) - len(wrong)} of {len(cases)} found"
                + (f"; missed {', '.join(wrong)}" if wrong else "")
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
