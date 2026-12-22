"""G-885: şans testi (Romano-Wolf). Avantajsız veride en çok yaklaşık %5 geçirir, gömülü avantajı bulur."""

import numpy as np
import pandas as pd
import pytest

from vela.validation.luck import ALPHA, MIN_WEEKS, WEEK_SECONDS, annual_edge, chance_p_values, timing_returns

WEEKS = 500
FIRST = 1500


def points(returns, first=FIRST):
    levels = np.concatenate([[1.0], np.cumprod(1 + np.asarray(returns))])
    return [{"time": (first + i) * WEEK_SECONDS + 3 * 86400, "value": float(v)} for i, v in enumerate(levels)]


def market_and_trials(rng, families=10, per_family=6, edge=0.0):
    """Piyasa ve birbirine benzeyen denemelerden oluşan aileler; ilk ailenin ilk denemesinde yıllık `edge` avantaj var.

    Denemeler piyasanın bir kısmını taşır (beta 0,2–0,9); kalan oynaklıkları yıllık %10, kalın kuyruklu ve
    oynaklığı zamanla değişen getirilerdir."""
    calm = np.exp(0.5 * np.sin(np.arange(WEEKS) / 25))
    market = 0.002 + 0.02 * calm * rng.standard_t(5, WEEKS) / np.sqrt(5 / 3)
    trials = []
    for family in range(families):
        shared = rng.standard_t(5, WEEKS) / np.sqrt(5 / 3)
        for member in range(per_family):
            own = 0.95 * shared + np.sqrt(1 - 0.95 ** 2) * rng.normal(size=WEEKS)
            alpha = edge / 52 if family == member == 0 else 0.0
            trials.append(alpha + rng.uniform(0.2, 0.9) * market + 0.10 / np.sqrt(52) * calm * own)
    return market, trials


def p_values(market, trials, **options):
    series = [timing_returns(points(trial), points(market)) for trial in trials]
    return chance_p_values(series, **options)


def test_no_edge_passes_at_most_about_five_percent():
    """Söz verilen 1. kontrol: hiçbir denemede avantaj yokken 30 denemeden en az biri ~%5'ten sık geçmez."""
    wrong = sum((p_values(*market_and_trials(np.random.default_rng(seed), per_family=3), n_boot=400) <= ALPHA).any()
                for seed in range(200))
    # %5'lik testte 200 dünyada beklenen 10, standart sapma 3,1; sınır +3 sapma. Sıfır da hatalı olurdu (aşırı katı).
    assert 1 <= wrong <= 19, wrong


def test_uncorrected_test_would_be_fooled():
    """Karşılaştırma: aynı avantajsız veride her denemeyi tek başına ölçmek dünyaların çoğunda yanlış geçirir."""
    fooled = 0
    for seed in range(40):
        market, trials = market_and_trials(np.random.default_rng(seed))
        fooled += any(p_values(market, [trial], n_boot=200)[0] <= ALPHA for trial in trials)
    assert fooled >= 12


def test_planted_edge_is_found():
    """Söz verilen 2. kontrol: yıllık %15 (oynaklık %10) gömülü avantaj, 60 deneme içinde çoğunlukla bulunur.

    Ayrı ölçüm (22.12): 1.000 avantajsız dünyada yanlış geçirme %4,8; 250'şer dünyada bulma oranı yıllık %5 avantajda
    ~%12, %10'da ~%47, %15'te ~%83. Sınır %83'ün 3 standart sapma altı."""
    found = sum(p_values(*market_and_trials(np.random.default_rng(seed), edge=0.15), n_boot=400)[0] <= ALPHA
                for seed in range(60))
    assert found >= 41


def test_copies_of_the_same_trials_do_not_raise_the_bar():
    market, trials = market_and_trials(np.random.default_rng(3), edge=0.1)
    once, five = p_values(market, trials), p_values(market, trials * 5)
    np.testing.assert_allclose(five[:len(trials)], once)


def test_new_independent_trials_raise_the_bar():
    market, trials = market_and_trials(np.random.default_rng(4), families=1, edge=0.08)
    _, more = market_and_trials(np.random.default_rng(5), families=40)
    assert p_values(market, trials + more)[0] > p_values(market, trials)[0]


def test_market_risk_and_interest_are_not_skill():
    """Yarısı hep nakitte duran portföy, faizle birlikte, beceri göstermez: ölçülecek fark kalmaz."""
    market = np.random.default_rng(6).normal(0.003, 0.02, WEEKS)
    interest = np.full(WEEKS, 0.006)  # yıllık ~%36: al-tut'tan çok kazandırır
    half = 0.5 * market + 0.5 * interest
    assert timing_returns(points(half), points(market), points(interest)) is None
    ignored = timing_returns(points(half), points(market))  # faiz hesaba katılmasaydı beceri sanılırdı
    assert ignored is None or annual_edge(ignored) > 0.1


def test_edge_is_measured_above_the_same_market_risk():
    rng = np.random.default_rng(7)
    market = rng.normal(0.002, 0.02, WEEKS)
    noise = rng.normal(0, 0.005, WEEKS)
    noise -= noise.mean()
    timing = timing_returns(points(0.001 + 0.4 * market + noise), points(market))
    assert timing[0] == FIRST + 1 and len(timing[1]) == WEEKS
    assert annual_edge(timing) == pytest.approx(0.052, abs=0.003)


def test_trials_from_different_periods_are_measured_together():
    rng = np.random.default_rng(8)
    old = (1000, (0.004 + rng.normal(0, 0.01, 300)).astype(np.float32))  # güçlü avantaj, eski dönem
    new = (1400, rng.normal(0, 0.01, 200).astype(np.float32))  # hiç çakışmayan dönem
    gap = new[1].copy()
    gap[50:60] = np.nan  # verisi olmayan haftalar
    p = chance_p_values([old, new, (1400, gap)])
    assert p[0] <= ALPHA < p[1] and ALPHA < p[2] <= 1


def test_unmeasurable_series_and_empty_family():
    market = np.random.default_rng(9).normal(0.002, 0.02, WEEKS)
    assert timing_returns(points(market), points(market)) is None  # al-tut'un kendisi
    assert timing_returns(points(np.zeros(WEEKS)), points(market)) is None  # hiç girmeyen
    short = np.random.default_rng(1).normal(0, 0.02, MIN_WEEKS - 1)
    assert timing_returns(points(short), points(market[:MIN_WEEKS - 1])) is None
    assert len(chance_p_values([])) == 0


def test_same_input_gives_the_same_result_and_weekly_points_line_up():
    from vela.research.evaluate import weekly_points

    index = pd.bdate_range("2010-01-04", periods=700)
    curve = weekly_points(pd.Series(np.linspace(1, 2, 700), index=index))
    weeks = [point["time"] // WEEK_SECONDS for point in curve]
    assert np.diff(weeks).tolist() == [1] * (len(weeks) - 1)
    market, trials = market_and_trials(np.random.default_rng(10))
    np.testing.assert_array_equal(p_values(market, trials), p_values(market, trials))
