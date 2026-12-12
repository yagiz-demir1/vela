"""Tek soru kutusu (G-424, olay tabanlı nedensellik 5. parça, Yağız 12.12).

Kullanıcı tarih, gecikme ya da zincir seçmez; soruyu yazar. Üç kip vardır:

- **olay**: "TCMB faiz artırırsa THYAO ne olur?" → sorudaki olay türleri (en çok `MAX_EVENTS`) hedefe karşı ölçülür
  (`analog.event_effect`). Geçmişte hiç görülmemiş ya da 30'dan az örneği olan tür ölçülmez, öyle etiketlenir.
- **hisse**: "THYAO'yu ne etkiler?" ya da sadece "THYAO" → hisse görünümü (`stock_view.view`).
- **durum**: "Şu anki durum GARAN'ı nasıl etkiler?" → son `WINDOW_DAYS` günün ölçülen olayları ve (arama istenmişse)
  haberlerden çıkarılan olay türleri, her biri hedefteki geçmiş etkisiyle (hisse görünümünün birlikte düzeltilmiş
  satırları); ayrıca bugüne benzeyen geçmiş günler ve o yöntemin geçmiş karnesi (`analog.similar`).

Yapay zekanın işi sadece **soruyu çözmektir**: kipi ve sabit katalogdaki olay kodlarını seçer (JSON şeması, kod
listesi dışına çıkamaz). Hiçbir sayı modelden gelmez; model sonuç görmez, cevap metni yazmaz. Model yoksa ya da hata
verirse kural tabanlı çözüm kullanılır (durum kelimeleri → durum, yoksa hisse görünümü) ve bu açıkça söylenir.

Hedef, soruda kodu BÜYÜK HARFLE ya da tam adıyla geçen seridir (`question.mentioned_stocks` kuralı) ya da ekranda
seçilen hedeftir. Birden çok seri anılmışsa model sadece onların arasından seçebilir; seçmezse son anılan hisse.

Ölçülen her olay sorusu deneme kaydına `stock_view.FAMILY` ailesiyle yazılır (soru + tablo günü başına bir kez).

Belirgin çıkan her cevap (olay kipinde olayın en güçlü penceresi; hisse ve durum kiplerinde görünümün belirgin
satırları) ileri test kaydına da yazılır (G-425, `forward.EventLog`): sonraki olaylarla kendiliğinden sınanır.
"""

from __future__ import annotations

import inspect
import json
import re
from collections.abc import Callable

import pandas as pd

from vela.causal import analog, events, forward, propose, question, situation as situation_module, step, stock_view, trials

MAX_EVENTS = 3
SOURCE = "soru"
WINDOW_DAYS = situation_module.WINDOW_DAYS
MODES = ("olay", "hisse", "durum")
NO_SEARCH = "kapalı"
# Hedefin adı çıkınca geriye sadece bunlar kalıyorsa soru "bunu ne etkiler"dir: model çağrılmaz.
FILLER = frozenset("ne neler neyi neyden nelerden neye etkiler etkiliyor etkilenir etkileniyor etkileyen etkileyenler "
                   "sey seyler her hangi olaylar olay hissesi hissesini hisse endeksi endeksini icin nelerdir nedir "
                   "bagli baglidir".split())
NOW_WORDS = ("su an", "simdi", "guncel", "bugun", "son durum", "son haber", "konjonktur", "gundem")
SUFFIXES = (" endeksi", " (vadeli)")
# Gündelik adlar (etikette geçmeyenler). Sadece ayrı kelime olarak sayılır ("altında" altın değildir).
ALIASES = {"close:USDTRY=X": ("dolar", "dolar/tl"), "close:EURTRY=X": ("euro", "euro/tl"), "close:GC=F": ("altın",),
           "close:BZ=F": ("petrol", "brent"), "close:XU100.IS": ("bist 100", "borsa istanbul", "bist"),
           "close:^GSPC": ("s&p 500", "s&p"), "close:^NDX": ("nasdaq",)}
NO_TARGET = ("Soruda hedef bulunamadı: hisse kodunu büyük harfle (THYAO) ya da şirketin tam adını yaz, ya da "
             "listeden bir hedef seç.")
