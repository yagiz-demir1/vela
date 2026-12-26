"""G-160: Ayarlar → Dil'den English seçilince arayüz İngilizce görünür; seçim saklanır (Yağız 11.12).

Metinler kodda Türkçe kalır; `js/i18n.js` sayfadaki yazıları `static/i18n/en.json` sözlüğüyle değiştirir.
Şirket adları ve kullanıcının yazdığı kod çevrilmez.
"""

import re

from vela.ui import saved_strategies

LANGUAGE_KEY = "vela.dil"
TURKISH_LETTERS = "çğıöşüÇĞİÖŞÜ"

# Görünen metinlerde ve ipuçlarında Türkçe harf geçen yazılar (çevirinin dışında bırakılanlar hariç).
LEFTOVER_SCRIPT = """(letters) => {
  const turkish = (text) => [...text].some((c) => letters.includes(c));
  const out = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const element = node.parentElement;
    if (!element || element.closest('[translate="no"], script, style, textarea, code')) continue;
    if (!element.checkVisibility()) continue;
    if (turkish(node.data)) out.add(node.data.trim());
  }
  for (const element of document.body.querySelectorAll('[title], [placeholder], [aria-label]')) {
    if (element.closest('[translate="no"]')) continue;
    for (const name of ['title', 'placeholder', 'aria-label']) {
      const value = element.getAttribute(name);
      if (value && turkish(value)) out.add(value);
    }
  }
  return [...out];
}"""


def open_in(app, language: str) -> None:
    """Sayfayı seçili dille açar ve grafik bilgisi gelene kadar bekler."""
    app.page.goto(app.base_url)
    app.page.evaluate("([key, value]) => localStorage.setItem(key, value)", [LANGUAGE_KEY, language])
    app.page.goto(app.base_url)
    wait_for_chart(app, {"en": "Volume", "de": "Volumen"}.get(language, "Hacim"))


def wait_for_chart(app, word: str) -> None:
    app.page.wait_for_function("(word) => document.getElementById('mum-bilgisi').textContent.includes(word)", arg=word)


def open_language_section(app) -> None:
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='dil']")
    app.page.wait_for_selector(".ayar-icerik[data-bolum='dil']", state="visible")


def company_names(app) -> list[str]:
    return app.page.evaluate("() => fetch('/api/symbols').then((r) => r.json()).then((rows) => rows.map((r) => r.name))")


def test_turkish_is_default_and_english_is_selectable(app):
    app.open()
    assert app.page.evaluate("() => document.documentElement.lang") == "tr"
    assert app.page.inner_text("#sekme-grafik") == "Grafik"
    open_language_section(app)
    assert app.page.input_value("#ayarlar-dil") == "tr"
    options = app.page.eval_on_selector_all("#ayarlar-dil option", "os => os.map(o => [o.value, o.text, o.disabled])")
    assert options == [["tr", "Türkçe", False], ["en", "English", False], ["de", "Deutsch", False]]
    assert app.problems == []


def test_choosing_english_translates_the_page_and_is_remembered(app):
    app.open()
    open_language_section(app)
    with app.page.expect_navigation():
        app.page.select_option("#ayarlar-dil", "en")  # sayfa yeniden yüklenir
    wait_for_chart(app, "Volume")
    assert app.page.evaluate("() => document.documentElement.lang") == "en"
    assert app.page.inner_text("#sekme-grafik") == "Chart"
    assert app.page.inner_text("#gostergeler") == "ƒx Indicators"
    assert app.page.get_attribute("#sembol-ara", "placeholder") == "Search symbol"
    app.page.click("#ayarlar")
    assert app.page.inner_text("#ayarlar-baslik") == "Settings"
    rows = app.page.eval_on_selector_all("#ayarlar-liste .ayar-oge:not([hidden]) .ayar-ad", "es => es.map(e => e.innerText)")
    assert rows == ["Interface", "Language", "Data", "Integrations", "Details"]  # G-1660
    assert app.page.eval_on_selector("#ayarlar-dil", "s => s.selectedOptions[0].text") == "English"
    assert app.page.eval_on_selector("#ayarlar-tema", "s => s.selectedOptions[0].text") == "Dark"
    # Yeniden açılınca da İngilizce
    app.page.reload()
    wait_for_chart(app, "Volume")
    assert app.page.inner_text("#sekme-grafik") == "Chart"
    # Türkçeye dönüş
    open_language_section(app)
    with app.page.expect_navigation():
        app.page.select_option("#ayarlar-dil", "tr")
    wait_for_chart(app, "Hacim")
    assert app.page.inner_text("#sekme-grafik") == "Grafik"
    assert app.page.evaluate("(key) => localStorage.getItem(key)", LANGUAGE_KEY) == "tr"
    assert app.problems == []


