"""G-1850…1854: Strateji atölyesi sayfalarının ortak görünümü: ayarlar üstte satır satır, ince çizgi, sonuç tam genişlikte."""

import pytest
from test_arastirma import (
    REPORT,
    RESEARCH_TIMEOUT,
    SUMMARY,
    candidate_report,
    close_report,
    open_research,
    run_research,
    select_row,
)
from test_capraz_test import choose_lists
from test_capraz_test import run as run_cross
from test_gecmis_listeleri import BODY, record
from test_parametre_arama import MAP_CODE, run_search, save_strategy

ROW = f"{BODY} tr[data-kayit]"
KINDS = "#gecmis-turleri button"


@pytest.fixture
def history(app):
    rows = [record(21, "Kırılım", 30.0, day=23, kind="tek"), record(22, "Kırılım", 12.0, day=23, kind="capraz"),
            record(23, "Yavaş çıkış", 84.6, day=22), record(24, "Zayıf deneme", 0.1, day=21, promising=False),
            record(25, "Dip alımı", 9.0, day=20, kind="tek") | {"period": "final"}]
    app.page.route("**/api/history", lambda route: route.fulfill(json=rows))
    app.open()
    app.open_workshop("gecmis")
    app.page.wait_for_selector(ROW)
    return app


def shown(app):
    return [int(key.split("-")[-1]) for key in app.page.eval_on_selector_all(ROW, "rows => rows.map(r => r.dataset.kayit)")]


def test_history_filters_by_kind_with_counts(history):
    page = history.page
    assert [text.split() for text in page.locator(KINDS).all_inner_texts()] == [
        ["Tek", "sembol", "2"], ["Çapraz", "test", "1"], ["Atölye", "1"]]
    page.click(f"{KINDS}[data-tur=tek]")
    assert shown(history) == [21, 25]
    page.click(f"{KINDS}[data-tur=atolye]")  # birden çok tür birlikte seçilir
    assert shown(history) == [21, 23, 25]
    page.check("#gecmis-zayiflar")
    assert shown(history) == [21, 23, 24, 25]
    assert page.inner_text(f"{KINDS}[data-tur=atolye] .sayi") == "2"
    page.click(f"{KINDS}[data-tur=tek]")
    page.click(f"{KINDS}[data-tur=atolye]")
    assert len(shown(history)) == 5
    assert history.problems == []


def test_kind_filter_drops_the_selection_of_hidden_records(history):
    history.page.locator(f"{ROW} input").nth(0).check()
    history.page.locator(f"{ROW} input").nth(1).check()
    history.page.click(f"{KINDS}[data-tur=tek]")
    assert "(2)" not in history.page.inner_text("#gecmis-karsilastir")
    assert history.page.is_disabled("#gecmis-karsilastir")


def test_kind_filter_lets_go_of_a_kind_without_records(history):
    """Süzülen türün son kaydı silinince liste boş ve süzgeçsiz kalmaz."""
    page = history.page
    page.click(f"{KINDS}[data-tur=capraz]")
    assert shown(history) == [22]
    rest = [record(21, "Kırılım", 30.0, day=23, kind="tek"), record(23, "Yavaş çıkış", 84.6, day=22)]
    page.route("**/api/history", lambda route: route.fulfill(json=rest))
    page.click("#sayfa-anasayfa")
    history.open_workshop("gecmis")
    history._wait("() => document.querySelectorAll('#gecmis-turleri [data-tur=capraz]').length === 0", None, 5_000, "Tür kalkmadı")
    assert shown(history) == [21, 23]


def test_history_is_grouped_by_day_until_a_column_sorts_it(history):
    days = history.page.locator(f"{BODY} tr.gun-satiri")
    assert days.count() == 3 and "23" in days.nth(0).inner_text() and "Aralık" in days.nth(0).inner_text()
    assert "." not in history.page.locator(f"{ROW} .tarih").first.inner_text()  # günü başlıkta: satırda yalnız saat
    history.page.click("#gecmis-tablosu th[data-sirala=getiri]")
    assert days.count() == 0
    assert "." in history.page.locator(f"{ROW} .tarih").first.inner_text()


