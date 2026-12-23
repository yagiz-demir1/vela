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
UNIT_FIT = 0.3  # birimi değişen kayıt önceki kayda 2 kattan yakın düşmeli; değilse birim hatası değildir
RECORD_PENALTY = 0.02  # değiştirilen her kayıt: kararsız kalınca kaynağın sayısı kalsın
# Bölünmüş sayıyla yazılmış döneme geçmenin ve orada kalan her kaydın bedeli. SEC ve BIST en çok birkaç dönem erken
# yazar; uzun süren fark bölünme değil şirket bölünmesidir (Dell 2021: fiyat yarıya indi, pay sayısı aynı kaldı). Yahoo
# bütün geçmişi yeniler, uzun geçmiş onarımı pahalı yapmamalı.
SPLIT_PENALTY, RESTATED_SPLIT_PENALTY = (0.12, 0.05), (0.02, 0.0001)
MIN_STEP = 1.15  # ham/düzeltilmiş fiyat oranındaki daha küçük basamak temettüdür
RATIO_TOLERANCE = 0.03
NEARBY = 5  # basamağın her yanında bakılan dönem
GLITCH_BARS = 10  # bu kadar mum içinde geri dönen basamak bölünme değil bozuk fiyattır
SIMPLE_RATIOS = np.array([5 / 4, 4 / 3, 3 / 2, 5 / 2, *range(2, 101)])
PLAUSIBLE = (1e6, 1e12)  # borsadaki şirketin pay sayısı; dışında kalan seçenek kayıt başına `ODD_PENALTY` öder
ODD_PENALTY = 0.10  # (yer tutucuyu boşaltmanın bedeli de bu) yanlış dönemler doğrulardan çoksa doğruları yanlış birime çevirmesin
BLANK_PENALTY = 0.8  # iki yanından 2,5 kat ayrı duran tek dönem ya da uçta 6 kattan büyük sıçrama boşaltılır
MAX_CHAINS = 40  # en ucuz zincirler; gerisi kazanamayacak kadar pahalıdır
LEVEL = "share_level"  # kayda eklenen kalem: pay sayısı × dönem sonundan sonraki bölünmeler
# Yahoo bölünmeden sonra geçmiş dönemlerin pay sayısını da yeniler ama ne zaman yenilediği bilinmez.
YAHOO_BASES = {"aciklama", "tahmini"}

# B sınıfı hisse için kaynaktaki sayı A sınıfı karşılığıdır (1 A = 1500 B; 21.01.2010 bölünmesinden önce 30 B).
# Gece paketi çevrilmiş sayıyı taşıyabilir: `CLASS_LIMIT` üstü zaten B payıdır, ikinci kez çarpılmaz.
CLASS_LIMIT = 1e7
CLASS_FACTOR = {"BRK-B": (("2010-01-21", 30.0), ("9999-12-31", 1500.0))}


# ABD'de makbuzla (ADS) işlem gören hissede bir makbuzun taşıdığı pay; kaynaktaki pay sayısı makbuzu değil payı sayar
# (G-1093: PDD'nin piyasa değeri 4 kat büyük çıkıyordu). Evrendeki öteki makbuzlar (ASML, ARM) bire birdir.
SHARES_PER_RECEIPT = {"PDD": 4.0}


