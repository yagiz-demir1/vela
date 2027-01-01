"""Tarayıcı testlerinin ortak ayarları (G-079).

- `server`: sahte veriyle çalışan web sunucusu (bütün testler için bir tane).
- `browser`: Chrome ya da Chromium (bütün testler için bir tane).
- `app`: her test için yeni bir sayfa (`AppPage`): sayfayı açar, mum bilgisini okur, sorunları toplar.
  İlk açılış rehberi (G-201) görülmüş sayılır; `fresh_app` ilk kez açan kullanıcı gibidir (rehber görünür).

Playwright ya da tarayıcı yoksa testler atlanır (ör. Windows'ta kurulu değil). GitHub'daki testlerde ve ajanın
çalışmasında `VELA_TARAYICI_ZORUNLU=1` olur: o zaman atlamak yerine hata verilir, testler sessizce kaçmaz.
"""

import os

import pytest
from helpers import temporary_paths
from sunucu import RunningServer
from sayfa import GUIDE_SEEN_SCRIPT, PAGE_SIZE, AppPage, launch_browser


def skip_or_fail(reason: str) -> None:
    if os.environ.get("VELA_TARAYICI_ZORUNLU") == "1":
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    # Sunucu bütün testler boyunca açık. Test başına ayarlar (tests/conftest.py) her testin sonunda geri alınır;
    # o anda süren ya da sonradan gelen bir istek varsayılan yollara, yani depodaki .cache/prices ve veri/'ye
    # yazıyordu (08.12). Oturum boyunca geçerli geçici yollar bunu önler: geri alınan ayar bunlara döner.
    between_tests = tmp_path_factory.mktemp("testler_arasi")
    with pytest.MonkeyPatch.context() as session_settings:
        for name, value in temporary_paths(between_tests).items():
            session_settings.setenv(name, value)
        with RunningServer(tmp_path_factory.mktemp("depo")) as running:
            running.between_tests = between_tests
            yield running


@pytest.fixture(scope="session")
def browser():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        skip_or_fail("Playwright kurulu değil (pip install -r requirements-test.txt).")
    with sync_playwright() as playwright:
        try:
            opened = launch_browser(playwright)
        except RuntimeError as error:
            skip_or_fail(str(error))
        yield opened
        opened.close()


@pytest.fixture
def app(browser, server):
    context = browser.new_context(viewport=PAGE_SIZE, locale="tr-TR")
    context.add_init_script(GUIDE_SEEN_SCRIPT)
    page = AppPage(context.new_page(), server.url)
    yield page
    context.close()
    server.wait_idle()  # sayfanın son istekleri bu testin geçici dosyalarına yazılsın, sonrakine değil


@pytest.fixture
def fresh_app(browser, server):
    """Uygulamayı ilk kez açan kullanıcı: rehber görülmemiş (G-201). Testler Türkçe metni denetlediği için dil seçilmiş
    sayılır (G-1355: hiç ayar yoksa English açılır; onu `test_ilk_dil.py` dener)."""
    context = browser.new_context(viewport=PAGE_SIZE, locale="tr-TR")
    context.add_init_script("if (!localStorage.getItem('vela.dil')) localStorage.setItem('vela.dil', 'tr')")
    page = AppPage(context.new_page(), server.url)
    yield page
    context.close()
    server.wait_idle()
