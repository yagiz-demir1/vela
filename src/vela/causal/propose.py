"""Gemini ile nedensellik zinciri önerisi (G-144, nedensellik 5. parça).

Yağız'ın seçimi: sadece mevcut Gemini istemcisi (`research/gemini.py`), Claude API yok. Model **önerir**, istatistik
motoru **karar verir**:
1. İstemde sadece izinli sütunlar listelenir (`allowed_columns`): sektör serileri, endeks/emtia/döviz/tahvil, dış seriler
   (faiz, enflasyon, reel faiz) ve takvim olayları (sadece neden). Hisse sütunları sadece `allow_stocks=True` ile
   (açık soru); otomatik öneride hiç yoktur.
2. Model her zincir için bir **mekanizma** (neden böyle olmalı) yazar; zincir JSON olarak okunur ve doğrulanır
   (`parse_chains`). Geçersiz ya da daha önce denenmiş zincir reddedilir ve deneme sayılmaz (hiç ölçülmedi).
3. Geçerli her öneri `trials.evaluate(source="gemini")` ile ölçülür: kayda girer ve FDR ailesini büyütür.
4. **Bulaşma:** model geçmiş piyasayı eğitiminden biliyor olabilir; geçmişte "bulunan" bağ ezberden gelebilir. Bu yüzden
   sonuç `contaminated` işaretlenir ve her öneri ayrıca ileri test kaydına (`forward.ForwardLog`) girer: asıl sınav
   kayıttan sonraki olaylardır.
5. Modele gösterilen geçmiş sadece **bulma dönemi** sonuçlarıdır (p, n). Doğrulama p-değeri ve hüküm gösterilmez:
   model doğrulama sonucuna göre tarif değiştirirse doğrulama dönemi tek kullanımlık olmaktan çıkar.
6. Geri bildirim (G-168): model önceki turlarda reddedilen önerileri nedenleriyle (`RejectLog`), bulma döneminde örneği
   yetersiz (n < 30) kalanları ve bütün kaynaklarda denenmiş konuların özetini (`topics`: neden → son adım, kaç
   deneme; sonuç yok) görür. Cevap JSON şemasıyla istenir (`CHAIN_SCHEMA`); şema kabul etmeyen `ask` düz istemle
   çalışır.
"""

from __future__ import annotations

import inspect
import json
import os
import re
import threading
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from vela.causal import chain, forward, sectors, trials
from vela.data import calendar, external, gdelt
from vela.data.external import MACRO_KINDS

MAX_COUNT = 5
MAX_LAG = 20
MAX_MECHANISM = 500
EXTERNAL_PREFIXES = ("faiz:", "enflasyon:", "reel:", *(f"{kind}:" for kind in MACRO_KINDS))  # makro: G-370
# G-480: jeopolitik risk endeksi (G-427) neden olarak seçilebilir. Tabloda D günü ertesi günün gazetesidir; zincir
# motoru olayı gazetenin çıktığı güne kaydırır (`chain._cause_event`).
GEOPOLITICAL = {"jeopolitik:gpr": "Jeopolitik risk endeksi (GPR)", "jeopolitik:gpr_eylem": "Jeopolitik risk – eylemler (GPR)",
                "jeopolitik:gpr_tehdit": "Jeopolitik risk – tehditler (GPR)"}
# G-428: GDELT olay payları da neden olabilir (sadece neden; değer o günün sonunda bilinir, zincir bir gün kaydırır).
POLITICAL = {gdelt.panel_column(name, scope): f"{gdelt.CLASS_TITLES[name].capitalize()} – {gdelt.SCOPE_TITLES[scope]}"
             " (GDELT, binde pay)" for scope in gdelt.SCOPES for name in gdelt.CLASSES}
POLITICAL.update({gdelt.trade_column(name, pair): f"{gdelt.TRADE_TITLES[name].capitalize()} – {gdelt.PAIR_TITLES[pair]}"
                  " (GDELT, binde pay)" for name, pair in gdelt.TRADE_SERIES})  # G-747
