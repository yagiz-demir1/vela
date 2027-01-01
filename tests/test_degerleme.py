"""G-521: Ucuzluk analizi: oranın kendi geçmişindeki yüzdeliği ve sektör ortancasına oranı.

Geçmiş yüzdeliği sadece o güne kadar bilinen değerlerden hesaplanır (geleceğe bakmaz). Fiyatlar ve finansal tablolar
sahte (ağa çıkılmaz).
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fundamentals_pit as pit
from vela.indicators.formula import evaluate
from vela.scan import presets, valuation
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}


# ---------- geçmiş yüzdeliği ----------

def test_percentile_of_rising_series_is_top_and_falling_is_bottom():
    index = pd.bdate_range("2015-01-01", periods=600)
    rising = valuation.history_percentile(pd.Series(np.arange(1.0, 601.0), index=index))
    falling = valuation.history_percentile(pd.Series(np.arange(600.0, 0.0, -1), index=index))
    assert rising.iloc[-1] == pytest.approx(100)
    assert falling.iloc[-1] == pytest.approx(100 / 600)


def test_percentile_needs_a_year_of_history_and_skips_zero_or_negative():
    index = pd.bdate_range("2015-01-01", periods=300)
    values = pd.Series(np.linspace(5, 15, 300), index=index)
    result = valuation.history_percentile(values)
    assert result.iloc[: valuation.MIN_HISTORY - 1].isna().all() and result.iloc[-1] == pytest.approx(100)
    values.iloc[-1] = -3.0  # zarar: F/K anlamsız
    assert np.isnan(valuation.history_percentile(values).iloc[-1])


def test_percentile_does_not_look_ahead():
    index = pd.bdate_range("2015-01-01", periods=800)
    rng = np.random.default_rng(3)
    values = pd.Series(rng.uniform(5, 20, 800), index=index)
    full = valuation.history_percentile(values)
    cut = valuation.history_percentile(values.iloc[:500])
    pd.testing.assert_series_equal(full.iloc[:500], cut)


def test_percentile_window_is_ten_years():
    assert valuation.WINDOW == 2520


# ---------- karar ----------

def ratio(pct=None, rel=None):
    return {"value": 10.0, "percentile": pct, "years": 8.0, "sector_median": 12.0, "sector_n": 5, "relative": rel}


@pytest.mark.parametrize("ratios, verdict", [
    ({"fk": ratio(10, 0.6), "pddd": ratio(20, 0.9)}, "ucuz"),
    ({"fk": ratio(90, 1.5), "pddd": ratio(80, 1.0)}, "pahali"),
    ({"fk": ratio(10, 1.5)}, "karisik"),
    ({"fk": ratio(50, 1.0), "pddd": ratio(40, 1.1)}, "notr"),
    ({"fk": ratio(10, None)}, "veri_az"),
    ({"fk": ratio(None, None)}, "veri_az"),
])
def test_verdict_rules(ratios, verdict):
    assert valuation.verdict(ratios)["key"] == verdict


# ---------- formül ----------

def test_percentile_functions_in_formula_and_they_fetch_data():
    index = pd.bdate_range("2015-01-01", periods=400)
    frame = pd.DataFrame({"close": 1.0, "open": 1.0, "high": 1.0, "low": 1.0, "volume": 1.0}, index=index)
    for name in pit.COLUMNS:
        frame[name] = np.nan
    frame["fin_fk"] = np.linspace(20, 5, 400)  # ucuzluyor: bugünkü F/K geçmişin en düşüğü
    assert bool(evaluate("fk_yuzdelik() < 5", frame).iloc[-1])
    assert pit.mentions("fk_yuzdelik() < 20") and pit.mentions("pddd_yuzdelik() < 20")
    assert pit.mentions("fd_favok_yuzdelik() > 80")


def test_menu_has_history_percentile_presets():
    group = next(g for g in presets.catalog() if g["name"] == "Temel rasyolar")
    formulas = [presets.render(i["id"], [p["default"] for p in i["params"]]) for i in group["items"]]
    for name in ("fk_yuzdelik", "pddd_yuzdelik", "fd_favok_yuzdelik"):
        assert any(name in formula for formula in formulas)


# ---------- API ----------

QUARTERS = pd.date_range("2012-03-31", "2025-09-30", freq="QE")


ENDS: dict[str, str] = {}  # sembol → verinin bittiği gün (borsadan çıkmış; testler doldurur)


def prices(ticker, start, end):
    index = pd.bdate_range("2012-01-02", ENDS.get(ticker, "2025-12-31"), name="date")
    close = np.full(len(index), 100.0)
    if ticker == "GARAN.IS":  # son yıl fiyat yarıya iner: F/K hem geçmişine hem sektöre göre düşer
        close[-260:] = 50.0
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e6,
                         "raw_close": close}, index=index)


def fundamentals(symbol, first):
    net = [30.0] * len(QUARTERS)  # bütün bankalar aynı kâr: GARAN'ın F/K'sı sadece fiyatla düşer
    income = pd.DataFrame([[400.0] * len(QUARTERS), net], index=["Total Revenue", "Net Income"], columns=QUARTERS)
    balance = pd.DataFrame([[1000.0] * len(QUARTERS), [100.0] * len(QUARTERS)],
                           index=["Stockholders Equity", "Ordinary Shares Number"], columns=QUARTERS)
    return {"income_quarterly": income, "balance_quarterly": balance, "source": "Sahte"}, []


@pytest.fixture
def client(tmp_path):
    ENDS.clear()
    app = create_app(source=prices, store_root=tmp_path / "depo", fundamentals_pit_source=fundamentals)
    return TestClient(app, base_url=BASE)


def test_valuation_api_compares_with_history_and_sector(client):
    response = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS", "GC=F"]}, headers=OWN)
    assert response.status_code == 200, response.text
    data = response.json()
    row = next(r for r in data["rows"] if r["symbol"] == "GARAN.IS")
    fk = row["ratios"]["fk"]
    assert row["sector"] == "Banka"
    assert fk["percentile"] is not None and fk["percentile"] < 25  # son yılın F/K'sı geçmişinin en düşüğü
    assert fk["years"] >= 9
    assert fk["sector_n"] >= 3 and fk["relative"] < 0.8
    assert row["ratios"]["fd_favok"]["value"] is None  # FAVÖK yok (banka)
    assert row["verdict"]["key"] == "ucuz"
    assert "GC=F" in data["errors"]  # hisse değil
    assert set(data["rules"]) >= {"cheap_percentile", "expensive_percentile", "cheap_relative", "expensive_relative",
                                  "min_peers"}


def test_valuation_api_limits_symbol_count(client):
    many = [f"S{i}" for i in range(valuation.MAX_SYMBOLS + 1)]
    assert client.post("/api/scan/valuation", json={"symbols": many}, headers=OWN).status_code == 422
    assert client.post("/api/scan/valuation", json={"symbols": []}, headers=OWN).status_code == 422


@pytest.mark.parametrize("freq, per_year", [("B", 252), ("W-FRI", 52), ("ME", 12)])
def test_percentile_indicator_window_follows_bar_size(freq, per_year):
    from vela.indicators.fundamental_ratios import bars_per_year
    from vela.indicators import registry
    index = pd.date_range("2010-01-01", "2025-12-31", freq=freq)
    assert bars_per_year(index) == per_year
    frame = pd.DataFrame({"close": 1.0}, index=index)
    frame["fin_fk"] = np.linspace(20, 5, len(index))
    result = registry.compute("fk_yuzdelik", frame)["fk_yuzdelik"]
    assert result.iloc[: per_year - 1].isna().all() and result.iloc[per_year:].notna().all()  # 1 yıl sonra başlar
    assert result.iloc[-1] < 5


def test_hourly_bars_per_year_counts_bars_in_a_day():
    from vela.indicators.fundamental_ratios import bars_per_year
    index = pd.DatetimeIndex([pd.Timestamp(f"2026-11-0{d} {h}:00") for d in range(2, 7) for h in range(10, 17)])
    assert bars_per_year(index) == 252 * 7


def test_stale_peer_is_left_out_of_the_sector_median(client):
    from vela.data.fundamentals import peer_symbols
    peers = peer_symbols("GARAN.IS", limit=valuation.PEER_LIMIT)
    ENDS[peers[0]] = "2020-06-30"  # borsadan çıkmış: son mumu yıllar önce (ilk indirmeden önce ayarlanır)
    data = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS", peers[0]]}, headers=OWN).json()
    assert data["rows"][0]["ratios"]["fk"]["sector_n"] == len(peers) - 1
    assert "güncel değil" in data["errors"][peers[0]]


def test_total_download_is_limited(client, monkeypatch):
    monkeypatch.setattr(valuation, "MAX_TOTAL", 3)
    data = client.post("/api/scan/valuation", json={"symbols": ["GARAN.IS"]}, headers=OWN).json()
    assert data["rows"][0]["ratios"]["fk"]["sector_n"] == 2  # 1 seçilen + 2 benzer


def test_inflation_accounting_firm_is_compared_only_with_its_restated_history():
    """G-1202: BIST'te enflasyon muhasebesiyle PD/DD basamak yaptı (TCELL 1,0–3,9 → 0,5–1,2). Eski nominal dönemle
    karşılaştırınca her hisse "tarihinin en ucuzu" (%0) çıkıyordu; karşılaştırma ilk tutarlı bilançodan başlar."""
    days = pd.bdate_range("2015-01-01", periods=2900)
    values = np.where(days < pd.Timestamp("2024-07-02"), 3.0, np.linspace(0.6, 1.2, len(days)))  # sonrası yükseliyor
    frame = pd.DataFrame({"fin_pddd": values}, index=days)
    assert valuation.current(frame, "pddd")["percentile"] < 30  # eski dönemle: ucuz görünür
    frame.attrs[valuation.COMPARABLE_FROM] = "2024-07-02"
    got = valuation.current(frame, "pddd")
    assert got["percentile"] == 100 and got["since"] == "2024-07-02" and got["years"] < 3
    assert valuation.COMPARABLE_FROM == pit.COMPARABLE_FROM
    records = [{"end": "2023-06-30", "available": "2023-08-30", "money": {"balance": "2023-06"}},
               {"end": "2024-03-31", "available": "2024-07-02", "money": {"balance": "2024-03"}},
               {"end": "2024-06-30", "available": "2024-09-30", "money": {"balance": "2024-06"}}]
    assert pit.comparable_from(records) == "2024-07-02"
    assert pit.comparable_from([{"end": "2024-03-31", "available": "2024-07-02"}]) is None  # banka: enflasyon muhasebesi yok


def test_scan_percentile_function_uses_the_same_split_as_the_analysis():
    """G-1202: `pddd_yuzdelik()` de dönemleri ayrı karşılaştırır; tarama ile ucuzluk analizi aynı sayıyı verir."""
    days = pd.bdate_range("2015-01-01", periods=2900)
    values = np.where(days < pd.Timestamp("2024-07-02"), 3.0, np.linspace(0.6, 1.2, len(days)))
    frame = pd.DataFrame({"close": 1.0, "fin_pddd": values}, index=days)
    frame.attrs[valuation.COMPARABLE_FROM] = "2024-07-02"
    got = valuation.regime_percentile(frame["fin_pddd"], "2024-07-02")
    assert got.iloc[-1] == 100 and len(got) == len(frame) and got.index.equals(frame.index)
    assert got[days < pd.Timestamp("2024-07-02")].iloc[-1] == pytest.approx(50, abs=1)  # eski dönem kendi içinde
    assert evaluate("pddd_yuzdelik()", frame).iloc[-1] == pytest.approx(valuation.current(frame, "pddd")["percentile"])
