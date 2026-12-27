"""What an agent asks you to approve, as a document you can read (ADR-295).

    an inbox item + the files it points at
        -> `build(item_id)`: Markdown, in one order for every kind of request
           what is asked, why, the evidence, the weak points, the content itself,
           where it stands on the way to the Library, and what your answer does
        -> the page draws it, and prints it as a PDF

**Code writes it, from saved records.** No model rewrites a request, so the
figures you approve are the ones the agent's run stored. A file that is missing
is said to be missing; it is never left out silently.

**It only reads.** An item's `ref` is followed into the project's own cards,
drafts and notes and the agents' folder, and nowhere else (`_file`). It lives
beside the routes, not in `agents/`, because it reads the trial ledger and git,
which no agent module may import (`agents/boundaries.py`).
"""

from __future__ import annotations

import difflib
import json
import re
import subprocess
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from eulerlab import constitution
from eulerlab.agents import inbox
from eulerlab.agents.runtime import Item, Output
from eulerlab.agents.spec import home, load_specs

IST = ZoneInfo("Asia/Kolkata")
FOLDERS = ("research", "hypotheses", "docs")
"""The project folders a request may point into, besides the agents' own."""
MAX_DIFF_LINES = 400
BRANCH = re.compile(r"agent-[a-z]+/[A-Za-z0-9._-]+")

Git = Callable[[Sequence[str]], str]


@dataclass(frozen=True)
class Document:
    id: str
    agent: str
    title: str
    at: str
    markdown: str
    approve: str
    """What Approve does, in one line, for beside the button."""
    next_step: str
    """What is left for you to do after approving, or ''."""
    decision: str = ""
    """`approved` or `dismissed` once decided."""

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class Case:
    """One request, and where its files are."""

    item: Item
    agent: str
    output: Output
    root: Path
    repo: Path
    git: Git

    @property
    def run(self) -> Path:
        return self.root / self.agent / self.output.run_id


@dataclass
class Parts:
    """What each kind of request fills in; `build` puts them in order."""

    title: str
    asks: str
    approve: str
    dismiss: str = (
        "Nothing is started. The same request stays quiet for a week, unless it turns critical."
    )
    next_step: str = ""
    body: str = ""


# --- reading -----------------------------------------------------------------------------


def _file(case: Case, ref: str) -> Path | None:
    """The file or folder `ref` names, if it is there and inside a folder a request may show."""
    if not ref or "://" in ref:
        return None
    path = Path(ref)
    path = (path if path.is_absolute() else case.repo / path).resolve()
    allowed = [(case.repo / f).resolve() for f in FOLDERS] + [case.root.resolve()]
    if not any(path.is_relative_to(a) for a in allowed) or not path.exists():
        return None
    return path


def _yaml(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        found = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError):
        return {}
    return found if isinstance(found, dict) else {}


def _json(path: Path) -> dict[str, Any]:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _git(repo: Path) -> Git:
    def run(args: Sequence[str]) -> str:
        done = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, check=False, timeout=20
        )
        return done.stdout if done.returncode == 0 else ""

    return run


# --- writing Markdown --------------------------------------------------------------------


def _cell(value: object) -> str:
    return " ".join(str(value).split()).replace("|", "/")


def _table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [" | ".join(_cell(c) for c in row) for row in (head, *rows)]
    return "\n".join(
        [f"| {lines[0]} |", "|" + "---|" * len(head), *(f"| {x} |" for x in lines[1:])]
    )


def _bullets(rows: Iterable[object]) -> str:
    return "\n".join(f"- {' '.join(str(r).split())}" for r in rows)


def _steps(rows: Iterable[str]) -> str:
    return "\n".join(f"{n}. {row}" for n, row in enumerate(rows, 1))


def _code(text: str) -> str:
    return f"```\n{text.replace('```', chr(39) * 3).rstrip()}\n```"


