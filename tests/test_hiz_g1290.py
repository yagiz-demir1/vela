"""G-1290 (7. hız turu, 10. parça): tavan/taban kilidi aynı fiyatlar için bir kez hesaplanır.

Ölçüm (23.12.2026, BIST30 listesi, 90 hisse): toplu testte her sembol için `limited_positions` dört kez çağrılır
(portföy özeti, risk kuralsız pozisyon, sembol satırı, üyelik al-tut'u) ve her çağrı aynı fiyatlardan kilitli günleri
yeniden hesaplar: 360 hesap. `locks` sözlüğü verilince aynı fiyatlar ve aynı işlem anı için hesap bir kez yapılır.

Ölçülenler:

1. `locks` ile sonuç `locks`'suz çağrıyla aynı (pozisyonlar ve not): dört işlem anı, kilitli günleri olan fiyatlar,
   art arda farklı pozisyon serileri.
2. Kilitli günler işlem anı başına bir kez hesaplanır; işlem anları birbirinin kilidini kullanmaz.
3. Sınırı olmayan piyasada ve boş pozisyonda hesap yapılmaz, sözlük boş kalır; saklanan kilitler değişmez.
4. Uygulama üzerinden: toplu test ve tek sembol testi cevapları eski yolla aynı ("kapanış" ve "ertesi gün
   açılışı"; tek testte risk kuralıyla da); toplu testte hesap sayısı sembol başına işlem anı sayısı kadardır (önce
   sembol başına üç ya da dört), tek testte bir (önce iki ya da üç).

Eski yol: `locks` verilmeyen çağrı (her seferinde yeniden hesap); kural değişmedi.
"""

import numpy as np
import pandas as pd
import pytest

from tests import test_membership, test_price_limits
from tests.test_price_limits import CHASE, OWN, client, single  # noqa: F401 (client: pytest fixture)
from vela.engine import market_rules
from vela.engine.market_rules import locked_days, restrict_price_limits
from vela.web import assumptions as assumptions_module
from vela.web.assumptions import Assumptions, limited_positions

EXECUTIONS = ("close", "next_open", "next_close", "open")


def prices_with_locks(seed: int = 3) -> pd.DataFrame:
    """Rastgele yürüyüş; bazı günler kapanışı tavanda/tabanda, bazı günler açılışı tavanda/tabanda (ikisi ayrı günler)."""
    index = pd.bdate_range("2021-01-04", periods=600)
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0002, 0.01, len(index))
    steps[40::80] = np.log(1.10)
    steps[60::80] = np.log(0.90)
    close = 100 * np.exp(np.cumsum(steps))
    before = close / np.exp(steps)
    open_ = before * (1 + rng.normal(0, 0.002, len(index)))
    open_[20::80] = before[20::80] * 1.10  # açılış tavanda, kapanış değil
    open_[30::80] = before[30::80] * 0.90
    high, low = np.maximum(open_, close) * 1.004, np.minimum(open_, close) * 0.996
    for rows, column in ((slice(40, None, 80), close), (slice(20, None, 80), open_)):
        high[rows] = column[rows]
    for rows, column in ((slice(60, None, 80), close), (slice(30, None, 80), open_)):
        low[rows] = column[rows]
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": 1000.0}, index=index)


def position_series(prices: pd.DataFrame, seed: int) -> pd.Series:
    """Sık alıp satan pozisyonlar: kilitli günlere de işlem düşer."""
    rng = np.random.default_rng(seed)
    return pd.Series(rng.integers(0, 2, len(prices)).astype(float), index=prices.index)


def assert_same_outcome(new: tuple, old: tuple) -> None:
    pd.testing.assert_series_equal(new[0], old[0], check_exact=True)
    assert new[1] == old[1]


def count_lock_runs(run) -> list[str]:
    """`run` çalışırken kilitli günler hangi işlem anları için hesaplandı (her hesap bir kayıt)."""
    seen = []
    real = market_rules.locked_days

    def counting(prices, execution="close"):
        seen.append(execution)
        return real(prices, execution)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(market_rules, "locked_days", counting)
        run()
    return seen


# ---------- 1. Sonuç aynı ----------

@pytest.mark.parametrize("execution", EXECUTIONS)
def test_shared_locks_give_the_same_positions_and_note(execution):
    prices = prices_with_locks()
    locks: dict = {}
    blocked_somewhere = False
    for seed in range(8):
        positions = position_series(prices, seed)
        old = restrict_price_limits(positions, prices, "GARAN.IS", execution)
        assert_same_outcome(restrict_price_limits(positions, prices, "GARAN.IS", execution, locks), old)
        blocked_somewhere |= old[1] is not None
    assert blocked_somewhere and list(locks) == [execution]  # kural gerçekten işledi


