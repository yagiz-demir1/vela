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
    app.page.click("#sayfa-arastirma")  # açık sayfanın düğmesi grafiğe döndürür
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
    assert headings == ["Ortalamalar", "Göstergeler", "Temel rasyolar", "Fiyat ve hacim"]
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
