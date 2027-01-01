"""G-1110: Isı haritası (Piyasa bakışı → Isı haritası): sektör grupları, hatalı kapanış, piyasa değeri ve API."""

import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import finansal_gece, fundamentals_pit
from vela.data.explorer import explorer_tree
from vela.data.heatmap import OTHER, SHARE_CLASSES, bad_closes, heat_row, sector_group
from vela.data.symbols import load_symbols
from vela.web.app import create_app


def prices(closes, end="2026-12-22"):
    close = np.array(closes, dtype=float)
    index = pd.bdate_range(end=end, periods=len(close))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 1000.0, "raw_close": close}, index=index)


def record(shares=1_000_000_000.0, currency=None):
    values = {"shares": shares, "net_income": 5.0, "equity": 50.0}
    return {"currency": currency or {}, "records": [
        {"end": "2026-09-30", "kind": "Q", "available": "2026-11-10", "basis": "sec_basvuru", "values": values}]}


def test_every_index_member_has_a_sector_group():
    table = load_symbols()
    members = table[(table["asset_class"] == "hisse") & table["indices"].map(any)]
    assert len(members) > 1000
    unknown = {sector for sector in members["sector"] if sector_group(sector) == OTHER}
    assert unknown == set()
    assert sector_group("Olmayan sektör") == OTHER


def test_explorer_companies_carry_the_group():
    turkey = next(c for c in explorer_tree()["countries"] if c["key"] == "tr")
    garanti = next(c for c in turkey["companies"] if c["symbol"] == "GARAN.IS")
    assert (garanti["sector"], garanti["group"]) == ("Banka", "Finans")


def test_changes_and_market_value():
    # Son gün 100 → 110: %10. Değer = 1 milyar pay × 110.
    row = heat_row("AAPL", prices([100.0] * 299 + [110.0]), record(), "USD")
    assert row["1g"] == pytest.approx(0.10)
    assert row["1a"] == pytest.approx(0.10)
    assert row["market_value"] == pytest.approx(110e9)
    assert (row["last_date"], row["currency"], row["classes"]) == ("2026-12-22", "USD", 1)


def test_market_value_units_and_missing_shares():
    frame = prices([200.0] * 300)
    assert heat_row("BP.L", frame, record(currency={"price": "GBp"}), "GBP")["market_value"] == pytest.approx(2e9)
    # Fiyatı dolar olan Londra hissesi sterlin gibi gösterilmez; pay sayısı ya da kayıt yoksa değer boş kalır.
    assert heat_row("CPG.L", frame, record(currency={"price": "USD"}), "GBP")["market_value"] is None
    assert heat_row("AAPL", frame, record(shares=None), "USD")["market_value"] is None
    assert heat_row("AAPL", frame, None, "USD")["market_value"] is None


def test_close_outside_the_days_range_is_dropped():
    """PSH.L 21.12.2026: kapanış 6113, günün en yükseği 4000. Ertesi gün sahte −%35 görünüyordu."""
    frame = prices([4000.0] * 298 + [4000.0, 4040.0])
    frame.loc[frame.index[-2], "close"] = 6113.0
    assert list(bad_closes(frame)[lambda s: s].index) == [frame.index[-2]]
    row = heat_row("PSH.L", frame, None, "GBP")
    assert row["1g"] is None  # iki günlük hareket 1 gün diye gösterilmez
    assert row["1h"] == pytest.approx(0.01)

    # Hatalı gün en sondaysa son sağlam gün gösterilir.
    last = prices([100.0] * 300)
    last.loc[last.index[-1], "close"] = 150.0
    row = heat_row("SMT.L", last, None, "GBP")
    assert (row["last"], row["last_date"], row["1g"]) == (100.0, "2026-12-21", None)


def test_old_bad_day_does_not_hide_the_daily_change():
    frame = prices([100.0] * 299 + [105.0])
    frame.loc[frame.index[50], "close"] = 500.0
    assert heat_row("AAPL", frame, None, "USD")["1g"] == pytest.approx(0.05)


def test_two_share_classes_of_one_company_share_its_value():
    frame = prices([100.0] * 300)
    assert heat_row("GOOGL", frame, record(), "USD")["classes"] == 2
    assert heat_row("GOOG", frame, record(), "USD")["classes"] == 2
    # Endekse yeni bir çift sınıf girerse (adları parantez dışında aynı) listeye eklenmeli.
    table = load_symbols()
    us = table[table["exchange"].isin(["NASDAQ", "NYSE"]) & (table["asset_class"] == "hisse") & table["indices"].map(any)]
    base = us["name"].str.replace(r"\s*\(.*\)$", "", regex=True)
    pairs = {frozenset(group) for _, group in us["symbol"].groupby(base) if len(group) > 1}
    assert pairs == {frozenset(pair) for pair in SHARE_CLASSES}


