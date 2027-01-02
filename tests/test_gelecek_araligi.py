"""G-2330: Uzun Vade → Gelecek sayfasının olası sonuç aralığı."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_sepet_hesap_api import DAYS, FRAMES, OWN, _frame
from vela.engine.future_range import outlook, whole_months
from vela.web.app import create_app
from vela.web.baskets_api import FutureRequest, future_view

LONG = {**FRAMES, "MSFT": _frame(2)}  # iki hissenin de altı yılı var


def _returns(mean, spread, years, seed=1):
    return np.random.default_rng(seed).normal(mean / 12, spread / 12 ** 0.5, years * 12)


def _future(frames=LONG, **change):
    return future_view(FutureRequest(**{"yontem": "kendi", "varliklar": OWN, "para": "EUR", "baslangic": 1000, "aylik": 100,
                                        "yil": 10, "hedef": 20000, **change}), frames.__getitem__)


def test_paid_money_and_bands_start_today_and_stay_ordered():
    found = outlook(_returns(0.07, 0.15, 20), initial=1000, monthly=100, years=5)
    assert found.bands.shape == (61, 5) and found.paid[0] == 1000 and found.paid[-1] == 1000 + 60 * 100
    assert (found.bands[0] == 1000).all() and (np.diff(found.bands[1:], axis=1) > 0).all()


def test_same_inputs_give_the_same_answer():
    first, second = (outlook(_returns(0.07, 0.15, 20), initial=1000, monthly=0, years=5) for _ in range(2))
    assert (first.final == second.final).all()


def test_great_past_is_not_carried_on_as_it_was():
    lucky = _returns(0.30, 0.25, 8)
    found = outlook(lucky, initial=1000, monthly=0, years=10)
    carried_on = 1000 * np.prod(1 + lucky) ** (10 / 8)
    assert found.bands[-1, 2] < carried_on / 2


def test_short_past_moves_closer_to_the_expected_return_than_a_long_one():
    def middle(years):
        past = _returns(0.0, 0.15, years)
        past += 0.20 / 12 - past.mean()
        return outlook(past, initial=1000, monthly=0, years=10).bands[-1, 2]
    assert middle(6) < middle(30)


def test_range_holds_what_really_happened_nine_times_out_of_ten():
    # Gerçek ortalaması bilinmeyen 200 varlık: her birinin 10 yılına bakılır, sonraki 10 yılı aralıkla karşılaştırılır.
    draws, inside = np.random.default_rng(5), 0
    for _ in range(200):
        spread = draws.uniform(0.08, 0.3)
        mean = 0.02 + 0.3 * spread + draws.normal(0, 0.03)
        path = draws.normal(mean / 12, spread / 12 ** 0.5, 240)
        found = outlook(path[:120], initial=1000, monthly=0, years=10, paths=500)
        inside += found.bands[-1, 0] <= 1000 * np.prod(1 + path[120:]) <= found.bands[-1, 4]
    assert 0.86 <= inside / 200 <= 0.98


def test_cost_is_taken_from_every_payment():
    free, paid = (outlook(_returns(0.07, 0.15, 20), initial=1000, monthly=100, years=5, cost=cost) for cost in (0.0, 0.01))
    assert paid.bands[-1] == pytest.approx(free.bands[-1] * 0.99) and paid.paid[-1] == free.paid[-1]


def test_short_past_and_missing_money_are_refused():
    with pytest.raises(ValueError, match="en az 5 yıllık"):
        outlook(_returns(0.07, 0.15, 4), initial=1000, monthly=0, years=5)
    with pytest.raises(ValueError, match="0'dan büyük"):
        outlook(_returns(0.07, 0.15, 20), initial=0, monthly=0, years=5)


def test_half_months_at_both_ends_are_left_out():
    days = pd.bdate_range("2020-01-15", "2020-04-15")
    found = whole_months(pd.Series(np.arange(len(days)) + 100.0, index=days))
    assert len(found) == 2  # şubat ve mart
    assert len(whole_months(pd.Series(1.0, index=pd.bdate_range("2020-01-15", "2020-04-30")))) == 3


def test_answer_has_every_part_of_the_page():
    found = _future()
    assert (found["ilk"], found["son"], found["para"]) == ("2015-01-01", "2020-12-31", "EUR")
    assert len(found["gunler"]) == 121 and found["gunler"][0] == "2020-12-31" and found["gunler"][-1] == "2030-12-31"
    assert set(found["bantlar"]) == {"p5", "p25", "p50", "p75", "p95"} and {len(line) for line in found["bantlar"].values()} == {121}
    assert found["yatirilan"][-1] == 1000 + 120 * 100
    assert 0 <= found["hedef"] <= 1 and 0 <= found["az_kalma"] <= 1 and found["gecmis_ay"] == 71
    assert found["bugunun_parasi"] == pytest.approx(found["bantlar"]["p50"][-1] / 1.02 ** 10, abs=0.01)


def test_no_target_means_no_probability():
    assert _future(hedef=0)["hedef"] is None


def test_higher_target_is_less_likely():
    assert _future(hedef=14000)["hedef"] > _future(hedef=30000)["hedef"]


def test_bond_like_basket_is_marked():
    calm = pd.DataFrame({"close": 50 * np.exp(np.cumsum(np.random.default_rng(4).normal(0.0001, 0.002, len(DAYS))))}, index=DAYS)
    assert _future({**LONG, "AAPL": calm, "MSFT": calm})["sakin"] is True and _future()["sakin"] is False


def test_lira_is_refused_because_it_needs_an_inflation_forecast():
    with pytest.raises(ValueError):
        FutureRequest(yontem="kendi", varliklar=[], para="TRY")


def test_short_history_names_the_youngest_asset():
    with pytest.raises(ValueError, match="en az 5 yıllık ortak geçmiş ister.*MSFT"):
        _future({**FRAMES, "MSFT": _frame(2, "2017-05-02")})


def test_route_answers_and_reports_errors(tmp_path):
    def source(symbol, start, end):
        frame = LONG[symbol]
        return pd.DataFrame({name: frame["close"] for name in ("open", "high", "low", "close")}).assign(volume=1000.0)

    client = TestClient(create_app(source=source, store_root=tmp_path), base_url="http://127.0.0.1")
    body = {"yontem": "kendi", "varliklar": OWN, "para": "EUR", "aylik": 50, "yil": 5}
    assert len(client.post("/api/baskets/future", json=body).json()["gunler"]) == 61
    wrong = client.post("/api/baskets/future", json={**body, "aylik": 0})
    assert wrong.status_code == 400 and "0'dan büyük" in wrong.json()["detail"]
