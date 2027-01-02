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


def closes_of(symbol: str, currency: str, read_daily: Callable[[str], pd.DataFrame]) -> tuple[pd.Series, pd.Series | None]:
    """(kendi parasında kapanışlar, çevirme çarpanı); günün bitmemiş mumu ikisinde de kullanılmaz."""
    def finished(name: str) -> pd.DataFrame | None:
        frame = read_daily(name)
        return frame if frame is None or frame.empty else frame[~frame.index.isin(list(unfinished_days(frame)))]

    frame = finished(symbol)
    if frame is None or frame.empty:
        raise ValueError(f"{symbol} için fiyat yok.")
    closes = frame["close"].astype(float).dropna()
    closes = closes[closes > 0]
    if closes.empty:
        raise ValueError(f"{symbol} için fiyat yok.")
    rates: dict[str, pd.Timestamp] = {}  # kullanılan kurlar → son günleri

    def rate(name: str) -> pd.DataFrame | None:
        frame = finished(name)
        if frame is not None and not frame.empty:
            rates[name] = frame.index[-1]
        return frame

    factor = daily_factor(get_symbol(symbol), currency, rate)
    for name, last in rates.items():  # eski kalmış kur sessizce taşınmaz; çapraz kurda iki tarafa ayrı bakılır
        if closes.index[-1] - last > pd.Timedelta(days=ENDED_DAYS):
            raise ValueError(f"{name} kuru güncel değil (son günü {last:%d.%m.%Y}): hesap yapılamadı.")
    return closes, factor


def beside(symbol: str, currency: str, read_daily: Callable[[str], pd.DataFrame], days: pd.DatetimeIndex) -> tuple[pd.Series | None, pd.Timestamp]:
    """Karşılaştırılan fonun `days` günlerindeki değeri ve ilk günü; fon `days`den geç başlıyorsa değer None.

    Fonun borsası kapalıyken son kapanışı kalır, kur günlük değişir (`load` ile aynı). Fiyatı bayatsa (sepetten
    `ENDED_DAYS` günden çok geride) ValueError: donmuş fiyat karşılaştırma gibi gösterilmez."""
    closes, factor = closes_of(symbol, currency, read_daily)
    first = closes.index[0] if factor is None else max(closes.index[0], factor.index[0])
    if days[-1] - closes.index[-1] > pd.Timedelta(days=ENDED_DAYS):
        raise ValueError(f"{symbol} fiyatı güncel değil.")
    if first > days[0]:
        return None, first
    found = pd.Series(rate_on(closes, days), index=days)
    return found if factor is None else found * rate_on(factor, days), first


def load(symbols: Iterable[str], currency: str, read_daily: Callable[[str], pd.DataFrame]) -> Prices:
    """Varlıkların ortak dönemi. Ortak gün yoksa ya da bir varlığın fiyatı yoksa ValueError."""
    if currency not in CHART_CURRENCIES:
        raise ValueError(f"Bilinmeyen para birimi: {currency!r}. Geçerli: {', '.join(CHART_CURRENCIES)}")
    found = {symbol: closes_of(symbol, currency, read_daily) for symbol in symbols}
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
