"""Parquet tabanlı veri deposu ve zaman dilimi dönüşümleri (G-063; DuckDB sorgusu G-181 ile çıktı)."""

import os
import tempfile
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from vela.data import market_close, parquet_file
from vela.data.atomic import replace_patiently
from vela.data.fx_close import ROUND_THE_CLOCK, is_rate
from vela.data.loader import UNFINISHED, load_prices, real_sessions
from vela.data.filenames import safe_stem


def _get_root(root: str | Path | None = None) -> Path:
    """Depo kök klasörünü döndürür."""
    if root is not None:
        return Path(root)
    return Path(os.environ.get("VELA_DEPO_DIR", ".cache/depo"))


def last_row(values: pd.Series) -> float:
    """Dönemin son satırı, boş (NaN) olsa da: "last" boşları atlar, son günde boşalan oran eski değeri gösterirdi."""
    return values.iloc[-1] if len(values) else float("nan")


def resample_agg(df: pd.DataFrame, rule: str, how: dict) -> pd.DataFrame:
    """`df.resample(rule).agg(how)` ile aynı tablo; `last_row` sütunları dönem dönem Python çağrısıyla değil,
    her dönemin son satırının sırasından topluca alınır (G-670: 25 yıllık veride 9 oran sütunu 200 → 15 ms).

    Sıralı olmayan tarihte ya da sayı olmayan sütunda eski (yavaş) yol kullanılır.
    """
    quick = [c for c, rule_ in how.items() if rule_ is last_row and pd.api.types.is_float_dtype(df[c])]
    if not quick or not df.index.is_monotonic_increasing:
        return df.resample(rule).agg(how)
    resampler = df.resample(rule)
    bars = resampler.agg({c: rule_ for c, rule_ in how.items() if c not in quick}) if len(quick) < len(how) else None
    sizes = resampler.size()
    ends = sizes.to_numpy().cumsum() - 1  # her dönemin son satırının sırası
    values = df[quick].to_numpy(dtype=float)[ends.clip(min=0)]
    values[sizes.to_numpy() == 0] = float("nan")
    last = pd.DataFrame(values, index=sizes.index, columns=quick)
    return (last if bars is None else bars.join(last))[list(how)]


def store_path(symbol: str, timeframe: str = "1d", root: str | Path | None = None) -> Path:
    """Sembolün depodaki dosyasının yolu (dosya olmayabilir). Web arka ucu verinin yaşına buradan bakar."""
    return _get_root(root) / timeframe / f"{safe_stem(urllib.parse.quote(symbol, safe=''))}.parquet"


def write_prices(symbol: str, df: pd.DataFrame, timeframe: str = "1d", root: str | Path | None = None) -> None:
    """OHLCV tablosunu symbol sütunu ve date indeksiyle Parquet olarak yazar.

    Yazma işlemi atomiktir: önce geçici dosyaya yazılır, sonra asıl dosyanın adı değiştirilir.
    Sembol adı dosya yolunda güvenli hale getirilir.
    """
    base = _get_root(root)
    tf_dir = base / timeframe
    tf_dir.mkdir(parents=True, exist_ok=True)

    safe_symbol = safe_stem(urllib.parse.quote(symbol, safe=""))
    final_path = tf_dir / f"{safe_symbol}.parquet"

    out_df = df.copy()
    if "symbol" not in out_df.columns:
        out_df["symbol"] = symbol
    # İndeks adı her zaman "date": adı boş olan indeks Parquet'e "__index_level_0__" diye yazılır
    # (Claude, G-063 incelemesi).
    out_df.index.name = "date"
    out_df.attrs.setdefault(UNFINISHED, "")  # G-1061: işaretsiz dosya eski sürümdendir (`read_prices`)

    # Atomik yazma işlemi
    fd, temp_path_str = tempfile.mkstemp(dir=str(tf_dir), suffix=".tmp")
    temp_path = Path(temp_path_str)
    try:
        os.close(fd)
        out_df.to_parquet(temp_path, index=True)
        replace_patiently(temp_path, final_path)  # G-1081: Windows'ta dosya kısa süre başka programda olabilir
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise


def read_prices(symbol: str, start: str | None = None, end: str | None = None, timeframe: str = "1d", root: str | Path | None = None) -> pd.DataFrame:
    """Depodan belirtilen sembol ve zaman dilimi için [start, end) aralığındaki veriyi okur."""
    base = _get_root(root)
    safe_symbol = safe_stem(urllib.parse.quote(symbol, safe=""))
    path = base / timeframe / f"{safe_symbol}.parquet"

    if not path.is_file():
        raise FileNotFoundError(f"Veri dosyası bulunamadı: {path}")

    df = parquet_file.read(path)
    if timeframe == "1d" and UNFINISHED not in df.attrs and len(df):
        # G-1061 öncesi dosya: son gün, dosya yazılırken bitmemişse kapanışı gün içi fiyatıdır.
        written = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        day = pd.Timestamp(df.index[-1])
        df.attrs[UNFINISHED] = "" if market_close.is_final(symbol, day, written) else f"{day:%Y-%m-%d}"
    if is_rate(symbol):
        df.attrs[ROUND_THE_CLOCK] = True
    if timeframe == "1d":  # G-2120: eski sürümün yazdığı dosya; internet yoksa yenilenmeden okunur
        df = real_sessions(symbol, df)
    if start:
        df = df[df.index >= pd.Timestamp(start)]
    if end:
        df = df[df.index < pd.Timestamp(end)]
    # Parquet indeks frekansını saklamaz; yaz–oku eşitliği için çıkarım (load_prices ile aynı).
    inferred = pd.infer_freq(df.index) if len(df) >= 3 else None
    if inferred is not None:
        df.index.freq = inferred
    return df


