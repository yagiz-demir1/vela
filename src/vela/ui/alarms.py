"""Fiyat, koşul ve strateji alarmları kayıt ve tetiklenme modülü (G-133).

Kullanıcının alarmları ve tetiklenen olaylar `veri/alarmlar.json` dosyasında
saklanır (`VELA_ALARM_DOSYASI` ortam değişkeni ile özelleştirilebilir).

Hesapla eşitleme (G-982): `uid` alarmın bütün bilgisayarlarda aynı olan kimliğidir, `id` yalnız bu bilgisayarındır.
`SYNCED` alanları eşitlenir; son kontrol günü ve tetiklenmeler eşitlenmez, her bilgisayar kendi kontrolünü yapar.
"""

from datetime import date, datetime, timedelta
import functools
import hashlib
import json
import math
import os
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from vela.engine.orders import SIGNAL, OrderRun, Orders, run_orders
from vela.indicators.formula import evaluate, parse_formula
from vela.data.chart_currency import CHART_CURRENCIES
from vela.data.atomic import atomic_write_text
from vela.data.deletions import update_deleted
from vela.data.user_file import read_to_change, read_to_show

DEFAULT_PATH = Path("veri") / "alarmlar.json"
LOCK = threading.Lock()
USER = "ben"
DEFINITION = {"fiyat": ("op", "level", "currency"), "kosul": ("formula",), "strateji": ("strategy", "strategy_name")}
OPTIONAL = {"strategy_name", "currency"}  # strategy_name eski alarmlarda yoktur; currency yalnız çevrilmiş grafikten kurulanda vardır (G-2258)
SYNCED = ("symbol", "kind", "op", "level", "currency", "formula", "strategy", "strategy_name", "note", "repeat", "active", "created_at")


def alarms_path() -> Path:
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
    data = (read_to_change if change else read_to_show)(alarms_path()) or {}
    data.setdefault("next_id", 1)
    data.setdefault("alarms", [])
    data.setdefault("events", [])
    _give_uids(data["alarms"])
    return data


def _give_uids(alarms: list[dict[str, Any]]) -> None:
    """Eski alarmlara kimlik verir. Tanımdan hesaplanır: iki bilgisayara aynı yedekten gelen alarm iki kez eşitlenmesin.
    Birebir aynı ikinci alarmın kimliği sıra numarasıyla ayrılır."""
    used = {alarm["uid"] for alarm in alarms if "uid" in alarm}
    for alarm in alarms:
        if "uid" in alarm:
            continue
        fixed = [alarm.get(name) for name in ("user", *SYNCED) if name not in ("active", "currency")]
        text = json.dumps(fixed, ensure_ascii=False)
        number = 0
        while (uid := hashlib.sha256(f"{number}{text}".encode("utf-8", "surrogatepass")).hexdigest()[:16]) in used:
            number += 1
        alarm["uid"] = uid
        used.add(uid)


def _write_store(data: dict[str, Any]) -> None:
    """Atomik kayıt: geçici dosyaya yazılır, ardından hedef dosyanın üzerine taşınır."""
    path = alarms_path()
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def _checked(spec: dict[str, Any]) -> dict[str, Any]:
    """Alarm tanımını denetler, tek biçime getirir; hatalıysa ValueError."""
    symbol = spec.get("symbol")
    if not symbol or not str(symbol).strip():
        raise ValueError("Alarm için sembol belirtilmelidir.")

    kind = spec.get("kind")
    if kind not in DEFINITION:
        raise ValueError(f"Bilinmeyen veya geçersiz alarm türü: {kind}")

    repeat = spec.get("repeat", "her_sefer")
    if repeat not in ("her_sefer", "bir_kez"):
        raise ValueError(f"Geçersiz repeat seçeneği: {repeat}")

    note = spec.get("note", "")
    if note is None:
        note = ""
    if len(str(note)) > 200:
        raise ValueError("Alarm notu en fazla 200 karakter olabilir.")

    alarm: dict[str, Any] = {"symbol": str(symbol), "kind": kind}
    if kind == "fiyat":
        op = spec.get("op")
        if op not in ("ustune", "altina"):
            raise ValueError(f"Geçersiz işlem yönü (op): {op}")
        level = spec.get("level")
        if level is None:
            raise ValueError("Fiyat seviyesi belirtilmelidir.")
        try:
            level_val = float(level)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"Geçersiz fiyat seviyesi: {level}")
        if not math.isfinite(level_val):
            raise ValueError(f"Geçersiz fiyat seviyesi: {level}")
        if level_val <= 0:
            raise ValueError("Fiyat alarmında seviye 0'dan büyük olmalıdır.")
        alarm.update(op=op, level=level_val)
        if currency := spec.get("currency"):
            if currency not in CHART_CURRENCIES:
                raise ValueError(f"Bilinmeyen para birimi: {currency!r}. Geçerli: {', '.join(CHART_CURRENCIES)}")
            alarm["currency"] = currency
    elif kind == "kosul":
        formula = spec.get("formula")
        if not formula or not str(formula).strip():
            raise ValueError("Koşul alarmında koşul/formül boş olamaz.")
        try:
            parse_formula(formula)
        except Exception as err:
            raise ValueError(f"Geçersiz formül: {err}") from err
        alarm["formula"] = str(formula)
    else:  # kind == "strateji"
        strategy = spec.get("strategy")
        if not strategy or not str(strategy).strip():
            raise ValueError("Strateji alarmında strateji belirtilmelidir.")
        # strategy_name: ekranda görünen ad (dosya adı değil)
        alarm.update(strategy=str(strategy), strategy_name=str(spec.get("strategy_name") or strategy))
    return {**alarm, "note": str(note), "repeat": repeat}


