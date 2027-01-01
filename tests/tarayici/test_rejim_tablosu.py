"""Sonuç sekmesindeki piyasa rejimi ve oynaklık tabloları (07.12, G-330)."""

import re

from test_strateji_paneli import run_test


def test_strategy_result_shows_returns_by_regime(app):
    app.open()
    run_test(app)
    app.strategy_tab("sonuc")
    table = app.page.locator("#strateji-rejimler")
    assert table.is_visible()
    text = table.inner_text()
    assert "Piyasa rejimine göre strateji:" in app.page.inner_text("#strateji-notlar")
    for word in ("Piyasa rejimine göre", "Yükseliş", "Düşüş", "Yatay", "Strateji", "Al-tut", "Pozisyonda"):
        assert word in text
    assert table.locator("tbody tr").count() == 3
    assert app.problems == []


def test_regime_table_shows_annual_drawdown_chance_and_volatility_axis(app):
    # G-330 (Yağız 11.12): yıllık getiri, en büyük düşüş, şans testi, az günde "yetersiz"; oynaklık tablosu.
    app.open()
    run_test(app)
    app.strategy_tab("sonuc")
    table = app.page.locator("#strateji-rejimler")
    head = table.locator("thead").inner_text()
    for word in ("Maks. düşüş", "Şans testi"):
        assert word in head
    assert "yıllık getiri" in table.locator("caption").inner_text()
    verdicts = table.locator("tbody td.rejim-sans").all_inner_texts()
    assert len(verdicts) == 3
    assert all(text in ("yetersiz", "yetersiz (toplam)") or re.fullmatch(r"p \d,\d\d( · anlamlı)?", text) for text in verdicts), verdicts
    assert "63" in (table.get_attribute("title") or "")
    vol = app.page.locator("#strateji-oynakliklar")
    assert vol.is_visible()
    text = vol.inner_text()
    assert "Oynaklığa göre" in text and "Yüksek" in text and "Düşük" in text
    assert vol.locator("tbody tr").count() == 2
    assert (vol.get_attribute("title") or "").startswith("Oynaklık rejimi: Son 20 günlük")
    assert app.problems == []