def test_receipt_for_several_shares_is_not_counted_several_times():
    """PDD: bir ABD makbuzu 4 pay; kayıttaki pay sayısı makbuz değil pay sayar (23.12: 509 yerine 127 milyar $)."""
    day = prices([100.0] * 300)

    def read(symbol):  # G-1093: çeviri artık kaydı okurken yapılır (oranlar ve puan da aynı sayıyı görsün)
        return fundamentals_pit._listed_class(symbol, record())

    assert heat_row("PDD", day, read("PDD"), "USD")["market_value"] == pytest.approx(25e9)
    assert heat_row("ASML", day, read("ASML"), "USD")["market_value"] == pytest.approx(100e9)  # 1 makbuz = 1 pay


def test_unknown_market_value_is_asked_again(tmp_path, monkeypatch):
    """Veri paketi arkada inerken değer boş döner; paket gelince sonraki istek değeri görmeli."""
    found = [None]
    monkeypatch.setattr(fundamentals_pit, "on_hand", lambda *a: found[0])
    client = TestClient(create_app(source=lambda *a: prices([100.0] * 300), store_root=tmp_path / "depo"))
    ask = lambda: client.get("/api/heatmap", params={"symbols": "GARAN.IS"}).json()[0]["market_value"]  # noqa: E731
    assert ask() is None
    found[0] = record()
    assert ask() == pytest.approx(100e9)


@pytest.mark.parametrize("pound, expected", [(1.25, 80e9), (None, None)])
def test_london_dollar_stock_is_sized_in_pounds(tmp_path, monkeypatch, pound, expected):
    """CPG.L dolarla fiyatlanır, haritadaki komşuları sterlinle: 100 milyar $ ÷ 1,25 = 80 milyar £. Kur yoksa bilinmiyor."""
    def source(ticker, *a):
        if ticker != "GBPUSD=X":
            return prices([100.0] * 300)
        if pound is None:
            raise ConnectionError("ağ yok")
        return prices([pound] * 300)

    monkeypatch.setattr(fundamentals_pit, "on_hand", lambda *a: record())
    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"))
    row = client.get("/api/heatmap", params={"symbols": "CPG.L"}).json()[0]
    assert (row["currency"], row["value_currency"], row["last"]) == ("USD", "GBP", 100.0)
    assert row["market_value"] == (expected and pytest.approx(expected))
    assert row["comparable"] == (pound and pytest.approx(100 / pound * 100))  # fiyat, komşuları gibi peni (sıralama için)


def test_api_returns_rows_errors_and_limits(tmp_path):
    downloads = []

    def source(ticker, start, end):
        downloads.append(ticker)
        if ticker == "ASELS.IS":
            raise ConnectionError("ağ yok")
        return prices([100.0] * 299 + [110.0])

    client = TestClient(create_app(source=source, store_root=tmp_path / "depo"))
    rows = client.get("/api/heatmap", params={"symbols": "GARAN.IS,ASELS.IS,YOK.IS"}).json()
    assert [row["symbol"] for row in rows] == ["GARAN.IS", "ASELS.IS", "YOK.IS"]
    assert rows[0]["1g"] == pytest.approx(0.10) and rows[0]["market_value"] is None
    assert "ağ yok" in rows[1]["error"] and "Bilinmeyen sembol" in rows[2]["error"]
    count = downloads.count("GARAN.IS")
    client.get("/api/heatmap", params={"symbols": "GARAN.IS"})
    assert downloads.count("GARAN.IS") == count
    assert client.get("/api/heatmap", params={"symbols": ",".join(f"A{i}" for i in range(61))}).status_code == 422
    assert client.get("/api/heatmap", params={"symbols": ","}).status_code == 422


def test_on_hand_uses_night_record_without_asking_the_source(tmp_path, monkeypatch):
    night = {"symbols": {"THYAO.IS": record(shares=1_380_000_000.0)}}
    monkeypatch.setattr(fundamentals_pit, "_default_source", lambda *a: pytest.fail("şirket başına indirme"))
    reads = []
    real_read = finansal_gece.read
    monkeypatch.setattr(finansal_gece, "read", lambda path: reads.append(path) or real_read(path))
    (tmp_path / finansal_gece.FILE).write_text(json.dumps(night), encoding="utf-8")
    for _ in range(3):
        found = fundamentals_pit.on_hand("THYAO.IS", tmp_path)
        assert found["records"][0]["values"]["shares"] == 1_380_000_000.0
    assert len(reads) == 1  # dosya değişmedikçe bellekten
    assert fundamentals_pit.on_hand("ASELS.IS", tmp_path)["records"] == []  # gece dosyasında yok: boş, ağ yok
