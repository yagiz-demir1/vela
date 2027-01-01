"""G-2021: rapordaki tek düğme "Stratejiyi test et": liste sorusu, dört adım, durdur ve sürdür, satırın ayrıntısı."""

import pytest
from test_arastirma import SUMMARY as CANDIDATE
from test_arastirma import link_ai, open_research, run_research, select_row
from test_dil import open_in
from test_gecmis_ayrintisi import CODE, DETAIL, TABLE, open_detail, open_history, settle
from test_gecmis_sayfasi import clear_history, run_test

ROW = f"{TABLE} tr[data-id]"
BUTTON = f"{DETAIL} .sinav-dugmesi"
QUESTION = f"{DETAIL} .sinav-sorusu"
STEPS = f"{DETAIL} .sinav-adimi"
SCORE_BOX = f"{DETAIL} .strateji-puani"
RUN_TIMEOUT = 90_000
RECORD = "**/api/strategy-exam?record=*"

SUMMARY = {"tested": 201, "beat": 131, "median_excess_return": 0.146, "verdict": "yayiliyor", "chance": 0.024}
PASSED = {
    "sans": {"status": "gecti", "p": 0.031, "edge": 0.05, "trials": 640, "lookahead": []},
    "parametre": {"status": "gecti", "score": 78, "params": {"n": 20}, "sharpe": 0.81, "neighbours": [
        {"params": {"n": 16}, "sharpe": 0.66, "error": None}, {"params": {"n": 24}, "sharpe": None, "error": "hata"}]},
    "capraz": {"status": "gecti", "summary": SUMMARY, "measured": ["SP100", "FTSE100"], "lists": [
        {"list": "SP100", "history_id": 1, "tested": 101, "beat": 67, "median_excess_return": 0.184, "verdict": "yayiliyor"},
        {"list": "FTSE100", "history_id": 2, "tested": 100, "beat": 64, "median_excess_return": 0.112, "verdict": "yayiliyor"}]},
    "final": {"status": "orta", "p": 0.05, "adjusted_p": 0.35, "edge": {"year": 0.04, "low": -0.061, "high": 0.141}, "finalists": 7, "cutoff": "2024-11-29", "opened_at": "2026-12-28T10:00:00+00:00",
              "first_date": "2024-11-29", "last_date": "2026-11-27",
              "metrics": {"total_return": 0.314, "sharpe": 1.12, "max_drawdown": -0.1},
              "benchmark": {"total_return": 0.279, "sharpe": 0.94, "max_drawdown": -0.2}},
}
SCORE = {"total": 80, "raw": 80, "cap": None, "provisional": False, "parts": [
    {"key": "sans", "points": 24, "max": 30}, {"key": "capraz", "points": 21, "max": 25}, {"key": "parametre", "points": 15, "max": 15},
    {"key": "final", "points": 10, "max": 20}, {"key": "risk", "points": 10, "max": 10, "checks": {"cost": True, "drawdown": True, "best": True}}]}
REPORT = [
    {"key": "ne", "lines": [{"text": "# Fikrim: fiyat 50 günlük ortalamanın üstündeyken içeride", "own": True},
                            {"text": "Geliştirme döneminde günlerin %62 kadarında pozisyondaydı, 46 işlem yaptı."}]},
    {"key": "sonuc", "lines": [{"text": "Puanı 80 / 100."}, {"text": "Geçtiği adımlar: Şans · Parametre · Çapraz"},
                               {"text": "Final sınırda: riske göre al-tut'u geçti ama finale giren 7 aday sayılınca şansla çıkma olasılığı %35."}]},
    {"key": "guclu", "lines": [{"text": "Komşu ayarlarda da çalışıyor: sonuç tek bir sayıya bağlı değil."}]},
    {"key": "zayif", "lines": [{"text": "Final dönemindeki üstünlük şanstan ayırt edilemiyor."}]},
    {"key": "sonraki", "lines": [{"text": "Kodu değiştirmeden sanal takibe al ve yeni veriyi bekle."}]}]
COMMENT = {"date": "2026-12-28", "parts": {
    "logic": "Fiyat <b>50 günlük</b> ortalamanın üstündeyken içeride kalır.", "periods": "2020 yılında kazandı, 2022 yılında geride kaldı.",
    "steps": "Şans testini geçti, finalde sınırda kaldı.", "risks": "Yatay piyasada sık işlem yapar."}}
