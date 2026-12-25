"""Ask every desk questions nobody planned for, and score the answers (ADR-266).

    make ask-eval                       # every question in config/agent_eval/any_question.yaml
    make ask-eval ONLY=typo,falling     # some of them
    make ask-eval PROVIDER=claude-haiku # another model
    make ask-eval DESKS=1               # through the office's desks, each with its own rules

Each question goes the way a real one does: our own data first, then a model with
its lookups. A case with `sql` passes when every value of the reference's first row is in the
answer; `expect` patterns must all be there and `never` ones must not. `judge: read` marks a
case a person should read as well. It uses the free allowance: two to four requests a question.
Nothing is written to the desks' talks; answers go to data/agents/eval/.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
import time
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from eulerlab.assistant import everyday, figures

CASES = Path("config/agent_eval/any_question.yaml")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _first_row(sql: str) -> list[str]:
    lines = figures.query(sql).splitlines()
    return [v.strip() for v in lines[1].split(" | ")] if len(lines) > 1 and "|" in lines[0] else (
        [lines[1].strip()] if len(lines) > 1 else []
    )  # fmt: skip


def _holds(answer: str, value: str) -> bool:
    """Whether the answer has this value: a number to its own rounding, or most of a name."""
    plain = answer.replace("\u2011", "-").replace("\u2212", "-")
    try:
        want = abs(float(value))
    except ValueError:
        return value.lower() in plain.lower() or figures.alike(plain, value) >= 0.6
    for token in NUMBER.findall(plain):
        got = float(token.replace(",", ""))
        places = len(token.partition(".")[2])
        if abs(got - want) <= 0.5 * 10**-places + 1e-9:
            return True
        # 10.55 lakh for 1,055,473.
        if any(abs(got * unit - want) <= 0.006 * want for unit in (1e3, 1e5, 1e7)):
            return True
    return want == 0 and re.search(r"\b(?:no|none|zero|not)\b", plain.lower()) is not None


def score(case: Mapping[str, Any], answer: str) -> list[str]:
    """What is wrong with an answer. Empty when it passes."""
    wrong = []
    asked = [s for s in [case.get("sql"), *case.get("alternatives", [])] if s]
    if asked and not case.get("no_sql"):
        rows = [_first_row(sql) for sql in asked]
        if not any(row and all(_holds(answer, v) for v in row) for row in rows):
            wrong.append(f"expected {' or '.join(' | '.join(r) for r in rows)}")
    wrong += [
        f"no {p!r}" for p in case.get("expect", []) if not re.search(p, answer, re.IGNORECASE)
    ]
    wrong += [f"has {p!r}" for p in case.get("never", []) if re.search(p, answer, re.IGNORECASE)]
    if everyday.blank(answer):
        wrong.append("empty")
    return wrong


def ask_panel(turns: list[dict[str, str]], provider: str = "") -> dict[str, Any]:
    """One answer as the panel gives it, and which model gave it."""
    from eulerlab.api import assistant_routes as routes

    request = routes.ChatRequest(messages=[routes.Turn(**t) for t in turns], provider=provider)
    said = routes.assistant_chat(request)
    return {
        "text": str(said.get("text") or said.get("error") or ""),
        "by": "our data" if said.get("ours") else str(said.get("model") or "nobody"),
        "why": str(said.get("why") or ""),
        "lookups": [f"{u['tool']} {u['arguments']}" for u in said.get("used") or []],
    }


def ask_desk(desk: str, question: str, root: Path) -> dict[str, Any]:
    """One answer as an office desk gives it. The talk is kept in `root`, not in the office."""
    from eulerlab.agents import talk

    said = talk.ask(desk, question, root)
    answer = said["answer"]
    by = "the desk's model" if answer["how"] == "model" else "our data"
    return {"text": answer["text"], "by": by, "why": said["why"], "lookups": []}


def run(
    cases: Sequence[Mapping[str, Any]], provider: str = "", *, desks: bool = False
) -> list[dict[str, Any]]:
    out = []
    for case in cases:
        with tempfile.TemporaryDirectory() as scratch:
            turns: list[dict[str, str]] = []
            for step in [case, *case.get("then", [])]:
                began = time.monotonic()
                question = str(step["ask"])
                turns.append({"role": "user", "content": question})
                if desks:
                    said = ask_desk(str(case["desk"]), question, Path(scratch))
                else:
                    said = ask_panel(turns, provider)
                turns.append({"role": "assistant", "content": said["text"]})
                row = {"id": case["id"], "ask": question, **said}
                row["seconds"] = round(time.monotonic() - began, 1)
                row["wrong"] = score(step, said["text"])
                row["read"] = step.get("judge") == "read"
                out.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default="", help="case ids, with commas")
    parser.add_argument("--provider", default="", help="a model the panel lists")
    parser.add_argument(
        "--desks", action="store_true", help="ask the office's desks, not the panel"
    )
    args = parser.parse_args(argv)
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    rows = run(cases, args.provider, desks=args.desks)
    from eulerlab.paths import data_path

    folder = data_path("agents", "eval")
    folder.mkdir(parents=True, exist_ok=True)
    name = folder / f"ask-{datetime.now(UTC):%Y%m%dT%H%M%S}.json"
    name.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    good = sum(not r["wrong"] for r in rows)
    print(
        f"{good} of {len(rows)} answered properly; {sum(r['read'] for r in rows)} to read. {name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
