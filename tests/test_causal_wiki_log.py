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


def test_prompt_states_the_same_type_rules_as_the_headline_prompt():
    """G-823: tür kuralları tek yerdedir (`headline_log.TYPE_RULES`); Wikipedia istemi de aynısını taşır."""
    prompt = wiki_log.build_prompt(wiki_events.parse(MODERN, date(2024, 3, 22)), events.news_catalog())
    rules = " ".join(prompt.split("Cevap biçimi")[0].split())
    assert " ".join(wiki_log.headline_log.TYPE_RULES.format(other=events.OTHER).split()) in rules
    assert "Olağanüstü hâlin KALKMASI darbe değildir" in rules and '"afet:siber"' in rules
    assert "- afet:siber:" in prompt and "- yorum:beklenti:" in prompt
    assert int(wiki_log.PROMPT_VERSION) >= 2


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


# --- G-815 (Yağız 18.12): doldurma Batch API ile: bir çalışma işi gönderir, sonraki çalışma sonucu toplar ------------------


class Jobs:
    """Sahte Batch istemcisi: gönderilen işleri saklar; `finish` işi bitirir (cevapları `Model` verir)."""

    model = "gemini-test"

    def __init__(self, refuse=None):
        self.sent, self.status, self.refuse = {}, {}, refuse

    def send(self, requests, title):
        if self.refuse:
            raise self.refuse
        name = f"batches/is-{len(self.sent) + 1}"
        self.sent[name] = list(requests)
        return name

    def look(self, name, keys):
        assert keys == [key for key, _, _ in self.sent[name]]  # anahtarlar gönderildiği sırayla sorulur
        found = self.status.get(name) or {"state": "JOB_STATE_RUNNING", "done": False, "answers": {}, "error": ""}
        if isinstance(found, Exception):
            raise found
        return found

    def finish(self, name, state="JOB_STATE_SUCCEEDED", skip=(), spoil=(), model=None):
        answers = {key: {"text": "[]" if key in spoil else (model or Model())(prompt), "finish": "",
                         "counts": {"promptTokenCount": 1000, "candidatesTokenCount": 100}}
                   for key, prompt, _ in self.sent[name] if key not in skip}
        self.status[name] = {"state": state, "done": True, "answers": answers, "error": ""}


def _submit(folder, jobs, **kwargs):
    kwargs.setdefault("text", _pages())
    kwargs.setdefault("start", date(2008, 9, 14))
    kwargs.setdefault("today", TODAY)
    return wiki_log.submit(folder, jobs, **kwargs)


def _days_sent(jobs, name):
    return [sorted(set(day for _, day, _, _ in LINE.findall(prompt))) for _, prompt, _ in jobs.sent[name]]


def test_submitted_batch_job_is_recorded_and_its_days_are_not_asked_again(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)  # her gün ayrı istek
    jobs = Jobs()
    sent = _submit(tmp_path, jobs)
    assert (sent["jobs"], sent["requests"], sent["days"], sent["items"], sent["error"]) == (1, 2, 2, 9, "")
    assert sent["names"] == ["batches/is-1"]  # iş adı çalışma özetinde de görünür (liste dosyası kaybolursa iz kalsın)
    (job,) = wiki_log.read_jobs(tmp_path)["jobs"]  # işin kimliği ve kapsadığı günler kayıtta
    assert job["name"] == "batches/is-1" and job["model"] == "gemini-test"
    assert job["prompt_version"] == wiki_log.PROMPT_VERSION
    assert [group["days"] for group in job["groups"]] == [["2008-09-15"], ["2024-03-22"]]
    assert _days_sent(jobs, "batches/is-1") == [["2008-09-15"], ["2024-03-22"]]
    assert len(wiki_log.read(tmp_path)) == 0  # sonuç gelmeden kayda satır girmez
    again = _submit(tmp_path, jobs)  # sonuç gelmeden yeniden çalışan iş aynı günleri ikinci kez göndermez
    assert len(jobs.sent) == 1 and again["jobs"] == 0 and again["in_batch"] == 2
    model = Model()  # eşzamanlı çalışma da batch'te bekleyen günleri sormaz (aynı güne iki kez para ödenmesin)
    assert _run(tmp_path, model)["calls"] == 0 and model.prompts == []


def test_batch_jobs_are_small_and_a_run_sends_at_most_the_asked_number(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)
    monkeypatch.setattr(wiki_log, "JOB_REQUESTS", 1)  # süresi dolan işin kaybı küçük kalsın diye iş küçük tutulur
    jobs = Jobs()
    first = _submit(tmp_path, jobs, max_jobs=1)
    assert first["jobs"] == 1 and first["pending_days"] == 1 and len(jobs.sent) == 1
    second = _submit(tmp_path, jobs)
    assert second["jobs"] == 1 and second["pending_days"] == 0 and len(wiki_log.read_jobs(tmp_path)["jobs"]) == 2
    assert _days_sent(jobs, "batches/is-2") == [["2024-03-22"]]


