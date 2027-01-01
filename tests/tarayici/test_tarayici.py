"""G-101: Tarayıcı sayfası tarayıcı testleri (sahte veri: tests/tarayici/sunucu.py)."""

import json

from test_arastirma import link_ai


def open_scanner(app):
    app.open()
    app.open_market("tarayici")
    assert app.page.is_visible("#tarayici") and not app.page.is_visible("#grafik")
    app._wait("() => document.querySelectorAll('#tarama-evren option').length > 0", None, 10_000,
              "Evren listesi gelmedi")
    open_panel(app, "formul")


def open_panel(app, name):
    """Tarayıcının kayan satırı (G-1992): "hazir", "ekle", "formul" ya da "yazi" içeriğini açar."""
    button = app.page.locator(f'#tarayici [data-panel="{name}"]')
    if button.get_attribute("aria-expanded") != "true":
        button.click()


def run_scan(app, condition, universe="Emtia"):
    open_panel(app, "formul")
    app.page.fill("#tarama-kosulu", condition)
    app.page.select_option("#tarama-evren", universe)
    app.page.click("#tarama-baslat")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              60_000, "Tarama bitmedi")


def test_scan_lists_all_symbols_for_an_always_true_condition(app):
    open_scanner(app)
    run_scan(app, "close > 0")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "tamam"
    assert app.page.inner_text("#tarama-ozet").split("\n")[:3] == ["9", "/ 9", "Emtia"]
    assert app.page.text_content("#tarama-durum") == ""  # hata yoksa durum satırı boş
    assert app.page.locator("#tarama-sonuclari tbody tr").count() == 9
    header = app.page.inner_text("#tarama-sonuclari thead")
    for text in ("Sembol", "Kapanış", "Günlük değişim", "RSI 14"):
        assert text in header
    assert app.problems == []


def test_one_tap_on_a_ready_scan_gives_the_result_table(app):
    """G-2010: hazır tarama varsayılan sayılarla seçili listede hemen çalışır ve önceki koşulun yerini alır."""
    open_scanner(app)
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.fill("#tarama-kosulu", "close > 0")
    open_panel(app, "hazir")
    app.page.click('#tarama-amaclar button[data-kosul="fiyat_sma_ustu"]')
    app.page.wait_for_selector("#tarama-sonuclari tbody tr[data-sembol]")
    assert app.page.is_hidden("#tarayici-panel")
    assert app.page.input_value("#tarama-kosulu") == "close > sma(close, 200)"
    assert app.page.locator("#tarama-kosullari .kosul-kutucugu").count() == 1
    open_panel(app, "formul")
    app.page.press("#tarama-kosulu", "Enter")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000,
              "Tarama bitmedi")
    assert "/ 9" in app.page.text_content("#tarama-ozet")
    assert app.problems == []


def test_bad_formula_shows_message(app):
    open_scanner(app)
    run_scan(app, "close + 1")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "hata"
    assert "mantıksal" in app.page.text_content("#tarama-durum").lower()
    assert all("400" in problem for problem in app.problems), app.problems


def test_bad_formula_clears_the_previous_result(app):
    """G-1204: hata satırının altında önceki taramanın hisseleri kalıyordu."""
    open_scanner(app)
    run_scan(app, "close > 0")
    assert app.page.locator("#tarama-sonuclari tbody tr[data-sembol]").count() > 0
    run_scan(app, "close + 1")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "hata"
    assert app.page.locator("#tarama-sonuclari tbody tr[data-sembol]").count() == 0


def test_clicking_a_result_opens_its_chart(app):
    open_scanner(app)
    run_scan(app, "close > 0")
    app.page.click('#tarama-sonuclari tbody tr[data-sembol="GC=F"]')
    assert app.page.is_visible("#grafik") and not app.page.is_visible("#tarayici")
    app.wait_for_legend("GC=F")
    assert app.problems == []


def test_only_one_page_is_open_at_a_time(app):
    open_scanner(app)
    app.open_workshop("arastirma")
    assert app.page.is_visible("#arastirma") and not app.page.is_visible("#tarayici")
    assert app.page.get_attribute("#sayfa-tarayici", "aria-pressed") == "false"
    app.page.click("#sayfa-arastirma")  # G-853: açık sayfanın düğmesi grafiğe döndürmez
    assert app.page.is_visible("#arastirma")
    app.page.click("#sayfa-anasayfa")  # "Anasayfa" döndürür
    assert app.page.is_visible("#grafik") and not app.page.is_visible("#arastirma")
    assert app.problems == []


