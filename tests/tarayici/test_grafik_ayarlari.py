"""G-340 (Yağız 11.12): soldaki "Grafik ayarları" paneli: para birimi (TL / USD / EUR), grafik türü, renkler.

Sahte veride kurlar da rastgele yürüyüş: USD grafiğin kapanışı TL kapanışından farklı olmalı ve sunucunun
`currency=USD` cevabıyla aynı olmalı. Seçimler yeniden açılışta korunur.
"""

LAST_CLOSE = "() => document.querySelector('#mum-bilgisi')?.innerText ?? ''"


def last_close(app, symbol, currency=""):
    query = f"symbol={symbol}&timeframe=1d" + (f"&currency={currency}" if currency else "")
    return app.page.evaluate(f"fetch('/api/candles?{query}').then(r => r.json()).then(b => b.candles.at(-1).close)")


def test_chart_settings_currency_type_and_colors(app):
    app.open("#THYAO.IS/1d")
    assert app.page.is_hidden("#grafik-ayarlari")
    app.page.click("#grafik-ayarlari-dugmesi")
    assert app.page.is_visible("#grafik-ayarlari")
    assert app.page.get_attribute('[data-para=""]', "aria-pressed") == "true"  # varsayılan: kendi parası
    assert "USD" not in app.legend().split("\n")[0]

    with app.page.expect_response(lambda r: "/api/candles" in r.url and "currency=USD" in r.url):
        app.page.click('[data-para="USD"]')
    app.wait_for_legend("USD")
    assert last_close(app, "THYAO.IS", "USD") != last_close(app, "THYAO.IS")

    app.page.select_option("#grafik-turu", "heikin")
    assert app.page.is_visible("#grafik-heikin-notu")
    app.page.select_option("#grafik-turu", "cizgi")
    assert app.page.is_hidden("#grafik-heikin-notu")
    app.page.eval_on_selector("#grafik-renk-zemin", "(el) => { el.value = '#ffffff'; el.dispatchEvent(new Event('input')); }")
    assert app.page.is_visible("#grafik-zemin-tema")  # "Temadan" ile temanın rengine döner

    app.page.reload()
    app.wait_until_ready()
    app.wait_for_legend("USD")  # seçimler saklandı
    assert app.page.input_value("#grafik-turu") == "cizgi"
    assert app.page.input_value("#grafik-renk-zemin") == "#ffffff"

    app.page.click("#grafik-ayarlari-dugmesi")
    with app.page.expect_response(lambda r: "/api/candles" in r.url and "currency" not in r.url):
        app.page.click("#grafik-ayar-sifirla")
    assert app.page.input_value("#grafik-turu") == "mum"
    assert app.page.get_attribute('[data-para=""]', "aria-pressed") == "true"
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden("#grafik-ayarlari")
    assert not app.problems, app.problems


def test_currency_choice_is_kept_and_fx_pairs_are_not_converted(app):
    app.open("#THYAO.IS/1d")
    app.page.click("#grafik-ayarlari-dugmesi")
    app.page.click('[data-para="EUR"]')
    app.wait_for_legend("EUR")
    # Kendi parasında (TRY) gösterilen sembolde TL seçimi çevrim yapmaz; döviz kurunda hiç çevrim yapılmaz.
    with app.page.expect_response(lambda r: "/api/candles" in r.url and "USDTRY" in r.url and "currency" not in r.url):
        app.page.goto(app.base_url + "#USDTRY=X/1d")
    assert not app.problems, app.problems


def test_currency_conversion_note_is_removed(app):
    import json
    from vela.web.app import STATIC_DIR

    app.open("#THYAO.IS/1d")
    app.page.click("#grafik-ayarlari-dugmesi")
    panel_text = app.page.inner_text("#grafik-ayarlari")
    assert "Her mum kendi gününün kuruyla" not in panel_text
    assert "Each candle is converted" not in panel_text
    assert "Jede Kerze wird zum Wechselkurs" not in panel_text

    for lang in ("en", "de"):
        dict_path = STATIC_DIR / "i18n" / f"{lang}.json"
        with open(dict_path, encoding="utf-8") as f:
            data = json.load(f)
        assert not any("Her mum kendi gününün kuruyla" in k for k in data)
    assert not app.problems, app.problems
