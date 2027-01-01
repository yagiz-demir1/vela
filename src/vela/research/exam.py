"""Strateji testinin kuralları (G-2020): Şans → Parametre → Çapraz → Final. Saf hesap: veri okumaz, kod çalıştırmaz.

- Adımın durumu: "bekliyor", "calisiyor", "gecti", "orta" (yarım puan), "kaldi", "yok" (ölçülemedi); finalde ayrıca
  "acilmadi". Teknik neden `error`dadır; o adım düğmeye yeniden basınca bir daha denenir.
- Final, ilk üç adımdan biri kalırsa açılmaz (`blocking`). Sayı ayarı olmayan stratejinin parametre adımı ölçülmez
  ama finali kapatmaz.
- Aday, kodun kuralları ve ayarlarıdır (`fingerprint`): ad, yorum ve yazım değişince aynı adaydır.
"""

import ast
import hashlib
import json
from functools import lru_cache
from itertools import product

from vela.research import bars
from vela.research.param_grid import code_params, with_params
from vela.validation.cross_symbol import beats
from vela.validation.luck import ALPHA

STEPS = ("sans", "parametre", "capraz", "final")
STEP_SHARE = 0.2  # komşu ayar: değerin %20 altı ve üstü (tam sayıda en az 1)
FULL_GRID = 3  # bu kadar parametreye kadar bütün komşular (en çok 26); fazlasında her parametre tek tek
CROSS_STATUS = {"yayiliyor": "gecti", "karisik": "kaldi", "geride": "kaldi", "az": "yok"}
ROBUST_STATUS = {"sağlam": "gecti", "orta": "orta", "kırılgan": "kaldi"}


def _around(value: int | float) -> list[int | float]:
    """Değer ve iki komşusu. İşareti değişen ya da sıfıra inen komşu alınmaz (0 günlük ortalama olmaz); 0'ın ölçeği yoktur."""
    if value == 0:
        return [value]
    step = abs(value) * STEP_SHARE
    if isinstance(value, int):
        step = max(1, round(step))
    near = [value - step, value, value + step]
    return [item if isinstance(value, int) else round(item, 10) for item in near if item * value > 0]


def neighbours(code: str) -> list[str]:
    """Kullanıcının kendi ayarının çevresindeki ayarların kodları (kendisi yok); sayı parametresi yoksa boş."""
    around = {name: _around(value) for name, value in code_params(code).items()}
    moving = {name: values for name, values in around.items() if len(values) > 1}
    own = {name: code_params(code)[name] for name in moving}
    if len(moving) <= FULL_GRID:
        settings = [dict(zip(moving, values)) for values in product(*moving.values())]
    else:
        settings = [{**own, name: value} for name, values in moving.items() for value in values]
    return [with_params(code, setting) for setting in settings if setting != own]


def robust_status(verdict: str | None, beats: dict) -> str:
    """Parametre adımının durumu. Kararlılık yetmez (G-2145): kullanıcının ayarı ve komşuların en az yarısı al-tut'u riske göre
    yenmelidir; yoksa kötü ayarın kötü komşuları "sağlam" çıkar. `beats`: `{own, near, of}`."""
    return ROBUST_STATUS[verdict] if beats["own"] and 2 * beats["near"] >= beats["of"] else "kaldi"


def blocking(steps: dict[str, dict]) -> list[str]:
    """Finali kapatan adımlar."""
    closed = [name for name in ("sans", "capraz") if steps[name]["status"] != "gecti"]
    param = steps["parametre"]
    if param["status"] not in ("gecti", "orta", "yok") or param.get("error"):
        closed.append("parametre")
    return sorted(closed, key=STEPS.index)


