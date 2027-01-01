"""Sonradan düzeltilen veriyle ya da hesapla üretilmiş sonuçların etiketi (G-2124). Kayıt ve rakamları değişmez, silinmez.

- "eski": bilinen bir veri düzeltmesi bu testi etkileyebilir; `reasons` hangisi olduğunu yazar,
- "bilinmiyor": etkilenen bir düzeltme yok, ama kaydın sürüm damgası da (G-2123) yok; ya da kurlu test fiyat paketi olmadan yapıldı.
Damgalı kayıt veri düzeltmelerinden sonradır; kur düzeltmesinden önceki bir fiyat paketiyle ya da hesabı sonradan düzelen bir
sürümde (`_STAMPED`) üretildiyse "eski"dir.
"""

import ast
import json
import sqlite3
from collections.abc import Collection
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache

from vela.data.loader import CANCELLED_DAYS
from vela.indicators.external_series import names_in

# Kur kapanışları G-1596 ile düzeldi; düzeltme, bu andaki gece paketiyle kullanıcıya ulaştı (önce kapanış = günün açılışıydı).
FX_FIXED_AT = datetime(2027, 1, 1, 3, 16, tzinfo=timezone.utc)
FX_FIXED_PACK = "2027-01-01"  # damgalı kayıtta ölçü: bu günden önceki paketin kurları yanlıştı
# Yayın günü G-2121'de değişen serileri okuyan göstergeler (Türkiye enflasyonu ve değişmeyen ötekiler yok).
MACRO_NAMES = frozenset(("enflasyon_us", "enflasyon_de", "enflasyon_uk", "reel_usd", "reel_eur", "issizlik_tr", "issizlik_us",
                         "issizlik_uk", "buyume_tr", "buyume_us", "buyume_de"))
FX = "Kur kapanışları 01.01.2027'de düzeldi."
BIST = "08.02.2023 BIST seansı iptal edilmişti, artık hesaba girmiyor."
REBALANCING = "Portföy payları her gün eşitlenirken yapılan alım satım maliyetsiz sayılıyordu."  # G-2129
PARTIAL = "Tek sembolde kısmi pozisyon her gün hedefe çekilirken yapılan alım satım maliyetsiz sayılıyordu."  # G-2249
MACRO = "Enflasyon, işsizlik ya da büyüme verisi açıklanmadan önce görünüyordu."
RUINED = "Çapraz testte ilk haftasında batan sembol al-tut'la berabere sayılıyordu."  # G-2241
LAYERED = "Katmanlı stratejide işlem getirileri payları eşitlemenin maliyetini içermiyordu."  # G-2242
WINDOWS = "12-1 momentum ve trend şablonu günlük olmayan mumda 12 ay yerine 252 muma bakıyordu."  # G-2270
TURNS = "Başka para biriminde ve faizli ölçümde, ertesi açılışta işlem yapılan günün kur farkı nakitte iki kez ya da hiç sayılmıyordu."  # G-2278
OPENING = "Tek sembollük araştırma ertesi günün açılışı yerine kapanışıyla ölçülüyordu."  # G-2275
MINOR = frozenset((REBALANCING, PARTIAL, LAYERED))  # yalnız maliyet: fark küçük
# Damga yazan, ama G-2275'ten önceki programlar, yeniden eskiye: yayımlanan 9d93054 ve kaynak koddan çalıştırılabilen ana dal kayıtları.
_STAMPED = ("17b946b 703dcca 74841e1 d051f83 e57c595 249dcc7 6f15cf0 9d93054 2da285e 760e3d0 c4f8b19 13949ab 10dad5b 222e4d1 8f94a6e"
            " a0dfa80 d8f090c e9a5e2d 7dfb711 82dd0a1 d33845a 3273dac 2b504f9 9401fe0 e3f3b5e 85a5504 957daf7").split()
# Neden → düzeltmeyi içermeyen damgalı sürümler
WITHOUT = {TURNS: frozenset(_STAMPED), OPENING: frozenset(_STAMPED), WINDOWS: frozenset(_STAMPED[1:]), PARTIAL: frozenset(_STAMPED[3:]),
           RUINED: frozenset(_STAMPED[5:]), LAYERED: frozenset(_STAMPED[5:])}
LONGER = "uzun mum"  # neden değil: WINDOWS göstergesi kodda haftalık ya da aylık mumla çağrılıyor (`g.haftalik`)
STEPPED = "adımlı"  # neden değil: kodun kendi işlem zamanı, emri ya da katmanı var; günün adımlarında ölçülür
# Neden → kodunda aranan adlar
NAMES = {MACRO: MACRO_NAMES, WINDOWS: frozenset(("momentum_12_1", "trend_sablonu")), LAYERED: frozenset(("spot", "vadeli", "opsiyon"))}


