"""Tür tablosu (G-1606): bir olay türünün bütün örnekleri ve olaydan 1 gün, 1 hafta, 1 ay sonraki değişim.

Sayılar Olaylar ekranınınkiyle aynıdır (`event_effect`): olaydan SONRAKİ hareket, neden değil.

- `tables`: piyasa başına bir tablo. Başka ülkelerin seçiminde ilk tablo her satırda o ülkenin kendi endeksidir (`OWN`).
- Satırda listedeki her örnek vardır; fiyatı olmayanın ya da süresi dolmayanın sayısı None'dır.
- Özet (`summary`: örnek sayısı, ortanca, kaçında yükseldi) yalnız `until` gününden önce biten süreleri sayar: ayrılmış
  dönemin (29.11.2024 sonrası) fiyatı satırda görünür, "sonrasında genelde ne oldu" sorusuna cevap vermez. Satırın hangi
  sürelerinin sayıldığı `counted`ta yazar. Aynı kapanıştan başlayan iki kayıt özette bir kez sayılır.
"""

from __future__ import annotations

import statistics

import pandas as pd

from vela.data import event_effect

SPANS = ("d1", "d5", "d20")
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
    return {"rows": rows, "summary": {span: _summary([row[span] for row in counted.values() if row[span] is not None])
                                      for span in SPANS}}


def _summary(moves: list[float]) -> dict:
    return {"n": len(moves), "median": round(statistics.median(moves), 4) if moves else None, "up": sum(move > 0 for move in moves)}
