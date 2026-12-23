"""Kaynaktaki yanlış pay sayılarını onarır (G-1062).

SEC kayıtlarında ve Yahoo'da aynı şirketin pay sayısı bazı dönemlerde bin ya da milyon kat yanlış gelir (şirket "bin
adet" yazacağına "adet" yazmış), bazı dönemlerde 1, 100, 1000 gibi bir yer tutucudur (kuruluş bilançosu), bazılarında da
dönem sonundan sonraki bölünmeyi şimdiden içerir. Piyasa değeri = pay sayısı × dönem sonundaki ham fiyat olduğundan üç
hata da F/K ve PD/DD'yi aynı oranda bozar.

Ölçü: bölünmelerden arındırılmış pay sayısı (pay × dönem sonundan bugüne bölünme katı) komşu dönemlerde az değişir. Her
kayda bir çarpan seçilir (1, bin, milyon ya da sonraki bölünmenin tersi): sıçramaların toplamı ve değiştirilen kayıt
sayısı en az olsun. Yine de komşularından kopuk kalan sayı boşaltılır; hesap o zaman önceki dönemin payını kullanır.

Komşular iki yandadır, yani bir kaydın onarımı sonraki dönemlere de bakar. Bu, stratejiye gelecek bilgisi vermez:
gerçek pay sayısı o gün zaten biliniyordu, düzeltilen kaynağın yazım hatasıdır. Bütün dönemleri aynı katla yanlış olan
şirket bu yolla görülmez; bilinen örneği `CLASS_FACTOR`'dadır.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

UNITS = (1e3, 1e-3, 1e6, 1e-6)
UNIT_PENALTY = 0.35  # yeni bir birime geçmenin bedeli (log10): gerçek 2 katlık artış çarpanla açıklanmasın
RECORD_PENALTY = 0.02  # değiştirilen her kayıt: kararsız kalınca kaynağın sayısı kalsın
SPLIT_PENALTY = 0.10  # SEC ve BIST bölünmüş sayıyı en çok birkaç dönem erken yazar (Yahoo bütün geçmişi yeniler)
MIN_STEP = 1.15  # ham/düzeltilmiş fiyat oranındaki daha küçük basamak temettüdür
RATIO_TOLERANCE = 0.03
SIMPLE_RATIOS = np.array([5 / 4, 4 / 3, 3 / 2, 5 / 2, *range(2, 101)])
PLAUSIBLE = (1e6, 1e12)  # borsadaki şirketin pay sayısı; dışında kalan seçenek kayıt başına `ODD_PENALTY` öder
ODD_PENALTY = 0.10  # yanlış dönemler doğrulardan çoksa doğruları yanlış birime çevirmesin
BLANK_PENALTY = 0.8  # iki yanından 2,5 kat ayrı duran tek dönem ya da uçta 6 kattan büyük sıçrama boşaltılır
MAX_CHAINS = 40  # en ucuz zincirler; gerisi kazanamayacak kadar pahalıdır
LEVEL = "share_level"  # kayda eklenen kalem: pay sayısı × dönem sonundan sonraki bölünmeler
# Yahoo bölünmeden sonra geçmiş dönemlerin pay sayısını da yeniler ama ne zaman yenilediği bilinmez.
YAHOO_BASES = {"aciklama", "tahmini"}

# B sınıfı hisse için kaynaktaki sayı A sınıfı karşılığıdır (1 A = 1500 B; 21.01.2010 bölünmesinden önce 30 B).
# Gece paketi çevrilmiş sayıyı taşıyabilir: `CLASS_LIMIT` üstü zaten B payıdır, ikinci kez çarpılmaz.
CLASS_LIMIT = 1e7
CLASS_FACTOR = {"BRK-B": (("2010-01-21", 30.0), ("9999-12-31", 1500.0))}


def in_listed_class(symbol: str, records: list[dict]) -> list[dict]:
    """Pay sayısı başka sınıfın payı cinsinden gelen hissede kayıtları işlem gören sınıfa çevirir."""
    factors = CLASS_FACTOR.get(symbol.upper())
    if not factors:
        return records
    return [_with_shares(r, shares * next(f for until, f in factors if r["end"] < until))
            if 0 < (shares := r["values"].get("shares") or 0) < CLASS_LIMIT else r for r in records]


def _with_shares(record: dict, shares: float | None) -> dict:
    return {**record, "values": {**record["values"], "shares": shares}}


def diluted(shares: float, before: float, level: float | None, level_before: float | None) -> bool:
    """Pay sayısı arttı mı (Piotroski)? Arada bölünme varsa bölünmelerden arındırılmış sayılar (`LEVEL`) karşılaştırılır;
    bölünme katı fiyattan okunduğu için küçük fark artış sayılmaz."""
    if not level or not level_before or not shares or not before or abs((level / shares) / (level_before / before) - 1) < 1e-9:
        return shares > before
    return level > level_before * (1 + RATIO_TOLERANCE)


def _placeholder(shares: float) -> bool:
    """1, 100, 2000, 25000: kuruluş bilançosundaki simgesel sayı. Milyon cinsinden yazılmış 380 değildir."""
    if shares >= 1e5 or shares != int(shares):
        return False
    digits = len(str(int(shares)).rstrip("0"))
    return digits == 1 or (digits == 2 and shares >= 1000)


def _split_steps(raw: np.ndarray, close: np.ndarray, any_ratio: bool) -> tuple[np.ndarray, np.ndarray]:
    """(bölünmeden önceki son mumun sırası, kat). `any_ratio` (BIST bedelsizi) değilse kat 2, 3/2 gibi basit bir oran
    olmalı: şirket bölünmesi (Altria 2008) fiyatı böler ama pay sayısını değiştirmez."""
    ratio = raw / close
    step = ratio[:-1] / ratio[1:]
    size = np.maximum(step, 1 / step)
    found = np.flatnonzero(size > MIN_STEP)
    if not any_ratio and len(found):
        error = np.abs(size[found][:, None] / SIMPLE_RATIOS[None, :] - 1)
        exact = SIMPLE_RATIOS[error.argmin(axis=1)]  # aynı güne düşen temettü katı biraz oynatır (5,04 → 5)
        near = error.min(axis=1) <= RATIO_TOLERANCE
        found, exact = found[near], exact[near]
        return found, np.where(step[found] > 1, exact, 1 / exact)
    return found, step[found]


def _choose(options: list[list[tuple[float, float, float]]], blanks: list[float]) -> list[int | None]:
    """Her kayda bir seçenek ya da None (boşalt): sıçramalar + bedeller en az (dinamik programlama). Seçenek:
    (arındırılmış pay sayısı log10, birim, bedel); `blanks`: kaydı boşaltmanın bedeli. Boşaltılan kayıt zincire
    girmez, komşuları birbirine bakar."""
    # Zincir: (toplam bedel, (son kalan kaydın değeri, birimi) ya da None, seçimler)
    chains: list[tuple[float, tuple[float, float] | None, tuple | None]] = [(0.0, None, None)]
    for record, blank in zip(options, blanks):
        cheapest: dict[tuple[float, float] | None, tuple] = {}  # aynı yerde biten zincirlerden en ucuzu yeter
        for cost, last, picks in chains:
            steps = [(cost + blank, last, None)]
            for i, (value, unit, penalty) in enumerate(record):
                step = cost + penalty + (UNIT_PENALTY if unit and (last is None or last[1] != unit) else 0.0)
                steps.append((step + (abs(value - last[0]) if last else 0.0), (value, unit), i))
            for total, place, pick in steps:
                if place not in cheapest or total < cheapest[place][0]:
                    cheapest[place] = (total, place, (pick, picks))
        chains = sorted(cheapest.values(), key=lambda chain: chain[0])[:MAX_CHAINS]
    picks, out = chains[0][2], []
    while picks is not None:
        out.append(picks[0])
        picks = picks[1]
    return out[::-1]


def multipliers(shares: list[float], later: list[np.ndarray], restated: bool = False) -> list[float | None]:
    """Dönem sırasındaki her pay sayısı için çarpan; None: sayı kullanılamaz. `later`: kaydın dönem sonundan sonraki
    bölünmelerin birikimli katları. `restated`: kaynak eski dönemleri de bölünmüş sayıyla yeniler (Yahoo)."""
    split_penalty = RECORD_PENALTY if restated else SPLIT_PENALTY
    factors, options, blanks = [], [], []
    for count, splits in zip(shares, later):
        placeholder = _placeholder(count)
        units = () if placeholder else UNITS
        level = math.log10(count) + (math.log10(splits[-1]) if len(splits) else 0.0)
        choices = [(1.0, 0.0, 0.0), *((unit, math.log10(unit), RECORD_PENALTY) for unit in units),
                   *((1 / float(split), 0.0, split_penalty) for split in splits)]
        blanks.append(ODD_PENALTY if placeholder else BLANK_PENALTY)
        factors.append([factor for factor, _, _ in choices])
        options.append([(round(level + math.log10(factor), 6), unit,
                         penalty + (0.0 if placeholder or PLAUSIBLE[0] <= count * factor <= PLAUSIBLE[1] else ODD_PENALTY))
                        for factor, unit, penalty in choices])
    return [None if pick is None else choice[pick] for choice, pick in zip(factors, _choose(options, blanks))]


def repair(records: list[dict], days: np.ndarray, raw: np.ndarray, close: np.ndarray) -> list[dict]:
    """Pay sayıları onarılmış kayıtlar; dönem sonundan sonra bölünen hissede `LEVEL` kalemi de eklenir. Değişmeyen kayıt
    aynı nesnedir. Fiyatı başlamamış dönemlere dokunulmaz."""
    good = np.isfinite(raw) & np.isfinite(close) & (raw > 0) & (close > 0)
    days, raw, close = days[good], raw[good], close[good]
    if not len(days):
        return records
    first = str(days[0])
    counts = sorted({(r["end"], r["available"], float(r["values"]["shares"])) for r in records
                     if (r["values"].get("shares") or 0) > 0 and r["end"] >= first})
    if not counts:
        return records
    bases = {r.get("basis") for r in records}
    at, step = _split_steps(raw, close, any_ratio=bases == {"yasal_sure"})
    anchors = np.searchsorted(days, np.array([end for end, _, _ in counts], dtype="datetime64[D]"), side="right") - 1
    later = [np.cumprod(step[at >= anchor]) for anchor in anchors]
    if bases <= YAHOO_BASES and len(later[-1]):  # son bölünmeden sonra dönem yok: sayılar eski mi yeni mi bilinmez
        factors: list[float | None] = [None] * len(counts)
    else:
        factors = multipliers([shares for _, _, shares in counts], later, bases <= YAHOO_BASES)
    fixed = {key: (factor, splits[-1] if len(splits) else 1.0) for key, factor, splits in zip(counts, factors, later)
             if factor != 1.0 or len(at)}
    if not fixed:
        return records
    out = []
    for record in records:
        shares = record["values"].get("shares")
        key = (record["end"], record["available"], float(shares)) if shares else None
        if key in fixed:
            factor, split = fixed[key]
            if factor is None:
                record = _with_shares(record, None)
            else:
                record = _with_shares(record, shares if factor == 1.0 else key[2] * factor)
                record["values"][LEVEL] = record["values"]["shares"] * float(split)
        out.append(record)
    return out


def repair_for(records: list[dict], prices: pd.DataFrame) -> list[dict]:
    """`repair`, fiyat tablosundan; ham kapanış yoksa bölünmeler bilinmez, kayıtlar olduğu gibi döner."""
    if prices.empty or "raw_close" not in prices.columns:
        return records
    index = pd.DatetimeIndex(prices.index)
    index = index.tz_convert("UTC").tz_localize(None) if index.tz is not None else index
    return repair(records, index.to_numpy().astype("datetime64[D]"), prices["raw_close"].to_numpy(dtype=float),
                  prices["close"].to_numpy(dtype=float))
