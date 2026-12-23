"""G-167: "Başlıkları güncelle" gizli arşivi (vela-veri) ve KAP/NSM'yi okur. Ağa çıkılmaz."""

import json

import pytest

from vela.data import kap, news, news_sync, nsm

NOW = "2026-12-11T03:00:00Z"
HEADER = ",".join(news.COLUMNS)


def _row(source, url, title="Başlık", published="2026-12-10T09:00:00Z", seen="2026-12-10T09:41:00Z", key=None):
    return {"id": news.row_id(source, key or url), "source": source, "title": title, "url": url,
            "published_utc": published, "first_seen_utc": seen}


def _csv(rows):
    lines = [HEADER] + [",".join(f'"{row[c]}"' for c in news.COLUMNS) for row in rows]
    return "\n".join(lines) + "\n"


REMOTE = [_row("kap", "https://www.kap.org.tr/tr/Bildirim/1", "THYAO Özel Durum: yeni uçak"),
          _row("nsm", "https://data.fca.org.uk/", "SHEL Result of AGM", key="NI-1"),
          _row("fed", "https://www.federalreserve.gov/a.htm", "FOMC statement", seen="2026-12-08T18:41:00Z")]


@pytest.fixture
def offline(monkeypatch, tmp_path):
    """Gerçek istek atılmaz: RSS, KAP, NSM ve arşiv indirmesi sahte."""
    calls = {"kap": 0, "nsm": 0, "get": []}

    def kap_post(url, body):
        calls["kap"] += 1
        return json.dumps([{"disclosureIndex": 7, "stockCodes": "THYAO", "subject": "Özel Durum",
                            "summary": "Doğrudan okunan", "publishDate": "11.12.2026 05:30:00"}])

    def nsm_post(url, body):
        calls["nsm"] += 1
        return json.dumps({"hits": {"hits": []}})

    monkeypatch.setattr(kap, "default_post", kap_post)
    monkeypatch.setattr(nsm, "default_post", nsm_post)
    monkeypatch.setattr(kap, "bist_tickers", lambda symbols: ["THYAO"])
    monkeypatch.setattr(nsm, "lse_names", lambda symbols: {})
    monkeypatch.delenv(news_sync.TOKEN_NAME, raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "anahtarlar.env"))
    return calls


def rss(url):
    return "<rss><channel><item><title>Fed haberi</title><link>https://www.federalreserve.gov/a.htm</link>" \
           "</item></channel></rss>"


def test_archive_rows_are_added_with_their_own_first_seen(offline, tmp_path):
    path = tmp_path / "haberler.csv"
    news.save([_row("ecb", "https://www.ecb.europa.eu/x.html", seen="2026-12-09T10:00:00Z")], path)

    def get(url, token):
        offline["get"].append((url, token))
        return _csv(REMOTE).encode()

    summary = news_sync.refresh(path, fetch=rss, get=get, secret="gizli", now=NOW)
    rows = {row["id"]: row for row in news.load(path)}
    assert summary["archive"] == {"status": "indirildi", "new": 3}
    assert offline["get"] == [(news_sync.ARCHIVE_URL, "gizli")]
    for remote in REMOTE:  # arşivdeki "ilk görülme" korunur: o gün ne biliniyordu sorusu buna dayanır
        assert rows[remote["id"]]["first_seen_utc"] == remote["first_seen_utc"]
    assert {row["source"] for row in rows.values()} >= {"kap", "nsm", "fed", "ecb"}
    # aynı Fed başlığı RSS'ten de geldi: tekrar eklenmez, arşivdeki erken zaman kalır
    assert sum(1 for row in rows.values() if row["source"] == "fed") == 1