def _section(heading: str, text: str) -> str:
    return f"## {heading}\n\n{text.strip()}" if text.strip() else ""


def _join(*parts: str) -> str:
    return "\n\n".join(p.strip() for p in parts if p.strip())


def _when(at: str) -> str:
    try:
        there = datetime.fromisoformat(at).astimezone(IST)
    except ValueError:
        return at
    return f"{there.day} {there:%B %Y, %H:%M} IST"


_PAIR = re.compile(r"^([A-Za-z][\w &/()'-]{1,38}): +(.+)$")


def _prose(text: str) -> str:
    """An agent's plain lines: runs of `name: value` as a table, the rest as paragraphs."""
    out: list[str] = []
    pairs: list[tuple[str, str]] = []

    def flush() -> None:
        if len(pairs) > 1:
            out.append(_table(("What", "Detail"), pairs))
        else:
            out.extend(f"**{name}:** {value}" for name, value in pairs)
        pairs.clear()

    for line in text.splitlines():
        found = _PAIR.match(line.strip())
        if found:
            pairs.append((found[1][0].upper() + found[1][1:], found[2]))
            continue
        flush()
        if line.strip():
            out.append(line.strip())
    flush()
    return "\n\n".join(out)


# --- the way to the Library --------------------------------------------------------------

GATE_WORDS = {
    "min_full_sample_sharpe": "a Sharpe of at least {} after costs",
    "require_positive_each_half": "a profit in each half of the history",
    "require_positive_at_2x_costs": "a profit with every cost doubled",
    "min_positive_year_fraction": "a profit in at least {:.0%} of years",
}


def _gate_bar(repo: Path) -> str:
    """The gate's bar, read from the mandate as it stands today."""
    mandate = _yaml(repo / "mandate.yaml")
    if mandate.get("mode") != "simple":
        return "Every rule of the strict bar in `mandate.yaml`."
    rules = mandate.get("simple") or {}
    said = [words.format(rules[k]) for k, words in GATE_WORDS.items() if rules.get(k)]
    return f"It needs {', '.join(said)}, and sound evidence." if said else "See `mandate.yaml`."


def _path_to_library(repo: Path, stage: str, notes: dict[str, str] | None = None) -> str:
    """The seven steps a strategy takes, with this one's place marked."""
    steps = (
        ("idea", "Idea", "Written down before any number is seen."),
        ("first", "First backtest", "Run by the agent before you are asked."),
        ("you", "Your approval", "Starts the full test."),
        (
            "test",
            "Full test",
            "Tested again on many separate periods. The newest data is held back.",
        ),
        ("gate", "Gate", _gate_bar(repo)),
        ("library", "Library", "PROMOTE or PAPER gets a full report there. A KILL is put away."),
        (
            "paper",
            "Paper trading",
            "A pass gets a paper book, which starts with the last 3 months. Real money is always a separate decision by you.",
        ),
    )
    names = [s[0] for s in steps]
    at = names.index(stage) if stage in names else len(names)
    rows = [
        (
            f"{n + 1}. {title}",
            "Done" if n < at else "**Now**" if n == at else "Next",
            (notes or {}).get(name, what),
        )
        for n, (name, title, what) in enumerate(steps)
    ]
    return _section(
        "Where it stands on the way to the Library", _table(("Step", "", "What happens"), rows)
    )


def _dates(card: dict[str, Any]) -> str:
    """Which days the backtest reads and which are the forward test (ADR-296)."""
    held = card.get("holdout") or {}
    if not held.get("starts"):
        return ""
    cut = date.fromisoformat(str(held["starts"])[:10])
    rows = [
        ("Backtest", f"Up to {_day(cut - timedelta(days=1))}"),
        ("Forward test", f"From {_day(cut)} to today, and on from there"),
        ("Older prices in the forward test", "Used only to work out signals, never counted"),
    ]
    note = ""
    if not held.get("first_tested"):
        day = str((card.get("source") or {}).get("day") or "")
        if day and not card.get("id", "").startswith("H-"):
            own = date.fromisoformat(constitution.holdout_block(date.fromisoformat(day))["starts"])
            note = (
                f"The first backtest stopped there. If you approve, the full test reads up to "
                f"{_day(own - timedelta(days=1))} and the forward test starts on {_day(own)}: "
                "3 months before the day it was first tested."
            )
        else:
            note = "Tested before the 3-month rule, so it keeps these dates."
    return _section("The dates", _join(_table(("Test", "Days"), rows), note))


