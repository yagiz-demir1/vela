"""G-1260, G-1261: Sonuç geçmişinde sütuna göre sıralama ve kullanıcının kendi favori listeleri."""

import pytest

BODY = "#gecmis-tablosu tbody"
MENU = "#gecmis-liste-menusu"


def record(number, strategy, total, *, day, promising=True, kind="atolye"):
    workshop = kind == "atolye"
    row = {"id": f"atolye-{number}" if workshop else number, "created_at": f"2026-12-{day:02d}T08:41:00+00:00",
           "kind": kind, "strategy": strategy, "target": "DAX40 endeksi (^GDAXI)", "period": "gelistirme",
           "metrics": {"total_return": total, "real_total_return": None, "sharpe": 0.6, "trades": number},
           "benchmark": {"total_return": 18.0, "sharpe": 0.37}, "count": 1}
    return row | ({"session_id": 1, "candidate_id": number, "promising": promising} if workshop else {})


@pytest.fixture
def history(app):
    rows = [record(11, "Yavaş çıkış", 84.6, day=23), record(12, "İvme oylaması", 106.4, day=22),
            record(13, "Zayıf deneme", 0.1, day=21, promising=False), record(14, "Çift tepe", 9.4, day=20),
            record(15, "Tek test", 30.5, day=19, kind="tek"), record(16, "Eski test", 2.5, day=18, kind="tek")]

    def answer(route):
        if route.request.method == "DELETE":
            number = int(route.request.url.rsplit("/", 1)[1])
            rows[:] = [row for row in rows if row["id"] != number]
            route.fulfill(json={"status": "ok"})
        else:
            route.fulfill(json=rows)

    app.page.route("**/api/history", answer)
    app.page.route("**/api/history/1*", answer)
    app.open()
    app.open_workshop("gecmis")
    app.page.wait_for_selector(f"{BODY} tr[data-kayit]")
    return app


def names(app):
    return app.page.locator(f"{BODY} tr[data-kayit] .satir-adi").all_text_contents()


def star(app, strategy):
    return app.page.locator(f"{BODY} tr", has_text=strategy).locator("button[data-islem=favori]")


def new_list(app, name):
    app.page.fill(f"{MENU} input[type=text]", name)
    app.page.press(f"{MENU} input[type=text]", "Enter")
    app.page.wait_for_selector(f'#gecmis-listeleri button[data-liste="{name}"]')


def test_header_sorts_every_row_and_returns_to_newest_first(history):
    app = history
    newest = ["Yavaş çıkış", "İvme oylaması", "Çift tepe", "Tek test", "Eski test"]
    assert names(app) == newest  # zayıf gizli
    head = app.page.locator("#gecmis-tablosu th[data-sirala=getiri]")
    head.click()
    assert names(app) == ["İvme oylaması", "Yavaş çıkış", "Tek test", "Çift tepe", "Eski test"]
    assert head.get_attribute("aria-sort") == "descending"
    app.page.check("#gecmis-zayiflar")  # sıralama sonradan görünen satırları da kapsar
    assert names(app)[-1] == "Zayıf deneme"
    head.press("Enter")  # klavyeyle de çalışır
    assert names(app)[0] == "Zayıf deneme" and head.get_attribute("aria-sort") == "ascending"
    app.page.uncheck("#gecmis-zayiflar")
    head.click()
    assert names(app) == newest and head.get_attribute("aria-sort") is None
    app.page.click("#gecmis-tablosu th[data-sirala=strateji]")
    assert names(app) == ["Çift tepe", "Eski test", "İvme oylaması", "Tek test", "Yavaş çıkış"]
    assert app.problems == []


def test_last_choice_survives_closing_the_page_at_once(history):
    app = history
    app.page.evaluate("""() => { const read = window.velaAyarlariTazele;
        window.velaAyarlariTazele = async (keys) => { await new Promise((done) => setTimeout(done, 400)); return read(keys); }; }""")
    star(app, "Tek test").click()
    app.page.locator(f"{MENU} label", has_text="Favoriler").click()
    app.page.reload()
    app.open_workshop("gecmis")
    app.page.click('#gecmis-listeleri button[data-liste=""]')
    assert names(app) == ["Tek test"]


