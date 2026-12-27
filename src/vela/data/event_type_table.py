"""Tür tablosu (G-1606): bir olay türünün bütün örnekleri ve olaydan 1 gün, 1 hafta, 1 ay sonraki değişim.

Sayılar Olaylar ekranınınkiyle aynıdır (`event_effect`): olaydan SONRAKİ hareket, neden değil.

- `tables`: piyasa başına bir tablo. Başka ülkelerin seçiminde ilk tablo her satırda o ülkenin kendi endeksidir (`OWN`).
- Satırda listedeki her örnek vardır; fiyatı olmayanın ya da süresi dolmayanın sayısı None'dır.
- Özet (`summary`: örnek sayısı, ortanca, kaçında yükseldi) yalnız `until` gününden önce biten süreleri sayar: ayrılmış
  dönemin (29.11.2024 sonrası) fiyatı satırda görünür, "sonrasında genelde ne oldu" sorusuna cevap vermez. Satırın hangi
  sürelerinin sayıldığı `counted`ta yazar. Aynı kapanıştan başlayan iki kayıt özette bir kez sayılır.
- Şans olasılığı (`chance`, G-1607): olay günlerinin hepsi birlikte takvimde kaydırılır (aralarındaki uzaklık korunur) ve her
  kaydırmada ortanca yeniden hesaplanır; `chance`, ortancası alışılmıştan en az bu kadar uzak düşen kaydırmaların payıdır.
  Kaydırmalar eşit aralıklı, yani sonuç her seferinde aynıdır. `MIN_EXAMPLES`ten az örnekte None: ekran "örnek az" der.
- Çok sayıda tür ve piyasaya bakınca birkaçı yalnız şansla da düşük çıkar; kaç tane beklendiğini `luck` söyler.
"""

from __future__ import annotations

import statistics

import numpy as np
import pandas as pd

from vela.data import event_effect

SPANS = {"d1": 1, "d5": event_effect.WEEK, "d20": event_effect.MONTH}
MIN_EXAMPLES = 5
LUCK_LIMIT = 0.05
MAX_SHIFTS = 5000
OWN = "own"
OWN_FIRST = "other_election"  # ABD seçiminde ülkenin endeksi zaten S&P 500


def tables(kind: str, records: list[dict], closes: dict[str, pd.Series], until: str | None) -> list[dict]:
    """`closes`: sembol → pozitif, tarih sıralı günlük kapanış. Fiyatı hiç olmayan piyasa listede yer almaz."""
    chosen = [record for record in records if record["type"] == kind]
    known = closes if until is None else {symbol: close[close.index < pd.Timestamp(until)] for symbol, close in closes.items()}
    markets = ([OWN] if kind == OWN_FIRST else []) + [
        symbol for symbol in event_effect.WORLD
        if symbol in closes or (symbol == event_effect.OIL and event_effect.OLD_OIL in closes)]
    return [{"symbol": market, **_table(market, chosen, closes, known)} for market in markets]


def _table(market: str, records: list[dict], closes: dict[str, pd.Series], known: dict[str, pd.Series]) -> dict:
    rows, counted = [], {}
    for record in sorted(records, key=lambda record: record["date"], reverse=True):
        symbol = event_effect.OWN_INDEX.get(record.get("country", ""), "") if market == OWN else market
        shown, usable = (event_effect.measured(symbol, record, source) or {} for source in (closes, known))
        spans = [span for span in SPANS if usable.get(span) is not None]
        rows.append({"id": record["id"], "date": record["date"], "symbol": shown.get("symbol"),
                     **{span: shown.get(span) for span in SPANS}, "counted": spans})
        if usable:
            counted[usable["symbol"], usable["base"]] = usable
    return {"rows": rows, "summary": {span: _summary(span, [row for row in counted.values() if row[span] is not None], known)
                                      for span in SPANS}}


def _summary(span: str, examples: list[dict], known: dict[str, pd.Series]) -> dict:
    moves = [row[span] for row in examples]
    return {"n": len(moves), "median": round(statistics.median(moves), 4) if moves else None, "up": sum(move > 0 for move in moves),
            "chance": _chance(SPANS[span], examples, known) if len(moves) >= MIN_EXAMPLES else None}


def _chance(days: int, examples: list[dict], known: dict[str, pd.Series]) -> float:
    first = event_effect.FIRST_ROW
    moves = {}
    for symbol in {row["symbol"] for row in examples}:
        values = known[symbol].to_numpy(dtype=float)[first:]
        moves[symbol] = values[days:] / values[:-days] - 1
    count = min(MAX_SHIFTS, max(len(series) for series in moves.values()))
    shifts = np.arange(count) / count  # serinin payı: ülkelerin endeksleri farklı uzunlukta
    shifted = np.empty((count, len(examples)))
    for column, row in enumerate(examples):
        series = moves[row["symbol"]]
        shifted[:, column] = series[(row["base"] - first + (shifts * len(series)).astype(int)) % len(series)]
    medians = np.median(shifted, axis=1)  # ilk satır kaydırılmamış hâli, yani gerçek örnekler
    distance = np.abs(medians - np.median(medians))
    return round(float(np.mean(distance >= distance[0] - 1e-12)), 4)


def luck(markets: list[dict]) -> dict:
    """Bütün türlerin tablolarında kaç olasılık hesaplandı, kaçı sınırın altında, yalnız şansla kaçı altında kalırdı."""
    chances = [span["chance"] for market in markets for span in market["summary"].values() if span["chance"] is not None]
    return {"tests": len(chances), "limit": LUCK_LIMIT, "expected": round(len(chances) * LUCK_LIMIT, 1),
            "found": sum(chance < LUCK_LIMIT for chance in chances)}
