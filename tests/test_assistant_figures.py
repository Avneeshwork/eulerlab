"""One SELECT over every stored figure: right answers, and nothing it could change (ADR-267)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from eulerlab import paths
from eulerlab.assistant import ask_eval, chat, everyday, figures, hindi, library, tools

STRATEGIES = {
    # id, name, annual, fall
    "a": ("Quality momentum", 20.9, 41.7),
    "b": ("Piotroski value", 12.1, 70.3),
    "c": ("Steady carry", 15.0, 9.0),
}
MONTHS = [
    ("a", "Quality momentum", "2023-01", 2023, 10.0),
    ("a", "Quality momentum", "2023-02", 2023, -5.0),
    ("a", "Quality momentum", "2024-01", 2024, 2.0),
    ("b", "Piotroski value", "2023-01", 2023, -4.0),
    ("b", "Piotroski value", "2023-02", 2023, 6.0),
    ("b", "Piotroski value", "2024-01", 2024, 1.0),
]
NIFTY = [
    ("Nifty 50", "2023-01", 2023, 3.0),
    ("Nifty 50", "2023-02", 2023, -2.0),
    ("Nifty 50", "2024-01", 2024, 1.0),
]
BOOKS = [("1", "Steady carry", 4.2), ("2", "Quality momentum", -8.1), ("3", "Never traded", None)]


def _wide(table: str, **values: figures.Value) -> tuple[figures.Value, ...]:
    return tuple(values.get(c) for c in figures.TABLES[table].columns)


@pytest.fixture(autouse=True)
def _tables(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    rows: dict[str, figures.Rows] = {
        "strategies": [
            _wide("strategies", strategy_id=i, name=n, annual_return_pct=r, worst_fall_pct=f)
            for i, (n, r, f) in STRATEGIES.items()
        ],
        "strategy_months": list(MONTHS),
        "index_months": list(NIFTY),
        "books": [_wide("books", book=b, name=n, return_pct=r) for b, n, r in BOOKS],
    }
    built = {
        name: figures.Table(t.columns, t.about, lambda n=name: rows.get(n, []))  # type: ignore[misc]
        for name, t in figures.TABLES.items()
    }
    monkeypatch.setattr(figures, "TABLES", built)
    monkeypatch.setattr(figures, "_BUILT", {})
    yield


def _first(sql: str) -> list[str]:
    return figures.query(sql).splitlines()[1].split(" | ")


@pytest.mark.parametrize(
    ("sql", "row"),
    [
        # A filter, a year, two strategies, a kind of market: nobody wrote a route for any.
        ("select name from strategies where worst_fall_pct < 30", ["Steady carry"]),
        (
            "select name, compound(return_pct) from strategy_months where year = 2023 "
            "group by strategy_id order by 2 desc limit 1",
            ["Quality momentum", "4.50"],
        ),
        (
            "select s.name, avg(s.return_pct) from strategy_months s join index_months i "
            "using (month) where i.return_pct < 0 group by s.strategy_id order by 2 desc limit 1",
            ["Piotroski value", "6.00"],
        ),
        ("select name from strategies where alike(name, 'qualty momentem') > 0.6", ["Quality momentum"]),
        ("select median(annual_return_pct) from strategies", ["15.00"]),
        ("select round(corr(a.return_pct, a.return_pct), 2) from strategy_months a", ["1.00"]),
        ("SELECT count(*) FROM strategies;", ["3"]),
    ],
)  # fmt: skip
def test_the_database_works_the_answer_out(sql: str, row: list[str]) -> None:
    assert _first(sql) == row


def test_the_worst_book_is_not_one_that_never_traded() -> None:
    assert _first("select name from books order by return_pct limit 1") == ["Quality momentum"]
    assert _first("select name from books order by return_pct desc limit 1") == ["Steady carry"]


def test_missing_values_go_last_in_every_order_by() -> None:
    said = figures.nulls_last(
        "select rank() over (order by b desc), 'order by, x' from t "
        "where x in (select y from u order by max(z, 1) limit 1) order by c, d desc limit 3"
    )
    assert "over (order by b desc NULLS LAST), 'order by, x'" in said
    assert "order by max(z, 1) NULLS LAST limit 1)" in said
    assert said.endswith("order by c NULLS LAST, d desc NULLS LAST limit 3")
    asked = "select a from t order by a nulls first"
    assert figures.nulls_last(asked).split() == asked.split()


@pytest.mark.parametrize(
    "sql",
    [
        "drop table strategies",
        "select 1 from strategies; delete from strategies",
        "with x as (select 1) delete from strategies",
        "attach database '/tmp/x.db' as strategies",
        "select load_extension('strategies')",
        "pragma table_info(strategies)",
    ],
)
def test_it_can_only_read(sql: str) -> None:
    said = figures.query(sql)
    assert said.startswith(("Send one SQLite SELECT", "That SELECT failed", "Name a table"))
    assert _first("select count(*) from strategies") == ["3"]


def test_a_query_that_never_ends_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(figures, "MAX_SECONDS", 0.2)
    said = figures.query(
        "with recursive n(i) as (select 1 union all select i + 1 from n) "
        "select max(i) from n, strategies"
    )
    assert "That SELECT failed: interrupted" in said


def test_a_wrong_column_is_told_the_right_ones() -> None:
    said = figures.query("select cagr from strategies")
    assert "no such column: cagr" in said and "annual_return_pct" in said


def test_no_match_says_what_the_column_holds() -> None:
    said = figures.query("select * from index_months where name = 'NIFTY50'")
    assert said.startswith("No row matched.") and "index_months.name holds: Nifty 50" in said


def test_an_unreadable_table_is_said_and_not_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> figures.Rows:
        raise FileNotFoundError("books")

    monkeypatch.setitem(
        figures.TABLES, "books", figures.Table(("book", "name"), "books", broken)
    )  # fmt: skip
    said = figures.query(
        "select count(*) from strategies where name not in (select name from books)"
    )
    assert said.splitlines()[1] == "3" and "books could not be read (FileNotFoundError)" in said


def test_long_answers_are_cut_and_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(figures, "MAX_ROWS", 2)
    said = figures.query("select strategy_id, month from strategy_months")
    assert said.startswith("6 rows in all. The first 2:\n") and len(said.splitlines()) == 4
    monkeypatch.setattr(figures, "MAX_CHARS", 30)
    assert figures.query("select * from strategy_months").startswith("6 rows in all. The first 0:")
    assert figures.MAX_CHARS < tools.MAX_CHARS


def test_a_month_is_measured_from_the_month_before() -> None:
    days = [("2023-01-02", 100.0), ("2023-01-31", 110.0), ("2023-02-28", 99.0)]
    assert figures._by_month(days) == [("2023-01", 10.0), ("2023-02", -10.0)]


def test_every_figure_tool_the_panel_offers_exists_and_fits() -> None:
    assert set(chat.PANEL_TOOLS) <= set(tools.TOOLS)
    asked = {
        "messages": [{"role": "system", "content": chat.SYSTEM}],
        "tools": tools.schemas(chat.PANEL_TOOLS),
    }
    # Groq takes 8,000 tokens a minute, and a question needs two requests or more.
    assert chat.estimate_tokens(asked) < 3300


def test_the_scorer_accepts_the_same_figure_and_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    case = {"sql": "select name, annual_return_pct from strategies where strategy_id = 'a'"}
    assert ask_eval.score(case, "Quality momentum made 21% a year.") == []
    assert ask_eval.score(case, "Quality momentum made 20.9% a year.") == []
    assert ask_eval.score(case, "Quality momentum made 22% a year.")
    assert ask_eval.score(case, "Steady carry made 20.9% a year.")
    loss = {"sql": "select return_pct from books where book = '2'"}
    assert (
        ask_eval.score(loss, "It lost 8.1%.") == ask_eval.score(loss, "It is at \u20138.1%.") == []
    )
    assert ask_eval.score(loss, "It made 8.1%."), "the sign is part of the figure"
    both = {"sql": "select name from strategies where strategy_id in ('a', 'b')", "whole": True}
    assert ask_eval.score(both, "Quality momentum")
    assert ask_eval.score(both, "Quality momentum and Piotroski value") == []
    wrong = {"not_sql": "select name from strategies where strategy_id = 'c'"}
    assert ask_eval.score(wrong, "Quality momentum, Steady carry") == ["has Steady carry"]
    assert ask_eval._holds("We bought on 24 December 2026.", "2026-12-24")
    assert not ask_eval._holds("We bought on 23 December 2026.", "2026-12-24")
    assert ask_eval.score({"expect": ["fall"], "never": ["sure"]}, "It will surely rise") != []


def test_a_desk_is_asked_in_a_folder_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    def said(turns: list[dict[str, str]], **more: object) -> chat.Answer:
        assert "`figures`" in str(more["system"])
        return chat.Answer(text="3", provider="groq", model="m", host="h", used=[], evidence=["3"])

    monkeypatch.setattr(chat, "selected_provider", lambda *_, **__: None)
    monkeypatch.setattr(chat, "ask_any", said)
    case = {"id": "x", "desk": "research", "ask": "number of tested ideas", "expect": ["3"]}
    (row,) = ask_eval.run([case], desks=True)
    assert row["wrong"] == [] and row["by"] == "the desk's model"


def test_a_falling_market_is_the_librarys_own_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Research 300 fixed what a falling month is, so a query must not answer differently."""

    def row(name: str, **more: Any) -> library.Row:
        given: dict[str, Any] = {"sharpe": 1.0, "beats": False, "annual": 0.1, "fall": 0.2, "wins": 0.5} | {
            "trades": 9, "start": date(2016, 1, 1), "end": date(2026, 1, 1), "nifty": 1.0,
            "repriced": False, "costed": True, "run": "r1",
        }  # fmt: skip
        return library.Row(id=name, title=name, **(given | more))

    def fell(name: str, **more: Any) -> dict[str, Any]:
        given = {"configuration": "r1", "market": "Nifty", "falling": 0.0115, "rest": None}
        given |= {"months": 29, "active": 16, "won": 9, "worst": -0.0137, "market_falling": -0.03}
        return {"id": name, **given, **more}

    held = [fell("kept"), fell("older", configuration="r0"), fell("few", active=4), fell("gross")]
    (tmp_path / "derived").mkdir()
    (tmp_path / "derived" / "falling_market.json").write_text(json.dumps({"strategies": held}))
    monkeypatch.setattr(paths, "data_path", tmp_path.joinpath)
    listed = [row("kept"), row("older"), row("few"), row("gross", costed=False), row("none")]
    monkeypatch.setattr(library, "rows", lambda: (1.5, listed))
    kept = ("kept", "kept", "Nifty", 1.15, None, 29, 9, -1.37, -3.0)
    assert figures._falling_market() == [kept]
    assert len(kept) == len(figures.TABLES["falling_market"].columns)


