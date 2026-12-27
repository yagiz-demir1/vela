"""G-817: sabit test setiyle tür doğruluğu ölçümü. Model sahte; setteki başlık ve cümleler uydurmadır (gerçek set
gizli depodadır)."""

import json
import re

import pandas as pd
import pytest

from vela.causal import accuracy, headline_log, wiki_log

LINE = re.compile(r"^(\d+)\. \[[^\]]*\] (.*)$", re.MULTILINE)
HEADLINES = [  # id, date, source, title, expected, also, surum4
    ("h1", "2026-12-13", "Örnek Ajans", "Devlet Örnek Bank'a el koydu", "finans:banka", "", "finans:banka"),
    ("h2", "2026-12-13", "Örnek Ajans", "Merkez bankasının zorunlu karşılığı artırması bekleniyor", "diger",
     "politika:merkez_bankasi", "politika:merkez_bankasi"),
    ("h3", "2026-12-14", "Example Wire", "State of emergency lifted in Examplestan", "diger", "", "siyaset:darbe"),
    ("h4", "2026-12-14", "Example Wire", "Explosion at Examplestan refinery", "afet:kaza", "", "enerji:arz"),
]
ITEMS = [  # id, date, category, topics, text, expected, also
    ("w1", "2008-09-15", "", "", "Example Brothers files for bankruptcy.", "sirket:iflas", ""),
    ("w2", "2016-07-15", "Armed conflicts and attacks", "", "A coup attempt begins in Examplestan.", "siyaset:darbe", ""),
    ("w3", "2020-03-09", "Business and economy", "", "Examplestan defaults on its eurobond.", "finans:temerrut",
     "diger"),
]
GOOD = {"el koydu": "finans:banka", "bekleniyor": "diger", "lifted": "diger", "Explosion": "afet:kaza",
        "bankruptcy": "sirket:iflas", "coup": "siyaset:darbe", "defaults": "finans:temerrut"}


class Model:
    """Sahte model: istemdeki her numaralı satıra, içinde geçen kelimeye göre tür verir; kelime yoksa satırı atlar."""

    model = "sahte-model"

    def __init__(self, kinds=GOOD):
        self.prompts, self.kinds = [], kinds

    def __call__(self, prompt, schema=None):
        self.prompts.append(prompt)
        lines = LINE.findall(prompt.split("Olay türleri")[0])
        found = [(int(number), next((kind for word, kind in self.kinds.items() if word in text), None))
                 for number, text in lines]
        return json.dumps([{"n": number, "type": kind, "region": "dunya", "important": False, "summary": "",
                            "event": ""} for number, kind in found if kind])


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "test-seti"
    root.mkdir()
    pd.DataFrame(HEADLINES, columns=["id", "date", "source", "title", "expected", "also", "surum4"]).assign(
        url="https://example.com/haber").to_csv(root / "haber.csv", index=False)
    pd.DataFrame(ITEMS, columns=["id", "date", "category", "topics", "text", "expected", "also"]).to_csv(
        root / "wiki.csv", index=False)
    return root


def test_score_counts_exact_and_accepted_answers_and_lists_the_most_confused_pairs(folder):
    frame = accuracy.load(folder / "haber.csv")
    got = accuracy.score(frame, {"h1": "finans:banka", "h2": "politika:merkez_bankasi", "h3": "siyaset:darbe"})
    assert (got["rows"], got["exact"], got["accepted"], got["unlabelled"]) == (4, 1, 2, 1)
    assert got["share"] == 0.5
    assert got["confused"] == [{"expected": "diger", "got": "siyaset:darbe", "count": 1},
                               {"expected": "afet:kaza", "got": "", "count": 1}]


def test_stored_version_is_scored_from_its_column_without_a_model(folder):
    result = accuracy.measure(folder, "haber")
    assert result["set"] == "haber" and result["rows"] == 4 and "measured" not in result and result["ok"] is True
    old = result["stored"]["4"]
    assert (old["exact"], old["accepted"]) == (1, 2)
    assert {"expected": "afet:kaza", "got": "enerji:arz", "count": 1} in old["confused"]


