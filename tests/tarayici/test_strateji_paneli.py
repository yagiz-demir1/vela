"""G-095: Strateji testi paneli tarayıcı testleri.

Sahte sunucunun verisi 2023-01-02 … 2026-11-27; testlerde final sınırı kayan 2 yıl (conftest), yani geliştirme
dönemi 2023-01 … 2024-11. Kod gerçekten ayrı süreçte çalışır (G-093), bu yüzden beklemeler uzun.
"""

import re

LOOKAHEAD_CODE = '''@strateji(ad="Yarını bilen")
def yarin(f, g, p):
    yarin = f.close.shift(-1)
    return yarin > f.close, yarin < f.close
'''

RESULT_TIMEOUT = 60_000


def run_test(app):
    """Test et'e basar ve sonuç ya da hata gelene kadar bekler."""
    app.page.click("#strateji-test-et")
    app._wait("() => document.getElementById('strateji-test-et').disabled === false"
              " && document.getElementById('strateji-durum').dataset.durum !== 'calisiyor'",
              None, RESULT_TIMEOUT, "Strateji testi bitmedi")


def only_strategy_request_failed(problems):
    """Hatalı kodun 400 cevabı (ve tarayıcının bunun için yazdığı konsol satırı) dışında sorun yok."""
    return all("400" in problem for problem in problems)


def test_example_strategy_runs_and_shows_summary_results_and_trades(app):
    app.open()
    code = app.page.input_value("#strateji-kodu")
    assert "@strateji" in code and "def " in code  # örnek stratejiyle açılır

    run_test(app)
    summary = app.page.inner_text("#strateji-ozet")
    assert "geliştirme" in summary.lower() and "THYAO.IS" in summary
    for card in ("Toplam getiri", "Al-tut", "Sharpe", "En büyük düşüş", "İşlem"):
        assert card in summary
    notes = app.page.inner_text("#strateji-notlar")
    assert "Sharpe farkı" in notes and "deneme" in notes

    app.strategy_tab("sonuc")
    assert app.page.is_visible("#alt-sonuc")
    table = app.page.inner_text("#strateji-metrikler")
    for text in ("Strateji", "Al-tut", "Yıllık getiri", "Yıllık oynaklık", "İsabet oranı"):
        assert text in table
    assert "En iyi 5 işlem olmadan getiri" in table  # G-1012
    assert "işlem var: sonuç birkaç" in notes or "En iyi 5 işlem olmasaydı" in notes
    app.page.wait_for_selector("#sermaye-grafigi canvas")

    # 10.12 (Yağız): İşlemler ayrı sekme değil, Sonuç sekmesinin içinde
    assert app.page.is_visible("#alt-islemler")
    assert app.page.locator("#islem-tablosu tbody tr").count() >= 1
    assert "Giriş" in app.page.inner_text("#islem-tablosu thead")
    assert app.problems == []


def test_syntax_error_is_shown_in_the_panel(app):
    app.open()
    app.page.fill("#strateji-kodu", "@strateji(ad='Bozuk')\ndef bozuk(f, g, p:\n    return 1\n")
    run_test(app)
    assert "satır" in app.page.inner_text("#strateji-durum")
    assert app.page.get_attribute("#strateji-durum", "data-durum") == "hata"
    assert only_strategy_request_failed(app.problems), app.problems


def test_lookahead_is_warned(app):
    app.open()
    app.page.fill("#strateji-kodu", LOOKAHEAD_CODE)
    run_test(app)
    assert "geleceğe bak" in app.page.inner_text("#strateji-notlar").lower()
    assert app.problems == []


def test_final_period_warns_before_and_reports_after(app):
    app.open()
    assert not app.page.is_visible("#final-uyarisi")
    app.reveal("#strateji-donem")
    app.page.select_option("#strateji-donem", "final")
    assert app.page.is_visible("#final-uyarisi") and "Final" in app.page.inner_text("#final-uyarisi")
    run_test(app)
    assert "final" in app.page.inner_text("#strateji-ozet").lower()
    assert app.problems == []


