"""G-1616: "Soru sor" hesabı (`vela.causal.weekly`, `vela.causal.questions`)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.causal import questions, weekly
from vela.web import questions_api
from vela.web.app import create_app

UNTIL = "2024-11-29"
WEEKS = pd.date_range("2005-01-07", "2026-12-25", freq="W-FRI")


def daily(values, start="2024-01-01"):
    return pd.Series(np.asarray(values, dtype=float), pd.bdate_range(start, periods=len(values)))


def noise(seed, sticky=0.0):
    """Haftalık rastgele değişimler; `sticky`: oynaklık günden güne sürer (gerçek seriler gibi)."""
    g = np.random.default_rng(seed)
    calm = np.zeros(len(WEEKS))
    for i in range(1, len(WEEKS)):
        calm[i] = sticky * calm[i - 1] + g.normal(0, 0.3)
    return pd.Series(g.normal(0, 2, len(WEEKS)) * np.exp(calm), WEEKS)


def ask(cause, value, **more):
    options = {"size": "clear", "up": True, "ahead": 0, "until": UNTIL, "target_unit": "%"} | more
    return questions.ask(pd.DataFrame({"us10y": cause, "reit": value}), "us10y", "reit", **options)


@pytest.mark.parametrize("unit", ["ns", "us", "ms", "s"])
def test_periods_do_not_depend_on_the_precision_of_the_dates(unit):
    """G-2101: gerçek fiyatların tarihi nanosaniyelidir; dönem bulunamıyor, her soru hatayla bitiyordu."""
    days = pd.DatetimeIndex(["2017-12-29", "2018-01-01", "2024-11-28", "2024-11-29"]).as_unit(unit)
    assert questions.period_numbers(days, UNTIL).tolist() == [0, 1, 1, 2]
    cause, value = noise(1), noise(2)
    cause.index = value.index = cause.index.as_unit(unit)
    assert ask(cause, value)["n"] == ask(noise(1), noise(2))["n"]


# --- Haftalık seriler ---------------------------------------------------------------------------------------------


def test_week_is_from_friday_to_friday_and_the_open_week_is_left_out():
    close = daily([100, 101, 102, 103, 110, 111, 112, 113, 114, 121, 130])  # iki tam hafta ve bir pazartesi
    found = weekly.table(["spx"], {"SPY": close}, None, pd.Timestamp("2024-01-15"))
    assert list(found.index) == [pd.Timestamp("2024-01-12")]
    assert found["spx"].iloc[0] == pytest.approx(10)


def test_rates_are_in_basis_points():
    found = weekly.table(["us10y"], {"^TNX": daily([4.0] * 5 + [4.25] * 5)}, None, pd.Timestamp("2024-02-01"))
    assert found["us10y"].dropna().tolist() == pytest.approx([25])


def test_basket_needs_enough_members():
    closes = {symbol: daily([100] * 5 + [110] * 5) for symbol in weekly.BUILDERS[:3]}
    today = pd.Timestamp("2024-02-01")
    assert weekly.table(["builders"], closes, None, today).empty
    closes[weekly.BUILDERS[3]] = daily([100] * 5 + [130] * 5)
    assert weekly.table(["builders"], closes, None, today)["builders"].dropna().tolist() == pytest.approx([15])


def test_relative_series_is_the_difference_from_its_market():
    closes = {"VNQ": daily([100] * 5 + [107] * 5), "SPY": daily([100] * 5 + [104] * 5)}
    assert weekly.table(["reit_rel"], closes, None, pd.Timestamp("2024-02-01"))["reit_rel"].dropna().tolist() == pytest.approx([3])
    assert set(weekly.symbols_of(["reit_rel", "credit"])) == {"VNQ", "SPY", "HYG", "^FVX"}


def test_chosen_stock_is_a_series_of_its_own_and_against_its_market():
    series = weekly.with_stock("DHI", "^GSPC")
    assert weekly.symbols_of(["stock_rel"], series) == ["DHI", "^GSPC"]
    closes = {"DHI": daily([100] * 5 + [110] * 5), "^GSPC": daily([100] * 5 + [104] * 5)}
    found = weekly.table(["stock", "stock_rel"], closes, None, pd.Timestamp("2024-02-01"), series)
    assert found.dropna().iloc[0].tolist() == pytest.approx([10, 6])


def test_impossible_week_of_a_stock_is_not_counted():
    closes = {"DHI": daily([1] * 5 + [900] * 5 + [990] * 5), "SPY": daily([1] * 5 + [900] * 5 + [990] * 5)}
    found = weekly.table(["stock", "spx"], closes, None, pd.Timestamp("2024-02-01"), weekly.with_stock("DHI", "^GSPC"))
    assert found["stock"].dropna().tolist() == pytest.approx([10]) and len(found["spx"].dropna()) == 2


def test_stock_is_not_in_the_basket_it_is_compared_with():
    assert weekly.with_stock("DHI", "^GSPC")["builders"].symbols == weekly.BUILDERS[1:]
    assert weekly.with_stock("AAPL", "^GSPC")["builders"].symbols == weekly.BUILDERS


def test_new_york_friday_belongs_to_the_next_week_in_tokyo():
    close = daily([100] * 9 + [110] * 6)  # ikinci cumada sıçrar
    found = weekly.table(["spx"], {"SPY": weekly.next_day(close)}, None, pd.Timestamp("2024-02-01"))["spx"]
    assert found[found.abs() > 1].index.tolist() == [pd.Timestamp("2024-01-19")]


def test_days_without_a_price_are_not_a_move():
    found = weekly.table(["spx"], {"SPY": daily([100] * 9 + [0] + [100] * 5)}, None, pd.Timestamp("2024-02-01"))
    assert found["spx"].dropna().tolist() == pytest.approx([0, 0])


def test_policy_decision_is_in_the_week_it_was_announced():
    rates = pd.Series([50.0, 47.5], pd.to_datetime(["2024-12-02", "2024-12-30"]))  # pazartesi yürürlükte, cuma açıklandı
    found = weekly.table(["tcmb", "spx"], {"SPY": daily([100] * 40, "2024-11-25")}, rates, pd.Timestamp("2025-01-17"))["tcmb"]
    assert found[found != 0].dropna().to_dict() == {pd.Timestamp("2024-12-27"): -250}
    assert found.loc["2025-01-03":].eq(0).all()  # karar yoksa değişiklik yok


def test_technical_steps_of_the_policy_rate_are_not_decisions():
    rates = pd.Series([6.5, 7.0, 8.0, 16.5, 17.75], pd.to_datetime(["2010-01-04", "2010-05-20", "2015-02-02", "2018-06-01", "2018-06-08"]))
    steps = weekly.policy_rate(rates)
    assert steps[steps != 0].to_dict() == {pd.Timestamp("2015-01-30"): 100, pd.Timestamp("2018-06-08"): 125}


def test_week_counts_only_after_every_friday_close_is_final():
    friday, before = pd.Timestamp("2026-12-18"), pd.Timestamp("2026-12-11")

    def last(symbols, moment):
        return weekly.last_week(symbols, pd.Timestamp(moment, tz="UTC").to_pydatetime())

    assert last(["SPY"], "2026-12-18 12:00") == before and last(["SPY"], "2026-12-19 12:00") == friday
    assert last(["SPY", "USDTRY=X"], "2026-12-19 12:00") == before and last(["SPY", "USDTRY=X"], "2026-12-21 12:00") == friday


# --- Soru ---------------------------------------------------------------------------------------------------------


def test_known_link_is_found():
    cause = noise(1)
    found = ask(cause, -0.8 * cause + noise(2))
    assert found["mean"] < -2 and found["down"] > 0.8 and found["chance"] < 0.005 and found["steady"]
    assert found["n"] == len(found["weeks"]) == int((cause >= found["threshold"]).sum())
    assert found["low"] <= found["median"] <= found["high"] and found["worst"] <= found["wide_low"]
    json.dumps(found, allow_nan=False)


def test_falling_cause_and_size():
    cause = noise(3)
    found = ask(cause, cause, up=False, size="hard")
    assert found["threshold"] == pytest.approx(-2 * questions.usual_size(cause, UNTIL))
    assert all(week["cause"] <= found["threshold"] for week in found["weeks"])


def test_link_that_changes_its_sign_is_not_steady():
    cause = noise(4)
    turned = cause.where(cause.index < "2018", -cause)
    found = ask(cause, turned + noise(5) / 4)
    assert not found["steady"] and found["measured"] == 3
    late = cause.where(cause.index >= "2018", 0.0)
    assert ask(late.where(late.index < UNTIL, 0.0), noise(5))["measured"] == 1


def test_rising_years_alone_are_not_an_effect():
    """Neden yalnız yükseliş döneminde sık oynuyorsa fark, dönemin kendisidir."""
    cause, value = noise(6), noise(7)
    early = cause.index < "2018"
    found = ask(cause.where(~early, cause * 0.2), value + np.where(early, -1.5, 1.5))
    assert found["mean"] > 1 and found["chance"] > 0.05 and found["usual"] > 1


@pytest.mark.parametrize("ahead", [0, 1, 4])
def test_random_series_raise_at_most_five_percent_false_alarms(ahead):
    chances = [ask(noise(2 * seed, 0.9), noise(2 * seed + 1, 0.9), ahead=ahead)["chance"] for seed in range(100, 500)]
    assert np.mean(np.array(chances) < 0.05) <= 0.075  # 400 denemede %5'in üst sınırı (%99)


def shared_calm(seed, cluster):
    """Yalnız oynaklık dönemi ortak, yönleri ilişkisiz iki seri: kriz haftalarında ikisi de büyük oynar."""
    g = np.random.default_rng(seed)
    level = g.normal(0, cluster, len(WEEKS))
    for i in range(1, len(WEEKS)):
        level[i] += 0.95 * level[i - 1]
    both = np.exp(level - level.mean())
    return pd.Series(3 * both * g.normal(size=len(WEEKS)), WEEKS), pd.Series(2.5 * both * g.normal(size=len(WEEKS)), WEEKS)


@pytest.mark.parametrize("cluster", [0, 0.15, 0.25], ids=["sabit", "orta", "güçlü"])
@pytest.mark.parametrize("ahead", [0, 1, 4])
def test_shared_volatility_is_not_an_effect(ahead, cluster):
    """G-2148: düzeltmeden önce kümelenen dünyalarda oran %21–%38'di."""
    answers = [ask(*shared_calm(seed, cluster), ahead=ahead, size="hard", up=False) for seed in range(300)]
    assert np.mean([found["chance"] < 0.05 for found in answers if not found["few"]]) <= 0.09


