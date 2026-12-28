"""G-1619: hissenin bağlı olduğu veriler ve ne kadarının yansıdığı (`vela.causal.linked`)."""

import numpy as np
import pandas as pd
import pytest

from test_five_years import make_client
from vela.causal import five_years, influence, linked
from vela.web import causality_api

LAST = pd.Timestamp("2026-12-18")
DAYS = pd.bdate_range("2010-01-01", LAST)
SINCE = pd.Timestamp("2022-01-01")  # `five_years.begins(LAST)`
STEP = 0.01


def walk(seed, size=STEP):
    return pd.Series(np.random.default_rng(seed).normal(0, size, len(DAYS)), DAYS)


def close(steps, level=100.0):
    return level * np.exp(steps.cumsum())


DATA = {name: walk(seed) for seed, name in enumerate(("^GSPC", "DX-Y.NYB", *linked.DATA.values()), 1)}
TEN = walk(20, 0.05)  # günlük faiz değişimi, puan


def prices(symbol="JPM", steps=None, **members):
    """ABD'nin borsası ve verileri; `steps`: hissenin günlük değişimi, `members`: benzer şirketlerinki."""
    found = {name: close(one) for name, one in DATA.items()} | {"^TNX": 20 + TEN.cumsum()}
    return found | {symbol: close(DATA["^GSPC"] + walk(99) if steps is None else steps)} | {name: close(one) for name, one in members.items()}


def ask(closes, symbol="JPM", **more):
    return linked.answer(symbol, closes, more.pop("yields", {}), None, LAST, **more)


def one(answer, name):
    return next(link for link in answer["links"] if link["name"] == name)


# --- Bağ ----------------------------------------------------------------------------------------------------------


def test_known_link_is_found_and_the_market_is_removed():
    found = ask(prices(steps=1.5 * DATA["^GSPC"] + 0.4 * DATA["BZ=F"] + walk(50)))
    oil = one(found, "oil")
    assert oil["beta"] == pytest.approx(0.4, abs=0.08) and 0 < oil["error"] < 0.08
    assert oil["steady"] and not oil["from_sector"]
    assert found["links"][0] is oil


def test_rate_link_is_per_basis_point():
    found = ask(prices(steps=DATA["^GSPC"] + 0.05 * TEN + walk(50, 0.004)))  # 1 puan → %5
    assert one(found, "rate10")["beta"] == pytest.approx(0.05, abs=0.01)


def test_links_are_sorted_by_strength():
    found = ask(prices(steps=DATA["^GSPC"] + 0.3 * DATA["HG=F"] + 0.8 * DATA["GC=F"] + walk(50)))
    assert [link["name"] for link in found["links"][:2]] == ["gold", "copper"]


def test_link_that_changed_sign_is_not_steady():
    turn = pd.Series(np.where(DAYS < SINCE, -0.5, 0.5), DAYS)
    assert not one(ask(prices(steps=DATA["^GSPC"] + turn * DATA["BZ=F"] + walk(50))), "oil")["steady"]


def test_link_without_older_years_is_not_steady():
    closes = prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(50))
    closes["JPM"] = closes["JPM"][SINCE:]
    assert not one(ask(closes), "oil")["steady"]


def test_link_measured_in_only_one_older_period_is_not_steady():
    closes = prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(50))
    closes["JPM"] = closes["JPM"]["2018-06-01":]
    assert not one(ask(closes), "oil")["steady"]


def test_random_stocks_rarely_get_a_link():
    """Hisselerin en çok %5'inde olmayan bir bağ görünür; burada veri sayısı yedi."""
    weeks = linked.table("us", prices(), {}, None, LAST)
    g = np.random.default_rng(3)
    wild = [g.standard_t(4, len(weeks)) * 2 for _ in range(300)]  # kalın kuyruk: gerçek haftalar gibi
    found = [linked.links(weeks["market"] + steps, None, weeks, SINCE) for steps in wild]
    assert len(weeks.columns) == 8
    assert sum(map(bool, found)) / len(found) <= 0.05