def test_headlines_are_asked_with_the_scan_prompt_and_scored(folder):
    model = Model()
    result = accuracy.measure(folder, "haber", model)
    assert model.prompts[0].startswith("Bugün 2026-12-14.")  # setin son günü: istem sabit
    assert len(model.prompts) == 2 and "Devlet Örnek Bank" in model.prompts[1]  # nadir tür ikinci kez sorulur (G-818)
    assert "3. [2026-12-14, Example Wire] State of emergency lifted in Examplestan" in model.prompts[0]
    measured = result["measured"]
    assert measured["prompt_version"] == headline_log.PROMPT_VERSION and measured["model"] == "sahte-model"
    assert (measured["exact"], measured["accepted"], measured["unlabelled"]) == (4, 4, 0)
    assert measured["confused"] == [] and result["ok"] is True


def test_headline_measurement_fails_when_the_second_question_gets_no_answer(folder):
    class Once(Model):  # G-818: ilk istek cevaplanır, nadir türün ikinci sorusu hata verir
        def __call__(self, prompt, schema=None):
            if self.prompts:
                raise RuntimeError("model yok")
            return super().__call__(prompt, schema)

    with pytest.raises(ValueError, match="ikinci soru"):  # tek cevapla ölçüm, kayıttaki kuralı ölçmez
        accuracy.measure(folder, "haber", Once())


def test_wikipedia_items_are_asked_with_the_record_prompt_and_scored(folder):
    model = Model({**GOOD, "defaults": "diger"})
    result = accuracy.measure(folder, "wiki", model)
    assert "2. [2016-07-15, Armed conflicts and attacks] A coup attempt begins in Examplestan." in model.prompts[0]
    assert "1. [2008-09-15, -] Example Brothers" in model.prompts[0]
    measured = result["measured"]
    assert measured["prompt_version"] == wiki_log.PROMPT_VERSION and result["stored"] == {}
    assert (measured["rows"], measured["exact"], measured["accepted"]) == (3, 2, 3)


def test_new_version_below_the_stored_old_version_is_not_ok(folder, monkeypatch):
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "5")
    worse = accuracy.measure(folder, "haber", Model({"el koydu": "finans:banka"}))  # 1 doğru; eski sürüm 2 doğru
    assert worse["ok"] is False and worse["measured"]["accepted"] == 1
    assert worse["best_earlier"] == {"prompt_version": "4", "accepted": 2, "share": 0.5}
    equal = accuracy.measure(folder, "haber", Model({"el koydu": "finans:banka", "bekleniyor": "diger"}))
    assert equal["ok"] is True and equal["measured"]["accepted"] == 2


def test_each_measurement_is_kept_and_later_versions_are_compared_with_the_best_earlier_one(folder, tmp_path, monkeypatch):
    results = tmp_path / "kayit" / accuracy.RESULTS_FILE
    monkeypatch.setattr(wiki_log, "PROMPT_VERSION", "1")
    first = accuracy.measure(folder, "wiki", Model(), results=results, stamp="2026-12-19T03:00:00Z")
    assert first["ok"] is True and "best_earlier" not in first
    again = accuracy.measure(folder, "wiki", Model({"coup": "siyaset:darbe"}), results=results,
                             stamp="2026-12-19T04:00:00Z")
    assert again["ok"] is True  # aynı sürümün yeni ölçümü kendisiyle karşılaştırılmaz
    monkeypatch.setattr(wiki_log, "PROMPT_VERSION", "2")
    worse = accuracy.measure(folder, "wiki", Model({"coup": "siyaset:darbe", "bankruptcy": "sirket:iflas"}),
                             results=results, stamp="2026-12-20T03:00:00Z")
    assert worse["ok"] is False and worse["best_earlier"] == {"prompt_version": "1", "accepted": 3, "share": 1.0}
    kept = pd.read_csv(results, dtype=str)
    assert list(kept["prompt_version"]) == ["1", "1", "2"] and list(kept["accepted"]) == ["3", "1", "2"]
    assert list(kept.columns) == list(accuracy.RESULT_COLUMNS) and set(kept["model"]) == {"sahte-model"}


def test_earlier_results_are_not_compared_after_a_label_is_corrected(folder, tmp_path, monkeypatch):
    results = tmp_path / accuracy.RESULTS_FILE
    monkeypatch.setattr(wiki_log, "PROMPT_VERSION", "1")
    accuracy.measure(folder, "wiki", Model(), results=results, stamp="2026-12-19T03:00:00Z")
    frame = pd.read_csv(folder / "wiki.csv", dtype=str, keep_default_na=False)
    frame.loc[frame["id"] == "w3", "also"] = ""
    frame.to_csv(folder / "wiki.csv", index=False)
    monkeypatch.setattr(wiki_log, "PROMPT_VERSION", "2")
    result = accuracy.measure(folder, "wiki", Model({"coup": "siyaset:darbe"}), results=results,
                              stamp="2026-12-20T03:00:00Z")
    assert result["ok"] is True and "best_earlier" not in result


