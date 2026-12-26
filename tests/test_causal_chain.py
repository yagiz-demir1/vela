"""G-141: nedensellik zinciri (2–5 adım) ve üç okuma: adım adım, çarpım (Markov), doğrudan gözlenen yol."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import chain, step


def _panel(n=3000, seed=0, link=0.0, extra_link=0.0):
    """Üç sembol: B'nin ertesi günkü yönü A'nın bugünkü yönüne, C'ninki B'ninkine `link` ile bağlı.

    Bağ sadece yöne (işarete) bağlıdır, büyüklüğe değil: böylece "A çok düştü, B düştü" sonrası C'nin olasılığı
    "B düştü" sonrasıyla aynıdır (gerçek Markov zinciri). `extra_link`: C'nin A'ya iki gün sonra B'den geçmeyen
    ek bağı (Markov varsayımını bozar).
    """
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2005-01-03", periods=n)
    ra = rng.normal(0, 0.01, n)
    rb = rng.normal(0, 0.01, n)
    rc = rng.normal(0, 0.01, n)
    rb[1:] += link * 0.01 * np.sign(ra[:-1])
    rc[1:] += link * 0.01 * np.sign(rb[:-1])
    rc[2:] += extra_link * 0.01 * np.sign(ra[:-2])
    frame = pd.DataFrame({"close:A": 100 * np.cumprod(1 + ra), "close:V": 100 * np.cumprod(1 + rb),
                          "close:C": 100 * np.cumprod(1 + rc)}, index=days)
    frame["faiz:F"] = np.cumsum(rng.normal(0, 0.05, n)) + 10
    return frame


def _spec(steps=None, **cause):
    return {"cause": {"column": "close:A", "direction": "down", "quantile": 0.1, **cause},
            "steps": steps or [{"column": "close:V", "direction": "down", "lag": [1, 1]},
                               {"column": "close:C", "direction": "down", "lag": [1, 1]}]}


def test_chain_needs_two_to_five_steps():
    panel = _panel()
    with pytest.raises(ValueError):
        chain.run_chain(panel, _spec(steps=[{"column": "close:V", "direction": "down", "lag": [1, 1]}]))
    six = [{"column": "close:V", "direction": "down", "lag": [1, 1]}] * 6
    with pytest.raises(ValueError):
        chain.run_chain(panel, _spec(steps=six))


def test_move_event_is_shifted_outcome_without_lookahead():
    """Ara düğümün olayı: önceki adımın sonucu, pencere bittiği güne taşınmış (o gün bilinen veriyle)."""
    panel = _panel()
    move = chain.move_event(panel, "close:V", direction="down", lag=(1, 2))
    out = step.outcome(panel, "V", lag=(1, 2), direction="down")
    day = panel.index[500]
    assert move[panel.index[502]] == out[day]
    cut = panel.index[1000]
    changed = panel.copy()
    changed.loc[changed.index > cut, "close:V"] *= 2.0
    pd.testing.assert_series_equal(move.loc[:cut], chain.move_event(changed, "close:V", direction="down", lag=(1, 2)).loc[:cut])


def test_three_readings_agree_on_a_true_markov_chain():
    panel = _panel(link=0.9, seed=1)
    res = chain.run_chain(panel, _spec())
    assert len(res["steps"]) == 2
    for item in res["steps"]:
        assert item["p_cond"] > item["base_rate"] + 0.1
        assert item["p_value"] < 0.01
    markov = res["markov"]["p_chain"]
    direct = res["direct"]["p_chain"]
    assert markov == pytest.approx(res["steps"][0]["p_cond"] * res["steps"][1]["p_cond"])
    assert abs(markov - direct) < 0.12
    assert res["direct"]["n"] >= 30
    assert res["suspicious"] is False


def test_direct_reading_conditions_on_the_whole_path():
    """Doğrudan okuma: A olduktan sonra B gerçekten düştüğünde C'nin düşme olasılığı, kaç olayın yola devam ettiği."""
    panel = _panel(link=0.9, seed=1)
    res = chain.run_chain(panel, _spec())
    survivors = res["direct"]["survivors"]
    assert len(survivors) == 3  # X, X∧B, X∧B∧C
    assert survivors[0] >= survivors[1] >= survivors[2] > 0
    assert survivors[0] == res["direct"]["n"] and survivors[2] == res["direct"]["hits"]
    assert survivors[1] == res["direct"]["n_last"]
    assert res["direct"]["p_last"] == pytest.approx(survivors[2] / survivors[1])
    assert 0.0 <= res["direct"]["p_last"] <= 1.0
    assert res["direct"]["ci"][0] <= res["direct"]["p_chain"] <= res["direct"]["ci"][1]


