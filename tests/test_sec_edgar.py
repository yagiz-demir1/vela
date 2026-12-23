"""ABD şirket bildirimleri (SEC EDGAR) başlık kaynağı: 8-K, 10-Q, 10-K, 6-K. Sadece başlık, bağlantı, zaman."""

import json

import pandas as pd
import pytest

from vela.data import news, sec_edgar

TICKERS = {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
           "1": {"cik_str": 937966, "ticker": "ASML", "title": "ASML HOLDING NV"},
           "2": {"cik_str": 1067983, "ticker": "BRK-B", "title": "BERKSHIRE HATHAWAY INC"}}


def _submissions(rows):
    keys = ("accessionNumber", "filingDate", "acceptanceDateTime", "form", "items", "primaryDocument")
    return {"cik": "320193", "name": "Apple Inc.",
            "filings": {"recent": {key: [row[i] for row in rows] for i, key in enumerate(keys)}}}


APPLE = _submissions([
    ("0000320193-26-000101", "2026-11-28", "2026-11-28T16:30:05.000Z", "8-K", "2.02,9.01", "aapl-8k.htm"),
    ("0000320193-26-000100", "2026-11-27", "2026-11-27T08:00:00.000Z", "4", "", "form4.xml"),  # içeriden işlem: alınmaz
    ("0000320193-26-000090", "2026-11-01", "2026-11-01T18:04:39.000Z", "10-Q", "", "aapl-10q.htm"),
    ("0000320193-26-000050", "2026-09-01", "2026-09-01T16:00:00.000Z", "8-K", "5.02", "old.htm"),  # 30 günden eski
])
ASML = _submissions([("0000937966-26-000012", "2026-11-30", "2026-11-30T07:05:00.000Z", "6-K", "", "asml-6k.htm")])


def _fetch(calls):
    pages = {sec_edgar.TICKERS_URL: TICKERS,
             sec_edgar.SUBMISSIONS_URL.format(cik=320193): APPLE,
             sec_edgar.SUBMISSIONS_URL.format(cik=937966): ASML}

    def fetch(url):
        calls.append(url)
        if url not in pages:
            raise OSError("404")
        return json.dumps(pages[url]).encode()

    return fetch


def test_reads_recent_material_filings_of_followed_companies():
    calls = []
    items = sec_edgar.read(_fetch(calls), tickers=["AAPL", "ASML", "YOKBOYLE"], today=pd.Timestamp("2026-12-01"))
    titles = [item["title"] for item in items]
    assert titles == ["AAPL 8-K: Faaliyet sonuçları (2.02); Mali tablolar ve ekler (9.01)",
                      "AAPL 10-Q: Çeyrek raporu", "ASML 6-K: Yabancı şirket duyurusu"]
    assert items[0]["url"] == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000101/aapl-8k.htm"
    # G-1053: SEC'in kabul zamanı gerçekten UTC'dir (sondaki "Z"): New York saati sayılınca başlık 4–5 saat ileri kayıyordu
    assert items[0]["published_utc"] == "2026-11-28T16:30:05Z"
    assert set(items[0]) == {"title", "url", "published_utc"}  # metin yok
    assert sum(url == sec_edgar.TICKERS_URL for url in calls) == 1  # şirket listesi bir kez
    assert not any("YOKBOYLE" in url for url in calls)  # SEC'te karşılığı olmayan sembol sorulmaz


def test_most_companies_failing_is_an_error_but_one_is_not():
    with pytest.raises(RuntimeError):
        sec_edgar.read(_fetch([]), tickers=["AAPL", "BRK-B"], today=pd.Timestamp("2026-12-01"))  # 1/2 düştü
    items = sec_edgar.read(_fetch([]), tickers=["AAPL", "ASML", "BRK-B"], today=pd.Timestamp("2026-12-01"))
    assert len(items) == 3  # 1/3 düştü: diğerleri yine gelir