def code_users(db_path: str) -> dict[int | str, set[str]]:
    """Kodu `NAMES`'ten bir ad kullanan, düzeltmeden önceki kayıtlar: kimlik (atölye adayı: "atolye-<aday>") → nedenler; yorum ve
    metin sayılmaz."""
    uses = "(" + " OR ".join(f"instr(code, '{name}')" for name in ("zaman", "emir", *(name for names in NAMES.values() for name in names))) + ")"
    before = f"(app_version IS NULL OR substr(app_version, 1, 7) IN ({', '.join(repr(version) for version in _STAMPED)}))"
    queries = (("", f"SELECT id, code FROM history WHERE {before} AND {uses}"),
               ("atolye-", "SELECT c.id, c.code FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
                           f" WHERE {before} AND c.result IS NOT NULL AND {uses}"))
    found: dict[int | str, set[str]] = {}
    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        for prefix, query in queries:
            try:
                found.update({f"{prefix}{number}" if prefix else number: set(used) for number, code in conn.execute(query)
                              if (used := code_reasons(code))})
            except sqlite3.OperationalError:  # tablo henüz kurulmamış
                continue
    return found


def no_pack(version: str | None) -> bool:
    """Paketsiz ölçümde kurlar bu programla indirilmiş de olabilir, diskteki eski dosyadan da: kayıt bunu söylemez."""
    return (version or "").startswith("yok")


@lru_cache(maxsize=8192)
def code_reasons(code: str | None) -> frozenset[str]:
    """Kodun okuduğu adlara göre onu etkileyebilecek düzeltmeler (`NAMES`)."""
    found = {reason for reason, names in NAMES.items() if names_in(code or "", names)}
    if WINDOWS in found:
        own, longer = _window_calls(code)
        if own:
            found.discard(WINDOWS)
        if longer:
            found.add(LONGER)
    if names_in(code or "", frozenset(("emir",))) or LAYERED in found or _own_timing(code or ""):
        found.add(STEPPED)
    return frozenset(found)


def _window_calls(code: str) -> tuple[bool, bool]:
    """(`WINDOWS` göstergelerinin hepsi iki uzunluğu da [0'dan büyük sayı] kendi mi yazıyor: hesabı G-2270'te değişmedi,
    değişenlerden biri haftalık ya da aylık mumda mı)."""
    nodes = list(ast.walk(ast.parse(code.strip())))
    named = [node for node in nodes if {getattr(node, "attr", None), getattr(node, "id", None)} & NAMES[WINDOWS]]
    fixed = set()
    for call in (node for node in nodes if isinstance(node, ast.Call) and node.func in named):
        given = dict(zip(("long", "short"), call.args)) | {item.arg: item.value for item in call.keywords}
        if "momentum_12_1" in (getattr(call.func, "attr", None), getattr(call.func, "id", None)) and all(
                isinstance(given.get(name), ast.Constant) and given[name].value for name in ("long", "short")):
            fixed.add(call.func)
    changed = [node for node in named if node not in fixed]
    return not changed, any(getattr(getattr(node, "value", None), "attr", "") in ("haftalik", "aylik") for node in changed)


def _own_timing(code: str) -> bool:
    """Kod işlem zamanını kendisi mi seçiyor (`@strateji(zaman="acilis")`; "kapanis" seçilen varsayımla ölçülür)?"""
    if "zaman" not in code:
        return False
    try:
        nodes = ast.walk(ast.parse(code.strip()))
    except SyntaxError:
        return False
    return any(isinstance(node, ast.keyword) and node.arg == "zaman" and getattr(node.value, "value", None) != "kapanis" for node in nodes)


def old_pack(version: str | None) -> bool:
    """Bu veri sürümünde (`pack_sync.data_version`) kur düzeltmesinden önceki bir paket var mı? Test sırasında değişen paketlerin
    hepsine bakılır."""
    return any(part[:1].isdigit() and part[:10] < FX_FIXED_PACK for part in (version or "").split(" → "))


def _assumed(row: dict) -> dict:
    assumed = row.get("assumptions") or {}
    return json.loads(assumed) if isinstance(assumed, str) else assumed


def _paid(row: dict) -> bool:
    """Test maliyetli miydi? Piyasaya göre maliyette yazılan `cost_bps` kullanılmaz."""
    return bool(row["cost_bps"]) or _assumed(row).get("costs", "fixed") != "fixed"


