"""Şans testi: çok sayıda denemenin içinden seçilen sonuç şansla bu kadar iyi çıkar mıydı (G-885)?

İki adım:
1. `timing_returns`: denemenin haftalık getirisinden, aynı piyasa riskini (beta) taşıyan al-tut + nakit karışımının
   getirisi çıkarılır. Zamanın bir kısmında nakitte duran strateji hep hissede duran al-tut'la kıyaslanmaz; nakdin
   faizi de beceri sayılmaz. Kalan seri, stratejinin ne zaman girip çıktığından gelen kazançtır.
2. `chance_p_values`: Romano-Wolf adım adım testi (Romano ve Wolf 2005, Econometrica 73). "Hiçbirinin avantajı
   olmasaydı en iyisi ne kadar iyi görünürdü" dağılımı iki yolla çıkarılır ve büyük olan p alınır:
   - `_resampled`: haftalar blok blok yeniden örneklenir; kazancı çarpık (seyrek büyük kayıplı) denemede doğrudur,
   - `_sign_flipped`: blokların işareti rastgele çevrilir; az sayıda haftada piyasada olan denemede doğrudur (G-2143).
   Haftalar bütün denemelerde birlikte çekilir: birbirine benzeyen denemeler ayrı deneme gibi çıtayı yükseltmez.
   Farklı süreli denemeler `_same_scale` ile aynı ölçekte kıyaslanır (G-2140). Ölçüm: `tests/kalibrasyon/`.

Sonuç: her deneme için, bütün denemeler hesaba katılmış p-değeri. `ALPHA`'nın altındakiler geçer; hiçbir denemenin
avantajı yoksa en az birinin geçme olasılığı en çok yaklaşık `ALPHA`'dır. Hatalı veriyi, geleceğe bakmayı ve eksik
maliyeti ölçmez. Tohum sabittir: aynı girdi aynı sonucu verir.
"""

import struct
from typing import Callable

import numpy as np

ALPHA = 0.05
WEEK_SECONDS = 7 * 24 * 3600
WEEKS_PER_YEAR = 52
MIN_WEEKS = 52  # daha kısa seri ölçülmez
MIN_VOLATILITY = 0.001  # kalan getirinin yıllık oynaklığı; altı (ör. hep içeride) ölçülecek fark yok demektir
N_BOOT = 1000
FINAL_N_BOOT = 10_000  # bir kez verilen final hükmü: p'nin %5 çevresindeki tohum sapması 0,7 yerine 0,2 puan
FINAL_DRAWS = 100  # finalde çarpan başına örneklem: en küçük düzeltilmiş p yaklaşık %1, sınırın beşte biri
BLOCK_WEEKS = 5
Z_90 = 1.6449  # normal dağılımda iki yanlı %90 sınırı
MIN_ERROR_SHARE = 0.5  # örneklemin standart hatası asıl serininkinin bu payından küçük sayılmaz
CHUNK = 200  # aynı anda örneklenen deneme (bellek)

Timing = tuple[int, np.ndarray]  # (ilk haftanın sırası, haftalık kalan getiri; verisi olmayan hafta NaN)


