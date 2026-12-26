"""Hedeften geriye arama (G-742, Yağız 13.12): sadece hedef seçilir; motor "bunu neler etkiliyor" diye tarar.

1. **Tarama (bulma dönemi):** her aday neden (sektörler, endeks, emtia, döviz, tahvil, faiz, makro, takvim olayları;
   `sectors_only=True` ise sadece sektörler) × nedenin yönü × hedefin yönü × gecikme için "neden olduktan sonra hedef bu
   yönde hareket etti mi" tek adım olarak ölçülür (`step.stats`). Her ölçüm bir denemedir: hepsi "hedef" ailesinde
   Benjamini-Hochberg ile birlikte düzeltilir (ailenin önceki aramaları dahil).
2. **Doğrulama:** her (neden, neden yönü, hedef yönü) için en iyi gecikme alınır; bulmada düzeltmeden geçenlerin en iyi
   `FINALISTS` tanesi (olay günleri daha iyi bir adayla yarıdan fazla ortak olanlar atlanır, `_distinct`) doğrulama
   döneminde hiç değiştirilmeden yeniden ölçülür ve finalistler arasında bir kez daha düzeltilir. Hüküm `trials.verdict` ile aynı dildedir (destekleniyor / desteklenmiyor / belirsiz).
3. **Ayrıntı (`chains=True`):** desteklenen en iyi `keep` neden için nedenden hedefe giden ara adımlı zincirler aranır
   (`search.search(conditional=True, target=…)`, aynı aile): doğrudan etki mi, başka bir seri üzerinden mi.
4. **Tepki** (G-1597): aynı nedenlerin hedefteki ilk etkisi, olaydan önceki son kapanıştan olaydan sonraki ilk kapanışa
   (`clock`). Taramanın ölçtüğü öngörü bu kapanıştan **sonra** başlar; tepki ayrı listedir (`reactions`), kendi içinde
   düzeltilir, deneme sayılmaz ve "destekleniyor" hükmü vermez: işlem yapılabilecek ilk fiyat onu zaten içerir.

Geniş tarama şansla anlamlı görünen çok aday üretir; sonuç taranan aday sayısını ve kaç tanesinin iki düzeltmeden de
geçtiğini söyler. Tarama deneme kaydına tek satır olarak girer (zincir değildir); ayrıntı zincirleri kendi satırlarıyla.
Öngörü gücü nedensellik değildir: hedefle aynı günlerde hareket eden ortak bir üçüncü neden aynı tabloyu üretir.
"""

from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Callable

import pandas as pd

from vela.causal import chain, clock, deep, propose, sameday, search, sectors, step, trials

FAMILY = SOURCE = "hedef"
FINALISTS = 20  # doğrulamaya çıkan en çok (neden, yön) sayısı
OVERLAP = 0.5  # olay günlerinin yarısından fazlası ortaksa aday bir öncekinin kopyası sayılır
KEEP = 3  # ara adımlı zinciri aranan en çok neden
SHOWN = 30  # sonuçta listelenen en çok satır
REACTIONS = 10  # tepki listesinde gösterilen en çok satır
NAMED = 3  # bir satırın altında adı yazılan en çok benzer
NOTE = ("{screened} aday tarandı (neden × yön × gecikme), {passed} tanesi bulma döneminde şans düzeltmesinden geçti, "
        "{finalists} tanesi doğrulamaya çıktı, {supported} tanesi destekleniyor. Geniş tarama şansla anlamlı görünen çok sayıda ilişki üretir; bu yüzden sonuç iki düzeltmeden "
        "geçti (bulma döneminde bütün adaylar, doğrulama döneminde bütün finalistler). Öngörü gücü nedensellik değildir.")