def test_only_the_stronger_of_the_two_rates_is_shown():
    two = TEN + walk(21, 0.02)
    found = ask(prices(steps=DATA["^GSPC"] + 0.05 * TEN + walk(50, 0.004)), yields={linked.US_SHORT: 20 + two.cumsum()})
    assert [link["name"] for link in found["links"] if link["name"].startswith("rate")] == ["rate10"]
    assert "rate2" not in found["unlinked"]


def test_unlinked_data_is_listed_and_missing_data_is_not():
    closes = prices(steps=DATA["^GSPC"] + 0.6 * DATA["BZ=F"] + walk(50))
    del closes["TIO=F"]
    found = ask(closes)
    names = [link["name"] for link in found["links"]] + found["unlinked"]
    assert sorted(names) == ["copper", "currency", "gas", "gold", "oil", "rate10"]


def test_split_week_does_not_break_the_link():
    steps = DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(50)
    steps.loc["2024-05-15"] += np.log(10)
    assert one(ask(prices(steps=steps)), "oil")["beta"] == pytest.approx(0.5, abs=0.1)


# --- Sektör -------------------------------------------------------------------------------------------------------


def banks(link=0.5):
    names = influence.peers("JPM").others("JPM")[:8]
    return {name: DATA["^GSPC"] + link * DATA["BZ=F"] + walk(60 + i, 0.004) for i, name in enumerate(names)}


def test_link_comes_from_the_sector_when_the_stock_is_too_noisy():
    own = walk(70, 0.05)
    found = ask(prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + own, **banks()))
    oil = one(found, "oil")
    assert oil["from_sector"] and 0.1 < oil["beta"] < 0.9


def test_stock_that_does_not_follow_its_sector_gets_no_sector_link():
    found = ask(prices(steps=DATA["^GSPC"] + walk(70), **banks()))
    assert "oil" in found["unlinked"]


def test_sector_itself_is_measured_with_the_stock_inside():
    found = ask(prices(**banks()), sector=True)
    assert one(found, "oil")["beta"] == pytest.approx(0.5, abs=0.1) and not one(found, "oil")["from_sector"]
    assert found["sector"]["name"] == influence.peers("JPM").name


def test_young_stock_is_refused():
    closes = prices()
    closes["JPM"] = closes["JPM"]["2025-06-01":]
    with pytest.raises(five_years.TooShort):
        ask(closes)


# --- Ülkeler ------------------------------------------------------------------------------------------------------


def test_germany_uses_euro_yields_and_its_own_market():
    assert linked.yields_of("de") == ("getiri_eur_10", "getiri_eur_2")
    assert {"^GDAXI", "EURUSD=X"} <= set(linked.symbols_of("de")) and "^TNX" not in linked.symbols_of("de")
    closes = {"^GDAXI": close(DATA["^GSPC"]), "EURUSD=X": close(walk(80)), "SAP.DE": close(DATA["^GSPC"] - 0.06 * TEN + walk(50, 0.004))}
    found = ask(closes, "SAP.DE", yields={"getiri_eur_10": 20 + TEN.cumsum(), "getiri_eur_2": pd.Series(dtype=float)})
    assert one(found, "rate10")["beta"] == pytest.approx(-0.06, abs=0.015)


def test_new_york_close_reaches_tokyo_the_next_day():
    jump = pd.Series(0.0, DAYS)
    jump["2026-12-11"] = np.log(1.08)  # cuma: Tokyo kapandıktan sonra
    closes = {"^N225": close(walk(82)), "^GSPC": close(walk(82)), "JPY=X": close(walk(80)), "DX-Y.NYB": close(walk(81)), "BZ=F": close(jump)}
    tokyo, newyork = (linked.table(home, closes, {}, None, LAST)["oil"] for home in ("jp", "us"))
    assert tokyo["2026-12-18"] == pytest.approx(100 * np.log(1.08)) and tokyo["2026-12-11"] == 0
    assert newyork["2026-12-11"] == pytest.approx(100 * np.log(1.08))


def test_policy_rate_is_tried_only_for_turkey():
    policy = pd.Series([50.0, 47.5], pd.to_datetime(["2022-03-01", "2024-12-30"]))
    closes = {"XU100.IS": close(DATA["^GSPC"]), "USDTRY=X": close(walk(80)), "^GSPC": close(DATA["^GSPC"]), "DX-Y.NYB": close(walk(81))}
    assert "tcmb" in linked.table("tr", closes, {}, policy, LAST) and "tcmb" not in linked.table("us", closes, {}, policy, LAST)


