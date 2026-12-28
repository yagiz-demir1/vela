"""G-2024: bağlı yapay zekânın yazdığı strateji yorumu: neyi okur, hangi yorum reddedilir, nerede saklanır."""

import json
import sqlite3

import pytest
from test_ai_link import Assistant
from test_research_api import OWN
from test_strateji_raporu import FINAL, SANS
from test_strateji_testi import OTHERS, bench  # noqa: F401 (fikstür)

from vela.ai_link import guide, shape
from vela.research import exam_store
from vela.research.exam_comment import PARTS, given, problem

RESULT = {
    "metrics": {"total_return": 100.12044, "annual_return": 0.45032, "sharpe": 2.554, "max_drawdown": -0.24754, "trades": 108},
    "benchmark": {"total_return": 4.249, "annual_return": 0.14286, "sharpe": 0.7649, "max_drawdown": -0.63573},
    "without_best": {"count": 5, "total_return": 7.8696}, "first_date": "2012-01-02", "last_date": "2014-12-31",
    "details": {"yearly": [{"year": 2012, "strategy": 0.324, "benchmark": -0.3022}, {"year": 2013, "strategy": -0.0581, "benchmark": None}],
                "drawdowns": [{"depth": -0.247545, "peak": "2012-07-31", "trough": "2013-11-19", "recovered": None}],
                "exposure": 0.5355, "win_rate": 0.3333, "avg_hold_days": 15.52}}
STEPS = {"sans": {**SANS["gecti"], "p": 0.031},
         "parametre": {"status": "gecti", "score": 78, "params": {"n": 20}, "sharpe": 0.81,
                       "neighbours": [{"params": {"n": 16}, "sharpe": 0.66, "error": None}, {"params": {"n": 24}, "sharpe": None, "error": "hata"}]},
         "capraz": {"status": "gecti", "summary": {"tested": 201, "beat": 131, "median_excess_return": 0.146, "verdict": "yayiliyor", "chance": 0.024},
                    "lists": [{"list": "SP100", "tested": 101, "beat": 67, "median_excess_return": 0.184, "verdict": "yayiliyor"}]},
         "final": {**FINAL["orta"], "adjusted_p": 0.3571, "p": 0.0513, "finalists": 47, "first_date": "2024-11-29", "last_date": "2026-11-27",
                   "metrics": {"total_return": 0.3141, "sharpe": 1.1234}, "benchmark": {"total_return": 0.2792, "sharpe": 0.9432}}}
SCORE = {"total": 80, "raw": 80, "cap": None, "provisional": False, "parts": [
    {"key": "sans", "points": 24, "max": 30}, {"key": "capraz", "points": 21, "max": 25}, {"key": "parametre", "points": 15, "max": 15},
    {"key": "final", "points": 11, "max": 20}, {"key": "risk", "points": 9, "max": 10, "checks": {"cost": True, "drawdown": True, "best": None}}]}
CODE = '@strateji(ad="Ortalama", parametreler={"n": 200})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
SESSION = {"timeframe": "1w", "universe_name": "SP100", "universe": ["AAPL", "MSFT"], "cost_bps": 12.0,
           "assumptions": {"execution": "close", "currency": "USD", "costs": "fixed", "cash": "rate"}}
SEEN = given(CODE, STEPS, {**RESULT, "notes": ["Eski veri 1998'de başlıyor."]}, SCORE, SESSION)
GOOD = {"logic": "Fiyat 200 günlük ortalamanın üstündeyken içeride, altına inince nakitte: uzun yükselişleri yakalar.",
        "periods": "2012'de %32,4 kazandı, al-tut %30 kaybetti. En büyük düşüş %24,8: 31.07.2012 ile 2013-11-19 arasında.",
        "steps": "Şans olasılığı %3,1. 201 sembolün 131 tanesinde al-tut'u yendi. Final sınırda kaldı, 20 puanın 11 kadarını aldı.",
        "risks": "En iyi 5 işlem çıkınca getiri %787 oluyor; 108 işlemin yaklaşık üçte ikisi zararla kapandı."}


# --- Yapay zekânın gördüğü ---

def test_final_is_seen_only_as_its_result_and_points():
    assert SEEN["steps"]["final"] == {"result": "borderline", "points": 11, "max_points": 20}
    text = json.dumps(SEEN, ensure_ascii=False)
    for hidden in ("35.7", "%35", "%36", "5.1", "47", "31.4", "1.12", "27.9", "0.94", "2024", "2026"):
        assert hidden not in text, hidden
    assert "Geçtiği adımlar" in text  # programın raporunun geri kalanı durur


def test_closed_final_says_why():
    seen = given(CODE, {**STEPS, "sans": SANS["kaldi"], "final": FINAL["acilmadi"]}, RESULT, SCORE, SESSION)
    assert seen["steps"]["final"]["result"] == "not opened" and seen["steps"]["final"]["because_of"] == ["chance"]


