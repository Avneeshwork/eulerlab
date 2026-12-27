"""The rest of the data in the chat, and a model that is swapped in (ADR-288)."""

from __future__ import annotations

import gzip
import io
import json
import urllib.error
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from eulerlab.assistant import chat, figures, market_tables, model_check, more_tables, tools
from eulerlab.ingest import landing_reader
from eulerlab.llm import client, limits


@pytest.fixture
def landing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(landing_reader, "LANDING_ROOT", tmp_path)
    monkeypatch.setattr(landing_reader, "cloud_enabled", lambda: False)
    return tmp_path


def _jsonl(path: Path, *rows: dict[str, Any]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_every_new_table_gives_as_many_values_as_columns(
    landing: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eulerlab.forecast import next_session
    from eulerlab.fundamentals import annual
    from eulerlab.ingest import board_meetings, market_news
    from eulerlab.metrics_library import regwatch

    now = datetime.now(UTC).isoformat()
    news = {"title": "Oil rises", "publisher": "Mint", "symbols": ["OIL"], "event_time": now,
            "tone": {"score": 0.42, "model": "m"}}  # fmt: skip
    monkeypatch.setattr(market_news, "DERIVED", _jsonl(tmp_path / "n.jsonl", news))
    meeting = {"meeting": "2026-12-30", "company": "TCS Limited", "symbol": "", "results": True}
    other = meeting | {"company": "Accent Microcell Limited", "results": False}
    held = _jsonl(tmp_path / "b.jsonl", meeting, meeting, other)
    monkeypatch.setattr(board_meetings, "OUT", held)
    names = tmp_path / "names.json"
    names.write_text(json.dumps({"TCS": "TCS Ltd."}), encoding="utf-8")
    monkeypatch.setattr(board_meetings, "NAMES", names)
    notice = {"key": "k", "feed": "sebi", "title": "A circular", "published": "2026-12-24"}
    monkeypatch.setattr(regwatch, "ITEMS", _jsonl(tmp_path / "r.jsonl", notice))
    year = {"symbol": "TCS", "fy_end": "2026-03-31", "values": {"sales": 9.0, "roce": 50.0}}
    monkeypatch.setattr(annual, "OUT", _jsonl(tmp_path / "a.jsonl", year))
    guess = {"target": "2026-12-28", "p_up": 0.514, "base_up": 0.53, "last_close": 25280.4}
    monkeypatch.setattr(next_session, "LOG", _jsonl(tmp_path / "f.jsonl", guess))
    told = {"symbol": "TCS", "desc": "Updates", "an_dt": "24-Dec-2026 17:40:12"}
    (landing / "nse_announcements").mkdir()
    (landing / "nse_announcements" / "2026-12-24_2026-12-24.json").write_text(json.dumps([told]))

    built = {n: more_tables.TABLES[n][2]() for n in
             ("news", "announcements", "board_meetings", "results_dates", "notices", "results_by_year", "index_forecast")}  # fmt: skip
    for name, rows in built.items():
        assert {len(r) for r in rows} == {len(more_tables.TABLES[name][0])}, name
    assert built["news"][0][2] == "Oil rises" and built["news"][0][5] == 0.42
    assert built["announcements"][0][0] == "2026-12-24 17:40"
    assert built["results_dates"] == [("2026-12-30", "TCS", "TCS Limited")]
    assert built["results_by_year"][0][1] == "2026"
    assert built["index_forecast"][0][3] == 51.4


def test_the_option_chain_is_the_last_snapshot_of_each_expiry(landing: Path) -> None:
    def snap(day: str, clock: str, expiry: str, last: float) -> None:
        keys = ("bid", "ask", "implied_volatility", "open_interest", "change_in_open_interest",
                "volume", "underlying_price")  # fmt: skip
        row = {"underlying": "NIFTY", "event_time": f"{day}T{clock.replace('-', ':')}+00:00",
               "expiry": expiry, "strike": 25300, "right": "CE", "last_price": last}  # fmt: skip
        path = landing / "option_chain" / "NIFTY" / day / f"{day}T{clock}Z_{expiry}.jsonl.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(row | dict.fromkeys(keys, 1)).encode()))

    snap("2026-12-23", "09-30-00", "24-Dec-2026", 1.0)
    snap("2026-12-24", "09-30-00", "31-Dec-2026", 2.0)
    snap("2026-12-24", "09-45-00", "31-Dec-2026", 3.0)
    rows = more_tables.option_chain()
    assert [(r[1], r[2], r[5]) for r in rows] == [("2026-12-24 15:15", "2026-12-31", 3.0)]
    assert len(rows[0]) == len(more_tables.TABLES["option_chain"][0])


def test_index_and_commodity_minutes(landing: Path) -> None:
    def bars(tree: str, name: str) -> None:
        folder = landing / tree / name
        folder.mkdir(parents=True)
        held = [f"2026-12-{d}T09:{m}:00+05:30" for d in (23, 24) for m in (15, 16)]
        price = {k: [1.0, 2.0, 3.0, 4.0] for k in ("open", "high", "low", "close")}
        table = pa.table({"ts": held, **price, "volume": [0, 0, 0, 0]})
        pq.write_table(table, folder / "2026-12-01_2026-12-31.parquet")

    bars("kite_index_minute", "NIFTYBANK")
    bars("mcx_indices", "MCXGOLDEX")
    assert "09:15,3,4,3,4" in market_tables.minutes("BANK NIFTY", date(2026, 12, 24))
    assert more_tables.mcx_days() == [
        ("MCX iCOMDEX Gold", "2026-12-23", 2.0, None),
        ("MCX iCOMDEX Gold", "2026-12-24", 4.0, 100.0),
    ]


def test_a_world_price_has_the_day_it_moved() -> None:
    """The S&P 500 was said to have moved "on Saturday": the sweep ran then."""
    swept = datetime(2026, 12, 26, 14, 44, tzinfo=UTC)
    assert more_tables.world_day("S&P 500", swept) == "2026-12-24"
    assert more_tables.world_day("NIKKEI 225", swept) == "2026-12-25"
    before_open = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
    assert more_tables.world_day("S&P 500", before_open) == "2026-12-28"
    assert more_tables.world_day("S&P 500", before_open + timedelta(hours=8)) == "2026-12-29"


def test_years_of_prices_come_by_month(monkeypatch: pytest.MonkeyPatch) -> None:
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(200)]
    rows = [{"d": str(d), "o": 1, "h": 1, "l": 1, "c": float(i + 1), "v": 1} for i, d in enumerate(days)]  # fmt: skip
    monkeypatch.setattr(tools, "_panel_rows", lambda *_: rows)
    said = tools.call("prices", '{"symbol": "TCS", "days": 200}')
    assert (
        "2025-01-31,31.0" in said
        and "2025-01-30" not in said
        and "200 sessions" in said
        and "%" not in said
    )


def test_a_model_with_room_is_told_every_table() -> None:
    offered = tools.schemas(chat.PANEL_TOOLS)
    small = tools.sized(offered, 8_000)[0]["function"]["description"]
    large = tools.sized(offered, None)[0]["function"]["description"]
    assert "board_meetings" in small and "for_results" not in small
    assert "for_results" in large
    # A small model that guesses a column is given the right ones.
    assert "for_results" in figures.query("SELECT result_day FROM board_meetings")


def test_a_swapped_in_model_that_refuses_a_setting_still_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[dict[str, Any]] = []

    class Reply(io.BytesIO):
        headers = None

    def urlopen(request: Any, timeout: float) -> Reply:
        sent.append(json.loads(request.data))
        if len(sent) == 1:
            detail = b"Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead."
            raise urllib.error.HTTPError("u", 400, "no", None, io.BytesIO(detail))  # type: ignore[arg-type]
        return Reply(b'{"choices": [{"message": {"content": "hello"}}]}')

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    chosen = client.Provider(name="new", base_url="http://127.0.0.1:9/v1", model="new-model")
    assert chat.complete("s", "hi", chosen=chosen).text == "hello"
    assert "max_tokens" not in sent[1] and sent[1]["max_completion_tokens"] == chosen.max_tokens
    assert chat._accepted({"temperature": 0.1}, "`temperature` is not supported") == {}
    assert chat._accepted({"temperature": 0.1}, "bad request") is None


GOOGLE = "https://generativelanguage.googleapis.com/v1beta/openai"


def test_a_model_that_failed_is_passed_over_after_a_restart() -> None:
    one = client.Provider(name="a", base_url=GOOGLE, model="m-1")
    assert not limits.resting(one)
    chat.rest_if_down(one, chat.TooLarge("this request is too long"))
    assert not limits.resting(one)
    chat.rest_if_down(one, chat.ModelUnavailable("HTTP 503"))
    # Kept in a file, so another program knows it too.
    assert limits.resting(one) and not limits.resting(one.model_copy(update={"model": "m-2"}))


def test_a_new_model_is_tried_once_and_passed_over_when_it_gets_everything_wrong(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(model_check, "data_path", tmp_path.joinpath)
    monkeypatch.setattr(figures, "query", lambda _: "price\n1500.4")
    one = client.Provider(name="a", base_url=GOOGLE, model="m-1", free=True)
    config = client.LLMConfig(default="a", chat_first=["a"], providers=[one])
    monkeypatch.setattr(client, "load_config", lambda *_: config)
    monkeypatch.setattr(chat, "provider", lambda *_, **__: one)
    said = ["It closed at 1,500.", "भाव पंद्रह सौ, यानी 1,500 रुपये है।"]

    def ask(turns: list[dict[str, str]], **_: Any) -> chat.Answer:
        return chat.Answer(said[turns[0]["content"].startswith("रि")], "a", "m-1", "h")

    assert model_check.check(one, ask)["passed"] == 2
    said[:] = ["I cannot look that up.", "It is 1,500 rupees, I would say."]
    monkeypatch.setattr(model_check, "check", lambda c, k=model_check.check: k(c, ask))
    assert [r["passed"] for r in model_check.due()] == [0]
    assert model_check.failed(one) and chat.first_choices() == []
    assert model_check.due() == []  # once a model id


def test_a_slow_table_does_not_hang_a_question(monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    go = threading.Event()

    def build() -> figures.Rows:
        go.wait(5)
        return [("BTCUSD", "2026-12-27", 49_000.0, 0.1)]

    table = figures.Table(("symbol", "day", "close", "change_pct"), "", build)
    monkeypatch.setitem(figures.TABLES, "crypto_days", table)
    monkeypatch.setattr(figures, "_BUILT", {})
    monkeypatch.setattr(figures, "_BUILDING", {})
    monkeypatch.setattr(figures, "PATIENCE", 0.05)
    assert "still being read" in figures.query("SELECT close FROM crypto_days")
    go.set()
    monkeypatch.setattr(figures, "PATIENCE", 5.0)
    assert "49000" in figures.query("SELECT close FROM crypto_days")


def test_a_fair_value_comes_with_how_rough_it_is(monkeypatch: pytest.MonkeyPatch) -> None:
    row: tuple[str | float | None, ...] = (
        "TCS",
        "2026-10-27",
        2496.9,
        1083.1,
        1053.0,
        6070.0,
        -56.6,
        "low",
    )
    table = figures.TABLES["fair_values"]
    row += (None,) * (len(table.columns) - len(row))
    monkeypatch.setitem(
        figures.TABLES, "fair_values", figures.Table(table.columns, "", lambda: [row])
    )
    monkeypatch.setattr(figures, "_BUILT", {})
    said = figures.query("SELECT fair_value FROM fair_values WHERE symbol = 'TCS'")
    assert "Rs 2,496.90 on 2026-10-27, above our estimate of Rs 1,083" in said
    assert "could be 1,053 to 6,070; confidence low" in said
    assert "did not predict which shares rose" in said
