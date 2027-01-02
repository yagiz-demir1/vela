"""11.12: Haberler → Başlıklar sayfası ve grafikte şirket bildirimi işaretleri (varsayılan kapalı)."""

import os
from pathlib import Path

from vela.data import news

ROWS = [
    {"id": "1", "source": "kap", "title": "THYAO Özel Durum Açıklaması: Yeni uçak siparişi",
     "url": "https://www.kap.org.tr/tr/Bildirim/1", "published_utc": "2026-11-20T07:15:00Z",
     "first_seen_utc": "2026-11-20T07:30:00Z"},
    {"id": "6", "source": "kap", "title": "THYAO Pay Alım Satım Bildirimi",
     "url": "https://www.kap.org.tr/tr/Bildirim/6", "published_utc": "2026-11-20T15:00:00Z",
     "first_seen_utc": "2026-11-20T15:05:00Z"},
    {"id": "2", "source": "kap", "title": "ASELS Yeni İş İlişkisi", "url": "https://www.kap.org.tr/tr/Bildirim/2",
     "published_utc": "2026-11-21T09:00:00Z", "first_seen_utc": "2026-11-21T09:10:00Z"},
    {"id": "3", "source": "fed", "title": "Federal Reserve issues FOMC statement",
     "url": "https://www.federalreserve.gov/a.htm", "published_utc": "2026-11-19T19:00:00Z",
     "first_seen_utc": "2026-11-19T20:00:00Z"},
]


def write_archive():
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    news.save(ROWS, folder / "haberler.csv")


def test_headlines_page_lists_filters_and_refreshes(app):
    write_archive()
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    rows = app.page.locator("#basliklar-tablosu tbody tr")
    app.page.wait_for_function("() => document.querySelectorAll('#basliklar-tablosu tbody tr[data-kaynak]').length === 4")
    assert "ASELS" in rows.nth(1).inner_text()  # en yeni üstte
    assert not app.page.is_visible("#grafik")  # sayfa grafiğin yerine açılır
    days = app.page.locator("#basliklar-tablosu tr[data-gun]")  # G-1991: güne göre bölümlü, yanında o günün sayısı
    assert days.locator("small").all_inner_texts() == ["1", "2", "1"]
    assert rows.nth(1).locator("td.kod").inner_text() == "ASELS"
    link = app.page.locator("#basliklar-tablosu a", has_text="FOMC")
    assert link.get_attribute("href") == "https://www.federalreserve.gov/a.htm"
    assert link.get_attribute("target") == "_blank"

    total = lambda count: app.page.wait_for_function(  # noqa: E731
        "(n) => document.getElementById('basliklar-tablosu').dataset.toplam === n", arg=str(count))
    assert "THYAO.IS" in app.page.inner_text("#basliklar-sembol")
    app.page.click("#basliklar-sembol")
    total(2)
    app.page.click("#basliklar-sembol")
    total(4)
    app.page.click('#basliklar-tur [data-kod="resmi"]')
    total(1)
    assert app.page.inner_text('#basliklar-tur [data-kod="sirket"] small') == "3"  # sayılar kendi seçiminden etkilenmez
    app.page.click('#basliklar-tur [data-kod=""]')
    app.page.click("#basliklar-kaynak")
    app.page.click('#basliklar-panel [data-kod="fed"]')
    total(1)
    app.page.click("#basliklar-temizle")
    total(4)
    app.page.fill("#basliklar-ara", "uçak")
    total(1)

    app.page.click("#basliklar-guncelle")
    app.page.wait_for_function("() => document.getElementById('basliklar-durum').innerText.includes('yeni başlık')")
    assert app.problems == []


def test_company_filing_markers_are_gone_from_chart(app):
    """19.12 (Yağız, G-852): grafikteki şirket bildirimi (H) işaretleri ve düğmesi kalktı; arşiv varken de grafikte
    H işareti çıkmaz ve sayfa başlıkları istemez. Başlıklar sayfası duruyor."""
    write_archive()
    asked = []
    app.page.on("request", lambda r: asked.append(r.url) if "/api/news?" in r.url else None)
    app.page.add_init_script("try { localStorage.setItem('vela.haberler.isaretler', '1'); } catch (e) {}")  # eski açık seçim
    app.open("#THYAO.IS")
    assert app.page.query_selector("#haber-isaretleri") is None
    app.page.wait_for_function("() => document.getElementById('olay-katmani') !== null")
    assert app.page.locator(".olay-isareti.haber").count() == 0
    assert app.page.get_attribute("#olay-katmani", "data-haber-sayisi") is None
    assert asked == []
    assert app.problems == []
def wait_for_total(app, count):
    app.page.wait_for_function("(text) => document.getElementById('haber-arsivi-sayilar').textContent === text", arg=f"{count} başlık")


