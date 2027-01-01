"""Sert hareketlerin okunmuş sebepleri (G-2000): `static/sirket-sebepleri.json.gz`.

Her hissenin şirkete özel sert hareketleri (`sharp_moves`) için o günlerin bütün GDELT haberleri arandı. Sebep yalnız başlık ya da özeti hareketi
açıklıyorsa yazıldı; "sebep bulunamadı" kalan dönem dosyada yoktur. Satır: [ilk gün, son gün, yön, tür, ad, kesin mi, basının başlığı, adresi,
ilk görüldüğü dakika (UTC)]. "Kesin" (1): başlık hareketi kendisi anlatıyor; 0: aynı günün, hareketle aynı yönde haberi.
`static/sebep-turleri.json`: türün üç dildeki adı, ikincisi özel adlıdır (`{x}`: teklifi veren şirket, notu değiştiren banka, ilaç).
Satırın adı sözlükse olayın kendi yazılmış adıdır. KAP bildirimi dosyaya girmez: onu program kullanıcının bilgisayarında kendisi eşler.
"""

from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

from vela.causal.sharp_moves import SharpMove

STATIC = Path(__file__).parents[1] / "web" / "static"
REASONS_FILE, TYPES_FILE = STATIC / "sirket-sebepleri.json.gz", STATIC / "sebep-turleri.json"
UNTIL = "2026-12-26"  # haberi okunan son gün
FIELDS = ("first", "last", "sign", "type", "name", "sure", "headline", "url", "time")


@lru_cache(maxsize=1)
def _files() -> tuple[dict[str, list], dict[str, list[dict]]]:
    return json.loads(gzip.decompress(REASONS_FILE.read_bytes())), json.loads(TYPES_FILE.read_text(encoding="utf-8"))


def title(types: dict[str, list[dict]], code: str, name: str | dict | None) -> dict[str, str]:
    if isinstance(name, dict):
        return name
    plain, *named = types[code]
    return {language: text.format(x=name) for language, text in named[0].items()} if name and named else plain


def of(symbol: str) -> list[dict] | None:
    """Eskiden yeniye; hisse okunmadıysa None."""
    reasons, types = _files()
    if symbol not in reasons:
        return None
    rows = [dict(zip(FIELDS, row, strict=True)) for row in reasons[symbol]]
    return [{**row, "sure": bool(row["sure"]), "title": title(types, row["type"], row["name"])} for row in rows]


def match(days: pd.DatetimeIndex, move: SharpMove, sign: float, rows: list[dict]) -> dict | None:
    """Dönemin sebebi: aynı yönde, iki dönemden uzununun en az yarısı ortak; en çok ortak olan. Fiyatlar sonradan düzeltilince dönem bir gün
    kayabilir. Bir sebep tek dönemindir: kullanılanı çağıran listeden çıkarır."""
    best, most = None, 0.0
    for row in rows:
        if row["sign"] * sign <= 0:
            continue
        first, last = pd.Timestamp(row["first"]), pd.Timestamp(row["last"])
        length, own, common = ((days.searchsorted(b, "right") - days.searchsorted(a)) for a, b in
                               ((move.first, move.last), (first, last), (max(first, move.first), min(last, move.last))))
        if common > 0 and (share := common / max(length, own)) >= 0.5 and share > most:
            best, most = row, share
    return best
