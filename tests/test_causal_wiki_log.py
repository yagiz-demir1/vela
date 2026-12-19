"""G-798: Wikipedia "Güncel olaylar" maddelerinin bir kez sınıflanıp yıllık dosyalarda saklanması. Ağ ve model sahte."""

import json
import re
from datetime import date

import pandas as pd
import pytest

from tests.test_wiki_events import MODERN, OLD, _api
from vela.causal import events, wiki_log
from vela.data import wiki_events

TODAY = date(2024, 3, 25)
DAYS = {date(2008, 9, 15): OLD, date(2024, 3, 22): MODERN}
LINE = re.compile(r"^(\d+)\. \[(\d{4}-\d{2}-\d{2}), ([^\]]*)\] (.*)$", re.MULTILINE)


def _pages(days=None):
    return _api({wiki_events.title(day): text for day, text in (DAYS if days is None else days).items()})[0]


def _label(sentence: str) -> dict:
    if "bankruptcy" in sentence:
        return {"type": "sirket:iflas", "region": "abd", "important": True}
    if "earthquake" in sentence:
        return {"type": "afet:dogal", "region": "asya", "important": True}
    if "airstrike" in sentence or "Gunmen" in sentence:
        return {"type": "jeopolitik:catisma", "region": "ortadogu", "important": True}
    return {"type": events.OTHER, "region": "mars", "important": False}


class Model:
    """Sahte model: istemdeki her numaralı cümleye `_label` ile cevap verir; çağrıları sayar."""

    def __init__(self, fail_on=()):
        self.prompts, self.fail_on = [], set(fail_on)

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        if len(self.prompts) in self.fail_on:
            raise RuntimeError("model yok")
        return json.dumps([{"n": int(number), **_label(sentence)} for number, _, _, sentence in LINE.findall(prompt)])


def _run(folder, model, **kwargs):
    kwargs.setdefault("text", _pages())
    kwargs.setdefault("start", date(2008, 9, 14))
    kwargs.setdefault("today", TODAY)
    return wiki_log.update(folder, lambda: model, workers=1, **kwargs)


# --- istem ve cevap ----------------------------------------------------------------------------------------------------------


def test_prompt_lists_dated_sentences_with_their_heading_and_the_type_codes():
    items = wiki_events.parse(MODERN, date(2024, 3, 22))
    prompt = wiki_log.build_prompt(items, events.news_catalog())
    assert "1. [2024-03-22, Armed conflicts and attacks] An Israeli airstrike on Rafah kills 12 people." in prompt
    assert "4. [2024-03-22, Business and economy] The Swiss National Bank" in prompt
    assert "- siyaset:secim:" in prompt and f"- {events.OTHER}:" in prompt
    assert "VERİDİR" in prompt and "ortadogu (Orta Doğu)" in prompt
    old = wiki_log.build_prompt(wiki_events.parse(OLD, date(2008, 9, 15)), events.news_catalog())
    assert "1. [2008-09-15, -] Lehman Brothers files" in old  # başlıksız eski sayfa


def test_answer_gives_one_label_per_item_and_bad_rows_are_left_unlabelled():
    items = wiki_events.parse(MODERN, date(2024, 3, 22))[:4]
    codes = {row["type"] for row in events.news_catalog()}
    answer = json.dumps([{"n": 1, "type": "jeopolitik:catisma", "region": "ortadogu", "important": True},
                         {"n": 1, "type": "afet:dogal", "region": "asya", "important": False},  # aynı numara: ilki geçerli
                         {"n": 2, "type": "uydurma:kod", "region": "abd", "important": True},
                         {"n": 3, "type": events.OTHER, "region": "mars", "important": "evet"},
                         {"n": 9, "type": "afet:dogal", "region": "asya", "important": True}])
    labels = wiki_log.parse_answer(answer, len(items), codes)
    assert labels == [{"type": "jeopolitik:catisma", "region": "ortadogu", "important": "1"},
                      {"type": "", "region": "", "important": "0"},
                      {"type": events.OTHER, "region": "diger", "important": "0"},
                      {"type": "", "region": "", "important": "0"}]


# --- kayıt ---------------------------------------------------------------------------------------------------------------------


