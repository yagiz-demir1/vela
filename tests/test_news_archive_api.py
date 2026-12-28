"""G-784 (Yağız 18.12: "haber kısmına arşiv ekleyelim ve kodu olan haberlerin içi açılmasın şimdilik ama tarih
sıralamayla orda dursun"): Haberler → Haber arşivi (`/api/news/archive`).

Veri paketindeki haber olay arşivi (`headline_archive`) en yeni başlık üstte listelenir; süzgeçler satırı azaltır;
aynı olayın başlıkları gruplanmaz (her başlık kendi satırı, iç ayrıntı yok). Arşiv yokken neden yazılır. Ağa çıkılmaz.
"""

import hashlib
import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.causal import headline_archive, headline_log
from vela.data import pack_sync
from vela.web import news_api
from vela.web.app import STATIC_DIR as STATIC, create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}


def archive_row(seen, published, kind, region, title, *, important="1", event="", source="Reuters", summary="özet"):
    row = dict.fromkeys(headline_log.ALL_COLUMNS, "")
    row.update(seen_utc=seen, published_utc=published, date=(published or seen)[:10], source=source, topic="dunya",
               region=region, type=kind, summary=summary, title=title, url=f"https://example.com/{len(title)}",
               model="m", prompt_version="2", event=event, important=important)
    return row


ROWS = [
    archive_row("2026-12-15T08:00:00Z", "2026-12-15T07:30:00Z", "siyaset:secim", "avrupa", "Election held in Germany"),
    archive_row("2026-12-16T09:00:00Z", "2026-12-16T08:45:00Z", "jeopolitik:catisma", "ortadogu",
                "Strikes reported near Gaza", event="gazze-saldiri"),
    archive_row("2026-12-16T10:00:00Z", "2026-12-16T09:50:00Z", "jeopolitik:catisma", "ortadogu",
                "Second report of Gaza strikes", event="gazze-saldiri", source="Al Jazeera"),
    archive_row("2026-12-17T11:00:00Z", "", "diger", "tr", "Asgari ücret görüşmesi başladı", important="0"),
    archive_row("2026-12-14T12:00:00Z", "2026-12-14T11:00:00Z", "", "", "Not yet classified headline", important="0"),
]


def write_archive(rows=ROWS):
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(rows))


@pytest.fixture
def client():
    news_api._ARCHIVE_MEMO.clear()
    return TestClient(create_app(), base_url=BASE)


def test_archive_lists_newest_first_one_row_per_headline(client):
    write_archive()
    data = client.get("/api/news/archive").json()
    assert data["missing"] is None
    assert data["total"] == 5
    titles = [row["title"] for row in data["rows"]]
    # en yeni üstte; yayın zamanı yoksa görülme zamanı kullanılır
    assert titles == ["Asgari ücret görüşmesi başladı", "Second report of Gaza strikes", "Strikes reported near Gaza",
                      "Election held in Germany", "Not yet classified headline"]
    # aynı olayın iki başlığı gruplanmaz; satırda özet (iç ayrıntı) yoktur
    assert all("summary" not in row for row in data["rows"])
    first = data["rows"][1]
    assert first["type_title"] == "Savaş ya da silahlı çatışma" and first["region_title"] == "Orta Doğu"
    assert first["source"] == "Al Jazeera" and first["url"].startswith("https://")
    assert first["important"] is True
    titles_by_type = {row["type"]: row["type_title"] for row in data["rows"]}
    assert titles_by_type["diger"] == "Diğer (listede yok)" and titles_by_type["sinifsiz"] == "Sınıflanmadı"
    assert {item["code"] for item in data["types"]} == {"siyaset:secim", "jeopolitik:catisma", "diger", "sinifsiz"}
    assert {item["code"] for item in data["regions"]} == {"avrupa", "ortadogu", "tr"}
    assert data["first"] == "2026-12-14" and data["last"] == "2026-12-17"