def test_refused_submission_leaves_the_days_waiting_and_says_why(tmp_path):
    from vela.research.gemini import QuotaExhausted

    sent = _submit(tmp_path, Jobs(refuse=QuotaExhausted("sıra dolu")))
    assert sent["jobs"] == 0 and "sıra dolu" in sent["error"] and sent["pending_days"] == 2
    assert wiki_log.read_jobs(tmp_path)["jobs"] == []


def test_batch_answers_are_stored_by_the_same_rules_and_the_job_leaves_the_list(tmp_path):
    jobs, used = Jobs(), []
    _submit(tmp_path, jobs)
    waiting = wiki_log.collect(tmp_path, jobs, text=_pages(), used=used)
    assert waiting["jobs"] == 0 and waiting["running"] == 1 and used == []  # iş sürüyor: beklenir
    jobs.finish("batches/is-1")
    got = wiki_log.collect(tmp_path, jobs, text=_pages(), used=used)
    assert (got["jobs"], got["days"], got["items"], got["unlabelled"], got["important"]) == (1, 2, 9, 0, 4)
    assert got["failed_groups"] == 0 and got["dead"] == [] and got["running"] == 0
    assert sorted(got["written"]) == ["wiki-olaylar-2008.parquet", "wiki-olaylar-2024.parquet", wiki_log.MANIFEST]
    rows = wiki_log.read(tmp_path)  # özet listeyle tutuyor: eşzamanlı yolla aynı dosya ve liste
    assert len(rows) == 9 and set(rows["model"]) == {"gemini-test"}
    assert set(rows["prompt_version"]) == {wiki_log.PROMPT_VERSION} and rows.iloc[0]["type"] == "sirket:iflas"
    assert wiki_log.read_manifest(tmp_path)["start"] == "2008-09-14"  # kaydın kapsamı gönderirken yazılır
    assert wiki_log.read_jobs(tmp_path)["jobs"] == [] and len(used) == 1 and "counts" in used[0]
    assert wiki_log.collect(tmp_path, jobs, text=_pages())["jobs"] == 0  # toplanan iş bir daha sorulmaz
    assert _submit(tmp_path, jobs)["jobs"] == 0 and len(jobs.sent) == 1  # parası ödenmiş günler yeniden gönderilmez
    (tmp_path / "wiki-olaylar-2008.parquet").write_bytes(b"bozuk")
    with pytest.raises(wiki_log.Corrupt):  # özeti tutmayan dosya reddedilir (kural değişmedi)
        wiki_log.read(tmp_path)


def test_group_with_too_many_unlabelled_items_is_not_stored_and_is_sent_again_a_limited_number_of_times(
        tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)
    jobs = Jobs()
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-1", spoil={"g1"})  # 2024 gününün cevabı boş: etiketsiz payı %10'u aşar
    got = wiki_log.collect(tmp_path, jobs, text=_pages())
    assert got["days"] == 1 and got["failed_groups"] == 1 and "etiketsiz" in got["error"]
    assert set(wiki_log.read(tmp_path)["date"]) == {"2008-09-15"}  # öteki günün satırları kaybolmadı
    again = _submit(tmp_path, jobs)
    assert again["requests"] == 1 and _days_sent(jobs, "batches/is-2") == [["2024-03-22"]]  # sadece o gün
    jobs.finish("batches/is-2", spoil={"g0"})
    assert wiki_log.collect(tmp_path, jobs, text=_pages())["failed_groups"] == 1
    stuck = _submit(tmp_path, jobs)  # iki kez sonuçsuz kalan gün kendiliğinden üçüncü kez gönderilmez (para yakmasın)
    assert stuck["jobs"] == 0 and stuck["stuck_days"] == 1 and len(jobs.sent) == 2
    assert wiki_log.BATCH_TRIES == 2
    assert _run(tmp_path, Model())["days"] == 1  # eşzamanlı yol o günü yine sınıflayabilir


def test_failed_tries_are_counted_per_day_so_regrouping_does_not_reset_or_spread_them(tmp_path, monkeypatch):
    jobs = Jobs()
    _submit(tmp_path, jobs)  # iki gün tek istekte
    jobs.finish("batches/is-1", spoil={"g0"})
    assert wiki_log.collect(tmp_path, jobs, text=_pages())["failed_groups"] == 1
    monkeypatch.setattr(wiki_log, "BATCH", 6)  # gruplar her çalışmada yeniden kurulur: bu kez her gün ayrı istek
    assert _submit(tmp_path, jobs)["requests"] == 2
    jobs.finish("batches/is-2", spoil={"g0", "g1"})
    assert wiki_log.collect(tmp_path, jobs, text=_pages())["failed_groups"] == 2
    stuck = _submit(tmp_path, jobs)  # iki gün de ikişer kez sonuçsuz kaldı: hangi grupta olduklarına bakılmaz
    assert (stuck["jobs"], stuck["stuck_days"], stuck["pending_days"]) == (0, 2, 0) and len(jobs.sent) == 2


