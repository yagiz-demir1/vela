"""Gece BIST mali tabloları (G-373): sabırlı istek, sıra, süre sınırı, eski kaydın korunması."""

import http.client
import json
from datetime import datetime

import pandas as pd
import pytest

from vela.data import finansal_gece as gece
from vela.data import fundamentals_pit as pit

NOW = datetime(2026, 12, 11, 23, 0)


def fake_source(calls, fail=()):
    def source(symbol, first):
        calls.append((symbol, first))
        if symbol in fail:
            raise TimeoutError("cevap yok")
        column = pd.Timestamp("2025-12-31")
        income = pd.DataFrame({column: [10.0, 100.0]}, index=["Net Income", "Total Revenue"])
        return {"income_annual": income, "source": "İş Yatırım"}, []
    return source


def test_patient_fetch_retries_then_answers(monkeypatch):
    tries, waits = [], []

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"ok": true, "value": []}'

    def urlopen(request, timeout):
        tries.append(timeout)
        if len(tries) == 1:
            raise TimeoutError("yavaş")
        if len(tries) == 2:
            raise http.client.IncompleteRead(b"half", 10)
        return Answer()

    monkeypatch.setattr(gece.urllib.request, "urlopen", urlopen)
    assert gece.patient_fetch({"companyCode": "THYAO"}, tries=3, wait=waits.append) == {"ok": True, "value": []}
    assert tries == [gece.TIMEOUT] * 3 and waits == [5, 10]
    tries.clear()
    with pytest.raises(http.client.IncompleteRead):  # son denemenin hatası
        gece.patient_fetch({"companyCode": "THYAO"}, tries=2, wait=waits.append)


def test_source_asks_long_history_first_then_recent_years():
    asked = []

    def fetch(params):
        asked.append(params["year1"])
        return {"ok": True, "value": []}
    source = gece.isyatirim_source(fetch)
    with pytest.raises(LookupError):
        source("THYAO.IS", True)
    assert min(asked) <= datetime.now().year - gece.LONG_YEARS + 1


def test_run_writes_records_and_skips_fresh_symbols(tmp_path):
    path, calls = tmp_path / gece.FILE, []
    summary = gece.run(path, ["THYAO.IS", "ASELS.IS"], source=fake_source(calls), now=NOW)
    assert summary["done"] == ["THYAO.IS", "ASELS.IS"] or sorted(summary["done"]) == ["ASELS.IS", "THYAO.IS"]
    assert all(first for _, first in calls)  # ilk sefer uzun geçmiş
    data = gece.read(path)
    record = data["symbols"]["THYAO.IS"]["records"][0]
    assert record["available"] == "2026-03-22" and record["values"]["net_income"] == 10.0  # yasal son gün
    calls.clear()
    again = gece.run(path, ["THYAO.IS", "ASELS.IS"], source=fake_source(calls), now=NOW)
    assert calls == [] and again["skipped"] == 2


def test_failed_symbol_keeps_old_record_and_others_continue(tmp_path):
    path, calls = tmp_path / gece.FILE, []
    gece.run(path, ["THYAO.IS"], source=fake_source(calls), now=NOW)
    later = datetime(2026, 12, 25)
    summary = gece.run(path, ["THYAO.IS", "BIMAS.IS"], source=fake_source(calls, fail={"THYAO.IS"}), now=later)
    assert [s for s, _ in summary["failed"]] == ["THYAO.IS"] and summary["done"] == ["BIMAS.IS"]
    assert gece.read(path)["symbols"]["THYAO.IS"]["records"]  # eski kayıt duruyor
    assert gece.exit_code(summary) == 0
    assert gece.exit_code({"failed": [("A", "x")], "done": []}) == 1


def test_time_limit_stops_and_new_symbols_go_first(tmp_path):
    path, calls = tmp_path / gece.FILE, []
    gece.run(path, ["THYAO.IS"], source=fake_source(calls), now=NOW)
    ticks = iter([0, 0, 10_000])  # başlangıç, 1. sembol, 2. sembolde süre dolmuş
    calls.clear()
    summary = gece.run(path, ["THYAO.IS", "ASELS.IS", "BIMAS.IS"], source=fake_source(calls),
                       now=datetime(2026, 12, 25), minutes=1, clock=lambda: next(ticks))
    assert calls[0][0] in {"ASELS.IS", "BIMAS.IS"} and calls[0][1]  # kaydı olmayan önce, uzun geçmişle
    assert len(summary["done"]) == 1 and len(summary["left"]) == 2


def test_symbol_removed_from_list_leaves_file_and_only_bist_stocks_are_taken(tmp_path, monkeypatch):
    path, calls = tmp_path / gece.FILE, []
    gece.run(path, ["THYAO.IS", "ASELS.IS"], source=fake_source(calls), now=NOW)
    gece.run(path, ["THYAO.IS"], source=fake_source(calls), now=NOW)
    assert list(gece.read(path)["symbols"]) == ["THYAO.IS"]
    table = pd.DataFrame({"symbol": ["THYAO.IS", "XU100.IS", "AAPL"], "asset_class": ["hisse", "endeks", "hisse"],
                          "indices": [["BIST100"], [], ["SP500"]]})
    assert gece.bist_stocks(table) == ["THYAO.IS"]
    former = table.assign(indices=[[], [], []])
    assert gece.bist_stocks(former) == []  # G-995: endeksten çıkmış hisse gece işini uzatmaz
    assert gece.bist_stocks(former, stored=["THYAO.IS"]) == ["THYAO.IS"]  # birikmiş kaydı silinmez, yenilenir
    from vela.data import symbols

    monkeypatch.setattr(symbols, "DELISTED_BIST", frozenset({"THYAO.IS"}))
    assert gece.bist_stocks(table, stored=["THYAO.IS"]) == []  # G-995: borsadan çıkmış hissenin yeni bilançosu yok


