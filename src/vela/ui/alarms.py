"""Fiyat, koşul ve strateji alarmları kayıt ve tetiklenme modülü (G-133).

Kullanıcının alarmları ve tetiklenen olaylar `veri/alarmlar.json` dosyasında
saklanır (`VELA_ALARM_DOSYASI` ortam değişkeni ile özelleştirilebilir).
"""

from datetime import datetime
import functools
import json
import os
import threading
from pathlib import Path
from typing import Any

import pandas as pd

from vela.indicators.formula import evaluate, parse_formula
from vela.data.atomic import atomic_write_text
from vela.data.user_file import read_to_change, read_to_show

DEFAULT_PATH = Path("veri") / "alarmlar.json"
LOCK = threading.Lock()


def _path() -> Path:
    return Path(os.environ.get("VELA_ALARM_DOSYASI") or DEFAULT_PATH)


def _locked(change):
    """Dosyayı değiştiren işler sırayla: aynı anda iki istek birbirinin kaydını silmesin (oku-değiştir-yaz)."""
    @functools.wraps(change)
    def run(*args, **kwargs):
        with LOCK:
            return change(*args, **kwargs)
    return run


def _read_store(change: bool = False) -> dict[str, Any]:
    """Alarm dosyası; dosya yoksa ya da okunamıyorsa boş yapı. `change`: üzerine yazılacak, okunamıyorsa `FileBusy`."""
    data = (read_to_change if change else read_to_show)(_path()) or {}
    data.setdefault("next_id", 1)
    data.setdefault("alarms", [])
    data.setdefault("events", [])
    return data


def _write_store(data: dict[str, Any]) -> None:
    """Atomik kayıt: geçici dosyaya yazılır, ardından hedef dosyanın üzerine taşınır."""
    path = _path()
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


@_locked
def add_alarm(spec: dict[str, Any], user: str = "ben", now: datetime | None = None) -> dict[str, Any]:
    """Yeni bir alarm tanımlar ve kaydeder."""
    symbol = spec.get("symbol")
    if not symbol or not str(symbol).strip():
        raise ValueError("Alarm için sembol belirtilmelidir.")

    kind = spec.get("kind")
    if kind not in ("fiyat", "kosul", "strateji"):
        raise ValueError(f"Bilinmeyen veya geçersiz alarm türü: {kind}")

    repeat = spec.get("repeat", "her_sefer")
    if repeat not in ("her_sefer", "bir_kez"):
        raise ValueError(f"Geçersiz repeat seçeneği: {repeat}")

    note = spec.get("note", "")
    if note is None:
        note = ""
    if len(str(note)) > 200:
        raise ValueError("Alarm notu en fazla 200 karakter olabilir.")

    if now is None:
        created_at_str = datetime.now().isoformat(timespec="seconds")
    else:
        created_at_str = now.isoformat(timespec="seconds")

    data = _read_store(change=True)
    alarm_id = int(data["next_id"])
    data["next_id"] = alarm_id + 1

    if kind == "fiyat":
        op = spec.get("op")
        if op not in ("ustune", "altina"):
            raise ValueError(f"Geçersiz işlem yönü (op): {op}")
        level = spec.get("level")
        if level is None:
            raise ValueError("Fiyat seviyesi belirtilmelidir.")
        try:
            level_val = float(level)
        except (TypeError, ValueError):
            raise ValueError(f"Geçersiz fiyat seviyesi: {level}")
        if level_val <= 0:
            raise ValueError("Fiyat alarmında seviye 0'dan büyük olmalıdır.")

        alarm: dict[str, Any] = {
            "id": alarm_id,
            "user": spec.get("user", user),
            "symbol": str(symbol),
            "kind": "fiyat",
            "op": op,
            "level": level_val,
            "note": str(note),
            "repeat": repeat,
            "active": True,
            "created_at": created_at_str,
            "last_checked": None,
        }
    elif kind == "kosul":
        formula = spec.get("formula")
        if not formula or not str(formula).strip():
            raise ValueError("Koşul alarmında koşul/formül boş olamaz.")
        try:
            parse_formula(formula)
        except Exception as err:
            raise ValueError(f"Geçersiz formül: {err}") from err

        alarm = {
            "id": alarm_id,
            "user": spec.get("user", user),
            "symbol": str(symbol),
            "kind": "kosul",
            "formula": str(formula),
            "note": str(note),
            "repeat": repeat,
            "active": True,
            "created_at": created_at_str,
            "last_checked": None,
        }
    else:  # kind == "strateji"
        strategy = spec.get("strategy")
        if not strategy or not str(strategy).strip():
            raise ValueError("Strateji alarmında strateji belirtilmelidir.")

        alarm = {
            "id": alarm_id,
            "user": spec.get("user", user),
            "symbol": str(symbol),
            "kind": "strateji",
            "strategy": str(strategy),
            "strategy_name": str(spec.get("strategy_name") or strategy),  # ekranda görünen ad (dosya adı değil)
            "note": str(note),
            "repeat": repeat,
            "active": True,
            "created_at": created_at_str,
            "last_checked": None,
        }

    data["alarms"].append(alarm)
    _write_store(data)
    return alarm