def test_codes_of_the_set_that_the_catalog_lacks_are_reported(folder):
    frame = pd.read_csv(folder / "haber.csv", dtype=str, keep_default_na=False)
    frame.loc[frame["id"] == "h4", ["expected", "also"]] = ["uydurma:kod", "afet:kaza|baska:kod"]
    frame.to_csv(folder / "haber.csv", index=False)
    assert accuracy.measure(folder, "haber")["unknown"] == ["baska:kod", "uydurma:kod"]


@pytest.mark.parametrize("change", [{"id": "h1"}, {"expected": ""}])
def test_set_with_a_repeated_id_or_an_unlabelled_row_is_rejected(folder, change):
    frame = pd.read_csv(folder / "haber.csv", dtype=str, keep_default_na=False)
    for column, value in change.items():
        frame.loc[frame["id"] == "h4", column] = value
    frame.to_csv(folder / "haber.csv", index=False)
    with pytest.raises(ValueError, match="haber.csv"):
        accuracy.load(folder / "haber.csv")


def _proposer(monkeypatch, kinds):
    class Proposer(Model):
        tokens = {"a": {"model": "sahte-model", "paid": True, "requests": 2, "input": 900, "output": 100,
                        "thoughts": 50, "tier": "flex"}}

        def __init__(self, keys, **options):
            super().__init__(kinds)
            Proposer.options = options

        def ask(self, prompt, schema=None):
            return self(prompt, schema)

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", Proposer)
    return Proposer


def test_main_exits_1_when_a_set_is_below_its_best_earlier_version_and_writes_results_and_spend(
        folder, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(headline_log, "PROMPT_VERSION", "5")
    proposer = _proposer(monkeypatch, {**GOOD, "bekleniyor": "faiz_artis:USD", "lifted": "siyaset:darbe",
                                       "Explosion": "enerji:arz"})
    kayit = tmp_path / "kayit"
    code = accuracy.main(["--set", str(folder), "--kayit", str(kayit)])
    out = json.loads(capsys.readouterr().out)
    assert code == 1 and [item["set"] for item in out["sets"]] == ["haber", "wiki"]
    assert [item["ok"] for item in out["sets"]] == [False, True]  # başlıklarda 1 doğru (eski sürüm 2); Wikipedia tam
    # G-1658: Standart katman (Flex üç denemede ölçümü bitiremedi) ve tek model (başka modelin ölçümü karşılaştırılamaz)
    assert proposer.options.get("tier") is None and proposer.options["paid_fallback"] is False
    assert proposer.options["models"] == ["gemini-3.8-flash"]
    assert list(pd.read_csv(kayit / accuracy.RESULTS_FILE, dtype=str)["set"]) == ["haber", "wiki"]
    ledger = pd.read_csv(kayit / "haber-harcama.csv", dtype=str)
    assert list(ledger["job"]) == ["dogruluk"] and list(ledger["requests"]) == ["2"] and out["tokens"]["requests"] == 2


def test_main_with_the_old_flag_scores_stored_versions_only(folder, monkeypatch, capsys):
    def no_model(*args, **kwargs):
        raise AssertionError("model çağrılmamalı")

    monkeypatch.setattr("vela.research.gemini.GeminiProposer", no_model)
    assert accuracy.main(["--set", str(folder), "--eski"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["sets"][0]["stored"]["4"]["accepted"] == 2 and "measured" not in out["sets"][0]


def test_main_without_a_key_prints_the_stored_versions_and_exits_2(folder, monkeypatch, capsys):
    monkeypatch.setattr("vela.research.keys.load_keys", lambda: {"free": None, "paid": None})
    assert accuracy.main(["--set", str(folder), "--tur", "haber"]) == 2
    out = json.loads(capsys.readouterr().out.split("\n", 1)[1])
    assert [item["set"] for item in out["sets"]] == ["haber"] and "measured" not in out["sets"][0]
