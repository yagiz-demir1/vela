"""G-1294 (7. hız turu, 14. parça): aday iki nakit varsayımıyla ölçülürken ortak hazırlık bir kez yapılır.

Atölye her adayı iki kez ölçer: oturumun nakit varsayımıyla ve karşılaştırma için öteki varsayımla (faizli ↔ faizsiz).
İki ölçümde fiyatların hizalanması, strateji ve al-tut ağırlıkları, işlem sayısı ve işlem getirileri aynıdır (nakde
bağlı değiller) ama ikişer kez hesaplanıyordu; boştaki paranın faizi de sadece günleri öğrenmek için fiyatları üçüncü
kez hizalıyordu. `evaluate_candidate(shared=…)` ve `portfolio_cash(shared=…)` aynı sözlüğü alınca bu hazırlık bir kez
yapılır. Ölçüm (25.12.2026, 6.500 gün, bir adayın değerlendirmesi, en kısa süre): 90 sembol 464 → 343 ms, 5 sembol
47 → 39 ms, tek sembol 31 → 28 ms; cevaplar eski kodla (ana dal b226ea1) bit bit aynı.

Ölçülenler:

1. Paylaşılan hazırlıkla sonuç, her ölçümün kendi hazırlığını yaptığı sonuçla bit bit aynı: rastgele evrenler (düz,
   üyelikli, yarım günlük adımlı, sembol başına maliyetli), iki nakit sırası; uygulamanın gerçek atölye çağrıları.
2. İş sayısı: atölye bir adayı ölçerken fiyatlar bir kez hizalanır (adımlı ölçümde iki tablo: günler ve adımlar),
   ağırlıklar, al-tut ağırlıkları, işlem sayısı ve kâr faktörünün işlem getirileri bir kez hesaplanır; karışık para
   birimli listede de.
3. Paylaşılan tablolar ölçümle değişmez.
4. `shared` başka girdilerle (başka fiyatlar, pozisyonlar, maliyet, adımlar, üyelik) kullanılırsa reddedilir.
5. Atölye sonucundaki karşılaştırma (`alt`), aynı adayın öteki nakit varsayımıyla tek başına ölçümüne eşittir.
"""

import numpy as np
import pandas as pd
import pytest

from tests import test_layers_api, test_orders_api, test_sessions
from tests.test_hiz_g1290_bolumler import OPENING, exact, layer_client, order_client, workshop  # noqa: F401 (kurulumlar)
from tests.test_hiz_g1291 import universe
from tests.test_layers_api import PLAIN
from vela.engine import mixed_cash
from vela.research import evaluate
from vela.research.evaluate import evaluate_candidate
from vela.strategies.python_strategy import compile_strategy
from vela.web import portfolio_measure

COMPARISON_SKIPS = ("details", "curves", "without_best")  # atölyenin karşılaştırma ölçümü bunları hesaplamaz (G-1290)
PREPARED = {"closes", "traded", "weights", "held", "trades", "trade_returns"}  # `shared` içinde saklanan hazırlık


def cash_like(index: pd.DatetimeIndex, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed)
    return pd.Series(0.0002 + rng.normal(0, 0.00002, len(index)), index=index)


def stepped_universe():
    """Yarım günlük adımlarla ölçülen iki sembol (G-970): günlük fiyatlar, adım pozisyonları, adım fiyatları."""
    frames = {"A": test_sessions.noisy(seed=1), "B": test_sessions.noisy(seed=2)}
    positions, steps = {}, {}
    for symbol, prices in frames.items():
        signal = compile_strategy(test_sessions.GAP).positions(prices, d=0.005)
        _, positions[symbol], steps[symbol] = test_sessions.equity(prices, signal.to_numpy(), "gun_ici", cost_bps=10)
    return frames, positions, steps


def cases() -> dict[str, tuple[tuple, dict, object]]:
    """ad → (girdiler, seçenekler, nakit getirisi). Her durum iki nakit varsayımıyla ölçülür: verilen nakit ve nakitsiz."""
    found = {}
    for count in (1, 3, 8):
        frames, positions = universe(40 + count, count)
        days = evaluate.align_closes(frames).index
        found[f"düz {count}"] = ((frames, positions, 10.0), {}, cash_like(days, count))
        rng = np.random.default_rng(count)
        inside = {symbol: pd.Series(rng.random(len(days)) > 0.2, index=days) for symbol in frames}
        member = lambda symbol, dates, inside=inside: inside[symbol].reindex(dates, fill_value=False)
        cut = {symbol: series.where(np.asarray(member(symbol, series.index), dtype=bool), 0.0) for symbol, series in positions.items()}
        found[f"üyelikli {count}"] = ((frames, cut, 10.0), {"member": member}, cash_like(days, 100 + count))
        costs = {symbol: 5.0 + 3.0 * number for number, symbol in enumerate(frames)}
        found[f"sembol başına maliyet {count}"] = ((frames, positions, costs), {"short_interest": ("S0",)}, cash_like(days, 200 + count))
    frames, positions, steps = stepped_universe()
    found["yarım günlük adımlar"] = ((frames, positions, 10.0), {"steps": steps}, cash_like(evaluate.align_closes(frames).index, 7))
    frames, positions = universe(77, 4)
    days = evaluate.align_closes(frames).index
    table = pd.DataFrame({symbol: cash_like(days, 300 + number) for number, symbol in enumerate(frames)})
    found["karışık para birimi"] = ((frames, positions, 10.0), {}, mixed_cash.MixedCash(table))
    return found


