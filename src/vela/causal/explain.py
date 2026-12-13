"""Nedensellik sonucunun kısa özeti ve sade dil açıklaması (G-154, Yağız 10.12, yapay zeka 2. paket).

1. `summary`: motorun sayılarından yazılan 2–4 cümle (yapay zeka yok, ücretsiz; her sonuca eklenir).
2. `explain`: Gemini aynı sayıları daha ayrıntılı anlatır. Model sayı **üretemez**: cevaptaki her sayı motor sonucundaki
   bir sayının yuvarlanmış hâli olmalı (`unknown_numbers`); olmayan sayı içeren cevap gösterilmez. Açıklama deneme
   değildir (kayda girmez, FDR ailesini büyütmez). Model kartta zaten görünen sayıları görür; yeni zincir önermez.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable

from vela.causal import trials

VERDICTS = {"destekleniyor": "Destekleniyor", "desteklenmiyor": "Desteklenmiyor", "ters": "Ters yönde",
            "belirsiz": "Belirsiz"}
DIRECTION = {"up": "↑", "down": "↓"}
ALPHA = 0.05
# "2.000" Türkçede binlik ayraçlı tam sayıdır (2000); ondalık ayraç virgüldür.
NUMBER = re.compile(r"%?[1-9]\d{0,2}(?:\.\d{3})+(?![\d,])|%?\d+(?:[.,]\d+)?")
PERCENT_KEYS = ("p_chain", "base_rate", "p_cond", "p_last")
DECIMAL_KEYS = ("p_value", "p_analytic", "q_value", "q")


def _ok(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def pct(value, digits: int = 1) -> str:
    return "–" if not _ok(value) else f"%{value * 100:.{digits}f}".replace(".", ",")


def dec(value) -> str:
    if not _ok(value):
        return "–"
    return "<0,001" if 0 < value < 0.001 else f"{value:.3f}".replace(".", ",")


def _label(column: str, labels: dict[str, str]) -> str:
    if column in labels:
        return labels[column]
    return re.sub(r"^close:(sektor:)?", "", column)


def _cause_text(cause: dict, labels: dict[str, str]) -> str:
    name = _label(cause["column"], labels)
    if cause["column"].startswith("olay:"):
        return f"{name} açıklandığı"
    return f"{name} sert {'düştüğü' if cause.get('direction') == 'down' else 'yükseldiği'}"


def _weakest(result: dict) -> tuple[int, dict] | None:
    """Bulma döneminde ölçülen ve şanstan ayrılmayan (p ≥ 0,05) adımların en zayıfı."""
    weak = [(item["p_value"], index, item) for index, item in enumerate(result["discovery"]["steps"])
            if _ok(item.get("p_value")) and item["p_value"] >= ALPHA]
    if not weak:
        return None
    _, index, item = max(weak, key=lambda row: row[0])
    return index, item


def _unmeasured(result: dict) -> list[int]:
    return [index + 1 for index, item in enumerate(result["discovery"]["steps"]) if not _ok(item.get("p_value"))]


def summary(result: dict, labels: dict[str, str] | None = None) -> str:
    """Kartın altındaki kısa özet (Türkçe, 2–4 cümle; sadece motorun sayıları)."""
    labels = labels or {}
    spec = result["spec"]
    found, later = result["discovery"]["direct"], result["confirmation"]["direct"]
    last = spec["steps"][-1]
    sentences = [
        f"Bulma döneminde ({trials.period_text(result['discovery'].get('period'))}) {_cause_text(spec['cause'], labels)} {found.get('n', 0)} günün {pct(found.get('p_chain'))} "
        f"kadarında zincirin tamamı ({_label(last['column'], labels)} {DIRECTION.get(last['direction'], '')} dahil) "
        f"gerçekleşti; her zamanki oran {pct(found.get('base_rate'))}",
        f"Doğrulama döneminde ({trials.period_text(result['confirmation'].get('period'))}) {later.get('n', 0)} olayda bu oran {pct(later.get('p_chain'))}, her zamanki "
        f"{pct(later.get('base_rate'))}",
    ]
    fdr = result.get("fdr") or {}
    verdict = VERDICTS.get(result.get("verdict"), str(result.get("verdict")))
    sentences.append(f"Hüküm: {verdict}, {result.get('reason', '')} ({fdr.get('family', '–')} denemelik ailede "
                     f"düzeltilmiş değer {dec(fdr.get('q_value'))})")
    weakest = _weakest(result)
    if weakest:
        index, item = weakest
        sentences.append(f"En zayıf halka {index + 1}. adım ({_label(item['column'], labels)} "
                         f"{DIRECTION.get(item.get('direction'), '')}): olasılık {pct(item.get('p_cond'))}, taban "
                         f"{pct(item.get('base_rate'))}; bu adım tek başına şanstan ayrılmıyor")
    missing = _unmeasured(result)
    if missing:
        sentences.append(f"Ölçülemeyen adım (örnek yetersiz): {', '.join(f'{i}.' for i in missing)}")
    return ". ".join(s.strip() for s in sentences) + "."


# --- sayı denetimi --------------------------------------------------------------------------------------------------

def _walk(value, key=None):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, k)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _walk(v, key)
    else:
        yield key, value


def allowed_numbers(result: dict, labels: dict[str, str] | None = None) -> dict[str, set[float]]:
    """Açıklamada geçebilecek sayılar: {"percent": yüzde değerleri, "decimal": p/q, "integer": tam sayılar}."""
    labels = labels or {}
    percent, decimal, integer = set(), set(), {2000.0}
    for part in ("discovery", "confirmation"):  # dönemlerin yılları (özet ve veri yılla yazar)
        for day in (result.get(part) or {}).get("period") or []:
            if day:  # "2000–28.11.2024": yıl tam sayı, "28.11" ondalık okunur
                year, month, date = str(day)[:10].split("-")
                integer.update({float(year), float(int(date)), float(int(month))})
                decimal.add(float(f"{int(date)}.{month}"))
    parts = {k: result.get(k) for k in ("spec", "discovery", "confirmation", "fdr")}
    for key, value in _walk(parts):
        if not _ok(value):
            continue
        if key == "lift":  # yol olasılığı ile taban oranın farkı (puan)
            percent.add(abs(value) * 100)
        elif key in ("quantile",) or key in PERCENT_KEYS:
            percent.add(value * 100)
            decimal.add(value)
        elif key in DECIMAL_KEYS:
            decimal.add(value)
            if key == "q":
                percent.add(value * 100)
        elif key in ("ci",):
            percent.add(value * 100)
        elif float(value).is_integer():
            integer.add(float(value))
    integer.update(float(i) for i in range(1, len(result["spec"]["steps"]) + 2))
    for token in NUMBER.findall(str(result.get("reason") or "")):  # hükmün nedenindeki sayılar (n < 30, p ≥ 0.05)
        raw = token.lstrip("%")
        if "," in raw or (raw.count(".") == 1 and not re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", raw)):
            decimal.add(float(raw.replace(",", ".")))
        else:
            integer.add(float(raw.replace(".", "")))
    for column in [result["spec"]["cause"]["column"], *(s["column"] for s in result["spec"]["steps"])]:
        integer.update(float(n) for n in re.findall(r"\d+", _label(column, labels) + " " + column))
    return {"percent": percent, "decimal": decimal, "integer": integer}


def _matches(token: str, allowed: dict[str, set[float]], percent_word: bool = False) -> bool:
    """Yüzde (% ya da "yüzde"/"puan" ile) sadece yüzde kümesine, düz tam sayı sadece tam sayılara, düz ondalık sadece
    p/q değerlerine bakar: "16 olay" %15,9'a yakın diye kabul edilmez."""
    raw = token.lstrip("%")
    if (not token.startswith("%") and not percent_word and re.fullmatch(r"[1-9]\d{0,2},\d{3}", raw)
            and float(raw.replace(",", "")) in allowed["integer"]):  # İngilizce binlik ayraç ("2,000"; G-215)
        return True
    if re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", raw):  # binlik ayraçlı tam sayı
        raw = raw.replace(".", "")
    raw = raw.replace(",", ".")
    value = float(raw)
    fractional = "." in raw
    if token.startswith("%") or percent_word:
        tolerance = 0.051 if fractional else 0.5  # yuvarlanmış yüzde (%15,9 ya da %16)
        return any(abs(value - p) <= tolerance for p in allowed["percent"])
    if fractional:
        return any(abs(value - d) <= 0.0006 or (value < 1 and abs(value - d) <= 0.0051) for d in allowed["decimal"])
    return value in allowed["integer"]


