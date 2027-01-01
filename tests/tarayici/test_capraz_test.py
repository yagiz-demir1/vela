"""Çapraz test sayfası (G-540, Yağız 12.12): fikir başka listelerde de al-tut'u yeniyor mu?"""

import re

from test_arastirma import SUMMARY, open_research, run_research, select_row
from test_arastirma_kaynak import zero_rates  # noqa: F401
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
    names = app.page.locator("#test-sekmeleri button").all_text_contents()
    # G-830 (Yağız 19.12): Parametre arama, Strateji fikirleri ile Çapraz test arasında
    assert names.index("Çapraz test") == names.index("Parametre arama") + 1 == names.index("Geriye dönük test") + 2
    app.open_workshop("capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    app._wait("() => document.querySelectorAll('#capraz-strateji option').length > 0", None, 10_000, "Seçenek yok")
    assert not app.page.is_visible("#grafik")  # tam sayfa: grafik ve strateji paneli gizli
    assert app.page.input_value("#capraz-strateji") == "editor"
    assert app.problems == []


def test_idea_goes_to_cross_test_and_discovery_symbols_are_not_counted(app):
    open_research(app)
    run_research(app)  # Emtia evreninde
    select_row(app, "Ortalama üstü")
    app.page.click(f"{SUMMARY} [data-islem=capraz]")
    app.page.wait_for_selector("#capraz", state="visible")
    app._wait("() => document.getElementById('capraz-strateji').value === 'secilen'", None, 10_000, "Aday seçilmedi")
    assert "Ortalama üstü" in app.page.inner_text("#capraz-strateji option:checked")
    assert "Emtia listesinde bulundu" in app.page.text_content("#capraz-kesif")

    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and request.url.endswith("/api/strategy/batch") else None)
    choose_lists(app, {"BIST30", "Emtia"})
    run(app)
    assert app.page.get_attribute("#capraz-durum", "data-durum") == "tamam", app.page.inner_text("#capraz-durum")
    assert sorted(body["universe"] for body in bodies) == ["BIST30", "Emtia"]
    assert all(body["cross"] and "Ortalama üstü" in body["code"] and body["discovery"] for body in bodies)

    figures = app.page.locator("#capraz-rakamlar .buyuk-rakam")
    assert figures.count() == 2 and app.page.locator("#capraz-ozet tbody tr").count() == 2
    bist = figures.filter(has_text="BIST30").inner_text()
    counted = int(re.search(r"\d+ / (\d+)", bist).group(1))  # yenen / sayılan sembol
    assert counted > 30  # bugünkü 30 üye ve veri aralığında endekste olmuş eski üyeler (G-995)
    emtia = figures.filter(has_text="Emtia").inner_text()
    assert "Az sembol" in emtia  # bütün semboller keşif evreni: sayıma girmez
    notes = app.page.text_content("#capraz-notlar")
    assert "fikrin daha önce denendiği" in notes and "aynı riskteki al-tut" in notes
    app.page.click("#capraz-sekmeleri [data-liste=Emtia]")
    outcomes = "nodes => nodes.map(n => n.title)"
    assert set(app.page.eval_on_selector_all("#capraz-semboller tbody .tur-noktasi", outcomes)) == {"Keşif sembolü"}
    app.page.click("#capraz-sekmeleri [data-liste=BIST30]")
    assert set(app.page.eval_on_selector_all("#capraz-semboller tbody .tur-noktasi", outcomes)) <= {"Yendi", "Yenemedi"}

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
    assert "fikrin daha önce denendiği 1 sembol" in app.page.text_content("#capraz-notlar")
    assert app.problems == []


def test_english_cross_test_shows_no_turkish_text(app):
    open_in(app, "en")
    app.open_workshop("capraz")
    app.page.wait_for_selector("#capraz", state="visible")
    choose_lists(app, {"BIST30"})
    run(app)
    app.page.wait_for_selector("#capraz-rakamlar .karar")
    assert turkish_leftovers(app) == []
    assert app.problems == []


GAP = '@strateji(ad="Açılışta alan", zaman="gun_ici")\ndef al(f, g, p):\n    return f.open < f.dun.close\n'
LAYERED = ('@strateji(ad="Katmanlı trend", parametreler={"n": 50})\ndef al(f, g, p):\n'
           '    trend = f.close > g.sma(p.n)\n    return [spot(trend.astype(float)), vadeli(0.5 * trend)]\n')


def save_strategies(app, *codes):
    app.page.evaluate("""async (codes) => { for (const code of codes) await fetch('/api/strategies', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code, overwrite: true }) }); }""", list(codes))


def sent_tests(app):
    """Bundan sonra başlatılan toplu/çapraz testlerin listesi."""
    sent = []
    app.page.on("request", lambda request: sent.append(request.post_data_json["universe"])
                if request.url.endswith("/api/strategy/batch") else None)
    return sent


def test_unmeasurable_strategy_is_refused_before_any_list_is_tried(app):
    """G-1700: tek mesaj, pasif düğme, boş tablo yok; başka strateji seçilince sayfa eski haline döner."""
    app.open()
    save_strategies(app, GAP)
    sent = sent_tests(app)
    app.open_workshop("capraz")
    app.page.wait_for_selector('#capraz-strateji option[value="kayit:acilista-alan"]', state="attached")
    app.page.select_option("#capraz-strateji", "kayit:acilista-alan")
    app._wait("() => document.getElementById('capraz-durum').dataset.durum === 'uyari'", None, 10_000, "Uyarı gelmedi")
    assert "burada ölçülemez" in app.page.inner_text("#capraz-durum")
    assert app.page.is_disabled("#capraz-baslat") and app.page.is_hidden("#capraz-ozet") and app.page.is_hidden("#capraz-semboller")
    app.page.select_option("#capraz-strateji", "editor")
    app.page.wait_for_selector("#capraz-sonuclar", state="visible")
    assert app.page.is_enabled("#capraz-baslat") and app.page.inner_text("#capraz-durum") == ""
    assert sent == [] and app.problems == []