def test_custom_lists_keep_chosen_records_after_reload(history):
    app = history
    app.page.check("#gecmis-zayiflar")
    star(app, "Zayıf deneme").click()
    assert app.page.is_visible("#gecmis")  # yıldız satırın raporunu açmaz
    new_list(app, "DAX adayları")  # yeni liste, menüsü açık olan kaydı da içine alır
    app.page.keyboard.press("Escape")
    assert app.page.is_hidden(MENU)
    star(app, "Tek test").click()
    app.page.locator(f"{MENU} label", has_text="DAX adayları").click()
    app.page.locator(f"{MENU} label", has_text="Favoriler").click()
    assert star(app, "Tek test").get_attribute("aria-pressed") == "true"

    app.page.reload()
    app.open_workshop("gecmis")
    app.page.click('#gecmis-listeleri button[data-liste="DAX adayları"]')
    assert names(app) == ["Zayıf deneme", "Tek test"]  # zayıflar kapalıyken de listedeki kayıt görünür
    app.page.click("#gecmis-tablosu th[data-sirala=getiri]")
    assert names(app) == ["Tek test", "Zayıf deneme"]
    app.page.click('#gecmis-listeleri button[data-liste=""]')
    assert names(app) == ["Tek test"]
    app.page.click("#gecmis-listeleri button[data-liste=hepsi]")
    assert len(names(app)) == 5
    assert app.problems == []


def test_list_can_be_renamed_and_deleted_without_deleting_records(history):
    app = history
    star(app, "Çift tepe").click()
    new_list(app, "Deneme")
    app.page.keyboard.press("Escape")
    app.page.click('#gecmis-listeleri button[data-liste="Deneme"]')
    app.page.click("#gecmis-liste-adlandir")
    app.page.fill("#gecmis-liste-adi", "Favoriler")
    app.page.press("#gecmis-liste-adi", "Enter")
    assert "Bu adla bir liste var" in app.page.inner_text("#gecmis-durum")
    app.page.fill("#gecmis-liste-adi", "Kısa liste")
    app.page.press("#gecmis-liste-adi", "Enter")
    assert names(app) == ["Çift tepe"]
    assert app.page.get_attribute('#gecmis-listeleri button[data-liste="Kısa liste"]', "aria-pressed") == "true"
    app.page.click("#gecmis-liste-sil")
    assert app.page.locator('#gecmis-listeleri button[data-liste="Kısa liste"]').count() == 1  # önce onay ister
    app.page.click("#gecmis-liste-sil")
    assert app.page.locator('#gecmis-listeleri button[data-liste="Kısa liste"]').count() == 0
    assert len(names(app)) == 5
    app.page.click('#gecmis-listeleri button[data-liste=""]')
    assert "Bu liste boş" in app.page.inner_text(BODY)
    assert app.page.is_hidden("#gecmis-liste-sil")  # hazır liste silinmez
    assert app.problems == []


def test_deleted_record_leaves_lists_and_hidden_selection_is_dropped(history):
    app = history
    star(app, "Tek test").click()
    app.page.locator(f"{MENU} label", has_text="Favoriler").click()
    app.page.keyboard.press("Escape")
    app.page.locator(f"{BODY} tr", has_text="Tek test").locator("input").check()
    app.page.locator(f"{BODY} tr", has_text="Eski test").locator("input").check()
    assert app.page.inner_text("#gecmis-karsilastir") == "Karşılaştır (2)"
    app.page.click('#gecmis-listeleri button[data-liste=""]')
    assert app.page.is_disabled("#gecmis-karsilastir")  # görünmeyen satır karşılaştırmaya girmez
    app.page.locator(f"{BODY} tr", has_text="Tek test").locator(".satir-adi").click()  # G-1820: "Sil" özetin altında
    delete = f"{BODY} button[data-islem=sil]"
    app.page.click(delete)
    app.page.click(delete)
    app.page.wait_for_function("() => document.getElementById('gecmis-tablosu').innerText.includes('Bu liste boş')")
    # Saklama, ayar dosyası okunduktan sonra yazılır (G-1554)
    app.page.wait_for_function("() => !localStorage.getItem('vela.gecmis.listeler').includes('15')")
    assert app.problems == []


def test_pending_delete_confirmation_does_not_carry_over_to_another_list(history):
    app = history
    star(app, "Çift tepe").click()
    new_list(app, "Birinci")
    new_list(app, "İkinci")
    app.page.keyboard.press("Escape")
    app.page.click('#gecmis-listeleri button[data-liste="Birinci"]')
    app.page.click("#gecmis-liste-sil")
    app.page.click('#gecmis-listeleri button[data-liste="İkinci"]')
    app.page.click("#gecmis-liste-sil")
    assert app.page.inner_text("#gecmis-liste-sil") == "Emin misin?"
    assert app.page.locator('#gecmis-listeleri button[data-liste="İkinci"]').count() == 1
