"""G-829 (Yağız 19.12): parametre arama motoru: kodun `parametreler` değerleri aralıklarla değiştirilir."""

import pytest

from vela.research.param_grid import (
    BASE_SECONDS, MAX_COMBOS, MAX_VALUES, SYMBOL_SECONDS, code_params, estimate_rates, grid_codes, oner_adim, range_values, with_params)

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
        grid_codes(CODE, {"hizli": {"start": 1, "stop": 101, "step": 1}, "yavas": {"start": 1, "stop": 50, "step": 1}})


def test_params_with_turkish_names_negative_and_scientific_values():
    """G-830 incelemesi: sekme parametreleri sunucudan okur; Türkçe ad, eksi ve bilimsel yazım da doğru okunur ve yazılır."""
    code = ('# eski: parametreler={"x": 5}\n'
            '@strateji(ad="T", parametreler={"kısa": 20, "eşik": 1e-3, "kayma": -0.5})\n'
            'def t(f, g, p):\n    return f.close > g.sma(p.kısa), f.close < g.sma(p.kısa)\n')
    assert code_params(code) == {"kısa": 20, "eşik": 0.001, "kayma": -0.5}
    changed = with_params(code, {"kısa": 30, "eşik": 0.00002, "kayma": -1.5})
    assert code_params(changed) == {"kısa": 30, "eşik": 0.00002, "kayma": -1.5}
    assert changed.startswith('# eski: parametreler={"x": 5}\n')


# --- G-906: yüksek sınırlar ve süre tahmini --------------------------------------------------------------------------

def test_limits_accept_200_values_and_5000_combinations_and_reject_one_more():
    assert (MAX_VALUES, MAX_COMBOS) == (200, 5000)
    assert len(range_values(1, 200, 1)) == 200
    with pytest.raises(ValueError, match="200 değer.*201 çıktı"):
        range_values(1, 201, 1)
    codes = grid_codes(CODE, {"hizli": {"start": 1, "stop": 100, "step": 1}, "yavas": {"start": 1, "stop": 50, "step": 1}})
    assert len(codes) == len(set(codes)) == 5000
    # 5.001 = 3 × 1.667 (1.667 asal): 200 değer sınırıyla kurulamaz; kurulabilen en küçük aşım 5.002 = 41 × 61 × 2
    three = CODE.replace('"esik": 0.5', '"esik": 1')
    with pytest.raises(ValueError, match="5000 kombinasyon.*5002 çıktı"):
        grid_codes(three, {"hizli": {"start": 1, "stop": 41, "step": 1}, "yavas": {"start": 1, "stop": 61, "step": 1},
                           "esik": {"start": 1, "stop": 2, "step": 1}})


def test_estimate_uses_the_measured_constants_until_this_computer_has_a_search():
    assert estimate_rates(None) == {"base_seconds": BASE_SECONDS, "symbol_seconds": SYMBOL_SECONDS}
    # Bu bilgisayarda 10 sembollü son arama kombinasyon başına ölçümün 3 katı sürdüyse iki pay da 3 katına çıkar.
    expected = BASE_SECONDS + 10 * SYMBOL_SECONDS
    slow = estimate_rates({"seconds": 3 * expected, "symbols": 10})
    assert slow["base_seconds"] == pytest.approx(3 * BASE_SECONDS)
    assert slow["symbol_seconds"] == pytest.approx(3 * SYMBOL_SECONDS)


# --- G-904: sınırı aşan aralığa adım önerisi -----------------------------------------------------------------------------

def total_of(ranges, steps):
    total = 1
    for name, spec in ranges.items():
        total *= len(range_values(spec["start"], spec["stop"], steps[name]))
    return total


def test_suggested_step_is_the_smallest_that_fits_one_parameter():
    assert oner_adim({"hizli": {"start": 10, "stop": 1000, "step": 1}}) == {"hizli": 5}  # 991 değer → 199
    # Sınırı aşmayan parametrenin adımı değişmez.
    ranges = {"hizli": {"start": 1, "stop": MAX_VALUES + 1, "step": 1}, "yavas": {"start": 10, "stop": 30, "step": 10}}
    assert oner_adim(ranges) == {"hizli": 2, "yavas": 10}
    fine = {"n": {"start": 0.1, "stop": 0.5, "step": 0.1}}
    assert oner_adim(fine) == {"n": 0.1}


def test_suggested_steps_share_the_total_limit_and_no_smaller_step_fits():
    ranges = {name: {"start": 1, "stop": 400, "step": 1} for name in ("a", "b", "c")}
    steps = oner_adim(ranges)
    assert total_of(ranges, steps) <= MAX_COMBOS
    counts = [len(range_values(1, 400, step)) for step in steps.values()]
    assert max(counts) - min(counts) <= 2  # dengeli: bir parametre tek başına seyreltilmez
    for name in ranges:
        assert total_of(ranges, {**steps, name: steps[name] - 1}) > MAX_COMBOS, name
    mixed = {"a": {"start": 0, "stop": 1, "step": 0.001}, "b": {"start": -500, "stop": 500, "step": 1},
             "c": {"start": 1, "stop": 3, "step": 1}}
    steps = oner_adim(mixed)
    assert total_of(mixed, steps) <= MAX_COMBOS and steps["c"] == 1


def test_suggestion_refuses_an_invalid_range():
    with pytest.raises(ValueError, match="n: Adım"):
        oner_adim({"n": {"start": 1, "stop": 5, "step": 0}})


@pytest.mark.parametrize("mark", ["\x0c", "\u2028", "\x85", "\x1c"])
def test_unusual_characters_in_a_line_do_not_shift_the_value(mark):  # G-1405
    code = f"# not{mark}devamı\n" + CODE.replace("# yorum kalır", f"# yorum{mark}kalır")
    changed = with_params(code, {"hizli": 35, "yavas": 90})
    assert changed == code.replace('"hizli": 20', '"hizli": 35').replace('"yavas": 100', '"yavas": 90')


def test_windows_and_old_mac_line_ends():  # G-1405
    for end in ("\r\n", "\r"):
        code = CODE.replace("\n", end)
        assert with_params(code, {"yavas": 90}) == code.replace('"yavas": 100', '"yavas": 90')


def test_whole_values_of_a_fractional_step_are_written_as_integers():  # G-1405
    values = range_values(10, 11, 0.5)
    assert values == [10, 10.5, 11] and [type(v) for v in values] == [int, float, int]


@pytest.mark.parametrize("line", ["g.sma(20.5)", "g.rsi(14.5)", "f.close.rolling(20.5).mean()", "f.close.shift(1.5)", "f.close.rolling(-5).mean()"])
def test_unusable_window_gives_a_clear_message(line):  # G-1405
    from tests.test_sandbox import sample_prices
    from vela.strategies.python_strategy import compile_strategy
    strategy = compile_strategy(f"@strateji(ad='K')\ndef k(f, g, p):\n    x = {line}\n    return x > 1, x < 1")
    with pytest.raises(ValueError, match="tam sayı isteyen yere kesirli .*eksi ya da metin"):
        strategy.positions(sample_prices())
