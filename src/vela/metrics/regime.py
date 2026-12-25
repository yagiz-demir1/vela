"""Piyasa rejimi (07.12): her günü yükseliş, düşüş ya da yatay olarak işaretler.

Kural basit ve açıklanabilir olsun diye tek bir uzun ortalamaya dayanır:

1. Uzun ortalama: kapanışların 200 günlük basit ortalaması (SMA 200).
2. Ortalamanın eğimi: ortalamanın son 20 günde yüzde kaç değiştiği.
3. Ham rejim:
   - Yükseliş: kapanış ortalamanın üstünde VE ortalama 20 günde en az %1 yükselmiş.
   - Düşüş: kapanış ortalamanın altında VE ortalama 20 günde en az %1 düşmüş.
   - Yatay: diğer bütün günler (trend yok ya da fiyat ile ortalama çelişiyor).
4. Onay: rejim, yeni ham rejim art arda 5 gün sürünce değişir (tek günlük sıçramalar bölge açmasın).

Her gün sadece o güne kadarki kapanışlarla hesaplanır (geleceğe bakmaz). İlk 219 gün (ortalama ve eğim
için gereken veri) rejimsizdir. Bir günün getirisi, bir önceki kapanışta bilinen rejime yazılır; böylece
"stratejinin hangi rejimde kazandığı" sonucu gerçekte de bilinebilecek bilgiyle bulunur.
"""

import numpy as np
import pandas as pd

from vela.metrics.year import days_per_year

UP = "yukselis"
DOWN = "dusus"
FLAT = "yatay"
ORDER = (UP, DOWN, FLAT)
NAMES = {UP: "Yükseliş", DOWN: "Düşüş", FLAT: "Yatay"}

WINDOW = 200  # uzun ortalamanın gün sayısı
SLOPE_DAYS = 20  # eğimin ölçüldüğü gün sayısı
SLOPE_THRESHOLD = 0.01  # eğim eşiği: 20 günde %1
CONFIRM_DAYS = 5  # rejim değişimi için art arda gün sayısı

# G-330: oynaklık ekseni. Son 20 günün günlük getiri oynaklığı, kendi geçmiş 252 günlük ortancasının üstündeyse
# yüksek, değilse düşük oynaklık (ortanca sadece geçmişten; eşik veriye göre ayarlanmadı).
HIGH_VOL = "yuksek_oynaklik"
LOW_VOL = "dusuk_oynaklik"
VOL_ORDER = (HIGH_VOL, LOW_VOL)
NAMES.update({HIGH_VOL: "Yüksek", LOW_VOL: "Düşük"})  # tablo başlığı "Oynaklığa göre"
VOL_DAYS = 20
VOL_LOOKBACK = 252

# G-330: bir rejimde bundan az getiri günü varsa sonuç "yetersiz" (yaklaşık 3 ay; ileri test karnesiyle aynı).
MIN_DAYS = 63
BOOT_DRAWS = 1000
ALPHA = 0.05

# Ekranda ve raporda yöntemin kısa anlatımı.
METHOD_TEXT = (f"Kapanış {WINDOW} günlük ortalamanın üstünde ve ortalama {SLOPE_DAYS} günde en az "
               f"%{SLOPE_THRESHOLD * 100:g} yükselmişse yükseliş; altında ve en az %{SLOPE_THRESHOLD * 100:g} "
               f"düşmüşse düşüş; diğer günler yatay. Rejim, yenisi {CONFIRM_DAYS} gün sürünce değişir.")
VOL_METHOD_TEXT = (f"Son {VOL_DAYS} günlük getiri oynaklığı, geçmiş {VOL_LOOKBACK} günün ortancasının üstündeyse "
                   f"yüksek, değilse düşük oynaklık. Rejim, yenisi {CONFIRM_DAYS} gün sürünce değişir.")


