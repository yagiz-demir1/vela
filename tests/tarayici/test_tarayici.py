"""G-101: Tarayıcı sayfası tarayıcı testleri (sahte veri: tests/tarayici/sunucu.py)."""


def open_scanner(app):
    app.open()
    app.open_market("tarayici")
    assert app.page.is_visible("#tarayici") and not app.page.is_visible("#grafik")
    app._wait("() => document.querySelectorAll('#tarama-evren option').length > 0", None, 10_000,
              "Evren listesi gelmedi")


def run_scan(app, condition, universe="Emtia"):
    app.page.fill("#tarama-kosulu", condition)
    app.page.select_option("#tarama-evren", universe)
    app.page.click("#tarama-baslat")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              60_000, "Tarama bitmedi")


def test_scan_lists_all_symbols_for_an_always_true_condition(app):
    open_scanner(app)
    run_scan(app, "close > 0")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "tamam"
    assert "koşulu son mumda sağlayan 9 / 9 sembol" in app.page.inner_text("#tarama-durum")
    assert app.page.locator("#tarama-sonuclari tbody tr").count() == 9
    header = app.page.inner_text("#tarama-sonuclari thead")
    for text in ("Sembol", "Kapanış", "Günlük değişim", "RSI 14"):
        assert text in header
    assert app.problems == []


def test_example_chip_fills_the_condition_and_enter_runs(app):
    open_scanner(app)
    app.page.click('#tarama-ornekleri button:has-text("200 günlük ortalamanın üstünde")')
    assert app.page.input_value("#tarama-kosulu") == "close > sma(close, 200)"
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.press("#tarama-kosulu", "Enter")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000,
              "Tarama bitmedi")
    assert "/ 9 sembol" in app.page.inner_text("#tarama-durum")
    assert app.problems == []


def test_bad_formula_shows_message(app):
    open_scanner(app)
    run_scan(app, "close + 1")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "hata"
    assert "mantıksal" in app.page.inner_text("#tarama-durum").lower()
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

def add_preset(app, group, label):
    app.page.click("#tarama-kosul-ekle")
    menu = app.page.locator("#tarama-kosul-menusu")
    assert menu.is_visible()
    assert group in menu.text_content()  # başlıklar CSS ile büyük harf; metnin kendisine bakılır
    menu.locator(f'button:has-text("{label}")').first.click()
    assert not menu.is_visible()


def test_menu_has_four_groups_and_adds_chips_side_by_side(app):
    open_scanner(app)
    app.page.click("#tarama-kosul-ekle")
    headings = app.page.locator("#tarama-kosul-menusu .menu-grup-basligi").all_text_contents()
    assert headings == ["Ortalamalar", "Göstergeler", "Temel rasyolar", "Fiyat ve hacim", "Topluluk taramaları"]
    app.page.keyboard.press("Escape")
    assert not app.page.is_visible("#tarama-kosul-menusu")
    add_preset(app, "Ortalamalar", "Fiyat ortalamanın üstünde")
    add_preset(app, "Göstergeler", "RSI eşiğin altında")
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 2
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 30)"
    # sayı kutucukta değişir, formül güncellenir
    chips.nth(1).locator('input[data-param="1"]').fill("40")
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 40)"
    # veya ile birleşir
    app.page.select_option("#tarama-baglac", "or")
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
    add_preset(app, "Fiyat ve hacim", "Son günlerin zirvesinde")
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 2
    assert "close > 0" in chips.nth(0).inner_text()
    assert app.page.input_value("#tarama-kosulu") == "(close > 0) and (close >= highest(high, 20))"
    assert app.problems == []


def test_bad_number_in_chip_is_marked_and_not_used(app):
    open_scanner(app)
    add_preset(app, "Ortalamalar", "Fiyat ortalamanın üstünde")
    field = app.page.locator('#tarama-kosullari input[data-param="0"]')
    field.fill("0")
    assert field.get_attribute("aria-invalid") == "true"
    assert app.page.input_value("#tarama-kosulu") == "close > sma(close, 200)"  # son geçerli sayı kalır
    assert app.problems == []


def test_chips_are_remembered_after_reload(app):
    open_scanner(app)
    add_preset(app, "Temel rasyolar", "F/K eşiğin altında")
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
    import json
    open_scanner(app)
    assert app.page.is_disabled("#tarama-degerleme-baslat")  # tarama yapılmadan kapalı
    run_scan(app, "close > 0", universe="BIST30")
    assert not app.page.is_disabled("#tarama-degerleme-baslat")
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
    assert second.nth(4).inner_text() == "– (1)"  # sektörde yeterli şirket yok
    assert second.nth(11).inner_text() == "Pahalı"
    assert "1 ucuz, 1 pahalı" in app.page.inner_text("#tarama-degerleme-durum")
    # pahalılık: önce pahalılar, sadece pahalılar, sadece ucuzlar
    app.page.select_option("#tarama-degerleme-sirala", "pahali")
    assert rows.nth(0).get_attribute("data-sembol") == "ASELS.IS" and rows.count() == 2
    app.page.select_option("#tarama-degerleme-sirala", "sadece-pahali")
    assert rows.count() == 1 and rows.nth(0).get_attribute("data-sembol") == "ASELS.IS"
    app.page.select_option("#tarama-degerleme-sirala", "sadece-ucuz")
    assert rows.count() == 1 and rows.nth(0).get_attribute("data-sembol") == "THYAO.IS"
    assert "1 ucuz, 1 pahalı" in app.page.inner_text("#tarama-degerleme-durum")  # sayılar süzmeden bağımsız
    app.page.select_option("#tarama-degerleme-sirala", "pahali")
    rows.nth(0).click()
    assert app.page.is_visible("#grafik")
    app.wait_for_legend("ASELS.IS")
    assert app.problems == []


