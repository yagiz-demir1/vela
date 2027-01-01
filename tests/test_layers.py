"""G-1220, G-1221: katman motoru (spot, vadeli, opsiyon) elle hesaplanmış örneklerle ve tek pozisyonlu motorla karşılaştırarak."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.backtest import run_backtest
from vela.engine.layers import (cut_legs, konum, lagged_legs, layer_report, masked_legs, opsiyon, prepared_legs, roll_days,
                                run_layers, spot, third_fridays, trade_days, trade_gains, vadeli)
from vela.engine.options import REALIZED_TO_INDEX, option_price, strike_vol
from vela.engine.portfolio import run_portfolio
from vela.metrics.trades import net_trade_returns
from vela.research.layered import Account, LayeredBook


def days(count, start="2020-01-01"):
    return pd.bdate_range(start, periods=count)


def series(values, start="2020-01-01"):
    return pd.Series(np.asarray(values, dtype=float), index=days(len(values), start))


def noisy(count=1500, seed=3):
    rng = np.random.default_rng(seed)
    return series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, count))), "2010-01-01")


def run(close, legs, *args, **options):
    return run_layers(close, prepared_legs(legs, close.index), *args, **options)


# --- tek pozisyonlu motorla aynı sonuç ---

@pytest.mark.parametrize("leg,side", [(spot, 1), (lambda target: vadeli(target, gecis_bps=0), 1),
                                      (lambda target: vadeli(target, teminat=1, gecis_bps=0), -1)],
                         ids=["spot", "vadeli alış", "vadeli açığa satış"])
def test_single_layer_equals_the_existing_engine(leg, side):
    """Faizli, maliyetli: tam pozisyon spotta da vadelide de eski motorun sonucunu verir."""
    close = noisy()
    held = (close > close.rolling(50).mean()).astype(float) * side
    cash = pd.Series(0.0001 if side > 0 else 0.0, index=close.index)
    old = run_backtest(close, held, cost_bps=5, cash_returns=cash, short_interest=True)
    new = run(close, leg(held), 5, cash)
    assert new.stats["margin_calls"] == []
    assert np.allclose(new.equity, old["equity"], rtol=1e-10)


def test_contributions_add_up_to_the_daily_return():
    close = noisy()
    risky = close < close.rolling(50).mean()
    result = run(close, [spot(0.9), vadeli(-0.5 * risky), opsiyon("satim", 95, 30, kosul=risky, oynaklik=20)], 5,
                 pd.Series(0.0001, index=close.index), pd.Series(2.5, index=close.index))
    assert len(result.trades) > 20
    assert np.allclose(result.contributions.sum(axis=1)[1:], result.returns.to_numpy()[1:], atol=1e-12)


# --- vadeli ---

def test_leverage_doubles_the_move_and_pays_interest():
    """İki kat alış: +%10 günde 2·%10 − 2·faiz + (tamamı nakitte duran sermayenin) faizi."""
    result = run(series([100, 110]), vadeli(2), 0, series([0, 0.001]))
    assert result.returns.iloc[1] == pytest.approx(2 * (0.10 - 0.001) + 0.001)


def test_units_stay_fixed_until_the_target_changes_or_the_rebalance_day():
    close = series([100, 110, 121])
    fixed = run(close, vadeli(2)).returns
    daily = run(close, vadeli(2, denge=1)).returns
    assert fixed.iloc[2] == pytest.approx(2 * 11 / 100 / 1.2)  # kaldıraç kazançla 1,83'e indi
    assert daily.iloc[2] == pytest.approx(0.2)


def test_margin_call_cuts_the_position_and_is_reported():
    """10 kat, %10 teminat: %2 düşüşte sermaye 0,80, gereken sürdürme teminatı 0,98·10·%10/1,1 = 0,89 → küçültülür."""
    result = run(series([100, 98, 98, 107.8]), vadeli(10))
    assert result.stats["margin_calls"] == ["2020-01-02"]
    assert result.equity.iloc[1] == pytest.approx(0.8)
    # küçülen pozisyon tam teminatına sığar: 0,8 sermaye → 8 birimlik pozisyon (yine 10 kat); %10 çıkış +0,8
    assert result.equity.iloc[3] == pytest.approx(1.6)
    assert result.stats["peak_leverage"] == pytest.approx(10.0)


def test_capital_can_be_wiped_out_but_not_below_zero():
    result = run(series([100, 85, 100, 120]), vadeli(10))
    assert result.equity.tolist() == [1.0, 0.0, 0.0, 0.0]
    assert result.stats["ruined"] == "2020-01-02"
    assert result.returns.tolist() == [0.0, -1.0, 0.0, 0.0]


def test_roll_days_and_cost():
    """Vade ayları 3, 6, 9, 12; geçiş üçüncü cumadan bir hafta önce. 2020: 13 Mart, 12 Haziran, 11 Eylül, 11 Aralık."""
    index = days(262)
    rolled = index[roll_days(index, 3)]
    assert [day.date().isoformat() for day in rolled] == ["2020-03-13", "2020-06-12", "2020-09-11", "2020-12-11"]
    assert roll_days(index, 1).sum() == 12
    flat = pd.Series(100.0, index=index)
    assert run(flat, vadeli(2, gecis_bps=10)).equity.iloc[-1] == pytest.approx((1 - 0.002) ** 4, rel=1e-4)
    own = run(flat, vadeli(1), 5)  # yazılmazsa iki işlem maliyeti; ayrıca açılış
    assert own.equity.iloc[-1] == pytest.approx(1 - 0.0005 - 4 * 0.001, rel=1e-4)
    assert own.stats["legs"][0]["rolls"] == 4


def test_roll_interval_does_not_depend_on_the_calendar():
    """`gecis_ay` 12'yi bölmese de aralık aynı kalır (5 ayda bir: mayıs, ekim, mart ...)."""
    index = pd.bdate_range("2015-01-01", "2019-12-31")
    for months in (1, 3, 5, 7, 12):
        found = index[roll_days(index, months)]
        gaps = {12 * (b.year - a.year) + b.month - a.month for a, b in zip(found, found[1:])}
        assert gaps == {months}
    assert set(index[roll_days(index, 3)].month) == {3, 6, 9, 12}


