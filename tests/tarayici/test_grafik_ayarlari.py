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
    from vela.web.app import STATIC_DIR

    app.open("#THYAO.IS/1d")
    app.page.click("#grafik-ayarlari-dugmesi")
    panel_text = app.page.inner_text("#grafik-ayarlari")
    assert "Her mum kendi gününün kuruyla" not in panel_text
    assert "Each candle is converted" not in panel_text
    assert "Jede Kerze wird zum Wechselkurs" not in panel_text

    for lang in ("en", "de"):  # sözlüğün bütün bölümlerinde (exact, scoped, patterns) karşılığı yok
        text = (STATIC_DIR / "i18n" / f"{lang}.json").read_text(encoding="utf-8")
        assert "Her mum kendi gününün kuruyla" not in text
    assert not app.problems, app.problems


# Ana bölmenin son mumdan sonraki boş şeridinde verilen renkteki pikseller (orada yalnız yatay son değer çizgisi olur).
MARGIN_PIXELS = """([r, g, b]) => {
  const canvases = [...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientWidth > 300);
  let found = 0;
  for (const canvas of canvases) {
    const ratio = canvas.width / canvas.clientWidth;
    const data = canvas.getContext('2d').getImageData(canvas.width - Math.round(12 * ratio), 0, Math.round(10 * ratio),
      canvas.height).data;
    for (let i = 0; i < data.length; i += 4) {
      if (data[i] === r && data[i + 1] === g && data[i + 2] === b && data[i + 3] === 255) found += 1;
    }
  }
  return found;
}"""
SMA_COLOR = [0x29, 0x62, 0xFF]


def test_last_value_lines_of_indicators_are_off_until_chosen(app):
    """G-2189: göstergenin son değerinden geçen yatay çizgi kapalı gelir; elle açılınca çizilir ve seçim saklanır."""
    app.open("#THYAO.IS/1d")
    app.page.evaluate("""localStorage.setItem('vela.gostergeler', JSON.stringify([{ name: 'sma', params: { window: 20 } }]));
        localStorage.setItem('vela.grafikAyarlari', JSON.stringify({ type: 'mum', lastLines: true }))""")  # önceki sürümün kaydı
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function("document.querySelector('.gosterge-satiri .degerler')?.textContent.trim().length > 0")
    app.page.wait_for_timeout(300)
    assert app.page.evaluate(MARGIN_PIXELS, SMA_COLOR) == 0
    app.page.click("#grafik-ayarlari-dugmesi")
    assert not app.page.is_checked("#grafik-son-deger")
    app.page.check("#grafik-son-deger")
    drawn = f"(color) => ({MARGIN_PIXELS})(color) > 0"
    app._wait(drawn, SMA_COLOR, 10_000, "Son değer çizgisi açılmadı")
    app.page.reload()
    app.wait_until_ready()
    app._wait(drawn, SMA_COLOR, 10_000, "Açma seçimi saklanmadı")
    app.page.click("#grafik-ayarlari-dugmesi")
    app.page.uncheck("#grafik-son-deger")
    app._wait(f"(color) => ({MARGIN_PIXELS})(color) === 0", SMA_COLOR, 10_000, "Son değer çizgisi kapanmadı")
    assert not app.problems, app.problems
