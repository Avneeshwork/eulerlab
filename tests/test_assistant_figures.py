"""One SELECT over every stored figure: right answers, and nothing it could change (ADR-266)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from eulerlab.assistant import ask_eval, chat, figures, tools

STRATEGIES = {
    # id, name, annual, fall
    "a": ("Quality momentum", 20.9, 41.7),
    "b": ("Piotroski value", 12.1, 70.3),
    "c": ("Steady carry", 15.0, 9.0),
}
MONTHS = [
    ("a", "Quality momentum", "2023-01", 10.0),
    ("a", "Quality momentum", "2023-02", -5.0),
    ("a", "Quality momentum", "2024-01", 2.0),
    ("b", "Piotroski value", "2023-01", -4.0),
    ("b", "Piotroski value", "2023-02", 6.0),
    ("b", "Piotroski value", "2024-01", 1.0),
]
NIFTY = [("Nifty 50", "2023-01", 3.0), ("Nifty 50", "2023-02", -2.0), ("Nifty 50", "2024-01", 1.0)]
BOOKS = [("1", "Steady carry", 4.2), ("2", "Quality momentum", -8.1), ("3", "Never traded", None)]


def _wide(table: str, **values: figures.Value) -> tuple[figures.Value, ...]:
    return tuple(values.get(c) for c in figures.TABLES[table].columns)


@pytest.fixture(autouse=True)
def _tables(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    rows: dict[str, figures.Rows] = {
        "strategies": [
            _wide("strategies", id=i, name=n, annual_return_pct=r, worst_fall_pct=f)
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
            "select name, compound(return_pct) from strategy_months where month like '2023-%' "
            "group by id order by 2 desc limit 1",
            ["Quality momentum", "4.50"],
        ),
        (
            "select s.name, avg(s.return_pct) from strategy_months s join index_months i "
            "using (month) where i.return_pct < 0 group by s.id order by 2 desc limit 1",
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
    said = figures.query("select id, month from strategy_months")
    assert len(said.splitlines()) == 4 and "only the first 2 rows" in said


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
    case = {"sql": "select name, annual_return_pct from strategies where id = 'a'"}
    assert ask_eval.score(case, "Quality momentum made 21% a year.") == []
    assert ask_eval.score(case, "Quality momentum made 20.9% a year.") == []
    assert ask_eval.score(case, "Quality momentum made 22% a year.")
    assert ask_eval.score(case, "Steady carry made 20.9% a year.")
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
