"""Sektör ve Makro bölümleri (G-479, Yağız isteği 12.12): olaylar bütün sektörleri / piyasa göstergelerini nasıl etkiledi?

Hisse görünümü (`stock_view`) tek hedefe bütün olay türlerini sorar; burada soru ters çevrilir: az sayıda olay türü
(güncel olaylar ya da seçilen tek tür) çok sayıda seriye karşı ölçülür.

- **Sektör:** seriler tablodaki sektör serileridir (`close:sektor:BORSA/Sektör`, eşit ağırlıklı); piyasa (borsa)
  seçilirse sadece onunkiler.
- **Makro:** seriler sabit bir piyasa göstergeleri listesidir (`MACRO`), tabloda olanlar.
- **Olay türleri:** "güncel" kipte son `WINDOW_DAYS` günün ölçülen olayları + (istenirse) haber taramasından çıkan
  türler; haberden çıkanlar önce. En çok `MAX_TYPES` tür ölçülür, gerisi adıyla `skipped` listesinde durur (aile
  büyüdükçe düzeltme sertleşir, süre uzar). "olay" kipinde kullanıcının seçtiği tek tür.
- **Ölçüm:** her (tür, seri) çifti için `analog.event_effect` (1, 5, 20 gün; yön ve büyüklük; `permutations=0`).
  Geçmişte `step.MIN_SAMPLE`'dan az örneği olan tür ölçülmez (`insufficient`). Serinin kendi sert hareketi o seriye
  karşı ölçülmez.
- **Şans düzeltmesi:** tablodaki BÜTÜN tür × seri × pencere satırları, yön ve büyüklük birlikte, tek ailedir
  (Benjamini-Hochberg; `stock_view._correct`). Sonraki günlerin pencereleri ayrı ailedir. Yüzlerce satırdan birkaçı
  şansla belirgin görünür; düzeltme bunu hesaba katar, bu yüzden küçük etkiler geniş tabloda geçmez.
- **Kayıt:** her tablo (bölüm + kapsam + türler + tablo günü başına bir kez) deneme kaydına `stock_view.FAMILY`
  ailesiyle yazılır; kaç ölçüm yapıldığı görünür kalır.

Satırlar tepki ölçümüdür (bkz. `analog`): aynı gün birlikte hareket nedensellik kanıtı değildir. Sektör serileri aynı
piyasada birlikte hareket eder; aynı olayda birçok sektörün birlikte belirgin çıkması bağımsız kanıt sayılmaz.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from vela.causal import analog, events, sectors, step, stock_view, trials
from vela.causal import situation as situation_module

SECTIONS = ("sektor", "makro")
MAX_TYPES = 12  # "güncel" kipte ölçülen en çok olay türü
# Piyasa göstergeleri (sabit sıra): Türkiye, kur, emtia, ABD, risk
MACRO = {"XU100.IS": "BIST 100", "USDTRY=X": "USD/TRY", "BZ=F": "Brent petrol", "GC=F": "Altın", "^GSPC": "S&P 500",
         "^TNX": "ABD 10 yıllık tahvil getirisi", "^VIX": "VIX", "DX-Y.NYB": "Dolar endeksi"}
SCAN_TARGET = "gundem"
SCAN_LABEL = "Genel gündem"
NOTE = ("Satırlar tepki ölçümüdür: olaydan önceki kapanıştan sonrasına serinin yükselme sıklığı, olaysız günlerle "
        "karşılaştırılır. Tablodaki bütün satırlar birlikte düzeltildi (Benjamini-Hochberg): tablo büyüdükçe küçük "
        "etkiler belirgin sayılmaz. Aynı piyasanın serileri birlikte hareket eder; bir olayda birçok serinin birlikte "
        "belirgin çıkması bağımsız kanıt değildir. Aynı gün birlikte hareket nedensellik kanıtı değildir.")


def markets(panel: pd.DataFrame) -> list[dict]:
    """Tabloda sektör serisi olan piyasalar (borsalar), tablodaki sırayla: [{code, sectors}]."""
    counts: dict[str, int] = {}
    for column in sectors.sector_columns(panel):
        code = column[len(sectors.PREFIX):].partition("/")[0]
        counts[code] = counts.get(code, 0) + 1
    return [{"code": code, "sectors": count} for code, count in counts.items()]


def targets(panel: pd.DataFrame, section: str, market: str, labels: dict[str, str]) -> list[dict]:
    """Bölümün serileri: [{column, label}]. Sektör: `market` boşsa bütün piyasalar. Makro: `MACRO`'dan tabloda olanlar."""
    if section == "makro":
        return [{"column": f"close:{symbol}", "label": label} for symbol, label in MACRO.items()
                if f"close:{symbol}" in panel.columns]
    if section != "sektor":
        raise ValueError("Bölüm sektor ya da makro olmalı")
    columns = sectors.sector_columns(panel)
    if not columns:
        raise ValueError("Tabloda sektör serisi yok (veriyi yeniden hazırla)")
    if market:
        columns = [column for column in columns if column.startswith(f"{sectors.PREFIX}{market}/")]
        if not columns:
            raise ValueError("Piyasa tabloda yok")
    return [{"column": column, "label": labels.get(column, column[len(sectors.PREFIX):])} for column in columns]