NON_STOCK = {"endeks": "Endeksler", "emtia": "Emtialar", "doviz": "Döviz", "tahvil": "Tahvil getirileri"}
JSON_BLOCK = re.compile(r"```[ \t]*(?:json)?[ \t]*\n?(.*?)```", re.S | re.I)
CONTAMINATION = ("Model geçmiş piyasayı eğitiminden biliyor olabilir: geçmişteki sonuç ezberden gelmiş olabilir. "
                 "Asıl sınav ileri test kaydıdır (sadece kayıttan sonraki olaylar).")

REJECT_FILE = "oneri-redler.jsonl"
BLOCK_WORDS = "Cevap biçimi: tek bir ```json bloğunda zincir listesi."
JSON_WORDS = "Cevap biçimi: sadece JSON zincir listesi (kod bloğu yok)."
# Hata olmayan redler (ayar ya da sayı yüzünden ölçülmedi): sonraki istemde "hata" diye gösterilmez.
NOT_MISTAKES = ("zaten denendi", "istenenden fazla", "bir hisse")
REJECT_LIMIT = 10
TOPIC_LIMIT = 15
MIN_N = 30
ARROW = {"up": "↑", "down": "↓"}

Guide = dict[str, list[tuple[str, str]]]

_STEP_SCHEMA = {"type": "object", "properties": {
    "column": {"type": "string"}, "direction": {"type": "string", "enum": ["up", "down"]},
    "lag": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
    "market": {"type": "string"}}, "required": ["column", "direction", "lag"]}
# Gemini'nin JSON modu için zincir listesi şeması (G-168); doğrulama yine `normalize`'dadır.
CHAIN_SCHEMA = {"type": "array", "items": {"type": "object", "properties": {
    "mechanism": {"type": "string"},
    "cause": {"type": "object", "properties": {
        "column": {"type": "string"}, "direction": {"type": "string", "enum": ["up", "down"]},
        "quantile": {"type": "number"}, "window": {"type": "integer"}}, "required": ["column", "direction"]},
    "steps": {"type": "array", "items": _STEP_SCHEMA, "minItems": 2, "maxItems": 5}},
    "required": ["mechanism", "cause", "steps"]}}


def accepts_schema(ask: Callable[..., str]) -> bool:
    """Model işlevi JSON şeması alıyor mu (`GeminiProposer.ask` alır; testlerin sahte modeli almayabilir)."""
    try:
        return "schema" in inspect.signature(ask).parameters
    except (TypeError, ValueError):
        return False


def call(ask: Callable[..., str], prompt: str, schema: dict) -> str:
    """`ask` şema kabul ediyorsa şemayla, etmiyorsa düz istemle çağırır."""
    return ask(prompt, schema=schema) if accepts_schema(ask) else ask(prompt)


def ask_chains(ask: Callable[..., str], prompt: str) -> str:
    """Zincir istemi: şemalı çağrıda istemdeki "kod bloğu" tarifi JSON tarifine çevrilir."""
    if not accepts_schema(ask):
        return ask(prompt)
    return ask(prompt.replace(BLOCK_WORDS, JSON_WORDS), schema=CHAIN_SCHEMA)


class RejectLog:
    """Reddedilen öneriler (JSON satırları): sonraki istemde nedenleriyle gösterilir. Deneme değildir."""

    _lock = threading.Lock()

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def add(self, items: list[dict]) -> None:
        items = [i for i in items if not any(word in str(i.get("reason", "")) for word in NOT_MISTAKES)]
        if not items:
            return
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            rows = self._read()[-(REJECT_LIMIT * 5):]  # dosya büyümesin
            rows += [{"reason": str(i.get("reason", ""))[:300], "chain": i.get("chain")} for i in items]
            text = "".join(json.dumps(r, ensure_ascii=False, default=str) + "\n" for r in rows)
            temporary = self.path.with_name(self.path.name + ".tmp")
            temporary.write_text(text, encoding="utf-8")
            os.replace(temporary, self.path)  # okuyan yarım dosya görmez

    def _read(self) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
        return rows

    def recent(self, limit: int = REJECT_LIMIT) -> list[dict]:
        with self._lock:
            return self._read()[-limit:]