def test_update_classifies_each_day_once_and_stores_yearly_files(tmp_path):
    model = Model()
    summary = _run(tmp_path, model)
    assert summary["days"] == 2 and summary["items"] == 9 and summary["calls"] == 1 and summary["failed"] == 0
    assert summary["unlabelled"] == 0 and summary["important"] == 4 and summary["pending_days"] == 0
    assert sorted(summary["written"]) == ["wiki-olaylar-2008.parquet", "wiki-olaylar-2024.parquet", wiki_log.MANIFEST]
    rows = wiki_log.read(tmp_path)
    assert list(rows.columns) == list(wiki_log.COLUMNS) and len(rows) == 9
    lehman = rows.iloc[0]
    assert lehman["date"] == "2008-09-15" and lehman["type"] == "sirket:iflas" and lehman["important"] == "1"
    assert lehman["text"].startswith("Lehman Brothers files") and lehman["links"].startswith("Lehman Brothers|Chapter 11")
    assert lehman["sources"] == "Bloomberg" and lehman["prompt_version"] == wiki_log.PROMPT_VERSION
    strike = rows[rows["date"] == "2024-03-22"].iloc[0]
    assert strike["category"] == "Armed conflicts and attacks" and strike["region"] == "ortadogu"
    assert strike["topics"] == "Israel–Hamas war > Israeli bombing of the Gaza Strip"
    assert set(rows["region"]) <= {"abd", "asya", "ortadogu", "diger"}
    again = Model(fail_on={1})  # ikinci çalışma: bütün günler kayıtta, model hiç çağrılmaz
    second = _run(tmp_path, again)
    assert again.prompts == [] and second["calls"] == 0 and second["written"] == [] and second["days"] == 0


def test_recent_days_wait_until_the_page_settles(tmp_path):
    summary = _run(tmp_path, Model(), today=date(2024, 3, 23))  # 22 Mart sayfası hâlâ düzenleniyor olabilir
    assert summary["days"] == 1 and set(wiki_log.read(tmp_path)["date"]) == {"2008-09-15"}
    later = _run(tmp_path, Model(), today=date(2024, 3, 24))
    assert later["days"] == 1 and len(wiki_log.read(tmp_path)) == 9


def test_call_limit_leaves_the_remaining_days_for_the_next_run(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 4)  # her gün ayrı çağrı (gün bölünmez)
    first = _run(tmp_path, Model(), max_calls=1)
    assert first["calls"] == 1 and first["days"] == 1 and first["pending_days"] == 1
    assert set(wiki_log.read(tmp_path)["date"]) == {"2008-09-15"}
    second = _run(tmp_path, Model(), max_calls=1)
    assert second["calls"] == 1 and second["pending_days"] == 0 and len(wiki_log.read(tmp_path)) == 9


def test_failed_call_leaves_its_days_pending_and_keeps_the_rest(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 4)
    summary = _run(tmp_path, Model(fail_on={1}))
    assert summary["failed"] == 1 and "RuntimeError" in summary["error"] and summary["days"] == 1
    assert set(wiki_log.read(tmp_path)["date"]) == {"2024-03-22"}
    retry = _run(tmp_path, Model())
    assert retry["days"] == 1 and len(wiki_log.read(tmp_path)) == 9


class Partial(Model):
    """Bazı numaraları cevaplamayan sahte model (kesilmiş ya da eksik cevap)."""

    def __init__(self, skip):
        super().__init__()
        self.skip = set(skip)

    def __call__(self, prompt, schema=None):
        rows = json.loads(super().__call__(prompt, schema))
        return json.dumps([row for row in rows if row["n"] not in self.skip])


def test_mostly_unlabelled_answer_is_a_failed_call_and_its_days_wait(tmp_path):
    """Kesilmiş cevap (9 maddenin 7'si eksik) kayda boş etiketle girmez: günler bekler ve yeniden sorulur."""
    summary = _run(tmp_path, Partial(skip=range(3, 10)))
    assert summary["failed"] == 1 and summary["days"] == 0 and summary["pending_days"] == 2
    assert "etiketsiz" in summary["error"] and not (tmp_path / wiki_log.MANIFEST).exists()
    retry = _run(tmp_path, Model())
    assert retry["days"] == 2 and retry["unlabelled"] == 0


def test_a_few_unlabelled_rows_are_stored_blank_and_not_asked_again(tmp_path):
    """Modelin tek tük atladığı madde (12'de 1) için bütün grup yeniden sorulmaz; satır türsüz yazılır."""
    pages = _pages({date(2024, 1, 1): MODERN, date(2024, 1, 2): MODERN})
    summary = _run(tmp_path, Partial(skip={5}), text=pages, start=date(2024, 1, 1))
    assert summary["failed"] == 0 and summary["items"] == 12 and summary["unlabelled"] == 1
    again = Model()
    assert _run(tmp_path, again, text=pages, start=date(2024, 1, 1))["calls"] == 0 and again.prompts == []