def test_english_main_screen_shows_no_turkish_text(app):
    open_in(app, "en")
    leftovers = app.page.evaluate(LEFTOVER_SCRIPT, TURKISH_LETTERS)
    names = company_names(app)
    for name in sorted(names, key=len, reverse=True):  # şirket adları özel addır, çevrilmez
        leftovers = [text.replace(name, "") for text in leftovers]
    leftovers = [text for text in leftovers if any(c in TURKISH_LETTERS for c in text)]
    assert leftovers == []
    # Mum bilgisi: açılış, yüksek, düşük, kapanış → O H L C
    labels = app.page.eval_on_selector_all("#mum-bilgisi .etiket", "es => es.map(e => e.innerText)")
    assert labels == ["O", "H", "L", "C"]
    assert app.problems == []


def test_text_written_later_is_translated(app):
    open_in(app, "en")
    # Sonradan yazılan metin (ör. sunucudan gelen hata) ve değişkenli metin de çevrilir
    app.page.evaluate("() => { document.getElementById('durum').textContent = 'Bu sembol için veri yok.'; }")
    app.page.wait_for_function("() => document.getElementById('durum').textContent === 'No data for this symbol.'")
    app.page.evaluate("() => { document.getElementById('durum').textContent = 'Sembol bulunamadı: XYZ'; }")
    app.page.wait_for_function("() => document.getElementById('durum').textContent === 'Symbol not found: XYZ'")
    # Sözlükte olmayan metin olduğu gibi kalır
    app.page.evaluate("() => { document.getElementById('durum').textContent = 'Sözlükte olmayan cümle'; }")
    app.page.wait_for_timeout(200)
    assert app.page.inner_text("#durum") == "Sözlükte olmayan cümle"
    assert app.problems == []


def test_theme_light_is_translated_by_context(app):
    # "Açık" tema seçeneğinde Light'tır (başka yerlerde başka anlamda kullanılır)
    open_in(app, "en")
    app.page.click("#ayarlar")
    app.page.click("#ayarlar-liste .ayar-oge[data-bolum='arayuz']")
    options = app.page.eval_on_selector_all("#ayarlar-tema option", "os => os.map(o => o.text)")
    assert options == ["Dark", "Light", "Same as system"]
    assert app.problems == []


# --- G-160b: strateji paneli ve atölye ---------------------------------------------------------------------------------


def user_names(app) -> list[str]:
    """Kullanıcının verdiği adlar (sonuç geçmişindeki strateji adları): veridir, çevrilmez."""
    return app.page.evaluate("() => fetch('/api/history').then((r) => r.json()).then((rows) => rows.map((r) => r.strategy))")


def turkish_leftovers(app) -> list[str]:
    """Görünen Türkçe harfli yazılar; şirket adları ve kullanıcının verdiği adlar çıkarılır (özel addır, çevrilmez)."""
    leftovers = app.page.evaluate(LEFTOVER_SCRIPT, TURKISH_LETTERS)
    for name in sorted(set(company_names(app)) | set(user_names(app)), key=len, reverse=True):
        leftovers = [text.replace(name, "") for text in leftovers]
    return [text for text in leftovers if any(c in TURKISH_LETTERS for c in text)]


def run_strategy_test(app) -> None:
    app.page.click("#strateji-test-et")
    app.page.wait_for_selector("#strateji-ozet .kart", timeout=60_000)


def test_english_strategy_result_shows_no_turkish_text(app):
    open_in(app, "en")
    run_strategy_test(app)
    assert turkish_leftovers(app) == []
    labels = app.page.eval_on_selector_all("#strateji-ozet .kart .etiket", "es => es.map(e => e.innerText)")
    assert labels[:2] == ["Total return", "Buy & hold"]
    app.strategy_tab("sonuc")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_sweep_and_mix_show_no_turkish_text(app):
    open_in(app, "en")
    app.open_workshop("karma")
    app.page.click("#portfoy-test-et")
    app.page.wait_for_selector("#portfoy-ozet .kart", timeout=90_000)
    assert turkish_leftovers(app) == []
    app.page.click("#sayfa-anasayfa")
    for name in ("kayitli", "alarm", "bugun", "toplu"):
        app.strategy_tab(name)
        assert turkish_leftovers(app) == [], name
    # G-844: grafik altındaki Tarama kalktı; parametre aramasının sonuçları ve sağlamlık haritası İngilizce
    code = ('@strateji(ad="Map cross", parametreler={"fast": 10, "slow": 50})\n'
            'def cross(f, g, p):\n    return g.sma(p.fast) > g.sma(p.slow), g.sma(p.fast) < g.sma(p.slow)\n')
    status = app.page.evaluate("""async (code) => (await fetch('/api/research/start', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({source: 'parametre', request: '', code,
        universe: 'Emtia', cost_bps: 10, ranges: {fast: {start: 5, stop: 15, step: 5}, slow: {start: 40, stop: 60, step: 10}}})}))
        .status""", code)
    assert status == 200
    app.open_workshop("parametre")
    app.page.wait_for_selector("#parametre-harita .harita-tablosu", timeout=120_000)
    app._wait("() => document.getElementById('parametre-durum').dataset.durum === 'bitti'", None, 120_000, "Arama bitmedi")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_indicator_menu_and_ready_strategies_are_translated(app):
    open_in(app, "en")
    app.page.click("#gostergeler")
    assert turkish_leftovers(app) == []
    assert app.page.locator("#gosterge-menusu", has_text="Simple Moving Average").count() == 1
    app.page.keyboard.press("Escape")
    app.page.click("#hazir-stratejiler")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_workshop_pages_show_no_turkish_text(app):
    open_in(app, "en")
    run_strategy_test(app)
    for name in ("gecmis", "arastirma", "capraz"):
        app.open_workshop(name)
        app.page.wait_for_timeout(500)
        assert turkish_leftovers(app) == [], name
    assert app.page.inner_text("#sayfa-gecmis") == "Result history"
    assert app.problems == []