def test_archive_filters_reduce_rows(client):
    write_archive()

    def total(**params):
        return client.get("/api/news/archive", params=params).json()["total"]

    assert total(type="jeopolitik:catisma") == 2
    assert total(type="sinifsiz") == 1 and total(type="") == 5
    assert total(region="tr") == 1
    assert total(important="1") == 3
    assert total(source="Al Jazeera") == 1
    assert total(q="gazze") == 0 and total(q="GAZA") == 2  # büyük/küçük harf farkı yok
    assert total(q="ucret") == 1  # Türkçe harf farkı yok
    assert total(since="2026-12-16") == 3 and total(until="2026-12-15") == 2
    assert total(since="2026-12-16", until="2026-12-16") == 2
    # G-1385: an verilirse gün UTC'ye göre değil o anlar arasıdır (bitiş anı girmez)
    assert total(since="2026-12-16T08:45:00Z", until="2026-12-16T09:50:00Z") == 1
    assert total(since="2026-12-16T21:00:00Z") == 1  # yayın saati yoksa görülme saati
    data = client.get("/api/news/archive", params={"limit": 2}).json()
    assert len(data["rows"]) == 2 and data["total"] == 5
    older = client.get("/api/news/archive", params={"limit": 2, "offset": 4}).json()["rows"]  # "Daha eski başlıklar"
    assert [row["title"] for row in older] == ["Not yet classified headline"]


def test_unsure_rows_are_listed_and_filtered_under_their_own_title(client):
    # G-818: nadir türde modelin iki cevabı uyuşmayan başlık "belirsiz" türüyle saklanır; arşivde kendi adıyla görünür.
    write_archive([*ROWS, archive_row("2026-12-17T12:00:00Z", "2026-12-17T11:55:00Z", "belirsiz", "avrupa",
                                      "Two answers differed on this one")])
    data = client.get("/api/news/archive", params={"type": "belirsiz"}).json()
    assert [(row["title"], row["type_title"]) for row in data["rows"]] == [
        ("Two answers differed on this one", "Belirsiz (iki cevap uyuşmadı)")]
    assert {"code": "belirsiz", "title": "Belirsiz (iki cevap uyuşmadı)", "n": 1} in data["types"]


def test_archive_sends_only_web_links(client):
    """İnceleme 18.12: akıştan gelen `javascript:` adresi sayfada bağlantı olmaz."""
    bad = archive_row("2026-12-18T08:00:00Z", "2026-12-18T08:00:00Z", "diger", "tr", "Kötü bağlantı")
    write_archive([*ROWS, {**bad, "url": "javascript:alert(1)"}])
    rows = {row["title"]: row["url"] for row in client.get("/api/news/archive").json()["rows"]}
    assert rows["Kötü bağlantı"] == "" and rows["Election held in Germany"].startswith("https://")


def test_archive_missing_says_why(client, monkeypatch):
    data = client.get("/api/news/archive").json()
    assert data["rows"] == [] and data["total"] == 0
    assert data["missing"] == "giris"  # giriş yok: paket hiç inemez
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "deneme")
    assert client.get("/api/news/archive").json()["missing"] == "inmedi"


def test_archive_refresh_syncs_pack_and_needs_own_page(client, monkeypatch):
    calls = []
    monkeypatch.setattr(news_api.pack_sync, "sync", lambda **kwargs: calls.append(kwargs) or {"error": ""})
    assert client.post("/api/news/archive/refresh", headers={"Origin": "https://kotu.example"}).status_code == 403  # başka sayfadan istenemez
    assert client.post("/api/news/archive/refresh", headers=OWN).json() == {"error": ""}
    assert calls == [{"force": True}]


def test_archive_reads_new_file_after_sync(client):
    write_archive(ROWS[:1])
    assert client.get("/api/news/archive").json()["total"] == 1
    write_archive(ROWS)
    assert client.get("/api/news/archive").json()["total"] == 5  # içerik listesi değişince önbellek yenilenir


# --- 18.12 (Yağız "1 2 4 olunca"): arşivin özet grafiği -------------------------

