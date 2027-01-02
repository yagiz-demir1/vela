"""G-081: Göstergeler menüsü ve grafikte göstergeler tarayıcı testleri."""

import pandas as pd


def test_indicator_menu_interactions(app):
    app.open()
    # Menü aç-kapa
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    assert app.page.is_visible("#gosterge-menusu")
    app.page.keyboard.press("Escape")
    app.page.wait_for_selector("#gosterge-menusu", state="hidden")
    assert not app.page.is_visible("#gosterge-menusu")

def test_add_panel_indicator_rsi(app):
    app.open()
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="rsi"]')
    
    # RSI bir panel göstergesidir, bölme sayısı 2 olmalı
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    # Wait for parameters to appear in label
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('(14)')")
    assert "(14)" in app.page.inner_text("#gosterge-listesi")
    
    # Silme
    app.page.click('button[data-kaldir="rsi"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '1'")
    assert "(14)" not in app.page.inner_text("#gosterge-listesi")
    assert app.problems == []

def test_add_price_indicator_sma(app):
    app.open()
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="sma"]')
    
    # SMA bir fiyat göstergesidir, bölme sayısı değişmez
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('(20)')")
    assert app.page.locator("#grafik").get_attribute("data-bolme-sayisi") == "1"
    assert app.problems == []

def test_indicator_persistence_and_max_panels(app):
    app.open()
    # 6 panel göstergesi ekle (G-1436: sınır 3'ten 6'ya çıktı)
    indicators = ["rsi", "macd", "atr", "cci", "mfi", "roc", "stochastic"]
    for i in range(6):
        app.page.click("#gostergeler")
        app.page.click(f'button[data-gosterge="{indicators[i]}"]')
        app.page.wait_for_timeout(500)

    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '7'")
    
    # 7. panel göstergesini eklemeyi dene, hata mesajı gelmeli
    app.page.click("#gostergeler")
    app.page.click(f'button[data-gosterge="{indicators[6]}"]')
    app.page.wait_for_function("() => document.getElementById('durum').innerText.includes('En fazla 6 panel')")
    assert app.page.locator("#grafik").get_attribute("data-bolme-sayisi") == "7"

    # Sayfayı yenile, göstergeler durmalı
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('(14)')")
    assert "(14)" in app.page.inner_text("#gosterge-listesi")
    assert app.page.locator("#grafik").get_attribute("data-bolme-sayisi") == "7"
    assert app.problems == []


def test_indicators_are_redrawn_when_the_symbol_changes(app):
    """Sembol değişince seçili göstergeler yeni sembolün verisiyle yeniden çizilir (inceleme, 30.11)."""
    app.open()
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="rsi"]')
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('(14)')")
    first = app.page.inner_text("#gosterge-listesi")
    row = app.page.locator("#sembol-listesi button").nth(3)  # listeden başka bir sembol
    symbol = row.get_attribute("title").split(" · ")[0]
    row.click()
    app.wait_for_legend(symbol + " · ")
    app.page.wait_for_function(
        "(old) => { const t = document.getElementById('gosterge-listesi').innerText;"
        " return t.includes('(14)') && t !== old; }", arg=first)
    assert app.page.locator("#grafik").get_attribute("data-bolme-sayisi") == "2"
    assert app.problems == []


# --- G-104: gösterge ayarları penceresi -----------------------------------------------------------

DIALOG = "#gosterge-ayarlari"


def add_sma(app):
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="sma"]')


def legend_has(app, text):
    app.page.wait_for_function("(t) => document.getElementById('gosterge-listesi').innerText.includes(t)", arg=text)


def value_color(app, row=0):
    # Değerler her çizimde yeniden kurulur: bulma ve okuma tek adımda yapılır, yoksa sayfadan kalkmış öğenin rengi boş okunur.
    return app.page.wait_for_function("""(row) => {
        const value = document.querySelectorAll('#gosterge-listesi .gosterge-satiri')[row]?.querySelector('.degerler span');
        return value && getComputedStyle(value).color;
    }""", arg=row).json_value()


def test_indicator_settings_change_params_and_color(app):
    app.open()
    add_sma(app)
    legend_has(app, "(20)")
    before = app.page.inner_text("#gosterge-listesi .degerler")
    assert value_color(app) == "rgb(41, 98, 255)"  # varsayılan mavi (#2962ff)

    app.page.click('button[data-ayar="sma"]')
    app.page.wait_for_selector(DIALOG, state="visible")
    assert "Basit Hareketli Ortalama" in app.page.inner_text(f"{DIALOG} h2")
    assert app.page.input_value(f'{DIALOG} input[data-param="window"]') == "20"
    assert app.page.input_value(f'{DIALOG} input[data-renk="sma"]') == "#2962ff"

    app.page.fill(f'{DIALOG} input[data-param="window"]', "0")  # geçersiz: pencere açık kalır, gösterge değişmez
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => document.getElementById('gosterge-ayar-hata').innerText.includes('1 ile 500')")
    assert app.page.is_visible(DIALOG)
    assert "(20)" in app.page.inner_text("#gosterge-listesi")

    app.page.fill(f'{DIALOG} input[data-param="window"]', "50")
    app.page.fill(f'{DIALOG} input[data-renk="sma"]', "#ff0000")
    app.page.select_option(f'{DIALOG} select[data-kalinlik="sma"]', "3")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_selector(DIALOG, state="hidden")
    legend_has(app, "(50)")
    app.page.wait_for_function(
        "(old) => document.querySelector('#gosterge-listesi .degerler').innerText !== old", arg=before)
    assert value_color(app) == "rgb(255, 0, 0)"
    saved = app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.gostergeler'))")
    assert saved == [{"name": "sma", "params": {"window": 50}, "style": {"sma": {"color": "#ff0000", "lineWidth": 3}}}]

    app.page.reload()
    app.wait_until_ready()
    legend_has(app, "(50)")
    assert value_color(app) == "rgb(255, 0, 0)"
    assert app.problems == []


