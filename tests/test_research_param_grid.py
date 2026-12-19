"""G-829 (Yağız 19.12): parametre arama motoru: kodun `parametreler` değerleri aralıklarla değiştirilir."""

import pytest

from vela.research.param_grid import MAX_COMBOS, code_params, grid_codes, range_values, with_params

CODE = ('# Fikrim: iki ortalama\n'
        '@strateji(ad="Kesişim", parametreler={"hizli": 20, "yavas": 100,  # yorum kalır\n'
        '                                        "esik": 0.5, "tur": "sma"})\n'
        'def k(f, g, p):\n    return g.sma(p.hizli) > g.sma(p.yavas), g.sma(p.hizli) < g.sma(p.yavas)\n')


def test_code_params_reads_only_number_params():
    assert code_params(CODE) == {"hizli": 20, "yavas": 100, "esik": 0.5}
    assert code_params('@strateji(ad="X")\ndef x(f, g, p):\n    return f.close > 0, f.close < 0\n') == {}


def test_with_params_changes_only_the_given_values_and_keeps_comments():
    changed = with_params(CODE, {"hizli": 35, "esik": 0.75})
    assert code_params(changed) == {"hizli": 35, "yavas": 100, "esik": 0.75}
    assert "# yorum kalır" in changed and changed.startswith("# Fikrim: iki ortalama\n")
    assert changed.replace("35", "20").replace("0.75", "0.5") == CODE


def test_range_values_are_inclusive_and_keep_integers():
    assert range_values(10, 50, 10) == [10, 20, 30, 40, 50]
    assert range_values(10, 45, 10) == [10, 20, 30, 40]
    assert range_values(0.1, 0.3, 0.1) == [0.1, 0.2, 0.3]  # kayan nokta birikimi yok
    assert all(isinstance(v, int) for v in range_values(5, 15, 5))
    for bad in ((10, 50, 0), (10, 50, -5), (50, 10, 5)):
        with pytest.raises(ValueError):
            range_values(*bad)


def test_grid_codes_builds_every_combination_in_order():
    codes = grid_codes(CODE, {"hizli": {"start": 10, "stop": 30, "step": 10}, "yavas": {"start": 100, "stop": 200, "step": 100}})
    assert [(code_params(c)["hizli"], code_params(c)["yavas"]) for c in codes] == [
        (10, 100), (10, 200), (20, 100), (20, 200), (30, 100), (30, 200)]


def test_grid_codes_rejects_unknown_names_and_too_many_combinations():
    with pytest.raises(ValueError, match="bilinmeyen"):
        grid_codes(CODE, {"pencere": {"start": 1, "stop": 2, "step": 1}})
    with pytest.raises(ValueError, match="(?i)en az bir"):
        grid_codes(CODE, {})
    with pytest.raises(ValueError, match=str(MAX_COMBOS)):
        grid_codes(CODE, {"hizli": {"start": 1, "stop": 30, "step": 1}, "yavas": {"start": 100, "stop": 190, "step": 10}})


def test_params_with_turkish_names_negative_and_scientific_values():
    """G-830 incelemesi: sekme parametreleri sunucudan okur; Türkçe ad, eksi ve bilimsel yazım da doğru okunur ve yazılır."""
    code = ('# eski: parametreler={"x": 5}\n'
            '@strateji(ad="T", parametreler={"kısa": 20, "eşik": 1e-3, "kayma": -0.5})\n'
            'def t(f, g, p):\n    return f.close > g.sma(p.kısa), f.close < g.sma(p.kısa)\n')
    assert code_params(code) == {"kısa": 20, "eşik": 0.001, "kayma": -0.5}
    changed = with_params(code, {"kısa": 30, "eşik": 0.00002, "kayma": -1.5})
    assert code_params(changed) == {"kısa": 30, "eşik": 0.00002, "kayma": -1.5}
    assert changed.startswith('# eski: parametreler={"x": 5}\n')