def test_roll_day_moves_past_a_holiday():
    index = days(80).drop(pd.Timestamp("2020-03-13"))
    assert [day.date().isoformat() for day in index[roll_days(index, 3)]] == ["2020-03-16"]


# --- opsiyon ---

def test_third_fridays():
    found = third_fridays(*(pd.Timestamp(day).to_datetime64().astype("datetime64[D]").astype(int) for day in ("2020-01-01", "2020-05-01")))
    assert [str(np.datetime64(int(day), "D")) for day in found] == ["2020-01-17", "2020-02-21", "2020-03-20", "2020-04-17", "2020-05-15"]


def test_put_is_bought_settled_and_renewed():
    """1 Ocak 2020: 30 güne en yakın vade 17 Ocak (16 gün) ile 21 Şubat (51 gün) arasından 17 Ocak. Fiyat vadede 80."""
    index = days(20)
    close = pd.Series(np.where(index < "2020-01-17", 100.0, 80.0), index=index)
    result = run(close, opsiyon("satim", kullanim=95, vade=30, makas=0, oynaklik=20))
    premium = option_price(False, 100, 95, 16, strike_vol(REALIZED_TO_INDEX * 0.20, 100, 95, 16), 0.0) / 100
    at = index.get_loc(pd.Timestamp("2020-01-17"))
    assert result.equity.iloc[0] == pytest.approx(1.0)  # prim ödendi, opsiyon eldedir
    assert result.equity.iloc[at] == pytest.approx(1 - premium + 0.15)
    assert [trade[1:] for trade in result.trades] == [(0, at), (at, len(index) - 1)]
    row = result.stats["legs"][0]
    assert row["payoff"] == pytest.approx(0.15 / result.equity.iloc[at - 1])


