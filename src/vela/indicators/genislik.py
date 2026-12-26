"""Piyasa genişliği (G-1500, Yağız 24.12): endeksteki yükseliş geniş mi, birkaç hisseye mi bağlı?

- `level`: o gün endekste olan hisselerin yüzde kaçı kendi `window` günlük ortalamasının üstünde (0–100).
- `net`: yükselen − düşen hisse, üyelerin yüzdesi. `line`: bunun birikmişi (A/D line). `mcclellan`: 19 ve 39 günlük üssel
  ortalamalarının farkı ((yükselen − düşen) / (yükselen + düşen) · 1000 üzerinden).
- `highs_lows`: son `window` günün en yüksek kapanışını yapan − en düşüğünü yapan hisseler, üyelerin yüzdesi.

Veri ve üyelik `vela.data.breadth`'ten gelir. Bir günün değeri, o günkü üyelerin en az `MIN_COVERAGE`'ının fiyatı varsa
yazılır (S&P 500'de eski üyelerin yarısının fiyatı yok: değerler 2008'de başlar). Strateji testinde sadece üyelik geçmişi
bilinen endeksler kullanılabilir; bugünkü üyelerle hesaplanan geçmiş genişlik, sonradan endekse girecek kadar yükselmiş
hisseleri sayar.

Grafikte ve taramada endeksle aynı saat dilimindeki sembol aynı günün, ötekiler bir önceki günün değerini görür. Strateji
testi, sanal portföy ve alarm hep bir önceki günün değerini kullanır: o günün paketi ancak gece gelir.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from vela.data import breadth
from vela.indicators import relative
from vela.indicators.moving_averages import ema
from vela.indicators.periods import INTRADAY, PERIOD_RULES

# Endeks kodu (`relative.INDEXES` ile aynı) → üyelik listesinin etiketi.
TAGS = {1: "BIST100", 2: "SP500", 3: "NASDAQ100", 4: "DAX40", 5: "FTSE100", 6: "N225"}
MIN_COVERAGE = 0.6
WINDOW_SHARE = 0.9  # ortalamanın günlerinin en az bu kadarı dolu olmalı (işlemi durdurulmuş hisse)
FILL_DAYS = 5


def _share(part: np.ndarray, valid: np.ndarray, members: breadth.Members) -> np.ndarray:
    """100 · part toplamı / geçerli hisse sayısı; geçerli hisse o günkü üyelerin MIN_COVERAGE'ından azsa boş."""
    count = valid.sum(axis=1).astype(float)
    count[(count == 0) | (count < MIN_COVERAGE * members.total)] = np.nan
    return 100 * np.where(valid, part, 0).sum(axis=1) / count


def _periods(window: int) -> int:
    return math.ceil(WINDOW_SHARE * window)


def level(members: breadth.Members, window: int) -> np.ndarray:
    closes = members.closes.astype("float64").ffill(limit=FILL_DAYS)
    average = closes.rolling(window, min_periods=_periods(window)).mean().to_numpy()
    prices = closes.to_numpy()
    return _share(prices > average, members.member & np.isfinite(average) & np.isfinite(prices), members)


def _moves(members: breadth.Members) -> tuple[np.ndarray, np.ndarray]:
    """Günlük yön (1, 0, −1) ve geçerli mi: hissenin o gün ve önceki `FILL_DAYS` gün içinde kapanışı var."""
    prices = members.closes.to_numpy()
    before = members.closes.ffill(limit=FILL_DAYS - 1).shift(1).to_numpy()
    valid = members.member & np.isfinite(prices) & np.isfinite(before)
    return np.sign(np.where(valid, prices - before, 0)), valid


def net(members: breadth.Members) -> np.ndarray:
    return _share(*_moves(members), members)


def line(members: breadth.Members) -> np.ndarray:
    return pd.Series(net(members)).cumsum().to_numpy()


def mcclellan(members: breadth.Members) -> np.ndarray:
    moves, _ = _moves(members)
    moved = np.abs(moves).sum(axis=1)
    ratio = pd.Series(1000 * moves.sum(axis=1) / np.where(moved > 0, moved, np.nan)).where(np.isfinite(net(members)))
    known = ratio.dropna()
    result = (ema(known, 19) - ema(known, 39)).iloc[38:]  # yavaş ortalama dolmadan değer yok
    return result.reindex(ratio.index).to_numpy()


def highs_lows(members: breadth.Members, window: int) -> np.ndarray:
    closes = members.closes.ffill(limit=FILL_DAYS)
    before = closes.shift(1).rolling(window - 1, min_periods=_periods(window - 1))
    top, bottom = before.max().to_numpy(), before.min().to_numpy()
    prices = members.closes.to_numpy()
    valid = members.member & np.isfinite(top) & np.isfinite(prices)
    return _share((prices > top).astype(int) - (prices < bottom).astype(int), valid, members)


