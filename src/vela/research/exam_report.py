"""Strateji testinin raporu (G-2023): programın yazdığı kısa metin, yapay zekâsız. Saf hesap: aynı sonuç hep aynı metni
verir, saklanmaz.

Bölümler: ne yapıyor, sonuç (puan, geçtiği adımlar, kaldığı adımın nedeni), en güçlü yanı, en zayıf yanı, sonraki adım.
Her cümle ayrı satırdır: sayfadaki çevirmen (`i18n.js`) cümle cümle çevirir. `own` satırı koddaki yorumdur, çevrilmez.
"""

import ast
from datetime import date, timedelta
from functools import cache

from vela.research.exam import rules
from vela.research.param_grid import code_params, with_params
from vela.strategies.templates import TEMPLATES
from vela.validation.cross_symbol import MIN_SHARE, MIN_SYMBOLS, beats

NAMES = {"sans": "Şans", "parametre": "Parametre", "capraz": "Çapraz", "final": "Final"}
FEW_TRADES = 30
SAME_END = timedelta(days=10)  # kısa tatil ya da yarım hafta ayrı dönem sayılmaz
STRONG = 0.6  # bölümün puanının bu payından azı güçlü yan sayılmaz
# Şablonun tanımındaki sayı varsayılan ayarındır; kullanıcı ayarı değiştirmiş olabilir.
WITHOUT_NUMBERS = {
    "rsi-donusu": "RSI alt eşiğin altına inince pozisyon açılır, üst eşiğin üstüne çıkınca kapanır.",
    "momentum-12-1": "Geçmiş dönemin getirisi (en son günler hariç) pozitifse içeride, değilse nakitte.",
    "stokastik-donusu": "Stokastik alt eşiğin altına inince pozisyon açılır, üst eşiğin üstüne çıkınca kapanır.",
    "donchian-kirilimi": "Kapanış önceki günlerin en yükseğini aşınca pozisyon açılır, önceki günlerin en düşüğünün altına inince kapanır.",
}
STANDARD_NOTES = ("Kural kurucu ile oluşturuldu", "Keşif listesi:", "Keşifteki eski üyeler:", "Mum:", "!", "-*-")
PROXIES = ("haftalik", "aylik", "dun")  # `g.haftalik.sma`: gösterge değil, zaman


def _percent(value: float) -> str:
    text = f"{100 * value:.{1 if value >= 0.01 else 2}f}".rstrip("0").rstrip(".")
    return "%" + text.replace(".", ",")


# --- Ne yapıyor ---

@cache
def _ready_rules() -> dict[str, str]:
    return {item["key"]: rules(item["code"]) for item in TEMPLATES}


def _template(code: str) -> dict | None:
    """Kodun kuralları hazır bir stratejininkiyse o şablon; ayarları farklı olabilir."""
    own = code_params(code)
    for item in TEMPLATES:
        usual = code_params(item["code"])
        if own.keys() == usual.keys() and rules(with_params(code, usual)) == _ready_rules()[item["key"]]:
            return item
    return None


def _notes(code: str) -> list[str]:
    """Kodun başındaki yorum: kural kurucunun giriş ve çıkış satırları ya da kullanıcının ilk satırı."""
    notes = []
    for line in filter(None, map(str.strip, code.splitlines())):
        if not line.startswith("#"):
            break
        if (text := line.lstrip("#").strip()) and not text.startswith(STANDARD_NOTES):
            notes.append(f"# {text}")
    built = [note for note in notes if note.startswith(("# Giriş (", "# Çıkış"))]
    return built or notes[:1]


def _indicators(code: str) -> list[str]:
    """Kodun okuduğu göstergeler: strateji işlevinin ikinci girdisinin alanları (adı ne olursa olsun)."""
    tree = ast.parse(code)
    inputs = {node.args.args[1].arg for node in ast.walk(tree)
              if isinstance(node, ast.FunctionDef) and node.decorator_list and len(node.args.args) > 1}
    names = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and _root(node) in inputs}
    return sorted(names - set(PROXIES))


