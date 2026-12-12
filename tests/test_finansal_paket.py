"""Veri paketi 3. parça (G-622): ABD ve diğer piyasaların mali tabloları gece hazırlanır, program önce onları okur."""

import gzip
import hashlib
import json
from datetime import datetime

import pandas as pd
import pytest

from vela.data import finansal_gece as gece
from vela.data import fundamentals, pack_sync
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
