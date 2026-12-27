"""G-1885…G-1887: bilançonun açıklandığı gün (KAP) ve o günün kuruyla dolar görünümü. Ağa çıkılmaz."""

import json
import os
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import dollar_view, fundamentals_pit as pit, ratio_history, report_days
from vela.data.store import write_prices
from vela.web.app import create_app


def kap_row(**changes):
    return {"subject": "Finansal Rapor", "year": 2025, "ruleType": "9 Aylık", "stockCodes": "GARAN, TGB",
            "publishDate": "28.10.2025 20:02:11", **changes}


def fx(first="2019-01-01"):
    """Kur her yılın başında 10 lira artar: 2024 → 30, 2025 → 40."""
    days = pd.date_range(first, "2025-12-31", name="date")
    close = pd.Series([10.0 * (day.year - 2021) if day.year > 2021 else 5.0 for day in days], index=days)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 0.0})


def seed(days):
    path = report_days.seed_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report_days.to_csv(days), encoding="utf-8")


def test_kap_rows_give_the_first_report_of_each_period():
    rows = [kap_row(publishDate="05.11.2025 09:00:00"), kap_row(),  # düzeltme sonra gelir: ilk bildirim sayılır
            kap_row(subject="Faaliyet Raporu (Konsolide)", publishDate="01.10.2025 09:00:00"),
            kap_row(stockCodes="YOKBU"), kap_row(year=2024, ruleType="Yıllık", publishDate="30.01.2025 18:10:00"),
            kap_row(year=2015), kap_row(year=None), kap_row(publishDate=None), kap_row(ruleType="")]
    assert report_days.from_kap(rows, {"GARAN.IS"}) == {
        ("GARAN.IS", "2025-09"): "2025-10-28", ("GARAN.IS", "2024-12"): "2025-01-30"}


def test_a_full_kap_answer_is_split_into_smaller_ranges():
    asked = []

    def post(url, body):
        asked.append((body["fromDate"], body["toDate"], body["disclosureClass"]))
        return json.dumps([kap_row()] * (report_days.ROW_LIMIT if len(asked) == 1 else 1))
    found = report_days.read_kap(date(2025, 10, 1), date(2025, 10, 31), {"GARAN.IS"}, post)
    assert asked == [("2025-10-01", "2025-10-31", "FR"), ("2025-10-01", "2025-10-16", "FR"), ("2025-10-17", "2025-10-31", "FR")]
    assert found == {("GARAN.IS", "2025-09"): "2025-10-28"}


def test_command_adds_new_periods_and_never_changes_known_days(tmp_path, monkeypatch):
    monkeypatch.setattr(report_days, "bist_stocks", lambda: {"GARAN.IS"})
    today = pd.Timestamp.now(tz=report_days.kap.ZONE)
    seed({("GARAN.IS", "2020-03"): "2020-04-29"})
    path = tmp_path / "gunler.csv"
    period = (today.tz_localize(None) - pd.Timedelta(days=40)).to_period("Q") - 1
    rule = {3: "3 Aylık", 6: "6 Aylık", 9: "9 Aylık", 12: "Yıllık"}[period.end_time.month]
    row = kap_row(year=period.year, ruleType=rule, publishDate=f"{today:%d.%m.%Y} 08:00:00")
    assert report_days.main(["--file", str(path)], lambda url, body: json.dumps([row])) == 0
    known = report_days.parse(path.read_text(encoding="utf-8"))
    assert known[("GARAN.IS", "2020-03")] == "2020-04-29" and len(known) == 2
    before = path.read_text(encoding="utf-8")

    def broken(url, body):
        raise OSError("429")
    assert report_days.main(["--file", str(path)], broken) == 1  # tekrar denenmez, dosya olduğu gibi kalır
    assert path.read_text(encoding="utf-8") == before


