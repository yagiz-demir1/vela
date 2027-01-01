"""Strateji testinin puanı (G-2022): 0–100, sabit kurallar. Saf hesap: aynı sonuç hep aynı puanı alır, kaydedilmez,
testin kayıtlı adımlarından ve adayın sonucundan okunur.

| Bölüm | En çok | Kural |
|---|---|---|
| Şans | 25 | olasılık en çok %1: 25, %5: 20; geçemeyen ve geleceğe bakan kod 0 |
| Çapraz | 25 | yayılıyor: al-tut'u yendiği sembollerin payı %50'den %75'e çıkarken 15 → 25; karışık 5; geride 0 |
| Parametre | 15 | sağlam 15, orta 8, kırılgan ya da al-tut'u yenemeyen 0 |
| Final | 25 | geçti 25, sınırda 12 |
| Risk ve maliyet | 10 | iki kat maliyette de al-tut'tan iyi 4, düşüşü daha küçük 3, en iyi 5 işlem olmadan kârlı 3 |

Koşmayan ya da ölçülemeyen adım 0 puandır. Şans testinden kalan en çok 40, finalden kalan en çok 50, çapraz testten
kalan en çok 60 alır. Puan hep 100 üzerindendir; final açılmadıysa en çok 75 olur ve yanında yazar (G-2144, G-2156).
Hatayla ölçülemeyen adım yeniden denenebilir, az sembollü çapraz teste liste eklenebilir: o zamana kadar puan geçicidir.
"""

from vela.validation.cross_symbol import beats
from vela.validation.luck import ALPHA

CHANCE = ((0.01, 25), (ALPHA, 20))
PARAM = {"gecti": 15, "orta": 8}
FINAL = {"gecti": 25, "orta": 12}
CROSS_LOW, CROSS_HIGH = 15, 25
SHARE_LOW, SHARE_HIGH = 0.5, 0.75
CROSS_MIXED = 5
RISK = {"cost": 4, "drawdown": 3, "best": 3}
MAXIMUM = {"sans": 25, "capraz": CROSS_HIGH, "parametre": 15, "final": 25, "risk": sum(RISK.values())}
CAPS = {"sans": 40, "final": 50, "capraz": 60}  # küçükten büyüğe: birkaçından kalan en küçüğünde kalır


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


def _missed(step: str, status: str) -> bool:
    """Açılmayan ya da sınırda kalan final tavan getirmez: strateji ondan kalmamıştır."""
    return status == "kaldi" if step == "final" else status != "gecti"


def score(steps: dict[str, dict], result: dict) -> dict:
    """`{total, raw, cap, provisional, parts}`. `result`: adayın geliştirme sonucu. `cap`: puanı gerçekten indiren tavan `{limit, step}`."""
    checks = _checks(result)
    points = {"sans": _chance(steps["sans"]), "capraz": _cross(steps["capraz"]),
              "parametre": PARAM.get(steps["parametre"]["status"], 0), "final": FINAL.get(steps["final"]["status"], 0),
              "risk": sum(RISK[name] for name, passed in checks.items() if passed)}
    raw = sum(points.values())
    cap = next(({"limit": limit, "step": step} for step, limit in CAPS.items()
                if _missed(step, steps[step]["status"]) and raw > limit), None)
    parts = [{"key": key, "points": points[key], "max": most} for key, most in MAXIMUM.items()]
    parts[-1]["checks"] = checks
    provisional = steps["capraz"]["status"] == "yok" or any(step.get("error") for step in steps.values())
    return {"total": cap["limit"] if cap else raw, "raw": raw, "cap": cap, "provisional": provisional, "parts": parts}