MARK_ROWS = [
    archive_row("2026-12-15T08:00:00Z", "2026-12-15T07:30:00Z", "siyaset:secim", "tr", "TR election"),
    archive_row("2026-12-15T09:00:00Z", "2026-12-15T08:30:00Z", "siyaset:secim", "abd", "US election news"),
    archive_row("2026-12-15T10:00:00Z", "2026-12-15T09:30:00Z", "jeopolitik:catisma", "ortadogu", "Gaza strikes",
                event="gazze"),
    archive_row("2026-12-15T11:00:00Z", "2026-12-15T10:30:00Z", "jeopolitik:catisma", "ortadogu", "More Gaza strikes",
                event="gazze"),
    archive_row("2026-12-16T11:00:00Z", "2026-12-16T10:30:00Z", "diger", "tr", "Unimportant TR item", important="0"),
    archive_row("2026-12-22T11:00:00Z", "2026-12-22T10:30:00Z", "enerji:arz", "dunya", "OPEC cut"),
]


def test_summary_counts_important_events_by_type_per_day_and_week(client):
    write_archive(MARK_ROWS)
    daily = client.get("/api/news/archive/summary").json()
    assert daily["periods"] == ["2026-12-15", "2026-12-22"]
    series = {item["code"]: item["counts"] for item in daily["series"]}
    assert series["jeopolitik:catisma"] == [2, 0] and series["siyaset:secim"] == [2, 0] and series["enerji:arz"] == [0, 1]
    assert [item["code"] for item in daily["series"]][:2] == ["jeopolitik:catisma", "siyaset:secim"]  # çoktan aza
    assert daily["totals"] == [4, 1]
    weekly = client.get("/api/news/archive/summary", params={"period": "week"}).json()
    assert weekly["periods"] == ["2026-12-14", "2026-12-21"]  # haftanın pazartesisi
    assert weekly["totals"] == [4, 1]


def test_summary_folds_rare_types_into_other(client):
    rows = [archive_row(f"2026-12-15T0{i}:00:00Z", f"2026-12-15T0{i}:00:00Z", kind, "tr", f"t{i}")
            for i, kind in enumerate(["siyaset:secim", "siyaset:hukumet", "siyaset:darbe", "siyaset:tutuklama",
                                      "siyaset:protesto", "siyaset:diplomasi", "ticaret:tarife", "ticaret:anlasma"])]
    write_archive(rows)
    series = client.get("/api/news/archive/summary").json()["series"]
    assert len(series) == news_api.SUMMARY_TYPES + 1 and series[-1]["code"] == "_diger_turler"
    assert series[-1]["counts"] == [8 - news_api.SUMMARY_TYPES]


# --- G-819: arşive kuruluş sayısı sütunu eklendi; Haber arşivi sekmesi iki biçimi de okur ---


def test_archive_tab_lists_the_same_rows_with_and_without_the_organisation_count_column(client):
    write_archive()  # yeni biçim: `orgs` sütunu var
    assert "orgs" in pd.read_parquet(next(pack_sync.default_dir().glob("*.parquet"))).columns
    new = client.get("/api/news/archive").json()
    assert new["total"] == 5 and client.get("/api/news/archive", params={"important": "1"}).json()["total"] == 3
    for path in pack_sync.default_dir().iterdir():
        path.unlink()
    news_api._ARCHIVE_MEMO.clear()
    old = pd.DataFrame(ROWS)  # sütundan önce yazılmış ay dosyası
    path = pack_sync.default_dir() / "haber-olaylari-2026-12.parquet"
    old.to_parquet(path, index=False)
    manifest = {"version": 1, "files": {path.name: {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "content": "eski", "bytes": path.stat().st_size,
        "rows": len(old), "first": old["seen_utc"].min(), "last": old["seen_utc"].max()}}}
    (pack_sync.default_dir() / headline_archive.MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    without_count = lambda rows: [{k: v for k, v in row.items() if k != "orgs"} for row in rows]  # noqa: E731
    assert without_count(client.get("/api/news/archive").json()["rows"]) == without_count(new["rows"])  # G-826 alanı hariç
    assert client.get("/api/news/archive", params={"wide": "1"}).json()["total"] == 0  # G-826: sayı yok, hata yok


# --- G-803: tarama durumu ----------------------------------------------------------------------------------------------

STATUS = {
    "feeds": [{"code": "mee", "title": "Middle East Eye", "status": "aksak", "since": "", "days": 0,
               "error": "XML bozuk", "detail": "4/12"},
              {"code": "abc", "title": "ABC Haber", "status": "hata", "since": "2026-12-17T08:00:00Z", "days": 2,
               "error": "HTTP 404", "detail": ""}],
    "gaps": [{"start_utc": "2026-12-15T23:01:32Z", "end_utc": "2026-12-18T12:23:51Z", "kind": "eksik",
              "note": "Harcama sınırı kesintisi"}]}


def test_archive_answer_carries_the_scan_status_and_empty_lists_without_it(client):
    empty = {"feeds": [], "gaps": []}
    assert client.get("/api/news/archive").json()["status"] == empty  # arşiv yok
    write_archive()
    assert client.get("/api/news/archive").json()["status"] == empty  # içerik listesinde anahtar yok
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(ROWS), status=STATUS)
    assert client.get("/api/news/archive").json()["status"] == STATUS
    path = pack_sync.default_dir() / headline_archive.MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    for broken in ("bozuk", {"feeds": "bozuk", "gaps": [3, {"start_utc": "2026-12-15T23:01:32Z", "extra": "x"}]}):
        path.write_text(json.dumps({**manifest, "status": broken}), encoding="utf-8")
        status = client.get("/api/news/archive").json()["status"]
        assert status["feeds"] == []  # bozuk durum programı düşürmez; tanınmayan alan geçmez
        assert status["gaps"] in ([], [{"start_utc": "2026-12-15T23:01:32Z", "end_utc": "", "kind": "", "note": ""}])