def _day(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def _gate_ready() -> str:
    """A warning when the full test would refuse to start, or ''."""
    from eulerlab.validation import ledger

    chain = ledger.verify_chain()
    if chain.intact:
        return ""
    return (
        "> **The full test cannot run now.** The log of every test does not add up "
        f"({chain.detail}). Approving would stop before the gate until that is repaired."
    )


# --- strategies --------------------------------------------------------------------------


def _formula(name: object) -> str:
    return f"`{str(name).removeprefix('formula:')}`"


def _rule(spec: dict[str, Any]) -> str:
    """What the card trades, one line for each configuration."""
    rows = []
    for c in spec.get("configurations") or []:
        if c.get("shape") == "rank_and_hold":
            floor = float(c.get("min_turnover") or 0)
            rows.append(
                f"Rank stocks by {_formula(c.get('feature'))}, hold the top {c.get('top_n')} equally, "
                f"and choose again every {c.get('rebalance')} sessions."
                + (f" Only stocks trading at least ₹{floor / 1e7:g} crore a day." if floor else "")
            )
        else:
            rows += [
                f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in c.items() if k != "shape"
            ]
    return _bullets(rows)


def _by_year(curve: dict[str, Any]) -> str:
    """Each calendar year's return, from the stored equity curve."""
    equity = curve.get("equity") or {}
    last: dict[str, float] = {}
    values = [float(v) for v in equity.get("values") or []]
    for day, value in zip(equity.get("days") or [], values, strict=False):
        last[str(day)[:4]] = value
    if not last:
        return ""
    before, rows = values[0], []
    for year, value in sorted(last.items()):
        rows.append((year, f"{value / before - 1:+.1%}" if before else "n/a"))
        before = value
    return _table(("Year", "Return after costs"), rows)


def _percent(value: Any) -> str:
    return "not measured" if value is None else f"{float(value):+.1%}"


def _number(value: Any) -> str:
    return "not measured" if value is None else f"{float(value):.2f}"


def _lab(case: Case) -> Parts:
    item = case.item
    path = _file(case, item.ref)
    card = _yaml(path / "card.yaml" if path is not None and path.is_dir() else path)
    found = _json(case.run / f"{item.data.get('card', '')}.json")
    family = str(item.data.get("family") or card.get("family") or "strategy").replace("_", " ")
    tests = found.get("backtests") or []
    curves = found.get("curves") or []
    evidence: list[str] = []
    weak: list[str] = []
    for n, b in enumerate(tests):
        label = f"### Version {n + 1}: {'survived' if b.get('survived') else 'did not survive'}"
        evidence += [
            label if len(tests) > 1 else "",
            _table(
                ("Measure", "Result", "What it means"),
                [
                    ("Return a year", _percent(b.get("annualised")), "After costs"),
                    ("Worst fall", _percent(b.get("max_drawdown")), "From a high to the next low"),
                    (
                        "Sharpe",
                        _number(b.get("robust_sharpe")),
                        "Return for the ups and downs taken. Higher is steadier",
                    ),
                    (
                        "Sharpe over Nifty",
                        _number(b.get("excess_sharpe_vs_nifty")),
                        "Above zero beats holding Nifty",
                    ),
                ],
            ),
            _by_year(curves[n]) if n < len(curves) else "",
        ]
        weak += [str(c) for c in b.get("critical") or []]
    ranks = [
        f"Does the ranking predict returns? {_formula(s.get('feature'))}: {float(s['mean_ic']):+.3f} "
        f"(t {float(s['t_stat']):.1f} over {s.get('periods')} periods), "
        + ("passed." if s.get("passed") else "failed.")
        for s in found.get("screens") or []
    ]
    window = str(found.get("window", ""))
    if not found:
        evidence = [
            "The stored results file is missing. This is what the agent wrote:",
            _prose(item.body),
        ]
    weak += [str(f) for f in card.get("red_flags") or []]
    return Parts(
        title=f"New strategy: {family}",
        asks="The idea lab tested this strategy and it survived. It asks to send it to the full test and the gate.",
        approve="Starts the full test and the gate now. A pass goes to the Library and gets a paper book.",
        dismiss="It is not registered or tested further.",
        body=_join(
            _gate_ready(),
            _section(
                "The idea",
                _join(str(card.get("claim", "")), str(card.get("rationale", "")))
                or "The card with the idea is missing from disk.",
            ),
            _section("The rule", _rule(card)),
            _dates(card),
            _section(
                "First backtest",
                _join(f"Tested on {window}." if window else "", *evidence, _bullets(ranks)),
            ),
            _section("Weak points", _bullets(weak)),
            _path_to_library(case.repo, "you"),
        ),
    )


def _autopilot(case: Case) -> Parts:
    item = case.item
    card = _yaml(_file(case, item.ref))
    name, _, rest = item.title.partition(" ")
    verdict = rest.partition(":")[0]
    return Parts(
        title=f"Autopilot strategy {name}: {verdict}",
        asks="Autopilot wrote and tested this rule. It passed the gate, so its report and paper book were made. "
        "It asks you to look at it.",
        approve="Records that you have seen it. Its report and paper book are already made.",
        dismiss="Records that you do not want it. Its paper book keeps running until you stop it.",
        next_step="To stop its paper trading, use Stop on the paper books page.",
        body=_join(
            _section(
                "The idea",
                _join(str(card.get("claim", "")), str(card.get("rationale", "")))
                or "The strategy's card is missing from disk.",
            ),
            _section("The rule", _rule(card)),
            _dates(card),
            _section("Test results", str(card.get("result", "")) or _prose(item.body)),
            _section("Weak points", _bullets(card.get("red_flags") or [])),
            _path_to_library(
                case.repo,
                "paper",
                {
                    "you": "Not needed: Autopilot sends its own clean rules to the gate.",
                    "paper": item.body.splitlines()[-1],
                },
            ),
        ),
    )


def _research(case: Case) -> Parts:
    item = case.item
    folder = _file(case, item.ref)
    folder = folder if folder is not None and folder.is_dir() else None
    paper = _yaml(folder / "paper.yaml" if folder else None)
    card = _yaml(folder / "card.yaml" if folder else None)
    review = folder / "review.txt" if folder else None
    about = [
        (k.capitalize(), paper[k])
        for k in ("title", "authors", "year", "version_read")
        if paper.get(k)
    ]
    return Parts(
        title=f"Research draft: {item.title}",
        asks="The research agent read a paper and drafted a strategy from it.",
        approve="Only records your decision. The idea lab tests complete drafts by itself.",
        next_step=f"To register it yourself: `make paper-agent-approve DRAFT={item.ref}`"
        if folder
        else "",
        body=_join(
            _section(
                "The paper",
                _join(
                    _table(("What", "Detail"), [(k.replace("_", " "), v) for k, v in about])
                    if about
                    else "",
                    str(paper.get("summary", "")),
                    f"[Open the paper]({paper['source_url']})"
                    if str(paper.get("source_url", "")).startswith("https://")
                    else "",
                )
                or _prose(item.body),
            ),
            _section("The idea", _join(str(card.get("claim", "")), str(card.get("rationale", "")))),
            _section("The rule", _join(str(paper.get("trade_idea", "")), _rule(card))),
            _dates(card),
            _section("Weak points", _bullets(card.get("red_flags") or [])),
            _section(
                "The checks on the draft",
                _code(review.read_text(encoding="utf-8")) if review and review.is_file() else "",
            ),
            _path_to_library(case.repo, "first"),
        ),
    )


# --- everything else ---------------------------------------------------------------------


def _changed(before: str, after: str) -> str:
    rows = list(difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0))[2:]
    return "\n".join(r for r in rows if not r.startswith("@@"))


