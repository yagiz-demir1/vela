"""Yerel kayıt katmanı (G-923): bilgisayardaki dosyaları eşitlenebilir tek tek kayıtlar olarak gösterir. Ağa çıkmaz.

Kayıt = (tür, anahtar) → değer:

| tür   | anahtar                        | dosya                      |
|-------|--------------------------------|----------------------------|
| ayar  | `vela.tema` gibi arayüz ayarı  | `arayuz_ayarlari.json`     |
| liste | izleme listesinin adı          | `izleme_listeleri.json`    |
| cizim | sembol (`AAPL`, `AAPL@EUR`)    | `cizimler.json`            |

Kurallar:
- Program hep kendi dosyalarını okur ve yazar; onları yazan kod eşitlemeyi bilmez. Değişen kayıt, dosyanın şimdiki hâli
  son eşitlenen hâlle (`veri/esitleme.json`: kaydın özeti ve buluttaki sürümü) karşılaştırılarak bulunur. Böylece
  internetsizken ya da program çökünce de hiçbir değişiklik kaybolmaz; ayrı bir kuyruk yoktur.
- Silme: daha önce eşitlenmiş kayıt dosyada artık yoksa. Dosyanın kendisi yoksa ya da bozuksa silme sayılmaz.
- Çakışma: kayıt iki tarafta da değiştiyse bu bilgisayardaki kalır (buluta son yazan o olur), buluttaki değer
  `esitleme_cakisma.jsonl`'a yazılır.
- Uygulanamayan kayıt (yeni sürümün bilinmeyen türü ya da çizimi, bozuk yerel dosya) atılmaz; bekletilir, sonraki
  uygulamada yeniden denenir.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable

from vela.data.atomic import atomic_write_text
from vela.ui import drawings, watchlists
from vela.web import ui_settings_api as settings

DEFAULT_PATH = Path("veri") / "esitleme.json"
MAX_RECORD_BYTES = 128 * 1024  # bundan büyük kayıt gönderilmez (veritabanı da reddeder)
MAX_CONFLICTS = 200  # çakışma kaydında tutulan son satır sayısı
# Bilgisayara özel ayarlar ve (ayrı onay isteyen) kod taslakları eşitlenmez.
LOCAL_SETTINGS = {
    "vela.acilis.son",  # son kalınan ekran: her sembol değişiminde yazılır
    "vela.altPanelYuksekligi",  # ekran boyuna bağlı
    "vela.rehber",
    "vela.strateji.kod",
    "vela.arastirma.kod",
}
_LOCK = threading.RLock()


@dataclass(frozen=True)
class Change:
    """Buluta gönderilecek kayıt. `version`: bu bilgisayarın son gördüğü bulut sürümü (0: hiç eşitlenmedi)."""

    kind: str
    key: str
    value: Any  # silindiyse None
    deleted: bool
    version: int


@dataclass(frozen=True)
class RemoteRecord:
    """Buluttan gelen kayıt."""

    kind: str
    key: str
    value: Any
    deleted: bool
    version: int


@dataclass(frozen=True)
class _Store:
    path: Callable[[], Path]
    lock: AbstractContextManager
    check: Callable[[str, Any], Any]  # gelen değeri denetler, tek biçime getirir; hatalıysa ValueError
    synced: Callable[[str], bool] = lambda key: True


def _check_setting(key: str, value: Any) -> str:
    if not key.startswith(settings.PREFIX) or not isinstance(value, str):
        raise ValueError(f"Geçersiz ayar: {key}")
    return value


def _check_watchlist(key: str, value: Any) -> list[str]:
    if not key.strip() or key in watchlists.BUILTIN:
        raise ValueError(f"Geçersiz liste adı: {key!r}")
    if not isinstance(value, list) or not all(isinstance(symbol, str) for symbol in value):
        raise ValueError(f"Liste sembollerden oluşmalı: {key}")
    return value


STORES = {
    "ayar": _Store(settings.settings_path, settings.LOCK, _check_setting, lambda key: key not in LOCAL_SETTINGS),
    "liste": _Store(watchlists.lists_path, watchlists.LOCK, _check_watchlist),
    "cizim": _Store(drawings.drawings_path, drawings.LOCK, lambda key, value: drawings.validate_drawings(value)),
}


def _state_path() -> Path:
    return Path(os.environ.get("VELA_ESITLEME_DOSYASI") or DEFAULT_PATH)


def conflicts_path() -> Path:
    return _state_path().with_name("esitleme_cakisma.jsonl")


def _read_state() -> dict[str, Any]:
    """{"kayitlar": {tür: {anahtar: [özet ya da null (silindi), sürüm]}}, "bekleyen": [uygulanamayan kayıtlar]}"""
    try:
        state = json.loads(_state_path().read_text(encoding="utf-8"))
        return {"kayitlar": dict(state["kayitlar"]), "bekleyen": list(state["bekleyen"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"kayitlar": {}, "bekleyen": []}


def _write_state(state: dict[str, Any]) -> None:
    atomic_write_text(_state_path(), json.dumps(state, ensure_ascii=False, sort_keys=True))


def _text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value: Any) -> str:
    return hashlib.sha256(_text(value).encode()).hexdigest()


def _read_file(store: _Store) -> dict[str, Any] | None:
    """Dosyanın kayıtları; dosya yoksa None. Bozuk ya da okunamayan dosya → ValueError."""
    try:
        data = json.loads(store.path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError(f"Dosya okunamadı: {store.path().name}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Dosya bozuk: {store.path().name}")
    return data


def pending_changes() -> tuple[list[Change], list[tuple[str, str]]]:
    """Son eşitlemeden beri bu bilgisayarda değişen kayıtlar ve gönderilemeyecek kadar büyük olanların (tür, anahtar)'ı."""
    changes: list[Change] = []
    too_large: list[tuple[str, str]] = []
    with _LOCK:
        known_kinds = _read_state()["kayitlar"]
        for kind, store in STORES.items():
            try:
                data = _read_file(store)
            except ValueError:
                continue  # bozuk dosya: hiçbir kaydı silinmiş ya da değişmiş sayılmaz
            if data is None:
                continue
            known = known_kinds.get(kind, {})
            for key, value in sorted(data.items()):
                digest, version = known.get(key, (None, 0))
                if not store.synced(key) or _digest(value) == digest:
                    continue
                if len(_text(value).encode()) > MAX_RECORD_BYTES:
                    too_large.append((kind, key))
                else:
                    changes.append(Change(kind, key, value, False, version))
            changes += [Change(kind, key, None, True, version) for key, (digest, version) in sorted(known.items())
                        if digest is not None and key not in data]
    return changes, too_large


