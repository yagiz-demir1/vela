"""G-2022: strateji testinin puanı (0–100): sabit kurallar, tavanlar, koşmayan adım 0."""

import pytest

from vela.research.exam_score import score

RESULT = {"metrics": {"max_drawdown": -0.2}, "benchmark": {"max_drawdown": -0.4}, "cost": {"excess_at_double": 0.1},
          "without_best": {"total_return": 0.3}}


def steps(p=0.005, cross="yayiliyor", share=0.75, param="gecti", final="gecti", lookahead=()):
    chance = p is not None and p <= 0.05 and not lookahead
    return {"sans": {"status": "gecti" if chance else "kaldi", "p": p, "lookahead": list(lookahead)},
            "parametre": {"status": param},
            "capraz": {"status": {"yayiliyor": "gecti", "az": "yok"}.get(cross, "kaldi"), "summary": {"verdict": cross, "share": share}},
            "final": {"status": final}}


def points(result):
    return {part["key"]: part["points"] for part in result["parts"]}


def test_everything_passed_is_a_hundred_and_the_parts_add_up():
    result = score(steps(), RESULT)
    assert result["total"] == result["raw"] == 100 and result["cap"] is None
    assert [(part["key"], part["max"]) for part in result["parts"]] == [
        ("sans", 25), ("capraz", 25), ("parametre", 15), ("final", 25), ("risk", 10)]
    assert score(steps(), RESULT) == result  # aynı sonuç hep aynı puan


@pytest.mark.parametrize("p, expected", [(0.01, 25), (0.011, 20), (0.05, 20), (0.051, 0), (0.2, 0), (None, 0)])
def test_chance_points(p, expected):
    assert points(score(steps(p=p), RESULT))["sans"] == expected


@pytest.mark.parametrize("cross, share, expected", [
    ("yayiliyor", 0.5, 15), ("yayiliyor", 131 / 201, 21), ("yayiliyor", 0.9, 25), ("karisik", 0.6, 5), ("geride", 0.2, 0), ("az", None, 0)])
def test_cross_points(cross, share, expected):
    assert points(score(steps(cross=cross, share=share), RESULT))["capraz"] == expected


def test_half_points_and_steps_that_did_not_run():
    half = points(score(steps(param="orta", final="orta"), RESULT))
    assert (half["parametre"], half["final"]) == (8, 12)
    none = points(score(steps(param="yok", final="acilmadi"), RESULT))
    assert (none["parametre"], none["final"]) == (0, 0)
    failed = {**steps(), "capraz": {"status": "yok", "error": "veri yok"}}
    assert points(score(failed, RESULT))["capraz"] == 0


def test_score_is_provisional_while_a_step_can_still_be_measured():
    assert score(steps(final="kaldi"), RESULT)["provisional"] is False
    assert score(steps(param="yok"), RESULT)["provisional"] is False  # sayı ayarı yok: hiç ölçülmeyecek
    assert score(steps(cross="az", final="acilmadi"), RESULT)["provisional"] is True  # liste eklenebilir
    assert score({**steps(), "parametre": {"status": "yok", "error": "veri yok"}}, RESULT)["provisional"] is True


def test_rounding_noise_is_a_tie_not_an_advantage():
    tie = {"metrics": {"max_drawdown": -0.2 + 1e-16}, "benchmark": {"max_drawdown": -0.2}, "cost": {"excess_at_double": 2e-16},
           "without_best": {"total_return": 2e-16}}
    assert points(score(steps(), tie))["risk"] == 0


def test_strategy_that_fails_the_chance_test_gets_at_most_forty():
    """Getirisi ne kadar yüksek olursa olsun; geleceğe bakan kod da şans testinden kalır."""
    for bad in (steps(p=0.06, final="acilmadi"), steps(p=0.001, lookahead=["2020-01-02"], final="acilmadi")):
        result = score(bad, {**RESULT, "metrics": {"max_drawdown": -0.2, "total_return": 400.0}})
        assert result["raw"] == 50 and (result["total"], result["cap"]) == (40, {"limit": 40, "step": "sans"})
    assert points(score(steps(p=0.001, lookahead=["2020-01-02"]), RESULT))["sans"] == 0


def test_strategy_that_fails_the_cross_test_gets_at_most_sixty():
    result = score(steps(cross="karisik", final="gecti"), RESULT)
    assert result["raw"] == 80 and (result["total"], result["cap"]) == (60, {"limit": 60, "step": "capraz"})
    low = score(steps(cross="geride", final="acilmadi"), RESULT)
    assert low["total"] == 50 and low["cap"] is None  # tavana değmeyen puanda tavan yazmaz


def test_score_is_out_of_a_hundred_whether_the_final_was_opened_or_not():
    """G-2144, G-2156: açılmayan final 75'te bırakır, sınırda kalan tavan getirmez, kalan en çok 50 alır."""
    unopened, borderline, failed = (score(steps(final=status), RESULT) for status in ("acilmadi", "orta", "kaldi"))
    assert (unopened["total"], unopened["cap"]) == (75, None)
    assert (borderline["total"], borderline["cap"]) == (87, None)
    assert (failed["raw"], failed["total"], failed["cap"]) == (75, 50, {"limit": 50, "step": "final"})
    assert score(steps(p=0.06, final="kaldi"), RESULT)["cap"] == {"limit": 40, "step": "sans"}


def test_risk_and_cost_points():
    def checks(**changed):
        return score(steps(), {**RESULT, **changed})["parts"][-1]

    assert checks()["checks"] == {"cost": True, "drawdown": True, "best": True}
    assert checks(cost={"excess_at_double": -0.01})["points"] == 6
    assert checks(benchmark={"max_drawdown": -0.1})["points"] == 7
    assert checks(without_best={"total_return": -0.1})["points"] == 7
    assert checks(cost=None, without_best=None, metrics={"max_drawdown": None})["points"] == 0