def test_dead_or_partial_batch_job_keeps_what_finished_and_the_rest_is_sent_again(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)
    jobs = Jobs()
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-1", state="JOB_STATE_CANCELLED", skip={"g1"})  # yarıda kalan iş: bir isteğin cevabı var
    got = wiki_log.collect(tmp_path, jobs, text=_pages())
    assert got["dead"] == ["batches/is-1 (JOB_STATE_CANCELLED)"] and got["days"] == 1
    assert set(wiki_log.read(tmp_path)["date"]) == {"2008-09-15"}  # tamamlanan satırlar yazıldı
    assert wiki_log.read_jobs(tmp_path)["jobs"] == []
    for number in (2, 3, 4):  # süresi dolan işin sonucu olmaz: günler yeniden gönderilir; bu, günün kusuru sayılmaz
        assert _submit(tmp_path, jobs)["requests"] == 1
        jobs.finish(f"batches/is-{number}", state="JOB_STATE_EXPIRED", skip={"g0"})
        dead = wiki_log.collect(tmp_path, jobs, text=_pages())
        assert dead["dead"] == [f"batches/is-{number} (JOB_STATE_EXPIRED)"] and dead["days"] == 0
    assert _days_sent(jobs, "batches/is-4") == [["2024-03-22"]]


def test_answer_for_a_page_that_changed_after_sending_is_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(wiki_log, "BATCH", 6)
    jobs = Jobs()
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-1")
    edited = {**DAYS, date(2024, 3, 22): MODERN.replace("kills 12 people", "kills 14 people")}
    got = wiki_log.collect(tmp_path, jobs, text=_pages(edited))  # cevap eski cümlelerin numaralarına göre verilmişti
    assert got["days"] == 1 and got["failed_groups"] == 1 and "değişti" in got["error"]
    assert set(wiki_log.read(tmp_path)["date"]) == {"2008-09-15"}


def test_job_whose_status_or_pages_cannot_be_read_stays_in_the_list_and_is_billed_once(tmp_path):
    from vela.research.gemini import Unreachable

    def no_network(url):
        raise OSError("ağ yok")

    jobs, used = Jobs(), []
    _submit(tmp_path, jobs)
    jobs.status["batches/is-1"] = Unreachable("ulaşmadı")
    got = wiki_log.collect(tmp_path, jobs, text=_pages(), used=used)
    assert got["jobs"] == 0 and "ulaşmadı" in got["error"] and len(wiki_log.read_jobs(tmp_path)["jobs"]) == 1
    assert (got["unread"], got["running"]) == (1, 0)
    jobs.finish("batches/is-1")
    got = wiki_log.collect(tmp_path, jobs, text=no_network, used=used)  # cevap geldi ama sayfalar okunamadı
    assert (got["jobs"], got["unread"]) == (0, 1) and "ağ yok" in got["error"]
    assert len(wiki_log.read_jobs(tmp_path)["jobs"]) == 1 and used == []  # iş bekler; harcama henüz deftere girmez
    got = wiki_log.collect(tmp_path, jobs, text=_pages(), used=used)
    assert (got["jobs"], got["days"], got["unread"]) == (1, 2, 0) and len(used) == 1  # bir kez yazılır, bir kez sayılır


def test_job_with_a_name_that_can_never_be_read_is_dropped_and_its_days_are_sent_again(tmp_path):
    from vela.research import batch

    jobs = Jobs()
    _submit(tmp_path, jobs)
    jobs.status["batches/is-1"] = batch.BadName("geçersiz batch iş adı")  # dosyadaki ad bozulmuş: her çalışmada aynı hata
    got = wiki_log.collect(tmp_path, jobs, text=_pages())
    assert got["dead"] == ["batches/is-1 (geçersiz iş adı)"] and got["unread"] == 0
    assert wiki_log.read_jobs(tmp_path)["jobs"] == [] and _submit(tmp_path, jobs)["requests"] == 1


def test_unreachable_batch_service_is_asked_once_per_run(tmp_path, monkeypatch):
    from vela.research.gemini import Unreachable

    monkeypatch.setattr(wiki_log, "BATCH", 6)  # her gün ayrı istek
    monkeypatch.setattr(wiki_log, "JOB_REQUESTS", 1)  # her istek ayrı iş
    jobs, looked = Jobs(), []
    assert _submit(tmp_path, jobs)["jobs"] == 2
    jobs.status = {name: Unreachable("ulaşmadı") for name in jobs.sent}
    look = jobs.look
    monkeypatch.setattr(jobs, "look", lambda name, keys: (looked.append(name), look(name, keys))[1], raising=False)
    got = wiki_log.collect(tmp_path, jobs, text=_pages(), unavailable=(Unreachable,))
    # her deneme istemcinin zaman aşımı kadar bekler: servis yokken iş sayısı kadar beklenmez
    assert len(looked) == 1 and got["unread"] == 1 and "ulaşmadı" in got["error"]
    assert len(wiki_log.read_jobs(tmp_path)["jobs"]) == 2


