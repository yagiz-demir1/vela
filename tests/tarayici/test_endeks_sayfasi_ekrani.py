"""G-1620, G-1621: endeks açıkken "Bileşenler" sekmesi: üyeler, ağırlıklar, genel bilgiler.
G-1725…G-1729: oynaklık ve zirveden uzaklık grafikleri, getiri kartları, "Son gün" satırı."""

import pytest

SYMBOLS = "els => els.map(e => e.dataset.sembol)"
ROWS = "#endeks-tablosu tbody tr"
LINES = "#endeks-grafikler svg .cizgi"


def open_index(app, symbol):
    """Süre geniş: ^N225 225 hisseyi ilk kez hesaplar; boş makinede 13 sn, dört tarayıcılı GitHub makinesinde 60 sn'yi aşabiliyor."""
    app.open(f"#{symbol}/finansallar")
    app.page.wait_for_selector("#endeks-sayfasi", state="visible")
    app.page.wait_for_function("() => !['calisiyor'].includes(document.getElementById('endeks-durum').dataset.durum)"
                               " && !document.getElementById('endeks-kaynak').innerText.includes('yükleniyor')", timeout=180_000)


def cell(app, symbol, column):
    return app.page.inner_text(f'{ROWS}[data-sembol="{symbol}"] td:nth-child({column})')


def test_tab_name_follows_the_symbol(app):
    app.open("#^GDAXI/1d")
    assert app.page.inner_text("#sekme-finansallar") == "Bileşenler"
    app.page.click("#sekme-finansallar")
    app.page.wait_for_selector("#endeks-sayfasi", state="visible")
    assert app.page.is_hidden("#finansallar") and app.page.is_hidden(".grafik-alani")
    app.page.wait_for_function(f"() => document.querySelectorAll('{ROWS}').length === 40")
    app.page.fill("#sembol-ara", "SAP.DE")
    app.page.press("#sembol-ara", "Enter")
    app.page.wait_for_selector("#finansallar", state="visible")
    assert app.page.is_hidden("#endeks-sayfasi")
    assert app.page.inner_text("#sekme-finansallar") == "Finansallar"
    assert app.problems == []


def test_dax_members_weights_and_facts(app):
    open_index(app, "^GDAXI")
    symbols = app.page.eval_on_selector_all(ROWS, SYMBOLS)
    assert len(symbols) == 40
    assert symbols[0] == min(symbols)  # sahte dosyada en ağır üye; tablo ağırlığa göre sıralı açılır
    assert cell(app, symbols[0], 4) == "%51,25" and cell(app, symbols[1], 4) == "%1,25"  # 41/80 ve 1/80
    summary = app.page.inner_text("#endeks-ozet")
    assert all(label in summary for label in ("Son değer", "1 gün", "1 ay", "Yıl başı", "1 yıl", "5 yıl"))
    source = app.page.inner_text("#endeks-kaynak")
    assert "iShares Core DAX UCITS ETF" in source and "24.12.2026" in source and "Tahmin" not in source
    facts = app.page.inner_text("#endeks-bilgi")
    assert "Bileşen sayısı\n40" in facts and "%62,5" in facts  # ilk 10: 41+9 = 50/80
    assert "STOXX" in facts and "Dahil (performans endeksi)" in facts and "30.12.1987 = 1.000" in facts
    assert "Finans" in app.page.inner_text("#endeks-sektorler")
    assert "Son giren ve çıkanlar" in app.page.inner_text("#endeks-degisiklikler")
    assert cell(app, symbols[0], 5) != "–" and "%" in cell(app, symbols[0], 6)
    assert app.problems == []


def test_sort_and_open_the_member_chart(app):
    open_index(app, "^GDAXI")
    app.page.click('#endeks-tablosu th[data-sirala="symbol"] button')
    symbols = app.page.eval_on_selector_all(ROWS, SYMBOLS)
    assert symbols == sorted(symbols)
    assert app.page.get_attribute('#endeks-tablosu th[data-sirala="symbol"]', "aria-sort") == "ascending"
    app.page.click(f'{ROWS}[data-sembol="SAP.DE"]')
    app.page.wait_for_selector(".grafik-alani", state="visible")
    app.wait_until_ready()
    assert app.page.evaluate("location.hash") == "#SAP.DE/1d"
    app.page.go_back()
    app.page.wait_for_selector("#endeks-sayfasi", state="visible")
    assert app.problems == []


