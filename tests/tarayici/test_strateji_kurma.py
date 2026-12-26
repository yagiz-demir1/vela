"""G-129 … G-131: hazır stratejiler, kural kurucu, "bugün" satırı ve strateji karşılaştırması (tarayıcıda).

Sahte sunucunun verisi 2023-01-02 … 2026-11-27 (bkz. test_strateji_paneli.py). Kod ayrı süreçte çalışır; beklemeler uzun.
"""

TIMEOUT = 90_000


def code(app):
    return app.page.input_value("#strateji-kodu")


def test_template_menu_writes_a_strategy_and_undo_restores_the_old_code(app):
    app.open()
    app.page.fill("#strateji-kodu", "# benim kodum")
    app.page.click("#hazir-stratejiler")
    items = app.page.locator("#hazir-menusu [data-hazir]")
    items.first.wait_for()
    assert items.count() == 13
    # G-200: şablonlar türe göre gruplanır.
    groups = app.page.locator("#hazir-menusu .menu-grup-basligi").all_text_contents()
    assert groups == ["Trend takibi", "Ortalamaya dönüş", "Momentum", "Kırılım"]
    assert app.page.get_attribute("#hazir-stratejiler", "aria-expanded") == "true"
    app.page.click('#hazir-menusu [data-hazir="rsi-donusu"]')
    assert app.page.is_hidden("#hazir-menusu")
    assert '@strateji(ad="RSI dönüşü"' in code(app)
    assert "RSI dönüşü" in app.page.inner_text("#strateji-durum")
    app.page.focus("#strateji-kodu")
    app.page.keyboard.press("Control+z")  # tarayıcının geri alması: önceki kod geri gelir
    assert code(app) == "# benim kodum"
    app.page.keyboard.press("Control+Shift+z")
    assert "RSI dönüşü" in code(app)
    app.page.reload()
    app.wait_until_ready()
    assert "RSI dönüşü" in code(app)  # editördeki kod saklanır
    assert app.problems == []


def test_template_params_form_changes_numbers_without_code_and_runs_the_test(app):
    """G-200: şablon seçilince parametre formu açılır; sayılar kod yazmadan değişir, "Uygula ve test et" çalıştırır."""
    app.open()
    app.page.click("#hazir-stratejiler")
    app.page.click('#hazir-menusu [data-hazir="donchian-kirilimi"]')
    form = app.page.locator("#sablon-formu")
    form.wait_for()
    assert "Donchian kırılımı" in app.page.inner_text("#sablon-basligi")
    assert "bugün hariç" in app.page.inner_text("#sablon-aciklama")  # nasıl çalışır
    inputs = form.locator("input[data-param]")
    assert inputs.count() == 2
    assert app.page.input_value('#sablon-formu input[data-param="giris"]') == "20"
    # Sınır dışı değer Türkçe hatayla reddedilir; kod değişmez.
    app.page.fill('#sablon-formu input[data-param="giris"]', "1")
    app.page.click("#sablon-uygula")
    app.page.wait_for_function("() => document.getElementById('sablon-hata').textContent.includes('en az')")
    assert '"giris": 20' in code(app)
    app.page.fill('#sablon-formu input[data-param="giris"]', "55")
    app.page.click("#sablon-test-et")
    app.page.wait_for_function("() => document.getElementById('strateji-kodu').value.includes('\"giris\": 55')")
    assert app.page.inner_text("#sablon-hata") == ""
    app._wait("() => document.getElementById('strateji-test-et').disabled === false"
              " && document.getElementById('strateji-durum').dataset.durum !== 'calisiyor'"
              " && !document.getElementById('strateji-ozet').textContent.includes('Kodu yazıp')",
              None, TIMEOUT, "Strateji testi bitmedi")
    assert "Donchian kırılımı" in app.page.inner_text("#strateji-ozet")
    # Kapat düğmesi formu gizler.
    app.page.click("#sablon-kapat")
    assert app.page.is_hidden("#sablon-formu")
    assert app.problems == []