def open_news_archive(app, *, everything=True):
    """Haber arşivi "Önemli" başlıklarla açılır (G-1901); `everything` "Hepsi"ye geçer."""
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-haber-arsivi")
    if everything:
        app.page.click("[data-onem='']")


def pick_type(app, code):
    """Olay türü satırını açar ve türü seçer (seçiliyse kaldırır)."""
    app.page.click("#haber-arsivi-tur")
    app.page.click(f'#haber-arsivi-panel [data-kod="{code}"]')


def test_news_archive_page_lists_newest_first_without_detail(app):
    """G-784 (Yağız 18.12): Haberler → Haber arşivi. En yeni üstte; aynı olayın başlıkları ayrı satır, satırın içi
    açılmaz (tıklanınca ayrıntı yok, sadece kaynak bağlantısı); süzgeçler satır sayısını değiştirir."""
    import pandas as pd

    from vela.causal import headline_archive, headline_log
    from vela.data import pack_sync

    def row(seen, kind, region, title, important="1", event=""):
        item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
        item.update(seen_utc=seen, published_utc=seen, date=seen[:10], source="Reuters", region=region, type=kind,
                    summary="özet metni", title=title, url="https://example.com/" + title[:5], event=event,
                    important=important)
        return item

    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([
        row("2026-12-15T08:00:00Z", "siyaset:secim", "avrupa", "Election held in Germany"),
        row("2026-12-16T09:00:00Z", "jeopolitik:catisma", "ortadogu", "Strikes reported near Gaza", event="gazze"),
        row("2026-12-16T10:00:00Z", "jeopolitik:catisma", "ortadogu", "Second report of Gaza strikes", event="gazze"),
        row("2026-12-17T11:00:00Z", "diger", "tr", "Asgari ücret görüşmesi başladı", important="0"),
    ]))
    app.open("#THYAO.IS")
    open_news_archive(app)
    rows = app.page.locator("#haber-arsivi-tablosu tbody tr[data-tur]")
    app.page.wait_for_function(
        "() => document.querySelectorAll('#haber-arsivi-tablosu tbody tr[data-tur]').length === 4")
    assert not app.page.is_visible("#grafik")
    assert "Asgari ücret" in rows.nth(0).inner_text()  # en yeni üstte
    assert "Election" in rows.nth(3).inner_text()
    assert "Savaş ya da silahlı çatışma" in rows.nth(1).inner_text() and "Orta Doğu" in rows.nth(1).inner_text()
    wait_for_total(app, 4)
    assert not app.page.is_visible("#haber-arsivi-sorun")  # G-803: sorun yokken tarama uyarısı görünmez

    # satırın içi açılmaz: ayrıntı / özet yok, satırın her yeri kaynağın bağlantısıdır
    assert rows.nth(1).locator("td").first.evaluate(
        "td => { const r = td.getBoundingClientRect(); return document.elementFromPoint(r.x + 5, r.y + 5).tagName }") == "A"
    assert rows.count() == 4
    days = app.page.locator("#haber-arsivi-tablosu tr[data-gun]")
    assert days.evaluate_all("rows => rows.map(r => r.dataset.gun)") == ["2026-12-17", "2026-12-16", "2026-12-15"]
    assert days.nth(1).locator("small").inner_text() == "2"  # günün başlık sayısı
    assert "özet metni" not in app.page.inner_text("#haber-arsivi")
    link = rows.nth(1).locator("a")
    assert link.get_attribute("target") == "_blank" and link.get_attribute("href").startswith("https://")

    pick_type(app, "jeopolitik:catisma")
    wait_for_total(app, 2)
    pick_type(app, "jeopolitik:catisma")
    app.page.click("[data-onem='1']")
    wait_for_total(app, 3)
    app.page.click("[data-onem='']")
    app.page.fill("#haber-arsivi-ara", "ucret")
    wait_for_total(app, 1)
    app.page.fill("#haber-arsivi-ara", "")
    app.page.click("#haber-arsivi-tarih")
    app.page.fill("#haber-arsivi-baslangic", "2026-12-16")
    wait_for_total(app, 3)
    assert app.problems == []


