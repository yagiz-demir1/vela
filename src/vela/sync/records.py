"""Yerel kayıt katmanı (G-940): bilgisayardaki dosyaları eşitlenebilir tek tek kayıtlar olarak gösterir. Ağa çıkmaz.

Kayıt = (tür, anahtar) → değer:

| tür   | anahtar                        | dosya                      |
|-------|--------------------------------|----------------------------|
| ayar  | `vela.tema` gibi arayüz ayarı  | `arayuz_ayarlari.json`     |
| liste | izleme listesinin adı          | `izleme_listeleri.json`    |
| cizim | sembol (`AAPL`, `AAPL@EUR`)    | `cizimler.json`            |
| alarm | alarmın `uid`si                | `alarmlar.json`            |
| gosterge | dosya adı (`yumusak-rsi`)   | `gostergeler/<ad>.py`      |
| strateji | dosya adı (`ortalama-ustu`) | `stratejiler/<ad>.py`      |
| sepet | Uzun Vade sepetinin adı (G-2310) | `sepetler.json`           |
| alim  | Takip'e yazılan alımın kimliği (G-2321) | `alimlar.json`     |

Kurallar:
- Program hep kendi dosyalarını okur ve yazar; onları yazan kod eşitlemeyi bilmez. Değişen kayıt, dosyanın şimdiki hâli
  son eşitlenen hâlle (`veri/esitleme.json`: kaydın özeti ve buluttaki sürümü) karşılaştırılarak bulunur. Böylece
  internetsizken ya da program çökünce de hiçbir değişiklik kaybolmaz; ayrı bir kuyruk yoktur.
- Silme: silen kod bildirdiyse (`vela.data.deletions`). Bildirilmeden yok olan kayıt (kayıp ya da bozuk dosya) kayıptır:
  buluttan silinmez, geri istenir.
- Çakışma: kayıt iki tarafta da değiştiyse bu bilgisayardaki kalır (buluta son yazan o olur). Kayıt burada hiç
  eşitlenmediyse (yeni bilgisayarın ilk açılış ayarları) buluttaki geçerlidir; bulutta silinmişse buradaki kalır. Kaybeden değer iki durumda da
  `esitleme_cakisma.jsonl`'a yazılır.
- Onay: gelen kod (`confirm` türler) kendiliğinden dosyaya yazılmaz; `decide` ile eklenene ya da geri çevrilene kadar
  bekler. Çalışan kodu yalnız kullanıcı değiştirir. Silme ve kaybolan dosyanın aynı kodla geri gelmesi onay istemez.
- Uygulanamayan kayıt (yeni sürümün bilinmeyen türü ya da çizimi, bozuk yerel dosya) atılmaz; bekletilir, sonraki
  uygulamada yeniden denenir. O sırada aynı kaydın yerel değişikliği gönderilmez (buluttakini görmeden ezerdi).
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
from vela.data.deletions import deleted_keys, update_deleted
from vela.ui import alarms, baskets, drawings, saved_indicators, saved_strategies, trades, watchlists
from vela.web import ui_settings_api as settings

DEFAULT_PATH = Path("veri") / "esitleme.json"
MAX_RECORD_BYTES = 128 * 1024  # bundan büyük kayıt gönderilmez (veritabanı da reddeder)
MAX_CONFLICTS = 200  # çakışma kaydında tutulan son satır sayısı
# Bilgisayara özel ayarlar ve (ayrı onay isteyen) kod taslakları eşitlenmez.
LOCAL_SETTINGS = {
    "vela.acilis.son",  # son kalınan ekran: her sembol değişiminde yazılır
    "vela.altPanelYuksekligi",  # ekran boyuna bağlı
    "vela.rehber",
    "vela.gecmis.listeler",  # deneme numaraları bilgisayara özel: başka bilgisayarda başka kayıtları gösterirdi (G-1261)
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
class Pending:
    """`changes`: gönderilecekler; `too_large`: sınırı aşanlar; `unusable`: başka bilgisayarın
    kabul etmeyeceği kod; `lost`: silinmeden yok olanlar (buluttan geri istenir)."""

    changes: list[Change]
    too_large: list[tuple[str, str]]
    unusable: list[tuple[str, str]]
    lost: list[tuple[str, str]]


@dataclass(frozen=True)
class _Store:
    lock: AbstractContextManager
    check: Callable[[str, Any], Any]  # gelen değeri denetler, tek biçime getirir; hatalıysa ValueError
    read: Callable[[], dict[str, Any] | None]  # {anahtar: değer}; dosya yoksa None, bozuk ya da okunamıyorsa ValueError
    write: Callable[[dict[str, Any]], None]
    synced: Callable[[str], bool] = lambda key: True
    clear: Callable[[], None] | None = None  # eşitlenen kayıtları kaldırır; None: kalanlar `write` ile yazılır
    # Programın kendiliğinden yaptığı değişikliği geri alır: yalnız o değiştiyse başka yerdeki silme geçerlidir.
    undo_automatic: Callable[[Any], Any] | None = None
    confirm: Callable[[Any], str] | None = None  # gelen kod onay bekler; işlev onay ekranındaki adı verir


def _usable(store: _Store, key: str, value: Any) -> bool:
    """Kod gönderilebilir mi: elle kopyalanmış, adsız ya da izin verilmeyen kodu öbür bilgisayar sessizce geri çevirirdi."""
    if store.confirm:
        try:
            store.check(key, value)
        except (ValueError, TypeError):
            return False
    return True


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ValueError(f"Dosya okunamadı: {path.name}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Dosya bozuk: {path.name}")
    return data


def _json_store(path: Callable[[], Path], lock: AbstractContextManager, check: Callable[[str, Any], Any], **options) -> _Store:
    """Anahtarları doğrudan JSON dosyasının anahtarları olan tür."""
    return _Store(lock, check, lambda: _read_json(path()), lambda data: _write_json(path(), data, indent=1), **options)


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


def _read_alarms() -> dict[str, Any] | None:
    data = _read_json(alarms.alarms_path())
    return None if data is None else alarms.synced_records(data)


STORES = {
    "ayar": _json_store(settings.settings_path, settings.LOCK, _check_setting, synced=lambda key: key not in LOCAL_SETTINGS),
    "liste": _json_store(watchlists.lists_path, watchlists.LOCK, _check_watchlist),
    "cizim": _json_store(drawings.drawings_path, drawings.LOCK, lambda key, value: drawings.validate_drawings(value)),
    "alarm": _Store(alarms.LOCK, alarms.check_synced, _read_alarms, alarms.store_synced, clear=alarms.clear_synced,
                    undo_automatic=alarms.before_ringing),
    "gosterge": _Store(saved_indicators.LOCK, saved_indicators.check_synced, saved_indicators.read_synced,
                       saved_indicators.store_synced, confirm=lambda value: saved_indicators.read_header(value["kod"])["name"]),
    "strateji": _Store(saved_strategies.LOCK, saved_strategies.check_synced, saved_strategies.read_synced,
                       saved_strategies.store_synced, confirm=lambda value: saved_strategies.strategy_name(value["kod"])),
    "sepet": _json_store(baskets.baskets_path, baskets.LOCK, baskets.check_synced),
    "alim": _json_store(trades.trades_path, trades.LOCK, trades.check_synced),
}


def label(kind: str, key: str) -> str:
    """Kaydın ekranda görünen adı: alarmda ve alımda kimlik yerine açıklaması."""
    if kind == "alim":
        trade = trades.load_trades().get(key)
        return trades.describe(trade) if trade else key
    if kind != "alarm":
        return key
    with alarms.LOCK:
        try:
            alarm = (STORES[kind].read() or {}).get(key)
        except ValueError:
            alarm = None
    return alarms.describe(alarm) if alarm else key


def _state_path() -> Path:
    return Path(os.environ.get("VELA_ESITLEME_DOSYASI") or DEFAULT_PATH)


def _state_copy_path() -> Path:
    return _state_path().with_name("esitleme.yedek.json")


def conflicts_path() -> Path:
    return _state_path().with_name("esitleme_cakisma.jsonl")


def _read_state() -> dict[str, Any]:
    """{"kayitlar": {tür: {anahtar: [özet ya da null (silindi), sürüm]}}, "bekleyen": [uygulanamayan kayıtlar],
    "kullanici": bu bilgisayardaki verinin bağlı olduğu hesap ya da null, "son": buluttan alınan son sürüm}"""
    for path in (_state_path(), _state_copy_path()):  # kopya: asıl dosya bozulursa hesap bağı ve sürümler kaybolmasın
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            return {"kayitlar": dict(state["kayitlar"]), "bekleyen": list(state["bekleyen"]),
                    "kullanici": state.get("kullanici"), "son": int(state.get("son") or 0)}
        except FileNotFoundError:
            break
        except (ValueError, KeyError, TypeError):
            continue
    return {"kayitlar": {}, "bekleyen": [], "kullanici": None, "son": 0}


def linked_user() -> str | None:
    """Bu bilgisayardaki verinin eşitlendiği hesap; çıkış yapılınca da kalır (başka hesap girince ayırt edilsin)."""
    return _read_state()["kullanici"]


def link(user: str | None) -> None:
    """Veriyi hesaba bağlar; eşitleme geçmişi sıfırlanır, yerel dosyalara dokunulmaz."""
    with _LOCK:
        _write_state({"kayitlar": {}, "bekleyen": [], "kullanici": user, "son": 0})


def restart_sync() -> None:
    """Buluttaki veri geriye dönmüş: bilinen sürümler geçersizdir, buradaki kayıtlar geçerli kalıp yeniden gönderilir.

    Bilinen kayıt boş özet ve 0 sürümüyle tutulur: hem "değişti" sayılır hem de çakışmada bu bilgisayardaki kalır.
    """
    with _LOCK:
        state = _read_state()
        kept: dict[str, dict[str, list]] = {}
        for kind, known in state["kayitlar"].items():
            store = STORES.get(kind)
            try:
                here = (store.read() or {}).keys() | deleted_keys(kind) if store else set()
            except ValueError:
                here = known.keys()
            kept[kind] = {key: ["", 0] for key in known if key in here}
        _write_state({"kayitlar": kept, "bekleyen": [], "kullanici": state["kullanici"], "son": 0})


def last_pulled() -> int:
    return _read_state()["son"]


def set_last_pulled(version: int) -> None:
    with _LOCK:
        state = _read_state()
        state["son"] = version
        _write_state(state)


def local_counts() -> dict[str, int]:
    """Tür başına eşitlenebilir yerel kayıt sayısı. Bozuk dosya → ValueError."""
    counts = {}
    for kind, store in STORES.items():
        with store.lock:
            counts[kind] = sum(1 for key in (store.read() or {}) if store.synced(key))
    return counts


def clear_local() -> list[tuple[str, str]]:
    """Eşitlenebilir yerel kayıtları kaldırır (yerlerine hesaptakiler gelecek); silme sayılmaz. Önce yedek alınır.
    Gönderilemeyen kod kalır: hesaptan geri gelemezdi.
    Dosyalardan biri bozuksa ValueError; hiçbiri değişmez. Döner: kaldırılan (tür, anahtar) kayıtları."""
    removed = []
    for store in STORES.values():
        with store.lock:
            store.read()
    for kind, store in STORES.items():
        with store.lock:
            data = store.read()
            if data:
                gone = {key for key, value in data.items() if store.synced(key) and _usable(store, key, value)}
                removed += [(kind, key) for key in data if key in gone]
                if store.clear:
                    store.clear()
                else:
                    store.write({key: value for key, value in data.items() if key not in gone})
    return removed


def _json(value: Any, **options) -> str:
    """Okunur JSON; dosyaya yazılamayan yarım karakter (tek kalmış `\\ud83d`) kaçışlı yazılır."""
    return json.dumps(value, ensure_ascii=False, **options).encode("utf-8", "backslashreplace").decode("utf-8")


def _write_json(path: Path, value: Any, **options) -> None:
    atomic_write_text(path, _json(value, **options))


def _write_state(state: dict[str, Any]) -> None:
    for path in (_state_path(), _state_copy_path()):
        _write_json(path, state, sort_keys=True)


def record_text(value: Any) -> str:
    """Buluta giden metin; boyut sınırı ve özet de bununla hesaplanır."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(value: Any) -> str:
    return hashlib.sha256(record_text(value).encode("utf-8", "surrogatepass")).hexdigest()


