"""12.12 (Yağız): tema ve arka plana uymayan yerler. İki temada yazı ile arkasındaki zemin arasındaki karşıtlık
(WCAG oranı) ölçülür; 3'ün altı okunmaz sayılır. Açık temada beyaz kalan yazılar (parametre ısı haritası, Finansallar
çubuk grafikleri), siyah görünen renk kutuları ve beyaz kalan sermaye eğrisi buradan yakalanır."""

import pytest

# Sayfadaki görünür her yazının rengi ile arkasındaki (saydamlar üst üste katlanmış) zeminin karşıtlık oranı.
CONTRAST = """(args) => {
  const [scope, limit] = args;
  const parse = (s) => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;
    const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = ([r, g, b]) => { const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const blend = (top, bottom) => { const a = top[3]; return [0, 1, 2].map((i) => top[i] * a + bottom[i] * (1 - a)).concat(1); };
  const background = (node) => {
    const layers = [];
    for (let e = node; e; e = e.parentElement) {
      const color = parse(getComputedStyle(e).backgroundColor);
      if (color && color[3] > 0) { layers.push(color); if (color[3] >= 1) break; }
    }
    let base = document.documentElement.dataset.tema === 'acik' ? [255, 255, 255, 1] : [11, 11, 11, 1];
    for (let i = layers.length - 1; i >= 0; i -= 1) base = blend(layers[i], base);
    return base;
  };
  const bad = [];
  const seen = new Set();
  const root = document.querySelector(scope);
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!n.textContent.trim() || !el || seen.has(el)) continue;
    seen.add(el);
    if (el.closest('script, style, option, [hidden]')) continue;
    const box = el.getBoundingClientRect();
    if (box.width < 1 || box.height < 1) continue;
    const style = getComputedStyle(el);
    const svg = el instanceof SVGElement;
    const bg = background(svg ? el.ownerSVGElement.parentElement : el);
    const fg = blend(parse(svg ? style.fill : style.color), bg);
    const [a, b] = [lum(fg), lum(bg)];
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (ratio < limit) bad.push(`${el.tagName}.${el.getAttribute('class') || ''} "${n.textContent.trim().slice(0, 20)}" ${ratio.toFixed(2)}`);
  }
  return bad;
}"""


def set_theme(app, theme, address=""):
    # Kullanıcı gibi: tema açık sayfada seçilir, sonra sayfa yenilenir (ilk çizim temayı okur). Sayfa yüklenmeden
    # araya yazılan değer sayılmaz: `kalici.js` onu görmez ve dosyadaki kayıtlı tema geçerli olur (G-940).
    app.open(address)
    app.page.evaluate("(theme) => localStorage.setItem('vela.tema', theme)", theme)
    app.page.reload()
    app.wait_until_ready()
    assert app.page.evaluate("() => document.documentElement.dataset.tema") == theme


def unreadable(app, scope):
    return app.page.evaluate(CONTRAST, [scope, 3.0])


@pytest.mark.parametrize("theme", ["koyu", "acik", "gece", "grafit", "kahve", "krem", "buz"])
def test_financials_are_readable_in_every_theme(app, theme):
    set_theme(app, theme, "#THYAO.IS/finansallar")
    app.page.wait_for_selector("#egilim-grafik svg text.kategori", state="attached")
    app.page.click("#finansal-tablo tr[data-kalem='revenue'] button")
    app.page.wait_for_selector("#kalem-grafigi svg text.deger", state="attached")
    app.page.click("#karsilastir")
    app.page.wait_for_selector("#karsilastirma-tablo tbody tr")
    assert unreadable(app, "#finansallar") == []
    app.page.click("#finansal-ozet [data-grafik=tutar]")
    assert app.page.locator("#egilim-grafik circle.nokta").count() > 0
    assert unreadable(app, "#finansallar") == []


MAP_CODE = ('@strateji(ad="Tema haritası", parametreler={"hizli": 10, "yavas": 50})\n'
            'def harita(f, g, p):\n    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')


@pytest.mark.parametrize("theme", ["koyu", "acik"])
def test_param_search_heatmap_is_readable_in_both_themes(app, theme):
    """G-844: ısı haritası grafik altındaki Tarama sekmesinden Parametre aramaya taşındı."""
    set_theme(app, theme)
    status = app.page.evaluate("""async (code) => (await fetch('/api/research/start', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({source: 'parametre', request: '', code,
        universe: 'Emtia', cost_bps: 10, ranges: {hizli: {start: 5, stop: 15, step: 5}, yavas: {start: 40, stop: 60, step: 10}}})}))
        .status""", MAP_CODE)
    assert status == 200
    app.open_workshop("parametre")  # son parametre araması açılır
    app.page.wait_for_selector(".harita-tablosu td.h0, .harita-tablosu td.h1, .harita-tablosu td.h2, .harita-tablosu td.h3",
                               timeout=120_000)
    # sıradaki test yeni arama başlatabilsin (aynı anda tek araştırma oturumu çalışır)
    app._wait("() => document.getElementById('parametre-durum').dataset.durum === 'bitti'", None, 120_000, "Arama bitmedi")
    assert unreadable(app, ".harita-tablosu") == []


def test_empty_chart_color_boxes_show_the_current_theme_color(app):
    set_theme(app, "acik")
    app.page.click("#grafik-ayarlari-dugmesi")
    assert app.page.input_value("#grafik-renk-zemin") == "#ffffff"
    assert app.page.input_value("#grafik-renk-izgara") == "#ededf0"
    set_theme(app, "koyu")
    app.page.click("#grafik-ayarlari-dugmesi")
    assert app.page.input_value("#grafik-renk-zemin") == "#0b0b0b"
    assert app.problems == []
