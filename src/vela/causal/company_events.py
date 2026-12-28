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
LATE = 5  # yakında eşi çıkmayan bilançonun bildirimi bu kadar uzakta aranır
AGAIN = 15  # bilançodan sonra bu kadar gün içindeki yeni "Finansal Rapor" düzeltmedir; 2024 yazında iki dönemin raporu 20 gün arayla da geldi


def alone(measured: pd.DataFrame) -> pd.Series:
    """Şirketin kendi başına sert oynadığı günler."""
    own, move = measured["own"], measured["move"]
    return (times_usual(own).abs() > SHARP_OWN) & (own * move > 0) & (own.abs() >= move.abs() / 2)


def _codes(row: dict) -> list[str]:
    return row.get("codes") or []


def _weight(row: dict) -> int | None:
    """Küçük olan önemli; None: tek başına olay değil."""
    if row["kind"] == "earnings":
        return 0
    if row.get("again"):
        return None
    if row["code"]:
        return min((ITEMS.index(code) for code in _codes(row) if code in ITEMS), default=None)
    return next((place for place, name in enumerate(KAP) if row["title"].startswith(name)), None)


def tells(event: dict) -> bool:
    """Olay sert hareketi açıklayabilecek türden mi: okunmuş haber, bilanço ya da hisseyi sık oynatan bildirim."""
    return "kind" not in event or (event["kind"] != "unknown" and _weight({"codes": [event.get("code")], **event}) is not None)


def choose(rows: Iterable[dict], measured: pd.DataFrame) -> list[dict]:
    """`rows`: `block_sources.earnings` ve `filings` satırları; `measured`: `influence.Influence.days`. Günde bir olay, eskiden yeniye."""
    days, sharp, own = measured.index, alone(measured), measured["own"].abs()
    best: dict[pd.Timestamp, tuple] = {}
    for row in _joined(rows, days):
        day, weight = row["session"], _weight(row)
        if row["kind"] == "earnings" and (row["late"] or "filed_on" in row):  # saati bilinmiyor: kapanıştan sonraysa hareket ertesi gündedir
            day = max(days[days.get_loc(day):][:2] if row["late"] else (row["filed_on"], day), key=own.get)
            row = {**row, "session": day}
        if row.get("title", "").startswith(ASKED) or (weight is None and not sharp[day]):
            continue
        place = (len(KAP) if weight is None else weight, row["rank"])
        if day not in best or place < best[day][0]:
            best[day] = (place, row)
    return [best[day][1] for day in sorted(best)]


def _joined(rows: Iterable[dict], days: pd.DatetimeIndex) -> list[dict]:
    """Bilanço ile onun bildirimi tek olaydır: bağlantı bildirimden, rakam takvimden. Fiyatın ölçülmediği günler atılır.

    KAP ilk duyurudur: gün bildirimindir. SEC'e dört iş günü sonra da bildirilebilir: `NEAR` içindeyse takvimin ve bildirimin gününden şirketin
    kendisinin daha çok oynadığı (`filed_on`), daha geçse takvimin günü."""
    rows = list(rows)
    first = min((row["session"] for row in rows if row["kind"] == "earnings"), default=None)
    place = {day: i for i, day in enumerate(days)}
    rows = [row for row in rows if row["session"] in place]
    filed = [row for row in rows if row["kind"] == "filing" and (ITEMS[0] in _codes(row) or row["title"].startswith(REPORT))]
    others = [row for row in rows if row["kind"] == "filing" and row not in filed]
    reports = [dict(row) for row in rows if row["kind"] == "earnings"]
    for reach in (NEAR, LATE):  # önce bütün yakınlar eşleşir: geç bildirim başka bilançonunkini almasın
        for report in reports:
            near = [row for row in filed if abs(place[row["session"]] - place[report["session"]]) <= reach]
            if report.get("filed") or not near:
                continue
            report |= {"url": near[0]["url"], "filed": True}
            if not near[0]["code"]:
                report |= {"session": near[0]["session"], "late": False}
            elif reach == NEAR:
                report |= {"filed_on": near[0]["session"], "late": False}
            filed = [row for row in filed if row not in near]
    facts = dict.fromkeys(("eps_estimate", "eps_actual", "surprise_pct"))
    for row in sorted(filed, key=lambda row: row["session"]):
        if row["code"] and first is not None and row["session"] > first:  # takvimde yok: ara rakam (ör. teslimat adedi)
            others.append(row)
        elif not row["code"] and any(0 <= place[row["session"]] - place[report["session"]] <= AGAIN for report in reports):
            others.append({**row, "again": True})
        else:
            reports.append({**facts, "kind": "earnings", "rank": row["rank"], "url": row["url"], "session": row["session"], "late": False})
    return reports + others
