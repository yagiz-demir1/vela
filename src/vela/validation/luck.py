"""Şans testi: çok sayıda denemenin içinden seçilen sonuç şansla bu kadar iyi çıkar mıydı (G-885)?

İki adım:
1. `timing_returns`: denemenin haftalık getirisinden, aynı piyasa riskini (beta) taşıyan al-tut + nakit karışımının
   getirisi çıkarılır. Zamanın bir kısmında nakitte duran strateji hep hissede duran al-tut'la kıyaslanmaz; nakdin
   faizi de beceri sayılmaz. Kalan seri, stratejinin ne zaman girip çıktığından gelen kazançtır.
2. `chance_p_values`: Romano-Wolf adım adım testi (Romano ve Wolf 2005, Econometrica 73). Bütün denemelerin aynı
   haftaları blok blok, birlikte yeniden örneklenir ve "hiçbirinin avantajı olmasaydı en iyisi ne kadar iyi görünürdü"
   dağılımı çıkarılır. Birlikte örneklendiği için birbirine benzeyen denemeler ayrı deneme gibi çıtayı yükseltmez.

Sonuç: her deneme için, bütün denemeler hesaba katılmış p-değeri. `ALPHA`'nın altındakiler geçer; hiçbir denemenin
avantajı yoksa en az birinin geçme olasılığı en çok yaklaşık `ALPHA`'dır. Hatalı veriyi, geleceğe bakmayı ve eksik
maliyeti ölçmez. Tohum sabittir: aynı girdi aynı sonucu verir.
"""

import struct

import numpy as np

ALPHA = 0.05
WEEK_SECONDS = 7 * 24 * 3600
WEEKS_PER_YEAR = 52
MIN_WEEKS = 52  # daha kısa seri ölçülmez
MIN_VOLATILITY = 0.001  # kalan getirinin yıllık oynaklığı; altı (ör. hep içeride) ölçülecek fark yok demektir
N_BOOT = 1000
BLOCK_WEEKS = 5
MIN_ERROR_SHARE = 0.5  # örneklemin standart hatası asıl serininkinin bu payından küçük sayılmaz
CHUNK = 1000  # aynı anda örneklenen deneme (bellek)

Timing = tuple[int, np.ndarray]  # (ilk haftanın sırası, haftalık kalan getiri; verisi olmayan hafta NaN)


