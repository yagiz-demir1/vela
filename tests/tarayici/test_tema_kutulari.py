"""G-1360 (Yağız 24.12): hiçbir düğme ya da kutu tarayıcının gri varsayılan görünümünde kalmaz; iki temada da
programın renklerini kullanır (ilk görülen yer: Finansallar → Benzer şirketlerle karşılaştırma)."""

import pytest
from test_tema_uyumu import set_theme

# Tarayıcının varsayılan görünümü "outset" (düğme) ya da "inset" (metin kutusu) kenarlıktır.
NATIVE = """() => [...document.querySelectorAll('button, input, select, textarea')].filter((e) => {
  if (['checkbox', 'radio', 'color', 'range', 'file', 'hidden'].includes(e.type)) return false;
  const s = getComputedStyle(e);
  return ['inset', 'outset'].includes(s.borderTopStyle) && parseFloat(s.borderTopWidth) > 0;
}).map((e) => e.id || e.outerHTML.slice(0, 80))"""

# Öğenin zemini, temanın verilen değişkeniyle aynı mı?
USES = """([selector, name]) => {
  const probe = document.body.appendChild(document.createElement('div'));
  probe.style.background = `var(${name})`;
  const wanted = getComputedStyle(probe).backgroundColor;
  probe.remove();
  return getComputedStyle(document.querySelector(selector)).backgroundColor === wanted;
}"""


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_no_control_keeps_the_browser_default_look(app, theme):
    set_theme(app, theme)
    assert app.page.evaluate(NATIVE) == []
    assert app.problems == []


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_comparison_controls_use_theme_colours(app, theme):
    set_theme(app, theme, "#THYAO.IS/finansallar")
    app.page.wait_for_selector("#finansal-tablo tbody tr")
    app.page.click("#karsilastir")
    assert app.page.evaluate(USES, ["#karsilastirma-ekle", "--kontrol"])
    assert app.page.evaluate(USES, ["#karsilastir", "--kontrol-ust"])  # açık
    assert app.page.evaluate(NATIVE) == []
    assert app.problems == []


def test_a_control_without_its_own_style_still_follows_the_theme(app):
    """Sonradan eklenen sınıfsız bir düğme de gri kalmaz."""
    app.open()
    app.page.evaluate("() => { const b = document.createElement('button'); b.id = 'yeni'; document.body.append(b); }")
    assert app.page.evaluate(USES, ["#yeni", "--kontrol"])
    assert app.page.evaluate(NATIVE) == []
    assert app.problems == []
