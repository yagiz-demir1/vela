"""G-540: çapraz test (bir stratejinin başka sembollerde al-tut'u yenip yenmediği; şans ve benzerlik düzeltmesiyle)."""

import numpy as np
import pandas as pd
import pytest

from vela.validation.cross_symbol import approximate_tail, binomial_tail, effective_count, summarize


def rows_from(pairs):
    """(strateji Sharpe, al-tut Sharpe) çiftlerinden toplu test satırları; getiri farkı Sharpe farkıyla aynı işaretli."""
    return [{"symbol": f"S{i}", "sharpe": s, "bench_sharpe": b, "total_return": s / 10, "bench_total_return": b / 10,
             "beat": s > b} for i, (s, b) in enumerate(pairs)]


def independent_excess(n, days=500, seed=1):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2018-01-01", periods=days)
    return pd.DataFrame(rng.normal(0, 0.01, (days, n)), index=index, columns=[f"S{i}" for i in range(n)])


def test_binomial_tail_matches_exact_values():
    assert binomial_tail(10, 10) == pytest.approx(1 / 1024)
    assert binomial_tail(0, 10, upper=False) == pytest.approx(1 / 1024)
    assert binomial_tail(5, 10) == pytest.approx(sum(__import__("math").comb(10, k) for k in range(5, 11)) / 1024)
    assert binomial_tail(0, 0) == 1.0


def test_effective_count_shrinks_with_similarity():
    free = independent_excess(20)
    n_free, rho_free = effective_count(free)
    assert abs(rho_free) < 0.05 and n_free == pytest.approx(20, rel=0.1)

    common = np.random.default_rng(7).normal(0, 0.01, (500, 1))
    similar = free * 0.3 + common  # ortak hareket baskın: semboller birbirine çok benzer
    n_similar, rho_similar = effective_count(similar)
    assert rho_similar > 0.8
    assert n_similar < 2  # yirmi sembol, yaklaşık bir-iki bağımsız deneme gibi
    assert n_similar == pytest.approx(20 / (1 + 19 * rho_similar))


def test_summary_counts_beats_and_median_excess():
    rows = rows_from([(1.0, 0.5)] * 14 + [(0.2, 0.6)] * 6)
    out = summarize(rows, independent_excess(20))
    assert out["tested"] == 20 and out["beat"] == 14 and out["beat_return"] == 14
    assert out["share"] == pytest.approx(0.7)
    assert out["median_excess_return"] == pytest.approx(0.05)  # 14 × +0,05 ve 6 × -0,04: ortanca +0,05
    assert out["chance_plain"] == pytest.approx(binomial_tail(14, 20))
    n_eff = out["effective_n"]
    assert n_eff == pytest.approx(20, rel=0.1)
    assert out["chance"] == pytest.approx(approximate_tail(0.7 * n_eff, n_eff))
    assert out["tested_return"] == 20


def test_similar_symbols_make_the_same_share_weaker_evidence():
    rows = rows_from([(1.0, 0.5)] * 16 + [(0.2, 0.6)] * 4)
    free = summarize(rows, independent_excess(20))
    common = np.random.default_rng(7).normal(0, 0.01, (500, 1))
    tied = summarize(rows, independent_excess(20) * 0.3 + common)
    assert free["chance"] < 0.05 and free["verdict"] == "yayiliyor"
    assert tied["chance"] > 0.05 and tied["verdict"] == "karisik"  # aynı oran, ama aslında tek bir bahis gibi


def test_verdict_when_strategy_mostly_trails_buy_and_hold():
    rows = rows_from([(0.2, 0.6)] * 17 + [(1.0, 0.5)] * 3)
    out = summarize(rows, independent_excess(20))
    assert out["verdict"] == "geride" and out["chance"] < 0.05


def test_discovery_symbols_are_reported_but_not_counted():
    rows = rows_from([(1.0, 0.5)] * 6 + [(0.2, 0.6)] * 4)
    out = summarize(rows, independent_excess(10), discovery={"S0", "S1", "S2"})
    assert out["tested"] == 7 and out["beat"] == 3
    assert out["discovery"] == {"tested": 3, "beat": 3}


def test_few_symbols_give_no_verdict():
    out = summarize(rows_from([(1.0, 0.5)] * 4), independent_excess(4))
    assert out["verdict"] == "az"


def test_missing_sharpe_rows_are_skipped():
    rows = rows_from([(1.0, 0.5)] * 8) + [{"symbol": "X", "sharpe": None, "bench_sharpe": 0.4, "total_return": None,
                                           "bench_total_return": 0.1, "beat": False}]
    out = summarize(rows, independent_excess(8))
    assert out["tested"] == 8 and out["skipped"] == 1


def test_normal_tail_is_close_to_exact_and_smooth():
    assert approximate_tail(14, 20) == pytest.approx(binomial_tail(14, 20), abs=0.01)
    assert approximate_tail(3, 20, upper=False) == pytest.approx(binomial_tail(3, 20, upper=False), abs=0.01)
    # Etkin sayı biraz değişince olasılık sıçramaz (yuvarlama yok).
    assert abs(approximate_tail(0.75 * 2.4, 2.4) - approximate_tail(0.75 * 2.6, 2.6)) < 0.05


def test_short_histories_do_not_shrink_the_count():
    """ρ uzun geçmişli sembollerden ölçülür; 30 sembolün 27'si kısa geçmişli diye sayı 3'e inmez."""
    excess = independent_excess(30)
    excess.iloc[:-40, 3:] = np.nan  # 27 sembolün sadece son 40 günü var
    effective, rho = effective_count(excess)
    assert rho is not None and effective == pytest.approx(30 / (1 + 29 * max(rho, 0.0)))
    assert effective > 10  # eskiden uzun geçmişli 3 sütuna inerdi


def test_equal_rows_are_neither_wins_nor_losses():
    """G-1160: strateji al-tut'la aynıysa hüküm "geride" olamaz; eşitlikler yarı yarıya sayılır."""
    same = summarize(rows_from([(0.5, 0.5)] * 40), independent_excess(40) * 0)
    assert same["beat"] == 0 and same["tied"] == 40 and same["verdict"] == "karisik"
    # Yuvarlama artığı (1e-15) yenme değildir
    noise = summarize(rows_from([(0.5 + 1e-15, 0.5)] * 40), independent_excess(40))
    assert noise["beat"] == 0 and noise["tied"] == 40 and noise["verdict"] == "karisik"
    # Eşitlikler gerçek farkı gizlemez, ama kanıt da sayılmaz
    mixed = summarize(rows_from([(0.5, 0.5)] * 5 + [(0.2, 0.6)] * 35), independent_excess(40))
    assert mixed["tied"] == 5 and mixed["verdict"] == "geride"
