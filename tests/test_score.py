"""Teknik temel puanlama (G-931): 46 temel + 23 teknik = 69; sıra sektör içinde, sabit ağırlık. Ağ yok."""

import numpy as np
import pandas as pd
import pytest

from vela.engine.score import COLUMNS, METRICS, measures_on, momentum_12_1, score_history, score_table

BASE = {"fk": 10.0, "pddd": 2.0, "fd_favok": 8.0, "piotroski": 5.0, "net_marj": 10.0, "brut_varlik": 25.0, "borc_ozk": 1.0,
        "momentum": 10.0, "favok_marj": 20.0}


def table(rows: dict[str, dict]) -> pd.DataFrame:
    return pd.DataFrame({name: {**BASE, **row} for name, row in rows.items()}).T.astype(float)


def one_sector(values):
    return pd.Series("Sanayi", index=values.index)


def ladder(count=5):
    """h0 her ölçüde en iyi, son hisse her ölçüde en kötü."""
    return table({f"h{i}": {name: (10.0 + i if lower else 10.0 - i) for name, (_, lower) in METRICS.items()}
                  for i in range(count)})


def test_best_everywhere_gets_46_plus_23_and_worst_gets_zero():
    values = ladder()
    scores = score_table(values, one_sector(values))
    assert scores.loc["h0", ["ucuzluk", "kalite", "temel", "teknik", "toplam"]].tolist() == [23, 23, 46, 23, 69]
    assert scores.loc["h4", ["temel", "teknik", "toplam"]].tolist() == [0, 0, 0]
    assert scores.loc["h2", "toplam"] == pytest.approx(34.5)  # ortadaki: her ölçüde 0,5


def test_stocks_are_compared_inside_their_sector_when_it_has_five_stocks():
    values = pd.concat([ladder().rename(index="a{}".format), (ladder() + 100).rename(index="b{}".format)])  # b sektörü çok daha pahalı
    sectors = pd.Series(["Banka"] * 5 + ["Yazılım"] * 5, index=values.index)
    scores = score_table(values, sectors)
    assert scores.loc["ah0", "ucuzluk"] == scores.loc["bh0", "ucuzluk"] == 23  # ikisi de sektörünün en ucuzu
    assert (scores["sektor_ici"] == 1).all()


def test_small_sector_is_compared_with_the_whole_list():
    values = ladder(6)
    sectors = pd.Series(["Banka"] * 5 + ["Cam"], index=values.index)  # Cam'da tek hisse
    scores = score_table(values, sectors)
    assert scores.loc["h5", "sektor_ici"] == 0 and scores.loc["h5", "toplam"] == 0  # listenin en kötüsü
    assert scores.loc["h0", "sektor_ici"] == 1


def test_loss_making_company_is_the_worst_in_cheapness_instead_of_being_skipped():
    values = ladder()
    values.loc["h0", ["fk", "net_marj"]] = [np.nan, -5.0]  # zarar: F/K yok; diğer iki ölçüde en ucuz
    scores = score_table(values, one_sector(values))
    assert scores.loc["h0", "ucuzluk"] == pytest.approx(23 * 2 / 3)
    values.loc["h0", "net_marj"] = 5.0  # zarar yok, sadece veri eksik: ölçü ortalamaya girmez
    assert score_table(values, one_sector(values)).loc["h0", "ucuzluk"] == 23


def test_several_loss_makers_all_get_zero_for_that_ratio():
    values = ladder()
    values.loc[["h0", "h1", "h2"], "fk"] = np.nan
    values.loc[["h0", "h1", "h2"], "net_marj"] = -1.0
    values[["pddd", "fd_favok"]] = 5.0  # bu ikisinde herkes eşit: 0,5
    scores = score_table(values, one_sector(values))
    assert scores.loc["h0", "ucuzluk"] == pytest.approx(23 * (0 + 0.5 + 0.5) / 3)


def test_missing_group_leaves_total_empty_but_keeps_the_other_part():
    values = ladder()
    values.loc["h1", "momentum"] = np.nan  # yeni halka arz: 1 yıl geçmişi yok
    values.loc["h2", ["pddd", "fd_favok"]] = np.nan  # ucuzlukta tek ölçü: yetmez
    scores = score_table(values, one_sector(values))
    assert np.isnan(scores.loc["h1", "toplam"]) and scores.loc["h1", "temel"] > 0
    assert np.isnan(scores.loc["h2", "temel"]) and scores.loc["h2", "teknik"] > 0


def test_unknown_sector_is_compared_with_the_whole_list():
    values = ladder()
    scores = score_table(values, pd.Series([None] * 5, index=values.index, dtype=object))
    assert scores.loc["h0", "toplam"] == 69 and (scores["sektor_ici"] == 0).all()


def test_momentum_is_the_return_of_the_last_year_without_the_last_month():
    close = pd.Series(100.0, index=pd.bdate_range("2024-01-01", periods=253))
    close.iloc[1:-21] = 150.0  # yıl başından sonra %50 yükseldi
    close.iloc[-21:] = 300.0  # son 21 günün sıçraması sayılmaz
    assert momentum_12_1(close) == pytest.approx(50.0)
    assert np.isnan(momentum_12_1(close.iloc[1:]))  # 252 gün: bir yıl önceki kapanış yok