def test_numbers_are_given_as_they_are_read():
    assert SEEN["strategy"]["total_return_percent"] == 10012 and SEEN["strategy"]["max_drawdown_percent"] == -24.8
    assert SEEN["years"]["rows"][0] == [2012, 32.4, -30.2]
    assert SEEN["steps"]["chance"]["luck_percent"] == 3.1
    assert shape.compact(SEEN) == SEEN  # yolda kısalmaz: denetim aynı sayıları arar


def test_conditions_of_the_test_are_given():
    tested = SEEN["tested_with"]
    assert (tested["candle"], tested["list"], tested["symbols"], tested["cost_bps"], tested["currency"]) == ("weekly", "SP100", 2, 12.0, "USD")
    assert SEEN["notes"] == ["Eski veri 1998'de başlıyor."]
    assert given(CODE, STEPS, RESULT, SCORE, {**SESSION, "timeframe": None})["tested_with"]["candle"] == "daily"


# --- Denetim ---

def test_comment_with_the_reports_own_numbers_is_accepted():
    assert problem(GOOD, SEEN) is None


@pytest.mark.parametrize("text", ["In 2012 it made 32% while buy and hold lost 30.2%.", "Yaklaşık %10.012 kazandı.", "It gained 10,012% in total.",
                                  "Sharpe 2,55; al-tut 0,76.", "2012-2013 arasında.", "Puanı 80 / 100.", "SP100 listesinde 101 sembol."])
def test_written_forms_of_the_same_number(text):
    assert problem({**GOOD, "periods": text}, SEEN) is None


def test_shares_in_the_code_may_be_written_as_percent():
    code = CODE.replace("f.close > g.sma(p.n)", "(f.close > g.sma(p.n) * 1.1) & (g.hv(20) < 0.025)").replace('"n": 200', '"n": 200, "pay": 0.15')
    seen = given(code, STEPS, RESULT, SCORE, SESSION)
    assert problem({**GOOD, "logic": "%15 pay ve %2,5 oynaklık sınırı."}, seen) is None
    assert problem({**GOOD, "logic": "%17,5 sınırı."}, seen)


@pytest.mark.parametrize("text, number", [("2012'de %37 kazandı.", "37"), ("Final döneminde %31,4 kazandı.", "31,4"), ("Sharpe 2,57.", "2,57"),
                                          ("2008 krizinde battı.", "2008"), ("Zirve 30.07.2012 günüydü.", "30.07.2012"), ("Dip 2013-10 ayında.", "2013-10"),
                                          ("Getiri 1.0012.000.", "1.0012.000"), ("Getiri ٣٧ oldu.", "٣٧"), ("Getiri ³⁷ oldu.", "37")])
def test_number_that_is_not_in_the_report_is_refused(text, number):
    said = problem({**GOOD, "periods": text}, SEEN)
    assert said and "periods" in said and number in said


@pytest.mark.parametrize("text", [
    "Bu hisseyi al.", "Şimdi satın alın.", "Elindekini sat!", "Yeni sinyalde almalısın.", "Güçlü bir alım fırsatı.", "Gerçek parayla kullanmanı öneririm.",
    "Pozisyonu satmanı tavsiye ederim.", "Bu strateji tavsiye edilir.", "SATIN AL.", "Alım yapın.", "Bu hisse alınmalı.", "Pozisyon satılmalı.", "Alınması gerekir.", "Satılmasında yarar var.",
    "Bu stratejiye yatırım yapın.", "Yatırım yapılmalı.",
    "You should buy this fund.", "It is a strong buy.", "Buy now.", "I recommend it.", "Sell it at once.", "Consider buying more.", "Worth investing in.",
    "Kaufen Sie jetzt.", "Man sollte verkaufen.", "Eine klare Kaufempfehlung.", "Ich empfehle diese Strategie."])
def test_advice_is_refused(text):
    said = problem({**GOOD, "risks": f"Riskleri vardır. {text}"}, SEEN)
    assert said and "risks" in said and "advice" in said


@pytest.mark.parametrize("text", [
    "Al-tut'u yendi, al ve tut daha çok düştü.", "Ortalamanın üstünde alır, altında satar.", "Alım sinyali seyrek gelir, satışlar geç kalır.",
    "Buy and hold lost more, and buy & hold fell deeper.", "The rule buys above the average and sells below it.", "It sat in cash for a year.",
    "The buy signal is late.", "Die Regel kauft über dem Durchschnitt und verkauft darunter.", "Kaufen und Halten fiel tiefer; Buy & Hold auch.",
    "Satın aldığı günler azdır.", "Buy signals come late.", "Sell signals are rare.", "Kural al sinyali üretir.", "Sat sinyali geç gelir.",
    "Geç satmanın bedeli büyüktür.", "Pozisyonun alındığı gün önemlidir.", "Alt sınıra yakın."])
def test_describing_the_rule_is_not_advice(text):
    assert problem({**GOOD, "risks": text}, SEEN) is None


