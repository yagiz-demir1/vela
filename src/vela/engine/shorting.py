"""Açığa satışta satılan adet sabit kalır (G-1070).

Pozisyon serisi hedeftir: -1, "sermaye kadar açığa sat" demektir. Hedef değişmedikçe satılan adede dokunulmaz; bu yüzden
fiyat oynadıkça pozisyonun sermayeye oranı hedeften uzaklaşır (fiyat düşünce küçülür, yükselince büyür). Eskiden motor
oranı her gün maliyetsiz olarak hedefe geri çekiyordu ve sonuç işlem listesini tutmuyordu.

Oranı sadece fiyat değiştirir; nakit faizi ve ödünç maliyeti sermayeyi değiştirir, oranı değiştirmez (yaklaşım).
Başka paraya çevrilen ve faizli ölçümde teminat varlığın parasında durur, boştaki nakit gibi kur farkını kazanır (G-2279): oran
yerel fiyattan izlenir, kur farkını `collateral_gain` ekler. Böylece sonuç = yerel sonuç × kur.
Alım pozisyonları burada değişmez: 1 zaten sabit adettir, 0 ile 1 arası her gün hedefte tutulur (`rebalancing`).
"""

import numpy as np


def carried_weights(prices: np.ndarray, targets: np.ndarray, stop_at_zero: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """Fiyat noktalarındaki gerçek oranlar: (işlemden önce, işlemden sonra). İkisi de sermayeye orandır.

    `targets[i]`: i. noktada istenen pozisyon. Sonraki, i'den i+1'e taşınır; ikisinin farkı i'de yapılan işlemdir.
    Zarar sermayeyi bitirirse o noktadan sonra pozisyon 0'dır (`stop_at_zero=False`: her işlem tek başına ölçülür,
    sonraki işlemler sürer).
    Örnek: fiyat 100 → 80, hedef -1: sermaye 1,2 olur, oran -0,8 / 1,2 = -0,667.
    """
    prices = np.asarray(prices, dtype=float)
    targets = np.asarray(targets, dtype=float)
    previous = np.concatenate(([0.0], targets[:-1]))
    points = np.arange(len(targets))
    start = np.maximum.accumulate(np.where(targets != previous, points, 0))  # hedefin son değiştiği nokta

    def drift(target: np.ndarray, entry: np.ndarray, now: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        short = target < 0
        ratio = np.divide(now, entry, out=np.ones(len(now)), where=short)
        capital = 1.0 + np.where(short, target * (ratio - 1.0), 0.0)
        broke = capital <= 0
        return np.where(short, target * ratio / np.where(broke, 1.0, capital), target), broke

    after, _ = drift(targets, prices[start], prices)
    before = np.zeros(len(targets))
    before[1:], broke = drift(targets[:-1], prices[start[:-1]], prices[1:])
    if stop_at_zero and broke.any():
        ruin = int(np.argmax(broke)) + 1
        before[ruin:] = 0.0
        after[ruin:] = 0.0
    return before, after


def price_factors(weights: np.ndarray, price_returns: np.ndarray) -> np.ndarray:
    """Taşınan oranın (`carried_weights`, işlemden sonra) günlük sermaye çarpanı; sermaye 0'ın altına inmez."""
    return np.maximum(1.0 + weights * price_returns, 0.0)


def fx_moves(fx: np.ndarray) -> np.ndarray:
    """Kurun (1 birim varlık parasının ölçüm parası karşılığı) bir noktadan sonrakine değişimi; kuru olmayan günde 0."""
    return np.nan_to_num(fx[1:] / fx[:-1] - 1.0)


def collateral_gain(held: np.ndarray, carried: np.ndarray, moves: np.ndarray) -> np.ndarray:
    """Açığa satışta teminatın günlük kur kazancı, sermayeye oranla (G-2279). Ölçüm parasındaki fiyat getirisi (oran × getiri) satılan
    hissenin kur farkını da zarar yazar; bu ek, ikisinin toplamını "yerel kazanç, sonra kur" yapar. `held`: hedef, `carried`: taşınan oran.
    Vadeliyle satışta nakit faizi zaten teminatın ve satış tutarının kur farkını taşır: faizle birlikte sayılıyorsa bu ek verilmez."""
    return np.where(held[:-1] < 0, (np.abs(held) - carried)[:-1] * moves, 0.0)
