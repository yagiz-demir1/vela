"""Finansal tabloların para ayı (G-951): enflasyon muhasebesi yapan BIST şirketinde her rakam bir ayın parasıyladır.

Enflasyon muhasebesinde (TMS 29) şirket 9 aylık raporunu eylül parasıyla, 6 aylık raporunu haziran parasıyla yazar. İki
birikim olduğu gibi çıkarılırsa çeyrek yanlış çıkar (BİM 2026/Ç3: 270,8 milyar; açıklanan 245,7). İş Yatırım ayrıca
geçen yılın dönemlerini sonraki yılın raporundan alır: rakam bir yıl sonranın parasına çevrilmiş olur.

22.12.2026 ölçümü (100 BIST hissesi; oranlar `veri/makro/tufe_tr.csv` ile aynı):
- (yıl, ay) akım kalemleri: (yıl+1, ay) raporu çıktıysa onun ayının parası, çıkmadıysa kendi ayının.
- 12 ay: (yıl+1, 12) çıktıysa onun, çıkmadıysa yıl+1'in en yeni ara döneminin parası.
- Ara dönem bilançosu kendi ayının parasıyla kalır; aralık bilançosu 12 aylık akımlar gibi taşınır.
- 2022 yıllığı ve 2023 ara dönemlerinden itibaren; öncesi olduğu gibi (nominal).
- Enflasyon muhasebesi yapan şirketin dönem başı nakdi (4CBK) yıl içinde her çeyrek büyür; yapmayanda aynı kalır.

Ay "2026-09" biçiminde yazılır; None: rakam çevrilmemiş (kendi döneminin parası).
"""

from __future__ import annotations

import os
from functools import lru_cache

from vela.data import macro

Period = tuple[int, int]
SERIES = "tufe_tr"
FIRST_ANNUAL, FIRST_INTERIM = 2022, 2023  # İş Yatırım'da enflasyon muhasebeli ilk yıllık ve ilk ara dönem yılı
FLAT_OPENING = 0.005  # dönem başı nakit ara dönemlerde bundan az oynuyorsa şirket enflasyon muhasebesi yapmıyor
CARRY_MONTHS = 3  # endeksi henüz gelmemiş ayda son endeks en çok bu kadar ay taşınır


def label(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


@lru_cache(maxsize=8)
def _prices(path: str, stamp: float) -> dict[str, float]:
    frame = macro.load_series(SERIES)
    return {f"{period:%Y-%m}": float(value) for period, value in zip(frame["period"], frame["value"], strict=True)}


def _index() -> dict[str, float]:
    path = macro.default_macro_dir() / f"{SERIES}.csv"
    try:
        return _prices(str(path), os.stat(path).st_mtime)
    except (OSError, KeyError, ValueError):
        return {}


def version() -> tuple[str, float | None] | None:
    """Endeks dosyası ve değişme zamanı (dosya yoksa zaman None): çevrilmiş rakamı saklayan kod bununla yeniler.

    Dosya var ama okunamıyorsa (ör. o an kilitli) None: o sırada hesaplanan rakam saklanmaz. Bir kez okunan dosya
    `_prices` belleğinde durduğu için sonraki hesaplar da okunmuş sayılır."""
    path = macro.default_macro_dir() / f"{SERIES}.csv"
    try:
        stamp = os.stat(path).st_mtime
    except OSError:
        return str(path), None
    return (str(path), stamp) if _index() else None


def _number(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def factor(source: str, target: str) -> float | None:
    """`source` ayının parasını `target` ayının parasına çeviren çarpan (TÜFE oranı); endeks yoksa None."""
    if source == target:
        return 1.0
    prices = _index()
    if not prices:
        return None
    last = max(prices)

    def price(month: str) -> float | None:
        if month > last and _number(month) - _number(last) <= CARRY_MONTHS:
            month = last
        return prices.get(month)
    old, new = price(source), price(target)
    return new / old if old and new else None


def convert(value: float | None, source: str, target: str) -> float | None:
    rate = factor(source, target)
    return value * rate if value is not None and rate is not None else None


def flat_years(openings: dict[int, list[float]]) -> dict[int, bool]:
    """Yıl → dönem başı nakit ara dönemlerde aynı mı (en az iki ara dönemi olan yıllar)."""
    return {year: max(found) / min(found) - 1 <= FLAT_OPENING
            for year, found in openings.items() if len(found) >= 2 and min(found) > 0}


def is_flat(flat: dict[int, bool], year: int) -> bool | None:
    """Yılın kendi ara dönemlerinden; yetmiyorsa bilinen en yakın yıldan (eşitlikte yenisi). 2023'ten önce herkes nominal
    yazdığı için o yıllar karara girmez. Hiç bilinmiyorsa None."""
    known = [y for y in flat if y >= FIRST_INTERIM]
    return flat[min(known, key=lambda y: (abs(y - year), -y))] if known else None


def flow_months(periods: set[Period], flat: dict[int, bool]) -> dict[Period, str | None]:
    """Dolu dönemler → akım kalemlerinin para ayı (kural modül açıklamasında)."""
    out: dict[Period, str | None] = {}
    for year, month in periods:
        first = FIRST_ANNUAL if month == 12 else FIRST_INTERIM
        if year < first or is_flat(flat, year) is not False:
            out[(year, month)] = None
            continue
        later = [m for y, m in periods if y == year + 1 and (m == month or month == 12)]
        out[(year, month)] = label(year + 1, max(later)) if later else label(year, month)
    return out


def balance_month(period: Period, flow: str | None) -> str | None:
    """Bilanço kalemlerinin para ayı: ara dönemde kendi ayı, aralıkta akımlarla aynı."""
    return flow if flow is None or period[1] == 12 else label(*period)


def previous_totals(values: dict[Period, dict[str, float]], months: dict[Period, str | None],
                    stocks: frozenset[str] | set[str] = frozenset()) -> dict[Period, dict[str, float] | None]:
    """Her dönem → bir önceki çeyreğin birikimi, o dönemin parasıyla (çeyrek = birikim − bu). Önceki dönem ya da
    endeks yoksa None. Önceki dönemler nominalse (2022) her çeyrek kendi ayının parası sayılıp ayrı çevrilir. `stocks`: birikmeyen
    (dönem sonu) kodlar, sadece son değerleri çevrilir."""
    out: dict[Period, dict[str, float] | None] = {}
    for (year, month), raw in values.items():
        previous = values.get((year, month - 3)) if month > 3 else None
        if not raw or not previous:
            out[(year, month)] = None
            continue
        target, source = months.get((year, month)), months.get((year, month - 3))
        if target is None:
            out[(year, month)] = previous
            continue
        steps = [(month - 3, source)] if source else [(m, label(year, m)) for m in range(3, month, 3)]
        rates = [factor(money, target) for _, money in steps]
        totals = [values.get((year, m)) for m, _ in steps]
        if any(rate is None for rate in rates) or not all(totals):
            out[(year, month)] = None
            continue
        before = [{}, *totals[:-1]] if not source else [{}]
        out[(year, month)] = {code: value * rates[-1] if code in stocks else sum((total.get(code, 0.0) - old.get(code, 0.0)) * rate
                                        for total, old, rate in zip(totals, before, rates, strict=True))
                              for code, value in previous.items()}
    return out
