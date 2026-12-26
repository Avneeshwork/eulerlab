"""The stock research agent: tonight's ranked stock ideas with evidence, and how past lists did (ADR-222).

The ranking is code (`research/stock_research.py`): technical, flow,
fundamental and derivatives signals, one walk-forward forecast per book,
listed only where it beats the round trip's cost. The model, when it has
budget, writes two sentences per top idea from that idea's evidence only.
Each note is checked by `agents/grounding.py`: a note with a number the
evidence does not hold is dropped, not shown. The notes never change a rank.

Every night's list is logged and scored once its holding period has passed,
so the agent reports its own forward record before anything else.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from eulerlab.agents import grounding
from eulerlab.agents.runtime import BudgetSpent, Context, Item, WorkerResult, untrusted

THESIS = (
    "You write a two-sentence note on one Indian stock idea for a trader. Use only the "
    "evidence given: name the two or three signal families that drive the forecast and "
    "any risk the evidence shows (results due, weak fundamentals, one-sided news). Quote "
    "numbers exactly as given. No advice, no price targets, no numbers that are not in the "
    "evidence. Reply with the note only."
)
NOTES_PER_BOOK = 3


def _evidence(idea: Mapping[str, Any], book: Mapping[str, Any]) -> str:
    keep = {
        "symbol": idea["symbol"],
        "side": idea["side"],
        "book": book["kind"],
        "hold_sessions": book["hold_sessions"],
        "forecast_bps": idea["forecast_bps"],
        "edge_over_cost_bps": idea["edge_over_cost_bps"],
        "families_bps": idea["families_bps"],
        "fundamentals": idea.get("fundamentals"),
        "sector": idea.get("sector"),
        "results_due": idea.get("results_due"),
        "news": idea.get("news"),
    }
    return json.dumps(keep, sort_keys=True, default=str)


def notes(ctx: Context, found: dict[str, Any]) -> int:
    """A grounded note on each book's first ideas; returns how many were kept."""
    kept = 0
    for book in found.get("books", {}).values():
        for idea in book["ideas"][: int(ctx.options.get("notes_per_book", NOTES_PER_BOOK))]:
            if not ctx.can_ask():
                return kept
            evidence = _evidence(idea, book)
            # The names of its figures, so the pages found are about those.
            pages = ctx.reading(re.sub(r"[\W\d_]+", " ", evidence))
            try:
                answer = ctx.ask(THESIS, untrusted("stock_idea", evidence) + pages).strip()
            except BudgetSpent:
                return kept
            except Exception as exc:  # a model error loses a note, never the list
                ctx.step(f"No note for {idea['symbol']}: {type(exc).__name__}")
                continue
            check = grounding.check(answer, [evidence, pages])
            if check.ok and answer:
                idea["note"] = {"text": answer, "model": ctx.model, "grounded": True}
                kept += 1
            else:
                ctx.step(f"Dropped the note on {idea['symbol']}: {', '.join(check.unsupported)}")
    return kept


def _lines(book: Mapping[str, Any]) -> str:
    rows = [
        f"{i['side']} {i['symbol']}: {i['forecast_bps']:+.1f} bps "
        f"(cost {book['cost_band_bps']:.1f}); "
        + ", ".join(
            f"{k} {v:+.1f}"
            for k, v in sorted(i["families_bps"].items(), key=lambda kv: -abs(kv[1]))[:3]
        )
        for i in book["ideas"][:10]
    ]
    bt = (book.get("model") or {}).get("backtest") or {}
    rows.append(
        f"Backtest 2005-2023 (screen, not gated): net Sharpe {bt.get('net_sharpe')}, "
        f"{bt.get('years_positive')} years positive, Sharpe at 2x costs "
        f"{bt.get('sharpe_at_2x_costs')}."
    )
    return "\n".join(rows)


def run(ctx: Context) -> WorkerResult:
    from eulerlab.research import stock_research

    ctx.step("Fitting any book whose signals changed, then ranking tonight's stocks")
    found = stock_research.build(refit=bool(ctx.args.get("refit")))
    if ctx.agent.spec.uses_model:
        kept = notes(ctx, found)
        ctx.step(f"Kept {kept} grounded note(s)")
        (stock_research.OUT_DIR / stock_research.IDEAS).write_text(
            json.dumps(found, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
        )
    items: list[Item] = []
    forward = (found.get("forward") or {}).get("summary") or {}
    for kind, book in found["books"].items():
        record = forward.get(kind)
        so_far = (
            f" Forward so far: {record['ideas']} ideas, {record['mean_net_bps']:+.1f} bps net "
            f"each, hit rate {record['hit_rate']:.0%}."
            if record
            else " No forward record yet."
        )
        items.append(
            Item(
                kind="finding",
                title=f"{len(book['ideas'])} {kind} ideas for the session after {found['as_of']}",
                body=_lines(book) + so_far,
                ref=str(stock_research.OUT_DIR / stock_research.IDEAS),
                data={"kind": kind, "symbols": [i["symbol"] for i in book["ideas"]]},
            )
        )
    total = sum(len(b["ideas"]) for b in found["books"].values())
    return WorkerResult(
        f"{total} ranked ideas across {len(found['books'])} books for the session after {found['as_of']}",
        items,
        data={"as_of": found["as_of"], "forward": forward},
    )
