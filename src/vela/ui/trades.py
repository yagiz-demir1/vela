"""Uzun Vade → Takip: kullanıcının elle yazdığı gerçek alım ve satımlar (G-2321). Aracı kuruma bağlanmaz, emir göndermez.

`veri/alimlar.json` (`VELA_ALIM_DOSYASI` ile değişir): `{kimlik: {"tarih", "sembol", "yon", "adet", "fiyat", "masraf"}}`.
`yon`: "al" ya da "sat". Fiyat ve masraf varlığın kendi fiyat birimindedir (Londra hisselerinde peni).
"""

import json
import math
import os
import threading
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Callable

from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted
from vela.data.symbols import load_symbols
from vela.data.user_file import read_to_change, read_to_show
from vela.ui.baskets import ASSET_CLASSES

DEFAULT_PATH = Path("veri") / "alimlar.json"
SIDES = ("al", "sat")
FIRST_DAY = "1980-01-01"
MAX_NUMBER = 1e12
MAX_TRADES = 5000

LOCK = threading.Lock()  # aynı anda iki kayıt dosyayı bozmasın (oku-değiştir-yaz)


def trades_path() -> Path:
    return Path(os.environ.get("VELA_ALIM_DOSYASI") or DEFAULT_PATH)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= MAX_NUMBER


def check_synced(key: str, value: Any) -> dict[str, Any]:
    """Dosyadan ya da buluttan gelen kaydın biçimi. Sembolün bilinmesi aranmaz: daha yeni sürümden gelmiş olabilir."""
    try:
        good = (bool(key.strip()) and bool(value["sembol"].strip()) and value["yon"] in SIDES
                and date.fromisoformat(value["tarih"]).isoformat() == value["tarih"]
                and all(_is_number(value[name]) for name in ("adet", "fiyat", "masraf")) and value["adet"] > 0 and value["fiyat"] > 0)
    except (AttributeError, KeyError, TypeError, ValueError):
        good = False
    if not good:
        raise ValueError(f"Geçersiz alım kaydı: {key}")
    return value


def load_trades() -> dict[str, dict[str, Any]]:
    """Kayıtlı işlemler, eskiden yeniye; bozuk olan gösterilmez (dosyada kalır)."""
    found = {}
    for key, value in (read_to_show(trades_path()) or {}).items():
        try:
            found[key] = check_synced(key, value)
        except ValueError:
            continue
    return in_order(found)


def in_order(trades: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Güne göre; aynı gün önce alım (gün içindeki sıra yazılmaz)."""
    return dict(sorted(trades.items(), key=lambda item: (item[1]["tarih"], SIDES.index(item[1]["yon"]))))


def checked(trade: dict[str, Any], kept: dict[str, Any] | None = None) -> dict[str, Any]:
    """Formdan gelen kayıt; hatalıysa nedenini söyleyen ValueError. `kept`: düzenlenen kaydın eski hali."""
    day, symbol = trade["tarih"], trade["sembol"]
    try:
        right = date.fromisoformat(day).isoformat() == day
    except ValueError:
        right = False
    if not right or day < FIRST_DAY:
        raise ValueError("Geçerli bir tarih yaz.")
    if day > date.today().isoformat():
        raise ValueError("Tarih bugünden sonra olamaz.")
    table = load_symbols()
    kind = dict(zip(table["symbol"], table["asset_class"])).get(symbol)
    if kind not in ASSET_CLASSES and symbol != (kept or {}).get("sembol"):
        raise ValueError(f"Yalnız listedeki hisse ya da fon yazılır: {symbol}")
    if trade["yon"] not in SIDES:
        raise ValueError(f"Bilinmeyen yön: {trade['yon']}")
    for name, text in (("adet", "Adet"), ("fiyat", "Fiyat")):
        if not _is_number(trade[name]) or trade[name] <= 0:
            raise ValueError(f"{text} sıfırdan büyük olmalı.")
    if not _is_number(trade["masraf"]):
        raise ValueError("Masraf eksi olamaz.")
    return {name: trade[name] for name in ("tarih", "sembol", "yon", "adet", "fiyat", "masraf")}


def save_trade(trade: dict[str, Any], key: str | None = None, check: Callable[[dict[str, dict]], None] | None = None) -> str:
    """Kaydı yazar, kimliğini döndürür. `key`: düzenlenen kayıt; yoksa (bu arada silinmiş) KeyError. `check(kayıtlar)`:
    kilit içinde çalışır, uygun değilse ValueError verir (aynı anda iki satış birlikte elde olanı aşmasın)."""
    with LOCK:
        stored = read_to_change(trades_path()) or {}
        if key is not None and key not in stored:
            raise KeyError(key)
        if key is None and len(stored) >= MAX_TRADES:
            raise ValueError(f"En fazla {MAX_TRADES} kayıt tutulur.")
        row = checked(trade, stored.get(key) if key and isinstance(stored.get(key), dict) else None)
        if check:
            check(load_trades())
        key = key or uuid.uuid4().hex[:12]
        stored[key] = row
        _write(stored)
    return key


def delete_trade(key: str) -> bool:
    """Kaydı siler; yoksa False."""
    with LOCK:
        stored = read_to_change(trades_path()) or {}
        if key not in stored:
            return False
        del stored[key]
        update_deleted("alim", added=[key])
        _write(stored)
    return True


def describe(trade: dict[str, Any]) -> str:
    """Eşitleme ekranındaki adı."""
    return f"{trade['tarih']} {trade['sembol']} {trade['yon']} {trade['adet']:g}"


def _write(stored: dict[str, Any]) -> None:
    atomic_write_text(trades_path(), json.dumps(stored, ensure_ascii=False, indent=2))
