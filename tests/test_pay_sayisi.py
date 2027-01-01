"""Kaynaktaki yanlış pay sayıları (G-1062): birim hatası, yer tutucu, bölünmenin iki kez sayılması, BRK-B sınıfı."""

import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from vela.data import fundamentals_pit as pit
from vela.data import share_counts

ENDS = ["2023-03-31", "2023-06-30", "2023-09-30", "2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"]


def records(shares, basis="sec_basvuru", ends=ENDS):
    out = []
    for end, count in zip(ends, shares):
        values = {key: None for key in pit.ROWS}
        values.update(net_income=1e8, revenue=1e9, gross_profit=4e8, operating_cash_flow=2e8, equity=2e9, total_debt=1e8,
                      total_assets=4e9, current_assets=1e9, current_liabilities=5e8, shares=count)
        available = (pd.Timestamp(end) + pd.Timedelta(days=40)).date().isoformat()
        out.append({"end": end, "kind": "Q", "available": available, "basis": basis, "values": values})
    return out


def prices(split_day=None, factor=1.0, price=10.0, end="2025-06-30"):
    """Düzeltilmiş kapanış hep `price`; ham kapanış bölünme gününden önce `factor` katı."""
    index = pd.bdate_range("2023-01-02", end)
    close = pd.Series(price, index=index)
    raw = close.copy()
    if split_day:
        raw[index < split_day] *= factor
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0, "raw_close": raw})


def counts(repaired):
    return [r["values"]["shares"] for r in repaired]


def pddd(shares, table, **kwargs):
    return pit.on_bars(records(shares, **kwargs), table)["fin_pddd"].dropna()


# ---------- Birim hataları ----------

@pytest.mark.parametrize("wrong", [1e5, 100.4, 1e11, 1.004e14])
def test_thousand_and_million_fold_counts_are_repaired(wrong):
    shares = [1e8] * 3 + [wrong] + [1.004e8] * 4
    assert pddd(shares, prices()).to_numpy() == pytest.approx(0.5, rel=0.01)


def test_repair_covers_wrong_first_and_last_periods():
    shares = [1.01e5, 1.01e8, 1.01e8, 1.01e8, 1.01e8, 1.01e8, 1.01e8, 1.01e11]
    assert counts(share_counts.repair_for(records(shares), prices())) == pytest.approx([1.01e8] * 8)


def test_long_run_of_counts_in_millions_is_repaired():
    shares = [378.0] * 5 + [3.78e8] * 3
    assert counts(share_counts.repair_for(records(shares), prices())) == pytest.approx([3.78e8] * 8)


def test_last_bar_inputs_use_the_same_repair():
    table = prices()
    values = pit.inputs_on_last_bar(records([1e8] * 7 + [1e5]), table)
    assert values["piyasa_degeri"] == pytest.approx(1e9)


# ---------- Kullanılamayan sayılar ----------

def test_placeholder_is_blanked_not_scaled_and_older_count_is_used():
    shares = [1.2e8, 1.2e8, 100.0, 100.0, 1.2e8, 1.2e8, 1.2e8, 1.2e8]
    repaired = share_counts.repair_for(records(shares), prices())
    assert counts(repaired) == [1.2e8, 1.2e8, None, None, 1.2e8, 1.2e8, 1.2e8, 1.2e8]
    assert pddd(shares, prices()).to_numpy() == pytest.approx(0.6)


def test_lone_period_far_from_both_sides_is_blanked():
    shares = [2.9e8, 2.9e8, 2.9e8, 2.2e7, 2.9e8, 2.9e8, 2.9e8, 2.2e7]  # ED: yıllıkta hazine payı yazılmış
    assert counts(share_counts.repair_for(records(shares), prices())) == [2.9e8] * 3 + [None] + [2.9e8] * 3 + [None]


@pytest.mark.parametrize("after", [1.5e8, 2e8, 5e8])
def test_real_share_issue_is_kept(after):
    shares = [1e8] * 4 + [after] * 4
    rows = records(shares)
    assert share_counts.repair_for(rows, prices()) is rows


def test_clean_records_are_returned_unchanged():
    rows = records([1e8] * 8)
    assert share_counts.repair_for(rows, prices()) is rows
    assert share_counts.repair_for(rows, prices().drop(columns="raw_close")) is rows
    assert share_counts.repair_for(rows, prices().iloc[:0]) is rows


# ---------- Bölünmeyi iki kez sayma ----------

