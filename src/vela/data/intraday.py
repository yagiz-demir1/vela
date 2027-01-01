"""Saatlik veri indirme, saklama ve mum üretme modülü (G-076)."""

import numpy as np
import pandas as pd
from vela.data import binance, yahoo_errors
from vela.data.symbols import get_symbol
from vela.data.store import read_prices, store_path, write_prices

def load_hourly(symbol, source=None, since=None) -> pd.DataFrame:
    """yfinance üzerinden veya verilen kaynaktan saatlik veriyi indirir ve normalize eder.

    Varsayılan kaynak yfinance: period="730d", interval="1h", auto_adjust=True. Kriptoda Binance arşivi (G-1471); `since`: depodaki
    son mum, arşivden sadece o gün ve sonrası istenir.
    """
    if source is None:
        def fetch(s):
            if binance.is_crypto(s):
                return binance.fetch_hourly(s, since)
            return yahoo_errors.download(s, period="730d", interval="1h", auto_adjust=True)
        source = fetch
    
    raw = source(symbol)
    if raw is None or raw.empty:
        # Boş ama UTC zaman indeksli: depodaki eski veriyle birleştirmede indeks türü karışmasın.
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"], dtype=float,
                            index=pd.DatetimeIndex([], tz="UTC", name="date"))

    # Saat dilimi kontrolü (Bitme şartı gereği)
    if raw.index.tz is None:
        raise ValueError(f"{symbol} kaynağı saat dilimsiz veri döndürdü (naive index).")
    
    df = raw.copy()
    # yfinance MultiIndex sütunlarını düzelt
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    
    df.columns = [str(c).lower() for c in df.columns]
    
    # Gerekli sütunlar
    required = ["open", "high", "low", "close", "volume"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{symbol} kaynağında eksik sütunlar: {', '.join(missing)}")

    # Kapanışı boş satırlar atılır
    df = df.dropna(subset=["close"])
    
    # İndeks UTC'ye çevrilir ve sıralanır
    df.index = pd.to_datetime(df.index).tz_convert("UTC")
    df = df.sort_index()
    
    return df[required]

def resample_hours(df: pd.DataFrame, hours: int, timezone: str) -> pd.DataFrame:
    """Saatlik veriyi 1, 2 veya 4 saatlik mumlara dönüştürür."""
    if hours not in [1, 2, 4]:
        raise ValueError("Zaman dilimi saat değeri 1, 2 veya 4 olmalıdır.")
    
    if hours == 1:
        return df.copy()
    
    if df.empty:
        return df.copy()
    
    # Yerel gün bazında gruplanır (günler arası birleştirme yok); gruplar o günün ilk mumunun saatinden başlar. G-1471:
    # bütün günler tek geçişte (önce günün her biri ayrı `resample` idi: 3.400 günlük kriptoda 5 sn).
    df = df.sort_index()
    days = df.index.tz_convert(timezone).tz_localize(None).normalize()
    first = pd.Series(df.index, index=df.index).groupby(days).transform("first")
    width = pd.Timedelta(hours=hours)
    label = pd.DatetimeIndex(first + (df.index - first) // width * width, name="date")
    out = df.groupby(label).agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    # Mumun zamanı dilimdeki ilk mumun zamanıdır (UTC)
    return out.dropna(subset=["close"]).tz_convert("UTC")

def update_hourly_store(symbols: list[str], source=None, root=None) -> dict:
    """Sembolleri indirir, birleştirir ve 1h, 2h, 4h dilimlerini depoya yazar."""
    written = []
    errors = {}
    
    for symbol in symbols:
        try:
            # Sembol bilgilerinden saat dilimini al
            info = get_symbol(symbol)
            tz = info.get("timezone")
            if not tz:
                raise ValueError(f"{symbol} için timezone bilgisi eksik.")
            
            # Mevcut 1 saatlik veriyi oku
            try:
                old_1h = read_prices(symbol, timeframe="1h", root=root)
            except (FileNotFoundError, ValueError, KeyError):
                old_1h = pd.DataFrame()
            
            # Yeni veriyi indir
            new_1h = load_hourly(symbol, source=source, since=None if old_1h.empty else old_1h.index[-1])

            # Birleştir (yeni değerler eskilerin üzerine yazar)
            if not old_1h.empty:
                # store'dan gelen index adı 'date' olabilir, timezone UTC olmalı
                if old_1h.index.tz is None:
                    old_1h.index = old_1h.index.tz_localize("UTC")
                combined = pd.concat([old_1h, new_1h]).sort_index()
                combined = combined[~combined.index.duplicated(keep="last")]
            else:
                combined = new_1h
            
            if combined.empty:
                raise ValueError("Birleştirilmiş veri boş.")
                
            # 1h, 2h, 4h olarak yaz
            write_prices(symbol, combined, timeframe="1h", root=root)
            for h in [2, 4]:
                res = resample_hours(combined, h, tz)
                write_prices(symbol, res, timeframe=f"{h}h", root=root)
                
            written.append(symbol)
        except Exception as e:
            errors[symbol] = str(e)
            
    return {"yazilan": written, "hatalar": errors}

def read_hourly(symbol: str, timeframe: str = "1h", root=None, read_daily=None) -> pd.DataFrame:
    """Depodan saatlik veriyi okur. `read_daily(sembol)` → (temiz günlük tablo, notlar) verilirse ve depoda günlük veri
    varsa mumlar günlüklerle aynı düzeltmededir (`like_daily`)."""
    hourly = read_prices(symbol, timeframe=timeframe, root=root)
    if read_daily is None or not store_path(symbol, "1d", root=root).is_file():
        return hourly
    return like_daily(hourly, read_daily(symbol)[0], get_symbol(symbol))


DIVIDEND_STEP = 5e-4  # düzeltme oranı (düzeltilmiş / ham kapanış) günden güne bu kadar değişirse arada temettü ya da bölünme var
LAST_STEP = 0.02      # son temettüden sonraki fark bundan küçükse kapanış seansı farkıdır; büyükse günlük dosya bölünmeden eskidir
WICK = 0.02           # günlük aralığın bu kadar dışına taşan saatlik fiyat hatalı sayılır


def _daily_scale(own_close: pd.Series, daily: pd.DataFrame) -> pd.Series | None:
    """Gün → günlük fiyat / saatlik fiyat. İki temettü arasında sabittir: o aralıktaki günlerin ortancası alınır.
    Bugünkü fiyatlar tutmuyorsa None: bölünmeden önce inmiş günlük dosya bütün grafiği 10 kat büyütürdü."""
    ratio = daily["close"].reindex(own_close.index) / own_close
    step = pd.Series(0, index=daily.index)
    if "raw_close" in daily:
        step = ((daily["close"] / daily["raw_close"]).pct_change(fill_method=None).abs() > DIVIDEND_STEP).cumsum()
    part = step.reindex(own_close.index, method="ffill").fillna(0)
    scale = ratio.groupby(part).transform("median")
    last = part == part.iloc[-1]
    if abs(scale.iloc[-1] - 1.0) >= LAST_STEP:
        return None
    scale[last] = 1.0
    return scale.fillna(1.0)


def same_scale(hourly: pd.DataFrame, daily: pd.DataFrame, info: dict) -> bool:
    """Son fiyatlar iki tabloda aynı ölçekte mi (G-2265); değilse günlük dosya bölünmeden eskidir. Ortak son 20 günün
    ortancasına bakılır; ortak gün yoksa ölçek bilinmez: False."""
    if hourly.empty or daily.empty:
        return False
    own_close = hourly["close"].groupby(_local_days(hourly, info)).last()
    ratio = (_by_day(daily)["close"].reindex(own_close.index) / own_close).dropna().tail(20)
    return not ratio.empty and abs(ratio.median() - 1.0) < LAST_STEP


def _by_day(daily: pd.DataFrame) -> pd.DataFrame:
    index = pd.DatetimeIndex(daily.index)
    daily = daily.set_axis((index.tz_localize(None) if index.tz is not None else index).normalize())
    return daily[~daily.index.duplicated(keep="last")].sort_index()


def _local_days(hourly: pd.DataFrame, info: dict) -> pd.DatetimeIndex:
    return hourly.index.tz_convert(info["timezone"]).tz_localize(None).normalize()


def like_daily(hourly: pd.DataFrame, daily: pd.DataFrame, info: dict) -> pd.DataFrame:
    """Saatlik mumlar günlüklerle aynı düzeltmede ve hatalı fitiller günün aralığına çekilmiş (G-1244).

    Yahoo saatlikte temettü düzeltmesi yapmıyor: 7203.T 2024 başında günlükten %8 yukarıdaydı, günlük grafikte çizilen
    çizgi saatlikte yanlış yerde duruyordu. Fitil: BARC.L 17.12.2026'da 293,4 (günün düşüğü 386,4). Son gün kırpılmaz
    (günlük mum gün içinde eski olabilir). Döviz ve emtiada gün sınırları farklı olduğundan dokunulmaz."""
    if hourly.empty or daily.empty or info.get("asset_class") not in ("hisse", "endeks", "fon"):
        return hourly
    daily = _by_day(daily)
    days = _local_days(hourly, info)
    own_close = hourly["close"].groupby(days).last()
    scale = _daily_scale(own_close, daily)
    if scale is None:
        return hourly
    scale = scale.reindex(days).to_numpy()
    prices = ["open", "high", "low", "close"]
    values = hourly[prices].to_numpy(float) * scale[:, None]
    known = daily[(daily["high"] > daily["low"]) & (daily.index < daily.index[-1])].reindex(days)
    low, high = (known[name].to_numpy(float)[:, None] for name in ("low", "high"))
    values = np.where(values < low * (1 - WICK), low, np.where(values > high * (1 + WICK), high, values))
    result = hourly.copy()
    result[prices] = values
    return result
