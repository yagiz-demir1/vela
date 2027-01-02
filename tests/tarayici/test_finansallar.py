"""G-090, G-091, G-092: Finansallar sekmesinin tarayıcı testleri (sahte veriyle)."""

import math
from datetime import date, timedelta


def own_currency(app):
    """Tutarlar şirketin kendi parasıyla açılsın (varsayılan dolar, G-1886)."""
    app.page.add_init_script("localStorage.setItem('vela.finansal.para', 'kendi')")


def no_history(app):
    """Oran geçmişi yokken büyük rakamlar tablodaki orandır."""
    app.page.route("**/api/financials/history?*", lambda route: route.fulfill(
        status=200, json={"available": False, "message": "Bu şirket için oran geçmişi yok: kaynakta dönem ya da fiyat bulunamadı."}))


def tip(app, selector):
    """ "?" ipucunun yazısı (fareyle açılmadan da okunur). """
    return app.page.locator(f"{selector} .soru-metin").text_content()


def figures(app):
    """Büyük rakamlar ve şerit: etiket → değer, ekrandaki sırayla."""
    return app.page.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#finansal-ozet .rakam, #finansal-serit .oranlar > div')]
        .map((el) => [el.querySelector('.etiket').textContent, el.querySelector('.deger').textContent]))""")

def test_financials_tab_switching_and_address(app):
    app.open()
    # Sekmeye tıkla
    app.page.click("#sekme-finansallar")
    assert app.page.evaluate("location.hash") == "#THYAO.IS/finansallar"
    # Görünürlük kontrolü
    assert app.page.locator("#finansallar").is_visible()
    assert not app.page.locator(".grafik-alani").is_visible()
    # Sekme stili
    classes = app.page.locator("#sekme-finansallar").get_attribute("class") or ""
    assert "secili" in classes
    assert app.page.locator("#sekme-finansallar").get_attribute("aria-current") == "page"
    # Grafiğe dönüş
    app.page.click("#sekme-grafik")
    assert app.page.evaluate("location.hash") == "#THYAO.IS/1d"
    assert app.page.locator(".grafik-alani").is_visible()
    assert not app.page.locator("#finansallar").is_visible()
    assert app.problems == []


def test_direct_financials_link_and_header(app):
    # Doğrudan finansallar linki
    app.open("#THYAO.IS/finansallar")
    # Grafik verisi de yüklenmeli (sayfa hazır olana kadar bekle)
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-para button")
    assert app.page.locator("#finansallar").is_visible()
    # Başlık
    header = app.page.locator("#finansal-baslik").inner_text()
    assert "Türk Hava Yolları" in header
    assert "THYAO.IS" in header
    assert app.page.locator("#finansal-para button").all_inner_texts() == ["USD", "TRY"]
    assert app.problems == []


def test_financials_unavailable_message(app):
    # Emtiada finansal tablo yok (G-1620: endekste bu sekme "Bileşenler"dir, `test_endeks_sayfasi_ekrani.py`)
    app.open("#GC%3DF/finansallar")
    app.wait_until_ready()
    # Mesajın gelmesini bekle (Yükleniyor... metninden kurtulana kadar)
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText; return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    mesaj = app.page.locator("#finansal-mesaj").inner_text()
    assert "finansal tablo yok" in mesaj
    assert app.problems == []


def test_financials_error_message(app):
    # SNDK veri hatası veriyor
    app.open("#SNDK/finansallar")
    app.wait_until_ready()
    # Mesajın gelmesini bekle
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText; return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    mesaj = app.page.locator("#finansal-mesaj").inner_text()
    assert "alınamadı" in mesaj
    assert "SNDK" in mesaj
    # 502 hatası beklendiği için app.problems kontrol edilmez (sunucu.py hatası)


def test_symbol_switch_updates_financials(app):
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    # Liste yüklendi mi?
    app.page.wait_for_selector("#sembol-listesi li")
    # Listedeki başka bir sembole tıkla (BIMAS.IS)
    bimas = app.page.locator("#sembol-listesi button[title*='BIMAS.IS']")
    bimas.click()
    # Başlık değişmeli
    app.page.wait_for_function("(b) => document.getElementById('finansal-baslik').innerText.includes('BIMAS')")
    assert app.page.evaluate("location.hash") == "#BIMAS.IS/finansallar"
    assert "Birleşik Mağazalar" in app.page.locator("#finansal-baslik").inner_text()
    assert app.problems == []


def test_financial_summary_figures_and_period_buttons(app):
    own_currency(app)
    no_history(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_function("document.querySelector('[data-oran=\"dividend_yield\"] .deger')?.textContent.startsWith('%')")
    assert app.page.locator("#finansal-serit .bas").all_inner_texts() == ["Kârlılık", "Büyüme", "Verim", "Borçluluk"]
    # FAVÖK sahte veride yok: FAVÖK'e dayanan oranlar "–". PEG yalnız oran geçmişinden gelir.
    assert figures(app) == {
        "Piyasa değeri": "404 mr ₺", "F/K": "4,1", "PEG": "–", "PD/DD": "0,82", "FD/FAVÖK": "–",
        "Brüt marj": "%26,1",  # 180 / 690
        "FAVÖK marjı": "–",
        "Faaliyet marjı": "%15,9",  # 110 / 690
        "Net marj": "%32,9", "Özsermaye": "%46,3",
        "Hasılat": "+%45,6",  # 690 / 474 − 1
        "Net kâr": "+%41,9",  # 227 / 160 − 1
        "Serbest nakit": "%19,8",  # 80 / 404
        "Temettü": "%4,0",  # G-1244: kaynakta yok; olaylardan son 12 ayın temettüsü 2,00 / son kapanış 50
        "Borç/özsermaye": "0,67", "Net borç/FAVÖK": "–",
    }
    assert "2024 yılı" in tip(app, "#finansal-dayanak")

    annual_btn = app.page.locator("button[data-donem='annual']")
    quarterly_btn = app.page.locator("button[data-donem='quarterly']")

    assert annual_btn.get_attribute("aria-pressed") == "true"
    assert quarterly_btn.get_attribute("aria-pressed") == "false"

    quarterly_btn.click()
    app.page.wait_for_function("() => document.querySelector(\"button[data-donem='quarterly']\").getAttribute('aria-pressed') === 'true'")
    assert annual_btn.get_attribute("aria-pressed") == "false"
    app.page.wait_for_function("() => document.querySelector('[data-oran=\"net_margin\"] .deger')?.textContent === '–'")
    # Sahte veride 2 çeyrek var: son 4 çeyrek toplanamaz, neden yazılır; piyasa oranları yine görünür.
    assert "art arda 4 çeyrek" in tip(app, "#finansal-dayanak")
    assert figures(app)["F/K"] == "4,1"

    assert app.problems == []


def test_amounts_are_in_dollars_at_the_report_day(app):
    """G-1886: varsayılan dolar; her dönem açıklandığı günün kuruyla. TRY seçilince tablo kendi parasına döner, seçim saklanır."""
    answers = []
    app.page.on("response", lambda r: answers.append(r) if "/api/financials?" in r.url else None)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    usd = answers[0].json()["usd"]
    assert app.page.get_attribute('#finansal-para [data-para="usd"]', "aria-pressed") == "true"
    assert app.page.inner_text("#finansal-birim") == "milyon $"
    # Başlığın altında açıklanma günü; bilinmiyorsa ≈ ile, üstüne gelince kur.
    days = app.page.locator("#finansal-tablo th small")
    assert days.count() == 3 and all(text.startswith("≈ ") for text in days.all_inner_texts())
    assert days.first.get_attribute("title").startswith("1 $ = ") and days.first.get_attribute("title").endswith(" TRY")
    revenue = app.page.locator("#finansal-tablo tr[data-kalem='revenue'] td").nth(3).inner_text().split()
    assert revenue[0] == f"{690e9 * usd['rates'][2] / 1e6:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    growth = 690 * usd["rates"][2] / (474 * usd["rates"][1]) - 1
    assert revenue[1] == f"{growth:+.1%}".replace(".", ",").replace("+", "+%", 1).rstrip("%")
    assert "açıklandığı günün dolar kuruyla" in tip(app, "#finansal-dayanak")
    assert app.page.inner_text("[data-oran=market_cap] .deger").endswith("$")

    app.page.click('#finansal-para [data-para="kendi"]')
    assert app.page.inner_text("#finansal-birim") == "milyar ₺"
    assert app.page.locator("#finansal-tablo th small").count() == 0
    assert app.page.inner_text("[data-oran=market_cap] .deger") == "404 mr ₺"
    app.page.reload()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert app.page.inner_text("#finansal-birim") == "milyar ₺"
    assert app.problems == []


def test_tables_stay_in_own_currency_when_the_rate_is_unreadable(app):
    import json

    def answer(route):
        response = route.fetch()
        route.fulfill(response=response, body=json.dumps({**response.json(), "usd": None, "usd_failed": True}))
    app.page.route(lambda url: "/api/financials?" in url, answer)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert app.page.locator("#finansal-para button").all_inner_texts() == ["TRY"]
    assert app.page.inner_text("#finansal-birim") == "milyar ₺"
    assert "Dolar kuru okunamadı" in app.page.inner_text("#finansal-durum")
    assert app.problems == []


def test_financial_tables_and_switching(app):
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo")

    # Başlangıçta gelir tablosu seçili
    gelir_btn = app.page.locator("button[data-tablo='gelir']")
    bilanco_btn = app.page.locator("button[data-tablo='bilanco']")
    nakit_btn = app.page.locator("button[data-tablo='nakit']")

    assert gelir_btn.get_attribute("aria-pressed") == "true"
    assert app.page.locator("#finansal-birim").inner_text() == "milyar ₺"

    # Başlıklar: Kalem + 2022-2024
    headers = app.page.locator("#finansal-tablo th")
    assert headers.count() == 4
    assert headers.nth(0).inner_text() == "Kalem"
    assert headers.nth(3).inner_text() == "2024"

    # Veri kontrolü: Hasılat
    hasilat = app.page.locator("#finansal-tablo tr[data-kalem='revenue']")
    assert "Hasılat" in hasilat.inner_text()
    assert "690" in hasilat.inner_text() # 690e9 -> 690

    # FAVÖK (sahte veride yok)
    # G-203: hasılat ve net kârın altında yıllık değişim (ilk yılın öncesi yok); öteki kalemlerde yok.
    assert hasilat.locator(".degisim").all_inner_texts() == ["–", "+%82,3", "+%45,6"]
    assert app.page.locator("#finansal-tablo tr[data-kalem='net_income'] .degisim").last.inner_text() == "+%41,9"
    assert app.page.locator("#finansal-tablo tr[data-kalem='gross_profit'] .degisim").count() == 0

    ebitda = app.page.locator("#finansal-tablo tr[data-kalem='ebitda']")
    assert "–" in ebitda.inner_text()

    # Bilanço geçişi
    bilanco_btn.click()
    app.page.wait_for_function("() => document.querySelector(\"button[data-tablo='bilanco']\").getAttribute('aria-pressed') === 'true'")
    assets = app.page.locator("#finansal-tablo tr[data-kalem='total_assets']")
    assert "1.250" in assets.inner_text() # 1250e9 -> 1.250

    # Nakit akışı geçişi
    nakit_btn.click()
    app.page.wait_for_function("() => document.querySelector(\"button[data-tablo='nakit']\").getAttribute('aria-pressed') === 'true'")
    capex = app.page.locator("#finansal-tablo tr[data-kalem='capex']")
    assert "-70" in capex.inner_text() # -70e9 -> -70

    # Çeyreklik geçişi ve tablo koruması
    app.page.click("button[data-donem='quarterly']")
    app.page.wait_for_function("() => document.getElementById('finansal-tablo').querySelectorAll('th').length === 3")
    assert nakit_btn.get_attribute("aria-pressed") == "true"
    assert "2025 Ç3" in app.page.locator("#finansal-tablo th").nth(2).inner_text()

    assert app.problems == []


def test_no_summary_cards_or_period_buttons_without_statements(app):
    # G-1620: endekste sekme artık "Bileşenler"; tablosu olmayan varlık olarak emtia denenir.
    # Ayrı sayfa: aynı sayfada sadece adresin # kısmını değiştirmek sayfayı yeniden yüklemez.
    app.open("#GC%3DF/finansallar")
    app.wait_until_ready()
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText; return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    assert not app.page.locator("#finansal-ozet").is_visible()
    assert not app.page.locator("button[data-donem='annual']").is_visible()
    assert not app.page.locator("#finansal-tablo-bolumu").is_visible()
    assert app.problems == []


# --- G-102: grafikler ve bilgi kutuları -----------------------------------------------------------

def wait_charts(app):
    app._wait("() => document.querySelectorAll('#egilim-grafik path.egilim').length > 0", None, 20_000,
              "Oran grafiği çizilmedi")


def open_panel(app, key):
    app.page.click(f'#finansal-ozet [data-grafik="{key}"]')
    app.page.wait_for_selector(f'#egilim-grafik[data-panel="{key}"]')


def fake_history(app):
    """Sahte kaynakta pay sayısı yok (F/K hesaplanmaz): 6 yıllık dolu oran geçmişi, FAVÖK'süz."""
    days = [str(date(2020, 11, 27) + timedelta(days=i)) for i in range(0, 2192)]
    wave = [round(20 + 5 * math.sin(i / 60), 3) for i in range(len(days))]
    empty = [None] * len(days)
    series = {"fk": wave, "peg": [round(v / 20, 3) for v in wave], "pddd": [round(v / 5, 3) for v in wave],
              "fd_favok": empty, "favok_marj": empty, "brut_marj": [26.1] * len(days), "net_marj": wave,
              "revenue": [690e9] * len(days), "net_income": [227e9] * len(days), "free_cash_flow": [80e9] * len(days)}
    # Her çeyrek bir bilanço; ilk günü tahmini. Dolar karşılığı 1/40.
    points = [{"day": day, "period": f"{2021 + i // 4} Ç{i % 4 + 1}", "guessed": i == 0, "estimated": False, "usd": 0.025,
               "values": {"revenue": (600 + 10 * i) * 1e9, "net_income": 227e9, "free_cash_flow": -80e9,
                          "brut_marj": 26.1, "favok_marj": None, "net_marj": 9.6}} for i, day in enumerate(days[100::95])]
    app.page.route("**/api/financials/history?*", lambda route: route.fulfill(json={
        "available": True, "symbol": "THYAO.IS", "source": "Sahte", "currency": "TRY", "note": None, "dates": days,
        "series": series, "points": points}))
    return points