def in_listed_class(symbol: str, records: list[dict]) -> list[dict]:
    """Pay sayısı başka sınıfın payı ya da makbuzun altındaki pay cinsinden gelen hissede kayıtları işlem gören
    kâğıda çevirir. Kaynağın kaydına bir kez uygulanır (`fundamentals_pit.load(as_published=True)` çevirmez)."""
    per_receipt = SHARES_PER_RECEIPT.get(symbol.upper())
    if per_receipt:
        return [_with_shares(r, r["values"]["shares"] / per_receipt) if r["values"].get("shares") else r for r in records]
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
    found = np.flatnonzero(np.maximum(step, 1 / step) > MIN_STEP)
    kept: list[int] = []
    for at in found:  # bir iki günlük bozuk ham fiyat: gidiş ve dönüş birbirini götürür
        if kept and at - kept[-1] <= GLITCH_BARS and abs(step[kept[-1]] * step[at] - 1) <= RATIO_TOLERANCE:
            kept.pop()
        else:
            kept.append(int(at))
    found = np.array(kept, dtype=int)
    if not any_ratio and len(found):
        size = np.maximum(step[found], 1 / step[found])
        error = np.abs(size[:, None] / SIMPLE_RATIOS[None, :] - 1)
        exact = SIMPLE_RATIOS[error.argmin(axis=1)]  # aynı güne düşen temettü katı biraz oynatır (5,04 → 5)
        near = error.min(axis=1) <= RATIO_TOLERANCE
        found, exact = found[near], exact[near]
        return found, np.where(step[found] > 1, exact, 1 / exact)
    return found, step[found]


def _seen_in_counts(at: np.ndarray, step: np.ndarray, anchors: np.ndarray, shares: np.ndarray) -> np.ndarray:
    """BIST: basamak büyük bir nakit temettü de olabilir. Çevredeki dönemlerde pay sayısı da o kadar arttıysa
    bedelsizdir. Bir yanında dönem olmayan basamak hiçbir karşılaştırmayı etkilemez, kalır."""
    keep = np.ones(len(at), dtype=bool)
    for i, (bar, size) in enumerate(zip(at, step)):
        before, after = shares[anchors <= bar][-NEARBY:], shares[anchors > bar][:NEARBY]
        if size > 1 and len(before) and len(after):
            keep[i] = after.max() / before.min() - 1 >= 0.85 * (size - 1)
    return keep


def _choose(options: list[list[tuple[float, float, int, float]]], blanks: list[float],
            enter_split: float) -> list[int | None]:
    """Her kayda bir seçenek ya da None (boşalt): sıçramalar + bedeller en az (dinamik programlama). Seçenek:
    (arındırılmış pay sayısı log10, birim, şimdiden içerdiği bölünme ya da 0, bedel); `blanks`: kaydı boşaltmanın bedeli.
    Boşaltılan kayıt zincire girmez, komşuları birbirine bakar."""
    # Zincir: (toplam bedel, son kalan kaydın (değer, birim, bölünme)'si ya da None, seçimler)
    chains: list[tuple[float, tuple[float, float, int] | None, tuple | None]] = [(0.0, None, None)]
    for record, blank in zip(options, blanks):
        cheapest: dict[tuple[float, float, int] | None, tuple] = {}  # aynı yerde bitenlerden en ucuzu yeter
        for cost, last, picks in chains:
            steps = [(cost + blank, last, None)]
            for i, (value, unit, split, penalty) in enumerate(record):
                step, jump = cost + penalty, abs(value - last[0]) if last else 0.0
                if last and unit != last[1] and jump > UNIT_FIT:
                    continue
                if unit and (last is None or last[1] != unit):
                    step += UNIT_PENALTY
                if split and (last is None or last[2] != split):
                    step += enter_split
                steps.append((step + jump, (value, unit, split), i))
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
    if max(shares) < 2 * min(shares) and not any(len(splits) for splits in later):
        return [1.0] * len(shares)  # en sık durum: birbirini tutan sayılar, bölünme yok
    found = _search(shares, later, restated, ODD_PENALTY)
    if not any(unit == 0.0 for _, unit in found if unit is not None):
        # Hiçbir kayıt kendi biriminde kalmadı: sayılar birbirini tutuyor demektir, payı gerçekten az olan şirket
        found = _search(shares, later, restated, 0.0)
    return [factor for factor, _ in found]


