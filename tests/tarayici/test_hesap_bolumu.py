"""Ayarlar → Hesap (G-942): giriş, çıkış ve hesap silme; sahte Supabase sunucusuyla."""

import pytest
from sahte_supabase import KEY, FakeSupabase
from test_ayarlar import open_section

EMAIL, PASSWORD = "ayse@example.com", "gizli-sifre"


@pytest.fixture
def cloud(monkeypatch):
    server = FakeSupabase()
    monkeypatch.setenv("VELA_BULUT_ADRESI", server.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    yield server
    server.close()


def open_account(app):
    app.open()
    app.page.click("#ayarlar")
    app.page.wait_for_selector("#hesap-satiri", state="visible")
    assert app.page.inner_text("#ayarlar-deger-hesap") == "Giriş yapılmadı"
    open_section(app, "hesap")


def wait_status(app, text):
    app.page.wait_for_function("(text) => document.getElementById('hesap-durum').textContent.includes(text)", arg=text)


def sign_in(app):
    app.page.fill("#hesap-eposta", EMAIL)
    app.page.fill("#hesap-sifre", PASSWORD)
    app.page.press("#hesap-sifre", "Enter")  # Enter pencereyi kapatmaz, giriş yapar
    wait_status(app, "Giriş yapıldı.")


def test_section_is_hidden_when_the_version_has_no_project(app):
    app.open()
    with app.page.expect_response("**/api/hesap"):
        app.page.click("#ayarlar")
    app.page.wait_for_timeout(100)
    assert app.page.is_hidden("#hesap-satiri")


def test_wrong_password_then_sign_in_and_out(app, cloud):
    open_account(app)
    app.page.fill("#hesap-eposta", EMAIL)
    app.page.fill("#hesap-sifre", "yanlis")
    app.page.click("#hesap-giris")
    wait_status(app, "E-posta ya da şifre yanlış.")
    assert app.page.input_value("#hesap-eposta") == EMAIL
    sign_in(app)
    assert app.page.is_visible("#ayarlar-penceresi")
    assert app.page.inner_text("#hesap-kim") == EMAIL
    assert app.page.is_hidden("#hesap-giris-alani") and app.page.input_value("#hesap-sifre") == ""
    app.page.click("#ayarlar-geri")
    assert app.page.inner_text("#ayarlar-deger-hesap") == EMAIL
    open_section(app, "hesap")
    app.page.click("#hesap-cikis")
    wait_status(app, "Çıkış yapıldı.")
    assert app.page.is_visible("#hesap-giris-alani") and cloud.refresh == {}


def test_late_status_answer_does_not_close_the_delete_confirmation(app, cloud):
    open_account(app)
    sign_in(app)
    app.page.click("#ayarlar-geri")
    waiting = []
    app.page.route("**/api/hesap", lambda route: waiting.append(route))
    open_section(app, "hesap")
    app.page.click("#hesap-sil")
    app.page.fill("#hesap-sil-sifre", "yarim")
    with app.page.expect_response("**/api/hesap"):
        for route in waiting:
            route.continue_()
    app.page.wait_for_timeout(100)
    assert app.page.is_visible("#hesap-sil-onay") and app.page.input_value("#hesap-sil-sifre") == "yarim"


def test_account_is_deleted_only_after_the_password_is_repeated(app, cloud):
    open_account(app)
    sign_in(app)
    app.page.click("#hesap-sil")
    assert "geri alınamaz" in app.page.inner_text("#hesap-sil-onay")
    app.page.click("#hesap-sil-vazgec")
    assert app.page.is_hidden("#hesap-sil-onay")
    app.page.click("#hesap-sil")
    app.page.fill("#hesap-sil-sifre", "yanlis")
    app.page.click("#hesap-sil-evet")
    wait_status(app, "yanlış")
    assert cloud.users and app.page.is_visible("#hesap-sil-onay")
    app.page.fill("#hesap-sil-sifre", PASSWORD)
    app.page.press("#hesap-sil-sifre", "Enter")
    wait_status(app, "silindi")
    assert not cloud.users and app.page.is_visible("#hesap-giris-alani")