def test_date_range_setting_shows_defaults_and_limits_the_test(app):
    """G-395: Test ayarlarında tarih aralığı; altında sembolün varsayılan dönemleri ve aşırı uyum uyarısı."""
    app.open()
    app.reveal("#test-baslangic")
    app._wait("() => document.getElementById('test-araligi-varsayilan').textContent.includes('Varsayılan (THYAO.IS)')",
              None, 20_000, "Varsayılan dönem notu gelmedi")
    note = app.page.inner_text("#test-ayar-menusu")
    assert "geliştirme 02.01.2023 – " in note and "final (ayrılmış)" in note and "27.11.2026" in note
    assert "uydurulur" in note  # aşırı uyum uyarısı
    box = app.page.locator("#test-ayar-menusu").bounding_box()  # menü ekrana sığar (gerekirse yukarı açılır)
    assert box["y"] >= 0 and box["y"] + box["height"] <= app.page.viewport_size["height"], box
    app.page.fill("#test-baslangic", "2023-06-01")
    app.page.fill("#test-bitis", "2023-12-29")
    assert "tarih aralığı" in app.page.inner_text("#test-ayar-ozet")
    run_test(app)
    header = app.page.inner_text("#strateji-ozet .baslik")
    assert "01.06.2023 – 29.12.2023" in header, header

    # Yağız 11.12: final sınırı da seçilir; uyarı alanın hemen altında
    assert app.page.evaluate("document.getElementById('test-siniri').closest('label').nextElementSibling.id")\
        == "test-siniri-uyarisi"
    app.reveal("#test-siniri")
    app.page.fill("#test-baslangic", "")
    app.page.fill("#test-bitis", "")
    app.page.fill("#test-siniri", "2025-06-02")
    assert "final sınırı değişti" in app.page.inner_text("#test-ayar-ozet")
    run_test(app)
    header = app.page.inner_text("#strateji-ozet .baslik")
    assert "30.05.2025" in header, header  # geliştirme yeni sınırın önceki işlem gününde biter
    assert "aşırı uyum" in app.page.inner_text("#strateji-notlar")

    app.reveal("#test-araligi-temizle")
    app.page.click("#test-araligi-temizle")
    assert app.page.input_value("#test-baslangic") == "" and app.page.input_value("#test-bitis") == ""
    assert app.page.input_value("#test-siniri") == ""
    assert "tarih aralığı" not in app.page.inner_text("#test-ayar-ozet")
    assert app.problems == []


def test_settings_say_when_older_years_are_left_out(app):
    """G-1162: 1987'den başlayan endekste varsayılan 1995'tir; ayar eski ilk günü de yazar ve seçtirir."""
    span = {"start": "1995-01-02", "end": "2024-11-28"}
    app.page.route("**/api/strategy/periods?*", lambda route: route.fulfill(json={
        "symbol": "THYAO.IS", "development": span, "final": None, "cutoff": "2024-11-29", "first_day": "1987-12-30"}))
    app.open()
    app.reveal("#test-baslangic")
    older = app.page.locator("#test-araligi-eski")
    older.wait_for(state="visible")
    assert "Veri 30.12.1987 gününde başlıyor" in older.inner_text()
    assert "geliştirme 02.01.1995 – 28.11.2024" in app.page.inner_text("#test-araligi-varsayilan")
    assert app.page.get_attribute("#test-baslangic", "min") == "1987-12-30"
    app.page.unroute("**/api/strategy/periods?*")
    app.open()  # verisi 1995'ten sonra başlayan sembolde satır yok
    app.reveal("#test-baslangic")
    app._wait("() => document.getElementById('test-araligi-varsayilan').textContent.includes('Varsayılan (THYAO.IS)')",
              None, 20_000, "Varsayılan dönem notu gelmedi")
    assert not older.is_visible()
    assert app.problems == []


def test_tab_inserts_spaces_and_code_is_kept_after_reload(app):
    app.open()
    app.page.click("#strateji-kodu")
    app.page.keyboard.press("Control+A")
    app.page.keyboard.type("# kendi stratejim")
    app.page.keyboard.press("Tab")
    assert app.page.input_value("#strateji-kodu") == "# kendi stratejim    "
    assert app.page.evaluate("document.activeElement.id") == "strateji-kodu"  # odak alanda kaldı

    app.open()
    assert app.page.input_value("#strateji-kodu") == "# kendi stratejim    "
    assert app.problems == []


# --- G-103: kayıtlı stratejilerim -----------------------------------------------------------------

SAVED_CODE = '''@strateji(ad="Kayıt denemesi")
def k(f, g, p):
    return f.open < f.close, f.open > f.close
'''


def status_text(app, text):
    app._wait("(t) => document.getElementById('strateji-durum').innerText.includes(t)", text, 10_000,
              f"Durumda {text!r} görünmedi")


def test_save_overwrite_open_and_delete(app):
    app.open()
    app.page.fill("#strateji-kodu", SAVED_CODE)
    app.page.click("#strateji-kaydet")
    status_text(app, "Kaydedildi: Kayıt denemesi")

    app.page.click("#strateji-kaydet")  # aynı ad: önce onay ister
    status_text(app, "Üstüne yazmak için tekrar bas")
    assert app.page.get_attribute("#strateji-kaydet", "data-onay") == "bekliyor"
    app.page.click("#strateji-kaydet")
    status_text(app, "Kaydedildi")

    app.page.fill("#strateji-kodu", "# başka kod")  # editördeki kod değişir; "Aç" kayıtlı kodu geri getirmeli
    app.strategy_tab("kayitli")
    row = '#kayitli-tablosu tbody tr[data-dosya="kayit-denemesi"]'
    app.page.wait_for_selector(row)
    assert "kayit-denemesi.py" in app.page.inner_text(row)

    app.page.click(f'{row} button[data-islem="ac"]')
    status_text(app, "Açıldı: Kayıt denemesi")
    assert app.page.is_visible("#alt-kod") and app.page.input_value("#strateji-kodu") == SAVED_CODE

    app.strategy_tab("kayitli")
    app.page.wait_for_selector(row)
    app.page.click(f'{row} button[data-islem="sil"]')
    assert app.page.locator(row).count() == 1  # ilk basış silmez
    app.page.click(f'{row} button[data-islem="sil"]')
    app.page.wait_for_selector(row, state="detached")
    assert "Kayıtlı strateji yok" in app.page.inner_text("#kayitli-tablosu")
    assert all("409" in problem for problem in app.problems), app.problems  # sadece beklenen "aynı ad" cevabı