def pending_changes() -> Pending:
    """Son eşitlemeden beri bu bilgisayarda değişen kayıtlar."""
    result = Pending([], [], [], [])
    with _LOCK:
        state = _read_state()
        waiting = {(row[0], row[1]) for row in state["bekleyen"]}
        for kind, store in STORES.items():
            with store.lock:  # Windows'ta okunan dosyanın yerine yenisi konamaz
                try:
                    data = store.read() or {}
                except ValueError:
                    continue  # bozuk dosya: kullanıcı ya da yedek düzeltene kadar dokunulmaz
                deleted = deleted_keys(kind)
                if back := deleted & data.keys():  # yedekten geri gelmiş: artık silinmiş sayılmaz
                    update_deleted(kind, removed=back)
            known = state["kayitlar"].get(kind, {})
            for key, value in sorted(data.items()):
                digest, version = known.get(key, (None, 0))
                if not store.synced(key) or (kind, key) in waiting or _digest(value) == digest:
                    continue
                if len(record_text(value).encode("utf-8", "surrogatepass")) > MAX_RECORD_BYTES:
                    result.too_large.append((kind, key))
                elif not _usable(store, key, value):
                    result.unusable.append((kind, key))
                else:
                    result.changes.append(Change(kind, key, value, False, version))
            for key, (digest, version) in sorted(known.items()):
                if digest is None or key in data or (kind, key) in waiting:
                    continue
                if key in deleted:
                    result.changes.append(Change(kind, key, None, True, version))
                else:
                    result.lost.append((kind, key))
    return result


