"""G-1295 (7. hız turu, 15. parça): portföy hesabının maliyet ve nakitten bağımsız kısmı bir kez yapılır.

Bir adayın değerlendirmesi portföy hesabını (`run_portfolio`) aynı fiyat ve ağırlık tablosuyla birkaç kez çalıştırır:
asıl ölçüm, iki kat maliyetle ölçüm ve atölyede bunların öteki nakit varsayımıyla yinelenmesi (strateji için dört,
al-tut için dört çağrı). Çağrılar arasında değişen yalnız maliyet ve nakittir; ağırlık kontrolleri, günlük fiyat
değişimleri, portföyün günlük getirisi ve ağırlık değişimleri (devir) aynıdır ama her çağrıda yeniden hesaplanıyordu.
`run_portfolio(shared=…)` bu kısmı verilen sözlükte saklar; değerlendirme strateji ve al-tut için birer sözlük tutar.
Vadeli sembol yokken sütun adları da aranmaz. Ölçüm (25.12.2026, 6.500 gün, bir adayın değerlendirmesi, en kısa süre):
90 sembol 378 → 294 ms, 5 sembol 47 → 40 ms, tek sembol 30 → 27 ms; cevaplar eski kodla (ana dal 01aac5f) bit bit aynı.

Eski kod `tests/test_hiz_g1292.py`'deki `reference_run_portfolio`'dur. Ölçülenler:

1. Paylaşılan hazırlıkla her sonuç eski kodla bit bit aynı: 480 rastgele portföy, her biri art arda değişen maliyet,
   nakit ve vadeli sembollerle (iki sırayla); olağan dışı girdilerde sonuç ya da hata, ilk çağrıda uyarılar da.
2. Hata veren çağrı hazırlığı bozmaz: aynı sözlükle sonraki çağrılar eski kodla aynı sonucu ya da hatayı verir.
3. İş sayısı: aynı sözlükle art arda çağrılarda kontroller, günlük getiri ve devir bir kez hesaplanır; bir adayın
   değerlendirmesinde ve atölyede portföy hazırlığı üç kez yapılır (strateji, al-tut, en iyi işlemler olmadan),
   katmanlı stratejide bir kez (al-tut).
4. Saklanan diziler ve girdi tabloları sonraki çağrılarla değişmez.
5. `shared` başka fiyat ya da ağırlık tablosuyla kullanılırsa reddedilir.
6. Vadeli sembol verilmemişse sütun adları aranmaz.
"""

import numpy as np
import pandas as pd
import pytest

from tests import test_orders_api
from tests.test_hiz_g1290_bolumler import OPENING, layer_client, order_client, workshop  # noqa: F401 (kurulumlar)
from tests.test_hiz_g1292 import counted, outcome, portfolio_case, reference_run_portfolio, unusual_portfolios
from tests.test_hiz_g1294 import CASES, COMPARISON_SKIPS
from tests.test_hiz_g1294 import exact as exact_answer
from tests.test_layers_api import PLAIN
from vela.engine import portfolio
from vela.engine.mixed_cash import MixedCash
from vela.engine.portfolio import run_portfolio
from vela.research import evaluate
from vela.research.evaluate import evaluate_candidate


def doubled(cost):
    if isinstance(cost, dict):
        return {name: value * 2.0 for name, value in cost.items()}
    return cost * 2.0


def variants(closes: pd.DataFrame, options: dict, seed: int) -> list[dict]:
    """Aynı tablolarla art arda yapılan çağrılar: değerlendirmedeki gibi maliyet ve nakit değişir, vadeli semboller de."""
    rng = np.random.default_rng(10_000 + seed)
    other_cash = pd.Series(rng.uniform(0, 0.0004, len(closes)), index=closes.index)
    without_cash = {key: value for key, value in options.items() if key != "cash_returns"}
    found = [options, {**options, "cost_bps": doubled(options["cost_bps"])}, without_cash,
             {**without_cash, "cost_bps": doubled(options["cost_bps"])}, {**options, "cash_returns": other_cash},
             {**options, "cost_bps": 0.0}, {**options, "cost_bps": 12.5},
             {**options, "cost_bps": {name: 3.0 + place for place, name in enumerate(closes.columns)}},
             {**without_cash, "cash_returns": other_cash, "short_interest": list(closes.columns[1::2])},
             {key: value for key, value in options.items() if key != "short_interest"}]
    return found if seed % 2 else found[::-1]


