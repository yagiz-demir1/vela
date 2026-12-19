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


def test_saved_strategy_is_tracked_from_strategy_ideas_and_stopped(app):
    """G-810 (Yağız 18.12): Kayıtlı stratejiler → "Takibe al" (keşif listesi) → altta açık takip özeti → "Durdur".
    Aynı strateji aynı listede ikinci kez takibe alınamaz. Kağıt işlem ekranı geri gelmez."""
    from vela.ui import watchlists

    symbols = watchlists.load_watchlists()["Emtia"][:2]
    saved_strategies.save_strategy(f"# Keşif listesi: Emtia | {', '.join(symbols)}\n" + CODE, name="Takip fikri")
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    app.open_workshop("arastirma")
    row = app.page.locator('#kayitli-fikirler tbody tr[data-kayit="takip-fikri"]')
    row.wait_for()
    assert "Açık takip yok" in app.page.inner_text("#acik-takipler")

    def start():
        row.locator("button", has_text="Takibe al").click()
        assert "Keşif listesi: Emtia" in row.locator("select").inner_text()
        row.locator("button", has_text="Başlat").click()

    start()
    tracked = app.page.locator('#acik-takipler tbody tr:has-text("Takip fikri")')
    tracked.wait_for()
    cells = tracked.locator("td").all_inner_texts()
    assert cells[1] == "Emtia" and cells[2] == "02.11.2026" and cells[3] == "0" and cells[4:7] == ["–", "–", "–"]

    start()  # ikinci kez: reddedilir, tabloda tek satır kalır
    app._wait("() => document.getElementById('takip-durum').innerText.includes('zaten takipte')", None, 5_000,
              "İkinci takip reddedilmedi")
    assert tracked.count() == 1
    row.locator("button", has_text="Vazgeç").click()

    stop = tracked.locator("button", has_text="Durdur")
    stop.click()
    tracked.locator("button", has_text="Emin misin?").click()
    app._wait("() => document.getElementById('acik-takipler').innerText.includes('Açık takip yok')", None, 5_000,
              "Durdurulan takip tablodan kalkmadı")
    assert app.page.locator("#sayfa-ileri, #ileri, #kagit-formu").count() == 0
    assert [p for p in app.problems if "409" not in p] == []  # ikinci takibin reddi beklenen cevap
