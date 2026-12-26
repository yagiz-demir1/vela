"""G-380: Sektör gezgini (Piyasa bakışı → Sektör gezgini). Gerçek sembol listesiyle: ülke → endeks → sektör → şirket."""

from vela.data.symbols import load_symbols


def rows(app):
    return app.page.eval_on_selector_all("#gezgin-tablosu tbody tr[data-sembol]", "rs => rs.map(r => r.dataset.sembol)")


def test_country_index_sector_company_and_open_chart(app):
    app.open()
    app.open_market("gezgin")
    app.page.wait_for_selector("#gezgin", state="visible")
    assert app.page.is_hidden("#grafik")
    app.page.wait_for_selector('#gezgin-ulkeler [data-ulke="tr"][aria-selected="true"]')
    catalog = load_symbols()
    total = int(((catalog["asset_class"] == "hisse") & (catalog["exchange"] == "BIST")).sum())
    assert total > 100  # bugünkü 100 üye ve endeksten çıkmış hisseler (G-995; ABD ve Almanya'daki gibi)
    assert app.page.text_content("#gezgin-ozet") == f"TürkiyeŞirket{total}"
    assert len(rows(app)) == total
    app.page.click('#gezgin-endeksler [data-endeks="BIST100"]')
    assert len(rows(app)) == 100
    app.page.click('#gezgin-endeksler [data-endeks=""]')

    # BIST 30, BIST 100'ün alt endeksi: hemen altında, içeride.
    order = app.page.eval_on_selector_all("#gezgin-endeksler [data-endeks]", "rs => rs.map(r => r.dataset.endeks)")
    assert order[:3] == ["", "BIST100", "BIST30"]
    assert "alt-1" in app.page.get_attribute('#gezgin-endeksler [data-endeks="BIST30"]', "class")

    app.page.click('#gezgin-endeksler [data-endeks="BIST30"]')
    assert len(rows(app)) == 30
    banks = app.page.locator('#gezgin-sektorler [data-sektor="Banka"]')
    count = int(banks.locator(".sayi").inner_text())
    assert 0 < count < 8  # BIST 100'de 8 banka; BIST 30'da daha az
    assert banks.locator('.gezgin-grafik[data-sembol="XBANK.IS"]').count() == 1  # sektör endeksi grafiği
    banks.click()
    assert len(rows(app)) == count
    assert app.page.text_content("#gezgin-ozet") == f"Türkiye · BIST 30 · BankaŞirket{count}"

    # Ülke değişince endeks ve sektör sıfırlanır; ABD'de NASDAQ ve NYSE birlikte. Üye listesi olmayan endeks (Dow
    # Jones) sadece grafik; S&P 500 üye listesi (#338) gelince üyeli endeks ve S&P 100 onun alt endeksi.
    app.page.click('#gezgin-ulkeler [data-ulke="us"]')
    assert app.page.text_content("#gezgin-ozet").startswith("ABDŞirket")
    assert "sadece-grafik" in app.page.get_attribute('#gezgin-endeksler [data-endeks="^DJI"]', "class")
    assert app.page.locator('#gezgin-endeksler [data-endeks="SP500"] .gezgin-grafik[data-sembol="^GSPC"]').count() == 1
    assert "alt-1" in app.page.get_attribute('#gezgin-endeksler [data-endeks="SP100"]', "class")
    app.page.fill("#gezgin-ara", "micro")
    assert "MSFT" in rows(app)

    # Seçim saklanır; satır grafiği açar.
    saved = app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.gezgin'))")
    assert saved == {"country": "us", "index": "", "sector": ""}
    app.page.click('#gezgin-tablosu tr[data-sembol="MSFT"]')
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "MSFT" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_index_chart_button_opens_index(app):
    app.open()
    app.open_market("gezgin")
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.click('#gezgin-endeksler [data-endeks="BIST100"] .gezgin-grafik')
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "XU100" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_selection_is_restored_after_reload(app):
    """Seçilen ülke, endeks ve sektör sayfa yeniden açılınca geri gelir; ülke değişince arama temizlenir."""
    app.open()
    app.open_market("gezgin")
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.fill("#gezgin-ara", "garan")
    app.page.click('#gezgin-ulkeler [data-ulke="de"]')
    assert app.page.input_value("#gezgin-ara") == ""
    german = int(app.page.inner_text('#gezgin-ulkeler [data-ulke="de"] .sayi'))
    assert german >= 90 and len(rows(app)) == german  # sembol listesi büyüdükçe değişir (11.12: 96)
    app.page.click('#gezgin-endeksler [data-endeks="DAX40"]')
    app.page.click('#gezgin-sektorler [data-sektor="Otomotiv"]')
    app.page.reload()
    app.wait_until_ready()
    app.open_market("gezgin")
    app.page.wait_for_selector('#gezgin-ulkeler [data-ulke="de"][aria-selected="true"]')
    assert app.page.get_attribute('#gezgin-endeksler [data-endeks="DAX40"]', "aria-selected") == "true"
    assert app.page.get_attribute('#gezgin-sektorler [data-sektor="Otomotiv"]', "aria-selected") == "true"
    assert app.page.text_content("#gezgin-ozet").startswith("Almanya · DAX 40 · OtomotivŞirket")
    assert app.problems == []


def test_keyboard_on_chart_button_opens_the_chart(app):
    """Endeks satırındaki "Grafik" düğmesinde Enter satırı seçmez, grafiği açar."""
    app.open()
    app.open_market("gezgin")
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.focus('#gezgin-endeksler [data-endeks="BIST30"] .gezgin-grafik')
    app.page.keyboard.press("Enter")
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "XU030" in app.page.evaluate("() => location.hash")
    assert app.problems == []
