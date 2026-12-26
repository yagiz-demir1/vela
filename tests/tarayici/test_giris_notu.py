"""G-914, G-984: giriş yapılmamış bilgisayarda haber arşivinin neden boş olduğu ve ne yapılacağı ekranda yazar."""

import pytest

from vela.data import news_sync

SIGN_IN_BOX = "#hesap-eposta"


@pytest.fixture
def no_access(monkeypatch, tmp_path):
    monkeypatch.delenv(news_sync.TOKEN_NAME, raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))


def open_page(app, name):
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click(f"#sayfa-{name}")


def test_archive_page_says_why_it_is_empty_and_opens_sign_in(app, no_access):
    open_page(app, "haber-arsivi")
    cell = app.page.locator("#haber-arsivi-tablosu tbody td")
    cell.get_by_role("button", name="Giriş yap").wait_for()
    text = cell.inner_text()
    assert "giriş yap" in text and "Başlıklar" in text  # neden ve anahtarsız çalışan yer
    assert "anahtarlar.env" not in text  # dosya düzenletilmez (G-880)
    cell.get_by_role("button").click()
    assert app.page.is_visible(SIGN_IN_BOX)
    assert app.problems == []


def test_archive_refresh_without_sign_in_says_so(app, no_access):
    open_page(app, "haber-arsivi")
    app.page.click("#haber-arsivi-guncelle")
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-durum').dataset.durum === 'hata'")
    assert "giriş yapılmadı" in app.page.inner_text("#haber-arsivi-durum")


def test_page_is_read_again_when_settings_close(app, no_access, monkeypatch):
    open_page(app, "haber-arsivi")
    app.page.locator("#haber-arsivi-tablosu").get_by_role("button", name="Giriş yap").click()
    monkeypatch.setenv(news_sync.TOKEN_NAME, "deneme")
    app.page.keyboard.press("Escape")
    app.page.wait_for_function("() => document.querySelector('#haber-arsivi-tablosu tbody').innerText.includes('henüz inmedi')")


def test_headlines_page_tells_what_is_missing_without_sign_in(app, no_access):
    open_page(app, "basliklar")
    app.page.wait_for_selector("#basliklar-giris", state="visible")
    app.page.click("#basliklar-giris button")
    assert app.page.is_visible(SIGN_IN_BOX)
    assert app.problems == []


def test_headlines_page_has_no_access_note_with_key(app, monkeypatch):
    monkeypatch.setenv(news_sync.TOKEN_NAME, "deneme")
    open_page(app, "basliklar")
    app.page.wait_for_function("() => document.getElementById('basliklar-sayilar').textContent.includes('Başlık')")
    assert not app.page.is_visible("#basliklar-giris")


def test_summary_is_read_again_when_settings_close(app, no_access):
    open_page(app, "haber-arsivi")
    app.page.locator("#haber-arsivi-tablosu").get_by_role("button", name="Giriş yap").click()
    with app.page.expect_request("**/api/news/archive/summary**"):
        app.page.keyboard.press("Escape")
