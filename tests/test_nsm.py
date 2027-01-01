"""İngiltere şirket bildirimleri (FCA NSM): az istek, izlenen LSE hisseleri, bağlantı sadece ana sayfa."""

import json

import pandas as pd

from vela.data import news, nsm

NAMES = {"ASTRAZENECA": "AZN.L", "3I": "III.L"}


def _hit(i, company, headline, published, type_code="RSP"):
    return {"_source": {"disclosure_id": f"d{i}", "company": company, "headline": headline,
                        "publication_date": published, "type_code": type_code, "download_link": f"NSM/x/{i}.html"}}


def _pages(pages):
    calls = []

    def post(url, body):
        calls.append(body)
        page = pages[body["from"] // nsm.PAGE_SIZE]
        return json.dumps({"hits": {"total": {"value": 99}, "hits": page}}).encode()
    return post, calls


def test_tracked_companies_home_page_link_and_own_key(monkeypatch):
    monkeypatch.setattr(nsm, "PAGE_SIZE", 3)
    page1 = [_hit(1, "ASTRAZENECA PLC", "Transaction in Own Shares", "2026-12-09T20:05:00Z"),
             _hit(2, "AMUNDI ETF", "Net Asset Value(s)", "2026-12-09T20:04:00Z", type_code="NAV"),
             _hit(3, "3i Group plc", "Half-year Report", "2026-12-09T19:00:00.000Z")]
    page2 = [_hit(4, "Unknown Co Ltd", "Holding(s) in Company", "2026-12-09T18:00:00Z"),
             _hit(5, "AstraZeneca PLC", "Eski", "2026-12-08T08:00:00Z")]  # 36 saatten eski: alınmaz, sayfalama durur
    post, calls = _pages([page1, page2, []])
    pauses = []
    items = nsm.read(post, names=NAMES, now=pd.Timestamp("2026-12-09T21:00:00Z"), sleep=pauses.append)
    assert len(calls) == 2 and pauses == [nsm.PAUSE] and calls[0]["sort"] == "publication_date"
    assert [i["title"] for i in items] == ["AZN.L Transaction in Own Shares", "III.L Half-year Report"]
    assert {i["url"] for i in items} == {nsm.LINK} and [i["key"] for i in items] == ["d1", "d3"]
    assert items[1]["published_utc"] == "2026-12-09T19:00:00Z"


def test_name_matching_and_ambiguous_names():
    assert nsm.simple_name("ASTRAZENECA PLC") == nsm.simple_name("AstraZeneca") == "ASTRAZENECA"
    assert nsm.simple_name("3i Group plc") == "3I" and nsm.simple_name("Marks & Spencer Group") == "MARKS SPENCER"
    assert nsm.simple_name("BP p.l.c.") == "BP"
    assert nsm.simple_name("Coca-Cola Europacific Partners (Londra)") == nsm.simple_name("Coca-Cola Europacific Partners plc")
    symbols = pd.DataFrame({"symbol": ["AZN.L", "BP.L", "X1.L", "X2.L", "^FTSE"], "exchange": ["LSE"] * 5,
                            "asset_class": ["hisse", "hisse", "hisse", "hisse", "endeks"],
                            "name": ["AstraZeneca", "BP", "Ortak Ad plc", "Ortak Ad Group", "FTSE 100"]})
    assert nsm.lse_names(symbols) == {"ASTRAZENECA": "AZN.L", "BP": "BP.L"}


def test_rows_sharing_one_link_are_kept_apart_in_the_archive(tmp_path, monkeypatch):
    rows = [{"title": "AZN.L A", "url": nsm.LINK, "published_utc": "2026-12-09T20:05:00Z", "key": "d1"},
            {"title": "AZN.L B", "url": nsm.LINK, "published_utc": "2026-12-09T20:06:00Z", "key": "d2"}]
    monkeypatch.setattr(nsm, "read", lambda: rows)
    path = tmp_path / "h.csv"
    first = news.run(path, fetch=lambda url: b"", now="2026-12-09T21:00:00Z", sources=["nsm"])
    again = news.run(path, fetch=lambda url: b"", now="2026-12-09T22:00:00Z", sources=["nsm"])
    assert first["failed"] == {} and again["failed"] == {}
    assert [r["title"] for r in news.load(path)] == ["AZN.L A", "AZN.L B"]  # ikinci çalışma tekrar eklemez
    source = news.SOURCES["nsm"]
    assert source.kind == "sirket" and not source.default and source.allow_empty


def test_bad_answer_fails():
    try:
        nsm.read(lambda url, body: b'{"hata": 1}', names=NAMES, now=pd.Timestamp("2026-12-09T21:00:00Z"))
    except KeyError:
        pass
    else:
        raise AssertionError("biçimi bozuk cevap kabul edildi")


def test_empty_dates_short_pages_and_london_time(monkeypatch):
    monkeypatch.setattr(nsm, "PAGE_SIZE", 3)
    page1 = [{"_source": {"disclosure_id": "x", "company": "AstraZeneca", "headline": "Tarihsiz",
                          "publication_date": None, "submitted_date": ""}},
             _hit(1, "AstraZeneca PLC", "Kısa sayfa", "2026-07-09T16:31:00")]  # sunucu 3 yerine 2 verdi
    page2 = [_hit(2, "AstraZeneca PLC", "İkinci sayfa", "2026-07-09T12:00:00Z")]
    post, calls = _pages([page1, page2, []])
    items = nsm.read(post, names=NAMES, now=pd.Timestamp("2026-07-09T21:00:00Z"), sleep=lambda s: None)
    assert [i["title"] for i in items] == ["AZN.L Kısa sayfa", "AZN.L İkinci sayfa"] and len(calls) == 3
    assert items[0]["published_utc"] == "2026-07-09T15:31:00Z"  # saat dilimsiz: Londra yaz saati
