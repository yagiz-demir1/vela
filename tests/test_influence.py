"""G-1612: bir hissenin günlük hareketi ne kadar borsadan, faizden, petrolden, altından, kurdan, sektörden, kendisinden (`vela.causal.influence`)."""

import itertools
import math

import numpy as np
import pandas as pd
import pytest

from vela.causal import influence
from vela.data import symbols

DAYS = pd.bdate_range("2019-01-01", periods=1500)
SINCE = str(DAYS[1000].date())
BETAS = {"market": 0.9, "rate": -0.06, "oil": 0.15, "gold": 0.0, "currency": -0.3}
SIZES = {"market": 1.0, "rate": 6.0, "oil": 2.0, "gold": 1.0, "currency": 0.5}
STOCK_BETA = 1.2


def level(moves, start=100.0):
    return pd.Series(start * np.cumprod(1 + np.asarray(moves) / 100), DAYS)


def world(seed=1, noise=0.3, own=1.0):
    """Payları bilinen yapay ABD borsası: sektörün her üyesi nedenleri `BETAS` ile izler, PLD sektörü `STOCK_BETA` ile."""
    g = np.random.default_rng(seed)
    causes = pd.DataFrame({name: g.normal(0, size, len(DAYS)) for name, size in SIZES.items()}, DAYS)
    sector = causes @ pd.Series(BETAS)
    members = influence.peers("PLD").members
    moves = {symbol: sector + g.normal(0, noise, len(DAYS)) for symbol in members if symbol != "PLD"}
    alone = pd.Series(g.normal(0, own, len(DAYS)), DAYS)
    moves["PLD"] = STOCK_BETA * sector + alone
    closes = {symbol: level(move) for symbol, move in moves.items()}
    closes |= {"^GSPC": level(causes["market"]), "BZ=F": level(causes["oil"]), "GC=F": level(causes["gold"]),
               "DX-Y.NYB": level(causes["currency"]), "^TNX": pd.Series(50 + causes["rate"].cumsum() / 100, DAYS)}
    return causes, alone, closes


@pytest.fixture(scope="module")
def known():
    causes, alone, closes = world()
    return causes, alone, influence.measure("PLD", closes, SINCE).days


def test_known_shares_are_found(known):
    causes, alone, days = known
    for name, beta in BETAS.items():
        true = STOCK_BETA * beta * causes[name].loc[days.index]
        assert np.sqrt(((days[name] - true) ** 2).mean()) < 0.12, name
    assert np.sqrt(((days["own"] - alone.loc[days.index]) ** 2).mean()) < 0.15
    assert days["own"].corr(alone.loc[days.index]) > 0.98


def test_shares_add_up_to_the_move(known):
    days = known[2]
    parts = days[[*influence.CAUSES, "rest", "own"]].sum(axis=1)
    assert np.allclose(parts, days["move"]) and np.allclose(days["sector"], days["move"] - days["own"])


def test_only_a_measurable_cause_is_marked(known):
    days = known[2]
    for name in ("market", "rate", "oil", "currency"):
        assert days[f"{name}_known"].mean() > 0.99, name
    assert days["gold_known"].mean() < 0.1  # altının bu sektörle bağı yok


def test_later_prices_change_nothing_before_them():
    closes = world()[2]
    cut = DAYS[1200]
    whole = influence.measure("PLD", closes, SINCE).days.loc[:cut]
    short = influence.measure("PLD", {name: close.loc[:cut] for name, close in closes.items()}, SINCE).days
    wild = {name: close.where(close.index <= cut, close * 3) for name, close in closes.items()}
    pd.testing.assert_frame_equal(whole, short)
    pd.testing.assert_frame_equal(whole, influence.measure("PLD", wild, SINCE).days.loc[:cut])


def test_share_does_not_depend_on_the_order_of_causes():
    """Nedenler birlikte oynayınca pay, her sıralamanın ortalamasıdır (Shapley); elle hesapla aynı."""
    g = np.random.default_rng(3)
    x = g.normal(0, 0.3, size=(251, 5)) @ (np.eye(5) + 0.5)
    y = x @ [1, 0.5, 0, -0.3, 0.2] + g.normal(size=251)
    shares, _ = influence.split(y, x, [250])
    past, target = x[:250] - x[:250].mean(axis=0), y[:250] - y[:250].mean()

    def explained(names):
        names = list(names)
        return x[250][names] @ np.linalg.lstsq(past[:, names], target, rcond=None)[0] if names else 0.0

    by_hand = np.zeros(5)
    for order in itertools.permutations(range(5)):
        for place, name in enumerate(order):
            by_hand[name] += explained(order[:place + 1]) - explained(order[:place])
    assert np.allclose(shares[0], by_hand / math.factorial(5))
    turned, _ = influence.split(y, x[:, ::-1], [250])
    assert np.allclose(turned[0], shares[0][::-1])


