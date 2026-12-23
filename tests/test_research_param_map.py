"""G-844 (Yağız 19.12 "o zaman grafik kısmındakini kaldıralım"): grafik altındaki Tarama sekmesinin sağlamlık haritası
Parametre arama sonuçlarına taşındı; işlemi olmayan (ya da çok az olan) kombinasyon en iyi sayılmaz."""

import pytest

from vela.research.param_map import MIN_TRADES, average_settings, mark_few_trades, param_map


def candidate(hizli, yavas, sharpe, trades=10, error=None):
    result = None if error else {"metrics": {"sharpe": sharpe, "trades": trades}, "benchmark": {"sharpe": 0.4}}
    return {"code_params": {"hizli": hizli, "yavas": yavas, "esik": 1}, "result": result, "error": error}


def grid(no_trade_at=None, error_at=None):
    rows = []
    for i, hizli in enumerate((10, 20, 30)):
        for j, yavas in enumerate((50, 100, 150)):
            sharpe = 1.0 + 0.1 * i + 0.1 * j
            if (hizli, yavas) == no_trade_at:
                rows.append(candidate(hizli, yavas, 8.28, trades=0))
            elif (hizli, yavas) == error_at:
                rows.append(candidate(hizli, yavas, None, error="Hata"))
            else:
                rows.append(candidate(hizli, yavas, sharpe))
    return rows


def test_few_trade_candidates_are_marked():
    rows = [candidate(10, 50, 1.0, trades=0), candidate(10, 100, 1.0, trades=MIN_TRADES - 1),
            candidate(10, 150, 1.0, trades=MIN_TRADES), candidate(20, 50, None, error="Hata")]
    mark_few_trades(rows)
    assert [row["few_trades"] for row in rows] == [True, True, False, False]


def test_map_has_heatmap_of_the_two_moving_params_with_best_and_plateau():
    result = param_map(grid())
    assert result["heatmaps"][0]["x"] == "hizli" and result["heatmaps"][0]["y"] == "yavas"
    assert result["heatmaps"][0]["x_values"] == [10, 20, 30] and result["heatmaps"][0]["y_values"] == [50, 100, 150]
    assert "esik" not in result["best"]["params"]  # sabit parametre eksen olmaz
    assert result["best"]["params"] == {"hizli": 30, "yavas": 150}
    assert result["plateau"]["params"] == {"hizli": 20, "yavas": 100}  # iç kombinasyon: sağlam bölge ortası
    assert result["score"] is not None


def test_no_trade_combo_with_high_sharpe_is_never_the_best():
    """Ekran görüntüsündeki durum: 0 işlemli kombinasyon nakit faiziyle Sharpe 8,28 gösteriyordu."""
    result = param_map(grid(no_trade_at=(10, 50)))
    assert result["best"]["params"] == {"hizli": 30, "yavas": 150}
    cells = result["heatmaps"][0]["sharpe"]
    assert cells[0][0] is None  # haritada değer yok: "işlem yok" yazılır
    assert result["few_trades"] == [{"hizli": 10, "yavas": 50}]


def test_map_is_none_without_moving_params_or_working_combos():
    assert param_map([candidate(10, 50, 1.0)]) is None
    assert param_map([candidate(10, 50, 1.0, trades=0), candidate(20, 50, 1.0, trades=0)]) is None
    assert param_map([]) is None


# --- G-1011: bütün ayarların ortalaması en iyi ayarın yanında ---------------------------------------------------------------


def measured(value, sharpe, total, trades=10, benchmark=0.5):
    return {"code_params": {"n": value}, "error": None,
            "result": {"metrics": {"sharpe": sharpe, "total_return": total, "trades": trades},
                       "benchmark": {"sharpe": 0.4, "total_return": benchmark}}}


def test_average_of_all_settings_next_to_the_best():
    result = average_settings([measured(10, 0.9, 1.0), measured(20, 0.3, 0.2), measured(30, 0.6, 0.6)])
    assert result["count"] == 3 and result["skipped"] == 0
    assert result["best"] == {"params": {"n": 10}, "sharpe": 0.9, "total_return": 1.0}
    assert result["average"]["sharpe"] == pytest.approx(0.6) and result["average"]["total_return"] == pytest.approx(0.6)
    assert result["beat"] == 2  # al-tut'u (0,5) geçen ayar
    assert result["benchmark"] == {"sharpe": 0.4, "total_return": 0.5}


def test_average_leaves_out_few_trade_and_broken_settings():
    rows = [measured(10, 0.9, 1.0), measured(20, 0.3, 0.2), measured(30, 8.28, 0.3, trades=0),
            {"code_params": {"n": 40}, "result": None, "error": "Hata"}, measured(50, None, None)]
    result = average_settings(rows)
    assert result["count"] == 2 and result["skipped"] == 3
    assert result["best"]["params"] == {"n": 10} and result["average"]["sharpe"] == pytest.approx(0.6)


def test_average_needs_at_least_two_working_settings():
    assert average_settings([measured(10, 0.9, 1.0)]) is None
    assert average_settings([]) is None


def test_average_compares_each_setting_with_its_own_benchmark():
    """Bir sembolde hata veren ayarın al-tut'u farklıdır; sonuç ayarların sırasına bağlı olmamalı."""
    rows = [measured(10, 0.9, 1.0, benchmark=2.0), measured(20, 0.3, 0.6), measured(30, 0.6, 0.7)]
    result = average_settings(rows)
    assert result["beat"] == 2 and result["benchmark"]["total_return"] == 0.5 and result["mixed"] is True
    assert average_settings(rows[::-1])["beat"] == 2
    assert average_settings(rows[1:])["mixed"] is False
