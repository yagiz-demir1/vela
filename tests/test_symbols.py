"""Sembol listesi modülü (G-062) için birim testler."""

from pathlib import Path
import pytest

from vela.data.symbols import display_name, load_symbols, get_symbol, select_symbols
from vela.data.universe import all_tickers, group_of
from vela.data.rates import currency_of

# Gerçek veri dosyasının yolu
REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_SYMBOLS_PATH = REPO_ROOT / "veri" / "semboller.csv"


def test_load_symbols_real_file():
    """Depodaki gerçek sembol dosyasının okunabildiğini ve beklenen formatta olduğunu doğrular."""
    df = load_symbols()
    # G-073: endeks bileşenleri, emtialar, dövizler (veri/semboller_kaynak.md). G-080'den beri bileşenler otomatik
    # güncellendiği için sayı sabit değil; endeks sayıları tests/test_symbol_universe.py'de.
    assert len(df) >= 180
    expected_columns = {"symbol", "name", "group", "exchange", "currency", "asset_class", "sector", "indices", "timezone"}
    assert set(df.columns) == expected_columns
    assert (df.dtypes == object).all()  # Hepsi metin olarak okunmalı
    assert not df.isnull().any().any()  # Boş hücreler boş metin olmalı, NaN değil


def test_universe_consistency():
    """Evrendeki her sembolün listede doğru bilgilerle olduğunu doğrular."""
    df = load_symbols()
    symbols = df["symbol"].tolist()

    # 1. Bütün tickerlar listede var mı?
    for ticker in all_tickers():
        assert ticker in symbols
        # 2. Grup eşleşiyor mu?
        row = df[df["symbol"] == ticker].iloc[0]
        assert row["group"] == group_of(ticker)
        # 3. Hisse ve endekslerde para birimi rates.currency_of ile aynı mı?
        if row["asset_class"] in ["hisse", "endeks"]:
            assert row["currency"] == currency_of(ticker)


def test_select_symbols():
    """Sembol süzgeçlerinin doğru çalıştığını doğrular."""
    # Endeks süzgeci (BIST30)
    bist30 = select_symbols(index="BIST30")
    assert len(bist30) == 30
    assert all(s.endswith(".IS") for s in bist30)

    # Varlık türü süzgeci (emtia)
    emtia = select_symbols(asset_class="emtia")
    assert len(emtia) == 9
    assert "GC=F" in emtia

    # Grup süzgeci
    # G-362 (11.12): endeksten çıkmış eski üyeler katalogda etiketsiz satırdır; hiçbir listede görünmez.
    catalog = load_symbols()
    former = set(catalog[(catalog["asset_class"] == "hisse") & (catalog["indices"].map(len) == 0)]["symbol"])
    nasdaq_group = [s for s in select_symbols(group="nasdaq") if s not in former]
    assert nasdaq_group == select_symbols(index="NASDAQ100")  # NASDAQ grubunda (eski üyeler dışında) NASDAQ-100
    us = set(select_symbols(index="SP100")) | set(select_symbols(index="SP500"))
    assert set(select_symbols(group="nyse")) - former == us - set(nasdaq_group)  # 07.12; S&P 500 11.12
    assert "AAPL" in nasdaq_group

    # Borsa süzgeci (DAX ve MDAX hisseleri + ^GDAXI, ^MDAXI, G-1510 ile ^SDAXI ve ^TECDAX)
    # G-362: eski DAX üyeleri hariç; G-2313: avro fonları hariç
    dax_exchange = [s for s in select_symbols(exchange="XETRA") if s not in former and s not in select_symbols(asset_class="fon")]
    assert len(dax_exchange) == len(select_symbols(index="DAX40")) + len(select_symbols(index="MDAX")) + 4 == 94
    assert {"^GDAXI", "^MDAXI"} <= set(dax_exchange)
    assert "^GDAXI" in dax_exchange

    # Kombine süzgeç (BIST 30'dan çıkan pay BIST 100 etiketiyle listede kalabilir, G-080)
    filtered = select_symbols(asset_class="hisse", group="bist")
    assert set(select_symbols(index="BIST30")) <= set(filtered)
    assert len(filtered) >= 30
    assert "THYAO.IS" in filtered

    # Sonuçlar dosyadaki sırayla mı?
    all_list = select_symbols()
    df = load_symbols()
    assert all_list == df["symbol"].tolist()


def test_get_symbol():
    """Sembol detaylarının doğru alındığını doğrular."""
    thyao = get_symbol("THYAO.IS")
    assert thyao["name"] == "Türk Hava Yolları"
    assert thyao["currency"] == "TRY"
    assert "BIST30" in thyao["indices"]

    with pytest.raises(KeyError):
        get_symbol("GEÇERSİZ_TICKER")


def test_display_name_falls_back_to_symbol():
    """Ekran adı (G-180, dört kopyanın yerine tek fonksiyon): listedeki ad; listede yoksa sembolün kendisi."""
    assert display_name("THYAO.IS") == "Türk Hava Yolları"
    assert display_name("GEÇERSİZ_TICKER") == "GEÇERSİZ_TICKER"


