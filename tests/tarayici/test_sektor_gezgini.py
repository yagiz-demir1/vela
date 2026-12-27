"""G-380, G-1910: Sektör gezgini (Piyasa bakışı → Sektör gezgini). Gerçek sembol listesiyle: ülke → endeks → sektör → şirket."""

import pytest

from vela.data.explorer import explorer_tree
from vela.data.symbols import load_symbols

OPEN = "#gezgin-sektorler .gezgin-sirketleri:not([inert]) [data-sembol]"
FLAT = "#gezgin-sirketler [data-sembol]"


def rows(app, where=FLAT):
    return app.page.eval_on_selector_all(where, "rs => rs.map(r => r.dataset.sembol)")


def open_explorer(app):
    app.open()
    app.open_market("gezgin")
    app.page.wait_for_selector("#gezgin-ulkeler [data-ulke]")


def count(app, selector):
    return int(app.page.inner_text(f"{selector} .sayi"))


def test_country_index_sector_company_and_open_chart(app):
    open_explorer(app)
    assert app.page.is_hidden("#grafik")
    assert app.page.get_attribute('#gezgin-ulkeler [data-ulke="tr"]', "aria-pressed") == "true"
    catalog = load_symbols()
    total = int(((catalog["asset_class"] == "hisse") & (catalog["exchange"] == "BIST")).sum())
    assert total > 100  # bugünkü 100 üye ve endeksten çıkmış hisseler (G-995; ABD ve Almanya'daki gibi)
    assert app.page.inner_text('#gezgin-ulkeler [data-ulke="tr"] strong') == str(total)
    assert count(app, "#gezgin-sirket-gorunumu") == total
    assert "Endeksler" in app.page.inner_text(".gezgin-suzgec")  # endeks satırının adı yazar

    # BIST 30, BIST 100'ün alt endeksi: hemen ardında, işaretli.
    order = app.page.eval_on_selector_all("#gezgin-endeksler [data-endeks]", "rs => rs.map(r => r.dataset.endeks)")
    assert order[:2] == ["BIST100", "BIST30"]
    assert app.page.locator("#gezgin-endeksler .alt [data-endeks]").evaluate_all(
        "rs => rs.map(r => r.dataset.endeks)") == ["BIST30"]

    # Endeks süzer; yeniden basınca süzgeç kalkar ("Hepsi" düğmesi yok).
    app.page.click('#gezgin-endeksler [data-endeks="BIST100"]')
    assert count(app, "#gezgin-sirket-gorunumu") == 100
    app.page.click('#gezgin-endeksler [data-endeks="BIST100"]')
    assert count(app, "#gezgin-sirket-gorunumu") == total

    app.page.click('#gezgin-endeksler [data-endeks="BIST30"]')
    assert count(app, "#gezgin-sirket-gorunumu") == 30
    banks = app.page.locator('#gezgin-sektorler [data-sektor="Banka"]')
    members = int(banks.locator(".sayi").inner_text())
    assert 0 < members < 8  # BIST 100'de 8 banka; BIST 30'da daha az
    assert app.page.locator('#gezgin-sektorler .gezgin-grafik[data-sembol="XBANK.IS"]').count() == 1  # sektör endeksi grafiği
    banks.click()
    assert len(rows(app, OPEN)) == members
    assert banks.get_attribute("aria-expanded") == "true"

    # Ülke değişince endeks ve sektör sıfırlanır; ABD'de NASDAQ ve NYSE birlikte. Üye listesi olmayan endeks (Dow
    # Jones) sadece grafik; S&P 500 üye listesi (#338) gelince üyeli endeks ve S&P 100 onun alt endeksi.
    app.page.click('#gezgin-ulkeler [data-ulke="us"]')
    assert rows(app, OPEN) == []
    assert app.page.locator('#gezgin-endeksler [aria-pressed="true"]').count() == 0
    assert app.page.locator('#gezgin-endeksler .gezgin-yalniz-grafik[data-sembol="^DJI"]').count() == 1
    assert app.page.locator('#gezgin-endeksler .gezgin-grafik[data-sembol="^GSPC"]').count() == 1
    assert app.page.locator('#gezgin-endeksler .alt [data-endeks="SP100"]').count() == 1
    app.page.fill("#gezgin-ara", "micro")
    assert "MSFT" in rows(app)

    # Seçim saklanır; satır grafiği açar.
    saved = app.page.evaluate("() => JSON.parse(localStorage.getItem('vela.gezgin'))")
    assert saved == {"country": "us", "index": "", "sector": "", "view": "sektor"}
    app.page.click('#gezgin-sirketler [data-sembol="MSFT"]')
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "MSFT" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_sector_slides_open_and_only_one_stays_open(app):
    open_explorer(app)
    app.page.click('#gezgin-sektorler [data-sektor="Banka"]')
    banks = rows(app, OPEN)
    assert "AKBNK.IS" in banks
    app.page.click('#gezgin-sektorler [data-sektor="Enerji"]')
    energy = rows(app, OPEN)
    assert energy and not set(energy) & set(banks)
    app.page.wait_for_function("() => document.querySelectorAll('.gezgin-sirketleri').length === 1")
    app.page.click('#gezgin-sektorler [data-sektor="Enerji"]')
    app.page.wait_for_function("() => document.querySelectorAll('.gezgin-sirketleri').length === 0")
    assert app.page.locator('#gezgin-sektorler [aria-expanded="true"]').count() == 0
    # Çabuk çift basış: kapanan kutu kalkmadan yeniden açılan sektörde tek kutu kalır.
    for _ in range(3):
        app.page.click('#gezgin-sektorler [data-sektor="Banka"]')
    app.page.wait_for_function("() => document.querySelectorAll('.gezgin-sirketleri').length === 1")
    assert rows(app, OPEN) == banks
    assert app.problems == []


