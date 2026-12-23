"""Ayarlar → Hesap eşitlemesi (G-981): açık sayfa, sahte Supabase sunucusu ve gerçek veritabanı kuralları."""

import pytest
from gecici_postgres import A, postgres  # noqa: F401 (postgres: fixture)
from sahte_supabase import KEY, FakeSupabase
from test_alarmlar_sayfasi import open_alarms
from test_ayarlar import open_section
from test_hesap_bolumu import EMAIL, PASSWORD, open_account, sign_in, wait_status

from vela.ui.drawings import load_drawings
from vela.ui.saved_indicators import save_indicator
from vela.ui.watchlists import load_watchlists, save_watchlist

LINE = {"id": "uzak", "type": "yatay", "color": "#2962ff", "points": [{"time": 1700000000, "price": 10.0}]}


@pytest.fixture
def cloud(postgres, monkeypatch):  # noqa: F811
    postgres.admin(f"delete from auth.users; insert into auth.users values ('{A}');")
    fake = FakeSupabase(postgres)
    fake.users = {EMAIL: {"id": A, "password": PASSWORD}}
    monkeypatch.setenv("VELA_BULUT_ADRESI", fake.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    yield fake
    fake.close()


def remote(cloud, kind, key, value, version=0, deleted=False):
    """Başka bir bilgisayarın gönderdiği kayıt."""
    [answer] = cloud.handle("/rest/v1/rpc/kayitlari_yaz", {"kayitlar": [
        {"tur": kind, "anahtar": key, "deger": value, "silindi": deleted, "surum": version}]},
        {"apikey": KEY, "Authorization": f"Bearer {next(iter(cloud.access))}"})[1]
    assert answer["sonuc"] == "yazildi", answer


def version_of(cloud, key):
    return int(cloud.database.admin(f"select surum from public.kayitlar where anahtar = '{key}';").split()[-1])


def wait_synced(app):
    app.page.wait_for_function("() => document.getElementById('hesap-esitleme').textContent.startsWith('Son eşitleme')")


def sync_again(app):
    with app.page.expect_response("**/api/hesap/esitle"):
        app.page.click("#hesap-esitle")
    wait_synced(app)


def test_first_sign_in_sends_what_is_here_and_later_changes_arrive(app, cloud, postgres):  # noqa: F811
    save_watchlist("Benim", ["AAPL"])
    open_account(app)
    symbol = app.page.evaluate("() => decodeURIComponent(location.hash.slice(1).split('/')[0])")
    sign_in(app)
    wait_synced(app)
    assert app.page.is_hidden("#hesap-soru")  # hesap boştu: sorulacak bir şey yok
    assert ["liste", "Benim"] in [row[:2] for row in postgres.rows(A)]

    remote(cloud, "liste", "Uzaktan", ["MSFT"])
    remote(cloud, "cizim", symbol, [LINE])
    remote(cloud, "ayar", "vela.deneme", "1")
    sync_again(app)
    app.page.wait_for_function("() => document.getElementById('grafik').dataset.cizimSayisi === '1'")
    app.page.wait_for_function("() => document.getElementById('liste-secimi').textContent.includes('Uzaktan')")
    assert load_drawings(symbol) == [LINE] and load_watchlists()["Uzaktan"] == ["MSFT"]
    app.page.wait_for_selector("#esitleme-bildirimi", state="visible")
    app.page.keyboard.press("Escape")
    app.page.click("#esitleme-yenile")
    app.wait_until_ready()
    assert app.page.evaluate("() => localStorage.getItem('vela.deneme')") == "1"
    assert app.page.is_hidden("#esitleme-bildirimi")


@pytest.mark.parametrize("button, expected", [("#hesap-birlestir", {"Benim", "Uzaktan"}), ("#hesap-hesaptaki", {"Uzaktan"})])
def test_question_when_both_sides_have_data(app, cloud, postgres, tmp_path, button, expected):  # noqa: F811
    cloud.access["x"] = EMAIL
    remote(cloud, "liste", "Uzaktan", ["MSFT"])
    save_watchlist("Benim", ["AAPL"])
    open_account(app)
    sign_in(app)
    app.page.wait_for_selector("#hesap-soru", state="visible")
    assert "1 liste" in app.page.inner_text("#hesap-soru-hesapta") and app.page.is_hidden("#hesap-soru-baska")
    assert len(postgres.rows(A)) == 1  # cevap verilmeden hiçbir şey gitmez
    app.page.click(button)
    wait_synced(app)
    assert app.page.is_hidden("#hesap-soru")
    assert {name for name in load_watchlists() if name in ("Benim", "Uzaktan")} == expected


def test_no_connection_is_explained_and_the_change_goes_later(app, cloud, postgres):  # noqa: F811
    open_account(app)
    sign_in(app)
    wait_synced(app)
    cloud.failure = 500, {}
    save_watchlist("Benim", ["AAPL"])
    app.page.click("#hesap-esitle")
    app.page.wait_for_function("() => document.getElementById('hesap-esitleme').textContent.includes('sunucusu')")
    cloud.failure = None
    sync_again(app)
    assert ["liste", "Benim"] in [row[:2] for row in postgres.rows(A)]


def test_records_that_cannot_be_sent_are_listed(app, cloud):
    open_account(app)
    with app.page.expect_response("**/api/arayuz-ayarlari"):
        app.page.evaluate("() => localStorage.setItem('vela.buyuk', 'x'.repeat(140000))")
    sign_in(app)
    wait_synced(app)
    assert "Ayar: vela.buyuk · gönderilemedi: çok büyük" in app.page.inner_text("#hesap-sorunlar")


def test_signed_out_page_never_syncs(app, cloud):
    open_account(app)
    sign_in(app)
    wait_synced(app)
    app.page.click("#hesap-cikis")
    wait_status(app, "Çıkış yapıldı.")
    app.page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
    app.page.wait_for_timeout(200)
    calls = len(cloud.calls)
    app.page.click("#ayarlar-geri")
    open_section(app, "hesap")
    assert app.page.is_hidden("#hesap-esitle") and len(cloud.calls) == calls


def test_arrived_setting_is_not_overwritten_by_the_open_page(app, cloud):
    open_account(app)
    sign_in(app)
    wait_synced(app)
    remote(cloud, "ayar", "vela.deneme", "uzak")
    sync_again(app)
    app.page.wait_for_function("() => localStorage.getItem('vela.deneme') === 'uzak'")  # yenilemeden


def test_unsaved_drawing_survives_a_remote_change(app, cloud):
    from test_cizim_araclari import click, pick, wait_count

    app.open()
    symbol = app.page.evaluate("() => decodeURIComponent(location.hash.slice(1).split('/')[0])")
    app.page.route("**/api/drawings?*", lambda route: route.abort() if route.request.method == "PUT" else route.continue_())
    pick(app, "yatay")
    click(app, 400, 200)
    app.page.wait_for_selector("#grafik[data-cizim-hatasi]")
    app.page.click("#ayarlar")
    open_section(app, "hesap")
    sign_in(app)
    wait_synced(app)
    remote(cloud, "cizim", symbol, [LINE])
    sync_again(app)
    wait_count(app, 2)


def test_signed_in_person_is_not_asked_for_a_data_key(app, cloud, monkeypatch, tmp_path):
    """G-983: giriş yapınca Ayarlar → Veri paketin hesapla indiğini yazar."""
    monkeypatch.delenv("VELA_VERI_ANAHTARI", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))
    cloud.private = {"releases/tags/veri-paketi": b"[]"}
    open_account(app)
    sign_in(app)
    wait_synced(app)
    app.page.click("#ayarlar-geri")
    open_section(app, "veri")
    app.page.wait_for_selector("#ayarlar-paket-hesap", state="visible")
    assert app.page.is_hidden("#ayarlar-paket-uyari")


