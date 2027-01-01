"""G-1820…1824: satır yalnız özet açar; "Raporu aç" özeti büyüyen, sekmesiz, aşağı kayan rapor penceresine çevirir."""

import re

import pytest
from test_gecmis_arama_denemeleri import run_search
from test_gecmis_ayrintisi import CODE, DETAIL, SUMMARY, TABLE, open_detail, open_history, open_report, open_summary, settle
from test_gecmis_ayrintisi import start_with_one_test
from test_gecmis_sayfasi import clear_history, run_test

ROW = f"{TABLE} tr[data-id]"
RUNNING = "() => document.getAnimations().filter((move) => move.effect.target?.closest('.rapor-katmani')).length"


@pytest.fixture
def history(app):
    start_with_one_test(app)
    open_history(app, weak=False)
    return app


def box_of(app, selector):
    return app.page.evaluate("(s) => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }", selector)


def closed(app):
    app.page.wait_for_selector(DETAIL, state="hidden")
    assert app.page.locator(f"{DETAIL} *").count() == 0


def test_row_shows_only_a_summary(history):
    open_summary(history, ROW)
    history.page.wait_for_selector(f"{SUMMARY} canvas")
    text = history.page.inner_text(SUMMARY)
    for expected in ("Getiri", "Al-tut", "Sharpe", "En büyük düşüş", "İşlem", "Geliştirme dönemi", "Raporu aç", "Sil"):
        assert expected in text, expected
    for hidden in ("Sınavlar", "Riske göre", "Ölçüler", "Ayrıntı"):  # sınavlar ve bölümler yalnız raporda
        assert hidden not in text, hidden
    assert history.problems == []


def test_summary_has_lines_above_and_below_but_no_frame(history):
    open_summary(history, ROW)
    settle(history)
    widths = history.page.evaluate("""(s) => { const c = getComputedStyle(document.querySelector(s));
        return [c.borderTopWidth, c.borderRightWidth, c.borderBottomWidth, c.borderLeftWidth]; }""", SUMMARY)
    row = history.page.evaluate("""(s) => { const c = getComputedStyle(document.querySelector(`${s} td`));
        return [c.borderTopWidth, c.borderBottomWidth]; }""", ROW)
    assert widths == ["0px", "0px", "1px", "0px"] and row == ["1px", "1px"]


def test_buttons_are_left_report_is_top_right_and_delete_is_bottom_right(history):
    open_summary(history, ROW)
    settle(history)
    frame = box_of(history, SUMMARY)
    send = box_of(history, f"{SUMMARY} button[data-islem=gonder-test]")
    report = box_of(history, f"{SUMMARY} button[data-islem=rapor]")
    delete = box_of(history, f"{SUMMARY} button[data-islem=sil]")
    assert send[0] - frame[0] < 20 and frame[2] - report[2] < 20 and frame[2] - delete[2] < 20
    assert report[1] - frame[1] < 20 and frame[3] - delete[3] < 20


def test_summary_slides_open_and_shut(history):
    name = f"{ROW} .satir-adi"
    history.page.click(name)
    history.page.wait_for_selector(SUMMARY)
    assert history.page.get_attribute(name, "aria-expanded") == "true"
    settle(history)
    history.page.click(name)
    assert history.page.evaluate("(s) => document.querySelector(s).getAnimations().length", SUMMARY) == 1  # hemen kaybolmaz
    history.page.wait_for_selector(SUMMARY, state="detached")
    assert history.page.get_attribute(name, "aria-expanded") == "false"


def test_window_grows_from_the_row_and_shrinks_back(history):
    open_summary(history, ROW)
    settle(history)
    row, summary = box_of(history, ROW), box_of(history, SUMMARY)
    history.page.evaluate("""() => { const play = Element.prototype.animate; window.frames_ = [];
        Element.prototype.animate = function (frames, options) {
          if (this.className === 'rapor-cizgisi') window.frames_.push([frames, options.direction ?? 'normal']);
          return play.call(this, frames, options); }; }""")
    history.page.click(f"{SUMMARY} button[data-islem=rapor]")
    history.page.wait_for_function("() => window.frames_.length === 1")
    settle(history)
    history.page.keyboard.press("Escape")
    closed(history)
    (opening, forward), (closing, back) = history.page.evaluate("() => window.frames_")
    assert (forward, back) == ("normal", "reverse")
    assert abs(float(opening[0]["top"][:-2]) - row[1]) < 2 and abs(float(opening[0]["left"][:-2]) - row[0]) < 2
    assert float(opening[0]["height"][:-2]) > (row[3] - row[1]) + 50 < summary[3] - row[1]  # satır ve özeti birlikte
    assert abs(float(closing[0]["top"][:-2]) - row[1]) < 2
    assert history.page.evaluate("() => document.activeElement.className") == "satir-adi"  # odak satıra döner
    assert history.problems == []