# --- Yansıma ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("expected", "actual", "found"), [
    (10, 9, "reflected"), (10, 2, "less"), (10, 18, "more"), (-10, -18, "more"), (-10, 3, "less"), (5.1, 0.2, "unclear"), (2, 1, "unclear"), (2, 12, "other"),
])
def test_verdict_compares_with_the_stocks_usual_swing(expected, actual, found):
    assert linked.verdict(expected, actual, 5) == found


def test_move_that_followed_the_data_is_reflected():
    """Petrol son 13 haftada %35 yükseldi, hisse bağı kadar izledi; son dört haftada ikisi de durdu."""
    steps = DATA["BZ=F"].copy()
    steps.iloc[-65:] = 0.3 / 45
    steps.iloc[-20:] = 0.0
    closes = prices(steps=DATA["^GSPC"] + 0.9 * steps + walk(52, 0.006)) | {"BZ=F": close(steps)}
    spans = one(ask(closes), "oil")["spans"]
    assert spans["3m"]["moved"] == pytest.approx(35, abs=1) and spans["3m"]["expected"] == pytest.approx(31, abs=3)
    assert spans["3m"]["actual"] == pytest.approx(spans["3m"]["expected"], abs=spans["3m"]["usual"]) and spans["3m"]["verdict"] == "reflected"
    assert spans["1m"]["moved"] == pytest.approx(0, abs=1e-6) and spans["1m"]["verdict"] == "unclear"


def test_data_that_swung_and_came_back_expects_nothing():
    """Logaritmik hesap: %50 inip aynı yere çıkan veri, haftalık yüzdelerin toplamı artı olsa da etki beklemez."""
    steps = DATA["NG=F"].copy()
    steps.iloc[-65:] = 0.0
    steps.iloc[-60:-40], steps.iloc[-30:-10] = np.log(0.5) / 20, np.log(2) / 20
    closes = prices(steps=DATA["^GSPC"] + 0.5 * steps + walk(50, 0.004)) | {"NG=F": close(steps)}
    gas = one(ask(closes), "gas")["spans"]["3m"]
    assert gas["moved"] == pytest.approx(0, abs=1e-6) and gas["expected"] == pytest.approx(0, abs=1e-6)


def test_hard_week_stays_in_the_actual_move():
    steps = DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(50, 0.004)
    steps.iloc[-10:-5] += np.log(1.1)  # beş gün üst üste tavan: %61
    assert one(ask(prices(steps=steps)), "oil")["spans"]["1m"]["actual"] > 50


def test_late_data_ends_the_period_at_its_own_last_week():
    closes = prices(steps=DATA["^GSPC"] + 0.6 * DATA["BZ=F"] + walk(50))
    full, late = ask(closes), ask(closes | {"BZ=F": closes["BZ=F"][:"2026-11-20"]})
    assert one(full, "oil")["until"] == "2026-12-18" and one(late, "oil")["until"] == "2026-11-20"
    moved = (closes["BZ=F"]["2026-11-20"] / closes["BZ=F"]["2026-10-23"] - 1) * 100
    assert one(late, "oil")["spans"]["1m"]["moved"] == pytest.approx(moved)
    assert len(one(late, "oil")["path"]) == 100


def test_sector_link_works_with_the_shortest_history():
    """Tam 100 haftalık hisse, bir hafta geciken veri: ortak hafta 99, hissenin kendi ölçümü yok."""
    closes = prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(70, 0.004), **banks())
    closes["JPM"] = closes["JPM"][LAST - pd.Timedelta(weeks=100):]
    closes["BZ=F"] = closes["BZ=F"][:LAST - pd.Timedelta(weeks=1)]
    assert one(ask(closes), "oil")["from_sector"]


def test_paths_cover_two_years_and_end_together_with_the_weeks():
    found = ask(prices(steps=DATA["^GSPC"] + 0.6 * DATA["BZ=F"] + walk(50)))
    assert len(found["weeks"]) == len(found["actual"]) == len(one(found, "oil")["path"]) == 104 and found["weeks"][-1] == "2026-12-18"


# --- Etkinin süresi -----------------------------------------------------------------------------------------------


