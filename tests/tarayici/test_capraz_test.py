"""Çapraz test sayfası (G-540, Yağız 12.12): fikir başka listelerde de al-tut'u yeniyor mu?"""

import re

from test_arastirma import open_research, run_research, select_row
from test_dil import open_in, turkish_leftovers

TIMEOUT = 180_000


def choose_lists(app, names):
    app._wait("() => document.querySelectorAll('#capraz-listeler input').length > 0", None, 10_000, "Listeler gelmedi")
    for box in app.page.locator("#capraz-listeler input").all():
        box.set_checked(box.get_attribute("value") in names)


def run(app):
    app.page.click("#capraz-baslat")
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('capraz-durum').dataset.durum)", None, TIMEOUT,
              "Çapraz test bitmedi")


def test_cross_test_tab_sits_right_of_strategy_ideas(app):
    app.open()
    app.page.click("#sayfa-atolye")
    names = app.page.locator("#atolye-sekmeleri button").all_text_contents()
    # G-830 (Yağız 19.12): Parametre arama, Strateji fikirleri ile Çapraz test arasında
    assert names.index("Çapraz test") == names.index("Parametre arama") + 1 == names.index("Geriye dönük test") + 2
    app.open_workshop("capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    app._wait("() => document.querySelectorAll('#capraz-strateji option').length > 0", None, 10_000, "Seçenek yok")
    assert not app.page.is_visible("#grafik")  # tam sayfa: grafik ve strateji paneli gizli
    assert app.page.input_value("#capraz-strateji") == "editor"
    assert "geliştirme dönemi" in app.page.inner_text("#capraz .arastirma-ust")
    assert app.problems == []


def test_idea_goes_to_cross_test_and_discovery_symbols_are_not_counted(app):
    open_research(app)
    run_research(app)  # sahte model, Emtia evreninde
    select_row(app, "Ortalama üstü")
    app.page.click("#capraza-gonder")
    app.page.wait_for_selector("#capraz", state="visible")
    app._wait("() => document.getElementById('capraz-strateji').value === 'secilen'", None, 10_000, "Aday seçilmedi")
    assert "Ortalama üstü" in app.page.inner_text("#capraz-strateji option:checked")
    assert "Emtia listesinde bulundu" in app.page.inner_text("#capraz-kesif")

    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/batch") else None)
    choose_lists(app, {"BIST30", "Emtia"})
    run(app)
    assert app.page.get_attribute("#capraz-durum", "data-durum") == "tamam", app.page.inner_text("#capraz-durum")
    assert sorted(body["universe"] for body in bodies) == ["BIST30", "Emtia"]
    assert all(body["cross"] and "Ortalama üstü" in body["code"] and body["discovery"] for body in bodies)

    rows = app.page.locator("#capraz-ozet tbody tr")
    assert rows.count() == 2
    bist = rows.filter(has_text="BIST30").inner_text()
    counted = int(re.search(r"\d+/(\d+)", bist).group(1))  # yenen / sayılan sembol
    assert counted > 30  # bugünkü 30 üye ve veri aralığında endekste olmuş eski üyeler (G-995)
    emtia = rows.filter(has_text="Emtia").inner_text()
    assert "Az sembol" in emtia  # bütün semboller keşif evreni: sayıma girmez
    notes = app.page.inner_text("#capraz-notlar")
    assert "fikrin bulunduğu" in notes and "bağımsız deneme" in notes
    details = app.page.inner_text("#capraz-semboller")
    assert "Keşif sembolü" in details and ("Yendi" in details or "Yenemedi" in details)

    app.page.locator("#capraz-semboller tbody tr").first.click()  # satır grafiği açar
    app.page.wait_for_selector("#grafik", state="visible")
    assert app.problems == []


def test_former_members_seen_in_discovery_are_not_counted(app):
    """G-1032: endeks listesinde denenen eski üyeler kaydedilir ve çapraz testte görülmemiş sayılmaz."""
    app.open()
    app.page.evaluate("""async () => {
        const { withDiscovery } = await import('/static/js/research-saved.js');
        const code = withDiscovery(`@strateji(ad="Eski üyeli fikir")
def hep(fiyat, gosterge, params):
    return fiyat.close > 0, fiyat.close < 0
`, { universe_name: 'DAX40', universe: ['SAP.DE'], former: ['GC=F'] });
        await fetch('/api/strategies', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ code }) });
    }""")
    app.open_workshop("capraz")
    app._wait("() => [...document.querySelectorAll('#capraz-strateji option')].some((o) => o.value === 'kayit:eski-uyeli-fikir')",
              None, 10_000, "Kayıtlı strateji listede yok")
    app.page.select_option("#capraz-strateji", "kayit:eski-uyeli-fikir")
    choose_lists(app, {"Emtia"})
    with app.page.expect_request(lambda request: request.url.endswith("/api/strategy/batch")) as sent:
        run(app)
    assert sent.value.post_data_json["discovery"] == ["SAP.DE", "GC=F"]
    assert "fikrin bulunduğu 1 sembol" in app.page.inner_text("#capraz-notlar")
    assert app.problems == []


def test_english_cross_test_shows_no_turkish_text(app):
    open_in(app, "en")
    app.open_workshop("capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    choose_lists(app, {"BIST30"})
    run(app)
    app.page.wait_for_selector("#capraz-ozet tbody tr td .karar")
    assert turkish_leftovers(app) == []
    assert app.problems == []
