"""İşlem sayısı, isabet oranı (G-017, G-044), kâr faktörü (G-1420) ve en iyi işlemler çıkarılınca kalan pozisyonlar (G-1012)."""

from typing import Callable, Collection

import numpy as np
import pandas as pd

from vela.engine.mixed_cash import per_asset
from vela.engine.shorting import carried_weights, price_factors


BEST_TRADES = 5


def _signs(positions: pd.Series) -> np.ndarray:
    """Pozisyon işaretleri: pozitif 1, sıfır 0, diğerleri (negatif ve NaN) -1."""
    p = positions.to_numpy(dtype=float)
    return np.where(p > 0, 1, np.where(p == 0, 0, -1))


def _trade_starts(signs: np.ndarray) -> np.ndarray:
    """İşlemin başladığı günler: pozisyon var ve işareti önceki günden farklı (önceki gün nakit dahil)."""
    previous = np.concatenate(([0], signs[:-1]))
    return (signs != 0) & (signs != previous)


def trade_start_indices(positions: pd.Series) -> np.ndarray:
    """İşlemlerin başladığı günlerin sıra numaraları (`trade_count` ile aynı işlemler; G-137 Monte Carlo)."""
    if positions.empty:
        return np.array([], dtype=int)
    return np.flatnonzero(_trade_starts(_signs(positions)))


def trade_count(positions: pd.Series) -> int:
    """Stratejinin yaptığı toplam işlem sayısını hesaplar.

    Aynı işaretli (pozitif veya negatif) kesintisiz pozisyon dizisi tek bir işlemdir.
    İşaret değişimi (örn. -1'den 0.5'e) eski işlemin bitip yenisinin başladığını gösterir.
    Büyüklük değişimi (0.5 -> 1) yeni işlem sayılmaz.
    """
    if positions.empty:
        return 0
    return int(np.count_nonzero(_trade_starts(_signs(positions))))


ZERO_RETURN = 1e-12


def hit_rate(close: pd.Series, positions: pd.Series) -> float:
    """Kârlı işlemlerin toplam işlem sayısına oranını hesaplar.

    Her işlem dizisi için günlük getiriler bileşik olarak hesaplanır: Π(1 + pozisyon * getiri) - 1.
    Açığa satışta adet sabittir (G-1070): sonuç işlem listesindeki getiriyle aynıdır.
    i. gündeki pozisyon i+1. gündeki fiyat hareketini kazanır; son günün pozisyonunun getirisi yoktur,
    bu yüzden son gün başlayan işlem getirisi 0 olan (kârsız) bir işlem sayılır (trade_count ile aynı
    işlemler sayılır). Açığa satış işlemleri (negatif pozisyon) fiyat düşerken kâr yazar.
    """
    if len(close) != len(positions):
        raise ValueError("close ve positions uzunlukları aynı olmalıdır.")
    if positions.empty:
        return np.nan

    signs = _signs(positions)
    starts = _trade_starts(signs)
    if not starts.any():
        return np.nan

    p = positions.to_numpy(dtype=float)
    c = close.to_numpy(dtype=float)
    factors = np.ones(len(p))
    if (p < 0).any():
        factors[:-1] = price_factors(carried_weights(c, p, stop_at_zero=False)[1][:-1], c[1:] / c[:-1] - 1.0)
    else:
        factors[:-1] = 1.0 + p[:-1] * (c[1:] / c[:-1] - 1.0)

    active = signs != 0
    trade_ids = np.cumsum(starts)[active]
    segment_starts = np.concatenate(([0], np.flatnonzero(np.diff(trade_ids)) + 1))
    # Her işlemin çarpanları sırayla çarpılır (np.multiply.reduceat soldan sağa çarpar).
    trade_returns = np.multiply.reduceat(factors[active], segment_starts) - 1.0
    # Getirisi tam 0 olan işlem kazanç değildir; çarpım 1'e 1e-16 yakın çıkabildiği için eşik (G-1092)
    return float(np.count_nonzero(trade_returns > ZERO_RETURN) / len(trade_returns))


def _net_gains(prices: np.ndarray, held: np.ndarray, days: pd.DatetimeIndex, cost_rate, cash,
               borrow_bps: float, futures: np.ndarray, columns) -> np.ndarray:
    """Gün × varlık: o günkü ağırlığın ertesi güne kadarki log katkısı; maliyet, ödünç ve kaçırılan nakit faizi düşülmüş.

    Tek varlıkta açığa satış motordaki gibi sabit adetle ölçülür (G-1070). `futures`: açığa satışta faiz kaçırılmayan,
    ayrıca kazanılan varlıklar (G-1038)."""
    size = np.abs(held)
    signs = np.sign(held)
    before = np.vstack([np.zeros((1, held.shape[1])), held[:-1]])
    kept = np.sign(before) == signs  # aynı işlem sürüyor: sadece büyüklük değişiminin maliyeti
    carried = held
    if held.shape[1] == 1 and (held < 0).any():
        before_one, carried_one = carried_weights(prices[:, 0], held[:, 0])
        before, carried = before_one[:, None], carried_one[:, None]
    rate = np.broadcast_to(np.asarray(cost_rate, dtype=float), held.shape)
    cost = rate * np.where(kept, np.abs(carried - before), size)
    closing = signs[1:] != signs[:-1]
    cost[:-1] += np.where(closing, rate[1:] * np.abs(before[1:]), 0.0)  # çıkış maliyeti işlemin son gününe yazılır
    daily = carried[:-1] * np.nan_to_num(prices[1:] / prices[:-1] - 1.0)
    if cash is not None:
        daily = daily - np.where(futures, carried, size)[:-1] * per_asset(cash, columns)[1:]
    if borrow_bps > 0:
        nights = np.diff(days.to_numpy().astype("datetime64[D]")).astype(float)
        daily = daily - np.maximum(-carried[:-1], 0.0) * borrow_bps / 10000.0 / 365.0 * nights[:, None]
    gains = -cost
    gains[:-1] += np.log1p(np.maximum(daily, -1.0 + 1e-12))  # sermayeyi bitiren gün: log tanımsız kalmasın
    return gains