def test_missing_days_in_the_window_are_left_out():
    g = np.random.default_rng(4)
    x = g.normal(size=(300, 5))
    y = x.sum(axis=1)
    y[100:130] = np.nan
    shares, _ = influence.split(y, x, [299])
    assert shares[0].sum() == pytest.approx(x[299].sum(), abs=1e-6)


def test_stock_is_not_part_of_its_own_sector():
    closes = world()[2]
    crash = closes["PLD"].copy()
    crash.loc[DAYS[1100]:] *= 0.7
    day = influence.measure("PLD", closes | {"PLD": crash}, SINCE).days.loc[DAYS[1100]]
    usual = influence.measure("PLD", closes, SINCE).days.loc[DAYS[1100]]
    assert day["sector"] == pytest.approx(usual["sector"]) and day["own"] < -25


def test_sector_rules():
    real_estate = influence.peers("PLD")
    assert real_estate.name == "Gayrimenkul" and not real_estate.shared and len(real_estate.others("PLD")) >= influence.MIN_PEERS
    table = symbols.load_symbols().set_index("symbol")
    for symbol in ("VNA.DE", "RIO.L", "THYAO.IS", "7203.T", "SAP.DE"):
        found = influence.peers(symbol)
        assert found and symbol in found.members and len(found.others(symbol)) >= influence.MIN_PEERS
        abroad = {table["exchange"][member] for member in found.members} - {table["exchange"][symbol]}
        assert abroad <= {"XETRA", "LSE"} and bool(abroad) == found.shared
    assert not any(symbols.is_delisted(member) for member in influence.peers("THYAO.IS").members)


def test_small_fine_sector_joins_the_whole_group():
    """"Ödeme sistemleri" tek başına küçük: Visa bütün finans şirketleriyle ölçülür, yalnız öbür küçüklerle değil."""
    visa = influence.peers("V")
    assert visa.name == "Finans" and {"MA", "JPM", "BAC"} <= set(visa.members)
    assert influence.peers("JPM").name == "Banka"
    assert {"PGSUS.IS", "RYSAS.IS"} <= set(influence.peers("THYAO.IS").members)  # sektör ve grup aynı adı taşıyınca grubun hepsi


def test_other_share_class_is_not_in_the_sector():
    assert "GOOG" not in influence.peers("GOOGL").others("GOOGL") and "MSFT" in influence.peers("GOOGL").others("GOOGL")


def test_stock_without_a_sector_is_measured_against_the_market(monkeypatch):
    causes, _, closes = world()
    monkeypatch.setattr(influence, "peers", lambda symbol: None)
    answer = influence.measure("PLD", closes, SINCE)
    assert answer.peers is None
    assert (answer.days[["rate", "oil", "gold", "currency", "rest"]] == 0).all().all()
    assert answer.days["market"].corr(causes["market"].loc[answer.days.index]) > 0.99


def test_short_history_gives_no_days():
    closes = world()[2]
    young = influence.measure("PLD", closes | {"PLD": closes["PLD"].iloc[-150:]}, SINCE)
    assert young.days.empty and influence.measure("PLD", {k: v for k, v in closes.items() if k != "PLD"}, SINCE).days.empty


def test_american_close_reaches_tokyo_the_next_day():
    index = pd.bdate_range("2026-01-05", periods=5)
    flat = pd.Series(100.0, index)
    jump = flat.where(index < index[2], 110.0)
    closes = {"^N225": flat, "^TNX": flat, "BZ=F": jump, "GC=F": flat, "JPY=X": flat, "^GSPC": flat, "DX-Y.NYB": flat}
    assert influence.causes("jp", closes)["oil"].idxmax() == index[3]
    assert influence.causes("us", closes)["oil"].idxmax() == index[2]


def test_needed_symbols_and_speed():
    needed = influence.symbols_needed("PLD")
    assert {"PLD", "^GSPC", "^TNX", "BZ=F", "GC=F", "DX-Y.NYB"} <= set(needed) and len(needed) == len(set(needed))
    with pytest.raises(ValueError):
        influence.symbols_needed("BTC-USD")


def test_sector_itself_has_no_company_share():
    _, _, closes = world()
    days = influence.measure_sector("PLD", closes, SINCE).days
    assert (days["own"] == 0).all() and np.allclose(days["move"], days[[*influence.CAUSES, "rest"]].sum(axis=1))
    assert len(days) > 450