def test_every_company_is_a_dot_coloured_by_its_narrowest_index(app):
    open_explorer(app)
    turkey = next(c for c in explorer_tree()["countries"] if c["key"] == "tr")
    banks = [c["indices"] for c in turkey["companies"] if c["sector"] == "Banka"]
    expected = {"BIST30": sum("BIST30" in i for i in banks),
                "BIST100": sum("BIST100" in i and "BIST30" not in i for i in banks), "yok": sum(not i for i in banks)}
    colour = "s => getComputedStyle(document.querySelector(s)).backgroundColor"
    by_index = {key: app.page.evaluate(colour, f'#gezgin-endeksler [data-endeks="{key}"] .tur-noktasi')
                for key in ("BIST100", "BIST30")}
    assert by_index["BIST100"] != by_index["BIST30"]
    dots = app.page.eval_on_selector_all('[data-sektor="Banka"] .gezgin-serit i',
                                         "ds => ds.map(d => d.classList.contains('bos') ? 'yok' : getComputedStyle(d).backgroundColor)")
    assert {key: dots.count(by_index.get(key, "yok")) for key in expected} == expected
    # Açılan şirkette bütün endeksleri: Akbank iki noktalı, adları üzerine gelince görünür.
    app.page.click('#gezgin-sektorler [data-sektor="Banka"]')
    marks = app.page.locator(f'{OPEN.replace("[data-sembol]", "")}[data-sembol="AKBNK.IS"] .gezgin-uyelik')
    assert marks.locator("i").count() == 2
    assert marks.get_attribute("title") == "BIST 30, BIST 100"


