"""Veri paketi 3. parça (G-622): ABD ve diğer piyasaların mali tabloları gece hazırlanır, program önce onları okur."""

import gzip
import hashlib
import json
from datetime import datetime
from urllib.error import HTTPError

import pandas as pd
import pytest

from vela.data import finansal_gece as gece
from vela.data import fundamentals, pack_sync, sec_financials
from vela.data import fundamentals_pit as pit

NOW = datetime(2026, 12, 12, 1, 30)


def table():
    return pd.DataFrame({
        "symbol": ["THYAO.IS", "AAPL", "JPM", "BP.L", "7203.T", "XU100.IS", "GC=F"],
        "asset_class": ["hisse", "hisse", "hisse", "hisse", "hisse", "endeks", "emtia"],
        "exchange": ["BIST", "NASDAQ", "NYSE", "LSE", "TSE", "BIST", "COMEX"]})


def test_markets_split_stocks_into_bist_us_and_others():
    assert gece.market_stocks(table(), "bist") == ["THYAO.IS"]
    assert gece.market_stocks(table(), "abd") == ["AAPL", "JPM"]
    assert gece.market_stocks(table(), "diger") == ["BP.L", "7203.T"]


def sec_like(calls, source="SEC"):
    def fetch(symbol, first):
        calls.append((symbol, first))
        column = pd.Timestamp("2025-12-31")
        income = pd.DataFrame({column: [10.0, 100.0]}, index=["Net Income", "Total Revenue"])
        return {"income_annual": income, "source": source}, []
    return fetch


def test_run_for_other_markets_accepts_any_source_and_writes_gzip(tmp_path):
    path = tmp_path / gece.market_file("abd")
    summary = gece.run(path, ["AAPL", "JPM"], source=sec_like([], "Yahoo"), now=NOW, expected_source=None)
    assert summary["done"] == ["AAPL", "JPM"] and summary["failed"] == []
    assert path.name == "finansal-abd.json.gz"
    data = json.loads(gzip.decompress(path.read_bytes()))
    assert sorted(data["symbols"]) == ["AAPL", "JPM"]
    assert gece.read(path)["symbols"]["AAPL"]["records"][0]["values"]["net_income"] == 10.0


def test_same_content_gives_same_bytes_and_manifest_lists_sha256(tmp_path):
    path = tmp_path / gece.market_file("diger")
    gece.run(path, ["BP.L"], source=sec_like([], "Yahoo"), now=NOW, expected_source=None)
    first = path.read_bytes()
    gece.run(path, ["BP.L"], source=sec_like([], "Yahoo"), now=NOW, expected_source=None)  # taze: atlanır
    assert path.read_bytes() == first
    manifest = gece.write_manifest(path, "diger", NOW)
    stored = json.loads((tmp_path / "finansal-diger-icerik.json").read_text(encoding="utf-8"))
    assert stored == manifest and manifest["symbols"] == 1 and manifest["date"] == "2026-12-12"
    assert manifest["files"]["finansal-diger.json.gz"]["sha256"] == hashlib.sha256(first).hexdigest()


