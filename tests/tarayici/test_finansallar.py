"""G-090, G-091, G-092: Finansallar sekmesinin tarayıcı testleri (sahte veriyle)."""

import math
from datetime import date, timedelta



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
    # Başlığın güncellenmesini bekle (3 parça olana kadar: Ad · Sembol · Kur)
    app.page.wait_for_function("() => document.getElementById('finansal-baslik').innerText.split(' · ').length === 3")
    assert app.page.locator("#finansallar").is_visible()
    # Başlık
    header = app.page.locator("#finansal-baslik").inner_text()
    assert "Türk Hava Yolları" in header
    assert "THYAO.IS" in header
    assert "TRY" in header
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


def test_financial_summary_cards_and_period_buttons(app):
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()

    app.page.wait_for_selector("#finansal-ozet .kart")
    kartlar = app.page.locator("#finansal-ozet .kart")
    app.page.wait_for_function("document.querySelector('[data-oran=\"dividend_yield\"] .deger').textContent !== '–'")
    # G-203: 4 grupta 15 kart. FAVÖK sahte veride yok: FAVÖK'e dayanan oranlar "–".
    beklenen_gruplar = ["Değerleme", "Kârlılık", "Büyüme", "Borçluluk"]
    assert app.page.locator("#finansal-ozet .oran-grubu h3").all_inner_texts() == beklenen_gruplar
    beklenen_kartlar = [
        ("Piyasa değeri", "404 mr ₺"),
        ("F/K", "4,1"),
        ("PD/DD", "0,82"),
        ("FD/FAVÖK", "–"),
        ("Serbest nakit verimi", "%19,8"),  # 80 / 404
        ("Temettü verimi", "%4,0"),  # G-1244: kaynakta yok; olaylardan son 12 ayın temettüsü 2,00 / son kapanış 50
        ("Brüt kâr marjı", "%26,1"),  # 180 / 690
        ("FAVÖK marjı", "–"),
        ("Esas faaliyet marjı", "%15,9"),  # 110 / 690
        ("Net kâr marjı", "%32,9"),
        ("Özsermaye kârlılığı", "%46,3"),
        ("Hasılat büyümesi", "%45,6"),  # 690 / 474 − 1
        ("Net kâr büyümesi", "%41,9"),  # 227 / 160 − 1
        ("Borç/özsermaye", "0,67"),
        ("Net borç/FAVÖK", "–"),
    ]
    assert kartlar.count() == len(beklenen_kartlar)

    for i, (beklenen_etiket, beklenen_deger) in enumerate(beklenen_kartlar):
        kart = kartlar.nth(i)
        assert kart.locator(".etiket").inner_text() == beklenen_etiket
        assert kart.locator(".deger").inner_text() == beklenen_deger
    assert "2024 yılı" in app.page.locator("#finansal-dayanak").inner_text()

    annual_btn = app.page.locator("button[data-donem='annual']")
    quarterly_btn = app.page.locator("button[data-donem='quarterly']")

    assert annual_btn.get_attribute("aria-pressed") == "true"
    assert quarterly_btn.get_attribute("aria-pressed") == "false"

    quarterly_btn.click()
    app.page.wait_for_function("() => document.querySelector(\"button[data-donem='quarterly']\").getAttribute('aria-pressed') === 'true'")
    assert annual_btn.get_attribute("aria-pressed") == "false"

    app.page.wait_for_function(
        "() => { const kartlar = Array.from(document.querySelectorAll('#finansal-ozet .kart')); "
        "const km = kartlar.find(k => k.querySelector('.etiket')?.textContent.includes('Net kâr')); "
        "return km?.querySelector('.deger')?.textContent === '–'; }"
    )
    # Sahte veride 2 çeyrek var: son 4 çeyrek toplanamaz, neden yazılır; piyasa oranları yine görünür.
    assert "art arda 4 çeyrek" in app.page.locator("#finansal-dayanak").inner_text()
    assert kartlar.nth(1).locator(".deger").inner_text() == "4,1"

    assert app.problems == []


def test_financial_tables_and_switching(app):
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
    # G-203: hasılat ve net kârın altında yıllık değişim satırı (ilk yılın öncesi yok).
    degisim = app.page.locator("#finansal-tablo tr[data-kalem='revenue_growth'] td")
    assert degisim.all_inner_texts() == ["Yıllık değişim", "–", "%82,3", "%45,6"]
    assert app.page.locator("#finansal-tablo tr[data-kalem='net_income_growth'] td").nth(3).inner_text() == "%41,9"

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
    assert not app.page.locator("#finansal-tablo-konteyner").is_visible()
    assert app.problems == []