def test_list_reload_between_the_two_delete_clicks_keeps_the_confirmation(app):
    """Sekme açılınca liste yeniden istenir; cevap iki "Sil" basışının arasına düşerse onay sıfırlanmamalı
    (GitHub'da ara sıra düşen `test_save_overwrite_open_and_delete`'in nedeni: satır yeniden çizilince onay kayboluyordu)."""
    app.open()
    app.page.fill("#strateji-kodu", SAVED_CODE)
    app.page.click("#strateji-kaydet")
    status_text(app, "Kaydedildi: Kayıt denemesi")
    app.strategy_tab("kayitli")
    row = '#kayitli-tablosu tbody tr[data-dosya="kayit-denemesi"]'
    app.page.wait_for_selector(row)
    app.strategy_tab("kod")
    app.page.evaluate("""() => { const real = window.fetch; window.fetch = (url, options) =>
        (String(url).endsWith('/api/strategies') && !options?.method)
          ? new Promise((done) => setTimeout(() => done(real(url, options)), 300)) : real(url, options); }""")
    app.strategy_tab("kayitli")  # liste cevabı 300 ms gecikir: eski satır ekranda
    app.page.click(f'{row} button[data-islem="sil"]')
    app.page.wait_for_timeout(600)  # gecikmiş cevap bu arada gelir
    assert app.page.get_attribute(f'{row} button[data-islem="sil"]', "data-onay") == "bekliyor"
    app.page.click(f'{row} button[data-islem="sil"]')
    app.page.wait_for_selector(row, state="detached")
    assert app.problems == []


def test_code_without_strategy_name_is_not_saved(app):
    app.open()
    app.page.fill("#strateji-kodu", "def x(f, g, p):\n    return f.close > 0, f.close < 0\n")
    app.page.click("#strateji-kaydet")
    status_text(app, "@strateji")
    assert app.page.get_attribute("#strateji-durum", "data-durum") == "hata"
    assert all("400" in problem for problem in app.problems), app.problems


# --- G-108: toplu test ------------------------------------------------------------------------------

BATCH_ROWS = "#toplu-tablosu tbody tr[data-sembol]"


def run_batch(app, universe="Emtia", expect="tamam"):
    app.strategy_tab("toplu")
    app.page.wait_for_function("() => document.querySelectorAll('#toplu-evren option').length > 1")
    app.page.select_option("#toplu-evren", universe)
    app.page.click("#toplu-test-et")
    app._wait("(state) => document.getElementById('toplu-durum').dataset.durum === state", expect, 60_000,
              f"Toplu test '{expect}' durumuna gelmedi")


def test_batch_test_shows_every_symbol_and_opens_the_chart(app):
    app.open()
    run_batch(app)
    rows = app.page.locator(BATCH_ROWS)
    count = rows.count()
    expected = app.page.evaluate(
        "() => fetch('/api/research/universes').then((r) => r.json()).then((l) => l.find((u) => u.name === 'Emtia').count)")
    assert count == expected >= 3

    summary = app.page.inner_text("#toplu-ozet")
    assert f"/ {count}" in summary and "Al-tut'tan iyi" in summary
    assert "Portföy" in summary and "Medyan Sharpe" in summary
    assert "Ortalama kesişimi" in app.page.inner_text("#toplu-baslik") and "Emtia" in app.page.inner_text("#toplu-baslik")
    sharpes = app.page.eval_on_selector_all(BATCH_ROWS, "(rows) => rows.map((row) => Number(row.dataset.sharpe))")
    assert sharpes == sorted(sharpes, reverse=True)  # Sharpe'a göre büyükten küçüğe
    assert len(app.page.locator(f"{BATCH_ROWS} >> nth=0").locator("td").all()) == 12  # G-122: "Reel"; G-1460: Sortino, kâr faktörü, en kötü / en iyi

    symbol = rows.nth(1).get_attribute("data-sembol")
    rows.nth(1).click()  # satır o sembolün grafiğini açar; sekme açık kalır
    app.wait_for_legend(symbol + " · ")
    assert app.page.is_visible("#alt-toplu")
    assert app.problems == []