def test_main_for_us_uses_the_program_source_and_writes_the_manifest(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(pit, "_default_source", sec_like(calls))
    monkeypatch.setattr("vela.data.symbols.load_symbols", lambda *args, **kwargs: table())
    code = gece.main(["--dir", str(tmp_path), "--piyasa", "abd", "--dakika", "5"])
    assert code == 0
    assert [symbol for symbol, _ in calls] == ["AAPL", "JPM"]
    assert (tmp_path / "finansal-abd-icerik.json").is_file()
    assert gece.read(tmp_path / "finansal-abd.json.gz")["symbols"]["JPM"]["source"] == "SEC"


def prepared_pack(folder, market, symbol, source):
    path = folder / gece.market_file(market)
    gece.run(path, [symbol], source=sec_like([], source), now=NOW, expected_source=None)
    gece.write_manifest(path, market, NOW)


@pytest.fixture
def offline(monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("kaynağa gidilmemeli")
    monkeypatch.setattr(pit, "_default_source", no_network)
    monkeypatch.setattr(fundamentals, "_yfinance_source", no_network)


def test_load_reads_prepared_us_records_from_the_pack(tmp_path, offline):
    prepared_pack(pack_sync.default_dir(), "abd", "AAPL", "SEC")
    result = pit.load("AAPL", cache_dir=tmp_path / "onbellek")
    assert result["source"] == "SEC (gece)" and result["full"] is True
    assert result["records"][0]["values"]["revenue"] == 100.0
    assert pit.load("AAPL", cache_dir=tmp_path / "onbellek")["records"] == result["records"]  # önbellekten


def test_load_reads_prepared_other_market_records_from_the_pack(tmp_path, offline):
    prepared_pack(pack_sync.default_dir(), "diger", "BP.L", "Yahoo")
    result = pit.load("BP.L", cache_dir=tmp_path / "onbellek")
    assert result["source"] == "Yahoo (gece)"
    assert result["records"][0]["values"]["net_income"] == 10.0


def test_symbol_missing_from_the_pack_uses_the_old_way(tmp_path, monkeypatch):
    prepared_pack(pack_sync.default_dir(), "abd", "AAPL", "SEC")
    calls = []
    monkeypatch.setattr(pit, "_default_source", sec_like(calls, "Yahoo"))
    pit.load("JPM", cache_dir=tmp_path / "onbellek")
    assert calls == [("JPM", True)]


def test_sync_downloads_financial_files_with_their_own_manifest(tmp_path):
    from test_pack_sync import NOW as SYNC_NOW, Remote, adjusted

    remote = Remote(tmp_path / "uzak")
    remote.publish({"AAA": adjusted("2026-01-01", "2026-12-08")}, "2026-12-08")
    prepared_pack(remote.root, "abd", "AAPL", "SEC")
    local = tmp_path / "paket"
    state = pack_sync.sync(local, get=remote, secret="anahtar", now=SYNC_NOW)
    assert state["error"] == ""
    assert (local / "finansal-abd.json.gz").read_bytes() == (remote.root / "finansal-abd.json.gz").read_bytes()
    assert pack_sync.financials("AAPL", "abd", local)["source"] == "SEC"
    assert pack_sync.financials("JPM", "abd", local) is None


# ---------- G-942: kısa Yahoo kaydından SEC'in uzun geçmişine geçiş ----------

def record(end, kind="Q", available="2026-11-03", **values):
    return {"end": end, "kind": kind, "available": available, "basis": "aciklama", "values": values}


SHORT = {"symbol": "AAPL", "source": "Yahoo", "full": True, "rows": pit.ROWS_VERSION,
         "updated": "2026-12-11T10:00:00", "currency": {},
         "records": [record("2026-09-30", net_income=1.0, cash=7.0), record("2026-12-31", net_income=3.0)]}
LONG = [record("2010-09-25", available="2010-10-27", net_income=0.5),
        record("2026-09-26", available="2026-10-30", net_income=2.0, cash=None)]
# SEC 52/53 haftalık yılın gerçek gününü (26 Eylül), Yahoo ay sonunu yazar: aynı çeyrek iki kez durmamalı.
JOINED = [("2010-09-25", 0.5), ("2026-09-26", 2.0), ("2026-12-31", 3.0)]


def points(records):
    return [(r["end"], r["values"]["net_income"]) for r in records]


def test_nightly_asks_sec_again_once_contact_is_set(tmp_path, monkeypatch):
    """SEC iletişim bilgisi yokken yazılan Yahoo kaydı "uzun" sayılıyordu: bilgi eklenince de atlanıyordu."""
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.setenv("VELA_SEC_KULLANICI", "Vela arastirma vela@example.com")
    path = tmp_path / gece.market_file("abd")
    path.write_bytes(gzip.compress(json.dumps({"updated": None, "symbols": {"AAPL": SHORT}}).encode()))
    asked = []

    def source(symbol, first):
        asked.append(first)
        return {"records": json.loads(json.dumps(LONG)), "source": "SEC", "info": {},
                "sec_version": sec_financials.RECORDS_VERSION}, []

    assert gece.run(path, ["AAPL"], source=source, now=NOW, expected_source=None)["done"] == ["AAPL"]
    stored = gece.read(path)["symbols"]["AAPL"]
    assert asked == [True] and stored["source"] == "SEC" and points(stored["records"]) == JOINED
    assert stored["records"][1]["values"]["cash"] == 7.0  # SEC'te boş kalem Yahoo'dan dolar
    assert gece.run(path, ["AAPL"], source=source, now=NOW, expected_source=None)["skipped"] == 1


def test_nightly_still_skips_yahoo_records_without_contact(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.delenv("VELA_SEC_KULLANICI", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    path = tmp_path / gece.market_file("abd")
    path.write_bytes(gzip.compress(json.dumps({"updated": None, "symbols": {"AAPL": SHORT}}).encode()))
    assert gece.run(path, ["AAPL"], source=sec_like([]), now=NOW, expected_source=None)["skipped"] == 1


def test_program_replaces_cached_yahoo_with_prepared_sec(tmp_path, monkeypatch):
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.setattr(pack_sync, "financials", lambda symbol, market: {
        "records": json.loads(json.dumps(LONG)), "source": "SEC", "full": True, "rows": pit.ROWS_VERSION})
    (tmp_path / "AAPL_pit.json").write_text(json.dumps({**SHORT, "source": "Yahoo (gece)"}), encoding="utf-8")
    result = pit.load("AAPL", cache_dir=tmp_path, max_age_days=0)
    assert result["source"] == "SEC (gece)" and points(result["records"]) == JOINED


def test_one_yahoo_fallback_does_not_reopen_long_history(tmp_path):
    """Uzun geçmişi olan kayıt bir kez Yahoo'ya düşünce ilk görülen rakamlar sonradan düzeltilenlerle değişmemeli."""
    values = iter([("İş Yatırım", 1.0), ("Yahoo", 1.5), ("İş Yatırım", 2.0)])
    asked = []

    def source(symbol, first):
        asked.append(first)
        name, value = next(values)
        return {"records": [record("2025-12-31", net_income=value)], "source": name, "info": {}}, []

    for _ in range(3):
        result = pit.load("THYAO.IS", cache_dir=tmp_path, source=source, max_age_days=0)
    assert asked == [True, False, False] and points(result["records"]) == [("2025-12-31", 1.0)]


def test_merge_joins_quarters_already_doubled_in_the_old_record():
    old = [record("2026-09-26", net_income=2.0, cash=None), record("2026-09-30", net_income=1.0, cash=7.0)]
    merged = pit.merge_records(old, [])
    assert points(merged) == [("2026-09-26", 2.0)] and merged[0]["values"]["cash"] == 7.0


@pytest.mark.parametrize("error, skipped", [
    (LookupError("us-gaap yok"), 1), (HTTPError("u", 404, "yok", None, None), 1),
    (TimeoutError("timed out"), 0), (HTTPError("u", 503, "meşgul", None, None), 0)])
def test_company_without_sec_tables_is_not_asked_every_night(tmp_path, monkeypatch, error, skipped):
    """SEC'te tablosu olmayan şirket (IFRS) haftada bir denenir; geçici hata ertesi gece yeniden denenir."""
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.setenv("VELA_SEC_KULLANICI", "Vela arastirma vela@example.com")

    def fail(symbol):
        raise error
    monkeypatch.setattr(sec_financials, "source", fail)
    monkeypatch.setattr(fundamentals, "_yfinance_source", lambda symbol: sec_like([], "Yahoo")(symbol, True)[0])
    monkeypatch.setattr(pit, "_earnings_dates", lambda symbol: [])
    path = tmp_path / gece.market_file("abd")
    gece.run(path, ["AAPL"], source=gece.pit_source(), now=NOW, expected_source=None)
    assert gece.run(path, ["AAPL"], source=gece.pit_source(), now=NOW, expected_source=None)["skipped"] == skipped


def test_program_without_contact_keeps_sec_history_when_only_yahoo_answers(tmp_path, monkeypatch):
    """G-943: eski kuralla yazılmış SEC kaydı eksik sayılır, ama yerine kısa Yahoo kaydı geçmez."""
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.delenv("VELA_SEC_KULLANICI", raising=False)
    monkeypatch.setenv("VELA_ANAHTAR_DOSYASI", str(tmp_path / "yok.env"))
    old = {**SHORT, "source": "SEC (gece)", "long": True, "records": json.loads(json.dumps(LONG))}
    (tmp_path / "AAPL_pit.json").write_text(json.dumps(old), encoding="utf-8")
    source = lambda symbol, first: ({"records": json.loads(json.dumps(SHORT["records"])), "source": "Yahoo"}, [])  # noqa: E731
    result = pit.load("AAPL", cache_dir=tmp_path, source=source, max_age_days=0)
    assert points(result["records"]) == JOINED and not pit.complete("AAPL", result)


@pytest.mark.parametrize("version, ready_source", [(1, "Yahoo"), (sec_financials.RECORDS_VERSION, "Yahoo"),
                                                   (sec_financials.RECORDS_VERSION, "SEC")])
def test_prepared_record_does_not_damage_cached_sec_history(tmp_path, monkeypatch, version, ready_source):
    """Gece paketi kısa (Yahoo) ya da eski kuralla yazılmışsa önbellekteki SEC geçmişi ve sürümü kalır."""
    monkeypatch.setattr(pit, "_is_us", lambda symbol: True)
    monkeypatch.setattr(pack_sync, "financials", lambda symbol, market: {
        **json.loads(json.dumps(SHORT)), "source": ready_source})
    old = {**SHORT, "source": "SEC (gece)", "long": True, "sec_version": version, "records": LONG}
    (tmp_path / "AAPL_pit.json").write_text(json.dumps(old), encoding="utf-8")
    result = pit.load("AAPL", cache_dir=tmp_path, max_age_days=0)
    assert points(result["records"]) == JOINED and result["sec_version"] == version
