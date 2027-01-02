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
from vela.engine.market_rules import allow_shorts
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
SHORTS = "Başka para biriminde ve faizli ölçümde açığa satışın teminatı kur farkını kazanmıyordu."  # G-2279
MINOR = frozenset((REBALANCING, PARTIAL, LAYERED))  # yalnız maliyet: fark küçük
# Damga yazan, ama G-2279'dan önceki programlar, yeniden eskiye: yayımlanan 9d93054 ve kaynak koddan çalıştırılabilen ana dal kayıtları.
_STAMPED = ("c99f66d 5805224 17b946b 703dcca 74841e1 d051f83 e57c595 249dcc7 6f15cf0 9d93054 2da285e 760e3d0 c4f8b19 13949ab 10dad5b 222e4d1 8f94a6e"
            " a0dfa80 d8f090c e9a5e2d 7dfb711 82dd0a1 d33845a 3273dac 2b504f9 9401fe0 e3f3b5e 85a5504 957daf7").split()
# Neden → düzeltmeyi içermeyen damgalı sürümler
WITHOUT = {SHORTS: frozenset(_STAMPED), TURNS: frozenset(_STAMPED[2:]), OPENING: frozenset(_STAMPED[2:]), WINDOWS: frozenset(_STAMPED[3:]),
           PARTIAL: frozenset(_STAMPED[5:]), RUINED: frozenset(_STAMPED[7:]), LAYERED: frozenset(_STAMPED[7:])}
LONGER = "uzun mum"  # neden değil: WINDOWS göstergesi kodda haftalık ya da aylık mumla çağrılıyor (`g.haftalik`)
STEPPED = "adımlı"  # neden değil: kodun kendi işlem zamanı, emri ya da katmanı var; günün adımlarında ölçülür
# Neden → kodunda aranan adlar
NAMES = {MACRO: MACRO_NAMES, WINDOWS: frozenset(("momentum_12_1", "trend_sablonu")), LAYERED: frozenset(("spot", "vadeli", "opsiyon"))}


def code_users(db_path: str) -> dict[int | str, set[str]]:
    """Kodu `NAMES`'ten bir ad kullanan, düzeltmeden önceki kayıtlar: kimlik (atölye adayı: "atolye-<aday>") → nedenler; yorum ve
    metin sayılmaz."""
    uses = "(" + " OR ".join(f"instr(code, '{name}')" for name in ("zaman", "emir", "yon", "kisa", *(name for names in NAMES.values() for name in names))) + ")"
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
    nodes = _nodes(code or "")
    if LAYERED in found:
        layers = _aliases(nodes, NAMES[LAYERED])
        if not any(_calls(node, layers) for node in nodes):
            found.discard(LAYERED)
    if LAYERED in found or _returns_orders(nodes) or _chosen(nodes, "zaman", "kapanis") not in ("kapanis", None):
        found.add(STEPPED)
    if LAYERED not in found and _chosen(nodes, "yon", "uzun") != "uzun":
        found.add(SHORTS)
    return frozenset(found)


def _nodes(code: str) -> list[ast.AST]:
    try:
        return list(ast.walk(ast.parse(code.strip())))
    except SyntaxError:  # bozuk kod zaten çalışmaz
        return []


def _calls(node: ast.AST, names: Collection[str]) -> bool:
    return isinstance(node, ast.Call) and getattr(node.func, "id", None) in names


def _aliases(nodes: list[ast.AST], names: Collection[str]) -> set[str]:
    """`names` ve kodda onlara verilen başka adlar (`kur = spot`)."""
    found, pairs = set(names), [(target.id, node.value.id) for node in nodes if isinstance(node, ast.Assign) and isinstance(node.value, ast.Name)
                                for target in node.targets if isinstance(target, ast.Name)]
    while new := {name for name, source in pairs if source in found} - found:
        found |= new
    return found