def test_an_average_over_nothing_says_what_the_column_holds() -> None:
    said = figures.query("select compound(return_pct) from index_months where name = 'Bank Nifty'")
    assert said.startswith("No row matched.") and "index_months.name holds: Nifty 50" in said


BLENDS = [
    ("d", "Blend: quality momentum 70%, trees 30%", "2023-01", 2023, -1.0),
    ("e", "Volatility-adjusted momentum, top 10", "2023-01", 2023, 5.0),
    ("f", "risk adjusted momentum", "2023-01", 2023, 1.0),
]


@pytest.mark.parametrize(
    ("words", "months", "note"),
    [
        ("quality momentum", 3, ""),
        ("qualty momentem", 3, ""),
        ("volatility adjusted momentum", 1, ""),
        ("momentum", 6, "'momentum' matched 4: 'Blend: quality momentum 70%, trees 30%';"),
        ("carry", 0, ""),
    ],
)
def test_a_name_means_the_closest_and_the_one_named_just_so(
    monkeypatch: pytest.MonkeyPatch, words: str, months: int, note: str
) -> None:
    rows = [*MONTHS, *BLENDS]
    monkeypatch.setitem(figures._BUILT, ("strategy_months", False), (time.monotonic(), rows))
    ways = [f"alike(m.name, '{words}') > 0.6"]
    ways += [f"m.name like '%{words}%'"] if words == "quality momentum" else []
    for way in ways:
        said = figures.query(f"select count(*) from strategy_months m where {way}")
        assert said.splitlines()[1] == str(months)
        assert note in said if note else "matched" not in said