# --- G-102: grafikler ve bilgi kutuları -----------------------------------------------------------

def wait_charts(app):
    app._wait("() => document.querySelectorAll('#egilim-grafikler path.egilim').length > 0", None, 20_000,
              "Oran grafikleri çizilmedi")


def fake_history(app):
    """Sahte kaynakta pay sayısı yok (F/K hesaplanmaz): 6 yıllık dolu oran geçmişi, FAVÖK'süz."""
    days = [str(date(2020, 11, 27) + timedelta(days=i)) for i in range(0, 2192)]
    wave = [round(20 + 5 * math.sin(i / 60), 3) for i in range(len(days))]
    empty = [None] * len(days)
    series = {"fk": wave, "peg": [round(v / 20, 3) for v in wave], "pddd": [round(v / 5, 3) for v in wave],
              "fd_favok": empty, "favok_marj": empty, "brut_marj": [26.1] * len(days), "net_marj": wave,
              "revenue": [690e9] * len(days), "net_income": [227e9] * len(days), "free_cash_flow": [80e9] * len(days)}
    app.page.route("**/api/financials/history?*", lambda route: route.fulfill(json={
        "available": True, "symbol": "THYAO.IS", "source": "Sahte", "currency": "TRY", "note": None, "dates": days,
        "series": series}))


def test_ratio_history_from_the_real_endpoint(app):
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    assert app.page.locator('#egilim-grafikler [data-panel="tutar"] path.egilim').count() == 3
    assert app.problems == []


