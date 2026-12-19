"""Benzer olay ve benzer durum motoru (G-422, olay tabanlı nedensellik 3. parça, Yağız 12.12).

Kullanıcı tarih ya da gecikme seçmez; iki soru sabit pencerelerle ölçülür:

1. `event_effect`: "Bu tür olay olunca hedef ne yaptı?" Olay kütüphanesindeki (`events.library`) türün her örneği için
   hedefin **olaydan önceki kapanıştan** 1, 5 ve 20 işlem günü sonrasına getirisi; aynı uzunluktaki bütün pencerelerle
   (taban oran) karşılaştırılır. Pencere olaydan önce başlar, çünkü tabloda saat yok: gün içinde açıklanan karar aynı
   gün, kapanıştan sonra açıklanan ertesi gün fiyatlanır; ikisi de pencerenin içinde kalır. Bu bir **tepki ölçümü**dür,
   al-sat kuralı değil (olay gününün hareketi dahildir). `sert_*` türlerinde aynı günkü birlikte hareket de sayılır:
   bağ nedensellik kanıtı değildir.
2. `similar`: "Bugüne benzeyen geçmiş günlerden sonra hedef ne yaptı?" Durum vektörü (hedefin trendi ve oynaklığı,
   VIX, dolar endeksi, ilgili faizin ve enflasyonun yönü) sadece o güne kadarki veriden; en yakın `NEIGHBORS` gün
   aralarında en az `GAP` iş günü olacak şekilde seçilir; son `GAP` gün komşu olamaz. `check`: aynı yöntem geçmişteki
   tarihlerde o güne kadarki veriyle çalıştırılır, yön tahmininin isabeti "hep çoğunluk yönü" tahminiyle
   karşılaştırılır (yöntem bu hedefte işe yarıyor mu).

Büyüklük (G-471, Yağız 12.12): `event_effect` yön yanında "olay olunca hedef **büyük** hareket etti mi" sorusunu da
ölçer (`magnitude`). Büyük hareket = aynı penceredeki hareketin mutlak değeri, hedefin o günden önce **bitmiş** son bir
yıllık (`sharp.WINDOW`) pencerelerinin en uç %10'unda (`BIG_TAIL`). Eşik hedefin kendi yakın geçmişidir: oynak bir
dönemin içindeki olay sırf dönem yüzünden "büyük" sayılmaz; taban oran tanım gereği yaklaşık %10'dur. Yön ve büyüklük
iki ayrı sorudur: her biri kendi üç penceresiyle düzeltilir; hisse görünümü ikisini tek ailede düzeltir.

Sonraki günler (G-472, Yağız 12.12): tepki penceresi olay gününü içerdiği için "olay bilindikten sonra ne oldu"yu
söylemez. `after`: aynı iki ölçü (yön, büyüklük), pencere **D+1 kapanışında**, yani en kısa tepki penceresinin bittiği
yerde başlar ve 1, 5, 20 işlem günü sürer. İlk iki gün (D ve D+1) bilerek dışarıdadır: tabloda saat yok, kapanıştan
sonra açıklanan karar ya da ABD seansındaki hareket başka borsalarda ertesi gün fiyatlanır; D+1 kapanışında ilk tepki
her borsada bitmiştir. Bu altı ölçüm tek ailedir (Bonferroni × 6); tepki ölçülerinin hükmü değişmez.

İstatistik: P(yükseliş | olay) ile taban oran farkı, kümelenme düzeltmeli ve kaydırma testli (`step.stats`); pencereler
tek ailedir (Bonferroni). n < 30 "yetersiz". Keşif/doğrulama ayrımı yok (nadir olayda örnek yetmez): ileri test (G-425)
örnek dışı kontroldür. Sonuçlar deneme kaydına G-423'te bağlanır.

Dönem tabanı (G-883, Yağız 19.12): taban oran bütün günlerden alınır; olay günleri belli yıllarda yoğunsa (Wikipedia
kaydı yıldan yıla 3.000–8.400 madde, çatışma 2022 sonrası 3–6 kat) fark olayın değil dönemin olabilir. Her pencere
`base_year` (her olayın kendi yılındaki taban oranın olay sayısıyla ağırlıklı ortalaması), `era_shift` = base_year −
base_rate ve `era_warning` (|era_shift| hem `ERA_LIMIT`'ten hem yıllık tabanların örnek hatasının iki katından büyük,
n ≥ 30) verir. Test ve hüküm değişmez; uyarı sonucu okuyana
dönemin payını söyler. 19.12 ölçümü (90 tür × hedef): ortanca fark 0,3 puan, en büyük 3,4 (salgın × BIST 100).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from vela.causal import events, sharp, step
from vela.data import external

EVENT_HORIZONS = (1, 5, 20)
ANALOG_HORIZONS = (5, 20)
ALPHA = 0.05
ERA_LIMIT = 0.01  # G-883: aynı yılların tabanı bütün günlerinkinden 1 puandan çok ayrılıyorsa uyarı
BIG_TAIL = 0.10  # büyük hareket: hedefin son bir yılındaki aynı uzunluktaki pencerelerin en uç %10'u (mutlak değer)
NEIGHBORS = 30
GAP = 20  # komşular arası ve bugünden uzaklık (iş günü)
CHECK_STEP = 40  # yöntem kontrolünde tarihler arası iş günü
CHECK_MAX = 60
MIN_HISTORY = 504  # benzer gün aramak için gereken en az geçmiş (iş günü)
TREND, VOL, VOL_BASE, SLOW = 60, 20, 252, 126


def _check_target(panel: pd.DataFrame, target: str) -> None:
    if target not in panel.columns:
        raise ValueError("Hedef seri tabloda yok")
    if not target.startswith("close:"):
        raise ValueError("Hedef bir fiyat serisi olmalı (hisse, endeks, sektör, emtia, döviz)")


def window_returns(panel: pd.DataFrame, target: str, days: int, *, after: bool = False) -> pd.Series:
    """D günü için: D−1 kapanışından D+`days` kapanışına getiri (işlem günü sayılır). Öncesi ya da sonrası yoksa boş.
    `after` (G-472): pencere D+1 kapanışında başlar ve `days` işlem günü sürer (D+1 → D+1+`days`)."""
    close = panel[target].dropna()
    ret = close.shift(-days - 1) / close.shift(-1) - 1 if after else close.shift(-days) / close.shift(1) - 1
    return ret.reindex(panel.index)


def big_moves(panel: pd.DataFrame, target: str, days: int, *, after: bool = False) -> pd.Series:
    """D günü için: D−1 kapanışından D+`days` kapanışına hareketin mutlak değeri "büyük" mü (1 / 0; bilinmiyorsa boş).

    Eşik: D'den önce **bitmiş** son `sharp.WINDOW` pencerenin mutlak hareketlerinin (1 − `BIG_TAIL`) dilimi. D'de
    başlayan pencere D−1 kapanışını kullanır; ondan önce bitmiş en son pencere D−1−`days` gününde başlayandır, bu
    yüzden eşik `days` + 1 işlem günü kaydırılır. Hiç oynamayan pencere büyük sayılmaz (eşik 0 olsa da).

    `after` (G-472): pencere D+1 kapanışında başlar; ondan önce bitmiş en son pencere D−`days` günününkidir (D+1'de
    biter), eşik `days` gün kaydırılır: eşik pencerenin başladığı anda bilinir."""
    size = window_returns(panel, target, days, after=after).dropna().abs()
    edge = size.rolling(sharp.WINDOW, min_periods=sharp.WINDOW).quantile(1 - BIG_TAIL).shift(days if after else days + 1)
    big = ((size >= edge) & (size > 0)).astype("float64").where(edge.notna())
    return big.reindex(panel.index)


def _forward(panel: pd.DataFrame, target: str, days: int) -> tuple[np.ndarray, np.ndarray]:
    """(getiri, bitiş konumu): D kapanışından hedefin `days` işlem günü sonraki kapanışına getiri ve o kapanışın
    tablodaki satır konumu. İşlem günleri sayılır; tabloda hedefin tatil satırları olduğundan pencere `days` satırdan
    uzun sürebilir: bir pencerenin sonucu ancak bitiş konumuna gelindiğinde bilinir. Sonucu olmayan satırda getiri NaN,
    bitiş konumu tablonun dışındadır."""
    traded = np.flatnonzero(panel[target].notna().to_numpy())
    close = panel[target].to_numpy(dtype="float64")
    returns = np.full(len(panel), np.nan)
    ends = np.full(len(panel), len(panel), dtype=np.int64)
    if len(traded) > days:
        start, finish = traded[:-days], traded[days:]
        returns[start] = close[finish] / close[start] - 1
        ends[start] = finish
    return returns, ends


def _verdict(n: int, p_adjusted: float, lift: float, labels: tuple[str, str] = ("yukari", "asagi")) -> str:
    if n < step.MIN_SAMPLE:
        return "yetersiz"
    if p_adjusted < ALPHA:
        return labels[0] if lift > 0 else labels[1]
    return "fark yok"


def _number(value) -> float | None:
    return None if value is None or not np.isfinite(value) else float(value)


def year_matched_base(outcome: pd.Series, chosen: np.ndarray, *, with_error: bool = False):
    """G-883: seçilen olay günlerinin (`outcome` içindeki sıra numaraları) her biri için kendi yılının taban oranı;
    olay sayısıyla ağırlıklı ortalama. Olay yoksa NaN. `with_error`: (taban, standart hata); yıllık oranların örnek
    hatasından (Σ ağırlık² × p(1−p) / gün sayısı) gelir: az olaylı türde yıllık taban da gürültülüdür."""
    if len(chosen) == 0:
        return (float("nan"), float("nan")) if with_error else float("nan")
    years = outcome.index.year
    grouped = outcome.groupby(years)
    yearly, counts = grouped.mean(), grouped.size()
    weights = pd.Series(years[chosen]).value_counts(normalize=True)
    base = float((weights * yearly.reindex(weights.index)).sum())
    if not with_error:
        return base
    rate, days = yearly.reindex(weights.index), counts.reindex(weights.index)
    return base, float(np.sqrt((weights ** 2 * rate * (1 - rate) / days).sum()))


def _window(flag: pd.Series, outcome: pd.Series, values: pd.Series, days: int, horizons: int, permutations: int,
            rate: str, labels: tuple[str, str]) -> dict:
    """Bir pencerenin ölçümü: `outcome` (1/0) olay günlerinde taban orandan farklı mı. `values`: ortancası verilecek
    büyüklük (getiri ya da mutlak getiri), `outcome` ile aynı günlerde. `rate`: koşullu oranın alan adı."""
    stats = step.stats(flag.reindex(outcome.index), outcome, spacing=days + 1, permutations=permutations)
    chosen = step._spaced(np.flatnonzero(flag.reindex(outcome.index).to_numpy() > 0.5), days + 1)
    p_values = [p for p in (stats["p_value"], stats["p_analytic"]) if np.isfinite(p)]
    p_raw = max(p_values) if p_values else 1.0
    p_adjusted = min(1.0, horizons * p_raw)
    n = stats["n"]
    base_year, era_error = year_matched_base(outcome, chosen, with_error=True)
    era_shift = base_year - stats["base_rate"] if n else float("nan")
    return {"days": days, "n": n, rate: _number(stats["p_cond"]), "base_rate": _number(stats["base_rate"]),
            "base_year": _number(base_year), "era_shift": _number(era_shift),
            "era_warning": bool(n >= step.MIN_SAMPLE and np.isfinite(era_shift)
                                and abs(era_shift) > max(ERA_LIMIT, 2 * era_error)),
            "lift": _number(stats["lift"]), "ci": list(stats["ci"]),
            "median_event": _number(np.median(values.to_numpy()[chosen])) if n else None,
            "median_base": _number(values.median()) if len(values) else None,
            "p_raw": p_raw, "p_adjusted": p_adjusted,
            "verdict": _verdict(n, p_adjusted, stats["lift"] if n else 0.0, labels)}


def target_outcomes(panel: pd.DataFrame, target: str,
                    horizons: tuple[int, ...] = EVENT_HORIZONS) -> dict[tuple[int, bool], tuple[pd.Series, pd.Series]]:
    """Hedefin her (pencere, sonraki günler mi) için (getiri, büyük hareket) serileri. Olay türünden bağımsızdır: aynı
    hedefe çok tür ölçülürken (hisse görünümü) bir kez hesaplanıp `event_effect`e `prepared` ile verilir."""
    return {(days, after): (window_returns(panel, target, days, after=after).dropna(),
                            big_moves(panel, target, days, after=after).dropna())
            for days in horizons for after in (False, True)}


def event_effect(panel: pd.DataFrame, library: pd.DataFrame, kind: str, target: str, *,
                 horizons: tuple[int, ...] = EVENT_HORIZONS, permutations: int = step.PERMUTATIONS,
                 prepared: dict[tuple[int, bool], tuple[pd.Series, pd.Series]] | None = None) -> dict:
    """Olay türü → hedef. `windows` (yön): her pencere için {days, n, p_up, base_rate, lift, ci, median_event,
    median_base, p_raw, p_adjusted, verdict}. Ortanca kullanılır: düzeltilmiş eski fiyatlardaki uç getiriler ortalamayı
    anlamsız yapar. `p_raw`: kaydırma testi ile kümelenme düzeltmeli p'nin büyüğü; `p_adjusted` = p_raw × pencere
    sayısı. `verdict`: "yukari" / "asagi" (olaydan sonra yükseliş taban orandan belirgin sık / seyrek), "fark yok",
    "yetersiz" (n < 30).

    `magnitude` (büyüklük, G-471): aynı alanlar, `p_up` yerine `rate` = büyük hareket (`big_moves`) sıklığı; ortancalar
    mutlak getirinindir; `verdict`: "buyuk" / "kucuk" (büyük hareket olağandan belirgin sık / seyrek), "fark yok",
    "yetersiz". Eşik için bir yıl geçmiş gerektiğinden örnek sayısı yönünkinden az olabilir.

    `after` (sonraki günler, G-472): {windows, magnitude}; aynı alanlar, pencere D+1 kapanışında başlar. Altı ölçüm tek
    ailedir: `p_adjusted` = p_raw × 6."""
    _check_target(panel, target)
    titles = {row["type"]: row["title"] for row in events.catalog()}
    rows = library[library["type"] == kind]
    if kind not in titles and rows.empty:
        raise ValueError("Bilinmeyen olay türü")
    flag = pd.Series(0.0, index=panel.index)
    flag[flag.index.isin(rows["date"])] = 1.0
    prepared = prepared or target_outcomes(panel, target, horizons)
    measured = {}
    for after, family in ((False, len(horizons)), (True, 2 * len(horizons))):
        windows, magnitude = [], []
        for days in horizons:
            valid, big = prepared[(days, after)]
            windows.append(_window(flag, (valid > 0).astype("float64"), valid, days, family, permutations,
                                   "p_up", ("yukari", "asagi")))
            magnitude.append(_window(flag, big, valid.reindex(big.index).abs(), days, family, permutations,
                                     "rate", ("buyuk", "kucuk")))
        measured[after] = {"windows": windows, "magnitude": magnitude}
    return {"type": kind, "title": titles.get(kind) or (rows["title"].iloc[0] if len(rows) else kind),
            "target": target, "events": int(len(rows)), **measured[False], "after": measured[True],
            "first": rows["date"].min().strftime("%Y-%m-%d") if len(rows) else None,
            "last": rows["date"].max().strftime("%Y-%m-%d") if len(rows) else None}


def features(panel: pd.DataFrame, target: str) -> pd.DataFrame:
    """Günlük durum vektörü (her değer o güne kadarki veriden). Tabloda olmayan seri vektöre girmez."""
    # Hedefin kendi işlem günleri üzerinden (tatil satırları pencereyi bozmasın); tatil satırı son bilinen durumu taşır.
    close = panel[target].dropna()
    volatility = close.pct_change().rolling(VOL, min_periods=VOL).std()
    own = pd.DataFrame({"hedef_trend": close / close.shift(TREND) - 1,
                        "hedef_oynaklik": volatility / volatility.rolling(VOL_BASE, min_periods=VOL_BASE).median()})
    own = own.reindex(panel.index).ffill()
    data = {name: own[name] for name in own.columns}
    if "close:^VIX" in panel.columns and target != "close:^VIX":
        data["vix"] = np.log(panel["close:^VIX"].ffill())
    if "close:DX-Y.NYB" in panel.columns and target != "close:DX-Y.NYB":
        dollar = panel["close:DX-Y.NYB"].ffill()
        data["dolar"] = dollar / dollar.shift(TREND) - 1
    rates = [column for column in sharp.relevant(target)[1] if column in panel.columns]
    if rates:
        rate = panel[rates[0]].ffill()
        data["faiz_yonu"] = rate - rate.shift(SLOW)
        inflation = f"enflasyon:{external.REAL_INFLATION.get(rates[0].partition(':')[2], '')}"
        if inflation in panel.columns:
            series = panel[inflation].ffill()
            data["enflasyon_yonu"] = series - series.shift(SLOW)
    return pd.DataFrame(data, index=panel.index)


def _neighbors(values: np.ndarray, position: int, valid: np.ndarray, limit: int) -> np.ndarray:
    """`position` gününe en benzer günlerin konumları (yakından uzağa): o güne kadarki ölçekle, aralarında ≥ GAP gün,
    `limit`'ten yeni olmayan, `valid` (sonucu ölçülebilen) günlerden. `values`: gün × özellik (eksik satır NaN)."""
    past = values[: position + 1]
    today = past[position]
    if np.isnan(today).any():
        return np.array([], dtype=int)
    scale = np.nanstd(past, axis=0)
    scale[~(scale > 0)] = 1.0
    if limit < 1:
        return np.array([], dtype=int)
    distance = np.sqrt((((past[: limit + 1] - today) / scale) ** 2).mean(axis=1))
    distance[~valid[: limit + 1]] = np.nan
    order = np.argsort(distance, kind="stable")
    order = order[~np.isnan(distance[order])]
    taken = np.zeros(limit + 1 + GAP, dtype=bool)
    picked = []
    for candidate in order:
        if taken[candidate]:
            continue
        picked.append(candidate)
        taken[max(0, candidate - GAP + 1): candidate + GAP] = True
        if len(picked) == NEIGHBORS:
            break
    return np.asarray(picked, dtype=int)