def test_indicator_settings_defaults_cancel_and_duplicates(app):
    app.open()
    add_sma(app)
    legend_has(app, "(20)")

    app.page.click('button[data-ayar="sma"]')
    app.page.fill(f'{DIALOG} input[data-param="window"]', "77")
    app.page.keyboard.press("Escape")  # Esc: değişiklik yok
    app.page.wait_for_selector(DIALOG, state="hidden")
    assert "(77)" not in app.page.inner_text("#gosterge-listesi")

    app.page.click('button[data-ayar="sma"]')
    assert app.page.input_value(f'{DIALOG} input[data-param="window"]') == "20"
    app.page.fill(f'{DIALOG} input[data-param="window"]', "30")
    app.page.fill(f'{DIALOG} input[data-renk="sma"]', "#00ff00")
    app.page.click("#gosterge-ayar-varsayilan")
    assert app.page.input_value(f'{DIALOG} input[data-param="window"]') == "20"
    assert app.page.input_value(f'{DIALOG} input[data-renk="sma"]') == "#2962ff"
    app.page.fill(f'{DIALOG} input[data-param="window"]', "30")
    app.page.click("#gosterge-ayar-iptal")  # İptal: değişiklik yok
    app.page.wait_for_selector(DIALOG, state="hidden")
    assert "(30)" not in app.page.inner_text("#gosterge-listesi")

    app.page.click('button[data-ayar="sma"]')  # SMA 20 → 50, sonra ikinci SMA (20) eklenir
    app.page.fill(f'{DIALOG} input[data-param="window"]', "50")
    app.page.click("#gosterge-ayar-tamam")
    legend_has(app, "(50)")
    add_sma(app)
    legend_has(app, "(20)")
    app.page.locator('button[data-ayar="sma"]').nth(1).click()
    app.page.fill(f'{DIALOG} input[data-param="window"]', "50")  # ilkiyle aynı: kabul edilmez
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => document.getElementById('gosterge-ayar-hata').innerText.includes('zaten var')")
    assert app.page.is_visible(DIALOG)
    app.page.click("#gosterge-ayar-iptal")
    text = app.page.inner_text("#gosterge-listesi")
    assert "(50)" in text and "(20)" in text
    assert app.problems == []


# --- 08.12 (Yağız): menüde "Kendin yap" en üstte, arama kutusu, daha fazla gösterge ------------------------


def menu_names(app):
    items = app.page.locator('#gosterge-menusu button[data-gosterge]:visible')
    return [items.nth(i).get_attribute("data-gosterge") for i in range(items.count())]


def test_menu_starts_with_custom_button_and_search_filters(app):
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    # G-1685: üst satırda arama kutusu ile "Kendin yap", arama odakta.
    head = app.page.locator("#gosterge-menusu .gm-ust")
    assert head.locator("#gosterge-ara, #gosterge-yaz").count() == 2
    assert app.page.evaluate("() => document.activeElement?.id") == "gosterge-ara"
    names = menu_names(app)
    for name in ("sma", "rsi", "supertrend", "psar", "mfi", "stoch_rsi", "aroon", "hma", "vwma", "cmf"):
        assert name in names
    assert app.page.locator("#gosterge-menusu .menu-grup-basligi").count() >= 4  # gruplar

    app.page.fill("#gosterge-ara", "süper")  # Türkçe harf, büyük-küçük fark etmez
    assert menu_names(app) == ["supertrend", "super_smoother"]  # Enter ilkini ekler; ikincisi G-1581
    app.page.fill("#gosterge-ara", "hacim")  # grup adı da aranır
    assert set(menu_names(app)) == {"obv", "mfi", "cmf", "vwma", "vwap", "vwap_gun", "vwap_zirve_dip", "ad", "chaikin_osc", "force",
                                    "goreli_hacim", "eom", "pvt", "klinger",  # G-1440
                                    "pvo", "hacim_orani", "nvi", "pvi",  # G-1582
                                    "vwap_bant", "islem_tutari", "hacim_seviyeleri",  # G-1690, G-1691
                                    "ekosistem", "puan_sistemi"}  # G-200, G-230; G-601/G-603: puanların hacim parçası
    app.page.fill("#gosterge-ara", "ortalama")
    filtered = menu_names(app)
    assert "sma" in filtered and "ema" in filtered and "rsi" not in filtered
    app.page.fill("#gosterge-ara", "yokböylebirşey")
    assert menu_names(app) == []
    assert "bulunamadı" in app.page.inner_text("#gosterge-menusu").lower()

    # Enter: süzülen ilk gösterge eklenir, menü kapanır.
    app.page.fill("#gosterge-ara", "supertrend")
    app.page.press("#gosterge-ara", "Enter")
    app.page.wait_for_selector("#gosterge-menusu", state="hidden")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Supertrend')")
    # Menü yeniden açılınca arama temiz.
    app.page.click("#gostergeler")
    assert app.page.input_value("#gosterge-ara") == ""
    assert len(menu_names(app)) > 20
    assert app.problems == []