def test_ratio_history_from_the_real_endpoint(app):
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    open_panel(app, "tutar")
    assert app.page.locator("#egilim-grafik path.bag").count() == 3
    assert app.page.locator("#egilim-grafik circle.nokta").count() > 0
    assert app.problems == []


def test_ratio_history_charts(app):
    """G-923, G-1888: üstteki rakam o oranın geçmişini açar; aynı anda tek büyük grafik."""
    points = fake_history(app)
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    keys = app.page.locator("#finansal-ozet [data-grafik]").evaluate_all("items => items.map((el) => el.dataset.grafik)")
    assert keys == ["fk", "peg", "pddd", "fd_favok", "marj", "tutar"]
    assert app.page.get_attribute('#finansal-ozet [data-grafik="fk"]', "aria-pressed") == "true"
    legend = app.page.locator("#egilim-ozet")
    assert "ortancası" in legend.inner_text() and "daha düşük olduğu günler: %" in legend.inner_text().replace("\n", " ")
    assert app.page.locator("#egilim-grafik line.ortanca").count() == 1
    # Rakamın kendisi grafikteki son değer, altında ortanca ve küçük çizgi.
    figure = app.page.locator('#finansal-ozet [data-grafik="fk"]')
    assert figure.locator("small").inner_text() == "ortanca 20,25" and figure.locator("svg path").count() == 1

    # G-1887: büyüme ve kârlılık bilanço başına bir nokta.
    open_panel(app, "tutar")
    shown = [p for p in points if p["day"] >= "2021-11-27"]
    assert app.page.locator('#egilim-grafik circle.nokta[data-seri="revenue"]').count() == len(shown)
    assert app.page.locator("#egilim-grafik path.egilim").count() == 0
    text = legend.inner_text().replace("\n", " ")
    assert "milyar ₺" in text and f"Hasılat {600 + 10 * (len(points) - 1)}" in text and points[-1]["period"] in text
    app.page.click('#finansal-para [data-para="usd"]')  # noktanın kendi gününün kuruyla
    assert f"Hasılat {(600 + 10 * (len(points) - 1)) / 40:.1f}".replace(".", ",").removesuffix(",0") in legend.inner_text().replace("\n", " ")
    assert "milyar $" in legend.inner_text()
    app.page.click('#egilim-aralik [data-aralik="tum"]')
    assert "≈ işaretli gün tahmindir" in tip(app, "#egilim-soru")
    open_panel(app, "marj")
    assert "%9,6" in legend.inner_text()
    # FAVÖK sahte veride yok: çizgisi boş, değeri "–".
    open_panel(app, "fd_favok")
    assert "Bu aralıkta değer yok." in app.page.inner_text("#egilim-grafik")
    assert "NaN" not in app.page.inner_html("#finansallar")
    # Açık rakama yeniden basınca grafik kapanır.
    app.page.click('#finansal-ozet [data-grafik="fd_favok"]')
    app.page.wait_for_selector("#egilim-grafik", state="hidden")
    open_panel(app, "pddd")
    # Dönem değişince oran geçmişi yeniden istenmez, yerinde kalır.
    requests = []
    app.page.on("request", lambda r: requests.append(r.url) if "/financials/history" in r.url else None)
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app.page.wait_for_function("() => document.getElementById('finansal-tablo').querySelectorAll('th').length === 3")
    assert app.page.is_visible("#egilim-grafik") and requests == []
    assert app.problems == []