def unknown_numbers(text: str, allowed: dict[str, set[float]]) -> list[str]:
    """Metinde geçen ama motor sonucunda olmayan sayılar (yazıldıkları gibi)."""
    text = text or ""
    unknown = []
    for match in NUMBER.finditer(text):
        before = text[max(0, match.start() - 7):match.start()].lower()
        after = text[match.end():match.end() + 6].lower()
        # G-215: İngilizce cevapta yüzde işareti sonda ("15.9%"), sözcükler "percent"/"points"
        # G-450: Almancada işaret boşlukla sonda ("15,9 %"), sözcükler "Prozent"/"Prozentpunkte"/"Punkte"
        percent_word = ("yüzde" in before or after.lstrip().startswith(("%", "puan", "perc", "point", "pp",
                                                                        "proz", "punkt")))
        if not _matches(match.group(), allowed, percent_word):
            unknown.append(match.group())
    return unknown


# --- Gemini açıklaması ----------------------------------------------------------------------------------------------

def facts(result: dict, labels: dict[str, str] | None = None) -> dict:
    """Modele verilen sayılar (kartta görünenler), okunur biçimde."""
    labels = labels or {}
    spec = result["spec"]

    def period(part: dict) -> dict:
        d = part["direct"]
        return {"olay": d.get("n"), "yol_olasiligi": pct(d.get("p_chain")), "taban_oran": pct(d.get("base_rate")),
                "fark_puan": pct(d.get("lift")),
                "adimlarin_carpimi": pct(part.get("markov", {}).get("p_chain")), "sans_p": dec(d.get("p_value")),
                "adimlar": [{"adim": i + 1, "seri": _label(s["column"], labels), "olasilik": pct(s.get("p_cond")),
                             "taban": pct(s.get("base_rate")), "olay": s.get("n"), "p": dec(s.get("p_value"))}
                            for i, s in enumerate(part.get("steps", []))]}

    fdr = result.get("fdr") or {}
    return {"zincir": {"neden": f"{_label(spec['cause']['column'], labels)} "
                                f"{DIRECTION.get(spec['cause'].get('direction'), '')}",
                       "adimlar": [f"{_label(s['column'], labels)} {DIRECTION.get(s['direction'], '')} "
                                   f"({s['lag'][0]}–{s['lag'][1]} iş günü içinde)" for s in spec["steps"]]},
            "bulma_donemi": {"tarihler": trials.period_text(result["discovery"].get("period")),
                             **period(result["discovery"])},
            "dogrulama_donemi": {"tarihler": trials.period_text(result["confirmation"].get("period")),
                                 **period(result["confirmation"])},
            "hukum": VERDICTS.get(result.get("verdict"), result.get("verdict")), "neden": result.get("reason"),
            "deneme_sayisi": fdr.get("family"), "duzeltilmis_deger": dec(fdr.get("q_value"))}


