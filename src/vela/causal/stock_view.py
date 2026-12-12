"""Hisse görünümü: bir hedefi etkileyen her şey tek listede (G-423, olay tabanlı nedensellik 4. parça, Yağız 12.12).

- **Doğrudan etkiler:** olay kütüphanesindeki her tür için `analog.event_effect` (tepki, 1 hafta, 1 ay). Geçmişte 30'dan
  az örneği olan tür ölçülmez, "yetersiz" listesinde adıyla durur. Hedefin kendi sert hareketi neden sayılmaz.
- **Kalıcılık:** `lasts` = aynı yönün hâlâ belirgin olduğu en uzun pencere (1, 5 ya da 20 gün). Pencereler olaydan
  önceki kapanıştan başlar, yani olay gününün hareketini içerir: 20 "bir ay sonra fiyat hâlâ olay öncesine göre aynı
  yönde" demektir, "olaydan sonra aynı yönde gitmeye devam etti" demek değildir. 1 ise etki tepki günüyle sınırlıdır.
- **Şans düzeltmesi:** bütün tür × pencere satırları tek ailedir (Benjamini-Hochberg, q = 0,05): onlarca satırdan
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


def _direct(panel: pd.DataFrame, library: pd.DataFrame, target: str) -> tuple[list[dict], list[dict]]:
    symbol = target[len("close:"):]
    entries, insufficient = [], []
    for row in events.summary(library):
        if row["type"].partition(":")[2] == symbol:
            continue
        if not row["enough"]:
            insufficient.append({"type": row["type"], "title": row["title"], "group": row["group"], "events": row["n"]})
            continue
        effect = analog.event_effect(panel, library, row["type"], target, permutations=0)
        windows = [w for w in effect["windows"] if w["n"] >= step.MIN_SAMPLE]
        if not windows:  # olay var ama hedefin verisi o günlerde yok
            insufficient.append({"type": row["type"], "title": row["title"], "group": row["group"], "events": row["n"]})
            continue
        entries.append({"relation": "doğrudan", "type": row["type"], "title": row["title"], "group": row["group"],
                        "events": row["n"], "windows": windows})
    return entries, insufficient


def _correct(entries: list[dict]) -> int:
    """Bütün pencereleri tek ailede düzeltir; her pencereye `q_value` ve `verdict`, her türe en güçlü penceresini yazar."""
    rows = [window for entry in entries for window in entry["windows"]]
    passed, adjusted = trials.benjamini_hochberg([window["p_raw"] for window in rows])
    for window, ok, q_value in zip(rows, passed, adjusted, strict=True):
        window.pop("p_adjusted", None)  # tek tür içi düzeltme burada geçerli değil
        window["q_value"] = q_value
        window["verdict"] = ("yukari" if window["lift"] > 0 else "asagi") if ok else "fark yok"
    for entry in entries:
        entry["best"] = min(entry["windows"], key=lambda w: (w["q_value"], w["p_raw"]))
        entry["verdict"] = entry["best"]["verdict"]
        same = [w["days"] for w in entry["windows"] if w["verdict"] == entry["verdict"] != "fark yok"]
        entry["lasts"] = max(same, default=0)  # etkinin hâlâ görüldüğü en uzun pencere (gün); 0 = belirgin değil
    entries.sort(key=lambda e: (e["verdict"] == "fark yok", -abs(e["best"]["lift"]) if e["verdict"] != "fark yok"
                                else e["best"]["p_raw"]))
    return len(rows)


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
        if entry["verdict"] != "fark yok" and kind in ("sert_dusus", "sert_yukselis"):
            causes.append({"column": f"close:{symbol}", "direction": "down" if kind == "sert_dusus" else "up",
                           "title": entry["title"]})
    return causes[:MAX_CAUSES]


def _log(register: trials.Register, target: str, as_of: str, entries: list[dict]) -> None:
    if any(row.get("family") == FAMILY and row.get("label") == target and row.get("as_of") == as_of
           for row in register.all()):
        return
    pvalues = [window["p_raw"] for entry in entries for window in entry["windows"]]
    kept = [p for p in pvalues if p <= trials.KEPT_P]
    register.add({"family": FAMILY, "source": SOURCE, "label": target, "as_of": as_of, "screened_p": kept,
                  "screened_more": len(pvalues) - len(kept)})


def view(panel: pd.DataFrame, library: pd.DataFrame, target: str, register: trials.Register) -> dict:
    """Hedef için: {direct (belirginler önce, etki büyüklüğüne göre), insufficient, chains, suggested_causes, tests}."""
    analog._check_target(panel, target)
    entries, insufficient = _direct(panel, library, target)
    tests = _correct(entries)
    as_of = panel.index.max().strftime("%Y-%m-%d")
    _log(register, target, as_of, entries)
    return {"target": target, "as_of": as_of, "direct": entries, "insufficient": insufficient,
            "chains": _chains(register, target), "suggested_causes": _suggested_causes(entries), "tests": tests,
            "found": sum(entry["verdict"] != "fark yok" for entry in entries), "note": NOTE,
            # G-427: listede geçmişi vekil ölçüden (GPR) gelen tür varsa açıklaması
            "proxy_notes": sorted({events.proxy_note(e["type"]) for e in [*entries, *insufficient]} - {""})}
