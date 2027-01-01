"""Parametre sağlamlık haritası (G-138): en iyi ayar komşu değerlerde de çalışıyor mu?

Aşırı uyumun en net belirtisi tek bir sivri tepedir: en iyi ayarın bir adım yanındaki ayarlar çalışmaz.
Bu modül taramanın sonuçlarından (kombinasyon başına Sharpe) üç şey çıkarır:

- **Skor (0–100):** en iyinin komşularının, en iyinin Sharpe'ını ortalama ne kadar koruduğu. Komşu, her
  parametrede ızgarada en çok bir adım uzak kombinasyondur. Koruma oranı 0–1'e kırpılır; hata veren komşu 0.
  ≥70 "sağlam", ≥40 "orta", altı "kırılgan". En iyi Sharpe ≤ 0 ise skor 0. Komşu yoksa skor yok.
- **Sağlam bölge:** kendisi ve komşularının ortalama Sharpe'ı en yüksek kombinasyon (platonun ortası).
  Izgaranın kenarındakilerin öte tarafı denenmediği için iç kombinasyonlar önce gelir.
- **Isı haritaları:** her parametre çifti için Sharpe tablosu; diğer parametreler en iyinin değerinde.

Saf hesap: veri indirmez, kod çalıştırmaz, ekrandan bağımsızdır (web'e taşınırken aynen kullanılır).
Eşikler sabittir, veriye göre ayarlanmadı (bkz. KARARLAR.md 2026-12-08).
"""

import itertools
import json
import math
from typing import Any

from vela.validation.cross_symbol import beats

ROBUST = 70
MEDIUM = 40


def _key(params: dict[str, Any]) -> str:
    return json.dumps(params, sort_keys=True)


def _axis_values(values: list[Any]) -> list[Any]:
    unique = list(dict.fromkeys(values))
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in unique):
        return sorted(unique)
    return unique  # sayı olmayan değerler yazıldığı sırada


def label(score: int | None) -> str | None:
    if score is None:
        return None
    return "sağlam" if score >= ROBUST else ("orta" if score >= MEDIUM else "kırılgan")


def kept_score(center: float, around: list[float | None]) -> int | None:
    """Ortadaki ayarın Sharpe'ını komşularının ortalama ne kadar koruduğu (0–100). None: hata veren komşu, 0 sayılır.
    Ortadaki ayar en iyisi olmak zorunda değildir (G-2020: kullanıcının kendi ayarı). Komşu yoksa None."""
    if not around:
        return None
    if center <= 0:
        return 0
    kept = [0.0 if value is None else min(max(value / center, 0.0), 1.0) for value in around]
    return math.floor(100 * sum(kept) / len(kept) + 1e-9)  # aşağı: 69,5 "sağlam" sayılmasın


