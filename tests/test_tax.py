"""G-1100: sermaye kazancı vergisi ve yıllık fon gideri sonrası sermaye (`vela.engine.tax.net_of_tax`).

Örnekler elle hesaplanır; kazançlar tek günde sıçrar ki vergi tutarı bileşik etkiyle bulanmasın.
"""

import pandas as pd
import pytest

from vela.engine.tax import net_of_tax

DAYS = pd.bdate_range("2020-01-01", "2021-12-31")
LAST_2020 = DAYS.get_loc(pd.Timestamp("2020-12-31"))


def series(values: dict, start: float) -> pd.Series:
    """Basamaklı seri: `values` gün sırası → o günden sonraki değer."""
    out = pd.Series(float(start), index=DAYS)
    for position, value in sorted(values.items()):
        out.iloc[position:] = value
    return out


def test_gain_is_taxed_when_the_position_is_sold():
    # 1 → 2 (gün 10, pozisyondayken), gün 20'de satış: kazanç 1, vergi %25 → 0,25; kalan 1,75.
    equity, positions = series({10: 2.0}, 1.0), series({20: 0.0}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["equity"].iloc[19] == pytest.approx(2.0)  # satıştan önce vergi yok
    assert net["equity"].iloc[20] == pytest.approx(1.75)
    assert net["final"] == pytest.approx(1.75)
    assert net["tax"] == pytest.approx(0.25)


def test_exempt_share_lowers_the_taxed_gain():
    # Kazancın %30'u muaf (Almanya, hisse fonu): vergi 0,25 × 0,7 × 1 = 0,175 → 1,825.
    equity, positions = series({10: 2.0}, 1.0), series({20: 0.0}, 1.0)
    assert net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7)["final"] == pytest.approx(1.825)


def test_unsold_gain_is_taxed_only_in_the_final_value():
    # Al-tut: hiç satış yok; eğri vergisiz kalır, "bugün satılsa" değeri 2 − 0,25 = 1,75.
    equity, positions = series({10: 2.0}, 1.0), series({}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["equity"].iloc[-1] == pytest.approx(2.0)
    assert net["final"] == pytest.approx(1.75)
    assert net["tax"] == pytest.approx(0.25)


def test_loss_is_carried_to_the_next_year():
    # 2020: 1 → 0,8 satıldı (zarar 0,2). 2021: 0,8 → 1,2 satıldı (kazanç 0,4). Vergi 0,25 × (0,4 − 0,2) = 0,05 → 1,15.
    equity = series({10: 0.8, LAST_2020 + 10: 1.2}, 1.0)
    positions = series({20: 0.0, LAST_2020 + 5: 1.0, LAST_2020 + 20: 0.0}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["final"] == pytest.approx(1.15)
    assert net["tax"] == pytest.approx(0.05)


def test_loss_later_in_the_same_year_refunds_the_tax_already_paid():
    # Kazanç 0,5 satıldı: vergi 0,125 → 1,375. Sonra %20 zarar (−0,275) satıldı: yılın net kazancı 0,225,
    # vergisi 0,05625; fazla ödenen 0,06875 geri gelir: 1,1 + 0,06875 = 1,16875.
    equity = series({10: 1.5, 40: 1.2}, 1.0)
    positions = series({20: 0.0, 30: 1.0, 50: 0.0}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["equity"].iloc[20] == pytest.approx(1.375)
    assert net["final"] == pytest.approx(1.16875)
    assert net["tax"] == pytest.approx(0.05625)


def test_half_sale_realizes_half_of_the_gain():
    # 1 → 2, pozisyon 1'den 0,5'e iner: kazancın yarısı (0,5) gerçekleşir, vergi 0,125.
    equity, positions = series({10: 2.0}, 1.0), series({20: 0.5}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["equity"].iloc[-1] == pytest.approx(1.875)
    assert net["final"] == pytest.approx(1.75)


def test_interest_earned_in_cash_is_taxed_in_full():
    # Nakitte kazanılan faiz muafiyetten yararlanmaz: 0,1 × 0,25 = 0,025 → 1,075.
    equity, positions = series({10: 1.1}, 1.0), series({}, 0.0)
    assert net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7)["final"] == pytest.approx(1.075)


def test_fund_cost_is_charged_only_while_invested():
    # Fiyat sabit, yıllık gider %1, 730 takvim günü: tam yatırımda ≈ 0,98; nakitte 1.
    flat = series({}, 1.0)
    held = net_of_tax(flat, series({}, 1.0), fund_rate=0.01)
    assert held["final"] == pytest.approx(0.98, abs=0.001)
    assert held["tax"] == 0.0
    assert net_of_tax(flat, series({}, 0.0), fund_rate=0.01)["final"] == 1.0
    assert net_of_tax(flat, series({}, -1.0), fund_rate=0.01)["final"] == 1.0  # açığa satışta fon yok


def test_zero_rates_change_nothing():
    equity, positions = series({10: 2.0, 40: 1.5}, 1.0), series({20: 0.0, 30: 1.0}, 1.0)
    net = net_of_tax(equity, positions)
    pd.testing.assert_series_equal(net["equity"], equity)
    assert net["final"] == equity.iloc[-1] and net["tax"] == 0.0


def test_entry_day_gain_counts_as_position_gain_when_the_position_opens_at_the_open():
    # "Ertesi gün açılışı": pozisyon 10. günün açılışında başlar, o günün 0,1 kazancı pozisyon kazancıdır
    # (muaf pay uygulanır: vergi 0,25 × 0,7 × 0,1 = 0,0175). Kapanışta işlemde aynı gün nakit getirisidir (0,025).
    equity, positions = series({10: 1.1}, 1.0), series({10: 1.0, 20: 0.0}, 0.0)
    assert net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7, opens=True)["final"] == pytest.approx(1.0825)
    assert net_of_tax(equity, positions, tax_rate=0.25, taxable_share=0.7)["final"] == pytest.approx(1.075)


def test_results_are_in_the_units_of_the_curve():
    # Eğri 2'den başlarsa (ör. ilk günü geçmiş bir dilim) kazanç ve vergi de o birimle: 2 → 4, vergi 0,5.
    equity, positions = series({10: 4.0}, 2.0), series({20: 0.0}, 1.0)
    net = net_of_tax(equity, positions, tax_rate=0.25)
    assert net["final"] == pytest.approx(3.5) and net["tax"] == pytest.approx(0.5)