def test_broken_file_reads_as_empty(tmp_path):
    (tmp_path / gece.FILE).write_text("{bozuk", encoding="utf-8")
    assert gece.read(tmp_path / gece.FILE) == {"updated": None, "symbols": {}}
    assert json.loads(json.dumps(gece.read(tmp_path / "yok.json")))["symbols"] == {}
    assert pit.ROWS_VERSION >= 2


# ---------- G-374: program gece dosyasını okur ----------

def prepared_file(symbols=("THYAO.IS",)):
    records = [{"end": "2010-12-31", "kind": "A", "available": "2011-03-22", "basis": "yasal_sure",
                "values": {"net_income": 5.0}}]
    return json.dumps({"updated": "2026-12-11T23:00:00", "symbols": {
        s: {"symbol": s, "records": records, "source": "İş Yatırım", "full": True, "rows": pit.ROWS_VERSION}
        for s in symbols}}).encode()


def test_prepared_downloads_once_and_retries_after_an_hour(tmp_path):
    asked = []

    def get(url, secret):
        asked.append((url, secret))
        return prepared_file()
    item = gece.prepared("THYAO.IS", tmp_path, get=get, secret="anahtar")
    assert item["records"][0]["end"] == "2010-12-31" and asked[0][0] == gece.PREPARED_URL
    assert gece.prepared("THYAO.IS", tmp_path, get=get, secret="anahtar") is not None and len(asked) == 1
    assert gece.prepared("ASELS.IS", tmp_path, get=get, secret="anahtar") is None  # dosyada yok


def test_prepared_without_key_or_on_error(tmp_path, monkeypatch):
    from vela.data import news_sync
    monkeypatch.setattr(news_sync, "token", lambda: None)
    assert gece.prepared("THYAO.IS", tmp_path, get=lambda u, s: prepared_file()) is None  # anahtar yok: istek yok

    def broken(url, secret):
        raise OSError("ağ yok")
    assert gece.prepared("THYAO.IS", tmp_path, get=broken, secret="anahtar") is None
    # hata sonrası bir saat denenmez
    assert gece.prepared("THYAO.IS", tmp_path, get=lambda u, s: prepared_file(), secret="anahtar") is None
    later = datetime.now() + pd.Timedelta(minutes=gece.RETRY_MINUTES + 1)
    assert gece.prepared("THYAO.IS", tmp_path, get=lambda u, s: prepared_file(), secret="anahtar", now=later)


def test_load_uses_prepared_bist_records_without_isyatirim(tmp_path, monkeypatch):
    from vela.data import fundamentals
    monkeypatch.setattr(gece, "prepared", lambda symbol, cache_dir: json.loads(prepared_file())["symbols"][symbol])

    def no_network(*args, **kwargs):
        raise AssertionError("İş Yatırım'a gidilmemeli")
    monkeypatch.setattr(fundamentals, "isyatirim_tables", no_network)
    monkeypatch.setattr(fundamentals, "_yfinance_source", no_network)
    result = pit.load("THYAO.IS", cache_dir=tmp_path)
    assert result["source"] == "İş Yatırım (gece)" and result["records"][0]["end"] == "2010-12-31"
    assert pit.load("THYAO.IS", cache_dir=tmp_path)["records"] == result["records"]  # önbellekten


def test_prepared_records_win_over_short_yahoo_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(gece, "prepared", lambda symbol, cache_dir: json.loads(prepared_file())["symbols"][symbol])
    old = {"symbol": "THYAO.IS", "source": "Yahoo", "full": False, "rows": pit.ROWS_VERSION,
           "updated": "2026-12-01T10:00:00",
           "records": [{"end": "2010-12-31", "kind": "A", "available": "2011-03-22", "basis": "yasal_sure",
                        "values": {"net_income": 4.0}},
                       {"end": "2025-12-31", "kind": "A", "available": "2026-03-22", "basis": "yasal_sure",
                        "values": {"net_income": 9.0}}]}
    (tmp_path / "THYAO.IS_pit.json").write_text(json.dumps(old), encoding="utf-8")
    records = pit.load("THYAO.IS", cache_dir=tmp_path, max_age_days=0)["records"]
    assert [r["values"]["net_income"] for r in records] == [5.0, 9.0]


def test_format_error_alone_is_not_an_outage():
    """13.12: ALBRK.IS (katılım bankası) tablosu tanınmıyor; diğer 99 hisse güncelken iş her gece kırmızıydı."""
    format_only = {"failed": [("ALBRK.IS", "ValueError: İş Yatırım: tablo biçimi tanınmadı.")], "done": []}
    assert gece.exit_code(format_only) == 0  # servis cevap verdi; tek sembolün biçimi sorunu kesinti değil
    outage = {"failed": [("ALBRK.IS", "ValueError: İş Yatırım: tablo biçimi tanınmadı."),
                         ("THYAO.IS", "TimeoutError: timed out")], "done": []}
    assert gece.exit_code(outage) == 1  # bağlantı hatası varsa ve hiçbiri gelmediyse yine kırmızı