@pytest.mark.parametrize("block", range(8))
def test_runs_with_shared_preparation_equal_the_old_code(block):
    for seed in range(block * 60, block * 60 + 60):
        closes, weights, options = portfolio_case(seed)
        shared: dict = {}
        for number, variant in enumerate(variants(closes, options, seed)):
            new = outcome(run_portfolio, closes, weights, **variant, shared=shared)
            assert new == outcome(reference_run_portfolio, closes, weights, **variant), (seed, number)
            assert new[0][0] == "sonuç"


@pytest.mark.parametrize("name", list(unusual_portfolios()))
def test_unusual_input_with_shared_preparation_equals_the_old_outcome(name):
    """İlk çağrı eski kodla aynı (uyarılar dahil). Yinelenen çağrıda sonuç ya da hata aynı kalır; hazırlık yeniden
    hesaplanmadığı için onun uyarısı (ör. sıfır fiyatta bölme) yeniden verilmez."""
    closes, weights, options = unusual_portfolios()[name]
    expected = outcome(reference_run_portfolio, closes, weights, **options)
    shared: dict = {}
    assert outcome(run_portfolio, closes, weights, **options, shared=shared) == expected
    for _ in range(2):
        again, warned = outcome(run_portfolio, closes, weights, **options, shared=shared)
        assert again == expected[0] and set(warned) <= set(expected[1])
    if expected[0][0] == "sonuç" and len(closes) and closes.shape[1]:
        more = {**options, "cost_bps": 25.0, "cash_returns": pd.Series(0.0001, index=closes.index)}
        assert outcome(run_portfolio, closes, weights, **more, shared=shared)[0] == outcome(reference_run_portfolio, closes, weights, **more)[0]


def plain_case(k: int = 40):
    closes, weights, _ = portfolio_case(next(seed for seed in range(1_000) if seed % 5 == 0 and portfolio_case(seed)[0].shape == (500, k)))
    return closes, weights, pd.Series(0.0002, index=closes.index)


def test_a_failed_run_does_not_spoil_the_shared_preparation():
    closes, weights, cash = plain_case()
    broken = cash.where(cash.index != cash.index[7])
    for bad in ({"cash_returns": broken}, {"cost_bps": {closes.columns[0]: 5.0}},
                {"cash_returns": cash.set_axis(cash.index + pd.Timedelta(days=1))}):
        shared: dict = {}
        for options in (bad, {"cost_bps": 10.0, "cash_returns": cash}, bad, {"cost_bps": 20.0}):
            assert (outcome(run_portfolio, closes, weights, **options, shared=shared)
                    == outcome(reference_run_portfolio, closes, weights, **options))
        assert outcome(reference_run_portfolio, closes, weights, **bad)[0][0] == "hata"


def test_a_broken_weight_table_is_refused_on_every_run():
    closes, weights, options = unusual_portfolios()["toplam ağırlık 1'den büyük"]
    shared: dict = {}
    expected = outcome(reference_run_portfolio, closes, weights, **options)
    assert expected[0][0] == "hata"
    for _ in range(3):
        assert outcome(run_portfolio, closes, weights, **options, shared=shared) == expected


def computed_steps(monkeypatch) -> list[str]:
    """Portföy hesabında gerçekten hesaplanan hazırlık adımlarının adları (saklanan adım yeniden sayılmaz)."""
    done: list[str] = []
    original = portfolio.once

    def spy(shared, name, compute):
        def run():
            done.append(name)
            return compute()
        return original(shared, name, run)

    monkeypatch.setattr(portfolio, "once", spy)
    return done


def count(names: list[str]) -> dict[str, int]:
    return {name: names.count(name) for name in sorted(set(names))}


def test_runs_with_one_shared_dict_prepare_once(monkeypatch):
    closes, weights, cash = plain_case()
    per_asset = {name: 4.0 + place for place, name in enumerate(closes.columns)}
    runs = [{"cost_bps": 10.0, "cash_returns": cash}, {"cost_bps": 20.0, "cash_returns": cash}, {"cost_bps": 10.0}, {"cost_bps": 20.0},
            {"cost_bps": per_asset}, {"cost_bps": doubled(per_asset), "cash_returns": cash}]
    done = computed_steps(monkeypatch)
    checks = counted(monkeypatch, portfolio, "_check_weights")
    shared: dict = {}
    for options in runs:
        run_portfolio(closes, weights, **options, shared=shared)
    assert count(done) == {"checked": 1, "moves": 1, "turnover": 1} and len(checks) == 1
    del done[:], checks[:]
    for options in runs:  # sözlük verilmezse her çağrı kendi hazırlığını yapar (eski davranış)
        run_portfolio(closes, weights, **options)
    assert count(done) == {"checked": 6, "moves": 6, "turnover": 4} and len(checks) == 6