@_locked
def add_alarm(spec: dict[str, Any], user: str = USER, now: datetime | None = None,
              watch_after: Callable[[], str | None] | None = None) -> dict[str, Any]:
    """Yeni bir alarm tanımlar ve kaydeder.

    `watch_after` (G-1203): kurulurken kesinleşmiş son kapanış gününü verir; alarm o günden sonraki kapanışlara,
    yani gün içinde kurulduysa o günün kapanışına da bakar. Yoksa kuruluş gününden sonrakilere bakar.
    """
    definition = _checked(spec)
    start = watch_after() if watch_after else None
    data = _read_store(change=True)
    alarm_id = int(data["next_id"])
    data["next_id"] = alarm_id + 1
    alarm = {
        "id": alarm_id,
        "uid": uuid.uuid4().hex[:16],
        "user": spec.get("user", user),
        **definition,
        "active": True,
        "created_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "last_checked": None,
        **({"watch_after": start} if start else {}),
    }
    data["alarms"].append(alarm)
    _write_store(data)
    return {name: value for name, value in alarm.items() if name != "uid"}


def list_alarms(user: str = USER) -> list[dict[str, Any]]:
    """Kullanıcıya ait alarmları id sırasıyla döndürür."""
    data = _read_store()
    user_alarms = [a for a in data.get("alarms", []) if a.get("user") == user]
    user_alarms.sort(key=lambda x: x["id"])
    return user_alarms


@_locked
def set_active(alarm_id: int, active: bool, today: date | None = None) -> dict[str, Any]:
    """Alarmın aktiflik durumunu günceller. Yeniden açılan alarm kapalıyken geçen günler için çalmaz (G-1203)."""
    data = _read_store(change=True)
    target = None
    for alarm in data.get("alarms", []):
        if alarm["id"] == alarm_id:
            if active and not alarm.get("active"):
                yesterday = ((today or date.today()) - timedelta(days=1)).isoformat()
                alarm["last_checked"] = max(alarm.get("last_checked") or "", yesterday)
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
    removed = [a for a in alarms_list if a["id"] == alarm_id]
    if not removed:
        raise KeyError(f"Alarm bulunamadı: {alarm_id}")
    data["alarms"] = [a for a in alarms_list if a["id"] != alarm_id]
    update_deleted("alarm", added=[a["uid"] for a in removed])
    _write_store(data)


# Düzeltilmemiş / düzeltilmiş kapanış oranı bir günde en az bu kadar değişirse bölünme (ya da bedelsiz) sayılır. Oran
# temettüde de değişir ama az: temettüde alarm düzeyi eskisi gibi olduğu yerde kalır.
SPLIT_STEP = 1.15


def current_level(alarm: dict[str, Any], prices: pd.DataFrame) -> float:
    """Fiyat alarmının düzeyi, bugünkü fiyat ölçeğinde (G-1394).

    Bölünmede geçmiş fiyatların hepsi yeni ölçeğe çevrilir, kullanıcının yazdığı düzey ise kurulduğu günün ölçeğindedir:
    110 üstü alarmı 2:1 bölünmeden sonra 55 olmalı, yoksa hiç çalmaz (altına alarmı da boşuna çalabilir). Kayıttaki
    düzey değişmez (hesapla eşitlenir); çarpan her kontrolde `raw_close` sütunundan bulunur, sütun yoksa 1'dir.
    `prices` sembolün kendi parasındadır: çevrilmiş kapanışın orana kattığı kur değişimi bölünme sanılırdı.
    """
    level = float(alarm["level"])
    if "raw_close" not in prices.columns:
        return level
    ratio = prices["raw_close"].astype(float) / prices["close"].astype(float)
    ratio = ratio[(ratio > 0) & (ratio < math.inf)]
    steps = (ratio / ratio.shift(1))[ratio.index.strftime("%Y-%m-%d") > alarm["created_at"][:10]]
    return level * float(steps[(steps >= SPLIT_STEP) | (steps <= 1 / SPLIT_STEP)].prod())


