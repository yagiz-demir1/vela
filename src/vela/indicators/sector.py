"""Sektörüne göre fark (12.12, Yağız, G-630): hisse, aynı pazar ve sektördeki diğer hisselerin ortancasından ne kadar
ayrışıyor.

- `sektor_rsi_fark(window)`: hissenin RSI'ı − sektördeki diğer hisselerin aynı gündeki RSI'larının ortancası.
  −10'un altı: hisse sektörüne göre aşırı satılmış.
- `sektor_getiri_fark(window)`: son `window` mumdaki getiri − sektördekilerin aynı dönemdeki getirilerinin ortancası
  (yüzde puan).

Sektör: sembol listesindeki aynı pazar (BIST, ABD, …) ve aynı sektör adı, sadece hisseler, hisse hariç. Bir günde
değeri olan en az `MIN_PEERS` şirket yoksa o gün boştur (BIST'te birçok sektörde 3'ten az şirket var). Sektörde yeterli
şirket olduğu hâlde mumları okunamazsa hata verilir (taramada o sembolün satır hatası).
Diğer hisselerin mumları endekse göre göreli güçteki okuyucudan (`relative.use_loader`) alınır; okuyucu yoksa
değerler boştur. Strateji testinde (G-1071) yeterli şirket yoksa da hata verilir.

Geleceğe bakmama: her gün sadece o güne kadarki mumlar kullanılır; diğer hissenin o gün mumu yoksa en çok
`relative.FILL_LIMIT` mum önceki değeri kullanılır (aynı pazar, aynı saat dilimi).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.data.symbols import get_symbol
from vela.indicators import relative
from vela.indicators.rsi import rsi

MIN_PEERS = 3
MAX_PEERS = 30  # büyük sektörlerde (ABD teknoloji) sembol listesindeki sırayla ilk 30 şirket

_MEMO: dict[tuple, pd.Series] = {}
_MEMO_LIMIT = 4000


def peers(symbol: str | None) -> list[str]:
    """Aynı pazar + sektördeki diğer hisseler (ucuzluk analiziyle aynı tanım: `fundamentals.peer_symbols`)."""
    if not symbol:
        return []
    try:
        row = get_symbol(symbol)
    except KeyError:
        return []
    if row.get("asset_class") != "hisse":
        return []
    from vela.data.fundamentals import peer_symbols  # ağır modül: sadece gerekince
    return peer_symbols(symbol, limit=MAX_PEERS)


def _measure(close: pd.Series, measure: str, window: int) -> pd.Series:
    close = close.astype(float)
    if measure == "rsi":
        return rsi(close, window)
    return 100 * (close / close.shift(window) - 1)


def _naive(index) -> pd.DatetimeIndex:
    index = pd.DatetimeIndex(index)
    return index.tz_localize(None) if index.tz is not None else index


def _peer_measure(ticker: str, timeframe: str, measure: str, window: int) -> pd.Series | None:
    """Diğer hissenin ölçüsü (kendi bütün mumlarıyla); okunamazsa None. Aynı veriyle tekrar hesaplanmaz (taramada
    bir sektörün her hissesi aynı diğer hisseleri okur)."""
    loader = relative._LOADER.get()
    try:
        frame = loader(ticker, timeframe)
    except Exception:  # indirilemeyen diğer hisse sayılmaz
        return None
    if frame is None or frame.empty or "close" not in frame:
        return None
    close = frame["close"].astype(float)
    close = close[~close.index.duplicated(keep="last")].sort_index()
    if close.dropna().empty:
        return None
    key = (ticker, timeframe, measure, window, len(close), close.index[-1], float(close.iloc[-1]),
           close.index[0], float(close.iloc[0]))
    hit = _MEMO.get(key)
    if hit is None:
        if len(_MEMO) >= _MEMO_LIMIT:
            _MEMO.clear()
        hit = _measure(close, measure, window)
        hit.index = _naive(hit.index)
        _MEMO[key] = hit
    return hit


def _aligned(values: pd.Series, index: pd.DatetimeIndex) -> np.ndarray:
    """Her mumda o mumda (ya da en çok FILL_LIMIT mum önce) bilinen değer."""
    together = values.reindex(values.index.union(index))
    seen = pd.Series(np.where(together.notna(), np.arange(len(together)), np.nan), index=together.index).ffill()
    position = pd.Series(np.arange(len(together)), index=together.index)
    filled = together.ffill().where(position - seen <= relative.FILL_LIMIT)
    return filled.reindex(index).to_numpy(dtype=float)


def sector_gap(prices: pd.DataFrame, measure: str, window: int) -> pd.Series:
    """Hissenin ölçüsü − sektördeki diğer hisselerin ölçülerinin ortancası (en az MIN_PEERS değer yoksa boş)."""
    if measure not in ("rsi", "getiri"):
        raise ValueError("Ölçü rsi ya da getiri olmalıdır.")
    if window < (2 if measure == "rsi" else 1):
        raise ValueError(f"window değeri {2 if measure == 'rsi' else 1}'den küçük olamaz.")
    empty = pd.Series(np.nan, index=prices.index, dtype=float)
    symbol = prices.attrs.get("symbol")
    if relative._LOADER.get() is None or prices.empty:
        return empty
    others = peers(symbol)
    if len(others) < MIN_PEERS:
        if getattr(relative._LOADER.get(), "strict", False):
            raise ValueError(f"{symbol or 'Bu sembol'} için sektör karşılaştırması yapılamıyor: aynı pazar ve sektörde en az "
                             f"{MIN_PEERS} başka hisse gerekir ({len(others)} var).")
        return empty
    timeframe = prices.attrs.get("timeframe", "1d")
    index = _naive(prices.index)
    columns, late = [], 0
    for ticker in others:
        values = _peer_measure(ticker, timeframe, measure, int(window))
        if values is not None:
            columns.append(_aligned(values, index))
            late += values.index[-1] < index[-1]
    if len(columns) < MIN_PEERS:  # sektör yeterli ama mumlar okunamadı: sessizce "sağlayan yok" denmez (G-601 gibi)
        raise ValueError(f"Sektördeki hisselerin verisi okunamadı ({len(columns)}/{len(others)})")
    if getattr(relative._LOADER.get(), "fresh", False) and 2 * late > len(columns):  # tek hisse durdurulmuş olabilir
        raise ValueError(f"Sektördeki hisselerin çoğunun {index[-1]:%d.%m.%Y} kapanışı henüz gelmedi.")
    stacked = np.vstack(columns)
    counts = np.isfinite(stacked).sum(axis=0)
    middle = np.full(len(index), np.nan)
    enough = counts >= MIN_PEERS
    if enough.any():
        middle[enough] = np.nanmedian(stacked[:, enough], axis=0)
    own = _measure(prices["close"], measure, int(window)).to_numpy(dtype=float)
    return pd.Series(own - middle, index=prices.index)