COMMENT_BOX, WRITE = f"{SCORE_BOX} .yz-yorumu", f"{SCORE_BOX} [data-islem=yorum-yazdir]"
WAITING = {name: {"status": "bekliyor"} for name in PASSED}


def stored(status="bitti", steps=PASSED, **more):
    return {"id": 900, "record": "1", "name": "Örnek", "lists": ["SP100", "FTSE100"], "candidate_id": 1, "created_at": "2026-12-28T10:00:00+00:00",
            "message": "", "steps": steps, "status": status, **({"score": SCORE, "report": REPORT} if status == "bitti" else {}), **more}


def own_test(app, days):
    """Aday kimliği koda bağlıdır: her sınama kendi ayarıyla yeni adaydır."""
    app.open()
    clear_history(app)
    run_test(app, CODE.replace("20", str(days)))
    app.page.unroute("**/api/history")
    open_history(app, weak=False)
    open_detail(app, ROW)


def show_stored(app, exam, refused=None):
    app.page.route(RECORD, lambda route: route.fulfill(json={"exam": exam, "refused": refused}))
    own_test(app, 20)


def begin(app, lists=("Emtia",)):
    app.page.click(BUTTON)
    app.page.wait_for_selector(QUESTION)
    for box in app.page.locator(f"{QUESTION} input").all():
        box.set_checked(box.get_attribute("value") in lists)
    app.page.click(f"{QUESTION} [data-islem=testi-baslat]")
    app.page.wait_for_selector(STEPS)


def until(app, *states):
    app._wait("(states) => states.includes(document.querySelector('.sinav-dugmesi')?.dataset.durum)", list(states), RUN_TIMEOUT,
              f"Strateji testi {states} olmadı")


def results(app):
    return dict(app.page.eval_on_selector_all(STEPS, "rows => rows.map((row) => [row.dataset.adim, row.dataset.sinav])"))


def test_one_click_runs_the_four_steps_and_shows_the_stored_result_again(app):
    own_test(app, 21)
    assert app.page.inner_text(BUTTON) == "Stratejiyi test et" and app.page.locator(STEPS).count() == 0
    app.page.click(BUTTON)
    app.page.wait_for_selector(QUESTION)
    chosen = app.page.eval_on_selector_all(f"{QUESTION} input:checked", "boxes => boxes.map((box) => box.value)")
    assert chosen == ["SP100", "FTSE100"]
    question = app.page.inner_text(QUESTION)
    assert "Çapraz test hangi listelerde yapılsın?" in question and "final dönemi de açılır" in question and "önerilen" in question
    app.page.click(f"{QUESTION} [data-islem=vazgec]")
    assert app.page.locator(QUESTION).count() == 0

    begin(app)
    until(app, "bitti")
    done = results(app)
    assert list(done) == ["sans", "parametre", "capraz", "final"]
    failed = [name for name in ("sans", "parametre", "capraz") if done[name] in ("kaldi", "yok")]
    assert failed and done["final"] == "acilmadi"  # sahte fiyat rastgele yürür: kural şans testini geçemez
    assert "Açılmadı" in app.page.inner_text(f"{STEPS}[data-adim=final]")
    total = int(app.page.inner_text(f"{SCORE_BOX} .puan-toplami b"))
    assert 0 <= total <= (40 if "sans" in failed else 60)
    assert "0 / 25" in app.page.inner_text(f"{STEPS}[data-adim=final]")  # açılmayan final 0 puan
    names = app.page.locator(f"{DETAIL} .rapor-sinavlari .sinav-adi").all_text_contents()
    assert "İki kat maliyet" in names and not {"Şans testi", "Komşu ayarlar", "Başka semboller", "Final dönem"} & set(names)

    for name in done:  # satıra basınca ayrıntısı aynı pencerede açılır, ikinci basış kapatır
        app.page.click(f"{STEPS}[data-adim={name}] > button")
        assert app.page.inner_text(f"{STEPS}[data-adim={name}] .adim-ayrintisi").strip()
        assert app.page.locator(f"{DETAIL} .adim-ayrintisi").count() == 1
    app.page.click(f"{STEPS}[data-adim=final] > button")
    assert app.page.locator(f"{DETAIL} .adim-ayrintisi").count() == 0

    app.page.keyboard.press("Escape")
    app.page.wait_for_selector(DETAIL, state="hidden")
    posts = []
    app.page.on("request", lambda request: posts.append(request.url) if request.method == "POST" and "strategy-exam" in request.url else None)
    app.page.click(f"{TABLE} button[data-islem=rapor]")
    app.page.wait_for_selector(STEPS)
    settle(app)
    assert results(app) == done and app.page.inner_text(BUTTON) == "Rapora git"
    app.page.click(BUTTON)
    assert app.page.evaluate("document.activeElement.innerText").startswith(app.page.inner_text(SCORE_BOX)[:20])  # görünür bir şey olur
    assert posts == [] and app.page.locator(QUESTION).count() == 0
    assert app.problems == []


