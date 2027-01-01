"""Strateji testinin puanı (G-2022): 0–100, sabit kurallar. Saf hesap: aynı sonuç hep aynı puanı alır, kaydedilmez,
testin kayıtlı adımlarından ve adayın sonucundan okunur.

| Bölüm | En çok | Kural |
|---|---|---|
| Şans | 30 | olasılık en çok %1: 30, %5: 24, %20: 8; geleceğe bakan kod 0 |
| Çapraz | 25 | yayılıyor: yendiği pay %50'den %75'e çıkarken 15 → 25; karışık 5; geride 0 |
| Parametre | 15 | sağlam 15, orta 8, kırılgan 0 |
| Final | 20 | geçti 20, sınırda 10 |
| Risk ve maliyet | 10 | iki kat maliyette de al-tut'tan iyi 4, düşüşü daha küçük 3, en iyi 5 işlem olmadan kârlı 3 |

Koşmayan ya da ölçülemeyen adım 0 puandır. Şans testinden kalan en çok 40, çapraz testten kalan en çok 60 alır.
Hatayla ölçülemeyen adım yeniden denenebilir, az sembollü çapraz teste liste eklenebilir: o zamana kadar puan geçicidir.
"""

from vela.validation.cross_symbol import beats

CHANCE = ((0.01, 30), (0.05, 24), (0.2, 8))
PARAM = {"gecti": 15, "orta": 8}
FINAL = {"gecti": 20, "orta": 10}
CROSS_LOW, CROSS_HIGH = 15, 25
SHARE_LOW, SHARE_HIGH = 0.5, 0.75
CROSS_MIXED = 5
RISK = {"cost": 4, "drawdown": 3, "best": 3}
MAXIMUM = {"sans": 30, "capraz": CROSS_HIGH, "parametre": 15, "final": 20, "risk": sum(RISK.values())}
CAPS = {"sans": 40, "capraz": 60}  # küçükten büyüğe: ikisinden de kalan 40'ta kalır


def _chance(step: dict) -> int:
    p = step.get("p")
    if p is None or step.get("lookahead"):
        return 0
    return next((points for limit, points in CHANCE if p <= limit), 0)


def _cross(step: dict) -> int:
    summary = step.get("summary") or {}
    if summary.get("verdict") == "karisik":
        return CROSS_MIXED
    if summary.get("verdict") != "yayiliyor":
        return 0
    way = (summary["share"] - SHARE_LOW) / (SHARE_HIGH - SHARE_LOW)
    return round(CROSS_LOW + (CROSS_HIGH - CROSS_LOW) * min(1.0, max(0.0, way)))


def _better(value: float | None, limit: float | None) -> bool | None:
    """Ölçülmemişse None."""
    return None if value is None or limit is None else beats(value, limit)


def _checks(result: dict) -> dict[str, bool | None]:
    return {"cost": _better((result.get("cost") or {}).get("excess_at_double"), 0),
            "drawdown": _better(result["metrics"].get("max_drawdown"), result["benchmark"].get("max_drawdown")),  # ikisi de eksi
            "best": _better((result.get("without_best") or {}).get("total_return"), 0)}


def score(steps: dict[str, dict], result: dict) -> dict:
    """`{total, raw, cap, provisional, parts}`. `result`: adayın geliştirme sonucu. `cap`: puanı gerçekten indiren tavan `{limit, step}`."""
    checks = _checks(result)
    points = {"sans": _chance(steps["sans"]), "capraz": _cross(steps["capraz"]),
              "parametre": PARAM.get(steps["parametre"]["status"], 0), "final": FINAL.get(steps["final"]["status"], 0),
              "risk": sum(RISK[name] for name, passed in checks.items() if passed)}
    raw = sum(points.values())
    cap = next(({"limit": limit, "step": step} for step, limit in CAPS.items()
                if steps[step]["status"] != "gecti" and raw > limit), None)
    parts = [{"key": key, "points": points[key], "max": most} for key, most in MAXIMUM.items()]
    parts[-1]["checks"] = checks
    provisional = steps["capraz"]["status"] == "yok" or any(step.get("error") for step in steps.values())
    return {"total": cap["limit"] if cap else raw, "raw": raw, "cap": cap, "provisional": provisional, "parts": parts}
