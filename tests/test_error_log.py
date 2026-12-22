"""G-185: hata kaydı. Sunucu ve arayüz hataları bu bilgisayarda bir dosyaya yazılır, Ayarlar'da görünür.

Dışarı hiçbir şey gönderilmez; kayıt sadece kullanıcı kopyalayıp paylaşırsa başkasına gider.
"""

import json
import os
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from vela.web import error_log
from vela.web.app import check_own_page

OWN = {"Origin": "http://127.0.0.1:8000"}
BASE = "http://127.0.0.1:8000"


def small_app(**options) -> FastAPI:
    app = FastAPI()
    error_log.register_error_log_routes(app, check_own_page=check_own_page, **options)

    @app.get("/patla")
    def explode():
        raise ZeroDivisionError("sıfıra bölme")

    @app.get("/bilinen")
    def known():
        raise HTTPException(404, "yok")

    return app


def test_log_file_follows_the_setting():
    assert error_log.log_path() == Path(os.environ["VELA_HATA_DOSYASI"])


def test_record_appends_one_json_line_with_time_source_and_version():
    entry = error_log.record("sunucu", "ValueError: kötü", "Traceback ...", where="GET /api/x")
    lines = error_log.log_path().read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    saved = json.loads(lines[0])
    assert saved == entry
    assert saved["kaynak"] == "sunucu" and saved["mesaj"] == "ValueError: kötü" and saved["yer"] == "GET /api/x"
    assert saved["zaman"].endswith("Z") and "surum" in saved


def test_read_entries_returns_newest_first_and_respects_limit():
    for number in range(5):
        error_log.record("arayuz", f"hata {number}")
    entries = error_log.read_entries(limit=3)
    assert [e["mesaj"] for e in entries] == ["hata 4", "hata 3", "hata 2"]


def test_broken_line_is_skipped():
    error_log.record("sunucu", "ilk")
    with error_log.log_path().open("a", encoding="utf-8") as handle:
        handle.write("{yarım satır\n")
    error_log.record("sunucu", "ikinci")
    assert [e["mesaj"] for e in error_log.read_entries()] == ["ikinci", "ilk"]


def test_file_is_trimmed_to_newest_entries_when_too_big(monkeypatch):
    monkeypatch.setattr(error_log, "MAX_BYTES", 4000)
    for number in range(100):
        error_log.record("sunucu", f"hata {number:03d}", "x" * 50)
    assert error_log.log_path().stat().st_size <= 4000
    messages = [e["mesaj"] for e in error_log.read_entries(limit=1000)]
    assert messages[0] == "hata 099"  # en yenisi kalır
    assert "hata 000" not in messages  # en eskisi silinir


def test_long_fields_are_cut():
    entry = error_log.record("arayuz", "m" * 50_000, "d" * 50_000)
    assert len(entry["mesaj"]) <= error_log.MAX_FIELD + 1 and len(entry["ayrinti"]) <= error_log.MAX_FIELD + 1


def test_secrets_are_hidden():
    entry = error_log.record("sunucu", "istek başarısız: ?key=AIzaSyA1234567890abcdefghijklmnopqrstu",
                             "GEMINI_API_KEY=gizli-deger-123\nAuthorization: Bearer ghp_abcdefghijklmnopqrstuvwxyz0123")
    text = json.dumps(entry)
    for secret in ("AIzaSyA1234567890", "gizli-deger-123", "ghp_abcdefghijklmnop"):
        assert secret not in text
    assert "***" in entry["mesaj"]


def test_clear_empties_the_log():
    error_log.record("sunucu", "bir")
    error_log.clear()
    assert error_log.read_entries() == []


def test_text_export_is_readable_and_newest_first():
    error_log.record("sunucu", "eski", "satır 1\nsatır 2")
    error_log.record("arayuz", "yeni", where="app.js:10")
    text = error_log.as_text(error_log.read_entries())
    assert text.index("yeni") < text.index("eski")
    assert "[arayüz]" in text and "[sunucu]" in text and "satır 2" in text and "app.js:10" in text


