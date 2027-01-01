"""G-2182…G-2188: fiyat grafiğinin okunabilirlik hataları (01.01.2027 incelemesi)."""

import json

ROWS = "#gosterge-listesi .gosterge-satiri"


def open_with(app, indicators, address="#THYAO.IS/1d"):
    app.open(address)
    app.page.evaluate("(v) => localStorage.setItem('vela.gostergeler', v)",
                      json.dumps([{"name": name, "params": params} for name, params in indicators]))
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(
        "(n) => { const all = [...document.querySelectorAll('#gosterge-listesi .degerler')];"
        " return all.length === n && all.every((el) => /\\d/.test(el.innerText)); }", arg=len(indicators))


# Fiyat bölmesinde yükselen/düşen mum renginde (tam opak) piksel sayısı.
CANDLE_PIXELS = """() => {
  const main = [...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientWidth > 300)[0];
  const data = main.getContext('2d').getImageData(0, 0, main.width, main.height).data;
  let found = 0;
  for (let i = 0; i < data.length; i += 4) {
    if ((data[i] === 0x26 && data[i + 1] === 0xa6 && data[i + 2] === 0x9a)
      || (data[i] === 0xef && data[i + 1] === 0x53 && data[i + 2] === 0x50)) found += 1;
  }
  return found;
}"""


def test_dragged_price_axis_does_not_hide_the_next_chart(app):
    """G-2182: eksen elle kaydırılınca otomatik ölçek kapanır; sonra yüklenen mumlar yine ekranda olmalı.

    Aynı sembolün haftalığıyla ölçülür: fiyatları ekran dışına itilenlerle aynıdır, sahte veride rastlantıyla görünmez."""
    app.open("#THYAO.IS/1d")
    box = app.page.locator("#grafik").bounding_box()
    x = box["x"] + box["width"] - 20
    y = box["y"] + box["height"] / 2
    app.page.mouse.move(x, y)
    app.page.mouse.down()
    app.page.mouse.move(x, y - 120, steps=5)  # ekseni ölçekle: otomatik ölçek kapanır
    app.page.mouse.up()
    x = box["x"] + box["width"] / 2
    app.page.mouse.move(x, y)
    app.page.mouse.down()
    app.page.mouse.move(x, y + 2000, steps=5)  # fiyatları ekranın dışına it
    app.page.mouse.up()
    app._wait(f"() => ({CANDLE_PIXELS})() === 0", None, 5_000, "Hazırlık: mumlar ekrandan çıkmadı")
    app.page.goto(app.base_url + "#THYAO.IS/1w")
    app.wait_for_legend("1H")
    app._wait(f"() => ({CANDLE_PIXELS})() > 200", None, 10_000, "Yeni yüklenen mumlar görünmüyor")
    assert not app.problems, app.problems


def test_panel_indicator_names_sit_in_their_own_pane(app):
    """G-2183: RSI ve MACD satırı kendi bölmesinde, ortalamanınki mum bilgisinin altında; pencere küçülünce de."""
    open_with(app, [("sma", {"window": 20}), ("rsi", {"window": 14}), ("macd", {})])
    check = """() => {
      const canvases = [...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientWidth > 300);
      const panes = [...new Map(canvases.map((c) => [Math.round(c.getBoundingClientRect().top), c.getBoundingClientRect()]))
        .values()].sort((a, b) => a.top - b.top);
      const rows = [...document.querySelectorAll('#gosterge-listesi .gosterge-satiri')].map((r) => r.getBoundingClientRect());
      return rows.length === 3 && rows.every((row, i) => row.top >= panes[i].top && row.bottom <= panes[i].bottom);
    }"""
    app._wait(check, None, 10_000, "Gösterge satırları kendi bölmesinde değil")
    size = app.page.viewport_size
    app.page.set_viewport_size({"width": size["width"], "height": size["height"] - 150})
    app._wait(check, None, 10_000, "Pencere küçülünce satırlar bölmesini izlemedi")
    # Düğmeler yeni yerinde de çalışır; gizlenen göstergenin bölmesi yoktur, satırı üstteki listeye döner.
    app.page.click("[data-goster=rsi]")
    app._wait("() => !document.querySelector('[data-goster=rsi]').closest('.gosterge-satiri').classList.contains('bolmede')",
              None, 10_000, "Gizlenen göstergenin satırı listeye dönmedi")
    assert not app.problems, app.problems


