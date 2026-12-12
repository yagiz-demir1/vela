"""Nedensellik zincirlerinin ileri test kaydı (G-144, nedensellik 5. parça).

Neden: yapay zekanın önerdiği zincirde geçmiş veri "temiz" değildir; model o dönemi eğitiminden biliyor olabilir. Bu
yüzden zincir kaydedildiği andan **sonraki** olaylarla ayrıca ölçülür. Kağıt işlem kaydının (`forward/paper.py`)
zincirler için karşılığıdır.

- Kayıt (`veri/nedensellik/ileri.jsonl`): tarif, kaynak, mekanizma, deneme numarası ve başlangıç günü. Sadece eklenir.
- Başlangıç: kaydın yapıldığı günden (UTC) sonraki ilk iş günü. O günün kapanışı kayıt anında belli olmayabilirdi.
- Ölçüm (`check`): `chain.run_chain(period=(başlangıç, None))`; sadece başlangıçtan sonraki **olaylar** sayılır (eşik
  penceresi geçmişten okunur, bu geleceğe bakmak değildir). Durum:
  - `bekliyor`: örnek yetersiz (n < 30) ya da şans testi yapılamıyor,
  - `tutuyor`: yol yazıldığı yönde taban orandan sık ve p < 0,05,
  - `tutmuyor`: diğer durumlar.

Olay tahminleri (G-425, `EventLog`, `veri/nedensellik/olay-ileri.jsonl`): soru kutusunda ya da hisse görünümünde
**belirgin** çıkan her olay → hedef cevabı ("bu olaydan sonra hedef `days` günde olağandan sık / seyrek yükseliyor")
kendiliğinden yazılır; aynı olay + hedef + pencere ikinci kez yazılmaz (ilk başlangıç günü geçerli kalır).
- Ölçüm (`check_event`): sadece başlangıç gününden sonraki olaylar; pencere geçmiş ölçümle aynıdır (olaydan önceki
  kapanıştan `days` işlem günü sonrasına), üst üste binen pencereler seyreltilir, penceresi kapanmamış olay sayılmaz
  (`pending`). Yükselme sayısı kayıt anındaki taban orana karşı tek yönlü tam binom testiyle sınanır.
  - `tutuyor`: iddia edilen yönde p < 0,05,
  - `tutmuyor`: en az `MIN_EVENTS` yeni olay birikti ve fark hâlâ belirgin değil,
  - `bekliyor`: diğer durumlar (yeni olay az).
"""

from __future__ import annotations

import math
import os
import threading
from pathlib import Path

import numpy as np
import pandas as pd

from vela.causal import analog, chain, events, sectors, step, trials

FILE = "ileri.jsonl"
EVENT_FILE = "olay-ileri.jsonl"
ALPHA = 0.05
MIN_EVENTS = 30
_CLAIM_LOCK = threading.Lock()
CLAIM_FIELDS = ("type", "target", "days", "direction", "p_up", "base_rate", "n", "title", "source", "measure")
DIRECTION, SIZE = "yon", "buyukluk"  # tahminin ölçüsü (G-471); eski kayıtlarda alan yok: yön sayılır
DIRECTION_AFTER, SIZE_AFTER = "yon_sonra", "buyukluk_sonra"  # aynı ölçüler, pencere D+1 kapanışında başlar (G-472)


def start_after(now: pd.Timestamp | None = None) -> str:
    """Kayıt anından (UTC) sonraki ilk iş günü, "YYYY-AA-GG". Saat dilimi olmayan zaman UTC sayılır."""
    now = pd.Timestamp.now(tz="UTC") if now is None else pd.Timestamp(now)
    if now.tzinfo is not None:
        now = now.tz_convert("UTC").tz_localize(None)
    return (now.normalize() + pd.offsets.BDay(1)).strftime("%Y-%m-%d")


class ForwardLog(trials.Register):
    """İleri test kaydı: deneme kaydıyla aynı dosya biçimi (JSON satırları, sadece eklenir)."""

    def __init__(self, path: str | os.PathLike | None = None):
        super().__init__(Path(path) if path else
                         Path(os.environ.get("VELA_NEDENSELLIK_DIR") or trials.DEFAULT_DIR) / FILE)

    def add_chain(self, spec: dict, *, source: str, label: str | None, trial_id: int | None, start: str) -> dict:
        return self.add({"spec": spec, "source": source, "label": label, "trial_id": trial_id,
                         "start": pd.Timestamp(start).strftime("%Y-%m-%d")})


def check(panel: pd.DataFrame, entry: dict, alpha: float = ALPHA) -> dict:
    """Kayıttaki zincirin başlangıçtan sonraki olaylarla ölçümü."""
    result = chain.run_chain(panel, entry["spec"], period=(entry["start"], None))
    direct = result["direct"]
    p = direct.get("p_value")
    p = float("nan") if p is None else float(p)
    if direct["n"] < 30 or result["yetersiz"] or math.isnan(p):
        status = "bekliyor"
    elif direct["lift"] > 0 and p < alpha:
        status = "tutuyor"
    else:
        status = "tutmuyor"
    return trials._clean({"id": entry.get("id"), "trial_id": entry.get("trial_id"), "source": entry.get("source"),
                          "label": entry.get("label"), "start": entry["start"], "status": status, "n": direct["n"],
                          "p_chain": direct["p_chain"], "base_rate": direct.get("base_rate"), "lift": direct["lift"],
                          "p_value": p, "survivors": direct["survivors"], "suspicious": result["suspicious"]})


