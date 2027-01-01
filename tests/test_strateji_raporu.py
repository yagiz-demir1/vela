"""G-2023: programın yazdığı strateji raporu: sonuca göre değişen kısa cümleler, yapay zekâsız."""

import itertools
import json
import subprocess

import pytest
from test_ceviri import _untranslated

from vela.research.exam_report import report
from vela.research.exam_score import score
from vela.strategies.rule_code import rules_to_code
from vela.strategies.templates import TEMPLATES, render_code
from vela.web.app import STATIC_DIR

OWN = '# Fikrim: dipten dönüş\n@strateji(ad="Dip", parametreler={"n": 9})\ndef dip(f, g, p):\n    return g.rsi(p.n) < 30, g.sma(p.n) < f.close\n'
RESULT = {"metrics": {"max_drawdown": -0.2, "trades": 46}, "benchmark": {"max_drawdown": -0.4}, "cost": {"excess_at_double": 0.1},
          "without_best": {"total_return": 0.3}, "details": {"exposure": 0.62}}
SANS = {"gecti": {"status": "gecti", "p": 0.031, "trials": 640, "lookahead": []},
        "kaldi": {"status": "kaldi", "p": 0.38, "trials": 640, "lookahead": []},
        "ayni": {"status": "kaldi", "p": None, "trials": 640, "lookahead": []},
        "ileri": {"status": "kaldi", "p": 0.01, "trials": 640, "lookahead": ["2020-01-02"]}}
PARAMETRE = {"gecti": {"status": "gecti", "score": 78, "sharpe": 0.8}, "orta": {"status": "orta", "score": 55, "sharpe": 0.8}, "kaldi": {"status": "kaldi", "score": 20, "sharpe": 0.8},
             "eksi": {"status": "kaldi", "score": 0, "sharpe": -0.2}, "seyrek": {"status": "kaldi", "score": 0, "sharpe": None},
             "geride": {"status": "kaldi", "score": 95, "sharpe": 0.1, "beats": {"own": False, "near": 8, "of": 8}},
             "yalniz": {"status": "kaldi", "score": 80, "sharpe": 0.8, "beats": {"own": True, "near": 3, "of": 8}},
             "yok": {"status": "yok", "score": None}, "hata": {"status": "yok", "error": "veri yok"}}
CAPRAZ = {name: {"status": status, "summary": {"verdict": verdict, "beat": beat, "tested": tested, "share": beat / tested}}
          for name, status, verdict, beat, tested in (("gecti", "gecti", "yayiliyor", 131, 201), ("kaldi", "kaldi", "karisik", 95, 201),
                                                      ("geride", "kaldi", "geride", 20, 201), ("az", "yok", "az", 2, 3))}
CAPRAZ["sans"] = {"status": "kaldi", "summary": {"verdict": "karisik", "beat": 150, "tested": 201, "share": 150 / 201, "edge": 0.02, "chance": 0.21}}
CAPRAZ["bos"] = {"status": "yok", "summary": {"verdict": "az", "beat": 0, "tested": 0, "share": None}}
SHARPE = {"metrics": {"sharpe": 1.12}, "benchmark": {"sharpe": 0.94}, "finalists": 7}
FINAL = {"gecti": {"status": "gecti", "adjusted_p": 0.03, **SHARPE}, "orta": {"status": "orta", "adjusted_p": 0.35, **SHARPE},
         "olculmedi": {"status": "orta", "adjusted_p": None, **SHARPE}, "kaldi": {"status": "kaldi", "adjusted_p": 0.9, **SHARPE},
         "acilmadi": {"status": "acilmadi", "reason": ["sans"]}}