def _causes(panel: pd.DataFrame, symbols: pd.DataFrame | None, target: str,
            sectors_only: bool) -> tuple[list[dict], dict[str, str]]:
    """Aday nedenler (her seri iki yönde; takvim olayında yön yok: tek aday) ve sütun → grup adı."""
    if sectors_only:
        guide = {"Sektörler": [(c, c) for c in sectors.sector_columns(panel)]}
    else:
        guide = propose.allowed_columns(panel, symbols)
    group_of = {c: title.split(" (")[0] for title, items in guide.items() for c, _ in items}
    allowed = set(panel.columns)
    causes = []
    for column in group_of:
        if column == target:
            continue
        for direction in ("up",) if column.startswith("olay:") else search.DIRECTIONS:
            causes.append(propose.normalize_cause({"column": column, "direction": direction}, allowed))
    return causes, group_of


def _groups(rows: list[dict], causes: list[dict], group_of: dict[str, str]) -> list[dict]:
    """Grup başına özet (G-744): kaç seri tarandı ve o grubun en yakın adayı. Tabloya giremeyen grup (ör. savaş ve
    yaptırım haberleri) "taranmadı" gibi görünmesin: tarandığı ve en iyi adayının ne kadar zayıf olduğu yazılır."""
    series: dict[str, set] = {}
    for cause in causes:
        series.setdefault(group_of[cause["column"]], set()).add(cause["column"])
    best: dict[str, dict] = {}
    for row in rows:  # rows p sırasında değil hüküm sırasında olabilir: en küçük p aranır
        title = group_of[row["cause"]["column"]]
        if title not in best or row["discovery"]["p_value"] < best[title]["discovery"]["p_value"]:
            best[title] = row
    keys = ("cause", "target_direction", "lag", "discovery", "q_value", "verdict")
    return [{"title": title, "series": len(columns),
             "best": {k: best[title][k] for k in keys} if title in best else None}
            for title, columns in series.items()]


def _distinct(rows: list[dict], period) -> list[dict]:
    """Doğrulamaya çıkacak adaylar: p sırasıyla, olay günleri daha iyi bir adayla büyük ölçüde aynı olanlar (ör. aynı gün
    düşen ABD sektörleri) atlanarak. Aynı bilgiyi taşıyan yirmi kopya doğrulama düzeltmesini boşuna sertleştirmesin;
    atlanan aday `same_as` ile kimin kopyası olduğunu söyler. Seçim sadece bulma dönemi verisine bakar."""
    chosen: list[tuple[dict, set]] = []
    for row in rows:
        days = set(chain.within(row["event"], period).pipe(lambda e: e.index[e > 0.5]))
        twin = next((other for other, seen in chosen if other["target_direction"] == row["target_direction"]
                     and len(days & seen) > OVERLAP * min(len(days), len(seen))), None)
        if twin is not None:
            row["same_as"] = twin["cause"]
        elif len(chosen) < FINALISTS:
            chosen.append((row, days))
    return [row for row, _ in chosen]


def _collapse(rows: list[dict], period) -> list[dict]:
    """Gösterilecek satırlar (G-744): sıradaki ilk `SHOWN` ayrı neden. Olay günleri (bulma dönemi) bir öncekiyle yarıdan
    fazla ortak olan satır (ör. aynı gün düşen yüz sektör: tek bir "piyasa düştü" günü) ayrı satır olmaz; öndeki satırın
    `similar` sayısına ve ilk `NAMED` adına (`similar_names`) yazılır. Hüküm değiştirmez, sadece tabloyu kısaltır.
    Doğrulama seçimindeki `_distinct`ten farkı: ölçü karşılıklıdır (iki kümenin büyüğüne göre)."""
    def days(row: dict) -> set:
        event = chain.within(row["event"], period)
        return set(event.index[event > 0.5])

    leaders: list[tuple[dict, set]] = []
    for row in rows:
        mine = days(row)
        # Karşılıklı ölçü (büyük kümeye göre): az olaylı bir neden, günlerinin yarısı çok olaylı bir nedenin içinde
        # diye onun benzeri sayılmaz. Doğrulamada ölçülmüş satır (finalist) hiç katlanmaz: sayıları görünür kalır.
        twin = None if row.get("confirmation") else next(
            (other for other, seen in leaders if other["target_direction"] == row["target_direction"]
             and other["verdict"] == row["verdict"]
             and len(mine & seen) > OVERLAP * max(len(mine), len(seen))), None)
        if twin is not None:
            twin["similar"] += 1
            if len(twin["similar_names"]) < NAMED:
                twin["similar_names"].append(row["cause"])
        elif len(leaders) < SHOWN:
            row.update(similar=0, similar_names=[])
            leaders.append((row, mine))
    return [row for row, _ in leaders]