def mark_synced(sent: list[tuple[Change, int]]) -> None:
    """Bulutun kabul ettiği değişiklikler ve aldıkları sürüm. Gönderirken yeniden değişen kayıt beklemede kalır."""
    with _LOCK:
        state = _read_state()
        for change, version in sent:
            digest = None if change.deleted else _digest(change.value)
            state["kayitlar"].setdefault(change.kind, {})[change.key] = [digest, version]
        _write_state(state)


def apply_remote(records: list[RemoteRecord]) -> dict[str, list[tuple[str, str]]]:
    """Buluttan gelen kayıtları dosyalara yazar. Döner: (tür, anahtar) listeleri: uygulanan, cakisan, bekleyen."""
    result: dict[str, list[tuple[str, str]]] = {"uygulanan": [], "cakisan": [], "bekleyen": []}
    with _LOCK:
        state = _read_state()
        newest: dict[tuple[str, str], RemoteRecord] = {}
        for record in [*(RemoteRecord(*row) for row in state["bekleyen"]), *records]:
            old = newest.get((record.kind, record.key))
            if old is None or record.version > old.version:
                newest[record.kind, record.key] = record
        waiting: list[RemoteRecord] = []
        conflicts: list[RemoteRecord] = []
        for kind in dict.fromkeys(record.kind for record in newest.values()):
            group = [record for record in newest.values() if record.kind == kind]
            if kind not in STORES:
                waiting += group
                continue
            _apply_kind(kind, group, state["kayitlar"].setdefault(kind, {}), result["uygulanan"], conflicts, waiting)
        _log_conflicts(conflicts)
        result["cakisan"] = [(record.kind, record.key) for record in conflicts]
        result["bekleyen"] = [(record.kind, record.key) for record in waiting]
        state["bekleyen"] = [[r.kind, r.key, r.value, r.deleted, r.version] for r in waiting]
        _write_state(state)  # en son: yarıda kalırsa kayıtlar yeniden gelir, aynı değer iki kez yazılmış olur
    return result


def _apply_kind(kind: str, group: list[RemoteRecord], known: dict[str, list], applied: list[tuple[str, str]],
                conflicts: list[RemoteRecord], waiting: list[RemoteRecord]) -> None:
    store = STORES[kind]
    with store.lock:
        try:
            on_disk = _read_file(store)
        except ValueError:
            waiting += group
            return
        data = dict(on_disk or {})
        written: dict[str, Any] = {}  # anahtar → yeni değer; None: silindi
        for record in group:
            key = record.key
            old_digest, old_version = known.get(key, (None, 0))
            if not store.synced(key) or record.version <= old_version:
                continue
            try:
                value = None if record.deleted else store.check(key, record.value)
            except ValueError:
                waiting.append(record)
                continue
            digest = None if record.deleted else _digest(value)
            local = _digest(data[key]) if key in data else None
            known[key] = [digest, record.version]
            if local == digest:
                continue
            # Dosya hiç yoksa kaydın yokluğu kullanıcının silmesi değildir.
            if local != old_digest and on_disk is not None:
                conflicts.append(record)
                continue
            written[key] = value
            applied.append((kind, key))
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        if not written:
            return
        if kind == "ayar":
            settings.announce(written)  # dosyadan önce: yoksa açık sayfa eski değeri geri yazar
        atomic_write_text(store.path(), json.dumps(data, ensure_ascii=False, indent=1))


def _log_conflicts(conflicts: list[RemoteRecord]) -> None:
    if not conflicts:
        return
    path = conflicts_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    moment = datetime.now(UTC).isoformat(timespec="seconds")
    lines += [json.dumps({"zaman": moment, "tur": r.kind, "anahtar": r.key, "deger": r.value, "silindi": r.deleted,
                          "surum": r.version}, ensure_ascii=False) for r in conflicts]
    atomic_write_text(path, "\n".join(lines[-MAX_CONFLICTS:]) + "\n")