def test_valuation_runs_on_the_real_server(app):
    open_scanner(app)
    run_scan(app, "close > 0", universe="BIST30")
    app.page.click("#tarama-degerleme-baslat")
    app._wait("() => !document.getElementById('tarama-degerleme').hidden", None, 120_000, "Analiz bitmedi")
    assert app.page.locator("#tarama-degerleme-tablosu tbody tr[data-sembol]").count() > 0
    assert app.problems == []


def test_editing_the_box_then_removing_a_chip_does_not_repeat_conditions(app):
    open_scanner(app)
    add_preset(app, "Ortalamalar", "Fiyat ortalamanın üstünde")
    add_preset(app, "Göstergeler", "RSI eşiğin altında")
    app.page.fill("#tarama-kosulu", "(close > sma(close, 200)) and (rsi(close, 14) < 35)")
    app.page.locator("#tarama-kosullari .kosul-kutucugu").nth(1).locator("button.kutucuk-sil").click()
    chips = app.page.locator("#tarama-kosullari .kosul-kutucugu")
    assert chips.count() == 1  # elle yazılan metin eski kutucukların yerini alır
    assert app.page.input_value("#tarama-kosulu") == "(close > sma(close, 200)) and (rsi(close, 14) < 35)"
    add_preset(app, "Fiyat ve hacim", "Son günlerin zirvesinde")
    assert app.page.input_value("#tarama-kosulu") == (
        "((close > sma(close, 200)) and (rsi(close, 14) < 35)) and (close >= highest(high, 20))")
    assert app.problems == []


# --- G-600: topluluk taramaları (Matriks dosyalarından) ----------------------------------------------------------

def test_community_scan_shows_source_and_runs_with_a_long_formula(app):
    open_scanner(app)
    app.page.click("#tarama-kosul-ekle")
    item = app.page.locator('#tarama-kosul-menusu button[data-kosul="tt_karma_duzenlenmis"]')
    assert "KARMA DUZENLENMIS COKLU TARAMA.mex" in item.get_attribute("title")
    assert "@fr3762 Kivanc" in item.get_attribute("title")
    item.click()
    assert len(app.page.input_value("#tarama-kosulu")) > 500  # eski 500 karakter sınırı aşılır
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app._wait("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", None, 60_000,
              "Tarama bitmedi")
    assert "/ 9 sembol" in app.page.inner_text("#tarama-durum")
    assert app.problems == []


def test_text_is_turned_into_an_editable_formula_with_sector_and_scanned(app):
    # G-650: yazı → formül (sahte model); sektör ve evren seçilir, formül kutuda değiştirilebilir, tarama sektörle sınırlı.
    open_scanner(app)
    app._wait("() => document.querySelectorAll('#tarama-sektor option').length > 1", None, 10_000, "Sektörler gelmedi")
    app.page.fill("#tarama-yazi", "hacmi olan, RSI'ı sıfırın üstünde bankalar, yabancı payı artan")
    app.page.click("#tarama-cevir")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              30_000, "Çeviri bitmedi")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "tamam"
    assert app.page.input_value("#tarama-kosulu") == "rsi(close, 14) > 0 and volume > 0"
    assert app.page.input_value("#tarama-sektor") == "Banka" and app.page.input_value("#tarama-evren") == "BIST30"
    note = app.page.inner_text("#tarama-yz-not")
    assert "RSI sıfırın üstünde" in note and "Sektör süzgeci: Banka" in note and "yabancı payı" in note
    app.page.fill("#tarama-kosulu", "rsi(close, 14) > 0")  # kullanıcı formülü değiştirebilir
    app.page.click("#tarama-baslat")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              60_000, "Tarama bitmedi")
    status = app.page.inner_text("#tarama-durum")
    assert "BIST30 · Banka: koşulu son mumda sağlayan" in status, status
    rows = app.page.locator("#tarama-sonuclari tbody tr")
    assert 0 < rows.count() < 30
    assert app.problems == []


def test_invalid_ai_formula_is_rejected_and_condition_is_kept(app):
    open_scanner(app)
    app.page.fill("#tarama-kosulu", "close > 0")
    app.page.fill("#tarama-yazi", "boş")
    app.page.press("#tarama-yazi", "Enter")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('tarama-durum').dataset.durum)", None,
              30_000, "Çeviri bitmedi")
    assert app.page.get_attribute("#tarama-durum", "data-durum") == "hata"
    assert "geçerli bir formül üretemedi" in app.page.inner_text("#tarama-durum")
    assert app.page.input_value("#tarama-kosulu") == "close > 0"
    assert all("400" in problem for problem in app.problems), app.problems


def test_combined_opportunity_preset_adds_one_chip_with_four_numbers(app):
    """G-630: ucuzlamış + hacmi artan + olağandışı hareketli + sektörüne göre aşırı satılmış: tek kutucuk, 4 sayı."""
    open_scanner(app)
    add_preset(app, "Fiyat ve hacim", "Ucuzlamış, hacmi artan")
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
    app.page.click("#tarama-sonuclari thead th:nth-child(6)")  # RSI: önce büyükten küçüğe

    def number(text):
        return float(text.replace(".", "").replace(",", "."))

    rsi = [number(text) for text in column(6) if text != "–"]
    assert rsi == sorted(rsi, reverse=True) and len(rsi) >= 2
    assert app.problems == []