# --- G-520: hazır koşul menüsü ve yan yana koşul kutucukları -------------------------------------------------------

def add_preset(app, key, group=None):
    """"+ Koşul" ile ekler; `group` verilirse koşul "Gelişmiş" altındaki o gruptadır."""
    app.page.click("#tarama-kosul-ekle")
    if group:
        open_advanced(app, group)
    app.page.click(f'#tarama-hazir button[data-kosul="{key}"]')
    app.page.wait_for_selector("#tarama-hazir", state="hidden")


def open_advanced(app, group):
    if app.page.get_attribute("#tarama-gelismis-ac", "aria-expanded") != "true":
        app.page.click("#tarama-gelismis-ac")
    app.page.click(f'#tarama-kosul-gruplari [data-grup="{group}"]')


def test_menu_has_four_groups_and_adds_chips_side_by_side(app):
    open_scanner(app)
    app.page.click("#tarama-kosul-ekle")
    assert app.page.locator("#tarama-amaclar .hazir-duzenle").first.is_hidden()  # eklemede sayı kutucukta değişir
    app.page.click("#tarama-gelismis-ac")
    headings = app.page.locator("#tarama-kosul-gruplari span").all_text_contents()
    assert headings == ["Ortalamalar", "Göstergeler", "Temel rasyolar", "Fiyat ve hacim", "Topluluk taramaları"]
    app.page.keyboard.press("Escape")
    app.page.wait_for_selector("#tarama-hazir", state="hidden")
    add_preset(app, "fiyat_sma_ustu")
    add_preset(app, "rsi_alti")
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 2
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 30)"
    # sayı kutucukta değişir, formül güncellenir
    chips.nth(1).locator('input[data-param="1"]').fill("40")
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 40)"
    # veya ile birleşir
    app.page.click("#tarama-kosullari .kosul-baglaci")
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) or (rsi(close, 14) < 40)"
    # × ile çıkarılır
    chips.nth(0).locator("button.kutucuk-sil").click()
    assert chips.count() == 1
    assert app.page.input_value("#tarama-kosulu") == "rsi(close, 14) < 40"
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000,
              "Tarama bitmedi")
    assert app.problems == []


def test_typed_condition_is_kept_as_its_own_chip(app):
    open_scanner(app)
    app.page.fill("#tarama-kosulu", "close > 0")
    add_preset(app, "zirve", "Fiyat ve hacim")
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 2
    assert "close > 0" in chips.nth(0).inner_text()
    assert app.page.input_value("#tarama-kosulu") == "(close > 0) and (close >= highest(high, 20))"
    assert app.problems == []


def test_bad_number_in_chip_is_marked_and_not_used(app):
    open_scanner(app)
    add_preset(app, "fiyat_sma_ustu")
    field = app.page.locator('#tarama-kosullari input[data-param="0"]')
    field.fill("0")
    assert field.get_attribute("aria-invalid") == "true"
    assert app.page.input_value("#tarama-kosulu") == "close > sma(close, 200)"  # son geçerli sayı kalır
    assert app.problems == []


def test_chips_are_remembered_after_reload(app):
    open_scanner(app)
    add_preset(app, "fk_alti")
    app.page.locator('#tarama-kosullari input[data-param="0"]').fill("12")
    app.page.reload()
    open_scanner(app)
    assert app.page.locator("#tarama-kosullari .kosul-kutucugu").count() == 1
    assert app.page.input_value("#tarama-kosulu") == "fk() > 0 and fk() < 12"
    assert app.problems == []


# --- G-521: ucuzluk analizi --------------------------------------------------------------------------------------