PROMPT = """Kullanıcı bir piyasa sorusu sordu. Görevin soruyu SADECE sınıflamak; cevap verme, sonuç tahmin etme.

Soru: {question}

1. "mode" seç:
   - "olay": soru belli bir olayın etkisini soruyor (ör. "faiz artarsa", "petrol düşerse", "enflasyon yükselirse").
   - "durum": soru şu anki durumu, güncel haberleri ya da konjonktürü soruyor.
   - "hisse": soru hedefi genel olarak neyin etkilediğini soruyor, belli bir olay ya da güncel durum yok.
2. "events": mode "olay" ise sorudaki olaylara karşılık gelen kodlar (en çok {limit}), sadece aşağıdaki listeden.
   Uygun kod yoksa boş liste. Diğer kiplerde boş liste.
{target_rule}
Olay kodları:
{codes}

Cevabın sadece JSON olsun: {{"mode": "...", "events": ["..."]{target_field}}}
"""


class SearchFailed(Exception):
    """Haber araması yapılamadı (anahtar yok, kota, ağ): ölçülen olaylar yine gösterilir, mesaj cevaba yazılır."""


def _spans(text: str, names: list[str], *, fold: bool) -> list[tuple[int, int]]:
    haystack = question._fold(text) if fold else text
    spans = []
    for name in names:
        needle = question._fold(name) if fold else name
        found = re.search(rf"(?<![\w]){re.escape(needle)}(?![\w])", haystack)
        if found:
            spans.append(found.span())
    return spans


def _mentions(panel: pd.DataFrame, text: str, symbols: pd.DataFrame | None,
              labels: dict[str, str]) -> list[tuple[int, int, str]]:
    """Soruda anılan fiyat serileri: (başlangıç, bitiş, sütun), anılma sırasıyla. Türkçe katlama harf sayısını
    değiştirmediği için konumlar özgün metinle aynıdır."""
    if not text:
        return []
    found = []
    stocks = propose.stock_columns(symbols) if symbols is not None else set()
    by_symbol = ({f"close:{row.symbol}": row for row in symbols.itertuples(index=False)} if symbols is not None else {})
    for column in question.mentioned_stocks(text, symbols):
        if column not in panel.columns:
            continue
        row = by_symbol[column]
        name = getattr(row, "name", None)
        spans = _spans(text, [question._root(row.symbol)], fold=False)
        if not spans and isinstance(name, str):
            spans = _spans(text, [name.strip()], fold=True)
        found.extend((start, end, column) for start, end in spans[:1])
    for column, label in labels.items():
        if not column.startswith("close:") or column in stocks or column not in panel.columns:
            continue
        names = {label, *ALIASES.get(column, ())}
        for suffix in SUFFIXES:
            if label.endswith(suffix):
                names.add(label[:-len(suffix)])
        spans = _spans(text, [name for name in names if len(name.strip()) >= 3], fold=True)
        if spans:
            found.append((*max(spans, key=lambda span: span[1] - span[0]), column))
    return sorted(found)


def mentioned(panel: pd.DataFrame, text: str, symbols: pd.DataFrame | None, labels: dict[str, str]) -> list[str]:
    """Soruda anılan ve tabloda bulunan fiyat serileri, anılma sırasıyla (her biri bir kez)."""
    columns = []
    for _, _, column in _mentions(panel, text, symbols, labels):
        if column not in columns:
            columns.append(column)
    return columns


def _leftover(text: str, spans: list[tuple[int, int]]) -> set[str]:
    """Anılan seri adları çıkınca kalan kelimeler (katlanmış; ek olarak yazılan 'yu, 'nin gibi parçalar atılır)."""
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    text = re.sub(r"['’]\w+", " ", text)
    return set(re.findall(r"\w+", question._fold(text)))


def _is_now(text: str) -> bool:
    folded = question._fold(text)
    return any(re.search(rf"(?<![\w]){re.escape(word)}", folded) for word in NOW_WORDS)


def build_prompt(text: str, catalog: list[dict], candidates: list[tuple[str, str]]) -> str:
    codes = "\n".join(f"- {row['type']}: {row['title']}" for row in catalog)
    target_rule, target_field = "", ""
    if len(candidates) > 1:
        listed = "; ".join(f"{column} ({label})" for column, label in candidates)
        target_rule = (f"3. \"target\": soruda birden çok seri geçiyor. Etkisi SORULAN (sonuç olan) seriyi seç, sadece "
                       f"şunlardan: {listed}\n")
        target_field = ', "target": "..."'
    return PROMPT.format(question=text, limit=MAX_EVENTS, codes=codes, target_rule=target_rule,
                         target_field=target_field)


