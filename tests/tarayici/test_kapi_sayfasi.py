"""Sitenin kapısı (G-1315) gerçek tarayıcıda: iki kişi, iki gerçek program, tek adres.

İki program testte aynı ayar dosyalarını paylaşır; isteğin doğru kutuya gittiğini `tests/test_kapi.py` ölçer. Burada sayfanın
kapıyla birlikte çalıştığı denenir."""

import asyncio
import sys
import threading
import time
from ipaddress import ip_network
from pathlib import Path

import pytest
import uvicorn
from sayfa import GUIDE_SEEN_SCRIPT, PAGE_SIZE, AppPage
from sunucu import RunningServer, free_port
from test_ayarlar import open_section
from test_strateji_paneli import BATCH_ROWS
from test_uzun_is import held_batch  # noqa: F401  (fikstür)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sahte_supabase import KEY, FakeSupabase  # noqa: E402

from vela import site_mode  # noqa: E402
from vela.gate.app import Gate  # noqa: E402

IDS = {"ayse@example.com": "aaaaaaaa-0000-4000-8000-000000000001", "bora@example.com": "bbbbbbbb-0000-4000-8000-000000000002"}
PASSWORD = "gizli-sifre"


class BoxUrls:
    """Sunucudaki `http://kutu-{kisi}:8000` yerine: her kutu bu bilgisayarda ayrı portta."""

    def __init__(self, ports):
        self.ports = ports

    def format(self, kisi):
        return f"http://127.0.0.1:{self.ports[kisi]}"


@pytest.fixture
def site(browser, tmp_path, monkeypatch):
    cloud = FakeSupabase()
    cloud.users = {email: {"id": user, "password": PASSWORD} for email, user in IDS.items()}
    cloud.site_users = set(IDS.values())
    monkeypatch.setenv("VELA_BULUT_ADRESI", cloud.url)
    monkeypatch.setenv("VELA_BULUT_ANAHTARI", KEY)
    port = free_port()
    monkeypatch.setenv("VELA_WEB_ADRESI", f"http://127.0.0.1:{port}")
    monkeypatch.chdir(tmp_path)
    boxes = {user: RunningServer(tmp_path / user[:4]) for user in IDS.values()}
    gate = Gate(site_mode.address(), b"k" * 32, tmp_path / "kapi", full=tmp_path / "yer-yok",
                tunnel=ip_network("172.30.0.2"), box_url=BoxUrls({user: box.port for user, box in boxes.items()}))
    server = uvicorn.Server(uvicorn.Config(gate, host="127.0.0.1", port=port, log_level="warning", proxy_headers=False))
    thread = threading.Thread(target=server.run, daemon=True)
    context = browser.new_context(viewport=PAGE_SIZE, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    first, second = boxes.values()
    with first, second:
        thread.start()
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.02)
        app = AppPage(context.new_page(), f"http://127.0.0.1:{port}/")
        app.url, app.context = f"http://127.0.0.1:{port}/", context
        yield app
        context.close()
        for box in boxes.values():
            box.wait_idle()
        server.should_exit = True
        thread.join(10)
    cloud.close()


def sign_in(page, url, email):
    page.goto(url + "kapi/giris")
    page.fill("input[name=eposta]", email)
    page.fill("input[name=sifre]", PASSWORD)
    page.click("button")
    page.wait_for_selector("html[data-kip='web']")
    # Ayar betiği çalışmadan yazılan dil, betik yeni kişinin kutusuna geçerken silinirdi (G-1300) ve program İngilizce kalırdı.
    page.wait_for_function("() => window.velaAyarlariTazele")
    # Testler Türkçe metinleri arar; yeni kişide program İngilizce açılır.
    page.evaluate("() => localStorage.setItem('vela.dil', 'tr')")
    page.wait_for_function("() => localStorage.getItem('vela-gonderilecek') === '[]'")


