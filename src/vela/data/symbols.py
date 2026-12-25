"""Sembol listesi ve özellikleri (G-062).

Piyasadaki sembollerin (hisse, endeks, emtia) isimlerini, gruplarını,
borsalarını, para birimlerini ve dahil oldukları endeksleri yönetir.
"""

import os
import stat
import threading
from pathlib import Path
import pandas as pd

# src/vela/data/symbols.py → depo kökü üç klasör yukarıda.
_REPO_SYMBOLS_FILE = Path(__file__).resolve().parents[3] / "veri" / "semboller.csv"

# Borsadan çıkmış BIST hisseleri (G-995): satırları katalogda durur (geçmişe dönük testte endeks üyesiydiler), Yahoo'da
# fiyatları yoktur; geçmişleri İş Yatırım'dan gelir (`old_prices`) ve artık değişmez. Bu kodlar kaynaklara sorulmaz.
DELISTED_BIST: frozenset[str] = frozenset(f"{code}.IS" for code in (
    "ADANA ADNAC AFMAS ALNTF ANACM ANELT ASLAN ASYAB BOLUC BOYNR BSHEV CARFA DENIZ DENTA DYHOL ECYAP EGYO "
    "FENIS FORTS GEDIZ GRUND KAVPA KIPA LATEK LIOYS MEMSA MUTLU NTTUR OYSAC PTOFS RAKSE SABAH SAFGY SODA "
    "TEBNK TNSAS TOPFN TRKCM TRNSK UNYEC USAS YGYO "
).split())


# Finans şirketleri (sembol listesindeki sektör adı): varlıklarının ve nakit akışlarının çoğu müşteri parası.
FINANCIAL_SECTORS = frozenset({"Banka", "Sigorta", "Finansal hizmetler", "Borsa ve finansal hizmetler", "Aracı kurum",
                               "Yatırım ortaklığı", "Finansal teknoloji"})
# Bankasını ya da sigorta şirketini kendi tablosuna katan holdingler (G-1243): Yapı Kredi, Akbank, GSD Yatırım Bankası,
# Hepiyi Sigorta ve D Yatırım Bankası, GEICO; Japan Post Bank ve Insurance, Rakuten Bank, Aeon Bank.
FINANCIAL_HOLDINGS = frozenset({"KCHOL.IS", "SAHOL.IS", "GSDHO.IS", "DOHOL.IS", "BRK-B", "6178.T", "4755.T", "8267.T"})


def is_financial(symbol: str, path: "str | Path | None" = None) -> bool:
    """Nakit akışı müşteri parasıyla karışan şirket mi (G-1243)? Bilinmeyen sembolde hayır."""
    row = _cached(path)[1].get(symbol)
    return symbol in FINANCIAL_HOLDINGS or (row is not None and row.get("sector") in FINANCIAL_SECTORS)


def is_delisted(symbol: str) -> bool:
    return symbol in DELISTED_BIST


# Endeks sayılan ama hisse endeksi olmayanlar: oynaklık ölçüleri (alınıp tutulamaz; G-1571: ^VIX dışındakiler), dolar
# endeksi (döviz sepeti).
ADDED_VOLATILITY = frozenset(("^VIX3M", "^MOVE", "^OVX", "^GVZ"))
VOLATILITY_INDEXES = ADDED_VOLATILITY | {"^VIX"}
NOT_STOCK_INDEX = VOLATILITY_INDEXES | {"DX-Y.NYB"}


# G-1510, G-1571: sonradan eklenen ülke ve sektör endeksleri ile paralarının kurları. Listede, grafikte ve testte öbürleri gibidir;
# "Endeksler" sepetine ve ilişki istatistiğinin tablosuna girmezler: sepet sabittir (eski denemelerle karşılaştırılır),
# tabloda da her yeni seri deneme sayısını artırır.
ADDED_INDEXES = frozenset(("^TECDAX", "^SDAXI", "^FCHI", "^SSMI", "^AEX", "^IBEX", "FTSEMIB.MI", "^STOXX", "^IXIC", "^SOX",
                           "^GSPTSE", "^BVSP", "^HSI", "000001.SS", "^KS11", "^TWII", "^NSEI", "^BSESN", "^AXJO",
                           "^ATX", "^BFX", "^OMX", "OSEBX.OL", "^OMXC25", "^OMXH25", "PSI20.LS", "^FTMC", "^DJT", "^MXX",
                           "^STI", "^KQ11", "^NZ50"))
