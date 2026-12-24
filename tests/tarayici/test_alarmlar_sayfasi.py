"""Alarmlar (06.12): kurma, kontrol, tetiklenme listesi ve sayı rozeti, aç/kapa, silme.

10.12 (Yağız): alarmlar ayrı sayfa değil, grafiğin altındaki panelde açılır.
19.12 (Yağız, G-852): açan düğme grafiğin sol araç çubuğunda, "H" düğmesinin eski yerinde (H kalktı)."""

from sunucu import END, START, fake_source

from vela.ui.alarms import trigger_dates

ROWS = "#alarm-tablosu tbody tr[data-id]"
EVENTS = "#alarm-olaylari tbody tr"


def open_alarms(app):
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector("#alt-alarm", state="visible")
    app.page.wait_for_function("() => !document.getElementById('alarm-tablosu').innerText.includes('Yükleniyor')")


def test_price_alarm_is_added_toggled_and_deleted(app):
    app.open()
    open_alarms(app)
    assert app.page.is_visible("#grafik")  # grafik açık kalır (alarm grafiğin altındaki panelde)
    assert "Henüz alarm yok" in app.page.inner_text("#alarm-tablosu")
    assert app.page.input_value("#alarm-sembol") == "THYAO.IS"  # grafikteki sembol
    assert float(app.page.input_value("#alarm-seviye")) > 0  # son kapanış

    app.page.fill("#alarm-seviye", "123.5")
    app.page.select_option("#alarm-yon", "altina")
    app.page.fill("#alarm-not", "destek")
    app.page.click("#alarm-ekle")
    app.page.wait_for_selector(ROWS)
    row = app.page.locator(ROWS).nth(0).inner_text()
    assert "THYAO.IS" in row and "123.5" in row and "destek" in row
    assert app.page.get_attribute("#alarm-durum", "data-durum") == "tamam"

    old_row = app.page.query_selector(ROWS)
    app.page.uncheck(f"{ROWS} input[data-islem='ac-kapa']")
    app.page.wait_for_function("() => fetch('/api/alarms').then(r => r.json()).then(b => !b.alarms[0].active)")
    # 08.12 (ara sıra zaman aşımı): aç/kapa sonrası tablo yeniden çizilir. Sil'e o çizimden önce basılırsa ikinci
    # basış yeni düğmeye denk gelir ve onay yeniden başlar; önce tablonun yenilenmesi beklenir.
    app.page.wait_for_function(f"(old) => document.querySelector('{ROWS}') !== old", arg=old_row)

    app.page.click(f"{ROWS} button[data-islem='sil']")
    app.page.click(f"{ROWS} button[data-islem='sil']")  # iki basışlı onay
    app.page.wait_for_function("() => document.getElementById('alarm-tablosu').innerText.includes('Henüz alarm yok')")
    assert app.problems == []


def test_form_errors_and_kind_fields(app):
    app.open()
    open_alarms(app)
    assert app.page.is_hidden("#alarm-formul")
    app.page.select_option("#alarm-tur", "kosul")
    assert app.page.is_visible("#alarm-formul") and app.page.is_hidden("#alarm-seviye")
    app.page.click("#alarm-ekle")
    assert "Koşulu yaz" in app.page.inner_text("#alarm-durum")
    app.page.fill("#alarm-formul", "rsi(14) <")  # sunucu formülü reddeder (400)
    app.page.click("#alarm-ekle")
    app.page.wait_for_function("() => document.getElementById('alarm-durum').innerText.includes('Geçersiz formül')")
    app.page.select_option("#alarm-tur", "strateji")
    assert app.page.is_visible("#alarm-strateji")
    app.page.click("#alarm-ekle")
    assert "strateji kaydet" in app.page.inner_text("#alarm-durum")
    # 400 cevabı beklenen; başka sorun olmamalı
    assert [p for p in app.problems if "/api/alarms" not in p and "400 (Bad Request)" not in p] == []


