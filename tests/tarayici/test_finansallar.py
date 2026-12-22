"""G-090, G-091, G-092: Finansallar sekmesinin tarayıcı testleri (sahte veriyle)."""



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
    # Endeksler için finansal veri uygun değil (XU100.IS hisse değil)
    app.open("#XU100.IS/finansallar")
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
    # G-203: 4 grupta 15 kart. FAVÖK sahte veride yok: FAVÖK'e dayanan oranlar "–".
    beklenen_gruplar = ["Değerleme", "Kârlılık", "Büyüme", "Borçluluk"]
    assert app.page.locator("#finansal-ozet .oran-grubu h3").all_inner_texts() == beklenen_gruplar
    beklenen_kartlar = [
        ("Piyasa değeri", "404 mr ₺"),
        ("F/K", "4,1"),
        ("PD/DD", "0,82"),
        ("FD/FAVÖK", "–"),
        ("Serbest nakit verimi", "%19,8"),  # 80 / 404
        ("Temettü verimi", "–"),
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


def test_no_summary_cards_or_period_buttons_for_index(app):
    # Ayrı sayfa: aynı sayfada sadece adresin # kısmını değiştirmek sayfayı yeniden yüklemez.
    app.open("#XU100.IS/finansallar")
    app.wait_until_ready()
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText; return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    assert not app.page.locator("#finansal-ozet").is_visible()
    assert not app.page.locator("button[data-donem='annual']").is_visible()
    assert not app.page.locator("#finansal-tablo-konteyner").is_visible()
    assert app.problems == []


# --- G-102: grafikler ve bilgi kutuları -----------------------------------------------------------

def wait_charts(app):
    app._wait("() => document.querySelectorAll('#hasilat-grafigi rect.cubuk').length > 0", None, 20_000,
              "Finansal grafikler çizilmedi")


def test_revenue_and_free_cash_flow_charts(app):
    app.open("#THYAO.IS/finansallar")
    wait_charts(app)
    assert app.page.is_visible("#finansal-grafikler")
    assert app.page.locator("#hasilat-grafigi rect.cubuk").count() == 6  # 2022–2024, hasılat ve net kâr
    assert app.page.locator('#hasilat-grafigi rect.cubuk[data-seri="Net kâr"]').count() == 3
    assert app.page.inner_text("#hasilat-birim") == app.page.inner_text("#finansal-birim")  # tabloyla aynı birim
    labels = app.page.locator("#nakit-grafigi text.deger").all_text_contents()
    assert labels == ["40", "65", "80"]  # serbest nakit akışı, milyar
    # Sağdaki ölçek: zeminde 0, tepede en büyük değeri kapsayan sayı.
    assert app.page.locator("#nakit-grafigi text.olcek").all_text_contents() == ["0", "20", "40", "60", "80"]
    assert app.page.inner_text("#nakit-notu") == ""  # eksik yıl yok

    app.page.click('#finansal-kontroller button[data-donem="quarterly"]')
    app._wait("() => document.querySelectorAll('#hasilat-grafigi rect.cubuk').length === 4", None, 20_000,
              "Çeyreklik grafik çizilmedi")
    assert app.page.locator("#nakit-grafigi text.deger").all_text_contents() == ["21", "30"]
    assert app.problems == []


def test_info_boxes_are_shown_and_charts_hidden_without_statements(app):
    app.open("#XU100.IS/finansallar")
    app.page.wait_for_function("() => { const t = document.getElementById('finansal-mesaj').innerText;"
                               " return t && !t.startsWith('Yükleniyor'); }")  # bekleme metni uzun da olabilir
    assert not app.page.is_visible("#finansal-grafikler")
    info = app.page.inner_text(".finansal-bilgi")
    assert "Varlık türüne göre bu sekme" in info and "Yahoo Finance" in info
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


def test_no_peer_comparison_for_index(app):
    app.open("#XU100.IS/finansallar")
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
