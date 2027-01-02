"""Uzun Vade sepetleri (G-2310): hisse ve fonlar, her birinin payı.

`veri/sepetler.json` (`VELA_SEPET_DOSYASI` ile değişir): `{ad: {"yontem", "varliklar": [{"sembol", "pay"}, …]}}`.
`pay` yüzdedir, toplamı 100'dür. Yöntem "kendi": payları kullanıcı yazar; "esit": para varlıklara eşit bölünür.
`hesap` (isteğe bağlı, G-2333): paylar Hesapla'dan geldiyse `{"yontem": risk|ortalama|gorus, "gun": "2027-01-02"}`; pay elle değişince kalkar.
"""

import json
import math
import os
import threading
from datetime import date
from pathlib import Path
from typing import Any

from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted
from vela.data.symbols import load_symbols
from vela.data.user_file import read_to_change, read_to_show

DEFAULT_PATH = Path("veri") / "sepetler.json"
METHODS = ("kendi", "esit")
COMPUTED = ("risk", "ortalama", "gorus")
ASSET_CLASSES = ("hisse", "fon")  # endeks alınamaz; vadeli fiyatındaki vade geçişi getiri gibi görünür
MAX_NAME = 40
MAX_ASSETS = 50
TOLERANCE = 0.05  # üç eşit pay elle 33,33 yazılabilsin

LOCK = threading.Lock()  # aynı anda iki kayıt dosyayı bozmasın (oku-değiştir-yaz)


def baskets_path() -> Path:
    return Path(os.environ.get("VELA_SEPET_DOSYASI") or DEFAULT_PATH)


def check_synced(name: str, value: Any) -> dict[str, Any]:
    """Dosyadan ya da buluttan gelen sepetin biçimi. Sembolün bilinmesi aranmaz: daha yeni sürümden gelmiş olabilir."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Sepetin adı boş olamaz.")
    rows = value.get("varliklar") if isinstance(value, dict) else None
    if not isinstance(rows, list) or not rows or value.get("yontem") not in METHODS:
        raise ValueError(f"Geçersiz sepet: {name}")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("sembol"), str) or not _is_share(row.get("pay")):
            raise ValueError(f"Geçersiz sepet: {name}")
    return value


def _is_share(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 100


def load_baskets() -> dict[str, dict[str, Any]]:
    """Kayıtlı sepetler; bozuk olan gösterilmez (dosyada kalır)."""
    found = {}
    for name, value in (read_to_show(baskets_path()) or {}).items():
        try:
            found[name] = check_synced(name, value)
        except ValueError:
            continue
    return found


def save_basket(name: str, method: str, assets: list[dict[str, Any]], old_name: str | None = None,
                computed: dict[str, str] | None = None) -> dict[str, Any]:
    """Sepeti kaydeder. `old_name`: düzenlenen sepetin adı (yeni sepette None); ad değiştiyse yeni adla yerinde kalır.
    Geçersiz ad, yöntem, varlık ya da pay → ValueError."""
    name = name.strip()
    _check_name(name)
    with LOCK:
        stored = read_to_change(baskets_path()) or {}
        # Adı değişmeyen sepet hep kaydedilir: iki bilgisayarda "Dengeli" ve "dengeli" ayrı ayrı açılmış olabilir.
        if name != old_name and any(other != old_name and other.casefold() == name.casefold() for other in stored):
            raise ValueError(f"Bu adla bir sepet var: {name}")
        kept = stored.get(old_name) if old_name else None
        known = {row.get("sembol") for row in kept["varliklar"] if isinstance(row, dict)} \
            if isinstance(kept, dict) and isinstance(kept.get("varliklar"), list) else set()
        basket = {"yontem": method, "varliklar": checked_assets(method, assets, known), **_computed(method, computed)}
        renamed = old_name in stored and old_name != name
        if renamed:
            stored = {name if key == old_name else key: value for key, value in stored.items()}
        stored[name] = basket
        update_deleted("sepet", added=[old_name] if renamed else [], removed=[name])
        _write(stored)
    return basket


def _computed(method: str, computed: dict[str, str] | None) -> dict[str, Any]:
    """Payların hangi yöntemle ve hangi güne kadarki fiyatla hesaplandığı; elle yazılmış ya da eşit payda yoktur."""
    if computed is None or method != "kendi":
        return {}
    if computed.get("yontem") not in COMPUTED:
        raise ValueError(f"Bilinmeyen pay hesabı: {computed.get('yontem')}")
    return {"hesap": {"yontem": computed["yontem"], "gun": date.fromisoformat(computed.get("gun", "")).isoformat()}}


def _check_name(name: str) -> None:
    if not name:
        raise ValueError("Sepetin adı boş olamaz.")
    if len(name) > MAX_NAME:
        raise ValueError(f"Sepetin adı en fazla {MAX_NAME} karakter olabilir.")
    if name in (".", ".."):  # adres yolunda kaybolur: sepet silinemezdi
        raise ValueError("Sepetin adı yalnız nokta olamaz.")
    if "/" in name:
        raise ValueError('Sepetin adında "/" olamaz.')


def checked_assets(method: str, assets: list[dict[str, Any]], known: set[str]) -> list[dict[str, Any]]:
    """`known`: sepette zaten duran semboller; listede olmasalar da (yeni sürümden gelmiş) kalabilirler."""
    if method not in METHODS:
        raise ValueError(f"Bilinmeyen yöntem: {method}")
    if not assets:
        raise ValueError("Sepette en az bir varlık olmalı.")
    if len(assets) > MAX_ASSETS:
        raise ValueError(f"Sepette en fazla {MAX_ASSETS} varlık olabilir.")
    symbols = [row["sembol"] for row in assets]
    if len(set(symbols)) < len(symbols):
        raise ValueError("Aynı varlık sepette iki kez olamaz.")
    table = load_symbols()
    classes = dict(zip(table["symbol"], table["asset_class"]))
    for symbol in symbols:
        if symbol not in known and classes.get(symbol) not in ASSET_CLASSES:
            raise ValueError(f"Sepete yalnız listedeki hisse ya da fon girer: {symbol}")
    if method == "esit":
        return [{"sembol": symbol, "pay": round(100 / len(symbols), 4)} for symbol in symbols]
    if not all(_is_share(row["pay"]) for row in assets):
        raise ValueError("Her pay 0 ile 100 arasında olmalı.")
    total = sum(row["pay"] for row in assets)
    if abs(total - 100) > TOLERANCE:
        raise ValueError(f"Payların toplamı %{f'{total:.2f}'.rstrip('0').rstrip('.').replace('.', ',')}; %100 olmalı.")
    return [{"sembol": row["sembol"], "pay": row["pay"]} for row in assets]


def delete_basket(name: str) -> bool:
    """Sepeti siler; yoksa False."""
    with LOCK:
        stored = read_to_change(baskets_path()) or {}
        if name not in stored:
            return False
        del stored[name]
        update_deleted("sepet", added=[name])
        _write(stored)
    return True


def _write(stored: dict[str, Any]) -> None:
    atomic_write_text(baskets_path(), json.dumps(stored, ensure_ascii=False, indent=2))
