"""Uzun Vade sepetinin fiyat tablosu (G-2315): her varlık seçilen paraya çevrilir, günler birleştirilir, ortak dönem bulunur.

- Hesap, en genç varlığın (ya da kurunun) ilk gününde başlar; o gün ekranda yazar. Daha geç başlangıç seçilebilir.
- Kapalı borsada varlık son kapanışında kalır, kuru günlük değişir. Alımlar bütün borsaların açık olduğu günü bekler.
- Fiyatı biten varlıkta (borsadan çıkan) hesap onun son gününde biter; son fiyatla sürmez.
- Günün bitmemiş mumu kullanılmaz.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from vela.data.chart_currency import CHART_CURRENCIES, daily_factor, rate_on
from vela.data.loader import unfinished_days
from vela.data.symbols import get_symbol

ENDED_DAYS = 10  # son fiyatı ötekilerden bu kadar takvim günü geride kalan varlık bitmiş sayılır


@dataclass(frozen=True)
class Prices:
    closes: pd.DataFrame  # gün × varlık, `currency` ile, boşluksuz
    open_days: np.ndarray  # o gün bütün borsalar açık mı
    starts: dict[str, pd.Timestamp]  # varlık → çevrilebilen ilk gün
    youngest: str  # dönemi belirleyen varlık
    ended: str | None  # fiyatı erken biten varlık

    def since(self, day: pd.Timestamp) -> "Prices":
        """Aynı tablo, daha geç başlangıçla (ilk gün bütün borsaların açık olduğu gündür)."""
        keep = self.closes.index >= day
        usable = np.flatnonzero(keep & self.open_days)
        if not len(usable):
            raise ValueError("Seçilen başlangıçtan sonra fiyat yok.")
        return Prices(self.closes.iloc[usable[0]:], self.open_days[usable[0]:], self.starts, self.youngest, self.ended)


def _closes(symbol: str, currency: str, read_daily: Callable[[str], pd.DataFrame]) -> tuple[pd.Series, pd.Series | None]:
    """(kendi parasında kapanışlar, çevirme çarpanı)."""
    frame = read_daily(symbol)
    if frame is None or frame.empty:
        raise ValueError(f"{symbol} için fiyat yok.")
    closes = frame.loc[~frame.index.isin(list(unfinished_days(frame))), "close"].astype(float).dropna()
    closes = closes[closes > 0]
    if closes.empty:
        raise ValueError(f"{symbol} için fiyat yok.")
    return closes, daily_factor(get_symbol(symbol), currency, read_daily)


def load(symbols: Iterable[str], currency: str, read_daily: Callable[[str], pd.DataFrame]) -> Prices:
    """Varlıkların ortak dönemi. Ortak gün yoksa ya da bir varlığın fiyatı yoksa ValueError."""
    if currency not in CHART_CURRENCIES:
        raise ValueError(f"Bilinmeyen para birimi: {currency!r}. Geçerli: {', '.join(CHART_CURRENCIES)}")
    found = {symbol: _closes(symbol, currency, read_daily) for symbol in symbols}
    starts = {symbol: closes.index[0] if factor is None else max(closes.index[0], factor.index[0])
              for symbol, (closes, factor) in found.items()}
    youngest = max(starts, key=lambda symbol: starts[symbol])
    lasts = {symbol: closes.index[-1] for symbol, (closes, _) in found.items()}
    earliest = min(lasts, key=lambda symbol: lasts[symbol])
    newest = max(lasts.values())
    ended = earliest if newest - lasts[earliest] > pd.Timedelta(days=ENDED_DAYS) else None
    last = lasts[earliest] if ended else newest
    if starts[youngest] > last:
        raise ValueError(f"Sepetteki varlıkların ortak dönemi yok: {youngest} başladığında {earliest} bitmişti.")
    own = pd.DataFrame({symbol: closes for symbol, (closes, _) in found.items()}).sort_index()
    table = own.ffill()
    for symbol, (_, factor) in found.items():
        if factor is not None:
            table[symbol] *= rate_on(factor, table.index)
    inside = (table.index >= starts[youngest]) & (table.index <= last)
    return Prices(table[inside], own.notna().all(axis=1).to_numpy()[inside], starts, youngest, ended).since(starts[youngest])