def test_option_closes_when_the_condition_ends_and_spread_is_paid():
    close = series([100.0] * 6)
    want = series([1, 1, 1, 0, 0, 0]) > 0
    free = run(close, opsiyon("satim", 100, 30, kosul=want, makas=0, oynaklik=20))
    paid = run(close, opsiyon("satim", 100, 30, kosul=want, makas=10, oynaklik=20))
    vol = strike_vol(REALIZED_TO_INDEX * 0.2, 100, 100, 16)  # başa başta vade değiştirmez
    bought = option_price(False, 100, 100, 16, vol, 0) / 100
    sold = option_price(False, 100, 100, 11, vol, 0) / 100  # 6 Ocak pazartesi
    assert free.equity.iloc[-1] == pytest.approx(1 - bought + sold)
    assert paid.equity.iloc[-1] == pytest.approx(1 - bought + sold - 0.1 * (bought + sold), rel=1e-3)
    assert free.trades == [(0, 0, 3)]


def test_put_limits_the_loss_of_a_full_position():
    index = days(12)
    crash = pd.Series(np.where(index < "2020-01-10", 100.0, 50.0), index=index)
    hedged = run(crash, [spot(1.0), opsiyon("satim", 95, 30, makas=0, oynaklik=20)])
    assert run(crash, spot(1.0)).equity.iloc[-1] == pytest.approx(0.5)
    assert hedged.equity.iloc[-1] == pytest.approx(0.95, abs=0.01)


@pytest.mark.parametrize("option", [dict(tur="satim", kullanim=95), dict(tur="satim", kullanim=100),
                                    dict(tur="alim", kullanim=105, adet=-1)], ids=["put 95", "put 100", "call satışı"])
def test_volatility_given_in_the_code_is_priced_like_the_index(option):
    """G-1280: kodda verilen gerçekleşen oynaklık da oynaklık endeksinin düzeltmesinden geçer. Eskiden ham kullanılıyordu:
    satım opsiyonu ucuz, satılan alım opsiyonu pahalı çıkıyordu."""
    close = noisy()
    own = 100 * np.log(close).diff().rolling(30).std() * np.sqrt(252)
    given = run(close, [spot(1.0), opsiyon(**option, oynaklik=own)])
    index = run(close, [spot(1.0), opsiyon(**option)], index_vol=REALIZED_TO_INDEX * own)
    assert np.allclose(given.equity, index.equity, rtol=1e-12)
    raw = option_price(False, 100, 95, 30, 0.2, 0.02)
    assert option_price(False, 100, 95, 30, strike_vol(REALIZED_TO_INDEX * 0.2, 100, 95, 30), 0.02) > 1.4 * raw


def test_no_option_without_volatility_data():
    close = series([100.0] * 6)
    vol = series([np.nan, np.nan, 20, 20, 20, 20])
    result = run(close, opsiyon("satim", 95), index_vol=vol)
    assert result.stats["waiting"] == 2 and result.trades == [(0, 2, 5)]


def test_covered_call_needs_no_margin_but_a_naked_one_does():
    close = series([100, 130, 160, 200.0])
    covered = run(close, [spot(1.0), opsiyon("alim", 105, 30, adet=-1, oynaklik=20)])
    naked = run(close, opsiyon("alim", 105, 30, adet=-1, oynaklik=20))
    assert covered.stats["margin_calls"] == [] and covered.equity.iloc[-1] > 1
    assert naked.stats["margin_calls"] and naked.equity.iloc[-1] < covered.equity.iloc[-1]


def test_call_sold_against_a_hedged_position_is_naked():
    """Spot vadeliyle kapatılmışsa satılan alım opsiyonunu karşılayan bir şey yoktur."""
    call = opsiyon("alim", 105, 30, adet=-1, oynaklik=20)
    close = series([100, 130, 160, 181.0])  # sermaye 0,24; karşılıksız satışa %15 · 1,81 = 0,27 teminat gerekir
    assert run(close, [spot(1.0), vadeli(-1.0, teminat=1), call]).stats["margin_calls"]
    assert not run(close, [spot(1.0), call]).stats["margin_calls"]