def drop(closes, symbol, days):
    return closes | {symbol: closes[symbol].drop(days)}


def test_day_without_a_close_is_not_measured():
    """Fiyatı daha gelmemiş gün "hareket etmedi" sayılmaz."""
    closes = world()[2]
    late = influence.measure("PLD", drop(closes, "PLD", DAYS[-3:]), SINCE).days
    assert late.index[-1] == DAYS[-4]
    oil = influence.measure("PLD", drop(closes, "BZ=F", DAYS[-3:]), SINCE).days
    assert oil.index[-1] == DAYS[-4]
    members = dict(closes)
    for symbol in influence.peers("PLD").others("PLD"):
        members = drop(members, symbol, DAYS[-3:])
    assert influence.measure("PLD", members, SINCE).days.index[-1] == DAYS[-4]


@pytest.mark.parametrize("late_too", [["BZ=F"], ["^GSPC"], []])
def test_todays_candle_may_come_before_the_other_prices(late_too):
    """G-2100: Tokyo kapandı, sektörün ve nedenlerin bugünkü fiyatı gece gelecek: gün ölçülmez, hisse yine açılır."""
    closes = world()[2]
    for symbol in [*influence.peers("PLD").others("PLD"), *late_too]:
        closes = drop(closes, symbol, DAYS[-1:])
    assert influence.measure("PLD", closes, SINCE).days.index[-1] == DAYS[-2]


def test_long_halt_puts_the_whole_move_on_the_reopening_day():
    closes = world()[2]
    halted = influence.measure("PLD", drop(closes, "PLD", DAYS[1100:1130]), SINCE).days
    assert not halted.index.isin(DAYS[1100:1130]).any()
    assert halted.at[DAYS[1130], "move"] == pytest.approx((closes["PLD"].iloc[1130] / closes["PLD"].iloc[1099] - 1) * 100)


def test_member_that_did_not_trade_stays_out_of_the_day():
    calendar = DAYS[:10]
    steady = pd.Series(100 * 1.02 ** np.arange(10), calendar)
    closes = {name: steady for name in "ABCDE"} | {name: steady.drop(calendar[5]) for name in "FGHI"}
    assert np.allclose(influence.basket(calendar, closes, tuple("ABCDEFGHI")).iloc[2:], 2.0)
    assert influence.basket(calendar, closes, tuple("ABFGHI")).iloc[5:7].isna().all()


def test_a_bankrupt_member_does_not_move_the_sector():
    """20.11.2026: iflas etmiş Wirecard %70 oynadı, düşen Alman finans sektörü artıda göründü."""
    calendar = pd.bdate_range("2024-01-01", periods=300)
    daily = pd.Series(np.where(np.arange(300) % 2, 1.0, -1.0), calendar)
    closes = {name: 100 * (1 + daily / 100).cumprod() for name in "ABCDEFGH"}
    closes["X"] = 100 * (1 + 12 * daily / 100).cumprod()
    closes["X"].iloc[-1] = closes["X"].iloc[-2] * 1.7
    assert influence.basket(calendar, closes, tuple("ABCDEFGHX")).iloc[-1] == pytest.approx(daily.iloc[-1])


def test_one_real_jump_does_not_remove_a_healthy_member():
    calendar = pd.bdate_range("2024-01-01", periods=300)
    daily = pd.Series(np.where(np.arange(300) % 2, 1.2, -1.2), calendar)
    closes = {name: 100 * (1 + daily / 100).cumprod() for name in "ABCDEFGH"}
    jumped = daily.copy()
    jumped.iloc[200], jumped.iloc[-1] = 65.0, 2.2
    closes["X"] = 100 * (1 + jumped / 100).cumprod()
    assert influence.basket(calendar, closes, tuple("ABCDEFGHX")).iloc[-1] > daily.iloc[-1] + 0.01


def test_foreign_holiday_is_measured_with_the_home_group():
    """İngiltere tatilinde ortak sepetten yalnız Deutsche Bank işlem görür: o gün ve ertesi gün Alman finans şirketleri sayılır."""
    group = influence.peers("CBK.DE")
    assert {"ALV.DE", "DBK.DE"} <= set(group.stand_ins) and set(group.stand_ins) <= set(influence.symbols_needed("CBK.DE"))
    g = np.random.default_rng(3)
    field = pd.Series(g.normal(0, 1, len(DAYS)), DAYS)
    closes = {name: 100 * (1 + (field + pd.Series(g.normal(0, 1, len(DAYS)), DAYS)) / 100).cumprod() for name in influence.symbols_needed("CBK.DE")}
    holiday = DAYS[1100]
    closes = {name: close.drop(holiday) if name.endswith(".L") else close for name, close in closes.items()}
    days = influence.measure("CBK.DE", closes, SINCE).days
    assert days.loc[DAYS[1099]:DAYS[1102], "by_sector"].all()