def _root(node: ast.expr) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _what(code: str, result: dict, ended: str | None) -> list[dict]:
    if item := _template(code):
        lines = [{"text": WITHOUT_NUMBERS.get(item["key"], item["description"])}]
    elif notes := _notes(code):
        lines = [{"text": note, "own": True} for note in notes]
    elif used := _indicators(code):
        lines = [{"text": f"Özel bir kural; kullandığı göstergeler: {', '.join(used)}"}]
    else:
        lines = [{"text": "Özel bir kural; hazır gösterge kullanmıyor."}]
    exposure, trades = (result.get("details") or {}).get("exposure"), result["metrics"].get("trades")
    if exposure is not None and trades is not None:
        # Listede bu, en az bir sembolde pozisyon olan günlerin payıdır (`evaluate`): tek sembolün oranı sanılmasın.
        where = "en az bir sembolde " if len(result["details"].get("symbols") or ()) > 1 else ""
        lines.append({"text": f"Geliştirme döneminde günlerin {_percent(exposure)} kadarında {where}pozisyondaydı, {trades} işlem yaptı."})
    if ended and date.fromisoformat(result["last_date"]) - date.fromisoformat(ended) > SAME_END:  # G-2272
        lines.append({"text": f"Bu test {result['last_date']} gününe kadar ölçüldü; başlatıldığı sonuç {ended} gününde bitiyor, rakamları farklı dönemlerdendir."})
    return lines


# --- Sonuç ---

def _chance(step: dict) -> str | None:
    if step["status"] == "gecti":
        return None
    if step.get("lookahead"):
        return "Şans testinden kaldı: kod ileriki veriyi kullanıyor."
    if step["p"] is None:
        return "Şans testinden kaldı: al-tut'tan ayrı bir getirisi yok."
    return f"Şans testinden kaldı: bu sonucun şansla çıkma olasılığı {_percent(step['p'])}, en çok %5 olmalı."


def _own_setting(step: dict, few: str, losing: str, behind: str, lonely: str, sensitive: str) -> str:
    """Parametre adımından kalmanın nedeni: kullanıcının kendi ayarı mı (Sharpe yok, artı değil ya da al-tut'un gerisinde),
    al-tut'u yenemeyen komşular mı, zayıflayan komşular mı. `beats` G-2145'ten önceki sonuçta yoktur."""
    if step["sharpe"] is None:
        return few
    if step["sharpe"] <= 0:
        return losing
    if beaten := step.get("beats"):
        if not beaten["own"]:
            return behind
        if 2 * beaten["near"] < beaten["of"]:
            return lonely
    return sensitive


def _param(step: dict) -> str | None:
    if step["status"] == "kaldi":
        return _own_setting(step, "Parametre adımından kaldı: kendi ayarın çok az işlem yaptı.",
                            "Parametre adımından kaldı: kendi ayarının Sharpe oranı sıfırın üstünde değil.",
                            "Parametre adımından kaldı: kendi ayarın riske göre al-tut'u geçemedi.",
                            "Parametre adımından kaldı: komşu ayarların yarısından azı riske göre al-tut'u geçti.",
                            f"Parametre adımından kaldı: komşu ayarlarda korunan sonuç %{step['score']}.")
    return {"yok": "Parametre adımı ölçülmedi: kodda değiştirilecek sayı yok.", "orta": f"Parametre adımı sınırda: komşu ayarlarda korunan sonuç %{step.get('score')}."}.get(step["status"])


def _cross(step: dict) -> str | None:
    summary = step["summary"]
    if step["status"] == "yok":
        return (f"Çapraz test hüküm veremedi: yalnız {summary['tested']} yeni sembol ölçülebildi." if summary["tested"]
                else "Çapraz test hüküm veremedi: listelerde yeni sembol yok.")
    if step["status"] == "kaldi":
        if summary.get("edge") is not None and summary["share"] >= MIN_SHARE:
            return (f"Çapraz testten kaldı: {summary['tested']} sembolün {summary['beat']} tanesinde al-tut'u yendi ama ortak "
                    f"getirisi şanstan ayırt edilemiyor (olasılık {_percent(summary['chance'])}).")
        return f"Çapraz testten kaldı: {summary['tested']} sembolün {summary['beat']} tanesinde al-tut'u yendi, bu yaygın bir üstünlük değil."
    return None


def _final(step: dict) -> str:
    if step["status"] == "acilmadi":
        return "Bu testte final açılmadı: önceki adımların hepsi geçilmeden açılmaz."
    if step["status"] == "kaldi":
        return f"Finalden kaldı: riske göre al-tut'u geçemedi. Finale bugüne kadar {step['finalists']} aday girdi."
    if step["adjusted_p"] is None:
        return f"Final sınırda: riske göre al-tut'u geçti ama şans olasılığı ölçülemedi. Finale bugüne kadar {step['finalists']} aday girdi."
    p = _percent(step["adjusted_p"])
    if step["status"] == "gecti":
        return f"Finali geçti: finale giren {step['finalists']} aday sayılınca da şansla çıkma olasılığı {p}."
    return f"Final sınırda: riske göre al-tut'u geçti ama finale giren {step['finalists']} aday sayılınca şansla çıkma olasılığı {p}."


