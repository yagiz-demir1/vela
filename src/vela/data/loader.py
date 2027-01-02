"""Fiyat verisi indirme ve yerel önbellek katmanı (G-010, G-046)."""

import json
import threading
import math
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from vela.data import binance, fx_close, market_close, pack_sync, yahoo_errors
from vela.data.atomic import atomic_write_text, atomic_write_with
from vela.data.closed_days import CLOSED_DAYS
from vela.data.filenames import safe_stem
from vela.data.quality import without_stray_closes
from vela.data.symbols import get_symbol
from vela.data.turn import out_of_turn


REQUIRED_COLUMNS = ["open", "high", "low", "close", "volume"]
UNFINISHED = "bitmemis_gun"  # tablonun `attrs`ında kapanışı kesinleşmemiş günler (virgülle); depo dosyasında da durur (G-1061)
UNFINISHED_DAYS = 5  # bu kadar takvim günü sonra sorulduğunda da gelmeyen gün tablodan çıkar (ör. tatile yazılmış yarım mum)
GAP_DAYS = 30  # önbellekteki son günden geriye bu kadar takvim günü içindeki eksik hafta içi günler yeniden istenir (G-1197)
SCALE_DAYS = 5  # son kesin gün kaynakta boşsa ölçek için istenen son günler
UNFINISHED_RETRY = timedelta(hours=1)  # bitmemiş gün en erken bu kadar sonra yeniden istenir (G-1061)
MISSING_RETRY = timedelta(hours=6)  # son bitmiş hafta içi gün eksikse en erken bu kadar sonra yeniden istenir (G-1197)
MISSING_DAYS = 7  # son günü bundan eski sembolün işlemi durmuştur, eksik günü yeniden istenmez
RAW_CLOSE = "raw_close"  # düzeltilmemiş kapanış (11.12); kaynak vermezse boş


def from_yahoo(raw: pd.DataFrame, splits: pd.Series | None = None) -> pd.DataFrame:
    """Yahoo'nun `auto_adjust=False` tablosu → düzeltilmiş OHLCV + `raw_close` (11.12, düzeltilmemiş fiyat).

    Yahoo OHLC'yi bugüne kadarki bölünmelere göre düzeltilmiş verir; "Adj Close" temettüyü de katar. Düzeltilmiş OHLC,
    yfinance `auto_adjust` ile aynı hesapla bulunur: OHLC × (Adj Close / Close). `raw_close` o gün işlem gören fiyattır:
    Close × o günden SONRAKİ bütün bölünme oranlarının çarpımı (bölünme günü yeni fiyattan işlem görür).
    `splits`: bugüne kadarki bütün bölünmeler (tarih → oran). Verilmezse tablonun "Stock Splits" sütunu kullanılır; bu
    sadece tablo bugüne kadar uzanıyorsa doğrudur (sonraki bölünmeler tabloda yoktur).
    Gerekli sütunlar yoksa tablo küçük harfle aynen döner (`_normalize` eksik sütunu açıkça bildirir).
    """
    df = raw.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(col).lower() for col in df.columns]
    if df.empty or not set(REQUIRED_COLUMNS) <= set(df.columns):
        return df
    close = df["close"].astype(float)
    adjusted = df["adj close"].astype(float) if "adj close" in df else close
    # Yahoo gün kapandıktan sonra son satırın "Adj Close"unu bir süre boş verir (12.12, sembol kontrolü). Boş oran sonraki
    # günün oranını alır; son günden sonra olay yoktur: 1 (düzeltilmiş = ham fiyat).
    ratio = (adjusted / close).bfill().fillna(1.0)
    if splits is None:
        splits = df["stock splits"] if "stock splits" in df else pd.Series(dtype=float)
    splits = splits.astype(float)
    splits = splits[splits > 0]
    days = pd.DatetimeIndex(df.index).tz_localize(None) if pd.DatetimeIndex(df.index).tz else pd.DatetimeIndex(df.index)
    split_days = pd.DatetimeIndex(splits.index)
    split_days = split_days.tz_localize(None) if split_days.tz else split_days
    later = pd.Series(1.0, index=df.index)
    for day, value in zip(split_days.normalize(), splits.to_numpy()):
        later[days.normalize() < day] *= value
    out = pd.DataFrame({"open": df["open"] * ratio, "high": df["high"] * ratio, "low": df["low"] * ratio,
                        "close": adjusted.fillna(close * ratio), "volume": df["volume"], "raw_close": close * later}, index=df.index)
    return out[close.notna().to_numpy()]  # kapanışı boş satır (yarım canlı satır): fiyat yok, depoya yazılmaz


def _fetch_yfinance(ticker: str, start: str, end: str) -> pd.DataFrame:
    """yfinance'tan günlük fiyat: bölünme ve temettü düzeltilmiş OHLCV ile düzeltilmemiş kapanış (`from_yahoo`).

    Bitiş bugünden önceyse sonraki bölünmeler tabloda yoktur: bütün bölünme geçmişi ayrıca okunur (bir istek daha).
    Okunamazsa ham kapanış boş bırakılır (yanlış değer yazılmaz).
    Kurun kapanışı ertesi günün açılışıdır (G-1596, `fx_close`): istek birkaç gün sonrasını da alır, fazlası atılır.
    """
    import yfinance as yf

    rate = fx_close.is_rate(ticker)
    until = f"{pd.Timestamp(end) + fx_close.MAX_GAP:%Y-%m-%d}" if rate else end
    df = yahoo_errors.download(ticker, start=start, end=until, auto_adjust=False, actions=True)
    if rate and not df.empty:
        df = fx_close.true_closes(ticker, df)
        days = pd.DatetimeIndex(df.index)
        df = df[(days.tz_localize(None) if days.tz else days) < pd.Timestamp(end)]
    splits = None
    if pd.Timestamp(end) <= pd.Timestamp.now().normalize():
        try:
            with out_of_turn():  # G-1081: bu da bir Yahoo isteği; toplu işte hesap sırası beklerken bırakılır
                splits = yf.Ticker(ticker).splits
        except Exception:  # bölünme geçmişi alınamadı: ham kapanış bilinmiyor
            out = from_yahoo(df)
            if RAW_CLOSE in out.columns:
                out[RAW_CLOSE] = float("nan")
            return out
    return from_yahoo(df, splits)


