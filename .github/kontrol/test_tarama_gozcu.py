"""G-820 (Yağız 18.12): 6 saattir tamamlanmış haber taraması yoksa bildirim gelir; aynı kesinti için bir kez.

Gözcü herkese açık depodaki veri tetikleyicisiyle birlikte 10 dakikada bir çalışır. Gizli depodaki tarama işinin
çalışmalarına Actions API'siyle bakar (veri okumaz); kesinti durumu bu depoda açık bir kayıt (issue) olarak tutulur.
Bildirim kanalı e-postadır (Yağız 19.12, kart: "E-posta (kendi posta hesabın)"). Testlerde GitHub ve posta sunucusu
sahtedir: ağa çıkılmaz."""

import smtplib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import tarama_gozcu as tg

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


def _stamp(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class Hub:
    """Sahte GitHub: tarama işinin çalışmaları (en yeni üstte) ve bu depodaki açık kayıtlar."""

    def __init__(self, *runs, fail=False):
        self.runs = [{"id": number, "status": "completed", **run} for number, run in enumerate(runs, start=1)]
        self.issues, self.calls, self.fail = [], [], fail

    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if self.fail:
            raise OSError("502")
        if path.endswith(f"/actions/workflows/{tg.WORKFLOW}/runs?per_page={tg.RUNS}"):
            return {"workflow_runs": [{key: value for key, value in run.items() if key != "steps"} for run in self.runs]}
        if "/actions/runs/" in path:
            run = next(run for run in self.runs if f"/actions/runs/{run['id']}/jobs" in path)
            return {"jobs": [{"steps": [{"name": name, "conclusion": outcome, "completed_at": run["updated_at"]}
                                        for name, outcome in run["steps"].items()]}]}
        if method == "GET" and "/issues?" in path:
            return [issue for issue in self.issues if issue["state"] == "open"]
        if method == "POST" and path.endswith("/issues"):
            self.issues.append({"number": len(self.issues) + 1, "state": "open", "comments": [],
                                "user": {"login": tg.ISSUE_AUTHOR}, **body})
            return self.issues[-1]
        if method == "POST" and path.endswith("/comments"):
            self.issues[int(path.split("/")[-2]) - 1]["comments"].append(body["body"])
            return {}
        if method == "PATCH":
            self.issues[int(path.split("/")[-1]) - 1].update(body)
            return {}
        raise AssertionError(f"beklenmeyen istek: {method} {path}")


def _scan(ago: timedelta, *, saved="success", conclusion="failure"):
    """`ago` önce biten çalışma. Anahtar yokken iş kırmızı biter ama kayıt yazılır: tamamlanan tarama odur."""
    return {"conclusion": conclusion, "updated_at": _stamp(NOW - ago),
            "steps": {"Başlıkları sınıflandır": "success", tg.DONE_STEP: saved, "Sonuç": "failure"}}


def _round(hub, sent, now=NOW, fail=False):
    def send(text):
        if fail:
            raise OSError("posta yok")
        sent.append(text)

    return tg.check(hub, hub, send, now=now, repo="o/veri", own="o/vela")


def _mail_secrets(monkeypatch, **changed):
    """Üç zorunlu posta değişkeni (alıcı yazılmaz: posta gönderen adrese gider); `changed` bir değeri değiştirir."""
    values = {"POSTA_SUNUCU": "smtp.ornek.test", "POSTA_ADRES": "ben@ornek.test", "POSTA_SIFRE": "posta-anahtari",
              "POSTA_ALICI": "", **changed}
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_alert_is_sent_when_the_last_completed_scan_is_older_than_six_hours_and_only_once_per_outage():
    hub, sent = Hub(_scan(timedelta(hours=6, minutes=5))), []
    assert _round(hub, sent)["state"] == "uyarildi"
    assert len(sent) == 1 and "6 saat" in sent[0] and "2026-12-19 05:55 UTC" in sent[0]
    assert [issue["title"] for issue in hub.issues] == [tg.ISSUE_TITLE]
    later = NOW + timedelta(minutes=10)
    assert _round(hub, sent, later)["state"] == "kesinti" and len(sent) == 1  # aynı kesinti: yeniden gönderilmez
    assert len(hub.issues) == 1


def test_no_alert_while_the_last_completed_scan_is_newer_than_six_hours():
    hub, sent = Hub(_scan(timedelta(hours=5, minutes=50))), []
    assert _round(hub, sent)["state"] == "tamam"
    assert sent == [] and hub.issues == []
    assert not any(method != "GET" for method, _ in hub.calls)  # sadece okur


def test_a_run_is_a_completed_scan_only_when_its_save_step_succeeded():
    crashed = _scan(timedelta(minutes=20), saved="skipped")  # kayıt yazılamadan düşen çalışma
    probe = _scan(timedelta(hours=1), saved="skipped", conclusion="success")  # "dene": yeşil ama tarama değil
    cancelled = {"conclusion": "cancelled", "updated_at": _stamp(NOW - timedelta(hours=2)), "steps": {}}
    running = {"status": "in_progress", "conclusion": None, "updated_at": _stamp(NOW), "steps": {}}
    real = _scan(timedelta(hours=7))  # iş kırmızı bitti (anahtar yok) ama kayıt yazıldı
    hub = Hub(running, crashed, probe, cancelled, real)
    assert tg.last_completed(hub, "o/veri") == NOW - timedelta(hours=7)
    sent = []
    assert _round(hub, sent)["state"] == "uyarildi" and "7 saat" in sent[0]
    assert tg.last_completed(Hub(crashed, probe), "o/veri") is None  # bakılan çalışmaların hiçbiri tamamlanmadı
    assert "hiçbiri" in tg.message(None, NOW)


def test_recovery_closes_the_outage_tells_once_and_a_later_outage_alerts_again():
    hub, sent = Hub(_scan(timedelta(hours=8))), []
    _round(hub, sent)
    hub.runs.insert(0, {"id": 99, "status": "completed", **_scan(timedelta(minutes=5))})
    assert _round(hub, sent)["state"] == "duzeldi"
    assert hub.issues[0]["state"] == "closed" and len(hub.issues[0]["comments"]) == 1
    assert len(sent) == 2 and "yeniden tamamlandı" in sent[1]
    assert _round(hub, sent)["state"] == "tamam" and len(sent) == 2  # düzelme de bir kez söylenir
    much_later = NOW + timedelta(hours=7)
    assert _round(hub, sent, much_later)["state"] == "uyarildi" and len(sent) == 3 and len(hub.issues) == 2


def test_alert_that_could_not_be_sent_is_tried_again_in_the_next_round():
    hub, sent = Hub(_scan(timedelta(hours=9))), []
    with pytest.raises(OSError):
        _round(hub, sent, fail=True)
    assert hub.issues == []  # kesinti "bildirildi" diye işaretlenmedi
    assert _round(hub, sent)["state"] == "uyarildi" and len(sent) == 1


def test_without_a_sender_the_open_record_alone_is_the_alert():
    hub = Hub(_scan(timedelta(hours=9)))
    assert tg.check(hub, hub, None, now=NOW, repo="o/veri", own="o/vela")["state"] == "uyarildi"
    assert len(hub.issues) == 1 and "9 saat" in hub.issues[0]["body"]


def test_unreadable_runs_give_no_alert_and_the_next_round_decides():
    hub, sent = Hub(_scan(timedelta(hours=9)), fail=True), []
    assert _round(hub, sent)["state"] == "okunamadi"
    assert sent == [] and hub.issues == []


def test_missing_tokens_are_a_warning_not_a_failure(monkeypatch, capsys):
    for name in (tg.ENV_DATA, tg.ENV_OWN):
        monkeypatch.delenv(name, raising=False)
    assert tg.main([]) == 0
    assert "::warning::" in capsys.readouterr().out


def test_main_reports_a_failed_notification_without_printing_details(monkeypatch, capsys):
    monkeypatch.setenv(tg.ENV_DATA, "veri-anahtari")
    monkeypatch.setenv(tg.ENV_OWN, "depo-anahtari")
    _mail_secrets(monkeypatch)

    def broken(*args, **kwargs):
        raise smtplib.SMTPRecipientsRefused({"ben@ornek.test": (550, b"posta-anahtari reddedildi")})

    monkeypatch.setattr(tg, "check", broken)
    assert tg.main([]) == 1  # iş kırmızı biter: 10 dakika sonra yeniden denenir
    out = capsys.readouterr().out
    assert "SMTPRecipientsRefused" in out and "anahtari" not in out and "ornek" not in out


def test_trigger_workflow_runs_the_watchdog_with_secrets_by_name_only():
    text = (Path(__file__).parents[1] / "workflows" / "veri-tetik.yml").read_text(encoding="utf-8")
    assert "python3 .github/kontrol/tarama_gozcu.py" in text and "issues: write" in text
    for name in ("VELA_VERI_TETIK", *tg.ENV_MAIL):
        assert f"{name}: ${{{{ secrets.{name} }}}}" in text  # değer dosyada yok, sadece gizli değişkenin adı


def test_setup_trial_sends_one_test_notification_and_fails_when_no_channel_is_configured(monkeypatch, capsys):
    monkeypatch.setenv(tg.ENV_DATA, "veri-anahtari")
    monkeypatch.setenv(tg.ENV_OWN, "depo-anahtari")
    monkeypatch.setenv(tg.ENV_TRY, "1")
    monkeypatch.setattr(tg, "check", lambda *args, **kwargs: pytest.fail("denemede tarama durumuna bakılmaz"))
    for name in tg.ENV_MAIL:
        monkeypatch.delenv(name, raising=False)
    assert tg.main([]) == 1 and "::error::" in capsys.readouterr().out
    sent = []
    _mail_secrets(monkeypatch)
    monkeypatch.setattr(tg, "posta", lambda server, address, password, to="": sent.append)
    assert tg.main([]) == 0 and len(sent) == 1 and "deneme" in sent[0]


def test_setup_document_names_the_steps_and_the_narrowest_token_scope():
    text = (Path(__file__).parent / "DIS_ZAMANLAYICI.md").read_text(encoding="utf-8")
    # dış zamanlayıcının çağırdığı adres, anahtarın tek deposu ve tek izni, bildirim (e-posta) için gizli değişkenler
    assert "repos/yagiz-demir1/vela/actions/workflows/veri-tetik.yml/dispatches" in text
    assert "sadece `yagiz-demir1/vela`" in text and "Actions: Read and write" in text and "Başka hiçbir izin" in text
    assert all(f"`{name}`" in text for name in tg.ENV_MAIL) and "uygulama şifresi" in text and "vela-veri" in text
    assert "Telegram" not in text  # seçilen kanal e-posta: belgede başka kanalın adımı kalmaz


SECRET_SHAPES = (r"github_pat_[A-Za-z0-9_]{30,}", r"gh[pousr]_[A-Za-z0-9]{36,}")  # GitHub anahtarları


def test_no_file_in_the_repository_holds_text_shaped_like_a_github_key():
    import re
    import subprocess

    root = Path(__file__).parents[2]
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=False)
    if listed.returncode != 0:
        pytest.skip("git yok: dosya listesi alınamadı")
    shapes = re.compile("|".join(SECRET_SHAPES).encode())
    found = []
    for name in listed.stdout.decode().split("\0"):
        path = root / name
        if not name or not path.is_file() or path.stat().st_size > 2_000_000 or path.suffix in (".parquet", ".png", ".ico"):
            continue
        if shapes.search(path.read_bytes()):
            found.append(name)
    assert found == []


