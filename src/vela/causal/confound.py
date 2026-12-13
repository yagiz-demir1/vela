"""Ortak neden (karıştırıcı) kontrolü (G-173, Yağız 11.12, yapay zeka 4. madde).

Soru: "A olduktan sonra B, sonra C oldu" bağını, aslında hepsini aynı anda etkileyen üçüncü bir şey (Z: küresel risk
iştahı, dolar endeksi, ABD faizi…) mi üretiyor? Kontrol:
1. Z'nin **sert günü**: kendi son bir yılının |getiri| en uç %10'u (eşik sadece geçmişten; `olay:` sütununda bayrağın
   kendisi). X olayı o gün ya da bir önceki işlem günü Z sert hareket ettiyse "Z'li olay" sayılır.
2. Zincirin doğrudan yolu (`chain.run_chain`, `exclude`) iki ayrı olay kümesinde ölçülür: Z'siz ("temiz") olaylar ve
   Z'li olaylar. Taban oran aynı kalır.
3. Hüküm (her Z için; Bonferroni: α / (Z sayısı + 1), "hepsi birlikte" de bir test sayılır):
   - temiz olay < 30 → `yetersiz`;
   - temiz olaylarda yolun tabana göre farkı (lift) asıl farkın en az yarısı → `ilişki sürüyor` (sadece örnek azaldı
     diye "ortak neden" denmez: p değil, farkın büyüklüğü karşılaştırılır);
   - fark yarıdan çok düştü **ve** Z'li olaylarda yol temizlerdekinden anlamlı sık (tek yönlü Fisher, p < α / (k+1))
     → `ortak neden olabilir`; düştü ama Fisher anlamlı değil → `belirsiz`.
   Genel hüküm adaylardan gelir; "hepsi birlikte" satırı ayrıca gösterilir.
4. Zincirin bu dönemde olayı 30'dan azsa `yetersiz`; fark ≤ 0 ya da p ≥ α ise `zincir anlamlı değil`.

Bu bir **deneme değildir**: tarif değişmez, kayda girmez, FDR ailesini büyütmez; aynı zincirin sağlamlık kontrolüdür.
Gemini aday Z önerebilir (`propose_confounders`): model sadece zinciri ve mekanizmayı görür, hiçbir sonucu görmez;
öneri listedeki sütunlarla sınırlıdır ve en çok `MAX_PROPOSED` tanedir. Kontrolün kendisini motor yapar. Varsayılan
adaylar yapay zekasız gelir (`DEFAULTS`). Ortak neden çıkarılınca bağın sürmesi nedenselliği kanıtlamaz; sadece bu
adayların açıklamadığını gösterir.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from vela.causal import chain, propose, sharp

TAIL = 0.10
WINDOW = 252
ALPHA = 0.05
MIN_SAMPLE = 30
MAX_PROPOSED = 3
# Yapay zekasız varsayılan adaylar: küresel risk iştahı, oynaklık, dolar, ABD faizi (tabloda olanlar).
DEFAULTS = ("close:^GSPC", "close:^VIX", "close:DX-Y.NYB", "close:^TNX")
MAX_CONFOUNDERS = len(DEFAULTS) + MAX_PROPOSED
KEEP = 0.5  # temiz olaylarda farkın en az bu kadarı kalırsa ilişki sürüyor
CONFOUNDER_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "column": {"type": "string"}, "reason": {"type": "string"}}, "required": ["column", "reason"]}}
NOTE = ("Ortak neden kontrolü: adayın sert hareket ettiği gün (ya da bir önceki gün) başlayan olaylar çıkarılıp yol "
        "yeniden ölçüldü. Bu yeni bir deneme değildir. Bağın sürmesi nedenselliği kanıtlamaz; sadece bu adayların "
        "açıklamadığını gösterir.")


def flags(panel: pd.DataFrame, column: str, *, tail: float = TAIL, window: int = WINDOW) -> pd.Series:
    """Z'nin sert günü ya da ertesi işlem günü (True). Eşik sadece geçmişten; o gün kapanışta bilinir."""
    if column.startswith("olay:"):
        hit = panel[column].fillna(0) > 0.5
    else:
        size = sharp._returns(panel, column).abs()
        past = size.dropna()
        threshold = past.rolling(window, min_periods=window).quantile(1 - tail).shift(1).reindex(size.index)
        hit = (size > threshold) & (size > 0) & threshold.notna()  # seyrek değişen seride eşik 0: her gün sayılmaz
    return (hit | hit.shift(1, fill_value=False)).rename(column)


