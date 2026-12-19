"""G-844 (Yağız 19.12 "o zaman grafik kısmındakini kaldıralım"): grafik altındaki Tarama sekmesinin sağlamlık haritası
Parametre arama sonuçlarına taşındı; işlemi olmayan (ya da çok az olan) kombinasyon en iyi sayılmaz."""

from vela.research.param_map import MIN_TRADES, mark_few_trades, param_map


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