def test_one_dictionary_serves_several_executions_without_mixing_them():
    prices = prices_with_locks()
    locks: dict = {}
    outcomes = {}
    for _ in range(2):
        for execution in EXECUTIONS:
            positions = position_series(prices, 1)
            outcomes[execution] = restrict_price_limits(positions, prices, "GARAN.IS", execution, locks)
            assert_same_outcome(outcomes[execution], restrict_price_limits(positions, prices, "GARAN.IS", execution))
    assert set(locks) == set(EXECUTIONS)
    assert not outcomes["close"][0].equals(outcomes["next_open"][0])  # açılış ve kapanış kilitleri farklı günlerde
    assert not outcomes["next_open"][0].equals(outcomes["next_close"][0])


@pytest.mark.parametrize("execution,portfolio,expected", [("close", False, "close"), ("close", True, "close"),
                                                          ("next_open", False, "next_open"),
                                                          ("next_open", True, "next_close")])
def test_limited_positions_passes_the_dictionary_through(execution, portfolio, expected):
    prices = prices_with_locks()
    chosen = Assumptions(limits="market", execution=execution)
    locks: dict = {}
    positions = position_series(prices, 2)
    new = limited_positions(positions, prices, "GARAN.IS", chosen, portfolio=portfolio, locks=locks)
    assert_same_outcome(new, limited_positions(positions, prices, "GARAN.IS", chosen, portfolio=portfolio))
    assert list(locks) == [expected]
    untouched: dict = {}
    limited_positions(positions, prices, "GARAN.IS", Assumptions(limits="none"), locks=untouched)
    assert untouched == {}  # kural kapalıyken hesap yok


# ---------- 2. Hesap sayısı ----------

def test_locked_days_are_computed_once_per_execution():
    prices = prices_with_locks()
    locks: dict = {}
    shared = count_lock_runs(lambda: [restrict_price_limits(position_series(prices, seed), prices, "GARAN.IS", execution, locks)
                                      for seed in range(4) for execution in ("close", "next_close")])
    alone = count_lock_runs(lambda: [restrict_price_limits(position_series(prices, seed), prices, "GARAN.IS", execution)
                                     for seed in range(4) for execution in ("close", "next_close")])
    assert sorted(shared) == ["close", "next_close"] and len(alone) == 8


# ---------- 3. Hesap gerekmeyen durumlar, saklanan kilitler ----------

def test_no_computation_without_limits_or_positions():
    prices = prices_with_locks()
    locks: dict = {}
    positions = position_series(prices, 1)
    runs = count_lock_runs(lambda: (restrict_price_limits(positions, prices, "AAPL", "close", locks),
                                    restrict_price_limits(positions.iloc[:0], prices, "GARAN.IS", "close", locks)))
    assert runs == [] and locks == {}
    assert restrict_price_limits(positions, prices, "AAPL", "close", locks)[0] is positions


def test_stored_locks_are_not_changed_by_later_calls():
    prices = prices_with_locks()
    locks: dict = {}
    restrict_price_limits(position_series(prices, 1), prices, "GARAN.IS", "close", locks)
    up, down = (side.copy(deep=True) for side in locks["close"])
    for seed in range(2, 6):
        restrict_price_limits(position_series(prices, seed), prices, "GARAN.IS", "close", locks)
    pd.testing.assert_series_equal(locks["close"][0], up)
    pd.testing.assert_series_equal(locks["close"][1], down)
    for new, old in zip(locks["close"], locked_days(prices, "close")):
        pd.testing.assert_series_equal(new, old)


# ---------- 4. Uygulama üzerinden ----------

def use_old_path(monkeypatch) -> None:
    """Uygulama kilitleri paylaşmasın: her çağrı yeniden hesaplar (G-1290 öncesi)."""
    real = market_rules.restrict_price_limits
    monkeypatch.setattr(assumptions_module, "restrict_price_limits",
                        lambda positions, prices, symbol, execution="close", locks=None: real(positions, prices, symbol, execution))


COUNTERS = ("history_id", "trials", "dsr_trials", "deflated_sharpe")  # deneme sayısına bağlı: her istekte değişir


def without_counters(answer: dict) -> dict:
    return {key: value for key, value in answer.items() if key not in COUNTERS}


