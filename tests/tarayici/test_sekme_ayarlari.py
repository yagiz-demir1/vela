"""Strateji paneli (06.12): Mum, Maliyet ve Varsayımlar sadece işe yaradıkları sekmede görünür.

10.12 (Yağız): çubuk sadeleşti. Ayarlar "⚙ Test ayarları ▾" menüsünde; test yapmayan sekmede menü düğmesi de yok.
İşlemler artık Sonuç sekmesinin içinde.
"""

SETTINGS = {"mum": "label:has(#strateji-mum)", "maliyet": "label:has(#strateji-maliyet)", "varsayim": "#varsayimlar"}
EXPECTED = {
    "kod": {"mum", "maliyet", "varsayim"}, "sonuc": {"mum", "maliyet", "varsayim"},
    "toplu": {"maliyet", "varsayim"},  # hep geliştirme dönemi (G-844: Tarama sekmesi kalktı)
    "kayitli": set(), "alarm": set(),  # test yapmaz
}


def test_each_tab_shows_only_the_settings_it_uses(app):
    app.open()
    for tab, expected in EXPECTED.items():
        app.strategy_tab(tab)
        if not expected:
            assert app.page.is_hidden("#test-ayarlari"), tab
            continue
        app.page.click("#test-ayarlari")
        visible = {name for name, selector in SETTINGS.items() if app.page.is_visible(selector)}
        assert visible == expected, tab
        app.page.keyboard.press("Escape")
    assert app.page.is_visible("#strateji-test-et")  # test düğmesi her sekmede durur
    assert app.problems == []


def test_bar_is_simplified_to_one_row(app):
    """Sekmeler (G-897: Diğer menüsü yok) + Test ayarları + Kaydet + Test et; çubuk tek satır."""
    app.open()
    tabs = app.page.eval_on_selector_all("#alt-panel .alt-sekmeler .alt-sekme",
                                         "es => es.map(e => e.textContent.trim())")
    assert tabs == ["Kod", "Sonuç", "Kayıtlılar", "Toplu test", "Karşılaştırma"]  # Alarm sol araç çubuğunda (G-852)
    assert app.page.inner_text("#test-ayarlari").startswith("⚙ Geliştirme · ")  # seçili ayarların özeti
    height = app.page.evaluate("() => document.querySelector('#alt-panel .alt-sekmeler').getBoundingClientRect().height")
    assert height < 50  # tek satır (önceden 15 öğe iki satıra kayıyordu)
    # Seçilen sekme işaretlenir
    app.strategy_tab("toplu")
    assert app.page.get_attribute("#sekme-toplu", "aria-selected") == "true"
    assert app.page.get_attribute("#sekme-kod", "aria-selected") == "false"
    app.strategy_tab("kod")
    assert app.page.get_attribute("#sekme-kod", "aria-selected") == "true"
    # Mum değişince özet değişir; menü seçerken açık kalır
    app.page.click("#test-ayarlari")
    app.page.select_option("#strateji-mum", "1w")
    assert app.page.inner_text("#test-ayarlari").startswith("⚙ Geliştirme · haftalık · ")
    assert app.page.is_visible("#test-ayar-menusu")
    app.page.select_option("#strateji-mum", "1d")
    assert app.problems == []