def _price(value: float) -> str:
    """Metindeki fiyat, Türkçe yazımla: 1.234,50; küçük fiyatlarda dört ya da sekiz basamak."""
    decimals = 2 if value >= 10 else 4 if value >= 0.1 else 8
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def _money(alarm: dict[str, Any]) -> str:
    """Düzeyin yanına yazılan para birimi; sembolün kendi parasındaysa boş."""
    return f" {alarm['currency']}" if alarm.get("currency") else ""


def _side(side: float) -> str:
    return "alım" if side > 0 else "açığa satış"


def _levels(levels: dict[str, float], orders: Orders, day: pd.Timestamp, prefix: str = "") -> list[str]:
    texts = [f"{prefix}{name} {_price(levels[key])}" for key, name in (("stop", "zarar kes"), ("take", "kâr al")) if key in levels]
    if "trail" in levels:  # seviye her gün yükselir: uzaklık yazılır
        texts.append(f"{prefix}takip eden stop %{orders.trail.at[day]:.4g}".replace(".", ","))
    return texts


def order_events(run: OrderRun, orders: Orders) -> dict[str, str]:
    """Emirli stratejide haber verilecek günler (G-1452): gün → o gün olanlar (" · " ile ayrılmış parçalar).

    Limit emri konduğu günün kapanışında haber verilir (ertesi günden bekleyecek emir ancak o zaman verilebilir), girişte
    kurulacak seviyeler yazılır. Gün içinde çalışan emir günlük veriyle ancak o günün kapanışından sonra öğrenilir."""
    events: dict[pd.Timestamp, list[tuple[int, list[str]]]] = {}

    def add(day: pd.Timestamp, order: int, texts: list[str]) -> None:
        events.setdefault(day, []).append((order, texts))

    for day, event, side, price, levels in run.limit_log:
        if event == "placed":
            add(day, 3, [f"limitli {_side(side)} emri {_price(price)}", f"{orders.limit_days} işlem günü bekler",
                         *_levels(levels, orders, day, "dolarsa ")])
        else:
            add(day, 2, ["bekleyen limitli emir iptal"])
    trades = zip(run.entry_days, run.entries, run.sides, run.entry_prices, run.levels, run.decided, run.exit_days,
                 run.exit_prices, run.reasons)
    for day, by_limit, side, price, levels, decided, left, exit_price, reason in trades:
        entered = f"limitli {_side(side)} doldu" if by_limit else f"kapanışta {_side(side)}"
        add(day, 0 if by_limit else 2, [f"{entered} {_price(price)}", *_levels(levels, orders, decided)])
        if left is not None:
            add(left, 1, [f"{'kapanışta çıkış' if reason == SIGNAL else f'{reason} çalıştı'} {_price(exit_price)}"])
    return {day.strftime("%Y-%m-%d"): " · ".join(text for _, texts in sorted(items, key=lambda item: item[0]) for text in texts)
            for day, items in events.items()}


def strategy_events(prices: pd.DataFrame, positions: pd.Series, orders: Orders, fresh: pd.Series | None, symbol: str) -> dict[str, str]:
    """Emirli stratejinin `order_events`'i. Emirler geçmiş testteki gibi verinin başından yürütülür; tavan/taban kilitli
    günde emir çalışmaz."""
    return order_events(run_orders(prices, positions, orders, fresh=fresh, limits_of=symbol), orders)


def rule_text(alarm: dict[str, Any]) -> str:
    """Listedeki alarmın metni: ne olunca çalacağı (G-1498). `describe` ise çaldıktan sonraki olayı anlatır."""
    symbol, kind = alarm["symbol"], alarm["kind"]
    if kind == "fiyat":
        return f"{symbol} kapanışı {alarm['level']:g}{_money(alarm)} {'üstüne çıkınca' if alarm['op'] == 'ustune' else 'altına inince'}"
    if kind == "kosul":
        return f"{symbol}: {alarm['formula']} doğru olunca"
    return f"{symbol}: {alarm.get('strategy_name') or alarm['strategy']} stratejisinin sinyali değişince"