def _returns_orders(nodes: list[ast.AST]) -> bool:
    """Kod `emir(...)`i döndürüyor mu (doğrudan, bir değişkenle ya da iç fonksiyonla)? Yalnız kurulan emir hesabı değiştirmez;
    sonradan başka değer verilen ad artık emir değildir (koşul ya da döngü içindeki atama emri silmiş sayılmaz)."""
    makers = _aliases(nodes, ("emir",))

    def holds(part: ast.AST | None) -> bool:
        return part is not None and any(_calls(node, makers) for node in ast.walk(part))

    def order(value: ast.AST | None, named: set[str]) -> bool:
        if isinstance(value, ast.IfExp):
            return order(value.body, named) or order(value.orelse, named)
        return holds(value) or getattr(value, "id", None) in named

    def scope(body: list[ast.stmt], outer: set[str], module: bool = False) -> bool:
        helpers: list[tuple[ast.FunctionDef, set[str]]] = []  # iç fonksiyon ve kullanıldığı anlarda dışarıda emir olan adlar
        used: set[int] = set()

        def use(parts: list[ast.AST], named: set[str]) -> None:
            """Bu satırın (başka iç fonksiyonlar üzerinden de) kullandığı iç fonksiyonlar dışarıdaki adların şimdiki halini okur."""
            waiting, seen = list(parts), set()
            while waiting:
                names = {getattr(node, "id", None) for node in ast.walk(waiting.pop())}
                for place, (helper, visible) in enumerate(helpers):
                    if helper.name in names and place not in seen:
                        seen.add(place)
                        used.add(place)
                        visible |= named
                        waiting += helper.body

        def returned(block: list[ast.stmt], named: set[str], certain: bool) -> bool:
            for node in block:
                if isinstance(node, ast.FunctionDef):
                    if all(node is not helper for helper, _ in helpers):
                        helpers.append((node, set()))
                    continue
                use([part for part in ast.iter_child_nodes(node) if not isinstance(part, (ast.stmt, ast.excepthandler, ast.match_case))], named)
                if isinstance(node, ast.Return):
                    if holds(node.value) or node.value is not None and any(getattr(part, "id", None) in named for part in ast.walk(node.value)):
                        return True
                elif isinstance(node, ast.Assign):
                    made = order(node.value, named)
                    for name in (target.id for target in node.targets if isinstance(target, ast.Name)):
                        if made:
                            named.add(name)
                        elif certain:
                            named.discard(name)
                else:
                    blocks = [part for field in ("body", "orelse", "finalbody") if isinstance(part := getattr(node, field, None), list)]
                    blocks += [part.body for part in (*getattr(node, "handlers", ()), *getattr(node, "cases", ()))]
                    if isinstance(node, (ast.If, ast.Match)):  # kollardan yalnız biri çalışır: biri ötekinin verdiği adı okumaz
                        ends = [set(named) for _ in blocks]
                        if any(returned(part, end, False) for part, end in zip(blocks, ends)):
                            return True
                        named.update(*ends)
                        continue
                    before = None
                    while before != named:  # döngünün sonraki turu önceki turda verilen adı okur
                        before = set(named)
                        if any(returned(part, named, False) for part in blocks):
                            return True
                        if not isinstance(node, (ast.For, ast.While)):
                            break
            return False

        named = set(outer)
        if returned(body, named, True):
            return True
        if module and not any(isinstance(node, ast.Return) for node in body):  # stratejiyi program çağırır
            use([ast.Name(helper.name) for helper, _ in helpers], named)
        return any(scope(helper.body, visible - _own_names(helper)) for place, (helper, visible) in enumerate(helpers) if place in used)

    return bool(nodes) and scope(nodes[0].body, set(), module=True)


def _own_names(function: ast.FunctionDef) -> set[str]:
    """Fonksiyonun kendi adları (parametreleri ve içinde değer verdikleri): dışarıdaki aynı adı gizler."""
    own = {part.arg for part in ast.walk(function.args) if isinstance(part, ast.arg)}
    waiting: list[ast.AST] = list(function.body)
    while waiting:
        node = waiting.pop()
        if isinstance(node, ast.FunctionDef):
            own.add(node.name)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            own.add(node.id)
        waiting += ast.iter_child_nodes(node)
    return own


def _chosen(nodes: list[ast.AST], name: str, default: str) -> str | None:
    """`@strateji(...)`nin `name` seçimi; yazılmamışsa `default`, kodu çalıştırmadan okunamıyorsa None."""
    for call in (call for node in nodes if isinstance(node, ast.FunctionDef) for call in node.decorator_list if _calls(call, ("strateji",))):
        given = dict(zip(("ad", "parametreler", "yon", "zaman"), call.args)) | {item.arg: item.value for item in call.keywords}
        if name in given:
            return getattr(given[name], "value", None)
    return default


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
    shorted = SHORTS in code and (_assumed(row).get("shorts") != "market" or any(allow_shorts(symbol) for symbol in symbols))
    touched = {SHORTS: shorted and converted and _assumed(row).get("cash") == "rate",
               TURNS: at_open and converted and not researched and _assumed(row).get("cash") == "rate",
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