def _method_check(values: np.ndarray, forward: np.ndarray, ends: np.ndarray, position: int, days: int) -> dict:
    """Yürüyen kontrol: geçmiş tarihlerde (sonucu `position`'da bilinen) aynı yöntemle yön tahmini; isabet oranı ile
    "hep o güne kadarki çoğunluk yönü" tahmininin isabeti. Her tarih sadece kendi gününe kadarki veriyi görür."""
    hits = naive_hits = n = 0
    anchor = position - days
    while anchor >= MIN_HISTORY and n < CHECK_MAX:
        valid = ends <= anchor  # penceresi o gün bitmiş (sonucu biliniyor) satırlar; tatil satırları yüzünden satır sayılmaz
        picked = _neighbors(values, anchor, valid, anchor - GAP)
        known = forward[valid]
        outcome = forward[anchor] if ends[anchor] <= position else np.nan
        seen = forward[picked]
        if len(seen) >= step.MIN_SAMPLE and len(known) and np.isfinite(outcome):
            guess = (seen > 0).mean() >= 0.5
            naive = (known > 0).mean() >= 0.5
            hits += int(guess == (outcome > 0))
            naive_hits += int(naive == (outcome > 0))
            n += 1
        anchor -= CHECK_STEP
    enough = n >= step.MIN_SAMPLE
    hit_rate, naive_rate = (hits / n, naive_hits / n) if n else (None, None)
    works = bool(enough and hit_rate > naive_rate and 0 < naive_rate < 1
                 and step.binomial_p(hits, n, naive_rate) < ALPHA)
    return {"days": days, "n": n, "hit_rate": hit_rate, "naive_rate": naive_rate, "enough": enough,
            "verdict": "işe yarıyor" if works else "kanıt yok"}