def schema(codes: list[str], candidates: list[str]) -> dict:
    properties = {"mode": {"type": "string", "enum": list(MODES)},
                  "events": {"type": "array", "items": {"type": "string", "enum": list(codes)}}}
    if len(candidates) > 1:
        properties["target"] = {"type": "string", "enum": list(candidates)}
    return {"type": "object", "properties": properties, "required": ["mode", "events"]}


def _call(ask: Callable[..., str], prompt: str, answer_schema: dict) -> str:
    try:
        accepts = "schema" in inspect.signature(ask).parameters
    except (TypeError, ValueError):
        accepts = False
    return ask(prompt, schema=answer_schema) if accepts else ask(prompt)


def _parse(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("cevap JSON değil")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("cevap bir nesne değil")
    return data


def interpret(panel: pd.DataFrame, text: str, *, symbols: pd.DataFrame | None, labels: dict[str, str],
              ask: Callable[..., str] | None = None, target: str | None = None) -> dict:
    """Soruyu çözer: {mode, target, events (kodlar), by ("yz" | "kural"), dropped, note}. Hedef yoksa ValueError."""
    mentions = _mentions(panel, text, symbols, labels)
    names = mentioned(panel, text, symbols, labels)
    if target is not None:
        analog._check_target(panel, target)
    elif not names:
        raise ValueError(NO_TARGET)
    stocks = propose.stock_columns(symbols) if symbols is not None else set()
    by_rule = target or next((c for c in reversed(names) if c in stocks), None) or names[-1]
    solved = {"mode": "durum" if _is_now(text) else "hisse", "target": by_rule, "events": [], "by": "kural",
              "dropped": 0, "note": ""}
    if not _leftover(text, [(start, end) for start, end, _ in mentions]) - FILLER:
        return solved  # sadece hedefin adı: "bunu ne etkiler"
    if ask is None:
        return solved
    catalog = events.catalog()
    codes = [row["type"] for row in catalog]
    candidates = [] if target is not None else names
    try:
        data = _parse(_call(ask, build_prompt(text, catalog, [(c, labels.get(c, c)) for c in candidates]),
                            schema(codes, candidates)))
    except Exception as error:  # kota, ağ, bozuk cevap: kural tabanlı çözüm kullanılır ve söylenir
        solved["note"] = f"Yapay zeka soruyu çözemedi ({error}); kural tabanlı çözüm kullanıldı."
        return solved
    chosen = data.get("target")
    if target is None and isinstance(chosen, str) and chosen in candidates:
        solved["target"] = chosen
    own = solved["target"][len("close:"):]
    raw = data.get("events") if isinstance(data.get("events"), list) else []
    valid = []
    for code in raw:
        if isinstance(code, str) and code in codes and code not in valid and code.partition(":")[2] != own:
            valid.append(code)
    solved.update(by="yz", events=valid[:MAX_EVENTS], dropped=len(raw) - len(valid[:MAX_EVENTS]))
    mode = data.get("mode") if data.get("mode") in MODES else ("olay" if valid else "hisse")
    if mode == "olay" and not valid:
        mode = "hisse"
        solved["note"] = "Soruda ölçülebilir bir olay türü bulunamadı; hedefi etkileyen bütün olaylar gösteriliyor."
    if mode != "olay":
        solved["events"] = []
    solved["mode"] = mode
    return solved


def _verdict(windows: list[dict]) -> tuple[str, dict | None, int]:
    """Olayın genel hükmü, en güçlü penceresi ve kalıcılığı (aynı yönün hâlâ belirgin olduğu en uzun pencere)."""
    measured = [w for w in windows if w["verdict"] != "yetersiz"]
    if not measured:
        return "yetersiz", None, 0
    significant = [w for w in measured if w["verdict"] != "fark yok"]
    if not significant:
        return "fark yok", min(measured, key=lambda w: w["p_raw"]), 0
    best = min(significant, key=lambda w: (w["p_adjusted"], w["days"]))
    return best["verdict"], best, max(w["days"] for w in significant if w["verdict"] == best["verdict"])


def _measured(windows: list[dict], magnitude: list[dict]) -> dict:
    """Bir bölümün (tepki ya da sonraki günler) iki ölçüsü: yön (`verdict`, `best`, `lasts`) ve büyüklük (`size`)."""
    keys = ("verdict", "best", "lasts")
    return {"windows": windows, "magnitude": magnitude, **dict(zip(keys, _verdict(windows), strict=True)),
            "size": dict(zip(keys, _verdict(magnitude), strict=True))}


def _effects(panel: pd.DataFrame, library: pd.DataFrame, kinds: list[str], target: str) -> list[dict]:
    counts = {row["type"]: row["n"] for row in events.summary(library)}
    titles = {row["type"]: row for row in events.catalog()}
    rows = []
    for kind in kinds:
        row = {"type": kind, "title": titles[kind]["title"], "group": titles[kind]["group"],
               "events": int(counts.get(kind, 0)), **_measured([], []),  # yön ve büyüklük (G-471)
               "after": _measured([], []),  # G-472: aynı ölçüler, olay günü ve ertesi gün bittikten sonra
               # G-427: geçmiş örnekleri vekil ölçüden gelen tür bunu söyler (örnek yoksa söylenecek geçmiş de yok)
               "note": events.proxy_note(kind) if kind in counts else ""}
        if kind not in counts:
            row["history"] = "yok"
        elif counts[kind] < step.MIN_SAMPLE:
            row["history"] = "az"
        else:
            row["history"] = "var"
            effect = analog.event_effect(panel, library, kind, target)
            row.update(_measured(effect["windows"], effect["magnitude"]))
            row["after"] = _measured(effect["after"]["windows"], effect["after"]["magnitude"])
        rows.append(row)
    return rows


def _log(register: trials.Register, target: str, as_of: str, effects: list[dict]) -> None:
    for effect in effects:
        after = effect["after"]
        pvalues = [w["p_raw"] for w in [*effect["windows"], *effect["magnitude"], *after["windows"], *after["magnitude"]]
                   if w["verdict"] != "yetersiz"]
        label = f"{effect['type']} → {target}"
        if not pvalues or any(row.get("source") == SOURCE and row.get("label") == label and row.get("as_of") == as_of
                              for row in register.all()):
            continue
        kept = [p for p in pvalues if p <= trials.KEPT_P]
        register.add({"family": stock_view.FAMILY, "source": SOURCE, "label": label, "as_of": as_of,
                      "screened_p": kept, "screened_more": len(pvalues) - len(kept)})


def _current(sit: dict, view: dict, target: str) -> list[dict]:
    """Güncel olaylar (ölçülen: tür başına en yenisi; haberden çıkarılan: hepsi), hedefteki geçmiş etkileriyle."""
    direct = {entry["type"]: entry for entry in view["direct"]}
    few = {entry["type"]: entry for entry in view["insufficient"]}
    titles = {row["type"]: row["title"] for row in events.catalog()}
    own = target[len("close:"):]
    rows, seen = [], set()
    items = [dict(item, inferred=False) for item in sit.get("measured") or []]
    items += [dict(item, inferred=True) for item in sit.get("inferred") or []]
    for item in items:
        kind = str(item.get("type"))
        if kind.partition(":")[2] == own or (not item["inferred"] and kind in seen):
            continue
        seen.add(kind)
        row = {"type": kind, "title": item.get("title") or titles.get(kind, kind), "date": str(item.get("date"))[:10],
               "inferred": item["inferred"], "summary": item.get("summary"), "source": item.get("source"),
               "url": item.get("url"),  # G-477: RSS başlığının bağlantısı (Google aramasında yok)
               "basis": item.get("basis"), "basis_why": item.get("basis_why"),  # G-478: sayfa okundu mu
               "basis_error": item.get("basis_error"),
               "effect": None, "events": 0, "status": "geçmiş yok"}
        if kind in direct:
            entry = direct[kind]
            row.update(status="ölçüldü", events=entry["events"],
                       effect={"verdict": entry["verdict"], "best": entry["best"], "lasts": entry["lasts"],
                               "size": entry["size"],
                               "after": {key: entry["after"][key] for key in ("verdict", "best", "lasts", "size")}})
        elif kind in few:
            row.update(status="örnek az", events=few[kind]["events"])
        rows.append(row)
    return rows


def _claims(entries: list[dict], target: str, source: str) -> list[dict]:
    """Belirgin satırların ileri test tahminleri: olay türü, hedef, en güçlü pencere, hüküm ve o günkü oranlar.
    Yön ("yukari" / "asagi") ve büyüklük ("buyuk" / "kucuk"; `measure` = "buyukluk", G-471) ayrı tahminlerdir;
    sonraki günlerin (G-472) yön ve büyüklüğü de öyle (`measure` = "yon_sonra" / "buyukluk_sonra").
    `p_up` tahmin edilen oranı taşır (yönde yükselme, büyüklükte büyük hareket sıklığı)."""
    claims = []
    for entry in entries:
        common = {"type": entry["type"], "target": target, "title": entry["title"], "source": source}
        for part, direction, size_measure in ((entry, forward.DIRECTION, forward.SIZE),
                                              (entry.get("after") or {}, forward.DIRECTION_AFTER, forward.SIZE_AFTER)):
            if part.get("verdict") in ("yukari", "asagi") and part.get("best"):
                best = part["best"]
                claims.append({**common, "measure": direction, "days": best["days"], "direction": part["verdict"],
                               "p_up": best["p_up"], "base_rate": best["base_rate"], "n": best["n"]})
            size = part.get("size") or {}
            if size.get("verdict") in ("buyuk", "kucuk") and size.get("best"):
                best = size["best"]
                claims.append({**common, "measure": size_measure, "days": best["days"], "direction": size["verdict"],
                               "p_up": best["rate"], "base_rate": best["base_rate"], "n": best["n"]})
    return claims


def answer(panel: pd.DataFrame, text: str, *, symbols: pd.DataFrame | None, labels: dict[str, str],
           register: trials.Register, ask: Callable[..., str] | None = None, target: str | None = None,
           situation: Callable[[str, str], dict] | None = None, event_log: forward.EventLog | None = None,
           now: pd.Timestamp | None = None, mode: str | None = None) -> dict:
    """Soruyu çözer ve motorla cevaplar. `mode` verilirse (G-479: arayüzdeki Hisse bölümü) soru çözülmez, model
    çağrılmaz: kip ve `target` seçimden gelir (`understood.by` = "secim"; olay kipinde tür sorudan anlaşılamayacağı
    için sadece "hisse" ve "durum" seçilebilir). `situation(hedef, etiket)` verilirse durum kipinde haber araması yapılır
    (`situation.run` sonucu döner; yapılamazsa `SearchFailed` atar); verilmezse sadece ölçülen olaylar kullanılır.
    `event_log` verilirse belirgin cevaplar ileri teste yazılır (`tracked`: yeni yazılan ve toplam; başlangıç `now`'dan
    sonraki ilk iş günü)."""
    if mode is not None:
        if mode not in ("hisse", "durum"):
            raise ValueError("Seçilebilen kip hisse ya da durum olmalı")
        if not target:
            raise ValueError("Kip seçilince hedef de seçilmeli")
        analog._check_target(panel, target)
        solved = {"mode": mode, "target": target, "events": [], "by": "secim", "dropped": 0, "note": ""}
    else:
        solved = interpret(panel, text, symbols=symbols, labels=labels, ask=ask, target=target)
    target, mode = solved["target"], solved["mode"]
    label = labels.get(target, target)
    library = events.library(panel)
    as_of = panel.index.max()
    titles = {row["type"]: row["title"] for row in events.catalog()}
    result = {"question": text, "mode": mode, "target": target, "label": label, "as_of": as_of.strftime("%Y-%m-%d"),
              "understood": {"by": solved["by"], "dropped": solved["dropped"], "note": solved["note"],
                             "events": [{"type": kind, "title": titles[kind]} for kind in solved["events"]]}}
    if mode == "olay":
        result["effects"] = _effects(panel, library, solved["events"], target)
        result["size_note"] = stock_view.SIZE_NOTE  # G-471: "büyük hareket"in tanımı ve uyarısı
        result["after_note"] = stock_view.AFTER_NOTE  # G-472: "sonraki günler" penceresinin tanımı
        _log(register, target, result["as_of"], result["effects"])
        if event_log is not None:
            result["tracked"] = forward.log_claims(event_log, _claims(result["effects"], target, SOURCE), now)
        return result
    result["view"] = stock_view.view(panel, library, target, register)
    if event_log is not None:
        result["tracked"] = forward.log_claims(event_log, _claims(result["view"]["direct"], target, stock_view.SOURCE), now)
    if mode == "hisse":
        return result
    quiet = {"measured": events.recent(library, as_of=as_of, days=WINDOW_DAYS), "inferred": [], "sources": [],
             "queries": [], "search": {"status": NO_SEARCH}}
    if situation is None:
        sit = quiet
    else:
        try:
            sit = situation(target, label)
        except SearchFailed as error:
            sit = dict(quiet, search={"status": "hata", "message": str(error)})
    result["current"] = _current(sit, result["view"], target)
    result["situation"] = {key: value for key, value in sit.items() if key != "measured"}
    try:
        result["similar"] = analog.similar(panel, target)
    except ValueError as error:  # hedefin geçmişi kısa
        result["similar"] = None
        result["similar_note"] = str(error)
    return result