@pytest.mark.parametrize("way", ["button", "shade", "early"])
def test_window_closes_every_way(history, way):
    open_summary(history, ROW)
    if way == "early":  # açılırken kapatma: geldiği yoldan döner
        history.page.click(f"{SUMMARY} button[data-islem=rapor]")
        history.page.wait_for_selector(f"{DETAIL} .rapor-govdesi")
        history.page.keyboard.press("Escape")
    else:
        open_report(history)
        if way == "button":
            history.page.click(".rapor-kapat")
        else:
            history.page.mouse.click(4, 4)
    closed(history)
    assert history.page.is_visible(SUMMARY) and history.problems == []


def test_reduced_motion_opens_and_closes_at_once(history):
    history.page.emulate_media(reduced_motion="reduce")
    open_summary(history, ROW)
    history.page.click(f"{SUMMARY} button[data-islem=rapor]")
    history.page.wait_for_selector(f"{DETAIL} .rapor-govdesi")
    assert history.page.evaluate(RUNNING) == 0
    history.page.keyboard.press("Escape")
    closed(history)


def test_report_is_one_scrolling_page_with_every_section(history):
    open_detail(history, ROW)
    assert history.page.locator(f"{DETAIL} [role=tab]").count() == 0
    titles = " | ".join(history.page.locator(f"{DETAIL} .rapor-basligi").all_text_contents())
    for title in ("Sermaye eğrisi", "Sınavlar", "Ölçüler", "Yıllar", "En büyük düşüşler", "Aylara göre getiri", "İşlemler (", "Kod"):
        assert title in titles, title
    assert history.page.evaluate("""() => { const b = document.querySelector('.rapor-govdesi'); b.scrollTop = 1e6;
        return b.scrollTop > 0 && b.scrollWidth <= b.clientWidth; }""")
    folded = history.page.locator(f"{DETAIL} .rapor-islemleri tbody tr:visible").count()
    history.page.click(f"{DETAIL} button[data-islem=gerisi]")
    assert folded == 20 < history.page.locator(f"{DETAIL} .rapor-islemleri tbody tr:visible").count()
    assert history.problems == []


def test_old_record_opens_without_the_new_sections(history):
    def old(route):
        data = route.fetch().json()
        for name in ("monthly", "drawdowns", "trade_list", "yearly", "curves"):
            (data.get("detail") or {}).pop(name, None)
        route.fulfill(json=data)

    key = history.page.get_attribute(ROW, "data-id")
    history.page.route(f"**/api/history/{key}", old)
    open_detail(history, ROW)
    titles = " | ".join(history.page.locator(f"{DETAIL} .rapor-basligi").all_text_contents())
    assert "Ölçüler" in titles and "Aylara göre getiri" not in titles and "İşlemler" not in titles
    assert "testi yeniden yap" in history.page.inner_text(f"{DETAIL} .egri-kutusu")
    assert history.problems == []


def test_report_scrolls_whole_and_fits_on_a_phone(history):
    history.page.set_viewport_size({"width": 390, "height": 844})
    history.page.click(f"{ROW} .satir-adi")
    open_report(history)
    fits = history.page.evaluate("""() => { const w = document.querySelector('.rapor-penceresi'); w.scrollTop = 1e6;
        return w.scrollTop > 0 && w.scrollWidth <= w.clientWidth; }""")
    assert fits
    code = history.page.locator(f"{DETAIL} .aday-kodu")
    title = history.page.locator(f"{DETAIL} .rapor-basligi", has_text=re.compile("^Kod$"))
    assert code.count() == title.count() == 1 and code.is_hidden() and title.is_hidden()  # G-2240: telefonda kod yok
    history.page.set_viewport_size({"width": 701, "height": 844})
    assert code.is_visible() and title.is_visible()


def test_page_change_closes_the_window(history):
    open_detail(history, ROW)
    history.page.go_back()
    closed(history)
    assert history.problems == []


