"""KAP şirket bildirimleri başlık kaynağı: tek istek, sadece izlenen BIST hisseleri, sadece başlık/bağlantı/zaman."""

import json

import pandas as pd

from vela.causal import sharp
from vela.data import kap, news

ROWS = [
    {"disclosureIndex": 1500001, "publishDate": "28.11.2026 18:30:05", "stockCodes": "THYAO",
     "subject": "Özel Durum Açıklaması (Genel)", "summary": "Yeni uçak siparişi  hakkında " + "x" * 300},
    {"disclosureIndex": "1500002", "publishDate": "28.11.2026 09:05:00", "stockCodes": "PGSUS, THYAO",
     "subject": "Finansal Rapor", "summary": ""},
    {"disclosureIndex": 1500003, "publishDate": "28.11.2026 10:00:00", "stockCodes": "IZLENMEYEN",
     "subject": "Özel Durum Açıklaması (Genel)", "summary": "alınmaz"},
    {"disclosureIndex": None, "publishDate": "28.11.2026 10:00:00", "stockCodes": "THYAO", "subject": "bozuk"},
    {"disclosureIndex": 1500004, "publishDate": "okunamaz", "stockCodes": "", "subject": "Fon bildirimi"},
]


def _post(calls, rows=ROWS):
    def post(url, body):
        calls.append((url, body))
        return json.dumps(rows).encode()
    return post


def test_one_request_tracked_companies_title_link_and_istanbul_time():
    calls = []
    items = kap.read(_post(calls), tickers=["THYAO", "PGSUS"], today=pd.Timestamp("2026-11-28"))
    assert len(calls) == 1 and calls[0][0] == kap.QUERY_URL
    assert calls[0][1]["fromDate"] == "2026-11-27" and calls[0][1]["toDate"] == "2026-11-28"
    assert [i["url"] for i in items] == ["https://www.kap.org.tr/tr/Bildirim/1500001",
                                         "https://www.kap.org.tr/tr/Bildirim/1500002"]
    first, second = items
    assert first["published_utc"] == "2026-11-28T15:30:05Z"  # İstanbul UTC+3
    assert first["title"].startswith("THYAO Özel Durum Açıklaması (Genel): Yeni uçak siparişi hakkında")
    assert len(first["title"]) < 200 and first["title"].endswith("…")
    assert second["title"] == "PGSUS Finansal Rapor"  # izlenen ilk sembol


def test_iso_times_and_empty_weekend_is_not_a_failure(tmp_path, monkeypatch):
    assert kap.published_utc("2026-11-28T18:30:05.123") == "2026-11-28T15:30:05Z"
    assert kap.published_utc("2026-11-28T15:30:05Z") == "2026-11-28T15:30:05Z"
    assert kap.published_utc("2026-11-28T18:30:05+03:00") == "2026-11-28T15:30:05Z"
    assert kap.published_utc("bilinmiyor") == ""
    monkeypatch.setattr(kap, "default_post", lambda url, body: b"[]")
    monkeypatch.setattr(kap, "bist_tickers", lambda symbols: ["THYAO"])
    summary = news.run(tmp_path / "h.csv", fetch=lambda url: b"", now="2026-11-29T10:00:00Z", sources=["kap"])
    assert summary["failed"] == {} and news.exit_code(summary) == 0


def test_bist_tickers_and_bad_answer():
    symbols = pd.DataFrame({"symbol": ["THYAO.IS", "XU100.IS", "AAPL"], "exchange": ["BIST", "BIST", "NASDAQ"],
                            "asset_class": ["hisse", "endeks", "hisse"]})
    assert kap.bist_tickers(symbols) == ["THYAO"]
    # G-995: endekslerden çıkmış hisse katalogda durur ama haber akışına girmez
    listed = pd.DataFrame({"symbol": ["THYAO.IS", "ESKI.IS"], "exchange": "BIST", "asset_class": "hisse",
                           "indices": [["BIST100"], []]})
    assert kap.bist_tickers(listed) == ["THYAO"]
    try:
        kap.read(lambda url, body: b'{"hata": 1}', tickers=["THYAO"], today=pd.Timestamp("2026-11-28"))
    except ValueError as error:
        assert "liste" in str(error)
    else:
        raise AssertionError("liste olmayan cevap kabul edildi")


def test_kap_source_is_registered_rare_and_company_kind(monkeypatch):
    source = news.SOURCES["kap"]
    assert source.kind == "sirket" and source.default is False and "kap" not in news.default_sources()
    monkeypatch.setattr(kap, "read", lambda: [{"title": "THYAO Finansal Rapor", "url": "https://www.kap.org.tr/tr/Bildirim/9",
                                               "published_utc": "2026-11-28T06:05:00Z", "extra": "atılır"}])
    assert source.read(lambda url: b"") == [{"title": "THYAO Finansal Rapor", "url": "https://www.kap.org.tr/tr/Bildirim/9",
                                             "published_utc": "2026-11-28T06:05:00Z"}]


def test_kap_headline_is_a_candidate_only_for_its_own_stock():
    rows = [{"id": "k1", "source": "kap", "title": "THYAO Özel Durum Açıklaması (Genel): sipariş",
             "url": "https://www.kap.org.tr/tr/Bildirim/1", "published_utc": "2026-11-28T10:00:00Z",
             "first_seen_utc": "2026-11-28T10:05:00Z"}]
    start, end = pd.Timestamp("2026-11-27T15:00Z"), pd.Timestamp("2026-11-28T15:00Z")
    assert [h["id"] for h in sharp.candidate_headlines(rows, start, end, column="close:THYAO.IS")] == ["k1"]
    assert sharp.candidate_headlines(rows, start, end, column="close:PGSUS.IS") == []
    assert sharp.candidate_headlines(rows, start, end, column="close:XU100.IS") == []
    # aynı harfli ABD sembolü: KAP başlığı ona aday olmaz; SEC başlığı da ".IS" sütununa olmaz
    assert sharp.candidate_headlines(rows, start, end, column="close:THYAO") == []
    sec = [{**rows[0], "id": "s1", "source": "sec_edgar", "title": "THYAO 8-K: Önemli olay"}]
    assert sharp.candidate_headlines(sec, start, end, column="close:THYAO.IS") == []
    assert [h["id"] for h in sharp.candidate_headlines(sec, start, end, column="close:THYAO")] == ["s1"]