def test_english_template_menu_and_form(app):
    """G-200: hazır strateji menüsü ve parametre formu İngilizce."""
    open_in(app, "en")
    app.page.click("#hazir-stratejiler")
    app.page.wait_for_selector('#hazir-menusu [data-hazir="donchian-kirilimi"]')
    groups = app.page.locator("#hazir-menusu .menu-grup-basligi").all_text_contents()
    assert groups == ["Trend following", "Mean reversion", "Momentum", "Breakout"]
    app.page.click('#hazir-menusu [data-hazir="donchian-kirilimi"]')
    app.page.wait_for_function("() => document.getElementById('sablon-basligi').textContent === 'Donchian breakout (20/10)'")
    assert app.page.inner_text("#sablon-test-et") == "▶ Apply and test"
    assert app.page.inner_text("#sablon-zayif").startswith("Weak spot:")
    leftovers = [t for t in app.page.locator("#sablon-formu label").all_inner_texts() if any(c in TURKISH_LETTERS for c in t)]
    assert leftovers == []
    assert app.problems == []


# --- G-160c: piyasa bakışı, veri sağlığı, takvim, finansallar -------------------------------------------------------------


def test_english_market_overview_and_scanner(app):
    open_in(app, "en")
    app.open_market("piyasa")
    app.page.wait_for_selector("#piyasa-gruplari .piyasa-tablosu tbody tr")
    app.page.click('#piyasa-grup-sekmeleri button[data-grup="tahvil"]')  # G-1675: faiz kartları bu sekmede
    app.page.wait_for_selector(".faiz-karti .ayrinti")
    assert turkish_leftovers(app) == []
    heads = app.page.eval_on_selector_all(".piyasa-tablosu[data-grup]:first-of-type th", "es => es.map(e => e.innerText)")
    assert heads[0:8] == ["Name", "Last", "1D", "1W", "1M", "3M", "YTD", "1Y"]
    assert app.page.locator(".faiz-karti .ad", has_text="Policy rate · Turkey (CBRT)").count() == 1
    app.open_market("tarayici")
    app.page.click('#tarama-ornekleri button:has-text("Above the 200-day average")')
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app.page.wait_for_function("() => document.getElementById('tarama-durum').dataset.durum === 'tamam'", timeout=60_000)
    assert "symbols meet the condition on the last bar" in app.page.inner_text("#tarama-durum")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_data_health_page(app):
    response = app.page.request.put(f"{app.base_url}api/watchlists/Dil", data={"symbols": ["THYAO.IS", "ASELS.IS"]})
    assert response.ok
    open_in(app, "en")
    app.open_market("veri-sagligi")
    app.page.wait_for_function("() => [...document.querySelectorAll('#saglik-liste option')].some(o => o.value === 'Dil')")
    app.page.select_option("#saglik-liste", "Dil")
    app.page.click("#saglik-denetle")
    app.page.wait_for_selector("#saglik-tablosu tbody tr[data-sembol='THYAO.IS']")
    assert turkish_leftovers(app) == []
    assert app.page.inner_text("tr[data-sembol='THYAO.IS'] .saglik-seviye") == "Warning"
    assert "business days ago" in app.page.inner_text("tr[data-sembol='THYAO.IS'] .saglik-sorunlar")
    assert app.problems == []