CASES = cases()


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("cash_first", [True, False])
def test_shared_preparation_gives_the_same_answers(name, cash_first):
    args, options, cash = CASES[name]
    runs = [({"cash_returns": cash}, ()), ({}, COMPARISON_SKIPS)]  # atölyedeki gibi: asıl ölçüm ve karşılaştırma
    if not cash_first:
        runs = [({}, ()), ({"cash_returns": cash}, COMPARISON_SKIPS)]
    alone = [evaluate_candidate(*args, **options, **extra, skip=skip) for extra, skip in runs]
    shared: dict = {}
    together = [evaluate_candidate(*args, **options, **extra, skip=skip, shared=shared) for extra, skip in runs]
    assert exact(together) == exact(alone)
    assert alone[0]["metrics"]["trades"] > 0 and alone[0]["metrics"]["profit_factor"] is not None
    assert PREPARED - {"traded"} <= set(shared)  # hazırlık gerçekten paylaşıldı
    assert ("traded" in shared) == ("steps" in options)


@pytest.mark.parametrize("name", ["düz 3", "üyelikli 8", "yarım günlük adımlar"])
def test_a_measurement_does_not_change_the_shared_tables(name):
    args, options, cash = CASES[name]
    shared: dict = {}
    evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)

    def snapshot() -> dict:
        return {key: (value.to_numpy().tobytes(), list(value.index), list(value.columns)) if isinstance(value, pd.DataFrame)
                else (value.tobytes() if isinstance(value, np.ndarray) else value)
                for key, value in shared.items() if key in PREPARED}

    before = snapshot()
    evaluate_candidate(*args, **options, skip=COMPARISON_SKIPS, shared=shared)
    evaluate_candidate(*args, **options, cash_returns=cash, shared=shared)
    assert snapshot() == before
    fresh: dict = {}
    evaluate_candidate(*args, **options, shared=fresh)
    assert {key: type(value) for key, value in fresh.items()} == {key: type(value) for key, value in shared.items()}


def test_shared_preparation_is_refused_for_other_inputs():
    (frames, positions, cost), _, cash = CASES["düz 3"]
    member = lambda symbol, dates: pd.Series(True, index=dates)
    others = {
        "başka fiyatlar": ((dict(frames), positions, cost), {}),
        "başka pozisyonlar": ((frames, dict(positions), cost), {}),
        "başka maliyet": ((frames, positions, 25.0), {}),
        "üyelik eklendi": ((frames, positions, cost), {"member": member}),
    }
    for name, (args, options) in others.items():
        shared: dict = {}
        evaluate_candidate(frames, positions, cost, cash_returns=cash, shared=shared)
        with pytest.raises(ValueError, match="shared"):
            evaluate_candidate(*args, **options, shared=shared)
        assert name  # aynı girdilerle yeniden kullanılabilir:
        evaluate_candidate(frames, positions, cost, shared=shared)
    frames, positions, steps = stepped_universe()
    shared = {}
    evaluate_candidate(frames, positions, 10.0, steps=steps, shared=shared)
    with pytest.raises(ValueError, match="shared"):
        evaluate_candidate(frames, positions, 10.0, steps=dict(steps), shared=shared)


def counted(monkeypatch, owner, name) -> list:
    original = getattr(owner, name)
    calls = []

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(owner, name, spy)
    return calls


SYMBOLS = 2  # atölye testlerindeki listeler iki sembollü. İşlem sayımı: toplam için sembol başına bir, sembol dökümü için bir


def preparation_work(monkeypatch, run) -> dict[str, int]:
    """`run` çalışırken hazırlık işleri kaç kez yapıldı (hizalama: değerlendirme + nakit hesabı)."""
    with monkeypatch.context() as patch:
        seen = {name: counted(patch, evaluate, name)
                for name in ("align_closes", "portfolio_weights", "equal_weight", "net_trade_returns", "trade_count")}
        # eski kodda faiz hesabı günleri öğrenmek için fiyatları ayrıca hizalıyordu
        cash_side = counted(patch, portfolio_measure, "align_closes") if hasattr(portfolio_measure, "align_closes") else []
        run()
        return {**{name: len(calls) for name, calls in seen.items()}, "align_closes": len(seen["align_closes"]) + len(cash_side)}