def _page(case: Case) -> Parts:
    """A rewritten handbook page: what changes, then the whole page."""
    item = case.item
    draft = _file(case, item.ref)
    now = _file(case, str(item.data.get("page", "")))
    new = draft.read_text(encoding="utf-8") if draft and draft.is_file() else ""
    old = now.read_text(encoding="utf-8") if now and now.is_file() else ""
    # Links to other pages go nowhere from here, and its headings sit under ours.
    shown = re.sub(r"\[([^\]]+)\]\((?!https://)[^)]*\)", r"\1", new)
    shown = re.sub(r"^#{1,3} ", "### ", shown, flags=re.MULTILINE)
    changes = _changed(old, new)
    return Parts(
        title=item.title.replace("Updated page drafted", "Handbook page rewritten"),
        asks="The knowledge keeper rewrote a handbook page and asks to replace the old one.",
        approve="Only records your decision. The page changes when you run its command.",
        next_step=f"To put the new page in place: `make metrics-accept DRAFT={item.ref}`"
        if new
        else "",
        body=_join(
            _section(
                "What changes",
                (
                    "Lines with a minus go, lines with a plus come in.\n\n" + _code(changes)
                    if changes
                    else "Nothing: both are the same."
                )
                if new and old
                else "The page in use was not found, so there is nothing to compare with."
                if new
                else "",
            ),
            _section(
                "The new page",
                shown or f"The drafted page is missing from disk ({item.ref or 'no file named'}).",
            ),
        ),
    )


