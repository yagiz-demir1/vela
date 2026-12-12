"""Hisse görünümü: bir hedefi etkileyen her şey tek listede (G-423, olay tabanlı nedensellik 4. parça, Yağız 12.12).

- **Doğrudan etkiler:** olay kütüphanesindeki her tür için `analog.event_effect` (tepki, 1 hafta, 1 ay). Geçmişte 30'dan
  az örneği olan tür ölçülmez, "yetersiz" listesinde adıyla durur. Hedefin kendi sert hareketi neden sayılmaz.
- **Kalıcılık:** `lasts` = aynı yönün hâlâ belirgin olduğu en uzun pencere (1, 5 ya da 20 gün). Pencereler olaydan
  önceki kapanıştan başlar, yani olay gününün hareketini içerir: 20 "bir ay sonra fiyat hâlâ olay öncesine göre aynı
  yönde" demektir, "olaydan sonra aynı yönde gitmeye devam etti" demek değildir. 1 ise etki tepki günüyle sınırlıdır.
- **Büyüklük (G-471):** her tür için ayrıca "olaydan sonra büyük hareket sıklığı" (`analog.big_moves`) ölçülür:
  `size` = {verdict ("buyuk" / "kucuk" / "fark yok"), best, lasts}. Yönü değiştirmeyen ama hedefi oynatan olay
  (ör. jeopolitik gerilim) burada görünür.
- **Sonraki günler (G-472):** her türün `after` bölümü aynı iki ölçüyü D+1 kapanışında başlayan pencerelerle taşır
  (`after` = {windows, magnitude, verdict, best, lasts, size}): olay bilindikten sonra ne olduğu. Kendi ailesinde
  düzeltilir (`tests_after`): eklenmesi tepki satırlarının hükmünü değiştirmez.
- **Şans düzeltmesi:** bütün tür × pencere satırları, yön ve büyüklük birlikte, tek ailedir (Benjamini-Hochberg, q = 0,05): onlarca satırdan
  birkaçı şansla anlamlı görünür; düzeltilmiş değer bunu hesaba katar. Tarama hızlı olsun diye kümelenme düzeltmeli
  analitik p kullanılır (`permutations=0`; tek soruda `event_effect` kaydırma testini de yapar).
- **Zincirler:** deneme kaydında bu hedefte biten zincirler, bugünkü hükümleriyle (`trials.fdr_table`). Görünüm yeni
  zincir aramaz (arama dakikalar sürebilir); belirgin çıkan piyasa sürücülerini "zincir nedeni" olarak önerir.
- **Kayıt:** her görünüm (hedef + tablo günü başına bir kez) kayda `FAMILY` ailesiyle yazılır: kaç test yapıldığı
  görünür kalır; ana aileyi (elle yazılan zincirler) büyütmez.

Doğrudan satırlar tepki ölçümüdür (bkz. `analog`): aynı gün birlikte hareket nedensellik kanıtı değildir.
"""

from __future__ import annotations

import pandas as pd

from vela.causal import analog, events, step, trials

FAMILY = "olay"
SOURCE = "hisse"
MAX_CAUSES = 3
NOTE = ("Doğrudan satırlar tepki ölçümüdür: olaydan önceki kapanıştan sonrasına hedefin yükselme sıklığı, olaysız "
        "günlerle karşılaştırılır. Bütün satırlar birlikte düzeltildi (Benjamini-Hochberg). Aynı gün birlikte hareket "
        "nedensellik kanıtı değildir.")
SIZE_NOTE = ("Büyük hareket: hedefin aynı uzunluktaki hareketi, kendi son bir yılının en büyük %10'u içinde (yönüne "
             "bakılmaz). Olağan günlerde bu oran tanım gereği yaklaşık %10'dur. Pencere olay gününü içerir. Sert bir "
             "günün ardından büyük hareketler iki yönde de sıklaşır (oynaklık kümelenmesi); bu bir yön bilgisi değildir.")
