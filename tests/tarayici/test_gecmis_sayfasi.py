"""G-117: sonuç geçmişi sayfası (testler kendiliğinden kaydedilir; karşılaştırma, kodu açma, silme)."""

import re

ROWS = "#gecmis-tablosu tbody tr[data-id]"
SUMMARY = "#gecmis-tablosu .gecmis-ozeti"
SECOND = ('@strateji(ad="Dip alımı", parametreler={"n": 14})\ndef d(f, g, p):\n'
          '    return g.rsi(p.n) < 40, g.rsi(p.n) > 60\n')


def clear_history(app):
    """Sunucu bütün tarayıcı testlerinde ortak: önceki testlerin kayıtları silinir. Atölye denemeleri (G-1190)
    silinemez; başka testlerden kalanlar bu sayfanın listesinden ayıklanır (onların kendi testi aşağıda)."""
    def without_workshop(route):
        rows = route.fetch().json()
        route.fulfill(json=[row for row in rows if row["kind"] not in ("atolye", "parametre")])

    app.page.route("**/api/history", without_workshop)
    app.page.evaluate("""async () => {
      const rows = await (await fetch('/api/history?limit=1000')).json();
      for (const row of rows) if (Number.isInteger(row.id)) await fetch(`/api/history/${row.id}`, { method: 'DELETE' });
    }""")


def run_test(app, code=None):
    if code is not None:
        app.page.fill("#strateji-kodu", code)
    app.page.click("#strateji-test-et")
    app._wait("() => document.getElementById('strateji-durum').dataset.durum === 'tamam'", None, 60_000,
              "Strateji testi bitmedi")
    app.page.evaluate("() => { document.getElementById('strateji-durum').dataset.durum = 'bos'; }")


def open_history(app, count):
    app.open_workshop("gecmis")
    app.page.wait_for_selector("#gecmis", state="visible")
    app._wait("(n) => document.querySelectorAll('#gecmis-tablosu tbody tr[data-id]').length === n", count, 10_000,
              f"Geçmişte {count} kayıt görünmedi")


def test_tests_are_recorded_and_can_be_compared(app):
    app.open()
    clear_history(app)
    app.open_workshop("gecmis")
    app.page.wait_for_function("() => document.getElementById('gecmis-tablosu').innerText.includes('Henüz kayıt yok')")
    assert app.page.is_disabled("#gecmis-karsilastir")
    app.page.click("#sayfa-anasayfa")

    run_test(app)
    run_test(app, SECOND)
    open_history(app, 2)
    first = app.page.locator(ROWS).nth(0)
    assert "Dip alımı" in first.inner_text()  # en yeni üstte
    assert first.locator(".tur-noktasi").get_attribute("title") == "Tek sembol"  # G-1850: tür adın önündeki nokta
    assert "Ortalama kesişimi" in app.page.locator(ROWS).nth(1).inner_text()

    app.page.locator(f"{ROWS} input[type=checkbox]").nth(0).check()  # G-1262: satır ayrıntıyı açar, kutu seçer
    assert app.page.is_disabled("#gecmis-karsilastir")
    app.page.locator(f"{ROWS} input[type=checkbox]").nth(1).check()
    assert app.page.inner_text("#gecmis-karsilastir") == "Karşılaştır (2)"
    app.page.click("#gecmis-karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablosu")
    headers = app.page.locator("#karsilastirma-tablosu tbody th").all_text_contents()  # G-1850: ölçüler solda, kayıtlar yan yana
    assert any(name.startswith("Deflated Sharpe") for name in headers) and "Fark" in headers and "Varsayımlar" in headers
    assert "Reel" in headers and "Al-tut reel" in headers
    names = app.page.locator("#karsilastirma-tablosu thead th[data-id]")
    params = app.page.locator('#karsilastirma-tablosu tr:has(th:text-is("Parametreler")) td')
    assert names.count() == 2 and "Dip alımı" in names.nth(0).inner_text() and "n=14" in params.nth(0).inner_text()
    assumptions = app.page.locator('#karsilastirma-tablosu tr:has(th:text-is("Varsayımlar")) td')
    assert "aynı gün kapanışı" in assumptions.nth(1).inner_text()  # ekranın varsayılanı (06.12)
    # Deneme sayısı sunucudaki bütün denemeleri sayar (tarayıcı testleri aynı sunucuyu paylaşır): en az bu ikisi.
    count = re.search(r"deneme sayısı \((\d+)\)", app.page.text_content("#gecmis-karsilastirma"))  # "?" ipucunda
    assert count and int(count.group(1)) >= 2
    app.page.click("#karsilastirma-kapat")
    assert app.page.is_hidden("#gecmis-karsilastirma")
    assert app.problems == []