def mark_synced(sent: list[tuple[Change, int]]) -> None:
    """Bulutun kabul ettiği değişiklikler ve aldıkları sürüm. Gönderirken yeniden değişen kayıt beklemede kalır."""
    with _LOCK:
        state = _read_state()
        for change, version in sent:
            known = state["kayitlar"].setdefault(change.kind, {})
            if version <= known.get(change.key, (None, 0))[1]:
                continue  # onay gecikti; bu arada daha yeni bulut sürümü uygulandı
            known[change.key] = [None if change.deleted else _digest(change.value), version]
            if change.deleted:
                update_deleted(change.kind, removed=[change.key])
        _write_state(state)


@dataclass(frozen=True)
class Incoming:
    """Onay bekleyen kod. `code`: gelen; `current`: bu bilgisayardaki (yoksa None)."""

    kind: str
    key: str
    version: int
    name: str
    code: str
    current: str | None


def incoming() -> list[Incoming]:
    """Kullanıcının kararını bekleyen kodlar. Bu sürümün kabul etmediği kod listelenmez, beklemeye devam eder."""
    result = []
    with _LOCK:
        for kind, key, value, deleted, version in _read_state()["bekleyen"]:
            store = STORES.get(kind)
            if deleted or not (store and store.confirm):
                continue
            try:
                store.check(key, value)
                with store.lock:
                    here = (store.read() or {}).get(key)
            except (ValueError, TypeError):
                continue
            result.append(Incoming(kind, key, version, store.confirm(value), value["kod"], here and here["kod"]))
    return sorted(result, key=lambda item: (item.kind, item.name.lower()))