def test_a_month_given_as_its_number_is_that_month() -> None:
    by_number = figures.query(
        "select return_pct from index_months where name = 'Nifty 50' and month = 1"
    )
    by_name = figures.query(
        "select return_pct from index_months where name = 'Nifty 50' and month like '%-01'"
    )
    assert by_number == by_name and not by_number.startswith("No row")


def test_a_name_with_a_quote_in_it_is_still_a_name() -> None:
    assert figures.query("select count(*) from books where alike(name, 'clenow''s stocks') > 0.6")


def test_the_whole_test_is_not_taken_for_one_year() -> None:
    said = figures.query(
        "select name from strategies where tested_from <= '2024-12-31' and tested_to >= '2024-01-01'"
    )
    assert "about the whole test" in said and "WHERE year = 2024" in said
    assert "whole test" not in figures.query("select name, tested_from from strategies")


def _year(monkeypatch: pytest.MonkeyPatch) -> None:
    def rows(i: str, name: str, pct: float, months: int = 12) -> figures.Rows:
        return [(i, name, f"2024-{m:02d}", 2024, pct) for m in range(1, months + 1)]

    held = {
        "strategy_months": [
            *rows("a", "Quality momentum", 2.0),
            *rows("b", "Piotroski value", 1.0),
            *rows("c", "Ten good months", 9.0, 10),
        ],
        "index_months": [("Nifty 50", m, y, 0.5) for _i, _n, m, y, _p in rows("x", "x", 0.0)],
    }
    for name, those in held.items():
        monkeypatch.setitem(figures._BUILT, (name, False), (time.monotonic(), those))
    monkeypatch.setattr(library, "rows", lambda: (1.5, []))


@pytest.mark.parametrize(
    ("question", "first"),
    [
        (
            "which strategy made the most in 2024",
            "Best strategy of 2024: Quality momentum, +26.82%",
        ),
        ("worst strategy in 2024", "Worst strategy of 2024: Piotroski value, +12.68%"),
        ("2024 me sabse acchi strategy kaunsi thi", "2024 ki sabse achhi strategy: Quality"),
        ("2024 में सबसे अच्छी स्ट्रैटेजी कौन सी थी?", "2024 की सबसे अच्छी स्ट्रैटेजी: Quality"),
    ],
)
def test_one_year_is_ranked_by_that_year(
    monkeypatch: pytest.MonkeyPatch, question: str, first: str
) -> None:
    _year(monkeypatch)
    said = everyday.direct(question, hindi.language(question))
    assert said.startswith(first)
    assert "Ten good months" not in said and "+6.17%" in said


@pytest.mark.parametrize(
    "question",
    ["best strategy in 2024 when nifty fell", "safest strategy in 2024", "best strategy in 2031"],
)
def test_what_one_year_cannot_answer_goes_to_the_model(
    monkeypatch: pytest.MonkeyPatch, question: str
) -> None:
    _year(monkeypatch)
    assert everyday.direct(question) == ""