def test_scan_status_texts_are_in_both_dictionaries():
    for language in ("en", "de"):
        dictionary = json.loads((STATIC / "i18n" / f"{language}.json").read_text(encoding="utf-8"))
        for text in ("Tarama sorunları", "Sorunlu kaynaklar", "Kaydın eksik olduğu dönemler", "okunamıyor", "aksıyor",
                     "sessiz", "taşıyor"):
            assert text in dictionary["exact"], (language, text)
        for pattern in ("{} tarihinden beri", "{n}/{n} okuma hatalı", "{n}/{n} okumada liste tümüyle yenilendi"):
            assert pattern in dictionary["patterns"], (language, pattern)


# --- G-826: kuruluş sayısı ve "en az N kuruluş" süzgeci ------------------------------------------------------------------

WIDE_ROWS = [*ROWS, archive_row("2026-12-16T11:00:00Z", "2026-12-16T10:40:00Z", "jeopolitik:catisma", "ortadogu",
                                "Third outlet on Gaza strikes", event="gazze-saldiri", source="BBC News",
                                important="0")]


def test_rows_carry_the_organisation_count_and_wide_keeps_events_written_by_enough_organisations(client):
    assert headline_log.IMPORTANT_ORGS == 3
    write_archive(WIDE_ROWS)
    data = client.get("/api/news/archive").json()
    assert data["wide_orgs"] == headline_log.IMPORTANT_ORGS
    counts = {row["title"]: row["orgs"] for row in data["rows"]}
    assert counts["Third outlet on Gaza strikes"] == 3 and counts["Strikes reported near Gaza"] == 3
    assert counts["Election held in Germany"] == 0  # olay kimliği yok: sayı yok
    wide = client.get("/api/news/archive", params={"wide": "1"}).json()
    assert wide["total"] == 3 and {row["orgs"] for row in wide["rows"]} == {3}
    both = client.get("/api/news/archive", params={"wide": "1", "important": "1"}).json()
    assert both["total"] == 2  # ikisini de sağlayanlar: modelin önemli bulmadığı üçüncü başlık düşer
    assert client.get("/api/news/archive", params={"important": "1"}).json()["total"] == 3  # model süzgeci ayrı
    for language in ("en", "de"):  # sayfanın sonradan yazdığı süzgeç etiketi iki sözlükte de
        assert "En az {n} kuruluş" in json.loads((STATIC / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["patterns"]


# ---------- G-1052: türü boş satırın nedeni ayrı görünür ----------


def test_filtered_and_waiting_headlines_have_their_own_labels(client):
    from vela.causal import prefilter

    filtered = archive_row("2026-12-18T08:00:00Z", "", "", "", "Cup final tonight", important="0")
    waiting = archive_row("2026-12-18T09:00:00Z", "", "", "", "Fresh headline", important="0")
    skipped = archive_row("2026-12-18T10:00:00Z", "", "", "", "Model skipped this one", important="0")
    filtered.update(model=prefilter.MARK, prompt_version=headline_log.PROMPT_VERSION)
    waiting.update(model="", prompt_version=headline_log.WAITING)
    write_archive([filtered, waiting, skipped])
    data = client.get("/api/news/archive").json()
    assert {row["title"]: row["type_title"] for row in data["rows"]} == {
        "Cup final tonight": "Elendi (spor, magazin vb.)", "Fresh headline": "Bekliyor (henüz sınıflanmadı)",
        "Model skipped this one": "Sınıflanmadı"}
    assert {item["code"]: item["n"] for item in data["types"]} == {"elendi": 1, "bekliyor": 1, "sinifsiz": 1}
    assert client.get("/api/news/archive?type=bekliyor").json()["total"] == 1


# ---------- G-1051: eskiyen arşiv sayfa açılınca kendiliğinden eşitlenir (sadece haber dosyaları) ----------


def _auto(client):
    return client.post("/api/news/archive/refresh?auto=1", headers=OWN).json()


def test_auto_refresh_syncs_only_an_old_news_archive_and_not_the_price_pack(client, monkeypatch):
    calls, full = [], []
    news_api._AUTO_TRIED.clear()
    monkeypatch.setenv("VELA_VERI_ANAHTARI", "deneme")
    monkeypatch.setattr(news_api.pack_sync, "sync", lambda **kwargs: full.append(kwargs) or {"error": ""})
    monkeypatch.setattr(news_api.pack_sync, "sync_only",
                        lambda name, folder: calls.append(name) or {"error": "", "downloaded": 0})
    assert _auto(client) == {"error": "", "updated": False} and calls == []  # arşiv hiç inmemiş: ilk indirme paketin işi
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(ROWS))
    assert _auto(client)["updated"] is False and calls == []  # yeni inmiş arşiv
    path = pack_sync.default_dir() / headline_archive.MANIFEST
    manifest = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**manifest, "updated": "2026-01-01T00:00:00Z"}), encoding="utf-8")
    _auto(client)
    assert calls == [headline_archive.MANIFEST] and full == []
    _auto(client)
    assert len(calls) == 1  # yarım saat içinde yeniden denenmez
    news_api._AUTO_TRIED.clear()
    monkeypatch.delenv("VELA_VERI_ANAHTARI")
    _auto(client)
    assert len(calls) == 1  # anahtar ve giriş yok


