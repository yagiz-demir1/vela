"""Uzun Vade sepetinin hesabı (G-2314): başlangıç parası, aylık para, dönemli dengeleme, iki ayrı getiri ve risk payı.

Kurallar (Uzun Vade planı, 02.01.2027):
- Aylık para ayın ilk işlem gününün kapanışında, hedef paylara göre alınır. Dengeleme günüyse önce para eklenir, sonra bütün
  sepet hedef paylara getirilir (alım ve satım netleşir, maliyet yalnız net tutardan).
- **Zaman ağırlıklı getiri** sepetin kendisini ölçer: para giriş günlerinden etkilenmez, fonlarla karşılaştırılır.
- **Para ağırlıklı getiri** yatıranın getirisidir: her ödemenin günü sayılır (iç verim oranı).
- Düşüş ve oynaklık zaman ağırlıklı eğriden ölçülür; yoksa yeni para düşüşü saklar.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from vela.engine.factor import PERIODS
from vela.engine.portfolio import cost_rates

YEAR = 365.25
WEEKS = 52
MIN_WEEKS = 52  # risk payı ve birlikte hareket bundan kısa geçmişten hesaplanmaz
RISK_WEEKS = 156  # son üç yıl


@dataclass(frozen=True)
class History:
    """`table`: gün → `value` (paranın değeri), `paid` (o güne kadar yatırılan), `index` (zaman ağırlıklı, 1'den başlar)."""

    table: pd.DataFrame
    flows: pd.Series  # ödeme günü → tutar
    costs: float
    held: pd.Series  # son gün varlık başına tutar


def first_days(index: pd.DatetimeIndex, every: str, open_days: np.ndarray | None = None) -> pd.DatetimeIndex:
    """Her dönemin ilk günü; `open_days` verilirse bütün borsaların açık olduğu ilk gün (dönemde hiç yoksa yine ilk gün)."""
    if every not in PERIODS:
        raise ValueError(f"Bilinmeyen dengeleme sıklığı: {every}")
    days = pd.DatetimeIndex(index)
    usable = np.ones(len(days), bool) if open_days is None else np.asarray(open_days, bool)
    table = pd.DataFrame({"period": days.to_period(PERIODS[every]), "day": days, "late": ~usable})
    return pd.DatetimeIndex(table.sort_values(["period", "late", "day"]).drop_duplicates("period")["day"])


def simulate(closes: pd.DataFrame, weights: dict[str, float], *, initial: float, monthly: float, rebalance: str,
             cost_bps: float | dict = 0.0, open_days: np.ndarray | None = None) -> History:
    """`closes`: boşluksuz kapanışlar (gün × varlık, sonucun parasında); ilk gün ilk alım günüdür.

    Başlangıç parası yoksa ilk aylık ödeme ilk günde yapılır; varsa aylık ödemeler sonraki aydan başlar."""
    if initial < 0 or monthly < 0 or initial + monthly <= 0:
        raise ValueError("Başlangıç parası ya da aylık para 0'dan büyük olmalı.")
    plan = np.array([float(weights[name]) for name in closes.columns])
    if (plan < 0).any() or abs(plan.sum() - 1) > 1e-9:
        raise ValueError("Payların toplamı 100 olmalı.")
    prices = closes.to_numpy(dtype=float)
    if closes.empty or not (prices > 0).all():
        raise ValueError("Sepetteki bütün varlıkların her gün fiyatı olmalı.")
    days = pd.DatetimeIndex(closes.index)
    rates = np.broadcast_to(np.asarray(cost_rates(cost_bps, closes), dtype=float), prices.shape)
    later = days.to_period("M") > days[0].to_period("M")
    pay = np.isin(days, first_days(days, "ay", open_days)) & later
    level = np.isin(days, first_days(days, rebalance, open_days))
    periods = days.to_period(PERIODS[rebalance])
    level = np.append(True, (level & (periods > periods[0]))[1:])  # ilk gün sepet hedef paylarla kurulur

    held = np.zeros(len(plan))
    value, paid, index, flows = np.empty(len(days)), np.empty(len(days)), np.empty(len(days)), {}
    total_paid = costs = 0.0
    level_index = 1.0
    for t in range(len(days)):
        if t:
            held = held * (prices[t] / prices[t - 1])
        before = held.sum()
        if t:
            level_index *= before / value[t - 1]
        money = (initial or monthly) if t == 0 else monthly if pay[t] else 0.0
        if money or level[t]:
            capital = before + money
            if level[t]:
                cost = float(np.sum(rates[t] * np.abs(plan * capital - held)))
                held = plan * (capital - cost)
            else:  # yalnız yeni para alınır; maliyeti de ondan çıkar
                cost = float(np.sum(rates[t] * plan * money))
                held = held + plan * money * (1 - rates[t])
            costs += cost
            level_index *= 1 - cost / capital
        if money:
            flows[days[t]] = money
            total_paid += money
        value[t], paid[t], index[t] = held.sum(), total_paid, level_index
    table = pd.DataFrame({"value": value, "paid": paid, "index": index}, index=days)
    return History(table, pd.Series(flows, dtype=float), costs, pd.Series(held, index=closes.columns))


def years_between(first, last) -> float:
    return (pd.Timestamp(last) - pd.Timestamp(first)).days / YEAR


def money_weighted(flows: pd.Series, final: float, end) -> float | None:
    """Para ağırlıklı yıllık getiri: ödemeleri son değere götüren sabit oran. Bir yıldan kısa dönemde None."""
    if flows.empty or final <= 0 or years_between(flows.index[0], end) < 1:
        return None
    left = np.array([years_between(day, end) for day in flows.index])
    amounts = flows.to_numpy(dtype=float)

    def grown(rate: float) -> float:
        return float(np.sum(amounts * (1 + rate) ** left))

    low, high = -1 + 1e-12, 1.0
    if grown(low) > final:  # son günkü ödeme bile son değerden büyük: çözüm yok
        return None
    while grown(high) < final:
        high *= 2
    for _ in range(200):  # ödemeler hep artı: değer oranla hep artar, tek çözüm vardır
        middle = (low + high) / 2
        low, high = (middle, high) if grown(middle) < final else (low, middle)
    return (low + high) / 2


def summary(history: History) -> dict:
    """Sayılar: yatırılan, son değer, kazanç, iki yıllık getiri, toplam getiri, oynaklık, en derin düşüş, maliyet."""
    table = history.table
    index, years = table["index"], years_between(table.index[0], table.index[-1])
    weekly = week_returns(index.to_frame())["index"]
    start = np.concatenate(([1.0], index.to_numpy()))  # ilk alımın maliyeti de düşüştür
    final, paid = float(table["value"].iloc[-1]), float(table["paid"].iloc[-1])
    return {"paid": paid, "final": final, "gain": final - paid, "years": years, "costs": history.costs,
            "money_weighted": money_weighted(history.flows, final, table.index[-1]),
            "time_weighted": float(index.iloc[-1] ** (1 / years) - 1) if years >= 1 else None,
            "total": float(index.iloc[-1] - 1),
            "volatility": float(weekly.std() * np.sqrt(WEEKS)) if len(weekly) >= MIN_WEEKS else None,
            "max_drawdown": float((start / np.maximum.accumulate(start)).min() - 1)}


def week_returns(closes: pd.DataFrame) -> pd.DataFrame:
    """Haftalık getiriler. Günlük değil: ABD ve Avrupa aynı gün farklı saatte kapanır, günlük birlikte hareket küçük çıkar."""
    return closes.resample("W-FRI").last().dropna(how="any").pct_change(fill_method=None).iloc[1:]


def risk(closes: pd.DataFrame, weights: dict[str, float]) -> dict | None:
    """Son üç yılın haftalık getirilerinden beklenen yıllık oynaklık, varlık başına risk payı ve birlikte hareket (korelasyon).

    Risk payı: varlığın sepetin toplam oynaklığına katkısı; toplamı 1'dir, riski azaltan varlıkta eksi olur. Geçmiş kısaysa None."""
    weekly = week_returns(closes).iloc[-RISK_WEEKS:]
    if len(weekly) < MIN_WEEKS:
        return None
    plan = np.array([float(weights[name]) for name in closes.columns])
    covariance = np.atleast_2d(np.cov(weekly.to_numpy(), rowvar=False)) * WEEKS
    variance = float(plan @ covariance @ plan)
    if variance <= 0:
        return None
    own = np.sqrt(np.diag(covariance))
    scale = np.outer(own, own)
    related = np.divide(covariance, scale, out=np.full_like(covariance, np.nan), where=scale > 0)
    return {"volatility": variance ** 0.5, "share": pd.Series(plan * (covariance @ plan) / variance, index=closes.columns),
            "own": pd.Series(own, index=closes.columns), "related": pd.DataFrame(related, closes.columns, closes.columns),
            "weeks": len(weekly), "first": weekly.index[0], "last": closes.index[-1]}
