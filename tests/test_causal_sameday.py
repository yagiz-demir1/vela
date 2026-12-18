"""G-745 (Yağız 13.12: "petrolde savaş haberlerinin etkisini göremiyorum"): olay günü birlikte hareket."""

import numpy as np
import pandas as pd

from vela.causal import sameday


def _panel(effect: float = 0.0, n: int = 3000, lagged: bool = False) -> pd.DataFrame:
    """Petrol ve dünya endeksi rastgele; `effect`: savaş haberi sıçradığı gün (`lagged`: ertesi gün) petrol rastgele
    yönde bu kadar oynar."""
    rng = np.random.default_rng(4)
    days = pd.bdate_range("2012-01-02", periods=n)
    news = 100 + rng.normal(0, 5, n)
    spikes = rng.choice(np.arange(300, n - 5), size=160, replace=False)
    news[spikes] += 80
    market = rng.normal(0, 0.01, n)
    oil = rng.normal(0, 0.015, n) + 0.8 * market
    hit = spikes + 1 if lagged else spikes
    oil[hit] += effect * rng.choice([-1.0, 1.0], size=len(hit))
    return pd.DataFrame({"close:BZ=F": 100 * np.cumprod(1 + oil), "close:^GSPC": 100 * np.cumprod(1 + market),
                         "jeopolitik:gpr_eylem": news, "jeopolitik:gdelt_catisma_ortadogu": 50 + rng.normal(0, 5, n)},
                        index=days)


def _row(result: dict, column: str, outcome: str, quantile: float = 0.1) -> dict:
    return next(r for r in result["rows"] if r["cause"]["column"] == column and r["outcome"] == outcome
                and r["cause"]["quantile"] == quantile)


def test_same_day_big_move_on_news_spike_days_is_found_and_marked_as_co_movement():
    result = sameday.run(_panel(effect=0.06), "close:BZ=F")
    row = _row(result, "jeopolitik:gpr_eylem", "buyuk")
    assert row["reading"] == "belirgin" and row["q_value"] < 0.05
    assert row["same_day"]["p_cond"] > 0.5 > 0.2 > row["same_day"]["base_rate"]
    assert abs(row["next_day"]["p_cond"] - row["next_day"]["base_rate"]) < 0.08  # etki olay gününde biter
    assert _row(result, "jeopolitik:gpr_eylem", "yukari")["reading"] != "belirgin"  # yön rastgele: sadece büyüklük
    assert _row(result, "jeopolitik:gdelt_catisma_ortadogu", "buyuk")["reading"] == "fark yok"
    assert result["adjusted"] and result["market"] == "close:^GSPC" and result["series"] == 2
    assert result["tests"] == 8 and result["counts"]["belirgin"] >= 1  # 2 seri × 2 eşik × 2 sonuç
    assert "öngörüyü değil" in result["note"]


def test_noise_and_next_day_effects_are_not_called_same_day_effects():
    assert sameday.run(_panel(effect=0.0), "close:BZ=F")["counts"]["belirgin"] == 0
    later = sameday.run(_panel(effect=0.06, lagged=True), "close:BZ=F")
    row = _row(later, "jeopolitik:gpr_eylem", "buyuk")
    assert row["same_day"]["lift"] < 0  # aynı gün büyük hareket normalden sık değil (etki ertesi günde)
    assert row["next_day"]["p_cond"] > 0.5 > row["next_day"]["base_rate"]  # ertesi gün sütununda görünür


def test_big_move_threshold_and_market_beta_read_only_the_past():
    panel = _panel(effect=0.06)
    move, _ = sameday.target_move(panel, "close:BZ=F")
    flags = sameday.big(move)
    changed = panel.copy()
    changed.iloc[2000:, changed.columns.get_loc("close:BZ=F")] *= np.linspace(1, 3, len(panel) - 2000)
    changed_move, _ = sameday.target_move(changed, "close:BZ=F")
    assert flags.iloc[:2000].equals(sameday.big(changed_move).iloc[:2000])  # sonraki veri önceki günleri değiştirmez
    assert flags.iloc[:sameday.MIN_WINDOW].isna().all()


