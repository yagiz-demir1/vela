"""G-079, G-082: Ana ekranın gerçek tarayıcıda testleri (sahte veriyle).

Her testte sayfada konsol hatası, JavaScript hatası ve 4xx/5xx cevap olmamalı (`app.problems`).
Arayüze yeni bir parça eklenince onun tarayıcı testi de buraya ya da bu klasörde yeni bir dosyaya yazılır.
"""

import re


def test_page_opens_with_chart_legend_and_list(app):
    app.open()
    legend = app.legend()
    assert legend.startswith("THYAO.IS · Türk Hava Yolları · 1G · BIST")
    for label in ("A", "Y", "D", "K", "Hacim"):
        assert label in legend
    assert re.search(r"\d+,\d{2}", legend)  # Türkçe ondalık
    assert app.page.locator("#sembol-listesi li").count() == 30  # BIST 30
    assert app.page.locator("#liste-secimi button[aria-pressed=true]").inner_text() == "BIST 30"
    assert app.page.evaluate("location.hash") == "#THYAO.IS/1d"
    assert app.page.locator("#grafik canvas").count() > 0
    assert app.problems == []


def test_hourly_timeframes_are_disabled_until_hourly_data(app):
    app.open()
    for label in ("1s", "2s", "4s"):
        assert not app.page.get_by_role("button", name=label, exact=True).is_disabled()
    app.page.get_by_role("button", name="4s", exact=True).click()
    app.wait_for_legend("· 4s ·")
    assert app.page.evaluate("location.hash") == "#THYAO.IS/4h"
    assert app.page.get_by_role("button", name="4s", exact=True).get_attribute("aria-pressed") == "true"
    assert app.problems == []


def test_weekly_timeframe(app):
    app.open()
    app.page.get_by_role("button", name="1H", exact=True).click()
    app.wait_for_legend("· 1H ·")
    assert app.page.evaluate("location.hash") == "#THYAO.IS/1w"
    assert app.page.get_by_role("button", name="1H", exact=True).get_attribute("aria-pressed") == "true"
    assert app.problems == []


def test_list_switch_and_symbol_click(app):
    app.open()
    app.page.get_by_role("button", name="DAX 40", exact=True).click()
    rows = app.page.locator("#sembol-listesi button")
    assert rows.count() == 40
    title = rows.nth(4).get_attribute("title")  # "SYMBOL · Ad"
    symbol = title.split(" · ")[0]
    rows.nth(4).click()
    app.wait_for_legend(symbol + " · ")
    assert app.legend().startswith(symbol)
    assert rows.nth(4).get_attribute("aria-current") == "true"
    assert app.problems == []


def test_search_with_turkish_letters_opens_symbol_and_its_list(app):
    app.open()
    for query, symbol, list_label in (("intc", "INTC", "NASDAQ 100"), ("isctr", "ISCTR.IS", "BIST 30"),
                                      ("usdtry", "USDTRY=X", "Döviz")):
        app.page.fill("#sembol-ara", query)
        app.page.keyboard.press("Enter")
        app.wait_for_legend(symbol + " · ")
        assert app.page.locator("#liste-secimi button[aria-pressed=true]").inner_text() == list_label
    # Dövizde fiyat 4 hane
    assert re.search(r"K\s*\d+,\d{4}", app.legend())
    assert app.problems == []


def test_unknown_search_shows_message(app):
    app.open()
    app.page.fill("#sembol-ara", "boyle bir sembol yok")
    app.page.keyboard.press("Enter")
    assert "bulunamadı" in app.status()
    assert app.problems == []


def test_log_scale_toggle(app):
    app.open()
    button = app.page.locator("#log-olcek")
    # 07.12 (Yağız): tuş soldaki araç çubuğunda, mıknatısın hemen üstünde.
    order = app.page.evaluate("() => [...document.querySelectorAll('#cizim-araclari > *')].map((el) => el.id)")
    assert order.index("log-olcek") + 1 == order.index("cizim-miknatis")
    assert app.page.locator(".ust #log-olcek").count() == 0  # üst çubukta değil
    assert button.bounding_box()["y"] < app.page.locator("#cizim-miknatis").bounding_box()["y"]
    assert button.get_attribute("aria-pressed") == "false"
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    button.click()
    assert button.get_attribute("aria-pressed") == "false"
    assert app.problems == []


def test_crosshair_updates_legend(app):
    app.open()
    last = app.legend()
    before = app.page.evaluate("document.getElementById('mum-bilgisi').textContent")
    box = app.page.locator("#grafik").bounding_box()
    app.page.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + box["height"] * 0.5)
    app.page.wait_for_function("(before) => document.getElementById('mum-bilgisi').textContent !== before",
                               arg=before)
    hovered = app.legend()
    assert hovered != last
    assert "Hacim –" not in hovered  # imleçteki mumun hacmi de görünür
    assert app.problems == []


