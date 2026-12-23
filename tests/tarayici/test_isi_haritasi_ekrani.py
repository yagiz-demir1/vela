"""G-1110: Isı haritası ekranı: ülke → endeks → sektörlere ayrılmış kutular; boy piyasa değeri, renk değişim."""

import pytest

from vela.data.symbols import load_symbols

BOXES = "els => els.map(e => e.dataset.sembol)"


def members(index):
    table = load_symbols()
    return set(table[table["indices"].map(lambda tags: index in tags)]["symbol"])


def wait_loaded(app):
    # 100 hissenin ilk indirilmesi yavaş makinede 10 saniyeyi aşar
    app.page.wait_for_function("() => document.getElementById('isi-ozet').dataset.durum === 'tamam'", timeout=60_000)


def look(app, value):
    return app.page.eval_on_selector(f'#isi-donemler [data-deger="{value}"]',
                                     "e => getComputedStyle(e).borderBottomColor")


def boxes(app):
    return app.page.eval_on_selector_all("#isi-kutular .isi-kutu", BOXES)


def pressed(app, box):
    return app.page.get_attribute(f'#{box} [aria-pressed="true"]', "data-deger")


def test_default_index_country_change_and_restore(app):
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    assert pressed(app, "isi-ulkeler") == "tr" and pressed(app, "isi-endeksler") == "BIST30"
    assert set(boxes(app)) == members("BIST30") and len(boxes(app)) == 30
    assert app.page.inner_text("#isi-ozet").startswith("BIST 30 · 30 hisse · ")

    app.page.click('#isi-ulkeler [data-deger="us"]')
    wait_loaded(app)
    assert pressed(app, "isi-endeksler") == "NASDAQ100"
    assert set(boxes(app)) == members("NASDAQ100")  # 60'tan çok hisse: iki parça
    assert "1 hissenin verisi alınamadı" in app.page.inner_text("#isi-ozet")  # sahte kaynakta SNDK hata verir

    app.page.click('#isi-ulkeler [data-deger="de"]')
    wait_loaded(app)
    app.page.click('#isi-endeksler [data-deger="DAX40"]')
    app.page.click('#isi-donemler [data-deger="1a"]')
    app.page.reload()
    app.wait_until_ready()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    assert pressed(app, "isi-endeksler") == "DAX40" and pressed(app, "isi-donemler") == "1a"
    assert set(boxes(app)) == members("DAX40")


def fill(app):
    """Bütün kutular haritanın içinde mi ve alanın ne kadarını dolduruyorlar?"""
    return app.page.evaluate("""() => {
      const map = document.getElementById('isi-kutular').getBoundingClientRect();
      const area = [...document.querySelectorAll('.isi-kutu')].map((e) => e.getBoundingClientRect());
      const inside = area.every((r) => r.left >= map.left - 1 && r.right <= map.right + 1
        && r.top >= map.top - 1 && r.bottom <= map.bottom + 1);
      return { inside, filled: area.reduce((sum, r) => sum + r.width * r.height, 0) / (map.width * map.height) };
    }""")


def test_boxes_fill_the_map_without_overlap(app):
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    app.page.click('#isi-boylar [data-deger="esit"]')
    share = fill(app)
    assert share["inside"] and 0.85 < share["filled"] <= 1.0


def test_translated_buttons_do_not_cut_the_map(app):
    """Almanca düğmeler ikinci satıra taşar; harita, çevrilmiş düğmelerden kalan yere sığmalı."""
    app.page.add_init_script("localStorage.setItem('vela.dil', 'de')")
    app.page.set_viewport_size({"width": 1440, "height": 900})
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    app.page.click('#isi-ulkeler [data-deger="de"]')
    wait_loaded(app)
    app.page.click('#isi-endeksler [data-deger="DAX40"]')
    wait_loaded(app)
    app.page.wait_for_timeout(300)
    share = fill(app)
    assert share["inside"] and 0.85 < share["filled"] <= 1.0