def test_login_use_and_logout(site):
    page = site.page
    page.goto(site.url)
    assert page.url.endswith("/kapi/giris") and page.title() == "Sign in"  # tarayıcı Türkçe, sayfa yine İngilizce
    page.click("text=Türkçe")
    page.wait_for_selector("h1:text('Giriş yap')")
    sign_in(page, site.url, "ayse@example.com")
    site.open()
    with page.expect_response(lambda answer: "/api/arayuz-ayarlari" in answer.url and answer.request.method == "PUT") as saved:
        page.evaluate("() => localStorage.setItem('vela.tema', 'acik')")
    assert saved.value.status == 200
    assert saved.value.request.header_value("x-site-kutu")
    # G-1326: giriş kutuyu da hesaba bağladı; Ayarlar'da ayrıca giriş istenmez.
    account = page.evaluate("async () => (await fetch('/api/hesap')).json()")
    assert (account["eposta"], account["kalici"]) == ("ayse@example.com", True)
    page.click("#ayarlar")
    page.wait_for_selector("#ayarlar-penceresi[open]")
    open_section(site, "hesap")
    # Ayarlar penceresinin kendi formunda değil: bir ayar kutusunda Enter siteden çıkarmaz.
    assert page.locator("text=Siteden çık").evaluate("(button) => button.form.id") == "siteden-cikis"
    assert site.problems == []
    page.click("text=Siteden çık")
    page.wait_for_url("**/kapi/giris")
    page.goto(site.url)
    assert page.url.endswith("/kapi/giris")
    assert page.evaluate("() => localStorage.getItem('vela.tema')") is None  # ortak bilgisayarda ayar kalmaz
    # Çıkışla sayfanın kapanması arasında giden arka plan isteği (fiyatlar) 401 alır: oturum gerçekten bitmiştir.
    assert [problem for problem in site.problems if "401" not in problem] == []


def test_background_request_during_logout_does_not_leave_settings_behind(site, monkeypatch):
    """Oturum sunucuda bitti ama çıkışın cevabı yolda: o sırada 401 alan fiyat isteği sayfayı kendisi değiştirirse tarayıcı
    çıkışın "sakladıklarını sil" cevabını hiç işlemez, ayarlar ortak bilgisayarda kalırdı."""
    own_page = Gate._own_page

    async def slow_logout(self, scope, *rest):
        answer = await own_page(self, scope, *rest)
        if scope["path"] == "/kapi/cikis":
            await asyncio.sleep(1)
        return answer

    monkeypatch.setattr(Gate, "_own_page", slow_logout)
    page = site.page
    sign_in(page, site.url, "ayse@example.com")
    site.open()
    page.evaluate("() => localStorage.setItem('vela.tema', 'acik')")
    # "?cikis": sayfanın açılışta kendi istediği sürüm cevabı geç gelirse onunla karışmasın
    with page.expect_response(lambda answer: answer.url.endswith("/api/surum?cikis")) as during:
        page.evaluate("""() => { document.getElementById('siteden-cikis').requestSubmit();
                         setTimeout(() => fetch('/api/surum?cikis').catch(() => {}), 300); }""")
    assert during.value.status == 401
    page.wait_for_url("**/kapi/giris")
    assert page.evaluate("() => localStorage.getItem('vela.tema')") is None


def test_old_tab_of_another_person_reloads_instead_of_writing(site):
    old, url = site.page, site.url
    sign_in(old, url, "ayse@example.com")
    site.open()
    # Eski sekmenin açılıştan kalan istekleri araya girip sekmeyi denemeden önce yenilemesin.
    old.wait_for_load_state("networkidle")
    refused = []
    old.on("response", lambda answer: refused.append(answer.url) if answer.status == 409 else None)
    old.route("**/api/**", lambda route: route.continue_() if refused or "Gizli" in route.request.url else route.abort())
    new = site.context.new_page()
    site.context.clear_cookies()
    sign_in(new, url, "bora@example.com")
    new.wait_for_function("() => localStorage.getItem('vela-gonderilecek') === '[]'")
    with old.expect_navigation():
        with old.expect_response(lambda answer: answer.status == 409):
            old.evaluate("() => { fetch('/api/watchlists/Gizli', {method: 'PUT', headers: {'Content-Type': 'application/json'},"
                         " body: JSON.stringify({symbols: ['GARAN.IS']})}); }")
    old.wait_for_selector("html[data-kip='web']")
    assert "Gizli" not in old.evaluate("async () => (await fetch('/api/watchlists')).text()")