# --- Kayıt ---

def test_comment_belongs_to_the_measured_result(tmp_path):
    db = str(tmp_path / "s.sqlite")
    number = exam_store.create(db, "a", "1", "Ad", ["Liste"])["id"]
    assert exam_store.get(db, number)["comment"] is None
    exam_store.update(db, number, comment={"date": "2026-12-28", "parts": GOOD})
    assert exam_store.get(db, number)["comment"]["parts"] == GOOD


def test_exams_stored_before_this_version_open(tmp_path):
    db = str(tmp_path / "s.sqlite")
    number = exam_store.create(db, "a", "1", "Ad", ["Liste"])["id"]
    with sqlite3.connect(db) as conn:
        conn.execute("ALTER TABLE strategy_exams DROP COLUMN comment")
    assert exam_store.get(db, number)["comment"] is None and exam_store.find(db, "a")["id"] == number


# --- Bağlantı ---

@pytest.fixture
def linked(bench):  # noqa: F811
    bench = bench()
    bench.assistant = Assistant(bench.client)
    bench.assistant.turn_on()
    return bench


def safe(seen):
    """Bu sonuca uyan yorum."""
    return {**dict.fromkeys(PARTS, "Kural ortalamanın üstünde alır, altında satar; uzun yükselişlerde kazanır."),
            "steps": f"Puanı {seen['score']['total']} / 100.", "version": seen.get("version", "")}


def test_assistant_reads_the_result_and_writes_the_comment(linked):
    exam = linked.run(linked.candidate())
    assert exam["steps"]["final"]["status"] in ("gecti", "orta", "kaldi")
    seen = linked.assistant.use("strategy_exam", id=exam["id"])
    assert set(seen["steps"]["final"]) == {"result", "points", "max_points"} and max(row[0] for row in seen["years"]["rows"]) == 2023
    final = exam["steps"]["final"]
    assert str(final["finalists"]) + " aday" not in json.dumps(seen, ensure_ascii=False)

    before = {key: value for key, value in linked.read(exam["id"]).items() if key != "comment"}
    refused = linked.assistant.refused("save_exam_comment", id=exam["id"], **{**safe(seen), "risks": "Final döneminde %98765 kazandı."})
    assert "98765" in refused and linked.read(exam["id"])["comment"] is None
    linked.assistant.use("save_exam_comment", id=exam["id"], **safe(seen))
    after = linked.read(exam["id"])
    assert after["comment"]["parts"] == {name: safe(seen)[name] for name in PARTS} and after["comment"]["date"]
    assert {key: value for key, value in after.items() if key != "comment"} == before  # puan, rapor ve adımlar değişmez
    assert linked.start(exam["record"]).json()["comment"] == after["comment"]  # yeniden basınca kayıtlı sonuç, yorumuyla


def test_only_a_finished_exam_can_be_read_or_commented(linked):
    exam = linked.run(linked.candidate())
    exam_store.update(linked.db, exam["id"], status="durduruldu")
    parts = {**dict.fromkeys(PARTS, "Kural ortalamanın üstünde alır."), "version": "x"}
    for tool, more in (("strategy_exam", {}), ("save_exam_comment", parts)):
        assert "bitmedi" in linked.assistant.refused(tool, id=exam["id"], **more)
        assert "999" in linked.assistant.refused(tool, id=999, **more)
    url = f"/api/strategy-exam/{exam['id']}/comment"
    assert linked.client.post(url, headers={"Origin": "https://example.com"}, json=parts).status_code == 403
    assert linked.client.post(url, headers=OWN, json={**parts, "score": 100}).status_code == 422
    assert linked.client.post(url, headers=OWN, json={**parts, "logic": "a" * 2000}).status_code == 422


def test_a_new_measurement_drops_the_old_comment(linked):
    linked.fail = set(OTHERS)
    exam = linked.run(linked.candidate())
    assert exam["status"] == "bitti" and exam["steps"]["capraz"]["status"] != "gecti"
    seen = linked.assistant.use("strategy_exam", id=exam["id"])
    linked.assistant.use("save_exam_comment", id=exam["id"], **safe(seen))
    linked.assistant.use("save_exam_comment", id=exam["id"], **safe(seen))  # aynı sonuca yeniden yazılabilir
    linked.fail = set()
    again = linked.run(exam["record"])
    assert again["steps"]["capraz"] != exam["steps"]["capraz"] and again["comment"] is None
    late = {**safe(again), "version": seen["version"]}  # eski sonucu okumuş yapay zekâ geç kaydediyor
    assert "strategy_exam" in linked.assistant.refused("save_exam_comment", id=exam["id"], **late) and linked.read(exam["id"])["comment"] is None


def test_guide_tells_how_to_write_it():
    text = guide.topic_text("exam", {})
    assert "strategy_exam" in text and "save_exam_comment" in text and all(name in text for name in PARTS)