def test_unreadable_source_is_said_openly(app):
    open_index(app, "^N225")  # fiyat ağırlıklı: tahmin edilmez
    assert "okunamadı" in app.page.inner_text("#endeks-kaynak")
    assert "uyari-kutusu" in app.page.get_attribute("#endeks-kaynak", "class")
    assert cell(app, "7203.T", 4) == "–"


def test_index_without_members_and_gauge(app):
    open_index(app, "^FCHI")
    assert "üye listesi programda yok" in app.page.inner_text("#endeks-durum")
    assert app.page.is_hidden("#endeks-cerceve") and "Euronext" in app.page.inner_text("#endeks-bilgi")
    app.page.wait_for_function(f"() => document.querySelectorAll('{LINES}').length === 2")  # üyesiz endekste de grafik var
    assert app.page.is_hidden("#endeks-gun")
    open_index(app, "^VIX")
    assert "hisse bileşeni yoktur" in app.page.inner_text("#endeks-bilgi")
    assert app.page.inner_text("#endeks-durum") == ""
    assert app.page.is_hidden("#endeks-grafikler") and app.page.is_hidden("#endeks-aralik")
    assert app.problems == []


def test_estimate_and_shares_are_exact(app):
    app.open()
    result = app.page.evaluate("""async () => {
      const m = await import('/static/js/index-page.js');
      const members = ['A', 'B1', 'B2'].map((symbol) => ({ symbol, classes: symbol === 'A' ? 1 : 2, group: symbol[0] }));
      const rows = new Map([['A', { market_value: 60 }], ['B1', { market_value: 40 }], ['B2', { market_value: 40 }]]);
      const values = m.estimatedWeights(members, rows);
      rows.set('B2', { market_value: null });
      return { values, sectors: m.sectorShares(members, values), top: m.topShare(values, 2), none: m.topShare({}),
        partial: m.estimatedWeights(members, rows) };
    }""")
    assert result["values"] == pytest.approx({"A": 0.6, "B1": 0.2, "B2": 0.2})  # iki sınıf şirketin 40'ını bölüşür
    assert [row[0] for row in result["sectors"]] == ["A", "B"] and result["sectors"][1][1:] == pytest.approx([0.4, 2])
    assert result["top"] == pytest.approx(0.8) and result["none"] is None
    assert result["partial"] == {}  # üçte birinin değeri bilinmiyor: tahmin yok


def test_page_in_english(app):
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    app.open("#^GDAXI/finansallar")
    app.page.wait_for_function("() => document.getElementById('endeks-kaynak').innerText.startsWith('Weights: holdings published by')",
                               timeout=60_000)
    assert app.page.inner_text("#sekme-finansallar") == "Constituents"
    text = app.page.inner_text("#endeks-bilgi")
    assert "Free-float market cap" in text and "Quarterly" in text and "15%" in text


def test_table_uses_the_window(app):
    """Yan kutular uzunken tablo birkaç satıra küçülmesin; dar pencerede bilgiler tablonun altına insin."""
    app.page.set_viewport_size({"width": 1600, "height": 1000})
    open_index(app, "^GDAXI")
    box = "id => { const b = document.getElementById(id).getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; }"
    table, facts = (app.page.evaluate(box, name) for name in ("endeks-cerceve", "endeks-bilgi"))
    assert table[3] > 380 and facts[0] > table[0] + table[2]
    assert app.page.evaluate("() => { const e = document.getElementById('endeks-cerceve'); return e.scrollWidth <= e.clientWidth; }")
    app.page.set_viewport_size({"width": 1100, "height": 1000})
    table, facts = (app.page.evaluate(box, name) for name in ("endeks-cerceve", "endeks-bilgi"))
    assert facts[1] >= table[1] + table[3] and table[2] > 600


def test_london_prices_carry_their_unit(app):
    """FTSE 100'de fiyatlar peni, üç hissede dolar ya da avro: birimi yazılır, sıralama aynı birimde yapılır."""
    open_index(app, "^FTSE")
    assert cell(app, "SHEL.L", 5).endswith(" p") and cell(app, "CPG.L", 5).endswith(" $") and cell(app, "MTLN.L", 5).endswith(" €")
    app.page.click('#endeks-tablosu th[data-sirala="last"] button')
    shown = app.page.eval_on_selector_all(ROWS, SYMBOLS)
    row = app.page.evaluate("async () => (await (await fetch('/api/heatmap?symbols=CPG.L')).json())[0]")
    pence = app.page.eval_on_selector_all(ROWS, "els => els.map(e => e.children[4].innerText).filter(t => t.endsWith(' p'))")
    above = sum(float(text[:-2].replace(".", "").replace(",", ".")) > row["comparable"] for text in pence)
    foreign_above = sum(s in shown[:shown.index("CPG.L")] for s in ("IHG.L", "MTLN.L"))
    assert shown.index("CPG.L") == above + foreign_above