MEASURES = {"genislik": level, "yukselen_dusen": line, "mcclellan": mcclellan, "yeni_zirve_dip": highs_lows}


def measure(members: breadth.Members, name: str, *windows: int) -> pd.Series:
    """Endeksin günlük ölçüsü; aynı üyelerle ikinci kez hesaplanmaz (tarama ve geleceğe bakma denetimi)."""
    key = (name, *windows)
    if key not in members.measured:
        members.measured[key] = pd.Series(MEASURES[name](members, *windows), index=members.closes.index).dropna()
    return members.measured[key]


def index_code(symbol: str | None, code: int) -> int | None:
    """Kod 0 ise sembolün kendi piyasasının endeksi; sembol bilinmiyorsa None. NASDAQ hissesinde 0, S&P 500'dür:
    NASDAQ-100'ün geçmiş üyeleri bilinmiyor."""
    ticker = relative.index_for(symbol, code)
    if code == 0 and ticker == "^NDX" and symbol != ticker:
        ticker = "^GSPC"
    return next((number for number, (index, _) in relative.INDEXES.items() if index == ticker), None) if ticker else None


def series(prices: pd.DataFrame, measured: str, code: int, *windows: int) -> pd.Series:
    """Endeksin ölçüsü fiyat mumlarında: her mum o mumda bilinen son değeri alır."""
    if windows and min(windows) < 2:
        raise ValueError("window değeri 2'den küçük olamaz.")
    symbol, timeframe = prices.attrs.get("symbol"), prices.attrs.get("timeframe", "1d")
    number = index_code(symbol, code)
    if number is None or prices.empty:
        return pd.Series(np.nan, index=prices.index, dtype=float)
    ticker, title = relative.INDEXES[number]
    loader, tag = relative._LOADER.get(), TAGS[number]
    strict = getattr(loader, "strict", False)  # karar: test, sanal portföy, alarm
    given = getattr(loader, "members", None)  # sadece strateji sürecinde: önceden toplanmış üyeler
    if given is not None and not breadth.has_history(tag):
        raise ValueError(f"{title} genişliği strateji testinde kullanılamaz: geçmiş üyeleri bilinmiyor, bugünkü üyelerle "
                         "sonuç olduğundan iyi çıkar. endeks parametresinden 1 (BIST 100), 2 (S&P 500) ya da 4 (DAX) seç.")
    try:
        found = given.get(tag) if given is not None else breadth.members(tag)
    except Exception as exc:
        raise ValueError(f"{title} üyelerinin fiyatları okunamadı.") from exc
    if found is None:
        raise ValueError(f"{title} üyelerinin fiyatları okunamadı: genişlik gece hazırlanan veri paketinden hesaplanır, "
                         "paket bu bilgisayarda yok (Ayarlar → Veri).")
    known = measure(found, measured, *(int(w) for w in windows))
    name = f"{title} genişliği"
    if len(known) and (relative.bar_days(prices).unique() > known.index[-1]).sum() > relative.FILL_LIMIT:
        raise ValueError(f"{name} güncel değil: veri paketinin son günü {known.index[-1]:%d.%m.%Y} (Ayarlar → Veri).")
    if timeframe in INTRADAY:  # gün içinde o günün değeri bilinmez
        return relative.on_days(prices, relative.next_day(known), name)
    if strict and getattr(loader, "fresh", False):
        if timeframe == "1d":
            relative.need_previous_day(prices, known, name)
        elif getattr(loader, "own_bars", False):  # G-1773
            relative.need_finished_period(prices, known, name, same_day=False, own_bars=True, later=found.later)
    if strict or not relative.same_zone(symbol, ticker):
        known = relative.next_day(known)
    if strict and timeframe in PERIOD_RULES and not getattr(loader, "own_bars", False):  # g.haftalik: mumların tarihi dönemin son takvim günüdür
        known = known.resample(PERIOD_RULES[timeframe]).last().dropna()
    return relative.on_bars(prices, known, name)


def note(symbol: str | None, code: int) -> str | None:
    """Grafikte gösterilen uyarı: geçmiş üyeler bilinmiyorsa ya da NASDAQ hissesinde S&P 500 kullanıldıysa."""
    number = index_code(symbol, code)
    if number is None:
        return None
    if code == 0 and TAGS[number] == "SP500" and relative.index_for(symbol, 0) == "^NDX":
        return "S&P 500 hisseleriyle hesaplandı: NASDAQ-100'ün geçmiş üyeleri bilinmiyor."
    if breadth.has_history(TAGS[number]):
        return None
    return (f"{relative.INDEXES[number][1]} genişliği geçmişte bugünkü üyelerle hesaplandı, eski yıllarda olduğundan iyi "
            "görünür.")