def test_several_averages_get_different_colors(app):
    """G-2184: kendi rengi seçilmemiş ortalamalar ayrı renkte; kullanıcının seçtiği renk değişmez."""
    open_with(app, [("sma", {"window": n}) for n in (20, 50, 100)])
    colors = app.page.eval_on_selector_all(f"{ROWS} .degerler span", "(all) => all.map((el) => el.style.color)")
    assert colors[0] == "rgb(41, 98, 255)"
    assert len(set(colors)) == 3
    app.page.evaluate("""() => localStorage.setItem('vela.gostergeler', JSON.stringify([20, 50].map((window) => (
      { name: 'sma', params: { window }, style: { sma: { color: '#123456', lineWidth: 2 } } }))))""")
    app.page.reload()
    app.wait_until_ready()
    app.page.wait_for_function(f"() => document.querySelectorAll('{ROWS} .degerler span').length === 2")
    colors = app.page.eval_on_selector_all(f"{ROWS} .degerler span", "(all) => all.map((el) => el.style.color)")
    assert colors == ["rgb(18, 52, 86)"] * 2
    assert not app.problems, app.problems


def draw_profile(app, x0, x1):
    app.page.click("#hacim-menusu-dugmesi")
    app.page.click('[data-arac="hacim-aralik"]')
    box = app.page.locator("#grafik").bounding_box()
    for x in (x0, x1):
        app.page.mouse.click(box["x"] + x, box["y"] + 200)
    app.page.wait_for_selector("#cizim-stili", state="visible")


def test_drawing_toolbar_does_not_cover_the_candle_values(app):
    """G-2185: çizim çubuğu mum bilgisiyle ve gösterge satırlarıyla kesişmez, grafiğin içinde kalır."""
    app.open("#THYAO.IS/1d")
    draw_profile(app, 300, 600)
    app.page.wait_for_timeout(250)  # açılış hareketi
    bar = app.page.locator("#cizim-stili").bounding_box()
    legend = app.page.locator(".mum-bilgisi-konteyner").bounding_box()
    chart = app.page.locator("#grafik").bounding_box()
    assert bar["y"] >= legend["y"] + legend["height"]
    assert chart["x"] <= bar["x"] and bar["x"] + bar["width"] <= chart["x"] + chart["width"]
    assert bar["y"] + bar["height"] <= chart["y"] + chart["height"]
    assert not app.problems, app.problems


# Profil etiketinin zemini (#f5d27a, %90) olan pikseller: [bilgi satırlarının altında, toplam].
LABEL_PIXELS = """() => {
  const rows = [...document.querySelectorAll('.mum-bilgisi > div > span, .gosterge-satiri')].map((r) => r.getBoundingClientRect());
  let [covered, total] = [0, 0];
  for (const canvas of [...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientWidth > 300)) {
    const box = canvas.getBoundingClientRect();
    const ratio = canvas.width / canvas.clientWidth;
    const data = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
    for (let i = 0; i < data.length; i += 4) {
      if (Math.abs(data[i] - 222) > 26 || Math.abs(data[i + 1] - 190) > 24 || Math.abs(data[i + 2] - 111) > 20) continue;
      const x = box.left + ((i / 4) % canvas.width) / ratio;
      const y = box.top + Math.floor(i / 4 / canvas.width) / ratio;
      total += 1;
      if (rows.some((r) => x > r.left && x < r.right && y > r.top && y < r.bottom)) covered += 1;
    }
  }
  return [covered, total];
}"""


def test_profile_label_moves_away_from_the_indicator_rows(app):
    """G-2186: "En yoğun fiyat" etiketi gösterge satırlarının altında kalmaz."""
    open_with(app, [("sma", {"window": n}) for n in (10, 20, 30, 50, 100, 200)])
    draw_profile(app, 20, 500)
    app.page.keyboard.press("Escape")
    app._wait(f"() => ({LABEL_PIXELS})()[1] > 1000", None, 10_000, "Etiket çizilmedi")
    covered, total = app.page.evaluate(LABEL_PIXELS)
    assert covered < total * 0.05, (covered, total)
    assert not app.problems, app.problems


