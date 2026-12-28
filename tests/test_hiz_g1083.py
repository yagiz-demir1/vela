"""G-1083 (7. hız turu, 4. parça): 69 puanın geçmişi bütün günler için tek seferde hesaplanır.

Ölçüm (23.12.2026): puan geçmiş testi (`/api/strategy/factor`, `puan_toplam`, BIST100) istek başına 14,5 sn sürüyordu;
bunun 12 sn'si `score_history` idi: her dengeleme gününde (167 gün) günlük puan tablosu ayrı kuruluyor, her ölçüde
her sektör için ayrı Python çağrısı yapılıyordu. Yeni yol bütün günleri (gün, hisse) satırlı tek tabloda puanlar:
sıralama ve sayım gün + sektör anahtarıyla bir kerede yapılır.

Puanlama kuralı tek yerde durur (`score._score_rows`); bugünkü puan sıralamasının günlük tablosu (`score_table`) aynı
kuralı tek günle çağırır.

Ölçülenler:

1. Geçmiş puanlar eski yolla (her gün ayrı günlük tablo) son basamağa kadar aynıdır: rastgele listeler, sınır durumları.
2. Günlük tablo (`score_table`) eski günlük tabloyla son basamağa kadar aynıdır.
3. Günlük tablo artık gün başına kurulmaz (0 `score_table` çağrısı) ve Python işi gün sayısıyla büyümez.
4. Puan geçmiş testinin cevabı (uygulama üzerinden) eski yolla aynıdır.

Eski yol bu dosyada referans olarak durur (`reference_score_table`, `reference_score_history`: G-1083 öncesi kodun
kopyası). Puanlama kuralı bilerek değişirse referans da aynı kurala göre güncellenir.
"""

import numpy as np
import pandas as pd
import pytest

from tests.test_factor_api import SCORED, make, post  # noqa: F401 (make: pytest fixture)
from tests.test_hiz_g670 import python_calls
from vela.engine import score
from vela.engine.score import COLUMNS, PARTS, score_history, score_table

SECTORS = ["Banka", "Holding", "Enerji", "Perakende", "Sanayi", "Teknoloji", "Sağlık hizmetleri", "Sigorta", None]


def reference_places(values: pd.Series, lower_better: bool) -> pd.Series:
    """G-1083 öncesi `_places`."""
    count = values.notna().sum()
    if count < 2:
        return pd.Series(np.nan, index=values.index)
    return (values.rank(ascending=not lower_better) - 1) / (count - 1)


def reference_whole_list(column: pd.Series, lower_better: bool, apart: pd.Series | None) -> pd.Series:
    """G-1083 öncesi `_whole_list`."""
    whole = reference_places(column, lower_better)
    if apart is None:
        return whole
    others = reference_places(column.where(~apart), lower_better)
    return reference_places(column.where(apart), lower_better).fillna(others).fillna(whole)


def reference_score_table(values: pd.DataFrame, sectors: pd.Series, apart: pd.Series | None = None) -> pd.DataFrame:
    """G-1083 öncesi `score_table`: her ölçüde her sektör için ayrı sıralama çağrısı."""
    values = values.astype(float)
    wrong_size = values["pddd"] < score.LOWEST_PDDD
    values.loc[wrong_size, list(score.MARKET_VALUE)] = np.nan
    values.loc[sectors.isin(score.NO_GROSS_SECTORS), "brut_varlik"] = np.nan
    places, inside = {}, {}
    for name, (group, lower_better) in score.METRICS.items():
        column = values[name]
        if name in score.LOSS_MARGIN:
            loss = column.isna() & (values[score.LOSS_MARGIN[name]] < 0)
            column = column.mask(loss, np.inf)
        peers = column.notna().groupby(sectors).transform("sum").reindex(column.index).fillna(0)
        by_sector = column.notna() & (peers >= score.MIN_PEERS)
        own = column.groupby(sectors).transform(reference_places, lower_better=lower_better).reindex(column.index)
        place = own.where(by_sector, reference_whole_list(column, lower_better, apart if group != "teknik" else None))
        places[name] = place.mask(np.isinf(column), 0.0)
        inside[name] = by_sector.astype(float).where(column.notna())
    places = pd.DataFrame(places)
    out = pd.DataFrame(index=values.index)
    for group, least in score.MIN_METRICS.items():
        part = places[[name for name, (owner, _) in score.METRICS.items() if owner == group]]
        out[group] = (part.mean(axis=1) * score.GROUP_POINTS).where(part.notna().sum(axis=1) >= least)
    out["temel"] = out["ucuzluk"] + out["kalite"]
    out["toplam"] = out["temel"] + out["teknik"]
    out["sektor_ici"] = pd.DataFrame(inside).mean(axis=1)
    return out


