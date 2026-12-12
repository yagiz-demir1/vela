"""G-425: olay cevaplarının ileri testi. Belirgin çıkan olay → hedef cevabı kayda girer, kayıttan sonraki olaylarla ölçülür."""

import json
import threading
import time

import pandas as pd
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_ask import LABELS, SYMBOLS, FakeAsk
from test_causal_stock_view import DAYS, TARGET, _panel

from vela.causal import ask, events, forward, scorecard, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

HIKE = "faiz_artis:TRY"


def _claim(direction="yukari", days=1, **extra):
    return {"type": HIKE, "target": TARGET, "days": days, "direction": direction, "p_up": 0.9, "base_rate": 0.5,
            "n": 60, "title": "Politika faizi – Türkiye: artırım", "source": "soru", **extra}


def _log(tmp_path):
    return forward.EventLog(tmp_path / forward.EVENT_FILE)


def _check(panel, claim, start, tmp_path):
    log = _log(tmp_path)
    entry = log.add_claim(claim, start=start)
    return forward.check_event(panel, events.library(panel), entry)


# --- kayıt ---------------------------------------------------------------------------------------------------------------


def test_same_event_target_and_window_is_logged_only_once(tmp_path):
    log = _log(tmp_path)
    first = log.add_claim(_claim(), start="2020-01-02")
    assert first["start"] == "2020-01-02" and first["type"] == HIKE and first["id"] == 1
    assert log.add_claim(_claim(p_up=0.8), start="2021-01-04") is None  # aynı olay + hedef + pencere
    assert log.add_claim(_claim(days=5), start="2021-01-04")["id"] == 2  # başka pencere ayrı tahmindir
    assert [row["start"] for row in log.all()] == ["2020-01-02", "2021-01-04"]


# --- ölçüm ---------------------------------------------------------------------------------------------------------------