def test_unhandled_server_error_is_logged_and_still_returns_500():
    client = TestClient(small_app(), base_url=BASE, raise_server_exceptions=False)
    assert client.get("/patla").status_code == 500
    entries = error_log.read_entries()
    assert len(entries) == 1
    assert entries[0]["kaynak"] == "sunucu" and "ZeroDivisionError" in entries[0]["mesaj"]
    assert entries[0]["yer"] == "GET /patla" and "Traceback" in entries[0]["ayrinti"]


def test_expected_http_errors_are_not_logged():
    client = TestClient(small_app(), base_url=BASE)
    assert client.get("/bilinen").status_code == 404
    assert error_log.read_entries() == []


def test_frontend_reports_are_saved_only_from_own_page():
    client = TestClient(small_app(), base_url=BASE)
    body = {"mesaj": "TypeError: x is undefined", "ayrinti": "at draw (chart.js:5)", "yer": "chart.js:5"}
    assert client.post("/api/hatalar", json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert error_log.read_entries() == []
    assert client.post("/api/hatalar", json=body, headers=OWN).status_code == 200
    entry = error_log.read_entries()[0]
    assert entry["kaynak"] == "arayuz" and entry["mesaj"] == body["mesaj"] and entry["yer"] == "chart.js:5"


def test_frontend_reports_are_rate_limited():
    client = TestClient(small_app(report_limit=3), base_url=BASE)
    codes = [client.post("/api/hatalar", json={"mesaj": f"h{n}"}, headers=OWN).status_code for n in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert len(error_log.read_entries()) == 3


def test_api_lists_exports_and_clears():
    error_log.record("sunucu", "bir")
    client = TestClient(small_app(), base_url=BASE)
    listing = client.get("/api/hatalar").json()
    assert listing["sayi"] == 1 and listing["toplam"] == 1 and listing["kayitlar"][0]["mesaj"] == "bir"
    error_log.record("sunucu", "iki")
    assert client.get("/api/hatalar?limit=1").json()["toplam"] == 2  # satır değerinde toplam görünür
    assert listing["dosya"] == str(error_log.log_path())
    text = client.get("/api/hatalar/metin")
    assert text.status_code == 200 and text.headers["content-type"].startswith("text/plain") and "bir" in text.text
    assert client.delete("/api/hatalar", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.delete("/api/hatalar", headers=OWN).status_code == 200
    assert client.get("/api/hatalar").json()["sayi"] == 0


def test_open_folder_uses_the_opener_and_only_from_own_page():
    opened = []
    client = TestClient(small_app(opener=opened.append), base_url=BASE)
    assert client.post("/api/hatalar/klasor", headers={"Origin": "http://evil.example"}).status_code == 403
    response = client.post("/api/hatalar/klasor", headers=OWN)
    assert response.status_code == 200
    assert opened == [error_log.log_path().parent.resolve()]
    assert error_log.log_path().parent.is_dir()


def test_uncaught_thread_and_main_errors_are_logged(monkeypatch):
    seen = []
    monkeypatch.setattr(threading, "excepthook", lambda args: seen.append("thread"))
    monkeypatch.setattr(sys, "excepthook", lambda *args: seen.append("main"))
    error_log.install_hooks()
    error_log.install_hooks()  # iki kez kurulsa da hata bir kez yazılır

    def fail():
        raise RuntimeError("arka plan işi çöktü")

    worker = threading.Thread(target=fail)
    worker.start()
    worker.join()
    try:
        raise KeyError("ana")
    except KeyError:
        sys.excepthook(*sys.exc_info())
    messages = [e["mesaj"] for e in error_log.read_entries()]
    assert messages == ["KeyError: 'ana'", "RuntimeError: arka plan işi çöktü"]
    assert seen == ["thread", "main"]  # önceki kanca da çalışır (vela_gunluk.txt'ye yazmaya devam)


def test_app_registers_error_log():
    from vela.web.app import create_app

    client = TestClient(create_app(source=lambda *a: None), base_url=BASE)
    assert client.get("/api/hatalar").status_code == 200


def test_quoted_secret_forms_are_hidden_but_error_names_stay():
    for text, secret in [("{'api_key': 'sk-abc123456'}", "sk-abc123456"), ("password='hunter2'", "hunter2"),
                         ('{"token": "abc123def"}', "abc123def"), ('GEMINI_API_KEY="AbCd1234"', "AbCd1234"),
                         ("VELA_VERI_ANAHTARI=github_pat_x", "github_pat_x"),
                         ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA")]:
        assert secret not in error_log.redact(text), text
    assert error_log.redact("KeyError: 0") == "KeyError: 0"
    assert error_log.redact("ValueError: monkey: banana") == "ValueError: monkey: banana"


def test_half_emoji_does_not_break_the_log():
    entry = error_log.record("arayuz", "kesik \ud83d", "yığın \ud83d")
    assert error_log.read_entries()[0]["mesaj"] == entry["mesaj"] == "kesik ?"


# G-919: tek tıkla sorun raporu


def save_report(opener=lambda folder: None):
    return TestClient(small_app(opener=opener), base_url=BASE).post("/api/hatalar/rapor", headers=OWN)


def test_report_file_has_computer_info_errors_and_startup_log(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "vela_gunluk.txt").write_text("eski satır\n" * 500 + "açılış satırı\nGEMINI_API_KEY=cokgizlideger\n", encoding="utf-8")
    error_log.record("sunucu", "rapordaki hata", "Traceback: ayrıntı")
    opened = []
    answer = save_report(opened.append).json()
    path = Path(answer["dosya"])
    text = path.read_text(encoding="utf-8-sig")
    assert path.parent == error_log.log_path().parent.resolve() and opened == [path.parent] and answer["acildi"] is True
    for expected in ("Sürüm:", "Sistem:", "Python:", "Veri anahtarı kayıtlı mı: hayır", "Gemini anahtarı kayıtlı mı: hayır", "rapordaki hata",
                     "Traceback: ayrıntı", "açılış satırı"):
        assert expected in text, expected
    assert "cokgizlideger" not in text
    assert text.count("eski satır") < error_log.REPORT_LOG_LINES + 1


def test_report_is_written_without_any_recorded_error_or_openable_folder():
    def broken(folder):
        raise OSError("dosya gezgini yok")
    answer = save_report(broken).json()
    assert answer["acildi"] is False
    assert "Kayıtlı hata yok" in Path(answer["dosya"]).read_text(encoding="utf-8-sig")


def test_report_only_from_own_page():
    client = TestClient(small_app(), base_url=BASE)
    assert client.post("/api/hatalar/rapor", headers={"Origin": "http://evil.example"}).status_code == 403


def test_key_values_never_enter_the_report(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gercek-gemini-degeri")
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "gercek-veri-degeri")
    text = Path(save_report().json()["dosya"]).read_text(encoding="utf-8-sig")
    assert "Gemini anahtarı kayıtlı mı: evet" in text and "Veri anahtarı kayıtlı mı: evet" in text and "gercek-" not in text


def test_user_name_in_paths_is_hidden_in_shared_text():
    for raw, shown in ((r'File "C:\Users\Ali Veli\AppData\x.py"', r'File "C:\Users\***\AppData\x.py"'),
                       (r"'C:\\Users\\ali\\x.csv'", r"'C:\\Users\\***\\x.csv'"),
                       ("/home/ali/vela/x.py", "/home/***/vela/x.py"), ("/Users/ali/x.py", "/Users/***/x.py"),
                       ("GET /api/users/list", "GET /api/users/list")):
        assert error_log.hide_user(raw) == shown
    error_log.record("sunucu", "bozuk dosya", r"C:\Users\ali\veri.csv okunamadı")
    assert "ali" not in TestClient(small_app(), base_url=BASE).get("/api/hatalar/metin").text
