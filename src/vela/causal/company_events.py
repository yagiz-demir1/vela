"""Şirkete özel olaylar (G-1944): bilançolar ve resmî bildirimler. Borsa ile sektörün payı ayrıldıktan sonra kalan hareket için bakılır.

- Hisseyi olağandan sık oynatan türler (`KAP`, `ITEMS`) her zaman olaydır, hareketsiz geçse de. Öteki bildirimler yalnız `alone`
  günlerinde: şirketin kendi payı olağanının `SHARP_OWN` katını aşmış ve hareketin en az yarısı.
- Türler 10.2021–11.2024 fiyatıyla seçildi (27.12.2026): şirkete özel payın sert olduğu gün, bu bildirimlerde olağan günün 1,5–3,5
  katı sık, ve bu KAP türlerinde rastgele ayrılan iki şirket yarısında da öyle. ABD bilançosunda 12 katı.
- Aynı güne gelmek neden olduğunu kanıtlamaz: BIST'te şirkete özel günlerin %18'inde, öteki günlerin %9'unda bildirim var.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from vela.causal.blocks import SHARP_OWN, times_usual

REPORT = "Finansal Rapor"
KAP = (REPORT, "Haber ve Söylentilere İlişkin Açıklama", "Geri Alınan Payların Elden Çıkarılması", "Sermaye Artırımı - Azaltımı", "İhale Süreci",
       "Finansal Duran Varlık Satışı", "Finansal Duran Varlık Edinimi", "Faaliyetlerin Kısmen veya Tamamen Durdurulması", "Yeni İş İlişkisi")
ITEMS = ("2.02", "2.05", "2.06", "7.01")
ASKED = "Olağan Dışı Fiyat ve Miktar Hareketleri"  # hareketin sebebi değil sonucu: borsa şirkete sorar
NEAR = 1  # işlem günü: bilanço takviminin günü ile bildirimin günü bu kadar ayrılabilir


def alone(measured: pd.DataFrame) -> pd.Series:
    """Şirketin kendi başına sert oynadığı günler."""
    own, move = measured["own"], measured["move"]
    return (times_usual(own).abs() > SHARP_OWN) & (own * move > 0) & (own.abs() >= move.abs() / 2)


def _weight(row: dict) -> int | None:
    """Küçük olan önemli; None: tek başına olay değil."""
    if row["kind"] == "earnings":
        return 0
    if row["code"]:
        return ITEMS.index(row["code"]) if row["code"] in ITEMS else None
    return next((place for place, name in enumerate(KAP) if row["title"].startswith(name)), None)


def choose(rows: Iterable[dict], measured: pd.DataFrame) -> list[dict]:
    """`rows`: `block_sources.earnings` ve `filings` satırları; `measured`: `influence.Influence.days`. Günde bir olay, eskiden yeniye."""
    days, sharp = measured.index, alone(measured)
    best: dict[pd.Timestamp, tuple] = {}
    for row in _joined(rows, days):
        day, weight = row["session"], _weight(row)
        if day not in days or row.get("title", "").startswith(ASKED) or (weight is None and not sharp[day]):
            continue
        place = (len(KAP) if weight is None else weight, row["rank"])
        if day not in best or place < best[day][0]:
            best[day] = (place, row)
    return [best[day][1] for day in sorted(best)]


def _joined(rows: Iterable[dict], days: pd.DatetimeIndex) -> list[dict]:
    """Bilanço ile onun bildirimi tek olaydır: gün ve bağlantı bildirimden (saati bellidir), rakam takvimden."""
    rows = list(rows)
    filed = [row for row in rows if row["kind"] == "filing" and (row["code"] == ITEMS[0] or row["title"].startswith(REPORT))]
    dated = [row for row in rows if row["kind"] == "earnings"]
    others = [row for row in rows if row["kind"] == "filing" and row not in filed]
    place = {day: i for i, day in enumerate(days)}
    joined = []
    for report in dated:
        near = [row for row in filed if abs(place.get(row["session"], -9) - place.get(report["session"], 99)) <= NEAR]
        joined.append({**report, "session": near[0]["session"], "url": near[0]["url"]} if near else report)
        filed = [row for row in filed if row not in near]
    first = min((row["session"] for row in dated), default=None)
    facts = dict.fromkeys(("eps_estimate", "eps_actual", "surprise_pct"))
    for row in filed:
        if row["code"] and first is not None and row["session"] > first:  # takvimde yok: ara rakam (ör. teslimat adedi)
            others.append(row)
        else:
            joined.append({**facts, "kind": "earnings", "rank": row["rank"], "url": row["url"], "session": row["session"]})
    return joined + others