def test_model_that_cannot_be_made_counts_as_failed_calls(tmp_path):
    def broken():
        raise RuntimeError("anahtar reddedildi")

    summary = wiki_log.update(tmp_path, broken, text=_pages(), start=date(2008, 9, 14), today=TODAY, workers=1)
    assert summary["calls"] == summary["failed"] == 1 and "anahtar reddedildi" in summary["error"]
    assert summary["days"] == 0


def _many(count: int) -> dict:
    return {date(2024, 1, 1 + index): MODERN for index in range(count)}


def test_repeated_failures_stop_the_run_and_nothing_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)  # her gün ayrı çağrı
    model = Model(fail_on=range(1, 100))
    summary = _run(tmp_path, model, text=_pages(_many(8)), start=date(2024, 1, 1))
    assert summary["calls"] == wiki_log.MAX_FAILURES == len(model.prompts) and summary["failed"] == 3
    assert summary["days"] == 0 and summary["pending_days"] == 8 and summary["written"] == []
    assert not (tmp_path / wiki_log.MANIFEST).exists()


def test_time_budget_stops_between_saves_and_keeps_what_was_stored(tmp_path, monkeypatch):
    """Süre sınırı kayıt turları arasında bakılır: dolunca yeni tur başlamaz, yazılanlar kalır, kalan günler bekler."""
    monkeypatch.setattr(wiki_log, "BATCH", 6)  # her gün ayrı çağrı
    monkeypatch.setattr(wiki_log, "SAVE_EVERY", 2)
    clock = iter(range(0, 10_000, 60))  # her bakışta bir dakika geçer
    monkeypatch.setattr(wiki_log.time, "monotonic", lambda: next(clock))
    summary = _run(tmp_path, Model(), text=_pages(_many(8)), start=date(2024, 1, 1), max_minutes=2.5)
    assert summary["calls"] == 4 and summary["days"] == 4 and summary["pending_days"] == 4
    assert wiki_log.read(tmp_path)["date"].nunique() == 4
    rest = _run(tmp_path, Model(), text=_pages(_many(8)), start=None)
    assert rest["days"] == 4 and rest["pending_days"] == 0


def test_parallel_workers_each_get_their_own_model(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)
    monkeypatch.setattr(wiki_log, "SAVE_EVERY", 5)  # 12 çağrı üç kayıt turunda
    made = []

    def make():
        made.append(Model())
        return made[-1]

    summary = wiki_log.update(tmp_path, make, text=_pages(_many(12)), start=date(2024, 1, 1), today=TODAY, workers=3)
    assert summary["calls"] == 12 and summary["days"] == 12 and summary["items"] == 72 and summary["failed"] == 0
    assert 1 <= len(made) <= 9 and sum(len(model.prompts) for model in made) == 12
    rows = wiki_log.read(tmp_path)
    assert len(rows) == 72 and rows["date"].is_monotonic_increasing and rows["date"].nunique() == 12
    assert wiki_log.read_manifest(tmp_path)["files"]["wiki-olaylar-2024.parquet"]["rows"] == 72


def test_days_without_a_page_or_items_cost_no_model_call(tmp_path):
    model = Model()
    summary = _run(tmp_path, model, text=_pages({date(2024, 3, 22): "{{Current events|content=\n}}"}),
                   start=date(2024, 3, 20))
    assert model.prompts == [] and summary["calls"] == 0 and summary["items"] == 0 and summary["written"] == []


def test_changed_file_is_refused_when_reading(tmp_path):
    _run(tmp_path, Model())
    assert wiki_log.verify(tmp_path) == []
    (tmp_path / "wiki-olaylar-2008.parquet").write_bytes(b"bozuk")
    assert wiki_log.verify(tmp_path) == ["wiki-olaylar-2008.parquet"]
    with pytest.raises(wiki_log.Corrupt):
        wiki_log.read(tmp_path)