def _trade_gains(closes: pd.DataFrame, weights: pd.DataFrame, cost_rate, cash: pd.Series | None, borrow_bps: float,
                 short_interest: Collection[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Her işlemin ilk günü, bitişi ve log kazancı. Günler, sonuna boş gün eklenmiş varlıklar art arda dizilince sıra numarasıdır."""
    days, assets = weights.shape
    gains = np.zeros((days + 1, assets))  # son satır boş: varlıklar art arda dizilince işlemler birbirine karışmaz
    gains[:-1] = _net_gains(closes.to_numpy(dtype=float), weights.to_numpy(dtype=float), closes.index, cost_rate, cash,
                            borrow_bps, closes.columns.isin(list(short_interest)), closes.columns)
    signs = np.vstack([np.sign(weights.to_numpy(dtype=float)), np.zeros((1, assets))]).ravel(order="F")
    changes = np.flatnonzero(np.diff(signs, prepend=0.0))  # işaretin değiştiği günler: işlemin ilk günü ya da sonrası
    starts = np.flatnonzero(signs[changes] != 0)
    total = np.concatenate(([0.0], np.cumsum(gains.ravel(order="F"))))
    first, end = changes[starts], changes[starts + 1]  # her işlemin bitişi vardır: son satırda işaret 0
    return first, end, total[end] - total[first]


def net_trade_returns(closes: pd.DataFrame, weights: pd.DataFrame, cost_rate=0.0, borrow_bps: float = 0.0) -> np.ndarray:
    """İşlem başına net getiri (G-1420): sermayeye katkısı, pozisyon büyüklüğü, işlem ve ödünç maliyeti dahil; boştaki
    paranın faizi hariç. Sıra: varlık varlık, her varlıkta zaman sırası (`trade_list` ile aynı işlemler)."""
    return np.expm1(_trade_gains(closes, weights, cost_rate, None, borrow_bps, ())[2])


def profit_factor(returns) -> float | None:
    """Kâr faktörü (G-1420): kazandıran işlemlerin getiri toplamı / kaybettirenlerin getiri toplamı. Getiri sermayeye
    oran olduğundan her işlem eşit sayılır (sermaye büyüdükçe son işlemler ağır basmaz). Kaybettiren işlem yoksa None."""
    returns = np.asarray(returns, dtype=float)
    lost = -returns[returns < -ZERO_RETURN].sum()
    return float(returns[returns > ZERO_RETURN].sum() / lost) if lost > 0 else None


def without_best_trades(closes: pd.DataFrame, weights: pd.DataFrame, count: int, cost_rate=0.0,
                        cash: pd.Series | None = None, borrow_bps: float = 0.0,
                        short_interest: Collection[str] = ()) -> tuple[pd.DataFrame, int]:
    """En çok kazandıran `count` işlemin günleri nakde çevrilmiş ağırlıklar ve toplam işlem sayısı (G-1012).

    İşlem `trade_count`'taki gibidir (varlık başına aynı işaretli kesintisiz ağırlıklar). Kazancı, portföye bileşik
    katkısıdır: Σ log(1 + ağırlık · ertesi günün getirisi) − giriş ve çıkış maliyeti − o günlerde kaçırılan nakit faizi
    ve ödünç maliyeti. Nakitten az kazandıran işlem çıkarılmaz; böylece kalan sonuç asıl sonuçtan iyi olamaz.
    `short_interest`: motordaki gibi (`run_portfolio`). `cost_rate`: oran (kesir), varlık başına ya da gün × varlık dizi. Ertesi gün açılışında işlem yapılıyorsa `closes`
    yerine pozisyonun gerçekten işlem gördüğü fiyatlar verilir.
    """
    held = weights.to_numpy(dtype=float)
    days = len(held)
    first, end, gain = _trade_gains(closes, weights, cost_rate, cash, borrow_bps, short_interest)
    left = held.copy()
    for trade in np.argsort(-gain, kind="stable")[:count]:
        if gain[trade] > 0:
            asset, day = divmod(int(first[trade]), days + 1)
            left[day:day + int(end[trade] - first[trade]), asset] = 0.0
    return pd.DataFrame(left, index=weights.index, columns=weights.columns), len(first)


def best_trades_report(closes: pd.DataFrame, weights: pd.DataFrame,
                       measure: Callable[[pd.DataFrame], dict[str, float]], **costs) -> dict:
    """En iyi `BEST_TRADES` işlem olmasaydı getiri: `{count, trades, total_return, annual_return}`.

    `measure(ağırlıklar)`: aynı motor, maliyet ve faizle sermaye ölçüleri; `costs`: `without_best_trades`'in maliyetleri.
    İşlem sayısı `BEST_TRADES`'i aşmıyorsa
    getiriler None: geriye strateji kalmaz.
    """
    left, trades = without_best_trades(closes, weights, BEST_TRADES, **costs)
    metrics = measure(left) if trades > BEST_TRADES else {}
    return {"count": BEST_TRADES, "trades": trades, "total_return": metrics.get("total_return"),
            "annual_return": metrics.get("annual_return")}