def test_open_code_and_delete(app):
    app.open()
    clear_history(app)
    run_test(app, SECOND)
    app.page.fill("#strateji-kodu", "# başka bir şey")
    open_history(app, 1)
    app.page.click(f"{ROWS} .satir-adi")  # G-1820: düğmeler satırın özetinde
    app.page.click(f'{SUMMARY} button[data-islem="ac"]')
    app.page.wait_for_selector("#gecmis", state="hidden")
    assert app.page.input_value("#strateji-kodu") == SECOND  # kayıttaki kod editöre geldi, grafiğe dönüldü

    open_history(app, 1)
    delete = f'{SUMMARY} button[data-islem="sil"]'
    app.page.click(delete)
    assert app.page.inner_text(delete) == "Emin misin?" and app.page.locator(ROWS).count() == 1
    app.page.click(delete)
    app.page.wait_for_function("() => document.getElementById('gecmis-tablosu').innerText.includes('Henüz kayıt yok')")
    app.page.go_back()  # geri tuşu grafiğe döner (G-106)
    app.page.wait_for_selector("#gecmis", state="hidden")
    assert app.problems == []


def test_workshop_trial_is_listed_and_opens_its_report(app):
    """G-1190: atölye denemesi geçmişte görünür; özetindeki "Raporu aç" o adayın raporunu, "Atölyede aç"
    adayı Geriye dönük testte açar."""
    app.open()
    made = app.page.evaluate("""async () => {
      const body = { request: '', universe: 'BIST30', budget: 1, cost_bps: 10, source: 'kendi',
        code: document.getElementById('strateji-kodu').value };
      const started = await (await fetch('/api/research/start', { method: 'POST',
        headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
      for (let i = 0; i < 300; i += 1) {
        const rows = await (await fetch('/api/history?kind=atolye')).json();
        const mine = rows.find((row) => row.session_id === started.session_id);
        if (mine) return mine;
        await new Promise((done) => setTimeout(done, 200));
      }
      return null;
    }""")
    assert made, "Atölye denemesi geçmiş listesine gelmedi"
    app.open_workshop("gecmis")
    row = f"#gecmis-tablosu tbody tr[data-aday='{made['candidate_id']}']"
    app.page.wait_for_function("() => !document.getElementById('gecmis-tablosu').innerText.includes('Yükleniyor')")
    weak = app.page.locator("#gecmis-tablosu tbody tr[data-aday]", has_text="zayıf").count()
    assert weak == 0 and not app.page.is_checked("#gecmis-zayiflar")  # G-1200: zayıflar varsayılan olarak gizli
    if not made["promising"]:
        assert app.page.locator(row).count() == 0
    app.page.check("#gecmis-zayiflar")
    app.page.wait_for_selector(row)
    assert ("umut veren" if made["promising"] else "zayıf") in app.page.inner_text(row)
    assert app.page.is_hidden("#gecmis-yer")  # kayıt dosyası 500 MB'ın altında: uyarı yok
    assert app.page.get_attribute(f"{row} .tur-noktasi", "title") == "Atölye" and app.page.locator(f"{row} input[type=checkbox]").count() == 0
    app.page.click(f"{row} .satir-adi")
    app.page.click(f"{SUMMARY} button[data-islem=rapor]")
    app.page.click(".rapor-penceresi button[data-islem=atolyede-ac]")
    app.page.wait_for_selector("#arastirma", state="visible")
    app._wait("(id) => document.querySelector(`#aday-tablosu tr[data-aday='${id}']`)?.classList.contains('acik')",
              made["candidate_id"], 15_000, "Adayın raporu açılmadı")


def test_narrow_window_can_scroll_to_the_action_buttons(app):
    """G-1204: 1600 pikselden dar pencerede "Kodu aç" ve "Sil" çerçevenin dışında kalıp kesiliyordu."""
    app.open()
    clear_history(app)
    run_test(app)
    app.page.set_viewport_size({"width": 900, "height": 800})
    open_history(app, 1)
    frame = app.page.locator("#gecmis .tablo-cercevesi")
    assert frame.evaluate("el => getComputedStyle(el).overflowX") == "auto"
    app.page.click(f"{ROWS} .satir-adi")  # G-1820: düğmeler özette; tablo kaymadan görünen genişliğe sığar
    app.page.wait_for_selector(f"{SUMMARY} button[data-islem=ac]")
    for action in ("ac", "sil", "rapor"):
        box = app.page.locator(f"{SUMMARY} button[data-islem={action}]").bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 900, action


def test_result_made_with_corrected_data_is_marked(app):
    """G-2124: damgasız BIST kaydı "eski veri" işaretini, nedenini özetinde taşır; damgalı kayıtta işaret yok."""
    app.open()
    clear_history(app)
    run_test(app)

    def older(call):
        rows = call.fetch().json()
        rows[0].pop("app_version")
        rows[0]["validity"] = {"state": "eski", "reasons": ["08.02.2023 BIST seansı iptal edilmişti, artık hesaba girmiyor."]}
        call.fulfill(json=rows)

    open_history(app, 1)
    name = f"{ROWS} .strateji-adi"
    assert "eski veri" not in app.page.inner_text(name)
    app.page.click("#sayfa-anasayfa")
    app.page.route("**/api/history*", older)
    open_history(app, 1)
    app.page.wait_for_selector(f"{name} small.uyari")
    assert app.page.inner_text(f"{name} small.uyari") == "eski veri"
    app.page.locator(ROWS).first.click(position={"x": 300, "y": 8})
    app.page.wait_for_selector("#gecmis-tablosu .gecmis-ozeti .duzelen-veri")
    assert app.page.inner_text("#gecmis-tablosu .duzelen-veri").startswith("08.02.2023")