def test_batch_survivorship_warning_is_a_highlighted_box(app):
    """G-360: hayatta kalma uyarısı sıradan not değil, uyarı kutusunda (bir kez) görünür."""
    import json

    warning = "BIST30 üyelik geçmişi … hayatta kalma yanılgısı … yılda ~5–7 puan fazla getiri"

    def add_warning(route):
        response = route.fetch()
        body = response.json()
        body["survivorship"] = warning
        body["notes"] = list(body["notes"]) + [warning]
        route.fulfill(response=response, body=json.dumps(body))

    app.page.route("**/api/strategy/batch", add_warning)
    app.open()
    run_batch(app)
    box = app.page.locator("#toplu-notlar .uyari-kutusu.hayatta-kalma")
    assert box.count() == 1 and "5–7 puan" in box.inner_text()
    assert app.page.inner_text("#toplu-notlar").count("5–7 puan") == 1  # notlarda ikinci kez yazılmaz
    assert app.problems == []


def test_batch_test_reports_bad_code_in_turkish(app):
    app.open()
    app.page.fill("#strateji-kodu", "import os\n" + SAVED_CODE)
    run_batch(app, expect="hata")
    assert "İzin verilmeyen içe aktarma: os" in app.page.inner_text("#toplu-durum")
    assert app.page.locator(BATCH_ROWS).count() == 0
    assert all("400" in problem for problem in app.problems), app.problems


# --- G-111: test varsayımları ---------------------------------------------------------------------

def run_single(app):
    app.page.click("#strateji-test-et")
    app._wait("() => document.getElementById('strateji-durum').dataset.durum === 'tamam'", None, 60_000,
              "Strateji testi bitmedi")