ADDED_RATES = frozenset(("HKD=X", "KRW=X", "TWD=X", "INR=X", "BRL=X",
                         "NZDUSD=X", "SEK=X", "NOK=X", "DKK=X", "MXN=X", "ZAR=X", "PLN=X", "SGD=X", "EURJPY=X", "EURGBP=X",
                         "EURCHF=X", "EURSEK=X", "EURNOK=X", "GBPJPY=X", "AUDJPY=X", "AUDNZD=X"))


def panel_skip(table: pd.DataFrame) -> set[str]:
    """Gece işinin hizalanmış tablosuna girmeyen semboller."""
    funds = set(table.loc[table["asset_class"] == "fon", "symbol"])  # G-1570
    return former_bist(table) | funds | (set(table["symbol"]) & (ADDED_INDEXES | ADDED_RATES | ADDED_VOLATILITY))


def earns_short_interest(symbol: str) -> bool:
    """G-1038: açığa satışta teminat ve satış tutarı da faiz kazanır mı? Endeks ve emtiada evet: açığa satış vadeliyle
    yapılır ve faiz vadelinin fiyatının içindedir. Hissede hayır (satış tutarının faizini aracı kurum genelde vermez);
    dövizde hayır (borç alınan paranın faizi hesapta yok)."""
    row = _cached(None)[1].get(symbol)
    return row is not None and row["asset_class"] in ("endeks", "emtia") and symbol not in NOT_STOCK_INDEX


def former_bist(table: pd.DataFrame) -> set[str]:
    """BIST'in endekslerden çıkmış hisseleri (G-995): geçmişe dönük test içindir. Hizalanmış tabloya girerlerse ilişki
    istatistiğinin sektör ortalamaları ve deneme sayısı değişir; oraya bilerek ayrıca eklenmeleri gerekir."""
    if "indices" not in table:  # etiketsiz küçük tablo (testler)
        return set()
    stocks = table[(table["asset_class"] == "hisse") & table["symbol"].str.endswith(".IS")]
    return set(stocks.loc[stocks["indices"].map(len) == 0, "symbol"])


# Okunan dosya (yol, değişme zamanı, boyut) bellekte tutulur (08.12 optimizasyon): dosya her istekte, taramada her
# sembol için yeniden okunuyordu (okuma başına ~3,5 ms). Dosya değişince anahtar değişir ve yeniden okunur.
# Çağıranlar hep kopya alır; bellekteki tablo değiştirilemez.
_CACHE: dict[tuple, tuple[pd.DataFrame, dict[str, dict]]] = {}
_CACHE_LOCK = threading.Lock()


