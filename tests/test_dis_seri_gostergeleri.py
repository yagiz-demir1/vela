"""11.12: faiz, enflasyon ve reel faiz serileri gösterge olarak (grafik alt paneli, formül, kural, strateji kodu).

Değerler `vela.data.external.on_bars` ile aynıdır: her gün o gün bilinen değer (geleceğe bakılmaz).
"""

import pandas as pd
import pytest

from vela.data import external
from vela.indicators import formula, registry
from vela.indicators.external_series import INDICATORS


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    rates = tmp_path / "faiz"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\n2026-01-01,40.0\n2026-03-04,45.0\n", encoding="utf-8")
    macro = tmp_path / "makro"
    macro.mkdir()
    rows = [f"{p.date()},{100 * 1.02 ** i!r},{(p + pd.Timedelta(days=45)).date()}"
            for i, p in enumerate(pd.date_range("2024-01-01", "2026-01-01", freq="MS"))]
    (macro / "tufe_tr.csv").write_text("period,value,published\n" + "\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(rates))
    monkeypatch.setenv("VELA_MAKRO_DIR", str(macro))
    return {"rates_dir": rates, "macro_dir": macro}


def _prices(start="2026-02-25", periods=10):
    index = pd.bdate_range(start, periods=periods)
    close = pd.Series(range(100, 100 + periods), index=index, dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_every_external_series_is_a_panel_indicator():
    names = {item["name"] for item in (*external.available(), *external.daily_available())}
    assert {series for series in INDICATORS.values()} == names
    for name in INDICATORS:
        defn = registry.get(name)
        assert defn.display == "panel"
        assert defn.param_specs == {}
        assert defn.title


def test_indicator_matches_known_on_the_day_value(dirs):
    prices = _prices()
    out = registry.compute("faiz_try", prices)
    expected = external.on_bars("faiz:TRY", prices.index, **dirs)
    assert out.iloc[:, 0].tolist() == expected.tolist()
    assert out.loc["2026-03-03"].iloc[0] == 40.0  # karar günü 04.03; önceki gün eski faiz
    assert out.loc["2026-03-04"].iloc[0] == 45.0


def test_real_rate_uses_published_inflation_only(dirs):
    prices = _prices()
    real = registry.compute("reel_try", prices).iloc[:, 0]
    expected = external.on_bars("reel:TRY", prices.index, **dirs)
    pd.testing.assert_series_equal(real, expected, check_names=False)


def test_no_lookahead_when_data_is_cut(dirs):
    prices = _prices(periods=30)
    full = registry.compute("reel_try", prices).iloc[:, 0]
    for cut in (5, 12, 20):
        part = registry.compute("reel_try", prices.iloc[:cut]).iloc[:, 0]
        pd.testing.assert_series_equal(part, full.iloc[:cut])


def test_formula_can_use_external_series(dirs):
    prices = _prices()
    signal = formula.evaluate("faiz_try() > 42", prices)
    assert not signal.loc["2026-03-03"]
    assert signal.loc["2026-03-04"]
    both = formula.evaluate("close > sma(close, 2) and enflasyon_tr() > 0", prices)
    assert both.dtype == bool


def test_python_strategy_code_can_use_external_series(dirs):
    from vela.strategies.python_strategy import ProxyG

    prices = _prices()
    g = ProxyG(prices)
    assert g.faiz_try().tolist() == registry.compute("faiz_try", prices).iloc[:, 0].tolist()


def test_rule_builder_can_use_external_series(dirs):
    from vela.strategies.rules import IndicatorSpec, Rule, rule_signal

    prices = _prices()
    signal = rule_signal(prices, Rule(IndicatorSpec("faiz_try"), ">", 42.0))
    assert not signal.loc["2026-03-03"]
    assert signal.loc["2026-03-04"]


def test_api_lists_and_computes_external_series(dirs, tmp_path):
    from fastapi.testclient import TestClient

    from vela.web.app import create_app

    prices = _prices(periods=30)
    app = create_app(source=lambda ticker, start, end: prices, store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    listed = {item["name"]: item for item in client.get("/api/indicators").json()}
    assert listed["reel_usd"]["display"] == "panel"
    assert listed["faiz_try"]["title"].startswith("Politika faizi")
    body = client.get("/api/indicator", params={"symbol": "THYAO.IS", "timeframe": "1d", "name": "faiz_try"})
    assert body.status_code == 200, body.text
    values = [point["value"] for point in body.json()["series"][0]["points"]]
    assert values[0] == 40.0 and values[-1] == 45.0


def test_rate_indicators_know_the_old_decisions_but_the_aligned_table_keeps_its_real_rates(tmp_path, monkeypatch):
    """G-1033: `faiz_eur` ve `reel_eur` ilk yıllarda boş kalıp stratejiyi sessizce susturmaz; nedensellik tablosu değişmez."""
    (tmp_path / "faiz" / "gecmis").mkdir(parents=True)
    (tmp_path / "faiz" / "EUR.csv").write_text("date,annual_pct\n2014-06-11,-0.10\n", encoding="utf-8")
    (tmp_path / "faiz" / "gecmis" / "EUR.csv").write_text("date,annual_pct\n1998-12-09,3.00\n1999-01-01,2.00\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path / "faiz"))
    days = pd.DatetimeIndex(["1998-12-08", "1998-12-09", "2005-01-03", "2014-06-11"])
    prices = pd.DataFrame({c: 1.0 for c in ("open", "high", "low", "close", "volume")}, index=days)
    values = registry.compute("faiz_eur", prices).iloc[:, 0]
    assert pd.isna(values.iloc[0]) and values.tolist()[1:] == [3.0, 2.0, -0.1]  # karardan önceki gün bilinmez
    assert external.on_bars("faiz:EUR", days).isna().tolist() == [True, True, True, False]
