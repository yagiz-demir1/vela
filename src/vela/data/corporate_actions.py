"""Şirket olayları (07.12): temettü, bölünme ve bilanço açıklama tarihleri.

Grafikte işaret olarak gösterilir (`/api/events`). Kaynak Yahoo (yfinance):
- `history(auto_adjust=False, actions=True)`: temettü ve bölünme günleri ile düzeltilmemiş kapanış
  (temettü verimi = tutar / bir önceki günün kapanışı; düzeltilmiş fiyatla eski temettülerin verimi şişer).
- `get_earnings_dates`: bilanço açıklama tarihleri, hisse başı kâr tahmini ve gerçekleşen.
  Yahoo bu sayfayı her pazar için tutmaz (ör. BIST); yoksa sadece temettü ve bölünme gösterilir.

Sonuçlar sembol başına JSON dosyasında bir gün saklanır.
"""

import json
import math
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from vela.data.filenames import safe_stem
from vela.data.symbols import get_symbol

EARNINGS_LIMIT = 100  # Yahoo'nun üst sınırı; ~25 yıl çeyreklik
# Bir temettü fiyatın yarısından büyükse kaynak verisi şüphelidir (ör. TUPRS.IS 2003: eski TL tutarı, %643.957 verim).
SUSPECT_YIELD_PCT = 50.0


def _yfinance_source(symbol: str) -> dict[str, Any]:
    """Varsayılan kaynak. Bilanço tarihleri alınamazsa hata metni döner, temettü ve bölünme yine gelir."""
    import yfinance as yf

    ticker = yf.Ticker(symbol)
    hist = ticker.history(period="max", auto_adjust=False, actions=True)
    try:
        earn = ticker.get_earnings_dates(limit=EARNINGS_LIMIT)
        error = None if earn is not None and not earn.empty else "Yahoo'da bilanço tarihi yok"
    except Exception as exc:  # sayfa yapısı değişebilir; temettü ve bölünme yine gösterilsin
        earn, error = None, str(exc)
    meta = getattr(ticker, "history_metadata", None) or {}
    # Fiyat ve temettünün gerçek birimi (Londra hisseleri çoğunlukla peni: "GBp").
    return {"history": hist, "earnings": earn, "earnings_error": error, "currency": meta.get("currency")}