def test_news_archive_page_shows_scan_problems_and_gaps(app):
    """G-803: içerik listesindeki tarama durumu (G-802) sekmede uyarı satırı olur: sorunlu kaynak (ne zamandan beri)
    ve kaydın eksik olduğu dönem."""
    import pandas as pd

    from vela.causal import headline_archive, headline_log
    from vela.data import pack_sync

    item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
    item.update(seen_utc="2026-12-18T08:00:00Z", published_utc="2026-12-18T08:00:00Z", date="2026-12-18",
                source="Reuters", region="avrupa", type="siyaset:secim", title="Election held", important="1",
                url="https://example.com/a")
    status = {"feeds": [{"code": "mee", "title": "Middle East Eye", "status": "aksak", "since": "", "days": 0,
                         "error": "XML bozuk", "detail": "4/12"},
                        {"code": "abc", "title": "ABC Haber", "status": "hata", "since": "2026-12-17T08:00:00Z",
                         "days": 2, "error": "HTTP 404", "detail": ""}],
              "gaps": [{"start_utc": "2026-12-15T23:01:32Z", "end_utc": "2026-12-18T12:23:51Z", "kind": "eksik",
                        "note": "Harcama sınırı kesintisi"}]}
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([item]), status=status)
    app.open("#THYAO.IS")
    open_news_archive(app)
    app.page.wait_for_selector("#haber-arsivi-sorun", state="visible")
    assert app.page.inner_text("#haber-arsivi-sorun") == "3 sorun"
    app.page.click("#haber-arsivi-sorun")
    feeds = gaps = app.page.inner_text("#haber-arsivi-panel")
    assert "Middle East Eye" in feeds and "aksıyor" in feeds and "4/12 okuma hatalı" in feeds
    assert "ABC Haber" in feeds and "okunamıyor" in feeds and "tarihinden beri" in feeds
    assert "Harcama sınırı kesintisi" in gaps and "2026" in gaps
    assert app.page.locator("#haber-arsivi-panel [data-durum]").count() == 2
    assert app.problems == []


def test_news_archive_organisation_filter_is_off_by_default_and_remembered(app):
    """G-826: başlığın olayını kaç kuruluşun yazdığı sütunda görünür; "en az 3 kuruluş" süzgeci varsayılan kapalı,
    seçim saklanır."""
    import pandas as pd

    from vela.causal import headline_archive, headline_log
    from vela.data import pack_sync

    def row(seen, source, title, event):
        item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
        item.update(seen_utc=seen, published_utc=seen, date=seen[:10], source=source, region="ortadogu",
                    type="jeopolitik:catisma", title=title, url="https://example.com/" + title[:4], event=event,
                    important="1")
        return item

    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([
        row("2026-12-16T09:00:00Z", "Reuters", "Gaza one", "gazze"), row("2026-12-16T10:00:00Z", "BBC News", "Gaza two", "gazze"),
        row("2026-12-16T11:00:00Z", "Al Jazeera", "Gaza three", "gazze"),
        row("2026-12-17T08:00:00Z", "Reuters", "Lone report", "tek")]))
    app.open("#THYAO.IS")
    open_news_archive(app)
    wait_for_total(app, 4)
    assert app.page.get_attribute("#haber-arsivi-genis", "aria-pressed") == "false"
    assert "3" in app.page.inner_text("#haber-arsivi-genis")
    gaza = app.page.locator("#haber-arsivi-tablosu tr[data-tur]", has_text="Gaza one")
    assert gaza.locator("td.kurulus").inner_text().strip() == "3"
    app.page.click("#haber-arsivi-genis")
    wait_for_total(app, 3)
    app.page.reload()  # seçim saklanır
    app.wait_until_ready()
    open_news_archive(app)
    wait_for_total(app, 3)
    assert app.page.get_attribute("#haber-arsivi-genis", "aria-pressed") == "true"
    assert app.problems == []


def test_news_archive_page_says_why_when_missing(app):
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    app.page.wait_for_function(
        "() => document.getElementById('haber-arsivi-tablosu').innerText.includes('giriş yap')")
    assert not app.page.is_visible("#haber-arsivi-sorun")
    assert app.problems == []


def write_news_archive(rows):
    import pandas as pd

    from vela.causal import headline_archive
    from vela.data import pack_sync

    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(rows))


def archive_item(date, kind, region, title, important="1", event=""):
    from vela.causal import headline_log

    item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
    item.update(seen_utc=f"{date}T10:00:00Z", published_utc=f"{date}T09:00:00Z", date=date, source="Reuters",
                region=region, type=kind, title=title, url="https://example.com/" + title[:4], event=event,
                important=important)
    return item


def test_news_archive_summary_chart_counts_important_events(app):
    write_news_archive([
        archive_item("2026-12-14", "siyaset:secim", "tr", "Election day in Turkey"),
        archive_item("2026-12-15", "jeopolitik:catisma", "ortadogu", "Strikes near Gaza city"),
        archive_item("2026-12-15", "jeopolitik:catisma", "ortadogu", "Rockets fired at northern Israel"),
        archive_item("2026-12-22", "enerji:arz", "dunya", "OPEC agrees output cut"),
        archive_item("2026-12-22", "diger", "tr", "Minimum wage talks begin", important="0"),
    ])
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-grafik').dataset.donemSayisi === '3'")
    assert app.page.is_visible("#haber-arsivi-ozet")
    legend = app.page.inner_text("#haber-arsivi-turler")
    assert legend.index("Savaş ya da silahlı çatışma") < legend.index("Seçim ve sonucu")  # çoktan aza
    app.page.click("[data-ozet-donem='week']")
    # haftanın pazartesisi: 14.12 ve 15.12 aynı hafta, 22.12 sonraki
    app.page.wait_for_function(
        "() => [...document.querySelectorAll('#haber-arsivi-grafik rect[data-donem]')].map(r => r.dataset.donem).join() === '2026-12-14,2026-12-21'")
    assert app.problems == []