def test_sector_zoom_tooltip_and_open_chart(app):
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    app.page.click('.isi-grup[data-grup="Finans"] .isi-grup-adi')
    banks = set(boxes(app))
    assert "GARAN.IS" in banks and "THYAO.IS" not in banks
    assert app.page.locator('.isi-grup[data-grup="Banka"]').count() == 1
    app.page.click("#isi-sektor-geri")
    assert len(boxes(app)) == 30
    app.page.hover('.isi-kutu[data-sembol="THYAO.IS"]')
    tip = app.page.inner_text("#isi-ipucu")
    assert "Türk Hava Yolları" in tip and "Piyasa değeri" in tip and "1 yıl" in tip
    app.page.click('.isi-kutu[data-sembol="THYAO.IS"]')
    app.page.wait_for_selector("#isi-haritasi", state="hidden")
    app.wait_until_ready()
    assert "THYAO" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_layout_color_and_group_change_are_exact(app):
    app.open()
    result = app.page.evaluate("""async () => {
      const m = await import('/static/js/heatmap.js');
      const values = [6, 6, 4, 3, 2, 2, 1].map((value) => ({ value }));
      return {
        areas: m.treemap(values, 0, 0, 6, 4).map((b) => b.width * b.height),
        first: m.treemap(values, 0, 0, 6, 4)[0],
        colors: [m.heatColor(0, 3), m.heatColor(0.03, 3), m.heatColor(0.30, 3), m.heatColor(-0.03, 3), m.heatColor(null, 3)],
        change: m.groupChange([{ value: 110, change: 0.1 }, { value: 100, change: 0 }, { value: 50, change: null }]),
        empty: m.groupChange([]),
      };
    }""")
    # Bruls ve ark. (2000) örneği: 6×4 dikdörtgen, alanlar 6 6 4 3 2 2 1; ilk iki kutu solda 3×2.
    assert result["areas"] == pytest.approx([6, 6, 4, 3, 2, 2, 1])
    assert (result["first"]["width"], result["first"]["height"]) == pytest.approx((3, 2))
    assert result["colors"] == ["rgb(64, 66, 70)", "rgb(14, 128, 110)", "rgb(14, 128, 110)", "rgb(200, 48, 52)",
                                "rgb(51, 51, 51)"]
    assert result["change"] == pytest.approx(210 / 200 - 1)  # 200'den 210'a
    assert result["empty"] is None


def test_chosen_period_is_marked_and_focus_does_not_scroll_the_map(app):
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    app.page.click('#isi-donemler [data-deger="1a"]')
    app.page.wait_for_timeout(300)  # renk geçişi 180 ms
    assert pressed(app, "isi-donemler") == "1a" and look(app, "1a") != look(app, "1y")
    app.page.evaluate("() => [...document.querySelectorAll('.isi-kutu')].at(-1).focus()")
    assert app.page.evaluate("() => document.getElementById('isi-kutular').scrollTop") == 0


def test_failed_part_does_not_stop_the_rest(app):
    """İlk parça gelmezse ikinci parça yine istenir; durum satırı "Yükleniyor"da kalmaz, Yenile eksikleri getirir."""
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    asked = []

    def answer(route):
        asked.append(route.request.url)
        if len(asked) == 1:
            route.fulfill(status=500, json={"detail": "deneme hatası"})
        else:
            route.continue_()

    app.page.route("**/api/heatmap?*", answer)
    app.page.click('#isi-ulkeler [data-deger="us"]')
    wait_loaded(app)
    app.page.click('#isi-donemler [data-deger="1a"]')
    text = app.page.inner_text("#isi-ozet")
    assert len(asked) == 2 and "Yükleniyor" not in text and "hissenin verisi alınamadı" in text
    assert set(boxes(app)) == members("NASDAQ100")
    app.page.click("#isi-yenile")
    wait_loaded(app)
    assert "1 hissenin verisi alınamadı" in app.page.inner_text("#isi-ozet")
    app.problems.clear()  # beklenen 500


def test_missing_data_access_is_explained_on_the_map(app):
    """G-1273: hazır veri gelmiyorsa harita nedenini söyler (giriş yok / onay bekliyor); erişim varsa susar."""
    access = {"anahtar": False, "onay": False}
    app.page.route("**/api/veri-guncelleme", lambda route: route.fulfill(json={
        "sembol_sayisi": 0, "son_guncelleme": None, "is": {"calisiyor": False}, "paket": access}))
    app.open()
    app.open_market("isi-haritasi")
    wait_loaded(app)
    app.page.wait_for_selector("#isi-erisim", state="visible")
    assert "giriş yap" in app.page.inner_text("#isi-erisim")
    app.page.click("#isi-erisim button")
    app.page.wait_for_selector("#hesap-eposta", state="visible")
    access.update(onay=True)
    app.page.keyboard.press("Escape")  # pencere kapanınca harita yeniden okunur
    app.page.wait_for_function("() => document.getElementById('isi-erisim').innerText.includes('onay')")
    assert app.page.locator("#isi-erisim button").count() == 0
    access.update(anahtar=True, onay=False)
    app.page.click("#isi-yenile")
    app.page.wait_for_selector("#isi-erisim", state="hidden")
    assert app.problems == []


def test_map_waits_while_the_ready_data_downloads(app):
    """G-1273: ilk paket inerken hisseler istenmez; bitince harita kendiliğinden dolar."""
    pack = {"anahtar": True, "onay": False, "ilk_inis": 45_000_000}
    asked = []
    app.page.route("**/api/veri-guncelleme", lambda route: route.fulfill(json={
        "sembol_sayisi": 0, "son_guncelleme": None, "is": {"calisiyor": False}, "paket": pack}))
    app.page.on("request", lambda request: asked.append(request.url) if "/api/heatmap" in request.url else None)
    app.open()
    app.open_market("isi-haritasi")
    app.page.wait_for_function("() => document.getElementById('isi-ozet').innerText.includes('45 MB')")
    assert asked == []
    pack.update(ilk_inis=None)
    wait_loaded(app)
    assert asked and app.page.is_hidden("#isi-erisim")
    assert app.problems == []