def test_english_economic_calendar(app):
    open_in(app, "en")
    app.page.click("#sayfa-haberler")
    app.page.wait_for_selector("#takvim-yaklasan tbody tr td.gun")
    assert turkish_leftovers(app) == []
    days = app.page.eval_on_selector_all("#takvim-yaklasan td.gun, #takvim-gecmis td.gun", "es => es.map(e => e.innerText)")
    assert days and all(day[:3] in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun") for day in days)
    periods = app.page.eval_on_selector_all("#takvim-gecmis td.donem", "es => es.map(e => e.innerText)")
    assert any(period.startswith(("Oct ", "Nov ")) for period in periods)
    assert app.page.locator("#takvim td.olay", has_text="Fed rate decision").count() >= 1
    assert app.problems == []


def test_english_financials_tab(app):
    open_in(app, "en")
    app.page.goto(app.base_url + "#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-ozet .kart")
    assert turkish_leftovers(app) == []
    assert app.page.locator("#finansal-ozet .kart", has_text="Market cap").count() == 1
    assert app.page.inner_text("#finansal-birim") == "billion ₺"
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app.page.wait_for_function("() => /\\d{4} Q[1-4]/.test(document.getElementById('finansal-tablo').innerText)")
    assert turkish_leftovers(app) == []
    app.page.goto(app.base_url + "#GC%3DF/finansallar")
    app.page.wait_for_function("() => document.getElementById('finansal-mesaj').innerText === 'No financial statements for a commodity.'")
    app.page.goto(app.base_url + "#^GDAXI/finansallar")  # G-1620: endekste finansal yerine bileşenler sayfası
    app.page.wait_for_function("() => document.getElementById('endeks-kaynak').innerText.startsWith('Weights: holdings')"
                               " && document.getElementById('endeks-durum').dataset.durum === 'tamam'", timeout=60_000)
    shown = app.page.eval_on_selector_all("#endeks-sayfasi :not([translate=no])", """es => es.flatMap(e => [e.title,
      ...[...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent)])""")
    for name in sorted(company_names(app), key=len, reverse=True):
        shown = [text.replace(name, "") for text in shown]
    assert [text for text in shown if any(c in TURKISH_LETTERS for c in text)] == []


def test_english_first_run_guide(fresh_app):
    """G-201: ilk açılış rehberi İngilizce."""
    app = fresh_app
    app.page.add_init_script(f"localStorage.setItem('{LANGUAGE_KEY}', 'en')")
    app.open()
    app.page.wait_for_selector("#rehber", state="visible")
    app.page.wait_for_function("() => document.getElementById('rehber-baslik').textContent === 'Welcome to Velmast'")
    assert "not investment advice" in app.page.inner_text("#rehber-metin")
    assert app.page.inner_text("#rehber-gec") == "Skip"
    titles = ("Data: pick a symbol", "First strategy: pick a rule", "First test", "Screener",
              "Strategy workshop: result history", "Strategy workshop: backtest",
              "Strategy workshop: parameter search", "Strategy workshop: cross test", "How do relationship statistics work?",
              "Relationship statistics: question and chain")
    for title in titles:
        app.page.click("#rehber-ileri")
        app.page.wait_for_function(f"() => document.getElementById('rehber-baslik').textContent === '{title}'")
        assert not any(c in TURKISH_LETTERS for c in app.page.inner_text("#rehber"))
    assert app.page.inner_text("#rehber-ileri") == "Finish"
    assert app.problems == []


# --- G-160e: nedensellik -------------------------------------------------------------------------------------------------


def test_english_causal_page_shows_no_turkish_text(app):
    from test_nedensellik import BANKA, ENERJI, _write_panel

    # G-427: "vekil ölçü" notu; G-471: büyük hareket; G-472: sonraki günler metinleri de çevrilir
    _write_panel(geopolitics=True, shake=True, aftermath=True)
    open_in(app, "en")
    app.open_workshop("nedensellik")
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Data: 2001')")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-adimlar .nd-adim').length === 2")
    assert turkish_leftovers(app) == []
    assert app.page.get_attribute("#nd-tek-hedef-ara", "placeholder") == "search…"  # G-473: listede arama kutusu
    assert app.page.get_attribute("#nd-tek-hedef-ara", "aria-label") == "Search the list"
    for question, expected in (("Petrol düşerse BIST 100 ne olur?", "Event effect"), ("BIST 100", "corrected together"),
                               ("BIST 100 için güncel durum", "News search is off")):  # G-424: soru kutusunun cevapları
        app.page.fill("#nd-tek-metin", question)
        app.page.click("#nd-tek-sor")
        app.page.wait_for_function("(text) => document.querySelector('#nd-tek-sonuc').textContent.includes(text)", arg=expected)
        for box in app.page.locator("#nd-tek-sonuc details").all():
            box.locator("summary").click()
        assert turkish_leftovers(app) == []
    app.page.fill("#nd-tek-metin", "OPEC petrol üretimini kısıyor")  # G-474: haberden zincir kipinin metinleri
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Chain from news')")
    assert "The predicted series' own move" in app.page.inner_text("#nd-tek-sonuc")  # petrolün kendi hareketi ölçülmez
    assert "No probability is computed" in app.page.inner_text("#nd-tek-sonuc")
    assert "logged for the forward test" in app.page.inner_text("#nd-tek-sonuc")  # G-475: tahmin kayda geçer
    assert "Main prediction" in app.page.inner_text("#nd-tek-sonuc .nd-zincir-kart >> nth=0")
    assert turkish_leftovers(app) == []
    app.page.fill("#nd-tek-metin", "BIST 100 için güncel durum")
    app.page.check("#nd-tek-haber")
    app.page.click("#nd-tek-sor")  # G-477: varsayılan kaynak RSS başlıkları
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('News headlines scanned')")
    assert "Unreadable sources:" in app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")
    assert "Headlines scanned: economy 3, politics and world 0." in app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")  # G-481
    assert "Pages of important headlines read: 1 of 2 pages could be read." in app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")
    marks = app.page.locator("#nd-tek-sonuc .nd-tek-dayanak")  # G-478: sayfa okundu / sadece başlık
    assert marks.all_inner_texts() == ["page read", "headline only"]
    assert "could not be read" in marks.nth(1).get_attribute("title") and "not stored" in marks.nth(0).get_attribute("title")
    assert turkish_leftovers(app) == []
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('within the last 3 hours')")
    assert app.page.inner_text("#nd-tek-yeniden") == "Scan again" and turkish_leftovers(app) == []
    app.page.select_option("#nd-tek-kaynak", "google")  # G-470: Google aramalı cevap, arama zamanı ve "Search again"
    for expected in ("News search done", "in the last 24 hours"):
        app.page.click("#nd-tek-sor")
        app.page.wait_for_function("(text) => document.querySelector('#nd-tek-sonuc').textContent.includes(text)", arg=expected)
        assert "Search time:" in app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")
        assert turkish_leftovers(app) == []
    assert app.page.inner_text("#nd-tek-yeniden") == "Search again"
    app.page.fill("#nd-tek-metin", "")
    assert app.page.inner_text("#nd-eski-ac") == "More sections ▾"  # G-480: Zincir içindeki "Advanced" ile karışmaz
    app.page.click("#nd-eski-ac")  # eski bölümler "More sections" altında
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")  # G-470: haber kaydı tablosu
    app.page.wait_for_selector("#nd-haber-kayit table tbody tr")
    assert "searches logged in total" in app.page.inner_text("#nd-haber-kayit")
    app.page.wait_for_selector("#nd-zincir-tahmin table tbody tr")  # G-475: zincir tahminleri tablosu
    predictions = app.page.inner_text("#nd-zincir-tahmin")
    assert "trading days left" in predictions and "A verdict needs at least 30 main predictions" in predictions
    assert "No main prediction has reached its horizon yet." in predictions
    assert turkish_leftovers(app) == []
    app.page.click("#nedensellik .alt-sekme[data-bolum='zincir']")
    assert app.page.inner_text("#nd-neden option[value='jeopolitik:gpr_eylem']") == "Geopolitical risk – acts (GPR)"  # G-480
    app.page.select_option("#nd-neden", "jeopolitik:gpr_eylem")
    assert app.page.locator("#nd-neden-yon option").all_inner_texts() == ["easing (sharpest 10% fall)", "spike (sharpest 10% rise)",
                                                                  "both (spike + easing)"]
    app.page.select_option("#nd-neden", "close:BZ=F")
    app.page.click("#nd-oto")  # G-371: sade zincir sonucu da çevrilir
    app.page.wait_for_function("() => document.querySelector('#nd-oto-sonuc').textContent.includes('candidates screened')")
    assert turkish_leftovers(app) == []
    app.page.click("#nedensellik .alt-sekme[data-bolum='derin']")  # G-372: derin arama sonucu da çevrilir
    app.page.click("#nd-derin")
    app.page.wait_for_function("() => document.querySelector('#nd-derin-sonuc').textContent.includes('Verdicts')", timeout=60000)
    assert turkish_leftovers(app) == []
    app.page.click("#nedensellik .alt-sekme[data-bolum='zincir']")
    app.page.click("#nd-gelismis > summary")
    steps = app.page.locator("#nd-adimlar .nd-adim")
    steps.nth(0).locator(".nd-sutun").select_option(ENERJI)
    steps.nth(0).locator(".nd-yon").select_option("down")
    steps.nth(1).locator(".nd-sutun").select_option(BANKA)
    app.page.click("#nd-test")
    app.page.wait_for_selector("#nd-sonuc .nd-kart")
    card = app.page.inner_text("#nd-sonuc .nd-kart")
    assert "2000–2017 (discovery)" in card and "Chance correction" in card and "BIST/Energy" in card
    assert app.page.inner_text("#nd-sonuc .nd-ozet").startswith("In the discovery period (2000–2017)")
    for button, result in (("#nd-degisim", "#nd-degisim-sonuc"), ("#nd-ters", "#nd-ters-sonuc"),
                           ("#nd-ortak", "#nd-ortak-sonuc")):
        app.page.click(button)
        app.page.wait_for_selector(f"{result} .nd-kart")
        assert turkish_leftovers(app) == [], button
    app.page.click("#nedensellik .alt-sekme[data-bolum='gemini']")
    app.page.fill("#nd-soru", "Petrol sektörleri nasıl etkiler?")
    app.page.click("#nd-oner")
    app.page.wait_for_selector("#nd-oneri-sonuc .nd-kart")
    assert turkish_leftovers(app) == []  # Gemini'nin yazdığı mekanizma veridir (çevrilmez, sayılmaz)
    app.page.click("#nedensellik .alt-sekme[data-bolum='sert']")
    app.page.select_option("#nd-sert-sutun", "close:XU100.IS")
    app.page.fill("#nd-sert-bas", "2020-01-01")
    app.page.check("#nd-sert-haber")
    app.page.click("#nd-sert")
    app.page.wait_for_selector("#nd-sert-sonuc table tbody tr")
    sharp = app.page.inner_text("#nd-sert-sonuc")
    assert "Headlines: 3 new headlines (3 in total) · 2 from the private archive · KAP and NSM were read." in sharp
    assert "sharp days" in sharp
    assert turkish_leftovers(app) == []
    app.page.click("#nedensellik .alt-sekme[data-bolum='soru']")  # G-425: belirgin cevap ileri teste yazılır
    app.page.fill("#nd-tek-metin", "Petrol düşerse ne olur?")
    app.page.select_option("#nd-tek-hedef", ENERJI)
    app.page.click("#nd-tek-sor")
    # önceki (güncel durum) cevabında da izleme notu olabilir: yeni cevap "Event effect" kipiyle ayırt edilir
    app.page.wait_for_function("() => ['Event effect', 'tracked in the forward test'].every((text) => document.querySelector('#nd-tek-sonuc').textContent.includes(text))")
    assert turkish_leftovers(app) == []
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-karne table tbody tr")
    assert "Your chains" in app.page.inner_text("#nd-karne")
    # tabloda önceki sorulardan büyüklük tahminleri zaten var: yeni yön tahmininin satırı beklenir
    app.page.wait_for_function("() => document.querySelector('#nd-olay-ileri').textContent.includes('rises less often than usual')")
    assert "moves big more often than usual" in app.page.inner_text("#nd-olay-ileri")  # G-471: büyüklük tahmini
    assert "following 1 days" in app.page.inner_text("#nd-olay-ileri")  # G-472: sonraki günler tahmini
    app.page.wait_for_function("() => document.querySelector('#nd-karne').textContent.includes('Event predictions:')")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_causal_sections_show_no_turkish_text(app):
    """G-479: Sektör / Makro / Hisse bölümlerinin düğmeleri, tabloları ve notları da çevrilir."""
    from test_nedensellik import _write_panel

    _write_panel()
    open_in(app, "en")
    app.open_workshop("nedensellik")
    page = app.page
    page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Data: 2001')")
    page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    assert page.locator("#nedensellik .nd-kisim").all_inner_texts() == ["Sector", "Macro", "Stock"]
    page.click(".nd-kisim[data-kisim='sektor']")
    page.wait_for_function("() => document.querySelectorAll('#nd-kisim-olay option').length > 1")
    assert page.locator("#nd-kisim-olay option").first.inner_text() == "Current events (last two weeks and news)"
    assert "every sector of the market you pick" in page.inner_text("#nd-kisim-aciklama")
    assert turkish_leftovers(app) == []
    page.select_option("#nd-kisim-olay", "sert_dusus:BZ=F")
    page.click("#nd-kisim-goster")
    page.wait_for_selector("#nd-tek-sonuc .nd-kisim-ozet")
    text = page.inner_text("#nd-tek-sonuc")
    assert "1 event types were measured against 2 series: 12 measurements corrected together" in text
    assert "is not independent evidence" in text
    assert page.locator("#nd-tek-sonuc .kucuk-baslik").all_text_contents() == ["Clear findings"]
    assert turkish_leftovers(app) == []
    page.click(".nd-kisim[data-kisim='makro']")
    page.select_option("#nd-kisim-olay", "")
    page.check("#nd-tek-haber")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Market indicators')")
    assert "Scanned news" in page.locator("#nd-tek-sonuc .kucuk-baslik").all_text_contents()
    assert "Not in the list" in page.inner_text("#nd-tek-sonuc table.nd-kisim-haber")
    for box in page.locator("#nd-tek-sonuc details").all():
        box.locator("summary").first.click()
    assert turkish_leftovers(app) == []
    page.click(".nd-kisim[data-kisim='hisse']")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('Pick a stock.')")
    page.select_option("#nd-kisim-hisse", "close:XU100.IS")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Picked in the Stock section')")
    assert page.locator("#nd-tek-sonuc details", has_text="Every event type that affects this stock").count() == 1
    assert turkish_leftovers(app) == []
    assert app.problems == []