def test_two_answers_at_the_same_moment_log_the_claim_once(tmp_path, monkeypatch):
    """İki sekmeden aynı anda aynı soru: "kayıtta var mı" bakışı ile yazma arasına öteki giremez."""
    log, read = _log(tmp_path), forward.EventLog.all

    def slow_all(self):
        rows = read(self)
        time.sleep(0.05)  # kilit yoksa iki iş parçacığı da boş kaydı görür
        return rows

    monkeypatch.setattr(forward.EventLog, "all", slow_all)
    threads = [threading.Thread(target=forward.log_claims, args=(log, [_claim()], pd.Timestamp("2020-01-01")))
               for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    monkeypatch.undo()
    assert len(log.all()) == 1


def test_only_events_after_the_start_day_are_counted(tmp_path):
    panel = _panel(hike_effect=0.03)
    hikes = events.library(panel).query("type == @HIKE")["date"]
    start = DAYS[1800]
    result = _check(panel, _claim(), start.strftime("%Y-%m-%d"), tmp_path)
    assert result["n"] == int((hikes >= start).sum()) > 10
    assert result["ups"] <= result["n"] and result["status"] == "tutuyor" and result["p_value"] < 0.05
    assert result["p_up"] > 0.8 and result["base_rate"] == 0.5


def test_no_new_event_means_waiting(tmp_path):
    panel = _panel(hike_effect=0.03)
    result = _check(panel, _claim(), DAYS[-5].strftime("%Y-%m-%d"), tmp_path)
    assert result["n"] == 0 and result["status"] == "bekliyor" and result["p_up"] is None


def test_wrong_direction_waits_until_thirty_events_then_fails(tmp_path):
    panel = _panel(hike_effect=0.03)
    few = _check(panel, _claim("asagi"), DAYS[2600].strftime("%Y-%m-%d"), tmp_path / "az")
    assert 0 < few["n"] < 30 and few["status"] == "bekliyor"
    many = _check(panel, _claim("asagi"), DAYS[350].strftime("%Y-%m-%d"), tmp_path / "cok")
    assert many["n"] >= 30 and many["status"] == "tutmuyor"


def test_event_whose_window_is_not_finished_is_pending_not_counted(tmp_path):
    panel = _panel(hike_effect=0.03)
    panel.loc[panel.index[-3]:, "faiz:TRY"] += 0.5  # üç gün önce artırım: 5 günlük pencere henüz kapanmadı
    result = _check(panel, _claim(days=5), DAYS[-30].strftime("%Y-%m-%d"), tmp_path)
    assert result["n"] == 0 and result["pending"] == 1 and result["status"] == "bekliyor"


def test_overlapping_windows_are_thinned(tmp_path):
    panel = _panel()
    for position in (3400, 3402, 3404, 3450):  # ilk üçü 20 günlük pencerede üst üste biner (tabloda başka indirim yok)
        panel.loc[panel.index[position]:, "faiz:TRY"] -= 0.25
    claim = _claim(days=20, type="faiz_indirim:TRY")
    result = _check(panel, claim, DAYS[3390].strftime("%Y-%m-%d"), tmp_path)
    assert result["n"] == 2


def test_broken_entry_becomes_an_error_row_and_others_are_still_checked(tmp_path):
    panel = _panel(hike_effect=0.03)
    log = _log(tmp_path)
    log.add_claim(_claim(target="close:YOK"), start="2020-01-02")
    log.add_claim(_claim(), start=DAYS[1800].strftime("%Y-%m-%d"))
    rows = forward.check_events(panel, log)
    assert [row["status"] for row in rows] == ["hata", "tutuyor"] and "Hedef" in rows[0]["error"]


# --- G-471: büyüklük tahmini ----------------------------------------------------------------------------------------------


def _size_claim(direction="buyuk", **extra):
    return _claim(direction=direction, measure="buyukluk", p_up=0.6, base_rate=0.1, **extra)


def test_size_claim_counts_big_moves_after_the_start_not_rises(tmp_path):
    panel = _panel(hike_shock=0.04)  # artırım günlerinde rastgele yönde büyük hareket
    start = DAYS[1800].strftime("%Y-%m-%d")
    size = _check(panel, _size_claim(), start, tmp_path / "a")
    assert size["measure"] == "buyukluk" and size["status"] == "tutuyor" and 5 <= size["n"] < 60
    assert size["p_up"] > 0.4 and size["ups"] == round(size["p_up"] * size["n"])  # sayılan şey büyük hareket
    direction = _check(panel, _claim(), start, tmp_path / "b")
    assert direction["measure"] == "yon" and direction["status"] != "tutuyor" and direction["n"] == size["n"]
    assert direction["ups"] != size["ups"]
    calm = _check(_panel(seed=4), _size_claim(), DAYS[300].strftime("%Y-%m-%d"), tmp_path / "c")
    assert calm["n"] >= 30 and calm["status"] == "tutmuyor" and calm["p_up"] < 0.25  # etkisiz olay: büyük hareket olağan


def test_fewer_big_moves_claim_is_judged_on_the_lower_side(tmp_path):
    panel = _panel(hike_shock=0.04)
    wrong = _check(panel, _size_claim("kucuk"), DAYS[300].strftime("%Y-%m-%d"), tmp_path)
    assert wrong["n"] >= 30 and wrong["status"] == "tutmuyor"  # büyük hareket arttı: "azalır" tahmini tutmaz


def test_direction_and_size_claims_for_the_same_window_are_separate_and_old_rows_count_as_direction(tmp_path):
    log = _log(tmp_path)
    old = {key: value for key, value in _claim().items()}  # önceki sürümün satırı: `measure` alanı yok
    log.add({**old, "start": "2026-12-01"})
    assert log.add_claim(_claim(), start="2026-12-14") is None  # aynı yön tahmini yeniden yazılmaz
    assert log.add_claim(_size_claim(), start="2026-12-14")["measure"] == "buyukluk"
    assert log.add_claim(_size_claim(), start="2026-12-15") is None
    rows = forward.check_events(_panel(), log)
    assert [row["measure"] for row in rows] == ["yon", "buyukluk"]


def test_following_days_claim_is_checked_on_the_window_that_starts_after_the_reaction(tmp_path):
    """G-472: "sonraki günler" tahmini D+1 kapanışından sonraki pencerede sayılır; olay günü şoku onu tutturmaz."""
    start = DAYS[1800].strftime("%Y-%m-%d")
    claim = _claim(direction="buyuk", measure="buyukluk_sonra", days=5, p_up=0.4, base_rate=0.1)
    later = _check(_panel(hike_later=0.04), claim, start, tmp_path / "a")
    assert later["measure"] == "buyukluk_sonra" and later["status"] == "tutuyor" and later["p_up"] > 0.3
    only_day = _check(_panel(hike_shock=0.05), claim, DAYS[300].strftime("%Y-%m-%d"), tmp_path / "b")
    assert only_day["n"] >= 30 and only_day["status"] == "tutmuyor" and only_day["p_up"] < 0.25
    reaction = _check(_panel(hike_shock=0.05), _size_claim(days=5), DAYS[300].strftime("%Y-%m-%d"), tmp_path / "c")
    assert reaction["status"] == "tutuyor"  # aynı şok tepki penceresinde sayılır
    # 0 tohumunda artırımların ertesi günü şans eseri %68 yükselir (p = 0,005); 1 tohumu kullanılır
    drift = _check(_panel(seed=1, hike_effect=0.03), _claim(measure="yon_sonra"), DAYS[300].strftime("%Y-%m-%d"),
                   tmp_path / "d")
    assert drift["measure"] == "yon_sonra" and drift["status"] == "tutmuyor"  # +%3 olay günündedir, sonrasında değil
    assert _check(_panel(seed=1, hike_effect=0.03), _claim(), DAYS[300].strftime("%Y-%m-%d"), tmp_path / "f")["status"] == "tutuyor"
    log = _log(tmp_path / "e")
    assert log.add_claim(_claim(), start=start) and log.add_claim(_claim(measure="yon_sonra"), start=start)
    assert log.add_claim(_claim(measure="yon_sonra"), start=start) is None  # aynı ölçü bir kez


def test_following_days_answer_is_logged_as_its_own_claim(tmp_path):
    model = FakeAsk({"mode": "olay", "events": [HIKE]})
    log = _log(tmp_path)
    result = ask.answer(_panel(hike_later=0.04), "TCMB faiz artırırsa XYZ ne olur?", symbols=SYMBOLS, labels=LABELS,
                        register=trials.Register(tmp_path / trials.FILE), ask=model, event_log=log,
                        now=pd.Timestamp("2026-12-11 15:00", tz="UTC"))
    rows = {row["measure"]: row for row in log.all()}
    assert "buyukluk_sonra" in rows and rows["buyukluk_sonra"]["direction"] == "buyuk"
    best = result["effects"][0]["after"]["size"]["best"]
    assert (rows["buyukluk_sonra"]["days"], rows["buyukluk_sonra"]["p_up"]) == (best["days"], best["rate"])
    assert "yon_sonra" not in rows and result["tracked"]["total"] == len(rows)


# --- soru kutusu kayda yazar ---------------------------------------------------------------------------------------------


def _ask(text, tmp_path, model=None, **kwargs):
    panel = _panel(hike_effect=0.03)
    log = _log(tmp_path)
    result = ask.answer(panel, text, symbols=SYMBOLS, labels=LABELS, register=trials.Register(tmp_path / trials.FILE),
                        ask=model, event_log=log, now=pd.Timestamp("2026-12-11 15:00", tz="UTC"), **kwargs)
    return result, log


def test_significant_event_answer_is_logged_from_the_next_business_day(tmp_path):
    model = FakeAsk({"mode": "olay", "events": [HIKE, "sert_dusus:BZ=F"]})
    result, log = _ask("TCMB faiz artırırsa XYZ ne olur?", tmp_path, model)
    rows = log.all()
    # +%3'lük tepki hem yön hem büyüklük tahminidir (G-471): iki ayrı satır
    assert [(row["type"], row["target"], row["direction"], row["measure"], row["source"]) for row in rows] == [
        (HIKE, TARGET, "yukari", "yon", "soru"), (HIKE, TARGET, "buyuk", "buyukluk", "soru")]
    assert rows[0]["start"] == "2026-12-14"  # cuma sorulur, pazartesi başlar
    assert rows[0]["days"] == result["effects"][0]["best"]["days"]
    assert rows[0]["base_rate"] == result["effects"][0]["best"]["base_rate"]
    assert rows[1]["p_up"] == result["effects"][0]["size"]["best"]["rate"]  # büyük hareket sıklığı
    assert rows[1]["base_rate"] == result["effects"][0]["size"]["best"]["base_rate"]
    assert result["tracked"] == {"new": 2, "total": 2}  # belirgin olmayan petrol satırı yazılmadı
    again, log = _ask("TCMB faiz artırırsa XYZ ne olur?", tmp_path, model)
    assert len(log.all()) == 2 and again["tracked"] == {"new": 0, "total": 2}


def test_stock_view_answer_logs_its_significant_rows(tmp_path):
    result, log = _ask("XYZ", tmp_path)
    expected = []
    for entry in result["view"]["direct"]:  # belirgin yön ve belirgin büyüklük (G-471) ayrı tahminlerdir
        expected += [(entry["type"], "yon", "hisse")] * (entry["verdict"] != "fark yok")
        expected += [(entry["type"], "buyukluk", "hisse")] * (entry["size"]["verdict"] != "fark yok")
        expected += [(entry["type"], "yon_sonra", "hisse")] * (entry["after"]["verdict"] != "fark yok")  # G-472
        expected += [(entry["type"], "buyukluk_sonra", "hisse")] * (entry["after"]["size"]["verdict"] != "fark yok")
    assert ("faiz_artis:TRY", "yon", "hisse") in expected
    assert [(row["type"], row["measure"], row["source"]) for row in log.all()] == expected
    assert result["tracked"] == {"new": len(expected), "total": len(expected)}


# --- karne ve API --------------------------------------------------------------------------------------------------------


def test_scorecard_shows_event_claims_separately(tmp_path):
    register = trials.Register(tmp_path / trials.FILE)
    rows = [{"status": "tutuyor"}, {"status": "bekliyor"}, {"status": "bekliyor"}, {"status": "hata"}]
    card = scorecard.scorecard(register, None, event_rows=rows)
    assert card["events"] == {"claims": 4, "available": True,
                              "forward": {"tutuyor": 1, "tutmuyor": 0, "bekliyor": 2, "hata": 1}}
    assert all(row["source"] != "olay" for row in card["rows"])  # zincir kaynaklarıyla karışmaz
    assert scorecard.scorecard(register, None)["events"]["available"] is False


def test_api_event_forward_and_scorecard(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    answer = {"mode": "olay", "events": [HIKE]}
    register_causal_routes(app, work=work, check_own_page=check_own_page,
                           ask_factory=lambda **kwargs: (lambda prompt, schema=None: json.dumps(answer)))
    client = TestClient(app, base_url="http://127.0.0.1")
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    assert client.get("/api/causal/event-forward").json()["rows"] == []
    body = client.post("/api/causal/ask", json={"question": "TCMB faiz artırırsa XYZ ne olur?"}).json()
    assert body["tracked"] == {"new": 2, "total": 2}  # yön ve büyüklük (G-471)
    rows = client.get("/api/causal/event-forward").json()["rows"]
    assert len(rows) == 2 and rows[0]["status"] == "bekliyor" and rows[0]["label"] == "Örnek Şirket"
    assert rows[0]["title"] and {(row["direction"], row["measure"]) for row in rows} == {("yukari", "yon"),
                                                                                         ("buyuk", "buyukluk")}
    card = client.get("/api/causal/scorecard").json()
    assert card["events"]["claims"] == 2 and card["events"]["forward"]["bekliyor"] == 2
