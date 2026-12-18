"""Olay günü birlikte hareket (G-745, Yağız 13.12: "petrolde savaş haberlerinin etkisini göremiyorum").

Zincir motoru sonucu en erken olaydan **sonraki** günden ölçer (`step.outcome`, gecikme ≥ 1; jeopolitik serilerde bir gün
daha, `chain._cause_event`): bu öngörü için doğrudur ama petrol gibi habere dakikalar içinde tepki veren bir hedefte
hareket olay gününde biter ve ölçüme hiç girmez. Bu modül o günü ölçer:

- **Neden:** tablodaki jeopolitik ve siyasi olay serilerinin (`jeopolitik:`; GPR ve GDELT) sıçradığı gün: serinin günlük
  değişimi kendi son bir yılının en uç %10'unda (`QUANTILES`: ayrıca en uç %2, "çok sert"). Eşik sadece geçmişe bakar.
- **Sonuç (aynı gün):** hedefin o günkü getirisi (önceki kapanıştan o günün kapanışına) (a) yukarı mı, (b) büyük mü
  (mutlak değeri kendi son bir yılının en büyük %10'unda; yön fark etmez: savaş haberi oynaklığı da büyütür).
  Tabloda bir dünya endeksi (`MARKET`) varsa getiri önce ondan arındırılır (geçmiş 252 günün betası; "o gün her şey
  oynadı" etkisi çıkar).
- **Ertesi gün:** aynı ölçüm bir gün sonrası için de verilir (etki sürüyor mu, olay gününde bitiyor mu).

Bu bir **birlikte hareket** ölçümüdür, öngörü değil: haber sayımı günün sonunda bilinir, fiyat gün içinde oluşur; aynı
gün hangisinin önce geldiği bu veriden anlaşılmaz (fiyat hareketi de haber üretir). Bu yüzden zincir denemesi sayılmaz,
kayda girmez ve "destekleniyor" hükmü vermez; satırlar kendi aralarında Benjamini-Hochberg ile düzeltilir ve
"belirgin / belirti / fark yok" olarak okunur. Bütün geçmiş kullanılır (bulma / doğrulama ayrımı yok: olaylar seyrek).
"""

from __future__ import annotations

import math

import pandas as pd

from vela.causal import step, trials

PREFIX = "jeopolitik:"
GDELT_PREFIX = "jeopolitik:gdelt_"  # `data.gdelt.PANEL_PREFIX`; kalan jeopolitik seriler GPR endeksidir
# Arşiv serileri, yaşayan haber serisi değildir: UCDP (`data.ucdp.PANEL_PREFIX`, G-797) sonradan derlenir, POLECAT
# (`data.polecat.PANEL_PREFIX`, G-801) 2024 ortasında dondu.
ARCHIVE_PREFIXES = ("jeopolitik:ucdp_", "jeopolitik:polecat_")
MARKET = "close:^GSPC"  # arındırmada kullanılan dünya vekili (tabloda yoksa ham getiri ölçülür)
QUANTILES = (0.1, 0.02)  # sıçrama: en uç %10; çok sert sıçrama: en uç %2
TAIL = 0.1  # büyük hareket: hedefin kendi son bir yılının en büyük %10'u
WINDOW, MIN_WINDOW = 252, 120
SHOWN = 15
NOTE = ("Aynı gün ölçümü birlikte hareketi gösterir, öngörüyü değil: haberin mi fiyatı, fiyatın mı haberi doğurduğu bu "
        "veriden anlaşılmaz. {tests} karşılaştırma birlikte düzeltildi; {clear} tanesi belirgin, {hint} tanesi belirti "
        "(tek başına p < 0,05 ama düzeltmeden geçmiyor).")


def target_move(panel: pd.DataFrame, target: str) -> tuple[pd.Series, bool]:
    """Hedefin günlük getirisi (işlem gördüğü günler arasında); tabloda dünya vekili varsa ondan arındırılmış.

    Vekilin getirisi hedefin **aynı iki işlem günü** arasında ölçülür (hedef tatildeyken vekilin yaptığı hareket,
    hedefin açıldığı günün getirisiyle aynı aralığı kapsar; vekil tatildeyse o aralıkta getirisi 0'dır). Beta sadece
    önceki günlerden hesaplanır. Betanın ya da vekilin olmadığı günlerde ham getiri kalır (gün ölçümden düşmez).
    Sınır: vekil ABD kapanışıdır; daha erken kapanan borsalarda (BIST, Avrupa, Asya) aynı günün ABD hareketi hedefin
    kapanışından sonra olur, arındırma o hedeflerde kabadır.
    """
    traded = panel[target].dropna()
    ret = traded / traded.shift(1) - 1
    if MARKET not in panel.columns or target == MARKET:
        return ret.reindex(panel.index), False
    market_close = panel[MARKET].ffill().reindex(traded.index)
    market = market_close / market_close.shift(1) - 1
    beta = (ret.rolling(WINDOW, min_periods=MIN_WINDOW).cov(market)
            / market.rolling(WINDOW, min_periods=MIN_WINDOW).var()).shift(1)
    adjusted = ret - beta * market
    return adjusted.where(adjusted.notna(), ret).reindex(panel.index), True


