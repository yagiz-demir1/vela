"""Geleceğe bakma denetimi stratejiyi gereğinden fazla çalıştırmaz (G-245, Yağız 11.12).

Denetim veriyi 20 yerden keser ve her kesimde stratejiyi yeniden çalıştırır. Eskiden her kesimde strateji iki kez
çalışıyordu (bir kez sinyaller, bir kez pozisyonlar için; pozisyon zaten sinyallerden türetilir): tek testte toplam
43 çalıştırma. Artık kesim başına bir kez çalışır (22). "Test et" süresinin strateji kısmı yaklaşık yarıya iner.
"""

import numpy as np
import pandas as pd
import pytest

import vela.indicators.builtin  # noqa: F401
from vela.strategies.python_strategy import compile_strategy, lookahead_dates

INDEX = pd.bdate_range("2015-01-01", periods=1500)
CLEAN = ('@strateji(ad="Temiz", parametreler={"n": 20})\ndef t(f, g, p):\n'
         '    ort = g.sma(p.n)\n    return f.close > ort, f.close < ort\n')
PEEK = ('@strateji(ad="Bakan")\ndef t(f, g, p):\n'
        '    return f.close.shift(-1) > f.close, f.close.shift(-1) < f.close\n')
WHOLE = ('@strateji(ad="Ortalamaya bakan", yon="kisa")\ndef t(f, g, p):\n'
         '    return f.close > f.close.mean(), f.close < f.close.mean()\n')


def prices(seed=0):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close, "volume": 1e6},
                        index=INDEX)


def counted(code):
    strategy = compile_strategy(code)
    calls = {"n": 0}
    original = strategy.func

    def func(f, g, p):
        calls["n"] += 1
        return original(f, g, p)

    strategy.func = func
    return strategy, calls


@pytest.mark.parametrize("code", [CLEAN, PEEK, WHOLE])
def test_strategy_runs_once_per_cut(code):
    strategy, calls = counted(code)
    lookahead_dates(strategy, prices())
    assert calls["n"] <= 31, calls["n"]  # tam veri + 20 kesim + pozisyon değişimi için en çok 10 kesim (G-1091)


def test_explicit_cuts_run_once_each():
    strategy, calls = counted(CLEAN)
    lookahead_dates(strategy, prices(), cuts=[500, 1000])
    assert calls["n"] == 3


def old_lookahead(strategy, frame, cuts):
    """Eski denetimin kopyası: her kesimde sinyaller ve pozisyonlar ayrı ayrı çalıştırılır."""
    full_entry, full_exit = strategy.signals(frame)
    full_pos = strategy.positions(frame)
    days = set()
    for cut in cuts:
        part = frame.iloc[:cut]
        entry, exit_ = strategy.signals(part)
        pos = strategy.positions(part)
        for new, full in ((entry, full_entry), (exit_, full_exit), (pos, full_pos)):
            if not new.equals(full.iloc[:cut]):
                days.update(part.index[new != full.iloc[:cut]])
    return sorted(days)


@pytest.mark.parametrize("code", [CLEAN, PEEK, WHOLE])
@pytest.mark.parametrize("seed", [0, 1])
def test_found_days_match_the_old_check(code, seed):
    frame = prices(seed)
    cuts = np.unique(np.linspace(int(len(frame) * 0.3), len(frame), 20, dtype=int)).tolist()
    found = lookahead_dates(compile_strategy(code), frame, cuts=cuts)
    assert found == old_lookahead(compile_strategy(code), frame, cuts)
    assert bool(found) == (code != CLEAN)
    # Kendi seçtiği kesimlerle (G-1064 ve G-1091 ek kesimleri dahil) en az aynı günleri bulur
    assert set(found) <= set(lookahead_dates(compile_strategy(code), frame))


def test_positions_from_signals_is_what_positions_returns():
    strategy = compile_strategy(WHOLE)
    frame = prices(3)
    entry, exit_ = strategy.signals(frame)
    pd.testing.assert_series_equal(strategy.positions_from(entry, exit_), strategy.positions(frame))
    assert set(strategy.positions(frame).unique()) <= {0, -1}