def test_impossible_market_value_is_treated_as_missing_not_as_the_cheapest():
    """Gerçek veri (22.12): BRK-B'de A sınıfı pay sayısı × B fiyatı → F/K 0,01, PD/DD 0,001; en ucuz görünüyordu."""
    values = ladder(6)
    values.loc["h5", ["fk", "pddd", "fd_favok"]] = [0.01, 0.001, 0.5]
    scores = score_table(values, one_sector(values))
    assert np.isnan(scores.loc["h5", "ucuzluk"]) and np.isnan(scores.loc["h5", "toplam"])
    assert scores.loc["h0", "ucuzluk"] == 23


def test_banks_set_apart_do_not_change_the_fundamental_score_of_other_stocks():
    """G-952: sektörü küçük olan sanayi hissesi bütün listeyle değil bankalar dışındakilerle karşılaştırılır."""
    others = ladder(4)
    sectors = pd.Series([f"Sektör {i}" for i in range(4)], index=others.index)
    alone = score_table(others, sectors)
    banks = (ladder(5) - 5).rename(index="b{}".format)  # bankalar her düşük-iyi ölçüde daha ucuz
    values = pd.concat([others, banks])
    all_sectors = pd.concat([sectors, pd.Series("Banka", index=banks.index)])
    apart = pd.Series(values.index.isin(banks.index), index=values.index)
    scores = score_table(values, all_sectors, apart)
    assert scores.loc[others.index, "temel"].tolist() == pytest.approx(alone["temel"].tolist())
    assert score_table(values, all_sectors).loc["h0", "ucuzluk"] < scores.loc["h0", "ucuzluk"] == 23
    assert scores.loc["h0", "teknik"] == score_table(values, all_sectors).loc["h0", "teknik"]  # fiyat ölçüsü ortak


def test_past_measures_use_only_what_was_known_on_the_day():
    index = pd.bdate_range("2019-01-01", periods=600)
    close = pd.Series(np.exp(np.random.default_rng(1).normal(0, 0.01, 600).cumsum()), index=index)
    frame = pd.DataFrame({"close": close, "fin_fk": np.arange(600.0)}, index=index)
    days = pd.DatetimeIndex([index[100], index[400], index[599] + pd.Timedelta(days=1)])
    known = measures_on(frame, days, "fin_")
    assert list(known.columns) == COLUMNS and known["fk"].tolist() == [100, 400, 599]
    assert np.isnan(known["momentum"].iloc[0]) and known["pddd"].isna().all()
    assert known["momentum"].iloc[1] == pytest.approx(momentum_12_1(close.iloc[:401]))
    changed = frame.copy()
    changed.iloc[401:] = 9.0  # gelecek değişse de geçmiş ölçü değişmez
    pd.testing.assert_series_equal(measures_on(changed, days, "fin_").iloc[1], known.iloc[1])


def test_past_scores_compare_only_that_days_members_and_match_the_daily_table():
    values = ladder(7)
    values.loc["h6", "momentum"] = np.nan  # toplamı hesaplanamaz: hiçbir parçada yer almaz
    days = pd.DatetimeIndex(["2020-01-02", "2020-02-03"])
    measures = {name: pd.DataFrame([row, row], index=days)[COLUMNS] for name, row in values.iterrows()}
    members = pd.DataFrame(True, index=days, columns=values.index)
    members.loc[days[1], "h0"] = False
    history = score_history(measures, members, one_sector(values))
    expected = score_table(values, one_sector(values))
    for part in ("toplam", "temel", "teknik"):
        assert history[part].loc[days[0]].drop("h6").tolist() == pytest.approx(expected[part].drop("h6").tolist())
        assert history[part]["h6"].isna().all() and np.isnan(history[part].loc[days[1], "h0"])
    assert history["toplam"].loc[days[1], "h1"] == 69  # h0 yokken en iyisi h1


def test_gross_profit_to_assets_is_one_quarter_of_the_quality_points():
    """G-1013 (Yağız 23.12): kalite dört ölçünün ortalaması; puan sınırları değişmez."""
    values = ladder()
    before = score_table(values, one_sector(values)).loc["h0"]
    values.loc["h0", "brut_varlik"] = -1.0  # en iyiden en kötüye
    after = score_table(values, one_sector(values)).loc["h0"]
    assert before["kalite"] == 23 and after["kalite"] == pytest.approx(23 * 3 / 4)
    assert after["ucuzluk"] == before["ucuzluk"] and after["teknik"] == before["teknik"]


def test_company_without_gross_profit_is_scored_with_its_other_quality_measures():
    values = ladder()
    values.loc["h0", "brut_varlik"] = np.nan
    assert score_table(values, one_sector(values)).loc["h0", "kalite"] == 23  # ceza yok


@pytest.mark.parametrize("sector", ["Banka", "Sigorta", "Finansal hizmetler", "Finansal teknoloji",
                                    "Sağlık hizmetleri"])
def test_unfit_sectors_are_not_ranked_by_gross_profit_to_assets(sector):
    """Finans (varlık müşteri parası; LSEG %1) ve sağlık hizmetleri (brüt kâr şişkin; UNH %127): kimsenin puanına girmez."""
    values = pd.concat([ladder(6), ladder(2).rename(index="f{}".format)])
    values.loc["fh0", "brut_varlik"], values.loc["fh1", "brut_varlik"] = 0.1, 99.0
    sectors = pd.Series(["Sanayi"] * 6 + [sector] * 2, index=values.index)
    empty = values.copy()
    empty.loc[["fh0", "fh1"], "brut_varlik"] = np.nan
    pd.testing.assert_frame_equal(score_table(values, sectors), score_table(empty, sectors))
