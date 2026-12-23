"""Günlük fiyat geçmişinin başlangıcı (G-1033).

Semboller 2000'den indirilir. DAX ve NASDAQ-100 endeksleri daha eskiden başlar: Yahoo'da gerçek günlük kapanışları var ve
şans testinin gücü uzun geçmişle artar (200 denemede yaklaşık %25 → %47; ölçüm 23.12.2026). DAX'ın ilk yıllarında gün içi
fiyat yoktur (açılış = yüksek = düşük = kapanış); açılışla işlem yapan strateji o çeyreklerde işlem yapmaz
(`engine.sessions.usable_opens`).
"""

import pandas as pd

DEFAULT_START = "2000-01-01"
EARLY_STARTS = {"^GDAXI": "1987-12-30", "^NDX": "1985-10-01"}  # Yahoo'daki ilk gün
LATE_DAYS = 365  # saklanan veri başlangıçtan bu kadar geç başlıyorsa eski yıllar eksiktir


def history_start(symbol: str) -> str:
    """Sembolün indirileceği ilk gün."""
    return EARLY_STARTS.get(symbol, DEFAULT_START)


def lacks_early_years(symbol: str, first_day: pd.Timestamp) -> bool:
    """Eski yılları olması gereken sembolün verisi daha geç mi başlıyor?"""
    return symbol in EARLY_STARTS and first_day > pd.Timestamp(EARLY_STARTS[symbol]) + pd.Timedelta(days=LATE_DAYS)


EARLY_MISSING = ("2000 öncesi fiyatlar henüz indirilemedi, veri 2000'den başlıyor; en erken 10 dakika sonra "
                 "yeniden denenir.")


def without_early_years(frames: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """2000 öncesi atılmış fiyatlar (öteki semboller zaten 2000'den başlar)."""
    return {symbol: frame[frame.index >= pd.Timestamp(DEFAULT_START)] if symbol in EARLY_STARTS else frame
            for symbol, frame in frames.items()}


def shared_history(frames: dict[str, pd.DataFrame], native: bool = True) -> dict[str, pd.DataFrame]:
    """2000 öncesi yalnız bütün semboller eskiden başlıyorsa ve kendi parasında ölçülüyorsa (`native`) kullanılır: kurlar
    2000'de başlar; yoksa sepetin ilk 15 yılı tek endeks olurdu."""
    return frames if native and all(symbol in EARLY_STARTS for symbol in frames) else without_early_years(frames)