def big(move: pd.Series) -> pd.Series:
    """1: o günkü mutlak hareket, **önceki** günlerin (son bir yıl) en büyük `TAIL` dilimindeki eşiği aşıyor."""
    size = move.abs()
    threshold = size.rolling(WINDOW, min_periods=MIN_WINDOW).quantile(1 - TAIL).shift(1)
    return (size >= threshold).astype("float64").where(size.notna() & threshold.notna())


def _up(move: pd.Series) -> pd.Series:
    return (move > 0).astype("float64").where(move.notna())


def _part(stats: dict) -> dict:
    return {k: stats.get(k) for k in ("n", "p_cond", "base_rate", "lift", "p_value")}


def run(panel: pd.DataFrame, target: str, q: float = trials.Q) -> dict:
    """Jeopolitik ve siyasi olay sıçramalarının olduğu gün hedef ne yaptı. Tablo çıkarılamıyorsa nedeni döner (G-746;
    sayfa sessiz kalmasın): `{"missing": "hedef"}` hedef kapanış serisi değil, `{"missing": "veri"}` tabloda dolu
    jeopolitik sütun yok (tablo eski sürümle kurulmuş: yeniden kurmak çözer), `{"missing": "dosya"}` sütunlar var ama boş
    (veri dosyası okunamamış: yeniden kurmak çözmez). `sources`: dolu seri sayısı (GPR / GDELT); biri 0 ise tablo eksik
    veriyle ölçülmüştür, `absent` o kaynağın sütunları tabloda hiç yok mu (yoksa: var ama boş) söyler."""
    if not target.startswith("close:") or target not in panel.columns:
        return {"missing": "hedef"}
    present = [c for c in panel.columns if c.startswith(PREFIX) and not c.startswith(ARCHIVE_PREFIXES)]
    columns = [c for c in present if panel[c].notna().any()]
    if not columns:
        return {"missing": "dosya" if present else "veri"}
    has_gdelt = any(c.startswith(GDELT_PREFIX) for c in present)
    absent = {"gpr": len(present) == sum(c.startswith(GDELT_PREFIX) for c in present), "gdelt": not has_gdelt}
    gdelt = sum(c.startswith(GDELT_PREFIX) for c in columns)
    move, adjusted = target_move(panel, target)
    outcomes = {"buyuk": big(move), "yukari": _up(move)}
    rows = []
    for column in columns:
        for quantile in QUANTILES:
            event = step.event(panel, column, direction="up", quantile=quantile)
            for name, out in outcomes.items():
                same = step.stats(event, out, spacing=1, permutations=0)
                if same["n"] < step.MIN_SAMPLE:
                    continue
                rows.append({"cause": {"column": column, "direction": "up", "quantile": quantile}, "outcome": name,
                             "same_day": _part(same),
                             "next_day": _part(step.stats(event, out.shift(-1), spacing=1, permutations=0))})
    passed, corrected = trials.benjamini_hochberg([row["same_day"]["p_value"] for row in rows], q)
    for row, ok, value in zip(rows, passed, corrected):
        p = row["same_day"]["p_value"]
        row["q_value"] = value
        row["reading"] = ("belirgin" if ok else
                          "belirti" if p is not None and not math.isnan(p) and p < trials.ALPHA else "fark yok")
    rows.sort(key=lambda row: row["same_day"]["p_value"])
    counts = {name: sum(row["reading"] == name for row in rows) for name in ("belirgin", "belirti")}
    note = NOTE.format(tests=len(rows), clear=counts["belirgin"], hint=counts["belirti"])
    if len(rows) > SHOWN:
        note += f" İlk {SHOWN} satır gösteriliyor (p sırasıyla)."
    return trials._clean({
        "target": target, "adjusted": adjusted, "market": MARKET if adjusted else None, "series": len(columns),
        "sources": {"gpr": len(columns) - gdelt, "gdelt": gdelt}, "absent": absent,
        "tests": len(rows), "rows": rows[:SHOWN], "counts": counts, "note": note if rows else "",
    })
