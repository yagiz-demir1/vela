"""Tek adım: "X olayı olduktan sonra Y ne yaptı?" (G-140).

Okuma sırası:
1. `event`: X'in olay günleri (1/0, karar verilemeyen gün NaN). Getiri eşiği sadece o güne kadarki veriyle,
   önceki `window` günün `quantile` diliminden hesaplanır (geleceğe bakmaz). Olay günü ayrıca o yönde gerçek bir
   hareket ister (G-476): faiz gibi çoğu gün değişmeyen seride olay, değerin o yönde değiştiği gündür.
2. `outcome`: D gününden `lag=(a, b)` iş günü sonrası Y'nin getirisi istenen yönde mi (a ≥ 1). Y o gün olaydan önce
   kapanıyorsa çağıran pencereyi bir gün kaydırır (`clock`, G-1597); ilk kapanışa kadarki hareket `reaction`'dır.
   `market` verilirse aynı penceredeki endeks getirisi çıkarılır.
3. `stats`: P(Y | X), taban oran P(Y), fark, örnek sayısı, %95 Wilson aralığı ve şans p-değeri.
   - Örtüşen pencereler iki kez sayılmaz: bir olaydan sonra pencere boyunca gelen olaylar atlanır.
   - p-değeri: olay dizisi zamanda dairesel kaydırılır (kendi kümelenmesi korunur), 1000 kez; çift yönlü.

Fiyatlar temettü ve bölünme düzeltilmiş olduğu için fiyat **düzeyi** olayı (`kind="level"`) kapanışlarda
reddedilir; getiri ve dış serilerin düzeyi güvenlidir. Öngörü gücü nedensellik değildir.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from vela.causal import clock

MIN_SAMPLE = 30  # bundan az olaylı sonuç "yetersiz"
PERMUTATIONS = 1000
SEED = 7
MAX_LAG = 252  # kümelenme düzeltmesinde bakılan en uzak gün farkı (~1 yıl)


def event(panel: pd.DataFrame, column: str, *, direction: str = "down", quantile: float = 0.1,
          window: int = 252, kind: str = "return") -> pd.Series:
    """`column` için olay günleri. `olay:` sütunları kendi bayrağıdır; diğerlerinde uç dilim (kayan eşik)."""
    if direction not in ("up", "down"):
        raise ValueError("direction 'up' ya da 'down' olmalı")
    if column.startswith("olay:"):
        return panel[column].astype("float64").rename(column)
    is_price = column.startswith("close:")
    if kind == "level" and is_price:
        raise ValueError("Düzeltilmiş kapanışlarda fiyat düzeyi olayı geçmişte sınanamaz; getiri kullanın")
    if kind not in ("return", "level"):
        raise ValueError("kind 'return' ya da 'level' olmalı")
    if kind == "return":
        if is_price:
            close = panel[column]
            traded = close.dropna()
            value = (traded / traded.shift(1) - 1).reindex(close.index)
        else:
            # Dış seriler tabloda zaten "o gün bilinen değer"dir (her iş günü dolu); değişmeyen gün gerçek
            # "değişmedi" gözlemidir. İlk yayından önceki günler boş kalır.
            series = panel[column].ffill()
            value = series.diff().where(series.shift(1).notna())
    else:
        value = panel[column].ffill()
    q = quantile if direction == "down" else 1 - quantile
    past = value.dropna()
    threshold = past.rolling(window, min_periods=window).quantile(q).shift(1).reindex(value.index)
    hit = value <= threshold if direction == "down" else value >= threshold
    if kind == "return":
        # G-476: uç hareket en azından o yönde bir harekettir. Çoğu gün değişmeyen seride (faiz, aylık makro) eşik
        # sıfır çıkar; bu koşul olmadan değişmeyen her gün "sert düşüş" sayılıyordu. Fiyat serilerini etkilemez.
        hit &= value < 0 if direction == "down" else value > 0
    return hit.astype("float64").where(value.notna() & threshold.notna()).rename(column)


def outcome(panel: pd.DataFrame, symbol: str, *, lag: tuple[int, int] = (1, 1), direction: str = "up",
            threshold: float = 0.0, market: str | None = None, tail: float | None = None,
            window: int = 252) -> pd.Series:
    """D günü için: D+a−1 kapanışından D+b kapanışına getiri `direction` yönde `threshold`'u geçti mi.

    `tail` (G-370, büyük hareket): verilirse sabit eşik yerine serinin kendi geçmişi ölçüdür: aynı uzunluktaki
    pencere hareketi, D gününe kadar **bitmiş** son `window` hareketin en uç `tail` diliminde mi (ör. 0,1: en büyük
    %10). Eşik D'den sonraki veriyi okumaz. Hareket ayrıca gerçekten o yönde olmalı (seyrek değişen seride eşik 0 olur).

    `symbol` bir sembol ("THYAO.IS" → `close:THYAO.IS`) ya da tam sütun adı olabilir. Kapanışta getiri (oran),
    dış seride (`faiz:`, `enflasyon:`, `reel:`) aynı penceredeki fark ölçülür (G-141: zincir düğümü dış seri olabilir).
    Dış seriler tabloda her iş günü "o gün bilinen değer"dir; değişmeyen gün gerçek "değişmedi" gözlemidir (`event` gibi).
    `market` sadece kapanış sütunlarıyla kullanılır.
    D+b günü sembolün işlem günü değilse (tatil) sonuç boş kalır; yoksa sıfır getiri "yükselmedi" sayılırdı. D+a−1 günü
    tatilse de boş kalır (G-1597): eldeki son kapanış olaydan öncedir, pencere olayın ilk etkisini de içerirdi.
    """
    start, end = lag
    if start < 1 or end < start:
        raise ValueError("Gecikme (a, b) için 1 ≤ a ≤ b olmalı (aynı gün karşılaştırma geleceğe bakabilir)")
    if direction not in ("up", "down"):
        raise ValueError("direction 'up' ya da 'down' olmalı")

    def window_change(name: str) -> pd.Series:
        column = name if ":" in name else f"close:{name}"
        raw = panel[column]
        if column.startswith("close:"):
            close = raw.ffill(limit=5)
            ret = close.shift(-end) / close.shift(-(start - 1)) - 1
            return ret.where(raw.shift(-end).notna() & raw.shift(-(start - 1)).notna())  # iki uç da işlem günü olmalı
        series = raw.ffill()
        return (series.shift(-end) - series.shift(-(start - 1))).where(series.shift(-(start - 1)).notna())

    ret = window_change(symbol)
    if market:
        if (":" in symbol and not symbol.startswith("close:")) or (":" in market and not market.startswith("close:")):
            raise ValueError("Endeksten arındırma sadece kapanış sütunlarında (oran ile fark toplanamaz)")
        ret = ret - window_change(market)
    hit = ret > threshold if direction == "up" else ret < -threshold
    known = ret.notna()
    if tail is not None:
        if not 0 < tail <= 0.5:
            raise ValueError("tail 0 ile 0,5 arasında olmalı")
        finished = ret.shift(end).dropna()  # D'de biten pencerenin hareketi: D günü bilinir
        q = 1 - tail if direction == "up" else tail
        edge = finished.rolling(window, min_periods=window).quantile(q).reindex(ret.index)
        hit &= ret >= edge if direction == "up" else ret <= edge
        known &= edge.notna()
    result = hit.astype("float64").where(known)
    result.attrs["span"] = end
    return result.rename(symbol)


def reaction(panel: pd.DataFrame, symbol: str, timing, **options) -> pd.Series:
    """D satırındaki olay için hedefin tepkisi (G-1597): olaydan önceki son kapanıştan sonraki ilk kapanışa hareket,
    `outcome` ölçüsüyle. `timing`: `clock.timing`. Öngörü değildir: pencere olaydan önce başlar."""
    result = outcome(panel, symbol, lag=(1, timing.before + timing.wait), **options).shift(timing.before)
    result.attrs["span"] = 1
    return result


def wilson(hits: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = hits / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


SMALL_EXPECTED = 5  # beklenen isabet (ya da ıska) bundan azsa normal yaklaşımı yerine tam binom


def binomial_tails(hits: int, n: int, base: float) -> tuple[float, float]:
    """Tam binom kuyrukları: (P(X ≥ hits), P(X ≤ hits)), X ~ Binom(n, base). Hesaplanamazsa (1, 1)."""
    if n <= 0 or not 0 < base < 1:
        return 1.0, 1.0
    k = np.arange(n + 1)
    log_fact = np.concatenate([[0.0], np.cumsum(np.log(np.arange(1, n + 1)))])
    pmf = np.exp(log_fact[n] - log_fact[k] - log_fact[n - k] + k * math.log(base) + (n - k) * math.log1p(-base))
    hits = min(max(int(hits), 0), n)
    return float(min(1.0, pmf[hits:].sum())), float(min(1.0, pmf[:hits + 1].sum()))


def binomial_p(hits: int, n: int, base: float) -> float:
    """Çift yönlü tam binom p-değeri: 2 × min(P(X ≥ hits), P(X ≤ hits)), en çok 1 (G-370).

    Nadir sonuçta (büyük hareketlerden oluşan yol: taban binde bir) normal yaklaşımı tek isabeti bile "imkânsız"
    gösterir; beklenen isabet küçükken bu kullanılır."""
    return min(1.0, 2 * min(binomial_tails(hits, n, base)))


def _spaced(positions: np.ndarray, spacing: int) -> np.ndarray:
    if spacing <= 1 or len(positions) == 0:
        return positions
    kept, last = [], -spacing
    for pos in positions:
        if pos - last >= spacing:
            kept.append(pos)
            last = pos
    return np.asarray(kept, dtype=int)


def _shift_extremes(e: np.ndarray, o: np.ndarray, spacing: int, shifts: np.ndarray, base: float,
                    observed: float) -> int:
    """Kaydırma testi (G-150, hızlı hâl): kaç kaydırmada |P(sonuç | kaydırılmış olay) − taban| ≥ gözlenen.

    Eski hâl her kaydırmada olayları `np.roll` ile kaydırıp `_spaced`'i Python döngüsüyle çalıştırıyordu (yoğun olayda
    kaydırma başına binlerce adım). Aynı sonuç: dairesel kaydırılmış olay sırası, olay konumlarının iki kat uzatılmış
    dizisinde (`konum`, `konum + N`) `c`'den başlayan `m` uzunluklu bir penceredir; seyreltme ("bir öncekinden en az
    `spacing` gün sonra") her olay için bir kez hesaplanan "sonraki uygun olay" adımıyla yürünür. Bütün kaydırmalar
    aynı anda (vektör olarak) yürür; döngü sayısı seçilen olay sayısı kadardır.
    """
    days = len(e)
    positions = np.flatnonzero(e)
    m = len(positions)
    if m == 0 or len(shifts) == 0:
        return 0
    doubled = np.concatenate([positions, positions + days])
    step_to = np.searchsorted(doubled, doubled + max(spacing, 1), side="left")
    step_to = np.append(step_to, 2 * m)  # sınır bekçisi
    shifts = np.asarray(shifts, dtype=np.int64)
    current = np.searchsorted(positions, days - shifts, side="left")  # ilk olay: başa sarılanların ilki
    end = current + m
    hits = np.zeros(len(shifts), dtype=np.int64)
    count = np.zeros(len(shifts), dtype=np.int64)
    active = current < end
    outcome = o.astype(np.int64)
    while active.any():
        index = np.flatnonzero(active)
        here = current[index]
        hits[index] += outcome[(positions[here % m] + shifts[index]) % days]
        count[index] += 1
        current[index] = step_to[here]
        active[index] = current[index] < end[index]
    rate = hits / np.maximum(count, 1)
    return int(np.sum((count > 0) & (np.abs(rate - base) >= observed - 1e-12)))


def design_effect(o: np.ndarray, chosen: np.ndarray, *, max_lag: int = MAX_LAG) -> float:
    """Kümelenme düzeltmesi (G-147): seçilen olay günlerindeki sonuçların ortalamasının varyansı, bağımsız olsalardı
    olacağının kaç katı.

    Sıfır hipotezi kaydırma testininkiyle aynı: olay günleri sabit, sonuç serisi olaylardan bağımsız ama kendi içinde
    ilişkili olabilir (faiz gibi kalıcı seriler, aynı haftaya düşen olaylar). Varyans = taban·(1−taban)/n · D;
    D = 1 + 2/n · Σ_{i<j} ρ(t_j − t_i). ρ, sonuç serisinin bütün günlerdeki öz ilişkisi (Bartlett ağırlıklı, `max_lag`
    güne kadar). D < 1 çıkarsa 1 alınır: düzeltme p-değerini hiç küçültmez.
    """
    n = len(chosen)
    if n < 2 or len(o) < 3:
        return 1.0
    x = o.astype("float64") - o.mean()
    variance = float(x @ x)
    if variance == 0:
        return 1.0
    max_lag = min(max_lag, len(x) - 1)
    size = 1 << int(2 * len(x) - 1).bit_length()
    spectrum = np.fft.rfft(x, size)
    acf = np.fft.irfft(spectrum * np.conj(spectrum), size)[: max_lag + 1] / variance
    acf *= 1 - np.arange(max_lag + 1) / (max_lag + 1)  # Bartlett: uzak gecikmelerin gürültüsünü bastırır
    # Σ_{i<j} ρ(t_j − t_i) = Σ_k ρ(k) · (k gün arayla seçilmiş olay çifti sayısı); çift sayıları da tek FFT ile (G-150:
    # olay başına döngü aramayı yavaşlatıyordu)
    marks = np.zeros(len(x))
    marks[chosen] = 1.0
    spectrum = np.fft.rfft(marks, size)
    pairs = np.rint(np.fft.irfft(spectrum * np.conj(spectrum), size)[: max_lag + 1])
    total = float(acf[1:] @ pairs[1:])
    return max(1.0, 1 + 2 * total / n)


def stats(ev: pd.Series, out: pd.Series, *, spacing: int | None = None, permutations: int = PERMUTATIONS,
          seed: int = SEED) -> dict:
    """Olay `ev` (1/0/NaN) ile sonuç `out` (1/0/NaN) arasındaki koşullu olasılık özeti.

    `p_value`: dairesel kaydırma testi (kümelenmeyi hesaba katar; en küçük 1/(permutations+1)). `p_analytic`: normal
    yaklaşımı, varyansı kümelenme katsayısıyla (`design_effect`, G-147) büyütülmüş (hızlı, çözünürlüğü sınırsız; FDR bunu
    kullanır); beklenen isabet 5'ten azsa tam binom (`binomial_p`, G-370). `permutations=0`: p_value = p_analytic (tarama).
    """
    spacing = int(spacing or out.attrs.get("span", 1))
    frame = pd.concat([ev.rename("e"), out.rename("o")], axis=1).dropna()
    e = frame["e"].to_numpy() > 0.5
    o = frame["o"].to_numpy() > 0.5
    base = float(o.mean()) if len(o) else float("nan")
    chosen = _spaced(np.flatnonzero(e), spacing)
    n, hits = len(chosen), int(o[chosen].sum()) if len(chosen) else 0
    p_cond = hits / n if n else float("nan")
    p_analytic = float("nan")
    inflation = design_effect(o, chosen) if n else 1.0
    if n:
        # Normal yaklaşımı, çift yönlü (G-143), kümelenme katsayısıyla (G-147); çözünürlüğü sınırsız; tarama sıralaması ve
        # çoklu deneme düzeltmesi (FDR) bunu kullanır. Kaydırma testi (aşağıda) kümelenmeyi hesaba katar ama 1/1001'den
        # küçük p veremez; ikisi birlikte raporlanır.
        # G-147: varyans kümelenme katsayısıyla büyütülür (kalıcı sonuç + kümelenen olay sahte bağ üretmesin)
        spread = math.sqrt(base * (1 - base) * inflation / n) if 0 < base < 1 else 0.0
        if spread and min(base, 1 - base) * n / inflation < SMALL_EXPECTED:
            # G-370: beklenen isabet az; tam binom, kümelenme için etkin örnekle (n / D, isabet / D)
            p_analytic = binomial_p(round(hits / inflation), max(1, math.ceil(n / inflation)), base)
        elif spread:
            p_analytic = math.erfc(abs(p_cond - base) / spread / math.sqrt(2))
        else:
            p_analytic = 1.0  # sonuç hep aynı (taban 0 ya da 1): fark yok, kanıt da yok
    p_value = p_analytic if permutations == 0 else float("nan")
    if n and permutations and len(o) > 2 * spacing + 2:
        rng = np.random.default_rng(seed)
        observed = abs(p_cond - base)
        low = max(spacing, 1)
        shifts = rng.integers(low, len(o) - low, size=permutations)
        extreme = _shift_extremes(e, o, spacing, shifts, base, observed)
        p_value = (extreme + 1) / (permutations + 1)
    return {
        "n": n,
        "hits": hits,
        "p_cond": p_cond,
        "base_rate": base,
        "lift": p_cond - base if n else float("nan"),
        "ci": wilson(hits, n),
        "p_value": p_value,
        "p_analytic": p_analytic,
        "design_effect": inflation,
        "days": int(len(o)),
        "yetersiz": n < MIN_SAMPLE,
    }


def brief(stats: dict) -> dict:
    return {k: stats.get(k) for k in ("n", "p_cond", "base_rate", "lift", "p_value")}


def run_step(panel: pd.DataFrame, cause: str, effect: str, *, direction: str = "down", quantile: float = 0.1,
              window: int = 252, kind: str = "return", lag: tuple[int, int] = (1, 1),
              outcome_direction: str = "up", threshold: float = 0.0, market: str | None = None) -> dict:
    """Tek adım X → Y: olay, sonuç ve özet bir arada; sonuçta kullanılan ayarlar da döner. Pencere, olaydan sonraki ilk
    kapanıştan sayılır (`clock`)."""
    column = effect if ":" in effect else f"close:{effect}"
    shifted = tuple(clock.shifted(lag, clock.timing(cause, column).wait))
    ev = event(panel, cause, direction=direction, quantile=quantile, window=window, kind=kind)
    out = outcome(panel, effect, lag=shifted, direction=outcome_direction, threshold=threshold, market=market)
    result = stats(ev, out)
    result.update({"cause": cause, "effect": effect, "lag": list(lag), "direction": direction,
                   "outcome_direction": outcome_direction, "market": market})
    return result