def test_premium_of_a_sold_option_is_not_counted_twice_in_the_margin():
    """Sermaye satılan opsiyonun borcu düşülmüş hâlidir; teminat primi bir daha istemez. %25 düşüşte 2 satım opsiyonu:
    sermaye ~0,5, gereken 2 · %10 · 75 = 0,15."""
    assert run(series([100, 90, 80, 75.0]), opsiyon("satim", 100, adet=-2, oynaklik=20)).stats["margin_calls"] == []


def test_option_size_follows_its_target():
    close = series([100.0] * 6)
    want = series([1.0, 1, 1, 2, 2, 1])
    result = run(close, opsiyon("satim", 95, 90, adet=want, oynaklik=30))
    one = run(close, opsiyon("satim", 95, 90, oynaklik=30))
    daily = result.contributions[:, 0] - one.contributions[:, 0]
    assert daily[1:3] == pytest.approx([0, 0]) and daily[3] < 0  # ikinci opsiyonun alış satış farkı
    assert result.contributions[4, 0] == pytest.approx(2 * one.contributions[4, 0], rel=0.05)
    assert result.stats["legs"][0]["premium"] == pytest.approx(2 * one.stats["legs"][0]["premium"], rel=0.05)
    assert len(result.trades) == 1


def test_double_cost_multiplies_every_cost():
    close = noisy()
    legs = prepared_legs([spot(1.0), vadeli(-0.5), opsiyon("satim", 95, oynaklik=20)], close.index)
    once, twice = (run_layers(close, legs, 5, cost_multiple=multiple).stats["legs"] for multiple in (1.0, 2.0))
    assert [b["cost"] / a["cost"] for a, b in zip(once, twice)] == pytest.approx([2, 2, 2], rel=0.05)


# --- rapor ve yardımcılar ---

def test_renewal_day_is_counted_once():
    close = noisy()
    result = run(close, opsiyon("satim", 95, oynaklik=20), 0)
    assert len(result.trades) > 50
    covered = [day for _, first, end in trade_days(result) for day in range(first, end + 1)]
    assert len(covered) == len(set(covered)) == len(close)
    before = np.concatenate([[1.0], result.equity.to_numpy()[:-1]])
    entry = [before[first] for _, first, _ in trade_days(result)]
    assert (trade_gains(result) * entry).sum() == pytest.approx((result.contributions[:, 0] * before).sum())


def test_trade_return_is_the_money_earned_over_the_capital_at_entry():
    """G-1281: günlük katkıların düz toplamı bileşik getiri değildir; çok kaldıraçlı uzun işlemde işareti bile değişirdi."""
    close = series(100 * np.cumprod(1 + np.tile([0.10, -0.09], 200)))
    result = run(close, vadeli(5.0, denge=1), 0)
    assert result.contributions[:, 0].sum() > 0.5 and result.equity.iloc[-1] < 0.5  # toplam artı, para eksi
    assert trade_gains(result) == pytest.approx([result.equity.iloc[-1] - 1])
    assert layer_report(result, prepared_legs(vadeli(5.0, denge=1), close.index))[0]["win_rate"] == 0
    held = run(close, spot(1.0), 0)
    assert trade_gains(held) == pytest.approx([held.equity.iloc[-1] - 1])


@pytest.mark.parametrize("make", [lambda index: opsiyon("satim", oynaklik=20),
                                  lambda index: vadeli(pd.Series([1.0] * (len(index) - 1) + [-1.0], index=index))],
                         ids=["opsiyon yenilenir", "vadeli yön değiştirir"])
def test_trade_opened_on_the_last_day_has_no_gain_yet(make):
    """Veri vade gününde (20.03.2020, üçüncü cuma) biterse o gün açılan işlemin sayılacak günü yoktur."""
    close = noisy(57).set_axis(pd.bdate_range("2020-01-02", "2020-03-20"))
    result = run(close, make(close.index), 5)
    assert result.trades[-1][1:] == (56, 56) and result.trades[-2][2] == 56
    assert trade_gains(result)[-1] == 0 and np.isfinite(trade_gains(result)).all()