def reference_score_history(measures, members, sectors, apart=None):
    """G-1083 öncesi `score_history`: her gün için günlük puan tablosu ayrı kurulur."""
    table = pd.concat(measures, names=["symbol", "day"]).swaplevel().sort_index()
    out = {part: pd.DataFrame(np.nan, index=members.index, columns=members.columns) for part in PARTS}
    for day in members.index:
        names = members.columns[members.loc[day].to_numpy(dtype=bool)]
        if names.empty:
            continue
        scores = reference_score_table(table.loc[day].reindex(names), sectors.reindex(names),
                                       apart.reindex(names) if apart is not None else None).dropna(subset="toplam")
        for part in PARTS:
            out[part].loc[day, scores.index] = scores[part]
    return out


def random_list(seed: int, days: int | None = None, names: int | None = None, sparse: float | None = None):
    """Rastgele liste: (ölçüler, üyelik, sektörler, ayrı tutulanlar). Eksik veri, eşit değerler, zarar eden şirketler,
    olanaksız PD/DD, üyeliği olmayan günler, sektörü bilinmeyen ve finans/sağlık sektöründeki hisseler içerir."""
    rng = np.random.default_rng(seed)
    days = int(rng.integers(1, 30)) if days is None else days
    names = int(rng.integers(2, 45)) if names is None else names
    sparse = float(rng.choice([0.0, 0.1, 0.5, 0.9])) if sparse is None else sparse
    index = pd.bdate_range("2015-01-01", periods=days * 21)[::21]
    columns = pd.Index([f"S{number}" for number in range(names)])
    measures = {}
    for name in columns:
        data = rng.normal(10, 8, (days, len(COLUMNS)))
        data[rng.random(data.shape) < sparse] = np.nan
        if rng.random() < 0.3:
            data[:, COLUMNS.index("pddd")] = rng.choice([0.01, 0.04, 2.0, np.nan], days)
        if rng.random() < 0.5:  # eşit değerler
            data = np.round(data)
        measures[name] = pd.DataFrame(data, index=index, columns=COLUMNS)
    members = pd.DataFrame(rng.random((days, names)) < 0.85, index=index, columns=columns)
    if rng.random() < 0.2:
        members.iloc[int(rng.integers(days))] = False  # o gün listede kimse yok
    sectors = pd.Series(rng.choice(np.array(SECTORS, dtype=object), names), index=columns)
    apart = pd.Series(sectors.eq("Banka").to_numpy(), index=columns) if seed % 2 else None
    return measures, members, sectors, apart


def assert_same_history(new: dict, old: dict) -> None:
    assert list(new) == list(old) == list(PARTS)
    for part in PARTS:
        pd.testing.assert_frame_equal(new[part], old[part], check_exact=True)


# ---------- 1. Sonuç aynı ----------

@pytest.mark.parametrize("seed", range(60))
def test_score_history_equals_the_daily_tables_in_random_lists(seed):
    case = random_list(seed)
    old = reference_score_history(*case)
    assert_same_history(score_history(*case), old)
    if seed == 0:
        assert sum(int(old[part].notna().to_numpy().sum()) for part in PARTS) > 0  # karşılaştırma boş değil