@pytest.mark.parametrize("cluster", [0, 0.15, 0.25], ids=["sabit", "orta", "güçlü"])
@pytest.mark.parametrize("ahead", [0, 1])
def test_a_planted_effect_is_found_in_every_world(ahead, cluster):
    found = []
    for seed in range(100):
        cause, value = shared_calm(seed, cluster)
        found.append(ask(cause, value + 0.5 * cause.shift(ahead).fillna(0), ahead=ahead, size="hard", up=False)["chance"] < 0.05)
    assert np.mean(found) >= 0.8


def test_first_week_and_a_still_target_are_measured():
    cause, value = noise(12), noise(13)
    cause.iloc[0] = 50  # ilk haftadan önce oynaklık bilinmez
    assert 0 < ask(cause, value)["chance"] <= 1
    rare = pd.Series(np.where(np.arange(len(WEEKS)) % 40 == 0, 25.0, 0.0), WEEKS)  # faiz kararı gibi: çoğu hafta hareketsiz
    assert 0 < ask(cause, rare)["chance"] <= 1 and ask(cause, rare * 0)["chance"] == 1


def test_questions_about_later_weeks_stop_before_the_reserved_period():
    cause, value = noise(8), noise(9)
    for ahead in (1, 4):
        found = ask(cause, value, ahead=ahead)
        wild = value.copy()
        wild[wild.index >= UNTIL] = 90
        assert ask(cause, wild, ahead=ahead) == found
        last = WEEKS[WEEKS < UNTIL][-1 - ahead]
        assert all(week["date"] <= str(last.date()) for week in found["weeks"])
    assert ask(cause, value)["weeks"][0]["date"] > UNTIL  # aynı hafta geçmişi açıklar