def _label(row) -> str:
    name = getattr(row, "name", None)
    return name if isinstance(name, str) and name.strip() else str(row.symbol)


def allowed_columns(panel: pd.DataFrame, symbols: pd.DataFrame | None = None, *, allow_stocks: bool = False) -> Guide:
    """{grup başlığı: [(sütun, açıklama)]}: istemde gösterilen ve zincirde kabul edilen sütunlar (tabloda olanlar)."""
    columns = set(panel.columns)
    guide: Guide = {}
    sector_cols = sectors.sector_columns(panel)
    if sector_cols:
        guide["Sektörler (eşit ağırlıklı)"] = [(c, c[len(sectors.PREFIX):]) for c in sector_cols]
    if symbols is not None:
        for kind, title in NON_STOCK.items():
            rows = symbols[symbols["asset_class"] == kind]
            items = [(f"close:{r.symbol}", _label(r)) for r in rows.itertuples(index=False)
                     if f"close:{r.symbol}" in columns]
            if items:
                guide[title] = items
        if allow_stocks:
            rows = symbols[symbols["asset_class"] == "hisse"]
            items = [(f"close:{r.symbol}", _label(r)) for r in rows.itertuples(index=False)
                     if f"close:{r.symbol}" in columns]
            if items:
                guide["Hisseler"] = items
    # G-480: dış seri ve takvim olayının adı okunur yazılır (eskiden ham kod: faiz:TRY, tcmb_faiz)
    titles = {item["name"]: item["title"] for item in external.available()}
    titles.update({f"faiz:{c}": f"Politika faizi – {country}" for c, country in external.PANEL_RATES.items()})
    external_items = [(c, titles.get(c, c)) for c in panel.columns if c.startswith(EXTERNAL_PREFIXES)]
    if external_items:
        guide["Dış seriler (o gün bilinen değer; fark ölçülür)"] = external_items
    geopolitical = [(c, title) for c, title in GEOPOLITICAL.items() if c in columns]
    if geopolitical:
        guide["Jeopolitik risk (vekil ölçü: gazete haberlerinin payı; sadece neden olabilir)"] = geopolitical
    political = [(c, title) for c, title in POLITICAL.items() if c in columns]
    if political:
        guide["Siyasi olaylar (GDELT olay kayıtları, binde pay; sadece neden olabilir)"] = political
    events = []
    for c in (c for c in panel.columns if c.startswith("olay:")):
        known = calendar.EVENTS.get(c[len("olay:"):])
        events.append((c, known.title if known else c[len("olay:"):]))
    if events:
        guide["Takvim olayları (sadece neden olabilir)"] = events
    return guide


def stock_columns(symbols: pd.DataFrame) -> set[str]:
    """Hisse sütunları: otomatik öneride reddedilir (sebep "hisse" diye yazılır)."""
    return {f"close:{s}" for s in symbols.loc[symbols["asset_class"] == "hisse", "symbol"]}


def _names(guide: Guide) -> set[str]:
    return {column for items in guide.values() for column, _ in items}


def history(register: trials.Register, limit: int = 30) -> list[dict]:
    """Modele gösterilecek önceki Gemini önerileri: sadece mekanizma, tarif ve bulma dönemi p / n."""
    rows = [r for r in register.all() if r.get("source") == "gemini"][-limit:]
    return [{"label": r.get("label"), "spec": r.get("spec"), "p_discovery": r.get("p_discovery"),
             "n_discovery": r.get("n_discovery"), "split": r.get("split") or trials.LEGACY_SPLIT} for r in rows]


def _history_lines(items: list[dict]) -> str:
    if not items:
        return "Henüz öneri yok."
    lines = []
    for number, item in enumerate(items, 1):
        spec = item.get("spec") or {}
        path = " → ".join([str((spec.get("cause") or {}).get("column"))] +
                          [f"{s.get('column')} {s.get('direction')}" for s in spec.get("steps") or []])
        p = item.get("p_discovery")
        p_text = "ölçülemedi" if p is None else f"{p:.4g}"
        n = item.get("n_discovery")
        small = " örnek yetersiz: neden olayı çok seyrek" if isinstance(n, (int, float)) and n < MIN_N else ""
        lines.append(f"{number}. {item.get('label')}: {path} (bulma {trials.period_text(trials.periods(item.get('split') or trials.LEGACY_SPLIT)[0])} p={p_text}, n={n}){small}")
    return "\n".join(lines)