def test_main_in_batch_mode_collects_then_sends_and_records_the_spend_at_the_batch_price(tmp_path, monkeypatch):
    from vela.research import cost, gemini, spend

    order = []

    class Client:
        def __init__(self, key, model, **options):
            Client.given = (key, model, options)
            self.model = model

    def collected(folder, client, *, used=None, **options):
        order.append("topla")
        used.append({"text": "[]", "finish": "", "counts": {"promptTokenCount": 1_000_000, "candidatesTokenCount": 250_000}})
        return {"jobs": 1, "days": 3, "failed_groups": 0, "dead": [], "error": "", "running": 0, "unread": 0}

    def sent(folder, client, **options):
        order.append("gönder")
        sent.options = options
        return {"jobs": 2, "requests": 80, "error": "", "stuck_days": 0, "pending_days": 0}

    monkeypatch.setattr(cost, "PRICES", {gemini.DEFAULT_PAID_MODEL: [(None, 1.0, 4.0)]})
    monkeypatch.setattr("vela.research.batch.Client", Client)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "anahtar", "paid": ""})
    monkeypatch.setattr(wiki_log, "collect", collected)
    monkeypatch.setattr(wiki_log, "submit", sent)
    monkeypatch.setattr(wiki_log.situation, "now", lambda: pd.Timestamp("2026-12-19 07:00:00"))
    kayit = tmp_path / "wiki"
    assert wiki_log.main(["--klasor", str(kayit), "--batch", "--bas", "2005-01-01", "--is", "5"]) == 0
    assert order == ["topla", "gönder"]  # önce biten işlerin sonucu, sonra yeni işler
    assert Client.given[:2] == ("anahtar", gemini.DEFAULT_PAID_MODEL) and Client.given[2] == {
        "output_tokens": wiki_log.headline_log.OUTPUT_TOKENS, "thinking": wiki_log.headline_log.THINKING}
    assert sent.options["max_jobs"] == 5 and sent.options["start"] == date(2005, 1, 1)
    summary = json.loads((kayit / wiki_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert summary["mode"] == "batch" and summary["collected"]["days"] == 3 and summary["sent"]["requests"] == 80
    assert summary["tokens"]["usd"] == 1.0  # standart 2 $'ın yarısı
    ledger = pd.read_csv(kayit / spend.WIKI_FILE)
    assert list(ledger["tier"]) == ["batch"] and list(ledger["usd"]) == [1.0] and list(ledger["requests"]) == [1]
    for step, ran, absent in (("topla", ["topla"], "sent"), ("gonder", ["gönder"], "collected")):
        order.clear()  # iş akışı iki adımı ayrı çalıştırır: toplananlar yüklenmeden yeni iş gönderilmez
        assert wiki_log.main(["--klasor", str(kayit), "--batch", step]) == 0 and order == ran
        assert absent not in json.loads((kayit / wiki_log.SUMMARY_FILE).read_text(encoding="utf-8"))
    quiet = {"jobs": 0, "days": 0, "failed_groups": 0, "dead": [], "error": "", "running": 0, "unread": 0}
    resent = {"failed_groups": 1, "error": "2024-03-22: etiketsiz"}  # yeniden gönderilen istek tek başına kırmızı değildir
    for change, code in ((resent, 0), ({"dead": ["batches/x (JOB_STATE_EXPIRED)"]}, 1), ({"unread": 1}, 1)):
        monkeypatch.setattr(wiki_log, "collect", lambda folder, client, change=change, **options: {**quiet, **change})
        assert wiki_log.main(["--klasor", str(kayit), "--batch"]) == code
    monkeypatch.setattr(wiki_log, "collect", lambda folder, client, **options: dict(quiet))
    for change in ({"error": "QuotaExhausted: sıra dolu"}, {"stuck_days": 2}):  # reddedilen gönderim, takılan gün
        monkeypatch.setattr(wiki_log, "submit", lambda folder, client, change=change, **options: {
            "jobs": 0, "requests": 0, "error": "", "stuck_days": 0, "pending_days": 0, **change})
        assert wiki_log.main(["--klasor", str(kayit), "--batch"]) == 1
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: {"free": "", "paid": ""})
    assert wiki_log.main(["--klasor", str(kayit), "--batch"]) == 2  # anahtar yok


# --- G-822 (Yağız 18.12): ön filtre. Spor ve kültür-sanat maddeleri modele gitmez; kayıtta işaretli durur ---------------------

TAIL = "<!-- All news items above this line -->|}}"
SPORTY = MODERN.replace(TAIL, """;Sports
*[[2024 Formula One World Championship]]
**[[Carlos Sainz Jr.]] wins the [[2024 Australian Grand Prix]]. [https://www.bbc.com/s (BBC Sport)]
*An earthquake of criticism hits the national team coach. [https://x.example/e (ESPN)]

;Arts and culture
*The film ''Dune: Part Two'' leads the weekend box office. [https://x.example/v (Variety)]

;Law and crime
*A former tennis player is jailed for bankruptcy fraud. [https://x.example/t (BBC News)]

""" + TAIL)
OLD_SPORT = OLD.replace("<!-- All news items above this line -->",
                        "* [[Roger Federer]] wins the [[US Open (tennis)|US Open]] tennis title. [http://x.example/f (BBC)]\n"
                        "* Weather forecasters warn that [[Hurricane Ike]] will reach Texas. [http://x.example/w (CNN)]\n"
                        "<!-- All news items above this line -->")
ONLY_SPORT = """{{Current events|year=2024|month=03|day=21|content=

;Sports
*[[Shohei Ohtani]] hits two home runs in Seoul. [https://x.example/o (ESPN)]

""" + TAIL
SPORT_DAYS = {date(2008, 9, 15): OLD_SPORT, date(2024, 3, 22): SPORTY}


def test_items_under_a_sport_or_culture_heading_are_stored_with_the_mark_and_not_asked(tmp_path):
    from vela.causal import prefilter

    model = Model()
    summary = _run(tmp_path, model, text=_pages(SPORT_DAYS), start=date(2024, 3, 22))
    prompt = model.prompts[0]
    assert len(model.prompts) == 1 and len(LINE.findall(prompt)) == 7  # 6 eski madde + "Law and crime" maddesi
    assert "Grand Prix" not in prompt and "box office" not in prompt and "national team coach" not in prompt
    assert "tennis player is jailed" in prompt  # başlığı olan madde sadece başlığına göre değerlendirilir
    rows = wiki_log.read(tmp_path)
    assert len(rows) == 10 and list(rows["text"])[6].startswith("Carlos Sainz")  # sayfadaki sıra bozulmaz
    gone = rows[rows["model"] == prefilter.MARK]
    assert list(gone["category"]) == ["Sports", "Sports", "Arts and culture"]
    assert set(gone["type"]) == {""} and set(gone["region"]) == {""} and set(gone["important"]) == {"0"}
    assert set(gone["prompt_version"]) == {wiki_log.PROMPT_VERSION}
    kept = rows[rows["model"] != prefilter.MARK]
    assert list(kept["type"])[-1] == "sirket:iflas" and (kept["type"] != "").all()  # etiketler doğru maddeye yazılır
    assert (summary["items"], summary["filtered"], summary["unlabelled"], summary["calls"]) == (10, 3, 0, 1)


def test_item_without_a_heading_is_filtered_by_the_keyword_list(tmp_path):
    from vela.causal import prefilter

    model = Model()
    summary = _run(tmp_path, model, text=_pages(SPORT_DAYS), today=date(2008, 9, 20))  # sadece başlıksız eski sayfa
    assert len(LINE.findall(model.prompts[0])) == 4 and "Federer" not in model.prompts[0]
    # cümlede sadece spor ve kültür-sanat kalıpları aranır: "weather forecast*" kalıbı kasırga haberini elemesin
    assert prefilter.category("Weather forecasters warn that Hurricane Ike will reach Texas.") == "hava"
    assert "Weather forecasters warn" in model.prompts[0]
    rows = wiki_log.read(tmp_path)
    assert list(rows["model"] == prefilter.MARK) == [False, False, False, True, False] and summary["filtered"] == 1


def test_batch_path_filters_the_same_items_and_writes_the_answer_to_the_items_that_were_asked(tmp_path, monkeypatch):
    from vela.causal import prefilter

    jobs = Jobs()
    sent = _submit(tmp_path, jobs, text=_pages(SPORT_DAYS), start=date(2024, 3, 22))
    (requests,) = jobs.sent.values()
    assert sent["requests"] == 1 and len(LINE.findall(requests[0][1])) == 7 and "Grand Prix" not in requests[0][1]
    jobs.finish("batches/is-1")
    got = wiki_log.collect(tmp_path, jobs, text=_pages(SPORT_DAYS))
    assert (got["items"], got["filtered"], got["unlabelled"], got["failed_groups"]) == (10, 3, 0, 0)
    rows = wiki_log.read(tmp_path)
    assert list(rows[rows["model"] == prefilter.MARK]["category"]) == ["Sports", "Sports", "Arts and culture"]
    assert list(rows[rows["model"] != prefilter.MARK]["type"])[-1] == "sirket:iflas"
    # kural dosyası gönderimle toplama arasında değişse de parası ödenmiş cevap atılmaz: hangi maddelerin sorulmadığı iş
    # listesinde durur, etiketler gönderilen maddelere yazılır
    other, later = tmp_path / "degisen", Jobs()
    _submit(other, later, text=_pages(SPORT_DAYS), start=date(2024, 3, 22))
    assert wiki_log.read_jobs(other)["jobs"][0]["groups"][0]["skipped"] == [6, 7, 8]
    later.finish("batches/is-1")
    monkeypatch.setattr(prefilter, "heading", lambda name, **options: "")
    changed = wiki_log.collect(other, later, text=_pages(SPORT_DAYS))
    assert (changed["items"], changed["filtered"], changed["unlabelled"], changed["failed_groups"]) == (10, 3, 0, 0)
    assert list(wiki_log.read(other)[lambda rows: rows["model"] != prefilter.MARK]["type"])[-1] == "sirket:iflas"


def test_day_whose_items_are_all_filtered_needs_no_model_call_and_is_not_sent_as_a_batch_request(tmp_path):
    from vela.causal import prefilter

    pages, model = _pages({date(2024, 3, 21): ONLY_SPORT}), Model()
    jobs = Jobs()
    sent = _submit(tmp_path / "batch", jobs, text=pages, start=date(2024, 3, 21))
    assert (sent["jobs"], sent["requests"], sent["unasked_days"], sent["error"]) == (0, 0, 1, "") and jobs.sent == {}
    assert wiki_log.read_jobs(tmp_path / "batch")["jobs"] == []  # gün bekler: eşzamanlı çalışma modelsiz yazar
    summary = _run(tmp_path, model, text=pages, start=date(2024, 3, 21))
    assert model.prompts == [] and (summary["days"], summary["items"], summary["filtered"], summary["calls"]) == (1, 1, 1, 0)
    assert list(wiki_log.read(tmp_path)["model"]) == [prefilter.MARK]


def test_main_does_nothing_when_the_filter_rules_cannot_be_read(tmp_path, monkeypatch, capsys):
    from vela.causal import prefilter

    def broken(path=None):
        raise ValueError("on_filtre.csv satır 3: geçersiz kural")

    called = []
    monkeypatch.setattr(prefilter, "load", broken)
    monkeypatch.setattr("vela.research.keys.load_keys", lambda *a, **k: called.append("anahtar") or {"free": "a", "paid": ""})
    monkeypatch.setattr(wiki_log, "collect", lambda *a, **k: called.append("topla"))
    monkeypatch.setattr(wiki_log, "update", lambda *a, **k: called.append("sor"))
    # filtresiz sormak geri alınamayan harcamadır, toplanan cevap da kaymış numarayla yazılamaz: iş bir şey yapmadan kırmızı biter
    kayit = tmp_path / "wiki"
    assert wiki_log.main(["--klasor", str(kayit), "--batch"]) == 1
    assert wiki_log.main(["--klasor", str(kayit)]) == 1
    assert called == [] and "on_filtre.csv" in capsys.readouterr().out and not kayit.exists()


# --- G-818 (Yağız 18.12): nadir türler ikinci kez sorulur; iki cevap uyuşmazsa tür "belirsiz" ----------------------------------


class Rounds:
    """Sahte model: her çağrıda sıradaki sözlüğü kullanır (cümledeki kelime → tür; yoksa "diger"; tür None ise o
    maddeye satır dönmez); sözlük yerine hata verilmişse o çağrı hata verir."""

    model = "gemini-test"

    def __init__(self, *rounds):
        self.prompts, self.rounds = [], rounds

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        kinds = self.rounds[min(len(self.prompts), len(self.rounds)) - 1]
        if isinstance(kinds, Exception):
            raise kinds
        found = [(int(number), next((kind for word, kind in kinds.items() if word in sentence), events.OTHER))
                 for number, _, _, sentence in LINE.findall(prompt)]
        return json.dumps([{"n": number, "region": "dunya", "important": False, "type": kind}
                           for number, kind in found if kind is not None])


def test_items_with_a_rare_type_are_asked_twice_and_a_different_second_answer_is_stored_as_unsure(tmp_path):
    model = Rounds({"prime minister": "siyaset:hukumet", "bankruptcy": "finans:banka", "airstrike": "jeopolitik:catisma"},
                   {"prime minister": "siyaset:hukumet", "bankruptcy": "sirket:iflas"})
    summary = _run(tmp_path, model)
    assert len(model.prompts) == 2 and summary["calls"] == 1 and summary["failed"] == 0
    second = [sentence for _, _, _, sentence in LINE.findall(model.prompts[1])]
    assert len(second) == 2 and "Lehman Brothers" in second[0] and "Somchai Wongsawat" in second[1]  # sadece nadir tür alanlar
    rows = wiki_log.read(tmp_path)
    kinds = {word: rows.loc[rows["text"].str.contains(word), "type"].item() for word in ("Lehman", "Somchai", "airstrike")}
    assert kinds == {"Lehman": events.UNSURE, "Somchai": "siyaset:hukumet", "airstrike": "jeopolitik:catisma"}
    assert summary["unsure"] == 1 and summary["unlabelled"] == 0
    assert set(rows["prompt_version"]) == {wiki_log.PROMPT_VERSION} and set(rows["model"]) == {"gemini-test"}
    plain = Rounds({"airstrike": "jeopolitik:catisma"})  # nadir tür alan madde yok: ek istek gitmez
    _run(tmp_path / "ikinci", plain)
    assert len(plain.prompts) == 1


def test_days_are_not_written_when_the_second_question_fails(tmp_path):
    model = Rounds({"prime minister": "siyaset:hukumet"}, RuntimeError("model yok"))
    summary = _run(tmp_path, model)
    assert summary["failed"] == 1 and summary["days"] == 0 and summary["pending_days"] == 2
    assert "model yok" in summary["error"] and wiki_log.read_manifest(tmp_path)["files"] == {}
    again = _run(tmp_path, Rounds({"prime minister": "siyaset:hukumet"}))  # sonraki çalışma günleri yeniden sorar
    assert again["days"] == 2 and again["unsure"] == 0


def test_item_missing_from_the_second_answer_is_not_stored_as_unsure(tmp_path):
    model = Rounds({"prime minister": "siyaset:hukumet", "bankruptcy": "finans:banka"},
                   {"prime minister": "siyaset:hukumet", "bankruptcy": None})  # ikinci cevapta Lehman satırı yok
    summary = _run(tmp_path, model)
    assert summary["failed"] == 1 and summary["days"] == 0 and summary["unsure"] == 0  # çelişki yok: gün yeniden sorulur
    assert "ikinci" in summary["error"] and wiki_log.read_manifest(tmp_path)["files"] == {}


# --- G-825 (Yağız 18.12): batch yolunda nadir türlerin ikinci sorusu aynı akışın devamıdır -----------------------------------

RARE = {"prime minister": "siyaset:hukumet", "bankruptcy": "finans:banka", "airstrike": "jeopolitik:catisma"}


def _no_pages(title):
    raise AssertionError(f"ikinci turda sayfa okunmaz: {title}")


def _first_round(tmp_path):
    """İlk tur toplandı: 2008 gününde iki madde nadir tür aldı (Lehman → banka, Somchai → hükümet)."""
    jobs = Jobs()
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-1", model=Rounds(RARE))
    return jobs, wiki_log.collect(tmp_path, jobs, text=_pages())


def _kinds(tmp_path):
    rows = wiki_log.read(tmp_path)
    return {word: rows.loc[rows["text"].str.contains(word), "type"].item() for word in ("Lehman", "Somchai", "airstrike")}


def _second_sent(jobs, name):
    return [[sentence.split()[0] for _, _, _, sentence in LINE.findall(prompt)] for _, prompt, _ in jobs.sent[name]]


def test_rare_items_of_a_collected_day_are_unsure_until_confirmed_and_go_out_as_a_second_round_job(tmp_path):
    jobs, got = _first_round(tmp_path)
    assert (got["days"], got["items"], got["second"]) == (2, 9, 2)  # gün ilk cevapla yazıldı; iki madde onay bekliyor
    assert _kinds(tmp_path) == {"Lehman": events.UNSURE, "Somchai": events.UNSURE, "airstrike": "jeopolitik:catisma"}
    assert wiki_log.read_jobs(tmp_path)["second"] == {"2008-09-15": {"0": "finans:banka", "2": "siyaset:hukumet"}}
    sent = _submit(tmp_path, jobs)  # aynı çalışmanın gönderim adımı: elle ayrı adım yok
    assert (sent["jobs"], sent["names"], sent["second_items"], sent["days"]) == (1, ["batches/is-2"], 2, 0)
    assert _second_sent(jobs, "batches/is-2") == [["Lehman", "2008"]]  # tek istek, yalnız o iki madde (Somchai maddesi "2008 Thai…")
    (job,) = wiki_log.read_jobs(tmp_path)["jobs"]
    assert job["round"] == 2 and job["groups"] == [{"key": "s0", "days": [], "items": [["2008-09-15", "0"], ["2008-09-15", "2"]]}]
    again = _submit(tmp_path, jobs)  # cevabı beklenen ikinci tur yeniden gönderilmez
    assert again["jobs"] == 0 and again["second_pending"] == 2 and len(jobs.sent) == 2
    model = Model()  # eşzamanlı çalışma kayıttaki günü yeniden sormaz
    assert _run(tmp_path, model)["calls"] == 0 and model.prompts == []


def test_second_round_answer_confirms_the_type_or_leaves_the_item_unsure_and_other_rows_do_not_change(tmp_path):
    jobs, _ = _first_round(tmp_path)
    _submit(tmp_path, jobs)
    before = wiki_log.read(tmp_path)
    jobs.finish("batches/is-2", model=Rounds({"prime minister": "siyaset:hukumet", "bankruptcy": "sirket:iflas"}))
    used: list = []
    got = wiki_log.collect(tmp_path, jobs, text=_no_pages, used=used)
    assert (got["jobs"], got["confirmed"], got["unsure"], got["second"]) == (1, 1, 1, 0) and got["failed_groups"] == 0
    assert _kinds(tmp_path) == {"Lehman": events.UNSURE, "Somchai": "siyaset:hukumet", "airstrike": "jeopolitik:catisma"}
    after = wiki_log.read(tmp_path)  # özeti listeyle tutuyor; gün yerinde yeniden yazıldı
    changed = before["type"] != after["type"]
    assert changed.sum() == 1 and after.drop(columns="type").equals(before.drop(columns="type"))
    state = wiki_log.read_jobs(tmp_path)
    assert state["jobs"] == [] and state["second"] == {} and len(used) == 1  # ikinci turun cevabı da deftere girer
    assert _submit(tmp_path, jobs)["jobs"] == 0 and len(jobs.sent) == 2  # üçüncü kez sorulmaz


def test_item_missing_from_the_second_round_answer_stays_pending_and_only_it_is_sent_again(tmp_path):
    jobs, _ = _first_round(tmp_path)
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-2", model=Rounds({"prime minister": "siyaset:hukumet", "bankruptcy": None}))
    got = wiki_log.collect(tmp_path, jobs, text=_no_pages)
    assert (got["confirmed"], got["unsure"], got["second"]) == (1, 0, 1)  # cevap yok: çelişki de yok
    assert _kinds(tmp_path)["Lehman"] == events.UNSURE and _kinds(tmp_path)["Somchai"] == "siyaset:hukumet"
    assert wiki_log.read_jobs(tmp_path)["tries"] == {"2:2008-09-15": 1}  # sonsuza dek yeniden gönderilmesin
    sent = _submit(tmp_path, jobs)
    assert sent["second_items"] == 1 and _second_sent(jobs, "batches/is-3") == [["Lehman"]]
    jobs.finish("batches/is-3", model=Rounds({"bankruptcy": "finans:banka"}))
    got = wiki_log.collect(tmp_path, jobs, text=_no_pages)
    assert got["confirmed"] == 1 and _kinds(tmp_path)["Lehman"] == "finans:banka"
    assert wiki_log.read_jobs(tmp_path) == {"jobs": [], "tries": {}, "second": {}}  # çözülünce sayaç da silinir


def test_second_round_without_a_usable_answer_is_sent_again_a_limited_number_of_times(tmp_path):
    jobs, _ = _first_round(tmp_path)
    for number in (2, 3):
        assert _submit(tmp_path, jobs)["second_items"] == 2
        jobs.finish(f"batches/is-{number}", spoil={"s0"})
        got = wiki_log.collect(tmp_path, jobs, text=_no_pages)
        assert got["failed_groups"] == 1 and got["second"] == 2 and "ikinci tur" in got["error"]
    stuck = _submit(tmp_path, jobs)  # iki kez cevapsız: kendiliğinden üçüncü kez gönderilmez, iş kırmızı
    assert (stuck["jobs"], stuck["stuck_days"], stuck["second_pending"]) == (0, 1, 2) and len(jobs.sent) == 3
    assert _kinds(tmp_path)["Lehman"] == events.UNSURE  # onaylanmamış nadir tür kayda hiç girmez


def test_day_split_over_two_requests_of_one_second_round_job_is_counted_once_when_it_gets_no_answer(tmp_path, monkeypatch):
    jobs, _ = _first_round(tmp_path)
    monkeypatch.setattr(wiki_log, "BATCH", 1)  # günün iki maddesi aynı işin iki ayrı isteğine düşer
    assert _submit(tmp_path, jobs)["requests"] == 2
    jobs.finish("batches/is-2", spoil={"s0", "s1"})
    assert wiki_log.collect(tmp_path, jobs, text=_no_pages)["failed_groups"] == 2
    assert wiki_log.read_jobs(tmp_path)["tries"] == {"2:2008-09-15": 1}  # tek iş tek deneme: gün hemen takılmaz
    again = _submit(tmp_path, jobs)
    assert (again["second_items"], again["stuck_days"]) == (2, 0)


def test_dead_second_round_job_is_sent_again_without_counting_against_the_day(tmp_path):
    jobs, _ = _first_round(tmp_path)
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-2", state="JOB_STATE_EXPIRED", skip={"s0"})
    got = wiki_log.collect(tmp_path, jobs, text=_no_pages)
    assert got["dead"] == ["batches/is-2 (JOB_STATE_EXPIRED)"] and got["second"] == 2 and got["failed_groups"] == 0
    assert wiki_log.read_jobs(tmp_path)["tries"] == {}
    assert _submit(tmp_path, jobs)["second_items"] == 2 and len(jobs.sent) == 3


def test_second_round_collected_twice_after_an_interruption_gives_the_same_record(tmp_path):
    jobs, _ = _first_round(tmp_path)
    _submit(tmp_path, jobs)
    jobs.finish("batches/is-2", model=Rounds({"prime minister": "siyaset:hukumet", "bankruptcy": "sirket:iflas"}))
    listed = (tmp_path / wiki_log.JOBS_FILE).read_text(encoding="utf-8")
    wiki_log.collect(tmp_path, jobs, text=_no_pages)
    first = wiki_log.read(tmp_path)
    (tmp_path / wiki_log.JOBS_FILE).write_text(listed, encoding="utf-8")  # kayıt yazıldı, iş listesi yazılamadan kesildi
    wiki_log.collect(tmp_path, jobs, text=_no_pages)
    assert wiki_log.read(tmp_path).equals(first) and wiki_log.read_jobs(tmp_path)["second"] == {}


# --- G-819: kaynak sayısı kuralı Wikipedia kaydına uygulanmaz (tek kaynak; orada tür ve bölge kullanılır, G-798) ---


def test_organisation_count_rule_is_not_applied_to_the_wikipedia_record():
    from vela.causal import headline_archive

    assert "orgs" in headline_archive.COLUMNS and "orgs" not in wiki_log.COLUMNS