def test_choosing_an_unmeasurable_strategy_during_a_test_keeps_its_results(app):
    app.open()
    save_strategies(app, GAP)
    app.open_workshop("capraz")
    app.page.wait_for_selector('#capraz-strateji option[value="kayit:acilista-alan"]', state="attached")
    choose_lists(app, {"Emtia"})
    held = []
    app.page.route("**/api/strategy/batch", lambda route: held.append(route))
    app.page.click("#capraz-baslat")
    app._wait("() => document.getElementById('capraz-durum').dataset.durum === 'calisiyor'", None, 10_000, "Test başlamadı")
    with app.page.expect_response("**/api/strategy/support"):
        app.page.select_option("#capraz-strateji", "kayit:acilista-alan")
    assert held
    held[0].continue_()
    app._wait("() => ['tamam', 'hata'].includes(document.getElementById('capraz-durum').dataset.durum)", None, TIMEOUT, "Test bitmedi")
    assert "1/1 liste test edildi" in app.page.inner_text("#capraz-durum")
    assert app.page.is_visible("#capraz-ozet") and app.page.is_enabled("#capraz-baslat")
    app.page.click("#capraz-baslat")
    app._wait("() => document.getElementById('capraz-durum').textContent.includes('burada ölçülemez')", None, 10_000, "Uyarı gelmedi")
    assert app.page.is_disabled("#capraz-baslat") and len(held) == 1 and app.problems == []


def test_layered_strategy_is_really_measured(app, zero_rates):
    """G-1701: katmanlı strateji her listede ölçülür; hüküm ve sembol satırları dolar."""
    app.open()
    save_strategies(app, LAYERED)
    app.open_workshop("capraz")
    app.page.wait_for_selector('#capraz-strateji option[value="kayit:katmanli-trend"]', state="attached")
    app.page.select_option("#capraz-strateji", "kayit:katmanli-trend")
    choose_lists(app, {"Emtia"})
    run(app)
    assert app.page.get_attribute("#capraz-durum", "data-durum") == "tamam", app.page.inner_text("#capraz-ozet")
    assert app.page.locator("#capraz-rakamlar .karar").count() == 1
    assert app.page.locator("#capraz-semboller tbody tr.tiklanir").count() >= 5
    assert app.problems == []


def test_english_refusal_has_no_turkish_text(app):
    open_in(app, "en")
    save_strategies(app, GAP)
    app.open_workshop("capraz")
    app.page.wait_for_selector('#capraz-strateji option[value="kayit:acilista-alan"]', state="attached")
    app.page.select_option("#capraz-strateji", "kayit:acilista-alan")
    app._wait("() => document.getElementById('capraz-durum').textContent.includes('cannot be measured here')", None, 10_000,
              "İngilizce uyarı gelmedi")
    assert turkish_leftovers(app) == []
    assert app.problems == []


def test_list_comparison_names_the_unmeasurable_strategy_before_testing(app):
    app.open()
    save_strategies(app, GAP)
    sent = sent_tests(app)
    app.page.evaluate("() => document.getElementById('toplu-karsilastir').click()")
    app.page.wait_for_selector("#karsilastir-penceresi", state="visible")
    for box in app.page.locator("#karsilastir-secenekleri input").all():
        box.set_checked(box.get_attribute("value") in ("editor", "kayitli:acilista-alan"))
    app.page.evaluate("""() => { const list = document.getElementById('toplu-evren');
        if (!list.value) { list.append(new Option('Emtia', 'Emtia')); list.value = 'Emtia'; }
        document.getElementById('karsilastir-formu').requestSubmit(); }""")
    app._wait("() => document.getElementById('karsilastir-hata').textContent !== ''", None, 10_000, "Uyarı gelmedi")
    assert re.match(r"2\. strateji: .*burada ölçülemez", app.page.inner_text("#karsilastir-hata"))
    assert app.page.is_visible("#karsilastir-penceresi") and sent == [] and app.problems == []


def test_cost_box_shows_the_cost_that_is_used(app):
    """G-2245: maliyet piyasaya göreyken kullanılmayan "10 bps" görünmez; sabit maliyette kutu açılır."""
    for page in ("parametre", "capraz"):
        app.open()
        app.open_workshop(page)
        box = f"#{page}-maliyet"
        app.page.wait_for_selector(f"label:has({box})")
        assert app.page.is_disabled(box) and app.page.is_hidden(box)
        assert "piyasaya göre" in app.page.inner_text(f"label:has({box})")
        app.page.click(f"#{page}-varsayimlar")
        app.page.select_option("#varsayim-maliyet", "fixed")
        app.page.click("#varsayim-tamam")
        assert app.page.is_enabled(box) and "bps" in app.page.inner_text(f"label:has({box})")
        app.page.click(f"#{page}-varsayimlar")
        app.page.select_option("#varsayim-maliyet", "market")
        app.page.click("#varsayim-tamam")
    assert app.problems == []