def test_markov_and_direct_disagree_when_a_shortcut_exists():
    """A'nın C'ye B'den geçmeyen ek etkisi: çarpım doğrudan gözlemden düşük kalır, zincir şüpheli olur."""
    panel = _panel(link=0.6, extra_link=1.5, seed=3)
    res = chain.run_chain(panel, _spec())
    assert res["direct"]["p_chain"] > res["markov"]["p_chain"] + 0.1
    assert res["suspicious"] is True


def test_no_link_chain_is_flagged_as_chance():
    panel = _panel(link=0.0, seed=4)
    res = chain.run_chain(panel, _spec())
    assert res["direct"]["p_value"] > 0.05


def test_small_sample_is_flagged_per_reading():
    panel = _panel(n=700, link=0.9, seed=5)
    res = chain.run_chain(panel, _spec(steps=[{"column": "close:V", "direction": "down", "lag": [1, 5]},
                                              {"column": "close:C", "direction": "down", "lag": [1, 5]}]))
    assert res["direct"]["yetersiz"] is True
    assert res["yetersiz"] is True


def test_funnel_is_counted_on_the_same_events_when_a_window_end_is_a_holiday():
    panel = _panel(link=0.9, seed=1)
    panel.loc[panel.index[400:1200:7], "close:C"] = np.nan  # C'de tatiller: yolun son penceresi ölçülemez
    res = chain.run_chain(panel, _spec())
    survivors = res["direct"]["survivors"]
    assert survivors[0] == res["direct"]["n"] and survivors[-1] == res["direct"]["hits"]


def test_market_adjustment_is_refused_for_external_series():
    with pytest.raises(ValueError):
        step.outcome(_panel(), "faiz:F", lag=(1, 1), market="A")


def test_missing_lag_uses_default_and_bad_lag_is_a_clear_error():
    panel = _panel(link=0.9, seed=1)
    res = chain.run_chain(panel, _spec(steps=[{"column": "close:V", "direction": "down", "lag": None},
                                              {"column": "close:C", "direction": "down"}]))
    assert res["steps"][0]["lag"] == [1, 1]
    with pytest.raises(ValueError):
        chain.run_chain(panel, _spec(steps=[{"column": "close:V", "direction": "down", "lag": [1]},
                                            {"column": "close:C", "direction": "down"}]))


def test_external_series_can_be_a_node():
    """Dış seri (faiz) düğüm olabilir: değişimi getiri yerine fark olarak ölçülür."""
    panel = _panel()
    out = chain.move_event(panel, "faiz:F", direction="up", lag=(1, 1))
    series = panel["faiz:F"]
    day = panel.index[300]
    assert bool(out[day]) == bool(series[day] - series[panel.index[299]] > 0)


def test_lags_add_up_along_the_path():
    panel = _panel(link=0.9, seed=1)
    res = chain.run_chain(panel, _spec(steps=[{"column": "close:V", "direction": "down", "lag": [1, 2]},
                                              {"column": "close:C", "direction": "down", "lag": [1, 3]}]))
    assert res["direct"]["span"] == 5
    assert res["steps"][1]["offset"] == 2


def test_result_keeps_the_spec_and_the_warning():
    res = chain.run_chain(_panel(link=0.9, seed=1), _spec())
    assert res["spec"]["steps"][0]["column"] == "close:V"
    assert "nedensellik" in res["note"].lower()


def test_geopolitical_cause_counts_from_the_day_the_newspaper_appears():
    """G-480: tabloda GPR'nin D günü ertesi günün gazetesinden gelir (olay günü hizası, `data.gpr`). Zincirde neden
    "o gün bilinen değer" olmalı: olay bir iş günü sonraya kayar, sonuç gazete gününün kapanışından ölçülür."""
    days = pd.bdate_range("2010-01-01", periods=600)
    rng = np.random.default_rng(3)
    panel = pd.DataFrame({"jeopolitik:gpr": 100 + rng.normal(0, 5, 600).cumsum() * 0.1,
                          "close:BZ=F": 100 * np.cumprod(1 + rng.normal(0, 0.02, 600))}, index=days)
    cause = {"column": "jeopolitik:gpr", "direction": "up", "quantile": 0.1, "window": 252}
    raw = step.event(panel, "jeopolitik:gpr", direction="up", quantile=0.1, window=252)
    shifted = chain._cause_event(panel, cause)
    assert raw.sum() > 10
    pd.testing.assert_series_equal(shifted, raw.shift(1), check_names=False)
    price = {"column": "close:BZ=F", "direction": "up", "quantile": 0.1, "window": 252}
    pd.testing.assert_series_equal(chain._cause_event(panel, price),
                                   step.event(panel, "close:BZ=F", direction="up", quantile=0.1, window=252),
                                   check_names=False)  # diğer seriler değişmez