def test_delete_in_the_report_asks_first_and_removes_the_row(history):
    open_detail(history, ROW)
    delete = f"{DETAIL} button[data-islem=sil]"
    history.page.click(delete)
    assert history.page.inner_text(delete) == "Emin misin?"
    history.page.click(delete)
    history.page.wait_for_selector(ROW, state="detached")
    closed(history)


def test_parameter_search_opens_the_same_window(app):
    app.open()
    run_search(app)
    app.open_workshop("parametre")
    app.page.locator("#parametre-sonuclar tr[data-aday] button[data-islem=rapor]").first.click()
    app.page.wait_for_selector(f"{DETAIL} .egri-kutusu canvas")
    settle(app)
    assert app.page.locator(f"{DETAIL} .arama-denemeleri tbody tr").count() == 5
    before = app.page.inner_text(".rapor-adi .soluk-not")
    app.page.locator(f"{DETAIL} .param-harita td[data-params]").last.click()  # haritadan başka ayara geçiş
    app.page.wait_for_function("(old) => document.querySelector('.rapor-adi .soluk-not').textContent !== old", arg=before)
    app.page.keyboard.press("Escape")
    closed(app)
    assert app.page.evaluate("() => document.body.dataset.sayfa") == "parametre"
    assert app.problems == []


def test_second_row_replaces_the_first_summary(app):
    app.open()
    clear_history(app)
    run_test(app, CODE)
    run_test(app, CODE.replace("20", "30"))
    app.page.unroute("**/api/history")
    open_history(app, weak=False)
    for number in (0, 1):
        app.page.locator(f"{ROW} .satir-adi").nth(number).click()
    app.page.wait_for_function("(s) => document.querySelectorAll(s).length === 1", arg=SUMMARY)
    assert app.page.locator(f"{ROW} .satir-adi").nth(1).get_attribute("aria-expanded") == "true"
    assert app.problems == []


def test_strategy_sent_from_the_parameter_search_report_lands_on_the_same_page(app):
    app.open()
    run_search(app)
    app.open_workshop("parametre")
    app.page.locator("#parametre-sonuclar tr[data-aday] button[data-islem=rapor]").first.click()
    app.page.wait_for_selector(f"{DETAIL} .rapor-govdesi")
    settle(app)
    app.page.click(f"{DETAIL} button[data-islem=gonder-parametre]")
    closed(app)
    app.page.wait_for_selector("#parametre-gonderilen", state="visible")
    assert app.page.input_value("#parametre-strateji") == "__gonderilen__"
    assert app.problems == []


def test_late_report_does_not_open_over_another_page(history):
    key = history.page.get_attribute(ROW, "data-id")
    open_summary(history, ROW)
    held = []
    history.page.route(f"**/api/history/{key}", lambda route: held.append(route))
    history.page.click(f"{SUMMARY} button[data-islem=rapor]")
    history.page.wait_for_timeout(200)
    history.page.click("#sayfa-anasayfa")
    for route in held:
        route.continue_()
    history.page.wait_for_timeout(500)
    assert held and history.page.locator(DETAIL).count() == 0


def test_report_opened_while_the_last_one_shrinks_stays_open(history):
    open_detail(history, ROW)
    history.page.keyboard.press("Escape")
    history.page.evaluate("(s) => document.querySelector(s).click()", f"{SUMMARY} button[data-islem=rapor]")  # küçülme sürerken
    history.page.wait_for_timeout(1500)
    assert history.page.locator(f"{DETAIL} .rapor-govdesi").count() == 1
    assert history.problems == []


def test_map_cells_work_when_the_search_kept_a_parameter_constant(app):
    app.open()
    session = run_search(app)

    def with_constant(route):
        data = route.fetch().json()
        for run in data["candidates"]:
            run["code_params"]["sabit"] = 14
        route.fulfill(json=data)

    app.page.route(f"**/api/research/{session}", with_constant)
    app.open_workshop("parametre")
    app.page.locator("#parametre-sonuclar tr[data-aday] button[data-islem=rapor]").first.click()
    app.page.wait_for_selector(f"{DETAIL} .param-harita td[data-params]")
    settle(app)
    before = app.page.inner_text(".rapor-adi .soluk-not")
    app.page.locator(f"{DETAIL} .param-harita td[data-params]").last.click()
    app.page.wait_for_function("(old) => document.querySelector('.rapor-adi .soluk-not').textContent !== old", arg=before)


