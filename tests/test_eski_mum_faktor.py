"""Arayüz avı 3. tur (G-1240…G-1244): düz eski mumlar, BIST serbest nakdi, tablo para birimi, finans şirketleri, küçükler."""

import json
import os
import threading
import time

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from test_factor_api import BASE, OWN
from test_fundamentals import isyatirim_fake, industrial
from test_fundamentals_pit import EIGHT, daily_prices, record
from test_research_api import start, wait_done
from vela.data import corporate_actions, finansal_gece, fundamentals, intraday, news, ratio_history
from vela.data import fundamentals_pit as pit
from vela.data.symbols import is_financial
from vela.indicators import coverage
from vela.web.app import _fx_readers, create_app

PLAIN = '@strateji(ad="Ortalama")\ndef u(f, g, p):\n    o = g.sma(50)\n    return f.close > o, f.close < o\n'


# ---------- G-1240: düz mumlar ----------

def bars(first="1987-12-30", flat_until="1993-12-13", last="2006-12-29"):
    index = pd.bdate_range(first, last, name="date")
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0.0002, 0.012, len(index)))), index=index)
    wide = np.where(index > pd.Timestamp(flat_until), 0.004, 0.0)
    return pd.DataFrame({"open": close, "high": close * (1 + wide), "low": close * (1 - wide), "close": close, "volume": 0.0})


def test_flat_candles_warn_in_the_period_and_in_the_warm_up_year():
    frames = {"^GDAXI": bars()}
    note, = coverage.flat_notes(frames, "1988-06-01")
    assert note.startswith("Eksik veri: ^GDAXI mumları 30.12.1987 ile 13.12.1993 arasında düz")
    assert "başlangıç gününü 14.12.1994 ya da sonrası" in note
    assert coverage.flat_notes(frames, "1994-06-01") == [note]  # ısınma yılı düz mumlara giriyor
    assert coverage.flat_notes(frames, "1994-12-14") == [] == coverage.flat_notes(frames, "1995-01-01")


def test_flat_note_ignores_thin_trading_and_groups_symbols():
    halted = bars(flat_until="1980-01-01")
    halted.iloc[1000:1040, [0, 1, 2]] = halted["close"].iloc[1000:1040].to_numpy()[:, None]  # 40 gün: tavan serisi
    assert coverage.flat_notes({"A": halted}, "1988-06-01") == []
    assert coverage.flat_notes({"A": halted[["close"]]}, "1988-06-01") == []
    assert len(coverage.flat_notes({"A": bars(), "B": bars()}, "1990-01-01")) == 1


@pytest.mark.parametrize("flat_until,count", [("1996-12-31", 1), ("1993-12-13", 0)])  # varsayılan başlangıç 1995
@pytest.mark.parametrize("path,body", [
    ("test", {"symbol": "^GDAXI", "code": PLAIN}), ("batch", {"universe": "Benim", "code": PLAIN}),
    ("portfolio", {"sleeves": [{"code": PLAIN, "symbol": "^GDAXI", "weight": 50}, {"code": PLAIN, "symbol": "^GDAXI", "weight": 50}]})])
def test_every_test_page_warns_about_flat_candles(tmp_path, monkeypatch, path, body, flat_until, count):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2005-01-01")
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))
    source = lambda ticker, start, end: bars(flat_until=flat_until).loc[start:end]  # noqa: E731
    client = TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=str(tmp_path / "s.sqlite")),
                        base_url=BASE)
    client.put("/api/watchlists/Benim", json={"symbols": ["^GDAXI"]}, headers=OWN)
    answer = client.post(f"/api/strategy/{path}", json=body, headers=OWN)
    assert answer.status_code == 200, answer.text
    assert sum("arasında düz" in note for note in answer.json()["notes"]) == count


