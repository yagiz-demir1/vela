"""Strateji atölyesi → Nedensellik (G-146): tablo yoksa uyarı, zincir testi, Gemini önerisi, sert hareketler, kayıt."""

import json
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

from vela.causal import forward, headlines, workspace

ENERJI = "close:sektor:BIST/Enerji"
BANKA = "close:sektor:BIST/Banka"


def _write_panel(second_link: bool = False, geopolitics: bool = False, shake: bool = False,
                 aftermath: bool = False, rates: bool = False, schema: int | None = workspace.SCHEMA,
                 era: bool = False) -> None:
    """Sahte hizalanmış tablo: petrol düşünce ertesi gün enerji sektörü düşer. `second_link`: enerjiden bir gün
    sonra banka da aynı yöne gider (iki adımlı gerçek zincir, G-371). `geopolitics`: jeopolitik risk endeksinin eylem
    sütunu da vardır (G-427): "savaş ya da çatışma" türünün geçmiş örnekleri oluşur. `shake`: petrolün sert düştüğü
    gün BIST 100 **rastgele yönde** sert oynar (G-471): yön etkisi yok, büyük hareket var. `aftermath`: petrolün sert
    düştüğü günden 2 ve 3 gün sonra da BIST 100 rastgele yönde sert oynar (G-472): sonraki günlerde büyük hareket.
    `era`: petrolün sert düşüşleri sadece ikinci yarıda, BIST 100 ikinci yarıda her gün yükselir (G-883): olay günleri
    yükselen yıllarda yoğun, farkın dönemden geldiği uyarısı çıkar."""
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2001-01-01", periods=6300)
    n = len(days)
    oil = rng.normal(0, 0.02, n)
    energy = rng.normal(0, 0.012, n)
    energy[1:] += 0.012 * np.sign(oil[:-1])
    bank = rng.normal(0, 0.014, n)
    if second_link:
        bank[1:] += 0.014 * np.sign(energy[:-1])
    data = {"close:BZ=F": oil, "close:USDTRY=X": rng.normal(0, 0.005, n), "close:XU100.IS": rng.normal(0, 0.015, n),
            ENERJI: energy, BANKA: bank}
    if shake:
        data["close:XU100.IS"] = data["close:XU100.IS"] + np.where(
            oil < -0.035, 0.06 * np.random.default_rng(11).choice([-1.0, 1.0], size=n), 0.0)
    if aftermath:
        for offset in (2, 3):
            hit = np.flatnonzero(oil < -0.035) + offset
            hit = hit[hit < n]
            data["close:XU100.IS"][hit] += 0.06 * np.random.default_rng(20 + offset).choice([-1.0, 1.0], size=len(hit))
    if era:
        half = n // 2
        data["close:BZ=F"][:half] = np.maximum(data["close:BZ=F"][:half], -0.03)
        data["close:XU100.IS"][half:] = np.abs(data["close:XU100.IS"][half:]) + 0.001
    panel = pd.DataFrame({k: 100 * np.cumprod(1 + v) for k, v in data.items()}, index=days)
    panel["olay:tcmb_faiz"] = 0.0
    if rates:  # G-476: basamaklı seri: yılda birkaç artırım ve indirim, diğer günler değişmez
        rate = np.full(n, 20.0)
        for k, position in enumerate(range(300, n - 100, 45)):
            rate[position:] += 0.5 if k % 3 else -1.0
        panel["faiz:TRY"] = rate
    if geopolitics:
        panel["jeopolitik:gpr_eylem"] = 100 + np.random.default_rng(8).normal(0, 20, n)
    panel.to_parquet(folder / "hizali.parquet")
    meta = {"built_at": "2026-12-08T22:00:00+00:00", "rows": n, "columns": len(panel.columns),
            "first_date": days[0].strftime("%Y-%m-%d"), "last_date": days[-1].strftime("%Y-%m-%d"),
            "sectors": 2, "failed": []}
    if schema is not None:  # None: programın eski sürümüyle kurulmuş tablo (G-746)
        meta["schema"] = schema
    (folder / "tablo.json").write_text(json.dumps(meta), encoding="utf-8")


def _open(app, section: str = "zincir") -> None:
    """Nedensellik sayfasını açar. Sayfa "Soru" bölümüyle açılır (G-424); eski bölümler "Gelişmiş" altındadır."""
    app.open_workshop("nedensellik")
    if section == "soru":
        return
    if app.page.get_attribute("#nd-eski-ac", "aria-expanded") != "true":
        app.page.click("#nd-eski-ac")
    app.page.click(f"#nedensellik .alt-sekme[data-bolum='{section}']")


def test_causal_page_without_table_asks_to_prepare(app):
    app.open()
    _open(app)
    app.page.wait_for_selector("#nedensellik", state="visible")
    assert app.page.is_hidden("#grafik")  # sayfa grafiğin yerine açılır
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.includes('Veri tablosu yok')")
    assert app.page.is_disabled("#nd-test")
    assert app.page.inner_text("#nd-hazirla") == "Veriyi hazırla"
    # G-397: listeler boşken sebep açıkça yazılır, büyük düğmeyle hazırlanır; seçim kutuları kapalı
    app.page.wait_for_selector("#nd-hazir-degil", state="visible")
    box = app.page.inner_text("#nd-hazir-degil")
    assert "Neden ve Hedef" in box and "haber" in box
    assert app.page.inner_text("#nd-hazirla-buyuk") == "Veriyi hazırla"
    for select in ("#nd-neden", "#nd-hedef", "#nd-derin-neden"):
        assert app.page.is_disabled(select)
    assert app.page.is_disabled("#nd-oto")
    assert app.problems == []


def test_causal_page_build_progress_then_lists_fill(app):
    """G-397: büyük düğme hazırlamayı başlatır, ilerleme kutuda görünür, bitince kutu kaybolur ve listeler dolar."""
    started = {"n": 0}

    def status(route):
        ready = started["n"] > 0 and Path(os.environ["VELA_NEDENSELLIK_DIR"], "hizali.parquet").exists()
        body = {"ready": ready, "building": started["n"] > 0 and not ready, "done": 300, "total": 1196,
                "error": None, "phase": "okunuyor", "built_at": "2026-12-08T22:00:00+00:00" if ready else None,
                "rows": 6300, "columns": 6, "first_date": "2001-01-01", "last_date": "2025-02-24",
                "sectors": 2, "failed": [], "trials": 0, "forward": 0}
        route.fulfill(json={k: v for k, v in body.items()})

    def build(route):
        started["n"] += 1
        route.fulfill(json={"started": True})

    app.page.route("**/api/causal/status", status)
    app.page.route("**/api/causal/build", build)
    app.open()
    _open(app)
    app.page.wait_for_selector("#nd-hazir-degil", state="visible")
    app.page.click("#nd-hazirla-buyuk")
    app.page.wait_for_function("() => document.querySelector('#nd-hazir-degil').textContent.includes('300/1196')")
    assert app.page.is_disabled("#nd-hazirla-buyuk")
    _write_panel()  # sunucu tabloyu bitirdi
    app.page.wait_for_selector("#nd-hazir-degil", state="hidden", timeout=10000)
    app.page.wait_for_function("() => document.querySelector('#nd-neden').value === 'close:BZ=F'")
    assert not app.page.is_disabled("#nd-neden")
    assert app.page.locator("#nd-hedef option").count() > 1
    assert started["n"] == 1
    assert app.problems == []