def test_data_error_is_shown_to_user(app):
    app.open("#SNDK/1d")  # sahte kaynakta SNDK hata veriyor
    assert "veri alınamadı" in app.status()
    assert app.page.locator("#durum.hata").count() == 1
    # Beklenen tek sorun bu sembolün 502 cevabı (ve tarayıcının onu konsola yazması).
    unexpected = [p for p in app.problems if "502" not in p and "status of 502" not in p]
    assert unexpected == []


def test_address_with_unknown_symbol_falls_back_to_default(app):
    app.open("#BOYLE_BIR_SEMBOL_YOK/1w")
    assert app.legend().startswith("THYAO.IS")
    assert app.page.evaluate("location.hash") == "#THYAO.IS/1w"
    assert app.problems == []


def test_page_buttons_look_like_tabs(app):
    """08.12 (Yağız): üstteki Tarayıcı / Piyasa / Haberler… düğmeleri Grafik ve Finansallar sekmeleri gibi görünür."""
    app.open()
    style = "([sel, prop]) => getComputedStyle(document.querySelector(sel))[prop]"
    tab = app.page.evaluate(style, ["#sekme-grafik", "borderBottomColor"])
    assert app.page.evaluate(style, ["#sayfa-piyasa-bakisi", "backgroundColor"]) == "rgba(0, 0, 0, 0)"
    app.page.click("#sayfa-piyasa-bakisi")
    app.page.wait_for_function("() => document.getElementById('sayfa-piyasa-bakisi').getAttribute('aria-pressed') === 'true'")
    assert app.page.evaluate(style, ["#sayfa-piyasa-bakisi", "borderBottomColor"]) == tab  # seçili sekmenin alt çizgisi
    assert app.page.evaluate(style, ["#sayfa-piyasa-bakisi", "backgroundColor"]) == "rgba(0, 0, 0, 0)"
    assert app.page.evaluate(style, ["#sayfa-atolye", "borderBottomColor"]) != tab
    assert app.problems == []


def test_market_group_has_overview_and_explorer_subpages(app):
    """08.12 (Yağız): üstte tek "Piyasa bakışı"; altında Genel bakış (eski Piyasa) ve öbürleri. G-930: Tarayıcı artık
    "Tarama sistemleri" altında; burada ikinci sayfa olarak Sektör gezgini denenir."""
    app.open()
    assert app.page.is_hidden("#piyasa-sekmeleri")
    assert app.page.locator(".ust > #sayfa-tarayici").count() == 0  # üst çubukta artık ayrı Tarayıcı düğmesi yok
    app.page.click("#sayfa-piyasa-bakisi")  # ilk açılış: genel bakış
    app.page.wait_for_selector("#piyasa", state="visible")
    assert app.page.is_visible("#piyasa-sekmeleri")
    assert app.page.inner_text("#sayfa-piyasa") == "Genel bakış"
    assert app.page.get_attribute("#sayfa-piyasa", "aria-pressed") == "true"
    app.page.click("#sayfa-gezgin")
    app.page.wait_for_selector("#gezgin", state="visible")
    assert app.page.is_hidden("#piyasa") and app.page.is_visible("#piyasa-sekmeleri")
    app.page.click("#sayfa-piyasa-bakisi")  # G-853: başlık açıkken basılırsa sayfa açık kalır
    assert app.page.is_visible("#gezgin")
    app.page.click("#sayfa-anasayfa")  # grafiğe "Anasayfa" döndürür
    app.page.wait_for_selector("#grafik", state="visible")
    assert app.page.is_hidden("#piyasa-sekmeleri")
    app.page.click("#sayfa-piyasa-bakisi")  # son açılan alt sayfa hatırlanır
    app.page.wait_for_selector("#gezgin", state="visible")
    assert app.problems == []


def test_failed_chart_can_be_tried_again(app):
    """G-909: hata kutusundaki "Yeniden dene" aynı grafiği yeniden ister; veri gelince kutu kapanır."""
    broken = {"detail": "AAPL için veri alınamadı: Yahoo'ya ulaşılamadı. İnternet bağlantısını kontrol edip yeniden deneyin."}
    app.page.route("**/api/candles?*", lambda route: route.fulfill(status=502, json=broken))
    app.open("#AAPL/1d")
    button = app.page.locator("#durum .yeniden-dene")
    button.wait_for()
    assert app.status().count("AAPL") == 1
    app.page.unroute("**/api/candles?*")
    button.click()
    app.page.wait_for_function("() => document.getElementById('durum').textContent === ''")
    assert "Hacim" in app.legend()