def test_lasting_effect_is_shown_over_long_periods():
    found = one(ask(prices(steps=DATA["^GSPC"] + 0.6 * DATA["BZ=F"] + walk(50, 0.004))), "oil")
    assert list(found["spans"]) == ["1w", "1m", "3m", "6m"]


def test_effect_that_is_taken_back_is_shown_only_over_short_periods():
    """Hisse petrole o hafta uyuyor, izleyen üç haftada geri veriyor: haftalık bağ var, altı aylık etki yok."""
    oil = 0.6 * DATA["BZ=F"]
    back = sum(oil.shift(days, fill_value=0.0) for days in (5, 10, 15)) / 3
    found = one(ask(prices(steps=DATA["^GSPC"] + oil - back + walk(50, 0.004))), "oil")
    assert list(found["spans"]) == ["1w", "1m"]


def test_unrelated_overlapping_months_do_not_look_lasting():
    """Üst üste binen dönemler bağımsız sayılsaydı rastgele iki seri çoğu zaman bağlı görünürdü."""
    index = pd.date_range("2022-01-07", periods=258, freq="W-FRI")
    lasting = 0
    for seed in range(200):
        market, data, value = np.random.default_rng(seed).normal(0, 2, (3, len(index)))
        weeks = pd.DataFrame({"market": market, "oil": data}, index)
        lasting += linked.lasts(pd.Series(value, index), weeks, "oil", 1.0, 26)
    assert lasting <= 10  # %5


def test_sector_link_takes_its_duration_from_the_sector():
    found = one(ask(prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(70, 0.05), **banks())), "oil")
    assert found["from_sector"] and list(found["spans"]) == ["1w", "1m", "3m", "6m"]


# --- Sunucu yolu --------------------------------------------------------------------------------------------------


def client_of(tmp_path, monkeypatch, closes, **more):
    client = make_client(tmp_path, monkeypatch, closes, **more)
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))  # başka testin sakladığı fiyat, kesilen kaynağın yerine geçmesin
    monkeypatch.setattr(causality_api, "_now", lambda: (LAST + pd.Timedelta(days=4)).tz_localize("UTC").to_pydatetime())
    monkeypatch.setattr(causality_api.daily_series, "load", lambda name: pd.Series(dtype=float))
    return client


def test_api_gives_the_links_up_to_the_last_finished_week(tmp_path, monkeypatch):
    closes = prices(steps=DATA["^GSPC"] + 0.5 * DATA["BZ=F"] + walk(50))
    found = client_of(tmp_path, monkeypatch, closes).get("/api/causality/JPM/linked").json()
    assert "oil" in [link["name"] for link in found["links"]] and found["weeks"][-1] == "2026-12-18"
    assert set(influence.peers("JPM").others("JPM")) <= set(found["prices_missing"])  # benzer şirketler alınamadı, ölçüm sürdü


def test_api_measures_the_sector_when_asked(tmp_path, monkeypatch):
    client = client_of(tmp_path, monkeypatch, prices(**banks()))
    alone, field = (client.get(f"/api/causality/JPM/linked?sector={sector}").json() for sector in ("false", "true"))
    assert "oil" in alone["unlinked"] and "oil" in [link["name"] for link in field["links"]]


def test_api_names_missing_data_and_refuses_without_the_market(tmp_path, monkeypatch):
    found = client_of(tmp_path, monkeypatch, prices(), broken=["TIO=F"]).get("/api/causality/JPM/linked").json()
    assert "TIO=F" in found["prices_missing"] and "iron" not in found["unlinked"]
    failed = client_of(tmp_path / "2", monkeypatch, prices(), broken=["^GSPC"]).get("/api/causality/JPM/linked")
    assert failed.status_code == 502 and "^GSPC" in failed.json()["detail"]


def test_api_says_why_it_cannot_measure(tmp_path, monkeypatch):
    young = prices()
    young["JPM"] = young["JPM"]["2025-06-01":]
    client = client_of(tmp_path, monkeypatch, young)
    short = client.get("/api/causality/JPM/linked")
    assert short.status_code == 422 and short.json()["detail"] == "Geçmişi 2 yıldan kısa, ölçülemez."
    assert client.get("/api/causality/BTC-USD/linked").status_code == 404