def list_alarms(user: str = "ben") -> list[dict[str, Any]]:
    """Kullanıcıya ait alarmları id sırasıyla döndürür."""
    data = _read_store()
    user_alarms = [a for a in data.get("alarms", []) if a.get("user") == user]
    user_alarms.sort(key=lambda x: x["id"])
    return user_alarms


@_locked
def set_active(alarm_id: int, active: bool) -> dict[str, Any]:
    """Alarmın aktiflik durumunu günceller."""
    data = _read_store(change=True)
    target = None
    for alarm in data.get("alarms", []):
        if alarm["id"] == alarm_id:
            alarm["active"] = bool(active)
            target = alarm
            break
    if target is None:
        raise KeyError(f"Alarm bulunamadı: {alarm_id}")
    _write_store(data)
    return target


@_locked
def delete_alarm(alarm_id: int) -> None:
    """Alarmı siler; alarm yoksa KeyError verir."""
    data = _read_store(change=True)
    alarms_list = data.get("alarms", [])
    initial_len = len(alarms_list)
    data["alarms"] = [a for a in alarms_list if a["id"] != alarm_id]
    if len(data["alarms"]) == initial_len:
        raise KeyError(f"Alarm bulunamadı: {alarm_id}")
    _write_store(data)


def describe(alarm: dict[str, Any]) -> str:
    """Alarm için okunaklı açıklama metni üretir."""
    kind = alarm.get("kind")
    symbol = alarm.get("symbol", "")
    if kind == "fiyat":
        op = alarm.get("op")
        level = alarm.get("level", 0)
        level_str = f"{level:g}" if isinstance(level, (int, float)) else str(level)
        if op == "ustune":
            return f"{symbol} kapanışı {level_str} üstüne çıktı"
        if op == "altina":
            return f"{symbol} kapanışı {level_str} altına indi"
        return f"{symbol} kapanışı {level_str} {op}"
    if kind == "kosul":
        formula = alarm.get("formula", "")
        return f"{symbol}: {formula} doğru oldu"
    if kind == "strateji":
        strategy = alarm.get("strategy_name") or alarm.get("strategy", "")
        return f"{symbol}: {strategy} stratejisinin sinyali değişti"
    return f"{symbol} alarmı"


