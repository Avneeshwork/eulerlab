"""Ask every desk questions nobody planned for, and score the answers (ADR-267).

    make ask-eval                       # every question in config/agent_eval/any_question.yaml
    make ask-eval ONLY=typo,falling     # some of them
    make ask-eval PROVIDER=claude-haiku # another model
    make ask-eval CORRECTIONS=1         # each answer you marked wrong, asked again (ADR-283)
    make ask-eval QUICK=1 PROVIDER=x    # six questions, for a model you just switched to (ADR-288)
    make ask-eval DESKS=1               # through the office's desks, each with its own rules

Each question goes the way a real one does: our own data first, then a model with
its lookups. A case with `sql` passes when every value of the reference's first row is in the
answer, with its sign (`whole`: of every row; `not_sql`: and none of those rows); `expect`
patterns must all be there and `never` ones must not. `speaks` is the language it must be in:
hi (Devanagari), hinglish or en. `judge: read` marks a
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

from eulerlab.agents import grounding
from eulerlab.assistant import corrections, everyday, figures, hindi

CASES = Path("config/agent_eval/any_question.yaml")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _rows(sql: str) -> list[list[str]]:
    """A reference query's rows, without its heading or notes."""
    lines = [ln for ln in figures.query(sql).splitlines() if not ln.startswith("Note:")]
    if not lines or lines[0].startswith(("No row matched", "That SELECT failed", "Name a table")):
        return []
    lines = lines[1:] if " rows in all. " in lines[0] else lines
    return [[v.strip() for v in ln.split(" | ")] for ln in lines[1:]]


def _holds(answer: str, value: str) -> bool:
    """Whether the answer has this value: a number to its own rounding and with its sign, or
    most of a name."""
    plain = grounding.MINUS.sub("-", answer).replace("\u2011", "-")
    if re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return value in plain or grounding.without_held_days(plain, value) != plain
    try:
        want = float(value)
    except ValueError:
        return value.lower() in plain.lower() or figures.alike(plain, value) >= 0.6
    for found in NUMBER.finditer(plain):
        got = float(found[0].replace(",", ""))
        places = len(found[0].partition(".")[2])
        # 10.55 lakh for 1,055,473.
        same = abs(got - abs(want)) <= 0.5 * 10**-places + 1e-9 or any(
            abs(got * unit - abs(want)) <= 0.006 * abs(want) for unit in (1e3, 1e5, 1e7)
        )
        around = plain[max(0, found.start() - grounding.NEAR) : found.end() + grounding.NEAR]
        minus = plain[: found.start()].rstrip("\u20b9$ ").endswith("-")
        if same and (want >= 0 or minus or grounding.LOSS.search(around)):
            return True
    return want == 0 and re.search(r"\b(?:no|none|zero|not)\b", plain.lower()) is not None


def score(case: Mapping[str, Any], answer: str) -> list[str]:
    """What is wrong with an answer. Empty when it passes."""
    wrong = []
    asked = [s for s in [case.get("sql"), *case.get("alternatives", [])] if s]
    if asked:
        # `whole`: every row of the list must be there, not only the first.
        kept = [_rows(sql)[: None if case.get("whole") else 1] for sql in asked]
        if not any(rows and all(_holds(answer, v) for row in rows for v in row) for rows in kept):
            shown = " or ".join("; ".join(" | ".join(r) for r in rows) for rows in kept)
            wrong.append(f"expected {shown}")
    if case.get("not_sql"):
        extra = [r[0] for r in _rows(str(case["not_sql"])) if r[0] in answer]
        wrong += [f"has {', '.join(extra)}"] if extra else []
    wrong += [
        f"no {p!r}" for p in case.get("expect", []) if not re.search(p, answer, re.IGNORECASE)
    ]
    wrong += [f"has {p!r}" for p in case.get("never", []) if re.search(p, answer, re.IGNORECASE)]
    if case.get("speaks") and hindi.language(answer) != case["speaks"]:
        wrong.append(f"not in {case['speaks']}")
    if everyday.blank(answer):
        wrong.append("empty")
    return wrong


def ask_panel(turns: list[dict[str, str]], provider: str = "") -> dict[str, Any]:
    """One answer as the panel gives it, and which model gave it."""
    from eulerlab.api import assistant_routes as routes

    request = routes.ChatRequest(messages=[routes.Turn(**t) for t in turns], provider=provider)
    said = routes.answered(request)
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
    parser.add_argument("--quick", action="store_true", help="only the cases marked quick")
    parser.add_argument(
        "--desks", action="store_true", help="ask the office's desks, not the panel"
    )
    parser.add_argument(
        "--corrections", action="store_true", help="ask what you marked wrong, not the file"
    )
    args = parser.parse_args(argv)
    cases = (
        corrections.cases()
        if args.corrections
        else yaml.safe_load(CASES.read_text(encoding="utf-8"))
    )
    if args.quick:
        cases = [c for c in cases if c.get("quick")]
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
