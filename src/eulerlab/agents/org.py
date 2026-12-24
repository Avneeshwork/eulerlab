"""The agent company: departments, their heads, the agents under them, and goals (ADR-123).

    you (CEO) ──┬── Head of Research ──────────── research, lab, skeptic, ...
                ├── Head of Data and Platform ─── data, engineering, operations
                └── Head of Portfolio and Risk ── portfolio, market_brief
    gate and mandate: outside the chart, answer only to you

`config/org.yaml` holds the structure, `config/company.yaml` the goals, and each
agent's own definition names its department in `reports_to`. The depth is fixed
(agent → head → CEO), so a loop or a second manager cannot be written down; what
can go wrong is a missing or unknown department, a head named like an agent, or
the gate put inside a department. `problems` lists those, and a test fails on any.

Since ADR-124 each head is an agent too (`config/agents/head_<dept>.yaml`,
`reports_to: ceo`, worker `workers.manager`): it splits your tasks among its
agents, checks their work and passes it up. This module only reads; tasks live
in `agents/tasks.py`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from eulerlab.agents.spec import CEO, NAME_PATTERN, AgentSpec

ORG_PATH = Path("config/org.yaml")
COMPANY_PATH = Path("config/company.yaml")
ID_PATTERN = r"^[a-z][a-z0-9_-]{1,31}$"
MANAGER = "eulerlab.agents.workers.manager"


class Head(BaseModel):
    """A department's manager. Its definition is the agent of the same name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(pattern=NAME_PATTERN)
    title: str = Field(min_length=3, max_length=80)
    assigns: str = Field(min_length=3, max_length=200)
    passes_up: str = Field(min_length=3, max_length=200)