def test_direct_read_includes_kap_and_nsm_once_per_cooldown(offline, tmp_path):
    path = tmp_path / "haberler.csv"
    first = news_sync.refresh(path, fetch=rss, get=None, secret=None, now=NOW)
    assert first["archive"]["status"] == "anahtar yok"
    assert offline["kap"] == 1 and offline["nsm"] == 1 and first["company"]["status"] == "okundu"
    assert any(r["source"] == "kap" and r["title"].startswith("THYAO") for r in news.load(path))
    again = news_sync.refresh(path, fetch=rss, get=None, secret=None, now="2026-12-11T03:20:00Z")
    assert offline["kap"] == 1 and again["company"]["status"] == "bekliyor"  # KAP sık sorguyu engelliyor
    later = news_sync.refresh(path, fetch=rss, get=None, secret=None, now="2026-12-11T03:31:00Z")
    assert offline["kap"] == 2 and later["company"]["status"] == "okundu"


def test_bad_or_future_archive_rows_are_skipped(offline, tmp_path):
    path = tmp_path / "haberler.csv"
    future = _row("kap", "https://www.kap.org.tr/tr/Bildirim/9", seen="2026-12-12T00:00:00Z")  # ileriye bakma yok
    bad_url = _row("fed", "javascript:alert(1)")
    bad_id = {**_row("boe", "https://www.bankofengland.co.uk/a"), "id": "x"}
    long_title = _row("boj", "https://www.boj.or.jp/a", title="A" * 2000)
    text = _csv([future, bad_url, bad_id, long_title, REMOTE[0]])
    summary = news_sync.refresh(path, fetch=rss, get=lambda url, token: text, secret="t", now=NOW)
    rows = news.load(path)
    assert summary["archive"]["new"] == 2
    assert future["id"] not in {r["id"] for r in rows}
    assert all(r["url"].startswith("https://") for r in rows)
    assert max(len(r["title"]) for r in rows) <= news.MAX_TITLE


def test_archive_failure_is_reported_and_direct_read_still_runs(offline, tmp_path):
    path = tmp_path / "haberler.csv"

    def get(url, token):
        raise OSError("HTTP 401")

    summary = news_sync.refresh(path, fetch=rss, get=get, secret="eski", now=NOW)
    assert summary["archive"]["status"] == "hata" and "401" in summary["archive"]["error"]
    assert offline["kap"] == 1 and any(r["source"] == "fed" for r in news.load(path))


def test_wrong_header_is_an_error(offline, tmp_path):
    summary = news_sync.refresh(tmp_path / "h.csv", fetch=rss, get=lambda u, t: "a,b\n1,2\n", secret="t", now=NOW)
    assert summary["archive"]["status"] == "hata"


def test_token_comes_from_env_or_key_file(offline, tmp_path, monkeypatch):
    assert news_sync.token() is None
    (tmp_path / "anahtarlar.env").write_text(f"{news_sync.TOKEN_NAME}=dosyadan\n", encoding="utf-8")
    assert news_sync.token() == "dosyadan"
    monkeypatch.setenv(news_sync.TOKEN_NAME, "ortamdan")
    assert news_sync.token() == "ortamdan"


def test_note_is_plain_turkish(offline, tmp_path):
    summary = news_sync.refresh(tmp_path / "h.csv", fetch=rss, get=None, secret=None, now=NOW)
    note = news_sync.note(summary)
    assert "yeni başlık" in note and "giriş yapılmadı" in note and "KAP" in note


def test_failed_company_read_is_not_reported_as_read(offline, tmp_path, monkeypatch):
    def blocked(url, body):
        raise OSError("HTTP 429")

    monkeypatch.setattr(kap, "default_post", blocked)
    summary = news_sync.refresh(tmp_path / "h.csv", fetch=rss, get=None, secret=None, now=NOW)
    assert summary["company"] == {"status": "hata", "failed": ["kap"]}
    assert "okunamadı: KAP" in news_sync.note(summary) and "KAP ve NSM okundu" not in news_sync.note(summary)


def test_odd_state_file_and_clock_moved_back(offline, tmp_path):
    path = tmp_path / "h.csv"
    (tmp_path / news_sync.STATE_FILE).write_text("[]", encoding="utf-8")
    assert news_sync.refresh(path, fetch=rss, get=None, secret=None, now=NOW)["company"]["status"] == "okundu"
    (tmp_path / news_sync.STATE_FILE).write_text('{"company_read_utc": "2026-12-12T03:00:00Z"}', encoding="utf-8")
    assert news_sync.refresh(path, fetch=rss, get=None, secret=None, now=NOW)["company"]["status"] == "okundu"
    assert offline["kap"] == 2


