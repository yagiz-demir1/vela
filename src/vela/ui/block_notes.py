"""Nedensellik bloklarına bağlı yapay zekânın yazdığı notlar (G-1618).

Dosya `veri/blok_notlari.json` (`VELA_BLOK_NOT_DOSYASI`): `{sembol: [{"day", "start", "end", "sector", "text", "other", "sources", "written"}]}`.
Bir blokun tek notu olur; yenisi eskisinin yerine geçer. Kaynak bağlantısı olmayan not kaydedilmez: programın doğrulayamadığı bir
cümle, okuyanın açıp bakabileceği bir sayfaya dayanmalı.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from vela.data.atomic import atomic_write_text
from vela.data.user_file import read_to_change, read_to_show

DEFAULT_PATH = Path("veri") / "blok_notlari.json"
HOST = re.compile(r"([\w-]+\.)+[^\W\d_][\w-]+")  # son parça harfle başlar: sayılı ağ adresi haber sayfası değildir
LOCK = threading.Lock()  # aynı anda iki kayıt dosyayı bozmasın (oku-değiştir-yaz)


def notes_path() -> Path:
    return Path(os.environ.get("VELA_BLOK_NOT_DOSYASI") or DEFAULT_PATH)


def is_page(url: str) -> bool:
    """İnternetteki bir sayfanın adresi mi (http ya da https, noktalı bir site adıyla)."""
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname or "", parts.port  # geçersiz kapı numarası ValueError
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(HOST.fullmatch(host)) and not any(letter.isspace() for letter in url)


def notes(symbol: str, *, sector: bool) -> list[dict]:
    """Hissenin (ya da `sector` ile sektörünün) notları, eskiden yeniye."""
    found = (read_to_show(notes_path()) or {}).get(symbol)
    rows = [row for row in found if isinstance(row, dict) and row.get("sector") is sector] if isinstance(found, list) else []
    return sorted(rows, key=lambda row: row.get("day", ""))


def save(symbol: str, *, start: str, end: str, day: str, sector: bool, text: str, other: str, sources: list[dict]) -> dict:
    """`start`–`end`: blokun günleri, `day`: en sert günü. Kaynağı eksik not `ValueError`."""
    if not sources or not all(is_page(source["url"]) for source in sources):
        raise ValueError("Not yalnız kaynak sayfalarının bağlantısıyla kaydedilir.")
    note = {"day": day, "start": start, "end": end, "sector": sector, "text": text, "other": other, "sources": sources,
            "written": datetime.now(UTC).isoformat(timespec="seconds")}
    path = notes_path()
    with LOCK:
        kept = read_to_change(path) or {}
        rows = kept.get(symbol) if isinstance(kept.get(symbol), list) else []
        kept[symbol] = [row for row in rows if row["sector"] is not sector or not start <= row["day"] <= end] + [note]
        atomic_write_text(path, json.dumps(kept, ensure_ascii=False, indent=2))
    return note
