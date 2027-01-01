"""G-1531, G-1532 (bulgular-13): karma ve toplu test endeksin 2000 öncesi fiyatlarını atmaz, göstergeleri ısıtır; karma,
stratejinin neden çalışmadığını yazar. Ağa çıkılmaz (`test_default_start`in sahte fiyatları)."""

import pandas as pd
import pytest

from test_default_start import OWN, SLOW, client, first_day, post  # noqa: F401  (client: ortak düzenek)
from vela.data.history import DEFAULT_START_NOTE, SHARED_START_NOTE, warm_start
from vela.web.portfolio_api import refusal

KEYS = ("total_return", "sharpe", "max_drawdown")
RISK = {"risk": {"stop_atr": 3, "vol_target_pct": 15}}


def mix(client, *targets, **body):
    sleeves = [{"code": SLOW, "weight": 100 / len(targets), **target} for target in targets]
    return client.post("/api/strategy/portfolio", json={"sleeves": sleeves, **body}, headers=OWN)


def single(client, **body):
    return post(client, "test", symbol="^GDAXI", start="2000-01-01", **body)


@pytest.mark.parametrize("extra", [{}, RISK])
def test_an_index_in_a_mixed_portfolio_equals_its_single_test(client, extra):
    answer = mix(client, {"symbol": "^GDAXI"}, {"symbol": "SAP.DE"}, **extra).json()
    assert answer["start"] == "2000-01-03"
    alone = single(client, **extra)["metrics"]
    for key in KEYS:
        assert answer["sleeves"][0]["metrics"][key] == pytest.approx(alone[key]), key
    assert alone["total_return"] != 0


@pytest.mark.parametrize("extra", [{}, {"cross": True}, RISK])
def test_an_index_in_a_mixed_batch_equals_its_single_test(client, extra):
    batch = post(client, "batch", universe="Karışık", **extra)
    risk = {key: value for key, value in extra.items() if key == "risk"}
    alone = single(client, **risk)
    row = next(row for row in batch["rows"] if row["symbol"] == "^GDAXI")
    for key in KEYS:
        assert row[key] == pytest.approx(alone["metrics"][key]), key
    assert row["bench_total_return"] == pytest.approx(alone["benchmark"]["total_return"])
    assert batch["start"] == "2000-01-03" and batch["notes"][0] == SHARED_START_NOTE
    other = next(row for row in batch["rows"] if row["symbol"] == "SAP.DE")  # eski yılı olmayan sembol değişmez
    assert other["total_return"] == pytest.approx(post(client, "test", symbol="SAP.DE", **risk)["metrics"]["total_return"])


def test_a_mixed_list_never_measures_the_years_before_2000(client):
    """Kolun listesinde eski endeks ve yeni hisse: ortak dönem 1987'ye uzamaz, notu yazar."""
    answer = mix(client, {"universe": "Karışık"}, {"symbol": "^NDX"}).json()
    assert answer["start"] == "2000-01-03" and answer["notes"].count(SHARED_START_NOTE) == 1
    assert DEFAULT_START_NOTE not in answer["notes"]
    assert first_day(answer["curves"]["portfolio"]) >= "2000-01-03"


def test_the_reason_is_written_when_no_symbol_could_be_measured(client, monkeypatch):
    from vela.web import portfolio_api

    plain = portfolio_api.measured_frame

    def broken(frame, symbol, *rest):
        if symbol == "SAP.DE":
            raise ValueError("1 günde kapanış fiyatı sıfır ya da negatif (ilki 2020-04-20)")
        return plain(frame, symbol, *rest)

    monkeypatch.setattr(portfolio_api, "measured_frame", broken)
    answer = mix(client, {"symbol": "SAP.DE"}, {"symbol": "^GDAXI"})
    assert answer.status_code == 400
    assert answer.json()["detail"] == ("1. strateji (SAP.DE) hiçbir sembolde çalışmadı: 1 günde kapanış fiyatı sıfır ya da "
                                       "negatif (ilki 2020-04-20)")


def test_the_reason_is_written_when_the_data_could_not_be_loaded(client, monkeypatch):
    from vela.web import universe

    plain = universe.read_frame
    monkeypatch.setattr(universe, "read_frame", lambda read, symbol: (
        (None, "Veri yüklenemedi: kaynak kapalı") if symbol == "SAP.DE" else plain(read, symbol)))
    answer = mix(client, {"symbol": "^GDAXI"}, {"symbol": "SAP.DE"})
    assert answer.json()["detail"] == "2. strateji (SAP.DE): geliştirme döneminde veri yok: Veri yüklenemedi: kaynak kapalı"


def test_other_reasons_are_counted():
    assert refusal("x", {}, ["AAPL"]).detail == "x."
    assert refusal("x", {"A": "bir", "B": "iki", "C": "bir"}, ["A", "B", "C"]).detail == "x: bir (ve 1 hata daha)"


def test_warm_start_needs_old_prices():
    old = pd.DataFrame({"close": 1.0}, index=pd.bdate_range("1990-01-01", "2010-01-01"))
    new = old["2000-01-03":]
    assert warm_start({"^GDAXI": old, "^NDX": old}, ["^GDAXI", "^NDX"]) == (pd.Timestamp("1995-01-01"), DEFAULT_START_NOTE)
    assert warm_start({"^GDAXI": old, "AAPL": new}, ["^GDAXI", "AAPL"]) == (pd.Timestamp("2000-01-01"), SHARED_START_NOTE)
    assert warm_start({"^GDAXI": old}, ["^GDAXI"], native=False) == (pd.Timestamp("2000-01-01"), SHARED_START_NOTE)
    assert warm_start({"^GDAXI": new, "AAPL": new}, ["^GDAXI", "AAPL"]) == (None, None)  # eski yıllar inmemiş
    assert warm_start({"^GDAXI": old["1990-01-01":"1994-06-01"]}, ["^GDAXI"]) == (None, None)  # sınır çok eskide