# --- kod incelemesi (öneri 477) ---


def test_record_opened_by_someone_else_neither_hides_an_outage_nor_fakes_a_recovery():
    """Depo herkese açık: aynı başlıklı kaydı herkes açabilir. Sadece işin kendi açtığı kayıt kesinti durumudur."""
    hub, sent = Hub(_scan(timedelta(hours=9))), []
    hub.issues.append({"number": 1, "state": "open", "comments": [], "title": tg.ISSUE_TITLE, "user": {"login": "yabanci"}})
    assert _round(hub, sent)["state"] == "uyarildi" and len(sent) == 1  # yabancının kaydı uyarıyı susturmaz
    healthy, quiet = Hub(_scan(timedelta(minutes=30))), []
    healthy.issues.append({"number": 1, "state": "open", "comments": [], "title": tg.ISSUE_TITLE, "user": {"login": "yabanci"}})
    assert _round(healthy, quiet)["state"] == "tamam" and quiet == [] and healthy.issues[0]["state"] == "open"


def test_scan_whose_save_step_succeeded_counts_even_when_the_run_was_cut_afterwards():
    """Kayıt yazıldıktan sonraki adımda zaman aşımına düşen ya da durdurulan çalışma da tamamlanmış taramadır."""
    cut = _scan(timedelta(hours=1), conclusion="timed_out")
    stopped = _scan(timedelta(hours=2), conclusion="cancelled")
    assert tg.last_completed(Hub(cut, _scan(timedelta(hours=7))), "o/veri") == NOW - timedelta(hours=1)
    assert tg.last_completed(Hub(stopped), "o/veri") == NOW - timedelta(hours=2)