def has_same(spec: dict[str, Any], user: str = USER) -> bool:
    """Aynı sembol ve kuralla açık bir alarm var mı (not ve tekrar seçeneği sayılmaz, G-1498)."""
    wanted = _checked(spec)
    fields = ("symbol", "kind", *(name for name in DEFINITION[wanted["kind"]] if name != "strategy_name"))
    return any(alarm.get("active") and all(alarm.get(name) == wanted.get(name) for name in fields) for alarm in list_alarms(user))


def describe(alarm: dict[str, Any], level_now: float | None = None, event: str | None = None) -> str:
    """Alarm için okunaklı açıklama metni üretir. `level_now`: bölünme sonrası düzey (`current_level`), farklıysa yazılır.
    `event`: emirli stratejide o gün ne olduğu (`order_events`)."""
    kind = alarm.get("kind")
    symbol = alarm.get("symbol", "")
    if kind == "fiyat":
        op = alarm.get("op")
        level = alarm.get("level", 0)
        level_str = f"{level:g}" if isinstance(level, (int, float)) else str(level)
        if level_now is not None and not math.isclose(level_now, level):
            level_str = f"{level_now:g} (bölünmeden önce {level_str})"
        level_str += _money(alarm)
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
        return f"{symbol}: {strategy} stratejisi · {event}" if event else f"{symbol}: {strategy} stratejisinin sinyali değişti"
    return f"{symbol} alarmı"


def trigger_dates(
    alarm: dict[str, Any],
    prices: pd.DataFrame,
    positions: pd.Series | None = None,
    level_now: float | None = None,
    events: dict[str, str] | None = None,
) -> list[str]:
    """Alarmın tetiklendiği günleri (YYYY-AA-GG, artan sırada) döndürür. `level_now`: `current_level`; verilmezse
    `prices`tan bulunur. `events`: emirli stratejinin olay günleri (`order_events`); verilirse pozisyona bakılmaz."""
    created_day = alarm["created_at"][:10]
    last_checked = alarm.get("last_checked")

    def is_eligible(day_str: str) -> bool:
        # G-1203: gün içinde kurulan alarm o günün kapanışını da izler (`watch_after` kuruluş gününden öncedir).
        return day_str > max(last_checked or "", alarm.get("watch_after") or created_day)

    dates = [
        ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        for ts in prices.index
    ]

    kind = alarm.get("kind")
    if events is not None:
        mask = [day in events for day in dates]
    elif kind == "fiyat":
        op = alarm["op"]
        level = current_level(alarm, prices) if level_now is None else level_now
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


def new_dates(alarm: dict[str, Any], dates: list[str], level_now: float | None = None,
              events: dict[str, str] | None = None) -> list[str]:
    """Yazılacak günler: bu alarmın olayı zaten yazılmış günler çıkar (G-1066: eski sürüm bugünü gün ortasında yazmış olabilir)."""
    written = {(e["date"], e["text"]) for e in _read_store().get("events", []) if e["alarm_id"] == alarm["id"]}
    fresh = [day for day in dates if (day, describe(alarm, level_now, (events or {}).get(day))) not in written]
    # G-1203: "bir kez" alarmı, program günlerce açılmadıysa birikmiş kesişmelerden yalnız ilkini yazar.
    return fresh[:1] if alarm.get("repeat") == "bir_kez" else fresh


@_locked
def record_check(alarm_id: int, checked_date: str, triggers: list[str], level_now: float | None = None,
                 events: dict[str, str] | None = None) -> dict[str, Any]:
    """Alarm kontrolünü işler, varsa olayları ekler ve alarmı günceller."""
    data = _read_store(change=True)
    target = None
    for alarm in data.get("alarms", []):
        if alarm["id"] == alarm_id:
            target = alarm
            break
    if target is None:
        raise KeyError(f"Alarm bulunamadı: {alarm_id}")

    # G-1285: veri eskiyse yeniden açılan alarmın kapalı geçen günleri yeniden bakılacak sayılmasın.
    target["last_checked"] = max(target.get("last_checked") or "", checked_date)
    if target.get("repeat") == "bir_kez" and len(triggers) > 0:
        target["active"] = False

    # G-1092: aynı anda iki kontrol aynı günü birlikte "yeni" görebilir; kilidin içinde bir kez daha bakılır.
    written = {(e["date"], e["text"]) for e in data.get("events", []) if e["alarm_id"] == target["id"]}
    new_events = []
    for t_date in dict.fromkeys(triggers):
        desc = describe(target, level_now, (events or {}).get(t_date))
        if (t_date, desc) in written:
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