def _values(points: list[dict]) -> dict[int, float]:
    return {int(point["time"]) // WEEK_SECONDS: float(point["value"]) for point in points}


def timing_returns(equity: list[dict], benchmark: list[dict], cash: list[dict] | None = None) -> Timing | None:
    """Haftalık sermaye eğrilerinden (`weekly_points`) aynı piyasa riskindeki al-tut'un üstünde kalan getiri.

    `cash`: boştaki paranın sermaye eğrisi (yoksa nakit faizsiz). Ölçülecek bir fark yoksa ya da veri kısaysa None.
    """
    own, bench = _values(equity), _values(benchmark)
    idle = _values(cash) if cash else dict.fromkeys(own, 1.0)
    weeks = np.array(sorted(own.keys() & bench.keys() & idle.keys()), dtype=int)
    if len(weeks) <= MIN_WEEKS:
        return None
    levels = np.array([[curve[week] for week in weeks] for curve in (own, bench, idle)])
    if not (levels > 0).all():  # sermaye sıfırlanmış: getiri tanımsız
        return None
    strategy, market, interest = levels[:, 1:] / levels[:, :-1] - 1.0
    y, x = strategy - interest, market - interest
    spread = x - x.mean()
    variance = float(spread @ spread)
    beta = float(spread @ y) / variance if variance > 0 else 0.0
    rest = y - beta * x
    if rest.std() * np.sqrt(WEEKS_PER_YEAR) < MIN_VOLATILITY:
        return None
    values = np.full(weeks[-1] - weeks[1] + 1, np.nan, dtype=np.float32)
    values[weeks[1:] - weeks[1]] = rest
    return int(weeks[1]), values


def pack_timing(timing: Timing | None) -> bytes:
    """Haftalık getiri → ikili kayıt (ilk hafta + float32 değerler); ölçülemeyen deneme boş kayıttır."""
    return b"" if timing is None else struct.pack("<i", timing[0]) + timing[1].astype("<f4").tobytes()


def unpack_timing(packed: bytes) -> Timing:
    return struct.unpack_from("<i", packed)[0], np.frombuffer(packed, "<f4", offset=4)


def annual_edge(timing: Timing) -> float:
    """Aynı piyasa riskindeki al-tut'un üstünde yıllık ortalama getiri (bileşiksiz)."""
    return float(np.nanmean(timing[1])) * WEEKS_PER_YEAR


def _block_sums(table: np.ndarray, block: int) -> np.ndarray:
    """Her haftadan başlayan dairesel bloğun toplamı (hafta × deneme)."""
    return sum(np.roll(table, -shift, axis=0) for shift in range(block))


def chance_p_values(trials: list[Timing], n_boot: int = N_BOOT, block: int = BLOCK_WEEKS, seed: int = 0) -> np.ndarray:
    """Her denemenin bütün denemelere göre düzeltilmiş p-değeri (tek yönlü: avantaj > 0), `trials` sırasıyla.

    Denemelerin dönemleri farklı olabilir: ortak takvimde yeniden örneklenir, her deneme kendi haftalarıyla ölçülür.
    """
    if not trials:
        return np.array([])
    first = min(start for start, _ in trials)
    weeks = max(start + len(values) for start, values in trials) - first
    block = min(block, weeks)
    blocks = -(-weeks // block)
    starts = np.random.default_rng(seed).integers(0, weeks, size=(n_boot, blocks))
    cells = starts + np.arange(n_boot)[:, None] * weeks  # her örneklemde hangi hafta kaç kez blok başı oldu
    picked = np.bincount(cells.ravel(), minlength=n_boot * weeks).reshape(n_boot, weeks).astype(np.float32)
    score = np.empty(len(trials))
    null = np.empty((n_boot, len(trials)), dtype=np.float32)
    for low in range(0, len(trials), CHUNK):
        part = trials[low:low + CHUNK]
        table = np.full((weeks, len(part)), np.nan, dtype=np.float32)
        for column, (start, values) in enumerate(part):
            table[start - first:start - first + len(values), column] = values
        known = ~np.isnan(table)
        mean = np.nanmean(table, axis=0, dtype=np.float64)
        sums = _block_sums(np.where(known, table - mean, 0).astype(np.float32), block)
        counts = np.maximum(picked @ _block_sums(known.astype(np.float32), block), 1)
        totals = picked @ sums
        # Standart hata blok toplamlarının yayılımından; örneklemde de yeniden hesaplanır (studentized). Az işlemli
        # denemenin hareketsiz haftalarından oluşan örneklem sıfıra yakın hata verip çıtayı bozmasın diye alt sınır var.
        error = np.sqrt(blocks * (sums.astype(np.float64) ** 2).mean(axis=0)) / known.sum(axis=0)
        spread = np.maximum(picked @ sums ** 2 - totals ** 2 / blocks, 0)
        score[low:low + CHUNK] = mean / error
        null[:, low:low + CHUNK] = totals / counts / np.maximum(np.sqrt(spread) / counts, MIN_ERROR_SHARE * error)
    order = np.argsort(-score, kind="stable")
    # Adım adım: j. sıradaki deneme, kendisi ve altındakilerin en iyisiyle kıyaslanır; p sırayla azalamaz.
    best_of_rest = np.maximum.accumulate(null[:, order][:, ::-1], axis=1)[:, ::-1]
    p = (1 + (best_of_rest >= score[order]).sum(axis=0)) / (n_boot + 1)
    result = np.empty(len(trials))
    result[order] = np.maximum.accumulate(p)
    return result