def test_kind_is_a_dot_and_final_records_are_marked(history):
    first, last = history.page.locator(ROW).first, history.page.locator(ROW).last
    assert first.locator(".tur-noktasi").get_attribute("title") == "Tek sembol"
    colors = history.page.eval_on_selector_all(f"{ROW} .tur-noktasi", "dots => dots.map(d => getComputedStyle(d).backgroundColor)")
    assert len(set(colors[:3])) == 3
    assert "final" in last.inner_text() and "final" not in first.inner_text()


def test_history_has_no_page_title_or_explanation_line(history):
    assert history.page.locator("#gecmis .kucuk-baslik").count() == 0
    assert history.page.inner_text("#gecmis-durum") == ""


@pytest.mark.parametrize("width", [1440, 1000, 390])
def test_history_page_never_scrolls_sideways(history, width):
    history.page.set_viewport_size({"width": width, "height": 850})
    history.page.click(f"{ROW} .satir-adi")
    history.page.wait_for_selector("#gecmis .gecmis-ozeti")
    wide = history.page.evaluate("() => { const s = document.getElementById('gecmis'); return s.scrollWidth - s.clientWidth; }")
    assert wide <= 0
    box = history.page.locator("#gecmis .gecmis-ozeti").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width


# --- G-1851: Geriye dönük test ----------------------------------------------------------------------------------

CANDIDATES = "#aday-tablosu tbody tr[data-aday]"


@pytest.fixture
def backtest(app):
    open_research(app)
    app.page.click("#arastirma-kaynak [data-kaynak=kendi]")
    app.page.select_option("#arastirma-evren", "Emtia")
    app.page.click("#arastirma-baslat")
    app._wait("() => document.getElementById('arastirma-durum').dataset.durum === 'bitti'", None, RESEARCH_TIMEOUT, "Test bitmedi")
    return app


def test_backtest_results_use_the_full_width_without_a_report_column(backtest):
    page = backtest.page
    for old in ("#aday-raporu", ".arastirma-kolonlar", "#arastirma-ayarlar-dugmesi"):
        assert page.locator(old).count() == 0, old
    assert "Büyüt" not in page.inner_text("#arastirma")
    area, table = (page.locator(name).bounding_box() for name in ("#arastirma", "#aday-tablosu"))
    assert table["width"] > area["width"] * 0.9
    assert backtest.problems == []


def test_candidate_summary_opens_under_its_row_and_closes_again(backtest):
    page = backtest.page
    select_row(backtest)
    above = page.eval_on_selector(SUMMARY, "node => node.closest('tr').previousElementSibling.className")
    assert "acik" in above.split()
    box, report = page.locator(SUMMARY).bounding_box(), page.locator(f"{SUMMARY} [data-islem=rapor]").bounding_box()
    save = page.locator(f"{SUMMARY} [data-islem=kaydet]").bounding_box()
    assert save["x"] < box["x"] + box["width"] / 2 < report["x"]  # işlemler solda, "Raporu aç" sağda
    page.locator(f"{CANDIDATES} .satir-adi").first.click()
    page.wait_for_selector(SUMMARY, state="detached")
    assert page.locator(f"{CANDIDATES} .satir-adi").first.get_attribute("aria-expanded") == "false"
    assert backtest.problems == []


def test_backtest_tabs_show_one_list_and_its_count(backtest):
    page = backtest.page
    tabs = {"aday": "#aday-tablosu", "kayitli": "#kayitli-fikirler", "takip": "#acik-takipler"}
    assert page.inner_text("[data-bolum=aday] .sayi") == "1"
    for name in ("kayitli", "takip", "aday"):
        page.click(f"[data-bolum={name}]")
        assert [key for key, area in tabs.items() if page.is_visible(f"#bolum-{key}") and page.locator(area).count()] == [name]
    assert backtest.problems == []


def test_typed_candidate_name_survives_a_redraw_of_the_list(backtest):
    """Test sürerken liste her cevapta yeniden çizilir: açık özet ve yazılan ad yerinde kalır."""
    page = backtest.page
    select_row(backtest)
    page.fill(f"{SUMMARY} .aday-kayit-adi", "Yarım kalan ad")
    page.uncheck("#arastirma-karsilastir")  # tabloyu yeniden çizer
    assert page.locator("#aday-tablosu tr.karsilastirma-satiri").count() == 0
    assert page.input_value(f"{SUMMARY} .aday-kayit-adi") == "Yarım kalan ad"
    assert page.locator(SUMMARY).count() == 1
    assert backtest.problems == []