def test_year_file_missing_locally_is_not_overwritten(tmp_path):
    """GitHub makinesi sadece listeyi ve gereken yılları indirir: listede olup yerelde olmayan yıla satır eklenecekse
    eski satırlar kaybolmasın diye durulur."""
    _run(tmp_path, Model(), text=_pages({date(2024, 3, 22): MODERN}), start=date(2024, 3, 20))
    (tmp_path / "wiki-olaylar-2024.parquet").unlink()
    extra = {date(2024, 3, 22): MODERN, date(2024, 3, 21): OLD}
    with pytest.raises(wiki_log.Corrupt, match="wiki-olaylar-2024.parquet"):
        _run(tmp_path, Model(), text=_pages(extra), start=date(2024, 3, 20))


def test_interrupted_write_is_repaired_from_the_year_files(tmp_path):
    """Yıl dosyası yazılıp liste yazılamadan kesilen çalışma (ya da yarım kalan yükleme): dosyalar listeden ileridedir.
    Okuyan taraf tutmayan dosyayı reddeder; yazan taraf okunabilen dosyayı esas alıp listeyi ondan yeniden kurar."""
    _run(tmp_path, Model(), text=_pages({date(2008, 9, 15): OLD}))
    stale = (tmp_path / wiki_log.MANIFEST).read_text(encoding="utf-8")
    _run(tmp_path, Model(), text=_pages({**DAYS, date(2008, 9, 16): OLD}))
    (tmp_path / wiki_log.MANIFEST).write_text(stale, encoding="utf-8")  # liste eski kaldı
    assert wiki_log.verify(tmp_path) == ["wiki-olaylar-2008.parquet"]
    with pytest.raises(wiki_log.Corrupt):
        wiki_log.read(tmp_path)
    model = Model()
    summary = _run(tmp_path, model, text=_pages({**DAYS, date(2008, 9, 16): OLD}))
    assert summary["repaired"] == ["wiki-olaylar-2008.parquet", "wiki-olaylar-2024.parquet"]
    assert model.prompts == [] and summary["calls"] == 0  # dosyadaki günler yeniden sorulmaz
    assert wiki_log.verify(tmp_path) == [] and wiki_log.read(tmp_path)["date"].nunique() == 3
    manifest = wiki_log.read_manifest(tmp_path)
    assert manifest["start"] == "2008-09-14" and manifest["files"]["wiki-olaylar-2008.parquet"]["rows"] == 6
    assert wiki_log.repair(tmp_path) == []


def test_unreadable_year_file_is_not_repaired(tmp_path):
    _run(tmp_path, Model())
    (tmp_path / "wiki-olaylar-2008.parquet").write_bytes(b"bozuk")
    with pytest.raises(wiki_log.Corrupt, match="wiki-olaylar-2008.parquet"):
        wiki_log.repair(tmp_path)


def test_record_remembers_its_first_day_for_later_runs(tmp_path):
    """Kaydın kapsamı ilk çalışmada verilen gündür; sonraki çalışma gün vermezse o günden sürer, daha eskiye inmez."""
    first = _run(tmp_path, Model(), start=date(2024, 3, 1))
    assert first["days"] == 1 and first["start"] == "2024-03-01"
    assert wiki_log.read_manifest(tmp_path)["start"] == "2024-03-01"
    model = Model()
    second = _run(tmp_path, model, start=None)
    assert model.prompts == [] and second["start"] == "2024-03-01" and second["pending_days"] == 0
    assert wiki_log.pending(tmp_path, text=_pages(), today=TODAY) == {"days": 0, "items": 0, "calls": 0}
    wider = _run(tmp_path, Model(), start=date(2008, 9, 14))  # kapsam elle genişletilir
    assert wider["days"] == 1 and wiki_log.read_manifest(tmp_path)["start"] == "2008-09-14"
    _run(tmp_path, Model(), start=date(2024, 3, 1), text=_pages({**DAYS, date(2024, 3, 21): MODERN}))
    assert wiki_log.read_manifest(tmp_path)["start"] == "2008-09-14"  # dar aralıklı çalışma kapsamı daraltmaz


def test_pending_counts_days_and_items_without_the_model(tmp_path):
    report = wiki_log.pending(tmp_path, text=_pages(), start=date(2008, 9, 14), today=TODAY)
    assert report == {"days": 2, "items": 9, "calls": 1}
    _run(tmp_path, Model())
    assert wiki_log.pending(tmp_path, text=_pages(), start=date(2008, 9, 14), today=TODAY) == {
        "days": 0, "items": 0, "calls": 0}


