"""Site kipi (G-1300): `VELA_WEB_ADRESI` verilince program alan adının arkasında, kutu içinde çalışır.

Ayar yokken hiçbir şey değişmez: `test_web_api.py`deki kendi sayfa testleri aynen durur; burada da ayarsız cevaplar
karşılaştırılır. Kutu dosyalarının testi `test_site_kutusu.py`de, sayfanınki `tarayici/test_site_kipi_sayfasi.py`de.
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from vela import site_mode
from vela.data import pack_sync
from vela.web import __main__ as start
from vela.web.app import create_app
from vela.web.factor_api import data_notes

SITE = "https://u1.velmast.com"
INSIDE = "http://u1.velmast.com"  # tünel isteği kutuya http ile getirir, Host adı alan adıdır
SETTINGS = "/api/arayuz-ayarlari"


def client(tmp_path, base_url=INSIDE, **options) -> TestClient:
    return TestClient(create_app(store_root=tmp_path / "depo"), base_url=base_url, **options)


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)
    monkeypatch.chdir(tmp_path)  # kutunun kimliği çalışma klasörüne yazılır


@pytest.mark.parametrize("base_url, origin, status", [
    (INSIDE, SITE, 200),
    (INSIDE, None, 200),
    ("http://U1.Velmast.com", SITE, 200),                      # ad büyük/küçük harf ayırmaz
    ("http://u1.velmast.com:443", SITE, 200),                  # https'in kendi portu
    (INSIDE, "http://u1.velmast.com", 403),                    # sayfa https'tedir
    (INSIDE, "https://u2.velmast.com", 403),                   # başka kişinin kutusu
    (INSIDE, "https://velmast.com", 403),
    (INSIDE, "https://u1.velmast.com.kotu.example", 403),
    (INSIDE, "null", 403),
    ("http://u2.velmast.com", SITE, 403),
    ("http://u1.velmast.com:8000", SITE, 403),
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000", 403),   # site kipinde bilgisayarın kendi adı geçmez
])
def test_only_the_site_address_is_our_own_page(tmp_path, site, base_url, origin, status):
    headers = {"Origin": origin} if origin else {}
    response = client(tmp_path, base_url).put(SETTINGS, json={"ayarlar": {"vela.tema": "acik"}}, headers=headers)
    assert response.status_code == status, response.text


def test_forwarded_headers_do_not_change_the_decision(tmp_path, site):
    headers = {"Origin": SITE, "X-Forwarded-Host": "u1.velmast.com", "X-Forwarded-Proto": "https"}
    assert client(tmp_path, "http://kotu.example").put(SETTINGS, json={}, headers=headers).status_code == 403


def test_without_the_setting_the_site_address_is_refused(tmp_path, monkeypatch):
    for value in (None, ""):
        monkeypatch.delenv("VELA_WEB_ADRESI", raising=False)
        if value is not None:
            monkeypatch.setenv("VELA_WEB_ADRESI", value)
        assert client(tmp_path).put(SETTINGS, json={}, headers={"Origin": SITE}).status_code == 403


@pytest.mark.parametrize("value", [
    "u1.velmast.com", "http://u1.velmast.com", "https://", "https://u1.velmast.com/uygulama", "https://a@velmast.com",
    "https://velmast.com?x=1", "https://velmast.com:abc", "ftp://velmast.com", "https://u1.velmast.com, https://b.com",
])
def test_wrong_address_stops_the_program(tmp_path, monkeypatch, value):
    """Yanlış yazılmış ayar masaüstü kipine düşmez: program açılmaz."""
    monkeypatch.setenv("VELA_WEB_ADRESI", value)
    with pytest.raises(ValueError, match="VELA_WEB_ADRESI"):
        create_app(store_root=tmp_path / "depo")


# --- Dinlenen ad ---------------------------------------------------------------------------------------------------

@pytest.fixture
def started(monkeypatch):
    """`python -m vela.web`i sunucu açmadan çalıştırır; döner: uvicorn'a verilen seçenekler ve açılan sayfalar."""
    runs, pages = [], []
    monkeypatch.setattr(start.uvicorn, "run", lambda app, **options: runs.append(options))
    monkeypatch.setattr(start, "create_app", lambda: None)

    class Timer:
        def __init__(self, seconds, action, args=()):
            pages.append(args)

        def start(self):
            pass

    monkeypatch.setattr(start.threading, "Timer", Timer)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["vela.web", *args])
        start.main()
        return runs[-1], pages
    return run


def test_desktop_listens_only_on_this_computer(started):
    options, pages = started()
    assert options["host"] == "127.0.0.1" and len(pages) == 1