@pytest.fixture
def open_locks(monkeypatch):
    """Uygulamanın fiyatlarına açılışı tavanda günler de eklenir: her ikinci tavan kapanışının ertesi günü tavandan açılır
    ("ertesi gün açılışı"nda alım o güne düşer). Kapanışı tavanda günler olduğu gibi kalır."""
    real = test_price_limits.frame

    def frame(ticker: str) -> pd.DataFrame:
        out = real(ticker).copy()
        rows = np.arange(121, len(out), 120)
        opened = out["close"].to_numpy()[rows - 1] * 1.10
        out.iloc[rows, out.columns.get_loc("open")] = opened
        out.iloc[rows, out.columns.get_loc("high")] = np.maximum(opened, out["close"].to_numpy()[rows])
        return out

    monkeypatch.setattr(test_price_limits, "frame", frame)


@pytest.mark.parametrize("execution,per_symbol", [("close", 1), ("next_open", 2)])
def test_batch_answer_is_the_same_and_locks_are_computed_once_per_symbol(client, open_locks, monkeypatch, execution,  # noqa: F811
                                                                         per_symbol):
    def batch():
        response = client.post("/api/strategy/batch", json={
            "code": CHASE, "universe": "Dörtlü", "cost_bps": 10,
            "assumptions": {"limits": "market", "execution": execution}}, headers=OWN)
        assert response.status_code == 200, response.text[:300]
        return without_counters(response.json())

    answers = []
    new_runs = count_lock_runs(lambda: answers.append(batch()))
    use_old_path(monkeypatch)
    old_runs = count_lock_runs(lambda: answers.append(batch()))
    assert any("avan/taban" in note for note in answers[0]["notes"])  # kural işledi
    assert answers[0] == answers[1]
    assert len(new_runs) == 4 * per_symbol and len(old_runs) == 4 * 3  # dört hisse; önce her biri için üç hesap


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_single_test_answer_is_the_same_as_with_the_old_path(client, open_locks, monkeypatch, execution):  # noqa: F811
    def answer():
        return without_counters(single(client, "GARAN.IS", CHASE, limits="market", execution=execution))

    answers = []
    new_runs = count_lock_runs(lambda: answers.append(answer()))
    use_old_path(monkeypatch)
    old_runs = count_lock_runs(lambda: answers.append(answer()))
    assert any("avan/taban" in note for note in answers[0]["notes"])  # kural işledi
    assert answers[0] == answers[1]
    assert len(new_runs) == 1 and len(old_runs) >= 2


@pytest.mark.parametrize("risk,old_count", [({"stop_pct": 8}, 2), ({"max_drawdown_pct": 5}, 3)])
def test_single_test_with_a_risk_rule_shares_the_locks_with_its_other_checks(client, open_locks, monkeypatch, risk,  # noqa: F811
                                                                             old_count):
    """Risk kuralı varken ham pozisyonlar, kuralsız karşılaştırma ve düşüş sınırından sonraki denetim aynı fiyatlara bakar."""
    def answer():
        response = client.post("/api/strategy/test", headers=OWN, json={
            "symbol": "GARAN.IS", "timeframe": "1d", "code": CHASE, "cost_bps": 10, "period": "gelistirme",
            "assumptions": {"limits": "market"}, "risk": risk})
        assert response.status_code == 200, response.text[:300]
        return without_counters(response.json())

    answers = []
    new_runs = count_lock_runs(lambda: answers.append(answer()))
    use_old_path(monkeypatch)
    old_runs = count_lock_runs(lambda: answers.append(answer()))
    assert any("avan/taban" in note for note in answers[0]["notes"]) and answers[0]["risk"]  # kurallar işledi
    assert answers[0] == answers[1]
    assert len(new_runs) == 1 and len(old_runs) >= old_count


@pytest.fixture
def index_client(tmp_path, monkeypatch):
    """Endeks listesi (üyelik geçmişiyle) olan uygulama: `tests.test_membership`in kurulumu."""
    return test_membership.client.__wrapped__(tmp_path, monkeypatch)


def test_batch_on_an_index_list_shares_the_locks_with_the_membership_buy_and_hold(index_client, monkeypatch):
    """Endeks listesinde sembolün üyelik al-tut'u da tavan/taban kuralından geçer: o da aynı kilitleri kullanır."""
    def batch():
        response = index_client.post("/api/strategy/batch", headers=OWN, json={
            "code": CHASE, "universe": "BIST30", "cost_bps": 10, "assumptions": {"limits": "market"}})
        assert response.status_code == 200, response.text[:300]
        return without_counters(response.json())

    answers = []
    new_runs = count_lock_runs(lambda: answers.append(batch()))
    use_old_path(monkeypatch)
    old_runs = count_lock_runs(lambda: answers.append(batch()))
    symbols = len(answers[0]["rows"])
    assert answers[0] == answers[1] and symbols >= 2
    assert len(new_runs) == symbols and len(old_runs) == 4 * symbols  # özet, ham pozisyon, satır ve üyelik al-tut'u