def _num(value: Any) -> float | None:
    """Sayıya çevirir; boş, NaN ya da sayı olmayan değer None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


def _day(ts: Any) -> str:
    """Zaman damgasının yerel (borsa saatindeki) günü."""
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def split_text(ratio: float) -> str:
    """Bölünme oranını "yeni:eski" biçiminde yazar: 2.0 → "2:1", 0.1 → "1:10", 1.5 → "3:2"."""
    frac = Fraction(ratio).limit_denominator(1000)
    return f"{frac.numerator}:{frac.denominator}"


def _price_events(hist: pd.DataFrame | None) -> list[dict[str, Any]]:
    if hist is None or hist.empty:
        return []
    events: list[dict[str, Any]] = []
    close = pd.to_numeric(hist.get("Close"), errors="coerce") if "Close" in hist else None
    prev_close = close.shift(1) if close is not None else None
    for i, ts in enumerate(hist.index):
        amount = _num(hist["Dividends"].iloc[i]) if "Dividends" in hist else None
        if amount and amount > 0:
            prev = _num(prev_close.iloc[i]) if prev_close is not None else None
            yield_pct = amount / prev * 100 if prev and prev > 0 else None
            event = {"date": _day(ts), "type": "temettu", "amount": amount, "yield_pct": yield_pct}
            if yield_pct is not None and yield_pct > SUSPECT_YIELD_PCT:
                event.update(yield_pct=None, suspect=True)
            events.append(event)
        ratio = _num(hist["Stock Splits"].iloc[i]) if "Stock Splits" in hist else None
        if ratio and ratio > 0 and ratio != 1:
            events.append({"date": _day(ts), "type": "bolunme", "ratio": ratio, "text": split_text(ratio)})
    return events


def _dividend_yield(hist: pd.DataFrame | None, events: list[dict[str, Any]]) -> float | None:
    """Son 365 günün temettüsü / son kapanış (G-1244): ikisi aynı birimde (Londra'da peni). Şüpheli tutar varsa None."""
    close = pd.to_numeric(hist["Close"], errors="coerce").dropna() if hist is not None and "Close" in hist else None
    if close is None or close.empty or close.iloc[-1] <= 0:
        return None
    first = _day(close.index[-1] - pd.Timedelta(days=365))
    paid = [event for event in events if event["type"] == "temettu" and event["date"] > first]
    return None if any(event.get("suspect") for event in paid) else float(sum(e["amount"] for e in paid) / close.iloc[-1])


def _earnings_events(earn: pd.DataFrame | None, today: date) -> tuple[list[dict[str, Any]], str | None]:
    """Geçmiş bilanço tarihleri ve gelecekteki en yakın tarih."""
    if earn is None or earn.empty:
        return [], None
    past: dict[str, dict[str, Any]] = {}
    upcoming: list[str] = []
    for ts, row in earn.iterrows():
        day = _day(ts)
        actual = _num(row.get("Reported EPS"))
        if pd.Timestamp(day).date() > today or (pd.Timestamp(day).date() == today and actual is None):
            upcoming.append(day)
            continue
        past[day] = {  # aynı güne iki satır gelirse sonuncusu kalır
            "date": day,
            "type": "bilanco",
            "eps_estimate": _num(row.get("EPS Estimate")),
            "eps_actual": actual,
            "surprise_pct": _num(row.get("Surprise(%)")),
        }
        if ts.tzinfo and ts.hour:  # gün başı: saat bilinmiyor
            past[day]["at"] = ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    return list(past.values()), (min(upcoming) if upcoming else None)


def get_corporate_actions(
    symbol: str,
    source: Callable[[str], dict[str, Any]] | None = None,
    cache_dir: str | Path | None = None,
    max_age_days: float = 1,
    today: str | date | None = None,
    kinds: tuple[str, ...] = ("hisse",),
) -> dict[str, Any]:
    """Sembolün temettü, bölünme ve bilanço olayları (tarihe göre sıralı).

    Döner: {symbol, available, currency, events: [{date, type, ...}], next_earnings, warning, dividend_yield (son 12 ay)}.
    Fiyat geçmişi boş geldiyse `complete` False eklenir: temettü ve bölünme bilinmiyor demektir.
    type: "temettu" (amount, yield_pct), "bolunme" (ratio, text), "bilanco" (eps_estimate, eps_actual, surprise_pct; saati biliniyorsa UTC `at`).
    Türü `kinds` içinde olmayan varlıkta kaynak çağrılmaz, `available` False döner (Takip fonların temettüsünü de okur).
    """
    info = get_symbol(symbol)
    base = {"symbol": symbol, "currency": info["currency"], "events": [], "next_earnings": None, "warning": None}
    if info["asset_class"] not in kinds:
        return {**base, "available": False}

    cache_path = Path(cache_dir if cache_dir is not None else ".cache/olaylar") / f"{safe_stem(symbol)}.json"
    old_format = None  # G-1369: temettü verimi olmayan (G-1244 öncesi) kayıt beklemeden yenilenir
    if cache_path.is_file():
        try:
            age = datetime.now() - datetime.fromtimestamp(cache_path.stat().st_mtime)
            if age < timedelta(days=max_age_days):
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                if "dividend_yield" in cached:
                    return cached
                old_format = cached
        except (OSError, json.JSONDecodeError):
            pass

    try:
        raw = (source or _yfinance_source)(symbol)
    except Exception:
        if old_format is None:
            raise
        return old_format  # kaynağa ulaşılamadı: olaylar yine görünsün
    day = pd.Timestamp(today).date() if today is not None else date.today()
    earnings, next_earnings = _earnings_events(raw.get("earnings"), day)
    price_events = _price_events(raw.get("history"))
    dividend_yield = _dividend_yield(raw.get("history"), price_events)
    events = price_events + earnings
    order = {"bilanco": 0, "temettu": 1, "bolunme": 2}
    events.sort(key=lambda e: (e["date"], order[e["type"]]))
    warning = None
    if raw.get("earnings_error"):
        warning = "Bilanço tarihleri kaynaktan alınamadı."  # ham hata metni kullanıcıya gösterilmez (G-1204)
    if raw.get("currency"):
        base["currency"] = raw["currency"]
    result = {**base, "available": True, "events": events, "next_earnings": next_earnings, "warning": warning,
              "dividend_yield": dividend_yield}
    history = raw.get("history")
    if history is None or history.empty:  # kaynak hata vermeden boş döndü: "olay yok" diye saklanmaz
        return {**(old_format or result), "complete": False}

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    return result
