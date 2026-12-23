"""Kağıt işlem kaydı (07.12). G-540 (Yağız 12.12, kart: "Arayüzden kaldır, veriyi sakla"): İleri test sekmesi ve
ekranları kalktı; açık takipler program açıkken arka planda kaydedilmeye devam eder (`js/paper-background.js`)."""

from datetime import UTC, datetime

import sunucu

from vela.ui import saved_strategies

CODE = ('@strateji(ad="Ortalama üstü", parametreler={"n": 10})\ndef o(f, g, p):\n'
        '    ort = g.sma(p.n)\n    return f.close > ort, f.close < ort\n')
ADD = """async () => {
  const response = await fetch('/api/paper', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({strategy: 'ortalama-ustu', symbol: 'AAPL'})});
  return response.status;
}"""
DAYS = "async () => (await (await fetch('/api/paper')).json()).trackings[0].days"


def test_forward_tab_is_gone_but_open_trackings_keep_recording(app):
    saved_strategies.save_strategy(CODE)
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    assert app.page.locator("#sayfa-ileri, #ileri, #kagit-formu, #karne").count() == 0
    assert app.page.evaluate(ADD) == 200
    assert app.page.evaluate(DAYS) == 0

    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)  # 2–27 Kasım kesinleşti
    app.page.reload()  # açılışta açık takip varsa kesinleşmiş günler yazılır
    app.wait_until_ready()
    app.page.wait_for_function(f"({DAYS})().then((days) => days === 20)", timeout=30_000)
    assert app.problems == []


DISCOVERY_CODE = "# Keşif listesi: Emtia | GC=F, SI=F\n" + CODE.replace("Ortalama üstü", "Keşifli")


def test_saved_strategy_goes_to_paper_tracking_and_stops(app):
    """G-807: Strateji fikirleri → Kayıtlı stratejiler → "Takibe al"; açık takip özeti ve "Durdur"."""
    saved_strategies.save_strategy(DISCOVERY_CODE)
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    app.open_workshop("arastirma")
    row = app.page.locator('#kayitli-fikirler tbody tr:has-text("Keşifli")')
    row.locator("button", has_text="Takibe al").click()
    app.page.wait_for_selector('#acik-takipler tbody tr[data-takip]:has-text("Keşifli")')
    summary = app.page.inner_text("#acik-takipler")
    assert "Emtia" in summary and "02.11.2026" in summary
    assert "Takibe alındı" in app.page.inner_text("#kayitli-durum")
    assert "0,0 / 7,8 yıl" in summary  # G-1010: kanıt için gereken süre
    evidence = app.page.inner_text("#takip-kanit")
    assert "yaklaşık 7,8 yıl" in evidence and "6 ayda ise sadece %11" in evidence and "takip denendiği" not in evidence

    row.locator("button", has_text="Takibe al").click()  # aynı liste ikinci kez alınmaz
    app._wait("() => document.getElementById('kayitli-durum').innerText.includes('zaten takipte')", None, 5_000,
              "İkinci takip reddedilmedi")
    assert app.page.locator("#acik-takipler tbody tr[data-takip]").count() == 1

    stop = app.page.locator("#acik-takipler tbody tr[data-takip] button")
    assert stop.inner_text() == "Durdur"
    stop.click()
    stop.click()  # "Emin misin?"
    app._wait("() => !document.querySelector('#acik-takipler tbody tr[data-takip]')", None, 5_000, "Takip durmadı")
    assert "Açık takip yok" in app.page.inner_text("#acik-takipler")
    assert app.page.inner_text("#takip-kanit") == ""
    assert all("409" in problem for problem in app.problems), app.problems  # sadece beklenen "zaten takipte"