def trigger_dates(
    alarm: dict[str, Any],
    prices: pd.DataFrame,
    positions: pd.Series | None = None,
) -> list[str]:
    """Alarmın tetiklendiği günleri (YYYY-AA-GG, artan sırada) döndürür."""
    created_day = alarm["created_at"][:10]
    last_checked = alarm.get("last_checked")

    def is_eligible(day_str: str) -> bool:
        if day_str <= created_day:
            return False
        if last_checked and day_str <= last_checked:
            return False
        return True

    dates = [
        ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        for ts in prices.index
    ]

    kind = alarm.get("kind")
    if kind == "fiyat":
        op = alarm["op"]
        level = float(alarm["level"])
        close = prices["close"]
        prev_close = close.shift(1)
        if op == "ustune":
            mask = (prev_close <= level) & (close > level)
        elif op == "altina":
            mask = (prev_close >= level) & (close < level)
        else:
            mask = pd.Series(False, index=prices.index)
    elif kind == "kosul":
        evaluated = evaluate(alarm["formula"], prices)
        prev_eval = evaluated.shift(1).fillna(False).astype(bool)
        mask = (~prev_eval) & evaluated
    elif kind == "strateji":
        if positions is None:
            raise ValueError("Strateji alarmı için pozisyon serisi gereklidir.")
        prev_pos = positions.shift(1)
        mask = (positions != prev_pos) & prev_pos.notna()
    else:
        mask = pd.Series(False, index=prices.index)

    triggered = [
        d for d, is_triggered in zip(dates, mask) if bool(is_triggered) and is_eligible(d)
    ]
    return sorted(list(dict.fromkeys(triggered)))


def new_dates(alarm: dict[str, Any], dates: list[str]) -> list[str]:
    """Bu alarmın olayı zaten yazılmış günler çıkar (G-1066: eski sürüm bugünü gün ortasında yazmış olabilir)."""
    text = describe(alarm)
    written = {e["date"] for e in _read_store().get("events", []) if (e["alarm_id"], e["text"]) == (alarm["id"], text)}
    return [day for day in dates if day not in written]


@_locked
def record_check(alarm_id: int, checked_date: str, triggers: list[str]) -> dict[str, Any]:
    """Alarm kontrolünü işler, varsa olayları ekler ve alarmı günceller."""
    data = _read_store(change=True)
    target = None
    for alarm in data.get("alarms", []):
        if alarm["id"] == alarm_id:
            target = alarm
            break
    if target is None:
        raise KeyError(f"Alarm bulunamadı: {alarm_id}")

    target["last_checked" ] = checked_date
    if target.get("repeat") == "bir_kez" and len(triggers) > 0:
        target["active"] = False

    desc = describe(target)
    # G-1092: aynı anda iki kontrol aynı günü birlikte "yeni" görebilir; kilidin içinde bir kez daha bakılır.
    written = {e["date"] for e in data.get("events", []) if (e["alarm_id"], e["text"]) == (target["id"], desc)}
    new_events = []
    for t_date in dict.fromkeys(triggers):
        if t_date in written:
            continue
        new_events.append(
            {
                "alarm_id": target["id"],
                "symbol": target["symbol"],
                "date": t_date,
                "text": desc,
                "seen": False,
                "user": target["user"],
            }
        )

    all_events = new_events + data.get("events", [])
    all_events.sort(key=lambda e: e["date"], reverse=True)
    data["events"] = all_events[:200]

    _write_store(data)
    return target


def list_events(user: str = "ben", limit: int = 50) -> list[dict[str, Any]]:
    """Kullanıcıya ait tetiklenme olaylarını tarihe göre en yeni önce döndürür."""
    data = _read_store()
    user_events = [e for e in data.get("events", []) if e.get("user") == user]
    user_events.sort(key=lambda e: e["date"], reverse=True)
    return user_events[:limit]


def unseen_count(user: str = "ben") -> int:
    """Kullanıcının henüz görmediği (seen=False) olay sayısını döndürür."""
    data = _read_store()
    return sum(1 for e in data.get("events", []) if e.get("user") == user and not e.get("seen", False))


@_locked
def mark_events_seen(user: str = "ben") -> None:
    """Kullanıcıya ait tüm olayları görüldü olarak işaretler."""
    data = _read_store(change=True)
    changed = False
    for event in data.get("events", []):
        if event.get("user") == user and not event.get("seen", False):
            event["seen"] = True
            changed = True
    if changed:
        _write_store(data)