REASONS = {"sans": _chance, "parametre": _param, "capraz": _cross, "final": _final}


def _standing(steps: dict[str, dict]) -> str | None:
    """Stratejinin adı (G-2192): araştırma sonucu en çok "Aday"dır; "Doğrulandı" yalnız görülmemiş dönemi geçene verilir."""
    if steps["final"]["status"] == "gecti":
        return "Durumu: Doğrulandı."
    if steps["sans"]["status"] == "gecti" and steps["final"]["status"] != "kaldi":
        return "Durumu: Aday. Doğrulanmış sayılması için finali de geçmesi gerekir."
    return None


def _outcome(steps: dict[str, dict], score: dict, with_final: bool) -> list[str]:
    passed = [NAMES[key] for key in NAMES if steps[key]["status"] == "gecti"]
    unopened = steps["final"]["status"] == "acilmadi"
    lines = [f"Puanı {score['total']} / 100{', final açılmadı' if unopened else ''}.", _standing(steps)]
    if passed:
        lines.append(f"Geçtiği adımlar: {' · '.join(passed)}")
    for key, reason in REASONS.items():
        if key == "final" and not with_final:
            continue
        step = steps[key]
        lines.append(f"{NAMES[key]} adımı ölçülemedi: {step['error']}" if step.get("error") else reason(step))
    return [line for line in lines if line]


# --- Güçlü ve zayıf yanı ---

def _behind(result: dict) -> bool:
    """Geliştirme döneminde riske göre al-tut'un gerisinde mi; ölçülmemişse hayır."""
    own, hold = result["metrics"].get("sharpe"), result["benchmark"].get("sharpe")
    return own is not None and hold is not None and not beats(own, hold)


def _strongest(steps: dict[str, dict], parts: dict[str, dict], result: dict) -> str:
    if steps["sans"].get("lookahead"):
        return "Söylenemez: kod ileriki veriyi kullandığı için bütün adımların sonucu şişmiş olabilir."
    share = {key: part["points"] / part["max"] for key, part in parts.items()}
    # Eşitlikte kanıtı en güçlü olan: görülmemiş dönem, başka semboller, bütün denemeler, komşu ayarlar, risk.
    best = max(("final", "capraz", "sans", "parametre", "risk"), key=share.get)
    if share[best] < STRONG or (best == "risk" and share[best] < 1):
        return "Belirgin bir güçlü yanı yok: hiçbir adım açık bir üstünlük göstermedi."
    if best == "parametre" and _behind(result):
        return "Belirgin bir güçlü yanı yok: komşu ayarlar da benzer sonuç veriyor ama strateji riske göre al-tut'un gerisinde."
    if best == "capraz":
        summary = steps["capraz"]["summary"]
        return f"Başka sembollerde de çalışıyor: {summary['tested']} sembolün {summary['beat']} tanesinde al-tut'u yendi."
    return {"final": "Geliştirmede görülmeyen dönemde de riske göre al-tut'u geçti.",
            "sans": "Bütün denemeler sayılınca da sonucu şansla açıklamak zor.",
            "parametre": "Komşu ayarlarda da çalışıyor: sonuç tek bir sayıya bağlı değil.",
            "risk": "Düşüşü al-tut'tan küçük; iki kat maliyette de ondan iyi, en iyi 5 işlem olmadan da kârlı."}[best]


SENSITIVE = "Sonuç seçilen sayılara bağlı: ayar biraz değişince zayıflıyor."
RISKS = {"cost": "İşlem maliyeti iki katına çıkınca al-tut'un gerisinde kalıyor.",
         "drawdown": "En büyük düşüşü al-tut'tan küçük değil.", "best": "En iyi 5 işlem çıkınca kârı kalmıyor."}


