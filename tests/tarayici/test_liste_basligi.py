"""G-911: izleme listesinin "Son" ve "Günlük" başlıkları değer sütunlarıyla hizalı kalır.

Windows'ta (WebView2) kaydırma çubuğu yer kaplar: liste kaydırılabilir olunca satırlar çubuk kadar sola kayıyor,
başlık kaymıyordu; "Günlük" başlığı çubuğun üstüne taşıp kesik görünüyordu. Test tarayıcısı çubukları gizler
(`--hide-scrollbars`), bu yüzden bu test çubukları gösteren ayrı bir tarayıcı açar.
"""

import pytest

from sayfa import GUIDE_SEEN_SCRIPT, launch_chromium

ALIGNMENT = """() => {
  const box = (selector) => document.querySelector(selector).getBoundingClientRect();
  const row = '#sembol-listesi li[data-sembol] > button';
  const text = document.createRange();
  text.selectNodeContents(document.querySelector('.liste-baslik .degisim-baslik'));
  return {
    son: [box('.liste-baslik .son-baslik').right, box(`${row} .fiyat`).right],
    degisim: [box('.liste-baslik .degisim-baslik').right, box(`${row} .degisim`).right],
    yazi: text.getBoundingClientRect().right,
    liste: box('#sembol-listesi').right,
    cubuk: document.getElementById('sembol-listesi').offsetWidth - document.getElementById('sembol-listesi').clientWidth,
    kayar: document.getElementById('sembol-listesi').scrollHeight > document.getElementById('sembol-listesi').clientHeight,
  };
}"""


@pytest.fixture(scope="module")
def scrollbar_browser(browser):
    """Ortak tarayıcıyla aynı Playwright'tan, kaydırma çubuklarını gösteren ikinci bir tarayıcı."""
    opened = launch_chromium(browser.browser_type, ignore_default_args=["--hide-scrollbars"])
    yield opened
    opened.close()


@pytest.mark.parametrize("width, height, scrolls", [(1280, 800, True), (1440, 900, True), (1280, 2400, False)])
def test_header_columns_line_up_with_values(scrollbar_browser, server, width, height, scrolls):
    page = scrollbar_browser.new_page(viewport={"width": width, "height": height}, locale="tr-TR")
    page.add_init_script(GUIDE_SEEN_SCRIPT)
    try:
        page.goto(server.url)
        page.wait_for_selector("#sembol-listesi li[data-sembol] .degisim", state="visible", timeout=20_000)
        result = page.evaluate(ALIGNMENT)
    finally:
        page.close()
    assert result["kayar"] == scrolls, result  # liste gerçekten kayıyor / kaymıyor
    assert abs(result["son"][0] - result["son"][1]) <= 1, result
    assert abs(result["degisim"][0] - result["degisim"][1]) <= 1, result
    assert result["yazi"] <= result["liste"] - result["cubuk"], result  # başlık yazısı çubuğun üstüne taşmaz
