"""The brief's stock ideas, drawn from the screener page (research 182)."""

from __future__ import annotations

from eulerlab.agents import brief_content


def test_no_screener_says_why() -> None:
    got = brief_content.ideas({})
    assert got == {"available": False, "why": "the screener has not been built (`make screener`)"}


def test_ideas_show_sectors_both_models_and_movers_with_their_evidence() -> None:
    test = {
        "label": "2016 to 2020",
        "sharpe": 1.0,
        "annualised": 0.15,
        "max_drawdown": -0.3,
        "years": [{}] * 5,
        "years_up": 4,
    }
    trend = [{"label": "Trend", "value": "+80% a year pace"}]
    screen = {
        "as_of": "2026-11-06",
        "models": [
            {
                "kind": "long",
                "title": "Long",
                "gate": "Passed (H-1).",
                "evidence": [{"error": "not here"}, test],
                "ideas": [{"symbol": "AAA", "rating": 97, "reasons": trend}],
            },
            {
                "kind": "swing",
                "title": "Swing",
                "gate": "Passed (H-2).",
                "evidence": [],
                "ideas": [{"symbol": "BBB", "rating": 12, "day": 0, "days": 20, "reasons": []}],
            },
            {"kind": "swing", "title": "Broken", "gate": "", "error": "KeyError", "ideas": []},
            {"kind": "long", "title": "Empty", "gate": "", "ideas": []},
        ],
        "stocks": {"AAA": {"sector": "Banks", "top_sector": True, "pe": 12.0}},
        "topdown": {
            "sectors": [{"sector": "Banks", "return_6m": 0.2, "top": True}],
            "industries": [{"industry": "Private Banks", "return_6m": 0.25, "strong": True}],
        },
        "movers": {
            "results_due": [{"symbol": "AAA", "meeting": "2026-11-10", "typical_move": 0.04}],
            "fresh_reactions": [],
            "breakouts": [{"symbol": "CCC"}],
            "evidence": {"breakouts": "B evidence"},
        },
    }
    got = brief_content.ideas(screen)
    text = "\n".join(x for s in got["sections"] for x in s["lines"])
    assert "Banks +20%" in text and "Private Banks +25%" in text
    assert "Long: tested 2016 to 2020: +15% a year, 4 of 5 years up, worst fall -30%." in text
    assert "1. AAA (Banks (top sector), P/E 12): rated 97, trend +80% a year pace" in text
    assert "Swing: no stored test on this machine." in text
    assert "1. BBB: rated 12, new, buys at the next open" in text
    assert "Broken did not run today: KeyError" in text
    assert "holds nothing today (cash)" in text
    assert "AAA 11-10 (±4.0%)" in text
    # The 52-week breakout model left the page, so the brief does not list it either.
    assert "CCC" not in text and "B evidence" not in text
    assert "not advice" in got["caveat"] and "Passed (H-1). Swing: Passed (H-2)." in got["caveat"]
