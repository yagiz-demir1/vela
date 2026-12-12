"""Sade zincir (G-371, Yağız 11.12): kullanıcı sadece nedeni (istersen hedefi) verir; gerisini motor ve Gemini seçer.

- **Motor:** yön, gecikme ve ara adımları bulma döneminde (2000–2017) koşullu taramayla seçer (`search.search`,
  `conditional=True`); her taranan aday "derin" ailesinde deneme sayılır, doğrulama finalistler arasında düzeltilir.
- **Gemini (isteğe bağlı):** nedenle (ve hedefle) ekonomik bağı olabilecek en çok `MAX_SUGGESTED` seri önerir; sadece
  onlar taranır. Modele hiçbir ölçüm gösterilmez (sadece seri listesi): seçim veriden bağımsızdır, bu yüzden aday
  sayısını azaltmak şans düzeltmesini haklı olarak hafifletir. Model hata verirse ya da 2 adıma yetecek seri
  önermezse bütün havuz taranır ve notta yazar.
- Hedef hisse olabilir (kullanıcı açıkça seçti); ara adımlar hisse olamaz.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable

import pandas as pd

from vela.causal import propose, search, sectors, trials

FAMILY = "derin"
SOURCE = "oto"
LAGS = [(1, 1), (1, 3), (1, 5), (1, 10)]
DEPTH, BEAM, KEEP = 3, 3, 5
MAX_SUGGESTED = 12
SUGGEST_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "column": {"type": "string"}, "reason": {"type": "string"}}, "required": ["column", "reason"]}}
ORDER = {"destekleniyor": 0, "belirsiz": 1, "desteklenmiyor": 2, "ters": 3}
NOTE = ("Yönü, gecikmeyi ve ara adımları motor 2000–2017 verisinde seçti; taranan her aday deneme sayıldı ve sonuç "
        "2018 sonrasında, bütün arama finalistleriyle birlikte düzeltilerek doğrulandı. Öngörü gücü nedensellik değildir.")


def _way(cause: dict) -> str:
    """Nedenin sözle anlatımı (G-476): fiyat serisinde sert hareket, faizde artırım / indirim, takvim olayında olay
    günü, diğer dış serilerde (aylık makro) yeni değerin yönü."""
    if cause["direction"] not in ("down", "up"):
        raise ValueError("direction 'up' ya da 'down' olmalı")
    column, down = cause["column"], cause["direction"] == "down"
    if column.startswith("olay:"):
        return "olay günü"
    if column.startswith("faiz:"):
        return "indirimi" if down else "artırımı"
    if column.startswith("close:"):
        return "sert düşüşü" if down else "sert yükselişi"
    return "düşüşü (yeni açıklanan değer)" if down else "yükselişi (yeni açıklanan değer)"


def build_prompt(cause: dict, target: str | None, guide: propose.Guide) -> str:
    columns = "\n".join(f"{title}:\n" + "\n".join(f"- {c} ({desc})" for c, desc in items)
                        for title, items in guide.items())
    goal = (f"Bu hareketin {target} serisine hangi ARA SERİLER üzerinden ulaşabileceğini" if target
            else "Bu hareketin ilk önce ve ardından hangi SERİLERİ etkileyebileceğini")
    way = _way(cause)
    return f"""Sen bir makroekonomi ve piyasa araştırmacısısın. Neden: {cause["column"]} serisinin {way}.
{goal} düşünüyorsun. Bir istatistik motoru sadece senin önerdiğin serileri tarayıp zincir kuracak; bu yüzden ekonomik
mekanizması olan serileri seç, geçmişte gördüğün fiyat hareketlerini ezberden yazma ve sonuç tahmin etme. En çok
{MAX_SUGGESTED} seri öner; nedeni ve hedefi önerme.

Cevap biçimi: JSON liste, her eleman {{"column": "<listeden sütun>", "reason": "<tek cümle Türkçe gerekçe>"}}.