def test_list_refreshed_long_ago_is_stale_and_a_never_refreshed_one_is_not(offline, tmp_path):
    """G-1051: Başlıklar sayfası açılınca eskiyen liste kendiliğinden güncellenir; hiç güncellenmemiş liste
    düğmeyi bekler."""
    path = tmp_path / "haberler.csv"
    at = lambda stamp: news_sync.stale(path, now=stamp)  # noqa: E731
    assert at("2026-12-11T12:00:00Z") is False
    news_sync.refresh(path, fetch=rss, get=None, secret=None, now=NOW)  # NOW = 2026-12-11T03:00:00Z
    assert at("2026-12-11T06:00:00Z") is False and at("2026-12-11T07:00:00Z") is True
    news_sync.refresh(path, fetch=rss, get=None, secret=None, now="2026-12-11T03:10:00Z")  # KAP beklemede de sayılır
    assert at("2026-12-11T07:05:00Z") is False and at("2026-12-11T07:10:00Z") is True
    (tmp_path / news_sync.STATE_FILE).write_text('{"company_read_utc": "2026-12-11T01:00:00Z"}', encoding="utf-8")
    assert at("2026-12-11T06:00:00Z") is True  # eski biçimli durum dosyası


def test_a_refresh_that_reads_no_source_leaves_the_list_stale(offline, tmp_path, monkeypatch):
    """G-1051: bağlantı yokken yapılan güncelleme listeyi taze saymaz; sayfa yeniden açılınca yine denenir."""

    def down(*args):
        raise OSError("bağlantı yok")

    monkeypatch.setattr(kap, "default_post", down)
    monkeypatch.setattr(nsm, "default_post", down)
    path = tmp_path / "haberler.csv"
    news_sync.refresh(path, fetch=rss, get=None, secret=None, now=NOW)
    news_sync.refresh(path, fetch=down, get=None, secret=None, now="2026-12-11T09:00:00Z")
    assert news_sync.stale(path, now="2026-12-11T09:05:00Z") is True
    (tmp_path / news_sync.STATE_FILE).write_text('{"company_read_utc": "2026-12-11T01:00:00Z"}', encoding="utf-8")
    news_sync.refresh(path, fetch=down, get=None, secret=None, now="2026-12-11T09:00:00Z")  # eski biçimli durum dosyası
    assert news_sync.stale(path, now="2026-12-11T09:05:00Z") is True


def test_corrected_sec_time_in_the_archive_reaches_this_computer(offline, tmp_path):
    """G-1053: bu bilgisayardaki eski (yanlış saatli) SEC satırı arşivdeki düzeltilmiş zamanı alır; başka satır değişmez."""
    path = tmp_path / "haberler.csv"
    wrong = _row("sec_edgar", "https://sec/1", published="2026-12-10T14:00:00Z")
    fed = _row("ecb", "https://www.ecb.europa.eu/x.html", published="2026-12-10T08:00:00Z")
    news.save([wrong, fed], path)
    remote = [{**wrong, "published_utc": "2026-12-10T09:00:00Z"}, {**fed, "published_utc": "2026-12-10T07:00:00Z"}]
    summary = news_sync.refresh(path, fetch=rss, get=lambda url, token: _csv(remote).encode(), secret="gizli", now=NOW)
    rows = {row["id"]: row for row in news.load(path)}
    assert rows[wrong["id"]]["published_utc"] == "2026-12-10T09:00:00Z"
    assert rows[fed["id"]]["published_utc"] == "2026-12-10T08:00:00Z"
    assert summary["archive"] == {"status": "indirildi", "new": 0}
    # eski kodla yazılmış (ileri) zaman taşıyan arşiv kopyası düzelmiş zamanı geri bozmaz
    news_sync.refresh(path, fetch=rss, get=lambda url, token: _csv([wrong]).encode(), secret="gizli", now=NOW)
    assert {row["id"]: row for row in news.load(path)}[wrong["id"]]["published_utc"] == "2026-12-10T09:00:00Z"