def test_program_downloads_the_file_in_the_background_and_keeps_the_old_one_on_errors(monkeypatch):
    monkeypatch.setattr(report_days, "_last_try", 0.0)
    seed({("GARAN.IS", "2025-09"): "2025-10-28"})
    report_days.refresh_later(lambda: "<html>hata</html>").join()
    assert not report_days.local_path().exists()
    assert report_days.announced("GARAN.IS", date(2025, 9, 30)) == date(2025, 10, 28)
    assert report_days.refresh_later(lambda: "") is None  # hemen yeniden denenmez
    monkeypatch.setattr(report_days, "_last_try", 0.0)
    report_days.refresh_later(lambda: "symbol,period,day\nGARAN.IS,2025-12,2026-01-29\n").join()
    assert report_days.announced("GARAN.IS", date(2025, 12, 31)) == date(2026, 1, 29)
    assert report_days.announced("GARAN.IS", date(2025, 9, 30)) == date(2025, 10, 28)
    os.utime(report_days.local_path())
    monkeypatch.setattr(report_days, "_last_try", 0.0)
    assert report_days.refresh_later(lambda: "") is None  # dosya yeni


def test_report_day_prefers_the_real_day_and_marks_guesses():
    seed({("GARAN.IS", "2025-09"): "2025-10-28"})
    today = date(2026, 6, 1)
    assert dollar_view.report_day("GARAN.IS", date(2025, 9, 30), None, today) == (date(2025, 10, 28), False)
    assert dollar_view.report_day("GARAN.IS", date(2025, 6, 30), None, today) == (date(2025, 8, 29), True)  # 50 + 10 gün
    assert dollar_view.report_day("GARAN.IS", date(2025, 6, 30), None, date(2025, 8, 1)) == (date(2025, 8, 1), True)
    records = [{"end": "2025-09-30", "kind": "Q", "available": "2025-10-23", "basis": "aciklama"}]
    assert dollar_view.report_day("SAP.DE", date(2025, 9, 30), records, today) == (date(2025, 10, 22), False)
    filed = [{**records[0], "basis": "sec_basvuru"}]  # SEC başvurusunun günü de bilinir
    assert dollar_view.report_day("AAPL", date(2025, 9, 30), filed, today) == (date(2025, 10, 22), False)
    assert dollar_view.report_day("SAP.DE", date(2025, 6, 30), records, today) == (date(2025, 9, 28), True)


def statements(**changes):
    return {"symbol": "GARAN.IS", "available": True, "currency": "TRY", "period": "annual", "money_month": None,
            "columns": ["2023", "2024"], "ends": ["2023-12-31", "2024-12-31"],
            "income": [{"key": "revenue", "title": "Hasılat", "values": [300.0, 800.0]},
                       {"key": "net_income", "title": "Net kâr", "values": [None, 80.0]},
                       {"key": "eps", "title": "Hisse başı kâr", "values": [3.0, 8.0]}],
            "balance": [], "cashflow": [], "growth": {"revenue": [None, 1.67], "net_income": [None, None]},
            "detail": {"income": [{"title": "Ortalama pay", "kind": "shares", "values": [5.0, 5.0]}]},
            "stats": {"market_cap": 4000.0, "pe": 5.0, "revenue_growth": 1.67}, "stats_basis": {"kind": "annual"}, **changes}


def test_each_column_uses_the_rate_of_its_report_day():
    seed({("GARAN.IS", "2023-12"): "2024-01-31", ("GARAN.IS", "2024-12"): "2025-01-30"})
    view = dollar_view.tables(statements(), "TRY", lambda symbol: fx())
    rows = {row["key"]: row["values"] for row in view["income"]}
    assert rows["revenue"] == pytest.approx([300 / 30, 800 / 40]) and rows["net_income"] == [None, pytest.approx(2.0)]
    assert rows["eps"] == pytest.approx([0.1, 0.2])
    assert view["detail"]["income"][0]["values"] == [5.0, 5.0]  # pay sayısı çevrilmez
    assert view["growth"]["revenue"] == [None, pytest.approx(1.0)] and view["stats"]["revenue_growth"] == pytest.approx(1.0)
    assert view["stats"]["market_cap"] == pytest.approx(100.0) and view["stats"]["pe"] == 5.0  # son kur: 40
    assert view["days"] == ["2024-01-31", "2025-01-30"] and view["guessed"] == [False, False]
    assert view["currency"] == "USD" and view["rates"] == pytest.approx([1 / 30, 1 / 40])