def _compact(entry: dict) -> dict:
    """Cevaba giden satır: pencere dökümü olmadan özet (yüzlerce satırlık tabloda cevap küçük kalsın)."""
    after = entry["after"]
    return {"type": entry["type"], "target": entry["target"], "label": entry["label"], "verdict": entry["verdict"],
            "best": entry["best"], "lasts": entry["lasts"], "size": entry["size"],
            "after": {"verdict": after["verdict"], "best": after["best"], "lasts": after["lasts"], "size": after["size"]}}


def _log(register: trials.Register, source: str, label: str, as_of: str, entries: list[dict]) -> None:
    if any(row.get("family") == stock_view.FAMILY and row.get("source") == source and row.get("label") == label
           and row.get("as_of") == as_of for row in register.all()):
        return
    pvalues = [window["p_raw"] for entry in entries for part in (entry, entry["after"])
               for key, _ in stock_view.MEASURES for window in part[key]]
    if not pvalues:
        return
    kept = [p for p in pvalues if p <= trials.KEPT_P]
    register.add({"family": stock_view.FAMILY, "source": source, "label": label, "as_of": as_of, "screened_p": kept,
                  "screened_more": len(pvalues) - len(kept)})


def table(panel: pd.DataFrame, library: pd.DataFrame, kinds: list[str], series: list[dict], register: trials.Register, *,
          section: str, scope: str) -> dict:
    """Olay türleri × seriler: {events: [{type, title, group, events, found, rows}], insufficient, found, tests,
    tests_after}. `events` verilen tür sırasıyla; `rows` ve `found` belirginler önce, etki büyüklüğüne göre."""
    known = {row["type"]: row for row in events.summary(library)}
    titles = {row["type"]: row for row in events.catalog()}
    measurable, insufficient = [], []
    for kind in dict.fromkeys(kinds):
        row = known.get(kind)
        if row is None or not row["enough"]:
            about = row or titles.get(kind) or {"title": kind, "group": ""}
            insufficient.append({"type": kind, "title": about["title"], "group": about["group"],
                                 "events": row["n"] if row else 0})
        else:
            measurable.append(kind)
    entries = []
    for item in series:
        column = item["column"]
        analog._check_target(panel, column)
        prepared = analog.target_outcomes(panel, column)  # serinin sonuçları her tür için aynı
        for kind in measurable:
            if kind.partition(":")[2] == column[len("close:"):]:
                continue  # serinin kendi sert hareketi
            effect = analog.event_effect(panel, library, kind, column, permutations=0, prepared=prepared)
            windows = [w for w in effect["windows"] if w["n"] >= step.MIN_SAMPLE]
            if not windows:  # olay var ama serinin verisi o günlerde yok
                continue
            entries.append({"type": kind, "target": column, "label": item["label"], "windows": windows,
                            "magnitude": [w for w in effect["magnitude"] if w["n"] >= step.MIN_SAMPLE],
                            "after": {key: [w for w in effect["after"][key] if w["n"] >= step.MIN_SAMPLE]
                                      for key, _ in stock_view.MEASURES}})
    tests, tests_after = stock_view._correct(entries) if entries else (0, 0)
    as_of = panel.index.max().strftime("%Y-%m-%d")
    _log(register, section, f"{section}:{scope or 'hepsi'}:{'+'.join(sorted(measurable))}"[:400], as_of, entries)
    rows = [_compact(entry) for entry in entries]
    found = [row for row in rows if stock_view._clear(row) or stock_view._clear(row["after"])]
    return {"events": [{"type": kind, "title": known[kind]["title"], "group": known[kind]["group"],
                        "events": known[kind]["n"], "found": sum(row["type"] == kind for row in found),
                        "rows": [row for row in rows if row["type"] == kind]} for kind in measurable],
            "insufficient": insufficient, "found": found, "tests": tests, "tests_after": tests_after,
            "proxy_notes": sorted({events.proxy_note(kind) for kind in [*measurable, *(r["type"] for r in insufficient)]} - {""})}