def test_missing_index_price_is_said(app):
    def fail(route):
        route.fulfill(json=[{"symbol": "^VIX", "error": "Veri alınamadı: kaynak kapalı"}])

    app.page.route("**/api/heatmap?*", fail)
    app.open("#^VIX/finansallar")
    app.page.wait_for_function("() => document.getElementById('endeks-durum').innerText === 'Endeksin kendi fiyatı alınamadı'")
    assert app.page.get_attribute("#endeks-durum", "data-durum") == "uyari"


def test_charts_and_range(app):
    open_index(app, "^GDAXI")
    app.page.wait_for_function(f"() => document.querySelectorAll('{LINES}').length === 2")
    text = app.page.inner_text("#endeks-grafikler")
    assert "Oynaklık" in text and "Zirveden uzaklık" in text and "ortalama" in text and "en kötüsü -%" in text
    assert app.page.get_attribute('#endeks-aralik button[data-yil="1"]', "aria-pressed") == "true"
    first = app.page.get_attribute(LINES, "d")
    app.page.click('#endeks-aralik button[data-yil="5"]')
    assert len(app.page.get_attribute(LINES, "d")) > 2 * len(first)
    app.page.hover("#endeks-grafikler svg", position={"x": 60, "y": 60})
    assert "%" in app.page.inner_text("#endeks-ipucu") and ".20" in app.page.inner_text("#endeks-ipucu")
    app.page.mouse.move(5, 5)
    assert app.page.is_hidden("#endeks-ipucu")
    app.page.reload()
    app.page.wait_for_selector('#endeks-aralik button[data-yil="5"][aria-pressed="true"]')  # seçim saklanır
    assert app.problems == []


def test_last_day_strip(app):
    open_index(app, "^GDAXI")
    changes = app.page.evaluate("""async (symbols) => (await (await fetch('/api/heatmap?symbols=' + symbols.join(','))).json())
      .map((row) => row['1g'])""", app.page.eval_on_selector_all(ROWS, SYMBOLS))
    text = app.page.inner_text("#endeks-gun")
    assert f"{sum(change > 0 for change in changes)} yükselen" in text
    assert f"{sum(change < 0 for change in changes)} düşen" in text and " puan" in text


def test_charts_failing_does_not_hide_the_page(app):
    app.page.route("**/api/index/stats?*", lambda route: route.fulfill(status=502, json={"detail": "kaynak kapalı"}))
    open_index(app, "^GDAXI")
    app.page.wait_for_function("() => document.getElementById('endeks-grafikler').innerText.includes('Grafikler alınamadı')")
    assert len(app.page.eval_on_selector_all(ROWS, SYMBOLS)) == 40
    assert "yükselen" in app.page.inner_text("#endeks-gun")


def test_layout_in_narrow_window(app):
    """Grafikler dar pencerede alt alta iner, yatay taşma olmaz."""
    for width, columns in ((1600, 2), (760, 1)):
        app.page.set_viewport_size({"width": width, "height": 900})
        open_index(app, "^GDAXI")
        app.page.wait_for_function(f"() => document.querySelectorAll('{LINES}').length === 2")
        tops = app.page.eval_on_selector_all("#endeks-grafikler .endeks-grafik", "els => els.map(e => Math.round(e.getBoundingClientRect().top))")
        assert len(set(tops)) == 3 - columns
        assert app.page.evaluate("() => { const e = document.getElementById('endeks-sayfasi'); return e.scrollWidth <= e.clientWidth; }")


def test_charts_wait_for_the_first_data_pack(app):
    """Hazır veri ilk kez inerken grafikler de bekler: yoksa endeks ayrıca Yahoo'dan indirilir ve hatası ekranda kalırdı."""
    downloading, asked = [True], []

    def pack(route):
        if not downloading[0]:
            return route.continue_()
        route.fulfill(json={"paket": {"ilk_inis": 40_000_000}})

    app.page.route("**/api/veri-guncelleme", pack)
    app.page.on("request", lambda request: asked.append(request.url) if "/api/index/stats" in request.url else None)
    app.open("#^GDAXI/finansallar")
    app.page.wait_for_function("() => document.getElementById('endeks-durum').innerText.includes('40 MB')")
    app.page.wait_for_timeout(300)
    assert asked == []
    downloading[0] = False
    app.page.wait_for_function(f"() => document.querySelectorAll('{LINES}').length === 2", timeout=60_000)
    assert len(asked) == 1