def test_causal_page_chain_gemini_sharp_and_records(app):
    _write_panel()
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-adimlar .nd-adim').length === 2")
    assert app.page.input_value("#nd-neden") == "close:BZ=F"
    assert app.page.is_hidden("#nd-test")  # G-371: elle kurucu "Gelişmiş" altında, varsayılan kapalı
    app.page.click("#nd-gelismis > summary")
    steps = app.page.locator("#nd-adimlar .nd-adim")
    steps.nth(0).locator(".nd-sutun").select_option(ENERJI)
    steps.nth(0).locator(".nd-yon").select_option("down")
    steps.nth(1).locator(".nd-sutun").select_option(BANKA)
    app.page.fill("#nd-etiket", "petrol → enerji → banka")
    app.page.click("#nd-test")
    app.page.wait_for_selector("#nd-sonuc .nd-kart")
    card = app.page.inner_text("#nd-sonuc .nd-kart")
    assert "2000–2017 (bulma)" in card and "2018– (doğrulama)" in card and "Şans düzeltmesi" in card
    assert "Enerji" in card and "Banka" in card
    # Hisseler varsayılan listede yok; işaretlenince gelmez (sahte tabloda hisse yok) ama liste yeniden dolar
    assert app.page.locator("#nd-neden option[value='close:THYAO.IS']").count() == 0

    app.page.click("#nd-degisim")
    app.page.wait_for_selector("#nd-degisim-sonuc .nd-kart")
    assert "öncesi" in app.page.inner_text("#nd-degisim-sonuc")

    app.page.click("#nd-ters")  # G-156: ters giden vakalar
    app.page.wait_for_selector("#nd-ters-sonuc .nd-kart")
    assert "koptu" in app.page.inner_text("#nd-ters-sonuc")

    app.page.click("#nd-ortak")  # G-173: ortak neden kontrolü (sahte tabloda varsayılan aday yok)
    app.page.wait_for_selector("#nd-ortak-sonuc .nd-kart")
    confounders = app.page.inner_text("#nd-ortak-sonuc").lower()  # başlıklar CSS ile büyük harf
    assert "2000–2017 (bulma)" in confounders and "2018– (doğrulama)" in confounders and "aday yok" in confounders

    app.page.click("#nedensellik .alt-sekme[data-bolum='gemini']")
    assert app.page.is_visible("#nd-soru") and app.page.is_hidden("#nd-test")
    app.page.fill("#nd-soru", "Petrol sektörleri nasıl etkiler?")
    app.page.click("#nd-oner")
    app.page.wait_for_selector("#nd-oneri-sonuc .nd-kart")
    proposal = app.page.inner_text("#nd-oneri-sonuc")
    assert "Sahte mekanizma" in proposal and "ileri test" in proposal

    app.page.click("#nedensellik .alt-sekme[data-bolum='sert']")
    app.page.select_option("#nd-sert-sutun", "close:XU100.IS")
    app.page.fill("#nd-sert-bas", "2020-01-01")
    app.page.check("#nd-sert-haber")  # G-167: gizli arşiv + KAP/NSM (sahte)
    app.page.click("#nd-sert")
    app.page.wait_for_selector("#nd-sert-sonuc table tbody tr")
    sharp = app.page.inner_text("#nd-sert-sonuc")
    assert "Başlıklar: 3 yeni başlık" in sharp and "gizli arşivden 2" in sharp and "KAP ve NSM okundu" in sharp
    assert "sert gün" in sharp and "Sosyal medya: veri yok" in sharp and "sıradan günlerde" in sharp and "sert günlerde" in sharp

    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-ileri table tbody tr")
    assert app.page.locator("#nd-denemeler table tbody tr").count() == 2  # elle zincir + Gemini önerisi
    chains = app.page.inner_text("#nd-ileri")  # G-205: zincir karnesi
    assert "Erken" in chains and "Henüz hükmü verilen zincir yok" in chains and "en az 10" in chains
    assert app.page.locator("#nd-ileri table tbody tr").count() == 1  # sadece Gemini önerisi kendiliğinden girer
    assert app.page.locator("#nd-denemeler table tbody tr", has_text="İzleniyor").count() == 1
    app.page.locator("#nd-denemeler button", has_text="İleri teste ekle").click()  # elle zincir
    app.page.wait_for_function("() => document.querySelectorAll('#nd-ileri table tbody tr').length === 2")
    assert app.page.locator("#nd-denemeler table tbody tr", has_text="İzleniyor").count() == 2
    assert "petrol → enerji → banka" in app.page.inner_text("#nd-ileri")
    app.page.wait_for_selector("#nd-karne table tbody tr")  # G-172: YZ karnesi
    card = app.page.inner_text("#nd-karne")
    assert "Gemini" in card and "Tarama" in card and "Senin zincirlerin" in card and "en az 20" in card
    assert app.problems == []


def test_causal_question_fills_builder_draws_diagram_and_remembers_strong_model(app):
    """G-153: soru → zincir kurucu dolar (deneme sayılmaz); test sonucunda oklu şema; güçlü model seçimi saklanır."""
    from sunucu import CAUSAL_STRONG

    _write_panel()
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-adimlar .nd-adim').length === 2")
    assert not app.page.is_checked("#nd-guclu")  # güçlü (ücretli) model varsayılan kapalı
    app.page.click("#nd-gelismis > summary")  # G-371: soru kutusu ve kurucu "Gelişmiş" altında; seçim saklanır
    app.page.fill("#nd-sor-metin", "Petrol düşerse enerji ve bankalar ne olur?")
    app.page.click("#nd-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-sor-not').textContent.includes('Sahte mekanizma')")
    assert "deneme sayılmadı" in app.page.inner_text("#nd-sor-not")
    assert CAUSAL_STRONG[-1] is False
    steps = app.page.locator("#nd-adimlar .nd-adim")
    assert steps.count() == 2
    assert app.page.input_value("#nd-neden") == "close:BZ=F" and app.page.input_value("#nd-neden-yon") == "down"
    assert steps.nth(0).locator(".nd-sutun").input_value() == ENERJI  # sahte model istemdeki sırayla seçer
    assert steps.nth(1).locator(".nd-sutun").input_value() == BANKA
    assert steps.nth(1).locator(".nd-yon").input_value() == "down"
    assert "Sahte mekanizma" in app.page.input_value("#nd-etiket")
    assert steps.nth(1).locator(".nd-endeks").count() == 1  # endeksten arındırma satırda görünür ve teste gider

    with app.page.expect_request("**/api/causal/chain") as sent:
        app.page.click("#nd-test")
    assert json.loads(sent.value.post_data)["spec"]["steps"][1]["market"] == "close:XU100.IS"
    app.page.wait_for_selector("#nd-sonuc .nd-kart svg.nd-sema")
    diagram = app.page.locator("#nd-sonuc svg.nd-sema")
    assert diagram.locator(".nd-dugum").count() == 3 and diagram.locator(".nd-ok").count() == 2
    text = diagram.text_content()
    assert "Enerji" in text and "Banka" in text and "n=" in text and "taban" in text
    summary = app.page.inner_text("#nd-sonuc .nd-ozet")  # G-154: kartın altında kısa özet (yapay zekasız)
    assert "2000–2017" in summary and "Hüküm" in summary and "her zamanki oran" in summary
    app.page.click("#nd-sonuc .nd-anlat")
    app.page.wait_for_function("() => document.querySelector('#nd-sonuc .nd-aciklama').textContent.includes('Sahte açıklama')")

    app.page.check("#nd-guclu")
    app.open()  # sayfayı yeniden yükler
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    assert app.page.is_checked("#nd-guclu")  # seçim saklanır
    app.page.fill("#nd-sor-metin", "Petrol düşerse bankalar?")
    app.page.click("#nd-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-sor-not').textContent.includes('Sahte mekanizma')")
    assert CAUSAL_STRONG[-1] is True
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-denemeler table tbody tr")
    assert app.page.locator("#nd-denemeler table tbody tr").count() == 1  # sadece "Test et"; sorular deneme değil
    assert app.problems == []


def test_causal_loop_runs_rounds_and_stops(app):
    """G-155: otomatik araştırma döngüsü seçilen tur sayısı kadar çalışır; Durdur sonraki turu başlatmaz."""
    import time

    from sunucu import CAUSAL_OPTIONS

    _write_panel()
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.click("#nedensellik .alt-sekme[data-bolum='gemini']")
    assert not app.page.is_checked("#nd-dongu-ucretli") and not app.page.is_checked("#nd-dongu-hisse")
    app.page.fill("#nd-soru", "Petrol sektörleri nasıl etkiler?")
    app.page.select_option("#nd-dongu-tur", "2")
    app.page.click("#nd-dongu")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-dongu-sonuc .nd-tur').length === 2")
    app.page.wait_for_function("() => document.querySelector('#nd-dongu').textContent === 'Döngüyü başlat'")
    rounds = app.page.text_content("#nd-dongu-sonuc")  # başlıklar CSS ile büyük harf
    assert "Tur 1" in rounds and "Tur 2" in rounds
    assert app.page.locator("#nd-dongu-sonuc .nd-kart").count() >= 1  # ilk tur ölçüldü; aynı zincir tekrar deneme değil
    assert CAUSAL_OPTIONS[-1] == {"paid_fallback": False}  # ücretli geçiş varsayılan kapalı
    assert "tur" in app.page.inner_text("#nd-dongu-sayac")

    def slow(route):
        time.sleep(0.4)
        route.continue_()

    app.page.route("**/api/causal/loop", slow)
    app.page.select_option("#nd-dongu-tur", "5")
    app.page.click("#nd-dongu")
    app.page.wait_for_function("() => document.querySelector('#nd-dongu').textContent === 'Durdur'")
    app.page.click("#nd-dongu")
    app.page.wait_for_function("() => document.querySelector('#nd-dongu').textContent === 'Döngüyü başlat'")
    assert app.page.locator("#nd-dongu-sonuc .nd-tur").count() < 5  # durdurulunca kalan turlar başlamaz
    assert "durduruldu" in app.page.inner_text("#nd-durum")
    assert app.problems == []


def test_simple_chain_needs_only_the_cause_and_fills_the_hidden_builder(app):
    """G-371: sadece neden seçilir; yönü, gecikmeyi ve ara adımları motor bulur. Hedef seçilirse zincir orada biter."""
    _write_panel(second_link=True)
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-hedef option').length > 3")
    assert app.page.input_value("#nd-hedef") == "" and app.page.is_hidden("#nd-adimlar")
    assert app.page.locator("#nd-hedef option[value^='olay:']").count() == 0  # takvim olayı hedef olamaz
    with app.page.expect_request("**/api/causal/auto") as sent:
        app.page.click("#nd-oto")
    assert json.loads(sent.value.post_data) == {"cause": {"column": "close:BZ=F", "direction": "down"},
                                                "target": None, "gemini": False, "strong": False}
    app.page.wait_for_selector("#nd-oto-sonuc .nd-kart svg.nd-sema")
    text = app.page.inner_text("#nd-oto-sonuc")
    assert "aday tarandı" in text and "Destekleniyor" in text and "Doğrulama düzeltmesi" in text
    first = app.page.locator("#nd-oto-sonuc .nd-kart").first.inner_text()
    assert "Enerji" in first and "Banka" in first
    steps = app.page.locator("#nd-adimlar .nd-adim")  # en iyi zincir kurucuya yazıldı (alttaki araçlar için)
    assert steps.nth(0).locator(".nd-sutun").input_value() == ENERJI
    assert steps.nth(1).locator(".nd-sutun").input_value() == BANKA
    assert app.page.is_hidden("#nd-adimlar")  # ama "Gelişmiş" kendiliğinden açılmaz

    app.page.select_option("#nd-hedef", BANKA)
    app.page.click("#nd-oto")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-oto-sonuc .nd-kart').length >= 1 && !document.querySelector('#nd-oto').disabled")
    chains = app.page.locator("#nd-oto-sonuc .nd-kart .nd-zincir")
    for index in range(chains.count()):
        assert "Banka" in chains.nth(index).inner_text().split("→")[-1]  # her zincir hedefte biter
    assert app.problems == []


