"""Parametre aramanın sağlamlık haritası (G-844, Yağız 19.12: grafik altındaki Tarama sekmesi kaldırıldı, haritası
Parametre arama sonuçlarına taşındı).

Araştırma oturumunun adaylarından (her kombinasyon bir aday, `code_params` değerleriyle) `robustness_map`'in
beklediği tabloyu kurar: eksenler oturumda değişen sayı parametreleri, değer adayın geliştirme dönemi Sharpe'ı.

İşlem sayısı `MIN_TRADES`'in altındaki kombinasyon çalışmıyor sayılır: en iyi ve sağlam bölge seçiminde yer almaz,
komşu olarak 0 sayılır. Neden: işlem yokken nakit faiz kazanınca (ya da tek bir şanslı işlemle) Sharpe çok yüksek
çıkabiliyor (Yağız'ın ekranında 0 işlemle 8,28). Saf hesap: veri indirmez, kod çalıştırmaz.
"""

from typing import Any

from vela.validation.robustness import robustness_map

MIN_TRADES = 3  # bütün sembollerdeki toplam işlem; altı "işlem yok / çok az işlem"


def _trades(candidate: dict) -> int | None:
    result = candidate.get("result")
    return None if result is None else result["metrics"].get("trades")


def mark_few_trades(candidates: list[dict]) -> None:
    """Her adaya `few_trades` yazar: sonucu var ve işlemi `MIN_TRADES`'ten az mı."""
    for candidate in candidates:
        trades = _trades(candidate)
        candidate["few_trades"] = trades is not None and trades < MIN_TRADES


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
        if row.get("smoothed"):  # G-1030: geçersiz sonuç sağlam bölge sayılmaz
            combos.append({"params": params, "error": "geleceğe bakıyor"})
        elif trades is None:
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