# --- G-160d: İngilizce sayı ve tarih biçimi --------------------------------------------------------------------------------


def test_english_number_format_in_legend_and_results(app):
    open_in(app, "en")
    close = app.page.eval_on_selector_all("#mum-bilgisi span", "es => es.map(e => e.innerText)")
    values = [text for text in close if re.fullmatch(r"[\d,]+\.\d{2}", text)]
    assert len(values) == 4  # O H L C: 1,234.50 biçimi
    change = app.page.inner_text("#mum-bilgisi .degisim")
    assert re.fullmatch(r"\s*[+-][\d,]+\.\d{2} \([+-][\d,]+\.\d{2}%\)", change)
    assert re.search(r"Volume [\d.]+ [KMB]$", app.page.inner_text("#mum-bilgisi .ikinci"))
    run_strategy_test(app)
    cards = app.page.inner_text("#strateji-ozet")
    assert re.search(r"[+-]?\d+\.\d%", cards) and not re.search(r"%\d", cards)
    assert app.problems == []


def test_turkish_number_format_is_unchanged(app):
    app.open()
    change = app.page.inner_text("#mum-bilgisi .degisim")
    assert re.fullmatch(r"\s*[+-][\d.]+,\d{2} \([+-]%[\d.]+,\d{2}\)", change)
    assert re.search(r"Hacim [\d,]+ (Mr|Mn|B)$", app.page.inner_text("#mum-bilgisi .ikinci"))
    assert app.problems == []