def _shift_ok(stats: dict) -> bool:
    p = stats.get("p_shift")
    return p is not None and not math.isnan(p) and p < trials.ALPHA


def _verdict(found_ok: bool, found: dict, later: dict | None, later_ok: bool) -> tuple[str, str]:
    """`trials.verdict` ile aynı sıra: düzeltme, kaydırma testi (kümelenme), doğrulama örneği, doğrulama."""
    if not found_ok:
        return "desteklenmiyor", "bulma döneminde şans düzeltmesinden (FDR) geçemedi"
    if later is None:
        return "desteklenmiyor", ("bulmada geçti ama doğrulamaya çıkmadı: daha güçlü bir adayla aynı günlerde oluyor "
                                  "ya da ilk %d adayın dışında" % FINALISTS)
    if not _shift_ok(found):
        return "desteklenmiyor", "bulma döneminde kaydırma testi şans sınırının içinde (kümelenme)"
    if later["n"] < step.MIN_SAMPLE:
        return "belirsiz", "doğrulama döneminde örnek yetersiz"
    if later.get("p_shift") is None or math.isnan(later["p_shift"]):
        return "belirsiz", "doğrulama döneminde şans testi yapılamadı (dönem çok kısa)"
    if later_ok and _shift_ok(later):
        return "destekleniyor", "bulma ve doğrulama dönemlerinde aynı yönde ve şans sınırının dışında"
    return "desteklenmiyor", "doğrulama döneminde tutmadı ya da finalistler arası düzeltmeden geçemedi"


def _reactions(panel: pd.DataFrame, target: str, causes: list[dict], found_period, later_period, q: float) -> dict:
    """Nedenlerin hedefteki tepkisi (G-1597). Yalnız iki dönemde de aynı yönde ve şans sınırının dışında olanlar; olay
    günlerinin çoğu ortak olan nedenler tek satırda (`_collapse`); hedefle aynı anda kapanan seriler yok (`sameday`).
    `tests`: ölçülen neden sayısı."""
    outcomes: dict[tuple, pd.Series] = {}
    rows = []
    for cause in causes:
        if clock.together(cause["column"], target):
            continue
        event = chain._cause_event(panel, cause)
        order = clock.timing(cause["column"], target)
        best = None
        for direction in search.DIRECTIONS:
            if (order, direction) not in outcomes:
                outcomes[order, direction] = step.reaction(panel, target, order, direction=direction)
            out = outcomes[order, direction]
            stats = step.stats(chain.within(event, found_period), out, permutations=0)
            if stats["n"] >= step.MIN_SAMPLE and stats["lift"] > 0 and (
                    best is None or stats["p_value"] < best["discovery"]["p_value"]):
                best = {"cause": cause, "target_direction": direction, "event": event, "wait": order.wait,
                        "discovery": step.brief(stats), "verdict": "tepki", "out": out}
        if best is not None:
            rows.append(best)
    # Her neden için iki yönün iyisi seçildi: p ikiyle çarpılır, sonra nedenler birlikte düzeltilir
    passed, adjusted = trials.benjamini_hochberg([min(1.0, 2 * row["discovery"]["p_value"]) for row in rows], q)
    held = []
    for row, ok, value in zip(rows, passed, adjusted):
        row["q_value"], out = value, row.pop("out")
        if not ok:
            continue
        later = step.stats(chain.within(row["event"], later_period), out, permutations=0)
        if later["n"] >= step.MIN_SAMPLE and later["lift"] > 0 and later["p_value"] < trials.ALPHA:
            held.append((row, step.brief(later)))
    held.sort(key=lambda pair: pair[0]["discovery"]["p_value"])
    later_of = {id(row): later for row, later in held}
    shown = _collapse([row for row, _ in held], found_period)[:REACTIONS]
    for row in shown:
        row["confirmation"] = later_of[id(row)]
        row.pop("event")
    return {"rows": shown, "tests": len(rows), "held": len(held)}


