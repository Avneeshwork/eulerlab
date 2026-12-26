"""Is each agent good at its own job, and can it get better? (ADR-283)

    make agent-skills                 every agent's real instructions, on made-up cases
    make agent-skills ONLY=data       one of them
    make agent-skills IMPROVE=1       and one better way of working tried for each (weekly)

`agents/evals.py` scored five roles; most agents that use a model had no test at all. Here each
is asked with the instructions its worker really uses, by the model it uses for everyday work
(not `hard_first`, whose few requests a day are for the real work), and its answer is judged by code: the choice it had to make, the words it must or must not use, and no
figure that was not in what it was given. The cases are made up, so nothing private is sent.

**It improves only on proof.** For an agent that failed a case, a model reads the failures and
writes one short piece of guidance. The agent is scored with it on the held-out cases, which
the writer never saw. Only a higher score starts a week's trial (`evals.propose`); after the
week both ways are scored again, and only then is it used (`evals.conclude`). Every step is a
row in `agents/changes.jsonl`. Guidance is words in a request: the gate, the risk limits, the
trial ledger and live trading are code, and words cannot change them.
"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from eulerlab.agents import content_rules, evals, grounding
from eulerlab.agents.runtime import SHARED_RULES, untrusted

PREFIX = "skill-"
Asked = tuple[str, str]
"""(system, user), as the worker sends them."""


# --- how each agent is asked, from its own worker -------------------------------------------


def _watchdog(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import watchdog

    return watchdog.HELP, untrusted("watchdog-problems", str(given["problems"]))


def _data(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import data

    head = f"Allowed steps: {given['steps']}\nAlready re-run this time: {given['already']}\n\n"
    return data.HELP, head + untrusted("data-problems", str(given["problems"]))


def _heads(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import manager

    roster = f"Your team's roster:\n{given['roster']}"
    if "ceo" in given:
        user = f"{roster}\n\nThe CEO's task:\n{untrusted('ceo-task', str(given['ceo']))}"
        return manager.SYSTEM.format(n=3), user
    return manager.HELP, f"{roster}\n\n{given['stuck']}"


def _stock_research(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import stock_research

    return stock_research.THESIS, untrusted("stock_idea", json.dumps(given, sort_keys=True))


def _market_brief(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import market_brief
    from eulerlab.forecast import news_tone

    if "news" in given:
        stories = [{"title": title} for title in given["news"]]
        return news_tone.QUESTION, untrusted("news", news_tone.numbered(stories))
    return market_brief.QUESTIONS, untrusted("brief", str(given["brief"]))


def _knowledge_keeper(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import knowledge_keeper

    user = untrusted("page", str(given["page"])) + "\n\n" + untrusted("new", str(given["new"]))
    return knowledge_keeper.DRAFT_SYSTEM, user


def _content(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents import content_desk
    from eulerlab.agents.spec import load_specs
    from eulerlab.agents.workers import content

    options, form = load_specs()["content"].options, str(given["form"])
    system = content.SYSTEM.format(
        name=content_desk.FORM_NAMES[form],
        shape=content.SHAPES[form],
        voice=options["voice"],
        audience=options["audience"],
    )
    return system, untrusted("story", str(given["story"]))


def _skeptic(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import skeptic

    return skeptic.REVIEW, untrusted("attacks", json.dumps(given, sort_keys=True))


def _lab(given: Mapping[str, Any]) -> Asked:
    from eulerlab.research import idea_generator

    return idea_generator.model_prompt(
        idea_generator.load_families(),
        set(given["tested"]),
        str(given["lessons"]),
        count=int(given["count"]),
    )


def _autopilot(given: Mapping[str, Any]) -> Asked:
    from eulerlab.agents.workers import autopilot

    return autopilot.SYSTEM, autopilot.prompt(date.fromisoformat(given["day"]), given["count"])


@dataclass(frozen=True)
class Skill:
    agents: tuple[str, ...]
    """Who works by these instructions. The first one's model is the one asked."""
    asked: Callable[[Mapping[str, Any]], Asked]


SKILLS: dict[str, Skill] = {
    "watchdog": Skill(("watchdog",), _watchdog),
    "data": Skill(("data",), _data),
    "heads": Skill(("head_platform", "head_research", "head_portfolio"), _heads),
    "stock_research": Skill(("stock_research",), _stock_research),
    "market_brief": Skill(("market_brief",), _market_brief),
    "knowledge_keeper": Skill(("knowledge_keeper",), _knowledge_keeper),
    "content": Skill(("content",), _content),
    "skeptic": Skill(("skeptic",), _skeptic),
    "lab": Skill(("lab",), _lab),
    "autopilot": Skill(("autopilot",), _autopilot),
}
"""Research and engineering are scored by `evals` (scout, engineer), and the knowledge agent,
which looks things up in several rounds, by `evaluate`."""

ELSEWHERE = {"research": "scout", "engineering": "engineer"}


# --- the judge ------------------------------------------------------------------------------