def test_banks_are_compared_with_banks_of_both_countries():
    """Almanya'da iki banka var: Commerzbank'ın hareketini İngiliz bankaları, Alman sigortacılarından iyi açıklıyor (%43'e karşı %30)."""
    banks = influence.peers("CBK.DE")
    assert banks.name == "Banka" and banks.shared and {"DBK.DE", "BARC.L"} <= set(banks.members) and "ALV.DE" not in banks.members
    assert not influence.peers("BAS.DE").shared  # kendi ülkesinde yeterli kimya şirketi var


def test_zero_price_spoils_only_its_own_days():
    closes = world()[2]
    broken = closes["BZ=F"].copy()
    broken.iloc[900] = 0.0
    days = influence.measure("PLD", closes | {"BZ=F": broken}, SINCE).days
    assert len(days) == len(influence.measure("PLD", closes, SINCE).days) and np.isfinite(days["oil"]).all()


def test_one_wild_day_does_not_make_a_cause_known():
    """Petrolün %24 düştüğü, sektörün de çöktüğü tek gün, ilgisiz nedeni 250 gün boyunca "biliniyor" yapmasın."""
    closes = world()[2]
    gold = closes["GC=F"].copy()
    gold.iloc[1050:] *= 0.76
    others = {symbol: closes[symbol].where(closes[symbol].index < DAYS[1050], closes[symbol] * 0.85) for symbol in influence.peers("PLD").members}
    days = influence.measure("PLD", closes | others | {"GC=F": gold}, SINCE).days.loc[DAYS[1051]:DAYS[1290]]
    assert days["gold"].abs().mean() < 0.35


def test_thin_sector_falls_back_to_the_market():
    closes = world()[2]
    few = {symbol: close for symbol, close in closes.items() if symbol not in influence.peers("PLD").others("PLD")[4:]}
    days = influence.measure("PLD", few, SINCE).days
    assert len(days) > 400 and not days["by_sector"].any()
    assert influence.measure("PLD", closes, SINCE).days["by_sector"].all()


def test_sector_or_market_is_chosen_from_earlier_days_only():
    """Üyeleri sonradan halka açılan sektör: eski günler borsayla, yeterli geçmiş birikince sektörle; sonraki gün eskiyi değiştirmez."""
    closes = world()[2]
    young = closes | {symbol: closes[symbol].iloc[950:] for symbol in influence.peers("PLD").others("PLD")}
    days = influence.measure("PLD", young, SINCE).days
    assert not days["by_sector"].loc[:DAYS[1140]].any() and days["by_sector"].loc[DAYS[1160]:].all()
    short = influence.measure("PLD", {name: close.loc[:DAYS[1200]] for name, close in young.items()}, SINCE).days
    pd.testing.assert_frame_equal(short, days.loc[:DAYS[1200]])


def test_sector_move_during_a_halt_is_not_the_company():
    closes = world(own=0.05)[2]
    halt = DAYS[1100:1110]
    fallen = {symbol: close.where((close.index < halt[3]), close * 0.85) for symbol, close in closes.items() if symbol in influence.peers("PLD").members}
    row = influence.measure("PLD", drop(closes | fallen, "PLD", halt), SINCE).days.loc[DAYS[1110]]
    assert row["move"] < -10 and abs(row["own"]) < 5 and row["sector"] < -10
    assert row[[*influence.CAUSES, "rest"]].sum() == pytest.approx(row["sector"])


def test_market_link_is_tested_too(monkeypatch):
    closes = world()[2]
    alone = level(np.random.default_rng(9).normal(0, 1, len(DAYS)))
    monkeypatch.setattr(influence, "peers", lambda symbol: None)
    assert influence.measure("PLD", closes | {"PLD": alone}, SINCE).days["market_known"].mean() < 0.2
    assert influence.measure("PLD", closes, SINCE).days["market_known"].all()


def test_row_quantiles_equal_those_of_pandas():
    g = np.random.default_rng(5)
    table = pd.DataFrame(g.normal(size=(300, 9))).mask(lambda known: g.random(known.shape) < 0.4)
    table.iloc[0] = np.nan
    for part in (0.1, 0.9):
        ours = influence._quantile(np.sort(table.to_numpy(), axis=1), part)
        np.testing.assert_allclose(ours, table.quantile(part, axis=1).to_numpy(), rtol=1e-12)