def test_new_panel_indicator_is_drawn_in_its_own_pane(app):
    app.open()
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="mfi"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('MFI')")
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="psar"]')
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Parabolik')")
    assert app.page.get_attribute("#grafik", "data-bolme-sayisi") == "2"  # fiyat üstü
    assert app.problems == []


def test_indicator_can_be_computed_on_weekly_bars(app):
    """08.12 çoklu zaman dilimi: günlük grafikte haftalık SMA; seçim saklanır, haftalık grafikte etkisiz."""
    app.open()
    add_sma(app)
    legend_has(app, "(20)")
    daily_values = app.page.inner_text("#gosterge-listesi .degerler")
    requests = []
    app.page.on("request", lambda r: requests.append(r.url) if "/api/indicator?" in r.url else None)
    app.page.click('button[data-ayar="sma"]')
    app.page.wait_for_selector(DIALOG, state="visible")
    assert app.page.input_value("#gosterge-ayar-kaynak") == ""  # varsayılan: grafikle aynı
    app.page.select_option("#gosterge-ayar-kaynak", "1w")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_selector(DIALOG, state="hidden")
    legend_has(app, "(20) · Haftalık")
    app.page.wait_for_function("(old) => document.querySelector('#gosterge-listesi .degerler').innerText !== old",
                               arg=daily_values)
    assert any("source_timeframe=1w" in url for url in requests)

    app.page.reload()
    app.wait_until_ready()
    legend_has(app, "(20) · Haftalık")  # seçim saklanır
    app.page.click('button[data-ayar="sma"]')
    assert app.page.input_value("#gosterge-ayar-kaynak") == "1w"
    app.page.keyboard.press("Escape")
    app.page.click("#zaman-dilimleri button:text-is('1H')")
    app.page.wait_for_function("() => { const t = document.getElementById('gosterge-listesi').innerText;"
                               " return t.includes('(20)') && !t.includes('Haftalık'); }")
    assert app.problems == []


def test_native_controls_follow_the_dark_theme(app):
    """08.12 (Yağız): ayar penceresindeki sayı kutusunun okları beyaz değil, koyu temada çizilir."""
    app.open()
    add_sma(app)
    legend_has(app, "(20)")
    app.page.click('button[data-ayar="sma"]')
    app.page.wait_for_selector(DIALOG, state="visible")
    for selector in (f'{DIALOG} input[data-param="window"]', "#gosterge-ayar-kaynak"):
        assert app.page.eval_on_selector(selector, "(el) => getComputedStyle(el).colorScheme") == "dark"


SECOND_PACK = ("vwap", "pivot", "bollinger_b", "bollinger_width", "chandelier", "squeeze", "hv", "kama", "zscore",
               "linreg", "ad")


def test_second_indicator_pack_is_in_the_menu_and_draws(app):
    """11.12 (G-200): ikinci paket menüde; fiyat üstü (pivot) ve panel (sıkışma) göstergesi çizilir."""
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    names = menu_names(app)
    for name in SECOND_PACK:
        assert name in names
    app.page.fill("#gosterge-ara", "destek")
    assert menu_names(app) == ["pivot", "fraktal", "onceki_donem",  # fraktal: G-1440, onceki_donem: G-1580
                               "hacim_seviyeleri", "fibonacci", "camarilla", "cpr"]  # G-1690
    app.page.fill("#gosterge-ara", "")
    app.page.click('button[data-gosterge="pivot"]')
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Pivot')")
    assert app.page.get_attribute("#grafik", "data-bolme-sayisi") == "1"
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="squeeze"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Sıkışma')")
    assert app.problems == []


THIRD_PACK = ("ppo", "trix", "ultimate", "vortex", "chaikin_osc", "force", "chop", "ulcer", "coppock", "fisher",
              "elder", "crsi", "alma", "zlema", "mcginley")


def test_third_indicator_pack_is_in_the_menu_and_draws(app):
    """11.12 (G-230): üçüncü paket menüde; fiyat üstü (ALMA) ve panel (Connors RSI) göstergesi çizilir."""
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    names = menu_names(app)
    for name in THIRD_PACK:
        assert name in names
    app.page.click('button[data-gosterge="alma"]')
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('ALMA')")
    assert app.page.get_attribute("#grafik", "data-bolme-sayisi") == "1"
    app.page.click("#gostergeler")
    app.page.click('button[data-gosterge="crsi"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Connors')")
    assert app.problems == []