def robustness_map(combos: list[dict[str, Any]], grid: dict[str, list[Any]],
                   benchmark_sharpe: float | None = None) -> dict[str, Any] | None:
    """Tarama sonuçlarından sağlamlık skoru, sağlam bölge ve ısı haritaları.

    combos: `[{"params": {...}, "sharpe": float}` ya da `{"params": {...}, "error": "..."}]` (tarama raporu).
    grid: taranan değerler `{ad: [değerler]}`; komşuluk değerlerin sayı sırasına göre.
    Çalışan kombinasyon yoksa None.
    """
    axes = {name: _axis_values(values) for name, values in grid.items()}
    names = list(axes)
    position = {name: {v: i for i, v in enumerate(vals)} for name, vals in axes.items()}

    # kombinasyonun ızgaradaki konumu → Sharpe (hata verense None)
    cells: dict[tuple[int, ...], float | None] = {}
    params_at: dict[tuple[int, ...], dict[str, Any]] = {}
    for combo in combos:
        params = combo.get("params") or {}
        try:
            where = tuple(position[name][params[name]] for name in names)
        except KeyError:
            continue  # ızgara dışı kombinasyon
        value = None if combo.get("error") else combo.get("sharpe")
        if value is not None and not math.isfinite(value):
            value = None
        cells[where] = value
        params_at[where] = {name: params[name] for name in names}
    working = {where: value for where, value in cells.items() if value is not None}
    if not working:
        return None

    def neighbors(where: tuple[int, ...]) -> list[tuple[int, ...]]:
        steps = itertools.product(*((-1, 0, 1) for _ in names))
        around = (tuple(i + d for i, d in zip(where, step)) for step in steps if any(step))
        return [other for other in around if other in cells]  # atlanan kombinasyon komşu değil

    def on_edge(where: tuple[int, ...], min_values: int) -> bool:
        return any(len(axes[name]) >= min_values and where[k] in (0, len(axes[name]) - 1)
                   for k, name in enumerate(names))

    # en iyi: en yüksek Sharpe; eşitlikte sonuç listesindeki ilk
    order = list(dict.fromkeys(where for where in cells))
    best_at = max((w for w in order if w in working), key=lambda w: working[w])  # max ilk eşiti tutar
    best_sharpe = working[best_at]
    around_best = neighbors(best_at)
    values_around = [cells[w] for w in around_best]
    score = kept_score(best_sharpe, values_around)
    present = [v for v in values_around if v is not None]
    best = {
        "params": params_at[best_at],
        "sharpe": best_sharpe,
        "neighbors": len(around_best),
        "neighbor_mean": sum(present) / len(present) if present else None,
        "neighbor_min": min(present) if present else None,
        "edge": on_edge(best_at, 2),
    }

    # sağlam bölge: kendisi + komşularının ortalaması (hata veren 0); iç kombinasyonlar önce
    def hill(where: tuple[int, ...]) -> float:
        values = [working[where]] + [0.0 if cells[w] is None else cells[w] for w in neighbors(where)]
        return sum(values) / len(values)

    def slots(where: tuple[int, ...]) -> int:  # ızgara içindeki komşu yerleri (atlananlar dahil)
        return math.prod(min(i + 1, len(axes[name]) - 1) - max(i - 1, 0) + 1
                         for i, name in zip(where, names)) - 1

    candidates = [w for w in order if w in working and neighbors(w)]
    # iç: ızgaranın kenarında değil ve yanında atlanmış kombinasyon yok (ör. hızlı ≥ yavaş köşegeni)
    inside = [w for w in candidates if not on_edge(w, 3) and len(neighbors(w)) == slots(w)]
    pool = inside or candidates or [best_at]
    plateau_at = max(pool, key=lambda w: (hill(w), working[w]))  # eşitlikte kendi Sharpe'ı yüksek olan
    plateau = {"params": params_at[plateau_at], "sharpe": working[plateau_at], "neighborhood_mean": hill(plateau_at)}

    # ısı haritaları: birden çok değeri olan parametre çiftleri; diğerleri en iyinin değerinde
    moving = [name for name in names if len(axes[name]) > 1]
    pairs = list(itertools.combinations(moving, 2)) or [(name, None) for name in moving[:1]]
    heatmaps = []
    for x, y in pairs:
        y_values = axes[y] if y else [None]
        rows = []
        for y_value in y_values:
            row = []
            for x_value in axes[x]:
                where = list(best_at)
                where[names.index(x)] = position[x][x_value]
                if y:
                    where[names.index(y)] = position[y][y_value]
                row.append(cells.get(tuple(where)))
            rows.append(row)
        heatmaps.append({
            "x": x, "y": y, "x_values": axes[x], "y_values": axes[y] if y else [],
            "fixed": {name: best["params"][name] for name in names if name not in (x, y)},
            "sharpe": rows,
        })

    counted = list(working.values())
    return {
        "score": score,
        "label": label(score),
        "best": best,
        "plateau": plateau,
        "positive_share": sum(v > 0 for v in counted) / len(counted),
        "beat_share": (sum(beats(v, benchmark_sharpe) for v in counted) / len(counted)
                       if benchmark_sharpe is not None else None),
        "heatmaps": heatmaps,
    }