def test_deep_search_shows_progress_then_candidates_and_adds_to_forward_test(app):
    """G-372: derin arama arka planda çalışır; sonuç hüküm sayıları ve tabloyla gelir, zincir ileri teste eklenir."""
    _write_panel(second_link=True)
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.click("#nedensellik .alt-sekme[data-bolum='derin']")
    assert app.page.input_value("#nd-derin-neden") == "close:BZ=F"
    app.page.click("#nd-derin")
    app.page.wait_for_selector("#nd-derin-sonuc table tbody tr", timeout=60000)
    text = app.page.inner_text("#nd-derin-sonuc")
    assert "aday tarandı" in text and "3 geçiş" in text and "Hükümler" in text and "Destekleniyor" in text
    first = app.page.locator("#nd-derin-sonuc table tbody tr").first
    assert "Enerji" in first.inner_text() and "Banka" in first.inner_text() and "×" in first.inner_text()
    assert app.page.inner_text("#nd-derin-ilerleme") == ""
    first.locator("button", has_text="İleri teste ekle").click()
    app.page.wait_for_function("() => document.querySelector('#nd-derin-sonuc table tbody tr').textContent.includes('İzleniyor')")
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-ileri table tbody tr")
    app.page.click("#nedensellik .alt-sekme[data-bolum='derin']")  # sekmeye dönünce son sonuç yerinde
    app.page.wait_for_selector("#nd-derin-sonuc table tbody tr")
    assert "İzleniyor" in app.page.locator("#nd-derin-sonuc table tbody tr").first.inner_text()
    assert app.problems == []



def test_simple_chain_without_result_says_so_clearly_and_retries_without_target(app):
    """G-398: zincir çıkmazsa küçük gri not yerine açık kart: bulunamadı, neden olabilir, ne denenir; tek tuşla hedefsiz."""
    _write_panel()
    calls = []

    def auto(route):
        body = json.loads(route.request.post_data)
        calls.append(body)
        route.fulfill(json={"cause": body["cause"], "target": body["target"], "chains": [], "screened": 4192,
                            "family": 9, "suggested": [], "rejected": [],
                            "note": "Hedefe ulaşan anlamlı zincir bulunamadı. Öngörü gücü nedensellik değildir."})

    app.page.route("**/api/causal/auto", auto)
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-hedef option').length > 3")
    app.page.select_option("#nd-hedef", BANKA)
    app.page.click("#nd-oto")
    app.page.wait_for_selector("#nd-oto-sonuc .nd-bos")
    card = app.page.inner_text("#nd-oto-sonuc .nd-bos")
    assert "Zincir bulunamadı" in card and "4192" in card
    assert "Derin arama" in card and "yön" in card
    assert "Bitti" in app.page.inner_text("#nd-durum")  # iş bitti, takılmadı
    app.page.click("#nd-oto-hedefsiz")
    app.page.wait_for_function("(n) => document.querySelectorAll('#nd-oto-sonuc .nd-bos').length === 1", arg=None)
    app.page.wait_for_function("() => !document.querySelector('#nd-oto').disabled")
    assert len(calls) == 2 and calls[1]["target"] is None and app.page.input_value("#nd-hedef") == ""
    assert app.page.locator("#nd-oto-hedefsiz").count() == 0  # hedef yokken bu düğme çıkmaz
    assert app.problems == []


# --- G-424: tek soru kutusu ---------------------------------------------------------------------------------------------


def _ready(app) -> None:
    _write_panel()
    app.open()
    _open(app, "soru")
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    # Hedef listesi düğmelerden ayrı yüklenir; dolmadan aramaya yazılan metin liste dolunca silinir (G-473)
    app.page.wait_for_function("() => document.querySelectorAll('#nd-tek-hedef option').length > 1")


def test_causal_page_opens_with_the_question_box_and_old_sections_are_under_advanced(app):
    _ready(app)
    assert app.page.is_visible("#nd-tek-metin") and app.page.is_hidden("#nd-neden")
    assert app.page.is_hidden("#nedensellik .alt-sekme[data-bolum='zincir']")
    app.page.click("#nd-eski-ac")
    assert app.page.get_attribute("#nd-eski-ac", "aria-expanded") == "true"
    app.page.click("#nedensellik .alt-sekme[data-bolum='zincir']")
    assert app.page.is_visible("#nd-neden") and app.page.is_hidden("#nd-tek-metin")
    app.page.click("#nedensellik .alt-sekme[data-bolum='soru']")
    assert app.page.is_visible("#nd-tek-metin")
    app.page.click("#nedensellik .alt-sekme[data-bolum='zincir']")
    app.page.click("#nd-eski-ac")  # gelişmiş kapanınca açık kalan eski bölüm sekmesiz kalmaz: soruya dönülür
    assert app.page.is_visible("#nd-tek-metin") and app.page.is_hidden("#nd-neden")
    app.page.click("#nd-eski-ac")
    app.page.reload()  # seçim saklanır: gelişmiş sekmeler açık gelir
    app.wait_until_ready()
    _open(app, "soru")
    assert app.page.is_visible("#nedensellik .alt-sekme[data-bolum='zincir']")
    assert app.problems == []


def test_event_question_shows_measured_effect_and_labels_what_could_not_be_measured(app):
    _ready(app)
    app.page.click("#nedensellik .nd-ornek >> nth=1")  # örnek düğmesi kutuyu doldurur
    assert "faiz" in app.page.input_value("#nd-tek-metin")
    app.page.fill("#nd-tek-metin", "Petrol düşerse BIST 100 ne olur?")
    app.page.press("#nd-tek-metin", "Enter")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "BIST 100" in text and "Olay etkisi" in text and "yapay zeka sınıfladı" in text
    cards = app.page.locator("#nd-tek-sonuc .nd-kart")
    assert cards.count() == 2
    assert "Brent" in cards.nth(0).inner_text() and "olağan günlerde bu oran" in cards.nth(0).inner_text()
    assert cards.nth(0).locator("table").first.locator("tbody tr").count() == 3  # yön: tepki, 1 hafta, 1 ay
    assert cards.nth(0).locator("details").first.locator("table tbody tr").count() == 3  # G-471: büyüklük tablosu ayrıntıda
    assert cards.nth(0).locator("details.nd-tek-sonra table").count() == 2  # G-472: sonraki günlerin iki tablosu
    assert "geçmiş veri yok" in cards.nth(1).inner_text()
    assert app.page.inner_text("#nd-durum") == "Bitti."
    assert app.problems == []