def test_report_has_one_row_per_layer_and_interest():
    close = noisy()
    legs = prepared_legs([spot(1.0), vadeli(-0.5), opsiyon("satim", 95, oynaklik=20)], close.index)
    result = run_layers(close, legs, 5, pd.Series(0.0001, index=close.index))
    rows = layer_report(result, legs)
    assert [row["kind"] for row in rows] == ["spot", "vadeli", "opsiyon", "faiz"]
    years = (len(close) - 1) / 252
    assert sum(row["contribution"] for row in rows) * years == pytest.approx(result.contributions.sum())
    assert rows[1]["short"] and rows[1]["rolls"] > 20 and rows[2]["premium"] > rows[2]["payoff"] >= 0


def test_konum_holds_between_entry_and_exit():
    entry, exit = series([0, 1, 0, 0, 0, 1]) > 0, series([0, 0, 0, 1, 0, 1]) > 0
    assert konum(entry, exit).tolist() == [0, 1, 1, 0, 0, 1]


def test_cut_and_lag():
    close = series([1, 2, 3, 4])
    legs = prepared_legs(vadeli(close / 2), close.index)
    assert cut_legs(legs, close.index[2:])[0].target.tolist() == [1.5, 2.0]
    assert lagged_legs(legs)[0].target.tolist() == [0, 0.5, 1.0, 1.5]


@pytest.mark.parametrize("make,text", [
    (lambda: spot(1.5), "spot oranı"), (lambda: [spot(0.6), spot(0.6)], "toplamı"), (lambda: vadeli(11), "Kaldıraç 11"),
    (lambda: vadeli(1, teminat=0), "teminat"), (lambda: opsiyon("put2"), "opsiyon türü"), (lambda: opsiyon("satim", vade=365), "vade"),
    (lambda: opsiyon("satim", kullanim=0.95), "kullanim"), (lambda: [spot(0.1)] * 7, "En çok"),
    (lambda: [spot(1.0), 3], "Katman listesinde"), (lambda: spot(np.inf), "sonsuz"),
    (lambda: spot(pd.Series([1.0])), "tarihleri"), (lambda: [vadeli(6), vadeli(6)], "teminat sermayeyi aşıyor"),
    (lambda: opsiyon("satim", adet=-8), "teminat sermayeyi aşıyor")])
def test_wrong_layers_explain_themselves(make, text):
    with pytest.raises(ValueError, match=text):
        prepared_legs(make(), days(4))


def test_best_trades_leave_the_permanent_position_alone():
    """Hep elde tutulan spot "en iyi işlem" sayılmaz; çıkarılan 5 opsiyon işlemi sonucu düşürür."""
    close = noisy()
    legs = prepared_legs([spot(1.0), opsiyon("satim", 95, oynaklik=20)], close.index)
    book = LayeredBook({"X": Account(close, legs, 5)})
    every_day = pd.DataFrame({"X": True}, index=close.index)
    total = book.portfolio(every_day)["equity"].iloc[-1] - 1
    report = book.without_best(every_day)
    assert report["trades"] == book.trade_count() - 1
    assert -0.9 * abs(total) < report["total_return"] < total


def test_symbols_are_separate_accounts_with_equal_shares():
    first, second = series([100, 110, 121]), series([100, 100, 80])
    accounts = {name: Account(close, prepared_legs(spot(1.0), close.index)) for name, close in (("A", first), ("B", second))}
    inside = pd.DataFrame({"A": [True, True, True], "B": [True, True, True]}, index=first.index)
    assert LayeredBook(accounts).portfolio(inside)["returns"].tolist() == pytest.approx([0, 0.05, -0.05])
    inside.loc[inside.index[1:], "B"] = False  # B listeden çıktı: çıktığı günden sonraki getirisi sayılmaz
    assert LayeredBook(accounts).portfolio(inside)["returns"].tolist() == pytest.approx([0, 0.05, 0.10])