def chain_columns(spec: dict) -> set[str]:
    columns = {spec["cause"]["column"]}
    for item in spec.get("steps") or []:
        columns.add(item["column"])
        if item.get("market"):
            columns.add(item["market"])
    return columns


def default_confounders(panel: pd.DataFrame, spec: dict) -> list[str]:
    used = chain_columns(spec)
    return [c for c in DEFAULTS if c in panel.columns and c not in used]


def _ok(direct: dict, alpha: float) -> bool:
    lift, p = direct.get("lift"), direct.get("p_analytic")
    return lift is not None and p is not None and lift == lift and p == p and lift > 0 and p < alpha


def _brief(direct: dict) -> dict:
    return {k: direct.get(k) for k in ("n", "hits", "p_chain", "base_rate", "lift", "p_analytic", "ci")}


def _events(panel: pd.DataFrame, spec: dict, period, mask: pd.Series | None = None) -> int:
    """Ham X olay günü sayısı (seyreltmeden önce); `mask` verilirse onlardan Z'li olanlar."""
    first = chain.within(chain._cause_event(panel, spec["cause"]), period)
    hit = first > 0.5
    if mask is not None:
        hit &= mask.reindex(first.index).fillna(False).astype(bool)
    return int(hit.sum())


def _measure(panel, spec, period, mask, original: dict, alpha: float, raw_total: int) -> dict:
    clean = chain.run_chain(panel, spec, period=period, exclude=mask, permutations=0)["direct"]
    tainted = chain.run_chain(panel, spec, period=period, exclude=~mask, permutations=0)["direct"]
    fisher = sharp._fisher_greater(tainted["hits"], tainted["n"], clean["hits"], clean["n"])
    kept = clean["lift"] / original["lift"] if clean["n"] and clean["lift"] == clean["lift"] else None
    if clean["n"] < MIN_SAMPLE:
        verdict = "yetersiz"
    elif kept is not None and kept >= KEEP:
        verdict = "ilişki sürüyor"
    elif fisher < alpha:
        verdict = "ortak neden olabilir"
    else:
        verdict = "belirsiz"
    removed = _events(panel, spec, period, mask)
    return {**_brief(clean), "kept": kept, "tainted_n": tainted["n"], "tainted_p_chain": tainted["p_chain"],
            "p_fisher": fisher, "share": removed / raw_total if raw_total else None, "verdict": verdict}


