"""Faktör portföyü (G-390): endeks üyelerini bir finansal orana göre sırala, en iyi / en kötü N hisseyi eşit ağırlıkla
tut, dönem başında yeniden dengele.

- Sıralama günü her dönemin (ay, çeyrek, yıl) ilk işlem günüdür. O günün kapanışında bilinen oran kullanılır (oranlar
  nokta-zamanlıdır: `data/fundamentals_pit.py`, açıklanma gününden sonra görünür); işlem aynı kapanışta (ya da
  "ertesi gün" varsayımında bir gün sonra) yapılır.
- Sadece o gün endeks üyesi olan ve oranı olan hisseler sıralanır. Eşitlikte sembol adı sırası (sonuç tekrarlanabilir).
- İki dengeleme arasında pozisyonlar kendi fiyatlarıyla büyür/küçülür (her gün eşit ağırlığa çekilmez; bedava günlük
  dengeleme olmasın). Maliyet sadece dengeleme günündeki alım-satım tutarından alınır.
- Fiyatı biten (borsadan çıkan) hisse son fiyatında bekler, sonraki dengelemede satılır.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from vela.engine.portfolio import cost_rates

PERIODS = {"ay": "M", "ceyrek": "Q", "yil": "Y"}


def rebalance_days(index, every: str) -> pd.DatetimeIndex:
    """Her dönemin (`ay`, `ceyrek`, `yil`) `index`teki ilk günü."""
    if every not in PERIODS:
        raise ValueError(f"Bilinmeyen dengeleme sıklığı: {every}")
    index = pd.DatetimeIndex(index)
    if index.empty:
        return index
    periods = index.to_period(PERIODS[every])
    first = ~pd.Series(periods).duplicated().to_numpy()
    return index[first]


def ranked(row: pd.Series, lower_better: bool, groups: dict[str, str] | None = None) -> list[str]:
    """Değerlerin iyiden kötüye sembol sırası; eşitlikte ad sırası.

    `groups` (sembol → grup) verilirse her hisse önce kendi grubunda sıralanır, sonra gruplar yüzdelik yerle
    birleştirilir ((sıra − 0,5) / gruptaki hisse): muhasebesi farklı iki grubun rakamları doğrudan karşılaştırılmaz ve
    her grup listelerde kabaca payı kadar yer alır (G-952). Bir grupta tek hisse varsa ayırma yapılmaz."""
    ordered = [name for name, _ in sorted(row.items(), key=lambda item: (item[1] if lower_better else -item[1], item[0]))]
    if not groups:
        return ordered
    parts: dict[str, list[str]] = {}
    for name in ordered:
        parts.setdefault(groups.get(name, ""), []).append(name)
    if min(map(len, parts.values()), default=0) < 2:  # tek hisselik grubun kendi içinde sırası olmaz
        return ordered
    place = {name: (i + 0.5) / len(part) for part in parts.values() for i, name in enumerate(part)}
    return sorted(ordered, key=lambda name: (place[name], name))


def selections(values: pd.DataFrame, members: pd.DataFrame, n: int, lower_better: bool,
               groups: dict[str, str] | None = None) -> pd.DataFrame:
    """Her sıralama günü (satır) için en iyi ve en kötü `n` sembol.

    `values`: gün × sembol oran; `members`: gün × sembol üyelik (bool). Dönen tablo: `best`, `worst` (liste),
    `eligible` (üye ve oranı olan), `members` (üye sayısı). `groups`: ayrı sıralanacak gruplar (`ranked`).
    """
    rows = []
    for day in values.index:
        member = members.loc[day].fillna(False).astype(bool)
        row = values.loc[day][member.reindex(values.columns, fill_value=False).to_numpy()].dropna()
        names = ranked(row, lower_better, groups)
        rows.append({"best": names[:n], "worst": ranked(row, not lower_better, groups)[:n],
                     "eligible": len(names), "members": int(member.sum())})
    return pd.DataFrame(rows, index=values.index, columns=["best", "worst", "eligible", "members"])


def equal_targets(picks: dict, columns) -> pd.DataFrame:
    """{gün: [semboller]} → gün × sembol hedef ağırlık (seçilenlere eşit, toplam 1; boş liste = hepsi nakit)."""
    days = sorted(picks)
    out = pd.DataFrame(0.0, index=pd.DatetimeIndex(days), columns=list(columns))
    for day in days:
        if picks[day]:
            out.loc[day, picks[day]] = 1.0 / len(picks[day])
    return out


def run_rebalanced(closes: pd.DataFrame, targets: pd.DataFrame, cost_bps: "float | dict" = 0.0,
                   cash_returns: pd.Series | None = None) -> pd.DataFrame:
    """Sadece `targets` günlerinde hedef ağırlığa dengelenen portföyün sermaye eğrisi (1'den başlar).

    `closes`: ileri doldurulmuş kapanışlar (gün × sembol); `targets`: dengeleme günü × sembol ağırlık (toplam ≤ 1;
    kalanı nakit, varsa `cash_returns` kazanır). İlk dengelemeden önce sermaye nakittedir. `cost_bps` `run_portfolio`
    gibi (tek sayı, sembol başına sayı ya da günlük seri). Çıktı: `returns`, `equity`, `before_trade` (o günün
    dengelemesinden ve maliyetinden önceki sermaye); `attrs["turnover"]` her
    dengelemede alım + satım tutarı / sermaye.
    """
    targets = targets.reindex(columns=closes.columns, fill_value=0.0)
    if not targets.index.isin(closes.index).all():
        raise ValueError("Dengeleme günleri fiyat tablosunda olmalı.")
    if targets.isna().any().any() or (targets < 0).any().any() or (targets.sum(axis=1) > 1 + 1e-9).any():
        raise ValueError("Hedef ağırlıklar 0 ya da pozitif, toplamı en çok 1 olmalı.")
    prices = closes.to_numpy(dtype=float)
    rows = closes.index.get_indexer(targets.index)
    if ((targets.to_numpy() > 0) & np.isnan(prices[rows])).any():
        raise ValueError("Fiyatı olmayan sembole ağırlık verilemez.")
    rates = cost_rates(cost_bps, closes)
    rates = np.broadcast_to(np.asarray(rates, dtype=float), prices.shape) if np.ndim(rates) == 2 else \
        np.broadcast_to(np.asarray(rates, dtype=float), (len(closes), prices.shape[1]))
    cash = cash_returns.reindex(closes.index).fillna(0.0).to_numpy(dtype=float) if cash_returns is not None else None
    growth = np.ones_like(prices)
    growth[1:] = np.nan_to_num(prices[1:] / prices[:-1], nan=1.0)
    plan = dict(zip(rows, targets.to_numpy(dtype=float)))
    held = np.zeros(prices.shape[1])
    idle = 1.0
    equity = np.empty(len(closes))
    before = np.empty(len(closes))
    turnover = []
    for t in range(len(closes)):
        if t:
            held = held * growth[t]
            if cash is not None:
                idle *= 1.0 + cash[t]
        before[t] = held.sum() + idle
        if t in plan:
            total = before[t]
            trade = np.abs(plan[t] * total - held) / total if total > 0 else np.zeros_like(held)
            total -= total * float(np.sum(rates[t] * trade))
            held = plan[t] * total
            idle = total - held.sum()
            turnover.append(float(trade.sum()))
        equity[t] = held.sum() + idle
    curve = pd.Series(equity, index=closes.index)
    out = pd.DataFrame({"returns": curve.pct_change().fillna(0.0), "equity": curve,
                        "before_trade": before})
    out.attrs["turnover"] = turnover
    return out


def binomial_chance(wins: int, total: int) -> float | None:
    """Yazı-tura varsayımıyla (p = 0,5) en az bu kadar uç bir sonucun iki yönlü olasılığı; dönem yoksa None."""
    if total <= 0:
        return None
    extreme = min(wins, total - wins)
    tail = sum(math.comb(total, k) for k in range(extreme + 1)) / 2 ** total
    return min(1.0, 2 * tail)


# Student t dağılımının %97,5 noktası (serbestlik derecesi 4-30; sonrası normal dağılıma yakın)
T_975 = (2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093,
         2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)
MIN_EDGE_YEARS = 5


def yearly_edge(log_differences, per_year: int) -> dict | None:
    """Dönem başına log getiri farklarından (portföy − karşılaştırma) yıllık fark ve %95 şans aralığı (G-948).

    Standart hata bir yıllık (örtüşen, dairesel) dilimlerin toplamından gelir: art arda ayların benzerliği korunur.
    Aralık yıl sayısına göre t dağılımıyla genişler; `MIN_EDGE_YEARS` yıldan kısa seride None. Aralık sıfırı içeriyorsa
    fark şansla açıklanabilir. {"annual", "low", "high"} (oran)."""
    values = np.asarray(log_differences, dtype=float)
    years = len(values) / per_year
    if years < MIN_EDGE_YEARS:
        return None
    sums = sum(np.roll(values, -shift) for shift in range(per_year))  # her dönemden başlayan bir yıl
    annual = float(sums.mean())
    error = float(np.sqrt(((sums - annual) ** 2).mean() / (years - 1)))
    freedom = int(years) - 1
    margin = error * (T_975[freedom - 4] if freedom <= 30 else 1.96)
    return {name: float(np.expm1(value)) for name, value in
            (("annual", annual), ("low", annual - margin), ("high", annual + margin))}