def valid_target(panel: pd.DataFrame, target: str) -> bool:
    """Hedef olabilen sütun: tabloda var; takvim olayı, jeopolitik risk ya da siyasi olay serisi (GDELT) değil (bunlar
    sadece neden olur: değerleri günün sonunda bilinir ya da hareket değil işarettir)."""
    return target in panel.columns and not target.startswith(("olay:", "jeopolitik:"))


def _same_day(panel: pd.DataFrame, target: str, q: float) -> dict:
    """Olay günü tablosu; hatası taramayı düşürmez (tarama kayda girdi, sonucu yine dönmeli)."""
    try:
        return sameday.run(panel, target, q)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def run(panel: pd.DataFrame, target: str, symbols: pd.DataFrame | None, register: trials.Register, *, lags=None,
        chains: bool = True, keep: int = KEEP, sectors_only: bool = False, q: float = trials.Q,
        progress: Callable[[dict], None] | None = None) -> dict:
    """Hedefi etkileyen nedenleri tarar. `progress({"pass", "passes", "name", "screened"})` (derin aramayla aynı)."""
    started = time.monotonic()
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    if not valid_target(panel, target):
        raise ValueError(f"Hedef tabloda yok ya da takvim olayı: {target!r}")
    lags = [tuple(lag) for lag in (lags or deep.LAGS)]
    split = trials.split_date(register.path.parent)  # bir kez okunur: iş sürerken ayar değişse de dönemler aynı
    found_period, later_period = trials.periods(split)
    causes, group_of = _causes(panel, symbols, target, sectors_only)
    if not causes:
        raise ValueError("Taranacak aday neden yok (tabloda sektör serisi yok)")
    # Hedef nedenden önce kapanıyorsa pencere bir gün kayar (`clock`): iki sıra da baştan ölçülür
    outcomes = {(direction, lag, wait): step.outcome(panel, target, lag=clock.shifted(lag, wait), direction=direction)
                for direction in search.DIRECTIONS for lag in lags for wait in (0, 1)}
    passes = 2 if chains else 1

    def report(number: int, name: str, count: int) -> None:
        if progress is not None:
            progress({"pass": number, "passes": passes, "name": name, "screened": count})

    screened: list[float | None] = []
    best: dict[tuple, dict] = {}  # (neden sütunu, neden yönü, hedef yönü) → en iyi gecikme
    for cause in causes:
        event = chain._cause_event(panel, cause)
        found = chain.within(event, found_period)
        wait = clock.timing(cause["column"], target).wait
        for (direction, lag, shift), out in outcomes.items():
            if shift != wait:
                continue
            stats = step.stats(found, out, permutations=0)
            if stats["n"] < step.MIN_SAMPLE:
                screened.append(None)  # sayılır ama p'si yok (yetersiz örnek)
                continue
            screened.append(stats["p_value"])
            key = (cause["column"], cause["direction"], direction)
            if stats["lift"] > 0 and (key not in best or stats["p_value"] < best[key]["discovery"]["p_value"]):
                best[key] = {"cause": cause, "target_direction": direction, "lag": list(lag), "wait": wait, "event": event,
                             "discovery": step.brief(stats), "position": len(screened) - 1}
        report(1, "hedef taraması", len(screened))

    prior = trials._family(register.all(), FAMILY)[0]
    mine = [float("nan") if p is None else float(p) for p in screened]
    passed, adjusted = trials.benjamini_hochberg(prior + mine, q)
    rows = sorted(best.values(), key=lambda row: row["discovery"]["p_value"])
    for row in rows:
        index = len(prior) + row.pop("position")
        row.update({"passed": passed[index], "q_value": adjusted[index], "confirmation": None, "confirmation_q": None})
    finalists = _distinct([row for row in rows if row["passed"]], found_period)
    for row in finalists:  # kaydırma testi sadece finalistlerde (en çok 20): kümelenmiş olaylar analitik p'yi şişirir
        out = outcomes[(row["target_direction"], tuple(row["lag"]), row["wait"])]
        row["discovery"]["p_shift"] = step.stats(chain.within(row["event"], found_period), out)["p_value"]
        later_event = chain.within(row["event"], later_period)
        row["confirmation"] = step.brief(step.stats(later_event, out, permutations=0))
        row["confirmation"]["p_shift"] = step.stats(later_event, out)["p_value"]

    def later_p(stats: dict) -> float:
        """Doğrulama düzeltmesine giren p: örneği yetmeyen finalist sayılmaz (NaN; "belirsiz" olur, aileyi büyütmez)."""
        p = stats["p_value"]
        if stats["n"] < step.MIN_SAMPLE or p is None or math.isnan(p):
            return float("nan")
        return p if stats["lift"] > 0 else 1.0

    later_passed, later_adjusted = trials.benjamini_hochberg([later_p(row["confirmation"]) for row in finalists], q)
    held = {id(row): ok for row, ok in zip(finalists, later_passed)}
    for row, value in zip(finalists, later_adjusted):
        row["confirmation_q"] = value
    for row in rows:
        row["verdict"], row["reason"] = _verdict(row["passed"], row["discovery"], row["confirmation"],
                                                held.get(id(row), False))

    small = [p for p in screened if p is not None and p <= trials.KEPT_P]
    register.add({"source": SOURCE, "family": FAMILY, "label": f"hedef taraması: {target}", "target": target,
                  "split": split, "screened_p": small, "screened_more": sum(p is not None for p in screened) - len(small),
                  "finalists": len(finalists)})
    total = len(screened)
    if chains:
        for row in [r for r in rows if r["verdict"] == "destekleniyor"][:keep]:
            def more(count: int, before=total) -> None:
                report(2, "zincir araması", before + count)

            try:
                result = search.search(panel, row["cause"], None, register=register, depth=3, beam=deep.BEAM,
                                       keep=deep.KEEP, lags=lags, split=split, target=target, conditional=True,
                                       candidates=search.pool(panel, symbols, lags=lags), family=FAMILY,
                                       source=SOURCE, label=f"hedef zinciri: {target}", progress=more)
            except Exception as exc:  # tarama kayda girdi: bir nedenin zincir hatası tabloyu düşürmesin
                row["chains"], row["chain_error"] = [], f"{type(exc).__name__}: {exc}"
                continue
            row["chains"] = result["chains"]
            total += result["screened"]
            report(2, "zincir araması", total)
    counts = Counter(row["verdict"] for row in rows)
    order = {"destekleniyor": 0, "belirsiz": 1, "desteklenmiyor": 2}
    rows.sort(key=lambda row: (order[row["verdict"]], row["discovery"]["p_value"]))
    shown = _collapse(rows, found_period)
    for row in rows:
        row.pop("event")
    passed_count = sum(bool(row["passed"]) for row in rows)
    return trials._clean({
        "target": target, "causes": shown, "screened": total, "finalists": len(finalists), "passed": passed_count,
        "measured": len(rows), "groups": _groups(rows, causes, group_of),
        # G-745: olay günü birlikte hareket (savaş ve siyaset haberleri); öngörü değil, deneme sayılmaz
        # sektör aramasında tablo yok: yalnız fiyat hedefinde derin aramaya yönlendirilir (orada da çıkmayacaksa değil)
        "same_day": ({"missing": "sektor" if target.startswith("close:") else "hedef"} if sectors_only
                     else _same_day(panel, target, q)),
        "reactions": _reactions(panel, target, causes, found_period, later_period, q),
        "counts": dict(counts), "split": split, "periods": [list(found_period), list(later_period)],
        "family": trials.family_size(register, FAMILY), "seconds": round(time.monotonic() - started, 1),
        "note": NOTE.format(screened=total, passed=passed_count, finalists=len(finalists),
                            supported=counts.get("destekleniyor", 0)),
    })
