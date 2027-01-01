"""Monte Carlo testi: sonuç işlemlerin şanslı bir sırasına mı dayanıyor (G-137)?

Sermaye eğrisi işlem bloklarına bölünür. Bir blok, işlemin başladığı günden sonraki işlemin başladığı güne kadar
sürer (aradaki nakit günleri dahil); i. gündeki pozisyon i+1. günün hareketini kazandığı için bloğun ilk getirisi
işlemin başladığı günün ertesi günüdür. İlk işlemden önceki günler sabit bir başlangıç olarak kalır. Maliyet,
nakit faizi ve risk kuralları sermaye eğrisinde olduğu için bloklara kendiliğinden girer.

İki yöntem:
- Sıra karıştırma: bloklar rastgele sırayla dizilir (gün gün yol korunur). Bileşik toplam getiri değişmez, en büyük
  düşüş değişir. Karıştırılmış sıraların çoğunda düşüş gerçek sıradakinden derinse gerçek sıra şanslıdır.
- Yeniden örnekleme (bootstrap): aynı sayıda blok yerine koyarak seçilir. Toplam getirinin ve düşüşün dağılımını,
  zarar etme olasılığını verir; kâr birkaç işleme dayanıyorsa dağılım geniş çıkar.

Tohum sabittir: aynı girdi her çalıştırmada aynı sonucu verir.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from vela.metrics.trades import trade_start_indices

CHUNK = 100  # aynı anda işlenen sıra sayısı (bellek işlem sayısıyla sınırlı kalır)
MIN_TRADES = 10  # daha az işlemde blokların dağılımı anlamlı değil
LUCKY_SHARE = 0.9  # karıştırılmış sıraların en az %90'ında düşüş daha derinse gerçek sıra şanslı
METHOD = ("İşlemler (sonraki işleme kadarki nakit günleriyle) {n} kez rastgele sıraya dizildi ve {n} kez yerine "
          "koyarak yeniden seçildi; maliyet, nakit faizi ve risk kuralları dahil.")


def _drawdowns(paths: np.ndarray) -> np.ndarray:
    """Her satırdaki sermaye yolunun en büyük düşüşü (negatif)."""
    peaks = np.maximum.accumulate(paths, axis=1)
    return (paths / peaks - 1.0).min(axis=1)


def _percentiles(values: np.ndarray) -> dict:
    p5, p50, p95 = np.percentile(values, [5, 50, 95])
    return {"p5": float(p5), "p50": float(p50), "p95": float(p95)}


def _summary(block: np.ndarray) -> tuple[float, float, float, float]:
    """Bir bloğun özeti, blok başındaki değer 1 sayılarak: (son değer, en düşük değer, en yüksek değer,
    blok içi en derin düşüş oranı = değer / o güne kadarki blok içi tepe). Boş blok hiçbir şeyi değiştirmez."""
    if not len(block):
        return 1.0, np.inf, 0.0, 1.0
    path = np.cumprod(block)
    return float(path[-1]), float(path.min()), float(path.max()), float((path / np.maximum.accumulate(path)).min())


def _simulate(start: np.ndarray, blocks: list[np.ndarray], orders: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Her sıra için 1'den başlayan sermaye yolunun (sabit başlangıç, sonra sırayla bloklar) en büyük düşüşü ve
    son değeri. Döner: (en büyük düşüşler, son değerler).

    Yollar gün gün kurulmaz (G-240): her bloğun özeti bir kez çıkarılır. Blok başındaki değer S, o ana kadarki
    tepe P (P ≥ S) ise blok içindeki en derin nokta min(S × bloğun en düşüğü / P, blok içi düşüş oranı) olur;
    çünkü değer / max(P, S × blok içi tepe) = min(değer / P, değer / (S × blok içi tepe)). İş, gün sayısıyla değil
    blok (işlem) sayısıyla büyür; sıralar CHUNK'lık gruplarla işlenir.
    Çarpanlar pozitif olmalıdır (`monte_carlo` sıfıra inen sermayede buraya gelmeden döner).
    """
    head = np.cumprod(np.concatenate([[1.0], start]))
    head_peak, head_last = float(head.max()), float(head[-1])
    head_ratio = float((head / np.maximum.accumulate(head)).min())
    totals, lows, highs, ratios = (np.array(column) for column in zip(*(_summary(block) for block in blocks)))
    orders = np.asarray(orders)
    drawdowns, finals = [], []
    for first in range(0, len(orders), CHUNK):
        order = orders[first:first + CHUNK]
        after = head_last * np.cumprod(totals[order], axis=1)  # her bloktan sonraki değer
        before = np.concatenate([np.full((len(order), 1), head_last), after[:, :-1]], axis=1)
        tops = np.concatenate([np.full((len(order), 1), head_peak), (before * highs[order])[:, :-1]], axis=1)
        peaks = np.maximum.accumulate(tops, axis=1)  # her bloktan önceki tepe
        lowest = np.minimum(before * lows[order] / peaks, ratios[order]).min(axis=1, initial=head_ratio)
        drawdowns.append(np.minimum(lowest, head_ratio) - 1.0)
        finals.append(after[:, -1] if after.shape[1] else np.full(len(order), head_last))
    return np.concatenate(drawdowns), np.concatenate(finals)