def test_stopped_test_goes_on_from_where_it_was(app):
    own_test(app, 22)
    begin(app)
    assert app.page.inner_text(BUTTON).startswith("Durdur")
    app.page.click(BUTTON)
    until(app, "durduruldu")
    assert "bekliyor" in results(app).values()
    assert app.page.inner_text(BUTTON) == "Kaldığı yerden sürdür"
    app.page.click(BUTTON)
    until(app, "bitti")
    assert app.page.locator(QUESTION).count() == 0 and "bekliyor" not in results(app).values()
    assert app.problems == []


def test_running_step_shows_its_progress(app):
    steps = {**WAITING, "sans": PASSED["sans"], "parametre": {"status": "calisiyor"}}
    answer = {"exam": stored("calisiyor", steps, progress={"done": 3, "total": 8, "seconds_left": 4})}
    app.page.route("**/api/strategy-exam/900", lambda route: route.fulfill(json=answer["exam"]))
    show_stored(app, answer["exam"])
    row = f"{STEPS}[data-adim=parametre]"
    assert "Komşu ayar 3 / 8" in app.page.inner_text(row) and app.page.locator(f"{row} progress").get_attribute("value") == "3"
    assert app.page.inner_text(BUTTON) == "Durdur · 2 / 4"
    assert "Sırada" in app.page.inner_text(f"{STEPS}[data-adim=final]")
    app.page.click(f"{STEPS}[data-adim=sans] > button")  # açık ayrıntı ve odak, ilerleme yenilenince kaybolmaz
    answer["exam"] = stored()
    until(app, "bitti")
    assert app.page.locator(f"{STEPS}[data-adim=sans] .adim-ayrintisi").count() == 1
    assert app.page.evaluate("() => document.activeElement.closest('.sinav-adimi')?.dataset.adim") == "sans"
    assert app.problems == []


def test_stop_button_waits_until_the_test_really_stops(app):
    """Süren çalıştırma bitmeden durmaz (uzun listede bir dakika sürebilir): o arada düğme yeniden "Durdur" olmaz."""
    steps = {**WAITING, "sans": PASSED["sans"], "parametre": PASSED["parametre"], "capraz": {"status": "calisiyor"}}
    answer = {"exam": stored("calisiyor", steps)}
    app.page.route("**/api/strategy-exam/900", lambda route: route.fulfill(json=answer["exam"]))
    app.page.route("**/api/strategy-exam/900/stop", lambda route: route.fulfill(json={"status": "durduruluyor"}))
    show_stored(app, answer["exam"])
    app.page.click(BUTTON)
    for _ in range(2):
        with app.page.expect_response("**/api/strategy-exam/900"):
            pass
    app.page.wait_for_timeout(100)
    assert app.page.inner_text(BUTTON) == "Durduruluyor…" and app.page.is_disabled(BUTTON)
    answer["exam"] = stored("durduruldu", {**steps, "capraz": {"status": "bekliyor"}})
    until(app, "durduruldu")
    assert app.page.is_enabled(BUTTON) and app.page.inner_text(BUTTON) == "Kaldığı yerden sürdür"


