"""Hesap (G-942): giriş, çıkış, oturum yenileme, silme; sahte Supabase sunucusuyla."""

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sahte_supabase import KEY, FakeSupabase

from vela.sync import account as module
from vela.sync.account import Account, AccountError, CloudUnreachable
from vela.web.app import create_app
from vela.web.backup import ITEMS

EMAIL, PASSWORD = "ayse@example.com", "gizli-sifre"
OWN = {"origin": "http://127.0.0.1"}


@pytest.fixture
def cloud(monkeypatch):
    server = FakeSupabase()
    monkeypatch.setenv("VELA_BULUT_ADRESI", server.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    yield server
    server.close()


@pytest.fixture
def windows(monkeypatch):
    """Windows şifrelemesinin yerine geri çevrilebilir bir karıştırma (gerçeği: test_hesap_windows.py)."""
    monkeypatch.setattr(module, "can_store", lambda: True)
    monkeypatch.setattr(module, "protect", lambda data: bytes(byte ^ 0x5A for byte in data))
    monkeypatch.setattr(module, "unprotect", lambda data: bytes(byte ^ 0x5A for byte in data))


def signed_in():
    account = Account()
    account.login(f" {EMAIL} ", PASSWORD)
    return account


def test_without_a_project_the_feature_is_off_and_nothing_is_sent():
    assert Account().status() == {"acik": False, "eposta": None, "kalici": module.can_store(), "sona_erdi": False}
    with pytest.raises(AccountError, match="kapalı"):
        Account().login(EMAIL, PASSWORD)


@pytest.mark.parametrize(("address", "open_"), [("https://x.example", True), ("http://x.example", False), ("", False)])
def test_password_is_only_sent_over_an_encrypted_address(monkeypatch, address, open_):
    monkeypatch.setenv("VELA_BULUT_ADRESI", address)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    assert module.configured() is open_


def test_session_survives_a_restart_and_the_file_has_no_readable_secret(cloud, windows):
    signed_in()
    text = module.session_path().read_text(encoding="utf-8")
    for secret in (PASSWORD, "yenileme-", "erisim-", EMAIL):
        assert secret not in text
    restarted = Account()
    assert restarted.status()["eposta"] == EMAIL
    assert restarted.access_token() == "erisim-2"  # erişim jetonu saklanmaz, yenilenir
    assert Account().access_token() == "erisim-3"  # yenilenen jeton dosyaya da yazılmış


def test_outside_windows_nothing_is_written_to_disk(cloud, monkeypatch):
    monkeypatch.setattr(module, "can_store", lambda: False)
    assert signed_in().status()["eposta"] == EMAIL
    assert not module.session_path().exists()
    assert Account().status()["eposta"] is None


@pytest.mark.parametrize("text", ["", "{bozuk", "[]", '{"oturum": "AAAA"}', '{"oturum": 5}'])
def test_unreadable_session_file_only_asks_to_sign_in_again(cloud, windows, text):
    module.session_path().write_text(text, encoding="utf-8")
    assert Account().status()["eposta"] is None


def test_wrong_password_and_too_many_attempts_are_explained(cloud):
    with pytest.raises(AccountError, match="yanlış"):
        Account().login(EMAIL, "baska")
    with pytest.raises(AccountError, match="E-posta ve şifreyi yaz"):
        Account().login(EMAIL, "")
    cloud.failure = 429, {"error_code": "over_request_rate_limit"}
    with pytest.raises(AccountError, match="Çok fazla"):
        Account().login(EMAIL, PASSWORD)


def test_token_is_reused_until_shortly_before_it_expires(cloud):
    account = signed_in()
    assert account.access_token() == account.access_token() == "erisim-1"
    cloud.expires_in = module.EARLY - 1
    account.login(EMAIL, PASSWORD)
    assert account.access_token() == "erisim-3"


def test_parallel_requests_refresh_the_token_once_each_without_losing_the_session(cloud):
    cloud.expires_in = 0
    account = signed_in()
    with ThreadPoolExecutor(6) as pool:
        tokens = list(pool.map(lambda _: account.access_token(), range(6)))
    assert len(set(tokens)) == 6 and account.status()["eposta"] == EMAIL


@pytest.mark.parametrize("failure", [(500, {}), (540, {}), (302, {}), (401, {"message": "Invalid API key"}), (200, {}), (200, [])])
def test_server_trouble_does_not_sign_the_user_out(cloud, windows, failure):
    cloud.expires_in = 0
    account = signed_in()
    cloud.failure = failure
    with pytest.raises(CloudUnreachable):
        account.access_token()
    assert "/baska-yer" not in [path for path, _ in cloud.calls]  # jeton yönlendirilen adrese gitmez
    cloud.failure = None
    assert account.status()["eposta"] == EMAIL and Account().access_token()


def test_no_connection_is_explained(cloud, monkeypatch):
    monkeypatch.setenv("VELA_BULUT_ADRESI", "http://127.0.0.1:9")
    with pytest.raises(CloudUnreachable, match="ulaşılamadı"):
        Account().login(EMAIL, PASSWORD)


def test_session_ended_by_the_server_is_removed_and_reported(cloud, windows):
    cloud.expires_in = 0
    account = signed_in()
    cloud.refresh.clear()
    with pytest.raises(AccountError, match="sona erdi"):
        account.access_token()
    assert account.status()["sona_erdi"] and account.status()["eposta"] is None
    assert not module.session_path().exists()
    account.login(EMAIL, PASSWORD)
    assert not account.status()["sona_erdi"]


@pytest.mark.parametrize("failure", [None, (500, {})])
def test_logout_always_ends_the_session_on_this_computer(cloud, windows, failure):
    account = signed_in()
    cloud.failure = failure
    account.logout()
    assert account.status()["eposta"] is None and not account.status()["sona_erdi"]
    assert not module.session_path().exists()
    assert bool(cloud.refresh) is bool(failure)
    account.logout()  # ikinci kez zararsız


def test_deleting_the_account_needs_the_password(cloud, windows):
    account = signed_in()
    with pytest.raises(AccountError, match="yanlış"):
        account.delete("baska")
    assert cloud.users and account.status()["eposta"] == EMAIL
    cloud.users[EMAIL]["id"] = "u-yeni"  # aynı e-postayla sonradan açılmış başka hesap silinmez
    with pytest.raises(AccountError, match="başka bir hesaba"):
        account.delete(PASSWORD)
    cloud.users[EMAIL]["id"] = "u-ayse"
    account.delete(PASSWORD)
    assert not cloud.users and account.status()["eposta"] is None and not module.session_path().exists()


def test_page_never_receives_tokens_and_other_sites_are_refused(cloud, tmp_path):
    client = TestClient(create_app(results_db=tmp_path / "s.sqlite"), base_url="http://127.0.0.1")
    body = {"eposta": EMAIL, "sifre": PASSWORD}
    for path in ("giris", "kayit", "cikis", "sil"):
        assert client.post(f"/api/hesap/{path}", json=body, headers={"origin": "https://kotu.example"}).status_code == 403
    foreign = TestClient(create_app(results_db=tmp_path / "s.sqlite"), base_url="http://kotu.example")
    assert foreign.get("/api/hesap").status_code == 403  # e-posta da okunamaz
    assert foreign.get("/api/hesap/uyelik").status_code == 403
    assert cloud.calls == []
    answers = [client.post("/api/hesap/giris", json=body, headers=OWN), client.get("/api/hesap")]
    for answer in answers:
        assert answer.json() == {"acik": True, "eposta": EMAIL, "kalici": module.can_store(), "sona_erdi": False}
    wrong = client.post("/api/hesap/sil", json={"sifre": "x"}, headers=OWN)
    assert wrong.status_code == 400 and wrong.json()["detail"] == "E-posta ya da şifre yanlış."
    cloud.failure = 500, {}
    assert client.post("/api/hesap/giris", json=body, headers=OWN).status_code == 503


def test_second_copy_of_the_program_uses_the_renewed_token(cloud, windows):
    cloud.expires_in = 0
    first = signed_in()
    second = Account()
    assert second.access_token() and first.access_token() and second.access_token()
    second.logout()
    assert first.status()["eposta"] is None


def test_token_renewed_by_the_other_copy_during_the_request_is_not_a_logout(cloud, windows, monkeypatch):
    cloud.expires_in = 0
    first, second = signed_in(), Account()
    original, pending = module._request, [True]

    def request(path, body, token=""):
        if pending:
            pending.clear()
            second.access_token()  # birinci okuduktan sonra ikinci yeniler
        return original(path, body, token)

    monkeypatch.setattr(module, "_request", request)
    assert first.access_token() and first.status()["eposta"] == EMAIL


def test_locked_session_file_is_read_again_later(cloud, windows, monkeypatch):
    signed_in()
    restarted = Account()
    with monkeypatch.context() as locked:
        locked.setattr(Path, "read_text", lambda *args, **kwargs: (_ for _ in ()).throw(PermissionError()))
        assert restarted.status()["eposta"] is None
    assert restarted.status()["eposta"] == EMAIL


def test_unwritable_session_file_keeps_the_user_signed_in_until_closing(cloud, windows, monkeypatch):
    def refuse(*args):
        raise PermissionError

    monkeypatch.setattr(module, "atomic_write_text", refuse)
    status = signed_in().status()
    assert status["eposta"] == EMAIL and not status["kalici"]


def test_logout_fails_openly_when_the_session_file_cannot_be_removed(cloud, windows, monkeypatch):
    account = signed_in()
    with monkeypatch.context() as locked:
        locked.setattr(Path, "unlink", lambda *args, **kwargs: (_ for _ in ()).throw(PermissionError()))
        with pytest.raises(AccountError, match="Çıkış yapılamadı"):
            account.logout()
    assert account.status()["eposta"] == EMAIL
    account.logout()
    assert Account().status()["eposta"] is None


def test_cut_off_answer_counts_as_no_connection(cloud):
    account = signed_in()
    cloud.cut_off = True
    with pytest.raises(CloudUnreachable):
        Account().login(EMAIL, PASSWORD)
    account.logout()
    assert account.status()["eposta"] is None


def test_lost_answer_to_a_deletion_says_the_result_is_unknown(cloud, monkeypatch):
    account = signed_in()
    original = cloud.handle

    def handle(path, body, headers):
        answer = original(path, body, headers)
        return (500, {}) if "hesabimi_sil" in path else answer

    monkeypatch.setattr(cloud, "handle", handle)
    with pytest.raises(CloudUnreachable, match="silinmiş olabilir"):
        account.delete(PASSWORD)


def test_backup_does_not_contain_the_session():
    assert not any("oturum" in json.dumps([name, str(value)]) for name, value in ITEMS.items())
    assert Path(os.environ["VELA_OTURUM_DOSYASI"]).name == "oturum.json"


def test_program_carries_only_the_public_project_values():
    """G-981: programa sadece herkese açık adres ve publishable anahtar girer; secret/service_role anahtarı giremez."""
    text = Path(module.__file__).read_text(encoding="utf-8")
    assert re.search(r'^PROJECT_URL = "https://[a-z]{20}\.supabase\.co"$', text, re.M)
    assert re.search(r'^PUBLISHABLE_KEY = "sb_publishable_[\w-]+"$', text, re.M)
    assert "sb_secret_" not in text


def test_signing_up_opens_the_account_and_signs_in(cloud, windows):
    account = Account()
    account.register(" yeni@example.com ", "uzun-sifre", "1990-05-04")
    assert account.status()["eposta"] == "yeni@example.com" and Account().status()["eposta"] == "yeni@example.com"
    member = account.membership()
    assert member == {"onayli": False, "kod": account.user()[:8].upper(), "dogum": "1990-05-04"}
    cloud.waiting.clear()
    assert account.membership()["onayli"] is True


@pytest.mark.parametrize(("email", "password", "message"), [
    (EMAIL, "uzun-sifre", "bir hesap var"), ("yeni@example.com", "kisa", "en az 8"), ("", "uzun-sifre", "E-posta ve şifreyi yaz"),
    ("yeni@example.com", "ş" * 37, "çok uzun")])
def test_sign_up_that_cannot_work_is_explained(cloud, email, password, message):
    account = Account()
    with pytest.raises(AccountError, match=message):
        account.register(email, password, "1990-05-04")
    assert account.status()["eposta"] is None and len(cloud.users) == 1


@pytest.mark.parametrize(("code", "message"), [
    ("signup_disabled", "kapalı"), ("email_address_not_authorized", "kapalı"), ("weak_password", "zayıf"),
    ("bilinmeyen", "Hesap açılamadı")])
def test_refused_sign_up_says_why(cloud, code, message):
    cloud.failure = 422, {"error_code": code}
    with pytest.raises(AccountError, match=message):
        Account().register("yeni@example.com", "uzun-sifre", "1990-05-04")


def test_sign_up_waiting_for_the_email_link_does_not_sign_in(cloud):
    cloud.confirm_email = True
    account = Account()
    with pytest.raises(AccountError, match="onay bağlantısı"):
        account.register("yeni@example.com", "uzun-sifre", "1990-05-04")
    assert account.status()["eposta"] is None


def test_full_waiting_list_is_not_reported_as_a_server_outage(cloud):
    cloud.failure = 500, {"error_code": "unexpected_failure", "msg": "Database error saving new user"}
    with pytest.raises(CloudUnreachable, match="sınırı dolmuş"):
        Account().register("yeni@example.com", "uzun-sifre", "1990-05-04")
    cloud.failure = 503, {}
    with pytest.raises(CloudUnreachable, match="cevap vermiyor"):
        Account().register("yeni@example.com", "uzun-sifre", "1990-05-04")


@pytest.mark.parametrize(("birthday", "message"), [
    ("", "Doğum tarihini yaz"), ("1990-02-30", "geçerli değil"), ("1899-12-31", "geçerli değil"), ("2999-01-01", "geçerli değil")])
def test_sign_up_needs_a_real_birthday(cloud, birthday, message):
    with pytest.raises(AccountError, match=message):
        Account().register("yeni@example.com", "uzun-sifre", birthday)
    assert len(cloud.users) == 1  # hesap hiç açılmadı


def test_sign_up_survives_when_the_birthday_cannot_be_saved(cloud, monkeypatch):
    """Hesap açılmıştır: kişi hata görüp yeniden denemesin, tarih sonra yeniden sorulur."""
    original = cloud.handle
    monkeypatch.setattr(cloud, "handle", lambda path, body, headers:
                        (503, {}) if path.endswith("/dogum_yaz") else original(path, body, headers))
    account = Account()
    account.register("yeni@example.com", "uzun-sifre", "1990-05-04")
    assert account.status()["eposta"] == "yeni@example.com" and account.membership()["dogum"] is None


def test_member_without_a_birthday_adds_it_later(cloud):
    cloud.birthdays["u-ayse"] = None
    account = Account()
    with pytest.raises(AccountError, match="giriş yap"):
        account.set_birthday("1985-01-02")
    account.login(EMAIL, PASSWORD)
    assert account.membership()["dogum"] is None
    with pytest.raises(AccountError, match="geçerli değil"):
        account.set_birthday("yarın")
    account.set_birthday("1985-01-02")
    assert account.membership()["dogum"] == "1985-01-02"


def test_birthday_is_not_written_to_this_computer(cloud, windows, tmp_path):
    account = Account()
    account.register("yeni@example.com", "uzun-sifre", "1990-05-04")
    account.membership()
    assert not [path for path in tmp_path.rglob("*") if path.is_file() and b"1990-05-04" in path.read_bytes()]
