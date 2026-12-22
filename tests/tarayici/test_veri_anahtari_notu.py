"""G-914: veri anahtarı olmayan bilgisayarda haber arşivinin neden boş olduğu ve ne yapılacağı ekranda yazar."""

import pytest

from vela.data import news_sync

SETTINGS_KEY_BOX = "#ayarlar-veri-anahtari"


@pytest.fixture
def no_key(monkeypatch, tmp_path):
    monkeypatch.delenv(news_sync.TOKEN_NAME, raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))


def open_page(app, name):
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click(f"#sayfa-{name}")


def test_archive_page_says_why_it_is_empty_and_opens_the_key_setting(app, no_key):
    open_page(app, "haber-arsivi")
    cell = app.page.locator("#haber-arsivi-tablosu tbody td")
    cell.get_by_role("button", name="Veri anahtarını gir").wait_for()
    text = cell.inner_text()
    assert "veri anahtarı" in text and "Başlıklar" in text  # neden ve anahtarsız çalışan yer
    assert "anahtarlar.env" not in text  # dosya düzenletilmez (G-880)
    cell.get_by_role("button").click()
    assert app.page.is_visible(SETTINGS_KEY_BOX)
    assert app.problems == []


def test_archive_refresh_without_key_names_the_key(app, no_key):
    open_page(app, "haber-arsivi")
    app.page.click("#haber-arsivi-guncelle")
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-durum').dataset.durum === 'hata'")
    assert "veri anahtarı" in app.page.inner_text("#haber-arsivi-durum")


def test_page_is_read_again_when_settings_close(app, no_key, monkeypatch):
    open_page(app, "haber-arsivi")
    app.page.locator("#haber-arsivi-tablosu").get_by_role("button", name="Veri anahtarını gir").click()
    monkeypatch.setenv(news_sync.TOKEN_NAME, "deneme")
    app.page.keyboard.press("Escape")
    app.page.wait_for_function("() => document.querySelector('#haber-arsivi-tablosu tbody').innerText.includes('henüz inmedi')")


def test_headlines_page_tells_what_is_missing_without_key(app, no_key):
    open_page(app, "basliklar")
    app.page.wait_for_selector("#basliklar-anahtar", state="visible")
    app.page.click("#basliklar-anahtar button")
    assert app.page.is_visible(SETTINGS_KEY_BOX)
    assert app.problems == []


def test_headlines_page_has_no_key_note_with_key(app, monkeypatch):
    monkeypatch.setenv(news_sync.TOKEN_NAME, "deneme")
    open_page(app, "basliklar")
    app.page.wait_for_function("() => document.getElementById('basliklar-sayilar').innerText.includes('başlık')")
    assert not app.page.is_visible("#basliklar-anahtar")


def test_chart_button_says_why_no_important_event_appears(app, no_key):
    app.open("#THYAO.IS")
    app.page.click("#arsiv-isaretleri")
    app.page.wait_for_function("() => document.getElementById('durum').innerText.includes('veri anahtarı')")
    assert app.problems == []


def test_chart_stays_quiet_when_the_page_opens_with_marks_on(app, no_key):
    """Seçim saklıdır: her açılışta aynı uyarı çıkmaz, sadece düğmeye basınca."""
    app.page.add_init_script("try { localStorage.setItem('vela.haberler.arsivIsaretleri', '1'); } catch (e) {}")
    with app.page.expect_response(lambda r: "/api/news/archive/marks" in r.url):
        app.open("#THYAO.IS")
    assert "veri anahtarı" not in app.page.inner_text("#durum")


def test_chart_warning_goes_away_when_marks_are_switched_off(app, no_key):
    app.open("#THYAO.IS")
    app.page.click("#arsiv-isaretleri")
    app.page.wait_for_function("() => document.getElementById('durum').innerText.includes('veri anahtarı')")
    app.page.click("#arsiv-isaretleri")
    app.page.wait_for_function("() => document.getElementById('durum').innerText === ''")


def test_chart_warning_goes_away_when_the_archive_arrives(app, no_key):
    app.open("#THYAO.IS")
    answers = [{"days": [], "missing": "anahtar"}, {"days": []}]
    app.page.route("**/api/news/archive/marks**", lambda route: route.fulfill(json=answers.pop(0)))
    app.page.click("#arsiv-isaretleri")
    app.page.wait_for_function("() => document.getElementById('durum').innerText.includes('veri anahtarı')")
    app.page.click("#arsiv-isaretleri")
    with app.page.expect_response("**/api/news/archive/marks**"):
        app.page.click("#arsiv-isaretleri")
    app.page.wait_for_function("() => document.getElementById('durum').innerText === ''")


def test_chart_stays_quiet_when_marks_are_off_before_the_answer(app, no_key):
    app.open("#THYAO.IS")
    waiting = []
    app.page.route("**/api/news/archive/marks**", lambda route: waiting.append(route))
    with app.page.expect_request("**/api/news/archive/marks**"):
        app.page.click("#arsiv-isaretleri")
    app.page.click("#arsiv-isaretleri")
    with app.page.expect_response("**/api/news/archive/marks**"):
        waiting[0].fulfill(json={"days": [], "missing": "anahtar"})
    app.page.wait_for_timeout(200)
    assert "veri anahtarı" not in app.page.inner_text("#durum")


def test_summary_is_read_again_when_settings_close(app, no_key):
    open_page(app, "haber-arsivi")
    app.page.locator("#haber-arsivi-tablosu").get_by_role("button", name="Veri anahtarını gir").click()
    with app.page.expect_request("**/api/news/archive/summary**"):
        app.page.keyboard.press("Escape")