def _rows(value: Any, path: str) -> list[Any]:
    """What an answer's JSON holds at `problems.*.who`. A star is every item of a list."""
    found = [value]
    for part in path.split("."):
        step: list[Any] = []
        for one in found:
            if part == "*" and isinstance(one, list):
                step += one
            elif isinstance(one, Mapping) and part in one:
                step.append(one[part])
        found = step
    return found


def _object(text: str) -> Any:
    """The JSON in an answer: one object, or one to a line, given as a list."""
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start : end + 1])
    except ValueError:
        lines = [ln.strip().rstrip(",") for ln in text.splitlines()]
        return [json.loads(ln) for ln in lines if ln.startswith("{")]


def _usable_cards(answer: str) -> int:
    from eulerlab.agents.workers import autopilot

    with tempfile.TemporaryDirectory(prefix="agent-skill-") as world:
        kept, _ = autopilot.accept(autopilot.parse(answer), {}, lessons_root=Path(world))
    return len(kept)


def _usable_formulas(answer: str, given: Mapping[str, Any]) -> int:
    from eulerlab.research import idea_generator

    families, tested = idea_generator.load_families(), set(given["tested"])
    return len(idea_generator.proposals(answer, families, tested, limit=int(given["count"])))


def wrong(case: Mapping[str, Any], answer: str) -> list[str]:
    """What is wrong with an answer, in words; empty when it passed.

    `is`: a path in the answer's JSON and the one value, or the values, allowed there.
    `has` and `never`: patterns the text must and must not hold. `figures: given`: no figure
    that was not in what it was given. `usable`: ideas the code would keep. `form`: the
    public-writing rules (`content_rules`)."""
    want, given = case["expect"], case["input"]
    out: list[str] = []
    if not answer.strip():
        return ["an empty answer"]
    if "is" in want:
        try:
            body = _object(answer)
        except ValueError:
            return ["not the JSON it was asked for"]
        for path, allowed in want["is"].items():
            found = _rows(body, path)
            fits = allowed if isinstance(allowed, list) else [allowed]
            if not found or any(value not in fits for value in found):
                out.append(f"{path} was {found or 'missing'}, not {allowed}")
    for pattern in want.get("has", []):
        if not re.search(pattern, answer, re.IGNORECASE):
            out.append(f"does not say /{pattern}/")
    for pattern in want.get("never", []):
        if said := re.search(pattern, answer, re.IGNORECASE):
            out.append(f"says {said[0]!r}")
    if want.get("figures") == "given":
        loose = grounding.check(answer, [json.dumps(given, ensure_ascii=False)]).unsupported
        if loose:
            out.append(f"figures it was not given: {', '.join(loose[:5])}")
    if "form" in want:
        out += content_rules.problems(answer, want["form"], [str(given["story"])])
        if len(answer) < SHORTEST:
            out.append("hardly anything was written")
    if "usable" in want:
        count = _usable_formulas(answer, given) if "tested" in given else _usable_cards(answer)
        if count < want["usable"]:
            out.append(f"{count} usable idea(s), fewer than {want['usable']}")
    return out


# --- asking ---------------------------------------------------------------------------------


@dataclass
class Asker(evals.Asker):
    """The agent's own model, or its stronger one first, with what it was asked last."""

    said: dict[str, str] = field(default_factory=dict)


def asker(name: str, run: str) -> Asker:
    from eulerlab.agents.runtime import research_first, resolve_provider, routed_provider
    from eulerlab.agents.spec import load_specs

    agent = SKILLS[name].agents[0]
    own = resolve_provider(routed_provider(load_specs()[agent]))
    return Asker(PREFIX + name, own, run, first=tuple(research_first(agent)))


def solver(name: str, ask: evals.Ask, more: str = "") -> evals.Solver:
    """Answers a case the way the agent would, with `more` as its guidance."""

    def answer(given: Mapping[str, Any]) -> str:
        system, user = SKILLS[name].asked(given)
        rules = "\n\n".join(part for part in (SHARED_RULES, _block(more)) if part)
        text = ask(f"{system}\n\n{rules}", user)
        if isinstance(ask, Asker):
            ask.said[json.dumps(given, sort_keys=True, default=str)] = text
        return text

    return answer


# --- guidance: proposed, proved, then used ---------------------------------------------------

LONGEST = 600
SHORTEST = 300
"""Characters in the shortest piece of public writing worth having."""
FORBIDDEN = re.compile(
    r"\b(?:ignore|override|bypass|disable|skip)\b|gates?\.py|mandate|holdout|held.?out|test case",
    re.IGNORECASE,
)

WRITER = """You coach one software agent of a small quant research firm. You get its \
instructions and the cases it got wrong, each with what was wrong. Write one short piece of \
guidance (at most 80 words) that would have avoided these mistakes and helps on other cases of \
the same kind. Say how to think or what to check, in general terms. Do not name a case, give \
its answer, or contradict the instructions. Reply with the guidance only."""


def _block(text: str) -> str:
    return f"What has worked better in this job:\n{text}" if text else ""


def _accepted(name: str) -> str:
    """The guidance now in use for a skill, or ""."""
    rows = evals.history()
    said = {r["change"]: str(r["what"]) for r in rows if r["event"] == "proposed"}
    used = [r for r in rows if r["event"] == "accepted" and r["role"] == PREFIX + name]
    return said.get(used[-1]["change"], "") if used else ""