def test_english_numbers_inside_server_text_are_converted(app):
    open_in(app, "en")
    app.page.evaluate("() => { document.getElementById('durum').textContent = 'Fark testi p = 0,337. İki oran testi, kümelenme düzeltmeli (doğrudan yol olasılığı, önce / sonra; önceki dönem zincir süresi kadar erken biter). Tarih veriye bakılarak seçildiyse p-değeri iyimserdir.'; }")
    app.page.wait_for_function("() => document.getElementById('durum').textContent.startsWith('Difference test p = 0.337.')")
    app.page.evaluate("() => { document.getElementById('durum').textContent = 'Mumların %12,5\\'i düz (açılış = yüksek = düşük = kapanış): veri seyrek ya da bayat olabilir.'; }")
    app.page.wait_for_function("() => document.getElementById('durum').textContent.startsWith('12.5% of bars are flat')")
    assert app.problems == []


def test_page_tells_the_server_its_language_for_gemini(app):
    """G-215: English seçiliyse her sunucu isteği `X-Vela-Dil: en` taşır (Gemini İngilizce cevaplar); Türkçede yok."""
    seen = []
    app.page.on("request", lambda r: seen.append((r.url, r.headers.get("x-vela-dil"))) if "/api/" in r.url else None)
    for language, expected in (("en", {"en"}), ("tr", {None})):
        app.page.goto(app.base_url)
        app.page.wait_for_load_state("networkidle")  # önceki dildeki sayfanın istekleri bitsin
        app.page.evaluate("([key, value]) => localStorage.setItem(key, value)", [LANGUAGE_KEY, language])
        seen.clear()
        app.page.goto(app.base_url)
        wait_for_chart(app, {"en": "Volume", "de": "Volumen"}.get(language, "Hacim"))
        assert any("/api/candles" in url for url, _ in seen)
        assert {header for _, header in seen} == expected, seen
    assert app.problems == []