class Department(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    title: str = Field(min_length=3, max_length=80)
    head: Head


class Outside(BaseModel):
    """Something that answers to the CEO but is no one's employee: the gate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    title: str = Field(min_length=3, max_length=80)
    note: str = ""


class Room(BaseModel):
    """A room of the office screen and who sits in it (ADR-243)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    title: str = Field(min_length=3, max_length=80)
    desks: list[str] = Field(default_factory=list)
    open: list[str] = Field(default_factory=list)
    """Seats nobody fills yet, by title."""


class Org(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ceo: str = Field(min_length=1, max_length=80)
    departments: list[Department] = Field(min_length=1)
    outside: list[Outside] = Field(default_factory=list)
    office: list[Room] = Field(default_factory=list)


class Goal(BaseModel):
    """A goal and how it is measured. Only the operator moves it to `approved`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    text: str = Field(min_length=3, max_length=200)
    measure: str = Field(min_length=3, max_length=200)
    status: Literal["proposed", "approved", "retired"] = "proposed"


class Company(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=80)
    goals: list[Goal] = Field(default_factory=list)
    departments: dict[str, list[Goal]] = Field(default_factory=dict)


def _read(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        msg = f"{path} must hold a mapping"
        raise ValueError(msg)
    return raw


def load_org(path: Path = ORG_PATH) -> Org:
    return Org.model_validate(_read(path))


def load_company(path: Path = COMPANY_PATH) -> Company:
    return Company.model_validate(_read(path))


def problems(org: Org, specs: dict[str, AgentSpec], company: Company | None = None) -> list[str]:
    """Everything wrong with the chart, in words. Empty means it is sound."""
    found: list[str] = []
    ids = [d.id for d in org.departments]
    heads = {d.head.name: d.id for d in org.departments}
    head_names = [d.head.name for d in org.departments]
    outside = {o.id for o in org.outside}
    for label, values in (("department id", ids), ("head name", head_names)):
        repeats = sorted({v for v in values if values.count(v) > 1})
        if repeats:
            found.append(f"repeated {label}: {', '.join(repeats)}")
    if CEO in ids:
        found.append(f"{CEO!r} is reserved for the operator and cannot be a department")
    for head, dept in sorted(heads.items()):
        if not head.startswith("head_"):
            found.append(
                f"head {head!r} must be named head_<something>, so a task knows it is a head's"
            )
        spec = specs.get(head)
        if spec is None:
            found.append(f"head {head!r} has no definition in config/agents/")
            continue
        if spec.reports_to != CEO:
            found.append(f"head {head!r} must report to {CEO!r}, not {spec.reports_to!r}")
        if spec.worker != MANAGER:
            found.append(f"head {head!r} must run {MANAGER}")
        if spec.options.get("department") != dept:
            found.append(f"head {head!r} must name department {dept!r} in its options")
    for name in sorted(outside & set(ids)):
        found.append(f"{name!r} is outside the chart and also a department")
    for name in sorted(outside & set(specs)):
        found.append(f"{name!r} is outside the chart and also an agent")
    for name, spec in sorted(specs.items()):
        if name in heads:
            continue
        if not spec.reports_to:
            found.append(f"agent {name!r} has no reports_to")
        elif spec.reports_to == CEO:
            found.append(f"agent {name!r} reports to the CEO but heads no department")
        elif spec.reports_to in outside:
            found.append(
                f"agent {name!r} reports to {spec.reports_to!r}, which is outside the chart"
            )
        elif spec.reports_to not in ids:
            found.append(f"agent {name!r} reports to unknown department {spec.reports_to!r}")
    staffed = {spec.reports_to for name, spec in specs.items() if name not in heads}
    for dept in ids:
        if dept not in staffed:
            found.append(f"department {dept!r} has no agents")
    if org.office:
        seated = [name for room in org.office for name in room.desks]
        for name in sorted(set(specs) - set(seated)):
            found.append(f"agent {name!r} has no desk in the office")
        for name in sorted(set(seated) - set(specs)):
            found.append(f"the office has a desk for {name!r}, which is not an agent")
        for name in sorted({n for n in seated if seated.count(n) > 1}):
            found.append(f"agent {name!r} has more than one desk")
    if company is not None:
        for dept in sorted(set(company.departments) - set(ids)):
            found.append(f"goals for unknown department {dept!r}")
        goal_ids = [g.id for g in company.goals] + [
            g.id for goals in company.departments.values() for g in goals
        ]
        repeats = sorted({g for g in goal_ids if goal_ids.count(g) > 1})
        if repeats:
            found.append(f"repeated goal id: {', '.join(repeats)}")
    return found


def head_of(org: Org, department: str) -> str:
    """The head's agent name for a department id. Raises on an unknown department."""
    for d in org.departments:
        if d.id == department:
            return d.head.name
    msg = f"no department {department!r}. Departments: {', '.join(d.id for d in org.departments)}"
    raise KeyError(msg)


def members(org: Org, specs: dict[str, AgentSpec], department: str) -> dict[str, AgentSpec]:
    """The agents a head manages: every non-head definition reporting to its department."""
    heads = {d.head.name for d in org.departments}
    return {
        name: spec
        for name, spec in sorted(specs.items())
        if spec.reports_to == department and name not in heads
    }


def person(spec: AgentSpec, enabled: bool | None = None) -> dict[str, Any]:
    """One node of the tree: who it is, what it does every day and what it can be given."""
    return {
        "name": spec.name,
        "title": spec.title,
        "role": spec.role,
        "job": spec.job,
        "enabled": spec.enabled if enabled is None else enabled,
        "schedule": spec.schedule,
        "uses_model": spec.uses_model,
        "duties": list(spec.duties),
        "can_do": [s.model_dump() for s in spec.can_do],
        "never": list(spec.never),
    }


def role_table(specs: dict[str, AgentSpec]) -> list[dict[str, Any]]:
    """The nine roles (ADR-181): decision fed, model route, agents, last 30 days' spend."""
    from eulerlab.agents import roles

    spent = roles.spend(dict(specs))
    odd = roles.exceptions(dict(specs))
    return [
        {
            "role": r.name,
            "decision": r.decision,
            "tier": r.tier,
            "routed": roles.provider_for(r.name),
            "agents": spent[r.name]["agents"],
            "inr_30d": spent[r.name]["inr"],
            "requests_30d": spent[r.name]["requests"],
            "own_provider": {a: odd[a]["own"] for a in spent[r.name]["agents"] if a in odd},
        }
        for r in roles.ROLES.values()
    ]


def chart(org: Org, specs: dict[str, AgentSpec], company: Company) -> dict[str, Any]:
    """The chart as the AI tab draws it: CEO, departments with head, agents and goals."""

    def goals(items: list[Goal]) -> list[dict[str, str]]:
        return [g.model_dump() for g in items]

    return {
        "ceo": org.ceo,
        "company": company.name,
        "goals": goals(company.goals),
        "departments": [
            {
                "id": d.id,
                "title": d.title,
                "head": {
                    **d.head.model_dump(),
                    **(person(specs[d.head.name]) if d.head.name in specs else {}),
                    "running": d.head.name in specs and specs[d.head.name].enabled,
                },
                "goals": goals(company.departments.get(d.id, [])),
                "agents": [person(spec) for spec in members(org, specs, d.id).values()],
            }
            for d in org.departments
        ],
        "outside": [o.model_dump() for o in org.outside],
        "roles": role_table(specs),
        "problems": problems(org, specs, company),
    }