def raw_regime(close: pd.Series, window: int = WINDOW, slope_days: int = SLOPE_DAYS,
               slope_threshold: float = SLOPE_THRESHOLD) -> pd.Series:
    """Onaysız günlük rejim (UP, DOWN, FLAT); veri yetmeyen günler None."""
    average = close.rolling(window, min_periods=window).mean()
    slope = average / average.shift(slope_days) - 1
    result = pd.Series(FLAT, index=close.index, dtype=object)
    result[(close > average) & (slope >= slope_threshold)] = UP
    result[(close < average) & (slope <= -slope_threshold)] = DOWN
    result[slope.isna()] = None
    return result


def confirmed(raw: pd.Series, days: int = CONFIRM_DAYS) -> pd.Series:
    """Rejim, yeni ham rejim art arda `days` gün sürünce değişir; ilk geçerli gün doğrudan alınır."""
    values = []
    current = None
    candidate = None
    streak = 0
    for value in raw:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            values.append(current)
            continue
        if current is None:
            current = value
        elif value == current:
            candidate, streak = None, 0
        else:
            if value == candidate:
                streak += 1
            else:
                candidate, streak = value, 1
            if streak >= days:
                current, candidate, streak = value, None, 0
        values.append(current)
    return pd.Series(values, index=raw.index, dtype=object)


def market_regime(close: pd.Series) -> pd.Series:
    """Her günün onaylı rejimi (UP, DOWN, FLAT ya da None); sadece o güne kadarki kapanışlarla."""
    return confirmed(raw_regime(close.astype(float)))


def volatility_regime(close: pd.Series) -> pd.Series:
    """Her günün onaylı oynaklık rejimi (HIGH_VOL, LOW_VOL ya da None); sadece o güne kadarki kapanışlarla."""
    known = close.astype(float).dropna()  # eksik kapanış pencereleri bir yıl boyunca boşaltmasın
    returns = np.log(known).diff()
    vol = returns.rolling(VOL_DAYS, min_periods=VOL_DAYS).std()
    reference = vol.rolling(VOL_LOOKBACK, min_periods=VOL_LOOKBACK).median()
    raw = pd.Series(LOW_VOL, index=known.index, dtype=object)
    raw[vol > reference] = HIGH_VOL
    raw[reference.isna()] = None
    return confirmed(raw).reindex(close.index).astype(object).where(lambda x: x.notna(), None)


