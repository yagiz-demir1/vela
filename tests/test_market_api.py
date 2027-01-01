"""Piyasa özeti API'si (06.12; Yağız: ekrandan kullanılamayan G-134'ü ekrana getirmek). Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import daily_series
from vela.web.app import STATIC_DIR, create_app

INDEX = pd.bdate_range("2025-01-01", "2026-12-04", name="date")


def source(ticker, start, end):
    if ticker == "GC=F":
        raise RuntimeError("kaynak cevap vermedi")
    close = np.linspace(100, 200, len(INDEX))
    return pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1.0},
                        index=INDEX)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"))


def test_group_rows_have_changes_and_sparkline(client):
    body = client.get("/api/market-summary", params={"group": "endeksler"}).json()
    assert body["title"] == "Endeksler"
    symbols = [row["symbol"] for row in body["rows"]]
    assert "XU100.IS" in symbols and "^GSPC" in symbols
    row = body["rows"][0]
    assert row["last"] == pytest.approx(200.0) and row["last_date"] == "2026-12-04"
    assert 0 < row["1g"] < row["1h"] < row["1a"] < row["3a"] < row["1y"]  # düzenli yükselen seri
    assert row["ybb"] is not None and row["name"] and row["currency"]
    assert 2 <= len(row["spark"]) <= 60 and row["spark"][-1] == pytest.approx(200.0)
    assert client.get("/api/market-summary", params={"group": "hisseler"}).status_code == 400


def test_bond_yield_group_reports_changes_in_points(client):
    """07.12: tahvil getirileri ayrı grup; değişimler oran değil puan (birim alanı `unit`)."""
    body = client.get("/api/market-summary", params={"group": "tahvil"}).json()
    assert body["title"] == "Tahvil getirileri"
    rows = {row["symbol"]: row for row in body["rows"]}
    assert set(rows) == {"^IRX", "^FVX", "^TNX", "^TYX"}
    row = rows["^TNX"]
    step = 100 / (len(INDEX) - 1)  # düzenli yükselen seride günlük fark
    assert row["unit"] == "puan" and row["1g"] == pytest.approx(step)
    assert row["1h"] == pytest.approx(5 * step)  # bir hafta = 5 iş günü
    # Diğer gruplarda birim oran.
    index_row = client.get("/api/market-summary", params={"group": "endeksler"}).json()["rows"][0]
    assert index_row["unit"] == "oran"


def test_one_failing_symbol_does_not_break_the_group(client):
    rows = {row["symbol"]: row for row in client.get("/api/market-summary", params={"group": "emtia"}).json()["rows"]}
    assert "Veri alınamadı" in rows["GC=F"]["error"] and "last" not in rows["GC=F"]
    assert rows["CL=F"]["last"] == pytest.approx(200.0)


def test_policy_rates(client, tmp_path, monkeypatch):
    rows = {row["currency"]: row for row in client.get("/api/market-summary/rates").json()}
    assert set(rows) == {"TRY", "USD", "EUR"} and rows["TRY"]["rate"] is None  # testlerde faiz klasörü boş
    folder = tmp_path / "faiz"
    folder.mkdir()
    (folder / "TRY.csv").write_text("date,annual_pct\n2024-03-22,50\n2024-12-27,47.5\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(folder))
    rows = {row["currency"]: row for row in client.get("/api/market-summary/rates").json()}
    assert rows["TRY"] == {"currency": "TRY", "title": "Türkiye (TCMB)", "rate": 47.5, "since": "2024-12-27",
                           "previous": 50.0, "change": -2.5}


# --- G-1800…G-1803: bayrak, emtia adı, resmî günlük seriler ---------------------------------------------------


def group_rows(client, group):
    return client.get("/api/market-summary", params={"group": group}).json()["rows"]


def test_every_index_and_yield_has_a_flag_file(client):
    flags = STATIC_DIR / "vendor" / "bayrak"
    rows = group_rows(client, "endeksler") + group_rows(client, "tahvil")
    assert all((flags / f"{row['country']}.svg").is_file() for row in rows), rows
    country = {row["symbol"]: row["country"] for row in rows}
    assert (country["^GDAXI"], country["^STOXX50E"], country["^STOXX"], country["^AEX"], country["^TNX"]) == (
        "de", "eu", "eu", "nl", "us")
    assert all(row["country"] is None for row in group_rows(client, "doviz"))


def test_commodity_names_drop_the_futures_suffix_but_keep_the_fact(client):
    rows = {row["symbol"]: row for row in group_rows(client, "emtia")}
    assert rows["GC=F"]["name"] == "Altın" and "error" in rows["GC=F"]  # indirilemeyen satırda da ek yok
    assert rows["CL=F"]["name"] == "WTI ham petrol" and rows["CL=F"]["note"] == "Vadeli sözleşme fiyatı"
    assert not [row for row in rows.values() if "vadeli" in row["name"].lower() or "spot" in row["name"].lower()]


def test_official_series_join_yields_and_commodities(client, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path / "makro"))
    days = pd.DatetimeIndex(["2026-12-21", "2026-12-22"])
    for name, values in (("getiri_eur_10", [3.10, 3.25]), ("getiri_usd_2", [4.80, 4.85]), ("getiri_jp_10", [2.7, 2.8]),
                         ("getiri_de_10", [3.2, 3.3]), ("petrol_brent", [100.0, 93.0])):
        daily_series.save(name, pd.Series(values, index=days))
    yields = group_rows(client, "tahvil")
    assert [row["symbol"] for row in yields] == ["^IRX", "seri:getiri_usd_2", "^FVX", "^TNX", "^TYX", "seri:getiri_de_10",
                                                  "seri:getiri_eur_10", "seri:getiri_jp_10"]
    assert [(row["country"], row["source"]) for row in yields[-3:]] == [("de", "Bundesbank"), ("eu", "ECB"), ("jp", "MOF")]
    euro = yields[-2]
    assert euro["1g"] == pytest.approx(0.15) and euro["unit"] == "puan" and euro["last_date"] == "2026-12-22"
    assert (euro["country"], euro["source"]) == ("eu", "ECB")
    oil = next(row for row in group_rows(client, "emtia") if row["symbol"] == "seri:petrol_brent")
    assert oil["1g"] == pytest.approx(-0.07) and oil["unit"] == "oran" and oil["source"] == "EIA" and "spot" in oil["name"]
    (tmp_path / "makro" / "gunluk" / "petrol_brent.csv").write_text("bozuk", encoding="utf-8")
    broken = next(row for row in group_rows(client, "emtia") if row["symbol"] == "seri:petrol_brent")
    assert "okunamadı" in broken["error"]


def test_official_series_do_not_wait_for_a_new_release(client, tmp_path, monkeypatch):
    """G-2231: programla gelen dosya 22 Aralık'ta kalsa da ekran indirilen son günü gösterir."""
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path / "makro"))
    monkeypatch.setenv("VELA_GUNLUK_SERILER", str(tmp_path / "gunluk_seriler.csv"))
    daily_series.save("getiri_de_10", pd.Series([3.2, 3.3], index=pd.DatetimeIndex(["2026-12-21", "2026-12-22"])))
    monkeypatch.setattr("vela.data.daily_recent.download", lambda: "series,date,value\ngetiri_de_10,2026-12-29,3.37\ngetiri_de_10,2026-12-30,3.35\n")
    row = next(row for row in group_rows(client, "tahvil") if row["symbol"] == "seri:getiri_de_10")
    assert row["last_date"] == "2026-12-30" and row["1g"] == pytest.approx(-0.02)