VALUATION = {
    "rows": [
        {"symbol": "THYAO.IS", "name": "Türk Hava Yolları", "sector": "Ulaştırma",
         "ratios": {"fk": {"value": 3.2, "percentile": 8.0, "years": 10.0, "sector_median": 6.0, "sector_n": 3,
                           "relative": 0.53},
                    "pddd": {"value": 0.9, "percentile": 20.0, "years": 10.0, "sector_median": 1.1, "sector_n": 3,
                             "relative": 0.82},
                    "fd_favok": {"value": None, "percentile": None, "years": 0.0, "sector_median": None,
                                 "sector_n": 0, "relative": None}},
         "verdict": {"key": "ucuz", "label": "Ucuz", "cheap": 3, "expensive": 0, "signals": 4}},
        {"symbol": "ASELS.IS", "name": "Aselsan", "sector": "Savunma",
         "ratios": {"fk": {"value": 40.0, "percentile": 96.0, "years": 10.0, "sector_median": None, "sector_n": 1,
                           "relative": None},
                    "pddd": {"value": 6.0, "percentile": 90.0, "years": 10.0, "sector_median": None, "sector_n": 1,
                             "relative": None},
                    "fd_favok": {"value": 25.0, "percentile": 60.0, "years": 10.0, "sector_median": None,
                                 "sector_n": 1, "relative": None}},
         "verdict": {"key": "pahali", "label": "Pahalı", "cheap": 0, "expensive": 2, "signals": 3}},
    ],
    "errors": {},
    "rules": {"cheap_percentile": 25, "expensive_percentile": 75, "cheap_relative": 0.8, "expensive_relative": 1.25,
              "min_peers": 3},
}


def test_valuation_table_shows_history_sector_and_verdict(app):
    open_scanner(app)
    assert not app.page.is_visible("#tarama-degerleme-baslat")  # tarama yapılmadan yok
    run_scan(app, "close > 0", universe="BIST30")
    app.page.wait_for_selector("#tarama-degerleme-baslat")
    asked = []

    def answer(route):
        asked.append(json.loads(route.request.post_data))
        route.fulfill(status=200, content_type="application/json", body=json.dumps(VALUATION))

    app.page.route("**/api/scan/valuation", answer)
    app.page.click("#tarama-degerleme-baslat")
    app.page.wait_for_selector("#tarama-degerleme-tablosu tbody tr[data-sembol]")
    assert len(asked[0]["symbols"]) == 30
    rows = app.page.locator("#tarama-degerleme-tablosu tbody tr")
    assert rows.count() == 2
    first = rows.nth(0)
    assert first.get_attribute("data-sembol") == "THYAO.IS"  # ucuz önce
    cells = first.locator("td")
    assert cells.nth(3).inner_text() == "%8" and "ucuz" in cells.nth(3).get_attribute("class")
    assert cells.nth(4).inner_text() == "0,53×" and "3 şirket" in cells.nth(4).get_attribute("title")
    assert cells.nth(11).inner_text() == "Ucuz"
    second = rows.nth(1).locator("td")
    assert second.nth(4).inner_text() == "–"  # sektörde yeterli şirket yok; kaç şirket olduğu ipucunda
    assert "1 şirketin oranı var" in second.nth(4).get_attribute("title")
    assert second.nth(11).inner_text() == "Pahalı"
    # pahalılık: "Sonuç" başlığına ikinci basış pahalıları öne alır; haplar yalnız ucuzları ya da pahalıları bırakır
    verdict = app.page.locator("#tarama-degerleme-tablosu thead th").nth(11)
    verdict.click()
    assert rows.nth(0).get_attribute("data-sembol") == "THYAO.IS"
    verdict.click()
    assert rows.nth(0).get_attribute("data-sembol") == "ASELS.IS" and rows.count() == 2
    pill = lambda key: app.page.locator(f'#tarama-degerleme-suzgec [data-sonuc="{key}"]')  # noqa: E731
    pill("pahali").click()
    assert rows.count() == 1 and rows.nth(0).get_attribute("data-sembol") == "ASELS.IS"
    pill("ucuz").click()
    assert rows.count() == 1 and rows.nth(0).get_attribute("data-sembol") == "THYAO.IS"
    assert [pill(key).locator("small").inner_text() for key in ("", "ucuz", "pahali")] == ["2", "1", "1"]  # süzmeden bağımsız
    app.page.click("#tarama-teknik")
    assert app.page.is_visible("#tarama-sonuclari") and not app.page.is_visible("#tarama-degerleme-tablosu")
    app.page.click("#tarama-degerleme-baslat")
    assert len(asked) == 1  # aynı sonuç için yeniden istenmez
    pill("pahali").click()
    rows.nth(0).click()
    assert app.page.is_visible("#grafik")
    app.wait_for_legend("ASELS.IS")
    assert app.problems == []