def excess_p_value(excess, draws: int = BOOT_DRAWS, seed: int = 0) -> float | None:
    """Günlük fark getirisinin (strateji − al-tut) ortalaması sıfırdan farklı mı: iki yönlü p değeri.

    Dairesel blok önyükleme (blok ≈ n^(1/3)): ardışık günlerin bağımlılığı korunur. Sıfıra ortalanmış
    seriden çekilen ortalamaların kaçı gerçek ortalama kadar uçta, ona bakılır. MIN_DAYS'ten az günde None.
    """
    values = np.asarray(excess, dtype=float)
    values = values[np.isfinite(values)]
    n = len(values)
    if n < MIN_DAYS:
        return None
    mean = values.mean()
    centered = values - mean
    if not np.any(np.abs(centered) > 1e-15):
        return 1.0 if abs(mean) < 1e-15 else 1 / (draws + 1)  # önyüklemenin en küçük p'si
    block = max(1, round(n ** (1 / 3)))
    blocks = -(-n // block)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(draws, blocks))
    # Blok toplamı = birikimli toplamların farkı; sona gelen blok başa sarsın diye serinin başı sona eklenir. Son blok n güne tamamlar (G-1000).
    running = np.concatenate(([0.0], np.cumsum(np.concatenate((centered, centered[:block])))))
    lengths = np.full(blocks, block)
    lengths[-1] = n - block * (blocks - 1)
    boot_means = (running[starts + lengths] - running[starts]).sum(axis=1) / n
    # Fark birkaç güne sığıyorsa çekilişlerin çoğu tam ±ortalamaya eşittir; pay, yuvarlamanın eşitliği bozmasını önler.
    slack = 1e-12 * np.abs(centered).max()
    extreme = int((np.abs(boot_means) >= abs(mean) - slack).sum())
    return (extreme + 1) / (draws + 1)


def _chain_drawdown(daily: pd.Series) -> float:
    """Sadece verilen günlerin getirileri art arda eklenince en büyük düşüş (1'den başlar)."""
    curve = np.concatenate(([1.0], np.cumprod(1 + daily.to_numpy())))
    return float((curve / np.maximum.accumulate(curve) - 1).min())


def _annualize(total: float, days: int, year: float) -> float:
    return float((1 + total) ** (year / days) - 1) if 1 + total > 0 else -1.0


def regime_segments(regimes: pd.Series) -> list[dict]:
    """Art arda aynı rejimdeki günleri bölgelere toplar: [{regime, start, end}] (tarihler YYYY-AA-GG).

    Rejimsiz bir gün araya girerse bölge orada kapanır.
    """
    segments: list[dict] = []
    open_segment = None
    for day, value in regimes.items():
        if value is None or (isinstance(value, float) and pd.isna(value)):
            open_segment = None
            continue
        text = pd.Timestamp(day).date().isoformat()
        if open_segment is not None and open_segment["regime"] == value:
            open_segment["end"] = text
        else:
            open_segment = {"regime": value, "start": text, "end": text}
            segments.append(open_segment)
    return segments


def regime_breakdown(equity: pd.Series, benchmark: pd.Series, regimes: pd.Series,
                     positions: pd.Series, order: tuple = ORDER) -> list[dict]:
    """Stratejinin ve al-tut'un her rejimdeki bileşik getirisi.

    Gün t'nin getirisi, gün t−1 kapanışındaki rejime yazılır (o an bilinen rejim). Döner (sıra: yükseliş,
    düşüş, yatay): regime, name, days (getiri günü), share (günlerin payı), strategy_return,
    benchmark_return, in_market (günün başında pozisyonda olunan günlerin payı). Günü olmayan rejimde
    getiriler None.

    G-330: annual_strategy / annual_benchmark (yıllık; MIN_DAYS'ten az günde None), max_drawdown (sadece o
    rejimin günleri art arda), enough (gün ≥ MIN_DAYS), p_value (günlük fark getirisi şansla mı; excess_p_value)
    ve significant (p, testli rejim sayısıyla Bonferroni düzeltilince ALPHA'nın altında mı; testsizde None).
    """
    labels = regimes.reindex(equity.index).shift(1)
    strategy_daily = equity.pct_change()
    benchmark_daily = benchmark.reindex(equity.index).pct_change()
    held = positions.reindex(equity.index).fillna(0).shift(1).fillna(0) != 0
    valid = labels.notna() & strategy_daily.notna()
    total, year = int(valid.sum()), days_per_year(equity.index)
    rows = []
    for regime in order:
        mask = valid & (labels == regime)
        days = int(mask.sum())
        enough = days >= MIN_DAYS
        strategy_part = strategy_daily[mask]
        benchmark_part = benchmark_daily[mask].fillna(0)
        strategy_total = float((1 + strategy_part).prod() - 1) if days else None
        benchmark_total = float((1 + benchmark_part).prod() - 1) if days else None
        rows.append({
            "regime": regime,
            "name": NAMES[regime],
            "days": days,
            "share": days / total if total else 0.0,
            "strategy_return": strategy_total,
            "benchmark_return": benchmark_total,
            "in_market": float(held[mask].mean()) if days else None,
            "annual_strategy": _annualize(strategy_total, days, year) if enough else None,
            "annual_benchmark": _annualize(benchmark_total, days, year) if enough else None,
            "max_drawdown": _chain_drawdown(strategy_part) if days else None,
            "enough": enough,
            "p_value": excess_p_value(strategy_part - benchmark_part) if enough else None,
        })
    tested = sum(row["p_value"] is not None for row in rows)
    for row in rows:
        row["significant"] = None if row["p_value"] is None else bool(row["p_value"] * tested < ALPHA)
    return rows


def current_regime(regimes: pd.Series) -> str | None:
    """Son günün rejimi (yoksa None)."""
    valid = regimes.dropna()
    return valid.iloc[-1] if len(valid) else None
