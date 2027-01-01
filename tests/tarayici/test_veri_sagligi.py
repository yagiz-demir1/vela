"""Veri sağlığı sayfası (G-136): liste seç, denetle, sorunları tabloda gör, satırdan grafiğe geç.

Sahte sunucunun verisi 2026-11-27'de biter: güncellenen her sembol "eski" uyarısı alır; SNDK hiç inmez (hata).
"""

LIST = "Saglik"
SYMBOLS = ["THYAO.IS", "ASELS.IS", "SNDK"]


def test_health_page_lists_problems_and_opens_a_symbol(app):
    response = app.page.request.put(f"{app.base_url}api/watchlists/{LIST}", data={"symbols": SYMBOLS})
    assert response.ok
    app.open()
    app.open_market("veri-sagligi")
    app.page.wait_for_selector("#veri-sagligi", state="visible")
    assert app.page.is_hidden("#grafik")
    app.page.wait_for_function(f"() => [...document.querySelectorAll('#saglik-liste option')].some(o => o.value === '{LIST}')")
    app.page.select_option("#saglik-liste", LIST)
    app.page.check("#saglik-guncelle")
    app.page.click("#saglik-denetle")
    app.page.wait_for_function(f"() => document.querySelector('#saglik-durum').textContent.startsWith('{LIST}Sembol')",
                               timeout=60_000)
    status = app.page.text_content("#saglik-durum")
    assert "Sembol3" in status and "Hata1" in status and "Uyarı2" in status
    sndk = app.page.locator('#saglik-tablosu tr[data-sembol="SNDK"]')
    assert sndk.get_attribute("data-seviye") == "hata"
    assert "Veri hiç inmemiş" in sndk.inner_text()
    thy = app.page.locator('#saglik-tablosu tr[data-sembol="THYAO.IS"]')
    assert thy.get_attribute("data-seviye") == "uyari"
    assert thy.locator('.saglik-sorun[data-tur="eski"]').count() == 1
    assert "Uyarı" in thy.inner_text()
    # Liste hatırlanır.
    assert app.page.evaluate("() => localStorage.getItem('vela.saglik.liste')") == LIST
    thy.click()
    app.page.wait_for_selector("#veri-sagligi", state="hidden")
    app.wait_until_ready()
    assert "THYAO" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_only_problems_filter_hides_clean_rows(app):
    """"Sadece sorunlu" kapatılınca bütün satırlar görünür; açıkken "tamam" satırı yoktur."""
    app.open()
    app.open_market("veri-sagligi")
    app.page.wait_for_function("() => document.querySelectorAll('#saglik-liste option').length > 0")
    counts = app.page.evaluate("""() => import('/static/js/health.js').then((m) => {
        const rows = [{level: 'tamam'}, {level: 'uyari'}, {level: 'bilgi'}];
        return [m.visibleRows(rows, true).length, m.visibleRows(rows, false).length];
    })""")
    assert counts == [2, 3]
    assert app.page.is_checked("#saglik-sorunlu")
    assert app.problems == []