# Yahoo'da kodun ilk günleri başka şirketin, başka para biriminin ya da donuk fiyatı olan semboller → doğru verinin ilk
# günü. G-996: LIN.DE öncesi Praxair'in bozuk serisi (2007'de günde %790 oynar); eski Linde AG'nin fiyatı Yahoo'da yok.
# RRTL.DE Frankfurt'a gelmeden önce 67,15'te donuk. G-1067 (23.12.2026, bütün katalog): Japon hisselerinde bugünkü şirket
# borsaya girmeden önceki eski seri (9201.T bir günde 1.915 kat); ABD'de ana listelemeden önce günlerin %60–95'i donuk.
# ERBOS.IS (G-1590): 31.05.2004 öncesinde temettü çarpanı eksi, fiyatlar eksi.
FIRST_DAY = {symbol: pd.Timestamp(day) for symbol, day in {
    "LIN.DE": "2018-10-29", "RRTL.DE": "2013-04-30", "BC8.DE": "2000-03-30",
    "9201.T": "2012-09-19", "8766.T": "2005-09-29", "3436.T": "2005-11-17", "7832.T": "2005-09-29",
    "2269.T": "2009-04-01", "8309.T": "2001-01-04", "3382.T": "2005-09-01", "4188.T": "2005-10-03",
    "BGEO.L": "2012-02-28", "BTRW.L": "2002-03-07", "SHEL.L": "2005-07-20", "EDV.L": "2021-06-14",
    "FER": "2024-05-09", "FERG": "2021-03-08", "AMCR": "2019-06-11", "SW": "2024-07-08",
    "ERBOS.IS": "2004-05-31"}.items()}

# G-1067: Yahoo'nun ayrılma, birleştirme ya da para birimi değişikliğini yanlış işlediği günler → o günün gerçek getirisi
# (kapanış / önceki kapanış). Önceki fiyatlar buna göre ölçeklenir. Dağıtılan hissenin değeri bilinmeyen günlerde (DHR, JCI,
# NC, XRX, EXPE, ITT, VTR, SVT.L, SMIN.L, UTDI.DE, BGEO.L, CPG.L, III.L) o günün endeks getirisi yazılır: hata %30–60'tan
# birkaç puana iner, ama o tek gün gerçek ölçüm değildir. Ötekiler ham kapanıştan ya da
# kesin birim/bölünme katından (DB1.DE 11.06.2007'de 1'e 2: Yahoo −%49 gösterir).
STEP_RETURNS: dict[str, dict[str, float]] = {
    "DHR": {"2016-07-05": 0.9932}, "JCI": {"2007-07-02": 1.0107}, "NC": {"2017-10-02": 1.0039},
    "XRX": {"2017-01-03": 1.0085}, "EXPE": {"2011-12-21": 1.0019}, "ITT": {"2011-11-01": 0.9721},
    "VTR": {"2015-08-18": 0.9974}, "SSP": {"2025-12-08": 1.0391},
    "SVT.L": {"2006-10-09": 1.0049}, "SMIN.L": {"2007-06-18": 0.9957}, "CPG.L": {"2003-07-22": 1.0088},
    "BGEO.L": {"2018-05-29": 0.9874},
    "IHG.L": {"2005-06-27": 1.0029, "2005-06-28": 1.0115, "2016-05-05": 0.9978, "2016-05-09": 1.0067, "2016-05-10": 1.0167},
    "PCT.L": {"2009-01-02": 1.0420, "2011-04-29": 1.0000, "2011-05-03": 1.0102, "2013-01-02": 1.0297},
    "III.L": {"2009-01-02": 1.0288, "2009-05-28": 0.9935}, "DPLM.L": {"2000-04-18": 1.0840},
    "DB1.DE": {"2001-06-01": 0.9895, "2007-06-11": 1.0120}, "AIXA.DE": {"2000-06-14": 1.0260},
    "FRE.DE": {"2001-03-14": 0.9950, "2001-03-15": 0.9950, "2001-06-11": 1.0320}, "UTDI.DE": {"2001-09-25": 0.9927}}


# `STEP_RETURNS` günlerinden bölünme ya da birim değişikliği olanlar: önceki hacim de çevrilir (fiyat × hacim korunur).
# Kanıt: o günden sonra hacim yaklaşık aynı katla değişiyor. Ayrılma ve bedelli günlerinde hacim aynı kalır.
VOLUME_TOO = {"PCT.L": {"2009-01-02", "2011-04-29", "2011-05-03", "2013-01-02"}, "DB1.DE": {"2007-06-11"},
              "AIXA.DE": {"2000-06-14"}, "FRE.DE": {"2001-06-11"}}


# G-2120: borsanın bütün işlemlerini sonradan iptal ettiği günler. O günün kapanışından işlem yapılamazdı ve ertesi açılışın
# baz fiyatı değildir: 15.02.2023'te 259 BIST hissesinden 224'ü 08.02'ye göre %10 sınırını aşar, 07.02'ye göre hiçbiri aşmaz.
CANCELLED_DAYS = {"BIST": pd.DatetimeIndex(["2023-02-08"])}


def real_sessions(ticker: str, df: pd.DataFrame) -> pd.DataFrame:
    """Borsanın iptal ettiği (`CANCELLED_DAYS`) ve kapalı olduğu (`CLOSED_DAYS`, hacimsiz satır; G-2131) günler olmadan tablo;
    öyle bir gün yoksa tablo aynen döner. Xetra fonunda hacimsiz her gün atılır (G-2313): işlem olmayan günde Yahoo
    avro yerine dolar fiyatını yazıyor (SXR8.DE 24.10.2025: %16 yukarıda, ertesi gün eski yerinde)."""
    fund = False
    try:
        info = get_symbol(ticker)
        exchange, fund = info["exchange"], info["asset_class"] == "fon" and info["exchange"] == "XETRA"
    except KeyError:  # listeden çıkmış eski üye
        exchange = "BIST" if ticker.endswith(".IS") else ""
    if df.empty or exchange not in CLOSED_DAYS:
        return df
    # Hacmi bilinmeyen tabloda (paketin kapanış tablosu) tatil satırı ayrılamaz; paket zaten ayıklanmış yazılır.
    wrong = df.index.isin(CLOSED_DAYS[exchange]) & ~(df["volume"] > 0).to_numpy() if "volume" in df else np.zeros(len(df), bool)
    if exchange in CANCELLED_DAYS:
        wrong |= df.index.isin(CANCELLED_DAYS[exchange])
    if fund and "volume" in df:
        wrong |= (df["volume"] == 0).to_numpy()
    return df[~wrong] if wrong.any() else df