def test_targets_without_prices_or_panels_without_news_series_say_what_is_missing():
    """G-746 (Yağız 13.12: "savaş durumları gözükmüyor, veri eksikliği mi"): tablo çıkmıyorsa nedeni söylenir."""
    panel = _panel()
    assert sameday.run(panel, "jeopolitik:gpr_eylem") == {"missing": "hedef"}
    assert sameday.run(panel[["close:BZ=F", "close:^GSPC"]], "close:BZ=F") == {"missing": "veri"}
    empty = panel.assign(**{c: np.nan for c in panel.columns if c.startswith("jeopolitik:")})
    assert sameday.run(empty, "close:BZ=F") == {"missing": "dosya"}  # sütun var ama boş: veri dosyası okunamamış
    full = sameday.run(panel, "close:BZ=F")
    assert full["sources"] == {"gpr": 1, "gdelt": 1} and "missing" not in full
    half = sameday.run(panel.drop(columns=["jeopolitik:gdelt_catisma_ortadogu"]), "close:BZ=F")
    assert half["sources"] == {"gpr": 1, "gdelt": 0} and half["rows"]  # eski tablo: yalnız GPR; ölçülür ama eksik
    assert half["absent"] == {"gpr": False, "gdelt": True} and full["absent"] == {"gpr": False, "gdelt": False}
    blank = sameday.run(panel.assign(**{"jeopolitik:gdelt_catisma_ortadogu": np.nan}), "close:BZ=F")
    assert blank["sources"]["gdelt"] == 0 and blank["absent"]["gdelt"] is False  # sütun var ama boş: tablo eski değil
    only = sameday.run(panel.drop(columns=["jeopolitik:gpr_eylem"]), "close:BZ=F")
    assert only["sources"] == {"gpr": 0, "gdelt": 1} and only["absent"] == {"gpr": True, "gdelt": False}
    raw = sameday.run(panel.drop(columns=["close:^GSPC"]), "close:BZ=F")
    assert raw["adjusted"] is False and raw["market"] is None


def test_conflict_death_series_are_not_measured_as_same_day_news():
    """G-797: UCDP can kaybı sayıları sonradan derlenir; olay günü ölçümü haber serileriyle (GPR, GDELT) kalır."""
    panel = _panel(effect=0.06)
    panel["jeopolitik:ucdp_can_kaybi_ortadogu"] = panel["jeopolitik:gpr_eylem"]
    result = sameday.run(panel, "close:BZ=F")
    assert result["series"] == 2 and result["tests"] == 8
    assert all(not row["cause"]["column"].startswith("jeopolitik:ucdp_") for row in result["rows"])
    only = panel[["close:BZ=F", "close:^GSPC", "jeopolitik:ucdp_can_kaybi_ortadogu"]]
    assert sameday.run(only, "close:BZ=F") == {"missing": "veri"}


def test_polecat_series_are_not_measured_as_same_day_news():
    """G-801: POLECAT kaydı 2024 ortasında dondu; olay günü ölçümü yaşayan haber serileriyle (GPR, GDELT) kalır."""
    panel = _panel(effect=0.06)
    panel["jeopolitik:polecat_catisma_ortadogu"] = panel["jeopolitik:gpr_eylem"]
    result = sameday.run(panel, "close:BZ=F")
    assert result["series"] == 2 and result["tests"] == 8
    assert all(not row["cause"]["column"].startswith("jeopolitik:polecat_") for row in result["rows"])
    only = panel[["close:BZ=F", "close:^GSPC", "jeopolitik:polecat_catisma_ortadogu"]]
    assert sameday.run(only, "close:BZ=F") == {"missing": "veri"}


def test_market_gaps_neither_drop_days_nor_mix_return_spans():
    """Vekilin tatili günü düşürmez (ham getiri kalır); hedefin tatilinden sonraki gün vekilin bütün aradaki hareketi
    çıkarılır (tek günlük vekil getirisiyle çok günlük hedef getirisi karşılaştırılmaz)."""
    panel = _panel()
    oil = panel.columns.get_loc("close:BZ=F")
    market = panel.columns.get_loc("close:^GSPC")
    holes = panel.copy()
    holes.iloc[1500, market] = np.nan  # ABD tatili: petrol işlem gördü
    move, adjusted = sameday.target_move(holes, "close:BZ=F")
    assert adjusted and not np.isnan(move.iloc[1500])
    closed = panel.copy()
    closed.iloc[2000:2003, oil] = np.nan  # hedef üç gün kapalı
    closed.iloc[2003, oil] = closed.iloc[1999, oil]  # açıldığında fiyatı değişmemiş
    closed.iloc[2000:, market] *= 1.10  # o arada dünya endeksi %10 yükseldi (ilk kapalı gün)
    move, _ = sameday.target_move(closed, "close:BZ=F")
    assert np.isnan(move.iloc[2000:2003]).all()
    assert move.iloc[2003] < -0.03  # hedef yerinde saydı, piyasa %10 çıktı: arınmış hareket belirgin eksi
    late = sameday.target_move(panel.iloc[:100], "close:BZ=F")[0]  # beta için geçmiş yok: ham getiri
    raw = panel["close:BZ=F"].iloc[:100].pct_change()
    assert np.allclose(late.dropna(), raw.dropna())