@pytest.mark.parametrize("width", [390, 1000, 1440])
def test_backtest_page_never_scrolls_sideways(backtest, width):
    page = backtest.page
    page.set_viewport_size({"width": width, "height": 900})
    select_row(backtest)
    assert page.eval_on_selector("#arastirma", "node => node.scrollWidth - node.clientWidth") <= 0


def test_overwrite_is_asked_on_the_button_that_does_it(backtest):
    """Raporda verilen "üstüne yaz" onayı özetteki "Kaydet"i sessizce üstüne yazar hâle getirmez."""
    page = backtest.page
    select_row(backtest)
    page.click(f"{SUMMARY} [data-islem=kaydet]")
    page.wait_for_selector(f'{SUMMARY} [data-kayit-durumu]:has-text("Kaydedildi")')
    candidate_report(backtest)
    page.click(f"{REPORT} [data-islem=kaydet]")
    page.wait_for_selector(f'{REPORT} [data-islem=kaydet]:text-is("Üstüne yaz?")')
    close_report(backtest)
    assert page.inner_text(f"{SUMMARY} [data-islem=kaydet]") == "Üstüne yaz?"
    assert all("409" in problem for problem in backtest.problems), backtest.problems


def test_finished_final_test_leaves_another_open_report_alone(app):
    held = []
    app.page.route("**/final", lambda route: held.append(route))
    open_research(app)
    run_research(app)
    select_row(app, "RSI dönüşü")
    app.page.click(f"{SUMMARY} [data-islem=final]")
    app.page.click(f"{SUMMARY} [data-islem=final]")
    select_row(app, "Ortalama üstü")
    candidate_report(app)
    with app.page.expect_response("**/final", timeout=60_000):
        held[0].continue_()
    app.page.wait_for_timeout(1_500)  # rapor değişseydi bu sürede değişirdi
    assert app.page.inner_text(f"{REPORT} h2") == "Ortalama üstü"
    assert app.problems == []


def test_evidence_tip_is_not_cut_by_the_tracking_table(app):
    app.open()
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=takip]")
    app.page.hover("#takip-kanit .soru")
    seen = app.page.evaluate("""() => {
        const tip = document.querySelector('#takip-kanit .soru-metin');
        tip.append(...Array.from({length: 8}, () => Object.assign(document.createElement('span'), {textContent: 'uzun açıklama satırı'})));
        const box = tip.getBoundingClientRect();
        return document.elementFromPoint(box.left + 12, box.bottom - 10)?.closest('.soru-metin') === tip;
    }""")
    assert seen


# --- G-1852: Parametre arama --------------------------------------------------------------------------------------

RUNS = "#parametre-sonuclar"


@pytest.fixture
def param_search(app):
    app.open()
    save_strategy(app, MAP_CODE)
    run_search(app, "Harita kesişimi", {"hizli": ("5", "10", "5"), "yavas": ("40", "60", "10")})
    return app


def test_parameter_search_puts_settings_first_then_figures_ranges_map_and_runs(param_search):
    page = param_search.page
    parts = [".test-ayarlari", "#parametre-ortalama", "#parametre-araliklar", "#parametre-harita", RUNS]
    tops = [page.locator(f"#parametre {part}" if part.startswith(".") else part).bounding_box()["y"] for part in parts]
    assert tops == sorted(tops)
    start, settings = (page.locator(name).bounding_box() for name in ("#parametre-baslat", "#parametre .test-ayarlari"))
    assert start["x"] >= settings["x"] + settings["width"]
    assert page.locator("#parametre-araliklar tr[data-param=yavas] .deger-noktalari i").count() == 3
    assert param_search.problems == []


def test_parameter_row_opens_its_summary_and_the_report_button_does_not(param_search):
    page = param_search.page
    page.locator(f"{RUNS} tr[data-aday] .satir-adi").nth(1).click()
    page.wait_for_selector(f"{RUNS} .gecmis-ozeti [data-islem=atolyede-ac]")
    assert page.locator(f"{RUNS} tr[data-aday]").nth(1).get_attribute("class").split() == ["tiklanir", "acik"]
    page.locator(f"{RUNS} tr[data-aday] [data-islem=rapor]").first.click()
    page.wait_for_selector(".rapor-penceresi .rapor-govdesi")
    page.keyboard.press("Escape")
    page.wait_for_selector(".rapor-penceresi", state="hidden")
    assert page.locator(f"{RUNS} tr[data-aday]").nth(1).locator(".satir-adi").get_attribute("aria-expanded") == "true"
    assert param_search.problems == []