def test_recovery_that_could_not_be_told_is_tried_again_and_the_record_stays_open():
    hub, sent = Hub(_scan(timedelta(hours=8))), []
    _round(hub, sent)
    hub.runs.insert(0, {"id": 99, "status": "completed", **_scan(timedelta(minutes=5))})
    with pytest.raises(OSError):
        _round(hub, sent, fail=True)
    assert hub.issues[0]["state"] == "open" and hub.issues[0]["comments"] == []  # düzelme "söylendi" sayılmadı
    assert _round(hub, sent)["state"] == "duzeldi" and len(sent) == 2 and hub.issues[0]["state"] == "closed"


def test_scan_runs_that_cannot_be_read_for_lack_of_permission_are_an_outage_told_once():
    """Tetikleyicinin anahtarı (VELA_VERI_TETIK) biterse taramalar başlamaz ve gözcü de okuyamaz: sessiz kalmasın."""
    import urllib.error

    hub, sent = Hub(_scan(timedelta(minutes=30))), []

    def denied(method, path, body=None):
        raise urllib.error.HTTPError(path, 401, "Unauthorized", None, None)

    def blind_round(now=NOW):
        return tg.check(denied, hub, sent.append, now=now, repo="o/veri", own="o/vela")

    assert blind_round()["state"] == "uyarildi" and len(sent) == 1 and "okuyamıyor" in sent[0] and "401" in sent[0]
    assert blind_round(NOW + timedelta(minutes=10))["state"] == "kesinti" and len(sent) == 1
    assert _round(hub, sent)["state"] == "duzeldi"  # anahtar yenilendi, tarama taze: kayıt kapanır