def topics(register: trials.Register, limit: int = TOPIC_LIMIT) -> str:
    """Bütün kaynaklarda denenmiş konular: "neden yön → son adım: k deneme" (sonuç yok), en çok denenen önce."""
    counts: Counter = Counter()
    for row in register.all():
        spec = row.get("spec") or {}
        cause, steps = spec.get("cause") or {}, spec.get("steps") or []
        if not cause.get("column") or not steps:
            continue
        head = str(cause["column"])
        if not head.startswith("olay:"):
            head += f" {ARROW.get(cause.get('direction'), '')}"
        last = steps[-1]
        counts[f"{head} → {last.get('column')} {ARROW.get(last.get('direction'), '')}"] += 1
    if not counts:
        return ""
    return "\n".join(f"- {topic}: {k} deneme" for topic, k in counts.most_common(limit))


def _reject_lines(items: list[dict]) -> str:
    lines = []
    for item in items:
        chain_ = item.get("chain")
        if isinstance(chain_, dict) and isinstance(chain_.get("cause"), dict):
            steps = chain_.get("steps") if isinstance(chain_.get("steps"), list) else []
            what = " → ".join([str(chain_["cause"].get("column"))] +
                              [str(s.get("column")) for s in steps if isinstance(s, dict)])
        else:
            what = str(chain_)[:80]
        lines.append(f"- {what}: {item.get('reason')}")
    return "\n".join(lines)


FORMAT = """Cevap biçimi: tek bir ```json bloğunda zincir listesi. Örnek:

```json
[{"mechanism": "Petrol düşünce cari açık daralır, TL güçlenir; ithal girdisi yüksek sektörün maliyeti düşer",
  "cause": {"column": "close:BZ=F", "direction": "down"},
  "steps": [{"column": "close:USDTRY=X", "direction": "down", "lag": [1, 1]},
            {"column": "close:sektor:BIST/Ulaştırma", "direction": "up", "lag": [1, 3]}]}]
```

- cause: zinciri başlatan olay. Kapanış ve dış seride "direction" yönündeki son 1 yılın en uç %10 günü (eşik sadece
  geçmişten); "olay:" sütununda olayın açıklandığı gün. İsteğe bağlı: "quantile" (0.01–0.5), "window" (60–1000 gün).
- steps: 2–5 adım. Her adım bir önceki adımdan sonraki "lag": [a, b] iş günü penceresinde (1 ≤ a ≤ b ≤ 20) sütunun
  "direction" ("up"/"down") yönünde hareketi. Günler, önceki adımdan sonraki ilk kapanıştan sayılır: ABD düşünce
  Asya'nın ilk kapanışta düşmesi ölçülmez, ondan sonrası ölçülür. İsteğe bağlı "market": kapanıştan çıkarılacak endeks sütunu.
- Sadece aşağıdaki listedeki sütunları kullan; "olay:" ve "jeopolitik:" sütunları sadece cause olabilir.
- Kapanışlar temettü ve bölünme düzeltilmiştir: fiyat düzeyi kuralı yok, sadece getiri yönü.
- mechanism: neden böyle olmalı, ekonomik gerekçe (tek cümle, Türkçe). Gerekçesiz zincir önerme.
"""