def test_map_cell_opens_the_summary_of_that_setting(param_search):
    page = param_search.page
    page.click('#parametre-harita td[data-params="hizli=10, yavas=60"]')
    page.wait_for_selector(f"{RUNS} .gecmis-ozeti")
    assert page.locator(f"{RUNS} tr.acik .parametre-degeri").all_inner_texts() == ["10", "60"]
    assert param_search.problems == []


@pytest.mark.parametrize("width", [390, 1000, 1440])
def test_parameter_page_never_scrolls_sideways(param_search, width):
    param_search.page.set_viewport_size({"width": width, "height": 900})
    assert param_search.page.eval_on_selector("#parametre", "node => node.scrollWidth - node.clientWidth") <= 0


# --- G-1853: Çapraz test ------------------------------------------------------------------------------------------

@pytest.fixture
def cross_test(app):
    app.open()
    app.open_workshop("capraz")
    choose_lists(app, {"BIST30", "Emtia"})
    run_cross(app)
    return app


def test_cross_test_button_counts_the_chosen_symbols(app):
    app.open()
    app.open_workshop("capraz")
    choose_lists(app, {"BIST30", "Emtia"})
    counts = app.page.eval_on_selector_all("#capraz-listeler input:checked", "boxes => boxes.map(b => Number(b.dataset.sayi))")
    assert len(counts) == 2 and app.page.inner_text("#capraz-baslat") == f"{sum(counts)} sembolde test et"
    choose_lists(app, set())
    assert app.page.inner_text("#capraz-baslat") == "Çapraz test et"
    assert app.problems == []


def test_cross_test_draws_one_dot_per_symbol_and_filters_by_list(cross_test):
    page = cross_test.page
    symbols = page.locator("#capraz-semboller tbody tr")
    counts = {name: int(page.inner_text(f"#capraz-sekmeleri [data-liste={name}] .sayi")) for name in ("BIST30", "Emtia")}
    strips = page.locator("#capraz-ozet .nokta-seridi")
    assert strips.count() == 2 and 0 < strips.nth(1).locator("path:not(.orta)").count() <= counts["Emtia"]
    page.click("#capraz-rakamlar [data-liste=Emtia]")  # rakam da süzer, ikinci basış geri alır
    assert symbols.count() == counts["Emtia"]
    page.click("#capraz-rakamlar [data-liste=Emtia]")
    assert page.get_attribute("#capraz-sekmeleri [data-liste='']", "aria-pressed") == "true"
    page.click("#capraz-hepsi")
    assert symbols.count() == sum(counts.values()) and page.is_hidden("#capraz-hepsi")
    assert cross_test.problems == []


def test_cross_test_notes_have_their_own_tab(cross_test):
    page = cross_test.page
    assert page.is_hidden("#capraz-notlar") and page.is_visible("#capraz-semboller")
    page.click("#capraz-not-sekmesi")
    assert page.is_visible("#capraz-notlar") and page.is_hidden("#capraz-semboller")
    assert page.locator("#capraz-notlar li").count() == int(page.inner_text("#capraz-not-sekmesi .sayi"))
    page.click("#capraz-sekmeleri [data-liste=Emtia]")
    assert page.is_hidden("#capraz-notlar") and page.is_visible("#capraz-semboller")
    assert cross_test.problems == []


@pytest.mark.parametrize("width", [390, 1000, 1440])
def test_cross_test_page_never_scrolls_sideways(cross_test, width):
    cross_test.page.set_viewport_size({"width": width, "height": 900})
    assert cross_test.page.eval_on_selector("#capraz", "node => node.scrollWidth - node.clientWidth") <= 0


# --- G-1854: Strateji karması -------------------------------------------------------------------------------------

@pytest.fixture
def mix(app):
    app.open()
    app.open_workshop("karma")
    for index in range(2):
        app.page.locator("#portfoy-kollar .portfoy-hedef").nth(index).select_option("Emtia")
    app.page.click("#portfoy-test-et")
    app._wait("() => document.getElementById('portfoy-durum').dataset.durum === 'tamam'", None, 90_000, "Karma testi bitmedi")
    return app