@pytest.mark.parametrize("member", [False, True])
def test_accounts_pay_to_keep_equal_shares(member):
    """G-2129: hesapların payını her gün eşitlemek portföy motorundaki kadar öder; kıyas da o motordan geçer."""
    closes = pd.DataFrame({name: noisy(seed=seed) for seed, name in enumerate("ABC")})
    inside = pd.DataFrame(True, closes.index, closes.columns)
    if member:
        inside.loc[closes.index[300]:, "A"] = False
        inside.loc[:closes.index[200], "B"] = False
    accounts = {name: Account(closes[name], masked_legs(prepared_legs(spot(1.0), closes.index), inside[name].to_numpy()), 20)
                for name in closes}
    book, weights = LayeredBook(accounts), inside.div(inside.sum(axis=1), axis=0)
    for multiple in (1, 2):
        expected = run_portfolio(closes, weights, 20.0 * multiple)["equity"]
        np.testing.assert_allclose(book.portfolio(inside, multiple)["equity"], expected, rtol=1e-4 if member else 1e-10)
    assert expected.iloc[-1] < run_portfolio(closes, weights)["equity"].iloc[-1] * 0.99


def test_resizing_an_account_costs_what_its_layers_cost():
    """Nakitteki hesabın payı bedava değişir; 2 kat vadeli, alınıp satılan tutar kadar (iki kat) öder; opsiyon makasını öder."""
    close = series([100.0] * 5)
    assert run(close, spot(0.0), 20).resize.tolist() == [[0]] * 5
    assert run(close, spot(0.5), 20).resize[:, 0] == pytest.approx([0.5 * 0.002] * 5, rel=0.01)
    assert run(close, vadeli(-2.0), 20).resize[:, 0] == pytest.approx([2 * 0.002] * 5, rel=0.01)
    option = run(close, opsiyon("satim", 95, 90, oynaklik=30, makas=10), 20)
    premium = option.stats["legs"][0]["premium"]
    assert option.resize[0, 0] == pytest.approx(0.10 * premium, rel=0.05) and premium > 0


def test_shares_are_equalised_on_days_when_one_market_is_closed():
    """Biri tatildeyken öteki oynar: kapalı borsanın payı da eşitlenir ve öder, portföy motorundaki (kıyastaki) gibi."""
    first, second = noisy(seed=0), noisy(seed=1)
    second = second[np.arange(len(second)) % 3 != 1]
    closes = pd.DataFrame({"A": first, "B": second}).ffill()
    accounts = {name: Account(close, prepared_legs(spot(1.0), close.index), 20) for name, close in (("A", first), ("B", second))}
    inside = pd.DataFrame(True, closes.index, closes.columns)
    expected = run_portfolio(closes, inside / 2, 20.0)["equity"]
    np.testing.assert_allclose(LayeredBook(accounts).portfolio(inside)["equity"], expected, rtol=1e-10)