def list_events(user: str = USER, limit: int = 50) -> list[dict[str, Any]]:
    """Kullanıcıya ait tetiklenme olaylarını tarihe göre en yeni önce döndürür."""
    data = _read_store()
    user_events = [e for e in data.get("events", []) if e.get("user") == user]
    user_events.sort(key=lambda e: e["date"], reverse=True)
    return user_events[:limit]


def unseen_count(user: str = USER) -> int:
    """Kullanıcının henüz görmediği (seen=False) olay sayısını döndürür."""
    data = _read_store()
    return sum(1 for e in data.get("events", []) if e.get("user") == user and not e.get("seen", False))


@_locked
def mark_events_seen(user: str = USER) -> None:
    """Kullanıcıya ait tüm olayları görüldü olarak işaretler."""
    data = _read_store(change=True)
    changed = False
    for event in data.get("events", []):
        if event.get("user") == user and not event.get("seen", False):
            event["seen"] = True
            changed = True
    if changed:
        _write_store(data)


# --- Hesapla eşitleme (G-982). Çağıran LOCK'u tutar. ---


def check_synced(uid: str, value: Any) -> dict[str, Any]:
    """Buluttan gelen alarmı denetler, tek biçime getirir. Tanınmayan alanı olan (daha yeni sürümün) alarm da ValueError."""
    if not uid.strip() or not isinstance(value, dict):
        raise ValueError(f"Geçersiz alarm: {uid!r}")
    alarm = _checked(value)
    allowed = {"symbol", "kind", "note", "repeat", "active", "created_at", *DEFINITION[alarm["kind"]]}
    if not allowed - OPTIONAL <= value.keys() <= allowed or not isinstance(value["active"], bool) or not isinstance(value["created_at"], str):
        raise ValueError(f"Geçersiz alarm: {uid!r}")
    datetime.fromisoformat(value["created_at"])
    return {**alarm, "active": value["active"], "created_at": value["created_at"]}


def synced_records(data: dict[str, Any]) -> dict[str, Any]:
    """Alarm dosyasının içeriği → {uid: eşitlenen alanlar}. Beklenmeyen yapı → ValueError."""
    try:
        alarms = [dict(alarm) for alarm in data.get("alarms", [])]
        _give_uids(alarms)
        return {alarm["uid"]: {name: alarm[name] for name in SYNCED if name in alarm}
                for alarm in alarms if alarm.get("user") == USER}
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"Dosya bozuk: {alarms_path().name}") from exc


def store_synced(records: dict[str, Any]) -> None:
    """Alarmları `records` ile aynı yapar. Bilinen alarmın numarası ve son kontrol günü kalır; tetiklenmelere dokunulmaz."""
    data = _read_store(change=True)
    kept = [alarm for alarm in data["alarms"] if alarm.get("user") != USER or alarm["uid"] in records]
    here = {alarm["uid"]: alarm for alarm in kept if alarm.get("user") == USER}
    # Yeni gelen alarm kurulduğu günden beri olanları yeniden çalmasın: bu bilgisayar bugünün kapanışından başlar.
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    for uid, value in records.items():
        if alarm := here.get(uid):
            if value["active"] and not alarm.get("active"):  # kapalıyken bakılmayan günler için çalmasın
                alarm["last_checked"] = max(alarm.get("last_checked") or "", yesterday)
            alarm.update(value)
            continue
        kept.append({"id": int(data["next_id"]), "uid": uid, "user": USER, **value, "last_checked": yesterday})
        data["next_id"] = int(data["next_id"]) + 1
    data["alarms"] = kept
    _write_store(data)


def strategies_arrived(files: set[str]) -> None:
    """Kodu şimdi gelen stratejilerin alarmları, kod burada yokken bakılamayan günler için çalmaz."""
    with LOCK:
        data = _read_store(change=True)
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        late = [alarm for alarm in data["alarms"] if alarm.get("strategy") in files and (alarm.get("last_checked") or "") < yesterday]
        for alarm in late:
            alarm["last_checked"] = yesterday
        if late:
            _write_store(data)


def clear_synced() -> None:
    """Kullanıcının alarmlarını ve tetiklenmelerini kaldırır: yerlerine başka birinin hesabındakiler gelebilir."""
    data = _read_store(change=True)
    for name in ("alarms", "events"):
        data[name] = [item for item in data[name] if item.get("user") != USER]
    _write_store(data)


def before_ringing(value: dict[str, Any]) -> dict[str, Any]:
    """Alarmın çalıp kendiliğinden kapanmadan önceki hâli."""
    return {**value, "active": True}