def test_years_name_the_benchmark_they_were_measured_against(history):
    def other_benchmark(route):
        rows = route.fetch().json()
        for row in rows:
            row["assumptions"]["benchmark_label"] = "Mevduat"
        route.fulfill(json=rows)

    history.page.route("**/api/history", other_benchmark)
    history.page.reload()
    history.wait_until_ready()
    open_history(history, weak=False)
    open_detail(history, ROW)
    text = history.page.inner_text(f"{DETAIL} .rapor-govdesi")
    assert "Karşılaştırmadan iyi yıl" in text and "Al-tut'tan iyi yıl" not in text


def test_workshop_report_keeps_the_data_version_of_its_session(app):
    """G-2123: atölyeden açılan rapor da oturumun veri sürümünü taşır (başlıkta veri günü yazar)."""
    app.open()
    version = app.page.evaluate("""async () => {
        const { runItem } = await import('/static/js/report-source.js');
        return runItem({ id: 1, source: 'kendi', data_version: '2027-01-04 0a1b2c3d' }, { id: 2, name: 'Y' }).data_version;
    }""")
    assert version == "2027-01-04 0a1b2c3d"


def test_switching_to_another_setting_keeps_the_old_data_label(app):
    """G-2257: rapor aramanın başka ayarına geçince "eski veri" yazısı kayboluyordu."""
    def old(route):
        rows = route.fetch().json()
        for row in rows:
            row["validity"] = {"state": "eski", "reasons": ["neden"]}
        route.fulfill(json=rows)

    app.open()
    run_search(app)
    app.page.route("**/api/history", old)
    open_history(app)
    open_detail(app, f"{TABLE} tr[data-kayit]")
    app.page.wait_for_selector(f"{DETAIL} .param-harita td[data-params]")
    settle(app)
    assert "eski veri" in app.page.inner_text(".rapor-adi [data-uc=veri]")
    before = app.page.inner_text(".rapor-adi .soluk-not")
    app.page.locator(f"{DETAIL} .param-harita td[data-params]").last.click()
    app.page.wait_for_function("(old) => document.querySelector('.rapor-adi .soluk-not').textContent !== old", arg=before)
    assert "eski veri" in app.page.inner_text(".rapor-adi [data-uc=veri]")


LONELY = """() => [...document.querySelectorAll('.rapor-govdesi > :not(.genis)')].filter((part) => part.offsetHeight).filter((part, _, parts) =>
  parts.filter((other) => other.getBoundingClientRect().top === part.getBoundingClientRect().top).length !== 2)
  .map((part) => part.className + ' ' + part.textContent.slice(0, 20))"""


def test_no_section_leaves_the_other_half_of_the_row_empty(history):
    """G-2247: bir bölümü eksik kayıtta (düşüş tablosu yok) ve parametre aramasının haritasında sağ yarı boş kalıyordu."""
    def without_falls(route):
        data = route.fetch().json()
        (data.get("detail") or {}).pop("drawdowns", None)
        route.fulfill(json=data)

    history.page.set_viewport_size({"width": 1600, "height": 900})
    history.page.route(f"**/api/history/{history.page.get_attribute(ROW, 'data-id')}", without_falls)
    open_detail(history, ROW)
    assert "Yıllar" in history.page.inner_text(DETAIL) and "En büyük düşüşler" not in history.page.inner_text(DETAIL)
    assert history.page.evaluate(LONELY) == []
    assert history.problems == []


def test_parameter_map_fills_its_row(app):
    app.page.set_viewport_size({"width": 1600, "height": 900})
    app.open()
    run_search(app)
    app.open_workshop("parametre")
    app.page.locator("#parametre-sonuclar tr[data-aday] button[data-islem=rapor]").first.click()
    app.page.wait_for_selector(f"{DETAIL} .param-harita td[data-params]")
    settle(app)
    assert app.page.evaluate(LONELY) == []


def test_report_names_the_data_state_like_the_list_does(app):
    """G-2250: listede "eski veri" yazan kayıt raporda "veri sürümü bilinmiyor" demez."""
    app.open()
    shown = app.page.evaluate("""async () => {
        const { dataVersion } = await import('/static/js/history-detail.js');
        const day = '2027-01-04 0a1b2c3d';
        return [{ validity: { state: 'eski' } }, { validity: { state: 'bilinmiyor' } }, {}, { data_version: day },
          { data_version: day, validity: { state: 'eski' } }].map((item) => dataVersion(item).textContent);
    }""")
    assert shown[:3] == ["eski veri", "veri sürümü bilinmiyor", ""]
    assert shown[3].startswith("veri: ") and shown[4] == f"{shown[3]} · eski veri"