def test_inflation_adjusted_columns_go_back_to_the_published_money(monkeypatch):
    seed({("GARAN.IS", "2023-12"): "2024-01-31", ("GARAN.IS", "2024-12"): "2025-01-30"})
    monkeypatch.setattr(dollar_view.money_month, "factor", lambda source, target: 1.0 if source == target else 0.5)
    detail = {"balance": [{"title": next(iter(dollar_view.NOMINAL_TITLES)), "kind": "money", "values": [300.0, 300.0]}]}
    view = dollar_view.tables(statements(money_month="2024-12", detail=detail), "TRY", lambda symbol: fx())
    assert view["income"][0]["values"] == pytest.approx([300 * 0.5 / 30, 800 / 40])
    assert view["detail"]["balance"][0]["values"] == pytest.approx([10.0, 7.5])  # ödenmiş sermaye TÜFE ile taşınmamıştı


def test_no_dollar_view_for_dollar_tables_or_unknown_money_and_no_rate_before_it_starts():
    assert dollar_view.tables(statements(currency="USD"), "USD", lambda symbol: fx()) is None
    assert dollar_view.tables(statements(currency="GEL"), "GEL", lambda symbol: fx()) is None
    late = dollar_view.tables(statements(ends=None), "TRY", lambda symbol: fx("2024-12-01"))
    assert late["income"][0]["values"][0] is None and late["income"][0]["values"][1] is not None
    with pytest.raises(ValueError):
        dollar_view.tables(statements(), "TRY", lambda symbol: pd.DataFrame())


def quarters():
    ends = pd.date_range("2022-03-31", "2024-12-31", freq="QE")
    income = pd.DataFrame([[100.0] * 4 + [120.0] * 4 + [150.0] * 4, [10.0] * 4 + [15.0] * 4 + [-5.0] * 4,
                           [40.0] * 4 + [60.0] * 4 + [75.0] * 4],
                          index=["Total Revenue", "Net Income", "Gross Profit"], columns=ends)
    balance = pd.DataFrame([[1000.0] * 12, [100.0] * 12], index=["Stockholders Equity", "Ordinary Shares Number"], columns=ends)
    return {"income_quarterly": income, "balance_quarterly": balance, "source": "Sahte",
            "info": {"currency": "TRY", "financialCurrency": "TRY"}}


def prices():
    index = pd.bdate_range("2022-01-03", "2025-12-31", name="date")
    close = pd.Series(10.0, index=index)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0, "raw_close": close})


def test_every_report_is_one_point_on_its_day():
    seed({("GARAN.IS", "2023-03"): "2023-04-28"})
    records = pit.records_from_tables("GARAN.IS", quarters())
    data = {"records": records, "rows": pit.ROWS_VERSION, "currency": {"price": "TRY", "financial": "TRY"}}
    result = ratio_history.build("GARAN.IS", prices(), data, "TRY", lambda symbol: fx())
    points = {point["period"]: point for point in result["points"]}
    assert len(points) == len(result["points"]) and [p["day"] for p in result["points"]] == sorted(p["day"] for p in result["points"])
    spring = points["2023 Ç1"]
    assert spring["day"] == "2023-04-28" and spring["guessed"] is False and points["2023 Ç2"]["guessed"] is True
    assert spring["values"]["revenue"] == 420.0 and spring["usd"] == pytest.approx(1 / 20)
    assert spring["values"]["net_marj"] == pytest.approx(45 / 420 * 100, rel=1e-4)
    last = result["points"][-1]
    for name, value in last["values"].items():  # günlük dizinin son değeriyle aynı hesap
        assert value == result["series"][name][-1] or value == pytest.approx(result["series"][name][-1], rel=1e-4)
    json.dumps(result, allow_nan=False)


