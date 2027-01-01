"""G-1680: durum ve sonuç satırlarındaki sayılar açıklama yazısından ayrı, küçük, çerçevesiz haplardır."""


def boxes(app, container):
    """[(etiket, değer, sınıflar)]: kapsayıcıdaki sayı kutuları."""
    return {label: (value, kind) for label, value, kind in app.page.eval_on_selector_all(
        f"{container} .sayi-kutusu",
        "ks => ks.map(k => [k.querySelector('small').textContent, k.querySelector('b').textContent, k.className])")}


def test_health_summary_is_boxes_with_dim_zeros_and_coloured_problems(app):
    assert app.page.request.put(f"{app.base_url}api/watchlists/Kutu", data={"symbols": ["THYAO.IS", "SNDK"]}).ok
    app.open()
    app.open_market("veri-sagligi")
    app.page.wait_for_function("() => [...document.querySelectorAll('#saglik-liste option')].some(o => o.value === 'Kutu')")
    app.page.select_option("#saglik-liste", "Kutu")
    app.page.check("#saglik-guncelle")
    app.page.click("#saglik-denetle")
    app.page.wait_for_selector("#saglik-durum .sayi-kutusu", timeout=60_000)
    found = boxes(app, "#saglik-durum")
    assert found["Sembol"][0] == "2"
    assert found["Hata"][0] == "1" and "hata" in found["Hata"][1]
    assert found["Bilgi"][0] == "0" and "sifir" in found["Bilgi"][1]
    assert app.page.inner_text("#saglik-durum").startswith("Kutu")
    assert app.problems == []


def test_scanner_result_count_is_a_box_and_boxes_fit_a_narrow_window(app):
    app.page.set_viewport_size({"width": 700, "height": 800})
    app.open()
    app.open_market("tarayici")
    app._wait("() => document.querySelectorAll('#tarama-evren option').length > 0", None, 10_000, "Evren yok")
    app.page.click('#tarayici [data-panel="formul"]')
    app.page.fill("#tarama-kosulu", "close > 0")
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app.page.wait_for_selector("#tarama-ozet strong", timeout=60_000)
    assert app.page.inner_text("#tarama-ozet").split("\n")[:2] == ["9", "/ 9"]  # G-1992: bulunan sayı büyük rakam
    assert "Veri/hesap hatası" not in boxes(app, "#tarama-durum")  # hata yoksa kutusu da yok
    assert app.page.evaluate("() => [...document.querySelectorAll('#tarama-ozet, #tarayici .arsiv-sira')].every((e) => e.scrollWidth <= e.clientWidth)")
    assert app.problems == []


def test_stats_are_small_borderless_pills(app):
    app.open()
    app.open_market("tarayici")
    app.page.route("**/api/scan?**", lambda route: route.fulfill(status=200, json={
        "universe": "Emtia", "sector": None, "total": 9, "count": 0, "results": [], "errors": {"GC=F": "veri yok"}}))
    app._wait("() => document.querySelectorAll('#tarama-evren option').length > 0", None, 10_000, "Evren yok")
    app.page.click('#tarayici [data-panel="formul"]')
    app.page.fill("#tarama-kosulu", "close > 0")
    app.page.select_option("#tarama-evren", "Emtia")
    app.page.click("#tarama-baslat")
    app.page.wait_for_selector("#tarama-durum .sayi-kutusu", timeout=60_000)
    style = app.page.eval_on_selector("#tarama-durum .sayi-kutusu", """k => { const s = getComputedStyle(k);
        return [s.flexDirection, s.borderTopWidth, parseFloat(s.borderTopLeftRadius) >= 9, k.offsetHeight <= 22]; }""")
    assert style == ["row", "0px", True, True]  # etiket ve sayı yan yana, çerçevesiz, küçük
    assert app.problems == []
