"""G-540, G-2141: çapraz test. Başka sembollerin ortak getirisi şansla açıklanabiliyor mu ve üstünlük yaygın mı?"""

import numpy as np
import pytest

from vela.validation.cross_symbol import beats, pooled, summarize
from vela.validation.luck import annual_edge, timing_returns

WEEKS = 500


def world(seed, edges, similar=0.5, weeks=WEEKS):
    """Sembol başına haftalık kalan getiri (`edges`: yıllık avantaj) ve satırları; `similar`: ortak hareketin payı."""
    rng = np.random.default_rng(10_000_000 + seed)
    noise = np.sqrt(similar) * rng.standard_normal((weeks, 1)) + np.sqrt(1 - similar) * rng.standard_normal((weeks, len(edges)))
    values = 0.015 * noise + np.array(edges) / 52
    return rows_of({f"S{i}": (0, values[:, i]) for i in range(len(edges))})


def rows_of(timings, still=()):
    rows = [{"symbol": name, "sharpe": 1.0, "bench_sharpe": 0.8, "edge": annual_edge(timing), "total_return": 0.3, "bench_total_return": 0.2}
            for name, timing in timings.items()]
    return rows + [{**rows[0], "symbol": name, "edge": 0.0} for name in still], timings


def verdicts(worlds, *args, **options):
    return [summarize(*world(seed, *args, **options))["verdict"] for seed in range(worlds)]


def test_symbols_that_move_together_can_still_spread():
    """Eski hesapta ortalama benzerlik 0,22'yi aşınca 40 sembolün 40'ı yenseydi bile hüküm "yayılıyor" olamıyordu."""
    out = summarize(*world(1, [0.08] * 40))
    assert out["verdict"] == "yayiliyor" and out["chance"] <= 0.05 and out["share"] >= 0.6
    assert out["edge"] == pytest.approx(0.08, abs=0.05) and out["tested"] == 40 and out["beat"] == round(40 * out["share"])


def test_rule_without_an_edge_rarely_spreads():
    assert verdicts(200, [0.0] * 40).count("yayiliyor") <= 14  # en çok %7


def test_an_edge_in_a_few_symbols_does_not_carry_the_whole_list():
    """Dört sembolün çok büyük kazancı ortak getiriyi anlamlı yapar; %60 şartı yine geçirmez."""
    found = [summarize(*world(seed, [0.9] * 4 + [-0.01] * 36, similar=0.0)) for seed in range(20)]
    assert all(out["chance"] <= 0.05 for out in found)
    assert sum(out["verdict"] == "yayiliyor" for out in found) <= 4


def test_rule_that_loses_almost_everywhere_is_behind():
    out = summarize(*world(2, [-0.1] * 20))
    assert out["verdict"] == "geride" and out["share"] < 0.5 and out["edge"] < 0 and out["chance"] > 0.9


def test_ties_are_not_counted_as_losses():
    _, timings = world(2, [-0.3])
    out = summarize(*rows_of(timings, still=[f"E{i}" for i in range(9)]))
    assert out["edge"] < 0 and out["verdict"] == "karisik"


def test_discovery_symbols_are_reported_but_not_counted():
    rows, timings = world(3, [0.5] * 3 + [0.0] * 7, similar=0.0)
    out = summarize(rows, timings, discovery={"S0", "S1", "S2"})
    assert out["tested"] == 7 and out["discovery"] == {"tested": 3, "beat": 3} and out["edge"] < 0.1


def test_few_symbols_give_no_verdict():
    out = summarize(*world(4, [0.2] * 4))
    assert out["verdict"] == "az" and out["tested"] == 4
    assert summarize([], {}) ["verdict"] == "az"


def test_unmeasured_rows_are_skipped():
    rows, timings = world(5, [0.1] * 8)
    short = {**rows[0], "symbol": "KISA", "edge": None}
    out = summarize([*rows, short, {**rows[0], "symbol": "UYESIZ", "sharpe": None}], timings)
    assert out["tested"] == 8 and out["skipped"] == 2


def test_symbols_equal_to_buy_and_hold_count_as_zero():
    """G-1160: al-tut'un aynısı ne yener ne geride kalır; ortak getiriyi de sulandırır."""
    rows, timings = world(6, [0.1] * 10)
    alone, mixed = summarize(rows, timings), summarize(*rows_of(timings, still=[f"E{i}" for i in range(10)]))
    assert mixed["edge"] == pytest.approx(alone["edge"] / 2) and mixed["tested"] == 20 and mixed["share"] <= 0.5
    same = summarize([{**rows[0], "symbol": f"E{i}", "edge": 0.0} for i in range(40)], {})
    assert same["beat"] == 0 and same["verdict"] == "karisik" and same["chance"] is None


def test_old_years_with_few_symbols_weigh_less():
    start, values = pooled([(0, np.ones(4)), (2, np.ones(2)), (7, np.ones(1))], 3)
    assert start == 0 and values[[0, 1, 2, 3, 7]] == pytest.approx([1 / 3, 1 / 3, 2 / 3, 2 / 3, 1 / 3]) and np.isnan(values[4:7]).all()


def test_rounding_noise_does_not_beat():
    assert not beats(0.5 + 1e-15, 0.5) and beats(0.6, 0.5) and not beats(None, 0.5)
    curve = [{"time": week * 604800, "value": 1 + 0.01 * (week % 7)} for week in range(100)]
    assert timing_returns(curve, curve) is None  # al-tut'un aynısı: ölçülecek fark yok