def _resample_in_one_pass(df: pd.DataFrame, rule: str, how: dict) -> pd.DataFrame | None:
    """`resample_prices`'ın sonucu, dönemler bir kez ve doğrudan günlerden bulunarak; bu yol uygun değilse None.

    G-1081: pandas haftalık dönem sınırlarını iki kez kuruyordu (mumlar ve mumun tarihi için; 25 yılda 36 ms, bu yolla
    3 ms). Dönem: haftada pazartesi–pazar, ayda takvim ayı (pandas'ın "W" ve "ME" kuralları; saatli günde de gün
    belirler). Toplamalar pandas'ın aynı gruplama işlevleridir, sonuç son basamağa kadar aynıdır. Sıralı ve saat
    dilimsiz tarih, ondalıklı sütunlar (hacim tam sayı da olabilir) dışında eski yol kullanılır: orada boş dönemler
    sütun türünü değiştirebilir."""
    index = df.index
    if not isinstance(index, pd.DatetimeIndex) or index.tz is not None or index.hasnans \
            or not index.is_monotonic_increasing or not df.columns.is_unique:
        return None
    for column, rule_ in how.items():
        dtype = df[column].dtype
        if not (dtype == np.dtype("float64") or (dtype == np.dtype("int64") and rule_ == "sum")):
            return None
    stamps = index.to_numpy()
    if rule == "W":
        period = (stamps.astype("datetime64[D]").astype("int64") + 3) // 7  # 1970-01-01 perşembe: pazartesi başlar
    else:
        period = stamps.astype("datetime64[M]").astype("int64")
    first = np.r_[True, period[1:] != period[:-1]]  # dönemin ilk satırı
    ends = np.r_[np.flatnonzero(first)[1:], len(period)] - 1  # dönemin son satırı
    last_rows = [column for column, rule_ in how.items() if rule_ is last_row]
    bars = df.groupby(np.cumsum(first) - 1, sort=False).agg({c: r for c, r in how.items() if c not in last_rows})
    bars.index = index[ends]
    if last_rows:  # dönemin son satırı, boş olsa da (`last_row`): hepsi tek tabloda
        values = df[last_rows].to_numpy(dtype=float)[ends]
        bars = bars.join(pd.DataFrame(values, index=bars.index, columns=last_rows))[list(how)]
    bars.index.name = "date"
    return bars.dropna(subset=["close"])


def resample_prices(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Günlük veriden haftalık ("1w") veya aylık ("1mo") mumlar üretir.

    Mumun tarihi o dönemin verisi olan son günüdür (takvim sonu değil).
    """
    if timeframe == "1w":
        rule = "W"
    elif timeframe == "1mo":
        rule = "ME"
    else:
        raise ValueError(f"Bilinmeyen zaman dilimi: {timeframe}")

    if df.empty:
        return df.copy()

    agg_rules = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum"
    }
    if "raw_close" in df.columns:  # düzeltilmemiş kapanış (11.12): dönemin son günü
        agg_rules["raw_close"] = "last"
    for column in df.columns:  # nokta-zamanlı finansal oranlar (G-284): dönemin son günündeki değer (boşsa boş)
        if str(column).startswith("fin_"):
            agg_rules[column] = last_row
    
    quick = _resample_in_one_pass(df, rule, agg_rules)
    if quick is not None:
        return quick
    resampled = resample_agg(df, rule, agg_rules)
    # Tarihi verideki son güne çek
    actual_dates = df.index.to_series().resample(rule).max()
    resampled.index = actual_dates
    resampled.index.name = "date"
    
    # Boş (hiç veri olmayan) dönemleri temizle
    return resampled.dropna(subset=["close"])


def update_store(symbols: list[str], start: str, end: str, source=None, cache_dir: str | None = None, root: str | Path | None = None) -> dict:
    """Sembolleri indirir, tüm zaman dilimlerine çevirir ve depoyu günceller."""
    written = []
    errors = {}

    for symbol in symbols:
        try:
            df = load_prices(symbol, start, end, source=source, cache_dir=cache_dir)
            for tf in ["1d", "1w", "1mo"]:
                data = df if tf == "1d" else resample_prices(df, tf)
                write_prices(symbol, data, timeframe=tf, root=root)
            written.append(symbol)
        except Exception as e:
            errors[symbol] = str(e)

    return {"yazilan": written, "hatalar": errors}