def test_outside_address_needs_site_mode(started, monkeypatch, capsys):
    with pytest.raises(SystemExit):
        started("--adres", "0.0.0.0")
    assert "VELA_WEB_ADRESI" in capsys.readouterr().err
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)
    options, pages = started("--adres", "0.0.0.0")
    assert options["host"] == "0.0.0.0" and pages == []  # sunucuda tarayıcı açılmaz


def test_site_mode_still_listens_on_this_computer_by_default(started, site):
    assert started()[0]["host"] == "127.0.0.1"


# --- Kapalı işler --------------------------------------------------------------------------------------------------

CLOSED = [("GET", "/api/yedek"), ("POST", "/api/yedek"), ("POST", "/api/yedek/yukle"), ("POST", "/api/yedek/geri-yukle"),
          ("POST", "/api/yedek/klasor"), ("POST", "/api/hatalar/klasor"), ("POST", "/api/hatalar/rapor"),
          ("POST", "/api/veri-guncelleme")]


@pytest.mark.parametrize("method, path", CLOSED)
def test_desktop_jobs_are_closed_on_the_site(tmp_path, site, monkeypatch, method, path):
    for name in ("vela.web.error_log.open_folder", "vela.web.backup.create_backup", "vela.web.backup.save_upload"):
        monkeypatch.setattr(name, lambda *a, **k: pytest.fail("kapalı iş çalıştı"))
    for address in (path, path + "/"):
        assert client(tmp_path).request(method, address, headers={"Origin": SITE}, json={}).status_code == 404


def test_closed_jobs_still_exist_on_the_desktop(tmp_path):
    """Yukarıdaki 404 yanlış yazılmış bir adresten gelmesin: ayarsız aynı adresler vardır (başka siteye 403)."""
    desktop = client(tmp_path, "http://127.0.0.1:8000")
    for method, path in CLOSED:
        response = desktop.request(method, path, headers={"Origin": "https://kotu.example"}, json={"ad": "x"})
        assert response.status_code == (200 if method == "GET" else 403), path


def test_data_state_and_error_log_stay_open_on_the_site(tmp_path, site):
    for path in ("/api/veri-guncelleme", "/api/hatalar", "/api/hatalar/metin"):
        assert client(tmp_path).get(path).status_code == 200, path


def test_update_check_never_asks_github_on_the_site(tmp_path, site, monkeypatch):
    monkeypatch.setattr("vela.web.version._fetch_json", lambda url: pytest.fail("GitHub'a soruldu"))
    assert client(tmp_path).get("/api/guncelleme").json() == {"durum": "yok"}


def test_version_tells_the_page_it_is_a_site(tmp_path, monkeypatch):
    assert "kip" not in client(tmp_path).get("/api/surum").json()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VELA_WEB_ADRESI", SITE)
    assert client(tmp_path).get("/api/surum").json()["kip"] == "web"
    monkeypatch.setenv("VELA_SURUM", "2f535ea1234 2026-12-23")  # kutu kurulurken yazılır (Dockerfile)
    assert client(tmp_path).get("/api/surum").json() == {"sha": "2f535ea", "date": "2026-12-23", "source": "site",
                                                         "kip": "web", "name": "0.1.1"}


# --- Veri paketi ---------------------------------------------------------------------------------------------------

def test_pack_is_only_read_on_the_site(tmp_path, site, monkeypatch):
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "anahtar")
    monkeypatch.setattr(pack_sync, "default_get", lambda *a, **k: pytest.fail("paket indirildi"))
    monkeypatch.setattr(pack_sync.threading, "Thread", lambda *a, **k: pytest.fail("arka plan işi açıldı"))
    folder = tmp_path / "paket"
    folder.mkdir()
    (folder / pack_sync.STATE_FILE).write_text(json.dumps({"checked": "2026-12-01T04:00:00"}), encoding="utf-8")
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    assert pack_sync.sync(folder, force=True) == {"checked": "2026-12-01T04:00:00"}
    assert pack_sync.sync_only("haber-icerik.json", folder) == {"error": "", "downloaded": 0}
    pack_sync.sync_in_background(folder)
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == before


def test_page_does_not_ask_for_sign_in_when_the_pack_is_shared(tmp_path, site):
    """Paketi sunucu indirir: hesapla giriş yapmamış kişiye "paket kapalı, giriş yap" denmez."""
    folder = tmp_path / "paket"
    folder.mkdir()
    (folder / "icerik.json").write_text(json.dumps({"date": "2026-12-22", "symbols": 3, "files": {}}), encoding="utf-8")
    state = pack_sync.status(folder)
    assert state["anahtar"] is True and state["anahtar_yeri"] == "site" and state["onay"] is False
    assert pack_sync.why_missing() == "site"


