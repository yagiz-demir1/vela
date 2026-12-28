"""11.12: Haberler → Başlıklar (`/api/news`): bu bilgisayardaki başlık arşivi süzülerek listelenir; grafikte sembolün
şirket bildirimleri işaret olur. Ağa çıkılmaz."""

import os
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import news
from vela.web import news_api
from vela.web.app import create_app
from vela.web.news_api import matches_symbol

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}

ROWS = [
    {"id": "1", "source": "kap", "title": "THYAO Özel Durum Açıklaması: Yeni uçak siparişi",
     "url": "https://www.kap.org.tr/tr/Bildirim/1", "published_utc": "2026-11-20T07:15:00Z",
     "first_seen_utc": "2026-11-20T07:30:00Z"},
    {"id": "2", "source": "kap", "title": "ASELS Yeni İş İlişkisi", "url": "https://www.kap.org.tr/tr/Bildirim/2",
     "published_utc": "2026-11-21T09:00:00Z", "first_seen_utc": "2026-11-21T09:10:00Z"},
    {"id": "3", "source": "fed", "title": "Federal Reserve issues FOMC statement",
     "url": "https://www.federalreserve.gov/a.htm", "published_utc": "2026-11-19T19:00:00Z",
     "first_seen_utc": "2026-11-19T20:00:00Z"},
    {"id": "4", "source": "tcmb_ppk", "title": "Para Politikası Kurulu Kararı (THYAO geçmez)",
     "url": "https://www.tcmb.gov.tr/b", "published_utc": "", "first_seen_utc": "2026-11-22T11:00:00Z"},
    {"id": "5", "source": "nsm", "title": "AZN.L Result of AGM", "url": "https://data.fca.org.uk/",
     "published_utc": "2026-11-18T12:00:00Z", "first_seen_utc": "2026-11-18T12:05:00Z"},
]


@pytest.fixture
def client(tmp_path):
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    news.save(ROWS, folder / "haberler.csv")
    refreshed = []

    def refresh(path):
        refreshed.append(Path(path))
        return {"new": 3, "total": 8, "failed": {}, "archive": {"status": "indirildi", "new": 2},
                "company": {"status": "okundu"}}

    app = create_app(source=lambda t, s, e: pd.DataFrame(), store_root=tmp_path / "depo",
                     results_db=tmp_path / "s.sqlite", news_refresh=refresh)
    c = TestClient(app, base_url=BASE)
    c.refreshed = refreshed
    return c


def test_symbol_match_uses_company_code_only():
    assert matches_symbol("kap", "THYAO Özel Durum", "THYAO.IS")
    assert matches_symbol("nsm", "AZN.L Result of AGM", "AZN.L")
    assert matches_symbol("sec_edgar", "AAPL 8-K: Results", "AAPL")
    assert not matches_symbol("kap", "THYAOX Bildirim", "THYAO.IS")
    assert not matches_symbol("tcmb_ppk", "THYAO Para Politikası", "THYAO.IS")  # resmi kaynak şirket bildirimi değil
    assert not matches_symbol("kap", "ASELS Yeni İş", "THYAO.IS")


def test_symbol_match_does_not_mix_companies_that_share_a_code_on_two_exchanges():
    """G-1381: gerçek kayıtta MRK.DE (Merck KGaA) seçilince ABD'deki Merck & Co çıkıyordu."""
    for symbol in ("MRK.DE", "DTE.DE", "PRU.L", "BBY.L"):
        code = symbol.split(".")[0]
        assert not matches_symbol("sec_edgar", f"{code} 8-K: Önemli olay", symbol)
        assert matches_symbol("sec_edgar", f"{code} 8-K: Önemli olay", code)
    assert not matches_symbol("kap", "THYAO Özel Durum", "THYAO")
    assert matches_symbol("nsm", "BBY.L Result of AGM", "BBY.L")


def test_list_is_newest_first_with_source_and_kind(client):
    body = client.get("/api/news").json()
    assert [row["id"] for row in body["rows"]] == ["4", "2", "1", "3", "5"]
    first = body["rows"][0]
    assert first["time"] == "2026-11-22T11:00:00Z"  # yayın zamanı yoksa ilk görülme
    assert first["source_title"].startswith("TCMB PPK") and first["kind"] == "resmi"
    assert body["total"] == 5
    assert {"code": "kap", "title": news.SOURCES["kap"].title, "kind": "sirket"} in body["sources"]
    assert body["kinds"]["sirket"]


def test_filters(client):
    ids = lambda **q: [row["id"] for row in client.get("/api/news", params=q).json()["rows"]]  # noqa: E731
    assert ids(kind="sirket") == ["2", "1", "5"]
    assert ids(source="fed") == ["3"]
    assert ids(symbol="THYAO.IS") == ["1"]
    assert ids(q="karar") == ["4"]  # büyük/küçük harf ve Türkçe harf farkı yok
    assert ids(q="fomc") == ["3"]
    assert ids(limit=2) == ["4", "2"]
    assert client.get("/api/news", params={"limit": 2}).json()["total"] == 5