@pytest.mark.parametrize("days, names, sparse", [(167, 30, 0.1), (60, 100, 0.3), (24, 250, 0.1)])
def test_score_history_equals_the_daily_tables_in_long_and_wide_lists(days, names, sparse):
    case = random_list(days * 1000 + names + 1, days, names, sparse)
    old = reference_score_history(*case)
    assert_same_history(score_history(*case), old)
    assert old["toplam"].notna().to_numpy().sum() > days  # puanlanan hisse var


def edge_lists() -> dict[str, tuple]:
    measures, members, sectors, apart = random_list(4, days=6, names=12, sparse=0.1)
    banks = pd.Series(sectors.eq("Banka").to_numpy(), index=sectors.index)
    one_bank = pd.Series(False, index=sectors.index)
    one_bank.iloc[0] = True
    losses = {name: frame.assign(fk=np.nan, net_marj=-abs(frame["net_marj"])) if number % 3 == 0 else frame
              for number, (name, frame) in enumerate(measures.items())}
    return {
        "kimse uye degil": (measures, members & False, sectors, apart),
        "herkes uye": (measures, members | True, sectors, apart),
        "gunde tek uye": (measures, members & (np.arange(12) == 3), sectors, apart),
        "gunde iki uye": (measures, members & (np.arange(12) < 2), sectors, banks),
        "olcusu olmayan uye": ({name: frame for name, frame in measures.items() if name != "S5"}, members | True,
                               sectors, apart),
        "hepsi bos": ({name: frame * np.nan for name, frame in measures.items()}, members, sectors, apart),
        "hepsi esit": ({name: frame * 0 + 7.0 for name, frame in measures.items()}, members | True, sectors, banks),
        "sektor bilinmiyor": (measures, members | True, pd.Series([None] * 12, index=sectors.index, dtype=object),
                              None),
        "tek sektor": (measures, members | True, pd.Series("Sanayi", index=sectors.index), None),
        "hepsi banka ayri": (measures, members | True, pd.Series("Banka", index=sectors.index),
                             pd.Series(True, index=sectors.index)),
        "ayri tutulan tek hisse": (measures, members | True, sectors, one_bank),
        "ayri tutulan yok": (measures, members | True, sectors, one_bank & False),
        "zarar edenler": (losses, members | True, sectors, banks),
        "saglik ve sigorta": (measures, members | True,
                              pd.Series(["Sağlık hizmetleri", "Sigorta"] * 6, index=sectors.index), None),
        "olanaksiz pddd": ({name: frame.assign(pddd=0.01) for name, frame in measures.items()}, members | True,
                           sectors, apart),
        "tek gun": ({name: frame.iloc[:1] for name, frame in measures.items()}, members.iloc[:1] | True, sectors,
                    banks),
        "sonsuz deger": ({name: frame.assign(borc_ozk=np.where(np.arange(len(frame)) % 2, np.inf, frame["borc_ozk"]))
                          for name, frame in measures.items()}, members | True, sectors, apart),
    }


@pytest.mark.parametrize("name", list(edge_lists()))
def test_score_history_equals_the_daily_tables_at_the_edges(name):
    case = edge_lists()[name]
    assert_same_history(score_history(*case), reference_score_history(*case))


def test_score_history_keeps_days_and_symbols_as_given():
    measures, members, sectors, apart = random_list(8, days=5, names=9, sparse=0.0)
    members = members[members.columns[::-1]]  # sütun sırası ölçülerin sırasından farklı
    result = score_history(measures, members, sectors, apart)
    for part in PARTS:
        assert result[part].index.equals(members.index) and result[part].columns.equals(members.columns)
        assert result[part].to_numpy().dtype == float
    assert_same_history(result, reference_score_history(measures, members, sectors, apart))


# ---------- 2. Günlük tablo (bugünkü puan sıralaması) ----------