def test_ratio_history_charts(app):
    """G-923: çubuk grafiklerin yerine oranların zaman içindeki değişimi (6 panel)."""
    fake_history(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    titles = app.page.locator("#egilim-grafikler figcaption strong").all_inner_texts()
    assert titles == ["F/K", "PEG (F/K ÷ kâr büyümesi)", "PD/DD", "FD/FAVÖK", "Hasılat, net kâr, serbest nakit", "Marjlar"]
    pe = app.page.locator('#egilim-grafikler [data-panel="fk"]')
    assert "ortancası" in pe.inner_text() and "daha düşük olduğu günler: %" in pe.inner_text()
    assert pe.locator("line.ortanca").count() == 1
    totals = app.page.locator('#egilim-grafikler [data-panel="tutar"]')
    assert totals.locator("path.egilim").count() == 3
    assert "milyar ₺" in totals.inner_text() and "Hasılat 690" in totals.inner_text().replace("\n", " ")
    # FAVÖK sahte veride yok: çizgisi boş, değeri "–".
    assert "Bu aralıkta değer yok." in app.page.inner_text('#egilim-grafikler [data-panel="fd_favok"]')
    assert "NaN" not in app.page.inner_html("#egilim-grafikler")
    # Dönem değişince oran geçmişi yeniden istenmez, yerinde kalır.
    requests = []
    app.page.on("request", lambda r: requests.append(r.url) if "/financials/history" in r.url else None)
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app.page.wait_for_function("() => document.getElementById('finansal-tablo').querySelectorAll('th').length === 3")
    assert app.page.is_visible("#egilim-grafikler") and requests == []
    assert app.problems == []


def test_ratio_history_ranges_are_saved(app):
    fake_history(app)
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    buttons = app.page.locator("#egilim-aralik button")
    assert buttons.all_inner_texts() == ["1 ay", "3 ay", "6 ay", "1 yıl", "2 yıl", "5 yıl", "10 yıl", "Tümü"]
    assert app.page.get_attribute('#egilim-aralik [data-aralik="5y"]', "aria-pressed") == "true"
    path = "#egilim-grafikler [data-panel='fk'] path.egilim"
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
    svg = app.page.locator("#egilim-grafikler [data-panel='fk'] svg")
    path = "#egilim-grafikler [data-panel='pddd'] path.egilim"
    before = app.page.get_attribute(path, "d")
    svg.scroll_into_view_if_needed()

    def point(share):
        box = svg.bounding_box()
        return box["x"] + box["width"] * share, box["y"] + box["height"] / 2
    app.page.mouse.move(*point(0.4))
    assert "F/K" in app.page.inner_text("#egilim-ipucu")  # fareyle değer okuma
    app.page.mouse.down()
    app.page.mouse.move(*point(0.8), steps=5)
    app.page.mouse.up()
    assert app.page.is_visible("#egilim-sifirla")
    dragged = app.page.inner_text("#egilim-yakin")
    assert "–" in dragged and app.page.get_attribute(path, "d") != before  # öteki paneller de aynı aralıkta
    assert app.page.locator('#egilim-aralik [aria-pressed="true"]').count() == 0
    app.page.mouse.move(*point(0.5))
    app.page.keyboard.down("Control")
    app.page.mouse.wheel(0, -100)
    app.page.keyboard.up("Control")
    app.page.wait_for_function("(text) => document.getElementById('egilim-yakin').innerText !== text", arg=dragged)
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


def test_ratio_history_error_does_not_hide_the_tables(app):
    app.page.route("**/api/financials/history?*", lambda route: route.fulfill(
        status=200, json={"available": False, "message": "Bu şirket için oran geçmişi yok: kaynakta dönem ya da fiyat bulunamadı."}))
    app.open("#THYAO.IS/finansallar")
    app.page.wait_for_function("() => document.getElementById('egilim-mesaj').innerText.startsWith('Bu şirket')")
    assert app.page.is_visible("#finansal-tablo") and not app.page.is_visible("#egilim-grafikler")
    assert app.problems == []


def test_clicking_an_item_draws_its_history(app):
    """G-923: kalemin adına basınca bütün dönemleri çubuk grafik olur (eski iki sabit grafiğin yerine)."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    assert not app.page.is_visible("#kalem-karti")
    app.page.click("#finansal-tablo tr[data-kalem='revenue'] button")
    assert app.page.inner_text("#kalem-adi") == "Hasılat"
    assert app.page.inner_text("#kalem-birim") == app.page.inner_text("#finansal-birim")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["260", "474", "690"]
    app.page.click("#finansal-secimi [data-tablo=nakit]")
    assert not app.page.is_visible("#kalem-karti")  # bu tabloda o kalem yok
    app.page.click("#finansal-tablo tr[data-kalem='free_cash_flow'] button")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["40", "65", "80"]
    # Sağdaki ölçek: zeminde 0, tepede en büyük değeri kapsayan sayı.
    assert app.page.locator("#kalem-grafigi text.olcek").all_text_contents() == ["0", "20", "40", "60", "80"]
    assert app.page.inner_text("#kalem-notu") == ""  # eksik yıl yok
    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app._wait("() => document.querySelectorAll('#kalem-grafigi rect.cubuk').length === 2", None, 20_000,
              "Çeyreklik grafik çizilmedi")
    assert app.page.locator("#kalem-grafigi text.deger").all_text_contents() == ["21", "30"]
    app.page.click("#kalem-kapat")
    assert not app.page.is_visible("#kalem-karti")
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
        body["growth"] = {}
        route.fulfill(json=body)
    app.page.route("**/api/financials?*", long_history)
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    clipped = app.page.evaluate("() => [...document.querySelectorAll('#finansal-tablo :is(th, td)')]"
                                ".filter((c) => c.scrollWidth > c.clientWidth + 1).length")
    assert clipped == 0
    frame = app.page.locator(".finansal-kaydirma").first.bounding_box()
    newest = app.page.locator("#finansal-tablo th").last.bounding_box()
    item = app.page.locator("#finansal-tablo th").first.bounding_box()
    assert newest["x"] + newest["width"] <= frame["x"] + frame["width"] + 1  # en yeni dönem görünür
    assert abs(item["x"] - frame["x"]) <= 2  # kalem adı solda sabit
    app.page.click("#finansal-tablo tr[data-kalem='revenue'] button")
    widths = app.page.locator("#kalem-grafigi rect.cubuk").evaluate_all("bars => bars.map(b => +b.getAttribute('width'))")
    assert len(widths) == 62 and min(widths) > 0
    assert app.problems == []


def test_info_boxes_are_shown_and_charts_hidden_without_statements(app):
    app.open("#GC%3DF/finansallar")
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText;"
                               " return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    assert not app.page.is_visible("#finansal-egilim")
    info = app.page.inner_text(".finansal-bilgi")
    assert "Varlık türüne göre" not in info and "Yahoo Finance" in info  # G-1665: tür kutusu kaldırıldı
    assert app.problems == []


def test_financials_source_note(app):
    """08.12: tabloların kaynağı başlığın altında yazar (BIST: İş Yatırım, diğerleri: Yahoo)."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_function("() => document.getElementById('finansal-kaynak').innerText.startsWith('Kaynak: ')")
    assert app.page.locator("#finansal-baslik").inner_text().count(" · ") == 2  # başlık değişmedi
    assert app.problems == []


def test_peer_comparison(app):
    """G-204: Karşılaştır düğmesi aynı pazar ve sektördeki şirketleri tabloya koyar; sembol eklenip çıkarılır."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-ozet .kart")
    assert app.page.locator("#finansal-karsilastirma").is_visible()
    assert "Ulaştırma" in app.page.locator("#karsilastirma-sektor").inner_text()
    assert app.page.locator("#karsilastirma-tablo tbody tr").count() == 0  # düğmeye basılmadan indirilmez

    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    rows = app.page.locator("#karsilastirma-tablo tbody tr")
    symbols = rows.evaluate_all("rows => rows.map(r => r.dataset.sembol)")
    assert symbols == ["THYAO.IS", "PGSUS.IS", "TAVHL.IS", "GRSEL.IS", "ortanca"]
    assert "secili" in (rows.nth(0).get_attribute("class") or "")
    headers = app.page.locator("#karsilastirma-tablo th").all_inner_texts()
    assert headers[:3] == ["Şirket", "Piyasa değeri", "F/K"]
    first = rows.nth(1).locator("td").all_inner_texts()
    assert first[1:3] == ["404 mr ₺", "4,1"]
    median = rows.nth(4).locator("td").all_inner_texts()
    assert median[0] == "Benzerlerin ortancası" and median[2] == "4,1"

    # Sembol ekleme: bilinmeyen, hisse olmayan ve geçerli.
    app.page.fill("#karsilastirma-ekle", "YOKBU")
    app.page.click("#karsilastirma-ekle-dugme")
    assert "Bilinmeyen sembol" in app.page.locator("#karsilastirma-mesaj").inner_text()
    app.page.fill("#karsilastirma-ekle", "XU100.IS")
    app.page.click("#karsilastirma-ekle-dugme")
    assert "Sadece hisseler" in app.page.locator("#karsilastirma-mesaj").inner_text()
    app.page.fill("#karsilastirma-ekle", "sndk")
    app.page.click("#karsilastirma-ekle-dugme")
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
    app.page.wait_for_function("() => document.getElementById('finansal-kaynak').innerText.startsWith('Kaynak: ')")
    toggle = app.page.locator("#finansal-tum")
    assert toggle.get_attribute("aria-pressed") == "false"
    with app.page.expect_request(lambda r: "/api/financials?" in r.url and "tum=true" in r.url):
        toggle.click()
    app.page.wait_for_function("() => document.getElementById('finansal-tum').getAttribute('aria-pressed') === 'true'")
    with app.page.expect_request(lambda r: "/api/financials?" in r.url and "tum=" not in r.url):
        toggle.click()
    assert toggle.get_attribute("aria-pressed") == "false"
    assert app.problems == []


def test_detailed_table_opens_below_without_changing_the_default(app):
    """G-900: "Ayrıntılı" ayrı bir kapta açılır; varsayılan tablo aynı kalır, boş kalem satır olmaz."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    before = app.page.inner_text("#finansal-tablo")
    assert not app.page.is_visible("#finansal-ayrinti")
    button = app.page.locator("#finansal-ayrintili")
    assert button.get_attribute("aria-pressed") == "false"
    button.click()
    assert button.get_attribute("aria-pressed") == "true"
    assert app.page.is_visible("#finansal-ayrinti")
    # Tablo ekranın altında kalır: açılınca görünür yere kayar.
    top = app.page.locator("#finansal-ayrinti").bounding_box()["y"]
    assert 0 <= top < app.page.viewport_size["height"] - 100, top
    assert app.page.inner_text("#finansal-tablo") == before

    def rows():
        return {row.locator("td").first.inner_text(): row.locator("td").all_inner_texts()[1:]
                for row in app.page.locator("#ayrinti-tablo tbody tr").all()}
    income = rows()
    assert income["Araştırma ve geliştirme giderleri"] == ["1", "2", "3,5"]  # ana tabloyla aynı birim (milyar ₺)
    assert income["Hisse başı kâr (sulandırılmış)"] == ["58,00", "116,00", "164,50"]
    assert income["Ortalama pay sayısı (sulandırılmış)"] == ["1.380 mn"] * 3
    assert "Kayıttan silmeler" not in income
    app.page.click("#finansal-secimi [data-tablo=bilanco]")
    assert "Toplam varlıklar" in rows() and "Araştırma ve geliştirme giderleri" not in rows()
    app.page.click("#finansal-kontroller [data-donem=quarterly]")
    app.page.wait_for_function("() => document.querySelector('#ayrinti-tablo thead')?.innerText.includes('2025 Ç3')")
    assert app.page.is_visible("#finansal-ayrinti")  # dönem değişince açık kalır
    button.click()
    assert not app.page.is_visible("#finansal-ayrinti")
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
        buttons, table = box("#finansal-secimi"), box("#finansal-tablo-konteyner")
        return table["y"] - (buttons["y"] + buttons["height"])

    assert 0 <= gap() <= 24, gap()
    assert box("#finansal-secimi")["y"] > box("#finansal-karsilastirma")["y"]
    assert abs(box("#finansal-ayrintili")["y"] - box("#finansal-secimi")["y"]) < 8
    assert box("#finansal-kontroller [data-donem=annual]")["y"] < box("#finansal-ozet")["y"]
    # Kalem grafiği açılınca düğmeler onun üstünde kalır (grafik de tabloya göre değişir).
    app.page.click("#finansal-tablo tr[data-kalem=revenue] .kalem-dugmesi")
    assert box("#finansal-secimi")["y"] < box("#kalem-karti")["y"] < box("#finansal-tablo-konteyner")["y"]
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
    app.page.click("#finansal-ayrintili")
    app.page.wait_for_function("() => document.getElementById('ayrinti-tablo').innerText.includes('Forschungs- und Entwicklungskosten')")
    text = app.page.inner_text("#ayrinti-tablo")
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
    app.page.wait_for_function("() => document.getElementById('finansal-kaynak').textContent.includes('eski kayıt')")
    app.page.wait_for_function("() => document.getElementById('finansal-kaynak').textContent === 'Kaynak: Deneme'")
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
    app.page.wait_for_function("() => document.getElementById('finansal-kaynak').textContent.includes('eski kayıt')")
    app.page.add_style_tag(content=":has(> #finansal-tablo) { width: 200px; overflow-x: auto; } #finansal-tablo { width: 600px; }")
    app.page.evaluate("() => { document.getElementById('finansal-tablo').parentElement.scrollLeft = 120; }")
    app.page.click("#karsilastir")
    app.page.wait_for_function("() => document.getElementById('karsilastirma-mesaj').textContent.includes('eski kaydı')")
    fresh["main"] = True
    app._wait("() => document.getElementById('finansal-kaynak').textContent === 'Kaynak: Deneme'", None, 25_000, "Yenilenmedi")
    assert app.page.evaluate("document.getElementById('finansal-tablo').parentElement.scrollLeft") == 120
    fresh["peers"] = True
    app._wait("() => !document.getElementById('karsilastirma-mesaj').textContent", None, 25_000, "Benzerler yenilenmedi")
    assert app.page.locator("#karsilastirma-tablo tr[data-sembol='PGSUS.IS'] td").nth(2).inner_text() == "4,1"
    assert app.problems == []


def suggestions(app):
    return app.page.locator("#karsilastirma-oneriler button").evaluate_all("items => items.map(i => i.dataset.sembol)")


def test_peer_symbol_suggestions(app):
    """G-1635: kodun ya da adın bir parçası yazılınca şirketler seçenek olarak çıkar; tıklayınca karşılaştırmaya girer."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-ozet .kart")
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
    """G-1635: yarım yazıp Ekle'ye basınca hata yerine seçenekler kalır; ok tuşu ve Enter ile seçilir, Esc kapatır."""
    app.open("#THYAO.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_selector("#finansal-ozet .kart")
    box = app.page.locator("#karsilastirma-oneriler")

    app.page.fill("#karsilastirma-ekle", "appl")
    app.page.click("#karsilastirma-ekle-dugme")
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
    app.page.wait_for_selector("#finansal-ozet .kart")
    app.page.fill("#karsilastirma-ekle", "app")  # APP, AAPL'den önce: tam kod
    assert suggestions(app)[0] == "APP"
    app.page.press("#karsilastirma-ekle", "ArrowUp")
    buttons = app.page.locator("#karsilastirma-oneriler button")
    assert buttons.last.get_attribute("aria-selected") == "true"
    assert app.page.get_attribute("#karsilastirma-ekle", "aria-activedescendant") == buttons.last.get_attribute("id")
    assert app.problems == []