def _code_change(case: Case) -> Parts:
    item = case.item
    branch = item.ref if BRANCH.fullmatch(item.ref) else ""
    diff = ""
    if branch:
        diff = case.git(["diff", f"HEAD...{branch}"]) or case.git(
            ["diff", f"HEAD...origin/{branch}"]
        )
    lines = diff.splitlines()
    fix = str(item.data.get("fix_id", ""))
    cut = (
        f"\n\nThe first {MAX_DIFF_LINES} of {len(lines)} lines."
        if len(lines) > MAX_DIFF_LINES
        else ""
    )
    return Parts(
        title=f"Code change: {item.title}",
        asks="The engineering agent changed code on its own branch, not in the app you use.",
        approve="Only records your decision. The code is merged when you run its command."
        if fix
        else "Only records your decision.",
        next_step=f"To merge it: `make agent-fix-apply ID={fix}`" if fix else "",
        body=_join(
            _section(
                "What the agent says",
                # Its merge command is the next step, said once below.
                _prose("\n".join(x for x in item.body.splitlines() if "to merge it:" not in x)),
            ),
            _section(
                "The changed lines",
                (_code("\n".join(lines[:MAX_DIFF_LINES])) + cut)
                if lines
                else f"The branch {branch} is not on this computer, or is merged already."
                if branch
                else "",
            ),
        ),
    )


_WEIGHT = re.compile(r"^(\S+)(?: \((\S+)\))?: ([\d.]+%) \(backtest vol ([\d.]+%)\)$")