def test_failed_stop_says_so_and_other_exams_stay_still(app):
    """İlerleme yenilenirken durdurma hatası silinmez, öteki sınavların açık açıklaması kapanmaz."""
    steps = {**WAITING, "sans": PASSED["sans"], "parametre": PASSED["parametre"], "capraz": {"status": "calisiyor"}}
    app.page.route("**/api/strategy-exam/900", lambda route: route.fulfill(json=stored("calisiyor", steps)))
    app.page.route("**/api/strategy-exam/900/stop", lambda route: route.fulfill(status=500, json={"detail": "Durdurulamadı (deneme)"}))
    show_stored(app, stored("calisiyor", steps))
    app.page.click(BUTTON)
    app.page.wait_for_function("() => document.querySelector('.sinav-yeri').textContent.includes('Durdurulamadı (deneme)')")
    app.page.focus(f"{DETAIL} .rapor-sinavlari li:last-child .soru")
    for _ in range(2):
        with app.page.expect_response("**/api/strategy-exam/900"):
            pass
    app.page.wait_for_timeout(100)
    assert "Durdurulamadı (deneme)" in app.page.inner_text(f"{DETAIL} .sinav-yeri")
    assert app.page.evaluate("() => document.activeElement.className") == "soru"


@pytest.mark.parametrize("state", ["durduruldu", "bitti"])
def test_lists_can_be_changed_when_one_no_longer_works(app, state):
    """Silinen liste: sürdürme reddedilince ya da çapraz test ölçülemeyince listeler yeniden sorulur."""
    cross = {"status": "bekliyor"} if state == "durduruldu" else {"status": "yok", "error": "Bilinmeyen ya da boş liste: Benim"}
    exam = stored(state, {**WAITING, "sans": PASSED["sans"], "parametre": PASSED["parametre"], "capraz": cross}, lists=["Benim", "Emtia"])
    show_stored(app, exam)
    app.page.route("**/api/strategy-exam", lambda route: route.fulfill(status=400, json={"detail": "Bilinmeyen ya da boş liste: Benim"}))
    app.page.click(BUTTON)
    app.page.wait_for_selector(QUESTION)
    assert app.page.eval_on_selector_all(f"{QUESTION} input:checked", "boxes => boxes.map((box) => box.value)") == ["Emtia"]
    if state == "durduruldu":
        assert "Bilinmeyen ya da boş liste" in app.page.inner_text(f"{DETAIL} .sinav-yeri")


def test_final_opened_earlier_is_not_called_unread(app):
    """Finali eski düğmeyle açılmış aday üç adımdan birinde kalırsa: "okunmadı" denmez, ne zaman açıldığı yazar."""
    closed = {"status": "acilmadi", "reason": ["sans"], "opened_at": "2026-12-20T09:00:00+00:00"}
    show_stored(app, stored(steps={**PASSED, "sans": {**PASSED["sans"], "status": "kaldi"}, "final": closed}))
    app.page.click(f"{STEPS}[data-adim=final] > button")
    text = app.page.inner_text(f"{STEPS}[data-adim=final] .adim-ayrintisi")
    assert "20.12.2026" in text and "harcanmadı" not in text and "okunmadı" not in text


def test_details_of_a_test_that_reached_the_final(app):
    show_stored(app, stored())
    texts = {}
    for name in PASSED:
        app.page.click(f"{STEPS}[data-adim={name}] > button")
        texts[name] = app.page.inner_text(f"{STEPS}[data-adim={name}]")
        if name == "parametre":
            assert app.page.inner_text(f"{DETAIL} .komsu-tablosu td[data-kendi]") == "0,81"
    assert "%3,1" in texts["sans"] and "640" in texts["sans"]
    assert "78" in texts["parametre"] and "0,66" in texts["parametre"]
    for expected in ("131 / 201", "SP100", "67 / 101", "+%18,4", "Birlikte"):
        assert expected in texts["capraz"], expected
    for expected in ("+%31,4", "+%27,9", "7", "28.12.2026 günü", "%35"):
        assert expected in texts["final"], expected
    assert app.problems == []


def test_score_and_where_it_comes_from(app):
    show_stored(app, stored(score=SCORE))
    text = app.page.inner_text(SCORE_BOX)
    assert app.page.inner_text(f"{SCORE_BOX} .puan-toplami") == "80 / 100"
    rows = app.page.eval_on_selector_all(f"{SCORE_BOX} .puan-satiri", "rows => rows.map((row) => row.innerText.split(/\\s*\\n\\s*/))")
    assert [(row[0], row[-1]) for row in rows] == [("Şans", "24 / 30"), ("Çapraz", "21 / 25"), ("Parametre", "15 / 15"),
                                                   ("Final", "10 / 20"), ("Risk ve maliyet", "10 / 10")]
    assert "Puan geçmişi ölçer, geleceği garanti etmez." in text and "en çok" not in text
    assert "24 / 30" in app.page.inner_text(f"{STEPS}[data-adim=sans]")
    first = app.page.evaluate("() => document.querySelector('.rapor-govdesi').firstElementChild.className")
    assert "strateji-puani" in first  # raporun başında


