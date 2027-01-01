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


def _wait_for_days(app, count: int) -> None:
    """Kayıt arka planda yazılır. `wait_for_function` söz (promise) dönen ifadeyi beklemeden doğru sayıyordu (G-1150)."""
    for _ in range(120):
        if app.page.evaluate(DAYS) == count:
            return
        app.page.wait_for_timeout(250)
    raise AssertionError(f"{count} gün yazılmadı: {app.page.evaluate(DAYS)}")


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
    _wait_for_days(app, 20)
    assert app.problems == []


DISCOVERY_CODE = "# Keşif listesi: Emtia | GC=F, SI=F\n" + CODE.replace("Ortalama üstü", "Keşifli")


def test_saved_strategy_goes_to_paper_tracking_and_stops(app):
    """G-807: Strateji fikirleri → Kayıtlı stratejiler → "Takibe al"; açık takip özeti ve "Durdur"."""
    saved_strategies.save_strategy(DISCOVERY_CODE)
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=kayitli]")
    row = app.page.locator('#kayitli-fikirler tbody tr:has-text("Keşifli")')
    row.locator("button", has_text="Takibe al").click()
    app.page.wait_for_selector('#acik-takipler tbody tr[data-takip]:has-text("Keşifli")')
    summary = app.page.inner_text("#acik-takipler")
    assert "Emtia" in summary and "02.11.2026" in summary
    assert "Takibe alındı" in app.page.inner_text("#kayitli-durum")
    assert "0,0 / 7,8 yıl" in summary  # G-1010: kanıt için gereken süre
    evidence = app.page.text_content("#takip-kanit")
    assert "yaklaşık 7,8 yıl" in evidence and "6 ayda ise sadece %11" in evidence and "takip denendiği" not in evidence

    stop = app.page.locator("#acik-takipler tbody tr[data-takip] .kayit-dugmeleri button")
    stop.click()  # onay beklerken gelen ret "Durdur"un onayını silmez (G-1851)
    app.page.click("[data-bolum=kayitli]")
    row.locator("button", has_text="Takibe al").click()  # aynı liste ikinci kez alınmaz
    app._wait("() => document.getElementById('kayitli-durum').innerText.includes('zaten takipte')", None, 5_000,
              "İkinci takip reddedilmedi")
    app.page.wait_for_load_state("networkidle")
    app.page.click("[data-bolum=takip]")
    assert stop.count() == 1 and stop.inner_text() == "Emin misin?"
    app._wait("() => document.querySelector('#acik-takipler .kayit-dugmeleri button').innerText === 'Durdur'", None, 6_000,
              "Onay süresi dolmadı")

    assert stop.inner_text() == "Durdur"
    stop.click()
    stop.click()  # "Emin misin?"
    app._wait("() => !document.querySelector('#acik-takipler tbody tr[data-takip]')", None, 5_000, "Takip durmadı")
    assert "Açık takip yok" in app.page.inner_text("#acik-takipler")
    assert "yaklaşık" not in app.page.text_content("#takip-kanit")
    assert all("409" in problem for problem in app.problems), app.problems  # sadece beklenen "zaten takipte"


PEEK_CODE = ("# Keşif listesi: Emtia | GC=F, SI=F\n" '@strateji(ad="Yarını bilen")\ndef y(f, g, p):\n'
             "    yarin = f.close.shift(-1)\n    return yarin > f.close, yarin < f.close\n")


def _track_and_record(app, code: str, name: str) -> None:
    """Takibi 2 Kasım'da başlatır, 2–27 Kasım'ın günlerini yazdırır ve Strateji fikirlerini açar."""
    saved_strategies.save_strategy(code)
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=kayitli]")
    app.page.locator(f'#kayitli-fikirler tbody tr:has-text("{name}") button', has_text="Takibe al").click()
    app.page.wait_for_selector("#acik-takipler tbody tr[data-takip]")
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
    app.page.reload()
    app.wait_until_ready()
    _wait_for_days(app, 20)
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=takip]")
    app.page.wait_for_selector("#acik-takipler tbody tr[data-takip]")


def test_rules_are_shown_before_the_first_recorded_day(app):
    """G-2153: testin izlenemeyen varsayımı ilk kayıt beklenmeden söylenir."""
    saved_strategies.save_strategy(DISCOVERY_CODE)
    sunucu.PAPER_CLOCK["now"] = datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    app.open()
    app.page.evaluate("""() => localStorage.setItem('vela.varsayimlar', JSON.stringify({ execution: 'next_open', borrow_bps: 0, currency: 'local' }))""")
    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=kayitli]")
    app.page.locator('#kayitli-fikirler tbody tr:has-text("Keşifli") button', has_text="Takibe al").click()
    app.page.click("[data-bolum=takip]")
    app.page.click("#acik-takipler .satir-adi")
    app.page.wait_for_selector(".takip-ayrinti >> text=Henüz kayıt yok")
    assert app.page.is_visible(".takip-ayrinti .takip-varsayimi")
    assert "Test başka işlem zamanı ya da para birimiyle yapılmıştı" in app.page.inner_text(".takip-ayrinti .uyari-kutusu")
    assert app.problems == []


