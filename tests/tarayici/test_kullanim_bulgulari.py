"""24.12 kullanım denemesinin (bulgular-12) ekran hataları: G-1490 görünen aralık, G-1491 çizimin yeri, G-1492 uzun
sermaye eğrisi, G-1494 işaretlerin ve uyarıların yeri."""

import re

import pytest
from test_cizim_araclari import chart_box, click, pick, saved, settle, tool, wait_count
from test_gostergeler import legend_has

from vela.web.app import STATIC_DIR

VISIBLE_BARS, RIGHT_GAP = 200, 5  # app.js: son 200 mum + sağda 5 mumluk boşluk


def add_indicator(app, name):
    app.page.click("#gostergeler")
    app.page.click(f'button[data-gosterge="{name}"]')
    app.page.wait_for_function(
        "(n) => document.querySelector(`#gosterge-listesi [data-ayar=\"${n}\"]`)?.closest('.gosterge-satiri')"
        ".querySelector('.degerler').textContent.length > 0", arg=name)


def candles(app, timeframe):
    return app.page.evaluate("async (tf) => (await (await fetch(`/api/candles?symbol=THYAO.IS&timeframe=${tf}`)).json())"
                             ".candles", timeframe)


def plot_width(app):
    """Çizim alanının genişliği: ilk bölmenin en geniş tuvali (fiyat ekseni hariç)."""
    return app.page.evaluate("""() => Math.max(...[...document.querySelectorAll('#grafik td:nth-child(2) canvas')]
        .map((c) => c.getBoundingClientRect().width))""")


def x_of(app, count, index):
    """Grafik son 200 mumla açıldıysa `index` sırasındaki mumun yatay yeri."""
    spacing = plot_width(app) / (VISIBLE_BARS + RIGHT_GAP + 1)
    return (index - (count - VISIBLE_BARS) + 0.5) * spacing


def to_weekly(app):
    app.page.click('#zaman-dilimleri button:text-is("1H")')
    app.page.wait_for_function("() => location.hash.endsWith('/1w')")
    app.wait_for_legend("THYAO.IS")


def test_chart_stays_on_the_newest_bars_with_two_indicators(app):
    app.open("#THYAO.IS/1d")
    add_indicator(app, "t3")
    add_indicator(app, "atr_yuzde")
    to_weekly(app)
    app.page.wait_for_function("() => [...document.querySelectorAll('#gosterge-listesi .degerler')]"
                               ".every((e) => e.textContent.length > 0)")
    settle(app)
    bars = candles(app, "1w")
    box = chart_box(app)
    for back in (1, 60, 150):
        bar = bars[len(bars) - back]
        app.page.mouse.move(box["x"] + x_of(app, len(bars), len(bars) - back), box["y"] + 200)
        price = f"{bar['close']:.2f}".replace(".", ",")
        app.page.wait_for_function("(p) => document.getElementById('mum-bilgisi').innerText.includes(p)", arg=price)
    assert app.problems == []