def test_opening_valuation_again_does_not_start_a_second_analysis(app):
    """G-1992: hesap dakikalar sürebilir; Teknik'e dönüp yeniden "Ucuzluk"a basmak aynı hesabı bir daha istemez."""
    asked, held = [], []
    app.page.route("**/api/scan/valuation", lambda route: (asked.append(1), held.append(route)))
    open_scanner(app)
    run_scan(app, "close > 0", universe="BIST30")
    for button in ("#tarama-degerleme-baslat", "#tarama-teknik", "#tarama-degerleme-baslat"):
        app.page.click(button)
    app.page.wait_for_timeout(300)
    assert len(asked) == 1
    held[0].fulfill(status=200, content_type="application/json", body=json.dumps(VALUATION))
    app.page.wait_for_selector("#tarama-degerleme-tablosu tbody tr[data-sembol]")
    assert app.problems == []


def test_valuation_runs_on_the_real_server(app):
    open_scanner(app)
    run_scan(app, "close > 0", universe="BIST30")
    app.page.click("#tarama-degerleme-baslat")
    app._wait("() => document.querySelector('#tarama-degerleme-tablosu tr[data-sembol]')", None, 120_000, "Analiz bitmedi")
    assert app.page.locator("#tarama-degerleme-tablosu tbody tr[data-sembol]").count() > 0
    assert app.problems == []


def test_editing_the_box_then_removing_a_chip_does_not_repeat_conditions(app):
    open_scanner(app)
    add_preset(app, "fiyat_sma_ustu")
    add_preset(app, "rsi_alti")
    open_panel(app, "formul")
    app.page.fill("#tarama-kosulu", "(close > sma(close, 200)) and (rsi(close, 14) < 35)")
    app.page.locator("#tarama-kosullari .kosul-kutucugu").nth(1).locator("button.kutucuk-sil").click()
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 1  # elle yazılan metin eski kutucukların yerini alır
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 35)"
    add_preset(app, "zirve", "Fiyat ve hacim")
    assert app.page.input_value("#tarama-kosulu") == (
        "((close > sma(close, 200)) and (rsi(close, 14) < 35)) and (close >= highest(high, 20))")
    assert app.problems == []


# --- G-600: topluluk taramaları (Matriks dosyalarından) ----------------------------------------------------------

def test_community_scan_shows_source_and_runs_with_a_long_formula(app):
    open_scanner(app)
    app.page.click("#tarama-kosul-ekle")
    open_advanced(app, "Topluluk taramaları")
    item = app.page.locator('#tarama-kosul-menusu button[data-kosul="tt_karma_duzenlenmis"]')
    assert "KARMA DUZENLENMIS COKLU TARAMA.mex" in item.get_attribute("title")
    assert "@fr3762 Kivanc" in item.get_attribute("title")
    item.click()
    assert len(app.page.input_value("#tarama-kosulu")) > 500  # eski 500 karakter sınırı aşılır
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000,
              "Tarama bitmedi")
    assert "/ 9" in app.page.text_content("#tarama-ozet")
    assert app.problems == []


def test_described_scan_is_given_to_the_connected_ai(app):
    """G-1781: "İsteği kopyala" bağlı programa yapıştırılacak metni verir; formül ve sektörle taramayı kullanıcı başlatır."""
    link_ai(app)
    open_scanner(app)
    app._wait("() => document.querySelectorAll('#tarama-sektor option').length > 1", None, 10_000, "Sektörler gelmedi")
    app.page.fill("#tarama-kosulu", "close > 0")
    open_panel(app, "yazi")
    app.page.click("#tarama-cevir")
    assert "Önce taramayı yazıyla tarif et" in app.page.inner_text("#tarama-durum")
    app.page.fill("#tarama-yazi", "hacmi olan bankalar")
    app.page.press("#tarama-yazi", "Enter")
    app.page.wait_for_function("() => document.getElementById('tarama-yz-not').textContent.includes('kopyalandı')")
    text = app.page.evaluate("() => navigator.clipboard.readText()")
    assert "İstek: hacmi olan bankalar" in text and "check_only" in text and app.page.input_value("#tarama-evren") in text
    assert app.page.input_value("#tarama-kosulu") == "close > 0"  # yazılı formül korunur
    app.page.select_option("#tarama-evren", "BIST30")
    app.page.select_option("#tarama-sektor", "Banka")
    open_panel(app, "formul")
    app.page.fill("#tarama-kosulu", "rsi(close, 14) > 0")
    app.page.click("#tarama-baslat")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              60_000, "Tarama bitmedi")
    assert app.page.locator("#tarama-ozet span").all_inner_texts()[1:3] == ["BIST30", "Banka"]
    assert 0 < app.page.locator("#tarama-sonuclari tbody tr").count() < 30
    assert app.problems == []