def test_workshop_warns_about_flat_candles_only_with_an_early_start(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2005-01-01")
    source = lambda ticker, start, end: bars().loc[start:end]  # noqa: E731
    client = TestClient(create_app(source=source, store_root=tmp_path / "d", results_db=str(tmp_path / "s.sqlite")),
                        base_url=BASE)

    def missing(day):
        answer = start(client, universe="", symbols=["^GDAXI"], source="kendi", code=PLAIN, budget=1, start=day)
        return wait_done(client, answer.json()["session_id"])["candidates"][0]["result"].get("missing", [])
    assert ["arasında düz" in note for note in missing("1990-01-02")] == [True] and missing("1995-01-02") == []


# ---------- G-1241: BIST serbest nakdi ----------

def test_isyatirim_free_cash_is_operating_cash_plus_capex():
    """THYAO 2025: işletme nakdi 231, harcama −95,5, bütün yatırım faaliyeti −179,85; 4CB (eski satır) 51,15."""
    values = {**industrial(1), "4C": 231.0, "4CAI": -95.5, "4CAK": -179.85, "4CB": 51.15}
    without = {key: value for key, value in {**values, "4C": 200.0, "4CB": 90.0}.items() if key != "4CAI"}
    raw = fundamentals.isyatirim_tables("THYAO", fetch=isyatirim_fake({"XI_29": {(2025, 12): values, (2024, 12): without}}),
                                        today=pd.Timestamp("2026-12-08").date())
    row = raw["cashflow_annual"].loc["Free Cash Flow"]
    assert row[pd.Timestamp("2025-12-31")] == 135.5 and row[pd.Timestamp("2024-12-31")] == 200.0


def test_old_bist_cash_record_is_downloaded_once_and_replaced(tmp_path):
    def source(symbol, first):
        asked.append(first)
        table = pd.DataFrame({pd.Timestamp("2025-12-31"): [100.0, 135.5]}, index=["Net Income", "Free Cash Flow"])
        shares = pd.DataFrame({pd.Timestamp("2025-12-31"): [10.0]}, index=["Ordinary Shares Number"])
        return {"income_annual": table.iloc[:1], "cashflow_annual": table.iloc[1:], "balance_annual": shares,
                "source": "İş Yatırım"}, []
    asked, path = [], tmp_path / finansal_gece.FILE
    now = pd.Timestamp("2026-12-24 01:00").to_pydatetime()
    finansal_gece.run(path, ["THYAO.IS"], source=source, now=now)
    data = finansal_gece.read(path)
    saved = data["symbols"]["THYAO.IS"]
    assert saved["cash_rule"] == pit.CASH_RULE and not pit._old_cash("THYAO.IS", saved)
    saved.pop("cash_rule")  # düzeltmeden önceki kayıt
    saved["records"][0]["values"]["free_cash_flow"] = 51.15
    assert pit._old_cash("THYAO.IS", saved) and not pit.complete("THYAO.IS", saved)
    assert not pit._old_cash("AAPL", saved)


# ---------- G-1242: tablo para birimi ----------

def fx(first="2023-01-02", start=1.0, end=2.0):
    index = pd.bdate_range(first, "2025-06-30")
    return pd.DataFrame({"close": np.linspace(start, end, len(index))}, index=index)


def usd_scale(prices, read=lambda symbol: fx(), currency=None):
    return pit.money_scale("SHEL.L", currency or {"price": "GBp", "financial": "USD"}, "GBP", prices, read)


def test_foreign_statements_use_each_days_rate():
    prices = daily_prices(price=1000.0)  # peni
    scale = usd_scale(prices)
    assert np.allclose(scale, fx()["close"].reindex(prices.index).to_numpy() * 0.01)
    ratios, pounds = pit.on_bars(EIGHT, prices, scale), pit.on_bars(EIGHT, prices, 0.01)
    assert np.allclose(ratios["fin_fk"], pounds["fin_fk"] * fx()["close"], equal_nan=True)
    assert ratios["fin_fk"].notna().sum() > 200 and ratios["fin_net_marj"].equals(pounds["fin_net_marj"])


def test_rates_after_the_day_do_not_change_its_ratio():
    prices, day = daily_prices(price=1000.0), pd.Timestamp("2024-09-02")

    def changed(symbol):
        table = fx()
        table.loc[table.index > day, "close"] *= 5
        return table
    before = pit.on_bars(EIGHT, prices, usd_scale(prices))["fin_fk"].loc[:day]
    after = pit.on_bars(EIGHT, prices, usd_scale(prices, changed))["fin_fk"].loc[:day]
    assert before.notna().any() and before.equals(after)


def test_without_a_rate_the_ratio_stays_empty():
    prices = daily_prices()

    def broken(symbol):
        raise ValueError("kur yok")
    assert usd_scale(prices, broken) is None
    assert usd_scale(prices, currency={"price": "GBp", "financial": "GEL"}) is None  # BGEO: lari tanımlı değil
    late = usd_scale(prices, lambda symbol: fx("2024-01-01"))
    assert np.isnan(late[0]) and np.isfinite(late[-1])  # kur başlamadan önceki gün boş


def test_same_currency_does_not_read_rates():
    def never(symbol):
        raise AssertionError("kur okunmamalı")
    assert usd_scale(daily_prices(), never, {"price": "GBp", "financial": "GBP"}) == 0.01


def test_attach_history_and_inputs_agree_on_converted_value(tmp_path):
    prices = daily_prices(price=1000.0)
    data = {"symbol": "SHEL.L", "records": EIGHT, "source": "Sahte", "updated": None,
            "currency": {"price": "GBp", "financial": "USD"}}
    (tmp_path / "SHEL.L_pit.json").write_text(json.dumps(data), encoding="utf-8")
    table, _ = pit.attach("SHEL.L", prices, True, cache_dir=tmp_path, currency="GBP", read_fx=lambda symbol: fx())
    inputs = {row["key"]: row["value"] for row in pit.ratio_inputs("SHEL.L", prices, "fk", tmp_path, "GBP", lambda symbol: fx())}
    assert inputs["piyasa_degeri"] == pytest.approx(1000.0 * 0.01 * 100 * 2.0)  # son kur 2
    assert table["fin_fk"].iloc[-1] == pytest.approx(inputs["piyasa_degeri"] / inputs["net_kar"])
    built = ratio_history.build("SHEL.L", prices, data, "GBP", lambda symbol: fx())
    assert built["note"] == ratio_history.CONVERTED and built["series"]["fk"][-1] == pytest.approx(table["fin_fk"].iloc[-1], rel=1e-4)
    empty, _ = pit.attach("SHEL.L", prices, True, cache_dir=tmp_path, currency="GBP")
    assert ratio_history.build("SHEL.L", prices, data, "GBP")["note"] == ratio_history.NO_RATE
    assert pit.why_missing("SHEL.L", empty, "fk") == "Tablo başka para biriminde ve kuru yok: oran hesaplanamadı."


def test_missing_reason_is_the_real_one():
    index = pd.bdate_range("2025-01-01", periods=3)
    known = pd.DataFrame({"close": 1.0, "fin_net_marj": -0.1, "fin_fk": np.nan}, index=index)
    assert pit.why_missing("AAPL", known, "fk") == "Zarar açıkladı: oran hesaplanamaz."
    assert pit.why_missing("AAPL", known[["close"]], "fk") == "Finansal veri yok."
    assert pit.why_missing("ALV.DE", known, "fcf_verim").startswith("Finans şirketi:")
    assert pit.why_missing("AAPL", known, "fcf_verim").startswith("Bu oran bugün yok")


# ---------- G-1243: finans şirketleri ve geciken nakit akışı ----------

@pytest.mark.parametrize("symbol,expected", [("ALV.DE", True), ("LGEN.L", True), ("BARC.L", True), ("GARAN.IS", True),
                                             ("KCHOL.IS", True), ("SAHOL.IS", True), ("6178.T", True), ("4755.T", True), ("8267.T", True), ("BRK-B", True), ("SAP.DE", False),
                                             ("THYAO.IS", False), ("V", False), ("YOK.XX", False)])
def test_financial_firms_are_recognised(symbol, expected):
    assert is_financial(symbol) is expected


def cash_record(end, kind, available, cash, **values):
    return record(end, kind, available, free_cash_flow=cash, **{"net_income": 10.0, "revenue": 100.0, "equity": 1000.0,
                                                               "shares": 100.0, **values})


def test_financial_firm_has_no_cash_yield_but_keeps_other_ratios(tmp_path):
    records = [cash_record("2024-12-31", "A", "2025-02-15", 80.0)]
    for symbol in ("ALV.DE", "SAP.DE"):
        data = {"symbol": symbol, "records": records, "currency": {"price": "EUR", "financial": "EUR"}}
        (tmp_path / f"{symbol}_pit.json").write_text(json.dumps(data), encoding="utf-8")
    insurer, other = (pit.attach(symbol, daily_prices(), True, cache_dir=tmp_path, currency="EUR")[0].iloc[-1]
                      for symbol in ("ALV.DE", "SAP.DE"))
    assert np.isnan(insurer["fin_fcf_verim"]) and other["fin_fcf_verim"] == pytest.approx(8.0)
    assert insurer["fin_fk"] == other["fin_fk"] > 0


def test_late_cash_flow_uses_the_newest_known_year_for_three_quarters():
    year = cash_record("2024-12-31", "A", "2025-02-15", 80.0)
    ends = pd.date_range("2024-03-31", "2025-12-31", freq="QE")
    quarters = [cash_record(end.date().isoformat(), "Q", (end + pd.Timedelta(days=40)).date().isoformat(), None) for end in ends]

    def cash(day):
        return pit.state_at([year, *quarters], pd.Timestamp(day).date())["flows"]["free_cash_flow"]
    assert cash("2025-02-14") is None  # yıllık rapor henüz açıklanmadı
    assert cash("2025-05-15") == 80.0 and cash("2025-11-15") == 80.0  # 1 ve 3 çeyrek geride
    assert cash("2026-02-15") is None  # 4 çeyrek geride: eski sayılır


# ---------- Finansallar kartı ----------

def card(symbol, info, read_fx=None):
    column = [pd.Timestamp("2025-12-31")]
    raw = {"income_annual": pd.DataFrame([[1000.0], [50.0], [90.0], [np.nan]], columns=column,
                                         index=["Total Revenue", "Net Income", "Normalized EBITDA", "EBITDA"]),
           "cashflow_annual": pd.DataFrame([[120.0]], columns=column, index=["Free Cash Flow"]),
           "balance_annual": pd.DataFrame([[500.0]], columns=column, index=["Stockholders Equity"]), "info": info}
    return fundamentals.get_financials(symbol, source=lambda _: raw, cache_dir=None, max_age_days=0, read_fx=read_fx)


@pytest.fixture
def no_cache(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_card_divides_cash_by_value_in_the_same_currency(no_cache):
    info = {"marketCap": 1000.0, "currency": "GBp", "financialCurrency": "USD", "trailingAnnualDividendYield": 0.0004}
    assert card("SHEL.L", info, lambda symbol: fx())["stats"]["fcf_yield"] == pytest.approx(120 / 2000)
    assert card("SHEL.L", info)["stats"]["fcf_yield"] is None  # kur yok: yanlış oran yerine boş
    same = card("ULVR.L", {**info, "financialCurrency": "GBP"})["stats"]
    assert same["fcf_yield"] == pytest.approx(0.12) and same["market_cap"] == 1000.0


def test_card_without_a_rate_is_retried_soon(tmp_path):
    def broken(symbol):
        raise ValueError("indirilemedi")
    raw = {"income_annual": pd.DataFrame([[1.0]], columns=[pd.Timestamp("2025-12-31")], index=["Total Revenue"]),
           "info": {"marketCap": 1000.0, "currency": "GBp", "financialCurrency": "USD"}}
    calls = []

    def read(minutes_old, read_fx):
        path = tmp_path / "SHEL.L_annual.json"
        if path.is_file():
            os.utime(path, (time.time() - minutes_old * 60,) * 2)
        return fundamentals.get_financials("SHEL.L", source=lambda s: calls.append(s) or raw, cache_dir=tmp_path, read_fx=read_fx)
    assert read(0, broken)["rate_failed"]
    read(5, broken)
    assert len(calls) == 1  # her açılışta yeniden indirilmez
    assert "rate_failed" not in read(11, lambda symbol: fx()) and len(calls) == 2
    read(60, broken)
    assert len(calls) == 2


def test_rate_is_refreshed_only_when_a_ratio_is_asked_and_failure_is_remembered():
    asked, stored = [], {"EURUSD=X": (bars(), [])}

    def download(symbol, timeframe):
        asked.append(symbol)
        raise HTTPException(502, "ağ yok")
    read_fx, ratio_fx = _fx_readers(download, lambda symbol: stored[symbol])
    assert len(ratio_fx("EURUSD=X")) == len(bars()) and asked == []  # oran istenmedi: depodaki kur yeter
    with pytest.raises(ValueError):
        pit.run_with(True, ratio_fx, "EURUSD=X")
    for _ in range(3):  # depoda olmayan kur; listedeki her şirket aynı kuru ister: bir kez denenir
        with pytest.raises(ValueError):
            ratio_fx("GBPUSD=X")
    assert asked == ["EURUSD=X", "GBPUSD=X"]
    with pytest.raises(ValueError):
        read_fx("GBPUSD=X")  # grafik para birimi yine kendisi dener
    assert len(asked) == 3


def test_card_has_no_cash_yield_for_financial_firms(no_cache):
    info = {"marketCap": 1000.0, "currency": "EUR", "financialCurrency": "EUR"}
    assert card("ALV.DE", info)["stats"]["fcf_yield"] is None
    assert card("SAP.DE", info)["stats"]["fcf_yield"] == pytest.approx(0.12)


def test_card_made_by_old_code_is_refreshed(tmp_path):
    calls = []

    def source(symbol):
        calls.append(symbol)
        return {"income_annual": pd.DataFrame([[1.0]], columns=[pd.Timestamp("2025-12-31")], index=["Total Revenue"]),
                "info": {}}
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert len(calls) == 1
    path = tmp_path / "AAPL_annual.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    old.pop("card_version")
    path.write_text(json.dumps(old), encoding="utf-8")
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    assert len(calls) == 2


# ---------- G-1244: küçükler ----------

def test_yahoo_ebitda_row_falls_back_period_by_period(no_cache):
    row = next(row for row in card("SAP.DE", {})["income"] if row["key"] == "ebitda")
    assert row["values"] == [90.0]


def test_card_does_not_show_a_wrong_dividend_yield(no_cache):
    info = {"marketCap": 1.0, "currency": "GBp", "trailingAnnualDividendYield": 0.0004}
    assert card("SHEL.L", info)["stats"]["dividend_yield"] is None  # sterlin / peni
    assert card("ALV.DE", {**info, "trailingAnnualDividendYield": 0.0})["stats"]["dividend_yield"] is None
    assert card("SAP.DE", {**info, "trailingAnnualDividendYield": 0.013})["stats"]["dividend_yield"] == 0.013


def test_dividend_yield_is_last_years_payments_over_the_last_close(tmp_path):
    index = pd.bdate_range("2024-01-01", "2026-06-30", tz="Europe/London")
    hist = pd.DataFrame({"Close": 400.0, "Dividends": 0.0, "Stock Splits": 0.0}, index=index)
    for day, amount in (("2025-05-01", 9.0), ("2025-08-01", 4.0), ("2026-05-01", 8.0)):
        hist.loc[pd.Timestamp(day, tz="Europe/London"), "Dividends"] = amount

    def result(name):
        return corporate_actions.get_corporate_actions("BARC.L", source=lambda _: {"history": hist}, cache_dir=tmp_path / name)
    assert result("a")["dividend_yield"] == pytest.approx(12 / 400)  # 2025-05 bir yıldan eski
    hist.loc[pd.Timestamp("2026-05-01", tz="Europe/London"), "Dividends"] = 300.0
    assert result("b")["dividend_yield"] is None  # şüpheli tutar


def hourly_and_daily():
    days = pd.bdate_range("2026-01-05", periods=60)
    close = np.linspace(100, 120, len(days))
    factor = np.where(days < days[30], 0.95, 1.0)  # 30. günde %5 temettü
    daily = pd.DataFrame({"open": close, "high": close * 1.01, "low": close * 0.99, "close": close}, index=days).mul(factor, axis=0)
    daily["raw_close"] = close
    stamps = [day + pd.Timedelta(hours=hour) for day in days for hour in (9, 13)]
    values = np.repeat(close, 2)
    hourly = pd.DataFrame({"open": values, "high": values * 1.002, "low": values * 0.998, "close": values, "volume": 5.0},
                          index=pd.DatetimeIndex(stamps, tz="UTC"))
    return hourly, daily


STOCK = {"asset_class": "hisse", "timezone": "Europe/London"}


def test_hourly_candles_have_the_daily_dividend_adjustment():
    hourly, daily = hourly_and_daily()
    result = intraday.like_daily(hourly, daily, STOCK)
    assert np.allclose(result["close"].iloc[1::2], daily["close"]) and result["volume"].equals(hourly["volume"])
    assert result["close"].iloc[-1] == hourly["close"].iloc[-1]
    assert intraday.like_daily(hourly, daily, {**STOCK, "asset_class": "doviz"}) is hourly


def test_daily_file_from_before_a_split_does_not_move_hourly_prices():
    hourly, daily = hourly_and_daily()
    assert intraday.like_daily(hourly, daily.iloc[:-3] * 10, STOCK) is hourly


def test_bad_hourly_wick_is_pulled_to_the_days_range():
    hourly, daily = hourly_and_daily()
    hourly.iloc[80, hourly.columns.get_loc("low")] *= 0.7  # BARC.L 17.12.2026: 293,4 / günün düşüğü 386,4
    hourly.iloc[-1, hourly.columns.get_loc("low")] *= 0.7
    result = intraday.like_daily(hourly, daily, STOCK)
    assert result["low"].iloc[80] == pytest.approx(daily["low"].iloc[40])
    assert result["low"].iloc[-1] == hourly["low"].iloc[-1]  # son günün günlük mumu eski olabilir
    assert result.drop(result.index[80]).iloc[70:].equals(hourly.drop(hourly.index[80]).iloc[70:])


@pytest.mark.parametrize("text,expected", [
    ("Per, 11 Ara 2026 14:00:00 +0300", "2026-12-11T11:00:00Z"), ("Çar, 17 Eyl 2025 14:00:00 +0300", "2025-09-17T11:00:00Z"),
    ("Per, 6 Mar 2025 14:00:00 +0300", "2025-03-06T11:00:00Z"), ("Per, 19 Haziran 2025 14:00:00 +0300", "2025-06-19T11:00:00Z"),
    ("Thu, 11 Dec 2026 14:00:00 +0300", "2026-12-11T11:00:00Z")])
def test_turkish_month_names_are_read(text, expected):
    assert news._utc(text) == expected


TCMB_ENTRY = """<entry><title type="text"><![CDATA[{title}]]></title>
<link rel="alternate" type="text/html" href="http://www.tcmb.gov.tr/{key}"></link>
<published>{published}</published><updated>{updated}</updated><summary type="html"> </summary></entry>"""


def tcmb_items(*times, source="tcmb_basin"):
    """Gerçek akışın biçimi (25.12.2026'da okundu): Türkçe ay, saat dilimi yok, bazen saat 00:00:00."""
    entries = "".join(TCMB_ENTRY.format(title=f"Duyuru {i}", key=f"duy{i}", published=p, updated=u) for i, (p, u) in enumerate(times))
    feed = f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title></title>{entries}</feed>'
    return news.SOURCES[source].read(lambda url: feed.encode("utf-8"))


@pytest.mark.parametrize("source", ["tcmb_basin", "tcmb_ppk"])
def test_central_bank_time_without_zone_is_turkish_time(source):
    items = tcmb_items(("11 Ara 2025 14:00:00", "11 Ara 2025 14:00:01"), ("6 Mar 2025 14:00:00", "6 Mar 2025 14:00:01"),
                       ("20 Ağu 2024 14:00:00", "20 Ağu 2024 14:00:00"), ("22 Şub 2024 14:00:00", "22 Şub 2024 14:00:00"), source=source)
    assert [item["published_utc"] for item in items] == [
        "2025-12-11T11:00:00Z", "2025-03-06T11:00:00Z", "2024-08-20T11:00:00Z", "2024-02-22T11:00:00Z"]


def test_midnight_placeholder_never_makes_the_news_known_earlier():
    items = tcmb_items(("26 Kas 2026 00:00:00", "26 Kas 2026 22:11:46"), ("26 Kas 2026 18:27:14", "26 Kas 2026 22:09:40"),
                       ("1 Eki 2026 00:00:00", "5 Eki 2026 09:00:00"))
    assert [item["published_utc"] for item in items] == ["2026-11-26T19:11:46Z", "2026-11-26T15:27:14Z", ""]


def test_time_without_zone_stays_empty_for_other_sources():
    feed = '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link href="https://x/1"/><published>11 Dec 2025 14:00:00</published></entry></feed>'
    assert news.parse_feed(feed)[0]["published_utc"] == ""


def test_old_central_bank_row_saved_three_hours_late_is_corrected():
    item = {"source": "tcmb_ppk", "title": "PPK", "url": "https://x/1", "published_utc": "2025-03-06T14:00:00Z"}
    old = news.merge([], [item], now="2026-12-08T17:25:32Z")
    fixed = news.merge(old, [{**item, "published_utc": "2025-03-06T11:00:00Z"}], now="2026-12-26T00:00:00Z")
    assert [row["published_utc"] for row in fixed] == ["2025-03-06T11:00:00Z"]
    assert news.merge(fixed, [{**item, "published_utc": "2025-03-06T06:00:00Z"}], now="2026-12-27T00:00:00Z") == fixed


def test_empty_central_bank_time_is_filled_once():
    item = {"source": "tcmb_ppk", "title": "PPK", "url": "https://x/1", "published_utc": ""}
    old = news.merge([], [item], now="2026-12-08T15:25:00Z")
    filled = news.merge(old, [{**item, "published_utc": "2025-09-17T11:00:00Z"}], now="2026-12-24T00:00:00Z")
    assert [row["published_utc"] for row in filled] == ["2025-09-17T11:00:00Z"]
    again = news.merge(filled, [{**item, "published_utc": "2025-09-18T11:00:00Z"}], now="2026-12-25T00:00:00Z")
    assert again == filled


def test_news_list_tells_when_the_time_is_only_first_seen():
    from vela.web.news_api import _row
    assert _row({"first_seen_utc": "2026-12-08T15:25:00Z"})["time_is_first_seen"]
    assert not _row({"published_utc": "2026-12-08T15:25:00Z"})["time_is_first_seen"]


def test_old_card_hides_its_price_ratios_until_the_new_one_arrives(tmp_path):  # G-1369
    """Oran hesabı değişmişse eski kayıttaki fiyatlı oranlar yanlış olabilir: boş gösterilir, tablodan gelenler kalır."""
    release = threading.Event()

    def source(symbol):
        assert release.wait(30)
        return {"income_annual": pd.DataFrame([[1.0]], columns=[pd.Timestamp("2025-12-31")], index=["Total Revenue"]), "info": {}}
    release.set()
    fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path)
    release.clear()
    path = tmp_path / "AAPL_annual.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    old.pop("card_version")
    old["stats"].update(fcf_yield=0.121, pe=9.0, market_cap=5.0, net_margin=0.2)
    path.write_text(json.dumps(old), encoding="utf-8")
    try:
        shown = fundamentals.get_financials("AAPL", source=source, cache_dir=tmp_path, stale_ok=True)
    finally:
        release.set()
    assert shown["stale"] and shown["stats"]["fcf_yield"] is None and shown["stats"]["pe"] is None
    assert shown["stats"]["market_cap"] == 5.0 and shown["stats"]["net_margin"] == 0.2
