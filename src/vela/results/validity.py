"""Sonradan düzeltilen veriyle ya da hesapla üretilmiş sonuçların etiketi (G-2124). Kayıt ve rakamları değişmez, silinmez.

- "eski": bilinen bir veri düzeltmesi bu testi etkileyebilir; `reasons` hangisi olduğunu yazar,
- "bilinmiyor": etkilenen bir düzeltme yok, ama kaydın sürüm damgası da (G-2123) yok; ya da kurlu test fiyat paketi olmadan yapıldı.
Damgalı kayıt program düzeltmelerinden sonradır; yalnız kur düzeltmesinden önceki bir fiyat paketiyle ya da G-2249'dan önceki
sürümde kısmi pozisyonla üretildiyse "eski"dir.
"""

import json
import sqlite3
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
# Damga yazan, ama G-2249'dan önceki programlar: yayımlanan 9d93054 ve kaynak koddan çalıştırılabilen ana dal kayıtları.
FREE_BALANCING = frozenset(("d051f83 e57c595 249dcc7 6f15cf0 9d93054 2da285e 760e3d0 c4f8b19 13949ab 10dad5b 222e4d1 8f94a6e"
                            " a0dfa80 d8f090c e9a5e2d 7dfb711 82dd0a1 d33845a 3273dac 2b504f9 9401fe0 e3f3b5e 85a5504 957daf7").split())
MACRO = "Enflasyon, işsizlik ya da büyüme verisi açıklanmadan önce görünüyordu."


def macro_users(db_path: str) -> set[int | str]:
    """Kodu `MACRO_NAMES`'ten birini kullanan damgasız kayıtların kimlikleri (atölye adayı: "atolye-<aday>"); yorum ve metin
    sayılmaz."""
    uses = "(" + " OR ".join(f"instr(code, '{name}')" for name in MACRO_NAMES) + ")"
    queries = (("", f"SELECT id, code FROM history WHERE app_version IS NULL AND {uses}"),
               ("atolye-", "SELECT c.id, c.code FROM research_candidates c JOIN research_sessions s ON s.id = c.session_id"
                           f" WHERE s.app_version IS NULL AND c.result IS NOT NULL AND {uses}"))
    found: set[int | str] = set()
    with closing(sqlite3.connect(db_path, timeout=30)) as conn:
        for prefix, query in queries:
            try:
                found.update(f"{prefix}{number}" if prefix else number for number, code in conn.execute(query)
                             if uses_macro(code))
            except sqlite3.OperationalError:  # tablo henüz kurulmamış
                continue
    return found


def no_pack(version: str | None) -> bool:
    """Paketsiz ölçümde kurlar bu programla indirilmiş de olabilir, diskteki eski dosyadan da: kayıt bunu söylemez."""
    return (version or "").startswith("yok")


@lru_cache(maxsize=8192)
def uses_macro(code: str | None) -> bool:
    return bool(names_in(code or "", MACRO_NAMES))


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


def before_partial_fix(row: dict) -> bool:
    """Damgalı kayıt, kısmi pozisyonun dengelenmesi maliyetsizken mi üretildi (G-2249)?"""
    return (row.get("app_version") or "")[:7] in FREE_BALANCING and sized(row)


def label(row: dict, symbols: list[str], converted: bool, macro: bool) -> dict | None:
    """Kaydın etiketi: {"state": "eski" | "bilinmiyor", "reasons": [...]}; düzeltmelerin dokunmadığı damgalı kayıtta None.

    `symbols`: testteki semboller, `converted`: sonuç başka para birimine çevrildi, `macro`: `macro_users`'ta."""
    rates = converted or any(symbol.endswith("=X") for symbol in symbols)
    alone = len(symbols) == 1 or row.get("kind") == "capraz"  # çapraz testte portföy yoktur, her sembol tek başınadır
    # liste testinin sembol satırları da tek sembol testidir
    partial = [PARTIAL] if (alone or row.get("kind") == "toplu") and sized(row) and _paid(row) else []
    if row.get("app_version"):
        reasons = [FX] if rates and old_pack(row.get("data_version")) else []
        reasons += partial if before_partial_fix(row) else []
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
    if macro:
        reasons.append(MACRO)
    if not alone and _paid(row):
        reasons.append(REBALANCING)
    reasons += partial
    return {"state": "eski" if reasons else "bilinmiyor", "reasons": reasons}


def try_again(label: dict | None, old_currency: bool) -> bool:
    """Etiketli (`label`) deneme düzeltilmiş veriyle yeniden ölçülsün mü (G-2124)? Yalnız dengeleme maliyeti düzeldiyse hayır: fark küçük, her
    ölçüm bir denemedir (G-2129, G-2257). `old_currency`: kur paketi henüz eski, yeniden ölçüm de aynı yanlış kuru okur."""
    waiting = {REBALANCING, PARTIAL} | ({FX} if old_currency else set())
    return bool(set((label or {}).get("reasons", ())) - waiting)
