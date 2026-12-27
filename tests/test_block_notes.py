"""G-1618: "MCP ile incele". Bağlı yapay zekâ blokları okur, notu yalnız kaynak bağlantısıyla yazar, ayrılmış dönemin sayılarını görmez."""

import json
import re

import pandas as pd
import pytest

from test_ai_link import Assistant, rows_of
from test_five_years import SHOCK, closes, make_client, quiet_sources  # noqa: F401 (fikstürler)
from test_influence import DAYS
from test_questions import UNTIL
from test_questions import make_client as make_question_client
from vela.ai_link import guide
from vela.causal import questions, weekly
from vela.ui import block_notes

DAY = str(SHOCK.date())
SOURCE = {"title": "Prologis cuts outlook", "url": "https://www.example.com/prologis"}
TEXT = "Şirket beklentisini düşürdü."


def linked(client):
    """Bağlantıyı açıp aynı bilgisayardan soran yardımcı."""
    client.base_url = "http://127.0.0.1:8000"
    client.__enter__()
    assistant = Assistant(client)
    client.post("/api/yapay-zeka-baglantisi", headers={"Origin": "http://127.0.0.1:8000"}, json={"acik": True})
    assistant.turn_on()
    return assistant


@pytest.fixture
def assistant(tmp_path, monkeypatch, closes):  # noqa: F811
    found = linked(make_client(tmp_path, monkeypatch, closes))
    yield found
    found.client.__exit__(None, None, None)


def shocked(rows):
    return next(row for row in rows if row["start"] <= DAY <= row["end"])


# --- Kayıt ---

def test_note_without_a_source_link_is_refused(assistant):
    for sources in ([], [{"title": "Haber", "url": ""}], [{"title": "Haber", "url": "javascript:alert(1)"}], [{"title": "Haber", "url": "https://localhost/a"}],
                    [{"title": "Haber", "url": "haberi okudum"}], [SOURCE, {"title": "Haber", "url": "ftp://example.com/a"}],
                    *([{"title": "Haber", "url": url}] for url in ("https://a.com:99999/x", "https://1.2.3.999/", "https://a<b.com/", "https://.com/"))):
        assert assistant.refused("save_block_note", symbol="PLD", day=DAY, text=TEXT, sources=sources)
    assert assistant.client.get("/api/causality/PLD/notes").json() == []


def test_note_with_a_source_is_kept_and_comes_with_the_blocks(assistant):
    saved = assistant.use("save_block_note", symbol="PLD", day=DAY, text=TEXT, other_cause="ABD faizi", sources=[SOURCE])
    assert saved["block"][0] <= DAY <= saved["block"][1]
    (note,) = assistant.client.get("/api/causality/PLD/notes").json()
    assert note["text"] == TEXT and note["other"] == "ABD faizi" and note["sources"] == [SOURCE]
    assert assistant.client.get("/api/causality/PLD").json()["notes"] == [note]
    assert shocked(rows_of(assistant.use("stock_blocks", symbol="PLD")["blocks"]))["note"] is True


def test_second_note_of_a_block_replaces_the_first(assistant):
    for text in ("Bir", "İki"):
        assistant.use("save_block_note", symbol="PLD", day=DAY, text=text, sources=[SOURCE])
    assert [note["text"] for note in block_notes.notes("PLD", sector=False)] == ["İki"]


def test_notes_of_the_stock_and_its_sector_are_separate(assistant):
    assistant.use("save_block_note", symbol="PLD", day=DAY, text=TEXT, sources=[SOURCE])
    assert assistant.client.get("/api/causality/PLD/notes?sector=true").json() == []
    assert assistant.client.get("/api/causality/AMT/notes").json() == []


def test_note_needs_a_block_on_that_day(assistant):
    rows = rows_of(assistant.use("stock_blocks", symbol="PLD")["blocks"])
    quiet = next(str(day.date()) for day in DAYS[-400:] if not any(row["start"] <= str(day.date()) <= row["end"] for row in rows))
    assert "block" in assistant.refused("save_block_note", symbol="PLD", day=quiet, text=TEXT, sources=[SOURCE])
    assert assistant.refused("save_block_note", symbol="BTC-USD", day=DAY, text=TEXT, sources=[SOURCE])


# --- Ayrılmış dönem ---

def test_moves_of_the_reserved_period_are_not_shown(assistant, monkeypatch):
    rows = rows_of(assistant.use("stock_blocks", symbol="PLD")["blocks"])
    assert shocked(rows)["move"] < -12 and shocked(rows)["company_part"] < -12
    monkeypatch.setenv("VELA_HOLDOUT_START", DAY)
    answer = assistant.use("stock_blocks", symbol="PLD")
    rows = rows_of(answer["blocks"])
    assert answer["moves_until"] == DAY
    late, early = ([row for row in rows if (row["end"] >= DAY) is wanted] for wanted in (True, False))
    assert late and early
    assert all(row["move"] is None and row["company_part"] is None for row in late) and all(row["move"] for row in early)


def test_measuring_a_cause_stops_before_the_reserved_period(tmp_path, monkeypatch):
    client = make_question_client(tmp_path, monkeypatch)
    found = linked(client)
    try:
        answer = found.use("measure_cause", cause="us10y", target="reit")
        whole = client.get("/api/questions/ask?cause=us10y&target=reit").json()
        weeks = rows_of(answer["weeks"])
        assert whole["weeks"][0]["date"] > UNTIL > weeks[0]["date"] and answer["n"] < whole["n"]
        assert all(period["until"] < UNTIL for period in rows_of(answer["periods"]))
        assert answer["mean"] < 0 and answer["prices_until"] == UNTIL
        assert "us10y" in found.refused("measure_cause", cause="faiz", target="reit")
        assert found.refused("measure_cause", cause="us10y", target="us10y")
    finally:
        client.__exit__(None, None, None)


def test_a_cause_measured_in_one_period_is_not_called_steady(tmp_path, monkeypatch):
    client = make_question_client(tmp_path, monkeypatch)
    found = linked(client)
    try:
        real = questions.ask
        monkeypatch.setattr(questions, "ask", lambda *args, **kwargs: real(*args, **kwargs) | {"measured": 1, "steady": True})
        answer = found.use("measure_cause", cause="us10y", target="reit")
        assert answer["measured"] == 1 and "steady" not in answer
        monkeypatch.setattr(questions, "ask", real)
        monkeypatch.setattr(questions, "FEW", 10_000)
        assert found.use("measure_cause", cause="us10y", target="reit")["few"] is True
    finally:
        client.__exit__(None, None, None)


def test_the_guide_names_every_series_and_asks_for_sources(assistant):
    text = assistant.raw("guide", topic="causes")["content"][0]["text"]
    assert [name for name in weekly.SERIES if not re.search(rf"\b{name}\b", text)] == []
    assert "source" in text and "never say" in text
    assert "causes" in guide.TOPICS


def test_stored_file_is_plain_json(assistant):
    assistant.use("save_block_note", symbol="PLD", day=DAY, text=TEXT, sources=[SOURCE])
    kept = json.loads(block_notes.notes_path().read_text(encoding="utf-8"))
    assert list(kept) == ["PLD"] and pd.Timestamp(kept["PLD"][0]["written"])