def test_relative_strength_opens_as_sub_panel(app):
    """11.12 (G-231): endekse göre göreli güç menüde (Momentum) ve alt panelde çizilir."""
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    app.page.fill("#gosterge-ara", "endekse")
    assert menu_names(app) == ["goreli_guc", "endeks_beta", "endeks_fark"]  # G-601: getiri farkı, G-1502: beta
    app.page.click('button[data-gosterge="goreli_guc"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('göreli güç')")
    assert app.problems == []

def test_rate_series_opens_as_sub_panel(app):
    """11.12: faiz/enflasyon/reel faiz menüde kendi grubunda; seçilince alt panelde çizilir."""
    import os
    from pathlib import Path

    rates = Path(os.environ["VELA_FAIZ_DIR"]) / "TRY.csv"
    rates.write_text("date,annual_pct\n2010-01-01,40.0\n", encoding="utf-8")
    try:
        app.open()
        app.page.click("#gostergeler")
        group = app.page.locator("#gosterge-menusu .menu-grup", has_text="Faiz ve enflasyon")
        assert group.locator("button[data-gosterge]").count() == 10
        app.page.fill("#gosterge-ara", "reel")
        assert app.page.locator('button[data-gosterge="reel_usd"]').is_visible()
        assert not app.page.locator('button[data-gosterge="rsi"]').is_visible()
        app.page.fill("#gosterge-ara", "")
        app.page.click('button[data-gosterge="faiz_try"]')
        app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
        app.page.wait_for_function(
            "() => document.getElementById('gosterge-listesi').innerText.includes('Politika faizi')")
        assert app.problems == []
    finally:
        rates.unlink(missing_ok=True)


def test_macro_series_open_as_sub_panel(app):
    """G-352: işsizlik, büyüme, iş ve tüketici güveni menüde "Makro" grubunda; seçilince alt panelde çizilir."""
    import os
    from pathlib import Path

    series = Path(os.environ["VELA_MAKRO_DIR"]) / "issizlik_tr.csv"
    series.parent.mkdir(parents=True, exist_ok=True)
    series.write_text("period,value,published\n2010-01-01,10.5,2010-03-15\n", encoding="utf-8")
    try:
        app.open()
        app.page.click("#gostergeler")
        group = app.page.locator("#gosterge-menusu .menu-grup", has_text="Makro")
        assert group.locator("button[data-gosterge]").count() == 16
        app.page.fill("#gosterge-ara", "işsizlik")
        assert app.page.locator('button[data-gosterge="issizlik_us"]').is_visible()
        assert not app.page.locator('button[data-gosterge="rsi"]').is_visible()
        app.page.fill("#gosterge-ara", "")
        app.page.click('button[data-gosterge="issizlik_tr"]')
        app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
        app.page.wait_for_function(
            "() => document.getElementById('gosterge-listesi').innerText.includes('İşsizlik oranı')")
        assert app.problems == []
    finally:
        series.unlink(missing_ok=True)


# --- 24.12 (Yağız): yöne göre renk, ek ayarlar ve dördüncü paket (G-1435…G-1440) --------------------------


def pick(app, name):
    app.page.click("#gostergeler")
    app.page.click(f'button[data-gosterge="{name}"]')
    app.page.wait_for_selector(f'button[data-ayar="{name}"]')
    # Menüden seçince fare grafiğin üstünde kalabilir: değerler imlecin mumunu gösterir ve ⚙ düğmesinin yeri
    # imleç çekilince kayar. Fareyi kenara al, düğme yerinde dursun.
    app.page.mouse.move(0, 0)


def saved_indicators(app):
    return app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.gostergeler'))")


def test_tillson_is_green_when_rising_and_red_when_falling(app):
    app.open()
    pick(app, "t3")
    app.page.wait_for_function("() => /\\d/.test(document.querySelector('#gosterge-listesi .degerler').innerText)")
    assert value_color(app) in ("rgb(31, 174, 99)", "rgb(242, 54, 69)")
    app.page.click('button[data-ayar="t3"]')
    assert app.page.input_value(f'{DIALOG} select[data-kural="t3"]') == "yon"
    app.page.fill(f'{DIALOG} input[data-yukari="t3"]', "#0000ff")
    app.page.fill(f'{DIALOG} input[data-asagi="t3"]', "#0000ff")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_selector(DIALOG, state="hidden")
    app.page.wait_for_function("() => getComputedStyle(document.querySelector('#gosterge-listesi .degerler span'))"
                               ".color === 'rgb(0, 0, 255)'")
    app.page.click('button[data-ayar="t3"]')
    app.page.select_option(f'{DIALOG} select[data-kural="t3"]', "")  # özellik kapanınca çizginin kendi rengi
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => getComputedStyle(document.querySelector('#gosterge-listesi .degerler span'))"
                               ".color === 'rgb(41, 98, 255)'")
    assert app.problems == []