def _weakest(steps: dict[str, dict], parts: dict[str, dict], trades: int | None) -> list[str]:
    checks = parts["risk"]["checks"]
    share = {key: part["points"] / part["max"] for key, part in parts.items()
             if key != "risk" and steps[key]["status"] not in ("yok", "acilmadi")}
    if False in checks.values():
        share["risk"] = parts["risk"]["points"] / parts["risk"]["max"]
    worst = min(share, key=share.get)
    sans = steps["sans"]
    failed_chance = ("Kod ileriki veriyi kullanıyor: bu sonuç gerçekte elde edilemez." if sans.get("lookahead")
                     else "Getirisi al-tut'tan ayrışmıyor." if sans["p"] is None
                     else "Üstünlüğü, denenen bütün stratejiler arasında şansla da çıkabilecek büyüklükte.")
    texts = {
        "sans": "Şans testini geçti ama sınıra yakın." if sans["status"] == "gecti" else failed_chance,
        "parametre": _own_setting(steps["parametre"], "Çok az işlem yapıyor: sonuç küçük bir örneğe dayanıyor.",
                                  "Kendi ayarı riske göre kazandırmıyor.",
                                  "Kendi ayarı riske göre al-tut'un gerisinde.",
                                  "Komşu ayarların çoğu riske göre al-tut'un gerisinde.", SENSITIVE) if "parametre" in share else "",
        "capraz": ("Başka sembollerin bir kısmında al-tut'un gerisinde kalıyor." if steps["capraz"]["status"] == "gecti"
                   else "Üstünlüğü bulunduğu sembollere özgü görünüyor."),
        "final": ("Final dönemindeki üstünlük şanstan ayırt edilemiyor." if steps["final"]["status"] == "orta"
                  else "Geliştirmede görülmeyen dönemde riske göre al-tut'u geçemedi."),
        "risk": next((RISKS[name] for name, passed in checks.items() if passed is False), ""),
    }
    lines = [texts[worst] if share[worst] < 1 else "Ölçülen adımlarda belirgin bir zayıf yanı yok."]
    if trades is not None and trades < FEW_TRADES:
        lines.append(f"Yalnız {trades} işlem var: sonuç birkaç işleme dayanıyor olabilir.")
    return lines


# --- Sonraki adım ---

def _next(steps: dict[str, dict], trades: int | None) -> list[str]:
    status = {key: step["status"] for key, step in steps.items()}
    if steps["sans"].get("lookahead"):
        return ["Kodu düzelt: ileriki veriyi kullanmayan hâli yeni aday olarak test edilir."]
    if any(step.get("error") for step in steps.values()):
        return ['Ölçülemeyen adımı "Yeniden dene" düğmesiyle tamamla.']
    if status["sans"] == "kaldi":
        lines = ["Bu kodu ayarlamaya devam etme: her yeni deneme şans eşiğini yükseltir."]
        if trades is not None and trades < FEW_TRADES:
            lines.append("Aynı fikri daha çok işlem veren bir listede yeni aday olarak dene.")
        return lines
    if status["capraz"] == "yok":
        return [f"Çapraz teste liste ekle: hüküm için en az {MIN_SYMBOLS} yeni sembol gerekiyor."]
    if status["capraz"] == "kaldi":
        return ["Kuralı başka sembollerde de geçerli olacak bir nedene dayandır; değişen kod yeni aday sayılır."]
    if status["parametre"] == "kaldi":
        return [_own_setting(steps["parametre"], "Daha çok işlem veren bir listede ya da daha sık sinyal veren bir kuralla yeni aday dene.",
                             "Ayar aramak yerine fikri değiştir; değişen kod yeni aday sayılır.",
                             "Ayar aramak yerine fikri değiştir; değişen kod yeni aday sayılır.",
                             "Ayarlara daha az bağlı, daha sade bir kural dene; değişen kod yeni aday sayılır.",
                             "Ayarlara daha az bağlı, daha sade bir kural dene; değişen kod yeni aday sayılır.")]
    if status["final"] == "kaldi":
        return ["Kodu final sonucuna göre değiştirme: o dönem artık görülmüş sayılır. Yeni bir fikirle başla."]
    return ["Kodu değiştirmeden sanal takibe al ve yeni veriyi bekle."]


def report(code: str, steps: dict[str, dict], result: dict, score: dict, with_final: bool = True, ended: str | None = None) -> list[dict]:
    """`[{key: ne | sonuc | guclu | zayif | sonraki, lines: [{text, own?}]}]`. `score`: `exam_score.score`un cevabı.
    `with_final`: finalin sayılı cümlesi; yapay zekâya verilmez. `ended`: testin başlatıldığı kaydın geliştirme
    döneminde ölçtüğü son gün; adımlar her zaman final sınırına kadar ölçer."""
    parts = {part["key"]: part for part in score["parts"]}
    texts = {"sonuc": _outcome(steps, score, with_final), "guclu": [_strongest(steps, parts, result)],
             "zayif": _weakest(steps, parts, result["metrics"].get("trades")), "sonraki": _next(steps, result["metrics"].get("trades"))}
    return [{"key": "ne", "lines": _what(code, result, ended)},
            *({"key": key, "lines": [{"text": text} for text in lines]} for key, lines in texts.items())]