def build_prompt(request: str, guide: Guide, past: list[dict], count: int, *, topics: str = "",
                 rejected: list[dict] | None = None) -> str:
    """Modelin göreceği istem (Türkçe). `topics`: denenmiş konu özeti; `rejected`: önceki redler (G-168)."""
    extra = ""
    if topics:
        extra += ("\nDenenmiş konular (bütün kaynaklar; aynı neden ve sonuçla ancak farklı bir mekanizma varsa öner):\n"
                  f"{topics}\n")
    if rejected:
        extra += ("\nReddedilen önceki öneriler (ölçülmedi; aynı hatayı tekrarlama):\n"
                  f"{_reject_lines(rejected)}\n")
    columns = "\n".join(f"{title}:\n" + "\n".join(f"- {c} ({desc})" for c, desc in items)
                        for title, items in guide.items())
    return f"""Sen bir makroekonomi ve piyasa araştırmacısısın. Kullanıcının sorusuna uygun, ekonomik mekanizması olan
nedensellik zincirleri öneriyorsun. Önerilerini bir istatistik motoru ölçecek: her öneri önce bulma döneminde ölçülür,
sonra hiç değiştirilmeden sonraki yıllarda doğrulanır; bütün öneriler çoklu deneme düzeltmesinden geçer (ne kadar çok öneri,
o kadar sıkı eşik). Bu yüzden az sayıda, gerekçesi güçlü ve birbirinden farklı zincir öner; aynı fikri gecikme ya da
yön değiştirerek tekrarlama. Geçmişte gördüğün belirli bir fiyat hareketini ezberden yazma: mekanizmayı düşün.

Kullanıcının sorusu: {request}

{FORMAT}
Kullanılabilir sütunlar:
{columns}

Önceki öneriler (sadece bulma dönemi sonucu):
{_history_lines(past)}
{extra}
Görev: {count} yeni zincir öner.
"""


def _reject(item, reason: str) -> dict:
    return {"chain": item, "reason": reason}


def _check_column(column, role, allowed, stock_columns):
    if not isinstance(column, str) or not column:
        raise ValueError(f"{role}: sütun yok")
    if stock_columns and column in stock_columns:
        raise ValueError(f"{role}: {column} bir hisse; otomatik öneride sadece sektör düzeyi")
    if allowed is not None and column not in allowed:
        raise ValueError(f"{role}: {column} kullanılabilir sütunlarda yok")
    return column


def _check_direction(value, role):
    if value not in ("up", "down"):
        raise ValueError(f"{role}: yön 'up' ya da 'down' olmalı ({value!r})")
    return value


def normalize_cause(cause, allowed: set[str] | None = None, stock_columns: set[str] | None = None) -> dict:
    """Zincirin nedeni: sütun, yön, dilim, pencere (varsayılanlar doldurulur); hatada ValueError."""
    if not isinstance(cause, dict):
        raise ValueError("cause gerekli")
    column = _check_column(cause.get("column"), "neden", allowed, stock_columns)
    kind = cause.get("kind", "return")
    if kind != "return":
        raise ValueError("neden: sadece getiri olayı (kind='return'); düzeltilmiş fiyatta düzey kuralı yok")
    try:
        quantile = float(cause.get("quantile", 0.1))
        window = int(cause.get("window", 252))
    except (TypeError, ValueError):
        raise ValueError("neden: quantile/window sayı olmalı") from None
    if not 0.01 <= quantile <= 0.5 or not 60 <= window <= 1000:
        raise ValueError("neden: quantile 0,01–0,5 ve window 60–1000 olmalı")
    spec_cause = {"column": column, "direction": _check_direction(cause.get("direction", "down"), "neden"),
                  "quantile": quantile, "window": window, "kind": "return"}
    if column.startswith("olay:"):
        # Takvim olayı kendi bayrağıdır: yön, dilim ve pencere ölçümü değiştirmez; sabitlenir ki aynı zincir iki kez
        # ayrı deneme sayılmasın.
        spec_cause.update({"direction": "up", "quantile": 0.1, "window": 252})
    return spec_cause