def _translations(texts):
    """Sayfadaki çevirmenin İngilizce ve Almanca karşılıkları."""
    script = """
import { readFileSync } from 'node:fs';
const [language, root, texts] = process.argv.slice(1);
globalThis.localStorage = { getItem: (key) => (key === 'vela.dil' ? language : null), setItem() {} };
const { loadDictionary, t } = await import(`file://${root}/js/i18n.js`);
loadDictionary(JSON.parse(readFileSync(`${root}/i18n/${language}.json`, 'utf8')));
console.log(JSON.stringify(JSON.parse(texts).map((text) => t(text))));
"""
    return [new for language in ("en", "de") for new in json.loads(subprocess.run(
        ["node", "--input-type=module", "-e", script, language, STATIC_DIR.as_posix(), json.dumps(texts)],
        check=True, capture_output=True, text=True, encoding="utf-8").stdout)]


def written(sans="gecti", parametre="gecti", capraz="gecti", final="gecti", result=RESULT, code=OWN):
    steps = {"sans": SANS[sans], "parametre": PARAMETRE[parametre], "capraz": CAPRAZ[capraz], "final": FINAL[final]}
    parts = report(code, steps, result, score(steps, result))
    assert [part["key"] for part in parts] == ["ne", "sonuc", "guclu", "zayif", "sonraki"]
    return {part["key"]: " ".join(line["text"] for line in part["lines"]) for part in parts}


def test_passed_strategy():
    text = written(final="orta")
    assert "78 / 100" in text["sonuc"] and "Geçtiği adımlar: Şans · Parametre · Çapraz" in text["sonuc"]
    assert "Final sınırda" in text["sonuc"] and "7 aday" in text["sonuc"] and "%35" in text["sonuc"]
    assert "Komşu ayarlarda da" in text["guclu"] and "Final dönemindeki üstünlük" in text["zayif"]
    assert "sanal takibe al" in text["sonraki"]
    assert text == written(final="orta")  # aynı sonuç hep aynı rapor


def test_only_a_passed_final_is_called_confirmed():
    """G-2192: araştırma sonucu en çok "Aday"dır."""
    candidate, confirmed = "Durumu: Aday. Doğrulanmış sayılması için finali de geçmesi gerekir.", "Durumu: Doğrulandı."
    for sans, capraz, final, expected in (("gecti", "gecti", "gecti", confirmed), ("gecti", "gecti", "orta", candidate),
                                          ("gecti", "gecti", "olculmedi", candidate), ("gecti", "kaldi", "acilmadi", candidate),
                                          ("gecti", "gecti", "kaldi", None), ("kaldi", "gecti", "acilmadi", None)):
        text = written(sans=sans, capraz=capraz, final=final)["sonuc"]
        assert [name for name in (candidate, confirmed) if name in text] == ([expected] if expected else []), (sans, capraz, final)
    assert _untranslated([candidate, confirmed]) == []


def test_unopened_final_is_written_next_to_the_score():
    """G-2144: puan hep 100 üzerindendir; final açılmadıysa yanında yazar."""
    assert "Puanı 66 / 100, final açılmadı." in written(final="acilmadi")["sonuc"]
    assert "açılmadı" not in written(final="kaldi")["sonuc"] and "50 / 100" in written(final="kaldi")["sonuc"]


def test_setting_that_does_not_beat_buy_and_hold_says_so():
    """G-2145: kararlı ama al-tut'un gerisinde kalan ayar."""
    own, near = written(parametre="geride", final="acilmadi"), written(parametre="yalniz", final="acilmadi")
    assert "kendi ayarın riske göre al-tut'u geçemedi" in own["sonuc"] and "Kendi ayarı riske göre" in own["zayif"]
    assert "yarısından azı" in near["sonuc"] and "Komşu ayarların çoğu" in near["zayif"]
    assert _untranslated([
        "Parametre adımından kaldı: kendi ayarın riske göre al-tut'u geçemedi.", own["zayif"],
        "Parametre adımından kaldı: komşu ayarların yarısından azı riske göre al-tut'u geçti.", near["zayif"]]) == []