def own_days(ticker: str, df: pd.DataFrame) -> pd.DataFrame:
    """Tablonun `FIRST_DAY`'den önceki ve iptal edilen günleri atılmış, `STEP_RETURNS` günleri düzeltilmiş hâli; öteki
    sembollerde tablo aynen döner. İki kez uygulamak bir şey değiştirmez."""
    df = real_sessions(ticker, df)
    first = FIRST_DAY.get(ticker)
    if first is not None and not df.empty and df.index[0] < first:
        df = df[df.index >= first]
    for day, move in STEP_RETURNS.get(ticker, {}).items():
        close = df["close"].dropna()
        at = close.index.searchsorted(pd.Timestamp(day))
        if at == 0 or at == len(close) or close.index[at] != pd.Timestamp(day):
            continue
        factor = float(close.iloc[at]) / move / float(close.iloc[at - 1])
        if abs(factor - 1) > 1e-3:
            prices = ["open", "high", "low", "close"]
            df = df.copy()
            df[prices] = df[prices].astype(float)
            df.loc[df.index < pd.Timestamp(day), prices] *= factor
            if day in VOLUME_TOO.get(ticker, ()):
                df["volume"] = df["volume"].astype(float)
                df.loc[df.index < pd.Timestamp(day), "volume"] /= factor
    return df