def test_check_shows_events_and_badge(app):
    app.open()
    # Geçmiş tarihli koşul alarmı; beklenen günler sahte veriden aynı kuralla hesaplanır.
    prices = fake_source("AAPL", START, END)
    level = round(float(prices["close"]["2026-10-01":].median()), 2)
    expected = trigger_dates({"kind": "kosul", "formula": f"close > {level}", "created_at": "2026-10-01"}, prices)
    assert expected  # sahte veride en az bir kez kesişir
    app.page.evaluate("""(level) => fetch('/api/alarms', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol: 'AAPL', kind: 'kosul', formula: `close > ${level}`, created: '2026-10-01' }) })""",
                      level)
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector(ROWS)
    app.page.click("#alarm-kontrol")
    app.page.wait_for_function("() => document.getElementById('alarm-durum').dataset.durum === 'tamam'")
    assert f"1 alarm kontrol edildi, {len(expected)} yeni tetiklenme" in app.page.inner_text("#alarm-durum")
    # Boş liste satırı da tek satırdır; gerçek olay satırlarını (üç hücreli) say.
    app.page.wait_for_function(
        "(n) => [...document.querySelectorAll('#alarm-olaylari tbody tr')].filter((r) => r.children.length === 3).length === n",
        arg=len(expected))
    event = app.page.locator(EVENTS).nth(0).inner_text()
    assert "AAPL" in event and ".".join(reversed(expected[-1].split("-"))) in event  # en yeni üstte
    assert "27.11.2026" in app.page.locator(ROWS).nth(0).inner_text()  # son kontrol günü
    # Sayfa açıkken olaylar görüldü sayılır: rozet gizli.
    app.page.wait_for_function("() => document.getElementById('alarm-sayisi').hidden")

    # Görülmemiş olay varken başka sekmeye geçilince yeniden açılışta rozet görünür.
    app.page.click("#sekme-kod")
    app.page.evaluate("""() => fetch('/api/alarms/1/active', { method: 'POST',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ active: false }) })""")
    app.page.evaluate("""(level) => fetch('/api/alarms', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol: 'AAPL', kind: 'kosul', formula: `close > ${level}`, created: '2026-10-01' }) })
      .then(() => fetch('/api/alarms/check', { method: 'POST' }))""", level)
    app.page.reload()
    app.page.wait_for_function("() => !document.getElementById('alarm-sayisi').hidden")
    assert app.page.inner_text("#alarm-sayisi") == str(len(expected))
    assert app.problems == []


def test_alarm_button_sits_in_chart_toolbar_where_h_was(app):
    """19.12 (Yağız, G-852): Alarm düğmesi grafiğin sol araç çubuğunda, eskiden "H" (şirket bildirimleri) düğmesinin
    durduğu yerde; H kalktı. Strateji panelinin sekme çubuğunda Alarm yok; üst çubukta da düğmesi yok."""
    app.open()
    assert app.page.query_selector("#sayfa-alarmlar") is None
    assert app.page.query_selector("section#alarmlar") is None
    assert app.page.query_selector(".alt-sekmeler #sekme-alarm") is None
    order = app.page.eval_on_selector_all("#cizim-araclari > button", "els => els.map(e => e.id)")
    assert order.index("sekme-alarm") == order.index("olay-isaretleri") + 1  # H'nin eski yeri
    assert "haber-isaretleri" not in order  # H kalktı (Yağız 19.12)
    assert order.index("arsiv-isaretleri") == order.index("sekme-alarm") + 1
    assert app.page.get_attribute("#sekme-alarm", "class").split().count("arac") == 1
    assert app.page.is_visible("#sekme-alarm #alarm-sayisi") is False  # rozet düğmenin içinde, olay yokken gizli
    assert app.page.query_selector("#sekme-alarm #alarm-sayisi") is not None
    assert app.problems == []


def test_alarm_button_opens_panel_and_leaves_maximized_chart(app):
    """Grafik büyütülmüşken (strateji paneli gizli) Alarm düğmesi büyütmeyi kapatır ve alarm panelini açar."""
    app.open()
    app.page.click("#grafik-buyut")
    assert app.page.is_hidden("#alt-panel")
    app.page.click("#sekme-alarm")
    app.page.wait_for_selector("#alt-alarm", state="visible")
    assert app.page.get_attribute("#grafik-buyut", "aria-pressed") == "false"
    assert app.page.get_attribute("#sekme-alarm", "aria-pressed") == "true"
    app.page.click("#sekme-kod")  # başka sekmeye geçince düğme basılı görünmez
    assert app.page.get_attribute("#sekme-alarm", "aria-pressed") == "false"
    assert app.problems == []


def test_form_example_works_and_symbol_follows_the_chart(app):
    """G-1193, G-1194: kutunun kendi örneği geçerli bir formül; açık formdaki sembol grafikle birlikte değişir."""
    app.open()
    open_alarms(app)
    example = app.page.get_attribute("#alarm-formul", "placeholder")
    checked = app.page.evaluate("""async (formula) => (await fetch('/api/alarms', { method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol: 'THYAO.IS', kind: 'kosul', formula }) })).status""", example)
    assert checked == 200, example
    app.page.evaluate("""async () => { const list = await (await fetch('/api/alarms')).json();
      for (const alarm of list.alarms) await fetch(`/api/alarms/${alarm.id}`, { method: 'DELETE' }); }""")
    app.page.evaluate("() => { location.hash = '#GARAN.IS/1d'; }")
    app.page.wait_for_function("() => document.getElementById('alarm-sembol').value === 'GARAN.IS'")
    app.page.fill("#alarm-sembol", "AKBNK.IS")  # elle yazılan sembol grafiği izlemez
    app.page.evaluate("() => { location.hash = '#THYAO.IS/1d'; }")
    app.page.wait_for_timeout(800)
    assert app.page.input_value("#alarm-sembol") == "AKBNK.IS"