def test_count_already_split_at_older_period_end_is_undone():
    # Dönem sonu 30.06, bölünme 15.07 (4:1), açıklama ağustos: kapaktaki pay sayısı bölünmüş
    table = prices("2024-07-15", 4.0)
    shares = [1e8] * 5 + [4e8] * 3
    assert counts(share_counts.repair_for(records(shares), table)) == pytest.approx([1e8] * 6 + [4e8] * 2)
    assert pddd(shares, table).to_numpy() == pytest.approx(2.0)


def test_yahoo_history_restated_for_a_later_split_is_undone():
    table = prices("2024-10-01", 5.0)
    assert pddd([5e8] * 8, table, basis="aciklama").to_numpy() == pytest.approx(2.5)


def test_correct_counts_across_a_split_are_kept():
    table = prices("2024-10-01", 5.0)
    shares = [1e8] * 7 + [5e8]
    assert counts(share_counts.repair_for(records(shares), table)) == shares


def test_dividend_on_the_split_day_does_not_leak_into_the_count():
    table = prices("2024-10-01", 5.04)
    repaired = share_counts.repair_for(records([5e8] * 8, basis="aciklama"), table)
    assert counts(repaired)[:7] == pytest.approx([1e8] * 7)


def test_spin_off_price_step_is_not_a_split():
    table = prices("2024-07-15", 3.717)  # Altria / Philip Morris: fiyat bölünür, pay sayısı aynı kalır
    rows = records([2.1e9] * 8)
    assert share_counts.repair_for(rows, table) is rows


def test_bist_bonus_issue_of_any_ratio_is_undone():
    table = prices("2024-07-15", 1.697)
    shares = [1e8] * 5 + [1.697e8] * 3  # İş Yatırım yeni sermayeyi önceki döneme de yazmış
    assert counts(share_counts.repair_for(records(shares, basis="yasal_sure"), table)) == \
        pytest.approx([1e8] * 6 + [1.697e8] * 2)


def test_yahoo_counts_are_empty_until_a_period_after_the_last_split():
    table = prices("2025-03-03", 15.0)
    assert counts(share_counts.repair_for(records([1.5e9] * 8, basis="aciklama"), table)) == [None] * 8
    assert pddd([1.5e9] * 8, table, basis="aciklama").empty
    sec = records([1e8] * 8)  # SEC ilk başvurudaki sayıdır, belirsizlik yok
    assert counts(share_counts.repair_for(sec, table)) == [1e8] * 8


# ---------- Piotroski: bölünme pay artışı değildir ----------

def piotroski(shares, table, **kwargs):
    return pit.on_bars(records(shares, **kwargs), table)["fin_piotroski"].iloc[-1]


def test_split_is_not_counted_as_dilution():
    table = prices("2024-10-01", 5.0)
    kept, split, issued = [1e8] * 8, [1e8] * 7 + [5e8], [1e8] * 7 + [6e8]
    assert piotroski(split, table) == piotroski(kept, prices())
    assert piotroski(issued, table) == piotroski(kept, prices()) - 1
    assert piotroski([1e8] * 7 + [1.001e8], prices()) == piotroski(kept, prices()) - 1


def test_split_level_waits_with_a_late_share_count():
    rows = records([1e8] * 8)
    rows[-1]["late"] = {"shares": "2025-05-01"}
    repaired = share_counts.repair_for(rows, prices("2024-10-01", 5.0))
    known = pit._known_values(repaired[0] | {"late": {"shares": "2025-05-01"}}, date(2025, 4, 1))
    assert known["shares"] is None and known[share_counts.LEVEL] is None


def test_split_level_is_not_converted_to_another_months_money():
    row = share_counts.repair_for(records([1e8] * 6 + [2e8] * 2, basis="yasal_sure"), prices("2024-07-15", 2.0))[0]
    converted = pit._in_money(row, "2024-12", "2024-12")
    assert converted[share_counts.LEVEL] == row["values"][share_counts.LEVEL] == pytest.approx(2e8)


# ---------- BRK-B ----------

def test_berkshire_a_equivalents_become_b_shares_once(tmp_path):
    rows = records([1.43e6] * 7 + [None]) + records([1.1e6], ends=["2009-12-31"])
    path = tmp_path / "BRK-B_pit.json"
    path.write_text(json.dumps({"symbol": "BRK-B", "records": rows, "rows": pit.ROWS_VERSION}), encoding="utf-8")
    loaded = pit.load("BRK-B", cache_dir=tmp_path, refresh=False)["records"]
    assert counts(loaded) == [pytest.approx(1.43e6 * 1500)] * 7 + [None, pytest.approx(1.1e6 * 30)]
    assert counts(share_counts.in_listed_class("BRK-B", loaded)) == counts(loaded)  # paketten çevrilmiş gelirse
    assert share_counts.in_listed_class("AAPL", rows) is rows


