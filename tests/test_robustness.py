"""G-138: parametre sağlamlık haritası (`vela.validation.robustness`).

Aşırı uyumun en net belirtisi: en iyi ayar tek bir sivri tepe, bir adım yanındaki ayarlar çalışmıyor.
Skor, en iyinin komşularının en iyinin Sharpe'ını ne kadar koruduğudur.
"""

import pytest

from vela.validation.robustness import robustness_map


def combos_from(grid, sharpe_of):
    """Izgaranın bütün kombinasyonları; sharpe_of(params) None dönerse kombinasyon hata vermiş sayılır."""
    import itertools
    names = list(grid)
    out = []
    for values in itertools.product(*grid.values()):
        params = dict(zip(names, values))
        value = sharpe_of(params)
        out.append({"params": params, "error": "hata"} if value is None else {"params": params, "sharpe": value})
    return out


# --- skor ---------------------------------------------------------------------------------------------

def test_sharp_peak_is_fragile_and_plateau_is_robust():
    grid = {"n": [10, 20, 30]}
    peak = robustness_map(combos_from(grid, lambda p: {10: 0.2, 20: 1.0, 30: 0.2}[p["n"]]), grid)
    assert peak["score"] == 20 and peak["label"] == "kırılgan"
    assert peak["best"]["params"] == {"n": 20} and peak["best"]["neighbors"] == 2
    assert peak["best"]["neighbor_mean"] == pytest.approx(0.2)
    assert peak["best"]["neighbor_min"] == pytest.approx(0.2)

    flat = robustness_map(combos_from(grid, lambda p: {10: 0.9, 20: 1.0, 30: 0.9}[p["n"]]), grid)
    assert flat["score"] == 90 and flat["label"] == "sağlam"


def test_label_thresholds():
    grid = {"n": [1, 2, 3]}
    middle = robustness_map(combos_from(grid, lambda p: {1: 0.5, 2: 1.0, 3: 0.5}[p["n"]]), grid)
    assert middle["score"] == 50 and middle["label"] == "orta"
    edge = robustness_map(combos_from(grid, lambda p: {1: 0.7, 2: 1.0, 3: 0.7}[p["n"]]), grid)
    assert edge["score"] == 70 and edge["label"] == "sağlam"
    # eşiğin hemen altı üst etikete yuvarlanmaz
    under = robustness_map(combos_from(grid, lambda p: {1: 0.6999, 2: 1.0, 3: 0.6999}[p["n"]]), grid)
    assert under["score"] == 69 and under["label"] == "orta"
    low = robustness_map(combos_from(grid, lambda p: {1: 0.39, 2: 1.0, 3: 0.39}[p["n"]]), grid)
    assert low["score"] == 39 and low["label"] == "kırılgan"


def test_retention_is_clipped_between_zero_and_one():
    grid = {"n": [1, 2, 3]}
    # negatif komşu 0 sayılır (en iyinin altına iner), daha iyi komşu olamaz ama eşit komşu 1
    result = robustness_map(combos_from(grid, lambda p: {1: -0.5, 2: 1.0, 3: 1.0}[p["n"]]), grid)
    # en iyi: n=2 (eşitlikte ilk). Komşular n=1 (0) ve n=3 (1) → %50
    assert result["best"]["params"] == {"n": 2}
    assert result["score"] == 50


def test_neighbors_are_one_step_in_every_parameter_and_follow_value_order():
    # değerler sırasız yazılsa da komşuluk sayı sırasına göre: 5, 10, 20 → 5'in komşusu 10
    grid = {"a": [20, 5, 10], "b": [1, 2, 3]}
    best = {"a": 5, "b": 1}
    result = robustness_map(combos_from(grid, lambda p: 2.0 if p == best else 1.0), grid)
    assert result["best"]["params"] == best
    assert result["best"]["neighbors"] == 3  # (10,1), (5,2), (10,2); köşe
    assert result["score"] == 50
    center = {"a": 10, "b": 2}
    inner = robustness_map(combos_from(grid, lambda p: 2.0 if p == center else 1.0), grid)
    assert inner["best"]["neighbors"] == 8


def test_failed_neighbor_counts_as_zero_and_non_positive_best_scores_zero():
    grid = {"n": [1, 2, 3]}
    broken = robustness_map(combos_from(grid, lambda p: {1: None, 2: 1.0, 3: 1.0}[p["n"]]), grid)
    assert broken["best"]["neighbors"] == 2 and broken["score"] == 50
    losing = robustness_map(combos_from(grid, lambda p: {1: -0.3, 2: -0.1, 3: -0.2}[p["n"]]), grid)
    assert losing["score"] == 0 and losing["label"] == "kırılgan"


def test_no_neighbors_gives_no_score():
    grid = {"n": [20]}
    result = robustness_map(combos_from(grid, lambda p: 1.0), grid)
    assert result["score"] is None and result["label"] is None
    assert result["best"]["neighbors"] == 0


def test_skipped_combinations_are_not_neighbors():
    # ızgarada olup sonuç listesinde olmayan kombinasyon (ör. hızlı ≥ yavaş atlandı) komşu sayılmaz
    grid = {"n": [1, 2, 3]}
    combos = [c for c in combos_from(grid, lambda p: 1.0) if c["params"]["n"] != 3]
    result = robustness_map(combos, grid)
    assert result["best"]["neighbors"] == 1 and result["score"] == 100