def test_removed_trades_no_longer_pay_to_be_equalised():
    """En iyi işlemler çıkarılınca kalan hesap, o günlerde nakitte duran hesapla aynı eşitleme maliyetini öder."""
    closes = pd.DataFrame({name: noisy(seed=seed) for seed, name in enumerate("AB")})
    held = pd.Series((np.arange(len(closes)) // 20 % 2 == 0).astype(float), closes.index)
    inside = pd.DataFrame(True, closes.index, closes.columns)

    def book(targets):
        return LayeredBook({name: Account(closes[name], prepared_legs(spot(targets[name]), closes.index), 50) for name in closes})

    whole = book({name: held for name in closes})
    report = whole.without_best(inside)
    gains = []
    for name in closes:
        run_ = whole.symbol_runs()[name]
        gains += [(run_.contributions[first:end + 1, 0].sum(), name, first, end) for _, first, end in trade_days(run_)]
    targets = {name: held.copy() for name in closes}
    for _, name, first, end in sorted(gains, reverse=True)[:5]:
        targets[name].iloc[first:end] = 0.0
    left = book(targets).portfolio(inside)["equity"]
    assert report["total_return"] == pytest.approx(left.iloc[-1] / left.iloc[0] - 1, rel=1e-9)


def test_member_days_are_the_denominator_of_exposure_and_yearly_numbers():
    """Endekste 2 yılın yarısında olan sembol: piyasada kalma %100, yıllık katkı üyelik yıllarına bölünür."""
    index = pd.bdate_range("2020-01-01", periods=504)
    close = pd.Series(np.linspace(100, 200, 504), index=index)
    inside = pd.DataFrame({"X": np.arange(504) < 252}, index=index)
    leg = spot(1.0)
    legs = masked_legs(prepared_legs(leg, index), inside["X"].to_numpy())
    book = LayeredBook({"X": Account(close, legs)})
    row = book.details(close.to_frame("X"), lambda *_: 0.0, inside)["symbols"][0]
    assert row["exposure"] == 1.0 and row["days_held"] == 252
    whole, member = (book.report(days)["rows"][0]["contribution"] for days in (None, inside))
    assert member == pytest.approx(2 * whole, rel=0.01)


@pytest.mark.parametrize("vol", [0.2, "seri", 0, -20])
def test_volatility_written_as_a_fraction_is_refused(vol):  # G-1367
    index = days(60)
    value = pd.Series(np.linspace(0.1, 0.4, 60), index=index) if vol == "seri" else vol
    with pytest.raises(ValueError, match="oynaklik yüzde olarak yazılmalı"):
        prepared_legs(opsiyon("satim", oynaklik=value), index)


def test_volatility_in_percent_with_a_warm_up_is_accepted():  # G-1367
    index = days(60)
    value = pd.Series(np.linspace(1.5, 25, 60), index=index).where(np.arange(60) > 10)
    assert prepared_legs(opsiyon("satim", oynaklik=value), index)[0].vol.notna().sum() == 49
    assert prepared_legs(opsiyon("satim", oynaklik=value * np.nan), index)  # ısınma dönemden uzun: opsiyon alınmaz


@pytest.mark.parametrize("make", [lambda: vadeli(float("nan")), lambda: spot(np.nan), lambda: opsiyon("satim", adet=np.nan),
                                  lambda: opsiyon("satim", oynaklik=np.nan)])
def test_empty_number_is_refused(make):  # G-1367
    with pytest.raises(ValueError, match="boş"):
        prepared_legs(make(), days(4))


def test_one_spike_does_not_hide_a_fraction():  # G-1367
    value = pd.Series(0.6, index=days(60))
    value.iloc[30] = 2.1
    with pytest.raises(ValueError, match="oynaklik yüzde olarak yazılmalı"):
        prepared_legs(opsiyon("satim", oynaklik=value), value.index)


def test_calm_first_years_are_not_a_lookahead_finding():  # G-1367
    """Birim denetimi kesilmiş veride çalışırsa sakin başlayan sembolde her opsiyonlu kod "geleceğe bakıyor" çıkardı."""
    from vela.strategies.python_strategy import compile_strategy, lookahead_dates

    rng = np.random.default_rng(1)
    moves = np.r_[rng.normal(0, 0.0004, 1000), rng.normal(0, 0.006, 1500)]
    close = pd.Series(100 * np.exp(np.cumsum(moves)), index=pd.bdate_range("2010-01-01", periods=2500))
    prices = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
    code = '@strateji(ad="Koruma")\ndef k(f, g, p):\n    return [spot(1.0), opsiyon("satim", oynaklik=g.hv(30))]\n'
    assert lookahead_dates(compile_strategy(code), prices) == []


def test_symbol_row_counts_only_the_days_the_symbol_is_in_the_list():  # G-1402
    dates = pd.bdate_range("2020-01-01", periods=6)
    close = pd.Series([100.0, 110.0, 121.0, 60.5, 60.5, 66.55], index=dates)
    book = LayeredBook({"A": Account(close, prepared_legs(spot(1.0), dates))})
    inside = pd.DataFrame({"A": [True, True, False, False, True, True]}, index=dates)

    def row(mask):
        return book.details(pd.DataFrame({"A": close}), lambda symbol, own: None, mask)["symbols"][0]["strategy"]

    assert row(None) == pytest.approx(-0.3345)
    assert row(inside) == pytest.approx(1.1 * 1.1 * 1.1 - 1)  # çıktığı günün getirisi dahil, dışarıdaki -%50 hariç
    assert row(inside) == pytest.approx(book.portfolio(inside)["equity"].iloc[-1] - 1)


def _switching_book(cost=50, open_end=False):
    closes = pd.DataFrame({name: noisy(seed=seed) for seed, name in enumerate("AB")})
    held = pd.Series((np.arange(len(closes)) // 20 % 2 == 0).astype(float), closes.index)
    if open_end:
        held.iloc[-10:] = 1.0
    legs = prepared_legs(spot(held), closes.index)
    return closes, held, LayeredBook({name: Account(closes[name], legs, cost) for name in closes})


def test_trade_returns_include_the_cost_of_equal_shares():
    """G-2242: katmanlı işlemler ortalamada portföy motorundaki kadar kazanır (orada sermayeye, burada yarısı olan hesaba oran)."""
    closes, held, book = _switching_book(cost=200)
    inside = pd.DataFrame(True, closes.index, closes.columns)
    weights = pd.DataFrame({name: held / 2 for name in closes})
    plain, charged = np.array(book.trade_returns()), np.array(book.trade_returns(inside))
    expected = net_trade_returns(closes, weights, 0.02)
    assert (charged < plain).all()
    assert charged.mean() / 2 == pytest.approx(expected.mean(), abs=0.1 * (plain - charged).mean() / 2)
    rows = book.trade_list(inside)["rows"]
    assert all(worst <= gain + 1e-6 for *_, gain, worst in rows)
    details = book.details(closes, lambda *_: 0.0, inside)
    assert details["win_rate"] == pytest.approx(np.mean(charged > 0), abs=0.01)


def test_equalising_cost_of_trades_adds_up_to_what_the_portfolio_pays():
    """Hep elde tutulan iki hesap: işlemlerin ödediği, portföyün ödediğidir; kapalı borsanın günü son işlem gününe yazılır."""
    first, second = noisy(seed=0), noisy(seed=1)
    second = second[np.arange(len(second)) % 3 != 1]
    accounts = {name: Account(close, prepared_legs(spot(1.0), close.index), 20) for name, close in (("A", first), ("B", second))}
    inside, book = pd.DataFrame(True, first.index, ["A", "B"]), LayeredBook(accounts)
    paid = sum(costs.sum() / 2 for costs in book._trade_costs(inside).values())
    gross = (book._daily(inside) * 0.5).sum(axis=1)
    assert paid == pytest.approx((1 - (1 + book.portfolio(inside)["returns"]) / (1 + gross)).sum(), rel=0.01)


def test_removed_trade_that_is_still_open_pays_nothing_on_the_last_day():
    """G-2242: çıkarılan işlem son gün hâlâ açıksa o günün eşitlemesini de ödemez."""
    closes, held, book = _switching_book(open_end=True)
    closes.iloc[-9:, 0] *= np.linspace(1.5, 3.0, 9)  # A'nın açık işlemi en iyilerden biri
    legs = prepared_legs(spot(held), closes.index)
    book = LayeredBook({name: Account(closes[name], legs, 50) for name in closes})
    inside, seen = pd.DataFrame(True, closes.index, closes.columns), {}
    real = book.portfolio
    book.portfolio = lambda days, removed=None: seen.update(removed) or real(days, removed=removed)
    book.without_best(inside)
    gone = seen["A"][1][:, 0]
    assert gone[-1] and gone.sum() < len(gone)
    at = int(np.flatnonzero(np.diff(gone.astype(int)) == -1)[0])
    assert held.iloc[at] == 1 and held.iloc[at + 1] == 0  # kapanan işlemin kapanış günü çıkarılmaz


def test_layer_row_has_the_same_win_rate_as_the_trades():
    """G-2242: "Katmanlar" tablosu aynı işlemleri işlem listesiyle aynı ölçüde sayar."""
    closes, _, book = _switching_book(cost=400)
    inside = pd.DataFrame(True, closes.index, closes.columns)
    rate = book.details(closes, lambda *_: 0.0, inside)["win_rate"]
    assert rate != pytest.approx(book.win_rate())  # maliyet bazı işlemleri kayba çevirir
    assert book.report(inside)["rows"][0]["win_rate"] == pytest.approx(rate)