def test_later_weeks_are_compounded():
    value = pd.Series([1.0, 10.0, 10.0, -50.0, 0.0], WEEKS[:5])
    assert questions.later(value, 2, "%").iloc[0] == pytest.approx(21) and np.isnan(questions.later(value, 4, "%").iloc[1])
    assert questions.later(value, 2, "bp").iloc[0] == pytest.approx(20)


def test_few_examples_give_no_numbers():
    cause = pd.Series(0.0, WEEKS)
    cause.iloc[[100, 300, 500]] = 50
    found = ask(cause, noise(10))
    assert found["few"] and found["n"] == 3 and "chance" not in found and len(found["weeks"]) == 3


# --- Sunucu yolu --------------------------------------------------------------------------------------------------

DAYS = pd.bdate_range("2005-01-03", "2026-12-24")


def make_client(tmp_path, monkeypatch, *, broken=()):
    move = np.random.default_rng(11).normal(0, 1, len(DAYS))

    def source(ticker, start, end):
        if ticker in broken:
            raise OSError("bağlantı yok")
        own = np.random.default_rng(sum(map(ord, ticker))).normal(0, 0.3, len(DAYS))
        close = pd.Series(100 * np.exp(np.cumsum(move * (0.01 if ticker == "^TNX" else -0.01) + own / 100)), DAYS)
        frame = pd.DataFrame({name: close for name in ("open", "high", "low", "close")}).assign(volume=1.0)
        frame.index.name = "date"
        return frame[(frame.index >= pd.Timestamp(start)) & (frame.index < pd.Timestamp(end))]

    monkeypatch.setattr(questions_api, "_now", lambda: pd.Timestamp("2026-12-27", tz="UTC").to_pydatetime())
    monkeypatch.setenv("VELA_HOLDOUT_START", UNTIL)
    return TestClient(create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.db"))


def test_api_answers_a_question(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch, broken=["EKGYO.IS"])
    assert client.get("/api/questions/ask?cause=tcmb&target=spx").json() == {"detail": "Faiz kararları okunamadı."}
    monkeypatch.setenv("VELA_FAIZ_DIR", str(Path(__file__).parents[1] / "veri" / "faiz"))
    found = client.get("/api/questions/ask?cause=us10y&target=reit").json()
    assert found["mean"] < 0 and found["chance"] < 0.01 and found["weeks"][0]["date"] > UNTIL
    later = client.get("/api/questions/ask?cause=us10y&target=reit&ahead=4&size=hard&direction=down").json()
    assert later["weeks"][0]["date"] < UNTIL and later["threshold"] < 0
    basket = client.get("/api/questions/ask?cause=tcmb&target=gyo_rel&direction=down&size=any").json()
    assert basket["n"] > 8 and basket["prices_missing"] == ["EKGYO.IS"] and found["prices_missing"] == []


def test_api_says_what_is_wrong(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch, broken=["VNQ", "DHI", "LEN"])
    assert client.get("/api/questions/ask?cause=us10y&target=builders").json() == {"detail": "Fiyatı alınamadı: DHI, LEN"}  # 5 şirketten 4'ü gerekir
    assert client.get("/api/questions/ask?cause=us10y&target=us10y").status_code == 422
    assert "moon" in client.get("/api/questions/ask?cause=us10y&target=moon").json()["detail"]
    assert client.get("/api/questions/ask?cause=us10y&target=spx&ahead=3").status_code == 422
    failed = client.get("/api/questions/ask?cause=us10y&target=reit")
    assert failed.status_code == 502 and "VNQ" in failed.json()["detail"]


def test_api_answers_for_the_chosen_stock(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    ask_stock = "/api/questions/ask?cause=us10y&symbol=AAPL&target="
    alone = client.get(ask_stock + "stock").json()
    assert alone["target"] == "stock" and alone["mean"] < 0 and alone["chance"] < 0.01 and alone["weeks"][0]["date"] > UNTIL
    assert abs(client.get(ask_stock + "stock_rel").json()["mean"]) < abs(alone["mean"]) / 2  # ortak hareket borsayla birlikte çıkar
    assert client.get(ask_stock + "stock&ahead=1").json()["weeks"][0]["date"] < UNTIL


def test_tokyo_stock_meets_new_york_a_day_later(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    late = []
    monkeypatch.setattr(weekly, "next_day", lambda close: late.append(close.name) or close)
    assert client.get("/api/questions/ask?cause=us10y&target=stock_rel&symbol=7203.T").status_code == 200
    assert len(late) == 1  # faiz; hisse ve Nikkei kendi gününde
    client.get("/api/questions/ask?cause=us10y&target=stock_rel&symbol=THYAO.IS")
    assert len(late) == 1


def test_api_says_what_is_wrong_with_the_stock(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch, broken=["AAPL"])
    assert client.get("/api/questions/ask?cause=us10y&target=stock").status_code == 422
    assert client.get("/api/questions/ask?cause=us10y&target=stock&symbol=GC=F").json() == {"detail": "Yalnız listedeki hisseler ölçülür."}
    assert client.get("/api/questions/ask?cause=us10y&target=stock&symbol=AAPL").json() == {"detail": "Fiyatı alınamadı: AAPL"}