def check_all(panel: pd.DataFrame, log: ForwardLog, symbols: pd.DataFrame | None = None) -> list[dict]:
    """Bütün kayıtlar. `symbols` verilirse ve tabloda sektör serisi yoksa eklenir. Ölçülemeyen kayıt "hata" olur."""
    if symbols is not None and not sectors.sector_columns(panel):
        panel = sectors.add_sector_series(panel, symbols)
    rows = []
    for entry in log.all():
        try:
            rows.append(check(panel, entry))
        except (KeyError, ValueError) as error:
            rows.append({"id": entry.get("id"), "trial_id": entry.get("trial_id"), "source": entry.get("source"),
                         "label": entry.get("label"), "start": entry.get("start"), "status": "hata",
                         "error": str(error)})
    return rows


# --- olay tahminleri (G-425) ---------------------------------------------------------------------------------------------


class EventLog(trials.Register):
    """Olay → hedef tahminlerinin ileri test kaydı (JSON satırları, sadece eklenir)."""

    def __init__(self, path: str | os.PathLike | None = None):
        super().__init__(Path(path) if path else
                         Path(os.environ.get("VELA_NEDENSELLIK_DIR") or trials.DEFAULT_DIR) / EVENT_FILE)

    def add_claim(self, claim: dict, *, start: str) -> dict | None:
        """Tahmini yazar; aynı olay türü + hedef + pencere + ölçü (yön / büyüklük) kayıtta varsa yazmaz, None döner."""
        key = (claim["type"], claim["target"], int(claim["days"]), claim.get("measure") or DIRECTION)
        if any((row.get("type"), row.get("target"), row.get("days"), row.get("measure") or DIRECTION) == key
               for row in self.all()):
            return None
        record = {field: claim.get(field) for field in CLAIM_FIELDS}
        record.update(days=int(claim["days"]), start=pd.Timestamp(start).strftime("%Y-%m-%d"),
                      measure=claim.get("measure") or DIRECTION)
        return self.add(record)


def log_claims(log: EventLog, claims: list[dict], now: pd.Timestamp | None = None) -> dict:
    """Belirgin cevapları kayda yazar. Döner: {"new": yeni yazılan, "total": bu cevaptaki izlenen tahmin sayısı}."""
    start = start_after(now)
    with _CLAIM_LOCK:  # "kayıtta var mı" bakışı ile yazma arasına başka cevap girmesin (iki sekme, aynı soru)
        added = sum(log.add_claim(claim, start=start) is not None for claim in claims)
    return {"new": added, "total": len(claims)}


def check_event(panel: pd.DataFrame, library: pd.DataFrame, entry: dict, alpha: float = ALPHA) -> dict:
    """Kayıttaki olay tahmininin başlangıçtan sonraki olaylarla ölçümü. Yön tahmininde sayılan şey yükseliş,
    büyüklük tahmininde (`measure` = "buyukluk", G-471) büyük harekettir (`analog.big_moves`); `ups` ve `p_up` ikisinde
    de sayılan şeyin adedi ve oranıdır. "_sonra" ölçülerinde (G-472) pencere olaydan sonraki günün kapanışında başlar."""
    target, days, kind = entry["target"], int(entry["days"]), entry["type"]
    analog._check_target(panel, target)
    measure = entry.get("measure") or DIRECTION
    start = pd.Timestamp(entry["start"])
    dates = library.loc[(library["type"] == kind) & (library["date"] >= start), "date"]
    after = measure in (DIRECTION_AFTER, SIZE_AFTER)
    if measure in (SIZE, SIZE_AFTER):
        valid = analog.big_moves(panel, target, days, after=after).dropna()
    else:
        valid = (analog.window_returns(panel, target, days, after=after).dropna() > 0).astype("float64")
    chosen = step._spaced(np.flatnonzero(valid.index.isin(dates)), days + 1)
    n = int(len(chosen))
    ups = int((valid.to_numpy()[chosen] > 0.5).sum())
    base = float(entry["base_rate"])
    upward = entry["direction"] in ("yukari", "buyuk")
    p_value = step.binomial_tails(ups, n, base)[0 if upward else 1] if n else None
    if n and p_value < alpha:
        status = "tutuyor"
    elif n >= MIN_EVENTS:
        status = "tutmuyor"
    else:
        status = "bekliyor"
    last = valid.index.max() if len(valid) else start
    return trials._clean({
        "id": entry.get("id"), "type": kind, "title": entry.get("title") or kind, "target": target, "days": days,
        "direction": entry["direction"], "measure": measure, "source": entry.get("source"), "start": entry["start"],
        "claimed_p_up": entry.get("p_up"), "base_rate": base, "n": n, "ups": ups, "p_up": ups / n if n else None,
        "pending": int((dates > last).sum()), "p_value": p_value, "status": status})


def check_events(panel: pd.DataFrame, log: EventLog) -> list[dict]:
    """Bütün olay tahminleri. Ölçülemeyen kayıt (ör. hedef artık tabloda yok) "hata" olur."""
    library = events.library(panel)
    rows = []
    for entry in log.all():
        try:
            rows.append(check_event(panel, library, entry))
        except (KeyError, ValueError, TypeError) as error:
            rows.append({"id": entry.get("id"), "type": entry.get("type"), "title": entry.get("title"),
                         "target": entry.get("target"), "days": entry.get("days"), "source": entry.get("source"),
                         "start": entry.get("start"), "status": "hata", "error": str(error)})
    return rows
