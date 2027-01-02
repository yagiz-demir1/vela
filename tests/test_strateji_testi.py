"""G-2020: "Stratejiyi test et" adımları: Şans → Parametre → Çapraz → Final (sentetik fiyat; ağa çıkılmaz)."""

import sqlite3
import threading
import time

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import open_final
from test_research_api import BASE, MA, OWN, in_process

from vela.research import exam, exam_store, store
from vela.research.evaluate import NO_INTEREST_NOTE
from vela.results.db import count_trials
from vela.ui import watchlists
from vela.ui.saved_strategies import uses_layers
from vela.validation.luck import FINAL_N_BOOT, chance_p_values, final_p_value
from vela.validation.robustness import kept_score
from vela.web.app import create_app
from vela.web.assumptions import Assumptions
from vela.web.exam_api import candidate_assumptions, final_timing, read_subject

OTHERS = ["THYAO.IS", "ASELS.IS", "KCHOL.IS", "SAHOL.IS", "TUPRS.IS", "BIMAS.IS", "EREGL.IS", "SISE.IS"]
CUTOFF = "2024-01-01"
PEEK = '@strateji(ad="Yarını gören", parametreler={"n": 20})\ndef y(f, g, p):\n    return f.close.shift(-1) > f.close, f.close.shift(-1) < f.close\n'
PLAIN = MA.replace(', parametreler={"n": 20}', "").replace("p.n", "20")


def prices(ticker, trending):
    """`trending`: üç aylık yükseliş ve düşüşler (ortalama üstü kuralı kazanır); değilse yön yoktur, kural kazanamaz."""
    rng = np.random.default_rng(sum(map(ord, ticker)))
    index = pd.bdate_range("2012-01-01", "2025-12-31", name="date")
    signs = np.repeat(rng.choice([-1.0, 1.0], len(index) // 60 + 1), 60)[:len(index)]
    drift = 0.004 * signs if trending else 0.0003
    close = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.012, len(index))))
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close, "volume": 1000.0}, index=index)