Kullanılabilir sütunlar:
{columns}
"""


def suggest(cause: dict, target: str | None, guide: propose.Guide, ask: Callable[..., str]) -> tuple[list[dict], list[dict]]:
    """Gemini'den aday seriler. Döner: (geçerli [{column, reason}], reddedilenler [{item, reason}])."""
    allowed = propose._names(guide)
    try:
        accepts = "schema" in inspect.signature(ask).parameters
    except (TypeError, ValueError):
        accepts = False
    prompt = build_prompt(cause, target, guide)
    text = ask(prompt, schema=SUGGEST_SCHEMA) if accepts else ask(prompt)
    items = []
    for block in propose._blocks(text):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items.extend(data if isinstance(data, list) else [data])
    proposed, rejected = [], []
    for item in items:
        column = item.get("column") if isinstance(item, dict) else None
        reason = str(item.get("reason") or "").strip() if isinstance(item, dict) else ""
        if not isinstance(column, str) or column not in allowed:
            rejected.append({"item": item, "reason": "listede olmayan sütun"})
        elif not reason:
            rejected.append({"item": item, "reason": "gerekçe yok"})
        elif column in {p["column"] for p in proposed} or len(proposed) >= MAX_SUGGESTED:
            rejected.append({"item": item, "reason": "tekrar ya da fazla öneri"})
        else:
            proposed.append({"column": column, "reason": reason[:300]})
    return proposed, rejected


def auto_chain(panel: pd.DataFrame, cause: dict, symbols: pd.DataFrame | None, register: trials.Register, *,
               target: str | None = None, ask: Callable[..., str] | None = None, lags=None, depth: int = DEPTH,
               market_by_exchange: dict[str, str] | None = None) -> dict:
    """Nedenden (hedefe) en iyi zincirler. Döner: {"chains", "screened", "suggested", "rejected", "note", …}."""
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    stocks = propose.stock_columns(symbols) if symbols is not None else set()
    cause = propose.normalize_cause(cause, set(panel.columns))  # neden hisse olabilir: kullanıcı açıkça seçti
    lags = [tuple(lag) for lag in (lags or LAGS)]
    items = search.pool(panel, symbols, lags=lags, market_by_exchange=market_by_exchange)
    notes, suggested, rejected = [], [], []
    if ask is not None:
        guide = {title: [(c, d) for c, d in columns if c not in (cause["column"], target) and not c.startswith("olay:")]
                 for title, columns in propose.allowed_columns(panel, symbols).items()}
        guide = {title: columns for title, columns in guide.items() if columns}
        try:
            suggested, rejected = suggest(cause, target, guide, ask)
        except Exception as error:  # kota, ağ: arama modelsiz devam eder
            notes.append(f"Gemini aday öneremedi ({error}); bütün havuz tarandı.")
        else:
            chosen = {item["column"] for item in suggested}
            if len(chosen) >= (1 if target else 2):
                items = [item for item in items if item["column"] in chosen]
                notes.append(f"Gemini {len(chosen)} seri önerdi; sadece onlar tarandı (model hiçbir ölçüm görmedi).")
            else:
                suggested = []
                notes.append("Gemini zincire yetecek kadar seri önermedi; bütün havuz tarandı.")
    result = search.search(panel, cause, None, register=register, depth=depth, beam=BEAM, keep=KEEP, lags=lags,
                           candidates=items, family=FAMILY, source=SOURCE, conditional=True, target=target,
                           label="sade zincir")
    chains = sorted(result["chains"], key=lambda c: (ORDER.get(c["verdict"], 9),
                                                     c["discovery"]["direct"]["p_analytic"] or 1.0))
    if not chains:
        notes.append("Hedefe ulaşan anlamlı zincir bulunamadı." if target else "Anlamlı zincir bulunamadı.")
    stock_note = [] if target not in stocks else ["Hedef bir hisse: tek hissede sonuç sektöre göre daha oynaktır."]
    return {"cause": cause, "target": target, "chains": chains, "screened": result["screened"],
            "family": trials.family_size(register, FAMILY), "suggested": suggested, "rejected": rejected,
            "note": " ".join(notes + stock_note + [NOTE])}