def test_log_scale_choice_is_kept(app):
    """G-2187: log ölçek yenilemede açık kalır, kapatılınca kapalı kalır."""
    app.open("#THYAO.IS/1d")
    assert app.page.get_attribute("#log-olcek", "aria-pressed") == "false"
    for expected in ("true", "false"):
        app.page.click("#log-olcek")
        app.page.reload()
        app.wait_until_ready()
        assert app.page.get_attribute("#log-olcek", "aria-pressed") == expected
    assert not app.problems, app.problems


def test_pane_separators_follow_the_theme(app):
    """G-2188: bölme ayırıcısı temanın kenar renginde (önceden iki temada da parlak beyaz)."""
    open_with(app, [("rsi", {"window": 14})])
    for theme in ("koyu", "acik"):
        app.page.evaluate("(t) => localStorage.setItem('vela.tema', t)", theme)
        app.page.reload()
        app.wait_until_ready()
        app._wait("""() => {
          const probe = document.createElement('i');
          probe.style.color = 'var(--kenar)';
          document.body.append(probe);
          const wanted = getComputedStyle(probe).color;
          probe.remove();
          return [...document.querySelectorAll('#grafik tr td')].some((el) => el.colSpan > 1
            && getComputedStyle(el).backgroundColor === wanted);
        }""", None, 10_000, f"Ayırıcı tema renginde değil: {theme}")
    assert not app.problems, app.problems


def test_row_follows_the_real_pane_when_an_earlier_indicator_draws_nothing(app):
    """G-2183: çizgisi gizli RSI'nin bölmesi açılmaz; MACD satırı yine kendi (ilk alt) bölmesinde durur."""
    app.open("#THYAO.IS/1d")
    app.page.evaluate("""() => localStorage.setItem('vela.gostergeler', JSON.stringify([
      { name: 'rsi', params: { window: 14 }, style: { rsi: { color: '#2962ff', lineWidth: 1.5, hidden: true } } },
      { name: 'macd', params: {} }, { name: 'obv', params: {} }]))""")
    app.page.reload()
    app.wait_until_ready()
    app._wait("""() => {
      const tops = [...new Set([...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientWidth > 300)
        .map((c) => Math.round(c.getBoundingClientRect().top)))].sort((a, b) => a - b);
      const top = (name) => document.querySelector(`[data-ayar=${name}]`)?.closest('.gosterge-satiri').getBoundingClientRect().top;
      return tops.length >= 3 && Math.abs(top('macd') - tops[1] - 4) <= 2 && Math.abs(top('obv') - tops[2] - 4) <= 2;
    }""", None, 10_000, "Satırlar gerçek bölmesinde değil")
    assert not app.problems, app.problems


def test_label_leaves_with_a_right_aligned_profile(app):
    """Sağa yaslı profil solda görünümden çıkınca etiketi grafiğin kenarında kalmaz."""
    app.open("#THYAO.IS/1d")
    draw_profile(app, 300, 600)
    app.page.click('[data-profil-yonu="sag"]')
    app.page.keyboard.press("Escape")
    app._wait(f"() => ({LABEL_PIXELS})()[1] > 1000", None, 10_000, "Etiket çizilmedi")
    box = app.page.locator("#grafik").bounding_box()
    seen = []
    for _ in range(4):  # tek sürüklemenin yolu makineye göre değişebilir; kenara yapışan etiket dördünde de kalır
        app.page.mouse.move(box["x"] + 900, box["y"] + 120)
        app.page.mouse.down()
        app.page.mouse.move(box["x"] + 150, box["y"] + 120, steps=10)
        app.page.mouse.up()
        app.page.wait_for_timeout(500)
        seen.append(app.page.evaluate(LABEL_PIXELS)[1])
        if seen[-1] < 100:
            break
    assert seen[-1] < 100, f"Etiket profil gidince de ekranda kaldı (sürükleme başına etiket pikseli): {seen}"
    assert not app.problems, app.problems
