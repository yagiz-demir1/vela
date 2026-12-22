"""İzleme listeleri modülü testleri (G-067)."""

import json
import pandas as pd
import pytest

from vela.ui import watchlists


@pytest.fixture
def temp_watchlist_file(tmp_path, monkeypatch):
    path = tmp_path / "izleme" / "izleme_listeleri.json"
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(path))
    return path


def test_load_watchlists_initially_only_builtin(temp_watchlist_file):
    # Dosya yokken sadece yerleşik listeler olmalı
    wl = watchlists.load_watchlists()
    assert "BIST30" in wl
    assert "DAX40" in wl
    assert "NASDAQ100" in wl
    assert "Emtia" in wl
    # 07.12: yeni endeks listeleri de hazır liste (tarama, toplu test ve araştırmada evren olarak seçilebilir).
    # İlk dört liste yerinde kalır (G-083 kabul testi), yeniler arkasına eklenir.
    assert list(wl)[:10] == ["BIST30", "DAX40", "NASDAQ100", "Emtia", "BIST100", "MDAX", "SP100", "SP500", "FTSE100",
                             "N225"]  # S&P 500: G-361 (11.12)
    assert (len(wl["BIST100"]), len(wl["MDAX"]), len(wl["N225"])) == (100, 50, 225)
    assert 500 <= len(wl["SP500"]) <= 510


def test_save_and_load_watchlist(temp_watchlist_file, monkeypatch):
    # load_symbols'u taklit et
    def mock_load():
        return pd.DataFrame({"symbol": ["THYAO.IS", "GARAN.IS"]})
    monkeypatch.setattr("vela.ui.watchlists.load_symbols", mock_load)

    watchlists.save_watchlist("Bankalar", ["GARAN.IS"])
    wl = watchlists.load_watchlists()
    assert "Bankalar" in wl
    assert wl["Bankalar"] == ["GARAN.IS"]

    # Tekrar kaydetme (güncelleme)
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "THYAO.IS"])
    wl = watchlists.load_watchlists()
    assert wl["Bankalar"] == ["GARAN.IS", "THYAO.IS"]


def test_save_watchlist_validation(temp_watchlist_file, monkeypatch):
    def mock_load():
        return pd.DataFrame({"symbol": ["THYAO.IS"]})
    monkeypatch.setattr("vela.ui.watchlists.load_symbols", mock_load)

    # Boş ad
    with pytest.raises(ValueError, match="boş olamaz"):
        watchlists.save_watchlist("", ["THYAO.IS"])

    with pytest.raises(ValueError, match="boş olamaz"):
        watchlists.save_watchlist("   ", ["THYAO.IS"])

    # Hazır liste adı
    with pytest.raises(ValueError, match="hazır bir liste"):
        watchlists.save_watchlist("BIST30", ["THYAO.IS"])

    # Geçersiz sembol
    with pytest.raises(ValueError, match="Sembol listesinde olmayan"):
        watchlists.save_watchlist("Test", ["YOK_BOYLE_BIR_SEMBOL"])


def test_delete_watchlist(temp_watchlist_file, monkeypatch):
    def mock_load():
        return pd.DataFrame({"symbol": ["THYAO.IS"]})
    monkeypatch.setattr("vela.ui.watchlists.load_symbols", mock_load)

    watchlists.save_watchlist("Silinecek", ["THYAO.IS"])
    assert "Silinecek" in watchlists.load_watchlists()

    watchlists.delete_watchlist("Silinecek")
    assert "Silinecek" not in watchlists.load_watchlists()


def test_cannot_delete_static_watchlist():
    for name in ("BIST30", "DAX40", "NASDAQ100", "Emtia", "BIST100", "MDAX", "SP100", "FTSE100", "N225"):
        with pytest.raises(ValueError, match="silinemez"):
            watchlists.delete_watchlist(name)


def test_watchlist_atomic_save(temp_watchlist_file, monkeypatch):
    def mock_load():
        return pd.DataFrame({"symbol": ["THYAO.IS"]})
    monkeypatch.setattr("vela.ui.watchlists.load_symbols", mock_load)

    # Kayıt sonrası dosya geçerli JSON olmalı
    watchlists.save_watchlist("Atomik", ["THYAO.IS"])
    assert temp_watchlist_file.is_file()

    with open(temp_watchlist_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data == {"Atomik": ["THYAO.IS"]}

    # Geçici dosyalar kalmamalı
    assert sorted(p.name for p in temp_watchlist_file.parent.iterdir()) == [temp_watchlist_file.name]


def test_change_adds_and_removes_only_the_given_symbols(temp_watchlist_file):
    from vela.ui.watchlists import change_watchlist, load_watchlists, save_watchlist

    assert change_watchlist("Benim", [], []) == []  # liste yoksa oluşur
    save_watchlist("Benim", ["AAPL", "MSFT"])
    assert change_watchlist("Benim", ["TSLA", "MSFT", "TSLA"], ["AAPL"]) == ["MSFT", "TSLA"]
    assert load_watchlists()["Benim"] == ["MSFT", "TSLA"]
    assert change_watchlist("Silinmiş", [], ["AAPL"]) == [] and "Silinmiş" not in load_watchlists()
    with pytest.raises(ValueError):
        change_watchlist("NASDAQ100", ["AAPL"], [])