def test_flat_list_and_search_show_the_sector(app):
    open_explorer(app)
    app.page.click("#gezgin-sirket-gorunumu")
    assert len(rows(app)) == count(app, "#gezgin-sirket-gorunumu") > 100
    assert app.page.is_hidden("#gezgin-sektorler")
    assert "Banka" in app.page.inner_text('#gezgin-sirketler [data-sembol="AKBNK.IS"]')
    app.page.click("#gezgin-sektor-gorunumu")
    assert app.page.is_visible("#gezgin-sektorler")
    # Arama her görünümde düz listeyi açar; silinince önceki görünüm döner.
    app.page.fill("#gezgin-ara", "GARAN")
    assert "GARAN.IS" in rows(app) and app.page.is_hidden("#gezgin-sektorler")
    app.page.fill("#gezgin-ara", "böyle şirket yok")
    assert app.page.inner_text("#gezgin-sirketler") == "Bu seçimde şirket yok."
    app.page.fill("#gezgin-ara", "")
    assert app.page.is_visible("#gezgin-sektorler")
    assert app.problems == []


def test_index_chart_button_opens_index(app):
    open_explorer(app)
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.click('#gezgin-endeksler .gezgin-grafik[data-sembol="XU100.IS"]')
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "XU100" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_selection_is_restored_after_reload(app):
    """Seçilen ülke, endeks ve sektör sayfa yeniden açılınca geri gelir; ülke değişince arama temizlenir."""
    open_explorer(app)
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.fill("#gezgin-ara", "garan")
    app.page.click('#gezgin-ulkeler [data-ulke="de"]')
    assert app.page.input_value("#gezgin-ara") == ""
    german = int(app.page.inner_text('#gezgin-ulkeler [data-ulke="de"] strong'))
    assert german >= 90 and count(app, "#gezgin-sirket-gorunumu") == german  # sembol listesi büyüdükçe değişir (11.12: 96)
    app.page.click('#gezgin-endeksler [data-endeks="DAX40"]')
    app.page.click('#gezgin-sektorler [data-sektor="Otomotiv"]')
    app.page.reload()
    app.wait_until_ready()
    app.open_market("gezgin")
    app.page.wait_for_selector('#gezgin-ulkeler [data-ulke="de"][aria-pressed="true"]')
    assert app.page.get_attribute('#gezgin-endeksler [data-endeks="DAX40"]', "aria-pressed") == "true"
    assert app.page.get_attribute('#gezgin-sektorler [data-sektor="Otomotiv"]', "aria-expanded") == "true"
    assert rows(app, OPEN)
    assert app.problems == []


def test_keyboard_on_chart_button_opens_the_chart(app):
    """Endeks satırındaki grafik düğmesinde Enter endeksi seçmez, grafiği açar."""
    open_explorer(app)
    app.page.click('#gezgin-ulkeler [data-ulke="tr"]')
    app.page.focus('#gezgin-endeksler .gezgin-grafik[data-sembol="XU030.IS"]')
    app.page.keyboard.press("Enter")
    app.page.wait_for_selector("#gezgin", state="hidden")
    app.wait_until_ready()
    assert "XU030" in app.page.evaluate("() => location.hash")
    assert app.problems == []


def test_keyboard_focus_stays_on_the_pressed_button(app):
    open_explorer(app)
    for selector in ('#gezgin-ulkeler [data-ulke="us"]', '#gezgin-endeksler [data-endeks="SP100"]'):
        app.page.focus(selector)
        app.page.keyboard.press("Enter")
        assert app.page.evaluate("s => document.activeElement === document.querySelector(s)", selector)


@pytest.mark.parametrize("size", [(1920, 940), (1280, 640), (700, 800), (390, 800)])
def test_page_scrolls_to_the_last_company_without_sideways_scroll(app, size):
    app.page.set_viewport_size({"width": size[0], "height": size[1]})
    open_explorer(app)
    app.page.click('#gezgin-ulkeler [data-ulke="us"]')
    app.page.click("#gezgin-sirket-gorunumu")
    last = app.page.locator(FLAT).last
    last.scroll_into_view_if_needed()
    hit = """r => { const k = r.getBoundingClientRect(), alt = document.elementFromPoint(k.left + 20, k.bottom - 4);
             const s = document.getElementById('gezgin-kaydirma'); return [r.contains(alt), s.scrollWidth <= s.clientWidth]; }"""
    assert last.evaluate(hit) == [True, True]
