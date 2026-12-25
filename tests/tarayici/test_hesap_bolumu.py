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


def test_signing_up_shows_the_code_until_the_account_is_approved(app, cloud):
    open_account(app)
    assert app.page.is_hidden("#hesap-sifre-tekrar") and app.page.is_hidden("#hesap-kaydol")
    app.page.click("#hesap-uye-ol")
    assert app.page.is_hidden("#hesap-giris") and "en az 8 karakter" in app.page.inner_text("#hesap-uyelik-notu")
    app.page.fill("#hesap-eposta", "yeni@example.com")
    app.page.fill("#hesap-sifre", "uzun-sifre")
    app.page.press("#hesap-sifre", "Enter")  # ikinci kutuya geçer, giriş yapmaz
    app.page.fill("#hesap-sifre-tekrar", "baska-sifre")
    app.page.press("#hesap-sifre-tekrar", "Enter")
    wait_status(app, "İki şifre aynı değil.")
    assert len(cloud.users) == 1
    app.page.fill("#hesap-sifre-tekrar", "uzun-sifre")
    app.page.click("#hesap-kaydol")
    wait_status(app, "Doğum tarihini yaz.")
    assert len(cloud.users) == 1 and "yalnız sen ve programı yöneten kişi görür" in app.page.inner_text("#hesap-uyelik-notu")
    app.page.fill("#hesap-dogum", "1990-05-04")
    app.page.click("#hesap-kaydol")
    wait_status(app, "Hesabın açıldı.")
    app.page.wait_for_selector("#hesap-onay", state="visible")
    assert app.page.inner_text("#hesap-kod") == cloud.users["yeni@example.com"]["id"][:8].upper()
    cloud.waiting.clear()
    app.page.click("#ayarlar-geri")
    open_section(app, "hesap")
    app.page.wait_for_selector("#hesap-onay", state="hidden")


def test_approved_account_and_sign_in_form_show_no_sign_up_parts(app, cloud):
    open_account(app)
    app.page.click("#hesap-uye-ol")
    app.page.click("#hesap-uye-ol")  # "Zaten hesabım var"
    assert app.page.is_visible("#hesap-giris") and app.page.is_hidden("#hesap-kaydol")
    with app.page.expect_response("**/api/hesap/uyelik"):
        sign_in(app)
    app.page.wait_for_timeout(100)
    assert app.page.is_hidden("#hesap-onay")


def test_waiting_note_does_not_stay_for_another_account(app, cloud):
    cloud.waiting.add("u-ayse")
    open_account(app)
    sign_in(app)
    app.page.wait_for_selector("#hesap-onay", state="visible")
    app.page.route("**/api/hesap", lambda route: route.fulfill(json={
        "acik": True, "eposta": "baska@example.com", "kalici": True, "sona_erdi": False}))  # başka pencerede değişti
    app.page.route("**/api/hesap/uyelik", lambda route: route.fulfill(json={"onayli": None, "kod": None, "dogum": None}))
    app.page.click("#ayarlar-geri")
    with app.page.expect_response("**/api/hesap/uyelik"):
        open_section(app, "hesap")
    assert app.page.inner_text("#hesap-kim") == "baska@example.com" and app.page.is_hidden("#hesap-onay")


def test_member_without_a_birthday_is_asked_at_the_next_start(app, cloud):
    cloud.birthdays["u-ayse"] = None
    open_account(app)
    assert app.page.is_hidden("#hesap-dogum-alani")
    sign_in(app)
    app.page.wait_for_selector("#hesap-dogum-eksik", state="visible")
    app.page.reload()
    app.page.wait_for_selector("#dogum-bildirimi", state="visible")
    app.page.click("#dogum-bildirimi-sonra")
    assert app.page.is_hidden("#dogum-bildirimi")
    app.page.reload()
    app.page.click("#dogum-bildirimi-yaz")
    app.page.wait_for_selector("#hesap-dogum-eksik", state="visible")
    assert app.page.is_hidden("#dogum-bildirimi")
    app.page.click("#hesap-dogum-kaydet")
    wait_status(app, "Doğum tarihini yaz.")
    app.page.fill("#hesap-dogum-yeni", "1985-01-02")
    app.page.click("#hesap-dogum-kaydet")
    wait_status(app, "Doğum tarihin kaydedildi.")
    app.page.wait_for_selector("#hesap-dogum-eksik", state="hidden")
    assert app.page.input_value("#hesap-dogum-yeni") == ""  # sonraki hesabın formunda kalmasın
    assert "1985" in app.page.inner_text("#hesap-dogum-yazili") and cloud.birthdays["u-ayse"] == "1985-01-02"
    with app.page.expect_response("**/api/hesap/uyelik"):
        app.page.reload()
    app.page.wait_for_timeout(100)
    assert app.page.is_hidden("#dogum-bildirimi")


def test_member_is_not_asked_when_the_answer_is_unknown(app, cloud):
    open_account(app)
    sign_in(app)
    app.page.route("**/api/hesap/uyelik", lambda route: route.fulfill(json={"onayli": None, "kod": None, "dogum": None}))
    with app.page.expect_response("**/api/hesap/uyelik"):
        app.page.reload()
    app.page.wait_for_timeout(100)
    assert app.page.is_hidden("#dogum-bildirimi")