def _search(shares: list[float], later: list[np.ndarray], restated: bool,
            odd: float) -> list[tuple[float | None, float | None]]:
    """`multipliers`'ın araması: her kayda (çarpan, birim); boşaltılan kayıtta ikisi de None."""
    enter_split, stay_split = RESTATED_SPLIT_PENALTY if restated else SPLIT_PENALTY
    factors, options, blanks = [], [], []
    for count, splits in zip(shares, later):
        placeholder = _placeholder(count)
        units = () if placeholder else UNITS
        level = math.log10(count) + (math.log10(splits[-1]) if len(splits) else 0.0)
        choices = [(1.0, 0.0, 0, 0.0), *((unit, math.log10(unit), 0, RECORD_PENALTY) for unit in units),
                   # bölünme sondan sayılır: aynı bölünme her kayıtta aynı numarayı alır
                   *((1 / float(split), 0.0, len(splits) - i, stay_split) for i, split in enumerate(splits))]
        blanks.append(ODD_PENALTY if placeholder else BLANK_PENALTY)
        factors.append([choice[:2] for choice in choices])
        options.append([(round(level + math.log10(factor), 6), unit, split,
                         penalty + (0.0 if placeholder or PLAUSIBLE[0] <= count * factor <= PLAUSIBLE[1] else odd))
                        for factor, unit, split, penalty in choices])
    return [(None, None) if pick is None else choice[pick]
            for choice, pick in zip(factors, _choose(options, blanks, enter_split))]


def repair(records: list[dict], days: np.ndarray, raw: np.ndarray, close: np.ndarray) -> list[dict]:
    """Pay sayıları onarılmış kayıtlar; bölünen hissede `LEVEL` kalemi de eklenir. Değişmeyen kayıt aynı nesnedir."""
    good = np.isfinite(raw) & np.isfinite(close) & (raw > 0) & (close > 0)
    days, raw, close = days[good], raw[good], close[good]
    counts = sorted({(r["end"], r["available"], float(r["values"]["shares"])) for r in records
                     if (r["values"].get("shares") or 0) > 0})
    if not len(days) or not counts:
        return records
    bases = {r.get("basis") for r in records}
    any_ratio, restated = bases == {"yasal_sure"}, bases <= YAHOO_BASES
    at, step = _split_steps(raw, close, any_ratio)
    anchors = np.searchsorted(days, np.array([end for end, _, _ in counts], dtype="datetime64[D]"), side="right") - 1
    shares = np.array([count for _, _, count in counts])
    if any_ratio:
        keep = _seen_in_counts(at, step, anchors, shares)
        at, step = at[keep], step[keep]
    # Son dönemden sonraki bölünme bütün kayıtlara aynı katla girer: aralarındaki karşılaştırmayı etkilemez.
    known = at < anchors[-1]
    unclear = restated and not known.all()  # sayılar bölünmeden önceki mi sonraki mi bilinmez
    at, step = at[known], step[known]
    later = [np.cumprod(step[at >= anchor]) for anchor in anchors]
    factors = multipliers(shares.tolist(), later, restated)
    if not len(at) and not unclear and all(factor == 1.0 for factor in factors):
        return records
    # Uçtaki büyük artış gerçek olabilir (hisseyle ödenen birleşme): eski sayıya dönülmez, oranlar boş kalır.
    last = max((i for i, factor in enumerate(factors) if factor is not None), default=-1)
    levels = [None if f is None else count * f * (float(splits[-1]) if len(splits) else 1.0)
              for count, f, splits in zip(shares.tolist(), factors, later)]
    unsure = {counts[i] for i in range(last + 1, len(counts))
              if last >= 0 and not _placeholder(counts[i][2]) and counts[i][2] > levels[last]}
    fixed = {key: (factor, level) for key, factor, level in zip(counts, factors, levels)}
    out = []
    for record in records:
        count = record["values"].get("shares")
        key = (record["end"], record["available"], float(count)) if count else None
        if key in fixed:
            factor, level = fixed[key]
            new = None if factor is None or unclear else count if factor == 1.0 else key[2] * factor
            if new != count or len(at):
                record = _with_shares(record, new)
                record["values"][LEVEL] = level
            if key in unsure:
                record["unsplit"] = {**(record.get("unsplit") or {}), "shares": count, LEVEL: count}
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
