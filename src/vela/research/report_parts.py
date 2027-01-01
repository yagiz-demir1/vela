"""Rapor penceresinin üç bölümü (G-1820): aylara göre getiri, en büyük düşüşler ve işlem listesi.

Hepsi zaten ölçülmüş eğri ve pozisyonlardan okunur; yeni ölçü üretilmez. İşlem listesi kaydı şişirmesin diye en yeni
`MAX_TRADES` işlemle sınırlıdır; toplam sayı yanında yazar.
"""

from typing import Iterable, NamedTuple

import numpy as np
import pandas as pd

MAX_TRADES = 200
TOP_DRAWDOWNS = 5


class Held(NamedTuple):
    """Bir sembolün pozisyonları: günler (ya da adımlar), pozisyon ve i. adımdan i+1. adıma sermaye çarpanı."""
    symbol: str
    days: pd.DatetimeIndex
    amounts: np.ndarray
    growth: np.ndarray


def _day(moment) -> str:
    return pd.Timestamp(moment).date().isoformat()


def _short(value) -> float | None:
    """Kaydı küçük tutan yuvarlama (yüzde 0,01'in yüzde biri); tanımsız sayı None."""
    return round(float(value), 6) if value is not None and np.isfinite(value) else None


def monthly_returns(equity: pd.Series) -> list[dict]:
    """Takvim aylarının getirisi, yıl başına bir satır: {year, months: [12 değer; dönemin dışındaki ay None]}.

    Her ay önceki ayın son değerinden, ilk ay eğrinin ilk değerinden sayılır (`yearly_returns` ile aynı kural)."""
    equity = equity.dropna()
    if equity.empty:
        return []
    values = equity.to_numpy(dtype=float)
    months = np.asarray(equity.index.year) * 12 + np.asarray(equity.index.month) - 1
    last = np.flatnonzero(np.append(months[1:] != months[:-1], True))
    rows: dict[int, list] = {}
    previous = values[0]
    for month, end in zip(months[last].tolist(), values[last].tolist()):
        rows.setdefault(month // 12, [None] * 12)[month % 12] = _short(end / previous - 1) if previous else None
        previous = end
    return [{"year": year, "months": row} for year, row in rows.items()]


def largest_drawdowns(equity: pd.Series, count: int = TOP_DRAWDOWNS) -> list[dict]:
    """En derin düşüşler, en derini üstte: derinlik, tepe günü, dip günü, toparlandığı gün (sürüyorsa None).

    Bir düşüş, sermaye yeni tepesine ulaşana kadar tektir: içindeki ara yükselişler onu bölmez."""
    equity = equity.dropna()
    if equity.empty:
        return []
    values = equity.to_numpy(dtype=float)
    peaks = np.maximum.accumulate(values)
    under = np.concatenate(([False], values < peaks, [False]))
    starts, ends = np.flatnonzero(~under[:-1] & under[1:]), np.flatnonzero(under[:-1] & ~under[1:])
    if not len(starts):
        return []
    depth = np.zeros(len(values))
    np.divide(values, peaks, out=depth, where=peaks > 0)
    lows = np.array([start + int(np.argmin(depth[start:end])) for start, end in zip(starts, ends)])
    days = equity.index
    # Tepe, o değere ilk ulaşılan gündür (`drawdown_episode` gibi): tepede nakitte beklenen günler düşüşe sayılmaz.
    tops = np.maximum(np.searchsorted(peaks, peaks[starts - 1]), np.concatenate(([0], ends[:-1])))
    return [{"depth": _short(depth[lows[at]] - 1), "peak": _day(days[tops[at]]), "trough": _day(days[lows[at]]),
             "recovered": _day(days[ends[at]]) if ends[at] < len(values) else None}
            for at in np.argsort(depth[lows], kind="stable")[:count]]


def trade_rows(held: Iterable[Held], calendar: pd.DatetimeIndex) -> dict:
    """İşlem listesi, en yeni üstte: {total, net, rows: [[sembol, giriş, çıkış, gün, getiri, içindeyken en kötü], …]}.

    İşlem, aynı yöndeki kesintisiz pozisyondur (`metrics.trade_count` ile aynı sayı); getiri maliyetsizdir (`hit_rate`
    ile aynı ölçü). Açık işlemin çıkışı None'dır, getirisi son güne kadardır."""
    held = list(held)
    found, total = [], 0
    for at, item in enumerate(held):
        signs = np.concatenate(([0.0], np.sign(item.amounts), [0.0]))
        changes = np.flatnonzero(signs[1:] != signs[:-1])
        opened = np.flatnonzero(signs[changes + 1] != 0)
        total += len(opened)
        opened = opened[-MAX_TRADES:]
        firsts = changes[opened]
        found += zip(item.days.asi8[firsts].tolist(), [at] * len(opened), firsts.tolist(), changes[opened + 1].tolist())
    newest = sorted(found, key=lambda row: row[0], reverse=True)[:MAX_TRADES]
    ends = [min(end, len(held[at].days) - 1) for _, at, _, end in newest]
    starts = pd.DatetimeIndex([held[at].days[first] for _, at, first, _ in newest]).normalize()
    stops = pd.DatetimeIndex([held[at].days[end] for (_, at, _, _), end in zip(newest, ends)]).normalize()
    lengths = (calendar.searchsorted(stops) - calendar.searchsorted(starts)).tolist()  # aynı gün açılıp kapanan işlem 0
    texts = [np.datetime_as_string(days.to_numpy(), unit="D").tolist() for days in (starts, stops)]
    rows = []
    for (_, at, first, end), start, stop, length in zip(newest, *texts, lengths):
        path = np.cumprod(held[at].growth[first:end])
        gain, worst = (path[-1] - 1, min(path.min() - 1, 0.0)) if len(path) else (0.0, 0.0)
        rows.append([held[at].symbol, start, stop if end < len(held[at].days) else None, length, _short(gain), _short(worst)])
    return {"total": total, "net": False, "rows": rows}


def listed_trades(symbol: str, trades: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    """Tek sembol testinin işlem tablosu (`trade_list`) aynı biçimde; getiri maliyet dahildir (`net_getiri`).

    `days`: testin mumları (saatlik mumda süre yine gün olarak sayılır)."""
    calendar = days.normalize().unique()  # süre işlem günü olarak sayılır; aynı gün açılıp kapanan işlem 0
    rows = []
    for row in trades.sort_values("giris_tarihi", ascending=False, kind="stable").head(MAX_TRADES).to_dict("records"):
        closed = not pd.isna(row["cikis_tarihi"])
        end = row["cikis_tarihi"] if closed else days[-1]
        rows.append([symbol, _day(row["giris_tarihi"]), _day(end) if closed else None,
                     int(calendar.searchsorted(end.normalize()) - calendar.searchsorted(row["giris_tarihi"].normalize())),
                     _short(row["net_getiri"]), _short(row["en_kotu"])])
    return {"total": len(trades), "net": True, "rows": rows}


def equity_parts(equity: pd.Series) -> dict:
    """Yalnız sermaye eğrisinden çıkan iki bölüm."""
    return {"monthly": monthly_returns(equity), "drawdowns": largest_drawdowns(equity)}