def run(panel: pd.DataFrame, *, labels: dict[str, str], register: trials.Register, section: str, market: str = "",
        event: str = "", situation: Callable[[str, str], dict] | None = None) -> dict:
    """Bölüm cevabı. `event` verilirse sadece o tür ölçülür (`mode` = "olay", haber taranmaz); verilmezse güncel
    olaylar (`mode` = "guncel"): ölçülen son olaylar + `situation` verilirse haber taramasından çıkan türler
    (`situation(hedef, etiket)` → `situation.run` / `headlines.run` biçimi; `SearchFailed` atarsa ölçülenlerle
    devam edilir). `news`: taranan haber satırları ve her birinin tablodaki durumu."""
    from vela.causal import ask as ask_module  # döngüsel içe aktarma olmasın (ask → stock_view; burada sadece hata sınıfı)

    if section not in SECTIONS:
        raise ValueError("Bölüm sektor ya da makro olmalı")
    series = targets(panel, section, market, labels)
    if not series:
        raise ValueError("Tabloda bu bölümün serilerinden hiçbiri yok (veriyi yeniden hazırla)")
    library = events.library(panel)
    catalog = {row["type"]: row for row in events.catalog()}
    as_of = panel.index.max()
    sit, items, skipped = None, [], []
    if event:
        if event not in catalog:
            raise ValueError("Olay türü listede yok")
        kinds = [event]
    else:
        if situation is not None:
            try:
                sit = situation(SCAN_TARGET, SCAN_LABEL)
            except ask_module.SearchFailed as error:
                sit = {"search": {"status": "hata", "message": str(error)}}
            items = list(sit.get("inferred") or [])
        measured = events.recent(library, as_of=as_of, days=situation_module.WINDOW_DAYS)
        wanted = list(dict.fromkeys([*(item["type"] for item in items if item.get("type") in catalog),
                                     *(row["type"] for row in measured)]))
        kinds, rest = wanted[:MAX_TYPES], wanted[MAX_TYPES:]
        skipped = [{"type": kind, "title": catalog.get(kind, {}).get("title", kind)} for kind in rest]
    result = table(panel, library, kinds, series, register, section=section, scope=market)
    measured_kinds = {entry["type"]: entry for entry in result["events"]}
    few = {row["type"] for row in result["insufficient"]}
    news = []
    for item in items:
        kind = str(item.get("type"))
        status = ("ölçüldü" if kind in measured_kinds else "örnek az" if kind in few
                  else "listede yok" if kind not in catalog else "ölçülmedi")
        news.append({"type": kind, "title": item.get("title") or catalog.get(kind, {}).get("title", kind),
                     "summary": item.get("summary"), "date": str(item.get("date") or "")[:10], "source": item.get("source"),
                     "url": item.get("url"), "basis": item.get("basis"), "basis_why": item.get("basis_why"),
                     "basis_error": item.get("basis_error"), "inferred": True, "status": status,
                     "found": measured_kinds[kind]["found"] if kind in measured_kinds else 0})
    result.update(section=section, scope=market, mode="olay" if event else "guncel", as_of=as_of.strftime("%Y-%m-%d"),
                  targets=series, skipped=skipped, max_types=MAX_TYPES, news=news, note=NOTE, size_note=stock_view.SIZE_NOTE,
                  after_note=stock_view.AFTER_NOTE,
                  situation=None if sit is None else {key: value for key, value in sit.items()
                                                      if key not in ("measured", "inferred")})
    return result