def test_empty_archive_is_not_an_error(tmp_path):
    (Path(os.environ["VELA_NEDENSELLIK_DIR"]) / "haberler.csv").unlink(missing_ok=True)
    app = create_app(source=lambda t, s, e: pd.DataFrame(), store_root=tmp_path / "depo",
                     results_db=tmp_path / "s.sqlite")
    body = TestClient(app, base_url=BASE).get("/api/news").json()
    assert body["rows"] == [] and body["total"] == 0


def test_refresh_needs_own_page_and_returns_note(client):
    assert client.post("/api/news/refresh", headers={"Origin": "https://kotu.example"}).status_code == 403
    body = client.post("/api/news/refresh", headers=OWN).json()
    assert "3 yeni başlık" in body["note"]
    assert client.refreshed and client.refreshed[0].name == "haberler.csv"


@pytest.mark.parametrize("archive, warning", [("anahtar yok", "Okunamayan başlık kaynakları: Avrupa Komisyonu duyuruları"), ("indirildi", None)])
def test_unreadable_source_is_named_without_the_raw_error(tmp_path, archive, warning):
    """G-2102: "ab_komisyon (URLError: <urlopen error [SSL: …" yazıyordu; tablo aynı kaynağa "çalışıyor" derken."""
    summary = {"new": 0, "total": 8, "failed": {"ab_komisyon": "URLError: <urlopen error [SSL]>", "kap": "HTTPError"},
               "archive": {"status": archive, "new": 0}, "company": {"status": "okundu"}}
    app = create_app(source=lambda t, s, e: pd.DataFrame(), store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite",
                     news_refresh=lambda path: summary)
    assert TestClient(app, base_url=BASE).post("/api/news/refresh", headers=OWN).json()["warning"] == warning


def test_list_and_archive_refresh_say_when_the_data_key_is_missing(client, monkeypatch, tmp_path):
    """G-914: anahtar yoksa sayfa neden eksik olduğunu yazabilsin diye cevapta yazar."""
    from vela.data import news_sync, pack_sync

    monkeypatch.delenv(news_sync.TOKEN_NAME, raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))
    own = {"Origin": BASE}
    assert client.get("/api/news").json()["archive_key"] is False
    assert "Ayarlar → Hesap" in client.post("/api/news/archive/refresh", headers=own).json()["error"]
    monkeypatch.setenv(news_sync.TOKEN_NAME, "deneme")
    monkeypatch.setattr(pack_sync, "sync", lambda **_: {"error": ""})
    assert client.get("/api/news").json()["archive_key"] is True
    assert client.post("/api/news/archive/refresh", headers=own).json()["error"] == ""


def test_list_says_when_it_is_stale(client):
    """G-1051."""
    folder = Path(os.environ["VELA_NEDENSELLIK_DIR"])
    assert client.get("/api/news").json()["stale"] is False  # hiç güncellenmemiş: düğme beklenir
    (folder / "haber-durum.json").write_text('{"read_utc": "2026-01-01T00:00:00Z"}', encoding="utf-8")
    assert client.get("/api/news").json()["stale"] is True


def test_day_only_publication_uses_the_first_seen_moment():
    """G-1386: ECB bazı konuşmalarda sadece günü verir; gece yarısı yayımlanmış sayılmaz."""
    row = {"source": "ecb", "title": "Lane: The decision", "url": "https://e.example/1",
           "published_utc": "2026-12-21T00:00:00Z", "first_seen_utc": "2026-12-21T12:34:52Z"}
    shown = news_api._row(row)
    assert shown["time"] == "2026-12-21T12:34:52Z" and shown["time_is_first_seen"]
    timed = {**row, "published_utc": "2026-12-21T09:00:00Z"}
    assert news_api._row(timed)["time"] == "2026-12-21T09:00:00Z" and not news_api._row(timed)["time_is_first_seen"]


def test_option_counts_follow_the_other_filters_and_days_count_every_match(client):
    """G-1991: türün ve kaynağın sayısı kendi seçiminden etkilenmez; günün sayısı sayfaya sığmayanları da kapsar."""
    body = client.get("/api/news", params={"kind": "sirket"}).json()
    assert body["kind_counts"] == {"resmi": 2, "sirket": 3} and "fed" not in body["source_counts"]
    assert client.get("/api/news", params={"source": "fed"}).json()["kind_counts"] == {"resmi": 1}
    whole = client.get("/api/news").json()
    assert sum(whole["days"].values()) == 5
    second = client.get("/api/news", params={"limit": 2, "offset": 2}).json()
    assert [row["id"] for row in second["rows"]] == ["1", "3"] and second["total"] == 5
    late = client.get("/api/news", params={"limit": 1, "zone": "Pacific/Kiritimati"}).json()
    assert list(late["days"]) == ["2026-11-23"]  # 22.11 11:00 UTC orada ertesi gündür
