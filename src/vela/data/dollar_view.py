"""Finansallar sekmesinin dolar görünümü (G-1886): her dönem, bilançonun açıklandığı günün kuruyla dolara çevrilir.

Sıra: (1) enflasyon muhasebesinde tablo son dönemin parasına çevrilmiş gelir; rakam önce kendi ayının parasına, yani
açıklandığı haline döner. (2) Açıklandığı günün (tatilse son işlem gününün) kapanış kuruna bölünür. Pay sayısı ve oranlar
değişmez; büyüme dolar tutarlarından yeniden hesaplanır. Piyasa değeri son kurla çevrilir.

Lira hızla değer kaybederken bu yöntem geliri yılın ortalama kuruna göre düşük gösterir: istenen ölçü "açıklandığı gün
kaç dolardı"dır.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from vela.data import chart_currency, fundamentals_pit, money_month, report_days
from vela.data.fundamentals import DETAIL_ITEMS, GROWTH_KEYS, ITEMS, MONEY_KINDS, UNSCALED_CODES, _growth_series

TARGET = "USD"
REAL_DAYS = frozenset({"aciklama", "sec_basvuru"})  # açıklanma günü kaynaktan bilinen kayıtlar
ReadFx = Callable[[str], pd.DataFrame]
NOMINAL_TITLES = frozenset(item.title for item in DETAIL_ITEMS["i"] if item.keys[0] in UNSCALED_CODES)


def rates(currency: str | None, read_fx: ReadFx | None) -> pd.Series | None:
    """1 birim paranın gün gün dolar değeri. Çevirme gerekmiyorsa ya da kur tanımlı değilse None; kur okunamazsa
    ValueError."""
    if read_fx is None or not currency or currency == TARGET or currency not in chart_currency.FX_SYMBOLS:
        return None
    return chart_currency.daily_factor({"currency": currency}, TARGET, read_fx)


def once(read_fx: ReadFx | None) -> ReadFx | None:
    """Aynı istek içinde bir kuru bir kez okur; okunamadıysa onu da hatırlar (karşılaştırmada her şirkette yeniden
    beklenmesin)."""
    if read_fx is None:
        return None
    lock = threading.Lock()
    known: dict[str, pd.DataFrame | Exception] = {}

    def read(symbol: str) -> pd.DataFrame:
        with lock:
            if symbol not in known:
                try:
                    known[symbol] = read_fx(symbol)
                except Exception as exc:
                    known[symbol] = exc
            found = known[symbol]
        if isinstance(found, Exception):
            raise found
        return found
    return read


def rate_on(series: pd.Series, day: date) -> float | None:
    """O günün kuru; kur başlamadan önce None."""
    value = float(chart_currency.rate_on(series, [pd.Timestamp(day)])[0])
    return value if np.isfinite(value) else None


def report_day(symbol: str, end: date, records: list[dict] | None = None, today: date | None = None) -> tuple[date, bool]:
    """(bilançonun açıklandığı gün, tahmini mi). BIST'te KAP günü, yoksa yasal son gün; diğerlerinde kaynağın açıklama
    günü (kayıtta bir gün sonrası yazar), yoksa olağan gecikme. Tahmin bugünü geçmez."""
    today = today or date.today()
    if symbol.upper().endswith(".IS"):
        known = report_days.announced(symbol, end)
        if known:
            return known, False
        guess = fundamentals_pit.bist_available(end) - timedelta(days=1)
    else:
        found = [record for record in records or [] if record["end"][:7] == f"{end:%Y-%m}"]
        real = [date.fromisoformat(record["available"]) for record in found if record.get("basis") in REAL_DAYS]
        if real:
            return min(real) - timedelta(days=1), False
        guess = end + timedelta(days=fundamentals_pit.GUESS_DAYS["A" if end.month == 12 else "Q"])
    return min(guess, today), True


def column_end(label: str) -> date:
    """"2024" ya da "2025 Ç3" → dönem sonu (dönem sonu yazılmamış eski kayıt için)."""
    month = int(label[-1]) * 3 if "Ç" in label else 12
    return (pd.Timestamp(int(label[:4]), month, 1) + pd.offsets.MonthEnd(0)).date()


def tables(data: dict[str, Any], price_currency: str | None, read_fx: ReadFx | None,
           records: list[dict] | None = None) -> dict[str, Any] | None:
    """`get_financials` cevabının dolar karşılığı: aynı biçimde tablolar, büyüme, piyasa değeri ve sütunların günleri.
    Çevirme gerekmiyorsa None; kur okunamazsa ValueError."""
    series = rates(data.get("currency"), read_fx)
    if series is None or not data.get("columns"):
        return None
    ends = [date.fromisoformat(end) for end in data["ends"]] if data.get("ends") else [column_end(c) for c in data["columns"]]
    days = [report_day(data["symbol"], end, records) for end in ends]
    plain = [rate_on(series, day) for day, _ in days]
    money = data.get("money_month")
    prices = [money_month.factor(money, f"{end:%Y-%m}") if money else 1.0 for end in ends]
    factors = [None if rate is None or price is None else rate * price for rate, price in zip(plain, prices, strict=True)]

    def converted(row: dict[str, Any]) -> dict[str, Any]:
        if row.get("kind", "money") not in MONEY_KINDS:
            return row
        used = plain if row.get("title") in NOMINAL_TITLES and "kind" in row else factors
        return {**row, "values": [None if value is None or rate is None else value * rate
                                  for value, rate in zip(row["values"], used, strict=True)]}
    result: dict[str, Any] = {name: [converted(row) for row in data.get(name) or []] for name in ITEMS}
    result["detail"] = {name: [converted(row) for row in rows] for name, rows in (data.get("detail") or {}).items()}
    rows = {row["key"]: row["values"] for row in result["income"]}
    result["growth"] = {key: _growth_series(rows[key], ends, data["period"]) for key in GROWTH_KEYS if key in rows}
    old = data.get("stats") or {}
    grown = {f"{key}_growth": values[-1] if data.get("stats_basis") and values else None
             for key, values in result["growth"].items()}
    result["stats"] = {**old, **grown, "market_cap": market_value(old.get("market_cap"), price_currency, read_fx)}
    return {**result, "currency": TARGET, "days": [day.isoformat() for day, _ in days],
            "guessed": [guessed for _, guessed in days], "rates": plain}


def market_value(value: float | None, currency: str | None, read_fx: ReadFx | None) -> float | None:
    """Piyasa değeri son kurla; kur yoksa None."""
    if value is None or currency == TARGET:
        return value
    series = rates(currency, read_fx)
    return None if series is None or series.empty else value * float(series.iloc[-1])