def test_stale_headline_list_is_updated_when_the_page_opens(app):
    """G-1051: en son 4 saatten önce güncellenen liste, sayfa açılınca düğmeye basmadan güncellenir."""
    write_archive()
    (Path(os.environ["VELA_NEDENSELLIK_DIR"]) / "haber-durum.json").write_text(
        '{"read_utc": "2026-01-01T00:00:00Z"}', encoding="utf-8")
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    app.page.wait_for_function("() => document.getElementById('basliklar-durum').innerText.includes('yeni başlık')")
    assert app.problems == []


def test_stale_news_archive_is_synced_when_the_page_opens(app, monkeypatch):
    """G-1051: eski arşivde sayfa açılınca sadece haber dosyaları eşitlenir ve liste yeniden okunur."""
    import json

    from vela.causal import headline_archive
    from vela.data import pack_sync
    from vela.web import news_api

    write_news_archive([archive_item("2026-12-14", "siyaset:secim", "tr", "Old headline")])
    path = pack_sync.default_dir() / headline_archive.MANIFEST
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "updated": "2026-01-01T00:00:00Z"}),
                    encoding="utf-8")

    def synced(name, folder):
        write_news_archive([archive_item("2026-12-15", "siyaset:secim", "tr", "Synced headline")])
        return {"error": "", "downloaded": 1}

    news_api._AUTO_TRIED.clear()
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "deneme")
    monkeypatch.setattr(news_api.pack_sync, "sync_only", synced)
    app.open("#THYAO.IS")
    open_news_archive(app)
    app.page.wait_for_function(
        "() => document.getElementById('haber-arsivi-tablosu').innerText.includes('Synced headline')")
    assert app.problems == []


def test_auto_synced_news_archive_keeps_the_filter_and_the_loaded_rows(app, monkeypatch):
    """G-1051: kendiliğinden eşitleme bitince seçili süzgeç ve alta eklenen sayfalar kalır, süzgeç listesi yenilenir."""
    import json
    import threading

    from vela.causal import headline_archive
    from vela.data import pack_sync
    from vela.web import news_api

    write_news_archive([archive_item("2026-12-14", "siyaset:secim", "tr", f"Old headline {n}") for n in range(600)])
    path = pack_sync.default_dir() / headline_archive.MANIFEST
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "updated": "2026-01-01T00:00:00Z"}),
                    encoding="utf-8")
    release = threading.Event()

    def synced(name, folder):
        release.wait(30)
        write_news_archive([archive_item("2026-12-15", "siyaset:secim", "tr", "Synced headline"),
                            archive_item("2026-12-15", "siyaset:hukumet", "tr", "New kind headline")])
        return {"error": "", "downloaded": 1}

    news_api._AUTO_TRIED.clear()
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "deneme")
    monkeypatch.setattr(news_api.pack_sync, "sync_only", synced)
    try:
        app.open("#THYAO.IS")
        app.page.click("#sayfa-haberler")
        app.page.click("#sayfa-haber-arsivi")
        rows = "() => document.querySelectorAll('#haber-arsivi-tablosu tr[data-tur]').length"
        app.page.wait_for_function(f"({rows})() === 500")
        pick_type(app, "siyaset:secim")
        wait_for_total(app, 600)
        app.page.click("#haber-arsivi-daha")
        app.page.wait_for_function(f"({rows})() === 600")
    finally:
        release.set()
    app.page.wait_for_function(
        "() => document.getElementById('haber-arsivi-tablosu').innerText.includes('Synced headline')")
    assert app.page.evaluate(rows) == 600  # yeni gelen en üstte; gösterilen satır sayısı aynı kalır
    assert "601" in app.page.text_content("#haber-arsivi-sayilar")
    assert app.page.inner_text("#haber-arsivi-tur") == "Seçim ve sonucu"
    app.page.click("#haber-arsivi-tur")
    assert app.page.locator('#haber-arsivi-panel [data-kod="siyaset:hukumet"]').count() == 1
    assert app.problems == []


