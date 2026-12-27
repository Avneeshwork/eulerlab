"""How the content agent writes an article: read the request, find sources, plan, write, edit (ADR-289).

    your request, word for word
      -> read:    what it asks for, which of our notes answer it, what to search for
      -> sources: our paper library, then the public paper searches (`paper_search`)
      -> plan:    a headline, takeaways, 4 to 6 sections, each with its job and sources
      -> write:   in two parts, so neither is rushed
      -> edit:    the whole text once more, with what `faults` found
      -> dress:   code adds the date, the reading time and the reference list

One request from one page of notes gave a 450-word article padded with definitions, on a
subject nobody asked for (26 December 2026). So the request itself reaches the model, the
material is wider, and code measures the result.

**The model never writes a reference.** It marks a sentence `[2]`; the title, authors and
link are copied from the search service or from the library. A mark with no source is removed.

**What the rules refuse is taken out.** After the last edit, a sentence `content_rules`
refuses, or with a figure that is in none of the material, is removed by code. What is left
must still be a full article, or there is none: no template stands in for one.
"""

from __future__ import annotations

import json
import re
import statistics
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from eulerlab.agents import content_rules, grounding
from eulerlab.agents.content_desk import Story
from eulerlab.agents.runtime import untrusted
from eulerlab.assistant import private, web
from eulerlab.research import library, paper_search

Ask = Callable[[str, str, Callable[[str], object] | None], str]
Search = Callable[[str], tuple[list[paper_search.Candidate], list[str]]]

REQUESTS = 6
"""The most model requests one article takes."""
NOTES = 4
SOURCES = 8
SOURCE_CHARS = 900
MIN_SCORE = 0.5
"""The share of a search's words a paper must use to be offered to the writer."""
OURS_FIRST = 0.2
"""Added to a library paper's score. Someone chose it; a search returns weak journals too."""
WORDS = (1100, 2300)
LEAST_WORDS = 800
"""Under this, what is left after the rules is not an article."""
LEAST_SOURCES = 3
READING_SPEED = 220
"""Words a minute, for "6 min read"."""
ENDING = "The bottom line"
SHORT = "In short"
MATERIAL_CHARS = 40_000


class Unfit(RuntimeError):
    """What was written is not an article that may go out."""


class Request(BaseModel):
    model_config = ConfigDict(extra="ignore")

    angle: str = Field(min_length=10, max_length=600)
    asks: list[str] = Field(min_length=1, max_length=6)
    notes: list[int] = Field(default_factory=list, max_length=12)
    searches: list[str] = Field(default_factory=list, max_length=6)


class Section(BaseModel):
    model_config = ConfigDict(extra="ignore")

    heading: str = Field(min_length=3, max_length=120)
    job: str = Field(min_length=10, max_length=900)
    sources: list[int] = Field(default_factory=list)