def test_single_asset_short_is_prepared_once(monkeypatch):
    """Tek varlıkta açığa satış sabit adetle ölçülür (G-1070); taşınan ağırlıklar da hazırlığın parçasıdır."""
    days = pd.bdate_range("2019-01-01", periods=300, name="date")
    rng = np.random.default_rng(3)
    closes = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 300)))}, index=days)
    weights = pd.DataFrame({"A": rng.choice([-1.0, -0.5, 0.0, 1.0], 300)}, index=days)
    cash = pd.Series(0.0003, index=days)
    carried = counted(monkeypatch, portfolio, "carried_weights")
    shared: dict = {}
    for options in ({"cost_bps": 10.0, "cash_returns": cash}, {"cost_bps": 20.0}, {"cash_returns": cash, "short_interest": ["A"]}):
        assert (outcome(run_portfolio, closes, weights, **options, shared=shared)
                == outcome(reference_run_portfolio, closes, weights, **options))
    assert len(carried) == 1


def stored(shared: dict) -> dict:
    def frozen(value):
        if isinstance(value, np.ndarray):
            return (value.dtype.str, value.shape, value.tobytes())
        if isinstance(value, tuple):
            return tuple(frozen(item) for item in value)
        return value
    return {name: frozen(value) for name, value in shared.items() if name != "tables"}


def test_later_runs_change_neither_the_stored_arrays_nor_the_tables():
    for seed in (2, 31, 64, 4, 44, 3, 17):  # çok varlık, tek varlıkta açığa satış, karışık nakit, vadeli semboller
        closes, weights, options = portfolio_case(seed)
        tables = closes.copy(), weights.copy()
        shared: dict = {}
        all_runs = variants(closes, options, seed)
        for variant in all_runs:
            run_portfolio(closes, weights, **variant, shared=shared)
        before = stored(shared)
        assert set(before) == {"checked", "moves", "turnover"}
        for variant in all_runs + all_runs[::-1]:
            run_portfolio(closes, weights, **variant, shared=shared)
        assert stored(shared) == before
        pd.testing.assert_frame_equal(closes, tables[0])
        pd.testing.assert_frame_equal(weights, tables[1])


def test_shared_preparation_is_refused_for_other_tables():
    closes, weights, cash = plain_case()
    for other_closes, other_weights in ((closes.copy(), weights), (closes, weights.copy())):
        shared: dict = {}
        run_portfolio(closes, weights, cost_bps=10.0, shared=shared)
        with pytest.raises(ValueError, match="shared"):
            run_portfolio(other_closes, other_weights, cost_bps=10.0, shared=shared)
        run_portfolio(closes, weights, cost_bps=20.0, cash_returns=cash, shared=shared)  # aynı tablolarla kullanılabilir


def test_columns_are_not_searched_without_futures(monkeypatch):
    closes, weights, cash = plain_case()
    expected = outcome(reference_run_portfolio, closes, weights, cost_bps=10.0, cash_returns=cash)
    searches = counted(monkeypatch, pd.Index, "isin")
    assert outcome(run_portfolio, closes, weights, cost_bps=10.0, cash_returns=cash) == expected
    assert outcome(run_portfolio, closes, weights, cost_bps=10.0, cash_returns=cash, short_interest=[]) == expected
    assert len(searches) == 0
    run_portfolio(closes, weights, cost_bps=10.0, cash_returns=cash, short_interest=[closes.columns[0]])
    assert len(searches) == 1


# ---------- değerlendirme ve atölye ----------

class PlainPortfolio:
    """Değerlendirmenin portföy çağrılarından `shared`i çıkarır: her çağrı kendi hazırlığını yapar (eski yol)."""

    def __init__(self, monkeypatch):
        self.calls = 0
        monkeypatch.setattr(evaluate, "run_portfolio", self)

    def __call__(self, *args, **kwargs):
        self.calls += 1
        kwargs.pop("shared", None)
        return run_portfolio(*args, **kwargs)