def build_prompt(result: dict, labels: dict[str, str] | None = None) -> str:
    data = json.dumps(facts(result, labels), ensure_ascii=False, indent=1)
    return f"""Bir istatistik motorunun nedensellik zinciri sonucunu, finans bilmeyen birine SADE DİLLE, Türkçe ve 3–5
cümlede anlat. Kurallar:
- Sadece aşağıdaki sayıları kullan; yeni sayı, yıl, tarih ya da tahmin yazma (cevaptaki her sayı denetlenir, listede
  olmayan sayı varsa açıklaman gösterilmez).
- "Yol olasılığı" ile "taban oran" farkını anlat: neden olduğunda zincir her zamankinden ne kadar sık gerçekleşti
  (farkı "fark_puan" ile ver; oran, kat ya da yeni yüzde hesaplama). Yüzdeleri % işaretiyle, sayıları ayraçsız yaz.
- Hükmü ve en zayıf adımı söyle. Öngörü gücünün nedensellik olmadığını hatırlat.
- Geçmişte yaşanmış olayları ezberden anlatma; yatırım tavsiyesi verme, al/sat deme.

Sonuç:
{data}
"""


def explain(result: dict, ask: Callable[[str], str], labels: dict[str, str] | None = None) -> dict:
    """Gemini açıklaması. Döner: {"text": metin ya da None, "rejected": neden ya da None}."""
    text = (ask(build_prompt(result, labels)) or "").strip()
    if not text:
        return {"text": None, "rejected": "Modelden açıklama gelmedi."}
    unknown = unknown_numbers(text, allowed_numbers(result, labels))
    if unknown:
        return {"text": None, "rejected": "Açıklama gösterilmedi: motor sonucunda olmayan sayılar içeriyor ("
                                          + ", ".join(unknown[:10]) + ")."}
    return {"text": text, "rejected": None}