# --- G-450: Deutsch ---------------------------------------------------------------------------------------------------

GERMAN_ONLY_FOREIGN = "çğışÇĞİŞ"  # ö ve ü Almancada da var


def test_choosing_german_translates_the_page_and_formats_numbers(app):
    app.open()
    open_language_section(app)
    with app.page.expect_navigation():
        app.page.select_option("#ayarlar-dil", "de")
    wait_for_chart(app, "Volumen")
    assert app.page.evaluate("() => document.documentElement.lang") == "de"
    assert app.page.inner_text("#sekme-grafik") == "Chart"
    assert app.page.get_attribute("#sembol-ara", "placeholder") == "Symbol suchen"
    app.page.click("#ayarlar")
    assert app.page.inner_text("#ayarlar-baslik") == "Einstellungen"
    assert app.page.eval_on_selector("#ayarlar-dil", "s => s.selectedOptions[0].text") == "Deutsch"
    # Gemini'ye giden istekler dili bildirir
    with app.page.expect_request(lambda r: r.url.endswith("/api/symbols")) as request:
        app.page.evaluate("() => fetch('/api/symbols')")
    assert request.value.headers.get("x-vela-dil") == "de"
    assert app.problems == []


def test_german_main_screen_shows_no_turkish_text(app):
    open_in(app, "de")
    leftovers = app.page.evaluate(LEFTOVER_SCRIPT, GERMAN_ONLY_FOREIGN)
    names = company_names(app)
    for name in sorted(names, key=len, reverse=True):
        leftovers = [text.replace(name, "") for text in leftovers]
    leftovers = [text for text in leftovers if any(c in GERMAN_ONLY_FOREIGN for c in text)]
    assert leftovers == []
    # Mum bilgisinde Almanca kısaltmalar ve ondalık virgül
    legend = app.page.inner_text("#mum-bilgisi")
    assert "Volumen" in legend and "," in legend
    labels = app.page.eval_on_selector_all("#mum-bilgisi .etiket", "es => es.map(e => e.innerText)")
    assert labels == ["E", "H", "T", "S"]  # Eröffnung, Hoch, Tief, Schluss
    assert app.problems == []


