"""G-070 kabul testi: atölyenin hesapları, işlem listesi ve kartlar (Claude yazdı, 29.11).

Görevin "Bitme şartı" bölümünden önceden yazıldı. Görev bittiği için artık sıradan bir testtir.

Streamlit sayfası testi 29.11 akşamı çıkarıldı: yeni arayüz web uygulaması (KARARLAR, yeni hedef).
"""

import pandas as pd
import pytest

import vela.ui.workshop as workshop


def frame(close, start="2024-01-01"):
    close = pd.Series(close, index=pd.bdate_range(start, periods=len(close), name="date"), dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0})


@pytest.fixture(autouse=True)
def card_dir(tmp_path, monkeypatch):
    path = tmp_path / "kartlar"
    monkeypatch.setenv("VELA_STRATEJI_DIR", str(path))
    return path


def test_trade_list_two_trades_one_open():
    prices = frame([10, 11, 12, 13, 14])
    trades = workshop.trade_list(prices, pd.Series([0, 1, 1, 0, 1], index=prices.index))
    assert list(trades.columns) == ["giris_tarihi", "giris_fiyati", "cikis_tarihi", "cikis_fiyati", "yon", "getiri", "gun"]
    assert len(trades) == 2
    first, second = trades.iloc[0], trades.iloc[1]
    assert (first["giris_tarihi"], first["cikis_tarihi"]) == (prices.index[1], prices.index[3])
    assert (first["giris_fiyati"], first["cikis_fiyati"], first["yon"], first["gun"]) == (11.0, 13.0, "uzun", 2)
    assert first["getiri"] == pytest.approx(13 / 11 - 1)
    assert second["giris_tarihi"] == prices.index[4] and pd.isna(second["cikis_tarihi"]) and pd.isna(second["cikis_fiyati"])
    assert second["getiri"] == pytest.approx(0.0) and second["gun"] == 0


def test_trade_list_direction_flip_and_short_return():
    prices = frame([10, 11, 12, 9, 8])
    trades = workshop.trade_list(prices, pd.Series([0, 1, -1, -1, 0], index=prices.index))
    assert trades["yon"].tolist() == ["uzun", "kisa"]
    assert trades["giris_fiyati"].tolist() == [11.0, 12.0]
    assert trades["cikis_fiyati"].tolist() == [12.0, 8.0]
    assert trades["getiri"].tolist() == pytest.approx([12 / 11 - 1, 1 - 8 / 12])
    assert trades["gun"].tolist() == [1, 2]
    assert workshop.trade_list(prices, pd.Series(0, index=prices.index)).empty