def test_setup_trial_needs_only_the_notification_secrets(monkeypatch, capsys):
    for name in (tg.ENV_DATA, tg.ENV_OWN):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(tg.ENV_TRY, "1")
    for name in tg.ENV_MAIL:
        monkeypatch.delenv(name, raising=False)
    assert tg.main([]) == 1  # deneme istendi ama kanal yok: belge "gelmezse iş kırmızı biter" diyor
    sent = []
    _mail_secrets(monkeypatch)
    monkeypatch.setattr(tg, "posta", lambda server, address, password, to="": sent.append)
    assert tg.main([]) == 0 and len(sent) == 1


# --- bildirim kanalı: e-posta (Yağız 19.12) ---


class Server:
    """Sahte posta sunucusu: bağlantıyı, girişi ve gönderilen postayı sırayla kaydeder."""

    log: list = []

    def __init__(self, host, port, timeout=None, context=None):
        Server.log.append(("connect", type(self).__name__, host, port, context is not None))

    def __enter__(self):
        return self

    def __exit__(self, *error):
        Server.log.append(("quit",))
        return False

    def starttls(self, context=None):
        Server.log.append(("starttls", context is not None))

    def login(self, user, password):
        if password == "yanlis":
            raise smtplib.SMTPAuthenticationError(535, b"reddedildi")
        Server.log.append(("login", user, password))

    def send_message(self, mail):
        Server.log.append(("mail", mail))


class Encrypted(Server):  # smtplib.SMTP_SSL: bağlantı baştan şifreli
    pass


class Plain(Server):  # smtplib.SMTP: şifreleme STARTTLS ile açılır
    pass


@pytest.fixture
def mailbox(monkeypatch):
    Server.log = []
    monkeypatch.setattr(tg.smtplib, "SMTP_SSL", Encrypted)
    monkeypatch.setattr(tg.smtplib, "SMTP", Plain)
    return Server.log


ALERT = "Haber taraması 7 saattir tamamlanmadı (sınır 6 saat). Son tamamlanan tarama: 2026-12-19 05:00 UTC."


def test_mail_goes_from_the_own_account_to_itself_over_a_link_encrypted_from_the_start(mailbox):
    tg.posta("smtp.ornek.test", "ben@ornek.test", "sifre")(ALERT)
    assert [entry[0] for entry in mailbox] == ["connect", "login", "mail", "quit"]
    assert mailbox[0] == ("connect", "Encrypted", "smtp.ornek.test", 465, True)
    assert mailbox[1] == ("login", "ben@ornek.test", "sifre")
    mail = mailbox[2][1]
    assert mail["From"] == mail["To"] == "ben@ornek.test"
    assert mail["Subject"] == "Vela: Haber taraması 7 saattir tamamlanmadı (sınır 6 saat)"  # konu = ilk cümle
    assert "Son tamamlanan tarama: 2026-12-19 05:00 UTC" in mail.get_content()
    # tarih ve kimlik başlığı gönderende yazılır: eksik başlıklı postayı alıcı sunucu şüpheli sayabilir
    assert mail["Date"] and mail["Message-ID"].endswith("@ornek.test>")