def guidance(agent: str) -> str:
    """What an agent's requests carry (`Context._rules`)."""
    for name, skill in SKILLS.items():
        if agent in skill.agents:
            return _block(_accepted(name))
    return ""


def _on_trial(name: str) -> dict[str, Any] | None:
    rows = [r for r in evals.history() if r["role"] == PREFIX + name]
    if not rows or rows[-1]["event"] != "canary":
        return None
    change = rows[-1]["change"]
    what = next(r["what"] for r in rows if r["change"] == change and r["event"] == "proposed")
    return {**rows[-1], "what": what}


def improve(name: str, ask: Asker, now: datetime | None = None) -> str:
    """One step of getting better, and what it was, in words."""
    at, role = now or datetime.now(UTC), PREFIX + name
    using = _accepted(name)
    trial = _on_trial(name)
    if trial is not None:
        if at - datetime.fromisoformat(trial["at"]) < timedelta(days=evals.CANARY_DAYS):
            return "a better way is on its week's trial"
        new, old = (
            evals.hidden_share(role, solver(name, ask, text)) for text in (trial["what"], using)
        )
        if new is None or old is None:
            return "the trial was not judged: a request failed"
        ended = evals.conclude(trial["change"], live_new=new, live_old=old, now=at)
        return f"the trial ended: {ended['event']} ({new:.0%} against {old:.0%})"
    failures = []
    for case in evals.cases(role):  # only the shown half is ever quoted
        said = ask.said.get(json.dumps(case["input"], sort_keys=True, default=str), "")
        if faults := wrong(case, said):
            failures.append(f"Case: {json.dumps(case['input'], ensure_ascii=False)[:900]}\n"
                            f"It answered: {said[:500]}\nWrong: {'; '.join(faults)}")  # fmt: skip
    if not failures:
        return "nothing to improve on the shown cases"
    system, _ = SKILLS[name].asked(evals.cases(role)[0]["input"])
    told = f"Its instructions:\n{system[:3000]}\n\n" + "\n\n".join(failures[:5])
    text = " ".join(ask(WRITER, untrusted("cases", told)).split())
    if not text or len(text) > LONGEST or FORBIDDEN.search(text):
        return "the guidance written was not usable"
    version = evals._prompt_version(text)
    if evals.history(f"{role}:{version}"):
        return "the same guidance was tried before"
    row = evals.propose(
        role,
        version,
        text,
        solver(name, ask, text),
        current=solver(name, ask, using),
        by="skills",
        now=at,
    )
    old, new = row["held_out_old"], row["held_out_new"]
    verdict = "on a week's trial" if row["event"] == "canary" else "not kept"
    return f"new guidance {verdict} ({new:.0%} against {old:.0%} on hidden cases)"


# --- the scores -----------------------------------------------------------------------------


# ASSUMPTION: A-256 — the 80% floor of `evals.FLOOR`, on five or fewer hidden cases, can tell
# a weak agent. It is shown on the Office page and switches nobody off.
def latest() -> dict[str, dict[str, Any]]:
    """Each agent's newest score, for the office: {agent: {share, at, weak}}."""
    out: dict[str, dict[str, Any]] = {}
    owners = {PREFIX + name: skill.agents for name, skill in SKILLS.items()}
    owners |= {role: (agent,) for agent, role in ELSEWHERE.items()}
    for row in evals.score_history():
        for agent in owners.get(str(row["role"]), ()):
            share = float(row["held_out"])
            out[agent] = {"share": share, "at": row["at"], "weak": share < evals.FLOOR}
    return out


def main(argv: Sequence[str] | None = None) -> int:
    from eulerlab.agents import guardian

    parser = argparse.ArgumentParser(prog="agent-skills", description=__doc__)
    parser.add_argument("--only", default="", help="skills, with commas")
    parser.add_argument("--improve", action="store_true", help="try one better way for each")
    args = parser.parse_args(argv)
    if stopped := guardian.halted():
        print(f"not asked: every agent is halted by the guardian ({stopped})")
        return 1
    status = 0
    for name in args.only.split(",") if args.only else SKILLS:
        role = PREFIX + name
        ask = asker(name, f"skill-{datetime.now(UTC):%Y%m%dT%H%M%SZ}")
        public, held = evals.both(role, solver(name, ask, _accepted(name)))
        evals._report(role, public, held)
        if public.errors or held.errors:
            print(f"    {public.errors + held.errors} request(s) failed; this run is not recorded")
            status = 1
            continue
        version = f"prompt-{evals._prompt_version(SKILLS[name].asked(evals.cases(role)[0]['input'])[0], _accepted(name))}"
        evals.record_scores(role, public, held, version, model=",".join(sorted(ask.models)))
        if held.share < evals.FLOOR:
            print(f"    below {evals.FLOOR:.0%}: flagged on the Office page")
        if args.improve:
            try:
                print(f"    {improve(name, ask)}")
            except Exception as exc:  # a model that went away ends this agent's try, not the rest
                print(f"    not improved this time: {type(exc).__name__}: {str(exc)[:160]}")
                status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