def test_written_report_stands_beside_the_score(app):
    show_stored(app, stored())
    parts = app.page.locator(f"{SCORE_BOX} .rapor-yazisi > p").all_inner_texts()
    assert [text.partition(":")[0] for text in parts] == ["Ne yapıyor", "Sonuç", "En güçlü yanı", "En zayıf yanı", "Sonraki adım"]
    assert "Fikrim: fiyat 50 günlük" in parts[0] and "#" not in parts[0] and "46 işlem" in parts[0]
    assert "içeride. Geliştirme" in parts[0] and "Çapraz. Final" in parts[1]  # noktasız cümle sonrakine yapışmaz
    assert "finale giren 7 aday" in parts[1] and parts[4].endswith("yeni veriyi bekle.")


def test_report_opens_by_itself_when_the_test_ends(app):
    running = stored("calisiyor", {**PASSED, "final": {"status": "calisiyor"}})
    answers = [running, running, stored()]
    app.page.route("**/api/strategy-exam/900", lambda route: route.fulfill(json=answers.pop(0) if len(answers) > 1 else answers[0]))
    show_stored(app, running)
    assert not app.page.is_visible(SCORE_BOX)
    app.page.eval_on_selector(".rapor-govdesi", "body => { body.scrollTop = body.scrollHeight; }")
    app.page.wait_for_selector(f"{SCORE_BOX} .rapor-yazisi")
    app.page.wait_for_function("""() => { const box = document.querySelector('.strateji-puani .puan-toplami').getBoundingClientRect();
        const body = document.querySelector('.rapor-govdesi').getBoundingClientRect(); return box.top >= body.top && box.bottom <= body.bottom; }""")


def test_ai_comment_is_asked_for_and_appears_by_itself(app):
    exam = stored(comment=None)
    app.page.route("**/api/strategy-exam/900", lambda route: route.fulfill(json=exam))
    link_ai(app, True)
    show_stored(app, exam)
    assert app.page.inner_text(WRITE) == "Yapay zekayla ayrıntılı yazdır" and app.page.locator(COMMENT_BOX).count() == 0
    assert app.page.locator(f"{SCORE_BOX} .rapor-yazisi > p").count() == 5  # yapay zekâsız rapor eksiksiz
    app.page.clock.install()
    app.page.click(WRITE)
    app.page.wait_for_function("() => document.querySelector('.strateji-puani [role=status]')?.textContent.includes('kopyalandı')")
    text = app.page.evaluate("() => navigator.clipboard.readText()")
    assert "strategy_exam" in text and "save_exam_comment" in text and "900" in text and '"exam"' in text and "Türkçe" in text
    assert "35" not in text and "31,4" not in text  # finalin sayıları kopyalanmaz
    app.page.clock.run_for(6_000)
    assert app.page.locator(COMMENT_BOX).count() == 0
    exam["comment"] = COMMENT
    app.page.clock.run_for(6_000)
    app.page.wait_for_selector(COMMENT_BOX)
    assert app.page.locator(f"{COMMENT_BOX} h4").all_inner_texts() == ["Mantığı", "Ne zaman kazandı, ne zaman kaybetti", "Adımların yorumu", "Riskler"]
    said = app.page.inner_text(COMMENT_BOX)
    assert "Yapay zekânın yorumu · 28.12.2026 · puanı değiştirmez" in said and "<b>50 günlük</b>" in said  # metin olarak yazılır
    assert app.page.inner_text(f"{SCORE_BOX} .puan-toplami") == "80 / 100" and app.problems == []


def test_stored_ai_comment_is_shown_and_can_be_written_again(app):
    show_stored(app, stored(comment=COMMENT))
    assert "Yatay piyasada" in app.page.inner_text(COMMENT_BOX) and app.page.inner_text(WRITE) == "Yeniden yazdır"


def test_without_a_linked_ai_the_report_is_complete_and_the_button_leads_to_the_settings(app):
    link_ai(app, False)
    show_stored(app, stored(comment=None))
    assert app.page.locator(f"{SCORE_BOX} .rapor-yazisi > p").count() == 5
    app.page.click(WRITE)
    app.page.click(f"{SCORE_BOX} [role=status] button")
    app.page.wait_for_selector("#ayarlar[open], #ayarlar:not([hidden])")


