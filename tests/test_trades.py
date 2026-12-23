"""Islem sayisi ve isabet orani metrikleri icin testler (G-017)."""

import numpy as np
import pandas as pd
import pytest
from vela.metrics.trades import trade_count, hit_rate, without_best_trades


def test_trade_count_hand_calculated():
    """Gorev tanimindaki trade_count ornegi dogrulanmalidir."""
    # [0, 1, 1, 0, 1, 0] -> 2 islem (0'dan 1'e gecisler)
    positions = pd.Series([0, 1, 1, 0, 1, 0])
    assert trade_count(positions) == 2


def test_trade_count_starts_with_one():
    """Seri 1 ile basliyorsa bu da bir islem olarak sayilmalidir (nakitten gecis)."""
    # [1, 1, 0, 1, 0] -> 2 islem
    positions = pd.Series([1, 1, 0, 1, 0])
    assert trade_count(positions) == 2


def test_trade_count_no_trades():
    """Hic islem olmayan durumlar dogru hesaplanmalidir."""
    assert trade_count(pd.Series([0, 0, 0])) == 0
    assert trade_count(pd.Series([1, 1, 1])) == 1


def test_hit_rate_hand_calculated():
    """Gorev tanimindaki elle hesaplanmis hit_rate ornegi dogrulanmalidir."""
    # close = [100, 110, 110, 90, 100, 105]
    # positions = [0, 1, 1, 0, 1, 0]
    # 1. Islem: Giris t=1 (110), Cikis t=3 (90) -> Getiri: -18.18% (Zarar)
    # 2. Islem: Giris t=4 (100), Cikis t=5 (105) -> Getiri: +5% (Kar)
    # Toplam 2 islem, 1 kar -> Hit Rate = 0.5
    close = pd.Series([100, 110, 110, 90, 100, 105])
    positions = pd.Series([0, 1, 1, 0, 1, 0])
    assert pytest.approx(hit_rate(close, positions)) == 0.5


def test_hit_rate_no_trades_returns_nan():
    """Hic islem yapilmayan serilerde hit_rate NaN dondurmelidir."""
    close = pd.Series([100, 110, 120])
    positions = pd.Series([0, 0, 0])
    assert np.isnan(hit_rate(close, positions))


def test_hit_rate_open_trade_at_end():
    """Seri sonunda acik kalan islem de son fiyatla degerlendirilip hesaba katilmalidir."""
    # Giris t=1 (100), Seri sonu t=2 (110) -> Kar
    close = pd.Series([90, 100, 110])
    positions = pd.Series([0, 1, 1])
    assert hit_rate(close, positions) == 1.0


def test_hit_rate_all_loss():
    """Butun islemler zararliysa (getiri <= 0) hit_rate 0.0 olmalidir."""
    close = pd.Series([100, 90, 100, 80])
    positions = pd.Series([1, 0, 1, 0])
    # 1. Giris 100, Cikis 90 (Zarar)
    # 2. Giris 100, Cikis 80 (Zarar)
    assert hit_rate(close, positions) == 0.0


def test_hit_rate_all_profit():
    """Butun islemler karliysa hit_rate 1.0 olmalidir."""
    close = pd.Series([100, 110, 100, 110])
    positions = pd.Series([1, 0, 1, 0])
    # 1. Giris 100, Cikis 110 (Kar)
    # 2. Giris 100, Cikis 110 (Kar)
    assert hit_rate(close, positions) == 1.0

# --- G-1012: en iyi 5 işlem çıkarılınca ---------------------------------------------------------------------------------


def test_without_best_trades_removes_only_the_most_profitable_spans():
    # A: işlemler 1. (+%10), 2. (−%50), 3. (+%20). B: açığa satış, fiyat %50 düşer (+%50 × 0,5 ağırlık = +%25).
    closes = pd.DataFrame({"A": [100, 110, 110, 55, 55, 66.0], "B": [100, 100, 50, 50, 50, 50.0]})
    weights = pd.DataFrame({"A": [0.5, 0, 0.5, 0, 0.5, 0], "B": [0, -0.5, 0, 0, 0, 0.0]})
    left, total = without_best_trades(closes, weights, 2)
    assert total == 4
    # Katkılar: A +0,05, −0,25, +0,10; B +0,25 → en iyi ikisi B'ninki ve A'nın üçüncüsü
    assert left["A"].tolist() == [0.5, 0, 0.5, 0, 0, 0]
    assert left["B"].tolist() == [0, 0, 0, 0, 0, 0]
    assert weights["B"].tolist() == [0, -0.5, 0, 0, 0, 0]  # girdi değişmez