def check(panel: pd.DataFrame, spec: dict, confounders: list[str], *, period=None, alpha: float = ALPHA,
          reasons: dict[str, str] | None = None) -> dict:
    """Zinciri her aday Z için Z'siz ve Z'li olaylarda ayrı ölçer. Döner: original, confounders, all_removed, verdict.

    Aday sayısı `MAX_CONFOUNDERS`'ı aşarsa fazlası ölçülmez ve `skipped`'te döner."""
    missing = [c for c in confounders if c not in panel.columns]
    if missing:
        raise ValueError(f"Tabloda yok: {', '.join(missing)}")
    unique = list(dict.fromkeys(c for c in confounders if c not in chain_columns(spec)))
    columns, skipped = unique[:MAX_CONFOUNDERS], unique[MAX_CONFOUNDERS:]
    original = chain.run_chain(panel, spec, period=period, permutations=0)["direct"]
    each = alpha / (len(columns) + 1)
    base = {"spec": spec, "period": list(period) if period else None, "original": _brief(original),
            "confounders": [], "all_removed": None, "alpha_each": each, "skipped": skipped, "note": NOTE}
    if not columns:
        return {**base, "verdict": "aday yok"}
    if original["n"] < MIN_SAMPLE:
        return {**base, "verdict": "yetersiz"}
    if not _ok(original, alpha):
        return {**base, "verdict": "zincir anlamlı değil"}
    raw_total = _events(panel, spec, period)
    masks, rows = {}, []
    for column in columns:
        masks[column] = flags(panel, column)
        rows.append({"column": column, "reason": (reasons or {}).get(column),
                     **_measure(panel, spec, period, masks[column], original, each, raw_total)})
    union = pd.concat(masks.values(), axis=1).fillna(False).any(axis=1)
    all_removed = _measure(panel, spec, period, union, original, each, raw_total)
    verdicts = {row["verdict"] for row in rows}
    if "ortak neden olabilir" in verdicts:
        verdict = "ortak neden olabilir"
    elif verdicts == {"ilişki sürüyor"}:
        verdict = "ilişki sürüyor"
    else:
        verdict = "belirsiz"
    return {**base, "confounders": rows, "all_removed": all_removed, "verdict": verdict}


def build_prompt(spec: dict, mechanism: str, guide: propose.Guide) -> str:
    used = chain_columns(spec)
    columns = "\n".join(f"{title}:\n" + "\n".join(f"- {c} ({desc})" for c, desc in items if c not in used)
                        for title, items in guide.items())
    path = " → ".join([f"{spec['cause']['column']} {spec['cause'].get('direction', '')}"] +
                      [f"{s['column']} {s['direction']} (gecikme {s['lag'][0]}–{s['lag'][1]} gün)" for s in spec["steps"]])
    return f"""Sen bir makroekonomi ve piyasa araştırmacısısın. Aşağıdaki nedensellik zincirinin bütün halkalarını
aynı anda etkileyebilecek ORTAK NEDENLERİ (karıştırıcı değişkenleri) arıyorsun. Bir istatistik motoru, önerdiğin
serinin sert hareket ettiği günleri çıkarıp zinciri yeniden ölçecek. Sonucu tahmin etme; sadece ekonomik gerekçesi
güçlü en çok {MAX_PROPOSED} seri öner. Zincirdeki serileri önerme.

Zincir: {path}
Mekanizma: {mechanism or "(yazılmamış)"}

Cevap biçimi: JSON liste, her eleman {{"column": "<listeden sütun>", "reason": "<tek cümle Türkçe gerekçe>"}}.

Kullanılabilir sütunlar:
{columns}
"""


def propose_confounders(spec: dict, mechanism: str, guide: propose.Guide,
                        ask: Callable[..., str]) -> tuple[list[dict], list[dict]]:
    """Gemini'den aday ortak nedenler. Döner: (geçerli [{column, reason}], reddedilenler [{item, reason}])."""
    allowed = {c for items in guide.values() for c, _ in items}
    used = chain_columns(spec)
    text = propose.call(ask, build_prompt(spec, mechanism, guide), CONFOUNDER_SCHEMA)
    items = propose.json_items(text)
    proposed, rejected = [], []
    for item in items:
        column = item.get("column") if isinstance(item, dict) else None
        reason = str(item.get("reason") or "").strip() if isinstance(item, dict) else ""
        if not isinstance(column, str) or column not in allowed:
            rejected.append({"item": item, "reason": "listede olmayan sütun"})
        elif column in used:
            rejected.append({"item": item, "reason": "zincirin kendi serisi"})
        elif not reason:
            rejected.append({"item": item, "reason": "gerekçe yok"})
        elif column in {p["column"] for p in proposed} or len(proposed) >= MAX_PROPOSED:
            rejected.append({"item": item, "reason": "tekrar ya da fazla öneri"})
        else:
            proposed.append({"column": column, "reason": reason[:300]})
    if not items:
        rejected.append({"item": (text or "")[:300], "reason": "cevapta JSON liste yok"})
    return proposed, rejected
