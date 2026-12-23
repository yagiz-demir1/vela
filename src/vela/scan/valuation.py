"""Ucuzluk analizi (G-521): bir hissenin F/K, PD/DD ve FD/FAVÖK'ü kendi geçmişine ve sektörüne göre ucuz mu pahalı mı.

İki karşılaştırma:
- Kendi geçmişi: bugünkü oran, şirketin son 10 yıldaki (2520 işlem günü) günlük oranlarının yüzde kaçından büyük ya da
  eşit (yüzdelik). Her günün değeri sadece o gün açıklanmış dönemlerden (`fundamentals_pit.on_bars`), yüzdelik de
  sadece o güne kadarki günlerden hesaplanır: geleceğe bakmaz. En az 1 yıllık (250 gün) geçmiş gerekir.
- Sektör: bugünkü oranın, aynı pazar ve sektördeki diğer hisselerin bugünkü oranlarının ortancasına oranı (en az 3 şirket).

Sıfır ya da eksi oran (zarar eden şirkette F/K) anlamsız sayılır: yüzdeliğe ve ortancaya girmez.
"Ucuz" oranın yükseleceği anlamına gelmez; bu sadece bugünkü değerin konumudur.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.metrics import finite_or_none

RATIOS = ("fk", "pddd", "fd_favok")
COMPARABLE_FROM = "fin_karsilastirma_basi"  # `fundamentals_pit.COMPARABLE_FROM` ile aynı (döngüsel içe aktarma olmasın)
WINDOW = 2520  # 10 yıl
MIN_HISTORY = 250  # 1 yıl
CHEAP_PERCENTILE, EXPENSIVE_PERCENTILE = 25.0, 75.0
CHEAP_RELATIVE, EXPENSIVE_RELATIVE = 0.8, 1.25
MIN_PEERS = 3
MAX_SYMBOLS = 30  # sektör benzerleriyle birlikte yüzlerce şirket indirilebilir
PEER_LIMIT = 10
MAX_TOTAL = 150  # bir istekte indirilen en çok şirket (seçilenler + sektör benzerleri)
STALE_DAYS = 14  # son mumu en yenisinden bu kadar gün eski olan şirket sayılmaz (borsadan çıkmış, güncellenemedi)
RULES = {"cheap_percentile": CHEAP_PERCENTILE, "expensive_percentile": EXPENSIVE_PERCENTILE,
         "cheap_relative": CHEAP_RELATIVE, "expensive_relative": EXPENSIVE_RELATIVE, "min_peers": MIN_PEERS,
         "window_years": WINDOW / 252, "min_history_days": MIN_HISTORY}

VERDICTS = {
    "ucuz": "Ucuz",
    "pahali": "Pahalı",
    "karisik": "Karışık",
    "notr": "Nötr",
    "veri_az": "Veri az",
}


def history_percentile(values: pd.Series, window: int = WINDOW, min_history: int = MIN_HISTORY) -> pd.Series:
    """Her gün: o günkü değer, kendisi dahil son `window` gündeki geçerli (> 0) değerlerin yüzde kaçından büyük ya da
    eşit (0–100; eşitlerde ortalama sıra). Geçerli değer `min_history`'den azsa ya da bugünkü değer geçersizse NaN."""
    series = pd.Series(values, dtype=float)
    series = series.where(series > 0)
    return series.rolling(window, min_periods=min_history).rank(pct=True) * 100


def regime_percentile(values: pd.Series, since: str | None, window: int = WINDOW,
                      min_history: int = MIN_HISTORY) -> pd.Series:
    """`history_percentile`, ama `since` gününden öncesi ve sonrası ayrı ayrı (G-1202): enflasyon muhasebesi yapan BIST
    şirketinde iki dönemin oranları aynı ölçekte değildir; her gün yalnız kendi dönemiyle karşılaştırılır."""
    if not since or values.empty:
        return history_percentile(values, window, min_history)
    days = pd.DatetimeIndex(values.index)
    late = (days.tz_localize(None) if days.tz else days) >= pd.Timestamp(since)
    parts = [history_percentile(values[mask], window, min_history) for mask in (~late, late) if mask.any()]
    return pd.concat(parts)


def current(frame: pd.DataFrame, name: str) -> dict:
    """Son mumdaki oran, geçmiş yüzdeliği ve yüzdeliğin dayandığı yıl sayısı."""
    column = "fin_" + name
    if column not in frame.columns or frame.empty:
        return {"value": None, "percentile": None, "years": 0.0}
    values = frame[column].astype(float)
    since = frame.attrs.get(COMPARABLE_FROM)  # G-1202: enflasyon muhasebesi öncesi dönem karşılaştırmaya girmez
    if since:
        days = pd.DatetimeIndex(values.index)
        values = values[(days.tz_localize(None) if days.tz else days) >= pd.Timestamp(since)]
        if values.empty:
            return {"value": None, "percentile": None, "years": 0.0, "since": since}
    value = finite_or_none(values.iloc[-1])
    if value is not None and value <= 0:
        value = None
    percentile = finite_or_none(history_percentile(values).iloc[-1]) if value is not None else None
    valid = int((values.iloc[-WINDOW:] > 0).sum())
    return {"value": value, "percentile": percentile, "years": round(valid / 252, 1), "since": since or None}


def median(values: list[float]) -> float | None:
    clean = [v for v in values if v is not None and v > 0]
    return float(np.median(clean)) if clean else None


def with_sector(own: dict, peers: list[float | None]) -> dict:
    """Oran özetine sektör ortancası, şirket sayısı ve oran (`relative`) ekler; şirket azsa oran boş."""
    clean = [v for v in peers if v is not None and v > 0]
    middle = median(clean)
    relative = own["value"] / middle if own["value"] is not None and middle and len(clean) >= MIN_PEERS else None
    return {**own, "sector_median": middle, "sector_n": len(clean), "relative": relative}


def verdict(ratios: dict[str, dict]) -> dict:
    """Sinyaller: yüzdelik ≤ 25 ucuz, ≥ 75 pahalı; sektöre oran ≤ 0,8 ucuz, ≥ 1,25 pahalı.
    En az 2 sinyal hesaplanamadıysa "veri az"; hem ucuz hem pahalı sinyal varsa "karışık"; en az 2 ucuz (pahalı yok)
    "ucuz", en az 2 pahalı (ucuz yok) "pahalı"; kalanı "nötr"."""
    cheap = expensive = available = 0
    for item in ratios.values():
        pct, rel = item.get("percentile"), item.get("relative")
        if pct is not None:
            available += 1
            cheap += pct <= CHEAP_PERCENTILE
            expensive += pct >= EXPENSIVE_PERCENTILE
        if rel is not None:
            available += 1
            cheap += rel <= CHEAP_RELATIVE
            expensive += rel >= EXPENSIVE_RELATIVE
    if available < 2:
        key = "veri_az"
    elif cheap and expensive:
        key = "karisik"
    elif cheap >= 2:
        key = "ucuz"
    elif expensive >= 2:
        key = "pahali"
    else:
        key = "notr"
    return {"key": key, "label": VERDICTS[key], "cheap": cheap, "expensive": expensive, "signals": available}