def test_endpoint_adds_the_dollar_view(tmp_path):
    write_prices("GARAN.IS", prices(), root=tmp_path)
    prices_of = {"USDTRY=X": fx()}
    app = create_app(source=lambda symbol, *a, **k: prices_of.get(symbol, prices()), store_root=tmp_path,
                     results_db=tmp_path / "s.sqlite", financials_source=lambda symbol: quarters(),
                     fundamentals_pit_source=lambda symbol, first: (quarters(), []))
    web = TestClient(app, base_url="http://127.0.0.1:8000")
    body = web.get("/api/financials", params={"symbol": "GARAN.IS", "period": "quarterly"}).json()
    assert body["currency"] == "TRY" and body["usd"]["currency"] == "USD"
    assert len(body["usd"]["days"]) == len(body["columns"]) == len(body["ends"])
    assert body["usd"]["income"][0]["values"][-1] == pytest.approx(150 / 40)
    assert web.get("/api/financials/history", params={"symbol": "GARAN.IS"}).json()["points"][-1]["usd"] == pytest.approx(1 / 40)
    rows = web.get("/api/financials/peers", params={"symbol": "GARAN.IS", "period": "quarterly"}).json()["rows"]
    assert rows[0]["usd_stats"] == {"market_cap": None, "revenue_growth": body["usd"]["stats"]["revenue_growth"]}


def test_the_first_report_stays_and_an_exact_value_replaces_the_estimate(monkeypatch):
    def record(end, available, **values):
        return {"end": end, "kind": "A", "available": available, "basis": "aciklama", "values": values}
    records = [record("2022-12-31", "2023-02-11", revenue=100.0), record("2023-12-31", "2024-02-10", revenue=200.0)]
    states = iter([({"revenue": 100.0, "ebitda": 30.0}, {}), ({"revenue": 200.0, "ebitda": 40.0}, {"ebitda"}),
                   ({"revenue": 200.0, "ebitda": 50.0}, {})])
    monkeypatch.setattr(pit, "known_days", lambda _: ["2023-02-11", "2024-02-10", "2024-03-01"])
    monkeypatch.setattr(pit, "state_at", lambda *_: dict(zip(("flows", "estimated"), next(states), strict=True)))
    # Diziler ilk bilançonun ertesinde (11 Şubat cumartesi → pazartesi) başlar; bilanço 10 Şubat'ta açıklandı.
    found = ratio_history.points("SAP.DE", records, date(2023, 2, 13), date(2024, 12, 31), None)
    assert [point["day"] for point in found] == ["2023-02-10", "2024-02-09"]
    assert found[1]["values"]["favok_marj"] == 25.0 and found[1]["estimated"] is False
    assert "known" not in found[0]


def test_a_rate_is_asked_once_per_request_even_when_it_fails():
    asked = []

    def broken(symbol):
        asked.append(symbol)
        raise ValueError("kur yok")
    read = dollar_view.once(broken)
    for _ in range(3):
        with pytest.raises(ValueError):
            read("USDTRY=X")
    assert asked == ["USDTRY=X"]


def test_records_without_period_ends_are_refreshed(tmp_path):
    from vela.data import fundamentals
    path = tmp_path / "kayit.json"
    record = {"source": "Sahte", "growth": {}, "card_version": fundamentals.CARD_VERSION, "columns": ["2024"],
              "detail": {}, "stats": {"market_cap": 1.0}}
    path.write_text(json.dumps(record), encoding="utf-8")
    assert fundamentals._cache_state(path, "SAP.DE", 7)[1] is False
    path.write_text(json.dumps({**record, "ends": ["2024-03-31"]}), encoding="utf-8")
    assert fundamentals._cache_state(path, "SAP.DE", 7)[1] is True