def test_day_only_headline_is_listed_at_the_moment_it_was_first_seen(client):
    """G-1386: ECB'nin saatsiz satırı gece yarısı değil görüldüğü an listelenir; gün süzgeci de onu kullanır."""
    write_archive([archive_row("2026-12-21T12:34:52Z", "2026-12-21T00:00:00Z", "diger", "avrupa", "Lane speech",
                               source="ECB basın duyuruları")])
    got = client.get("/api/news/archive", params={"since": "2026-12-21T05:00:00Z"}).json()
    assert [row["time"] for row in got["rows"]] == ["2026-12-21T12:34:52Z"]


# ---------- G-1900: çizim ve seçenek sayıları listenin süzgeçlerine uyar ----------


def _summary(client, **params):
    data = client.get("/api/news/archive/summary", params=params).json()
    return data["periods"], {item["code"]: item["counts"] for item in data["series"]}


def test_summary_takes_the_list_filters_and_keeps_the_periods_and_the_type_order(client):
    write_archive(MARK_ROWS)
    days = ["2026-12-15", "2026-12-22"]
    assert _summary(client, region="ortadogu") == (days, {"jeopolitik:catisma": [2, 0], "siyaset:secim": [0, 0],
                                                          "enerji:arz": [0, 0]})
    assert _summary(client, q="OPEC")[1]["enerji:arz"] == [0, 1]
    assert sum(sum(counts) for counts in _summary(client, source="Yok")[1].values()) == 0
    periods, counts = _summary(client, important="0")
    assert periods == ["2026-12-15", "2026-12-16", "2026-12-22"]
    assert counts["_diger_turler"] == [0, 1, 0]  # önemsiz satırın türü renkli türlerde yok
    assert _summary(client, important="0", type="diger")[1]["diger"] == [0, 1, 0]  # seçilen türün kendi serisi