def test_archive_type_list_is_fully_translated_in_english(app):
    """G-1054: adı parantezli tür ("Elendi (spor, …)") sayısıyla birlikte süzgeç listesinde de tam çevrilir."""
    from vela.causal import headline_log, prefilter

    filtered = archive_item("2026-12-15", "", "tr", "Football result", important="0")
    filtered.update(model=prefilter.MARK, prompt_version=headline_log.PROMPT_VERSION)
    pending = archive_item("2026-12-16", "", "tr", "Not read yet", important="0")
    pending.update(prompt_version=headline_log.WAITING)
    write_news_archive([filtered, pending])
    app.page.add_init_script("try { localStorage.setItem('vela.dil', 'en'); } catch (e) {}")
    app.page.goto(app.base_url)
    open_news_archive(app)
    app.page.wait_for_function(
        "() => document.querySelectorAll('#haber-arsivi-tablosu tbody tr[data-tur]').length === 2")
    app.page.click("#haber-arsivi-tur")
    app.page.wait_for_selector("#haber-arsivi-panel [data-kod]")
    options = [text.split("\n") for text in app.page.locator("#haber-arsivi-panel [data-kod]").all_inner_texts()]
    assert ["Filtered out (sport, gossip etc.)", "1"] in options
    assert ["Waiting (not classified yet)", "1"] in options
    assert app.problems == []


def test_news_archive_fits_the_page_in_every_language(app):
    """G-1370: Almanca ve İngilizce başlık satırı uzundur; dar pencerede sayfayı yana taşırmaz."""
    app.open("#THYAO.IS")
    for language in ("de", "en"):
        app.page.evaluate("(l) => localStorage.setItem('vela.dil', l)", language)
        app.page.reload()
        app.wait_until_ready()
        app.page.click("#sayfa-haberler")
        app.page.click("#sayfa-haber-arsivi")
        app.page.wait_for_selector("#haber-arsivi", state="visible")
        for width in (1280, 1024):
            app.page.set_viewport_size({"width": width, "height": 800})
            over = app.page.evaluate("""() => [...document.querySelectorAll('#haber-arsivi .arsiv-sira *')]
              .filter((e) => e.getClientRects().length && e.getBoundingClientRect().right > innerWidth + 1).map((e) => e.id || e.className)""")
            assert over == [], (language, width, over)
    assert app.problems == []


def test_archive_date_filter_follows_the_shown_clock_and_the_headline_column_is_visible(app):
    """G-1385: gün süzgeci ekrandaki saatin gününü alır (UTC gününü değil). G-1387: "Başlık" sütun adı hücrelerin
    üstünde, sola yaslıdır (sağa yaslıyken geniş tabloda ekranın dışında kalıyordu)."""
    import pandas as pd

    from vela.causal import headline_archive, headline_log
    from vela.data import pack_sync

    def row(seen, title):
        item = dict.fromkeys(headline_log.ALL_COLUMNS, "")
        item.update(seen_utc=seen, published_utc=seen, date=seen[:10], source="Reuters", region="tr", type="diger",
                    title=title, url="https://example.com/" + title[-1], important="0")
        return item

    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([
        row("2026-12-22T20:59:00Z", "Haber A"), row("2026-12-22T21:30:00Z", "Haber B"),
        row("2026-12-23T20:59:00Z", "Haber C"), row("2026-12-23T22:30:00Z", "Haber D")]))
    app.page.add_init_script("localStorage.setItem('vela.saat', JSON.stringify({ zone: 'Europe/Istanbul' }))")
    app.open("#THYAO.IS")
    open_news_archive(app)
    count = "(n) => document.querySelectorAll('#haber-arsivi-tablosu tbody tr[data-tur]').length === n"
    app.page.wait_for_function(count, arg=4)
    app.page.click("#haber-arsivi-tarih")
    app.page.fill("#haber-arsivi-baslangic", "2026-12-23")
    app.page.fill("#haber-arsivi-bitis", "2026-12-23")
    app.page.wait_for_function(count, arg=2)
    titles = app.page.locator("#haber-arsivi-tablosu tr[data-tur] a").all_inner_texts()
    assert titles == ["Haber C", "Haber B"]
    assert app.page.inner_text("#haber-arsivi-tablosu tr[data-gun] th").startswith("23 Aralık")
    header = app.page.locator("#haber-arsivi-tablosu thead th").nth(2)
    assert header.evaluate("th => getComputedStyle(th).textAlign") == "left"
    assert app.problems == []