# --- G-530 (denetim 12.12): Başlıklar sayfasının kaynak listesi -------------------------------------------------------


def test_english_headlines_source_names_are_translated(app):
    """Denetim (12.12): İngilizcede Başlıklar → Kaynak listesi ve tablodaki kaynak sütunu Türkçe kalıyordu
    ("TCMB PPK kararları", "KAP şirket bildirimleri …"). Kaynak adları sunucudan gelir; sözlükte karşılıkları olmalı."""
    from test_basliklar import write_archive
    from vela.data import news

    write_archive()
    open_in(app, "en")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    app.page.wait_for_function(f"() => document.querySelector('#basliklar-kaynak').options.length === {len(news.SOURCES) + 1}")
    app.page.wait_for_function("() => document.querySelectorAll('#basliklar-tablosu tbody tr[data-kaynak]').length === 4")
    names = app.page.eval_on_selector_all("#basliklar-kaynak option, #basliklar-tur option", "es => es.map(e => e.textContent)")
    assert [name for name in names if any(c in TURKISH_LETTERS for c in name)] == []
    assert "Fed press releases" in names
    cells = app.page.eval_on_selector_all("#basliklar-tablosu tbody td.soluk-not", "es => es.map(e => e.textContent)")
    assert [cell for cell in cells if any(c in TURKISH_LETTERS for c in cell)] == []
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_english_and_german_order_alarm_events_show_no_turkish_text(app):
    """G-1452: emirli stratejinin alarm olayı (seviyeler, dolan emir) sunucudan Türkçe gelir, sayfada çevrilir."""
    saved = saved_strategies.save_strategy(
        '@strateji(ad="Order demo")\ndef d(f, g, p):\n    ust = f.close > g.sma(5)\n'
        '    return ust, ~ust, emir(stop=2, kar_al=3, takip=2.5, limit=1, limit_gun=3)\n')["file"]
    open_in(app, "en")
    status = app.page.evaluate("""async (strategy) => (await fetch('/api/alarms', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({symbol: 'AAPL', kind: 'strateji', strategy, created: '2026-06-01'})})).status""", saved)
    assert status == 200
    app.page.click("#sekme-alarm")
    app.page.click("#alarm-kontrol")
    app.page.wait_for_function("() => document.getElementById('alarm-olaylari').innerText.includes('limit buy filled')")
    text = app.page.inner_text("#alarm-olaylari")
    limit_only = "AAPL: Order demo stratejisi · limitli alım emri 99,00 · 5 işlem günü bekler"  # süreyle biten metin
    app.page.evaluate("(text) => { document.getElementById('durum').textContent = text; }", limit_only)
    app.page.wait_for_function("() => document.getElementById('durum').textContent === "
                               "'AAPL: Order demo strategy · limit buy order 99.00 · valid for 5 trading days'", timeout=5_000)
    assert "AAPL: Order demo strategy" in text and "if filled, trailing stop 2.5%" in text and "valid for 3 trading days" in text
    assert turkish_leftovers(app) == []
    open_in(app, "de")
    app.page.click("#sekme-alarm")
    app.page.wait_for_function("() => document.getElementById('alarm-olaylari').innerText.includes('Limit-Kauf ausgeführt')")
    assert not re.search("[çğışÇĞİŞ]|limitli|kapanışta|dolarsa", app.page.inner_text("#alarm-olaylari"))
    assert app.problems == []