def test_described_scan_leads_to_the_connect_button_without_a_link(app):
    link_ai(app, on=False)
    open_scanner(app)
    open_panel(app, "yazi")
    app.page.fill("#tarama-yazi", "RSI 30 altı")
    app.page.click("#tarama-cevir")
    app.page.locator("#tarama-yz-not").get_by_role("button", name="Yapay zekânı bağla").click()
    app.page.wait_for_selector("#ayarlar-baglanti-programlar .yz-satir", state="visible")
    assert app.problems == []


def test_combined_opportunity_preset_adds_one_chip_with_four_numbers(app):
    """G-630: ucuzlamış + hacmi artan + olağandışı hareketli + sektörüne göre aşırı satılmış: tek kutucuk, 4 sayı."""
    open_scanner(app)
    add_preset(app, "firsat_ucuz_satilmis", "Fiyat ve hacim")
    chip = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chip.count() == 1
    assert chip.locator("input[data-param]").count() == 4
    formula = app.page.input_value("#tarama-kosulu")
    assert "fk_yuzdelik() < 25" in formula and "sektor_rsi_fark(14) < -10" in formula
    chip.locator('input[data-param="3"]').fill("15")
    assert "sektor_rsi_fark(14) < -15" in app.page.input_value("#tarama-kosulu")


def test_result_columns_sort_on_header_click(app):
    """G-1173: başlığa tıklayınca sütuna göre sıralanır; ikinci tıklama yönü çevirir."""
    open_scanner(app)
    run_scan(app, "close > 0")

    def column(index):
        return app.page.eval_on_selector_all(f"#tarama-sonuclari tbody tr td:nth-child({index})", "cells => cells.map(c => c.textContent)")

    app.page.click("#tarama-sonuclari thead th:nth-child(1)")
    symbols = column(1)
    assert symbols == sorted(symbols) and len(symbols) == 9
    app.page.click("#tarama-sonuclari thead th:nth-child(1)")
    assert column(1) == symbols[::-1]
    assert app.page.get_attribute("#tarama-sonuclari thead th:nth-child(1)", "aria-sort") == "descending"
    app.page.click("#tarama-sonuclari thead th:nth-child(5)")  # RSI: önce büyükten küçüğe

    def number(text):
        return float(text.replace(".", "").replace(",", "."))

    rsi = [number(text) for text in column(5) if text != "–"]
    assert rsi == sorted(rsi, reverse=True) and len(rsi) >= 2
    assert app.problems == []


def test_first_visit_opens_the_ready_scans_and_a_typed_formula_becomes_a_chip_when_scanned(app):
    """G-1992: seçili koşul yokken hazır taramalar açıktır; elle yazılan formül tarayınca kendi kutucuğu olur, kutu boşalınca kalkar."""
    app.open()
    app.open_market("tarayici")
    app.page.wait_for_selector("#tarama-amaclar button[data-kosul]")
    cards = app.page.locator("#tarama-amaclar button[data-kosul]")
    assert cards.count() == 15 and all(cards.locator("small").all_inner_texts())
    assert app.page.locator("#tarama-amaclar h3").count() == 6
    assert app.page.is_hidden("#tarama-gelismis")  # teknik taramalar kapalı durur
    app._wait("() => document.querySelectorAll('#tarama-evren option').length > 0", None, 10_000, "Evren yok")
    app.page.click("#tarama-baslat")
    assert "Önce bir koşul seç" in app.page.inner_text("#tarama-durum")
    run_scan(app, "close > 0")
    app.page.wait_for_selector("#tarama-ozet strong")
    assert app.page.locator("#tarama-kosullari .kosul-kutucugu").all_inner_texts()[0].startswith("close > 0")
    app.page.fill("#tarama-kosulu", "")
    app.page.keyboard.press("Escape")
    assert app.page.locator("#tarama-kosullari .kosul-kutucugu").count() == 0
    assert app.problems == []