def test_ratio_history_ranges_are_saved(app):
    fake_history(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    buttons = app.page.locator("#egilim-aralik button")
    assert buttons.all_inner_texts() == ["1 ay", "3 ay", "6 ay", "1 yıl", "2 yıl", "5 yıl", "10 yıl", "Tümü"]
    assert app.page.get_attribute('#egilim-aralik [data-aralik="5y"]', "aria-pressed") == "true"
    path = "#egilim-grafik path.egilim"
    before = app.page.get_attribute(path, "d")
    app.page.click('#egilim-aralik [data-aralik="3a"]')
    assert app.page.get_attribute('#egilim-aralik [data-aralik="3a"]', "aria-pressed") == "true"
    assert len(app.page.get_attribute(path, "d")) < len(before)
    app.page.reload()
    wait_charts(app)
    assert app.page.get_attribute('#egilim-aralik [data-aralik="3a"]', "aria-pressed") == "true"
    assert app.problems == []


def test_ratio_history_zoom_by_drag_and_wheel(app):
    fake_history(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    svg = app.page.locator("#egilim-grafik svg")
    path = "#egilim-grafik path.egilim"
    before = app.page.get_attribute(path, "d")
    svg.scroll_into_view_if_needed()

    def point(share):
        box = svg.bounding_box()
        return box["x"] + box["width"] * share, box["y"] + box["height"] / 2
    latest = app.page.inner_text("#egilim-ozet")
    app.page.mouse.move(*point(0.4))
    hovered = app.page.inner_text("#egilim-ozet")
    assert "F/K" in hovered and hovered != latest  # fareyle değer okuma
    app.page.mouse.down()
    app.page.mouse.move(*point(0.8), steps=5)
    app.page.mouse.up()
    assert app.page.is_visible("#egilim-sifirla")
    dragged = app.page.inner_text("#egilim-yakin")
    assert "–" in dragged and app.page.get_attribute(path, "d") != before
    assert app.page.locator('#egilim-aralik [aria-pressed="true"]').count() == 0
    app.page.mouse.move(*point(0.5))
    app.page.keyboard.down("Control")
    app.page.mouse.wheel(0, -100)
    app.page.keyboard.up("Control")
    app.page.wait_for_function("(text) => document.getElementById('egilim-yakin').innerText !== text", arg=dragged)
    open_panel(app, "pddd")
    assert app.page.is_visible("#egilim-sifirla")  # öteki oran da aynı aralıkta açılır
    open_panel(app, "fk")
    app.page.click("#egilim-sifirla")
    assert not app.page.is_visible("#egilim-sifirla")
    assert app.page.get_attribute(path, "d") == before
    assert app.problems == []


def test_changing_the_period_while_loading_asks_once(app):
    fake_history(app)
    asked, waiting = [], []
    app.page.route("**/api/financials/history?*", lambda route: (asked.append(1), waiting.append(route)))
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app.page.wait_for_function("() => document.getElementById('finansal-tablo').querySelectorAll('th').length === 3")
    assert len(asked) == 1
    waiting[0].fallback()  # bekleyen cevap gelsin
    wait_charts(app)
    assert app.problems == []


def test_another_company_never_shows_the_previous_ratios(app):
    fake_history(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    shown = figures(app)["F/K"]
    no_history(app)  # yeni şirketin geçmişi yok
    app.page.evaluate("location.hash = '#BIMAS.IS/finansallar'")
    app.page.wait_for_function("() => document.getElementById('egilim-mesaj').innerText.startsWith('Bu şirket')")
    assert figures(app)["F/K"] == "4,1" != shown
    assert app.page.locator("#finansal-rakamlar .kucuk-gecmis svg").count() == 0
    assert app.problems == []


def test_ratio_history_error_does_not_hide_the_tables(app):
    no_history(app)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_function("() => document.getElementById('egilim-mesaj').innerText.startsWith('Bu şirket')")
    assert app.page.is_visible("#finansal-tablo") and not app.page.is_visible("#egilim-grafik")
    assert app.problems == []


def test_clicking_an_item_draws_its_history(app):
    """G-923, G-1888: kaleme basınca bütün dönemleri satırın hemen altında çubuk grafik olur."""
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert app.page.locator("#kalem-grafigi").count() == 0
    revenue = "#finansal-tablo tr[data-kalem='revenue']"
    app.page.click(f"{revenue} button")
    assert app.page.get_attribute(f"{revenue} button", "aria-expanded") == "true"
    assert app.page.locator(f"{revenue} + tr.kalem-karti #kalem-grafigi").count() == 1
    assert app.page.inner_text("#kalem-birim") == app.page.inner_text("#finansal-birim")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["260", "474", "690"]
    app.page.click("#finansal-secimi [data-tablo=nakit]")
    assert app.page.locator("#kalem-grafigi").count() == 0  # bu tabloda o kalem yok
    app.page.click("#finansal-tablo tr[data-kalem='free_cash_flow'] button")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["40", "65", "80"]
    # Sağdaki ölçek: zeminde 0, tepede en büyük değeri kapsayan sayı.
    assert app.page.locator("#kalem-grafigi text.olcek").all_text_contents() == ["0", "20", "40", "60", "80"]
    assert app.page.text_content("#kalem-notu") == ""  # eksik yıl yok
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app._wait("() => document.querySelectorAll('#kalem-grafigi rect.cubuk').length === 2", None, 20_000,
              "Çeyreklik grafik çizilmedi")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["21", "30"]
    app.page.click("#finansal-tablo tr[data-kalem='free_cash_flow'] button")
    app.page.wait_for_function("() => !document.getElementById('kalem-grafigi')")
    assert app.problems == []


def test_long_history_table_scrolls_and_opens_at_the_newest_period(app):
    """G-923: "Tüm geçmiş" + çeyreklikte 62 sütun ekrana sıkışıyordu."""
    columns = [f"{2011 + i // 4} Ç{i % 4 + 1}" for i in range(1, 63)]

    def long_history(route):
        body = route.fetch().json()
        body["columns"] = columns
        for table in ("income", "balance", "cashflow"):
            for row in body[table]:
                row["values"] = [(i + 1) * 1.2345e9 for i in range(62)]
        body["growth"], body["usd"] = {}, None
        route.fulfill(json=body)
    app.page.route("**/api/financials?*", long_history)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    clipped = app.page.evaluate("() => [...document.querySelectorAll('#finansal-tablo :is(th, td)')]"
                                ".filter((c) => c.scrollWidth > c.clientWidth + 1).length")
    assert clipped == 0
    frame = app.page.locator("#finansal-tablo-bolumu .finansal-kayan-tablo").bounding_box()
    newest = app.page.locator("#finansal-tablo th").last.bounding_box()
    item = app.page.locator("#finansal-tablo th").first.bounding_box()
    assert newest["x"] + newest["width"] <= frame["x"] + frame["width"] + 1  # en yeni dönem görünür
    assert abs(item["x"] - frame["x"]) <= 2  # kalem adı solda sabit
    app.page.click("#finansal-tablo tr[data-kalem='revenue'] button")
    chart = app.page.locator("#kalem-grafigi").bounding_box()
    assert chart["x"] >= frame["x"] and chart["x"] + chart["width"] <= frame["x"] + frame["width"] + 1  # tabloyla kaymaz
    widths = app.page.locator("#kalem-grafigi rect.cubuk").evaluate_all("bars => bars.map(b => +b.getAttribute('width'))")
    assert len(widths) == 62 and min(widths) > 0
    assert app.problems == []


def test_no_side_boxes_and_charts_hidden_without_statements(app):
    app.open("#GC%3DF/finansallar")
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText;"
                               " return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    assert not app.page.is_visible("#finansal-egilim")
    page = app.page.inner_text("body")
    assert "Varlık türüne göre" not in page and "Veri kaynağı" not in page  # G-1665, G-1795: yan kutular kaldırıldı
    assert app.problems == []


def test_financials_source_note(app):
    """08.12: tabloların kaynağı "?" ipucunda yazar (BIST: İş Yatırım, diğerleri: Yahoo)."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-dayanak .soru")
    assert "Kaynak: " in tip(app, "#finansal-dayanak")
    app.page.hover("#finansal-dayanak .soru")
    assert app.page.locator("#finansal-dayanak .soru-metin").is_visible()
    assert app.problems == []


def test_source_tip_stays_open_when_the_ratio_history_arrives(app):
    """G-2334: özet, oran geçmişi gelince yeniden çizilir; okunan "?" ipucu bu sırada kapanmaz."""
    waiting = []
    app.page.route("**/api/financials/history?*", lambda route: waiting.append(route))
    with app.page.expect_request("**/api/financials/history?*"):
        app.open("#THYAO.IS/finansallar")
    app.page.focus("#finansal-dayanak .soru")
    assert app.page.locator("#finansal-ozet .kucuk-gecmis svg").count() == 0
    waiting[0].continue_()
    app.page.wait_for_selector("#finansal-ozet .kucuk-gecmis svg", state="attached")  # özet yeniden çizildi
    assert app.page.evaluate("document.activeElement.closest('#finansal-dayanak') !== null")
    assert app.page.locator("#finansal-dayanak .soru-metin").is_visible()
    assert app.problems == []


# G-2329: grafikteki F/K (sahte fiyat × 1,38 mlr pay ÷ son 4 çeyreğin kârı); kaynağın hazır oranı 4,1 yazılmaz
PE = {"PGSUS.IS": "2,29", "ortanca": "1,21"}


def test_peer_comparison(app):
    """G-204: Karşılaştır düğmesi aynı pazar ve sektördeki şirketleri tabloya koyar; sembol eklenip çıkarılır."""
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert app.page.locator("#finansal-karsilastirma").is_visible()
    assert "Ulaştırma" in app.page.locator("#karsilastirma-sektor").inner_text()
    assert app.page.locator("#karsilastirma-tablo tbody tr").count() == 0  # düğmeye basılmadan indirilmez

    assert not app.page.is_visible("#karsilastirma-ekle")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    rows = app.page.locator("#karsilastirma-tablo tbody tr")
    symbols = rows.evaluate_all("rows => rows.map(r => r.dataset.sembol)")
    assert symbols == ["THYAO.IS", "PGSUS.IS", "TAVHL.IS", "GRSEL.IS", "ortanca"]  # değerler eşit: sunucunun sırası
    assert "secili" in (rows.nth(0).get_attribute("class") or "")
    headers = app.page.locator("#karsilastirma-tablo th").all_inner_texts()
    assert headers[:3] == ["Şirket", "Piyasa değeri↓", "F/K"]
    first = rows.nth(1).locator("td").all_inner_texts()
    assert first[1:3] == ["404 mr ₺", PE["PGSUS.IS"]]
    median = rows.nth(4).locator("td").all_inner_texts()
    assert median[0] == "Benzerlerin ortancası" and median[2] == PE["ortanca"]

    # Sembol ekleme: bilinmeyen, hisse olmayan ve geçerli.
    app.page.fill("#karsilastirma-ekle", "YOKBU")
    app.page.press("#karsilastirma-ekle", "Enter")
    assert "Bilinmeyen sembol" in app.page.locator("#karsilastirma-mesaj").inner_text()
    app.page.fill("#karsilastirma-ekle", "XU100.IS")
    app.page.press("#karsilastirma-ekle", "Enter")
    assert "Sadece hisseler" in app.page.locator("#karsilastirma-mesaj").inner_text()
    app.page.fill("#karsilastirma-ekle", "sndk")
    app.page.press("#karsilastirma-ekle", "Enter")
    app.page.wait_for_function("() => document.getElementById('karsilastirma-mesaj').textContent.includes('SNDK')")
    assert "Okunamayan" in app.page.locator("#karsilastirma-mesaj").inner_text()
    app.page.fill("#karsilastirma-ekle", "aapl")
    app.page.press("#karsilastirma-ekle", "Enter")
    app.page.wait_for_selector("#karsilastirma-tablo tr[data-sembol='AAPL']")
    # ABD şirketi eklenince para birimleri karışır: ortancada piyasa değeri yok.
    median = app.page.locator("#karsilastirma-tablo tr[data-sembol='ortanca'] td").all_inner_texts()
    assert median[1] == "–"
    app.page.click("#karsilastirma-tablo tr[data-sembol='AAPL'] button.kaldir")
    app.page.wait_for_function("() => !document.querySelector(\"#karsilastirma-tablo tr[data-sembol='AAPL']\")")

    # Şirket adına tıklamak o şirketin finansallarını açar.
    app.page.click("#karsilastirma-tablo tr[data-sembol='PGSUS.IS'] a")
    app.page.wait_for_function("() => location.hash === '#PGSUS.IS/finansallar'")
    app.page.wait_for_function("() => document.getElementById('finansal-baslik').innerText.includes('PGSUS.IS')")
    assert app.page.locator("#karsilastirma-tablo tbody tr").count() == 0  # yeni şirkette yeniden düğmeyle
    assert app.problems == []


def test_peers_are_sorted_and_compared_in_dollars(app):
    """G-1888: başlığa basınca o orana göre sıralanır, değeri olmayan sonda; dolar seçiliyken bütün piyasa değerleri dolar."""
    import json

    ratios = {"THYAO.IS": 5, "PGSUS.IS": None, "TAVHL.IS": 9, "GRSEL.IS": 7}

    def answer(route):
        response = route.fetch()
        data = response.json()
        for i, row in enumerate(data["rows"]):
            row["stats"]["pe"], row["usd_stats"] = ratios[row["symbol"]], {"market_cap": (i + 1) * 1e9, "revenue_growth": i / 10}
        route.fulfill(response=response, body=json.dumps(data))
    app.page.route(lambda url: "/api/financials/peers?" in url, answer)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")

    def order():
        return app.page.locator("#karsilastirma-tablo tbody tr").evaluate_all("rows => rows.map(r => r.dataset.sembol)")
    assert order() == ["GRSEL.IS", "TAVHL.IS", "PGSUS.IS", "THYAO.IS", "ortanca"]
    assert app.page.locator("#karsilastirma-tablo tr[data-sembol='ortanca'] td").nth(1).inner_text() == "3 mr $"
    assert app.page.locator("#karsilastirma-tablo tr[data-sembol='GRSEL.IS'] td").nth(7).inner_text() == "%30,0"  # dolar büyümesi
    app.page.click("#karsilastirma-tablo [data-sirala=pe]")
    assert order() == ["TAVHL.IS", "GRSEL.IS", "THYAO.IS", "PGSUS.IS", "ortanca"]
    app.page.click("#karsilastirma-tablo [data-sirala=pe]")
    assert order() == ["THYAO.IS", "GRSEL.IS", "TAVHL.IS", "PGSUS.IS", "ortanca"]
    app.page.click("#karsilastir")  # yeniden basınca kapanır
    app.page.wait_for_selector("#karsilastirma-tablo", state="hidden")
    assert app.problems == []


def test_no_peer_comparison_without_statements(app):
    app.open("#GC%3DF/finansallar")
    app.wait_until_ready()
    app.page.wait_for_function("() => document.getElementById('finansal-mesaj').textContent.length > 0 "
                               "&& !document.getElementById('finansal-mesaj').textContent.includes('Yükleniyor')")
    assert not app.page.locator("#finansal-karsilastirma").is_visible()
    assert app.problems == []


def test_full_history_toggle(app):
    """G-287: "Tüm geçmiş" düğmesi bütün dönemleri ister, tekrar basınca son 5 yıla döner."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    toggle = app.page.locator("#finansal-tum")
    assert toggle.get_attribute("aria-pressed") == "false"
    with app.page.expect_request(lambda r: "/api/financials?" in r.url and "tum=true" in r.url):
        toggle.click()
    app.page.wait_for_function("() => document.getElementById('finansal-tum').getAttribute('aria-pressed') === 'true'")
    with app.page.expect_request(lambda r: "/api/financials?" in r.url and "tum=" not in r.url):
        toggle.click()
    assert toggle.get_attribute("aria-pressed") == "false"
    assert app.problems == []


def test_detailed_rows_join_the_table_without_changing_the_default(app):
    """G-900, G-1888: "Ayrıntılı" öteki kalemleri aynı tablonun altına ekler; ana satırlar aynı kalır, boş kalem satır olmaz."""
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    before = app.page.inner_text("#finansal-tablo")
    button = app.page.locator("#finansal-ayrintili")
    assert button.get_attribute("aria-pressed") == "false"
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    assert app.page.inner_text("#finansal-tablo").startswith(before)

    def rows():
        return {row.locator("td").first.inner_text(): row.locator("td").all_inner_texts()[1:]
                for row in app.page.locator("#finansal-tablo tbody tr").all()}
    income = rows()
    assert income["Araştırma ve geliştirme giderleri"] == ["1", "2", "3,5"]  # ana satırlarla aynı birim (milyar ₺)
    assert income["Hisse başı kâr (sulandırılmış)"] == ["58,00", "116,00", "164,50"]
    assert income["Ortalama pay sayısı (sulandırılmış)"] == ["1.380 mn"] * 3
    assert "Kayıttan silmeler" not in income
    app.page.click("#finansal-secimi [data-tablo=bilanco]")
    assert "Toplam varlıklar" in rows() and "Araştırma ve geliştirme giderleri" not in rows()
    app.page.click("#finansal-kontroller [data-donem=quarterly]")
    app.page.wait_for_function("() => document.querySelector('#finansal-tablo thead')?.innerText.includes('2025 Ç3')")
    assert button.get_attribute("aria-pressed") == "true"  # dönem değişince açık kalır
    button.click()
    assert app.page.locator("#finansal-tablo tr.ince").count() == 0
    assert app.problems == []


def test_table_buttons_sit_right_above_the_table(app):
    """G-1630: tablo düğmeleri değişen kısmın hemen üstünde; dönem düğmeleri sayfanın üstünde kalır."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.wait_for_selector("#finansal-egilim svg")  # eğilim grafikleri sonradan gelir ve altındakileri aşağı iter

    def box(selector):
        return app.page.locator(selector).bounding_box()

    def gap():
        buttons, table = box("#finansal-secimi"), box("#finansal-tablo")
        return table["y"] - (buttons["y"] + buttons["height"])

    assert 0 <= gap() <= 24, gap()
    assert box("#finansal-egilim")["y"] < box("#finansal-secimi")["y"] < box("#finansal-karsilastirma")["y"]
    assert abs(box("#finansal-ayrintili")["y"] - box("#finansal-secimi")["y"]) < 8
    assert box("#finansal-kontroller [data-donem=annual]")["y"] < box("#finansal-ozet")["y"]
    # Kalem grafiği kendi satırının altında açılır.
    app.page.click("#finansal-tablo tr[data-kalem=revenue] .kalem-dugmesi")
    app.page.wait_for_function("() => document.getElementById('kalem-grafigi').getBoundingClientRect().height > 100")
    app.page.wait_for_timeout(400)  # açılma hareketi bitsin
    assert box("#finansal-tablo tr[data-kalem=revenue]")["y"] < box("#kalem-grafigi")["y"] < box("#finansal-tablo tr[data-kalem=gross_profit]")["y"]
    app.open("#GC%3DF/finansallar")
    app.page.wait_for_selector("#finansallar", state="visible")
    app.page.wait_for_selector("#finansal-secimi", state="hidden")
    assert app.problems == []


def test_detailed_item_names_are_translated(app):
    app.page.goto(app.base_url)
    app.page.evaluate("localStorage.setItem('vela.dil', 'de')")
    app.open("#THYAO.IS/finansallar")
    app.page.reload()  # aynı sayfada yalnız adres değişti: dil yenilemede okunur
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#finansal-ayrintili")
    app.page.wait_for_function("() => document.getElementById('finansal-tablo').innerText.includes('Forschungs- und Entwicklungskosten')")
    text = app.page.inner_text("#finansal-tablo")
    assert "giderleri" not in text and "1.380 Mio." in text


def test_old_record_is_replaced_without_a_click(app):
    """G-1369: süresi geçmiş kayıt gösterilir; yenisi inince sayfa kendiliğinden değişir, "eski kayıt" yazısı kalkar."""
    import json

    asked = []

    def answer(route):
        response = route.fetch()
        data = response.json()
        asked.append(route.request.url)
        data["stale"] = len(asked) == 1
        data["source"] = "Deneme"
        route.fulfill(response=response, body=json.dumps(data))
    app.page.route(lambda url: "/api/financials?" in url, answer)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_function("() => document.getElementById('finansal-durum').textContent.startsWith('Eski kayıt')")
    app.page.wait_for_function("() => document.getElementById('finansal-durum').textContent === ''")
    assert len(asked) == 2
    assert app.page.locator("#finansal-ozet").inner_text().strip()
    assert app.problems == []


def test_refresh_keeps_the_reading_place_and_fills_the_peers(app):
    """G-1369: arka plandaki yenileme tabloyu en yeniye kaydırmaz; eski kaydı gösterilen benzerler de kendiliğinden dolar."""
    import json

    fresh = {"main": False, "peers": False}
    calls = []

    def answer(route):
        response = route.fetch()
        data = response.json()
        if "/peers" in route.request.url:
            calls.append("peers")
            for row in data["rows"]:
                row["stale"] = not fresh["peers"]
                if row["stale"]:
                    row["stats"]["pe"] = None
        else:
            data["stale"], data["source"] = not fresh["main"], "Deneme"
        route.fulfill(response=response, body=json.dumps(data))
    app.page.route(lambda url: "/api/financials?" in url or "/api/financials/peers?" in url, answer)
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_function("() => document.getElementById('finansal-durum').textContent.startsWith('Eski kayıt')")
    app.page.add_style_tag(content=".finansal-kayan-tablo:has(> #finansal-tablo) { width: 400px; } #finansal-tablo { width: 900px; }")
    app.page.evaluate("() => { document.getElementById('finansal-tablo').parentElement.scrollLeft = 120; }")
    app.page.click("#karsilastir")
    app.page.wait_for_function("() => document.getElementById('karsilastirma-mesaj').textContent.includes('eski kaydı')")
    fresh["main"] = True
    app._wait("() => document.getElementById('finansal-durum').textContent === ''", None, 25_000, "Yenilenmedi")
    assert app.page.evaluate("document.getElementById('finansal-tablo').parentElement.scrollLeft") == 120
    fresh["peers"] = True
    app._wait("() => !document.getElementById('karsilastirma-mesaj').textContent", None, 25_000, "Benzerler yenilenmedi")
    assert app.page.locator("#karsilastirma-tablo tr[data-sembol='PGSUS.IS'] td").nth(2).inner_text() == PE["PGSUS.IS"]
    assert app.problems == []


def suggestions(app):
    return app.page.locator("#karsilastirma-oneriler button").evaluate_all("items => items.map(i => i.dataset.sembol)")


def test_peer_symbol_suggestions(app):
    """G-1635: kodun ya da adın bir parçası yazılınca şirketler seçenek olarak çıkar; tıklayınca karşılaştırmaya girer."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    box = app.page.locator("#karsilastirma-oneriler")
    assert not box.is_visible()

    app.page.fill("#karsilastirma-ekle", "appl")
    assert box.is_visible() and suggestions(app)[0] == "AAPL"  # "Apple" adının başı
    assert "Apple" in box.locator("button").first.inner_text()
    app.page.fill("#karsilastirma-ekle", "turk hava")  # seçili şirket önerilmez, Türkçe harf aranmaz
    assert "THYAO.IS" not in suggestions(app)
    app.page.fill("#karsilastirma-ekle", "xu100")  # endeks karşılaştırılmaz
    assert "XU100.IS" not in suggestions(app)
    app.page.fill("#karsilastirma-ekle", "microsfot")  # yazım hatası
    assert suggestions(app)[0] == "MSFT"

    app.page.fill("#karsilastirma-ekle", "appl")
    app.page.click("#karsilastirma-oneriler button[data-sembol='AAPL']")
    app.page.wait_for_selector("#karsilastirma-tablo tr[data-sembol='AAPL']")
    assert app.page.input_value("#karsilastirma-ekle") == "" and not box.is_visible()
    app.page.fill("#karsilastirma-ekle", "appl")  # eklenmiş şirket yeniden önerilmez
    assert "AAPL" not in suggestions(app)
    assert app.problems == []


def test_peer_suggestions_with_the_keyboard(app):
    """G-1635: yarım yazıp Enter'a basınca hata yerine seçenekler kalır; ok tuşu ve Enter ile seçilir, Esc kapatır."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    box = app.page.locator("#karsilastirma-oneriler")

    app.page.fill("#karsilastirma-ekle", "appl")
    app.page.press("#karsilastirma-ekle", "Enter")
    assert box.is_visible()
    assert app.page.locator("#karsilastirma-mesaj").inner_text() == ""
    app.page.press("#karsilastirma-ekle", "Escape")
    assert not box.is_visible()

    app.page.fill("#karsilastirma-ekle", "appl")
    app.page.press("#karsilastirma-ekle", "ArrowDown")
    app.page.press("#karsilastirma-ekle", "Enter")
    app.page.wait_for_selector("#karsilastirma-tablo tr[data-sembol='AAPL']")
    assert not box.is_visible()
    assert app.problems == []


def test_peer_suggestion_order_and_arrow_up(app):
    """G-1635: tam kod en başta gelir; liste açıkken ilk yukarı ok son seçeneği işaretler."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    app.page.fill("#karsilastirma-ekle", "app")  # APP, AAPL'den önce: tam kod
    assert suggestions(app)[0] == "APP"
    app.page.press("#karsilastirma-ekle", "ArrowUp")
    buttons = app.page.locator("#karsilastirma-oneriler button")
    assert buttons.last.get_attribute("aria-selected") == "true"
    assert app.page.get_attribute("#karsilastirma-ekle", "aria-activedescendant") == buttons.last.get_attribute("id")
    assert app.problems == []


def test_compare_button_sits_next_to_the_peer_heading(app):
    """G-2262 (Yağız 01.01.2027): "Karşılaştır" satırın en sağında değil, başlığın hemen sağındadır."""
    own_currency(app)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    before = app.page.locator("#karsilastir").bounding_box()
    question = app.page.locator("#karsilastirma-soru").bounding_box()
    assert 0 <= before["x"] - (question["x"] + question["width"]) < 30
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    after = app.page.locator("#karsilastir").bounding_box()
    assert abs(after["x"] - before["x"]) < 1  # sembol kutusu açılınca düğme yerinde kalır
    assert app.page.locator("#karsilastirma-ekle").bounding_box()["x"] > after["x"]
    for width in (390, 430, 480, 600, 620, 640, 680, 700, 710, 760, 800, 900, 1000):  # dar ve orta genişlikte taşmaz
        app.page.set_viewport_size({"width": width, "height": 700})
        app.page.fill("#karsilastirma-ekle", "")
        app.page.fill("#karsilastirma-ekle", "a")
        app.page.wait_for_selector("#karsilastirma-oneriler button")
        box = app.page.locator("#karsilastirma-oneriler").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width, (width, box)
        section = app.page.locator("#finansallar").bounding_box()
        assert box["x"] + box["width"] <= section["x"] + section["width"], (width, box, section)  # bölüm içinde
    assert app.problems == []


def test_pe_waits_for_the_chart_instead_of_showing_the_ratio_of_the_source(app):
    """G-2329: geçmiş inerken kaynağın farklı hesaplanmış oranı (4,1) yazılıp sonra değişmez; zararda da o yazılmaz."""
    waiting = []
    app.page.route("**/api/financials/history?*", lambda route: waiting.append(route))
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert figures(app)["F/K"] == "…"
    history = waiting[0].fetch().json()
    history["series"]["fk"][-1], history["series"]["net_income"][-1] = None, -5e9
    waiting[0].fulfill(json=history)
    wait_charts(app)
    assert figures(app)["F/K"] == "–"
    assert app.problems == []
