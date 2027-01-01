"""Parametre aramanın sağlamlık haritası (G-844, Yağız 19.12: grafik altındaki Tarama sekmesi kaldırıldı, haritası
Parametre arama sonuçlarına taşındı).

Araştırma oturumunun adaylarından (her kombinasyon bir aday, `code_params` değerleriyle) `robustness_map`'in
beklediği tabloyu kurar: eksenler oturumda değişen sayı parametreleri, değer adayın geliştirme dönemi Sharpe'ı.

İşlem sayısı `MIN_TRADES`'in altındaki kombinasyon çalışmıyor sayılır: en iyi ve sağlam bölge seçiminde yer almaz,
komşu olarak 0 sayılır. Neden: işlem yokken nakit faiz kazanınca (ya da tek bir şanslı işlemle) Sharpe çok yüksek
çıkabiliyor (Yağız'ın ekranında 0 işlemle 8,28). Saf hesap: veri indirmez, kod çalıştırmaz.
"""

from statistics import fmean
from typing import Any

from vela.validation.cross_symbol import beats
from vela.validation.robustness import robustness_map

MIN_TRADES = 3  # bütün sembollerdeki toplam işlem; altı "işlem yok / çok az işlem"


def _trades(candidate: dict) -> int | None:
    result = candidate.get("result")
    if result is None or candidate.get("smoothed"):  # G-1030: geçersiz sonuç haritaya da ortalamaya da girmez
        return None
    return result["metrics"].get("trades")


def mark_few_trades(candidates: list[dict]) -> None:
    """Her adaya `few_trades` yazar: sonucu var ve işlemi `MIN_TRADES`'ten az mı."""
    for candidate in candidates:
        trades = _trades(candidate)
        candidate["few_trades"] = trades is not None and trades < MIN_TRADES


def average_settings(candidates: list[dict]) -> dict[str, Any] | None:
    """Bütün ayarların ortalaması, en iyi ayar ve al-tut yan yana (G-1011).

    Neden: 22.12 ölçümünde (98 ayar, 5 piyasa) geçmişin sıralaması ertesi yılınkini neredeyse hiç öngörmedi (sıra
    ilişkisi 0,08). En iyi ayarın ortalamayı aşan kısmı büyük ölçüde seçimden gelir. Ortalama tek tek ayarların
    ölçülerinin ortalamasıdır; ayarları birlikte kullanan bir portföyün sonucu değildir.

    `count`: ortalamaya giren ayar; `skipped`: hata veren, ölçülemeyen ya da `MIN_TRADES`'ten az işlemli ayar; `beat`:
    kendi al-tut'undan çok kazandıran ayar sayısı. Ayar bazı sembollerde hata verirse al-tut'u da kalan sembollerdir;
    o zaman ayarların çoğunun al-tut'u gösterilir ve `mixed` True olur. Ortalamaya giren ayar 2'den azsa None.
    """
    rows = []
    for candidate in candidates:
        metrics = (candidate.get("result") or {}).get("metrics", {})
        if (_trades(candidate) or 0) >= MIN_TRADES and None not in (metrics.get("sharpe"), metrics.get("total_return")):
            rows.append(candidate)
    if len(rows) < 2:
        return None

    def measures(source: dict) -> dict:
        return {key: source.get(key) for key in ("sharpe", "total_return")}

    values = [measures(row["result"]["metrics"]) for row in rows]
    best = max(rows, key=lambda row: row["result"]["metrics"]["sharpe"])
    holds = [measures(row["result"]["benchmark"]) for row in rows]
    benchmark = max(holds, key=holds.count)
    pairs = [(value["total_return"], hold["total_return"]) for value, hold in zip(values, holds)]
    return {"count": len(rows), "skipped": len(candidates) - len(rows),
            "best": {"params": best["code_params"], **measures(best["result"]["metrics"])},
            "average": {key: fmean(value[key] for value in values) for key in ("sharpe", "total_return")},
            "beat": sum(beats(value, hold) for value, hold in pairs),
            "benchmark": benchmark, "mixed": any(hold != benchmark for hold in holds)}


def param_map(candidates: list[dict]) -> dict[str, Any] | None:
    """Sağlamlık skoru, sağlam bölge ve ısı haritaları (`robustness_map`) + `few_trades` (az işlemli kombinasyonlar).

    Değişen sayı parametresi yoksa ya da çalışan kombinasyon yoksa None.
    """
    rows = [c for c in candidates if c.get("code_params")]
    names = [name for name in rows[0]["code_params"] if len({str(r["code_params"].get(name)) for r in rows}) > 1] if rows else []
    if not names:
        return None
    grid = {name: sorted({r["code_params"][name] for r in rows if name in r["code_params"]}) for name in names}
    combos, few, benchmark = [], [], None
    for row in rows:
        params = {name: row["code_params"].get(name) for name in names}
        trades = _trades(row)
        if trades is None:
            combos.append({"params": params, "error": row.get("error") or "hata"})
        elif trades < MIN_TRADES:
            combos.append({"params": params, "error": "işlem yok"})
            few.append(params)
        else:
            combos.append({"params": params, "sharpe": row["result"]["metrics"]["sharpe"]})
            benchmark = row["result"]["benchmark"].get("sharpe")
    result = robustness_map(combos, grid, benchmark_sharpe=benchmark)
    if result is None:
        return None
    return {**result, "few_trades": few}