def test_indicator_can_be_hidden_without_removing_it(app):
    app.open()
    pick(app, "rsi")
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.click('button[data-goster="rsi"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '1'")
    app.page.reload()
    app.wait_until_ready()
    assert saved_indicators(app)[0]["hidden"] is True
    app.page.click('button[data-goster="rsi"]')
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    assert app.problems == []


def test_levels_price_source_and_single_lines_are_saved(app):
    app.open()
    pick(app, "macd")
    app.page.click('button[data-ayar="macd"]')
    app.page.uncheck(f'{DIALOG} input[data-gorunur="signal"]')
    app.page.select_option(f'{DIALOG} select[data-cizgi="macd"]', "2")
    app.page.fill("#gosterge-ayar-seviyeler", "x")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => document.getElementById('gosterge-ayar-hata').innerText.includes('sayı olmalı')")
    app.page.fill("#gosterge-ayar-seviyeler", "-1,5; 1,5")
    with app.page.expect_response(lambda r: "/api/indicator?" in r.url and "price_source=hlc3" in r.url) as answer:
        app.page.select_option("#gosterge-ayar-fiyat", "hlc3")
        app.page.click("#gosterge-ayar-tamam")
    assert answer.value.ok
    app.page.wait_for_function("() => document.querySelectorAll('#gosterge-listesi .degerler span').length === 2")
    saved = saved_indicators(app)[0]
    assert saved["levels"] == [-1.5, 1.5] and saved["priceSource"] == "hlc3"
    assert saved["style"]["signal"]["hidden"] is True and saved["style"]["macd"]["lineStyle"] == "2"
    app.page.reload()
    app.wait_until_ready()
    app.page.click('button[data-ayar="macd"]')
    assert app.page.input_value("#gosterge-ayar-seviyeler") == "-1.5; 1.5"
    assert app.page.input_value("#gosterge-ayar-fiyat") == "hlc3"
    assert app.problems == []


def test_own_default_is_used_for_the_next_added_indicator(app):
    app.open()
    add_sma(app)
    app.page.click('button[data-ayar="sma"]')
    app.page.fill(f'{DIALOG} input[data-param="window"]', "55")
    app.page.check("#gosterge-ayar-kaydet")
    app.page.click("#gosterge-ayar-tamam")
    legend_has(app, "(55)")
    app.page.click('button[data-kaldir="sma"]')
    app.page.wait_for_selector('button[data-ayar="sma"]', state="detached")
    add_sma(app)
    legend_has(app, "(55)")
    app.page.click('button[data-ayar="sma"]')  # işaret kalkınca fabrika ayarı
    app.page.uncheck("#gosterge-ayar-kaydet")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_selector(DIALOG, state="hidden")
    app.page.click('button[data-kaldir="sma"]')
    app.page.wait_for_selector('button[data-ayar="sma"]', state="detached")
    add_sma(app)
    legend_has(app, "(20)")
    assert app.problems == []


def test_fourth_indicator_pack_is_in_the_menu_and_draws(app):
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    assert {"smma", "alligator", "zarf", "ema_serit", "atr_stop", "fraktal", "stc", "tsi", "kst", "cmo", "wavetrend",
            "verimlilik", "goreli_hacim", "eom", "pvt", "klinger", "atr_yuzde", "yang_zhang", "mass",
            "dusus"} <= set(menu_names(app))
    app.page.keyboard.press("Escape")
    for name in ("ema_serit", "atr_stop", "ichimoku", "bollinger", "psar", "wavetrend"):
        pick(app, name)
    app.page.wait_for_function(
        "() => [...document.querySelectorAll('#gosterge-listesi .degerler')].length === 6"
        " && [...document.querySelectorAll('#gosterge-listesi .degerler')].every((el) => /\\d/.test(el.innerText))")
    assert app.problems == []


def test_vwap_from_a_day_opens_its_calendar_and_breadth_explains_a_missing_pack(app):
    """G-1501: gösterge eklenince takvim açılır, seçilen gün etikette yazar. G-1500: paket yoksa nedeni yazılır."""
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    assert {"genislik", "yukselen_dusen", "mcclellan", "yeni_zirve_dip", "vwap_gun", "vwap_zirve_dip", "endeks_beta",
            "endeks_korelasyon", "vix", "getiri_egrisi"} <= set(menu_names(app))
    app.page.click('button[data-gosterge="vwap_gun"]')
    day = app.page.wait_for_selector('#gosterge-ayarlari[open] input[data-param="baslangic"]')
    assert day.get_attribute("type") == "date" and day.input_value()
    last = app.page.evaluate("async () => (await import('./static/js/state.js')).state.bars.at(-20).time")
    chosen = pd.Timestamp(last, unit="s")
    day.fill(f"{chosen:%Y-%m-%d}")
    app.page.click('#gosterge-ayar-formu button[type="submit"]')
    app.page.wait_for_function(
        "(text) => document.getElementById('gosterge-listesi').innerText.toLowerCase().includes(text)", arg=f"{chosen:%d.%m.%Y}")
    app.page.mouse.move(2, 2)  # fare grafikteyse o mumun değeri (seçilen günden önce boş) yazar
    app.page.wait_for_function("() => /\\d/.test(document.querySelector('#gosterge-listesi .degerler').innerText)")
    pick(app, "genislik")
    app.page.wait_for_function("() => document.getElementById('durum').textContent.includes('paket bu bilgisayarda yok')")
    assert [text for text in app.problems if "400" not in text and "Gösterge hatası (genislik)" not in text] == []


def test_sixth_indicator_pack_is_in_the_menu_and_draws(app):
    """G-1580…G-1582: 25 gösterge menüde; fiyat üstünde ve alt panelde çizilir, değerleri yazar."""
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    assert {"ibs", "onceki_donem", "deger_boslugu", "piyasa_yapisi", "td_sayim", "ayi_mum", "heikin_ashi", "clenow",
            "r_kare", "momentum_12_1", "trend_sablonu", "super_smoother", "chande_kroll", "qqe", "laguerre_rsi", "dpo",
            "bop", "wvf", "oynaklik_yuzdelik", "sharpe_kayan", "mevsimsellik", "pvo", "nvi", "pvi",
            "hacim_orani"} <= set(menu_names(app))
    app.page.keyboard.press("Escape")
    for name in ("chande_kroll", "super_smoother", "qqe", "pvo", "piyasa_yapisi", "wvf"):
        pick(app, name)
    app.page.wait_for_function(
        "() => [...document.querySelectorAll('#gosterge-listesi .degerler')].length === 6"
        " && [...document.querySelectorAll('#gosterge-listesi .degerler')].every((el) => /\\d/.test(el.innerText))")
    assert app.problems == []


def test_seventh_indicator_pack_is_in_the_menu_draws_and_feeds_own_conditions(app):
    """G-1690…G-1692: 25 gösterge menüde ve koşul formunda; fiyat üstünde ve alt panelde çizilir."""
    pack = {"rsi_uyumsuzluk", "macd_uyumsuzluk", "hacim_seviyeleri", "vwap_bant", "fibonacci", "camarilla", "cpr",
            "likidite_avi", "emir_blogu", "bosluk", "dar_mum", "halftrend", "kdj", "vidya", "mama", "elder_impulse",
            "ortalama_uzaklik", "seri", "islem_tutari", "takvim", "vix_vade", "move_endeksi", "kredi_istahi",
            "bakir_altin", "dolar_endeksi"}
    app.open()
    app.page.click("#gostergeler")
    app.page.wait_for_selector("#gosterge-menusu", state="visible")
    assert pack <= set(menu_names(app))
    app.page.keyboard.press("Escape")
    shown = app.page.evaluate("""async () => {
        const { CHART_ONLY_INDICATORS } = await import('/static/js/indicators.js');
        const { INDICATOR_GROUPS } = await import('/static/js/indicator-panel.js');
        return INDICATOR_GROUPS.flatMap(([, names]) => names).filter((name) => !CHART_ONLY_INDICATORS.has(name));
    }""")
    assert pack <= set(shown) and len(shown) == len(set(shown))
    for name in ("hacim_seviyeleri", "vwap_bant", "halftrend", "kdj", "rsi_uyumsuzluk", "takvim"):
        pick(app, name)
    app.page.wait_for_function(
        "() => [...document.querySelectorAll('#gosterge-listesi .degerler')].length === 6"
        " && [...document.querySelectorAll('#gosterge-listesi .degerler')].every((el) => /\\d/.test(el.innerText))")
    assert app.problems == []


def box(app, selector):
    return app.page.locator(selector).first.bounding_box()


def test_indicator_window_is_large_with_a_category_list(app):
    """G-1685, G-1686, G-1687: büyük pencere; solda simgeli kategoriler, tıklayınca sağdaki liste o bölüme atlar."""
    app.open()
    app.page.click("#gostergeler")
    window = box(app, "#gosterge-menusu")
    assert window["width"] >= 900 and window["height"] >= 500
    sides = app.page.locator("#gosterge-menusu .gm-kategori:visible")
    groups = app.page.locator("#gosterge-menusu .menu-grup:visible")
    assert sides.count() == groups.count() >= 10
    assert app.page.locator("#gosterge-menusu .gm-kategori svg").count() == sides.count()
    assert "active" in sides.first.get_attribute("class")

    for title in ("Makro", "Hacim"):
        side = app.page.locator("#gosterge-menusu .gm-kategori", has_text=title)
        side.click()
        app.page.wait_for_function(
            "(title) => document.querySelector('.gm-kategori.active')?.textContent.includes(title)", arg=title)
        heading = app.page.locator("#gosterge-menusu .menu-grup-basligi", has_text=title)
        assert heading.bounding_box()["y"] >= box(app, "#gosterge-menusu .gm-liste")["y"] - 1
        assert heading.is_visible()
        assert app.page.is_visible("#gosterge-menusu")
    assert abs(heading.bounding_box()["y"] - box(app, "#gosterge-menusu .gm-liste")["y"]) < 20

    # Elle sona kaydırınca kısa son bölüm işaretlenir.
    app.page.evaluate("() => { const l = document.querySelector('.gm-liste'); l.scrollTop = 0; }")
    app.page.wait_for_function("() => document.querySelector('.gm-kategori.active') === document.querySelector('.gm-kategori')")
    app.page.evaluate("() => { const l = document.querySelector('.gm-liste'); l.scrollTop = l.scrollHeight; }")
    app.page.wait_for_function("() => document.querySelector('.gm-kategori.active') === document.querySelector('.gm-yan').lastElementChild")
    # Aramada eşleşmesi olmayan kategori soldan da gizlenir, sayılar eşleşenleri gösterir.
    app.page.fill("#gosterge-ara", "süper")
    assert sides.count() == 2  # Trend ve G-2356: "Supertrend + ADX" ikilisi
    assert sides.first.locator(".gm-sayi").inner_text() == "2"
    app.page.fill("#gosterge-ara", "")
    assert sides.count() == groups.count() >= 10
    assert app.problems == []


def test_indicator_window_fits_a_small_screen(app):
    """G-1688: küçük pencerede taşmaz, liste kaydırılır."""
    app.page.set_viewport_size({"width": 640, "height": 480})
    app.open()
    app.page.click("#gostergeler")
    window = box(app, "#gosterge-menusu")
    assert window["x"] >= 0 and window["x"] + window["width"] <= 640
    assert window["y"] >= 0 and window["y"] + window["height"] <= 480
    assert app.page.evaluate("() => { const l = document.querySelector('.gm-liste'); "
                             "return l.scrollHeight > l.clientHeight && l.scrollWidth <= l.clientWidth; }")
    app.page.click("#gosterge-menusu button[data-gosterge='sma']")
    app.page.wait_for_selector("#gosterge-menusu", state="hidden")
    assert app.problems == []


def test_name_with_a_parenthesis_is_translated_on_the_chart(app):
    """G-1690: "Emir bloğu (order block) (5)" İngilizcede Türkçe kalıyordu."""
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    app.open()
    # Hazır denetimi Türkçe "Yükleniyor…" yazısına bakar, İngilizcede erken döner: menü kurulunca devam edilir.
    app.page.wait_for_selector('button[data-gosterge="emir_blogu"]', state="attached")
    pick(app, "emir_blogu")
    app.page.wait_for_function(
        "() => document.querySelector('#gosterge-listesi .etiket')?.textContent.trim() === 'Order block (5)'")
    assert app.problems == []


def test_buy_sell_marks_and_shading_are_chosen_in_the_settings(app):
    """G-2341, G-2342: varsayılan kapalı; ayarlardan açılır, saklanır, gizlenince ve sembol değişince işaretler izler."""
    app.open()
    count = "() => Number(document.getElementById('grafik').dataset.alSat || 0)"
    pick(app, "t3")
    app.page.wait_for_function("() => /\\d/.test(document.querySelector('#gosterge-listesi .degerler').innerText)")
    assert app.page.evaluate(count) == 0
    app.page.click('button[data-ayar="t3"]')
    assert not app.page.is_checked("#gosterge-ayar-alsat") and not app.page.is_checked("#gosterge-ayar-alan")
    app.page.check("#gosterge-ayar-alsat")
    app.page.check("#gosterge-ayar-alan")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function(f"() => ({count})() > 3")
    saved = saved_indicators(app)[0]
    assert saved["signals"] is True and saved["shade"] is True
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(f"() => ({count})() > 3")
    app.page.click('button[data-goster="t3"]')
    app.page.wait_for_function(f"() => ({count})() === 0")
    app.page.click('button[data-goster="t3"]')
    app.page.wait_for_function(f"() => ({count})() > 3")
    app.page.click("#grafik-ayarlari-dugmesi")
    app.page.select_option("#grafik-turu", "cizgi")  # ana seri değişir, işaretler yenisine geçer
    app.page.keyboard.press("Escape")
    app.page.wait_for_function(f"() => ({count})() > 3")
    app.page.click('button[data-kaldir="t3"]')
    app.page.wait_for_function(f"() => ({count})() === 0")
    pick(app, "atr")  # yön vermeyen göstergede seçenek yok
    app.page.click('button[data-ayar="atr"]')
    assert app.page.locator("#gosterge-ayar-alsat").count() == 0
    assert app.problems == []


def test_events_are_marks_on_the_candles_and_scores_show_only_the_total(app):
    """G-2344, G-2345, G-2346: olay göstergesi alt panel açmaz, puanın parçaları kapalı gelir, bölge boyanır."""
    app.open()
    for name in ("ayi_mum", "deger_boslugu", "ekosistem"):
        pick(app, name)
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.bolmeSayisi === '2'")
    app.page.wait_for_function("() => Number(document.getElementById('grafik').dataset.olaylar) > 0")
    app.page.wait_for_function("() => document.querySelectorAll('#gosterge-listesi .gosterge-satiri').length === 3"
                               " && [...document.querySelectorAll('#gosterge-listesi .degerler')].every((el) => el.innerText.trim())")
    score = app.page.locator('#gosterge-listesi .gosterge-satiri', has=app.page.locator('[data-ayar="ekosistem"]'))
    assert score.locator(".degerler span").count() == 1
    # G-2353: "son değer çizgisi" açılınca bölgenin gizli kenar serileri çizgi almaz; ayi_mum satırı işaret sayısını yazar.
    lines = app.page.evaluate("""async () => {
        const { state } = await import('/static/js/state.js');
        (await import('/static/js/indicator-panel.js')).showLastLines(true);
        return Object.fromEntries(state.indicators.map((ind) => [ind.name, ind.series.map((s) => s.options().priceLineVisible)]));
    }""")
    assert lines["deger_boslugu"] and not any(lines["deger_boslugu"]) and all(lines["ekosistem"])
    app.page.click('button[data-ayar="ekosistem"]')
    app.page.check(f'{DIALOG} input[data-gorunur="rsi"]')
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => document.querySelector('[data-ayar=\"ekosistem\"]').closest('.gosterge-satiri')"
                               ".querySelectorAll('.degerler span').length === 2")
    app.page.click('button[data-goster="ayi_mum"]')
    app.page.wait_for_function("() => Number(document.getElementById('grafik').dataset.olaylar) === 0")
    assert app.problems == []