def test_tracking_detail_compares_live_record_with_backtest(app):
    """G-1150: takibin satırına basınca açılan ayrıntı canlı kaydı aynı günlerin geçmiş testiyle, sembol sembol ve işlemleriyle gösterir."""
    _track_and_record(app, DISCOVERY_CODE, "Keşifli")
    button = app.page.locator("#acik-takipler .satir-adi")
    button.click()
    app.page.wait_for_selector(".takip-ayrinti table", timeout=30_000)
    text = app.page.text_content(".takip-ayrinti")
    assert "Geçmiş test, aynı günler" in text and "canlı sinyal geçmiş testle aynı" in text
    assert "GC=F" in text and "SI=F" in text and "Sanal işlemler" in text
    rules = app.page.inner_text(".takip-varsayimi")  # G-2153: sayfadaki testin varsayımları
    assert "nakit faizli" in rules and "piyasa maliyeti" in rules and "tavan/taban" in rules
    values = app.page.locator(".takip-ayrinti .kart .deger").all_inner_texts()
    assert values[0] == values[1] != "–" and values[3] == "0 / 40"
    app.page.wait_for_selector('#acik-takipler tr[data-takip] td:nth-child(4):text-is("20")')  # tablo da aynı gün sayısında
    assert button.get_attribute("aria-expanded") == "true"
    button.click()
    app.page.wait_for_selector(".takip-ayrinti", state="detached")
    assert button.get_attribute("aria-expanded") == "false"
    assert app.problems == []


def test_tracking_detail_warns_about_mismatched_days_and_closes_with_the_tracking(app):
    """G-1150: geleceğe bakan stratejide uyuşmayan günler uyarıyla listelenir; takip durunca ayrıntı kapanır."""
    _track_and_record(app, PEEK_CODE, "Yarını bilen")
    app.page.locator("#acik-takipler .satir-adi").click()
    app.page.wait_for_selector(".takip-ayrinti .uyari-kutusu", timeout=30_000)
    text = app.page.inner_text(".takip-ayrinti")
    assert "geçmiş test sonucuna güvenme" in text and "Testteki pozisyon" in text
    mismatched, compared = app.page.locator(".takip-ayrinti .kart .deger").nth(3).inner_text().split(" / ")
    assert 0 < int(mismatched) < int(compared) == 40
    stop = app.page.locator("#acik-takipler tbody tr[data-takip] .kayit-dugmeleri button")
    stop.click()
    stop.click()
    app._wait("() => !document.querySelector('.takip-ayrinti')", None, 5_000, "Ayrıntı kapanmadı")
    app.page.wait_for_selector("#acik-takipler tr.durmus")  # G-2115: kayıtlı günleri gereken süreye sayılır, görünür kalır
    assert "Durduruldu" in app.page.inner_text("#acik-takipler tr.durmus") and stop.count() == 0
    assert app.problems == []


def test_late_refresh_keeps_the_pressed_stop_confirmation(app):
    """Ayrıntı yeni gün görünce listeyi yeniler; yenileme iki "Durdur" basışının arasına düşerse onay kaybolmaz."""
    _track_and_record(app, DISCOVERY_CODE, "Keşifli")
    app.page.wait_for_load_state("networkidle")
    app.page.locator("#acik-takipler tbody tr[data-takip] .kayit-dugmeleri button").click()
    label = app.page.evaluate("""async () => {
        await (await import('/static/js/research-saved.js')).loadTrackings();
        return document.querySelector('#acik-takipler .kayit-dugmeleri button').innerText;
    }""")
    assert label == "Emin misin?"
    app.page.locator("#acik-takipler tbody tr[data-takip] .kayit-dugmeleri button").click()
    app.page.wait_for_selector("#acik-takipler tr.durmus")


def test_open_tracking_says_when_the_saved_strategy_changed_or_was_deleted(app):
    """G-1150: takip eski kodla sürer; kayıtlı strateji değişince ya da silinince satırda yazar."""
    _track_and_record(app, DISCOVERY_CODE, "Keşifli")
    assert app.page.locator("#acik-takipler .takip-uyarisi").count() == 0
    saved_strategies.save_strategy(DISCOVERY_CODE.replace('"n": 10', '"n": 20'), overwrite=True)
    app.page.reload()
    app.wait_until_ready()
    app.open_workshop("arastirma")
    app.page.click("[data-bolum=takip]")
    app.page.wait_for_selector("#acik-takipler .takip-uyarisi")
    assert "takipten sonra değişti" in app.page.inner_text("#acik-takipler .takip-uyarisi")
    app.page.click("[data-bolum=kayitli]")
    row = app.page.locator('#kayitli-fikirler tbody tr:has-text("Keşifli")')
    row.locator("button", has_text="Sil").click()
    row.locator("button", has_text="Emin misin?").click()
    app._wait("() => document.querySelector('#acik-takipler .takip-uyarisi')?.innerText.includes('silinmiş')", None,
              5_000, "Silinen strateji uyarısı görünmedi")
    assert app.problems == []


ORDER_CODE = CODE.replace("Ortalama üstü", "Stoplu").replace("f.close < ort", "f.close < ort, emir(stop=1, kar_al=2)")


def test_tracking_detail_shows_intraday_orders(app):
    """G-1451: emirli takipte dolan emir ve nedeni işlem tablosunda; kayıt aynı günlerin geçmiş testiyle aynı."""
    _track_and_record(app, "# Keşif listesi: Emtia | GC=F, SI=F\n" + ORDER_CODE, "Stoplu")
    app.page.locator("#acik-takipler .satir-adi").click()
    app.page.wait_for_selector(".takip-ayrinti table", timeout=30_000)
    text = app.page.text_content(".takip-ayrinti")
    assert "İşlem nedeni" in text and "Kapanışta" in text and ("Zarar kes" in text or "Kâr al" in text)
    assert "Emirler takibin ilk gününden başlar" in text
    values = app.page.locator(".takip-ayrinti .kart .deger").all_inner_texts()
    assert values[0] == values[1] != "–" and values[3] == "0 / 40"
    assert app.problems == []
