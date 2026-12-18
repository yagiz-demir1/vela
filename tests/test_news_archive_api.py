"""G-784 (Yağız 18.12: "haber kısmına arşiv ekleyelim ve kodu olan haberlerin içi açılmasın şimdilik ama tarih
sıralamayla orda dursun"): Haberler → Haber arşivi (`/api/news/archive`).

Veri paketindeki haber olay arşivi (`headline_archive`) en yeni başlık üstte listelenir; süzgeçler satırı azaltır;
aynı olayın başlıkları gruplanmaz (her başlık kendi satırı, iç ayrıntı yok). Arşiv yokken neden yazılır. Ağa çıkılmaz.
"""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.causal import headline_archive, headline_log
from vela.data import pack_sync
from vela.web import news_api
from vela.web.app import create_app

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
    data = client.get("/api/news/archive", params={"limit": 2}).json()
    assert len(data["rows"]) == 2 and data["total"] == 5
    older = client.get("/api/news/archive", params={"limit": 2, "offset": 4}).json()["rows"]  # "Daha eski başlıklar"
    assert [row["title"] for row in older] == ["Not yet classified headline"]


def test_archive_sends_only_web_links(client):
    """İnceleme 18.12: akıştan gelen `javascript:` adresi sayfada bağlantı olmaz."""
    bad = archive_row("2026-12-18T08:00:00Z", "2026-12-18T08:00:00Z", "diger", "tr", "Kötü bağlantı")
    write_archive([*ROWS, {**bad, "url": "javascript:alert(1)"}])
    rows = {row["title"]: row["url"] for row in client.get("/api/news/archive").json()["rows"]}
    assert rows["Kötü bağlantı"] == "" and rows["Election held in Germany"].startswith("https://")


def test_archive_missing_says_why(client, monkeypatch):
    data = client.get("/api/news/archive").json()
    assert data["rows"] == [] and data["total"] == 0
    assert data["missing"] == "anahtar"  # anahtar yok: paket hiç inemez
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