AFTER_NOTE = ("Sonraki günler: pencere olaydan sonraki işlem gününün kapanışında başlar; olay günü ve ertesi gün (ilk "
              "tepki) dışarıdadır, yani olay bilindikten sonrasını gösterir. Sert günler oynak dönemlerde kümelenir: "
              "sonraki günlerdeki büyük hareketin bir kısmı olaydan değil dönemin kendisinden gelir.")
NONE = "fark yok"
MEASURES = (("windows", ("yukari", "asagi")), ("magnitude", ("buyuk", "kucuk")))  # ölçü → (olağandan sık, seyrek) hükmü


def _direct(panel: pd.DataFrame, library: pd.DataFrame, target: str) -> tuple[list[dict], list[dict]]:
    symbol = target[len("close:"):]
    entries, insufficient = [], []
    prepared = analog.target_outcomes(panel, target)  # hedefin sonuç serileri her tür için aynı
    for row in events.summary(library):
        if row["type"].partition(":")[2] == symbol:
            continue
        if not row["enough"]:
            insufficient.append({"type": row["type"], "title": row["title"], "group": row["group"], "events": row["n"]})
            continue
        effect = analog.event_effect(panel, library, row["type"], target, permutations=0, prepared=prepared)
        windows = [w for w in effect["windows"] if w["n"] >= step.MIN_SAMPLE]
        if not windows:  # olay var ama hedefin verisi o günlerde yok
            insufficient.append({"type": row["type"], "title": row["title"], "group": row["group"], "events": row["n"]})
            continue
        entries.append({"relation": "doğrudan", "type": row["type"], "title": row["title"], "group": row["group"],
                        "events": row["n"], "windows": windows,
                        "magnitude": [w for w in effect["magnitude"] if w["n"] >= step.MIN_SAMPLE],
                        # G-472: aynı iki ölçü, pencere D+1 kapanışında başlar (olay bilindikten sonrası)
                        "after": {key: [w for w in effect["after"][key] if w["n"] >= step.MIN_SAMPLE]
                                  for key, _ in MEASURES}})
    return entries, insufficient


def _clear(part: dict) -> bool:
    """Bölümün (tepki ya da sonraki günler) yön ya da büyüklük hükmü belirgin mi."""
    return part["verdict"] != NONE or part["size"]["verdict"] != NONE


def _summary(windows: list[dict]) -> tuple[dict | None, str, int]:
    """Bir ölçünün (yön ya da büyüklük) en güçlü penceresi, hükmü ve kalıcılığı (aynı hükmün sürdüğü en uzun pencere)."""
    if not windows:
        return None, NONE, 0
    best = min(windows, key=lambda w: (w["q_value"], w["p_raw"]))
    same = [w["days"] for w in windows if w["verdict"] == best["verdict"] != NONE]
    return best, best["verdict"], max(same, default=0)


def _correct(entries: list[dict]) -> tuple[int, int]:
    """İki aileyi ayrı ayrı düzeltir: tepki pencereleri (yön ve büyüklük birlikte) ve sonraki günlerin pencereleri
    (yön ve büyüklük birlikte, G-472). Her pencereye `q_value` ve `verdict`, her türe ve türün `after` bölümüne iki
    ölçünün en güçlü penceresini yazar. Döner: (tepki ailesinin, sonraki günler ailesinin ölçüm sayısı)."""
    sizes = []
    for parts in ([entry for entry in entries], [entry["after"] for entry in entries]):
        rows = [(window, labels) for part in parts for key, labels in MEASURES for window in part[key]]
        passed, adjusted = trials.benjamini_hochberg([window["p_raw"] for window, _ in rows])
        for (window, labels), ok, q_value in zip(rows, passed, adjusted, strict=True):
            window.pop("p_adjusted", None)  # tek tür içi düzeltme burada geçerli değil
            window["q_value"] = q_value
            window["verdict"] = (labels[0] if window["lift"] > 0 else labels[1]) if ok else NONE
        for part in parts:
            part["best"], part["verdict"], part["lasts"] = _summary(part["windows"])  # lasts 0 = belirgin değil
            best, verdict, lasts = _summary(part["magnitude"])
            part["size"] = {"best": best, "verdict": verdict, "lasts": lasts}
        sizes.append(len(rows))

    def order(entry: dict) -> tuple:
        clear = [abs(best["lift"]) for part in (entry, entry["after"])
                 for best, verdict in ((part["best"], part["verdict"]), (part["size"]["best"], part["size"]["verdict"]))
                 if verdict != NONE]
        return (not clear, -max(clear) if clear else entry["best"]["p_raw"])

    entries.sort(key=order)
    return sizes[0], sizes[1]