@pytest.mark.parametrize("cash", ["rate", "none"])
@pytest.mark.parametrize("code,tables", [(PLAIN, 1), (OPENING, 2)])
def test_workshop_prepares_a_candidate_once(monkeypatch, layer_client, code, tables, cash):
    """Düz stratejide tek fiyat tablosu; açılışla işlem yapan stratejide günler ve adımlar (iki tablo). Eskisi: iki
    ölçümün her biri kendi tablolarını kuruyor, faiz hesabı günler için bir kez daha hizalıyordu. `cash`: oturumun
    varsayımı; faiz ya asıl ölçümde ya karşılaştırmada hesaplanır, ikisinde de aynı tabloyu kullanır."""
    answers = []
    work = preparation_work(monkeypatch, lambda: answers.append(
        workshop(layer_client, code=code, symbols=["^NDX", "AAPL"], assumptions={"cash": cash})))
    assert set(answers[0]["alt"]) == {"cash", *portfolio_measure.ALT_KEYS}  # iki nakit varsayımıyla ölçüldü
    assert answers[0]["alt"]["cash"] == {"rate": "none", "none": "rate"}[cash]
    assert work == {"align_closes": tables, "portfolio_weights": 1, "equal_weight": 1, "net_trade_returns": 1, "trade_count": SYMBOLS * 2}


def test_workshop_with_mixed_currencies_prepares_a_candidate_once(monkeypatch, layer_client):
    """Karışık para birimli listede faiz sembol başınadır (G-1400) ve günleri aynı hizalanmış tablodan okur. Eşit
    ağırlık iki kez: al-tut ağırlıkları ve faizin sembollere paylaştırılması (sadece faizli ölçümde)."""
    mixed = counted(monkeypatch, portfolio_measure, "_mixed_cash")
    answers = []
    work = preparation_work(monkeypatch, lambda: answers.append(workshop(layer_client, code=PLAIN, symbols=["THYAO.IS", "AAPL"])))
    assert len(mixed) == 1 and set(answers[0]["alt"]) == {"cash", *portfolio_measure.ALT_KEYS}
    assert work == {"align_closes": 1, "portfolio_weights": 1, "equal_weight": 2, "net_trade_returns": 1, "trade_count": SYMBOLS * 2}


def test_workshop_with_orders_in_code_prepares_a_candidate_once(monkeypatch, order_client):
    def run():
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]

    work = preparation_work(monkeypatch, run)
    assert work == {"align_closes": 2, "portfolio_weights": 1, "equal_weight": 1, "net_trade_returns": 1, "trade_count": SYMBOLS * 2}


class WithoutSharing:
    """Uygulamanın değerlendirme çağrılarından `shared`i çıkarır: her ölçüm kendi hazırlığını yapar (eski yol)."""

    def __init__(self, monkeypatch):
        self.calls = 0
        monkeypatch.setattr(portfolio_measure, "evaluate_candidate", self)
        cash = portfolio_measure.portfolio_cash
        monkeypatch.setattr(portfolio_measure, "portfolio_cash",
                            lambda *args, **kwargs: cash(*args, **{key: value for key, value in kwargs.items() if key != "shared"}))

    def __call__(self, *args, **kwargs):
        self.calls += 1
        kwargs.pop("shared", None)
        return evaluate_candidate(*args, **kwargs)


@pytest.mark.parametrize("code,symbols", [(PLAIN, ["^NDX", "AAPL"]), (OPENING, ["^NDX", "AAPL"]), (PLAIN, ["THYAO.IS", "AAPL"])])
def test_workshop_answer_equals_the_one_without_sharing(monkeypatch, layer_client, code, symbols):
    new = workshop(layer_client, code=code, symbols=symbols)
    old_path = WithoutSharing(monkeypatch)
    old = workshop(layer_client, code=code, symbols=symbols)
    assert old_path.calls == 2 and exact(new) == exact(old)
    assert new["metrics"]["total_return"] != new["alt"]["metrics"]["total_return"]  # nakit varsayımı sonucu değiştiriyor


def test_workshop_answer_with_orders_in_code_equals_the_one_without_sharing(monkeypatch, order_client):
    def result() -> dict:
        candidate = test_orders_api.research(order_client, symbols=["AAPL", "MSFT"])[0]
        assert candidate["error"] is None, candidate["error"]
        return candidate["result"]

    new = result()
    old_path = WithoutSharing(monkeypatch)
    assert exact(new) == exact(result()) and old_path.calls == 2


def test_comparison_in_the_workshop_answer_equals_a_measurement_of_its_own(layer_client):
    """`alt`, aynı adayın öteki nakit varsayımıyla baştan ölçümünün ilgili bölümleridir (hazırlık paylaşılmadan)."""
    with_rate = test_layers_api.research(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"], assumptions={"cash": "rate"})
    without = test_layers_api.research(layer_client, code=PLAIN, symbols=["^NDX", "AAPL"], assumptions={"cash": "none"})
    rate, none = (data["candidates"][0]["result"] for data in (with_rate, without))
    assert rate["alt"]["cash"] == "none" and none["alt"]["cash"] == "rate"
    for key in portfolio_measure.ALT_KEYS:
        assert exact(rate["alt"][key]) == exact(none[key]), key
        assert exact(none["alt"][key]) == exact(rate[key]), key