def test_env_variable_path(tmp_path, monkeypatch):
    """VELA_SEMBOL_DOSYASI ortam değişkeninin doğru dosyayı seçtiğini doğrular."""
    custom_path = tmp_path / "ozel_semboller.csv"
    content = "symbol,name,group,exchange,currency,asset_class,sector,indices,timezone\n"
    content += "TEST.IS,Test,bist,BIST,TRY,hisse,Test,BIST100,Europe/Istanbul\n"
    custom_path.write_text(content, encoding="utf-8")

    monkeypatch.setenv("VELA_SEMBOL_DOSYASI", str(custom_path))
    df = load_symbols()
    assert len(df) == 1
    assert df.iloc[0]["symbol"] == "TEST.IS"


def test_validation_errors(tmp_path):
    """Doğrulama hatalarını (ValueError) doğrular."""
    base_header = "symbol,name,group,exchange,currency,asset_class,sector,indices,timezone\n"

    # 1. Eksik sütun
    p1 = tmp_path / "missing_col.csv"
    p1.write_text("symbol,name\nABC,Name", encoding="utf-8")
    with pytest.raises(ValueError, match="Eksik sütun"):
        load_symbols(path=p1)

    # 2. Tekrar eden sembol
    p2 = tmp_path / "duplicate.csv"
    rows = base_header + "A,N,g,e,USD,hisse,s,i,z\n" + "A,N2,g,e,USD,hisse,s,i,z\n"
    p2.write_text(rows, encoding="utf-8")
    with pytest.raises(ValueError, match="A sembolü birden fazla kez"):
        load_symbols(path=p2)

    # 3. Geçersiz para birimi
    p3 = tmp_path / "invalid_ccy.csv"
    rows = base_header + "A,N,g,e,XXX,hisse,s,i,z\n"  # GBP ve JPY 07.12'den beri geçerli
    p3.write_text(rows, encoding="utf-8")
    with pytest.raises(ValueError, match="Geçersiz para birimi"):
        load_symbols(path=p3)

    # 4. Geçersiz varlık sınıfı
    p4 = tmp_path / "invalid_class.csv"
    rows = base_header + "A,N,g,e,USD,tablo,s,i,z\n"  # kripto 24.12'den beri geçerli (G-1471)
    p4.write_text(rows, encoding="utf-8")
    with pytest.raises(ValueError, match="Geçersiz varlık sınıfı"):
        load_symbols(path=p4)


# --- 08.12 optimizasyon: sembol dosyası her istekte yeniden okunmaz ---

def _write_symbols(path, rows):
    header = "symbol,name,group,exchange,currency,asset_class,sector,indices,timezone\n"
    path.write_text(header + "".join(rows), encoding="utf-8")


def test_symbol_file_is_read_once_until_it_changes(tmp_path, monkeypatch):
    import os
    import pandas as pd
    from vela.data import symbols as symbols_module

    path = tmp_path / "semboller.csv"
    _write_symbols(path, ["AAA,Aaa,bist,BIST,TRY,hisse,,BIST30,Europe/Istanbul\n"])
    reads = []
    real_read_csv = pd.read_csv
    monkeypatch.setattr(symbols_module.pd, "read_csv", lambda *a, **k: reads.append(1) or real_read_csv(*a, **k))

    assert symbols_module.get_symbol("AAA", path)["name"] == "Aaa"
    assert symbols_module.load_symbols(path)["symbol"].tolist() == ["AAA"]
    assert symbols_module.select_symbols(index="BIST30", path=path) == ["AAA"]
    assert len(reads) == 1  # üç çağrı, tek okuma

    _write_symbols(path, ["AAA,Aaa,bist,BIST,TRY,hisse,,BIST30,Europe/Istanbul\n",
                          "BBB,Bbb,bist,BIST,TRY,hisse,,,Europe/Istanbul\n"])
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1_000_000_000))
    assert symbols_module.load_symbols(path)["symbol"].tolist() == ["AAA", "BBB"]  # dosya değişince yeniden
    assert len(reads) == 2


def test_cached_symbols_cannot_be_changed_by_a_caller(tmp_path):
    from vela.data.symbols import get_symbol, load_symbols

    path = tmp_path / "semboller.csv"
    _write_symbols(path, ["AAA,Aaa,bist,BIST,TRY,hisse,,BIST30;BIST100,Europe/Istanbul\n"])
    table = load_symbols(path)
    table.loc[0, "name"] = "değişti"
    table.loc[0, "indices"].append("X")
    info = get_symbol("AAA", path)
    info["indices"].append("Y")
    info["name"] = "değişti"
    again = get_symbol("AAA", path)
    assert again["name"] == "Aaa" and again["indices"] == ["BIST30", "BIST100"]
    assert load_symbols(path).loc[0, "indices"] == ["BIST30", "BIST100"]