def test_drawing_keeps_its_date_on_the_weekly_chart(app):
    app.open("#THYAO.IS/1d")
    settle(app)
    days = candles(app, "1d")
    # Hafta ortası: haftalık mumların arasına düşer, sıra numarası kesirlidir.
    index = next(i for i in range(len(days) - 60, len(days)) if days[i]["time"] // 86400 % 7 == 6)  # çarşamba
    pick(app, "dikey")
    click(app, x_of(app, len(days), index), 250)
    wait_count(app, 1)
    drawing = saved(app, count=1)[0]
    assert drawing["points"][0]["time"] == days[index]["time"]
    app.page.keyboard.press("Escape")
    to_weekly(app)
    settle(app)
    weeks = candles(app, "1w")
    after = next(i for i, week in enumerate(weeks) if week["time"] > days[index]["time"])
    share = (days[index]["time"] - weeks[after - 1]["time"]) / (weeks[after]["time"] - weeks[after - 1]["time"])
    assert 0 < share < 1
    click(app, x_of(app, len(weeks), after - 1 + share), 250)
    app.page.wait_for_function("(id) => document.getElementById('grafik').dataset.seciliCizim === id", arg=drawing["id"])
    assert app.problems == []


def snapped_line(app, x, y, prices):
    """(x, y)'ye konan yatay çizgi muma çekildi mi? Çizgi denemeden sonra silinir."""
    before = len(saved(app))
    pick(app, "yatay")
    click(app, x, y)
    wait_count(app, before + 1)
    price = saved(app, count=before + 1)[-1]["points"][0]["price"]
    app.page.keyboard.press("Delete")
    wait_count(app, before)
    saved(app, count=before)
    return any(abs(price - own) < 1e-6 for own in prices)


def wait_text(app):
    wait_count(app, 2)
    return saved(app, count=2)


def test_magnet_pulls_only_near_a_bar_and_never_text(app):
    app.open("#THYAO.IS/1d")
    settle(app)
    app.page.click("#cizim-miknatis")
    bars = candles(app, "1d")
    x = x_of(app, len(bars), len(bars) - 100)
    prices = [bars[len(bars) - 100][key] for key in ("open", "high", "low", "close")]
    pick(app, "yatay")
    click(app, x, 8)  # mumların çok üstünde
    wait_count(app, 1)
    far = saved(app, count=1)[0]["points"][0]["price"]
    assert far > max(prices) and all(abs(far - price) > 1e-6 for price in prices)
    assert tool(app) == "imlec"
    # Yazı, çizginin mumun fiyatına çekildiği yerde bile tıklanan fiyatta kalır.
    near = next(y for y in range(40, 500, 10) if snapped_line(app, x, y, prices))
    pick(app, "metin")
    click(app, x, near)
    app.page.fill("#cizim-metin-girisi", "not")
    app.page.keyboard.press("Enter")
    app.page.wait_for_selector("#cizim-metin-girisi", state="detached")
    text = next(d for d in wait_text(app) if d["type"] == "metin")
    assert all(abs(text["points"][0]["price"] - price) > 1e-6 for price in prices)


def test_event_badges_follow_the_height_of_the_price_pane(app):
    app.open("#THYAO.IS/1w")
    app.page.wait_for_selector(".olay-isareti")
    add_indicator(app, "rsi")
    add_indicator(app, "macd")
    legend_has(app, "(14)")
    app.page.wait_for_function("""() => {
      const pane = document.querySelector('#grafik tr').getBoundingClientRect();
      const badges = [...document.querySelectorAll('.olay-isareti')];
      return badges.length > 0 && badges.every((b) => b.getBoundingClientRect().bottom <= pane.bottom + 1);
    }""")
    assert app.problems == []


def test_panel_limit_warning_leaves_by_itself(app):
    app.page.clock.install()
    app.open()
    app.page.evaluate("""async () => (await import('/static/js/dom.js')).setStatus('Sembol bulunamadı: x', true)""")
    assert "Sembol bulunamadı" in app.status()
    app.page.clock.run_for(9000)
    assert app.status().strip() == ""


@pytest.mark.parametrize("width", [320, 900])
def test_long_equity_curve_fits_from_first_to_last_day(app, width):
    """25 yıllık günlük eğri (6.500 nokta) dar alana da sığar; alan büyüyünce de bütünü görünür kalır (G-1492)."""
    app.open()
    shown = """() => { const r = window.egri.timeScale().getVisibleLogicalRange(); return [r.from, r.to]; }"""
    app.page.evaluate("""async (width) => {
      const { linesChart } = await import('/static/js/equity-chart.js');
      const box = document.createElement('div');
      box.id = 'egri-kutusu';
      box.style.cssText = `position:fixed;left:0;top:0;width:${width}px;height:200px`;
      document.body.append(box);
      const points = Array.from({ length: 6500 }, (_, i) => ({ time: 946684800 + i * 86400, value: 1 + i / 1000 }));
      window.egri = linesChart(box, [{ points, color: '--soluk' }, { points, color: '--parlak', width: 2 }]);
    }""", width)
    settle(app)
    first, last = app.page.evaluate(shown)
    assert first < 0.01 and last > 6498.99
    app.page.evaluate("() => { document.getElementById('egri-kutusu').style.width = '1300px'; }")
    settle(app)
    first, last = app.page.evaluate(shown)
    assert first < 0.01 and last > 6498.99
    assert app.problems == []


def test_every_equity_curve_uses_the_shared_fit():
    """Sermaye eğrisi çizen her sayfa ortak sığdırmayı kullanır; doğrudan `fitContent` yalnız fiyat grafiğinde kalır."""
    for name in ("equity-chart", "strategy", "strategy-factor"):
        text = (STATIC_DIR / "js" / f"{name}.js").read_text(encoding="utf-8")
        assert "fitCurve(" in text and "fitContent" not in text, name
    for name, shared in (("strategy-portfolio", "linesBox("), ("research", "historySummary("), ("report-charts", "linesChart(")):
        text = (STATIC_DIR / "js" / f"{name}.js").read_text(encoding="utf-8")  # G-1851, G-1854: eğriyi equity-chart'a çizdirir
        assert shared in text and "createChart" not in text and "addSeries" not in text and "fitContent" not in text, name


# ---------- Küçük bulgular (G-1495…G-1499) ----------

def alignment(app):
    """Listedeki sütunların sağ kenarı: başlık ve ilk satır; adın genişliği; yatay taşma."""
    return app.page.evaluate("""() => {
      const right = (sel) => document.querySelector(sel).getBoundingClientRect().right;
      const list = document.getElementById('sembol-listesi');
      return { head: [right('.liste-baslik .son-baslik'), right('.liste-baslik .degisim-baslik')],
        row: [right('#sembol-listesi .fiyat'), right('#sembol-listesi .degisim')],
        name: document.querySelector('#sembol-listesi .ad').getBoundingClientRect().width,
        overflow: list.scrollWidth - list.clientWidth };
    }""")


def test_own_list_columns_line_up_with_the_header(app):
    app.open()
    ready = alignment(app)
    assert ready["head"] == pytest.approx(ready["row"], abs=1)
    app.page.click("#yeni-liste")
    app.page.fill("#yeni-liste-adi", "Tek")
    app.page.press("#yeni-liste-adi", "Enter")
    app.page.click("#listeye-ekle")
    app.page.wait_for_selector("#sembol-listesi .liste-cikar")
    own = alignment(app)
    assert own["head"] == pytest.approx(own["row"], abs=1)
    assert own["overflow"] == 0 and own["name"] > 60
    assert app.problems == []


def test_search_box_loses_focus_after_enter(app):
    """Odak kutuda kalınca tarayıcının öneri listesi grafiğin üstünde açık kalıyordu."""
    app.open()
    app.page.fill("#sembol-ara", "GARAN")
    app.page.press("#sembol-ara", "Enter")
    app.wait_for_legend("GARAN.IS")
    assert app.page.evaluate("() => document.activeElement.id") != "sembol-ara"


def test_empty_and_very_large_panel_indicators_are_readable(app):
    def change(route):
        body = route.fetch().json()
        for line in body["series"]:
            line["points"] = [] if body["name"] == "obv" else [{**p, "value": 1155693598.82} for p in line["points"]]
        route.fulfill(json=body)

    app.page.route(re.compile(r"/api/indicator\?"), change)
    app.open("#THYAO.IS/1d")
    add_indicator(app, "pvt")
    add_indicator(app, "obv")
    values = app.page.locator("#gosterge-listesi .degerler").all_inner_texts()
    assert values == ["1,16 Mr", "bu sembolde veri yok"]
    background = app.page.evaluate("() => getComputedStyle(document.querySelector('.gosterge-satiri')).backgroundColor")
    assert background != "rgba(0, 0, 0, 0)"
    assert app.problems == []


def test_headers_stand_over_their_cells(app):
    app.open()
    aligned = app.page.evaluate("""() => ['#saglik-tablosu th:nth-child(2)', '#saglik-tablosu th:nth-child(5)',
      '#faktor-guncel-tablosu th:nth-child(6)'].map((sel) => getComputedStyle(document.querySelector(sel)).textAlign)""")
    assert aligned == ["left"] * 3


def test_same_alarm_is_refused_on_the_page(app):
    app.open()
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector("#alt-alarm", state="visible")
    app.page.fill("#alarm-seviye", "123.5")
    app.page.click("#alarm-ekle")
    row = "#alarm-tablosu tbody tr[data-id]"
    app.page.wait_for_selector(row)
    assert "THYAO.IS kapanışı 123.5 üstüne çıkınca" in app.page.inner_text(row)
    app.page.fill("#alarm-seviye", "123.5")
    app.page.click("#alarm-ekle")
    app.page.wait_for_function("() => document.getElementById('alarm-durum').innerText.includes('zaten kurulu')")
    assert app.page.locator(row).count() == 1


def test_missing_stocks_are_listed_with_their_reason(app):
    app.open()
    text = app.page.evaluate("""async () => {
      const { missingNodes } = await import('/static/js/strategy-factor.js');
      const box = document.createElement('div');
      box.append(...missingNodes({ 'A.IS': 'Finansal veri yok.', 'B.IS': 'Finansal veri yok.', 'C.IS': 'Zarar açıkladı.' }));
      return box.textContent;
    }""")
    assert "Sıralanmayan 3 hisse:" in text and "Finansal veri yok. A.IS, B.IS" in text and "Zarar açıkladı. C.IS" in text


@pytest.mark.parametrize(("language", "month"), [("tr", "Mar 2027"), ("de", "März 2027"), ("en", "Mar 2027")])
def test_calendar_month_is_written_in_the_chosen_language(app, language, month):
    app.page.add_init_script(f"localStorage.setItem('vela.dil', '{language}')")
    app.open()
    assert app.page.evaluate("async () => (await import('/static/js/calendar.js')).periodText('2027-03')") == month