def test_main_without_a_key_stops_before_reading(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_UCRETLI_API_KEY", raising=False)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "", "paid": ""})
    assert wiki_log.main(["--klasor", str(tmp_path)]) == 2
    assert "anahtarı yok" in capsys.readouterr().out


def test_stored_rows_keep_the_order_of_the_page(tmp_path):
    _run(tmp_path, Model())
    rows = wiki_log.read(tmp_path)
    day = rows[rows["date"] == "2024-03-22"]
    assert list(day["category"]) == ["Armed conflicts and attacks"] * 3 + ["Business and economy"] + [
        "Disasters and accidents"] * 2
    assert isinstance(rows, pd.DataFrame) and rows["date"].is_monotonic_increasing


# --- G-813: harcama defteri -------------------------------------------------------------------------------------------


def test_main_records_the_tokens_of_every_worker_and_turns_red_at_80_percent_of_the_cap(tmp_path, monkeypatch):
    from vela.research import cost, spend

    class Proposer:
        model = "gemini-test"

        def __init__(self, keys, **options):
            self.tokens = {}

        def ask(self, prompt, schema=None):
            self.tokens = {"gemini-test": {"model": "gemini-test", "paid": False, "requests": 1, "input": 500_000,
                                           "output": 0, "thoughts": 0}}
            return "[]"

    def updated(folder, make_ask, **options):
        for _ in range(2):  # iki işçi, her biri kendi istemcisiyle bir çağrı
            make_ask()("istem")
        return {"calls": 2, "failed": 0}

    monkeypatch.setattr(cost, "PRICES", {"gemini-test": [(None, 1.0, 4.0)]})  # çağrı başına 0,5 $
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "anahtar", "paid": ""})
    monkeypatch.setattr(wiki_log, "update", updated)
    monkeypatch.setattr(wiki_log.situation, "now", lambda: pd.Timestamp("2026-12-19 07:00:00"))
    news = tmp_path / spend.NEWS_FILE
    spend.record(news, spend.rows([{"gemini-test": {"model": "gemini-test", "paid": False, "requests": 9,
                                                    "input": 6_500_000, "output": 0, "thoughts": 0}}],
                                  "haber", "2026-12-18T20:00:00Z"))  # haber taramasının bu ayki 6,5 $'ı
    kayit = tmp_path / "wiki"
    assert wiki_log.main(["--klasor", str(kayit), "--sinir", "10", "--harcama", str(news)]) == 0  # 7,5 $: %75
    summary = json.loads((kayit / wiki_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["tokens"] == {"requests": 2, "input": 1_000_000, "output": 0, "thoughts": 0, "usd": 1.0}
    assert summary["spend"]["usd"] == 7.5 and "warning" not in summary["spend"]
    assert wiki_log.main(["--klasor", str(kayit), "--sinir", "10", "--harcama", str(news)]) == 1  # 8,5 $: %85
    summary = json.loads((kayit / wiki_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert "%85" in summary["spend"]["warning"]
    ledger = pd.read_csv(kayit / spend.WIKI_FILE)
    assert list(ledger["job"]) == ["wikipedia"] * 2 and list(ledger["requests"]) == [2, 2]
    assert list(ledger["time"]) == ["2026-12-19T07:00:00Z"] * 2


def test_main_records_the_billed_tokens_even_when_the_run_breaks_midway(tmp_path, monkeypatch):
    from vela.research import cost, spend

    class Proposer:
        model = "gemini-test"

        def __init__(self, keys, **options):
            self.tokens = {}

        def ask(self, prompt, schema=None):
            self.tokens = {"gemini-test": {"model": "gemini-test", "paid": False, "requests": 1, "input": 500_000,
                                           "output": 0, "thoughts": 0}}
            return "[]"

    def broken(folder, make_ask, **options):
        make_ask()("istem")  # cevap geldi (ücretlendi), sonra kayıt yazılamadı
        raise OSError("disk dolu")

    monkeypatch.setattr(cost, "PRICES", {"gemini-test": [(None, 1.0, 4.0)]})
    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "anahtar", "paid": ""})
    monkeypatch.setattr(wiki_log, "update", broken)
    with pytest.raises(OSError, match="disk dolu"):
        wiki_log.main(["--klasor", str(tmp_path / "wiki")])
    ledger = pd.read_csv(tmp_path / "wiki" / spend.WIKI_FILE)
    assert list(ledger["requests"]) == [1] and list(ledger["usd"]) == [0.5]