def test_arrived_alarm_appears_in_the_open_tab(app, cloud):
    open_account(app)
    sign_in(app)
    wait_synced(app)
    app.page.keyboard.press("Escape")
    open_alarms(app)
    assert "Henüz alarm yok" in app.page.inner_text("#alarm-tablosu")
    remote(cloud, "alarm", "uzaktan", {
        "symbol": "AAPL", "kind": "fiyat", "op": "ustune", "level": 123.5, "note": "ofisten", "repeat": "her_sefer",
        "active": True, "created_at": "2026-12-01T10:00:00"})
    app.page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
    app.page.wait_for_function("() => document.getElementById('alarm-tablosu').innerText.includes('ofisten')")
    assert app.problems == []


KANAL = '@gosterge(ad="Kanal", panel="fiyat")\ndef kanal(f, g, p):\n    return f.close.rolling(10).mean()\n'


def test_incoming_indicator_is_shown_and_runs_only_after_it_is_added(app, cloud):
    open_account(app)
    sign_in(app)
    wait_synced(app)
    remote(cloud, "ayar", "vela.gostergeler", '[{"name": "ozel:kanal", "params": {}}]')
    remote(cloud, "gosterge", "kanal", {"kod": KANAL})
    sync_again(app)
    app.page.wait_for_selector("#gelen-kod-bildirimi", state="visible")
    app.page.keyboard.press("Escape")
    app.page.click("#esitleme-yenile")  # grafik seçimi geldi, kodu henüz yok
    app.wait_until_ready()
    assert app.page.evaluate("async () => (await (await fetch('/api/custom-indicators')).json()).length") == 0
    app.page.click("#ayarlar")
    open_section(app, "hesap")
    app.page.click("#hesap-gelen button:has-text('Göster')")
    app.page.wait_for_selector("#hesap-gelen .gelen-kod")
    assert "rolling(10)" in app.page.inner_text("#hesap-gelen .gelen-kod")
    app.page.click("#hesap-gelen button:has-text('Ekle')")
    app.page.wait_for_selector("#hesap-gelen", state="hidden")
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Kanal')")
    assert app.page.is_hidden("#gelen-kod-bildirimi") and app.problems == []


