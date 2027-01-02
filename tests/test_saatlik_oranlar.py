"""G-2265, G-2266: finansal oranlar saatlik mumlarda da dolu. Ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import fundamentals_pit as pit
from vela.data.intraday import same_scale
from vela.indicators.timeframe import higher_indicator
from vela.web.app import create_app

DAYS = pd.bdate_range("2021-01-04", periods=1400, name="date")
HOURS = pd.DatetimeIndex([day + pd.Timedelta(hours=h) for day in DAYS[-400:] for h in (14, 15, 16, 17)],
                         tz="UTC", name="date")
VALUED = ("fk", "pddd", "fd_favok", "fcf_verim", "peg", "altman_z")  # piyasa değeri isteyen oranlar
RAW_PER_CLOSE = 1.25  # temettü düzeltmesi: ham kapanış düzeltilmişten yüksek


def daily_close() -> pd.Series:
    return pd.Series(100.0 + 20 * np.sin(np.arange(len(DAYS)) / 40), index=DAYS)


def daily_frame(*_):
    close = daily_close()
    return pd.DataFrame({"open": close, "high": close * 1.05, "low": close * 0.95, "close": close, "volume": 1000.0,
                         "raw_close": close * RAW_PER_CLOSE})


def hourly_frame(*_):
    """Günün son saati günlük kapanışta biter; ilk saat %2 aşağıda."""
    day_close = daily_close().reindex(HOURS.tz_localize(None).normalize()).to_numpy()
    close = pd.Series(day_close * np.tile([0.98, 0.99, 1.01, 1.0], 400), index=HOURS)
    return pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": 10.0})


def tables(symbol, first):
    ends = pd.date_range("2021-03-31", "2026-03-31", freq="QE")
    ends = ends[ends < DAYS[-1]]
    n, grow = len(ends), 1 + np.arange(len(ends)) / 20
    income = pd.DataFrame([[100.0] * n * grow, 10.0 * grow, 15.0 * grow, 40.0 * grow, 12.0 * grow],
                          index=["Total Revenue", "Net Income", "EBITDA", "Gross Profit", "EBIT"], columns=ends)
    balance = pd.DataFrame([[1000.0] * n, [100.0] * n, [50.0] * n, [20.0] * n, [2000.0] * n, [1000.0] * n, [500.0] * n,
                            [300.0] * n, [400.0] * n],
                           index=["Stockholders Equity", "Ordinary Shares Number", "Total Debt", "Cash And Cash Equivalents",
                                  "Total Assets", "Total Liabilities Net Minority Interest", "Current Assets",
                                  "Current Liabilities", "Retained Earnings"], columns=ends)
    cash = pd.DataFrame([[8.0] * n, [9.0] * n], index=["Free Cash Flow", "Operating Cash Flow"], columns=ends)
    return {"income_quarterly": income, "balance_quarterly": balance, "cashflow_quarterly": cash, "source": "Sahte"}, []


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(source=daily_frame, hourly_source=hourly_frame, store_root=tmp_path / "depo",
                                 results_db=tmp_path / "s.sqlite", fundamentals_pit_source=tables))


def points(client, name, timeframe, symbol="AAPL", **query) -> pd.Series:
    response = client.get("/api/indicator", params={"symbol": symbol, "timeframe": timeframe, "name": name, **query})
    assert response.status_code == 200, response.text
    rows = response.json()["series"][0]["points"]
    return pd.Series([r["value"] for r in rows], index=pd.to_datetime([r["time"] for r in rows], unit="s"), dtype=float)


@pytest.mark.parametrize("name", list(pit.RATIOS))
def test_every_ratio_with_daily_values_has_hourly_values(client, name):
    daily = points(client, name, "1d")
    hourly = points(client, name, "1h")
    if name in VALUED:
        assert len(daily)
    assert (len(hourly) == len(HOURS)) == (len(daily) > 0)


@pytest.mark.parametrize("name", VALUED)
def test_last_hour_of_the_day_equals_the_daily_ratio(client, name):
    daily, hourly = points(client, name, "1d"), points(client, name, "1h")
    last = hourly.groupby(hourly.index.normalize()).last()
    assert len(last) == 400
    pd.testing.assert_series_equal(last, daily.reindex(last.index), check_freq=False, rtol=1e-9)


def test_ratio_follows_the_hourly_price(client):
    hourly = points(client, "fk", "1h")
    assert hourly.iloc[-4] / hourly.iloc[-1] == pytest.approx(0.98)


@pytest.mark.parametrize("timeframe", ["2h", "4h", "1w", "1mo"])
def test_other_timeframes_end_with_the_daily_value(client, timeframe):
    assert points(client, "fk", timeframe).iloc[-1] == pytest.approx(points(client, "fk", "1d").iloc[-1])


def test_hourly_chart_in_another_currency_keeps_the_ratio(tmp_path):
    def source(symbol, *_):
        return daily_frame() / 100 if symbol.endswith("=X") else daily_frame()
    client = TestClient(create_app(source=source, hourly_source=hourly_frame, store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite", fundamentals_pit_source=tables))
    euro = points(client, "fk", "1h", currency="EUR")
    assert len(euro) == len(HOURS)
    pd.testing.assert_series_equal(euro, points(client, "fk", "1h"))


def test_percentile_on_hours_is_the_previous_days_daily_percentile(client):
    daily, hourly = points(client, "fk_yuzdelik", "1d"), points(client, "fk_yuzdelik", "1h")
    assert len(hourly) == len(HOURS)
    first = hourly.groupby(hourly.index.normalize()).first()
    expected = daily.shift(1).reindex(first.index)
    np.testing.assert_allclose(first.to_numpy(), expected.to_numpy())


OWN = {"origin": "http://127.0.0.1:8765"}
INDICATOR = '@gosterge(ad="Kendi", panel="alt")\ndef k(f, g, p):\n    return g.fk_yuzdelik()\n'


@pytest.fixture
def own_page(client):
    client.base_url, client.headers["origin"] = OWN["origin"], OWN["origin"]
    return client


@pytest.mark.parametrize("timeframe", ["1h", "4h"])
def test_percentile_in_own_indicator_code_equals_the_chart_on_hours(own_page, timeframe):
    """G-2287: saatlik geçmiş 2 yıl; kendi kodunda da yüzdelik günlük mumların 10 yıllık geçmişinden okunur."""
    saved = own_page.post("/api/custom-indicators", json={"code": INDICATOR})
    assert saved.status_code == 200, saved.text
    [item] = own_page.get("/api/custom-indicators").json()
    own, chart = points(own_page, f"ozel:{item['file']}", timeframe), points(own_page, "fk_yuzdelik", timeframe)
    assert len(chart) > 300
    pd.testing.assert_series_equal(own, chart)


@pytest.mark.parametrize("name, source", [("haftalik", "1w"), ("aylik", "1mo")])
def test_higher_percentile_in_own_code_on_hours_equals_the_chart(own_page, name, source):
    own_page.post("/api/custom-indicators", json={"code": INDICATOR.replace("g.fk", f"g.{name}.fk")})
    [item] = own_page.get("/api/custom-indicators").json()
    chart = points(own_page, "fk_yuzdelik", "1h", source_timeframe=source)
    assert len(chart) > 300
    pd.testing.assert_series_equal(points(own_page, f"ozel:{item['file']}", "1h"), chart)


def test_ready_percentile_does_not_hide_a_wrong_parameter():
    hours = bars().assign(fin_fk_yuzdelik_1w=50.0)
    assert (higher_indicator(hours, "1w", "fk_yuzdelik")["fk_yuzdelik"] == 50).all()
    with pytest.raises(ValueError, match="Bilinmeyen parametre: window"):
        higher_indicator(hours, "1w", "fk_yuzdelik", window=5)


def records():
    return pit.records_from_tables("AAPL", tables("AAPL", True)[0])


def bars(frame=None):
    return (hourly_frame() if frame is None else frame).rename(columns=str.lower)


def test_hours_before_the_filing_do_not_see_it():
    """Son dönemin rakamı değişince açıklanma gününden önceki saatler değişmez, sonrakiler değişir."""
    rows = records()[:-1]
    changed = [*rows[:-1], {**rows[-1], "values": {**rows[-1]["values"], "net_income": 999.0}}]
    day = pd.Timestamp(rows[-1]["available"], tz="UTC")
    assert HOURS[0] < day < HOURS[-1]
    a, b = (pit.on_bars(r, daily_frame(), bars=bars())["fin_fk"] for r in (rows, changed))
    pd.testing.assert_series_equal(a[a.index < day], b[b.index < day])
    assert (a[a.index >= day] != b[b.index >= day]).all()


def test_hours_do_not_see_the_close_of_their_own_day():
    """Aynı günün günlük kapanışı değişince o günün saatlik oranı değişmez."""
    daily = daily_frame()
    later = daily.copy()
    later.loc[DAYS[-1], ["close", "raw_close"]] *= 1.5
    a, b = (pit.on_bars(records(), d, bars=bars())["fin_fk"] for d in (daily, later))
    pd.testing.assert_series_equal(a, b)


def test_foreign_statement_uses_the_previous_days_rate_on_hours():
    rate = pd.DataFrame({"close": 1.0 + np.arange(len(DAYS)) / 1000}, index=DAYS)
    money = {"price": "USD", "financial": "EUR"}
    index = HOURS[-4:]
    scale = pit.money_scale("AAPL", money, "USD", pd.DataFrame({"close": 1.0}, index=index), lambda symbol: rate, previous_day=True)
    np.testing.assert_allclose(scale, 1 / rate["close"].iloc[-2])


def test_hourly_ratio_survives_a_failed_daily_download(tmp_path):
    def broken(*_):
        raise RuntimeError("kaynak yok")
    client = TestClient(create_app(source=broken, hourly_source=hourly_frame, store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite", fundamentals_pit_source=tables))
    assert points(client, "fk", "1h").empty  # ham kapanış yok: uydurma değer yok
    assert len(points(client, "net_marj", "1h")) == len(HOURS)


def test_price_ratios_are_empty_when_the_daily_file_is_from_before_a_split(tmp_path):
    """Günlük dosya 10'a bölünmeden eskiyse saatlik F/K 10 kat düşük çıkmaz, boş kalır; marjlar etkilenmez."""
    def split(*_):
        return hourly_frame() / 10
    client = TestClient(create_app(source=daily_frame, hourly_source=split, store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite", fundamentals_pit_source=tables))
    assert points(client, "fk", "1h").empty
    assert len(points(client, "net_marj", "1h")) == len(HOURS)


def test_warning_of_the_daily_table_reaches_the_hourly_chart(client):
    daily, hourly = (client.get("/api/indicator", params={"symbol": "AAPL", "timeframe": t, "name": "fk"}).json()["warning"]
                     for t in ("1d", "1h"))
    assert "Finansal veri (Sahte)" in daily and daily in hourly


def test_tables_without_a_common_day_are_not_the_same_scale():
    """Günlük dosya saatlik geçmişten eskiyse ölçek bilinmez: fiyatlı oran kurulmaz."""
    info = {"timezone": "UTC"}
    assert same_scale(bars(), daily_frame(), info)
    assert not same_scale(bars(), daily_frame().iloc[:900], info)
    assert not same_scale(bars() / 10, daily_frame(), info)


def test_missing_daily_table_is_explained_on_the_hourly_chart(tmp_path):
    def broken(*_):
        raise RuntimeError("kaynak yok")
    client = TestClient(create_app(source=broken, hourly_source=hourly_frame, store_root=tmp_path / "depo",
                                   results_db=tmp_path / "s.sqlite", fundamentals_pit_source=tables))
    warning = client.get("/api/indicator", params={"symbol": "AAPL", "timeframe": "1h", "name": "fk"}).json()["warning"]
    assert "AAPL için veri alınamadı" in warning and "Finansal veri (Sahte)" in warning