def test_summary_matches_the_list_total_for_the_same_filters(client):
    write_archive(WIDE_ROWS)
    for params in ({"important": "1"}, {"important": "0"}, {"important": "1", "wide": "1"},
                   {"important": "0", "region": "ortadogu"}, {"important": "0", "q": "gaza"}):
        total = client.get("/api/news/archive", params=params).json()["total"]
        assert sum(client.get("/api/news/archive/summary", params=params).json()["totals"]) == total, params


def test_days_follow_the_shown_clock_in_the_chart_and_in_the_list(client):
    late = archive_row("2026-12-15T23:30:00Z", "2026-12-15T23:30:00Z", "siyaset:secim", "tr", "Late headline")
    write_archive([late])
    assert _summary(client)[0] == ["2026-12-15"]
    assert _summary(client, zone="Europe/Istanbul")[0] == ["2026-12-16"]
    assert _summary(client, zone="Yok/Yer")[0] == ["2026-12-15"]  # tanınmayan ad hata vermez
    assert client.get("/api/news/archive", params={"zone": "Europe/Istanbul"}).json()["days"] == {"2026-12-16": 1}


def test_option_counts_follow_the_other_filters_but_not_their_own(client):
    write_archive()
    data = client.get("/api/news/archive", params={"region": "ortadogu", "source": "Al Jazeera"}).json()
    assert {item["code"]: item["n"] for item in data["types"]} == {"jeopolitik:catisma": 1}
    assert {item["code"]: item["n"] for item in data["regions"]} == {"ortadogu": 1}
    assert {item["code"]: item["n"] for item in data["sources"]} == {"Al Jazeera": 1, "Reuters": 1}


def test_list_carries_the_whole_count_of_each_day_and_the_archive_time(client):
    write_archive()
    data = client.get("/api/news/archive", params={"limit": 2}).json()
    assert data["days"] == {"2026-12-17": 1, "2026-12-16": 2}  # sayfada ikincinin yalnız biri var
    assert data["updated"].startswith("20")


def test_summary_axis_keeps_days_without_records(client):
    """Tarama bütün gün durduysa o gün eksende sıfırla durur; yoksa komşu günler yan yana görünür."""
    status = {"feeds": [], "gaps": [{"start_utc": "2026-12-15T20:00:00Z", "end_utc": "2026-12-17T21:30:00Z",
                                     "kind": "eksik", "note": ""}]}
    rows = [archive_row(f"2026-12-{day}T10:00:00Z", f"2026-12-{day}T10:00:00Z", "siyaset:secim", "tr", f"Vote {day}", important="1")
            for day in (15, 19)]
    headline_archive.add(pack_sync.default_dir(), pd.DataFrame(rows), status=status)
    periods, counts = _summary(client)
    assert periods == ["2026-12-15", "2026-12-16", "2026-12-17", "2026-12-19"]
    assert counts["siyaset:secim"] == [1, 0, 0, 1]
    assert _summary(client, zone="Asia/Tokyo")[0] == [f"2026-12-{day}" for day in (15, 16, 17, 18, 19)]
    assert _summary(client, period="week")[0] == ["2026-12-14"]


def test_news_from_past_years_does_not_squeeze_the_daily_axis(client):
    """G-1983: 5 yıllık haberler günlük çizimi ezmesin; haftalık çizim ve liste bütün arşivdir."""
    write_archive([*ROWS, archive_row("2022-02-24T12:00:00Z", "", "jeopolitik:catisma", "rusya_ukrayna", "Russia invades Ukraine")])
    assert _summary(client)[0][0] >= "2026-09-18"
    assert _summary(client, period="week")[0][0] == "2022-02-21"
    assert client.get("/api/news/archive").json()["first"] == "2022-02-24"


def test_news_without_a_known_hour_says_so(client):
    """G-1983: eski haberin yalnız günü bilinir; sayfa uydurma saat yazmasın."""
    past = archive_row("2022-02-24T12:00:00Z", "", "jeopolitik:catisma", "rusya_ukrayna", "Russia invades Ukraine")
    write_archive([ROWS[0], past | {"model": headline_archive.PAST}])
    assert [row["day_only"] for row in client.get("/api/news/archive").json()["rows"]] == [False, True]