def test_without_best_trades_keeps_losing_trades_and_follows_the_trade_definition():
    # Büyüklük değişimi (0,5 → 1) aynı işlemdir, yön değişimi yeni işlemdir (trade_count ile aynı).
    closes = pd.DataFrame({"A": [100, 110, 121, 133.1, 133.1]})
    weights = pd.DataFrame({"A": [0.5, 1, -1, 0, 0.0]})
    left, total = without_best_trades(closes, weights, 5)
    assert total == trade_count(weights["A"]) == 2
    assert left["A"].tolist() == [0, 0, -1, 0, 0]  # kaybettiren işlem "en iyi" sayılıp silinmez


def test_without_best_trades_handles_missing_prices_and_no_trades():
    closes = pd.DataFrame({"A": [np.nan, np.nan, 100, 120.0], "B": [10, 10, 10, 10.0]})
    weights = pd.DataFrame({"A": [0, 0, 1, 0.0], "B": [0, 0, 0, 0.0]})
    left, total = without_best_trades(closes, weights, 5)
    assert total == 1 and (left == 0).all().all()
    left, total = without_best_trades(closes, weights * 0, 5)
    assert total == 0 and (left == 0).all().all()


def test_without_best_trades_never_improves_the_result():
    """Kod incelemesi (#580): maliyet, faiz ve ödünç düşülünce zarar eden işlem "en iyi" sayılıp çıkarılmamalı."""
    from vela.engine.backtest import run_backtest

    index = pd.bdate_range("2020-01-01", periods=400)
    for seed in range(40):
        rng = np.random.default_rng(seed)
        close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0002, 0.004, 400))), index=index)
        opens = close.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.003, 400))
        held = pd.Series(rng.choice([-1.0, 0.0, 0.5, 1.0], 400), index=index)
        cash = pd.Series(0.0015, index=index)  # yıllık ~%45: faiz çoğu işlemden çok kazandırır
        for execution, prices in (("close", close), ("next_open", opens.shift(-1).fillna(close))):
            options = {"cost_bps": 10, "cash_returns": cash, "borrow_bps": 300, "execution": execution,
                       "open_prices": opens}
            left, _ = without_best_trades(prices.to_frame("a"), held.to_frame("a"), 5, cost_rate=0.001, cash=cash,
                                          borrow_bps=300)
            final = [run_backtest(close, p, **options)["equity"].iloc[-1] for p in (held, left["a"])]
            assert final[1] <= final[0] * (1 + 1e-4), (seed, execution)


def test_without_best_trades_subtracts_entry_and_exit_cost():
    index = pd.bdate_range("2024-01-01", periods=5)
    closes = pd.DataFrame({"A": [100, 100.05, 100.05, 105, 105.0]}, index=index)
    weights = pd.DataFrame({"A": [1, 0, 1, 0, 0.0]}, index=index)
    left, total = without_best_trades(closes, weights, 5, cost_rate=0.001)  # ilk işlem: +%0,05 − 2 × %0,10
    assert total == 2 and left["A"].tolist() == [1, 0, 0, 0, 0]


def test_hit_rate_does_not_count_a_flat_trade_as_a_win():  # G-1092
    import numpy as np
    import pandas as pd

    from vela.metrics.trades import hit_rate

    # 1. işlem: +%10 sonra aynı fiyata dönüş (çarpım 1'e çok yakın ama tam 1 olmayabilir); 2. işlem kazanç; 3. zarar
    close = pd.Series([100.0, 110.0, 100.0, 100.0, 103.0, 103.0, 90.0, 90.0])
    positions = pd.Series([1.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0])
    assert hit_rate(close, positions) == 1 / 3
    flat = pd.Series([11.479999999999997, 12.179999999999996, 11.479999999999997, 11.479999999999997])
    held = pd.Series([1.0, 1.0, 0.0, 0.0])  # aynı fiyattan girip çıkan işlem: çarpım 1 + 2e-16
    assert hit_rate(flat, held) == 0.0