def daily_tables(seed: int):
    """Rastgele listenin her günü: (ölçüler, sektörler, ayrı tutulanlar): o gün üye olan hisseler."""
    measures, members, sectors, apart = random_list(seed)
    for day in members.index:
        names = members.columns[members.loc[day].to_numpy(dtype=bool)]
        values = pd.DataFrame({name: measures[name].loc[day] for name in names}).T.reindex(columns=COLUMNS)
        yield values, sectors.reindex(names), apart.reindex(names) if apart is not None else None


@pytest.mark.parametrize("seed", range(100, 130))
def test_daily_table_equals_the_old_daily_table(seed):
    compared = 0
    for values, sectors, apart in daily_tables(seed):
        old = reference_score_table(values, sectors, apart)
        pd.testing.assert_frame_equal(score_table(values, sectors, apart), old, check_exact=True)
        compared += int(old["toplam"].notna().sum())
    assert seed != 100 or compared > 0  # karşılaştırma boş değil


def test_daily_table_does_not_change_its_inputs_and_keeps_the_row_order():
    values, sectors, apart = next(iter(daily_tables(101)))
    values = values.iloc[::-1]  # satır sırası sektör tablosundan farklı
    before = values.copy(), sectors.copy()
    result = score_table(values, sectors, apart)
    assert result.index.equals(values.index)
    pd.testing.assert_frame_equal(values, before[0], check_exact=True)
    pd.testing.assert_series_equal(sectors, before[1])
    pd.testing.assert_frame_equal(result, reference_score_table(values, sectors.reindex(values.index),
                                                               apart.reindex(values.index)), check_exact=True)


def test_daily_table_of_an_empty_list_is_empty():
    empty = pd.DataFrame(columns=COLUMNS, dtype=float)
    result = score_table(empty, pd.Series(dtype=object))
    assert result.empty and list(result.columns) == list(reference_score_table(empty, pd.Series(dtype=object)).columns)


# ---------- 3. Yapılan iş ----------

def test_score_history_does_not_build_a_table_per_day(monkeypatch):
    case = random_list(11, days=40, names=30, sparse=0.1)
    calls = []
    real = score.score_table
    monkeypatch.setattr(score, "score_table", lambda *args, **kwargs: calls.append(1) or real(*args, **kwargs))
    score.score_history(*case)
    assert calls == []  # önce: gün başına bir tablo (40)


def test_python_work_does_not_grow_with_the_number_of_days():
    short = random_list(21, days=20, names=30, sparse=0.1)
    long = random_list(21, days=160, names=30, sparse=0.1)
    few, many = python_calls(score_history, *short), python_calls(score_history, *long)
    old = python_calls(reference_score_history, *short)
    assert many < few * 1.2  # sekiz kat gün: iş aynı (ölçüm: ikisi de 10.000 dolayında)
    assert few * 20 < old  # 20 günde eski yol en az 20 kat Python işi yapıyordu


# ---------- 4. Uygulama üzerinden ----------

def test_score_backtest_answer_is_the_same_as_with_the_old_path(make, monkeypatch):  # noqa: F811
    monkeypatch.setenv("VELA_HOLDOUT_START", "2025-01-01")
    client, _ = make({"Altılı": SCORED})
    new = {part: post(client, universe="Altılı", factor=f"puan_{part}").json() for part in PARTS}
    from vela.web import factor_api
    monkeypatch.setattr(factor_api, "score_history", reference_score_history)
    old = {part: post(client, universe="Altılı", factor=f"puan_{part}").json() for part in PARTS}
    assert new["toplam"]["periods"]["edge"]["annual"] is not None and new["toplam"]["latest"]["values"]
    counters = ("trials", "chance")  # deneme sayacı ve bütün denemelerle ölçülen şans olasılığı (G-960): her istekte değişir
    for part in PARTS:
        assert {key: value for key, value in new[part].items() if key not in counters} == \
               {key: value for key, value in old[part].items() if key not in counters}