@pytest.mark.parametrize("name", CASES)
def test_evaluation_equals_the_one_that_prepares_every_run(monkeypatch, name):
    args, options, cash = CASES[name]
    runs = [({"cash_returns": cash}, ()), ({}, COMPARISON_SKIPS)]  # atölyedeki gibi: asıl ölçüm ve karşılaştırma
    alone = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    shared: dict = {}
    together = [evaluate_candidate(*args, **options, **extra, skip=skip, shared=shared) for extra, skip in runs]
    old_path = PlainPortfolio(monkeypatch)
    old = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    assert old_path.calls == (11 if "steps" in options else 9)  # adımlı ölçümde maliyetsiz getiri için birer çağrı daha
    assert exact_answer(alone) == exact_answer(old) and exact_answer(together) == exact_answer(old)


@pytest.mark.parametrize("name,once_more", [("düz 3", 0), ("üyelikli 8", 0), ("sembol başına maliyet 8", 0), ("yarım günlük adımlar", 1),
                                            ("karışık para birimi", 0)])
def test_an_evaluation_prepares_three_portfolios(monkeypatch, name, once_more):
    """Strateji, al-tut ve "en iyi işlemler olmadan": üç ağırlık tablosu, üç hazırlık (eskisi: beş çağrı, beş hazırlık;
    iki nakit varsayımıyla dokuz). Yarım günlük adımlı ölçümde maliyetsiz getiri için bir çağrı daha vardır, hazırlığı
    stratejininkidir."""
    args, options, cash = CASES[name]
    checks = counted(monkeypatch, portfolio, "_check_weights")
    runs = counted(monkeypatch, evaluate, "run_portfolio")
    evaluate_candidate(*args, **options, cash_returns=cash)
    assert (len(runs), len(checks)) == (5 + once_more, 3)
    del runs[:], checks[:]
    shared: dict = {}
    evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)
    evaluate_candidate(*args, **options, skip=COMPARISON_SKIPS, shared=shared)
    assert (len(runs), len(checks)) == (9 + 2 * once_more, 3)


@pytest.mark.parametrize("code,tables", [(PLAIN, 3), (OPENING, 2)])
def test_workshop_prepares_each_portfolio_of_a_candidate_once(monkeypatch, layer_client, code, tables):
    """İki nakit varsayımıyla dokuz-on portföy çağrısı, üç hazırlık. Bu kurulumda açılış stratejisi hiç işlem yapmaz:
    "en iyi işlemler olmadan" ölçümü çalışmaz, iki hazırlık kalır (strateji, al-tut)."""
    checks = counted(monkeypatch, portfolio, "_check_weights")
    runs = counted(monkeypatch, evaluate, "run_portfolio")
    result = workshop(layer_client, code=code, symbols=["^NDX", "AAPL"])
    assert result["alt"]["metrics"]["total_return"] != result["metrics"]["total_return"]
    assert (result["without_best"]["total_return"] is not None) == (tables == 3)
    assert (len(runs), len(checks)) == (9 if tables == 3 else 10, tables)


def test_layered_candidate_prepares_the_benchmark_once(monkeypatch, layer_client):
    """Katmanlı stratejide (kaldıraç, opsiyon) strateji hesaplardan ölçülür; portföy hesabı yalnız al-tut içindir (asıl
    ve iki kat maliyet): iki çağrı, bir hazırlık."""
    checks = counted(monkeypatch, portfolio, "_check_weights")
    runs = counted(monkeypatch, evaluate, "run_portfolio")
    result = workshop(layer_client, symbols=["^NDX", "AAPL"])
    assert "layers" in result and (len(runs), len(checks)) == (2, 1)


def test_workshop_with_orders_in_code_prepares_three_portfolios(monkeypatch, order_client):
    checks = counted(monkeypatch, portfolio, "_check_weights")
    candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
    assert candidate["error"] is None, candidate["error"]
    assert len(checks) == 3


def test_mixed_cash_runs_share_the_preparation():
    """Karışık para biriminde nakit sembol başınadır; hazırlık nakde bağlı olmadığı için yine paylaşılır."""
    closes, weights, _ = plain_case(5)
    table = pd.DataFrame(np.random.default_rng(1).uniform(0, 0.0005, closes.shape), index=closes.index, columns=closes.columns)
    shared: dict = {}
    for cash in (MixedCash(table), None, MixedCash(table * 0.5), pd.Series(0.0001, index=closes.index)):
        options = {"cost_bps": 10.0, "cash_returns": cash, "short_interest": [closes.columns[0]]}
        assert (outcome(run_portfolio, closes, weights, **options, shared=shared)
                == outcome(reference_run_portfolio, closes, weights, **options))