def test_a_row_whose_last_candle_is_older_is_marked(app):
    """G-1992: tarih sütunu yok; son mumu ötekilerden eski olan hissenin günü adının yanında yazar."""
    row = {"name": "Şirket", "close": 10.0, "degisim": 0.01, "rsi14": 44.4, "sma200_uzaklik": None, "puan": 12}
    answer = {"universe": "BIST30", "sector": None, "total": 30, "count": 2, "errors": {"ABC.IS": "veri yok"},
              "results": [{**row, "symbol": "THYAO.IS", "date": "2026-12-18"}, {**row, "symbol": "ASELS.IS", "date": "2026-12-23"}]}
    app.page.route("**/api/scan?**", lambda route: route.fulfill(status=200, json=answer))
    open_scanner(app)
    run_scan(app, "close > 0", universe="BIST30")
    rows = app.page.locator("#tarama-sonuclari tr[data-sembol]")
    assert rows.nth(0).locator(".satir-gunu.eski").count() == 1 and rows.nth(1).locator(".satir-gunu").count() == 0
    assert "23 Aralık kapanışı" in app.page.inner_text("#tarama-ozet")
    assert "ABC.IS" in app.page.inner_text("#tarama-durum")
    assert app.problems == []


def test_markets_with_other_trading_days_are_not_called_old(app):
    """G-1992: kripto hafta sonu da işlem görür; cuma kapanışı olan hissenin günü yazar ama "güncel değil" denmez."""
    row = {"name": "Ad", "close": 10.0, "degisim": 0.01, "rsi14": 44.4, "sma200_uzaklik": None, "puan": 12}
    days = {"THYAO.IS": "2026-12-25", "ASELS.IS": "2026-12-18", "BTC-USD": "2026-12-27"}
    answer = {"universe": "BIST30", "sector": None, "total": 3, "count": 3, "errors": {},
              "results": [{**row, "symbol": symbol, "date": day} for symbol, day in days.items()]}
    app.page.route("**/api/scan?**", lambda route: route.fulfill(status=200, json=answer))
    open_scanner(app)
    run_scan(app, "close > 0", universe="BIST30")
    marks = app.page.locator("#tarama-sonuclari tr[data-sembol]").evaluate_all(
        "rows => rows.map(r => r.querySelector('.satir-gunu')?.className ?? '')")
    assert marks == ["satir-gunu", "satir-gunu eski", ""]


def test_a_ready_scan_clicked_before_the_lists_arrive_waits_for_them(app):
    """G-1992: hazır taramalar evren listesinden önce görünür; hemen basılırsa tarama listeyi bekler."""
    held, asked = [], []
    app.open()
    app.page.route("**/api/research/universes", lambda route: held.append(route))
    app.page.route("**/api/scan?**", lambda route: (asked.append(route.request.url), route.continue_()))
    app.open_market("tarayici")
    app.page.click("#tarama-amaclar button >> nth=0")
    app.page.wait_for_timeout(200)
    assert held and not asked
    for route in held:
        route.continue_()
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000, "Tarama bitmedi")
    assert len(asked) == 1 and "universe=BIST30" in asked[0]
    assert app.problems == []


# --- G-2010: sade adlar, "Düzenle" ve "Gelişmiş" -------------------------------------------------------------------

def test_edit_puts_the_scan_into_a_chip_without_running_it(app):
    """"Düzenle" taramayı başlatmaz; sayı değişince "Tara" yeni sayıyla tarar."""
    asked = []
    app.page.route("**/api/scan?**", lambda route: (asked.append(route.request.url), route.continue_()))
    open_scanner(app)
    app.page.select_option("#tarama-evren", "Emtia")
    open_panel(app, "hazir")
    card = app.page.locator('#tarama-amaclar .hazir-tarama:has([data-kosul="rsi_alti"])')
    card.hover()
    card.locator(".hazir-duzenle").click()
    chip = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert "Son günlerde çok düşmüş" in chip.inner_text() and "RSI eşiğin altında" in chip.inner_text()
    assert app.page.evaluate("() => document.activeElement.dataset.param") == "0"
    chip.locator('input[data-param="1"]').fill("60")
    assert "Son günlerde çok düşmüş" not in chip.inner_text()  # sade ad varsayılan sayılar içindir
    assert "RSI eşiğin altında" in chip.inner_text()
    assert asked == []
    app.page.click("#tarama-baslat")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000, "Tarama bitmedi")
    assert len(asked) == 1 and app.page.input_value("#tarama-kosulu") == "rsi(close, 14) < 60"
    assert app.problems == []