def normalize(item: dict, allowed: set[str] | None = None, stock_columns: set[str] | None = None) -> dict:
    """Model cevabındaki bir zinciri motorun tarifine çevirir. Döner: {"spec", "mechanism"}; hatada ValueError."""
    if not isinstance(item, dict):
        raise ValueError("zincir bir JSON nesnesi değil")
    mechanism = str(item.get("mechanism") or "").strip()
    if not mechanism:
        raise ValueError("mekanizma yok")
    cause, steps = item.get("cause"), item.get("steps")
    if not isinstance(cause, dict) or not isinstance(steps, list):
        raise ValueError("cause ve steps gerekli")
    if not chain.MIN_STEPS <= len(steps) <= chain.MAX_STEPS:
        raise ValueError(f"zincir {chain.MIN_STEPS}–{chain.MAX_STEPS} adım olmalı ({len(steps)} adım)")

    def check_column(column, role):
        return _check_column(column, role, allowed, stock_columns)

    check_direction = _check_direction
    spec_cause = normalize_cause(cause, allowed, stock_columns)
    column = spec_cause["column"]

    spec_steps, seen = [], {column}
    for number, raw in enumerate(steps, 1):
        role = f"{number}. adım"
        if not isinstance(raw, dict):
            raise ValueError(f"{role}: JSON nesnesi değil")
        step_column = check_column(raw.get("column"), role)
        if step_column.startswith("olay:"):
            raise ValueError(f"{role}: takvim olayı ({step_column}) sadece neden olabilir")
        if step_column.startswith(gdelt.PANEL_PREFIX):  # G-428: değer günün sonunda bilinir
            raise ValueError(f"{role}: siyasi olay serisi ({step_column}) sadece neden olabilir")
        if step_column.startswith("jeopolitik:"):  # G-480: değer ertesi günün gazetesi; adımda geleceğe bakar
            raise ValueError(f"{role}: jeopolitik risk endeksi ({step_column}) sadece neden olabilir")
        if step_column in seen:
            raise ValueError(f"{role}: {step_column} zincirde tekrar ediyor")
        seen.add(step_column)
        lag = raw.get("lag", [1, 1])
        if (not isinstance(lag, (list, tuple)) or len(lag) != 2 or not all(isinstance(v, int) for v in lag)
                or not all(type(v) is int for v in lag) or not 1 <= lag[0] <= lag[1] <= MAX_LAG):
            raise ValueError(f"{role}: gecikme [a, b] ve 1 ≤ a ≤ b ≤ {MAX_LAG} olmalı ({lag!r})")
        market = raw.get("market") or None
        if market is not None:
            check_column(market, f"{role} endeksi")
            if not (market.startswith("close:") and step_column.startswith("close:")):
                raise ValueError(f"{role}: endeksten arındırma sadece kapanış sütunlarında")
        spec_steps.append({"column": step_column, "direction": check_direction(raw.get("direction"), role),
                           "lag": [int(lag[0]), int(lag[1])], "market": market, "threshold": 0.0})
        tail = raw.get("tail")
        if tail is not None:  # G-370: büyük hareket; anahtar sadece verilince yazılır (eski tariflerin anahtarı aynı)
            if isinstance(tail, bool) or not isinstance(tail, (int, float)) or not 0.01 <= tail <= 0.5:
                raise ValueError(f"{role}: büyük hareket dilimi (tail) 0,01–0,5 olmalı ({tail!r})")
            spec_steps[-1]["tail"] = float(tail)
    return {"spec": {"cause": spec_cause, "steps": spec_steps}, "mechanism": mechanism[:MAX_MECHANISM]}


def _key(spec: dict) -> str:
    """Zincirin ölçümü belirleyen hâli: eksik varsayılanlar doldurulur (arama ve hipotez tarifleriyle aynı anahtar)."""
    try:
        spec = normalize({"mechanism": "-", "cause": spec.get("cause"), "steps": spec.get("steps")})["spec"]
    except (ValueError, AttributeError):
        pass
    return json.dumps(spec, sort_keys=True, ensure_ascii=False)


def _blocks(text: str) -> list[str]:
    """Cevaptaki JSON metinleri: kod blokları; yoksa ilk "[" ile son "]" (ya da "{"…"}") arası."""
    blocks = [b for b in JSON_BLOCK.findall(text or "") if b.strip()]
    if blocks:
        return blocks
    for left, right in (("[", "]"), ("{", "}")):
        start, end = (text or "").find(left), (text or "").rfind(right)
        if 0 <= start < end:
            return [text[start:end + 1]]
    return []


