"""G-2316: Sepet ve Geçmiş sayfalarının hesap yolları."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.web.app import create_app
from vela.web.baskets_api import HistoryRequest, RiskRequest, history_view, risk_view

DAYS = pd.bdate_range("2015-01-01", "2020-12-31")


def _frame(seed, first="2015-01-01", drift=0.0003):
    steps = np.random.default_rng(seed).normal(drift, 0.01, len(DAYS))
    frame = pd.DataFrame({"close": 50 * np.exp(np.cumsum(steps))}, index=DAYS)
    return frame[frame.index >= first]


FRAMES = {"AAPL": _frame(1), "MSFT": _frame(2, "2016-05-02"), "EUNL.DE": _frame(3), "SXR8.DE": _frame(5, "2016-03-01"),
          "EURUSD=X": pd.DataFrame({"close": 1.1}, index=DAYS), "USDTRY=X": pd.DataFrame({"close": 3.0}, index=DAYS)}
OWN = [{"sembol": "AAPL", "pay": 70}, {"sembol": "MSFT", "pay": 30}]


def _history(**change):
    return history_view(HistoryRequest(**{"yontem": "kendi", "varliklar": OWN, "para": "EUR", "baslangic": 1000, "aylik": 100, **change}),
                        FRAMES.__getitem__)


def test_history_answers_every_part_of_the_page():
    found = _history()
    assert (found["ilk"], found["son"]) == ("2016-05-02", "2020-12-31")
    assert found["en_genc"] == {"sembol": "MSFT", "gun": "2016-05-02"} and found["bitti"] is None
    assert set(found["degerler"]) == set(found["ozet"]) == {"sepet", "esit", "dunya"}
    assert {len(series) for series in (*found["degerler"].values(), *found["endeksler"].values(), found["yatirilan"])} == {len(found["gunler"])}
    assert found["yatirilan"][-1] == 1000 + 55 * 100 and len({numbers["paid"] for numbers in found["ozet"].values()}) == 1
    assert found["aylar"][0]["year"] == 2016 and found["dususler"][0]["depth"] < 0
    assert sum(row["son"] for row in found["varliklar"]) == pytest.approx(1) and found["ozet"]["sepet"]["costs"] > 0


def test_later_start_and_currency_change_the_calculation():
    assert _history(bas="2018-01-01")["ilk"] == "2018-01-01"
    euro, lira = _history(), _history(para="TRY")
    assert lira["ozet"]["sepet"]["time_weighted"] == pytest.approx(euro["ozet"]["sepet"]["time_weighted"])  # kurlar sabit


def test_equal_basket_has_no_second_equal_line():
    assert set(_history(yontem="esit")["degerler"]) == {"sepet", "dunya"}


def test_world_fund_that_starts_later_is_left_out_with_its_first_day():
    late = {**FRAMES, "EUNL.DE": _frame(3, "2017-01-02")}
    found = history_view(HistoryRequest(yontem="kendi", varliklar=OWN, baslangic=100), late.__getitem__)
    assert "dunya" not in found["degerler"] and found["dunya"]["ilk"] == "2017-01-02"


def test_missing_world_prices_do_not_hide_the_basket():
    def read(symbol):
        if symbol == "EUNL.DE":
            raise ConnectionError("kaynak yok")
        return FRAMES[symbol]

    found = history_view(HistoryRequest(yontem="kendi", varliklar=OWN, baslangic=100), read)
    assert set(found["degerler"]) == {"sepet", "esit"} and found["dunya"]["hata"] is True and _history()["dunya"]["hata"] is False


def test_asset_with_no_share_does_not_shorten_the_period():
    found = _history(varliklar=[{"sembol": "AAPL", "pay": 100}, {"sembol": "MSFT", "pay": 0}])
    assert found["ilk"] == "2015-01-01" and [row["sembol"] for row in found["varliklar"]] == ["AAPL"]


def test_risk_view_shares_add_up_and_short_history_is_empty():
    found = risk_view(RiskRequest(yontem="kendi", varliklar=OWN), FRAMES.__getitem__)["risk"]
    assert sum(row["risk"] for row in found["varliklar"]) == pytest.approx(1) and found["hafta"] == 156
    assert found["birlikte"][0][0] == 1 and found["birlikte"][0][1] == found["birlikte"][1][0]
    young = {**FRAMES, "MSFT": _frame(2, "2020-06-01")}
    assert risk_view(RiskRequest(yontem="kendi", varliklar=OWN), young.__getitem__)["risk"] is None


def test_routes_answer_and_name_the_mistake(tmp_path):
    def source(symbol, start=None, end=None, **_):
        frame = FRAMES[symbol]
        return pd.DataFrame({name: frame["close"] for name in ("open", "high", "low", "close")}).assign(volume=1000.0)

    client = TestClient(create_app(source=source, store_root=tmp_path), base_url="http://127.0.0.1")
    body = {"yontem": "kendi", "varliklar": OWN, "para": "EUR", "aylik": 50}
    assert client.post("/api/baskets/history", json=body).json()["ozet"]["sepet"]["paid"] > 0
    assert client.post("/api/baskets/risk", json=body).json()["risk"]["hafta"] == 156
    wrong = client.post("/api/baskets/history", json={**body, "aylik": 0})
    assert wrong.status_code == 400 and "0'dan büyük" in wrong.json()["detail"]


def test_first_purchase_cost_is_in_the_tables_like_in_the_summary():
    flat = {name: pd.DataFrame({"close": 10.0}, index=DAYS) for name in FRAMES}
    found = history_view(HistoryRequest(yontem="kendi", varliklar=[{"sembol": "AAPL", "pay": 100}], para="USD", baslangic=1000), flat.__getitem__)
    lost = found["ozet"]["sepet"]["max_drawdown"]
    assert lost < 0 and found["dususler"][0]["depth"] == pytest.approx(lost, abs=1e-6)
    assert found["aylar"][0]["months"][0] == pytest.approx(lost, abs=1e-6)