def decide(kind: str, key: str, version: int, accept: bool) -> list[tuple[str, str]]:
    """Kullanıcının gelen kodla ilgili kararı. Döner: dosyaya yazılan (tür, anahtar) kayıtları.

    `version` görülen sürümdür: bu arada daha yenisi geldiyse hiçbir şey yapılmaz, yenisi onay bekler.
    Geri çevrilince buradaki kod aynen kalır ve bu sürüm yeniden sorulmaz; buradaki kod gönderilmemişse gönderilir,
    değişmemişse buluttaki yerinde kalır."""
    with _LOCK:
        if not any((item.kind, item.key, item.version) == (kind, key, version) for item in incoming()):
            return []
        if accept:
            return apply_remote([], accepted=(kind, key))["uygulanan"]
        state = _read_state()
        store = STORES[kind]
        with store.lock:
            here = (store.read() or {}).get(key)
        value = next(row[2] for row in state["bekleyen"] if (row[0], row[1]) == (kind, key))
        known = state["kayitlar"].setdefault(kind, {})
        digest = None if here is None else _digest(here)
        changed = digest is not None and digest != known.get(key, (None, 0))[0]
        if changed:  # buradaki gönderilince buluttakinin yerine geçer
            _log_conflicts([_loser(kind, key, "bulut", version, value)])
        known[key] = ["" if changed else digest, version]
        state["bekleyen"] = [row for row in state["bekleyen"] if (row[0], row[1]) != (kind, key)]
        _write_state(state)
    return []