def _normalize(raw: pd.DataFrame | None) -> pd.DataFrame:
    """Kaynaktan gelen veriyi küçük harfli OHLCV sütunlarına ve tarih indeksine çevirir; boşsa boş tablo."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS + [RAW_CLOSE])
    df = raw.copy()
    df.columns = [str(col).lower() for col in df.columns]
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Veride gerekli sütunlar eksik: {missing}")
    if RAW_CLOSE not in df.columns:
        df[RAW_CLOSE] = float("nan")
    df = df[REQUIRED_COLUMNS + [RAW_CLOSE]]
    df.index = pd.to_datetime(df.index)
    return df


def _read_coverage(meta_path: Path, cached: pd.DataFrame) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """Önbellekte hangi tarih aralığının daha önce istendiğini okur (yoksa verinin ilk ve son günü)."""
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return pd.Timestamp(meta["start"]), pd.Timestamp(meta["end"])
    if cached.empty:
        return None
    return cached.index.min(), cached.index.max()


def _read_spliced(meta_path: Path) -> str | None:
    """Önbellek yazılırken paketteki düzeltmenin sürümü (G-990)."""
    return json.loads(meta_path.read_text(encoding="utf-8")).get("spliced") if meta_path.exists() else None


def _pack_checked(meta_path: Path) -> bool:
    """Önbellek veri paketiyle bir kez karşılaştırıldı mı (G-1391)?"""
    return bool(json.loads(meta_path.read_text(encoding="utf-8")).get("pack_checked")) if meta_path.exists() else False


def _differs_from_pack(ticker: str, cached: pd.DataFrame) -> bool | None:
    """Önbellekte pakette olan bir gün eksik mi ya da ölçek bir yerde kırılıyor mu (G-1391)? Paket yoksa, bütün olarak
    doğrulanmadıysa ya da sembol pakette değilse None: karşılaştırma sonraya kalır.

    G-1390 öncesinde yarım inmiş paket önbelleğe kalıcı boşluk ya da sahte bölünme düşüşü yazabiliyordu; önbellek
    yalnız son günlerini yenilediği için kendiliğinden düzelmiyordu. Baştan sona aynı oranda fark hata değildir:
    paketten sonra temettü verilmiştir."""
    if not pack_sync.verified():
        return None
    data = own_days(ticker, pack_sync.stored(ticker))
    days, known = _valid_days(data), _valid_days(cached)
    if not len(days) or not len(known):
        return None
    days = days[(days >= known[0]) & (days <= known[-1])]
    if len(days.difference(known)):
        return True
    ratio = cached.loc[days, "close"].astype(float) / data.loc[days, "close"].astype(float)
    return bool(len(ratio)) and bool((ratio / ratio.iloc[-1] - 1).abs().max() > PACK_RTOL)


def _write_meta(meta_path: Path, start: pd.Timestamp, end: pd.Timestamp, spliced: str | None,
                fetched: datetime, unfinished: list[pd.Timestamp], pack_checked: bool = False) -> None:
    meta = {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"),
            "fetched": fetched.isoformat(timespec="seconds"),
            "unfinished": [day.strftime("%Y-%m-%d") for day in unfinished]}
    if spliced:
        meta["spliced"] = spliced
    if pack_checked:
        meta["pack_checked"] = True
    atomic_write_text(meta_path, json.dumps(meta), newline="")


def _record_attempt(meta_path: Path, now: datetime) -> None:
    """Kaynağa soruldu ama cevap gelmedi: sonraki deneme `UNFINISHED_RETRY` sonra."""
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["fetched"] = now.isoformat(timespec="seconds")
    atomic_write_text(meta_path, json.dumps(meta), newline="")


def _read_unfinished(ticker: str, cache_dir: str | Path) -> tuple[list[pd.Timestamp], datetime] | None:
    """(kapanışı kesinleşmemiş günler, kaynağa son sorulan an); böyle gün yoksa None (G-1061).

    G-1061 öncesi kayıtta bu bilgi yoktur: dosyanın değişme zamanı indirme anı sayılır (son gün o anda açık mıydı) ve
    kayıt bir kez yeni biçimde yazılır."""
    stem = safe_stem(ticker)
    meta_path, cache_path = Path(cache_dir) / f"{stem}.json", Path(cache_dir) / f"{stem}.csv"
    if not meta_path.exists() or not cache_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if "fetched" not in meta:
        fetched = datetime.fromtimestamp(meta_path.stat().st_mtime, UTC)
        days = _open_days(ticker, _read_cache(cache_path), fetched)
        meta |= {"fetched": fetched.isoformat(timespec="seconds"), "unfinished": [f"{day:%Y-%m-%d}" for day in days]}
        atomic_write_text(meta_path, json.dumps(meta), newline="")
    if not meta["unfinished"]:
        return None
    return [pd.Timestamp(day) for day in meta["unfinished"]], datetime.fromisoformat(meta["fetched"])


def _retry_due(ticker: str, pending: tuple[list[pd.Timestamp], datetime], now: datetime) -> bool:
    """Bitmemiş günler yeniden istenmeli mi: biri artık bittiyse ve bittikten sonra hiç sorulmadıysa hemen, yoksa
    `UNFINISHED_RETRY` geçince."""
    days, asked = pending
    return now - asked >= UNFINISHED_RETRY or any(
        market_close.is_final(ticker, day, now) and not market_close.is_final(ticker, day, asked) for day in days)


def _mark(df: pd.DataFrame, days: list[pd.Timestamp]) -> pd.DataFrame:
    """Tabloda satırı olan bitmemiş günleri `attrs`a yazar."""
    days = [day for day in days if day in df.index]
    if days:
        df.attrs[UNFINISHED] = ",".join(f"{day:%Y-%m-%d}" for day in days)
    return df


def unfinished_days(df: pd.DataFrame) -> set[pd.Timestamp]:
    """Tablodaki, kapanışı kesinleşmemiş günler: fiyatları gün içindendir."""
    return {pd.Timestamp(day) for day in str(df.attrs.get(UNFINISHED) or "").split(",") if day}


def needs_final_close(ticker: str, now: datetime | None = None, cache_dir: str | None = None) -> bool:
    """Bitmemiş gün artık bitti ve yeniden istenmeli mi (web: dosya taze görünse de indirilir)? Kurda paketin düzeltmesi
    değiştiyse de (G-1596)."""
    now = now or datetime.now(UTC)
    cache_dir = cache_dir or os.environ.get("VELA_CACHE_DIR", ".cache/prices")
    try:
        if fx_close.is_rate(ticker):
            meta_path, version = Path(cache_dir) / f"{safe_stem(ticker)}.json", pack_sync.spliced_version(ticker)
            if version and meta_path.exists() and _read_spliced(meta_path) != version:
                return True
        found = _read_unfinished(ticker, cache_dir)
    except (OSError, ValueError):  # yarım ya da bozuk kayıt: dosyanın yaşı karar verir, istek düşmez
        return False
    return found is not None and any(market_close.is_final(ticker, day, now) for day in found[0]) \
        and _retry_due(ticker, found, now)


_INT64_LIMIT = 9.2e18


def _parse_plain_csv(cache_path: Path) -> pd.DataFrame | None:
    """Programın kendi yazdığı düz önbellek dosyası (gün indeksi, sayı sütunları) Arrow okuyucusuyla; değilse None."""
    import pyarrow as pa
    from pyarrow import csv

    table = csv.read_csv(cache_path, read_options=csv.ReadOptions(use_threads=False))
    names = table.column_names
    days = table.column(0) if names else None
    if len(names) < 2 or len(set(names)) != len(names) or table.num_rows == 0 or days.null_count \
            or not pa.types.is_date32(days.type):
        return None
    columns = {}
    for name in names[1:]:
        column = table.column(name)
        if pa.types.is_null(column.type):  # hep boş sütun
            columns[name] = np.full(table.num_rows, np.nan)
        elif pa.types.is_float64(column.type) or pa.types.is_int64(column.type):
            values = column.to_numpy()  # boş hücre → NaN (tam sayı sütunu o zaman ondalıklı olur: pandas gibi)
            if values.dtype == np.dtype("float64") and np.any(np.isfinite(values) & (np.abs(values) >= _INT64_LIMIT)):
                return None  # int64'e sığmayan tam sayı yazısını pandas başka türle okur; ayırt edilemez
            columns[name] = values
        else:
            return None
    index = pd.DatetimeIndex(days.to_numpy().astype("datetime64[us]"), name=names[0] or None)
    return pd.DataFrame(columns, index=index)


def _parse_cache_csv(cache_path: Path) -> pd.DataFrame:
    """`pd.read_csv(cache_path, index_col=0, parse_dates=True, float_precision="round_trip")` ile aynı tablo.

    G-1081: düz dosyada Arrow okuyucusu kullanılır (25 yıllık dosyada 20 → 5 ms). İkisi de ondalık yazıyı en yakın
    sayıya çevirir: değerler bit bit aynıdır (`tests/test_hiz_g1081.py`). Arrow'un başka türlü okuduğu ya da okuyamadığı
    her dosyada (saatli gün, metin sütunu, yarım satır…) pandas okur; hata da onunki olur."""
    try:
        frame = _parse_plain_csv(cache_path)
    except Exception:  # noqa: BLE001 (Arrow okuyamadı: pandas dener)
        frame = None
    if frame is None:
        frame = pd.read_csv(cache_path, index_col=0, parse_dates=True, float_precision="round_trip")
    return frame


_CSV_MEMO: dict[tuple, pd.DataFrame] = {}
_CSV_MEMO_MAX = 64
_CSV_MEMO_LOCK = threading.Lock()  # web sunucusu sembolleri aynı anda indirir (08.12)


def _read_cache_csv(cache_path: Path) -> pd.DataFrame:
    """Önbellek CSV'sini okur; aynı dosya (yol, değişme zamanı, boyut) bu süreçte tekrar okunmaz.

    Toplu çalıştırmada aynı varlık her strateji için yeniden yükleniyordu; okuma süresinin yarısı buydu.
    Dosya değişirse (yeni veri eklenirse) anahtar değişir ve yeniden okunur. Her çağrı bir kopya döndürür.
    float_precision="round_trip": okunan değerler kaynaktan gelenlerle bit bit aynıdır (G-049 incelemesi).
    """
    stat = cache_path.stat()
    key = (str(cache_path.resolve()), stat.st_mtime_ns, stat.st_size)
    with _CSV_MEMO_LOCK:
        frame = _CSV_MEMO.get(key)
    if frame is None:
        frame = _parse_cache_csv(cache_path)
        with _CSV_MEMO_LOCK:
            while len(_CSV_MEMO) >= _CSV_MEMO_MAX:
                _CSV_MEMO.pop(next(iter(_CSV_MEMO)))
            _CSV_MEMO[key] = frame
    return frame.copy()


TAIL_ROWS = 400  # önbellek dosyasının sonunda bundan çok satır değiştiyse dosya baştan yazılır
_TAIL_WINDOW = 256 * 1024  # sondaki satırlar dosyanın son bu kadar baytında aranır


def _read_cache(cache_path: Path) -> pd.DataFrame:
    """Önbellekteki tablo; dosya yoksa ya da yarım kalmışsa boş tablo, sembol baştan indirilir (G-1392).

    Yazılırken kapanan program ya da dolan disk dosyayı satır ortasında bırakabiliyordu; tarihi yarım kalan satır her
    okumayı düşürüyor, sembol bir daha güncellenmiyordu. Dosyayı okuyamamak (başka program tutuyor) yine hatadır."""
    if not cache_path.exists():
        return _normalize(None)
    with open(cache_path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - 1))
        if handle.read() != b"\n":
            return _normalize(None)
    try:
        frame = _read_cache_csv(cache_path)
    except ValueError:  # pandas'ın biçim hataları ve bozuk UTF-8
        return _normalize(None)
    broken = not isinstance(frame.index, pd.DatetimeIndex) or not set(REQUIRED_COLUMNS) <= set(frame.columns)
    return _normalize(None) if broken else frame


def _forget_cache_csv(cache_path: Path) -> None:
    """Dosyanın bellekteki okuma kaydını siler: yazıldıktan sonra boyutu ve (kaba saatli diskte) zamanı aynı kalabilir."""
    path = str(cache_path.resolve())
    with _CSV_MEMO_LOCK:
        for key in [key for key in _CSV_MEMO if key[0] == path]:
            del _CSV_MEMO[key]


def _plain(frame: pd.DataFrame) -> bool:
    """Tablo satır satır, öteki satırlardan bağımsız biçimlenir mi: sayı sütunları ve saati olmayan gün indeksi.
    (Saatli tek bir gün bütün indeksin yazılışını değiştirir; metin sütununda satır sonu olabilir.)"""
    index = frame.index
    return (isinstance(index, pd.DatetimeIndex) and index.tz is None and len(frame.columns) > 0 and frame.columns.is_unique
            and all(dtype in (np.dtype("float64"), np.dtype("int64")) for dtype in frame.dtypes)
            and bool((index == index.normalize()).all()))


def _same_rows(old: pd.DataFrame, new: pd.DataFrame) -> int:
    """Baştan kaç satır iki tabloda da aynı yazılır (aynı gün, aynı değerler; 0.0 ile -0.0 ayrı sayılır)."""
    count = min(len(old), len(new))
    same = old.index[:count].to_numpy() == new.index[:count].to_numpy()
    for column in old.columns:
        a, b = old[column].to_numpy()[:count], new[column].to_numpy()[:count]
        if a.dtype == np.dtype("float64"):
            same &= (a.view("int64") == b.view("int64")) | (np.isnan(a) & np.isnan(b))
        else:
            same &= a == b
    return count if same.all() else int(np.argmin(same))


def _rewrite_tail(cache_path: Path, merged: pd.DataFrame) -> bool:
    """Önbellek dosyasının sadece değişen son satırlarını yeniden biçimler; yapamadıysa (dosya baştan yazılmalı) False.

    Dosyadaki tablo ile `merged` baştan `keep` satır aynıysa dosyanın o kısmı zaten `merged.to_csv`'nin yazacağı
    baytlardır; kalan satırlar aynı biçimleyiciyle yazılıp dosyanın sonuna konur. Biçimin tuttuğu, dosyadaki son ortak
    satırın yeniden biçimlenmiş hâliyle bayt bayt karşılaştırılmasıyla denetlenir (başka satır sonu, başka sürüm)."""
    if not cache_path.exists():
        return False
    old = _read_cache_csv(cache_path)
    if not (_plain(old) and _plain(merged)) or list(old.columns) != list(merged.columns) \
            or list(old.dtypes) != list(merged.dtypes) or old.index.name != merged.index.name:
        return False  # başlık ya da sütunların yazılışı değişiyor
    keep = _same_rows(old, merged)
    if keep == len(old) == len(merged):
        return True  # dosya zaten bu tablo
    dropped = len(old) - keep
    if keep == 0 or dropped > TAIL_ROWS or len(merged) - keep > TAIL_ROWS:
        return False
    with open(cache_path, "rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        start = max(0, size - _TAIL_WINDOW)
        handle.seek(start)
        block = handle.read()
        # Sondan sayılan satır sonları: 1. dosyanın sonu, (dropped + 1). son ortak satırın sonu, (dropped + 2). o satırın başı.
        ends, at = [], len(block)
        for _ in range(dropped + 2):
            at = block.rfind(b"\n", 0, at)
            if at < 0:
                return False
            ends.append(at)
        if ends[0] != len(block) - 1:
            return False  # dosya satır sonuyla bitmiyor (yarım yazılmış)
        anchor = block[ends[dropped + 1] + 1:ends[dropped] + 1]
        if anchor != merged.iloc[keep - 1:keep].to_csv(header=False).encode("utf-8"):
            return False
        handle.seek(0)
        content = handle.read(start + ends[dropped] + 1)
    if keep < len(merged):
        content += merged.iloc[keep:].to_csv(header=False).encode("utf-8")
    atomic_write_with(cache_path, lambda temp: temp.write_bytes(content))  # G-1392: yarım dosya kalmaz
    return True


def _save_cache_csv(cache_path: Path, merged: pd.DataFrame) -> None:
    """Önbellek dosyasını `merged.to_csv(cache_path)` ile bayt bayt aynı hâle getirir.

    G-1081: her güncellemede 27 yıllık dosya baştan yazılıyordu (sembol başına 60–80 ms). Çoğu güncellemede sadece son
    birkaç gün değişir: o zaman yalnız o satırlar biçimlenir (`_rewrite_tail`), hiçbir şey değişmediyse dosyaya dokunulmaz."""
    try:
        done = _rewrite_tail(cache_path, merged)
    except (OSError, ValueError, TypeError):  # okunamayan ya da beklenmeyen biçimli dosya: baştan yazılır
        done = False
    if not done:
        atomic_write_with(cache_path, merged.to_csv)
    _forget_cache_csv(cache_path)


_SCALE_RTOL = 1e-6
PACK_RTOL = 2e-4  # önbellek ile paketin oranı günden güne bundan çok değişiyorsa ölçek kırıktır (paketin yuvarlaması ≤ 2e-5)
HOLE_RTOL = 1e-4  # son kesin günden eski günlerde (eksik günün iki yanı, boş son gün yerine bakılan gün): paketin yuvarlaması (≤ 2e-5) fark sayılmaz


def _valid_days(cached: pd.DataFrame) -> pd.DatetimeIndex:
    """Önbellekte kapanışı geçerli (boş değil, > 0) günler; ölçek karşılaştırması bunlarla yapılır."""
    if cached.empty:
        return pd.DatetimeIndex([])
    close = pd.to_numeric(cached["close"], errors="coerce")
    return cached.index[(close > 0).to_numpy()]


def _same_scale(cached: pd.DataFrame, fresh: pd.DataFrame, day: pd.Timestamp, rtol: float = _SCALE_RTOL) -> bool:
    """Önbellekteki gün ile yeni indirilen aynı gün aynı ölçekte mi (kapanışların göreli farkı ≤ `rtol`)?"""
    if day not in fresh.index:
        return False
    old, new = float(cached.at[day, "close"]), float(fresh.at[day, "close"])
    return math.isclose(old, new, rel_tol=rtol, abs_tol=0.0)


def _last_asked(meta_path: Path) -> datetime | None:
    """Son günlerin kaynağa en son sorulduğu an; kayıt yoksa (G-1061 öncesi biçimde de) None."""
    fetched = json.loads(meta_path.read_text(encoding="utf-8")).get("fetched") if meta_path.exists() else None
    return datetime.fromisoformat(fetched) if fetched else None


def _missing_last_day(ticker: str, valid: pd.DatetimeIndex, end: pd.Timestamp, meta_path: Path,
                      now: datetime) -> pd.Timestamp | None:
    """İstenen aralıktaki son bitmiş hafta içi gün (kriptoda her gün) önbellekte yoksa ve yeniden sorma zamanı geldiyse
    o gün (G-1197).

    Yahoo biten günü sabaha kadar boş verebilir, sabah erken açılan programda da o günün seansı henüz yoktur; aralık
    "indirildi" sayıldığı için ikisi de ertesi güne kadar gelmiyordu. Tatil ayırt edilemez: `MISSING_RETRY` aralıkla
    boşuna sorulur.
    """
    if not len(valid) or not meta_path.exists():
        return None
    fetched = _last_asked(meta_path)
    if fetched is None or now - fetched < MISSING_RETRY:
        return None
    newest = min(pd.Timestamp(now.date()), end - pd.Timedelta(days=1))
    days = pd.date_range if binance.is_crypto(ticker) else pd.bdate_range
    for day in reversed(days(newest - pd.Timedelta(days=MISSING_DAYS), newest)):
        if market_close.is_final(ticker, day, now):
            if pd.Timestamp(now.date()) - day > pd.Timedelta(days=MISSING_DAYS):
                return None  # geçmiş bir aralık (ör. tatilde biten): o gün artık gelmez
            late = valid[-1] < day and day - valid[-1] <= pd.Timedelta(days=MISSING_DAYS)
            return day if late else None
    return None


def _tail_start(settled: pd.DatetimeIndex) -> pd.Timestamp:
    """Yeni günler hangi günden başlayarak istenir: son kesin gün; son `GAP_DAYS` günde eksik hafta içi gün varsa
    ilk eksikten önceki gün (G-1197).

    Yahoo biten günü saatlerce boş verebilir; ertesi gün gelince istek ondan sonra başlar ve boş gün hiç dolmazdı.
    Tatil de eksik görünür: istek sayısı artmaz, aynı istek birkaç hafta geriden başlar.
    """
    last = settled[-1]
    recent = settled[settled >= last - pd.Timedelta(days=GAP_DAYS)]
    missing = pd.bdate_range(recent[0], last).difference(recent.normalize())
    return recent[recent < missing[0]][-1] if len(missing) else last


def _new_rows(cached: pd.DataFrame, tail: pd.DataFrame, settled: pd.DatetimeIndex) -> pd.DataFrame:
    """Yeni parçadan önbelleğe girecek satırlar: son kesin gün ve sonrası, bir de aradaki eksik günler (G-1197).

    Eksik gün, iki yanındaki kesin günler parçada önbellektekiyle aynıysa alınır: eski günler başka ölçekteki gece
    paketinden gelmiş olabilir. Eldeki eski günler değişmez."""
    keep = tail.index >= settled[-1]
    for i, day in enumerate(tail.index):
        at = settled.searchsorted(day)
        if keep[i] or at == 0 or settled[at] == day:
            continue
        keep[i] = all(near in tail.index and _same_scale(cached, tail, near, HOLE_RTOL)
                      for near in (settled[at - 1], settled[at]))
    return tail[keep]


def _open_days(ticker: str, data: pd.DataFrame, now: datetime) -> list[pd.Timestamp]:
    """Yeni inen tablonun son geçerli günü `now` anında bitmemişse o gün."""
    valid = _valid_days(data)
    return [valid[-1]] if len(valid) and not market_close.is_final(ticker, valid[-1], now) else []


def forget_latest_day(ticker: str, cache_dir: str | None = None) -> bool:
    """Önbelleğin kapsadığı aralığı son geçerli güne kısaltır: sonraki `load_prices` o günü ve sonrasını yeniden
    indirir (Ayarlar → "Şimdi güncelle", 10.12; aynı gün içinde önbellek aralığı kapsadığı için kaynak çağrılmıyordu).
    Döner: önbellekte sembol varsa True."""
    cache_dir = cache_dir or os.environ.get("VELA_CACHE_DIR", ".cache/prices")
    stem = safe_stem(ticker)
    cache_path, meta_path = Path(cache_dir) / f"{stem}.csv", Path(cache_dir) / f"{stem}.json"
    if not cache_path.exists() or not meta_path.exists():
        return False
    _read_unfinished(ticker, cache_dir)  # eski biçimli kaydın indirme anı, dosya yeniden yazılmadan saklanır
    valid = _valid_days(_read_cache(cache_path))
    if not len(valid):
        meta_path.unlink()
        return True
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["end"] = min(pd.Timestamp(meta["end"]), valid[-1]).strftime("%Y-%m-%d")
    atomic_write_text(meta_path, json.dumps(meta), newline="")  # G-1081: yarım yazılmış kayıt okunmasın
    return True


def load_prices(
    ticker: str,
    start: str,
    end: str,
    source: Callable[..., pd.DataFrame] | None = None,
    cache_dir: str | None = None,
    now: datetime | None = None,
) -> pd.DataFrame:
    """Tarih indeksli OHLCV fiyat verisini varlık başına artımlı önbellekle yükler (G-010, G-046).

    Önbellek varlık başına tek dosyadır ({ticker}.csv) ve yanında daha önce istenen tarih aralığını
    tutan {ticker}.json bulunur. İstenen aralık bu aralığın içindeyse kaynak çağrılmaz; dışında kalan
    baş ya da son kısım varsa sadece o kısım indirilip birleştirilir (aynı tarihte yeni veri geçerli).
    Dönen veri [start, end) aralığıdır (yfinance gibi bitiş günü hariç); aynı istek önbelleğin
    geçmişinden bağımsız olarak hep aynı veriyi verir.
    Not: aralığın kaydı tatil ve hafta sonları yüzünden gereksiz indirme yapılmasını önler.

    Düzeltilmiş fiyatlar (auto_adjust): veri sağlayıcı her yeni temettü ve bölünmede geçmiş fiyatları
    yeniden ölçekler. Eski ölçekteki önbellek parçası yeni ölçekteki parçayla birleşirse birleşme gününde
    sahte bir sıçrama oluşur (2'ye 1 bölünmede −%50). Bu yüzden eksik kısım indirilirken önbellekteki
    son (baş kısımda ilk) geçerli gün de yeniden indirilir; o günün kapanışı değişmişse bütün aralık
    yeniden indirilir ve önbellek baştan yazılır.

    Bitmemiş gün (G-1061): son gün piyasası kapanmadan indiyse kapanışı o anki fiyattır. Kayda "unfinished" yazılır;
    gün bitince (bitmeden önce en erken `UNFINISHED_RETRY` sonra) aralık kapsansa da yeniden istenir. Ölçek
    karşılaştırması bu günle değil, önceki günle yapılır. `now` testler içindir.
    """
    now = now or datetime.now(UTC)
    if cache_dir is None:
        # Klasör verilmezse VELA_CACHE_DIR (testler geçici klasöre ayarlar), yoksa .cache/prices.
        cache_dir = os.environ.get("VELA_CACHE_DIR", ".cache/prices")
    # G-621: gerçek kaynakta önce gece hazırlanan veri paketi; paketten sonraki günler ve paketsiz sembol Yahoo'dan.
    # G-1471: kripto pakette ve Yahoo'da değil, Binance'in arşivindedir.
    own_source = binance.fetch_daily if binance.is_crypto(ticker) else pack_sync.pack_first(_fetch_yfinance)
    read = source if source is not None else own_source

    def fetch(symbol: str, first: str, last: str) -> pd.DataFrame:
        if source is None:  # Yahoo beklenirken hesap sırasını `yahoo_errors.download` bırakır (paket okuması hesaptır)
            return own_days(symbol, _normalize(read(symbol, first, last)))
        with out_of_turn():  # G-1082: verilen kaynak (testler, betikler) baştan sona beklemedir
            raw = read(symbol, first, last)
        return own_days(symbol, _normalize(raw))

    req_start, req_end = pd.Timestamp(start), pd.Timestamp(end)
    stem = safe_stem(ticker)  # Windows: CON.DE gibi ayrılmış adlar (filenames.py)
    cache_path = Path(cache_dir) / f"{stem}.csv"
    meta_path = Path(cache_dir) / f"{stem}.json"

    cached = own_days(ticker, _read_cache(cache_path))
    coverage = _read_coverage(meta_path, cached)
    if not cached["close"].notna().any():  # eksi fiyat (Nisan 2020 petrol) gerçek veridir, boş sayılmaz
        coverage = None  # G-909: boş önbellek "bu aralık indirildi" demek değildir (eski sürüm ağ hatasında yazıyordu)
    # G-990: paketteki bazı semboller ikinci kaynakla düzeltilir; önbellek başka bir düzeltme sürümüyle yazıldıysa
    # bir kez yenilenir. Ölçek karşılaştırması bunu göremez: son günler aynıdır.
    spliced = pack_sync.spliced_version(ticker) if source is None else None
    outdated = bool(spliced) and _read_spliced(meta_path) != spliced
    checked = _pack_checked(meta_path)
    if source is None and coverage is not None and not checked:  # G-1391: eski yarım paketin izi bir kez aranır
        differs = _differs_from_pack(ticker, cached)
        outdated = outdated or bool(differs)
        checked = differs is False
        if checked and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8")) | {"pack_checked": True}
            atomic_write_text(meta_path, json.dumps(meta), newline="")
    if (RAW_CLOSE not in cached.columns or outdated) and coverage is not None:
        # 11.12 öncesi önbellek düzeltilmemiş kapanışı tutmuyor: önbelleğin ve isteğin bütün aralığı bir kez baştan
        # indirilir. İndirilemezse (ağ yok) istek önbellekteyse eski veri döner, yazılmaz; sonraki çağrı yeniden dener.
        span_start, span_end = min(req_start, coverage[0]), max(req_end, coverage[1])
        try:
            fresh = fetch(ticker, span_start.strftime("%Y-%m-%d"), span_end.strftime("%Y-%m-%d"))
        except Exception:
            if coverage[0] <= req_start and req_end <= coverage[1]:
                old = cached.loc[(cached.index >= req_start) & (cached.index < req_end)].copy()
                if old.empty:
                    raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.") from None
                left = _read_unfinished(ticker, cache_dir)
                return _mark(old, left[0]) if left else old
            raise
        # Kaynak kapalıyken paket önbellekten geride olabilir: eldeki son günler silinmez, sonraki çağrı yeniden dener.
        # Kapanışı henüz bilinmeyen gün (kurda hafta sonu boyunca cuma, G-1596) geride kalmak sayılmaz.
        settled_end = next((day for day in reversed(cached.index) if market_close.is_final(ticker, day, now)), None)
        behind = outdated and not fresh.empty and settled_end is not None and fresh.index[-1] < settled_end
        if not fresh.empty and not behind:
            cached, coverage = fresh, (span_start, span_end)
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            _save_cache_csv(cache_path, cached)
            checked = checked or (source is None and pack_sync.verified())
            _write_meta(meta_path, span_start, span_end, spliced, now, _open_days(ticker, cached, now), checked)
            cached = _read_cache_csv(cache_path)
        elif RAW_CLOSE not in cached.columns:
            cached = cached.assign(**{RAW_CLOSE: float("nan")})

    pending = _read_unfinished(ticker, cache_dir) if coverage is not None else None
    # Aralık zaten elde, sadece bitmemiş ya da eksik gün yeniden soruluyor: kaynak kapalıysa eldeki tablo döner.
    late = _missing_last_day(ticker, _valid_days(cached), req_end, meta_path, now) if coverage is not None else None
    only_retry = (pending is not None or late is not None) and coverage[0] <= req_start and req_end <= coverage[1]

    received: list[pd.DataFrame] = []

    def ask(first: str, last: str) -> pd.DataFrame:
        try:
            received.append(fetch(ticker, first, last))
            return received[-1]
        except Exception:
            if pending is not None or late is not None:
                _record_attempt(meta_path, now)
            raise

    parts = [cached]
    rescaled = False
    # Son günlerin kaynağa sorulduğu an: yalnız eski yıllar istenirse eskisi kalır.
    asked = pending[1] if pending is not None else _last_asked(meta_path) or now
    if coverage is None:
        parts.append(fetch(ticker, start, end))
        asked = now
        new_start, new_end = req_start, req_end
    else:
        cov_start, cov_end = coverage
        valid = _valid_days(cached)
        settled = valid
        if pending is not None:
            settled = valid[valid < min(pending[0])]
            if _retry_due(ticker, pending, now):
                cov_end = min(cov_end, *pending[0])
        if late is not None:
            cov_end = min(cov_end, late)
        if req_start < cov_start:
            # Önbellekteki ilk geçerli gün de indirilir (bitiş hariç olduğu için +1 gün): ölçek kontrolü.
            head_end = valid[0] + pd.Timedelta(days=1) if len(valid) else cov_start
            head = ask(start, head_end.strftime("%Y-%m-%d"))
            rescaled = len(valid) > 0 and not head.empty and not _same_scale(cached, head, valid[0])
            parts.insert(0, head)
        if req_end > cov_end and not rescaled:
            # Önbellekteki son geçerli günden (yakında eksik gün varsa ondan öncekinden) başlanır: o gün ölçek kontrolü
            # için tekrar indirilir.
            tail_start = _tail_start(settled) if len(settled) else valid[-1] if len(valid) else cov_end
            try:
                tail = ask(tail_start.strftime("%Y-%m-%d"), end)
                if len(settled) > 1 and len(tail) and tail.index[-1] > settled[-1] \
                        and settled.intersection(tail.index).empty:
                    # G-1197: kaynak son kesin günü şu an boş veriyor; ölçek daha eski bir günle karşılaştırılır.
                    tail = ask(settled[-SCALE_DAYS:][0].strftime("%Y-%m-%d"), end)
            except Exception:
                if not only_retry:
                    raise
                tail = None
            if tail is not None:
                asked = now
                if len(settled) and len(tail):
                    # Önbellekten geride biten parça (kaynak kapalı, paket eski) ölçek değişti saydırmaz (G-1197).
                    common = settled.intersection(tail.index)
                    if tail.index[-1] >= settled[-1]:
                        rtol = _SCALE_RTOL if settled[-1] in common else HOLE_RTOL  # eski gün paketten gelebilir
                        rescaled = common.empty or not _same_scale(cached, tail, common[-1], rtol)
                    tail = _new_rows(cached, tail, settled)
                parts.append(tail)
        new_start, new_end = min(req_start, cov_start), max(req_end, coverage[1])

    if rescaled:
        # Geçmiş yeniden ölçeklenmiş: eski önbellek atılır, bütün aralık tek seferde (tek ölçekte) indirilir.
        try:
            asked = now
            parts = [ask(new_start.strftime("%Y-%m-%d"), new_end.strftime("%Y-%m-%d"))]
        except Exception:
            if not only_retry:
                raise
            parts, rescaled = [cached], False

    non_empty = [p for p in parts if not p.empty]
    merged = pd.concat(non_empty) if non_empty else _normalize(None)
    merged = merged[~merged.index.duplicated(keep="last")].sort_index()

    if merged.empty:  # G-909: boş sonuç önbelleğe yazılmaz; sonraki çağrı bütün aralığı yeniden ister
        raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.")
    Path(cache_dir).mkdir(parents=True, exist_ok=True)
    unfinished = pending[0] if pending is not None else []
    if len(parts) > 1 or rescaled or coverage is None or not meta_path.exists():
        if asked == now:
            # Kaynağın yine vermediği bitmemiş gün işaretli kalır ve yeniden istenir. Sonraki gün geldiyse ya da
            # `UNFINISHED_DAYS` dolduysa gün içi fiyatı tabloda kalmaz; süre dolunca işaret de kalkar.
            waiting = [day for day in unfinished if not any(day in part.index for part in received)]
            newest = max((part.index[-1] for part in received if len(part)), default=None)
            old = [day for day in waiting if now - day.tz_localize("UTC") > timedelta(days=UNFINISHED_DAYS)]
            dropped = [day for day in waiting if day in old or (newest is not None and newest > day)]
            merged = merged[~merged.index.isin(dropped)]
            unfinished = sorted({day for day in waiting if day not in old} | set(_open_days(ticker, merged, asked)))
        _save_cache_csv(cache_path, merged)
        _write_meta(meta_path, new_start, new_end,
                    spliced if coverage is None or rescaled else _read_spliced(meta_path), asked, unfinished,
                    checked or ((coverage is None or rescaled) and source is None and pack_sync.verified()))

    # Bitiş günü hariç (yfinance ile aynı): sonuç önbelleğin geçmişine bağlı olmasın, hep aynı olsun.
    df = merged.loc[(merged.index >= req_start) & (merged.index < req_end)].copy()
    if df[RAW_CLOSE].isna().all():  # kaynak ham fiyat vermedi (ör. test kaynağı): sütun eklenmez, eski biçim
        df = df.drop(columns=RAW_CLOSE)
    if df.empty:
        raise ValueError(f"{ticker} için veri boş döndü veya bulunamadı.")
    inferred = pd.infer_freq(df.index) if len(df) >= 3 else None
    if inferred is not None:
        df.index.freq = inferred
    # G-1067: aralığın çok dışındaki kapanış okurken düzelir; önbellek kaynağın verdiği gibi kalır (ölçek karşılaştırması).
    return _mark(without_stray_closes(ticker, df), unfinished)