def monte_carlo(equity: pd.Series, positions: pd.Series, n_sims: int = 1000, seed: int = 0,
                min_trades: int = MIN_TRADES, starts: Sequence[int] | None = None) -> dict:
    """Sermaye eğrisi ve pozisyonlardan Monte Carlo özeti.

    `starts`: işlemlerin başladığı günlerin sıra numaraları (artan, tekrarsız); verilmezse pozisyonlardan bulunur.
    Katmanlı stratejide (G-1284) gerekir: spot hep elde tutulunca pozisyondan tek işlem görünür.

    Dönen sözlük: `trades`, `simulations`, `actual` (gerçek toplam getiri ve en büyük düşüş), `shuffle`
    (karıştırılmış sıraların düşüş yüzdelikleri, düşüşü gerçekten derin olanların payı `worse_share`), `bootstrap`
    (toplam getiri ve düşüş yüzdelikleri, `loss_probability`), `lucky` ve `method`. Yüzdeliklerde p5 kötü uçtur.
    `min_trades`'ten az işlemde `shuffle` ve `bootstrap` None olur, `reason` nedenini yazar.
    """
    if not equity.index.equals(positions.index):
        raise ValueError("equity ve positions aynı tarihlere sahip olmalıdır.")
    values = equity.to_numpy(dtype=float)
    starts = trade_start_indices(positions) if starts is None else starts
    if len(values) and not (np.isfinite(values).all() and (values > 0).all()):
        return {"trades": int(len(starts)), "simulations": int(n_sims), "actual": None, "shuffle": None,
                "bootstrap": None, "lucky": None, "method": METHOD.format(n=n_sims),
                "reason": "sermaye sıfıra ya da altına indi."}
    actual = {"total_return": float(values[-1] / values[0] - 1.0) if len(values) else 0.0,
              "max_drawdown": float(_drawdowns(values[None, :] / values[0])[0]) if len(values) else 0.0}
    result = {"trades": int(len(starts)), "simulations": int(n_sims), "actual": actual,
              "shuffle": None, "bootstrap": None, "lucky": None, "method": METHOD.format(n=n_sims)}
    if len(starts) < min_trades:
        result["reason"] = f"Monte Carlo için en az {min_trades} işlem gerekir ({len(starts)} işlem var)."
        return result

    factors = values[1:] / values[:-1]  # factors[j]: j+1. günün getirisi (j. günün pozisyonuyla)
    start = factors[: starts[0]]
    edges = list(starts) + [len(factors)]
    blocks = [factors[a:b] for a, b in zip(edges, edges[1:])]
    count = len(blocks)
    rng = np.random.default_rng(seed)

    shuffled_dd, shuffled_final = _simulate(start, blocks, np.array([rng.permutation(count) for _ in range(n_sims)]))
    worse = float(np.mean(shuffled_dd < actual["max_drawdown"] - 1e-12))
    result["shuffle"] = {"total_return": float(np.median(shuffled_final) - 1.0),
                         "drawdown": _percentiles(shuffled_dd), "worse_share": worse}

    sampled_dd, sampled_final = _simulate(start, blocks, rng.integers(0, count, size=(n_sims, count)))
    totals = sampled_final - 1.0
    result["bootstrap"] = {"total_return": _percentiles(totals), "drawdown": _percentiles(sampled_dd),
                           "loss_probability": float(np.mean(totals < 0))}
    result["lucky"] = worse >= LUCKY_SHARE
    return result