def test_mail_is_written_in_plain_ascii_on_the_wire_even_for_a_short_turkish_text(mailbox):
    """Sunucuya 8 bitlik gövde bildirilmez: Türkçe harfler konuda ve gövdede kodlanmış gider, okunurken geri çözülür."""
    tg.posta("smtp.ornek.test", "ben@ornek.test", "sifre")("Tarama gözcüsü deneme bildirimi: kanal çalışıyor.")
    mail = mailbox[2][1]
    assert bytes(mail).isascii()
    assert mail["Subject"] == "Vela: Tarama gözcüsü deneme bildirimi: kanal çalışıyor"
    assert mail.get_content().strip() == "Tarama gözcüsü deneme bildirimi: kanal çalışıyor."


def test_mail_can_go_from_a_separate_sending_account_to_another_address(mailbox):
    """Asıl hesabın şifresi hiç kullanılmasın diye: gönderen ayrı bir hesap, alıcı asıl adres (POSTA_ALICI)."""
    tg.posta("smtp.ornek.test", "gonderen@ornek.test", "sifre", "ben@ornek.test")(ALERT)
    mail = mailbox[2][1]
    assert mailbox[1] == ("login", "gonderen@ornek.test", "sifre")
    assert mail["From"] == "gonderen@ornek.test" and mail["To"] == "ben@ornek.test"


def test_mail_link_on_another_port_is_encrypted_before_the_login(mailbox):
    tg.posta("smtp.ornek.test:587", "ben@ornek.test", "sifre")(ALERT)
    assert mailbox[0] == ("connect", "Plain", "smtp.ornek.test", 587, False)
    assert [entry[0] for entry in mailbox] == ["connect", "starttls", "login", "mail", "quit"]
    assert mailbox[1] == ("starttls", True)  # şifresiz gönderim yok: giriş şifrelemeden sonra


def test_mail_that_the_server_refuses_is_an_error_so_the_alert_is_tried_again(mailbox):
    hub = Hub(_scan(timedelta(hours=9)))
    with pytest.raises(OSError):
        tg.check(hub, hub, tg.posta("smtp.ornek.test", "ben@ornek.test", "yanlis"), now=NOW, repo="o/veri", own="o/vela")
    assert hub.issues == [] and not any(entry[0] == "mail" for entry in mailbox)  # kesinti "bildirildi" sayılmadı
    assert tg.check(hub, hub, tg.posta("smtp.ornek.test", "ben@ornek.test", "sifre"), now=NOW, repo="o/veri",
                    own="o/vela")["state"] == "uyarildi"
    assert sum(entry[0] == "mail" for entry in mailbox) == 1 and len(hub.issues) == 1


def test_main_builds_the_mail_sender_from_the_secrets_and_only_when_all_three_are_set(monkeypatch, capsys):
    monkeypatch.setenv(tg.ENV_DATA, "veri-anahtari")
    monkeypatch.setenv(tg.ENV_OWN, "depo-anahtari")
    built, rounds = [], []
    monkeypatch.setattr(tg, "posta", lambda *settings: built.append(settings) or "gonderici")
    monkeypatch.setattr(tg, "check", lambda data, own_api, send, **rest: rounds.append(send) or {"state": "tamam", "text": ""})
    _mail_secrets(monkeypatch, POSTA_ALICI="baska@ornek.test")
    assert tg.main([]) == 0
    assert built == [("smtp.ornek.test", "ben@ornek.test", "posta-anahtari", "baska@ornek.test")] and rounds == ["gonderici"]
    _mail_secrets(monkeypatch, POSTA_SIFRE="")  # eksik değişken: gönderici yok, kesintide sadece kayıt açılır
    assert tg.main([]) == 0 and rounds == ["gonderici", None] and len(built) == 1
    assert "::notice::" in capsys.readouterr().out


def test_malformed_mail_server_setting_turns_the_job_red_without_printing_the_value(monkeypatch, capsys):
    monkeypatch.setenv(tg.ENV_DATA, "veri-anahtari")
    monkeypatch.setenv(tg.ENV_OWN, "depo-anahtari")
    _mail_secrets(monkeypatch, POSTA_SUNUCU="smtp.ornek.test:kapi")
    monkeypatch.setattr(tg, "check", lambda *args, **kwargs: pytest.fail("bozuk ayarla tur atılmaz"))
    assert tg.main([]) == 1  # kesinti gününe kalmadan görünür: iş her turda kırmızı biter
    out = capsys.readouterr().out
    assert "::error::" in out and "ornek" not in out