def similar(panel: pd.DataFrame, target: str, *, as_of=None, horizons: tuple[int, ...] = ANALOG_HORIZONS,
            check: bool = True) -> dict:
    """Bugüne (`as_of`, varsayılan hedefin son işlem günü) benzeyen geçmiş günler ve sonrasında hedefin yaptığı.

    Döner: {as_of, state (bugünün durum değerleri), neighbors [{date, distance, returns}], windows [{days, n, p_up,
    base_rate, lift, median_neighbors, median_base, p_raw, p_adjusted, verdict}], check (en uzun pencere için yöntem
    kontrolü), reliable (yöntem bu hedefte geçmişte işe yaradı mı; False ise pencere hükmü tek başına okunmaz)}. `as_of`'tan sonraki satırlar hiçbir değeri etkilemez."""
    _check_target(panel, target)
    traded = panel[target].dropna().index
    end = traded.max() if as_of is None else pd.Timestamp(as_of)
    panel = panel.loc[:end]
    frame = features(panel, target)
    frame = frame.loc[:, frame.loc[end].notna()] if end in frame.index else frame.iloc[:, :0]
    values = frame.to_numpy(dtype="float64")
    position = len(panel) - 1
    short = position < MIN_HISTORY or frame.shape[1] == 0
    measured = {days: _forward(panel, target, days) for days in horizons}
    forwards = {days: pair[0] for days, pair in measured.items()}
    longest = max(horizons)
    ends = measured[longest][1]
    valid = ends <= position  # komşu, hedefin işlem günü ve sonucu bilinen bir gün olmalı
    picked = np.array([], dtype=int) if short else _neighbors(values, position, valid, position - GAP)
    windows = []
    for days in horizons:
        forward = forwards[days]
        base = forward[~np.isnan(forward)]
        seen = forward[picked] if len(picked) else np.array([])
        seen = seen[~np.isnan(seen)]
        n, hits = len(seen), int((seen > 0).sum())
        base_rate = float((base > 0).mean()) if len(base) else float("nan")
        p_raw = step.binomial_p(hits, n, base_rate) if n and 0 < base_rate < 1 else 1.0
        p_adjusted = min(1.0, len(horizons) * p_raw)
        lift = hits / n - base_rate if n else 0.0
        windows.append({"days": days, "n": n, "p_up": hits / n if n else None, "base_rate": _number(base_rate),
                        "lift": _number(lift) if n else None,
                        "median_neighbors": _number(np.median(seen)) if n else None,
                        "median_base": _number(np.median(base)) if len(base) else None, "p_raw": p_raw,
                        "p_adjusted": p_adjusted, "verdict": _verdict(n, p_adjusted, lift)})
    scale = np.nanstd(values, axis=0) if len(values) else np.array([])
    neighbors = [{"date": panel.index[i].strftime("%Y-%m-%d"),
                  "distance": float(np.sqrt(((((values[i] - values[position]) / np.where(scale > 0, scale, 1.0)) ** 2)
                                             .mean()))),
                  "returns": {str(days): _number(forwards[days][i]) for days in horizons}} for i in picked]
    method = (_method_check(values, forwards[longest], ends, position, longest) if check and not short
              else {"days": longest, "n": 0, "hit_rate": None, "naive_rate": None, "enough": False,
                    "verdict": "kanıt yok"})
    return {"target": target, "as_of": end.strftime("%Y-%m-%d"),
            "state": {name: _number(value) for name, value in frame.loc[end].items()} if not short else {},
            "neighbors": neighbors, "windows": windows, "check": method,
            "reliable": method["verdict"] == "işe yarıyor"}