def test_score_that_was_cut_says_why(app):
    show_stored(app, stored(score={**SCORE, "raw": 58, "total": 40, "cap": {"limit": 40, "step": "sans"}}))
    assert "Toplam 58; şans testini geçemediği için puan en çok 40." in app.page.inner_text(SCORE_BOX)


def test_score_with_an_unmeasured_step_is_provisional(app):
    steps = {**PASSED, "capraz": {"status": "yok", "error": "Liste yok"}}
    show_stored(app, stored(steps=steps, score={**SCORE, "provisional": True}))
    assert "Geçici puan: ölçülemeyen adım 0 sayıldı, ölçülünce değişir." in app.page.inner_text(SCORE_BOX)


def test_unfinished_test_has_no_score(app):
    show_stored(app, stored("durduruldu", {**WAITING, "sans": PASSED["sans"]}))
    assert app.page.locator(STEPS).count() == 4 and not app.page.is_visible(SCORE_BOX)
    assert "/ 30" not in app.page.inner_text(f"{STEPS}[data-adim=sans]")


@pytest.mark.parametrize("language", ["en", "de"])
def test_screen_is_translated(app, language):
    app.page.route(RECORD, lambda route: route.fulfill(json={
        "exam": stored(comment=COMMENT, score={**SCORE, "raw": 90, "total": 60, "provisional": True, "cap": {"limit": 60, "step": "capraz"}}), "refused": None}))
    open_in(app, language)
    clear_history(app)
    run_test(app, CODE)
    app.page.unroute("**/api/history")
    open_history(app, weak=False)
    open_detail(app, ROW)
    for name in PASSED:
        app.page.click(f"{STEPS}[data-adim={name}] > button")
        left = [text.replace("Gönderilen kesişim", "") for text in app.page.locator(DETAIL).inner_text().splitlines() if "@strateji" not in text and text not in COMMENT["parts"].values()]
        assert [text for text in left if set(text) & set("ışğİŞĞ")] == [], name
    assert app.problems == []


def test_result_that_cannot_be_tested_says_why(app):
    reason = "Saatlik stratejide strateji testi kapalı: çapraz test ve final o mumda çalışmıyor."
    show_stored(app, None, reason)
    assert app.page.is_disabled(BUTTON) and reason in app.page.inner_text(DETAIL)


def test_another_running_test_is_reported(app):
    show_stored(app, None)
    busy = "Başka bir strateji testi çalışıyor; bitmesini bekle ya da durdur."
    app.page.route("**/api/strategy-exam", lambda route: route.fulfill(status=409, json={"detail": busy}))
    app.page.click(BUTTON)
    app.page.click(f"{QUESTION} [data-islem=testi-baslat]")
    app.page.wait_for_function("(text) => document.querySelector('.rapor-penceresi').textContent.includes(text)", arg=busy)
    assert app.page.is_enabled(BUTTON) and app.page.inner_text(BUTTON) == "Stratejiyi test et"


def test_final_opens_only_in_the_strategy_test(app):
    open_research(app)
    run_research(app)
    select_row(app, "RSI dönüşü")
    assert app.page.locator(f"{CANDIDATE} [data-islem=final]").count() == 0
    app.page.click(f"{CANDIDATE} [data-islem=rapor]")
    app.page.wait_for_selector(BUTTON)
    assert app.page.is_enabled(BUTTON)
    assert app.page.locator("#strateji-donem").count() == 0  # tek testte final seçeneği yok
    assert app.problems == []


@pytest.mark.parametrize("font", ["inherit", "'DejaVu Sans', Verdana, sans-serif"], ids=["kendi", "genis"])
def test_screen_fits_on_a_phone(app, font):
    """`font`: uygulamanın yazı tipi gelmeden önceki geniş yazı."""
    show_stored(app, stored(score=SCORE, comment=COMMENT))
    app.page.add_style_tag(content=f".rapor-penceresi * {{ font-family: {font} !important; }}")
    app.page.set_viewport_size({"width": 390, "height": 844})
    for name in PASSED:
        app.page.click(f"{STEPS}[data-adim={name}] > button")
        assert app.page.evaluate("() => { const w = document.querySelector('.rapor-penceresi'); return w.scrollWidth <= w.clientWidth; }"), name
