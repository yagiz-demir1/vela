"""G-897: strateji çubuğunda "Diğer ▾" menüsü yok; Toplu test, Strateji karması ve Karşılaştırma doğrudan görünür."""

BAR = "#alt-panel .alt-sekmeler"
LABELS = ["Kod", "Sonuç", "Kayıtlılar", "Durum", "Toplu test", "Strateji karması", "Karşılaştırma"]


def test_all_tabs_are_direct_and_open_their_panel(app):
    app.open()
    assert app.page.locator("#diger-sekmeler, #diger-menusu").count() == 0
    tabs = app.page.locator(f"{BAR} .alt-sekme")
    assert [text.strip() for text in tabs.all_inner_texts()] == LABELS
    for name in ("kod", "sonuc", "kayitli", "bugun", "toplu", "portfoy"):
        app.page.click(f'{BAR} [data-alt-sekme="{name}"]')
        assert app.page.is_visible(f"#alt-{name}"), name
        assert app.page.locator(f"{BAR} .alt-sekme.secili").count() == 1
        assert app.page.get_attribute(f"#sekme-{name}", "aria-selected") == "true"
    app.page.click("#sekme-kod")
    app.page.click("#strateji-karsilastir")
    app.page.wait_for_selector("#karsilastir-secenekleri input")
    assert app.problems == []


def test_narrow_bar_scrolls_sideways_on_one_row(app):
    app.page.set_viewport_size({"width": 1100, "height": 800})
    app.open()
    app.page.evaluate("() => { document.getElementById('test-ayar-ozet').textContent = 'Geliştirme · tarih aralığı · final sınırı değişti · piyasa maliyeti · risk'; }")
    bar = app.page.evaluate("""(selector) => {
      const bar = document.querySelector(selector), row = bar.querySelector('.sekme-seridi');
      const box = bar.getBoundingClientRect(), last = bar.lastElementChild.getBoundingClientRect();
      return { height: box.height, overflow: last.right - box.right, scrolls: row.scrollWidth > row.clientWidth };
    }""", BAR)
    assert bar["height"] < 60 and bar["overflow"] <= 0 and bar["scrolls"], bar
    app.page.click("#sekme-portfoy")  # kaydırılarak erişilir, seçilen sekme görünür kalır
    seen = app.page.evaluate("""() => {
      const row = document.querySelector('.sekme-seridi').getBoundingClientRect();
      const tab = document.getElementById('sekme-portfoy').getBoundingClientRect();
      return tab.left >= row.left - 1 && tab.right <= row.right + 1;
    }""")
    assert seen
    app.page.click("#sekme-kod")
    app.page.click("#test-ayarlari")  # şerit kayarken ayar menüsü kesilmez
    assert app.page.is_visible("#strateji-donem")