def test_period_before_the_first_bar_is_repaired_and_broken_rows_are_ignored():
    table = prices()
    table.iloc[5, table.columns.get_loc("raw_close")] = np.nan
    old = records([1.01e5], ends=["2015-12-31"]) + records([1e8] * 8)
    assert counts(share_counts.repair_for(old, table)) == pytest.approx([1.01e8] + [1e8] * 8)


# ---------- Kod incelemesinde bulunan durumlar ----------

@pytest.mark.parametrize("ratio", [1.25, 1.5, 2.0, 25.0])
def test_long_restated_history_is_undone_for_small_ratios_too(ratio):
    ends = [d.date().isoformat() for d in pd.date_range("2017-03-31", "2024-12-31", freq="QE")]
    index = pd.bdate_range("2017-01-02", "2025-06-30")
    close = pd.Series(10.0, index=index)
    table = pd.DataFrame({"close": close, "raw_close": close.where(index >= "2024-10-01", 10.0 * ratio)})
    rows = records([ratio * 1e8] * len(ends), basis="aciklama", ends=ends)
    assert counts(share_counts.repair_for(rows, table))[:-1] == pytest.approx([1e8] * (len(ends) - 1))


def test_unclear_yahoo_counts_still_give_a_piotroski_score():
    table = prices("2025-03-03", 15.0)
    assert piotroski([1.5e9] * 8, table, basis="aciklama") == piotroski([1.5e9] * 8, prices())
    assert piotroski([1.5e9] * 7 + [1.6e9], table, basis="aciklama") == piotroski([1.5e9] * 8, prices()) - 1


def test_sudden_rise_in_the_newest_period_empties_ratios_instead_of_using_the_old_count():
    table, rise = prices(), [1e8] * 7 + [7e8]
    ratio = pit.on_bars(records(rise), table)["fin_pddd"]
    assert ratio.loc["2025-02-03"] == pytest.approx(0.5) and math.isnan(ratio.iloc[-1])
    assert counts(share_counts.repair_for(records([*rise, 7e8], ends=[*ENDS, "2025-03-31"]), table)) == [*rise, 7e8]
    fall = pit.on_bars(records([1.8e9] * 7 + [1.4e8]), table)["fin_pddd"]  # Renesas: paylar bölünmeden 12 kat azalmaz
    assert fall.iloc[-1] == pytest.approx(9.0)


def test_sixty_fold_rise_is_not_a_unit_error():
    shares = [1.1e7] * 4 + [6e8] * 4
    rows = records(shares)
    assert share_counts.repair_for(rows, prices()) is rows


def test_large_bist_dividend_does_not_hide_a_share_issue():
    table = prices("2024-10-01", 1.2)
    issued = piotroski([1e8] * 7 + [1.15e8], table, basis="yasal_sure")
    assert issued == piotroski([1e8] * 8, table, basis="yasal_sure") - 1


def test_single_broken_raw_price_is_not_a_split():
    table = prices()
    table.iloc[-20, table.columns.get_loc("raw_close")] = 20.0
    rows = records([1e8] * 8, basis="aciklama")
    assert share_counts.repair_for(rows, table) is rows


def test_share_issue_is_seen_when_last_year_ended_before_the_first_bar():
    shares, basis = [5e8] * 4 + [6e8] * 4, "aciklama"
    full = prices("2024-10-01", 5.0)
    assert piotroski(shares, full.loc["2024-02-01":], basis=basis) == piotroski(shares, full, basis=basis)


def test_spin_off_that_halves_the_price_does_not_halve_a_long_history():
    table = prices("2024-10-01", 1.97)  # Dell / VMware: kat 2'ye yakın ama pay sayısı değişmedi
    assert counts(share_counts.repair_for(records([7.6e8] * 8), table)) == [7.6e8] * 8


@pytest.mark.parametrize("count", [1.34e5, 2.3e12])
def test_company_with_really_few_or_many_shares_is_left_alone(count):
    shares = [count * (1 - i / 100) for i in range(8)]
    rows = records(shares)
    assert share_counts.repair_for(rows, prices()) is rows
    split = share_counts.repair_for(records([count] * 7 + [count * 5]), prices("2024-10-01", 5.0))
    assert counts(split) == [count] * 7 + [count * 5]


def test_unsure_count_does_not_empty_ratios_before_it_is_published():
    rows = records([1e8] * 7 + [7e8])
    rows[-1]["late"] = {"shares": "2025-05-01"}
    ratio = pit.on_bars(rows, prices())["fin_pddd"]
    assert ratio.loc["2025-04-30"] == pytest.approx(0.5) and math.isnan(ratio.loc["2025-05-01"])