def test_advanced_holds_every_other_scan_and_the_combined_one(app):
    """Koşullar "+ Koşul" ve "Hazır taramalar"da aynıdır; "Gelişmiş" sayısı içindekilerin sayısıdır."""
    open_scanner(app)
    open_panel(app, "hazir")
    known = app.page.evaluate("async () => (await (await fetch('/api/scan/presets')).json()).groups.flatMap((g) => g.items.map((i) => i.id))")
    shown = app.page.eval_on_selector_all("#tarama-hazir [data-kosul]", "nodes => nodes.map((n) => n.dataset.kosul)")
    assert sorted(shown) == sorted([*known, "trend_geri_cekilme"])
    assert app.page.inner_text("#tarama-gelismis-ac small") == str(len(shown) - 15)
    open_advanced(app, "Göstergeler")
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click('#tarama-hazir [data-kosul="trend_geri_cekilme"]')
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000, "Tarama bitmedi")
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 40)"
    assert app.problems == []


def test_conditions_saved_before_the_new_names_still_open(app):
    """Kayıtlı koşullar kimlikle tutulur: eski kayıt aynı formülü ve sayıları verir."""
    app.open()
    app.page.evaluate("""() => localStorage.setItem('vela.tarama', JSON.stringify(
      { join: 'or', chips: [{ id: 'fk_alti', values: [12] }, { id: 'tt_karma', values: [] }, { custom: 'close > 5' }] }))""")
    app.page.reload()
    app.wait_until_ready()
    app.open_market("tarayici")
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    chips.nth(2).wait_for()
    formula = app.page.input_value("#tarama-kosulu")
    assert formula.startswith("(fk() > 0 and fk() < 12) or (") and formula.endswith(" or (close > 5)")
    assert app.problems == []


def test_double_click_adds_one_condition_and_keeps_the_others(app):
    """Liste kapanırken gelen ikinci basış ne koşulları siler ne taramayı başlatır."""
    asked = []
    app.page.route("**/api/scan?**", lambda route: (asked.append(route.request.url), route.continue_()))
    open_scanner(app)
    add_preset(app, "fiyat_sma_ustu")
    app.page.click("#tarama-kosul-ekle")
    app.page.eval_on_selector('#tarama-amaclar button[data-kosul="rsi_alti"]', "button => { button.click(); button.click(); }")
    app.page.wait_for_selector("#tarama-hazir", state="hidden")
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 30)"
    assert asked == []


def test_combined_scan_added_next_to_or_conditions_keeps_both_parts_together(app):
    open_scanner(app)
    add_preset(app, "fk_alti")
    add_preset(app, "roe_ustu")
    app.page.click("#tarama-kosullari .kosul-baglaci")
    before = app.page.input_value("#tarama-kosulu")
    add_preset(app, "trend_geri_cekilme", "Göstergeler")
    assert app.page.input_value("#tarama-kosulu") == f"{before} or ((close > sma(close, 200)) and (rsi(close, 14) < 40))"


def test_conditions_sit_on_their_own_row_under_list_and_sector(app):
    """G-2261 (Yağız 01.01.2027): koşullar ve "+ Koşul" liste ile sektörün altındaki satırdadır."""
    open_scanner(app)
    top = app.page.locator("#tarama-evren").bounding_box()
    add = app.page.locator("#tarama-kosul-ekle").bounding_box()
    ready = app.page.locator('#tarayici [data-panel="hazir"]').bounding_box()
    assert add["y"] >= top["y"] + top["height"]
    assert ready["y"] >= add["y"] + add["height"]
    assert add["x"] - top["x"] < 20  # satırın başında
    open_panel(app, "hazir")
    app.page.click('#tarama-amaclar button[data-kosul="fiyat_sma_ustu"]')
    chip = app.page.locator("#tarama-kosullari .kosul-kutucugu").bounding_box()
    top = app.page.locator("#tarama-evren").bounding_box()
    add = app.page.locator("#tarama-kosul-ekle").bounding_box()
    assert chip["y"] >= top["y"] + top["height"]
    sector = app.page.locator("#tarama-sektor").bounding_box()
    assert chip["y"] >= sector["y"] + sector["height"]
    assert abs((chip["y"] + chip["height"] / 2) - (add["y"] + add["height"] / 2)) < 10  # "+ Koşul" ile aynı satırda
    assert app.problems == []