def test_failed_strategy_says_why():
    text = written(sans="kaldi", final="acilmadi")
    assert "Şans testinden kaldı" in text["sonuc"] and "%38" in text["sonuc"] and "Bu testte final açılmadı" in text["sonuc"]
    assert "şansla da çıkabilecek" in text["zayif"] and "ayarlamaya devam etme" in text["sonraki"]
    assert "ileriki veriyi" in written(sans="ileri", final="acilmadi")["sonuc"]
    assert "Kodu düzelt" in written(sans="ileri", final="acilmadi")["sonraki"]
    cross = written(capraz="kaldi", final="acilmadi")
    wide = written(capraz="sans", final="acilmadi")["sonuc"]  # G-2141: yaygın ama ortak getirisi zayıf
    assert "150 tanesinde al-tut'u yendi ama ortak getirisi şanstan ayırt edilemiyor (olasılık %21)" in wide
    assert _untranslated(["Çapraz testten kaldı: 201 sembolün 150 tanesinde al-tut'u yendi ama ortak getirisi şanstan ayırt edilemiyor (olasılık %21)."]) == []
    assert "Çapraz testten kaldı: 201 sembolün 95 tanesinde al-tut'u yendi" in cross["sonuc"] and "sembollere özgü" in cross["zayif"]


def test_weak_strategy_is_not_praised_for_equally_weak_neighbours():
    """G-2103: BIST30'da Sharpe 0,10 (al-tut 0,24) olan kural için "Komşu ayarlarda da çalışıyor" ve 622 işleme "daha çok işlem" yazıyordu."""
    weak = {**RESULT, "metrics": {"max_drawdown": -0.6, "trades": 622, "sharpe": 0.10}, "benchmark": {"max_drawdown": -0.4, "sharpe": 0.24},
            "cost": {"excess_at_double": -0.1}}
    text = written(sans="kaldi", capraz="geride", final="acilmadi", result=weak)
    assert "Belirgin bir güçlü yanı yok" in text["guclu"] and "al-tut'un gerisinde" in text["guclu"] and "daha çok işlem" not in text["sonraki"]
    assert _untranslated([text["guclu"]]) == []
    good = {**weak, "metrics": {**weak["metrics"], "sharpe": 0.5, "trades": 12}}
    text = written(sans="kaldi", capraz="geride", final="acilmadi", result=good)
    assert "Komşu ayarlarda da" in text["guclu"] and "daha çok işlem" in text["sonraki"]


def test_days_in_the_market_of_a_list_are_days_with_any_position():
    listed = {**RESULT, "details": {"exposure": 0.961, "symbols": [{"symbol": "A"}, {"symbol": "B"}]}}
    assert "%96,1 kadarında en az bir sembolde pozisyondaydı" in written(result=listed)["ne"] and "sembolde" not in written()["ne"]


def test_unmeasured_steps_are_not_called_weak():
    text = written(parametre="yok")
    assert "değiştirilecek sayı yok" in text["sonuc"] and "seçilen sayılara" not in text["zayif"]
    assert "veri yok" in written(parametre="hata", final="acilmadi")["sonuc"]
    assert "Yeniden dene" in written(parametre="hata", final="acilmadi")["sonraki"]
    assert "yalnız 3 yeni sembol" in written(capraz="az", final="acilmadi")["sonuc"]
    assert "liste ekle" in written(capraz="az", final="acilmadi")["sonraki"]
    missing = {**RESULT, "cost": None, "without_best": None}
    assert "maliyet" not in written(result=missing)["zayif"]


def test_few_trades_are_a_weakness():
    few = {**RESULT, "metrics": {**RESULT["metrics"], "trades": 23}}
    assert "Yalnız 23 işlem" in written(result=few)["zayif"] and "Yalnız" not in written()["zayif"]


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda item: item["key"])
def test_ready_strategy_is_explained_without_the_numbers_it_was_not_run_with(template):
    first = template["params"][0]
    code = render_code(template["key"], {first["key"]: first["default"] * 1.2})
    line = report(code, {"sans": SANS["gecti"], "parametre": PARAMETRE["gecti"], "capraz": CAPRAZ["gecti"], "final": FINAL["gecti"]},
                  RESULT, score({"sans": SANS["gecti"], "parametre": PARAMETRE["gecti"], "capraz": CAPRAZ["gecti"],
                                 "final": FINAL["gecti"]}, RESULT))[0]["lines"][0]
    assert not line.get("own") and not any(letter.isdigit() for letter in line["text"])
    assert _untranslated([line["text"]]) == []