def test_signal_strip_is_a_row_per_indicator_and_leaves_the_candles_clean(app):
    """G-2348: varsayılan kapalı; açılınca her gösterge bir satır olur, mumlara işaret konmaz, seçim saklanır."""
    app.open()
    rows = "() => Number(document.getElementById('grafik').dataset.serit || 0)"
    for name in ("most", "t3"):
        pick(app, name)
        app.page.click(f'button[data-ayar="{name}"]')
        assert not app.page.is_checked("#gosterge-ayar-serit")
        app.page.check("#gosterge-ayar-serit")
        app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function(f"() => ({rows})() === 2")
    assert app.page.evaluate("() => document.getElementById('grafik').dataset.alSat") == "0"
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(f"() => ({rows})() === 2")
    app.page.click('button[data-kaldir="t3"]')
    app.page.wait_for_function(f"() => ({rows})() === 1")
    assert [item.get("strip") for item in saved_indicators(app)] == [True]
    assert app.problems == []


def test_eighth_indicator_pack_is_in_the_menu_draws_and_gives_signals(app):
    """G-2349: 12 gösterge menüde ve koşul formunda; hepsinin AL / SAT ayarı vardır, çizilir."""
    pack = {"alphatrend", "pmax", "tott", "sott", "trend_magic", "ssl", "range_filter", "gauss_kanali", "coral",
            "ters_fisher_rsi", "rmi", "waddah"}
    app.open()
    shown = app.page.evaluate("""async () => {
        const { CHART_ONLY_INDICATORS } = await import('/static/js/indicators.js');
        const { INDICATOR_GROUPS } = await import('/static/js/indicator-panel.js');
        const { signalRule } = await import('/static/js/indicator-signals.js');
        return INDICATOR_GROUPS.flatMap(([, names]) => names).filter((name) => !CHART_ONLY_INDICATORS.has(name) && signalRule(name));
    }""")
    assert pack <= set(shown)
    for name in ("alphatrend", "gauss_kanali", "range_filter", "waddah", "rmi"):
        pick(app, name)
    app.page.wait_for_function(
        "() => [...document.querySelectorAll('#gosterge-listesi .degerler')].length === 5"
        " && [...document.querySelectorAll('#gosterge-listesi .degerler')].every((el) => /\\d/.test(el.innerText))")
    app.page.click('button[data-ayar="waddah"]')
    app.page.check("#gosterge-ayar-alsat")
    app.page.click("#gosterge-ayar-tamam")
    app.page.wait_for_function("() => Number(document.getElementById('grafik').dataset.alSat) > 0")
    assert app.problems == []


