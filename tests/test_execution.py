"""Ertesi gün açılışında işlem (execution="next_open") testleri (G-056)."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.ui.logic import run_selected

def test_run_backtest_execution_close_identity():
    """execution='close' seçeneği varsayılan davranışla (ve parametresiz çağrıyla) aynı sonucu vermelidir."""
    close = pd.Series([100.0, 110.0, 105.0, 115.0], index=pd.date_range("2023-01-01", periods=4), name="close")
    pos = pd.Series([1.0, 0.5, -0.5, 0.0], index=close.index, name="pos")
    
    # open_prices verilse de 'close' modunda yok sayılmalı
    opens = pd.Series([100.0, 108.0, 107.0, 112.0], index=close.index, name="open")
    
    res_default = run_backtest(close, pos, cost_bps=10.0)
    res_close = run_backtest(close, pos, cost_bps=10.0, open_prices=opens, execution="close")
    
    pd.testing.assert_frame_equal(res_default, res_close)

def test_run_backtest_next_open_3_day_example():
    """Görev tanımındaki 3 günlük örnek hesaplama doğrulanır."""
    # Veri: Equity[0]=1.0, Equity[1]=110/105, Equity[2]=121/105
    close = pd.Series([100.0, 110.0, 121.0], index=pd.date_range("2023-01-01", periods=3), name="close")
    opens = pd.Series([100.0, 105.0, 115.0], index=close.index, name="open")
    pos = pd.Series([1.0, 1.0, 1.0], index=close.index) # s0, s1, s2
    
    res = run_backtest(close, pos, open_prices=opens, execution="next_open")
    equity = res["equity"]
    
    expected = [1.0, 110.0/105.0, 121.0/105.0]
    np.testing.assert_allclose(equity.values, expected)

def test_run_backtest_next_open_buy_and_hold():
    """next_open ile al-tut (hep 1) getirisi C_son / O_1 - 1 olmalıdır."""
    n = 10
    close = pd.Series(np.linspace(100, 150, n), index=pd.date_range("2023-01-01", periods=n))
    opens = close * 0.98
    pos = pd.Series(1.0, index=close.index)
    
    res = run_backtest(close, pos, open_prices=opens, execution="next_open", cost_bps=0.0)
    # 0. gün sermayesi 1.0'dır.
    total_ret = (res["equity"].iloc[-1] / res["equity"].iloc[0]) - 1.0
    
    # C_son / O_1 - 1
    expected_ret = (close.iloc[-1] / opens.iloc[1]) - 1.0
    assert total_ret == pytest.approx(expected_ret)

def test_run_backtest_next_open_last_day_irrelevant():
    """Son gün değişen pozisyon ertesi gün veri olmadığı için sonucu etkilememelidir."""
    close = pd.Series([100.0, 110.0, 105.0], index=pd.date_range("2023-01-01", periods=3))
    opens = close * 0.99
    
    # Son gün pozisyonu s2=1.0 ile s2=0.0 arası fark olmamalı
    pos1 = pd.Series([1.0, 1.0, 1.0], index=close.index)
    pos2 = pd.Series([1.0, 1.0, 0.0], index=close.index)
    
    res1 = run_backtest(close, pos1, open_prices=opens, execution="next_open")
    res2 = run_backtest(close, pos2, open_prices=opens, execution="next_open")
    
    pd.testing.assert_frame_equal(res1, res2)

def test_run_backtest_next_open_random_vs_close():
    """Rastgele veride next_open ve close sonuçları birbirinden farklı olmalıdır."""
    np.random.seed(42)
    n = 300
    close = pd.Series(100 * (1 + np.random.randn(n) * 0.01).cumprod(), index=pd.date_range("2023-01-01", periods=n))
    opens = close * (1 + np.random.randn(n) * 0.005)
    pos = pd.Series(np.random.choice([-1.0, 0.0, 1.0], n), index=close.index)
    
    res_close = run_backtest(close, pos, open_prices=opens, execution="close")
    res_open = run_backtest(close, pos, open_prices=opens, execution="next_open")
    
    # Sonuçlar sayısal olarak farklı olmalı
    assert not np.allclose(res_close["equity"].values, res_open["equity"].values)

def test_run_backtest_errors():
    """Hatalı giriş parametreleri ValueError fırlatmalıdır."""
    close = pd.Series([100, 110], index=pd.date_range("2023-01-01", periods=2))
    pos = pd.Series([1, 1], index=close.index)
    
    # 1. Bilinmeyen execution
    with pytest.raises(ValueError, match="Bilinmeyen execution"):
        run_backtest(close, pos, execution="invalid")
        
    # 2. next_open iken open_prices yok
    with pytest.raises(ValueError, match="open_prices"):
        run_backtest(close, pos, execution="next_open")
        
    # 3. Tarih uyuşmazlığı
    opens_bad_index = pd.Series([100, 105], index=pd.date_range("2023-02-01", periods=2))
    with pytest.raises(ValueError, match="tarih"):
        run_backtest(close, pos, open_prices=opens_bad_index, execution="next_open")
        
    # 4. NaN veya geçersiz fiyatlar
    opens_nan = pd.Series([100, np.nan], index=close.index)
    with pytest.raises(ValueError, match="NaN"):
        run_backtest(close, pos, open_prices=opens_nan, execution="next_open")
        
    opens_neg = pd.Series([100, -1], index=close.index)
    with pytest.raises(ValueError, match="pozitif"):
        run_backtest(close, pos, open_prices=opens_neg, execution="next_open")

def test_run_selected_execution_option(monkeypatch):
    """run_selected fonksiyonu execution parametresini doğru işlemeli ve sonuca eklemelidir."""
    # Mock load_prices
    dates = pd.date_range("2023-01-01", periods=5)
    df = pd.DataFrame({
        "open": [100.0, 102.0, 101.0, 103.0, 102.0],
        "high": [105.0, 105.0, 105.0, 105.0, 105.0],
        "low": [95.0, 95.0, 95.0, 95.0, 95.0],
        "close": [101.0, 103.0, 102.0, 104.0, 103.0],
        "volume": [1000] * 5
    }, index=dates)
    
    monkeypatch.setattr("vela.ui.logic.load_prices", lambda *args, **kwargs: df)
    
    # SMA periyotlarını sinyal üretecek kadar küçük seçiyoruz
    params = {"fast": 1, "slow": 2}
    
    # 1. 'close' (varsayılan)
    res_close = run_selected("AAPL", "ma_crossover", "2023-01-01", "2023-01-05", 0.0, params=params, execution="close", cash=False)
    assert res_close["execution"] == "close"
    
    # 2. 'next_open'
    res_open = run_selected("AAPL", "ma_crossover", "2023-01-01", "2023-01-05", 0.0, params=params, execution="next_open", cash=False)
    assert res_open["execution"] == "next_open"
    
    # Sonuçlar farklı olmalı
    assert not res_close["strat_equity"].equals(res_open["strat_equity"])



# --- İnceleme eki (Claude, G-056) ---


def test_run_selected_next_open_fills_missing_open(monkeypatch):
    """Gerçek veride açılışı boş ya da 0 olan gün: önceki kapanış kullanılır, not düşülür, hata verilmez."""
    from vela.ui.logic import run_selected

    idx = pd.bdate_range("2020-01-01", periods=60)
    close = pd.Series(np.linspace(100, 130, 60), index=idx)
    open_ = close.shift(1).fillna(100.0)
    open_.iloc[10] = np.nan
    open_.iloc[20] = 0.0
    df = pd.DataFrame({"open": open_, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})
    res = run_selected("AAPL", "macd", "2020-01-01", "2020-04-01", 10.0, source=lambda *a, **k: df,
                       execution="next_open")
    assert res["execution"] == "next_open"
    assert any("açılış" in note for note in res["notes"])
    assert np.isfinite(res["strat_equity"]).all()


@pytest.mark.parametrize("held", [[0] * 6, [1] * 6, [1, 0, 0, 0, 0, 0], [0, 1, 1, 1, 1, 1], [0.5] * 6, [0, 0.5, 1, 0.3, 0, 0]])
@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_currency_move_counts_once_whenever_the_trade_is(held, execution):
    """G-2278: yerel fiyat ve faiz değişmiyor, kur üçüncü gün %10 artıyor: nakit de hisse de tam %10 kazanır."""
    days = pd.bdate_range("2024-01-01", periods=6)
    rate = pd.Series([1, 1, 1.1, 1.1, 1.1, 1.1], index=days)
    cash, positions = rate.pct_change().fillna(0.0), pd.Series(held, index=days, dtype=float)
    result = run_backtest(100 * rate, positions, cash_returns=cash, open_prices=100 * rate, execution=execution)
    assert result["equity"].iloc[-1] == pytest.approx(1.1)