def _copy_table(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["indices"] = [list(value) for value in df["indices"]]
    return out


def _copy_row(row: dict) -> dict:
    return {**row, "indices": list(row["indices"])}


def _file_state(path: str | Path | None) -> tuple[str | Path, os.stat_result]:
    """Okunacak dosya ve durumu. Dosya yerindeyse durumu tek sorguyla alınır (G-1086): önce yerinde mi diye iki kez
    bakılıyor, durumu ayrıca soruluyor, yolun gerçek adı da çözülüyordu; bu her sembol sorgusunda yapılır.
    Dosya yerinde değilse eski yol çalışır (çalışma klasöründeki dosya ya da aynı hata)."""
    name = os.environ.get("VELA_SEMBOL_DOSYASI") if path is None else path
    if name is None:
        name = _REPO_SYMBOLS_FILE
    if isinstance(name, (str, os.PathLike)):
        try:
            state = os.stat(name)
            if stat.S_ISREG(state.st_mode):
                return name, state
        except (OSError, ValueError):
            pass
    name = _resolve_path(path)
    return name, name.stat()


def _cached(path: str | Path | None) -> tuple[pd.DataFrame, dict[str, dict]]:
    resolved, state = _file_state(path)
    # Anahtar: tam yol (göreli yolda çalışma klasörü değişirse değişir), dosyanın kimliği (kısayol aynı boyut ve
    # zamanlı başka dosyaya çevrilirse değişir; kimlik vermeyen disklerde 0'dır), değişme zamanı ve boyut.
    key = (os.path.abspath(resolved), state.st_dev, state.st_ino, state.st_mtime_ns, state.st_size)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit is None:
        df = _read_symbols(Path(resolved))
        hit = (df, {row["symbol"]: row for row in df.to_dict("records")})
        with _CACHE_LOCK:
            _CACHE.clear()  # sadece son okunan dosya tutulur
            _CACHE[key] = hit
    return hit


def _resolve_path(path: str | Path | None) -> Path:
    if path is None:
        path = os.environ.get("VELA_SEMBOL_DOSYASI")

    if path is None:
        if _REPO_SYMBOLS_FILE.is_file():
            path = _REPO_SYMBOLS_FILE
        else:
            path = Path("veri") / "semboller.csv"

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Sembol dosyası bulunamadı: {path}")
    return path


def load_symbols(path: str | Path | None = None) -> pd.DataFrame:
    """Sembol dosyasını okur ve doğrular.

    path verilmezse VELA_SEMBOL_DOSYASI ortam değişkeni, o da yoksa depo kökündeki
    veri/semboller.csv dosyası kullanılır. Boş hücreler boş metin olarak okunur.
    indices sütunu ';' karakterine göre bölünmüş listeler içerir.
    """
    return _copy_table(_cached(path)[0])


def _read_symbols(path: Path) -> pd.DataFrame:
    """Sembol dosyasını diskten okur ve doğrular (`load_symbols`'un önbelleksiz hali)."""
    # Boş hücreler NaN yerine boş metin olmalı; pandas 3'te dtype=str StringDtype verir,
    # bu yüzden object kullanılır (metin sütunları object kalır).
    df = pd.read_csv(path, dtype=object).fillna("")

    expected_columns = [
        "symbol", "name", "group", "exchange", "currency",
        "asset_class", "sector", "indices", "timezone"
    ]
    missing = set(expected_columns) - set(df.columns)
    if missing:
        raise ValueError(f"Eksik sütun: {', '.join(sorted(missing))}")

    df = df[expected_columns].copy()

    # Doğrulamalar
    if df["symbol"].duplicated().any():
        dup = df.loc[df["symbol"].duplicated(), "symbol"].iloc[0]
        raise ValueError(f"{dup} sembolü birden fazla kez yazılmış.")

    # GBP, JPY: 07.12 (FTSE 100, Nikkei 225); CHF, CAD, CNY: sadece döviz kurları (G-894)
    valid_currencies = {"TRY", "EUR", "USD", "GBP", "JPY", "CHF", "CAD", "CNY",
                        "HKD", "KRW", "TWD", "INR", "AUD", "BRL",  # G-1510: yeni ülke endeksleri
                        "SEK", "NOK", "DKK", "MXN", "ZAR", "PLN", "SGD", "NZD"}  # G-1571
    valid_classes = {"hisse", "endeks", "emtia", "doviz", "tahvil", "kripto", "fon"}  # doviz: G-073; tahvil: getiri serileri (07.12); kripto: G-1471; fon: G-1570

    # Satır satır dolaşılmaz: liste 700 sembolü geçti (07.12) ve bu dosya her istekte okunuyor.
    bad_currency = df.loc[~df["currency"].isin(valid_currencies), "currency"]
    if not bad_currency.empty:
        raise ValueError(f"Geçersiz para birimi: {bad_currency.iloc[0]}")
    bad_class = df.loc[~df["asset_class"].isin(valid_classes), "asset_class"]
    if not bad_class.empty:
        raise ValueError(f"Geçersiz varlık sınıfı: {bad_class.iloc[0]}")

    # indices sütununu listeye çevir
    df["indices"] = df["indices"].apply(
        lambda x: [i.strip() for i in x.split(";") if i.strip()]
    )

    return df


def get_symbol(symbol: str, path: str | Path | None = None) -> dict:
    """Sembol detaylarını sözlük olarak döndürür. indices anahtarı listedir."""
    row = _cached(path)[1].get(symbol)
    if row is None:
        raise KeyError(f"Sembol bulunamadı: {symbol}")
    return _copy_row(row)


def display_name(symbol: str, path: str | Path | None = None) -> str:
    """Ekranda gösterilecek ad: listedeki şirket adı; sembol listede yoksa sembolün kendisi."""
    row = _cached(path)[1].get(symbol)
    return symbol if row is None else str(row["name"])


def select_symbols(
    index: str | None = None,
    exchange: str | None = None,
    asset_class: str | None = None,
    group: str | None = None,
    path: str | Path | None = None
) -> list[str]:
    """Verilen süzgeçlere uyan sembollerin kodlarını dosyadaki sırayla döndürür."""
    df = _cached(path)[0]  # sadece okunur; kopya gerekmez
    mask = pd.Series(True, index=df.index)

    if index:
        mask &= df["indices"].apply(lambda x: index in x)
    if exchange:
        mask &= (df["exchange"] == exchange)
    if asset_class:
        mask &= (df["asset_class"] == asset_class)
    if group:
        mask &= (df["group"] == group)

    return df.loc[mask, "symbol"].tolist()
