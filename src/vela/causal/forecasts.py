"""Nedensellik'in tahmin kaydı (G-2149): ileriye bakan her cevap tarihiyle yazılır, süresi dolunca sonucu yanına eklenir.

Dosya `veri/nedensellik-tahminleri.jsonl` (`VELA_TAHMIN_DOSYASI`). Satır yalnız sona eklenir: sonuç da ayrı satırdır, tahminin satırı değişmez.
Her satır kendinden öncekinin özetini taşır; sonradan değiştirilen satır sayılmaz, eksilen ya da değişen satır `damaged`da görünür (sondan
silinen satır özetle anlaşılmaz).

Her cevap üç türden biridir: EXPLANATION geçmiş hareketi açıklar, RELATION birlikte oynamayı ölçer, FORECAST ileriye bakar. Tahmin, kendi
kaynağında yeterince sonuç birikene kadar doğrulanmamıştır (`track`): şans yön tahminini yarı yarıya tutturur, az sonuç bir şey göstermez.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

EXPLANATION, RELATION, FORECAST = "explanation", "relation", "forecast"
DEFAULT_PATH = Path("veri") / "nedensellik-tahminleri.jsonl"
ENOUGH, ENOUGH_WEEKS = 30, 12  # isabet oranı bu kadar sonuç, bu kadar ayrı haftada başlamışsa yazılır
FRESH = timedelta(days=7)  # başlangıcı bundan eski tahminin sonrası kısmen yaşanmıştır (bayat fiyat, hafta sonu)
LATE = 14  # gün: süresi dolalı bu kadar olmuş ama sonucu hâlâ okunamayan tahmin
LOCK = threading.Lock()
FIRST = ""  # ilk satırın öncesi


def forecasts_path() -> Path:
    return Path(os.environ.get("VELA_TAHMIN_DOSYASI") or DEFAULT_PATH)


def _digest(row: dict) -> str:
    return hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _read(path: Path) -> tuple[list[dict], int, str]:
    """(sağlam satırlar, bozulan yer sayısı, son satırın özeti)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return [], 0, FIRST
    found, damaged, last = [], 0, FIRST
    for line in filter(str.strip, lines):
        try:
            row = json.loads(line)
            digest = row.pop("hash")
        except (ValueError, KeyError, AttributeError, TypeError):
            damaged += 1
            continue
        whole = digest == _digest(row)
        damaged += not whole or row["prev"] != last
        last = digest
        if whole:
            found.append(row)
    return found, damaged, last