def test_unreadable_pack_is_not_hidden_on_the_site(tmp_path, site):
    """Paket yoksa ya da okunamıyorsa test sonucu bunu söyler; giriş yapmayı önermez."""
    state = pack_sync.status(tmp_path / "yok")
    assert state["anahtar"] is False and state["anahtar_yeri"] == "site"
    data = {"finansal": {}, "yahoo": [], "eksik": [], "paket": {"anahtar": False, "tarih": None}, "imza": {"fiyat": "a", "finansal": "b"}}
    note = data_notes(data)[0]
    assert "sunucuda okunamıyor" in note and "giriş" not in note


# --- Kutunun kimliği ------------------------------------------------------------------------------------------------

def test_box_id_stays_the_same_and_differs_between_boxes(tmp_path, site, monkeypatch):
    seen = []
    for person in ("u1", "u1", "u2"):
        (tmp_path / person).mkdir(exist_ok=True)
        monkeypatch.chdir(tmp_path / person)
        seen.append(client(tmp_path).get(SETTINGS).json()["kutu"])
    assert seen[0] == seen[1] != seen[2] and len(seen[0]) == 32


def test_box_id_is_never_empty_after_an_interrupted_write(tmp_path, monkeypatch):
    """Boş kimlikte sayfa önceki kişinin ayarlarını atmaz: yarım kalan yazma boş dosya bırakmaz, boş dosya yenilenir."""
    monkeypatch.chdir(tmp_path)
    file = tmp_path / site_mode.BOX_ID_FILE

    def full_disk(*_args, **_kwargs):
        raise OSError(28, "disk dolu")

    with monkeypatch.context() as patch:
        patch.setattr("os.replace", full_disk)
        with pytest.raises(OSError):
            site_mode.box_id()
    assert not file.exists()
    file.parent.mkdir(exist_ok=True)
    file.write_text("\n", encoding="utf-8")
    first = site_mode.box_id()
    assert len(first) == 32 and site_mode.box_id() == first == file.read_text(encoding="utf-8")


def test_box_id_is_the_same_for_requests_that_come_together(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with ThreadPoolExecutor(16) as pool:
        assert len(set(pool.map(lambda _: site_mode.box_id(), range(64)))) == 1


def test_desktop_page_and_settings_carry_no_site_mark(tmp_path):
    desktop = client(tmp_path, "http://127.0.0.1:8000")
    assert "data-kip" not in desktop.get("/").text.split(">")[1] and "kutu" not in desktop.get(SETTINGS).json()


def test_first_answer_already_says_it_is_a_site(tmp_path, site):
    """Ayrı bir isteğe kalsaydı o istek düşünce masaüstü düğmeleri görünürdü."""
    page = client(tmp_path).get("/")
    assert '<html data-kip="web" lang="tr">' in page.text and page.headers["cache-control"] == "no-cache"


# --- Arama motorları -----------------------------------------------------------------------------------------------

def test_every_answer_is_closed_to_search_engines(tmp_path, site, monkeypatch):
    monkeypatch.setattr("vela.web.index_api.explorer_tree", lambda: 1 / 0)
    page = client(tmp_path, raise_server_exceptions=False)
    answers = {"/": 200, "/static/js/app.js": 200, "/api/surum": 200, "/api/yedek": 404, "/olmayan": 404,
               "/api/explorer": 500, "/robots.txt": 200}
    for path, status in answers.items():
        response = page.get(path)
        assert response.status_code == status, path
        assert response.headers.get_list("x-robots-tag") == ["noindex, nofollow"], path
    refused = page.put(SETTINGS, json={}, headers={"Origin": "https://kotu.example"})
    assert refused.status_code == 403 and refused.headers["x-robots-tag"] == "noindex, nofollow"


def test_robots_file_closes_everything(tmp_path, site):
    response = client(tmp_path).get("/robots.txt")
    assert response.text == "User-agent: *\nDisallow: /\n" and response.headers["content-type"].startswith("text/plain")


def test_desktop_answers_are_unchanged(tmp_path):
    desktop = client(tmp_path, "http://127.0.0.1:8000")
    assert "x-robots-tag" not in desktop.get("/").headers
    assert desktop.get("/robots.txt").status_code == 404


def test_address_is_normalised(monkeypatch):
    monkeypatch.setenv("VELA_WEB_ADRESI", " https://U1.velmast.com:443/ ")
    assert site_mode.address().origin == SITE
    monkeypatch.setenv("VELA_WEB_ADRESI", "http://127.0.0.1:8123")  # sunucuya koymadan yerelde deneme
    assert site_mode.address().origin == "http://127.0.0.1:8123"