def _values(points: list[dict]) -> dict[int, float]:
    return {int(point["time"]) // WEEK_SECONDS: float(point["value"]) for point in points}


def refuse_short(equity: list[dict], benchmark: list[dict]) -> None:
    """Şans olasılığı hesaplanamayacak kadar kısa final → ValueError (G-2290)."""
    changes = max(len(_values(equity).keys() & _values(benchmark).keys()) - 1, 0)
    if changes < MIN_WEEKS:
        raise ValueError(f"Final döneminde yalnız {changes} haftalık veri var; hüküm için en az {MIN_WEEKS} hafta gerekir.")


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


def edge_interval(timing: Timing, block: int = BLOCK_WEEKS) -> tuple[float, float]:
    """`annual_edge`in %90 güven aralığı (G-2146). Hata, art arda haftaların birlikte oynamasını hesaba katan dairesel blok
    toplamlarından; t sınırı `_same_scale`in tersinden. Gerçek avantajı içerme oranı ölçüldü: `tests/kalibrasyon/`."""
    values = np.asarray(timing[1], dtype=np.float64)
    known = ~np.isnan(values)
    size, mean = int(known.sum()), float(np.nanmean(values))
    blocks = max(size / block, 2.0)
    sums = _block_sums(np.where(known, values - mean, 0.0)[:, None], block)
    error = np.sqrt(blocks / (blocks - 1) * len(values) / block * (sums ** 2).mean()) / size
    freedom = blocks - 1
    scale = (8 * freedom + 1) / (8 * freedom + 3)
    reach = float(np.sqrt(freedom * np.expm1((Z_90 / scale) ** 2 / freedom)) * error)
    return (mean - reach) * WEEKS_PER_YEAR, (mean + reach) * WEEKS_PER_YEAR


def _block_sums(table: np.ndarray, block: int) -> np.ndarray:
    """Her haftadan başlayan dairesel bloğun toplamı (hafta × deneme)."""
    return sum(np.roll(table, -shift, axis=0) for shift in range(block))


def _table(trials: list[Timing], first: int, weeks: int) -> np.ndarray:
    """Ortak takvimde hafta × deneme; verisi olmayan hafta NaN."""
    table = np.full((weeks, len(trials)), np.nan, dtype=np.float32)
    for column, (start, values) in enumerate(trials):
        table[start - first:start - first + len(values), column] = values
    return table


def _same_scale(t: np.ndarray, freedom: np.ndarray) -> np.ndarray:
    """t değeri → aynı olasılıktaki normal değer (Wallace 1959). Kısa denemenin t'si şansla da büyük çıkar; çevrilmezse
    uzun denemelerin çıtasını tek başına o belirler. Sırayı bozmaz: bütün denemeler eşit süreliyse p değişmez."""
    scale = (8 * freedom + 1) / (8 * freedom + 3)
    return np.sign(t) * scale * np.sqrt(freedom * np.log1p(t.astype(np.float64) ** 2 / freedom))


def _ratio(top: np.ndarray, error: np.ndarray) -> np.ndarray:
    """Hatası sıfır olan denemenin (blok toplamlarının hepsi sıfır) puanı 0'dır: NaN öteki denemelerin düzeltmesini de silerdi."""
    return np.divide(top, error, out=np.zeros(np.broadcast_shapes(top.shape, error.shape)), where=error > 0)


# Denemeler ve örneklenecek mi → puanları ve (istenirse) avantajsız örneklemlerdeki puanları (örneklem × deneme).
Scorer = Callable[[list[Timing], bool], tuple[np.ndarray, "np.ndarray | None"]]


def _resampled(first: int, weeks: int, n_boot: int, block: int, seed: int) -> Scorer:
    """Ortalaması sıfırlanmış haftalar, dairesel bloklarla yeniden örneklenir."""
    block = min(block, weeks)
    blocks = -(-weeks // block)
    starts = np.random.default_rng(seed).integers(0, weeks, size=(n_boot, blocks))
    starts += np.arange(n_boot)[:, None] * weeks  # her örneklemde hangi hafta kaç kez blok başı oldu
    picked = np.bincount(starts.ravel(), minlength=n_boot * weeks).reshape(n_boot, weeks).astype(np.float32)

    def scores(trials: list[Timing], sampled: bool) -> tuple[np.ndarray, np.ndarray | None]:
        table = _table(trials, first, weeks)
        known = ~np.isnan(table)
        size = known.sum(axis=0)
        mean = np.nanmean(table, axis=0, dtype=np.float64)
        sums = _block_sums(np.where(known, table - mean, 0).astype(np.float32), block)
        # Standart hata blok toplamlarının yayılımından; örneklemde de yeniden hesaplanır (studentized). Az işlemli
        # denemenin hareketsiz haftalarından oluşan örneklem sıfıra yakın hata verip çıtayı bozmasın diye alt sınır var.
        error = np.sqrt(blocks * (sums.astype(np.float64) ** 2).mean(axis=0)) / size
        freedom = np.maximum(size / block - 1, 1)
        score = _same_scale(_ratio(mean, error), freedom)
        if not sampled:
            return score, None
        lengths = _block_sums(known.astype(np.float32), block)  # bloktaki haftaların kaçında veri var
        counts = np.maximum(picked @ lengths, 1)
        average = picked @ sums / counts
        # Σ(blok toplamı − blok uzunluğu × ortalama)²: veri olmayan bloklar hatayı şişirmez.
        spread = picked @ sums ** 2 - 2 * average * (picked @ (sums * lengths)) + average ** 2 * (picked @ lengths ** 2)
        errors = np.maximum(np.sqrt(np.maximum(spread, 0)) / counts, MIN_ERROR_SHARE * error)
        return score, _same_scale(_ratio(average, errors), freedom)

    return scores


def _sign_flipped(first: int, weeks: int, n_boot: int, block: int, seed: int) -> Scorer:
    """Takvim sabit bloklara bölünür; her bloğun getirisi bütün denemelerde birlikte yarı olasılıkla ters çevrilir."""
    rng = np.random.default_rng(seed)
    shift = int(rng.integers(0, block)) if weeks > 2 * block else 0
    edges = np.maximum(np.arange(0, weeks + shift, block) - shift, 0)  # blokların ilk haftaları
    signs = rng.choice(np.array([-1, 1], dtype=np.float64), size=(n_boot, len(edges)))

    def scores(trials: list[Timing], sampled: bool) -> tuple[np.ndarray, np.ndarray | None]:
        table = _table(trials, first, weeks)
        known = ~np.isnan(table)
        sums = np.add.reduceat(np.where(known, table, 0).astype(np.float64), edges, axis=0)
        blocks = np.maximum((np.add.reduceat(known, edges, axis=0, dtype=int) > 0).sum(axis=0), 2)
        squares = (sums ** 2).sum(axis=0)

        def score(totals: np.ndarray) -> np.ndarray:
            left = np.maximum(squares - totals ** 2 / blocks, 1e-12 * squares)
            return _same_scale(_ratio(totals, np.sqrt(left)), blocks - 1)

        return score(sums.sum(axis=0)), score(signs @ sums) if sampled else None

    return scores


def _step_down(trials: list[Timing], scores: Scorer, n_boot: int) -> np.ndarray:
    """Adım adım: j. sıradaki deneme, kendisi ve altındakilerin en iyisiyle kıyaslanır; p sırayla azalamaz.

    En kötüden en iyiye doğru `CHUNK` deneme birden örneklenir ve yalnız o ana kadarki en iyiler tutulur: bellek deneme
    sayısıyla büyümez."""
    if len(trials) <= CHUNK:  # tek parça: puan ve örneklem bir kerede
        score, every = scores(trials, True)
    else:
        score, every = np.concatenate([scores(trials[low:low + CHUNK], False)[0]
                                       for low in range(0, len(trials), CHUNK)]), None
    order = np.argsort(-score, kind="stable")
    best = np.full((n_boot, 1), -np.inf)
    p = np.empty(len(trials))
    for high in range(len(trials), 0, -CHUNK):
        part = order[max(0, high - CHUNK):high]
        null = scores([trials[number] for number in part], True)[1] if every is None else every[:, part]
        best_of_rest = np.maximum(np.maximum.accumulate(null[:, ::-1], axis=1)[:, ::-1], best)
        # Az işlemli denemede örneklemlerin çoğu gözlenen puana tam eşittir: son basamaktaki yuvarlama farkı eşitliği bozmasın.
        bar = score[part] - 1e-9 * np.abs(score[part])
        p[part] = (1 + (best_of_rest >= bar).sum(axis=0)) / (n_boot + 1)
        best = best_of_rest[:, :1].copy()
    p[order] = np.maximum.accumulate(p[order])
    return p


def final_p_value(timing: Timing, finalists: int) -> float:
    """Finale giren tek adayın p'si. Örneklem sayısı adayların çarpanıyla büyür (G-2191): hesaplanabilen en küçük p
    1/(örneklem + 1)'dir ve j(j+1) ile çarpılınca 22. adaydan sonra kimse geçemezdi. Örneklem `FINAL_N_BOOT`luk parçalarla
    çekilir (bellek büyümez); aşan örneklemler her yöntemde ayrı toplanır, p yine iki yöntemin büyüğüdür."""
    parts = max(1, -(-FINAL_DRAWS * finalists * (finalists + 1) // FINAL_N_BOOT))
    above = sum(_by_method([timing], FINAL_N_BOOT, BLOCK_WEEKS, seed) * (FINAL_N_BOOT + 1) - 1 for seed in range(parts))
    return float((1 + above.max()) / (parts * FINAL_N_BOOT + 1))


def chance_p_values(trials: list[Timing], n_boot: int = N_BOOT, block: int = BLOCK_WEEKS, seed: int = 0) -> np.ndarray:
    """Her denemenin bütün denemelere göre düzeltilmiş p-değeri (tek yönlü: avantaj > 0), `trials` sırasıyla.

    Denemelerin dönemleri farklı olabilir: ortak takvimde yeniden örneklenir, her deneme kendi haftalarıyla ölçülür.
    """
    if not trials:
        return np.array([])
    return _by_method(trials, n_boot, block, seed).max(axis=0)


def _by_method(trials: list[Timing], n_boot: int, block: int, seed: int) -> np.ndarray:
    """p-değerleri, yöntem × deneme: yeniden örnekleme ve işaret çevirme."""
    first = min(start for start, _ in trials)
    weeks = max(start + len(values) for start, values in trials) - first
    return np.array([_step_down(trials, method(first, weeks, n_boot, block, seed), n_boot)
                     for method in (_resampled, _sign_flipped)])