def _append(path: Path, rows: list[dict], last: str) -> None:
    lines = []
    for row in rows:
        row = row | {"prev": last}
        last = _digest(row)
        lines.append(json.dumps(row | {"hash": last}, ensure_ascii=False, sort_keys=True) + "\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "ab+") as file:
        if file.tell():
            file.seek(-1, os.SEEK_END)
            if file.read(1) != b"\n":  # yarım kalan satır yeni satırı bozmasın
                lines.insert(0, "\n")
        file.write("".join(lines).encode())
        file.flush()
        os.fsync(file.fileno())


def _same_question(row: dict) -> str:
    return json.dumps([row["source"], row["symbol"], row["sector"], row["about"]], sort_keys=True)


def record(forecasts: Iterable[dict], now: datetime) -> int:
    """Yeni tahminleri yazar, yazılan sayısını döndürür. Aynı soru aynı başlangıçla bir kez yazılır; koşulu beklenen soru (`due` boş) sonucu
    gelene kadar yeniden yazılmaz. Sonrası yaşanmış olan (`FRESH`, süresi dolmuş) yazılmaz: sonucu bilinen şey tahmin değildir. Kayıt
    yapılamazsa ölçüm yine gösterilir.

    `forecasts`: {source, symbol, sector, about (sorunun kendisi), base, due, expected, direction, low, high, usual, unit, claims};
    `claims`: etki olduğunu söylüyor mu, yön isabeti yalnız bunlarda sayılır."""
    path, fresh = forecasts_path(), []
    with LOCK:
        try:
            known, _, last = _read(path)
            scored = {row["of"] for row in known if row["type"] == "score"}
            old = [row for row in known if row["type"] == "forecast"]
            ids, waiting = {row["id"] for row in old}, {_same_question(row) for row in old if row["due"] is None and row["id"] not in scored}
            for one in forecasts:
                name = hashlib.sha256((_same_question(one) + one["base"]).encode()).hexdigest()[:16]
                if one["due"] is not None and one["due"] <= str(now.date()) or now.date() - date.fromisoformat(one["base"]) > FRESH:
                    continue
                if name in ids or _same_question(one) in waiting:
                    continue
                ids.add(name)
                fresh.append({"type": "forecast", "id": name, "made": now.isoformat(timespec="seconds"), **one})
            if fresh:
                _append(path, fresh, last)
        except OSError:
            logging.getLogger(__name__).warning("Tahmin kaydı yazılamadı", exc_info=True)
            return 0
    return len(fresh)


def _result(one: dict, start: str, end: str, actual: float, now: datetime) -> dict:
    """Yön, olağana göre ölçülür; olağandan hiç ayrılmayan sonuç tutmamıştır."""
    return {"type": "score", "of": one["id"], "scored": now.isoformat(timespec="seconds"), "start": start, "end": end, "actual": actual,
            "hit": bool(np.sign(actual - one["usual"]) == one["direction"]) if one["claims"] else None,
            "inside": None if one["low"] is None else one["low"] <= actual <= one["high"]}


def score(outcomes: dict[str, Callable[[dict], tuple[str, str, float] | None]], now: datetime) -> int:
    """Süresi dolan tahminlerin sonucunu ekler. `outcomes`: kaynak → (tahmin → (başlangıç, bitiş, gerçekleşen) ya da henüz belli değilse None)."""
    path, today, found = forecasts_path(), str(now.date()), []
    for one in rows(now)["rows"]:
        if one["state"] == "scored" or one["source"] not in outcomes or (one["due"] or one["base"]) >= today:
            continue
        try:
            outcome = outcomes[one["source"]](one)
        except Exception:  # fiyatı okunamayan tahmin ötekileri durdurmaz, "sonucu okunamadı" diye görünür
            logging.getLogger(__name__).warning("Tahmin puanlanamadı: %s", one["id"], exc_info=True)
            continue
        if outcome and np.isfinite(outcome[2]):
            found.append(_result(one, *outcome, now))
    with LOCK:
        known, _, last = _read(path)
        scored = {row["of"] for row in known if row["type"] == "score"}
        if found := [row for row in found if row["of"] not in scored]:
            _append(path, found, last)
    return len(found)


def _state(one: dict, result: dict | None, today: date) -> str:
    if result:
        return "scored"
    if one["due"] is None:
        return "condition"
    return "late" if date.fromisoformat(one["due"]) + timedelta(days=LATE) < today else "waiting"


def rows(now: datetime) -> dict:
    """{"rows": tahminler (yeniden eskiye, sonucu `score`da), "damaged": bozulan yer sayısı}."""
    known, damaged, _ = _read(forecasts_path())
    results = {}
    for row in known:
        if row["type"] == "score":
            results.setdefault(row["of"], row)
    found = [row | {"score": results.get(row["id"]), "state": _state(row, results.get(row["id"]), now.date())} for row in known if row["type"] == "forecast"]
    return {"rows": found[::-1], "damaged": damaged}


def track(source: str, now: datetime) -> dict:
    """Bu kaynağın sonuçlanan tahminleri: yönü tutan, sayılan ve oranı yazmaya yetecek kadar var mı.

    Bir hareket bir kez sayılır: aynı hissenin aynı günlerine bakan tahminlerden ilk yazılan."""
    try:
        found = [row for row in rows(now)["rows"] if row["source"] == source and row["score"] and row["score"]["hit"] is not None]
    except OSError:
        found = []
    judged = {(row["symbol"], row["sector"], row["about"].get("target"), row["score"]["start"], row["score"]["end"]): row["score"] for row in found}.values()
    weeks = {date.fromisoformat(one["start"]).isocalendar()[:2] for one in judged}
    return {"judged": len(judged), "hits": sum(one["hit"] for one in judged), "enough": len(judged) >= ENOUGH and len(weeks) >= ENOUGH_WEEKS}