def pick_pair(app, title):
    app.page.click("#gostergeler")
    app.page.click(f'#gosterge-menusu button[data-ikili="{title}"]')
    app.page.wait_for_selector("#gosterge-menusu", state="hidden")


def saved_windows(app):
    return app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.gostergeler') || '[]')"
                             ".map((i) => [i.name, i.params.window ?? null])")


def test_ready_pairs_add_both_indicators_in_one_click(app):
    """G-2356: pencerenin son bölümü; ikisi birden gelir, grafikteki ikinci kez eklenmez, sığmayan hiç eklenmez."""
    app.open()
    app.page.click("#gostergeler")
    assert "Hazır ikililer" in app.page.locator("#gosterge-menusu .gm-kategori").last.inner_text()
    app.page.fill("#gosterge-ara", "mfi")
    shown = app.page.locator("#gosterge-menusu button[data-ikili]:visible")
    assert shown.all_inner_texts() == ["CMF + MFI", "RSI + MFI"]
    app.page.click('#gosterge-menusu button[data-ikili="CMF + MFI"]')
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('MFI')")
    assert saved_windows(app) == [["cmf", 20], ["mfi", 14]]

    pick_pair(app, "RSI + MFI")  # MFI zaten var
    app.page.wait_for_function("() => JSON.parse(localStorage.getItem('vela.gostergeler')).length === 3")
    pick_pair(app, "SMA 50 + SMA 200")
    app.page.wait_for_function("() => JSON.parse(localStorage.getItem('vela.gostergeler')).length === 5")
    assert saved_windows(app)[2:] == [["rsi", 14], ["sma", 50], ["sma", 200]]
    pick_pair(app, "RSI + MFI")
    app.page.wait_for_function("() => document.body.innerText.includes('RSI + MFI zaten grafikte.')")

    pick_pair(app, "MACD + OBV")  # alt bölmeler: 5
    app.page.wait_for_function("() => JSON.parse(localStorage.getItem('vela.gostergeler')).length === 7")
    pick_pair(app, "MACD + Stokastik")  # 6
    app.page.wait_for_function("() => JSON.parse(localStorage.getItem('vela.gostergeler')).length === 8")
    pick_pair(app, "Supertrend + ADX")
    app.page.wait_for_function("() => document.body.innerText.includes('en fazla 6 olabilir')")
    assert len(saved_windows(app)) == 8  # Supertrend tek başına da gelmedi
    assert app.problems == []


def test_every_indicator_of_a_ready_pair_exists(app):
    """G-2356: gösterge adı değişirse ikili sessizce kaybolmasın."""
    app.open()
    app.page.click("#gostergeler")
    total = app.page.evaluate("() => import('/static/js/indicator-pairs.js').then((m) => m.INDICATOR_PAIRS.length)")
    assert app.page.locator("#gosterge-menusu button[data-ikili]").count() == total