class Outline(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(min_length=10, max_length=140)
    standfirst: str = Field(min_length=30, max_length=400)
    takeaways: list[str] = Field(min_length=3, max_length=5)
    sections: list[Section] = Field(min_length=4, max_length=7)
    missing: list[str] = Field(default_factory=list, max_length=6)


@dataclass(frozen=True)
class Article:
    text: str
    title: str
    story: str
    """The first note it was written from."""
    facts: str
    missing: list[str] = field(default_factory=list)
    """Parts of the request it says it could not answer."""
    notes: list[str] = field(default_factory=list)
    """What is still short of the standard, for the operator to look at."""


HOUSE = """You write for the public about markets, as one careful person who builds and tests trading ideas in India.
Voice: {voice}
Reader: {audience}.
Today is {today}.

How it should read:
- Like a person explaining something they did to a smart friend. Say "I" or "we", have a view, admit what is awkward.
- Vary the length of sentences and paragraphs. Some sentences are four words. Some run on because the thought does.
- Concrete before abstract: a stock on a screen, a trader at 09:15, a cost on a contract note. Then the idea.
- Explain a term inside the sentence that needs it. Never follow a term with a sentence such as "X means Y".
- Each paragraph moves the argument on. Cut anything already said, and any sentence that only announces the next one.
- Never use: delve, crucial, pivotal, landscape, realm, robust, underscore, testament, moreover, furthermore, "it is important to note", "in today's world", "in conclusion", "not just X but Y", "it's not X, it's Y". No em dashes, no emojis, no rhetorical question as an opening, no lists of three adjectives.

What it may say:
- Use only facts in the notes and sources. No other number, name, date, study or event.
- Give the period or date of every past fact, as the material states it.
- Mark each fact from a source with its number in square brackets, such as [2], at the end of the sentence. You have read only the summary shown, so claim no more than it says, and keep what a study asks apart from what it found. Our own notes take no number.
- Credit an idea to whoever had it. Never write that we built or invented a rule the material says came from someone else.
- Never invent an experience, a memory, a mistake or a feeling of mine. "I" may only do what the material says was done.
- Never say what to buy, sell or hold. Never name a listed company or a stock.
- Never give a return, profit, Sharpe ratio, win rate, fall or any other result as a figure, ours or a paper's. If the request asks for results, say so once, in one sentence of the article and nowhere else: the return figures are left out because I am not registered with SEBI. Then tell in full how the test was done, over which years, with which costs, and where it is weak.
- Never say a strategy works, was approved or passed. Do not mention file names, ids, internal tools, screens, tabs or report pages, code, private money, or the notes and material you were given. No hashtags.
- A worked example uses invented numbers. Put it in a quote block whose first line is "> **An example with made-up numbers.**"."""

READ = """A reader's request for an article is below, with a numbered list of notes the project holds.
Reply with one JSON object and nothing else:
{"angle": "what this article will argue or explain, and why a reader would care, in one or two sentences",
 "asks": ["each separate thing the request asks for, in its own words"],
 "notes": [numbers of up to 4 notes that really help answer it, best first],
 "searches": ["3 short searches, 3 to 5 words each, in the words academic papers use for the market effect behind the subject, such as momentum returns or trend following"]}
Stay on the subject of the request. Leave out a note that is only loosely near it, and any note about how our software or orders work."""

PLAN = """Plan the article. Reply with one JSON object and nothing else:
{"title": "a specific headline under 90 characters that a person would write; no colon if you can avoid it",
 "standfirst": "one or two sentences under the headline: what the reader will get",
 "takeaways": ["3 or 4 plain sentences, each worth knowing alone"],
 "sections": [{"heading": "a specific heading, sentence case", "job": "what this section must tell the reader, with the facts to use", "sources": [source numbers]}],
 "missing": ["any part of the request the material cannot answer"]}
Use 4 to 6 sections. Together they must answer every part of the request, in an order where each needs the one before. Include one worked example, one small table that compares or sums up something, what published research says (one argument that uses 2 to 4 studies, not a list of papers), and a section on what could be wrong or who disagrees. The ending is written separately, so do not plan it."""

FIRST = """Write the opening and sections 1 to {upto} of the plan in Markdown. The opening has no heading: two or three short paragraphs that start with something concrete, and by the third paragraph say what the article is about and why it matters. Then each section under its "## " heading, 200 to 350 words each. Do not write the title, the takeaways or an ending."""

SECOND = """Here is the first part as written. Write the remaining sections, {after} onwards, under their "## " headings, 200 to 350 words each, then "## {ending}": two or three paragraphs that answer the request directly, say what is still not known, and leave one thought worth keeping. Do not repeat what the first part said."""

EDIT = """You are the editor. Below is the full draft. Return the whole article again in Markdown, better, and nothing else.
Keep this order: "# " title, one line in *italics* under it, "## {short}" with 3 or 4 bullets, the opening, the sections, "## {ending}".
It must keep a small Markdown table and the quote block with the made-up example; if either is missing, add it from what the draft already says.
Keep it between {least} and {most} words. Keep the source numbers on the facts they belong to. Add no facts.
Read it as the reader would: cut repetition, padding and stiff lines, fix the joins between sections, and make sure every part of the request is answered.
Check the ending against the sections: it may not call unknown what they say is known, or the reverse. If a paragraph only lists studies, make it argue one point with two or three of them.
{faults}"""

BOT = re.compile(
    r"\b(?:delv(?:e|es|ing)|tapestry|testament to|pivotal|crucial|underscor(?:e|es|ing)|landscape|realm"
    r"|intricate|moreover|furthermore|in conclusion|to summari[sz]e|overall,|seamless|game[- ]changer"
    r"|robust|it(?:'s| is) (?:important|worth) (?:to note|noting)|in today's|in the world of|let's (?:dive|explore)"
    r"|whether you're|at the end of the day|unlock(?:s|ing)?|not (?:just|only) [^.;]{2,60} but"
    r"|it(?:'s| is) not (?:about )?[^.;,]{2,50}[,;] it(?:'s| is))\b",
    re.IGNORECASE,
)
"""Words and turns that mark text as a chatbot's (research 316)."""
LEAK = re.compile(
    r"\b(?:not held|the (?:material|notes) (?:i|we|you)?|internal|in-house|validation screen|our (?:own )?(?:software|codebase|engine)"
    r"|(?:attribution|new) tab|report page|i (?:have|had|'ve) been (?:wrong|burned|fooled))\b",
    re.IGNORECASE,
)
"""Words from inside the project that mean nothing to a reader, and memories nobody has."""
OPENING = re.compile(r"(?mi)^#{1,3} *(?:the )?(?:opening|introduction|intro)\s*$\n*")
"""A heading over the opening, which has none."""
DEFINES = re.compile(r"(?:An? |The )?[\w' -]{2,40}? (?:means|refers to|is defined as|is a term)\b")
MARK = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\](?!\()")
EXAMPLE = re.compile(r"(?m)(?:^>.*(?:\n|\Z))+")


def _object(text: str) -> object:
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


def _asked[M: BaseModel](ask: Ask, kind: type[M], system: str, user: str) -> M:
    """The model's JSON as `kind`. An unusable answer moves on to the next model."""

    def read(text: str) -> M:
        return kind.model_validate(_object(text))

    try:
        return read(ask(system, user, read))
    except ValueError as exc:
        raise Unfit(f"the model's {kind.__name__.lower()} could not be read") from exc


# --- the material ----------------------------------------------------------------------


def _of_its_day(summary: str, year: int) -> str:
    """The summary without sentences on later years. Ours sometimes add what newer studies
    found, and an article then credited a 1996 paper with results for 2002 to 2017."""
    said = re.split(r"(?<=[.!?])\s+", summary)
    late = re.compile(r"\b(?:19|20)\d\d\b")
    return " ".join(s for s in said if not year or all(int(y) <= year for y in late.findall(s)))


def _held(paper: library.Paper) -> paper_search.Candidate:
    return paper_search.Candidate(
        source="library",
        source_id=paper.id,
        title=paper.title,
        authors=[a.strip() for a in paper.authors.split(";") if a.strip()],
        year=paper.year,
        abstract=_of_its_day(paper.summary, paper.year or 0),
        url=paper.source_url,
        fetched_at=paper.added,
    )


def held_papers() -> list[paper_search.Candidate]:
    """The published work in the paper library, as a search service would have described it.
    Its notes are left out: some are our own, filed under the link they are about."""
    return [
        _held(p)
        for p in library.all_papers()
        if p.source_url and p.kind != "note" and "eulerlab" not in p.authors.lower()
    ]


def _authors(names: Sequence[str]) -> str:
    return "; ".join(names) if len(names) <= 3 else f"{names[0]} and others"


def day(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def reference(paper: paper_search.Candidate) -> str:
    """One line of the reference list, every part of it from the service that found it."""
    who = _authors(paper.authors)
    when = f" ({paper.year})" if paper.year else ""
    title = re.sub(r"[\[\]]", "", paper.title).rstrip(".")
    seen = day(date.fromisoformat(paper.fetched_at[:10]))
    return f"{who}{when}. [{title}]({paper.url}). Accessed {seen}.".lstrip(" .")


def sources_for(
    searches: Iterable[str],
    search: Search | None,
    say: Callable[[str], None],
    stocks: frozenset[str] = frozenset(),
    credit: Iterable[str] = (),
) -> list[paper_search.Candidate]:
    """The papers nearest to these searches, the library's and the public services'. Those
    in `credit` come first: the work a rule was taken from."""
    due = [_held(p) for name in credit if (p := library.load(name)) and p.source_url]
    best: dict[str, tuple[float, paper_search.Candidate]] = {}
    known = held_papers()
    for asked in list(searches)[:3]:
        words = web.fit_to_leave(asked)
        if not words:
            continue
        found, failed = search(words) if search else ([], [])
        for line in failed:
            say(f"Paper search: {line[:160]}")
        terms = paper_search.topic_words(words)
        for paper in [*known, *found]:
            score = paper_search.topic_score(paper, terms)
            if score < MIN_SCORE or len(paper.abstract) < 120 or not paper.url:
                continue
            if private.about(f"{paper.title}\n{paper.abstract}"):
                continue
            if content_rules.problems(reference(paper), "article", stocks=stocks):
                continue
            score += OURS_FIRST if paper.source == "library" else 0
            score += paper_search.topic_score(replace(paper, abstract=""), terms) / 2
            key = paper_search.normalise_title(paper.title)
            if key not in best or score > best[key][0]:
                best[key] = (score, paper)
    ranked = sorted(best.values(), key=lambda b: (-b[0], b[1].year or 9999, b[1].title))
    others = [paper for _, paper in ranked if paper.title not in {d.title for d in due}]
    return [*due, *others][:SOURCES]


def material(notes: Sequence[Story], papers: Sequence[paper_search.Candidate]) -> str:
    own = "\n\n".join(f"OUR NOTE: {n.facts()}" for n in notes)
    read = "\n\n".join(
        f"SOURCE [{i}]: {p.title}. {_authors(p.authors)}, {p.year or 'no year'}.\n{p.abstract[:SOURCE_CHARS]}"
        for i, p in enumerate(papers, start=1)
    )
    return f"{own}\n\n{read}".strip()


# --- measuring what was written --------------------------------------------------------


def _plain(text: str) -> str:
    """Prose only: no headings, tables, quote blocks or marks."""
    text = re.sub(r"(?m)^(?:#{1,4} |\||>).*$", "", text)
    return re.sub(r"[*_`]", "", MARK.sub("", text))


def _sentences(text: str) -> list[str]:
    parts = content_rules.SENTENCE.split(_plain(text))
    return [p.strip(" -•") for p in parts if len(p.split()) > 2]


def _is_example(block: str) -> bool:
    return "made-up number" in block.split("\n", 1)[0].lower()


def without_examples(text: str) -> str:
    return EXAMPLE.sub(lambda m: "" if _is_example(m[0]) else m[0], text)


def refused(text: str, facts: Sequence[str], stocks: frozenset[str]) -> list[str]:
    """What may not go out. An example's invented numbers are not claims; its words are."""
    real = MARK.sub("", without_examples(text))
    out = content_rules.problems(MARK.sub("", text), "article", stocks=stocks)
    wrong = grounding.check(real, facts).unsupported
    return [*out, f"not in the source: {', '.join(wrong)}"] if wrong else out


def faults(text: str, sources: int) -> list[str]:
    """Where the text falls short of a good article, in words an editor can act on."""
    out: list[str] = []
    prose, sentences = _plain(text), _sentences(text)
    words = len(text.split())
    if not WORDS[0] <= words <= WORDS[1]:
        out.append(f"it has {words} words; it should have {WORDS[0]} to {WORDS[1]}")
    heads = re.findall(r"(?m)^## +(.+)$", text)
    if len([h for h in heads if h.strip() not in (SHORT, ENDING)]) < 4:
        out.append("it has fewer than 4 sections")
    if ENDING not in [h.strip() for h in heads]:
        out.append(f'it has no "## {ENDING}" at the end')
    if not re.search(r"(?m)^\|.*\|\s*$", text):
        out.append("it has no table")
    if not any(_is_example(m[0]) for m in EXAMPLE.finditer(text)):
        out.append("it has no worked example in a quote block")
    cited = {int(n) for m in MARK.finditer(text) for n in m[1].split(",")}
    if len(cited) < min(LEAST_SOURCES, sources):
        out.append(f"it cites {len(cited)} of the {sources} sources; use at least {LEAST_SOURCES}")
    if said := sorted({m[0].lower() for m in BOT.finditer(prose)}):
        out.append(f"it sounds like a chatbot: {', '.join(said[:8])}")
    if inside := sorted({m[0].lower() for m in LEAK.finditer(prose)}):
        out.append(f"it talks about our insides: {', '.join(inside)}")
    if prose.count("SEBI") > 1 and "registered" in prose:
        out.append("it says more than once that we are not registered with SEBI; say it once")
    if (count := sum(1 for s in sentences if DEFINES.match(s))) > 2:
        out.append(f"{count} sentences only define a word; explain it where it is used")
    seen: list[frozenset[str]] = []
    twice = ""
    for sentence in sentences:
        bag = frozenset(re.findall(r"[a-z]{3,}", sentence.lower()))
        if len(bag) > 5 and any(len(bag & s) / len(bag | s) > 0.7 for s in seen):
            twice = twice or sentence
        seen.append(bag)
    if twice:
        out.append(f'it says the same thing twice: "{twice[:90]}"')
    lengths = [len(s.split()) for s in sentences]
    if len(lengths) > 20 and statistics.pstdev(lengths) / statistics.mean(lengths) < 0.4:
        out.append("every sentence is about the same length; vary them")
    return out


# --- what code does to it --------------------------------------------------------------


def _undressed(text: str) -> str:
    """The article alone: no code fence, no reference list or note the model added after it."""
    text = re.sub(r"(?m)^```.*$", "", text).strip()
    text = re.sub(r"(?m)^\s*(?:#\w+\s*)+$", "", text)  # hashtags
    text = text.replace(" — ", ", ").replace("—", ", ")
    if (start := text.find("# ")) > 0 and not text[:start].strip().startswith("#"):
        text = text[start:]
    text = OPENING.sub("", shareable(text))
    return re.split(r"(?mi)^#{1,3} *(?:references|sources|further reading)\b.*$", text)[0].strip()


def cleaned(text: str, facts: Sequence[str], stocks: frozenset[str]) -> tuple[str, int]:
    """The text without the sentences and table rows that may not go out, and how many went."""
    gone = 0
    out: list[str] = []
    example = False
    for line in text.split("\n"):
        example = line.startswith(">") and (example or _is_example(line))

        def fits(part: str, invented: bool = example) -> bool:
            bare = MARK.sub("", part)
            return content_rules.allowed(bare, stocks) and (
                invented or grounding.check(bare, facts).ok
            )

        if re.match(r"\||#", line):
            if fits(line):
                out.append(line)
            else:
                gone += 1
            continue
        lead = re.match(r"(?:> ?)?(?:[-*] |\d+\. )?", line)
        head = lead[0] if lead else ""
        parts = [p for p in re.split(r"(?<=[.!?])\s+", line[len(head) :]) if p]
        kept = [p for p in parts if fits(p)]
        gone += len(parts) - len(kept)
        if kept or not parts:
            out.append(head + " ".join(kept))
    whole = "\n".join(out)
    # An example that lost a line no longer adds up, so all of it goes.
    before = {m[0].strip() for m in EXAMPLE.finditer(text)}
    whole = EXAMPLE.sub(
        lambda m: m[0] if not _is_example(m[0]) or m[0].strip() in before else "\n", whole
    )
    return re.sub(r"\n{3,}", "\n\n", whole).strip(), gone


def numbered(
    text: str, papers: Sequence[paper_search.Candidate]
) -> tuple[str, list[paper_search.Candidate]]:
    """Marks numbered in the order they are first read, and the papers in that order."""
    order: list[int] = []

    def renumber(found: re.Match[str]) -> str:
        out = ""
        for raw in found[1].split(","):
            n = int(raw)
            if not 1 <= n <= len(papers):
                continue
            if n not in order:
                order.append(n)
            out += f"[{order.index(n) + 1}]"
        return out

    text = re.sub(r" +([.,;])", r"\1", MARK.sub(renumber, text))
    return text, [papers[n - 1] for n in order]


def dressed(text: str, used: Sequence[paper_search.Candidate], today: date, closing: str) -> str:
    """The article as it is published: the date and reading time under the headline, then
    the reference list and the closing line."""
    minutes = max(1, round(len(text.split()) / READING_SPEED))
    title, _, rest = text.partition("\n")
    rest = rest.strip()
    stand = re.match(r"\*[^*\n]+\*[ ]*(?:\n|\Z)", rest)
    under = stand[0].strip() if stand else ""
    body = rest[stand.end() :].strip() if stand else rest
    listed = "\n".join(f"{i}. {reference(p)}" for i, p in enumerate(used, start=1))
    parts = [title, under, f"{day(today)} · {minutes} min read", body]
    parts += [f"## References\n\n{listed}" if listed else "", f"*{closing}*" if closing else ""]
    return "\n\n".join(p for p in parts if p)


def shareable(text: str) -> str:
    """The text without a sentence that reads as being about an account. The privacy lock
    refuses a whole request for one such phrase, and the strong models are behind it."""
    if not private.about(text):
        return text
    lines = []
    for line in text.split("\n"):
        parts = re.split(r"(?<=[.!?])\s+", line)
        lines.append(" ".join(p for p in parts if not private.about(p)))
    return "\n".join(lines)


# --- the whole of it -------------------------------------------------------------------


def _listed(notes: Sequence[Story]) -> str:
    return "\n".join(
        f"{i}. {n.title}: {' '.join(t for _, t in n.points)[:220]}"
        for i, n in enumerate(notes, start=1)
    )


def write(
    request: str,
    held: Sequence[Story],
    ask: Ask,
    *,
    voice: str,
    audience: str,
    closing: str,
    today: date,
    brief: str = "",
    search: Search | None = None,
    stocks: frozenset[str] = frozenset(),
    say: Callable[[str], None] = lambda _: None,
) -> Article:
    """An article that answers `request`, or `Unfit` with why there is none.

    `held` are the notes nearest to the request, best first; the model picks among them."""
    say("Reading what was asked for")
    held = [n for n in held if not private.about(n.facts())]
    wanted = untrusted("request", request)
    first = _asked(
        ask, Request, READ, f"{wanted}\n\n{untrusted('notes', _listed(held), MATERIAL_CHARS)}"
    )
    picked = [held[n - 1] for n in dict.fromkeys(first.notes) if 1 <= n <= len(held)][:NOTES]
    say(f"Looking for published research: {'; '.join(first.searches[:3])}")
    papers = sources_for(
        first.searches, search, say, stocks, credit=[p for n in picked for p in n.papers]
    )
    if not picked and not papers:
        raise Unfit("neither our notes nor the paper searches hold anything on this")
    given = material(picked, papers)
    say(f"Planning it from {len(picked)} of our notes and {len(papers)} published sources")
    house = HOUSE.format(voice=voice, audience=audience, today=day(today))
    if brief.strip():
        house += f"\n\nThe operator's brief for this week:\n{brief.strip()}"
    asks = shareable("\n".join(f"- {a}" for a in first.asks))
    base = (
        f"{wanted}\n\nIt asks for:\n{asks}\n\nThe angle: {shareable(first.angle)}\n\n"
        f"{untrusted('material', given, MATERIAL_CHARS)}"
    )
    plan = _asked(ask, Outline, f"{house}\n\n{PLAN}", base)
    sections = "\n".join(
        f"{i}. {s.heading}: {s.job} (sources {s.sources or 'none'})"
        for i, s in enumerate(plan.sections, start=1)
    )
    sections = shareable(sections)
    base += f"\n\nThe plan, titled “{plan.title}”:\n{sections}"
    if plan.missing:
        base += "\n\nThe material cannot answer this, so the article says so in a sentence:\n"
        base += "\n".join(f"- {m}" for m in plan.missing)
    half = (len(plan.sections) + 1) // 2
    say(f"Writing the first part of “{plan.title}”")
    opening = _undressed(ask(f"{house}\n\n{FIRST.format(upto=half)}", base, None))
    say("Writing the second part")
    rest = _undressed(
        ask(
            f"{house}\n\n{SECOND.format(after=half + 1, ending=ENDING)}",
            f"{base}\n\n{untrusted('first part', opening, MATERIAL_CHARS)}",
            None,
        )
    )
    short = "\n".join(f"- {t}" for t in plan.takeaways)
    text = f"# {plan.title}\n\n*{plan.standfirst}*\n\n## {SHORT}\n\n{short}\n\n{opening}\n\n{rest}"
    facts = [given, request, closing, day(today)]

    def wrong(draft: str) -> list[str]:
        return [*refused(draft, facts, stocks), *faults(draft, len(papers))]

    edits: list[tuple[int, str]] = [(len(wrong(text)), text)]
    for attempt in ("Editing the whole article", "Editing it once more"):
        left = wrong(text)
        if attempt == "Editing it once more" and not left:
            break
        say(attempt + (f": {'; '.join(left)[:240]}" if left else ""))
        listed = "Fix these first:\n" + "\n".join(f"- {f}" for f in left) if left else ""
        system = EDIT.format(
            short=SHORT, ending=ENDING, least=WORDS[0], most=WORDS[1] - 400, faults=listed
        )
        again = _undressed(
            ask(
                f"{house}\n\n{system}",
                f"{base}\n\n{untrusted('draft', text, MATERIAL_CHARS)}",
                None,
            )
        )
        # An answer cut short, or a comment on the draft, is not the article again.
        if again.startswith("# ") and len(again.split()) > LEAST_WORDS:
            text = again
            edits.append((len(wrong(text)), text))
    text = min(reversed(edits), key=lambda e: e[0])[1]  # the latest of the best
    text, gone = cleaned(text, facts, stocks)
    if not text.startswith("# "):
        raise Unfit("its headline broke a rule")
    if len(text.split()) < LEAST_WORDS:
        raise Unfit(f"only {len(text.split())} words of it may go out")
    text, used = numbered(text, papers)
    left = faults(text, len(papers))
    if gone:
        left.append(f"{gone} line(s) were taken out because a rule refused them")
    full = dressed(text, used, today, closing)
    if found := content_rules.problems(full, "article", stocks=stocks):
        raise Unfit("; ".join(found)[:300])
    title = text.partition("\n")[0].removeprefix("# ").strip()
    story = picked[0].key if picked else ""
    return Article(full, title, story, given, plan.missing, left)
