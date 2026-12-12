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