def test_shares_of_positive_and_benchmark_beating_combinations():
    grid = {"n": [1, 2, 3, 4]}
    result = robustness_map(combos_from(grid, lambda p: {1: -0.1, 2: 0.3, 3: 0.6, 4: None}[p["n"]]), grid,
                            benchmark_sharpe=0.4)
    assert result["positive_share"] == pytest.approx(2 / 3)  # hata veren paydada yok
    assert result["beat_share"] == pytest.approx(1 / 3)


# --- sağlam bölge -------------------------------------------------------------------------------------

def test_plateau_prefers_a_broad_hill_over_a_lonely_peak():
    grid = {"n": [1, 2, 3, 4, 5, 6, 7]}
    values = {1: 0.0, 2: 1.5, 3: 0.0, 4: 0.0, 5: 0.9, 6: 1.0, 7: 0.9}
    result = robustness_map(combos_from(grid, lambda p: values[p["n"]]), grid)
    assert result["best"]["params"] == {"n": 2}
    assert result["plateau"]["params"] == {"n": 6}
    assert result["plateau"]["neighborhood_mean"] == pytest.approx((0.9 + 1.0 + 0.9) / 3)
    assert result["plateau"]["sharpe"] == pytest.approx(1.0)


def test_plateau_prefers_the_inside_of_the_grid_and_flags_an_edge_best():
    # n=7 kenarda: öte tarafı denenmedi; ortalaması (1,0+0,9)/2 daha yüksek olsa da içerideki n=6 seçilir
    grid = {"n": [1, 2, 3, 4, 5, 6, 7]}
    values = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.9, 6: 0.95, 7: 1.0}
    result = robustness_map(combos_from(grid, lambda p: values[p["n"]]), grid)
    assert result["best"]["params"] == {"n": 7} and result["best"]["edge"] is True
    assert result["plateau"]["params"] == {"n": 6}
    inside = robustness_map(combos_from(grid, lambda p: 1.0 if p["n"] == 4 else 0.5), grid)
    assert inside["best"]["edge"] is False
    # iki değerli eksende iç yok: bütün kombinasyonlar aday
    two = robustness_map(combos_from({"n": [1, 2]}, lambda p: p["n"] * 1.0), {"n": [1, 2]})
    assert two["plateau"]["params"] == {"n": 2}


def test_plateau_skips_cells_next_to_skipped_combinations():
    # (2,2) içeride ama komşusu (3,1) atlanmış (ör. hızlı ≥ yavaş): öte tarafı bilinmiyor, aday değil
    grid = {"a": [1, 2, 3, 4], "b": [1, 2, 3, 4]}
    values = lambda p: 2.0 if p == {"a": 2, "b": 2} else (1.0 if p["b"] >= 3 else 0.0)  # noqa: E731
    combos = [c for c in combos_from(grid, values) if c["params"] != {"a": 3, "b": 1}]
    result = robustness_map(combos, grid)
    assert result["plateau"]["params"] != {"a": 2, "b": 2}


# --- ısı haritası -------------------------------------------------------------------------------------

def test_heatmap_for_every_pair_with_other_parameters_fixed_at_best():
    grid = {"a": [1, 2], "b": [10, 20, 30], "c": [5, 6]}
    best = {"a": 2, "b": 20, "c": 6}
    sharpe_of = lambda p: None if p == {"a": 1, "b": 30, "c": 6} else (3.0 if p == best else p["a"] + p["b"] / 100)  # noqa: E731
    result = robustness_map(combos_from(grid, sharpe_of), grid)
    pairs = [(m["x"], m["y"]) for m in result["heatmaps"]]
    assert pairs == [("a", "b"), ("a", "c"), ("b", "c")]
    ab = result["heatmaps"][0]
    assert ab["x_values"] == [1, 2] and ab["y_values"] == [10, 20, 30]
    assert ab["fixed"] == {"c": 6}
    # satırlar y, sütunlar x
    assert ab["sharpe"][1][1] == 3.0
    assert ab["sharpe"][0][0] == pytest.approx(1.1)
    assert ab["sharpe"][2][0] is None  # hata veren hücre boş


def test_single_parameter_heatmap_is_one_row():
    grid = {"n": [30, 10, 20]}
    result = robustness_map(combos_from(grid, lambda p: p["n"] / 10), grid)
    [heat] = result["heatmaps"]
    assert heat["x"] == "n" and heat["y"] is None
    assert heat["x_values"] == [10, 20, 30] and heat["sharpe"] == [[1.0, 2.0, 3.0]]


def test_parameters_with_one_value_are_not_axes():
    grid = {"n": [10, 20], "k": [2.0]}
    result = robustness_map(combos_from(grid, lambda p: p["n"] / 10), grid)
    assert [(m["x"], m["y"]) for m in result["heatmaps"]] == [("n", None)]
    assert result["heatmaps"][0]["fixed"] == {"k": 2.0}


def test_no_working_combination_returns_none():
    grid = {"n": [1, 2]}
    assert robustness_map(combos_from(grid, lambda p: None), grid) is None