def test_sec_headline_labels_follow_the_language(app):
    """G-1388: SEC başlığını program yazar; English seçiliyken etiketleri de İngilizcedir. KAP başlığına dokunulmaz."""
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    news.save([*ROWS, {"id": "9", "source": "sec_edgar", "title": "CHD 8-K: Yönetici değişikliği (5.02)",
                       "url": "https://www.sec.gov/9", "published_utc": "2026-11-21T09:30:00Z",
                       "first_seen_utc": "2026-11-21T10:00:00Z"}], folder / "haberler.csv")
    app.page.add_init_script("localStorage.setItem('vela.dil', 'en')")
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    app.page.wait_for_function("() => document.querySelectorAll('#basliklar-tablosu tbody tr[data-kaynak]').length === 5")
    text = app.page.inner_text("#basliklar-tablosu tbody")
    assert "CHD\t8-K: Management change (5.02)" in text and "THYAO\tPay Alım Satım Bildirimi" in text
    assert app.problems == []


def test_archive_opens_with_important_headlines_and_the_chart_picks_days(app):
    """G-1901, G-1902: sayfa "Önemli" ile açılır; rakama basınca tür, çizimde güne basınca gün, sürükleyince aralık seçilir."""
    write_news_archive([
        archive_item("2026-12-14", "siyaset:secim", "tr", "Election day in Turkey"),
        archive_item("2026-12-15", "jeopolitik:catisma", "ortadogu", "Strikes near Gaza city"),
        archive_item("2026-12-15", "jeopolitik:catisma", "ortadogu", "Rockets fired at northern Israel"),
        archive_item("2026-12-16", "enerji:arz", "dunya", "OPEC agrees output cut"),
        archive_item("2026-12-16", "diger", "tr", "Minimum wage talks begin", important="0"),
    ])
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    wait_for_total(app, 4)
    app.page.wait_for_selector("#haber-arsivi-turler [data-kod]")
    figure = lambda code: app.page.locator(f'#haber-arsivi-turler [data-kod="{code}"]')  # noqa: E731
    assert figure("jeopolitik:catisma").locator("strong").inner_text() == "2"
    centre = lambda day: app.page.locator(f'#haber-arsivi-grafik [data-donem="{day}"]').evaluate(  # noqa: E731
        "r => { const b = r.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2] }")

    app.page.mouse.move(*centre("2026-12-14"))  # üstüne gelince o günün rakamları; liste değişmez
    wait_for_total(app, 1)
    assert figure("jeopolitik:catisma").locator("strong").inner_text() == "0"
    assert app.page.locator("#haber-arsivi-tablosu tr[data-tur]").count() == 4
    app.page.mouse.move(5, 5)
    wait_for_total(app, 4)

    listed = "(n) => document.querySelectorAll('#haber-arsivi-tablosu tr[data-tur]').length === n"
    app.page.mouse.click(*centre("2026-12-15"))
    app.page.wait_for_function(listed, arg=2)
    app.page.mouse.click(*centre("2026-12-15"))  # aynı gün yeniden: süzgeç kalkar
    app.page.wait_for_function(listed, arg=4)
    app.page.mouse.move(*centre("2026-12-16"))
    app.page.mouse.down()
    app.page.mouse.move(*centre("2026-12-15"))
    app.page.mouse.up()
    app.page.mouse.move(5, 5)
    app.page.wait_for_function(listed, arg=3)
    figure("enerji:arz").click()
    app.page.wait_for_function(listed, arg=1)
    assert figure("enerji:arz").get_attribute("aria-pressed") == "true"
    app.page.click("#haber-arsivi-temizle")
    app.page.wait_for_function(listed, arg=4)
    assert not app.page.is_visible("#haber-arsivi-temizle")
    assert app.problems == []


def test_archive_region_and_source_buttons_filter_and_a_reversed_date_range_is_repaired(app):
    """G-1901: bölge ve kaynak seçenekleri sayılarıyla; başlangıç bitişten sonraya çekilince bitiş ona uyar."""
    other = {**archive_item("2026-12-15", "siyaset:secim", "abd", "US vote"), "source": "World Gold Council"}
    write_news_archive([archive_item("2026-12-14", "siyaset:secim", "tr", "TR vote"), other])
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    wait_for_total(app, 2)
    app.page.click('#haber-arsivi-bolge [data-kod="tr"]')
    wait_for_total(app, 1)
    app.page.click('#haber-arsivi-bolge [data-kod=""]')
    wait_for_total(app, 2)
    app.page.click("#haber-arsivi-kaynak")
    app.page.click('#haber-arsivi-panel [data-kod="World Gold Council"]')
    wait_for_total(app, 1)
    assert app.page.inner_text("#haber-arsivi-kaynak") == "World Gold Council"
    app.page.click("#haber-arsivi-temizle")
    wait_for_total(app, 2)
    app.page.click("#haber-arsivi-tarih")
    app.page.fill("#haber-arsivi-bitis", "2026-12-14")
    wait_for_total(app, 1)
    app.page.fill("#haber-arsivi-baslangic", "2026-12-15")
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-bitis').value === '2026-12-15'")
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-tablosu').innerText.includes('US vote')")
    app.page.keyboard.press("Escape")
    app.page.wait_for_function("() => !document.getElementById('haber-arsivi-panel').classList.contains('acik')")
    assert app.problems == []