def json_items(text: str) -> list:
    """Cevaptaki JSON bloklarının öğeleri tek listede (liste olmayan blok tek öğe; bozuk blok atlanır)."""
    items = []
    for block in _blocks(text):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        items.extend(data if isinstance(data, list) else [data])
    return items


def parse_chains(text: str, guide: Guide, *, stock_columns: set[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Cevaptaki ```json bloklarından (geçerli zincirler, reddedilenler). Aynı cevapta tekrar eden zincir reddedilir."""
    allowed = _names(guide)
    chains, rejected, seen = [], [], set()
    blocks = _blocks(text)
    if not blocks:
        return [], [_reject((text or "").strip()[:300], "cevapta JSON zincir listesi yok")]
    for block in blocks:
        try:
            data = json.loads(block)
        except ValueError as error:
            rejected.append(_reject(block.strip()[:300], f"JSON okunamadı: {error}"))
            continue
        for item in data if isinstance(data, list) else [data]:
            try:
                parsed = normalize(item, allowed, stock_columns)
            except ValueError as error:
                rejected.append(_reject(item, str(error)))
                continue
            key = _key(parsed["spec"])
            if key in seen:
                rejected.append(_reject(item, "aynı cevapta tekrar eden zincir"))
                continue
            seen.add(key)
            chains.append(parsed)
    return chains, rejected


def propose(panel: pd.DataFrame, request: str, ask: Callable[..., str], register: trials.Register,
            forward_log: forward.ForwardLog, *, count: int = 3, symbols: pd.DataFrame | None = None,
            allow_stocks: bool = False, now: pd.Timestamp | None = None,
            reject_log: RejectLog | None = None) -> dict:
    """Modelden zincir ister, geçerlileri ölçer (deneme kaydı) ve ileri test kaydına alır.

    `ask`: istemi alıp metin döndüren işlev (`GeminiProposer.ask`). `symbols` verilirse ve tabloda sektör serisi yoksa
    sektör sütunları eklenir. `count` en çok `MAX_COUNT`; fazlası ölçülmeden reddedilir.
    """
    count = max(1, min(int(count), MAX_COUNT))
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    guide = allowed_columns(panel, symbols, allow_stocks=allow_stocks)
    stocks = stock_columns(symbols) if symbols is not None and not allow_stocks else None
    prompt = build_prompt(request, guide, history(register), count, topics=topics(register),
                          rejected=reject_log.recent() if reject_log is not None else None)
    text = ask_chains(ask, prompt)
    chains, rejected = parse_chains(text, guide, stock_columns=stocks)
    if reject_log is not None:  # ölçüm düşse bile biçim hataları geri bildirime girer
        reject_log.add(rejected)
    parsed_rejections = len(rejected)

    tried = {_key(r["spec"]) for r in register.all() if r.get("spec")}
    start = forward.start_after(now)
    results = []
    for item in chains:
        if _key(item["spec"]) in tried:
            rejected.append(_reject(item["spec"], "bu zincir zaten denendi (yeni deneme sayılmaz)"))
            continue
        if len(results) >= count:
            rejected.append(_reject(item["spec"], f"istenenden fazla öneri ({count}); ölçülmedi"))
            continue
        try:
            result = trials.evaluate(panel, item["spec"], register, source="gemini", label=item["mechanism"])
        except (KeyError, ValueError) as error:  # ölçülemedi (kayda girmeden önce düşer): deneme sayılmaz
            rejected.append(_reject(item["spec"], f"ölçülemedi: {error}"))
            continue
        tried.add(_key(item["spec"]))
        entry = forward_log.add_chain(item["spec"], source="gemini", label=item["mechanism"], trial_id=result["id"],
                                      start=start)
        result.update({"mechanism": item["mechanism"], "contaminated": True, "contamination_note": CONTAMINATION,
                       "forward_id": entry["id"], "forward_start": start})
        results.append(result)
    if reject_log is not None:
        reject_log.add(rejected[parsed_rejections:])
    return trials._clean({"request": request, "chains": results, "rejected": rejected, "forward_start": start,
                          "note": "Model önerir, istatistik motoru karar verir. " + CONTAMINATION})