def test_assumptions_dialog_changes_the_test_and_is_remembered(app):
    app.open()
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and "/api/strategy/" in request.url else None)

    assert "kapanış" in app.page.inner_text("#varsayimlar")  # ekranın varsayılanı: aynı gün kapanışı (06.12)
    run_single(app)
    assert bodies[-1]["assumptions"] == {"execution": "close", "borrow_bps": 0, "currency": "local", "cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}
    assert "aynı gün kapanışı" in app.page.inner_text("#strateji-ozet .baslik")
    first = app.page.inner_text("#strateji-ozet .kartlar")

    app.reveal("#varsayimlar")

    app.page.click("#varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    app.page.select_option("#varsayim-islem", "close")
    app.page.select_option("#varsayim-para", "USD")
    app.page.fill("#varsayim-odunc", "250")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    label = app.page.inner_text("#varsayimlar")
    assert "kapanış" in label and "USD" in label

    run_single(app)
    assert bodies[-1]["assumptions"] == {"execution": "close", "borrow_bps": 250, "currency": "USD", "cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}
    header = app.page.inner_text("#strateji-ozet .baslik")
    assert "aynı gün kapanışı" in header and "USD" in header and "ödünç 250 bps" in header
    assert app.page.inner_text("#strateji-ozet .kartlar") != first
    assert "USD bazında" in app.page.inner_text("#strateji-notlar")

    run_batch(app)  # toplu test de aynı varsayımları kullanır
    assert bodies[-1]["assumptions"] == {"execution": "close", "borrow_bps": 250, "currency": "USD", "cash": "rate", "costs": "market", "shorts": "market", "limits": "market"}
    assert "USD" in app.page.inner_text("#toplu-baslik")

    app.page.reload()
    app.wait_until_ready()
    label = app.page.inner_text("#varsayimlar")
    assert "kapanış" in label and "USD" in label
    assert app.problems == []


def test_assumptions_dialog_cancel_and_invalid_value(app):
    app.open()
    before = app.page.inner_text("#varsayimlar")
    app.reveal("#varsayimlar")
    app.page.click("#varsayimlar")
    app.page.select_option("#varsayim-para", "USD")
    app.page.click("#varsayim-iptal")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert app.page.inner_text("#varsayimlar") == before

    app.reveal("#varsayimlar")

    app.page.click("#varsayimlar")
    assert app.page.input_value("#varsayim-para") == "local"  # iptal edilen seçim geri alınmış
    app.page.fill("#varsayim-odunc", "9000")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_function("() => document.getElementById('varsayim-hata').innerText.includes('0 ile 5000')")
    assert app.page.is_visible("#varsayim-penceresi")
    app.page.keyboard.press("Escape")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert app.page.inner_text("#varsayimlar") == before
    assert app.problems == []


# G-116/G-138/G-241 parametre taraması sekmesinin testleri G-844 (Yağız 19.12) ile kalktı: sekme kaldırıldı;
# ısı haritası ve sağlam bölge Parametre aramada (tests/tarayici/test_parametre_arama.py). Sunucu yolu G-1001 ile silindi.


def write_inflation(monthly: float = 0.03) -> None:
    """G-118: testin geçici makro klasörüne Türkiye TÜFE'si yazar (sunucu aynı süreçte, klasörü istek anında okur)."""
    import os
    from pathlib import Path

    import pandas as pd

    folder = Path(os.environ["VELA_MAKRO_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "seriler.csv").write_text(
        "name,title,unit,frequency,source\ntufe_tr,Türkiye TÜFE,endeks,aylik,OECD\n", encoding="utf-8")
    periods = pd.date_range("2022-06-01", "2025-01-01", freq="MS")
    rows = [f"{p.date()},{100 * (1 + monthly) ** i!r},{(p + pd.Timedelta(days=45)).date()}" for i, p in enumerate(periods)]
    (folder / "tufe_tr.csv").write_text("period,value,published\n" + "\n".join(rows) + "\n", encoding="utf-8")


def test_real_return_cards_appear_only_with_inflation_data(app):
    """G-118: enflasyon verisi yoksa not düşülür; varsa reel getiri kartları ve kaynağı görünür."""
    app.open()
    run_test(app)
    assert "Reel getiri" not in app.page.inner_text("#strateji-ozet .kartlar")
    assert "Reel getiri hesaplanmadı" in app.page.inner_text("#strateji-notlar")

    write_inflation()
    run_test(app)
    cards = app.page.inner_text("#strateji-ozet .kartlar")
    for card in ("Reel getiri", "Reel al-tut", "Enflasyon (dönem)"):
        assert card in cards
    notes = app.page.inner_text("#strateji-notlar")
    assert "Türkiye TÜFE" in notes and "Reel getiri hesaplanmadı" not in notes
    # Aylık %3 enflasyon ~23 ayda %90'ın üstünde: kartta + işaretli yüzde olarak görünür.
    assert app.page.locator("#strateji-ozet .reel-oge", has_text="Enflasyon (dönem)").inner_text().count("+") == 1
    assert app.problems == []


def test_cash_interest_is_the_default_and_can_be_turned_off(app):
    """G-122: boştaki nakit varsayılan olarak faiz kazanır ve Sharpe faize göre ölçülür; pencereden kapatılabilir."""
    import os
    from pathlib import Path

    app.open()
    run_test(app)  # testlerde faiz klasörü boş: sessizce 0 sayılmaz, not düşülür
    assert "faiz verisi yok" in app.page.inner_text("#strateji-notlar")
    assert "nakit faizli" in app.page.inner_text("#strateji-ozet .baslik")
    assert "Sharpe (faize göre)" in app.page.inner_text("#strateji-ozet .kartlar")
    assert "faizsiz" not in app.page.inner_text("#varsayimlar")

    (Path(os.environ["VELA_FAIZ_DIR"]) / "TRY.csv").write_text("date,annual_pct\n2010-01-01,40.0\n", encoding="utf-8")
    run_test(app)
    with_interest = app.page.locator("#strateji-ozet .kart", has_text="Toplam getiri").first.inner_text()
    assert "faiz verisi" not in app.page.inner_text("#strateji-notlar")

    app.reveal("#varsayimlar")

    app.page.click("#varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    assert app.page.input_value("#varsayim-nakit") == "rate"
    app.page.select_option("#varsayim-nakit", "none")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert "faizsiz" in app.page.inner_text("#varsayimlar")
    run_test(app)
    assert "nakit faizli" not in app.page.inner_text("#strateji-ozet .baslik")
    assert "Sharpe (faize göre)" not in app.page.inner_text("#strateji-ozet .kartlar")
    without = app.page.locator("#strateji-ozet .kart", has_text="Toplam getiri").first.inner_text()
    assert without != with_interest  # örnek strateji zaman zaman nakitte: faiz sonucu değiştirir

    app.page.reload()
    app.wait_until_ready()
    assert "faizsiz" in app.page.inner_text("#varsayimlar")  # seçim tarayıcıda saklanır
    assert app.problems == []


def test_single_test_notes_show_deflated_sharpe(app):
    """Güvenilirlik denetimi 3 (07.12): iki kayıttan sonra deflated Sharpe ve deneme sayısı notlarda."""
    app.open()
    run_single(app)
    run_single(app)
    notes = app.page.inner_text("#strateji-notlar")
    assert "Deflated Sharpe" in notes and "denemeye göre" in notes


def test_single_test_notes_show_the_shared_luck_test(app):
    """G-960: bütün denemelerle şans olasılığı ve hesaba giren deneme sayısı Notlar'da yazar; tekrar yeni deneme değildir."""
    def counted() -> int:
        run_single(app)
        notes = app.page.inner_text("#strateji-notlar")
        return int(re.search(r"Şansla çıkma olasılığı %[\d,]+ \((\d+) deneme hesaba katıldı; en çok %5,0 olmalı\)", notes)[1])

    app.open()
    first = counted()
    assert first >= 1 and counted() == first


MANY_TRADES_CODE = '''@strateji(ad="Kısa ortalama", parametreler={"n": 5})
def k(f, g, p):
    return f.close > g.sma(p.n), f.close < g.sma(p.n)
'''


def test_single_test_shows_monte_carlo_note_and_table(app):
    """G-137: notlarda Monte Carlo satırı; Sonuç sekmesinde gerçek sıra, karıştırma ve yeniden örnekleme tablosu.

    Örnek strateji sahte veride 10'dan az işlem yapar: önce "yapılmadı" notu, sonra çok işlemli kodla tablo.
    """
    app.open()
    run_single(app)
    assert "Monte Carlo yapılmadı" in app.page.inner_text("#strateji-notlar")
    assert "en az 10 işlem" in app.page.inner_text("#strateji-notlar")
    assert not app.page.is_visible("#strateji-monte-carlo")

    app.page.fill("#strateji-kodu", MANY_TRADES_CODE)
    run_single(app)
    notes = app.page.inner_text("#strateji-notlar")
    assert "Monte Carlo (" in notes and "zarar etme olasılığı" in notes
    app.strategy_tab("sonuc")
    text = app.page.locator("#strateji-monte-carlo").inner_text()
    for label in ("Gerçek sıra", "Sıra karıştırma", "Yeniden örnekleme", "En büyük düşüş", "Toplam getiri"):
        assert label in text
    assert app.problems == []


def test_report_download_after_a_test(app):
    """11.12: Sonuç sekmesinde "Raporu indir" testin özetini, notlarını, tablolarını ve kodunu Markdown indirir."""
    app.open()
    app.strategy_tab("sonuc")
    assert app.page.is_disabled("#rapor-indir")  # test yokken indirilecek bir şey yok
    run_test(app)
    app.strategy_tab("sonuc")
    with app.page.expect_download() as info:
        app.page.click("#rapor-indir")
    download = info.value
    assert download.suggested_filename.startswith("velmast-rapor-")
    assert download.suggested_filename.endswith("-THYAO.IS-" + download.suggested_filename[-13:-3] + ".md")
    text = open(download.path(), encoding="utf-8").read()
    assert text.startswith("# ")
    for part in ("THYAO.IS", "Toplam getiri", "## Notlar", "Sharpe farkı", "## Metrikler", "Yıllık oynaklık",
                 "## İşlemler", "Giriş fiyatı", "```python", "@strateji"):
        assert part in text, part
    assert app.problems == []


def test_trades_download_as_csv_and_measures_agree_with_it(app):
    """G-1420, G-1421: kâr faktörü indirilen listedeki net getirilerden yeniden hesaplanabilir."""
    app.open()
    app.strategy_tab("sonuc")
    assert app.page.is_disabled("#islem-csv")
    run_test(app)
    app.strategy_tab("sonuc")
    with app.page.expect_download() as info:
        app.page.click("#islem-csv")
    assert info.value.suggested_filename.startswith("velmast-islemler-") and info.value.suggested_filename.endswith(".csv")
    raw = open(info.value.path(), encoding="utf-8").read()
    assert raw.startswith("\ufeff#;Yön;Giriş tarihi;")
    rows = [line.split(";") for line in raw.lstrip("\ufeff").splitlines()]
    assert len(rows) - 1 == app.page.locator("#islem-tablosu tbody tr").count()
    values = {name: [float(row[at].replace(",", ".")) for row in rows[1:]] for at, name in enumerate(rows[0])
              if name.endswith("(%)")}
    for worst, gain, best in zip(values["En kötü nokta (%)"], values["Getiri (%)"], values["En iyi nokta (%)"]):
        assert worst <= gain + 1e-6 and gain <= best + 1e-6 and worst <= 0 <= best
    net = values["Net getiri (%)"]
    lost = -sum(value for value in net if value < 0)
    measures = dict(app.page.eval_on_selector_all(
        "#strateji-metrikler tbody tr", "rows => rows.map(r => [r.children[0].textContent, r.children[1].textContent])"))
    expected = f"{sum(value for value in net if value > 0) / lost:.2f}".replace(".", ",") if lost else "zararlı işlem yok"
    assert measures["Kâr faktörü"] == expected
    assert measures["Sortino"] != "–"
    assert app.problems == []


def test_final_look_count_is_shown_and_grows_after_a_final_run(app):
    """G-912: final seçilince şimdiye kadar kaç kez bakıldığı yazar; final testinden sonra sayı artar."""
    app.open()
    app.reveal("#strateji-donem")
    app.page.select_option("#strateji-donem", "final")
    app._wait("() => /\\d+ kez bakıldı/.test(document.getElementById('final-bakis').textContent)",
              None, 20_000, "Final bakış sayısı gelmedi")
    before = int(app.page.inner_text("#final-bakis").split("şimdiye kadar ")[1].split(" kez")[0])
    run_test(app)
    app._wait(f"() => document.getElementById('final-bakis').textContent.includes('şimdiye kadar {before + 1} kez')",
              None, 20_000, "Final testinden sonra sayı artmadı")
    assert app.problems == []


def test_final_look_warning_gets_stronger_at_the_limit(app):
    app.open()
    app.page.route("**/api/strategy/final-looks", lambda route: route.fulfill(json={"count": 10, "limit": 10}))
    app.reveal("#strateji-donem")
    app.page.select_option("#strateji-donem", "final")
    app.page.wait_for_selector("#final-bakis", state="visible")
    assert "sınıra ulaştı" in app.page.inner_text("#final-bakis")
    app.page.select_option("#strateji-donem", "gelistirme")
    assert not app.page.is_visible("#final-bakis")


def test_late_final_look_answer_does_not_overwrite_the_newer_count(app):
    app.open()
    waiting = []
    app.page.route("**/api/strategy/final-looks", lambda route: waiting.append(route))
    app.reveal("#strateji-donem")
    for period in ("final", "gelistirme", "final"):  # iki istek: eski ve yeni
        app.page.select_option("#strateji-donem", period)
    app.page.wait_for_timeout(300)
    old, new = waiting
    new.fulfill(json={"count": 12, "limit": 10})
    app.page.wait_for_selector("#final-bakis", state="visible")
    with app.page.expect_response("**/api/strategy/final-looks"):
        old.fulfill(json={"count": 3, "limit": 10})
    app.page.wait_for_timeout(200)
    assert "şimdiye kadar 12 kez" in app.page.inner_text("#final-bakis")


def test_best_trades_note_says_what_the_result_depends_on(app):
    """G-1012: az işlem, kazancın tamamı 5 işlemden, karşılaştırmayı geçmek 5 işleme bağlı, dayanıklı sonuç."""
    app.open()
    notes = app.page.evaluate("""async () => {
        const { bestTradesNote } = await import('/static/js/best-trades.js');
        const part = (total, trades = 40) => ({ count: 5, trades, total_return: total, annual_return: null });
        return [bestTradesNote(part(null, 3), 0.5, 0.2), bestTradesNote(part(-0.1), 0.5, 0.2),
                bestTradesNote(part(0.1), 0.5, 0.2), bestTradesNote(part(0.4), 0.5, 0.2),
                bestTradesNote(part(null, 0), 0, 0.2), bestTradesNote(undefined, 0.5, 0.2)];
    }""")
    assert notes[4:] == [None, None]
    assert [note["warning"] for note in notes[:4]] == [True, True, True, False]
    assert "Sadece 3 işlem var" in notes[0]["text"]
    assert "Kazancın tamamı bu 5 işlemden geliyor" in notes[1]["text"]
    assert "Karşılaştırmayı (+%20,0) geçmesi bu 5 işleme bağlı" in notes[2]["text"]
    assert notes[3]["text"] == ("En iyi 5 işlem olmasaydı toplam getiri +%40,0 olurdu (asıl sonuç +%50,0, işlem sayısı "
                                "40).")
    assert app.problems == []


# --- G-1100: vergi ve yıllık fon gideri (varsayılan kapalı) ---------------------------------------

def test_tax_and_fund_cost_are_off_by_default_and_reported_when_set(app):
    app.open()
    bodies = []
    app.page.on("request", lambda request: bodies.append(request.post_data_json)
                if request.method == "POST" and "/api/strategy/test" in request.url else None)
    run_single(app)
    assert "tax" not in bodies[-1]  # varsayılan: kapalı
    assert "Vergi" not in app.page.inner_text("#strateji-notlar")

    app.reveal("#varsayimlar")
    app.page.click("#varsayimlar")
    app.page.wait_for_selector("#varsayim-penceresi", state="visible")
    assert app.page.input_value("#varsayim-vergi") == "0"
    app.page.fill("#varsayim-vergi", "26.375")
    app.page.fill("#varsayim-muaf", "30")
    app.page.fill("#varsayim-fon", "0.2")
    app.page.click("#varsayim-tamam")
    app.page.wait_for_selector("#varsayim-penceresi", state="hidden")
    assert "vergi" in app.page.inner_text("#varsayimlar")

    run_single(app)
    assert bodies[-1]["tax"] == {"tax_pct": 26.375, "exempt_pct": 30, "fund_cost_pct": 0.2}
    assert "tax_pct" not in bodies[-1]["assumptions"]  # öteki ekranların varsayımları değişmez
    assert "Vergi" in app.page.inner_text("#strateji-notlar")
    assert "vergi %26,375" in app.page.inner_text("#strateji-ozet .baslik")

    app.page.reload()  # seçim hatırlanır
    app.open()
    app.reveal("#varsayimlar")
    app.page.click("#varsayimlar")
    assert app.page.input_value("#varsayim-vergi") == "26.375"
    app.page.fill("#varsayim-vergi", "80")  # sınırın dışı: pencere kapanmaz
    app.page.click("#varsayim-tamam")
    assert "Vergi oranı" in app.page.inner_text("#varsayim-hata")
    app.page.fill("#varsayim-vergi", "")
    app.page.locator("#varsayim-vergi").press_sequentially("1e")  # okunamayan yazı 0 sayılıp vergi sessizce kapanmaz
    app.page.click("#varsayim-tamam")
    assert app.page.is_visible("#varsayim-penceresi") and "Vergi oranı" in app.page.inner_text("#varsayim-hata")


def test_buy_and_hold_annual_values_are_filled(app):
    """G-1372: sonuç tablosunda al-tut'un yıllık getirisi ve oynaklığı da yazar ("—" değil)."""
    app.open()
    run_test(app)
    app.strategy_tab("sonuc")
    rows = {cells[0]: cells[1:] for cells in app.page.eval_on_selector_all(
        "#strateji-metrikler tr", "rows => rows.map(r => [...r.children].map(c => c.textContent.trim()))")}
    for name in ("Yıllık getiri", "Yıllık oynaklık"):
        assert "%" in rows[name][1], rows[name]


HOURLY_CODE = '''@strateji(ad="Saatlik ortalama")
def k(f, g, p):
    ust = f.close > g.sma(20)
    return ust, ~ust
'''


def test_strategy_keeps_its_candle_when_saved_and_opened(app):
    """G-1774: haftalık ölçülen strateji haftalık kaydedilir; açılınca mum yeniden seçilir, satırı olmayan kod günlüktür."""
    app.open("#AAPL/1d")
    app.page.fill("#strateji-kodu", HOURLY_CODE)
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1w")
    assert "haftalık" in app.page.inner_text("#test-ayar-ozet")
    run_test(app)
    assert app.page.inner_text("#strateji-ozet .baslik").endswith("· haftalık")
    assert "haftanın son işlem gününün kapanışında" in app.page.inner_text("#strateji-notlar")
    app.page.click("#strateji-kaydet")
    app.page.wait_for_function("() => document.getElementById('strateji-durum').textContent.startsWith('Kaydedildi')")
    saved = app.page.evaluate("async () => { const [item] = await (await fetch('/api/strategies')).json();"
                              " return (await fetch('/api/strategies/' + item.file)).json(); }")
    assert saved["code"].startswith("# Mum: 1w\n")
    app.page.select_option("#strateji-mum", "1d", force=True)
    app.strategy_tab("kayitli")
    app.page.click("#kayitli-tablosu button[data-islem=ac]")
    app.page.wait_for_function("() => document.getElementById('strateji-mum').value === '1w'")
    assert app.page.input_value("#strateji-kodu") == saved["code"]
    app.page.fill("#strateji-kodu", HOURLY_CODE)
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1d")
    app.strategy_tab("kayitli")
    app.page.click("#kayitli-tablosu button[data-islem=ac]")
    app.page.wait_for_function("() => document.getElementById('strateji-mum').value === '1w'")
    app.page.focus("#strateji-kodu")
    app.page.keyboard.press("Control+z")
    assert app.page.input_value("#strateji-kodu") == HOURLY_CODE
    assert app.page.input_value("#strateji-mum") == "1d"  # geri gelen kodun mumu
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1d")
    assert "# Mum" not in app.page.input_value("#strateji-kodu")  # kod ile seçim ayrı şey söylemez
    app.page.fill("#strateji-kodu", saved["code"])
    assert app.page.input_value("#strateji-mum") == "1w"
    assert app.problems == []


def test_hourly_test_runs_for_crypto_and_explains_itself_elsewhere(app):
    """G-1472: Test ayarlarında mum boyu; kriptoda saatli işlem listesi, hissede nedeni yazan ret."""
    app.open("#BTCUSDT/1d")
    app.page.fill("#strateji-kodu", HOURLY_CODE)
    app.reveal("#strateji-mum")
    app.page.select_option("#strateji-mum", "1h")
    assert "saatlik" in app.page.inner_text("#test-ayar-ozet")
    run_test(app)
    header = app.page.inner_text("#strateji-ozet .baslik")
    assert "BTCUSDT" in header and "sonraki saatin açılışı" in header and header.endswith("· saatlik"), header
    app.strategy_tab("sonuc")
    head = app.page.inner_text("#islem-tablosu thead")
    assert "Süre (saat)" in head and "Gün" not in head
    assert ":00" in app.page.inner_text("#islem-tablosu tbody tr:first-child")
    app.page.click("#strateji-karsilastir")
    assert "saatlik mumla çalışmaz" in app.page.inner_text("#strateji-durum")
    assert not app.page.is_visible("#karsilastir-penceresi")
    assert app.problems == []

    app.open("#THYAO.IS/1d")  # kod ve mum seçimi kalır
    app.legend()
    app.strategy_tab("kod")
    run_test(app)
    assert "sadece kripto" in app.page.inner_text("#strateji-durum")
    assert only_strategy_request_failed(app.problems), app.problems