def test_own_strategy_is_explained_by_its_note_or_its_indicators():
    assert "# Fikrim: dipten dönüş" in written()["ne"] and "%62" in written()["ne"] and "46 işlem" in written()["ne"]
    bare = written(code=OWN.partition("\n")[2])["ne"]
    assert "rsi, sma" in bare
    price = written(code='@strateji(ad="x")\ndef x(f, g, p):\n    return f.close > f.open, f.close < f.open\n')["ne"]
    assert "hazır gösterge kullanmıyor" in price
    other = written(code="@strateji(ad='x')\ndef x(f, gost, p):\n    return gost.haftalik.sma(20) > f.close, gost.vix < 20\n")["ne"]
    assert "sma, vix" in other
    assert "# Fikrim" in written(code="# Mum: 1w\n" + OWN)["ne"] and "Mum" not in written(code="# Mum: 1w\n" + OWN)["ne"]
    close, average = {"name": "close"}, {"name": "sma", "params": {"window": 20}}
    built = rules_to_code("Kural", [{"left": close, "op": ">", "right": average}], [{"left": close, "op": "<", "right": average}])
    ne = written(code=built)["ne"]
    assert "# Giriş (ve): close" in ne and "# Çıkış (veya): close" in ne and "Kural kurucu ile" not in ne


def test_setting_that_fails_by_itself_is_not_blamed_on_its_neighbours():
    for name, why in (("eksi", "Sharpe oranı sıfırın üstünde değil"), ("seyrek", "çok az işlem yaptı")):
        text = written(parametre=name, final="acilmadi")
        assert why in text["sonuc"] and "korunan sonuç" not in text["sonuc"]
        assert "ayar biraz değişince" not in text["zayif"] and "Ayarlara daha az bağlı" not in text["sonraki"]


def test_code_that_uses_future_data_is_not_praised():
    assert "bütün adımların sonucu şişmiş" in written(sans="ileri", final="acilmadi")["guclu"]


def test_measuring_error_keeps_its_own_translation():
    errors = ["DAX40 listesinde geliştirme döneminde veri yok.", "Hiçbir sembol test edilemedi: AAPL: deneme"]
    texts = [f"Çapraz adımı ölçülemedi: {error}" for error in errors]
    assert _untranslated(texts) == []
    assert all(new.startswith(("The Cross step could not", "Der Schritt Kreuz")) for new in _translations(texts))


def test_every_sentence_is_translated():
    results = [RESULT, {**RESULT, "metrics": {"max_drawdown": -0.5, "trades": 1}}, {**RESULT, "cost": {"excess_at_double": -0.1}},
               {**RESULT, "without_best": {"total_return": -0.1}}, {**RESULT, "details": None}]
    texts = set()
    for *names, result, code in itertools.product(SANS, PARAMETRE, CAPRAZ, FINAL, results, (OWN, OWN.partition("\n")[2])):
        steps = dict(zip(("sans", "parametre", "capraz", "final"), (SANS[names[0]], PARAMETRE[names[1]], CAPRAZ[names[2]], FINAL[names[3]])))
        for part in report(code, steps, result, score(steps, result)):
            texts |= {line["text"] for line in part["lines"] if not line.get("own")}
    texts = {text.replace("veri yok", "x1") for text in texts}  # hatanın kendi çevirisi var
    texts.add("Özel bir kural; hazır gösterge kullanmıyor.")
    assert _untranslated(sorted(texts)) == []
    assert max(map(len, texts)) <= 160