def test_archive_keeps_the_typed_dates_and_names_the_chosen_type(app):
    """Tarih elle yazılırken geçici ters aralık öteki ucu bozmaz; "diger" türü bölgenin adını almaz; çizimin sol
    kenarındaki sayılar gün seçmez; bugün başlık yoksa aralık ters yazılmaz."""
    write_news_archive([archive_item("2026-12-10", "diger", "diger", "Other news"),
                        archive_item("2026-12-15", "siyaset:secim", "tr", "TR vote")])
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    wait_for_total(app, 2)
    app.page.click("#haber-arsivi-tarih")
    app.page.fill("#haber-arsivi-baslangic", "2026-12-10")
    app.page.fill("#haber-arsivi-bitis", "2026-12-01")  # "15" yazılırken önce "1"
    assert app.page.input_value("#haber-arsivi-baslangic") == "2026-12-01"
    app.page.fill("#haber-arsivi-bitis", "2026-12-15")
    assert app.page.input_value("#haber-arsivi-baslangic") == "2026-12-10"
    app.page.fill("#haber-arsivi-bitis", "")
    app.page.fill("#haber-arsivi-baslangic", "2026-12-20")
    wait_for_total(app, 0)
    assert "–" not in app.page.inner_text("#haber-arsivi-donem")
    app.page.click("#haber-arsivi-temizle")
    wait_for_total(app, 2)
    box = app.page.locator("#haber-arsivi-grafik").bounding_box()
    app.page.mouse.click(box["x"] + 10, box["y"] + 40)
    assert not app.page.is_visible("#haber-arsivi-temizle")
    pick_type(app, "diger")
    wait_for_total(app, 1)
    assert app.page.inner_text("#haber-arsivi-tur") == "Diğer (listede yok)"
    assert app.problems == []


def test_archive_total_stays_when_the_chart_cannot_be_read(app):
    write_news_archive([archive_item("2026-12-15", "siyaset:secim", "tr", "TR vote")])
    app.page.route("**/api/news/archive/summary*", lambda route: route.fulfill(status=200, json={"periods": [], "series": [], "totals": [], "colored": 0, "period": "day", "missing": None}))
    app.open("#THYAO.IS")
    open_news_archive(app, everything=False)
    wait_for_total(app, 1)
    assert app.page.is_visible("#haber-arsivi-sayilar") and not app.page.is_visible("#haber-arsivi-grafik")
    assert app.problems == []


def test_news_archive_dates_of_past_years_carry_the_year(app):
    """G-1983: arşivde 5 yıllık haber var; başka yılın tarihi yılıyla, saati bilinmeyen haber saatsiz yazılır."""
    import pandas as pd

    from vela.causal import headline_archive, headline_log
    from vela.data import pack_sync

    this_year = pd.Timestamp.now("UTC").year

    def row(seen, title, model="m"):
        return dict.fromkeys(headline_log.ALL_COLUMNS, "") | {"seen_utc": seen, "date": seen[:10], "source": "Reuters", "region": "avrupa",
                                                             "type": "siyaset:secim", "title": title, "important": "1", "model": model}

    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([
        row(f"{this_year}-01-01T12:00:00Z", "Election this year"),
        row("2022-02-24T12:00:00Z", "Election in the past", headline_archive.PAST)]))
    app.open("#THYAO.IS")
    open_news_archive(app)
    wait_for_total(app, 2)
    days = app.page.locator("#haber-arsivi .arsiv-gun-basligi th")
    assert str(this_year) not in days.nth(0).inner_text() and "24 Şubat 2022" in days.nth(1).inner_text()
    hours = app.page.locator("#haber-arsivi tr[data-tur] td:first-child")
    assert ":" in hours.nth(0).inner_text() and hours.nth(1).inner_text() == ""
    assert "2022" in app.page.text_content("#haber-arsivi-donem")
    app.page.click("[data-ozet-donem=week]")
    app.page.wait_for_function("() => document.getElementById('haber-arsivi-grafik').textContent.includes('Şub 2022')")
    assert app.problems == []