def test_geopolitical_answer_says_its_past_examples_come_from_a_proxy_index(app):
    """G-427: jeopolitik türün geçmişi risk endeksinin sıçradığı günlerdir; olay kartı ve hisse görünümü bunu yazar."""
    _write_panel(geopolitics=True)
    app.open()
    _open(app, "soru")
    app.page.wait_for_function("() => document.querySelector('#nd-veri').textContent.startsWith('Veri: 2001')")
    app.page.fill("#nd-tek-metin", "Petrol düşerse BIST 100 ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    cards = app.page.locator("#nd-tek-sonuc .nd-kart")
    war = cards.nth(1).inner_text()
    assert "Savaş ya da silahlı çatışma" in war and "geçmiş veri yok" not in war
    assert "jeopolitik risk endeksinin" in war and "vekil ölçü" in war
    assert "vekil ölçü" not in cards.nth(0).inner_text()  # petrol kendi fiyatından ölçülür
    app.page.fill("#nd-tek-metin", "BIST 100")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('birlikte düzeltildi')")
    assert "vekil ölçü" in app.page.inner_text("#nd-tek-sonuc")
    assert app.problems == []


def test_event_that_shakes_the_target_in_either_direction_is_shown_as_big_moves(app):
    """G-471: yönü değiştirmeyen ama hedefi oynatan olay "büyük hareket" olarak görünür: olay kartında, hisse
    görünümünde ve ileri test kaydında (büyüklük tahmini)."""
    _write_panel(shake=True)
    app.open()
    _open(app, "soru")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.fill("#nd-tek-metin", "Petrol düşerse BIST 100 ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    card = app.page.locator("#nd-tek-sonuc .nd-kart").nth(0).inner_text()
    assert "Belirgin fark yok" in card and "Büyük hareket olağandan sık" in card  # yön yok, büyüklük var
    assert "kadarında büyük hareket etti" in card
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "en büyük %10" in text and "oynaklık kümelenmesi" in text  # tanım ve uyarı yazılı
    assert "1 belirgin sonuç ileri testte izleniyor (1 yeni)" in text
    app.page.fill("#nd-tek-metin", "BIST 100")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('birlikte düzeltildi')")
    assert "hareket büyüklüğünde belirgin fark var" in app.page.inner_text("#nd-tek-sonuc")
    row = app.page.inner_text("#nd-tek-sonuc table.nd-tek-buyukluk tbody tr >> nth=0")
    assert "Brent" in row and "Büyük hareket olağandan sık" in row
    assert "en büyük %10" in app.page.inner_text("#nd-tek-sonuc")
    app.page.click("#nd-eski-ac")
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-olay-ileri table tbody tr")
    row = app.page.locator("#nd-olay-ileri table tbody tr", has_text="Brent").first.inner_text()
    assert "sık büyük hareket eder" in row and "Bekliyor" in row
    assert "büyük hareket sıklığıdır" in app.page.inner_text("#nd-olay-ileri")
    assert app.problems == []


def test_days_after_the_event_are_shown_separately_from_the_first_reaction(app):
    """G-472: olay günü ve ertesi gün bittikten sonraki günler ayrı ölçülür ve ayrı gösterilir: olay kartında, hisse
    görünümünde ve ileri test kaydında ("sonraki N gün" tahmini)."""
    _write_panel(aftermath=True)
    app.open()
    _open(app, "soru")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.fill("#nd-tek-metin", "Petrol düşerse BIST 100 ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    card = app.page.locator("#nd-tek-sonuc .nd-kart").nth(0).inner_text()
    assert "SONRAKİ GÜNLER" in card.upper() and "İlk tepkiden sonraki 1 işlem gününde" in card
    assert "kadarında büyük hareket etti" in card
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "olay günü ve ertesi gün" in text and "ileri testte izleniyor" in text
    plain = app.page.locator("#nd-tek-sonuc .nd-kart").nth(1).inner_text()  # geçmişi olmayan türde bölüm yok
    assert "geçmiş veri yok" in plain and "SONRAKİ GÜNLER" not in plain.upper()
    app.page.fill("#nd-tek-metin", "BIST 100")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('ayrıca birlikte düzeltildi')")
    row = app.page.locator("#nd-tek-sonuc table.nd-tek-sonra tbody tr", has_text="Brent").first.inner_text()
    assert "Büyüklük" in row and "Büyük hareket olağandan sık" in row
    assert "olay günü ve ertesi gün" in app.page.inner_text("#nd-tek-sonuc")
    app.page.click("#nd-eski-ac")
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-olay-ileri table tbody tr")
    row = app.page.locator("#nd-olay-ileri table tbody tr", has_text="sonraki 1 gün").first.inner_text()
    assert "Brent" in row and "sık büyük hareket eder" in row and "Bekliyor" in row
    assert app.problems == []


def test_series_lists_can_be_searched_by_typing(app):
    """G-473 (Yağız 12.12): uzun seri listelerinde aşağı kaydırmak yerine yazarak aranır; liste daralır ve ilk eşleşen
    seçilir. Liste kutusu yerinde kalır: istenirse yine listeden seçilir."""
    _ready(app)
    search = app.page.locator("#nd-tek-hedef-ara")
    app.page.wait_for_function("() => document.querySelectorAll('#nd-tek-hedef option').length > 4")  # liste yüklendi
    total = app.page.locator("#nd-tek-hedef option").count()
    assert total > 4 and search.get_attribute("placeholder") == "ara…"
    search.fill("ENERJİ")  # büyük-küçük harf ve Türkçe harf farkı gözetilmez
    assert app.page.input_value("#nd-tek-hedef") == ENERJI
    assert app.page.locator("#nd-tek-hedef option:not([hidden])").count() == 1
    assert app.page.locator("#nd-tek-hedef optgroup:not([hidden])").count() == 1  # boş kalan başlıklar da gizlenir
    search.fill("xu100")  # kodla da aranır
    assert app.page.input_value("#nd-tek-hedef") == "close:XU100.IS"
    search.fill("bist ban")  # birden çok kelime: hepsi geçmeli
    assert app.page.input_value("#nd-tek-hedef") == BANKA
    search.fill("zzzz")  # eşleşme yok: seçim değişmez, kutu bunu belli eder
    assert app.page.input_value("#nd-tek-hedef") == BANKA
    assert "bos" in search.get_attribute("class") and app.page.locator("#nd-tek-hedef option:not([hidden])").count() == 0
    search.fill("")
    assert app.page.locator("#nd-tek-hedef option:not([hidden])").count() == total
    assert "bos" not in search.get_attribute("class") and app.page.input_value("#nd-tek-hedef") == BANKA
    search.fill("enerji")  # aramayla seçilen hedef soruda kullanılır
    app.page.fill("#nd-tek-metin", "Petrol düşerse ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    assert "BIST/Enerji" in app.page.inner_text("#nd-tek-sonuc .nd-tek-baslik >> nth=0")
    _open(app)  # Gelişmiş → Zincir: neden, hedef ve adım listelerinde de aynı kutu var
    app.page.fill("#nd-hedef-ara", "banka")
    assert app.page.input_value("#nd-hedef") == BANKA
    app.page.fill("#nd-neden-ara", "enerji")
    assert app.page.input_value("#nd-neden") == ENERJI
    # Seçim başka yerden değişirse (örnek soru, "Zincire aktar") eski arama geçersizdir: listeye gelince temizlenir
    app.page.evaluate("(value) => { document.querySelector('#nd-neden').value = value; }", BANKA)
    app.page.focus("#nd-neden")
    assert app.page.input_value("#nd-neden-ara") == "" and app.page.input_value("#nd-neden") == BANKA
    assert app.page.locator("#nd-neden option[hidden]").count() == 0
    app.page.click("#nd-gelismis > summary")
    step = app.page.locator("#nd-adimlar .nd-adim").nth(0)
    step.locator(".secim-ara").fill("banka")
    assert step.locator("select.nd-sutun").input_value() == BANKA
    for name in ("nd-derin-neden", "nd-ara-neden", "nd-sert-sutun"):
        assert app.page.locator(f"#{name}-ara").count() == 1
    assert app.problems == []


def test_cause_direction_list_follows_the_kind_of_series(app):
    """G-476 (Yağız 12.12): Neden'in yanındaki liste her seride "sert düşüş / sert yükseliş" gösteriyordu. Faizde
    artırım / indirim, takvim olayında tek seçenek olmalı; fiyat serisinde eski iki seçenek kalır."""
    _write_panel(rates=True)
    app.open()
    _open(app)
    app.page.wait_for_function("() => [...document.querySelector('#nd-neden').options].some((o) => o.value === 'faiz:TRY')")
    ways = "(id) => [...document.querySelector(id).options].map((o) => o.textContent)"
    assert app.page.evaluate(ways, "#nd-neden-yon") == ["sert düşüş (en kötü %10)", "sert yükseliş (en iyi %10)", "ikisi de (sert yükseliş + sert düşüş)"]
    app.page.select_option("#nd-neden-yon", "up")
    app.page.fill("#nd-neden-ara", "faiz:TRY")  # arama kutusuyla seçim de listeyi günceller
    assert app.page.input_value("#nd-neden") == "faiz:TRY"
    assert app.page.evaluate(ways, "#nd-neden-yon") == ["indirim", "artırım", "ikisi de (artırım + indirim)"]  # G-741
    assert app.page.input_value("#nd-neden-yon") == "up"  # seçili yön korunur
    app.page.select_option("#nd-neden", "olay:tcmb_faiz")
    assert app.page.evaluate(ways, "#nd-neden-yon") == ["olay günü"]
    assert app.page.input_value("#nd-neden-yon") == "down"  # tek seçenek seçilidir (boş yön gönderilmez)
    app.page.select_option("#nd-neden", ENERJI)
    assert app.page.evaluate(ways, "#nd-neden-yon") == ["sert düşüş (en kötü %10)", "sert yükseliş (en iyi %10)",
                                                        "ikisi de (sert yükseliş + sert düşüş)"]
    for cause, way in (("#nd-ara-neden", "#nd-ara-yon"), ("#nd-derin-neden", "#nd-derin-yon")):  # diğer iki neden listesi
        assert app.page.evaluate(ways, way) == ["sert düşüş", "sert yükseliş", "ikisi de (sert yükseliş + sert düşüş)"]
        app.page.evaluate("(id) => { const s = document.querySelector(id); s.value = 'faiz:TRY'; s.dispatchEvent(new Event('change')); }", cause)
        assert app.page.evaluate(ways, way) == ["indirim", "artırım", "ikisi de (artırım + indirim)"]
    assert app.problems == []


def test_chain_from_a_typed_development_labels_every_step_and_gives_no_chain_probability(app):
    """G-474 (Yağız 12.12): yazılan gelişmeden Gemini zincir kurar; her adım kimin sözü olduğuyla ve varsa ölçümüyle
    etiketlenir. Zincirin bütününe olasılık yazılmaz; tahminin yanında taban oran durur."""
    _ready(app)
    app.page.click("#nedensellik .nd-ornek >> nth=3")  # örnek düğmesi bir gelişme yazar
    assert "OPEC" in app.page.input_value("#nd-tek-metin")
    app.page.fill("#nd-tek-hedef-ara", "enerji")
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-zincir-kart")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "BIST/Enerji" in text and "Haberden zincir" in text and "olasılık hesaplanmaz" in text
    assert "1 zincir biçim denetiminden geçmedi" in text  # süresi geçersiz zincir gösterilmez
    cards = app.page.locator("#nd-tek-sonuc .nd-zincir-kart")
    assert cards.count() == 2
    steps = cards.nth(0).locator(".nd-zincir-adim")
    assert steps.count() == 3
    assert "Öncül (doğrulanmadı)" in steps.nth(0).inner_text() and "OPEC" in steps.nth(0).inner_text()
    measured = steps.nth(1).inner_text()  # petrolün sert düşüşü → enerji: motor ölçtü, oranlar motordan
    assert steps.nth(1).get_attribute("data-olcum") == "destekliyor" and "Ölçüldü: tahmini destekliyor" in measured
    assert "YZ çıkarımı" in measured and "olağan günlerde bu oran" in measured and "Brent" in measured
    assert steps.nth(2).get_attribute("data-olcum") is None and "YZ çıkarımı" in steps.nth(2).inner_text()
    first = cards.nth(0).inner_text()
    assert "Tahmin:" in first and "5 işlem günü sonra bugünkünden düşük olur" in first and "Taban oran" in first
    assert "3 adımın 2 tanesi YZ çıkarımı; 1 adım ölçüldü, 1 tanesi tahmini destekliyor" in first
    second = cards.nth(1)  # karşı senaryo: yatışma türünün bu tabloda geçmişi yok
    assert second.locator(".nd-zincir-adim").nth(1).get_attribute("data-olcum") == "geçmiş yok"
    assert "Ölçülemedi: geçmiş kaydı yok" in second.inner_text() and "20 işlem günü sonra bugünkünden yüksek olur" in second.inner_text()
    frame = app.page.locator("#nd-tek-sonuc .nd-zincir-cerceve")  # G-750: son yılların çerçevesi ve etkenlerin ölçümü
    assert frame.count() == 1 and "Son 6 yılın çerçevesi" in frame.inner_text()
    assert "olay türü yaşandı" in frame.inner_text() and "bütün geçmiş" in frame.inner_text()
    frame.locator("summary", has_text="Bütün etkenler").click()
    rows = frame.locator("details table.nd-zincir-etkenler tbody tr")
    assert rows.count() > 0 and "Brent petrol: sert düşüş" in frame.locator("details table.nd-zincir-etkenler").inner_text()
    frame.locator("summary", has_text="Göstergeler").click()
    assert frame.locator("table.nd-zincir-gostergeler tbody tr").count() > 0
    assert app.page.inner_text("#nd-durum") == "Bitti."
    app.page.select_option("#nd-tek-kaynak", "google")  # G-477: kaynak seçilir; burada Google araması
    app.page.check("#nd-tek-haber")  # haber aramasıyla: bulunan haber zincirin ilk adımı olur, kaynağıyla
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-zincir-adim[data-tur='haber']")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "Kaynak: Sahte Ajans" in text and "Zincire verilen haberler (2)" in text and "Haber araması yapıldı" in text
    assert app.problems == []
    app.page.uncheck("#nd-tek-haber")
    app.page.fill("#nd-tek-metin", "BIST 100")  # gelişme yok: zincir uydurulmaz
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('Öncül yok')")
    app.problems.clear()  # 400 beklenen cevap


def test_chain_predictions_are_logged_and_checked_against_what_happened(app):
    """G-475: zincirin son tahmini kendiliğinden kayda geçer; süresi dolunca gerçekleşenle karşılaştırılır ve ilk
    sıradaki tahminler taban oranla birlikte karneye girer."""
    _write_panel()
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    old = {"premise": "Eski gelişme", "mechanism": "Eski zincir", "series": ENERJI, "label": "BIST/Enerji", "days": 5,
           "base_rate": 0.5, "texts": ["Eski gelişme", "Sonuç"], "counts": {}, "news": False}
    forward.log_predictions(forward.PredictionLog(folder / forward.PREDICTION_FILE), [
        {**old, "direction": "yukari", "rank": 1}, {**old, "direction": "asagi", "rank": 2}], pd.Timestamp("2024-06-03 10:00"))
    app.open()
    _open(app, "kayit")
    app.page.wait_for_selector("#nd-zincir-tahmin table tbody tr >> nth=1")
    rows = app.page.locator("#nd-zincir-tahmin table tbody tr")
    texts = [rows.nth(k).inner_text() for k in range(2)]
    assert sorted("Tuttu" in text for text in texts) == [False, True] and all("Tutmadı" in text or "Tuttu" in text for text in texts)
    assert all("Eski gelişme" in text and "2024-06-04" in text and "2024-06-11" in text for text in texts)
    summary = app.page.inner_text("#nd-zincir-tahmin .nd-zincir-karne")
    assert "Süresi dolan 1 ana tahminin" in summary and "Hüküm için en az 30 ana tahminin süresi dolmalı" in summary
    assert "1 alternatif zincir" in app.page.inner_text("#nd-zincir-tahmin")
    app.page.click("#nedensellik .alt-sekme[data-bolum='soru']")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.fill("#nd-tek-metin", "OPEC petrol üretimini kısıyor")
    app.page.select_option("#nd-tek-hedef", ENERJI)
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-zincir-izleme")
    assert "2 tahmin ileri teste yazıldı (2 yeni)" in app.page.inner_text("#nd-tek-sonuc .nd-zincir-izleme")
    cards = app.page.locator("#nd-tek-sonuc .nd-zincir-kart")
    assert "Ana tahmin" in cards.nth(0).inner_text() and "Alternatif" in cards.nth(1).inner_text()
    app.page.click("#nd-tek-zincir")  # aynı gelişme yeniden sorulur: kayıt şişmez
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('(0 yeni)')")
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-zincir-tahmin table tbody tr >> nth=3")
    assert rows.count() == 4
    newest = rows.nth(0).inner_text() + rows.nth(1).inner_text()  # en yeni üstte
    assert "OPEC" in newest and "Bekliyor" in newest and "5 işlem günü kaldı" in newest and "20 işlem günü kaldı" in newest
    assert "1 ana tahmin süresini bekliyor" in app.page.inner_text("#nd-zincir-tahmin")
    assert app.problems == []


def test_news_come_from_site_headlines_by_default_and_unreadable_sites_are_named(app):
    """G-477 (Yağız 12.12): haber kaynağı varsayılan olarak haber sitelerinin RSS başlıklarıdır. Gemini önemli olanları
    olay türüne çevirir; okunamayan kaynak adıyla yazılır; üç saat içinde yeniden taranmaz, "Yeniden tara" tarar.
    G-478: önemli başlığın sayfası okunur, özet sayfadan kesinleşir; okunamayan sayfada satır "sadece başlık" olur."""
    from sunucu import CAUSAL_SEARCHES, NEWS_FETCHES

    CAUSAL_SEARCHES.clear()
    NEWS_FETCHES.clear()
    _ready(app)
    assert app.page.input_value("#nd-tek-kaynak") == "rss"
    app.page.check("#nd-tek-haber")
    app.page.fill("#nd-tek-metin", "BIST 100 için güncel durum")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber başlıkları tarandı')")
    line = app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")
    assert "3 başlık, 2 tanesi önemli bulundu" in line and "Tarama zamanı:" in line  # aynı başlık kaynaklar arasında bir kez
    assert "Okunamayan kaynaklar: Investing.com Economy, Investing.com Stock Market, Investing.com Commodities, Investing.com Forex." in line
    # G-481: siyasi ve dünya akışları da okunur; sahte akışlar aynı üç başlığı verdiği için hepsi öndeki ekonomi akışından
    assert "Taranan başlıklar: ekonomi 3, siyaset ve dünya 0." in line
    assert "403" in app.page.get_attribute("#nd-tek-sonuc .nd-tek-okunamayan", "title")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "OPEC kararından sonra petrol bir günde sert düştü." in text and "YZ çıkarımı" in text  # özet sayfadan
    assert "Önemli başlıkların sayfası okundu: 2 sayfadan 1 tanesi okunabildi." in line and "metin saklanmaz" in text
    row = app.page.locator("#nd-tek-sonuc table.nd-tek-guncel tbody tr", has_text="OPEC kararından").first
    assert "CNBC Economy" in row.inner_text() and row.locator("a").get_attribute("href") == "https://www.cnbc.com/ornek/0"
    assert row.locator(".nd-tek-dayanak").inner_text() == "sayfa okundu"
    other = app.page.locator("#nd-tek-sonuc .nd-tek-dayanak[data-dayanak='baslik']").first  # 403 veren sayfa
    assert other.inner_text() == "sadece başlık" and "Sayfa okunamadı" in other.get_attribute("title")
    assert "403" in other.get_attribute("data-hata")
    feeds = [url for url in NEWS_FETCHES if "/ornek/" not in url]
    assert CAUSAL_SEARCHES == [] and len(feeds) == len(headlines.FEEDS) == 19 and app.page.locator("#nd-tek-yeniden").count() == 0
    assert sorted(set(NEWS_FETCHES) - set(feeds)) == ["https://www.cnbc.com/ornek/0", "https://www.cnbc.com/ornek/1"]
    app.page.click("#nd-tek-sor")  # aynı soru: üç saat içinde yeniden taranmaz
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('son 3 saat içinde')")
    assert len(NEWS_FETCHES) == len(headlines.FEEDS) + 2  # 19 akış + 2 sayfa (G-780 ek akışları canlı taramada yok)
    app.page.click("#nd-tek-yeniden")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber başlıkları tarandı')")
    assert len(NEWS_FETCHES) == 2 * (len(headlines.FEEDS) + 2)
    app.page.fill("#nd-tek-metin", "OPEC petrol üretimini kısıyor")  # zincir kipi de aynı başlıkları kullanır
    app.page.select_option("#nd-tek-hedef", ENERJI)
    app.page.click("#nd-tek-zincir")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-zincir-adim[data-tur='haber']")
    chain = app.page.inner_text("#nd-tek-sonuc")
    assert "Kaynak: CNBC Economy" in chain and "Zincire verilen haberler (2)" in chain and "son 3 saat içinde" in chain
    _open(app, "kayit")
    app.page.wait_for_selector("#nd-haber-kayit table tbody tr")
    assert "Genel gündem (RSS)" in app.page.inner_text("#nd-haber-kayit")
    app.page.click("#nedensellik .alt-sekme[data-bolum='soru']")
    app.page.select_option("#nd-tek-kaynak", "google")
    app.page.reload()  # seçim saklanır
    app.page.wait_for_function("() => document.querySelector('#nd-tek-kaynak').value === 'google'")
    assert app.problems == []


def test_stock_question_lists_everything_measured_and_offers_chain_search(app):
    _ready(app)
    app.page.fill("#nd-tek-metin", "BIST 100")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('birlikte düzeltildi')")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "Hisse görünümü" in text and "kural tabanlı" in text and "bu hedefte biten zincir yok" in text
    assert app.problems == []


def test_current_situation_question_without_search_says_search_is_off_and_shows_method_check(app):
    _ready(app)
    assert not app.page.is_checked("#nd-tek-haber")  # ücretli arama varsayılan kapalı
    app.page.fill("#nd-tek-metin", "BIST 100 için güncel durum")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber araması kapalı')")
    text = app.page.inner_text("#nd-tek-sonuc")
    assert "Güncel durum" in text and "Bugüne benzeyen geçmiş günler" in text and "Yöntemin geçmiş sınaması" in text
    assert app.problems == []


def test_question_without_a_target_explains_what_to_write(app):
    _ready(app)
    app.page.fill("#nd-tek-metin", "faiz artarsa ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('hedef bulunamadı')")
    app.problems.clear()  # 400 beklenen cevap
    app.page.select_option("#nd-tek-hedef", "close:XU100.IS")  # hedef listeden seçilince aynı soru cevaplanır
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    assert app.problems == []


def test_clear_answer_is_tracked_in_the_forward_test_and_listed_in_records(app):
    """G-425: belirgin çıkan olay cevabı kendiliğinden ileri teste yazılır; Kayıt bölümünde durumu görünür."""
    _write_panel()  # petrol düşünce ertesi gün enerji sektörü düşer: belirgin bir olay etkisi
    app.open()
    _open(app, "kayit")
    app.page.wait_for_function("() => document.querySelector('#nd-olay-ileri').textContent.includes('Henüz olay tahmini yok')")
    app.page.click("#nedensellik .alt-sekme[data-bolum='soru']")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.fill("#nd-tek-metin", "Petrol düşerse ne olur?")
    app.page.select_option("#nd-tek-hedef", ENERJI)
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('ileri testte izleniyor')")
    assert "1 belirgin sonuç ileri testte izleniyor (1 yeni)" in app.page.inner_text("#nd-tek-sonuc")
    app.page.click("#nedensellik .alt-sekme[data-bolum='kayit']")
    app.page.wait_for_selector("#nd-olay-ileri table tbody tr")
    row = app.page.inner_text("#nd-olay-ileri table tbody tr")
    assert "Brent" in row and "seyrek yükselir" in row and "Bekliyor" in row
    app.page.wait_for_function("() => document.querySelector('#nd-karne').textContent.includes('Olay tahminleri: 1 kayıt')")
    assert app.problems == []


def test_news_search_shows_its_time_is_reused_from_the_record_and_can_be_repeated(app):
    """G-470: bulunan haberler kayda geçer; aynı soru yeniden sorulunca arama yapılmaz, "Yeniden ara" yeni arama yapar.
    Her cevapta aramanın zamanı, Kayıt bölümünde bulunan haberler tarihleriyle görünür."""
    from sunucu import CAUSAL_SEARCHES

    CAUSAL_SEARCHES.clear()
    _ready(app)
    app.page.select_option("#nd-tek-kaynak", "google")  # G-477: kaynak seçilir; burada Google araması
    app.page.check("#nd-tek-haber")
    app.page.fill("#nd-tek-metin", "BIST 100 için güncel durum")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber araması yapıldı')")
    line = app.page.inner_text("#nd-tek-sonuc .nd-tek-arama")
    assert "Arama zamanı:" in line and re.search(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}", line)  # yerel saatle
    assert app.page.locator("#nd-tek-yeniden").count() == 0 and len(CAUSAL_SEARCHES) == 1
    app.page.click("#nd-tek-sor")  # aynı soru: kayıttan döner
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Son 24 saatte')")
    assert "Arama zamanı:" in app.page.inner_text("#nd-tek-sonuc .nd-tek-arama") and len(CAUSAL_SEARCHES) == 1
    assert "YZ çıkarımı" in app.page.inner_text("#nd-tek-sonuc")  # kayıttaki haberler yine gösterilir
    app.page.click("#nd-tek-yeniden")
    app.page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber araması yapıldı')")
    assert len(CAUSAL_SEARCHES) == 2 and app.page.inner_text("#nd-durum") == "Bitti."
    _open(app, "kayit")
    app.page.wait_for_selector("#nd-haber-kayit table tbody tr")
    rows = app.page.locator("#nd-haber-kayit table tbody tr")
    assert rows.count() == 2  # iki aramada da aynı iki haber: tekilleştirilir
    first = rows.nth(0).inner_text()
    assert "BIST 100" in first and first.rstrip().endswith("2") and ("Petrol fiyatı" in first or "temettü" in first)
    assert "Toplam 2 arama kayıtlı" in app.page.inner_text("#nd-haber-kayit")
    assert app.problems == []



def test_three_sections_measure_events_against_sectors_and_market_series_and_show_a_stock(app):
    """G-479 (Yağız 12.12): üç hazır bölüm. Sektör: olay türü seçilen piyasanın bütün sektörlerine karşı tek tabloda;
    Makro: piyasa göstergelerine karşı; Hisse: güncel olayların seçilen hissedeki etkisi + onu etkileyen her şey.
    Serbest soru kutusu yerinde kalır."""
    from sunucu import NEWS_FETCHES

    NEWS_FETCHES.clear()
    _ready(app)
    page = app.page
    assert page.locator("#nedensellik .nd-kisim").all_inner_texts() == ["Sektör", "Makro", "Hisse"]
    assert page.is_hidden("#nd-kisim-satir") and page.is_visible("#nd-tek-metin") and page.is_visible("#nd-tek-zincir")
    page.click(".nd-kisim[data-kisim='sektor']")
    assert page.get_attribute(".nd-kisim[data-kisim='sektor']", "aria-pressed") == "true"
    colors = page.evaluate("() => { const s = getComputedStyle(document.querySelector(\".nd-kisim[data-kisim='sektor']\")); return [s.color, s.backgroundColor]; }")
    assert colors[0] != colors[1]  # seçili düğmenin yazısı zeminle aynı renkte olamaz (okunmuyordu)
    assert page.is_visible("#nd-kisim-piyasa") and page.is_visible("#nd-kisim-olay") and page.is_hidden("#nd-kisim-hisse")
    page.wait_for_function("() => document.querySelectorAll('#nd-kisim-piyasa option').length > 0")
    assert page.locator("#nd-kisim-piyasa option").all_inner_texts() == ["BIST"]
    assert page.locator("#nd-kisim-olay option").first.inner_text() == "Güncel olaylar (son iki hafta ve haberler)"
    page.select_option("#nd-kisim-olay", "sert_dusus:BZ=F")
    page.click("#nd-kisim-goster")
    page.wait_for_selector("#nd-tek-sonuc .nd-kisim-ozet")
    text = page.inner_text("#nd-tek-sonuc")
    assert "1 olay türü 2 seriye karşı ölçüldü: 12 ölçüm birlikte düzeltildi" in text
    assert page.locator("#nd-tek-sonuc .kucuk-baslik").all_text_contents() == ["Belirgin bulunanlar"]
    found = page.locator("#nd-tek-sonuc table.nd-kisim-tablo").first.locator("tbody tr")
    assert found.count() >= 1 and "BIST/Enerji" in found.first.inner_text() and "Brent petrol: sert düşüş" in found.first.inner_text()
    assert "Yükselme sıklığı azalıyor" in found.first.inner_text()  # petrol sert düşünce enerji sektörü de düşer
    assert page.locator("#nd-tek-sonuc details.nd-kisim-olay").count() == 1
    assert page.locator("#nd-tek-sonuc details.nd-kisim-olay[open] tbody tr").count() == 2  # tek olay: tablo açık, iki sektör
    assert "bağımsız kanıt değildir" in text
    page.click(".nd-kisim[data-kisim='makro']")  # Makro: piyasa göstergeleri; güncel olaylar + taranan haberler
    assert page.is_hidden("#nd-kisim-piyasa") and page.is_visible("#nd-kisim-olay")
    page.select_option("#nd-kisim-olay", "")
    page.check("#nd-tek-haber")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Piyasa göstergeleri')")
    text = page.inner_text("#nd-tek-sonuc")
    assert "Haber başlıkları tarandı" in text and "seriye karşı ölçüldü" in text
    assert "Taranan haberler" in page.locator("#nd-tek-sonuc .kucuk-baslik").all_text_contents()
    news = page.locator("#nd-tek-sonuc table.nd-kisim-haber tbody tr")
    assert news.count() == 2 and "OPEC kararından sonra petrol" in news.nth(0).inner_text() and "sayfa okundu" in news.nth(0).inner_text()
    assert "Listede karşılığı yok" in news.nth(1).inner_text()
    oil = page.locator("#nd-tek-sonuc details.nd-kisim-olay", has_text="Brent petrol: sert düşüş")
    assert oil.count() == 1  # haberden çıkan tür tabloya girdi
    oil.locator("summary").click()
    assert "Brent petrol" not in oil.locator("tbody").inner_text() and "BIST 100" in oil.locator("tbody").inner_text()  # kendi hareketi ölçülmez
    fetched = len(NEWS_FETCHES)
    page.click("#nd-kisim-goster")  # üç saat içinde yeniden taranmaz; "Yeniden tara" bölümü yeniden gönderir
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('son 3 saat içinde')")
    assert len(NEWS_FETCHES) == fetched
    page.click("#nd-tek-yeniden")
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Haber başlıkları tarandı')")
    assert len(NEWS_FETCHES) > fetched and "Piyasa göstergeleri" in page.inner_text("#nd-tek-sonuc")
    page.click(".nd-kisim[data-kisim='hisse']")  # Hisse: hedef listeden seçilir, soru yazılmaz
    assert page.is_visible("#nd-kisim-hisse") and page.is_hidden("#nd-kisim-olay")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('Bir hisse seç')")
    page.select_option("#nd-kisim-hisse", "close:XU100.IS")
    page.click("#nd-kisim-goster")
    page.wait_for_function("() => document.querySelector('#nd-tek-sonuc').textContent.includes('Hisse bölümünden seçildi')")
    text = page.inner_text("#nd-tek-sonuc")
    assert "Güncel durum" in text
    assert "Güncel olaylar ve hedefteki geçmiş etkileri" in page.locator("#nd-tek-sonuc .kucuk-baslik").all_text_contents()
    assert page.locator("#nd-tek-sonuc details", has_text="Bu hisseyi etkileyen bütün olay türleri").count() == 1
    page.click(".nd-kisim[data-kisim='hisse']")  # ikinci basış bölümü kapatır
    assert page.is_hidden("#nd-kisim-satir") and page.get_attribute(".nd-kisim[data-kisim='hisse']", "aria-pressed") == "false"
    assert app.problems == []


def test_cause_lists_show_readable_names_and_offer_the_geopolitical_index(app):
    """G-480 (denetim 12.12): neden listelerinde ham kod yok (faiz:TRY, tcmb_faiz); jeopolitik risk endeksi neden
    olarak seçilebilir ve yön listesi motorun ölçtüğünü söyler (en sert %10 gün); eski bölümlerin düğmesi Zincir
    içindeki "Gelişmiş" ile karışmaz."""
    _write_panel(geopolitics=True, rates=True)
    app.open()
    app.open_workshop("nedensellik")
    page = app.page
    assert page.inner_text("#nd-eski-ac") == "Diğer bölümler ▾"
    _open(app)
    assert page.inner_text("#nd-eski-ac") == "Diğer bölümler ▴"
    page.wait_for_function("() => document.querySelectorAll('#nd-neden option').length > 5")
    names = dict(page.evaluate("() => [...document.querySelectorAll('#nd-neden option')].map((o) => [o.value, o.textContent])"))
    assert names["faiz:TRY"] == "Politika faizi – Türkiye"
    assert names["olay:tcmb_faiz"] == "TCMB faiz kararı (PPK)"
    assert names["jeopolitik:gpr_eylem"] == "Jeopolitik risk – eylemler (GPR)"
    for select in ("#nd-ara-neden", "#nd-derin-neden"):  # Arama ve Derin arama da aynı listeden
        assert page.locator(f"{select} option[value='jeopolitik:gpr_eylem']").count() == 1
    assert page.locator("#nd-hedef option[value='jeopolitik:gpr_eylem']").count() == 0  # sadece neden olabilir
    page.select_option("#nd-neden", "jeopolitik:gpr_eylem")
    assert page.locator("#nd-neden-yon option").all_inner_texts() == ["yatışma (en sert %10 düşüş)", "sıçrama (en sert %10 yükseliş)",
                                                                   "ikisi de (sıçrama + yatışma)"]
    assert app.problems == []


def test_split_date_is_a_setting_and_results_name_their_own_periods(app):
    """G-740 (Yağız 13.12): bulma/doğrulama ayrımı sayfadan ayarlanır, saklanır; sonuç kartı dönemleri kendi tarihleriyle
    yazar; doğrulama kısaysa ayarın altında sarı uyarı, olay 30'dan azsa kartta uyarı; kayıt her denemenin ayrımını gösterir."""
    _write_panel()  # 2001'den ~2025 başına
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-tarihi').value === '2018-01-01'")  # testlerde
    assert "Bulma dönemi 2000–2017; doğrulama 2018–" in app.page.inner_text("#nd-ayrim-not")
    assert app.page.is_hidden("#nd-ayrim-uyari") and app.page.is_disabled("#nd-ayrim-varsayilan")

    app.page.fill("#nd-ayrim-tarihi", "2015-06-01")
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-not').textContent.includes('01.06.2015')")
    saved = json.loads((Path(os.environ["VELA_NEDENSELLIK_DIR"]) / "ayarlar.json").read_text(encoding="utf-8"))
    assert saved == {"ayrim": "2015-06-01"}
    app.page.wait_for_function("() => document.querySelector('#nd-neden').value === 'close:BZ=F'")
    app.page.click("#nd-gelismis > summary")
    steps = app.page.locator("#nd-adimlar .nd-adim")
    steps.nth(0).locator(".nd-sutun").select_option(ENERJI)
    steps.nth(0).locator(".nd-yon").select_option("down")
    steps.nth(1).locator(".nd-sutun").select_option(BANKA)
    app.page.click("#nd-test")
    app.page.wait_for_selector("#nd-sonuc .nd-kart")
    card = app.page.inner_text("#nd-sonuc .nd-kart")
    assert "2000–31.05.2015 (bulma)" in card and "01.06.2015– (doğrulama)" in card and "30'dan az" not in card

    app.page.fill("#nd-ayrim-tarihi", "2024-11-29")  # sahte veri 2025 başında biter: doğrulamada olay az
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_selector("#nd-ayrim-uyari", state="visible")
    app.page.click("#nd-test")
    app.page.wait_for_function("() => document.querySelector('#nd-sonuc .nd-kart').textContent.includes('29.11.2024–')")
    assert "30'dan az" in app.page.inner_text("#nd-sonuc .nd-kart")

    _open(app, "kayit")
    app.page.wait_for_selector("#nd-denemeler table")
    records = app.page.inner_text("#nd-denemeler")
    assert "Ayrım" in records and "29.11.2024" in records and "01.06.2015" in records
    assert app.problems == []
    app.page.fill("#nd-ayrim-tarihi", "2004-06-01")  # sınır dışı: reddedilir, kutu kullanılan ayrıma döner
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-not').textContent.includes('arasında olmalı')")
    assert app.page.input_value("#nd-ayrim-tarihi") == "2024-11-29"
    app.page.click("#nd-ayrim-varsayilan")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-tarihi').value === '2018-01-01'")
    assert all("400" in problem for problem in app.problems), app.problems  # sadece reddedilen tarih


def test_both_directions_search_shows_rate_hikes_and_cuts_separately(app):
    """G-741 (Yağız 13.12): "ikisi de" artırımı ve indirimi tek seferde arar; sonuç yön yön başlıkla gelir. Elle zincir
    kurucuda iki yön olmaz: test tuşu açıkça tek yön ister."""
    _write_panel(rates=True)
    app.open()
    _open(app, "arama")
    app.page.wait_for_function("() => [...document.querySelector('#nd-ara-neden').options].some((o) => o.value === 'faiz:TRY')")
    app.page.evaluate("() => { const s = document.querySelector('#nd-ara-neden'); s.value = 'faiz:TRY'; s.dispatchEvent(new Event('change')); }")
    app.page.select_option("#nd-ara-yon", "both")
    app.page.click("#nd-ara")
    app.page.wait_for_selector("#nd-ara-sonuc h4 >> nth=1", timeout=60_000)  # iki yönün gerçek hesabı; yüklü makinede > 10 sn
    headings = app.page.eval_on_selector_all("#nd-ara-sonuc h4", "(nodes) => nodes.map((n) => n.textContent)")
    assert headings == ["artırım", "indirim"]
    assert app.page.locator("#nd-ara-sonuc table").count() == 2

    _open(app, "zincir")
    app.page.click("#nd-gelismis > summary")
    app.page.select_option("#nd-neden-yon", "both")
    app.page.click("#nd-test")
    app.page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('tek yönünü seç')")
    assert app.problems == []


def test_split_date_is_a_setting_and_results_name_their_own_periods(app):
    """G-740 (Yağız 13.12): bulma/doğrulama ayrımı sayfadan ayarlanır, saklanır; sonuç kartı dönemleri kendi tarihleriyle
    yazar; doğrulama kısaysa ayarın altında sarı uyarı, olay 30'dan azsa kartta uyarı; kayıt her denemenin ayrımını gösterir."""
    _write_panel()  # 2001'den ~2025 başına
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-tarihi').value === '2018-01-01'")  # testlerde
    assert "Bulma dönemi 2000–2017; doğrulama 2018–" in app.page.inner_text("#nd-ayrim-not")
    assert app.page.is_hidden("#nd-ayrim-uyari") and app.page.is_disabled("#nd-ayrim-varsayilan")

    app.page.fill("#nd-ayrim-tarihi", "2015-06-01")
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-not').textContent.includes('01.06.2015')")
    saved = json.loads((Path(os.environ["VELA_NEDENSELLIK_DIR"]) / "ayarlar.json").read_text(encoding="utf-8"))
    assert saved == {"ayrim": "2015-06-01"}
    app.page.wait_for_function("() => document.querySelector('#nd-neden').value === 'close:BZ=F'")
    app.page.click("#nd-gelismis > summary")
    steps = app.page.locator("#nd-adimlar .nd-adim")
    steps.nth(0).locator(".nd-sutun").select_option(ENERJI)
    steps.nth(0).locator(".nd-yon").select_option("down")
    steps.nth(1).locator(".nd-sutun").select_option(BANKA)
    app.page.click("#nd-test")
    app.page.wait_for_selector("#nd-sonuc .nd-kart")
    card = app.page.inner_text("#nd-sonuc .nd-kart")
    assert "2000–31.05.2015 (bulma)" in card and "01.06.2015– (doğrulama)" in card and "30'dan az" not in card

    app.page.fill("#nd-ayrim-tarihi", "2024-11-29")  # sahte veri 2025 başında biter: doğrulamada olay az
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_selector("#nd-ayrim-uyari", state="visible")
    app.page.click("#nd-test")
    app.page.wait_for_function("() => document.querySelector('#nd-sonuc .nd-kart').textContent.includes('29.11.2024–')")
    assert "30'dan az" in app.page.inner_text("#nd-sonuc .nd-kart")

    _open(app, "kayit")
    app.page.wait_for_selector("#nd-denemeler table")
    records = app.page.inner_text("#nd-denemeler")
    assert "Ayrım" in records and "29.11.2024" in records and "01.06.2015" in records
    assert app.problems == []
    app.page.fill("#nd-ayrim-tarihi", "2004-06-01")  # sınır dışı: reddedilir, kutu kullanılan ayrıma döner
    app.page.dispatch_event("#nd-ayrim-tarihi", "change")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-not').textContent.includes('arasında olmalı')")
    assert app.page.input_value("#nd-ayrim-tarihi") == "2024-11-29"
    app.page.click("#nd-ayrim-varsayilan")
    app.page.wait_for_function("() => document.querySelector('#nd-ayrim-tarihi').value === '2018-01-01'")
    assert all("400" in problem for problem in app.problems), app.problems  # sadece reddedilen tarih


def test_target_only_search_lists_what_affects_the_target(app):
    """G-742 (Yağız 13.12): Sektör araması ve Derin aramada "Hedeften geri": sadece hedef seçilir, yön kutusu gizlenir;
    sonuç hedefi etkileyen nedenleri hükümleriyle listeler."""
    _write_panel(second_link=True)
    app.open()
    _open(app, "arama")
    app.page.wait_for_function("() => document.querySelector('#nd-ara-neden').options.length > 3")
    assert app.page.inner_text("#nd-ara-etiket") == "Neden" and app.page.is_visible("#nd-ara-yon")
    app.page.select_option("#nd-ara-kip", "hedef")
    assert app.page.inner_text("#nd-ara-etiket") == "Hedef"
    assert app.page.is_hidden("#nd-ara-yon") and app.page.is_hidden("#nd-ara-derinlik")
    values = "() => [...document.querySelector('#nd-ara-neden').options].map((o) => o.value)"
    listed = app.page.evaluate(values)  # hedef olamayanlar (takvim olayı, jeopolitik) listede yok
    assert BANKA in listed and not any(v.startswith(("olay:", "jeopolitik:")) for v in listed)
    app.page.select_option("#nd-ara-kip", "neden")
    assert any(v.startswith("olay:") for v in app.page.evaluate(values))
    app.page.select_option("#nd-ara-kip", "hedef")
    app.page.evaluate("(v) => { const s = document.querySelector('#nd-ara-neden'); s.value = v; s.dispatchEvent(new Event('change')); }", BANKA)
    app.page.click("#nd-ara")
    app.page.wait_for_selector("#nd-ara-sonuc table")
    text = app.page.inner_text("#nd-ara-sonuc")
    assert "aday tarandı" in text and "Destekleniyor" in text and "BIST/Enerji" in text  # enerji → banka bağı
    assert "p (tek başına)" in text and "bulma döneminde şans düzeltmesinden geçti" in text  # G-744
    assert "\"Derin arama\" sekmesinde \"Hedeften geri\" ile aynı hedefi çalıştır" in text  # G-746: savaş tablosu nerede

    _open(app, "derin")
    app.page.select_option("#nd-derin-kip", "hedef")
    assert app.page.is_hidden("#nd-derin-yon")
    app.page.evaluate("(v) => { const s = document.querySelector('#nd-derin-neden'); s.value = v; s.dispatchEvent(new Event('change')); }", ENERJI)
    app.page.click("#nd-derin")
    app.page.wait_for_selector("#nd-derin-sonuc table", timeout=30000)
    deep = app.page.inner_text("#nd-derin-sonuc")
    assert "Destekleniyor" in deep and "petrol" in deep.lower() and "(bulma)" in deep
    app.page.select_option("#nd-derin-kip", "neden")
    assert app.page.is_visible("#nd-derin-yon") and app.page.inner_text("#nd-derin-etiket") == "Neden"
    assert app.problems == []


def test_target_only_search_says_plainly_when_nothing_passes(app):
    """G-744 (Yağız 13.12: "tam doğru bir tablo değil"): bulmada geçen aday yoksa açık bir sonuç cümlesi yazılır, boş
    doğrulama sütunları gösterilmez; her satırda tek başına p ve grup özeti (hangi grup tarandı) vardır."""
    _write_panel()
    app.open()
    _open(app, "arama")
    app.page.wait_for_function("() => document.querySelector('#nd-ara-neden').options.length > 3")
    app.page.select_option("#nd-ara-kip", "hedef")
    app.page.evaluate("(v) => { const s = document.querySelector('#nd-ara-neden'); s.value = v; s.dispatchEvent(new Event('change')); }", "close:XU100.IS")
    app.page.click("#nd-ara")
    app.page.wait_for_selector("#nd-ara-sonuc table")
    text = app.page.inner_text("#nd-ara-sonuc")
    assert "hiçbiri bulma döneminde şans düzeltmesinden geçemedi" in text and "kanıt değildir" in text
    assert "0 tanesi bulma döneminde şans düzeltmesinden geçti" in text
    headers = app.page.locator("#nd-ara-sonuc table").first.locator("th").all_inner_texts()
    assert "p (tek başına)" in headers and "Düzeltilmiş p" in headers
    assert not any("Doğrulama" in h for h in headers)
    cells = app.page.locator("#nd-ara-sonuc table").first.locator("tbody tr").first.locator("td").count()
    assert cells == len(headers)
    groups = app.page.locator("#nd-ara-sonuc table").nth(1).inner_text()
    assert "Sektörler" in groups and "Taranan seri" in groups
    assert app.problems == []


def test_deep_target_search_shows_what_the_target_did_on_war_news_days(app):
    """G-745 (Yağız 13.12: "petrolde savaş haberlerinin etkisini göremiyorum"): derin hedef taramasının altında haberin
    sıçradığı günün tablosu vardır; birlikte hareket olduğu, öngörü olmadığı yazılır."""
    _write_panel(geopolitics=True)
    app.open()
    _open(app, "derin")
    app.page.wait_for_function("() => document.querySelector('#nd-derin-neden').options.length > 3")
    app.page.select_option("#nd-derin-kip", "hedef")
    app.page.evaluate("(v) => { const s = document.querySelector('#nd-derin-neden'); s.value = v; s.dispatchEvent(new Event('change')); }", "close:BZ=F")
    app.page.click("#nd-derin")
    app.page.wait_for_selector("#nd-derin-sonuc h4", timeout=30000)
    text = app.page.inner_text("#nd-derin-sonuc")
    titles = app.page.locator("#nd-derin-sonuc h4").all_text_contents()  # başlık büyük harfle çizilir: metni okunur
    assert any("Olay günü birlikte hareket" in title for title in titles) and "öngörüyü değil" in text
    assert "Aynı gün: oran / normal" in text and "Ertesi gün: oran / normal" in text
    assert "büyük hareket (yön fark etmez)" in text and "sıçrama (en uç %10)" in text
    assert "Tablonda GDELT olay serileri yok" in text and "Veriyi güncelle" in text  # test tablosunda yalnız GPR var
    assert app.problems == []


def test_deep_target_search_says_why_the_war_news_table_is_missing(app):
    """G-746 (Yağız 13.12: "derin analizde savaş durumları gözükmüyor, veri eksikliği mi"): tabloda savaş ve siyaset
    haber serisi yoksa sayfa bunu ve ne yapılacağını yazar (eskiden hiçbir şey göstermiyordu)."""
    _write_panel()
    app.open()
    _open(app, "derin")
    app.page.wait_for_function("() => document.querySelector('#nd-derin-neden').options.length > 3")
    app.page.select_option("#nd-derin-kip", "hedef")
    app.page.evaluate("(v) => { const s = document.querySelector('#nd-derin-neden'); s.value = v; s.dispatchEvent(new Event('change')); }", "close:BZ=F")
    app.page.click("#nd-derin")
    app.page.wait_for_selector("#nd-derin-sonuc .nd-olay-gunu-yok", timeout=30000)
    text = app.page.inner_text("#nd-derin-sonuc .nd-olay-gunu-yok")
    assert "savaş ve siyaset haber serisi yok" in text and "Veriyi güncelle" in text
    assert app.problems == []



def test_table_built_by_an_older_version_is_rebuilt_by_the_page_once(app):
    """G-746 (Yağız 13.12: "veri tablosuna GDELT'i ekle"): eski sürümle kurulmuş tabloda sonradan eklenen seriler yoktur;
    sayfa bunu yazar ve tabloyu bir kez kendisi yeniden kurar."""
    _write_panel(schema=None)
    builds = []

    def build(route):
        builds.append(1)
        _write_panel()  # sunucu tabloyu güncel sürümle yeniden kurdu
        route.fulfill(json={"started": True})

    app.page.route("**/api/causal/build", build)
    app.open()
    _open(app)
    app.page.wait_for_function("() => document.querySelector('#nd-durum').textContent.includes('eski bir sürümüyle kurulmuş')")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.wait_for_timeout(500)
    assert builds == [1]  # bir kez; güncel tabloda yeniden başlamaz
    assert app.problems == []


def test_event_crowded_into_rising_years_warns_that_the_period_may_explain_the_difference(app):
    """G-883: olay günleri BIST 100'ün her gün yükseldiği yıllarda yoğun; kart aynı yılların tabanını ve uyarıyı gösterir."""
    _write_panel(era=True)
    app.open()
    _open(app, "soru")
    app.page.wait_for_function("() => !document.querySelector('#nd-tek-sor').disabled")
    app.page.fill("#nd-tek-metin", "Petrol düşerse BIST 100 ne olur?")
    app.page.click("#nd-tek-sor")
    app.page.wait_for_selector("#nd-tek-sonuc .nd-kart")
    card = app.page.locator("#nd-tek-sonuc .nd-kart").nth(0).inner_text()
    assert "Olay günleri belli yıllarda yoğun" in card and "dönemden olabilir" in card
    assert app.problems == []