class Bench:
    """Uygulama ve gözlemler: kodun gördüğü en son gün, çalışma sayısı, istenirse bekleten kapı."""

    def __init__(self, folder, flat=()):
        self.last_dates, self.gate, self.db = [], None, str(folder / "sonuc.sqlite")
        self.fail = set()

        def runner(code, frames, **kwargs):
            if self.gate is not None:
                self.gate.wait(20)
            if self.fail & set(frames):
                raise ValueError("deneme hatası")
            self.last_dates.append(max(df.index.max() for df in frames.values()))
            return in_process(code, frames)

        app = create_app(source=lambda ticker, start, end: prices(ticker, ticker not in flat),
                         store_root=folder / "depo", results_db=folder / "sonuc.sqlite", research_runner=runner)
        self.client = TestClient(app, base_url=BASE)

    def candidate(self, code=MA, symbols=("GARAN.IS",), **body):
        """Atölyede ölçülmüş aday; anahtarı döner."""
        response = self.client.post("/api/research/start", headers=OWN, json={
            "source": "kendi", "code": code, "symbols": list(symbols), "cost_bps": 10, **body})
        assert response.status_code == 200, response.text
        number = response.json()["session_id"]
        data = self.until(lambda: self.client.get(f"/api/research/{number}").json(), lambda d: d["session"]["status"] != "calisiyor")
        assert data["session"]["status"] == "bitti", data["session"]["message"]
        return f"atolye-{data['candidates'][0]['id']}"

    def start(self, record, lists=("Diğer",)):
        return self.client.post("/api/strategy-exam", headers=OWN, json={"record": record, "lists": list(lists)})

    def read(self, number):
        return self.client.get(f"/api/strategy-exam/{number}").json()

    @staticmethod
    def until(read, done, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if done(data := read()):
                return data
            time.sleep(0.03)
        raise AssertionError(f"Bitmedi: {data}")

    def run(self, record, lists=("Diğer",)):
        response = self.start(record, lists)
        assert response.status_code == 200, response.text
        number = response.json()["id"]
        return self.until(lambda: self.read(number), lambda e: e["status"] != "calisiyor")

    def saw_final(self):
        return any(day >= pd.Timestamp(CUTOFF) for day in self.last_dates)


@pytest.fixture
def bench(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", CUTOFF)
    watchlists.save_watchlist("Diğer", OTHERS)
    watchlists.save_watchlist("Üçlü", OTHERS[:3])
    return lambda flat=(): Bench(tmp_path, flat)


def statuses(result):
    return {step: result["steps"][step]["status"] for step in exam.STEPS}


# --- saf kurallar ---

def test_neighbours_are_one_step_around_the_users_own_setting():
    code = MA.replace('{"n": 20}', '{"n": 200, "tampon": 2, "oran": 0.5}')
    around = exam.neighbours(code)
    assert len(around) == 26 and code not in around
    from vela.research.param_grid import code_params
    values = [code_params(item) for item in around]
    assert {v["n"] for v in values} == {160, 200, 240}
    assert {v["tampon"] for v in values} == {1, 2, 3}
    assert {v["oran"] for v in values} == {0.4, 0.5, 0.6}


def test_more_than_three_parameters_move_one_at_a_time():
    around = exam.neighbours(MA.replace('{"n": 20}', '{"a": 10, "b": 10, "c": 10, "d": 10}'))
    assert len(around) == 8


def test_neighbours_keep_the_sign_and_skip_what_has_no_scale():
    from vela.research.param_grid import code_params
    around = exam.neighbours(MA.replace('{"n": 20}', '{"n": 1, "sinir": -5, "sifir": 0.0}'))
    assert {code_params(c)["n"] for c in around} == {1, 2}
    assert {code_params(c)["sinir"] for c in around} == {-6, -5, -4}
    assert {code_params(c)["sifir"] for c in around} == {0.0}
    assert exam.neighbours(PLAIN) == []


def test_kept_score_is_centred_on_the_given_setting():
    assert kept_score(1.0, [2.0, 1.0]) == 100  # komşunun daha iyi olması ayarı değiştirmez, puanı da aşırmaz
    assert kept_score(1.0, [0.5, None]) == 25  # hata veren komşu 0
    assert kept_score(-0.1, [1.0]) == 0
    assert kept_score(1.0, []) is None


PASSED = {"sans": {"status": "gecti"}, "parametre": {"status": "gecti"}, "capraz": {"status": "gecti"}}


@pytest.mark.parametrize("change, open_", [
    ({}, True),
    ({"parametre": {"status": "orta"}}, True),
    ({"parametre": {"status": "yok"}}, True),  # sayı ayarı olmayan strateji
    ({"parametre": {"status": "yok", "error": "ölçülemedi"}}, False),
    ({"parametre": {"status": "kaldi"}}, False),
    ({"sans": {"status": "kaldi"}}, False),
    ({"sans": {"status": "yok"}}, False),
    ({"capraz": {"status": "kaldi"}}, False),
    ({"capraz": {"status": "yok"}}, False),
])
def test_final_opens_only_after_the_first_three_steps(change, open_):
    assert (exam.blocking({**PASSED, **change}) == []) is open_


def final(sharpe, hold=0.5):
    return {"metrics": {"sharpe": sharpe}, "benchmark": {"sharpe": hold}}


def test_final_verdict_counts_every_finalist():
    assert exam.final_verdict(final(1.0), 0.01, 1) == ("gecti", 0.02)
    assert exam.final_verdict(final(1.0), 0.004, 3) == ("gecti", pytest.approx(0.048))
    assert exam.final_verdict(final(1.0), 0.004, 4) == ("orta", pytest.approx(0.08))
    assert exam.final_verdict(final(1.0), 0.4, 7) == ("orta", 1.0)
    assert exam.final_verdict(final(1.0), None, 1) == ("orta", None)
    assert exam.final_verdict(final(0.5), 0.01, 1) == ("kaldi", 0.02)


def test_final_is_failed_by_the_same_measure_it_is_passed_with():
    """G-2146: yarı zaman nakitte duran strateji ham Sharpe'ta geride görünse de aynı riskteki al-tut'u geçmiş olabilir."""
    assert exam.final_verdict(final(0.4), 0.01, 1, edge=0.06) == ("gecti", 0.02)
    assert exam.final_verdict(final(0.4), 0.3, 1, edge=0.01) == ("orta", 0.6)
    assert exam.final_verdict(final(1.0), 0.7, 1, edge=-0.01)[0] == "kaldi"


@pytest.mark.parametrize("verdict, own, near, expected", [
    ("sağlam", True, 4, "gecti"), ("sağlam", True, 3, "kaldi"), ("sağlam", False, 8, "kaldi"),
    ("orta", True, 8, "orta"), ("kırılgan", True, 8, "kaldi")])
def test_robust_setting_must_also_beat_buy_and_hold(verdict, own, near, expected):
    """G-2145: kötü ayarın aynı derecede kötü komşuları "sağlam" çıkıyordu."""
    assert exam.robust_status(verdict, {"own": own, "near": near, "of": 8}) == expected


def test_final_error_stays_below_five_percent_however_many_candidates_enter():
    """G-2191: avantajsız adayın tek başına olasılığı eşit dağılır; sırayla giren adaylardan en az birinin geçme olasılığı."""
    draws = np.random.default_rng(0).random((4000, 50))
    passed = [[exam.final_verdict(final(1.0), p, order)[0] == "gecti" for order, p in enumerate(row, 1)] for row in draws]
    share = np.any(passed, axis=1).mean()
    assert 0.02 < share <= 0.05


@pytest.mark.parametrize("finalists", [1, 22, 40])
def test_strong_candidate_can_pass_however_many_entered_before(finalists):
    """Sabit 10.000 örneklemde en küçük p 1/10.001'di: 22. adaydan sonra en güçlü strateji bile geçemezdi."""
    strong = 0, np.random.default_rng(3).normal(0.02, 0.01, 109)
    p = final_p_value(strong, finalists)
    assert exam.final_verdict(final(1.0), p, finalists)[0] == "gecti"


def test_first_finalists_keep_the_same_probability():
    weak = 0, np.random.default_rng(3).normal(0.001, 0.01, 109)
    assert final_p_value(weak, 1) == pytest.approx(float(chance_p_values([weak], n_boot=FINAL_N_BOOT)[0]))
    assert final_p_value(weak, 25) == pytest.approx(final_p_value(weak, 1), rel=0.1)


def test_batches_are_pooled_within_each_method():
    """Parça parça büyük olan yöntemi toplamak p'yi şişirir: bu seride iki yöntem 1 ve 4, karışık toplam 5 aşma verir."""
    series = 0, np.random.default_rng(3).normal(0, 0.01, 109).astype("f4") + np.float32(0.0049)
    assert final_p_value(series, 22) == pytest.approx(5 / 60_001)


def test_fingerprint_ignores_name_comments_and_layout_but_not_rules_or_settings():
    settings = {"symbols": ["A", "B"], "timeframe": None, "cost_bps": 10.0, "assumptions": None, "former": None, "list": "x"}
    base = exam.fingerprint(MA, settings)
    assert exam.fingerprint("# not\n" + MA.replace("Ortalama üstü", "Başka ad").replace("p.n), f", "p.n),  f"), settings) == base
    assert exam.fingerprint(MA, {**settings, "symbols": ["B", "A"], "timeframe": "1d", "list": "y"}) == base
    for other in ({"symbols": ["A"]}, {"timeframe": "1w"}, {"cost_bps": 20.0}, {"assumptions": {"execution": "next_open"}}):
        assert exam.fingerprint(MA, {**settings, **other}) != base
    assert exam.fingerprint(MA.replace("20", "21"), settings) != base


def test_index_list_stays_the_same_candidate_when_its_members_change():
    settings = {"symbols": ["A", "B"], "timeframe": None, "cost_bps": 10.0, "assumptions": None, "former": ["C"], "list": "SP100"}
    assert exam.fingerprint(MA, settings) == exam.fingerprint(MA, {**settings, "symbols": ["A", "D"], "former": ["B"]})


# --- dört adım ---

def test_good_strategy_passes_four_steps_in_order(bench):
    b = bench()
    result = b.run(b.candidate())
    assert result["status"] == "bitti", result
    assert {k: v for k, v in statuses(result).items() if k != "final"} == {"sans": "gecti", "parametre": "gecti", "capraz": "gecti"}
    steps = result["steps"]
    assert steps["sans"]["p"] <= 0.05 and steps["sans"]["trials"] >= 3
    assert steps["parametre"]["score"] >= 70 and [n["params"] for n in steps["parametre"]["neighbours"]] == [{"n": 16}, {"n": 24}]
    assert steps["capraz"]["summary"]["tested"] == 8 and [row["list"] for row in steps["capraz"]["lists"]] == ["Diğer"]
    assert steps["parametre"]["beats"] == {"own": True, "near": 2, "of": 2}
    assert steps["final"]["status"] in ("gecti", "orta") and steps["final"]["finalists"] == 1
    assert steps["final"]["edge"]["low"] < steps["final"]["edge"]["year"] < steps["final"]["edge"]["high"]
    assert steps["final"]["cutoff"] == CUTOFF and steps["final"]["metrics"]["sharpe"] > steps["final"]["benchmark"]["sharpe"]
    # final verisi en son ve bir kez okundu
    late = [day >= pd.Timestamp(CUTOFF) for day in b.last_dates]
    assert late.count(True) == 1 and late[-1]
    assert count_trials(b.db, "final") == 1


def test_random_strategy_fails_the_chance_step_and_final_stays_closed(bench):
    b = bench(flat=("GARAN.IS",))
    result = b.run(b.candidate())
    assert result["status"] == "bitti" and result["steps"]["sans"]["status"] == "kaldi"
    assert result["steps"]["capraz"]["status"] == "gecti"  # kalan adım ötekileri durdurmaz
    assert result["steps"]["final"]["status"] == "acilmadi" and "sans" in result["steps"]["final"]["reason"]
    assert not b.saw_final() and count_trials(b.db, "final") == 0


def test_losing_setting_fails_the_parameter_step_even_with_losing_neighbours(bench):
    b = bench()
    upside_down = MA.replace("return f.close > g.sma(p.n), f.close < g.sma(p.n)", "return f.close < g.sma(p.n), f.close > g.sma(p.n)")
    steps = b.run(b.candidate(upside_down))["steps"]
    assert steps["parametre"]["status"] == "kaldi" and steps["parametre"]["beats"] == {"own": False, "near": 0, "of": 2}
    assert "parametre" in steps["final"]["reason"] and not b.saw_final()


def test_strategy_that_fails_elsewhere_does_not_reach_the_final(bench):
    b = bench(flat=OTHERS)
    result = b.run(b.candidate())
    assert result["steps"]["sans"]["status"] == "gecti" and result["steps"]["capraz"]["status"] == "kaldi"
    assert result["steps"]["final"]["status"] == "acilmadi" and result["steps"]["final"]["reason"] == ["capraz"]
    # G-2021: finali açan başka adres yok
    assert b.client.post(f"/api/research/candidates/{result['candidate_id']}/final", headers=OWN).status_code in (404, 405)
    assert not b.saw_final() and count_trials(b.db, "final") == 0


def test_strategy_that_looks_ahead_does_not_reach_the_final(bench):
    b = bench()
    result = b.run(b.candidate(PEEK))
    assert result["steps"]["sans"]["status"] == "kaldi" and result["steps"]["sans"]["lookahead"]
    assert result["steps"]["final"]["status"] == "acilmadi" and not b.saw_final()


def test_strategy_without_numbers_has_no_parameter_step_but_may_enter_the_final(bench):
    b = bench()
    result = b.run(b.candidate(PLAIN))
    assert result["steps"]["parametre"]["status"] == "yok" and "error" not in result["steps"]["parametre"]
    assert result["steps"]["final"]["status"] in ("gecti", "orta")


def test_pressing_again_returns_the_stored_result(bench):
    b = bench()
    record = b.candidate()
    first = b.run(record)
    runs = len(b.last_dates)
    assert b.run(record) == first
    # aynı kod ve ayar başka bir kayıttan da aynı adaydır; adı ve yorumu değişse de
    other = b.candidate("# not\n" + MA.replace("Ortalama üstü", "Yeni ad"))
    again = b.run(other)
    assert again["id"] == first["id"] and again["steps"] == first["steps"]
    assert len(b.last_dates) == runs + 1  # yalnız atölye adayının kendi ölçümü
    assert count_trials(b.db, "final") == 1


def test_final_shorter_than_a_year_is_not_measured_and_not_used_up(bench, monkeypatch):
    """G-2290: 52 haftadan kısa finalde olasılık yoktur; hüküm verilmez, aday finale girmiş sayılmaz."""
    b = bench()
    monkeypatch.setenv("VELA_HOLDOUT_START", "2025-03-03")
    record = b.candidate()
    result = b.run(record)
    final = result["steps"]["final"]
    assert statuses(result) == {"sans": "gecti", "parametre": "gecti", "capraz": "gecti", "final": "yok"}
    assert "52 hafta" in final["error"] and "metrics" not in final
    assert count_trials(b.db, "final") == 0 and store.final_candidates(b.db) == []
    assert result["score"]["total"] <= 75 and result["score"]["provisional"]
    monkeypatch.setenv("VELA_HOLDOUT_START", CUTOFF)
    assert b.run(record)["steps"]["final"]["status"] in ("gecti", "orta", "kaldi")  # veri yetince yeniden denenir


def test_changed_setting_is_a_new_candidate_and_every_finalist_is_counted(bench):
    b = bench()
    first = b.run(b.candidate())
    second = b.run(b.candidate(MA.replace("20", "25")))
    assert second["id"] != first["id"]
    assert (first["steps"]["final"]["finalists"], second["steps"]["final"]["finalists"]) == (1, 2)
    assert b.read(first["id"]) == first  # sonraki denemeler eski kaydı değiştirmez


def test_candidate_that_already_opened_the_final_does_not_open_it_again(bench):
    b = bench()
    record = b.candidate()
    number = record.partition("-")[2]
    old = open_final(b.client, number)
    assert old.status_code == 200
    seen = sum(day >= pd.Timestamp(CUTOFF) for day in b.last_dates)
    result = b.run(record)
    assert result["steps"]["final"]["metrics"]["sharpe"] == old.json()["metrics"]["sharpe"]
    assert sum(day >= pd.Timestamp(CUTOFF) for day in b.last_dates) == seen
    assert result["steps"]["final"]["finalists"] == 1 and count_trials(b.db, "final") == 1


def test_failed_strategy_says_when_its_final_was_opened_before(bench):
    b = bench(flat=OTHERS)
    record = b.candidate()
    assert open_final(b.client, record.partition("-")[2]).status_code == 200
    final = b.run(record)["steps"]["final"]
    assert final["status"] == "acilmadi" and final["reason"] == ["capraz"]
    assert final["opened_at"] == store.get_candidate(b.db, int(record.partition("-")[2]))["final_at"]
    assert "opened_at" not in b.run(b.candidate(MA.replace("20", "25")))["steps"]["final"]


def test_finished_test_has_a_score_that_does_not_change(bench):
    b = bench(flat=OTHERS)
    result = b.run(b.candidate())
    assert result["steps"]["capraz"]["status"] == "kaldi" and result["score"]["total"] <= 60
    assert sum(part["points"] for part in result["score"]["parts"]) == result["score"]["raw"]
    assert [part["key"] for part in result["report"]] == ["ne", "sonuc", "guclu", "zayif", "sonraki"]
    b.run(b.candidate(MA.replace("20", "25")))  # sonraki denemeler puanı değiştirmez
    assert b.read(result["id"])["score"] == result["score"]


def test_history_record_can_be_tested_with_the_parameters_it_was_run_with(bench):
    b = bench()
    single = b.client.post("/api/strategy/test", headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "params": {"n": 30}, "cost_bps": 10})
    assert single.status_code == 200, single.text
    result = b.run(str(single.json()["history_id"]))
    assert result["status"] == "bitti", result
    assert [n["params"]["n"] for n in result["steps"]["parametre"]["neighbours"]] == [24, 36]
    same = b.run(b.candidate(MA.replace("20", "30")))
    assert same["id"] == result["id"]


def test_report_says_when_the_record_ended_before_the_measured_period(bench):
    """G-2272: adımlar kaydın bitiş gününe değil, final sınırına kadar ölçer; rapor bunu söyler."""
    b, said = bench(), []
    for end, n in (("2021-06-30", 30), (None, 40)):
        single = b.client.post("/api/strategy/test", headers=OWN, json={
            "symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "params": {"n": n}, "cost_bps": 10, "end": end})
        assert single.status_code == 200, single.text
        result = b.run(str(single.json()["history_id"]))
        assert result["status"] == "bitti", result
        said.append([line["text"] for part in result["report"] for line in part["lines"] if "gününde bitiyor" in line["text"]])
    assert said == [["Bu test 2023-12-29 gününe kadar ölçüldü; başlatıldığı sonuç 2021-06-30 gününde bitiyor, rakamları farklı dönemlerdendir."], []]


def test_neighbours_count_as_trials_and_the_session_stays_out_of_the_lists(bench):
    b = bench()
    record = b.candidate()
    before = store.trial_count(b.db)
    result = b.run(record)
    assert store.trial_count(b.db) == before + 3  # stratejinin kendisi ve iki komşusu
    sessions = b.client.get("/api/research/sessions").json()
    assert all(session["source"] != "sinav" for session in sessions)
    rows = b.client.get("/api/history").json()
    assert result["candidate_id"] not in [row.get("candidate_id") for row in rows]
    cross = [row for row in rows if row["kind"] == "capraz"]
    assert len(cross) == 1 and cross[0]["origin"] == record  # çapraz test Sonuç geçmişinde açılabilir


def test_symbols_in_two_lists_are_counted_once_and_get_one_verdict(bench):
    b = bench()
    result = b.run(b.candidate(), lists=("Diğer", "Üçlü"))
    cross = result["steps"]["capraz"]
    assert cross["summary"]["tested"] == 8 and [row["tested"] for row in cross["lists"]] == [8, 3]


def test_too_few_symbols_is_unmeasured_and_another_list_may_be_chosen(bench):
    b = bench()
    record = b.candidate()
    first = b.run(record, lists=("Üçlü",))
    assert first["steps"]["capraz"]["status"] == "yok" and first["steps"]["final"]["status"] == "acilmadi"
    second = b.run(record, lists=("Diğer",))
    assert second["id"] == first["id"] and second["steps"]["capraz"]["status"] == "gecti"
    assert second["steps"]["final"]["status"] in ("gecti", "orta")


def test_failed_cross_step_is_not_repeated_with_a_friendlier_list(bench):
    b = bench(flat=OTHERS)
    watchlists.save_watchlist("Kolay", ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS", "HALKB.IS", "VAKBN.IS"])
    record = b.candidate()
    first = b.run(record)
    assert first["steps"]["capraz"]["status"] == "kaldi"
    assert b.run(record, lists=("Kolay",)) == first


def test_stop_and_continue_does_not_repeat_what_is_done(bench):
    b = bench()
    record = b.candidate()
    gate = b.gate = threading.Event()
    number = b.start(record).json()["id"]
    assert b.start(record).json()["id"] == number  # süren test ikinci kez başlamaz
    other = b.start("atolye-999")
    assert other.status_code in (404, 409)
    assert b.client.post(f"/api/strategy-exam/{number}/stop", headers=OWN).status_code == 200
    gate.set()
    stopped = b.until(lambda: b.read(number), lambda e: e["status"] != "calisiyor")
    assert stopped["status"] == "durduruldu" and stopped["steps"]["final"]["status"] == "bekliyor"
    assert not b.saw_final()
    b.gate = None
    done = b.run(record)
    assert done["id"] == number and done["status"] == "bitti"
    session = store.list_candidates(b.db, exam_store.get(b.db, number)["session_id"])
    assert len(session) == 3  # kendisi ve iki komşusu birer kez ölçüldü


def test_broken_step_is_reported_and_tried_again_on_the_next_press(bench):
    b = bench()
    record = b.candidate()
    b.fail = {OTHERS[0]}
    first = b.run(record)
    assert first["status"] == "bitti" and first["steps"]["capraz"]["status"] == "yok"
    assert "deneme hatası" in first["steps"]["capraz"]["error"] and first["steps"]["final"]["status"] == "acilmadi"
    b.fail = set()
    second = b.run(record)
    assert second["steps"]["capraz"]["status"] == "gecti" and second["steps"]["final"]["status"] in ("gecti", "orta")


def test_interrupted_program_leaves_a_stopped_test_that_can_continue(bench):
    b = bench()
    record = b.candidate()
    number = b.run(record)["id"]
    stored = exam_store.get(b.db, number)
    steps = {**stored["steps"], "capraz": {"status": "calisiyor"}, "final": {"status": "bekliyor"}}
    exam_store.update(b.db, number, status="calisiyor", steps=steps)
    assert b.read(number)["status"] == "durduruldu"
    again = b.run(record)
    assert again["status"] == "bitti" and count_trials(b.db, "final") == 1  # final kaydı durur, yeniden okunmaz


def test_record_shows_its_test_and_why_it_is_closed(bench):
    b = bench()
    record = b.candidate()
    ask = lambda key: b.client.get("/api/strategy-exam", params={"record": key}).json()  # noqa: E731
    assert ask(record) == {"exam": None, "refused": None}
    done = b.run(record)
    assert ask(record)["exam"] == done
    risky = b.client.post("/api/strategy/test", headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "risk": {"stop_pct": 5}}).json()["history_id"]
    assert "Risk penceresi" in ask(str(risky))["refused"]
    assert b.start(str(risky)).status_code == 400
    assert b.client.get("/api/strategy-exam", params={"record": "atolye-999"}).status_code == 404


def test_requests_are_checked(bench):
    b = bench()
    record = b.candidate()
    assert b.client.post("/api/strategy-exam", headers={"Origin": "http://baska.site"},
                         json={"record": record, "lists": ["Diğer"]}).status_code == 403
    assert b.start(record, lists=()).status_code == 422
    assert b.start(record, lists=("Yok böyle liste",)).status_code == 400
    assert b.start("12; drop").status_code == 422
    assert b.client.get("/api/strategy-exam/99").status_code == 404
    assert b.client.post("/api/strategy-exam/99/stop", headers=OWN).status_code == 404


# --- inceleme bulguları ---

def test_positional_name_is_not_part_of_the_candidate():
    settings = {"symbols": ["A"], "timeframe": None, "cost_bps": 10.0, "assumptions": None, "former": None, "list": "x"}
    named = MA.replace('ad="Ortalama üstü"', '"Bir"')
    assert exam.fingerprint(named, settings) == exam.fingerprint(named.replace("Bir", "İki"), settings)


def test_stopped_test_continues_from_another_record_of_the_same_rules(bench):
    b = bench()
    record, other = b.candidate(), b.candidate("# not\n" + MA.replace("Ortalama üstü", "Yeni ad"))
    number = b.run(record)["id"]
    # yarım kalmış hâl: stratejinin kendisi ve ilk komşusu ölçülmüş
    stored = exam_store.get(b.db, number)
    with sqlite3.connect(b.db) as conn:
        conn.execute("DELETE FROM research_candidates WHERE id = (SELECT MAX(id) FROM research_candidates WHERE session_id = ?)",
                     (stored["session_id"],))
        conn.execute("UPDATE research_candidates SET final = NULL")
    waiting = {step: {"status": "bekliyor"} for step in ("parametre", "capraz", "final")}
    exam_store.update(b.db, number, status="durduruldu", steps={**stored["steps"], **waiting})
    result = b.run(other)
    assert result["id"] == number and result["status"] == "bitti", result["message"]
    assert len(result["steps"]["parametre"]["neighbours"]) == 2


def test_daily_choice_over_a_weekly_code_holds_in_the_cross_step(bench):
    b = bench()
    result = b.run(b.candidate("# Mum: 1w\n" + MA, timeframe="1d"))
    row = b.client.get(f"/api/history/{result['steps']['capraz']['lists'][0]['history_id']}").json()
    assert "timeframe" not in row["assumptions"]


def test_a_list_that_was_measured_stays_in_the_cross_step(bench):
    """Bitmiş listenin sonucu görülüp test durdurularak kolay listeye geçilemez."""
    b = bench(flat=OTHERS)
    watchlists.save_watchlist("Kolay", ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS", "HALKB.IS", "VAKBN.IS", "ARCLK.IS"])
    record = b.candidate()
    b.fail = {"ARCLK.IS"}
    first = b.run(record, lists=("Diğer", "Kolay"))
    assert first["steps"]["capraz"]["error"] and first["steps"]["capraz"]["measured"] == ["Diğer"]
    b.fail = set()
    second = b.run(record, lists=("Kolay",))
    assert second["lists"] == ["Diğer", "Kolay"] and {row["list"] for row in second["steps"]["capraz"]["lists"]} == {"Diğer", "Kolay"}


def test_list_record_keeps_the_symbols_it_was_tested_with(bench):
    b = bench()
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "AKBNK.IS"])
    batch = b.client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "Bankalar", "cost_bps": 10})
    record = str(batch.json()["history_id"])
    before = read_subject(b.db, record)
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "AKBNK.IS", "ISCTR.IS"])
    after = read_subject(b.db, record)
    assert after.symbols == before.symbols and after.fingerprint == before.fingerprint
    watchlists.delete_watchlist("Bankalar")
    assert read_subject(b.db, record).fingerprint == before.fingerprint