def test_mix_strategy_keeps_its_colour_everywhere(mix):
    page = mix.page
    color = "nodes => nodes.map(n => getComputedStyle(n).backgroundColor)"
    top = page.eval_on_selector_all("#portfoy-kollar .tur-noktasi", color)
    assert len(set(top)) == 2
    assert page.eval_on_selector_all("#portfoy-tablosu tbody .tur-noktasi", color) == top
    assert page.eval_on_selector_all("#portfoy-korelasyon tbody .tur-noktasi", color) == top
    legend = page.eval_on_selector_all("#portfoy-grafigi .nokta", color)
    assert legend[1:3] == top and len(legend) == 4  # al-tut, iki strateji, karma
    page.click("#portfoy-kollar .portfoy-sil >> nth=0")
    assert page.eval_on_selector_all("#portfoy-kollar .tur-noktasi", color) == top[:1]  # kalan strateji ilk renge geçer
    assert mix.problems == []


def test_mix_curve_names_show_the_final_returns(mix):
    names = mix.page.eval_on_selector_all("#portfoy-grafigi .aciklama-ogesi", "nodes => nodes.map(n => n.textContent)")
    assert names[0].startswith("Al-tut") and names[-1].startswith("Karma") and all("%" in name for name in names)
    total = mix.page.inner_text("#portfoy-ozet .buyuk-rakam >> nth=0")
    assert "Karma getirisi" in total and "al-tut" in total


def test_mix_result_has_five_figures_and_three_tabs(mix):
    page = mix.page
    assert page.locator("#portfoy-ozet .buyuk-rakam").count() == 5
    areas = {"tablo": "#portfoy-tablosu", "benzerlik": "#portfoy-korelasyon", "notlar": "#portfoy-notlar"}
    for name, shown in areas.items():
        page.click(f"#portfoy-sekmeleri [data-bolum={name}]")
        assert [area for area in areas.values() if page.is_visible(area)] == [shown]
    assert page.inner_text("#portfoy-sekmeleri [data-bolum=tablo] .sayi") == "2"
    assert page.locator("#portfoy-notlar > *").count() == int(page.inner_text("#portfoy-sekmeleri [data-bolum=notlar] .sayi"))
    assert mix.problems == []


def test_mix_results_stay_hidden_until_the_first_test(app):
    app.open()
    app.open_workshop("karma")
    assert app.page.is_hidden("#portfoy-sonuclar") and app.page.is_visible("#portfoy-test-et")


@pytest.mark.parametrize("width", [390, 1000, 1440])
def test_mix_page_never_scrolls_sideways(mix, width):
    mix.page.set_viewport_size({"width": width, "height": 900})
    assert mix.page.eval_on_selector("#karma", "node => node.scrollWidth - node.clientWidth") <= 0


SURVIVORSHIP = "Hayatta kalma yanlılığı: bugünkü üyeler geçmişe uygulandı"


def test_mix_warns_next_to_the_return_when_results_are_inflated(app):
    def biased(route):
        response = route.fetch()
        route.fulfill(response=response, json=response.json() | {"survivorship": SURVIVORSHIP, "failed": {"XX": "yok"}})

    app.page.route("**/api/strategy/portfolio", biased)
    app.open()
    app.open_workshop("karma")
    app.page.click("#portfoy-test-et")
    app._wait("() => document.getElementById('portfoy-durum').dataset.durum === 'tamam'", None, 90_000, "Karma testi bitmedi")
    signs = app.page.locator("#portfoy-ozet .buyuk-rakam >> nth=0 >> .uyari-isareti")
    assert signs.first.is_visible()
    texts = " ".join(signs.evaluate_all("nodes => nodes.map(n => n.title)"))
    assert SURVIVORSHIP in texts and "XX" in texts
    assert app.problems == []


def test_cross_test_warns_on_the_list_whose_results_are_inflated(app):
    def biased(route):
        response = route.fetch()
        route.fulfill(response=response, json=response.json() | {"survivorship": SURVIVORSHIP})

    app.page.route("**/api/strategy/batch", biased)
    app.open()
    app.open_workshop("capraz")
    choose_lists(app, {"Emtia"})
    run_cross(app)
    titles = app.page.eval_on_selector_all("#capraz-rakamlar [data-liste=Emtia] .uyari-isareti", "nodes => nodes.map(n => n.title)")
    assert SURVIVORSHIP in " ".join(titles)
    assert app.problems == []
