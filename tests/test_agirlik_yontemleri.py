"""G-2332, G-2333: Sepet → Hesapla: Risk Parity, Mean-Variance, Black-Litterman."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from test_sepet_hesap_api import DAYS, FRAMES, _frame
from vela.engine import weighting
from vela.ui import baskets
from vela.web.app import create_app
from vela.web.baskets_api import WeightRequest, weight_view

LONG = pd.bdate_range("2010-01-01", "2020-12-31")


def _prices(spreads, drifts, seed=3):
    steps = np.random.default_rng(seed).normal(0, 1, (len(LONG), len(spreads))) * spreads / 252 ** 0.5 + np.array(drifts) / 252
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), LONG, [f"V{i}" for i in range(len(spreads))])


def _matrix(spreads, related=0.3):
    shape = np.full((len(spreads), len(spreads)), related)
    np.fill_diagonal(shape, 1)
    return shape * np.outer(spreads, spreads)


def test_risk_parity_gives_every_asset_the_same_share_of_the_risk():
    matrix = _matrix([0.05, 0.15, 0.2, 0.4])
    matrix[0, 3] = matrix[3, 0] = -0.2 * 0.05 * 0.4
    found = weighting.risk_parity(matrix)
    part = found * (matrix @ found) / (found @ matrix @ found)
    assert found.sum() == pytest.approx(1) and part == pytest.approx(np.full(4, 0.25), abs=1e-6)


def test_unrelated_assets_get_shares_opposite_to_their_volatility():
    assert weighting.risk_parity(_matrix([0.1, 0.3], 0)) == pytest.approx([0.75, 0.25])


def test_best_shares_equal_the_known_answer_when_no_limit_bites():
    matrix, returns = _matrix([0.2, 0.25, 0.3], 0.1), np.array([0.05, 0.06, 0.07])
    inverse = np.linalg.inv(matrix)
    price = (np.ones(3) @ inverse @ returns - weighting.RISK_AVERSION) / (np.ones(3) @ inverse @ np.ones(3))
    exact = inverse @ (returns - price) / weighting.RISK_AVERSION
    assert (exact > 0).all() and weighting.best_shares(matrix, returns) == pytest.approx(exact, abs=1e-4)


def test_best_shares_are_never_negative_and_never_above_the_limit():
    found = weighting.best_shares(_matrix([0.2, 0.2, 0.2, 0.2]), np.array([0.5, 0.1, 0.05, -0.5]), 0.4)
    assert found.sum() == pytest.approx(1) and found.min() >= 0 and found.max() <= 0.4 + 1e-9 and found[3] == 0


def test_short_past_hardly_moves_the_expected_return():
    weekly = pd.DataFrame(np.random.default_rng(1).normal(0.01, 0.03, (156, 1)))  # yılda %52
    short = weighting.expected_returns(weekly, weighting.covariance(weekly))[0]
    spread = weekly[0].std() * 52 ** 0.5
    assert 0.02 + 0.3 * spread < short < 0.2


def test_without_a_view_the_own_shares_stay():
    start = np.array([0.5, 0.3, 0.2])
    matrix = _matrix([0.1, 0.2, 0.3])
    shares, implied, changed = weighting.with_views(matrix, start, {})
    assert (shares == start).all() and (implied == changed).all()
    assert weighting.best_shares(matrix, implied) == pytest.approx(start, abs=1e-4)  # varsayılan getiriler bu payları verir


def test_view_moves_the_return_by_the_confidence():
    start, matrix = np.array([0.5, 0.3, 0.2]), _matrix([0.1, 0.2, 0.3])
    _, implied, half = weighting.with_views(matrix, start, {2: (0.20, 0.5)})
    assert half[2] == pytest.approx((implied[2] + 0.20) / 2)
    shares = [weighting.with_views(matrix, start, {2: (0.20, trust)})[0][2] for trust in weighting.CONFIDENCE.values()]
    assert start[2] < shares[0] < shares[1] <= shares[2]
    assert weighting.with_views(matrix, start, {2: (-0.10, 0.5)})[0][2] < start[2]


def test_past_trial_knows_only_earlier_prices():
    closes = _prices([0.1, 0.2, 0.3], [0.05, 0.07, 0.09])
    changed = closes.copy()
    late = closes.index >= "2018-01-01"
    changed.loc[late, "V0"] = closes.loc[late, "V0"].iloc[::-1].to_numpy()
    cost = dict.fromkeys(closes, 10)
    for method in ("risk", "ortalama"):
        first, second = (weighting.tried_in_the_past(table, method, cost)[method] for table in (closes, changed))
        before = first.index < "2018-01-01"
        assert first[before].equals(second[before]) and not first[~before].equals(second[~before])
        assert first.index[0] >= pd.Timestamp("2013-01-01")  # ilk üç yıl yalnız ölçümdür


def test_past_trial_needs_three_years_after_the_first_three():
    closes = _prices([0.1, 0.2], [0.05, 0.05])
    assert weighting.tried_in_the_past(closes.iloc[:252 * 5], "risk", dict.fromkeys(closes, 10)) is None


SAMPLE = {**FRAMES, "MSFT": _frame(2), "SPY": pd.DataFrame({"close": 50 * np.exp(np.cumsum(
    np.random.default_rng(9).normal(0.0002, 0.003, len(DAYS))))}, index=DAYS)}
ASSETS = [{"sembol": "AAPL", "pay": 50}, {"sembol": "MSFT", "pay": 30}, {"sembol": "SPY", "pay": 20}]


def _ask(method, **change):
    return weight_view(WeightRequest(**{"yontem": "kendi", "varliklar": ASSETS, "hesap": method, **change}), SAMPLE.__getitem__)


def test_answer_adds_up_to_one_hundred_and_shows_the_equal_basket_beside():
    for method in ("risk", "ortalama"):
        found = _ask(method)
        assert sum(row["oneri"] for row in found["varliklar"]) == pytest.approx(100) and found["son"] == "2020-12-31"
        # İlk üç yıldan sonra üç yıl kalmıyor olabilir: örnek veri tam altı yıldır.
        assert found["gecmis"] is None or {"ilk", "yontem", "esit"} == set(found["gecmis"])
    calm = {row["sembol"]: row["oneri"] for row in _ask("risk")["varliklar"]}
    assert calm["SPY"] > calm["AAPL"]


def test_longer_past_is_compared_with_equal_shares():
    table = _prices([0.1, 0.2], [0.05, 0.07])
    frames = {"AAPL": table[["V0"]].set_axis(["close"], axis=1), "MSFT": table[["V1"]].set_axis(["close"], axis=1)}
    found = weight_view(WeightRequest(yontem="esit", varliklar=ASSETS[:2], hesap="risk", para="USD"), frames.__getitem__)["gecmis"]
    assert found["ilk"] >= "2013-01-01" and found["yontem"]["dusus"] < 0 and found["esit"]["yillik"] != found["yontem"]["yillik"]


def test_view_answer_carries_the_assumed_returns():
    plain = _ask("gorus")
    assert [row["oneri"] for row in plain["varliklar"]] == [50, 30, 20] and plain["gecmis"] is None
    assert all(row["varsayilan"] > 2 for row in plain["varliklar"])
    raised = _ask("gorus", gorusler=[{"sembol": "SPY", "getiri": 15, "guven": "cok"}])
    assert raised["varliklar"][2]["oneri"] > 20


@pytest.mark.parametrize(("change", "message"), [
    ({"varliklar": ASSETS[:1]}, "en az iki"),
    ({"hesap": "ortalama", "para": "TRY"}, "enflasyon tahmini"),
    ({"hesap": "gorus", "gorusler": [{"sembol": "SPY", "getiri": 80}]}, "en çok %50"),
    ({"hesap": "gorus", "gorusler": [{"sembol": "SPY", "getiri": float("nan")}]}, "en çok %50"),
    ({"hesap": "gorus", "gorusler": [{"sembol": "KO", "getiri": 8}]}, "Sepette olmayan"),
    ({"hesap": "gorus", "varliklar": ASSETS[:2]}, "%80"),
])
def test_requests_that_cannot_be_answered_say_why(change, message):
    with pytest.raises(ValueError, match=message):
        _ask(**{"method": "risk", **{key: value for key, value in change.items() if key != "hesap"}, **({"method": change["hesap"]} if "hesap" in change else {})})


def test_risk_parity_works_in_lira():
    assert sum(row["oneri"] for row in _ask("risk", para="TRY")["varliklar"]) == pytest.approx(100)


def test_saved_basket_remembers_where_the_shares_came_from():
    computed = {"yontem": "risk", "gun": "2027-01-02"}
    assert baskets.save_basket("Dengeli", "kendi", ASSETS, computed=computed)["hesap"] == computed
    assert baskets.load_baskets()["Dengeli"]["hesap"] == computed
    assert "hesap" not in baskets.save_basket("Dengeli", "kendi", ASSETS, "Dengeli")
    assert "hesap" not in baskets.save_basket("Eşit", "esit", ASSETS, computed=computed)
    for wrong in ({"yontem": "x", "gun": "2027-01-02"}, {"yontem": "risk", "gun": "dün"}):
        with pytest.raises(ValueError):
            baskets.save_basket("Yeni", "kendi", ASSETS, computed=wrong)


def test_routes_answer_and_save(tmp_path):
    def source(symbol, start, end):
        return pd.DataFrame({name: SAMPLE[symbol]["close"] for name in ("open", "high", "low", "close")}).assign(volume=1000.0)

    client = TestClient(create_app(source=source, store_root=tmp_path), base_url="http://127.0.0.1")
    body = {"yontem": "kendi", "varliklar": ASSETS, "hesap": "risk"}
    assert len(client.post("/api/baskets/weights", json=body).json()["varliklar"]) == 3
    assert client.post("/api/baskets/weights", json={**body, "varliklar": ASSETS[:1]}).status_code == 400
    saved = client.put("/api/baskets/Dengeli", json={"yontem": "kendi", "varliklar": ASSETS, "hesap": {"yontem": "risk", "gun": "2020-12-31"}})
    assert saved.json()["hesap"]["yontem"] == "risk"