def test_sources_view_shows_every_source_its_reads_and_the_last_scans(app):
    """G-1990: Başlıklar → Kaynaklar. Sorunlu kaynak grubunun üstünde; "sorun" düğmesi yalnız onları bırakır."""
    import pandas as pd

    from vela.causal import headline_archive
    from vela.data import pack_sync

    write_archive()
    now = pd.Timestamp.now("UTC") - pd.Timedelta(minutes=5)  # tam saate yuvarlanırsa saat başında "5 saat önce" "6" olur
    stamp = lambda hours: (now - pd.Timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    source = {"last_ok": stamp(1), "fresh": stamp(5), "since": "", "detail": ""}
    status = {"feeds": [], "gaps": [],
              "sources": [{"code": "abc", "title": "ABC News", "status": "tamam", "reads": "1111", **source},
                          {"code": "mee", "title": "Middle East Eye", "status": "aksak", "reads": "0101", **source, "detail": "2/4"}],
              "runs": [{"time": stamp(5), "scanned": 900, "new": 12}, {"time": stamp(1), "scanned": 1910, "new": 7}]}
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame([archive_item("2026-12-15", "siyaset:secim", "tr", "TR vote")]), status=status)
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    app.page.click('[data-baslik-gorunumu="kaynaklar"]')
    app.page.wait_for_selector('#kaynak-tablosu tr[data-kod="mee"]')
    assert not app.page.is_visible("#basliklar-tablosu") and not app.page.is_visible("#basliklar-ara")
    assert app.page.inner_text("#basliklar-kaynak-sayisi") == str(len(news.SOURCES) + 2)
    assert app.page.locator("#kaynak-tablosu tr[data-kod]").count() == len(news.SOURCES) + 2
    figures = app.page.inner_text("#kaynak-rakamlari")
    assert "1.910" in figures and "7" in figures
    row = app.page.locator('#kaynak-tablosu tr[data-kod="mee"]')
    assert "aksıyor" in row.inner_text() and "2/4 okuma hatalı" in row.inner_text() and "5 saat önce" in row.inner_text()
    assert row.locator(".okuma-seridi i.hatali").count() == 2
    order = app.page.locator("#kaynak-tablosu tr[data-kod]").evaluate_all("rows => rows.map(r => r.dataset.kod)")
    assert order[-2:] == ["mee", "abc"]
    assert app.page.locator("#kaynak-taramalari g").count() == 2
    app.page.click("#kaynak-sorunlari")
    assert "abc" not in app.page.locator("#kaynak-tablosu tr[data-kod]").evaluate_all("rows => rows.map(r => r.dataset.kod)")
    app.page.click('[data-baslik-gorunumu="liste"]')
    assert app.page.is_visible("#basliklar-tablosu") and not app.page.is_visible("#kaynak-tablosu")
    assert app.problems == []


def test_older_headlines_are_added_below_without_a_second_day_header(app, monkeypatch):
    """G-1991: 500 başlıktan sonrası "Daha eski başlıklar" ile eklenir; sayfa ortasında kalan günün satırı yinelenmez."""
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    news.save([{"id": str(n), "source": "kap", "title": f"THYAO Bildirim {n}", "url": f"https://www.kap.org.tr/{n}",
                "published_utc": f"2026-11-20T{n // 60:02d}:{n % 60:02d}:00Z", "first_seen_utc": "2026-11-20T23:00:00Z"}
               for n in range(600)], folder / "haberler.csv")
    app.open("#THYAO.IS")
    app.page.click("#sayfa-haberler")
    app.page.click("#sayfa-basliklar")
    count = "(n) => document.querySelectorAll('#basliklar-tablosu tr[data-kaynak]').length === n"
    app.page.wait_for_function(count, arg=500)
    app.page.click("#basliklar-daha")
    app.page.wait_for_function(count, arg=600)
    assert app.page.locator("#basliklar-tablosu tr[data-gun]").count() == 1
    assert not app.page.is_visible("#basliklar-daha")
    # Süzgeç değişince yeni liste gelene kadar düğme yok: iki süzgecin satırları karışmasın
    app.page.click('#basliklar-tur [data-kod=""]')
    app.page.wait_for_function(count, arg=500)
    held = []
    app.page.route("**/api/news?**", lambda route: held.append(route))
    app.page.click('#basliklar-tur [data-kod="sirket"]')
    app.page.wait_for_selector("#basliklar-daha", state="hidden")
    held[0].continue_()
    app.page.wait_for_selector("#basliklar-daha", state="visible")
    assert app.problems == []


def test_repeated_filing_title_is_written_once(app):
    """G-1991: KAP'ın "Konu: Konu" yazdığı başlık bir kez yazılır; farklı açıklama durur."""
    app.open("#THYAO.IS")
    parts = app.page.evaluate("""async () => {
      const { headlineParts } = await import('/static/js/news.js');
      const row = (title, kind = 'sirket') => headlineParts({ title, kind, source: 'kap' });
      return [row('THYAO Finansal Rapor: Finansal Rapor'), row('THYAO Özel Durum: Yeni sipariş'), row('ECB: ECB', 'resmi')];
    }""")
    assert parts == [["THYAO", "Finansal Rapor"], ["THYAO", "Özel Durum: Yeni sipariş"], ["", "ECB: ECB"]]