def test_layered_strategy_is_one_candidate_in_both_record_kinds():
    layered = Assumptions(cash="rate", limits="none").model_dump()
    code = '@strateji(ad="K")\ndef k(f, g, p):\n    return [spot(1.0)]\n'
    assert uses_layers(code)
    assert candidate_assumptions(code, ["GARAN.IS"], Assumptions().model_dump()) == candidate_assumptions(code, ["GARAN.IS"], layered)
    assert candidate_assumptions(MA, ["GARAN.IS"], None) == Assumptions().model_dump()


def test_old_final_without_the_idle_cash_curve_has_no_probability():
    curve = [{"time": 604800 * week, "value": 1 + 0.001 * week + 0.01 * (week % 3)} for week in range(100)]
    hold = [{"time": 604800 * week, "value": 1 + 0.01 * (week % 5)} for week in range(100)]
    result = {"curves": {"equity": curve, "benchmark_equity": hold}}
    assert final_timing(result, "none") is not None
    assert final_timing(result, "rate") is None
    assert final_timing({**result, "notes": [NO_INTEREST_NOTE]}, "rate") is not None
    assert final_timing({"curves": None}, "none") is None


def test_a_failed_read_does_not_block_later_searches(bench, monkeypatch):
    b = bench()
    record = b.candidate()
    monkeypatch.setattr("vela.web.research_api.session_universe", lambda session: 1 / 0)
    assert b.run(record)["status"] == "hata"
    monkeypatch.undo()
    b.candidate(PLAIN)  # 409 dönmez