def test_rule_builder_turns_rules_into_code_that_runs(app):
    app.open()
    app.page.click("#kural-kurucu")
    app.page.wait_for_selector("#kural-penceresi[open]")
    assert app.page.locator("#kural-giris-satirlari .kural-satiri").count() == 1  # örnek: SMA(20) SMA(50)'yi keser
    app.page.fill("#kural-adi", "Kesişim ve RSI")
    app.page.click("#kural-giris-ekle")  # yeni koşul: RSI(14) < 30
    entry_rows = app.page.locator("#kural-giris-satirlari .kural-satiri")
    assert entry_rows.count() == 2
    entry_rows.nth(1).locator("input.esik").fill("60")
    app.page.select_option("#kural-giris-bag", "veya")
    # Boş eşik Türkçe hatayla reddedilir; pencere açık kalır.
    entry_rows.nth(1).locator("input.esik").fill("")
    app.page.click("#kural-tamam")
    assert "Eşik" in app.page.inner_text("#kural-hata")
    assert app.page.is_visible("#kural-penceresi")
    entry_rows.nth(1).locator("input.esik").fill("60")
    app.page.click("#kural-tamam")
    app.page.wait_for_selector("#kural-penceresi", state="hidden")
    text = code(app)
    assert '@strateji(ad="Kesişim ve RSI"' in text and "esik_1" in text and "rsi_window" in text
    app.page.click("#strateji-test-et")
    app._wait("() => document.getElementById('strateji-test-et').disabled === false"
              " && document.getElementById('strateji-durum').dataset.durum !== 'calisiyor'",
              None, TIMEOUT, "Strateji testi bitmedi")
    assert "Kesişim ve RSI" in app.page.inner_text("#strateji-ozet")
    assert app.problems == []


def test_trades_list_gets_a_today_row_while_the_strategy_is_in_a_position(app):
    """G-1705: test geliştirme döneminde bitse de şu anki açık pozisyon listenin başında "Bugün" satırıdır."""
    app.open()
    assert app.page.locator("#sekme-bugun").count() == 0  # G-1706: Durum sekmesi kalktı
    app.page.fill("#strateji-kodu", '@strateji(ad="Hep içeride")\ndef s(f, g, p):\n    return f.close > 0, f.close < 0\n')
    app.page.click("#strateji-test-et")
    app.strategy_tab("sonuc")
    row = app.page.locator("#islem-tablosu tbody tr.bugun-satiri")
    row.first.wait_for(timeout=TIMEOUT)
    assert row.count() == 1
    cells = row.locator("td").all_inner_texts()
    assert cells[:2] == ["Bugün", "Uzun"] and cells[4] == "açık · 27.11.2026"
    assert app.page.locator("#islem-tablosu tbody tr").first.get_attribute("class") == "bugun-satiri"
    assert app.problems == []