def test_followed_companies_are_us_stocks_in_the_symbol_file():
    symbols = pd.DataFrame({"symbol": ["AAPL", "THYAO.IS", "^NDX", "BRK-B", "SAP.DE"],
                            "exchange": ["NASDAQ", "BIST", "NASDAQ", "NYSE", "XETRA"],
                            "asset_class": ["hisse", "hisse", "endeks", "hisse", "hisse"]})
    assert sec_edgar.us_tickers(symbols) == ["AAPL", "BRK-B"]


def test_user_agent_needs_a_contact_address(monkeypatch):
    """SEC kuralı: istekte ad ve iletişim e-postası. Tanımlı değilse istek hiç atılmaz, açık hata verilir."""
    monkeypatch.delenv(sec_edgar.ENV_AGENT, raising=False)
    with pytest.raises(RuntimeError, match=sec_edgar.ENV_AGENT):
        sec_edgar.user_agent()
    monkeypatch.setenv(sec_edgar.ENV_AGENT, "Vela arastirma vela@example.com")
    assert sec_edgar.user_agent() == "Vela arastirma vela@example.com"


def test_requests_are_spaced_to_stay_under_the_sec_limit(monkeypatch):
    clock = {"now": 0.0}
    slept = []
    monkeypatch.setattr(sec_edgar.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(sec_edgar.time, "sleep", lambda s: (slept.append(s), clock.__setitem__("now", clock["now"] + s)))
    gate = sec_edgar.Throttle(per_second=5)
    for _ in range(3):
        gate.wait()
    assert slept == pytest.approx([0.2, 0.2])


def test_edgar_is_a_registered_company_source_but_not_run_by_default(tmp_path):
    source = news.SOURCES["sec_edgar"]
    assert source.kind == "sirket" and source.reader is not None and source.default is False
    assert "sec_edgar" not in news.default_sources()
    assert all(news.SOURCES[code].kind == "resmi" for code in news.default_sources())


def test_company_filings_are_candidates_only_for_that_companys_own_moves():
    """170 şirketin bildirimi her endeks hareketine aday olmasın: şirket bildirimi sadece kendi hissesinin hareketinde."""
    from vela.causal import sharp

    rows = [{"id": "a", "source": "sec_edgar", "title": "AAPL 8-K: Faaliyet sonuçları (2.02)", "url": "https://sec/1",
             "published_utc": "2026-12-09T05:15:00Z", "first_seen_utc": "2026-12-09T06:00:00Z"},
            {"id": "b", "source": "fed", "title": "FOMC", "url": "https://fed/1",
             "published_utc": "2026-12-09T06:00:00Z", "first_seen_utc": "2026-12-09T06:00:00Z"}]
    start, end = pd.Timestamp("2026-12-08T15:00Z"), pd.Timestamp("2026-12-09T15:00Z")
    assert [h["id"] for h in sharp.candidate_headlines(rows, start, end, column="close:AAPL")] == ["a", "b"]
    assert [h["id"] for h in sharp.candidate_headlines(rows, start, end, column="close:^GSPC")] == ["b"]
    assert [h["id"] for h in sharp.candidate_headlines(rows, start, end)] == ["a", "b"]  # sütun verilmezse süzme yok


def test_wrongly_timed_rows_older_than_the_lookback_are_read_again_for_a_while():
    """G-1053: 30 günü dolan eski satırlar da düzelsin diye, belirli bir tarihe kadar ilk okunan bildirimlere dönülür."""
    def days(today):
        items = sec_edgar.read(_fetch([]), tickers=["AAPL"], today=pd.Timestamp(today))
        return [item["published_utc"][:10] for item in items]

    assert days("2027-01-10") == ["2026-11-28"]  # 30 günden eski ama ilk okumadan (22.11 sonrası): yeniden okunur
    assert days("2027-01-23") == []  # süre bitti: yine sadece son 30 gün