def test_chart_selection_and_open_editor_follow_the_incoming_code(app, cloud):
    """Kodu kalkan gösterge seçimden düşmez; yeni sürüm gelince eski parametre ve editördeki eski metin kalmaz."""
    old = KANAL.replace('panel="fiyat"', 'panel="fiyat", parametreler={"n": 10}').replace("10)", "p.n)")
    new = old.replace('"n"', '"uzunluk"').replace("p.n", "p.uzunluk")
    save_indicator(old)
    open_account(app)
    app.page.keyboard.press("Escape")
    app.page.click("#gostergeler")
    app.page.click("#gosterge-menusu button[data-gosterge='ozel:kanal']")
    app.page.click("#gostergeler")
    app.page.click("#gosterge-yaz")
    app.page.select_option("#gosterge-editor-kayitli", "kanal")
    app.page.wait_for_function("() => document.getElementById('gosterge-kodu').value.includes('p.n)')")
    app.page.click("#gosterge-editor-kapat")
    app.page.click("#ayarlar")
    open_section(app, "hesap")
    sign_in(app)
    wait_synced(app)
    remote(cloud, "gosterge", "kanal", {"kod": new}, version=version_of(cloud, "kanal"))
    sync_again(app)
    app.page.click("#hesap-gelen button:has-text('Ekle')")
    app.page.wait_for_function("() => document.getElementById('gosterge-kodu').value.includes('p.uzunluk')")
    saved = "() => localStorage.getItem('vela.gostergeler')"
    app.page.wait_for_function("() => document.getElementById('gosterge-listesi').innerText.includes('Kanal')")
    assert "ozel:kanal" in app.page.evaluate(saved) and app.problems == []
    remote(cloud, "gosterge", "kanal", None, version=version_of(cloud, "kanal"), deleted=True)
    sync_again(app)
    app.page.wait_for_function("() => !document.getElementById('gosterge-listesi').innerText.includes('Kanal')")
    assert "ozel:kanal" in app.page.evaluate(saved)


def test_incoming_strategy_appears_in_the_saved_list_after_it_is_added(app, cloud):
    open_account(app)
    sign_in(app)
    wait_synced(app)
    remote(cloud, "strateji", "kirilim", {"kod": '@strateji(ad="Kırılım")\ndef k(f, g, p):\n    return f.close > 1, f.close < 1\n'})
    sync_again(app)
    row = app.page.inner_text("#hesap-gelen")
    assert "yeni strateji" in row and "Kırılım (kirilim.py)" in row
    app.page.click("#hesap-gelen button:has-text('Ekle')")
    app.page.wait_for_selector("#kayitli-tablosu tr[data-dosya='kirilim']", state="attached")
    assert app.problems == []
