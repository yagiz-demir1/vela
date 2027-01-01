"""Grafiğin gördüğü mumlar ve sembol denetimi: arka ucun bütün yolları aynı çeviriyi kullanır (G-078).

13.12 (G-711): `app.py`'den ayrıldı; `vela.web.app` bu adları geriye uyum için yeniden verir.
"""

import numpy as np
import pandas as pd
from fastapi import HTTPException

from vela.data.symbols import get_symbol
from vela.metrics import finite_or_none

# Depoda olan zaman dilimleri.
DAILY_TIMEFRAMES = ("1d", "1w", "1mo")
HOURLY_TIMEFRAMES = ("1h", "2h", "4h")
VALID_TIMEFRAMES = DAILY_TIMEFRAMES + HOURLY_TIMEFRAMES


def known_symbol(symbol: str) -> dict:
    """Sembol listesindeki satır; listede yoksa 404."""
    try:
        return get_symbol(symbol)
    except KeyError:
        raise HTTPException(404, f"Bilinmeyen sembol: {symbol}") from None


def check_timeframe(timeframe: str) -> None:
    """Depoda olmayan zaman dilimi 400."""
    if timeframe not in VALID_TIMEFRAMES:
        raise HTTPException(400, f"Bilinmeyen zaman dilimi: {timeframe!r}. Geçerli: {', '.join(VALID_TIMEFRAMES)}")


def clean_candles(df: pd.DataFrame) -> pd.DataFrame:
    """Grafiğin gördüğü mumlar: UTC zaman indeksi, sıralı, tekrarsız, OHLC'si dolu, boş hacim 0 (varsa `raw_close`).

    `/api/candles` ve göstergeler (`/api/indicator`) aynı mumları kullanır; böylece göstergenin her noktası bir
    mumun zamanına denk gelir (G-078).

    G-1087: depodaki tablo çoğunlukla zaten temizdir; her düzeltme sadece gerekince çalışır (önce her çağrıda tablonun
    beş kopyası çıkıyordu) ve sütunlar konumla seçilir (her sembolün yeni sütun indeksinde etiket aramak kopyadan
    pahalıydı). Sonuç eski koşulsuz yolla aynıdır (`tests/test_hiz_g1087.py`).
    """
    prices = ["open", "high", "low", "close"]
    names = list(df.columns)
    extra = ["raw_close"] if "raw_close" in names else []  # düzeltilmemiş kapanış (11.12): f.raw_close
    extra += [c for c in names if str(c).startswith("fin_")]  # finansal oranlar (G-284): fk() …
    columns = prices + ["volume"] + extra
    where = {name: position for position, name in enumerate(names)}
    known = len(where) == len(names) and df.columns.nlevels == 1  # adlar tekil: sonuçta sütun konumları belli
    data = (df.take([where[name] for name in columns], axis=1) if known else df[columns]).astype(float)
    index = pd.DatetimeIndex(data.index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    data.index = index
    if not (index.is_monotonic_increasing and index.is_unique):
        data = data[~data.index.duplicated(keep="last")].sort_index()
    # Konumlar belliyse (fiyatlar 0–3, hacim 4) kalan adımlar sadece gereken tabloda çalışır; değilse hep çalışır.
    values = data.to_numpy() if known else None
    if values is None or np.isinf(values).any():
        data = data.replace([float("inf"), float("-inf")], float("nan"))
        values = data.to_numpy() if known else None
    empty = None if values is None else np.isnan(values[:, :len(prices) + 1])
    if empty is None or empty[:, :len(prices)].any():
        data = data.dropna(subset=prices)
    if empty is None or empty[:, len(prices)].any():
        data["volume"] = data["volume"].fillna(0.0)
    return data


def unix_seconds(index) -> list[int]:
    """Zamanlar → UNIX saniyesi (UTC). Saat dilimi olmayan tarihler (günlük veri) UTC gece yarısı sayılır.

    Mumlar, göstergeler ve sermaye eğrileri aynı çeviriyi kullanır; böylece noktalar mumlarla hizalanır.
    """
    index = pd.DatetimeIndex(index)
    index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
    # asi8 indeksin birimine bağlı (pandas 3'te ns olmayabilir); farkı saniyeye bölmek her birimde doğru.
    return [int(t) for t in (index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)]


def series_to_points(series: pd.Series) -> list[dict]:
    """Seri → [{time, value}] (boş değerler atlanır)."""
    return [{"time": t, "value": v} for t, v in zip(unix_seconds(series.index), map(finite_or_none, series))
            if v is not None]


def candles_to_json(df: pd.DataFrame) -> list[dict]:
    """OHLCV tablosunu grafiğin beklediği listeye çevirir: [{time, open, high, low, close, volume}].

    `time` UNIX saniyesidir (UTC). Saat dilimi olmayan tarihler (günlük veri) UTC gece yarısı sayılır.
    - Açılış, yüksek, düşük ya da kapanışı boş olan satırlar atlanır. Neden: NaN JSON'a yazılamaz;
      sunucu hata verirdi.
    - Boş hacim 0 olur.
    - Satırlar eskiden yeniye sıralanır; aynı zaman iki kez varsa sonuncusu kalır. Neden: grafik
      kütüphanesi sırasız ya da tekrar eden zamanda çizmeyi bırakır.
    """
    if df.empty:
        return []
    data = clean_candles(df)
    return [
        {"time": t, "open": o, "high": h, "low": low, "close": c, "volume": v}
        for t, o, h, low, c, v in zip(unix_seconds(data.index), data["open"], data["high"], data["low"],
                                      data["close"], data["volume"])
    ]
