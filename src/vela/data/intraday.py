"""Saatlik veri indirme, saklama ve mum üretme modülü (G-076)."""

import pandas as pd
from vela.data import yahoo_errors
from vela.data.symbols import get_symbol
from vela.data.store import write_prices, read_prices

def load_hourly(symbol, source=None) -> pd.DataFrame:
    """yfinance üzerinden veya verilen kaynaktan saatlik veriyi indirir ve normalize eder.

    Varsayılan kaynak yfinance: period="730d", interval="1h", auto_adjust=True.
    """
    if source is None:
        def fetch(s):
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
    
    # Yerel saat diliminde gruplama yap
    local_df = df.copy()
    local_df.index = local_df.index.tz_convert(timezone)
    
    # Gün bazında grupla (günler arası birleştirme yok)
    results = []
    for _, day_df in local_df.groupby(local_df.index.date):
        # Gruplar o günün ilk mumunun saatinden başlar (origin="start")
        # pandas 3.0+ 'h' bekliyor olabilir, 'H' yerine 'h' kullanıyoruz
        resampled = day_df.resample(f"{hours}h", origin="start", label="left").agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum"
        }).dropna(subset=["close"])
        results.append(resampled)
    
    if not results:
        return pd.DataFrame(columns=df.columns)
        
    out = pd.concat(results)
    out.index.name = "date"
    # Mumun zamanı dilimdeki ilk mumun zamanıdır (UTC)
    out.index = out.index.tz_convert("UTC")
    return out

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
            
            # Yeni veriyi indir
            new_1h = load_hourly(symbol, source=source)
            
            # Mevcut 1 saatlik veriyi oku
            try:
                old_1h = read_prices(symbol, timeframe="1h", root=root)
            except (FileNotFoundError, ValueError, KeyError):
                old_1h = pd.DataFrame()
            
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

def read_hourly(symbol: str, timeframe: str = "1h", root=None) -> pd.DataFrame:
    """Depodan saatlik veriyi okur."""
    return read_prices(symbol, timeframe=timeframe, root=root)