def _weights(case: Case) -> Parts:
    found = [(line, _WEIGHT.match(line.strip())) for line in case.item.body.splitlines()]
    rows = [(m[1], m[3], m[4]) for _, m in found if m]
    rest = "\n\n".join(line for line, m in found if not m)
    return Parts(
        title=f"Portfolio {case.item.title}",
        asks="The portfolio agent suggests how much of the money each strategy should get.",
        approve="Only records your decision. No money moves and no book is resized.",
        body=_join(
            _section(
                "Suggested weights",
                _join(
                    "Steadier strategies get more. The last column is how much each one's value swung in its backtest, over a year.",
                    _table(("Strategy", "Share of money", "Yearly swing"), rows),
                    rest,
                ),
            )
        ),
    )


def _article(case: Case) -> Parts:
    form = str(case.item.data.get("form", "draft"))
    text = re.sub(r"^#{1,2} ", "### ", case.item.body, flags=re.MULTILINE)
    return Parts(
        title=case.item.title,
        asks=f"The content agent wrote this {form}. It cannot post it.",
        approve="Marks it ready. Nothing is posted.",
        next_step="Copy it from the Content page and post it yourself.",
        body=_section("The draft", text),
    )


def _plain(case: Case) -> Parts:
    """An alert, a data request or anything new: the agent's own words, laid out."""
    item = case.item
    fix = (
        item.ref
        if item.ref and _file(case, item.ref) is None and not BRANCH.match(item.ref)
        else ""
    )
    if item.data.get("deployment"):
        fix = "To stop it, press Stop on that paper book."
    alert = item.kind == "alert"
    return Parts(
        title=item.title,
        asks="The agent found something only you can fix."
        if alert
        else "The agent asks for your decision.",
        approve="Records that you have seen it. It does not fix anything by itself."
        if alert
        else "Only records your decision.",
        next_step=fix,
        body=_section("What the agent says", _prose(item.body) or "It gave no details."),
    )


def _shape(case: Case) -> Callable[[Case], Parts]:
    agent, item = case.agent, case.item
    if item.kind == "alert":
        return _plain
    if agent == "lab" and item.data.get("card"):
        return _lab
    if agent == "autopilot" and item.ref.startswith("hypotheses/"):
        return _autopilot
    if agent == "portfolio" and item.data.get("weights"):
        return _weights
    if agent == "engineering" and BRANCH.match(item.ref):
        return _code_change
    return {"research": _research, "knowledge_keeper": _page, "content": _article}.get(
        agent, _plain
    )


def _answer(done: inbox.Recorded | None) -> str:
    if done is None:
        return ""
    return _section(
        "Your decision",
        _join(
            f"**{done.decision.capitalize()}** on {_when(done.at)}.",
            f"**Your views:** {done.note}" if done.note else "",
            f"**What you asked for next:** {done.next_step}" if done.next_step else "",
        ),
    )


def build(
    item_id: str,
    *,
    root: Path | None = None,
    repo: Path | None = None,
    names: list[str] | None = None,
    git: Git | None = None,
) -> Document:
    """The document for one request, decided or not. Raises KeyError for an unknown id."""
    root, repo = home(root), (repo or Path()).resolve()
    found = inbox.locate(item_id, root, names)
    if found is None:
        raise KeyError(f"no agent item {item_id!r}")
    agent, output, item = found
    case = Case(item, agent, output, root, repo, git or _git(repo))
    parts = _shape(case)(case)
    spec = load_specs().get(agent)
    done = inbox.decisions(root).get(item_id)
    title = " ".join(parts.title.split())
    markdown = _join(
        f"# {title}",
        f"*{parts.asks}*",
        f"From the {spec.title if spec else agent}, {_when(output.finished or output.started)}.",
        _answer(done),
        parts.body,
        _section(
            "What your answer does",
            _join(
                f"**Approve:** {parts.approve}",
                f"**Dismiss:** {parts.dismiss}",
                f"**Next step for you:** {parts.next_step}" if parts.next_step else "",
            ),
        ),
    )
    return Document(
        id=item_id,
        agent=agent,
        title=title,
        at=output.started,
        markdown=markdown + "\n",
        approve=parts.approve,
        next_step=parts.next_step,
        decision=done.decision if done else "",
    )