def _chains(register: trials.Register, target: str) -> list[dict]:
    current = {row["id"]: row for row in trials.fdr_table(register)}
    chains = []
    for row in register.all():
        spec = row.get("spec") or {}
        steps = spec.get("steps") or []
        if not steps or steps[-1].get("column") != target:
            continue
        now = current.get(row.get("id"), {})
        chains.append({"relation": "zincir", "id": row.get("id"), "label": row.get("label"), "source": row.get("source"),
                       "path": [spec.get("cause", {}).get("column"), *[s.get("column") for s in steps]],
                       "verdict": now.get("verdict_now") or row.get("verdict"), "q_value": now.get("q_value"),
                       "spec": spec})
    return chains


def _suggested_causes(entries: list[dict]) -> list[dict]:
    causes = []
    for entry in entries:
        kind, _, symbol = entry["type"].partition(":")
        if entry["verdict"] != NONE and kind in ("sert_dusus", "sert_yukselis"):
            causes.append({"column": f"close:{symbol}", "direction": "down" if kind == "sert_dusus" else "up",
                           "title": entry["title"]})
    return causes[:MAX_CAUSES]


def _log(register: trials.Register, target: str, as_of: str, entries: list[dict]) -> None:
    if any(row.get("family") == FAMILY and row.get("label") == target and row.get("as_of") == as_of
           for row in register.all()):
        return
    pvalues = [window["p_raw"] for entry in entries for part in (entry, entry["after"])
               for key, _ in MEASURES for window in part[key]]
    kept = [p for p in pvalues if p <= trials.KEPT_P]
    register.add({"family": FAMILY, "source": SOURCE, "label": target, "as_of": as_of, "screened_p": kept,
                  "screened_more": len(pvalues) - len(kept)})


def view(panel: pd.DataFrame, library: pd.DataFrame, target: str, register: trials.Register) -> dict:
    """Hedef için: {direct (belirginler önce, etki büyüklüğüne göre), insufficient, chains, suggested_causes, tests}."""
    analog._check_target(panel, target)
    entries, insufficient = _direct(panel, library, target)
    tests, tests_after = _correct(entries)
    as_of = panel.index.max().strftime("%Y-%m-%d")
    _log(register, target, as_of, entries)
    return {"target": target, "as_of": as_of, "direct": entries, "insufficient": insufficient,
            "chains": _chains(register, target), "suggested_causes": _suggested_causes(entries), "tests": tests,
            "tests_after": tests_after,
            "found": sum(_clear(entry) or _clear(entry["after"]) for entry in entries),
            "found_size": sum(entry["size"]["verdict"] != NONE for entry in entries),
            "found_after": sum(_clear(entry["after"]) for entry in entries),
            "note": NOTE, "size_note": SIZE_NOTE, "after_note": AFTER_NOTE,
            # G-427: listede geçmişi vekil ölçüden (GPR) gelen tür varsa açıklaması
            "proxy_notes": sorted({events.proxy_note(e["type"]) for e in [*entries, *insufficient]} - {""})}