def apply_remote(records: list[RemoteRecord], accepted: tuple[str, str] | None = None) -> dict[str, list[tuple[str, str]]]:
    """Buluttan gelen kayıtları dosyalara yazar. Döner: (tür, anahtar) listeleri: uygulanan, cakisan, bekleyen.
    `accepted`: kullanıcının eklediği kod (`decide`)."""
    applied: list[tuple[str, str]] = []
    conflicts: list[dict[str, Any]] = []
    waiting: list[RemoteRecord] = []
    with _LOCK:
        state = _read_state()
        newest: dict[tuple[str, str], RemoteRecord] = {}
        for record in [*(RemoteRecord(*row) for row in state["bekleyen"]), *records]:
            old = newest.get((record.kind, record.key))
            if old is None or record.version > old.version:
                newest[record.kind, record.key] = record
        for kind in dict.fromkeys(record.kind for record in newest.values()):
            group = [record for record in newest.values() if record.kind == kind]
            if kind not in STORES:
                waiting += group
                continue
            _apply_kind(kind, group, state["kayitlar"].setdefault(kind, {}), applied, conflicts, waiting,
                        accepted)
        state["bekleyen"] = [[r.kind, r.key, r.value, r.deleted, r.version] for r in waiting]
        _write_state(state)  # en son: yarıda kalırsa kayıtlar yeniden gelir, aynı değer iki kez yazılmış olur
    return {"uygulanan": applied, "cakisan": [(row["tur"], row["anahtar"]) for row in conflicts],
            "bekleyen": [(record.kind, record.key) for record in waiting]}


def _apply_kind(kind: str, group: list[RemoteRecord], known: dict[str, list], applied: list[tuple[str, str]],
                conflicts: list[dict[str, Any]], waiting: list[RemoteRecord], accepted: tuple[str, str] | None) -> None:
    store = STORES[kind]
    with store.lock:
        try:
            data = store.read() or {}
        except ValueError:
            waiting += group
            return
        deleted = deleted_keys(kind)
        written: list[str] = []
        losers: list[dict[str, Any]] = []
        replaced: list[dict[str, Any]] = []  # ezilen ya da silinen kod: çakışma değildir ama metni saklanır
        for record in group:
            key = record.key
            keep_local = key in known or record.deleted  # hiç eşitlenmemiş yerel kayıt, eski bir silme yüzünden gitmesin
            old_digest, old_version = known.get(key, (None, 0))
            lost = old_digest is not None and key not in data and key not in deleted
            if not store.synced(key) or record.version < old_version or (record.version == old_version and not lost):
                continue
            try:
                value = None if record.deleted else store.check(key, record.value)
            except (ValueError, TypeError, OverflowError):
                waiting.append(record)
                continue
            digest = None if record.deleted else _digest(value)
            local = _digest(data[key]) if key in data else None
            if store.confirm and local != digest:
                if digest not in (None, old_digest):  # buradaki silinmiş olsa da sorulur: gelen kod görülmeden gitmesin
                    if accepted != (kind, key):
                        waiting.append(record)
                        continue
                    old_digest = local  # kullanıcı gördü ve seçti: çakışma sorulmaz
                if local is not None and local == old_digest:
                    replaced.append(_loser(kind, key, "bilgisayar", record.version, data[key]))
            known[key] = [digest, record.version]
            if local == digest:
                continue
            if record.deleted and key in data and store.undo_automatic and _digest(store.undo_automatic(data[key])) == old_digest:
                local = old_digest
            if local != old_digest and not lost:
                losers.append(_loser(kind, key, "bulut" if keep_local else "bilgisayar", record.version,
                                     record.value if keep_local else data[key]))
                if keep_local:
                    continue
            written.append(key)
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        _log_conflicts(losers + replaced)  # dosyadan önce: ezilen değer önce saklanır
        conflicts += losers
        if written:
            store.write(data)
            update_deleted(kind, removed=written)
            applied += [(kind, key) for key in written]


def _loser(kind: str, key: str, side: str, version: int, value: Any) -> dict[str, Any]:
    return {"zaman": datetime.now(UTC).isoformat(timespec="seconds"), "tur": kind, "anahtar": key, "kaybeden": side,
            "surum": version, "deger": value}


def _log_conflicts(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    path = conflicts_path()
    # splitlines değil: metindeki U+2028 gibi işaretler satırı bölmesin.
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n") if path.is_file() else []
    lines += [_json(row) for row in rows]
    atomic_write_text(path, "\n".join(lines[-MAX_CONFLICTS:]) + "\n")