def sized(row: dict) -> bool:
    """Risk kuralı pozisyonu küçültüyor muydu? Kodun kendi verdiği kısmi pozisyon kayıttan anlaşılmaz."""
    risk = _assumed(row).get("risk") or {}
    return bool(risk.get("vol_target_pct") or risk.get("risk_pct"))


def _stepped(row: dict, code: Collection[str]) -> bool:
    """Günün adımlarında mı ölçüldü (kodun kendi zamanı, emri, katmanı ya da risk penceresinin gün içi emirleri)?"""
    risk = _assumed(row).get("risk") or {}
    return STEPPED in code or risk.get("stop_fill") == "intraday" or any(risk.get(name) for name in ("take_pct", "trail_pct", "limit_pct"))


def before_fix(row: dict, reason: str) -> bool:
    """Kayıt bu hesap düzeltmesinden (`WITHOUT`) önceki bir programla mı üretildi? Damgasız kayıt hepsinden eskidir."""
    version = row.get("app_version")
    return not version or version[:7] in WITHOUT[reason]


def before_any_fix(row: dict) -> bool:
    return any(before_fix(row, reason) for reason in WITHOUT)


def label(row: dict, symbols: list[str], converted: bool, code: Collection[str], ruined: bool = False) -> dict | None:
    """Kaydın etiketi: {"state": "eski" | "bilinmiyor", "reasons": [...]}; düzeltmelerin dokunmadığı damgalı kayıtta None.

    `symbols`: testteki semboller, `converted`: sonuç başka para birimine çevrildi, `code`: `code_reasons`, `ruined`: çapraz
    testte batan sembol var (ilk haftasında mı battığı kayıttan anlaşılmaz)."""
    rates = converted or any(symbol.endswith("=X") for symbol in symbols)
    alone = len(symbols) == 1 or row.get("kind") == "capraz"  # çapraz testte portföy yoktur, her sembol tek başınadır
    # liste testinin sembol satırları da tek sembol testidir
    partial = (alone or row.get("kind") == "toplu") and sized(row) and _paid(row)
    at_open = _assumed(row).get("execution") == "next_open" and not _stepped(row, code)
    hourly = _assumed(row).get("timeframe") in ("1h", "2h", "4h")
    researched = row.get("kind") in (None, "atolye", "parametre")
    touched = {TURNS: at_open and converted and not researched and _assumed(row).get("cash") == "rate",
               OPENING: at_open and researched and not hourly and len(symbols) == 1, PARTIAL: partial, RUINED: ruined, LAYERED: LAYERED in code and _paid(row),
               WINDOWS: WINDOWS in code and (LONGER in code or _assumed(row).get("timeframe") not in (None, "1d"))}
    calculated = [reason for reason, hit in touched.items() if hit and before_fix(row, reason)]
    if row.get("app_version"):
        reasons = ([FX] if rates and old_pack(row.get("data_version")) else []) + calculated
        if reasons:
            return {"state": "eski", "reasons": reasons}
        return {"state": "bilinmiyor", "reasons": []} if rates and no_pack(row.get("data_version")) else None
    made = datetime.fromisoformat(row["created_at"])
    made = made if made.tzinfo else made.replace(tzinfo=timezone.utc)
    reasons = []
    if made < FX_FIXED_AT and rates:
        reasons.append(FX)
    days = [f"{day:%Y-%m-%d}" for day in CANCELLED_DAYS["BIST"]]
    if any(symbol.endswith(".IS") for symbol in symbols) and row["start"] and row["end"] \
            and any(row["start"] <= day <= row["end"] for day in days):
        reasons.append(BIST)
    if MACRO in code:
        reasons.append(MACRO)
    if not alone and _paid(row):
        reasons.append(REBALANCING)
    reasons += calculated
    return {"state": "eski" if reasons else "bilinmiyor", "reasons": reasons}


def try_again(label: dict | None, old_currency: bool) -> bool:
    """Etiketli (`label`) deneme düzeltilmiş veriyle yeniden ölçülsün mü (G-2124)? Yalnız maliyet düzeldiyse (`MINOR`) hayır: fark küçük, her
    ölçüm bir denemedir (G-2129, G-2257). `old_currency`: kur paketi henüz eski, yeniden ölçüm de aynı yanlış kuru okur."""
    waiting = MINOR | ({FX} if old_currency else set())
    return bool(set((label or {}).get("reasons", ())) - waiting)