def final_verdict(result: dict, p: float | None, finalists: int, edge: float | None = None) -> tuple[str, float | None]:
    """(durum, finale giren stratejiler sayılarak düzeltilmiş olasılık). Riske göre al-tut'u geçemeyen kalır: ölçü, `p`nin de dayandığı
    yıllık avantajdır (`edge`, G-2146), ölçülemediyse Sharpe. Geçen ama
    olasılığı `ALPHA`'nın üstünde kalan sınırdadır ("orta").

    Hüküm her aday girdikçe verildiği için çarpan sıra sayısı (j) değil j(j+1)'dir (G-2191): j. adayın payı
    ALPHA/(j(j+1)) olur ve payların toplamı, finale kaç aday girerse girsin, `ALPHA`'yı aşmaz."""
    adjusted = None if p is None else min(1.0, p * finalists * (finalists + 1))
    ahead = beats(result["metrics"]["sharpe"], result["benchmark"]["sharpe"]) if edge is None else edge > 0
    if not ahead:
        return "kaldi", adjusted
    return "gecti" if adjusted is not None and adjusted <= ALPHA else "orta", adjusted


def rules(code: str, settings: bool = True) -> str:
    """Kodun yalnız kuralları: yorum, yazım, açıklama metni ve stratejinin adı yok; `settings` yanlışsa ayar değerleri de."""
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name) and decorator.func.id == "strateji":
                    if not settings:  # adsız verilen de adıyla verilen gibidir: `@strateji("Ad", {"n": 20})`
                        named = [ast.keyword(name, value) for name, value in zip(("ad", "parametreler", "yon", "zaman"), decorator.args)]
                        decorator.args, decorator.keywords = [], sorted(named + decorator.keywords, key=lambda item: item.arg or "")
                    decorator.args = decorator.args[1:]  # `@strateji("Ad")`
                    decorator.keywords = [item for item in decorator.keywords if item.arg != "ad"]
                    for item in decorator.keywords:
                        if not settings and item.arg == "parametreler" and isinstance(item.value, ast.Dict):
                            item.value.values = []
        if isinstance(node, (ast.FunctionDef, ast.Module)) and node.body and ast.get_docstring(node) is not None:
            node.body = node.body[1:]
    return ast.dump(tree)


@lru_cache(maxsize=8192)  # her listenin testi bütün eski kodlara bakar
def idea(code: str) -> str:
    """Aynı fikrin kimliği: ayar değerleri dışında kurallar. Okunamayan kod yalnız kendisiyle aynıdır."""
    try:
        text = rules(code, settings=False)
    except (SyntaxError, ValueError):
        text = code
    return hashlib.sha256(text.encode()).hexdigest()


def fingerprint(code: str, settings: dict) -> str:
    """Adayın kimliği. `settings`: `symbols`, `former`, `list` (listenin adı), `timeframe`, `cost_bps`, `assumptions`.

    Endeks listesi (`former` dolu) adıyla tanınır: üye değişince eski strateji yeni aday olmaz. Ölçümün başladığı gün
    kimliğe girmez: günü değiştirmek finali yeniden açmaz."""
    assumptions = settings["assumptions"] or {}
    own = {
        "code": rules(code),
        "symbols": sorted(set(settings["symbols"])) if settings["former"] is None else settings["list"],
        "timeframe": settings["timeframe"] or bars.DAILY,
        "cost_bps": float(settings["cost_bps"]) if assumptions.get("costs", "fixed") == "fixed" else None,
        "assumptions": assumptions,
    }
    return hashlib.sha256(json.dumps(own, sort_keys=True).encode()).hexdigest()


def pending(steps: dict[str, dict], new_lists: bool) -> list[str]:
    """Düğmeye basınca koşacak adımlar. Hükmü olan adım yinelenmez: kalan çapraz test başka listeyle denenemez, yalnız
    sembolü yetmeyen (hükümsüz) test yeni liste eklenince yeniden koşar."""
    waiting = [name for name in STEPS if steps[name]["status"] in ("bekliyor", "calisiyor") or steps[name].get("error")]
    if new_lists and steps["capraz"]["status"] == "yok" and "capraz" not in waiting:
        waiting.append("capraz")
    if waiting and steps["final"]["status"] == "acilmadi":
        waiting.append("final")
    return [name for name in STEPS if name in waiting]


def cross_lists(step: dict, chosen: list[str]) -> list[str]:
    """Çapraz testin listeleri: ölçülmüş liste çıkarılamaz (sonucu görülmüştür), yenileri eklenir."""
    return list(dict.fromkeys([*step.get("measured", []), *chosen]))