def test_compare_strategies_side_by_side(app):
    app.open()
    app.strategy_tab("toplu")
    app.page.wait_for_function("() => document.querySelectorAll('#toplu-evren option').length > 1")
    app.page.select_option("#toplu-evren", "Emtia")
    app.page.click("#toplu-karsilastir")
    app.page.wait_for_selector("#karsilastir-penceresi[open]")
    boxes = app.page.locator("#karsilastir-secenekleri input[type=checkbox]")
    assert boxes.count() >= 6  # editör + 5 hazır strateji
    for index in range(boxes.count()):
        boxes.nth(index).set_checked(False)
    boxes.nth(0).check()
    app.page.click("#karsilastir-tamam")
    assert "En az iki" in app.page.inner_text("#karsilastir-hata")
    app.page.locator('#karsilastir-secenekleri input[value="hazir:macd"]').check()
    app.page.click("#karsilastir-tamam")
    app._wait("() => document.getElementById('toplu-durum').dataset.durum === 'tamam'", None, TIMEOUT,
              "Karşılaştırma bitmedi")
    assert app.page.is_visible("#karsilastirma-matrisi") and app.page.is_hidden("#toplu-tablosu")
    headers = app.page.locator("#karsilastirma-matrisi thead th").all_inner_texts()
    assert len(headers) == 4 and "MACD" in headers[3] and "al-tut'tan iyi" in headers[3]
    rows = app.page.locator("#karsilastirma-matrisi tbody tr[data-sembol]")
    assert rows.count() >= 3
    assert "Karşılaştırma · Emtia" in app.page.inner_text("#toplu-baslik")
    # Her strateji Geçmiş'e yazıldı; normal toplu test yine sembol tablosunu gösterir.
    assert app.page.evaluate("() => fetch('/api/history').then((r) => r.json())"
                             ".then((rows) => rows.some((r) => r.kind === 'toplu' && r.strategy === 'MACD'))")
    app.page.click("#toplu-test-et")
    app._wait("() => document.getElementById('toplu-durum').dataset.durum === 'tamam'", None, TIMEOUT, "Toplu test bitmedi")
    assert app.page.is_hidden("#karsilastirma-matrisi") and app.page.is_visible("#toplu-tablosu")
    assert app.problems == []


def test_rule_builder_can_use_a_weekly_trend_filter(app):
    """08.12 çoklu zaman dilimi: "haftalık kapanış > haftalık SMA(10)" koşulu koda ve teste girer."""
    app.open()
    app.page.click("#kural-kurucu")
    app.page.wait_for_selector("#kural-penceresi[open]")
    app.page.fill("#kural-adi", "Haftalık trend filtresi")
    app.page.click("#kural-giris-ekle")
    row = app.page.locator("#kural-giris-satirlari .kural-satiri").nth(1)
    left = row.locator(".seri-secici").first
    assert left.locator("select.zaman-dilimi").input_value() == ""  # varsayılan: grafik
    left.locator("select.zaman-dilimi").select_option("1w")
    left.locator("select.seri").select_option("close")
    row.locator("select.islem").select_option(">")
    row.locator("select.sag-tur").select_option("seri")
    right = row.locator(".seri-secici").nth(1)
    right.locator("select.zaman-dilimi").select_option("1w")
    right.locator("select.seri").select_option("sma:sma")
    right.locator('input[data-param="window"]').fill("10")
    app.page.click("#kural-tamam")
    app.page.wait_for_selector("#kural-penceresi", state="hidden")
    text = code(app)
    assert "f.haftalik.close" in text and "g.haftalik.sma(window=p.haftalik_sma_window)" in text
    app.page.click("#strateji-test-et")
    app._wait("() => document.getElementById('strateji-test-et').disabled === false"
              " && document.getElementById('strateji-durum').dataset.durum !== 'calisiyor'",
              None, TIMEOUT, "Strateji testi bitmedi")
    assert "Haftalık trend filtresi" in app.page.inner_text("#strateji-ozet")
    assert app.problems == []


def test_rule_builder_texts_are_plain_turkish_and_fields_are_dark(app):
    """08.12 (Yağız): "window" yerine "Uzunluk", "seri" yerine "başka göstergeyle"; Strateji adı kutusu koyu."""
    app.open()
    app.page.click("#kural-kurucu")
    app.page.wait_for_selector("#kural-penceresi[open]")
    row = app.page.locator("#kural-giris-satirlari .kural-satiri").first
    assert row.locator("label.param").first.inner_text().strip() == "Uzunluk"
    assert "window" not in row.inner_text()
    kinds = row.locator("select.sag-tur option").all_inner_texts()
    assert kinds == ["bir sayıyla", "başka göstergeyle"]
    background = app.page.eval_on_selector("#kural-adi", "(el) => getComputedStyle(el).backgroundColor")
    assert background == "rgb(26, 26, 26)"  # --kontrol
    assert "zaman dilimi" in app.page.inner_text("#kural-penceresi .pencere-not")