def test_old_tab_does_not_leave_its_settings_to_the_next_person(site):
    """Saklama sekmelerde ortak: eski sekmenin yazdığı değer yeni kişinin gönderilmemiş ayarı sanılmamalı."""
    old = site.page
    sign_in(old, site.url, "ayse@example.com")
    site.open()
    new = site.context.new_page()
    new.goto(site.url + "robots.txt")
    new.evaluate("() => localStorage.setItem('vela-kutu', 'boranin-kutusu')")  # öbür sekmede başkası girdi
    # "commit": yenilenme başlayınca yeter; yavaş makinede sayfanın bütünüyle yüklenmesi 10 saniyeyi aşıyor.
    with old.expect_navigation(wait_until="commit"):
        old.evaluate("() => { setTimeout(() => localStorage.setItem('vela.strateji.kod', 'eski sekmenin kodu')); }")
    old.wait_for_selector("html[data-kip='web']")
    assert old.evaluate("() => localStorage.getItem('vela.strateji.kod')") != "eski sekmenin kodu"


def test_page_that_missed_its_mark_recovers_on_the_first_save(site):
    page = site.page
    sign_in(page, site.url, "ayse@example.com")
    failing = [True]
    page.route("**/api/arayuz-ayarlari", lambda route: route.abort() if failing[0] and route.request.method == "GET"
               else route.continue_())
    site.open()
    failing[0] = False
    # Sayfa ilk kaydetmede kendisi yenilenir; `wait_for_function` yenilemeyi atlatır.
    page.wait_for_function("async () => (await fetch('/api/rehber/goruldu', {method: 'POST'})).status === 200")


def test_expired_session_opens_the_login_page(site):
    sign_in(site.page, site.url, "ayse@example.com")
    site.open()
    site.context.clear_cookies()
    site.page.evaluate("() => { fetch('/api/surum'); }")
    site.page.wait_for_url("**/kapi/giris")


def test_requests_refused_together_open_the_login_page_once(site):
    sign_in(site.page, site.url, "ayse@example.com")
    site.open()
    opened = []
    site.page.on("request", lambda request: opened.append(request.url) if request.url.endswith("/kapi/giris") else None)
    # Giriş sayfası geç gelsin: arada gelen öteki cevaplar yönlenmeyi yeniden başlatmamalı.
    site.page.route("**/kapi/giris", lambda route: (site.page.wait_for_timeout(500), route.continue_()))
    site.context.clear_cookies()
    site.page.evaluate("() => { for (let i = 0; i < 8; i += 1) setTimeout(() => fetch('/api/surum'), i * 30); }")
    site.page.wait_for_url("**/kapi/giris")
    assert len(opened) == 1


def start_long_batch(site):
    sign_in(site.page, site.url, "ayse@example.com")
    site.open()
    site.strategy_tab("toplu")
    site.page.wait_for_selector("#uzun-is", state="hidden")  # açılışın yavaş istekleri bitti
    site.page.wait_for_function("() => document.querySelectorAll('#toplu-evren option').length > 1")
    site.page.select_option("#toplu-evren", "Emtia")
    with site.page.expect_response(lambda answer: "/api/bekleyen/" in answer.url and answer.status == 202):
        site.page.click("#toplu-test-et")
    site.page.wait_for_selector("#uzun-is", state="visible")


def test_long_test_gets_its_result_through_the_gate(held_batch, site):  # noqa: F811
    release, runs = held_batch
    start_long_batch(site)
    release.set()
    site.page.wait_for_selector(BATCH_ROWS)
    assert site.page.get_attribute("#toplu-durum", "data-durum") == "tamam" and runs == [1]
    assert site.problems == []


def test_session_that_ends_during_a_long_test_opens_the_login_page(held_batch, site):  # noqa: F811
    start_long_batch(site)
    site.context.clear_cookies()
    site.page.wait_for_url("**/kapi/giris")
    held_batch[0].set()  # arka plandaki iş bitsin
