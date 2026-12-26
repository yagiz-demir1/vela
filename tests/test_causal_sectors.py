"""G-143: sektör serileri (eşit ağırlık) ve sektör düzeyinde sınırlı zincir araması."""

import numpy as np
import pandas as pd
import pytest

from vela.causal import search, sectors, step, trials


def _symbols():
    rows = [("A1.IS", "BIST", "Banka"), ("A2.IS", "BIST", "Banka"), ("A3.IS", "BIST", "Banka"),
            ("B1.IS", "BIST", "Enerji"), ("B2.IS", "BIST", "Enerji"), ("B3.IS", "BIST", "Enerji"),
            ("C1.IS", "BIST", "Cam"), ("D1.DE", "XETRA", "Kimya"), ("D2.DE", "XETRA", "Kimya"), ("D3.DE", "XETRA", "Kimya")]
    frame = pd.DataFrame(rows, columns=["symbol", "exchange", "sector"])
    frame["asset_class"] = "hisse"
    frame = pd.concat([frame, pd.DataFrame([{"symbol": "XU100.IS", "exchange": "BIST", "sector": "", "asset_class": "endeks"},
                                            {"symbol": "BZ=F", "exchange": "", "sector": "", "asset_class": "emtia"}])])
    return frame.reset_index(drop=True)


def _panel(n=4500, seed=0, link=0.0, link_after=None, after_sector="Banka"):
    """Petrol (BZ=F) düşünce iki gün sonra BIST Enerji hisseleri düşer (`link`); diğerleri bağımsız. Ertesi gün değil:
    petrol BIST'ten sonra kapanır, ertesi günkü BIST kapanışı tepkidir; öngörü ondan sonra başlar (G-1597).

    `link_after`: 2018'den sonra `after_sector` hisselerine eklenen bağ (bulma döneminde yok).
    """
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2003-01-01", periods=n)
    oil = rng.normal(0, 0.02, n)
    late = (days >= pd.Timestamp("2018-01-01")).astype(float)
    data = {"close:BZ=F": 100 * np.cumprod(1 + oil)}
    for row in _symbols().itertuples(index=False):
        if row.asset_class != "hisse" and row.symbol != "XU100.IS":
            continue
        r = rng.normal(0, 0.015, n)
        if row.sector == "Enerji":
            r[2:] += link * 0.015 * np.sign(oil[:-2])
        if link_after is not None and row.sector == after_sector:
            r[2:] += link_after * 0.015 * np.sign(oil[:-2]) * late[2:]
        data[f"close:{row.symbol}"] = 100 * np.cumprod(1 + r)
    panel = pd.DataFrame(data, index=days)
    panel.loc[panel.index[100], "close:A1.IS"] = np.nan  # bir üyenin işlem görmediği gün
    return panel


def test_sector_list_needs_at_least_min_members():
    groups = sectors.sector_members(_symbols(), min_members=2)
    assert set(groups) == {"BIST/Banka", "BIST/Enerji", "XETRA/Kimya"}  # Cam tek hisse: yok
    assert groups["BIST/Banka"] == ["A1.IS", "A2.IS", "A3.IS"]
    assert sectors.sector_members(_symbols(), min_members=4) == {}


def test_sector_series_is_equal_weight_mean_of_member_returns():
    panel = _panel()
    added = sectors.add_sector_series(panel, _symbols())
    column = sectors.column("BIST/Enerji")
    assert column.startswith("close:")
    series = added[column]
    rets = pd.concat([panel[f"close:{s}"].pct_change() for s in ("B1.IS", "B2.IS", "B3.IS")], axis=1).mean(axis=1)
    expected = 100 * (1 + rets.fillna(0)).cumprod()
    pd.testing.assert_series_equal(series, expected.rename(column), check_names=False, rtol=1e-9)
    assert added["close:B1.IS"].equals(panel["close:B1.IS"])  # hisse sütunları aynen kalır


def test_sector_day_without_member_prices_is_blank_and_missing_member_is_skipped():
    panel = _panel()
    day = panel.index[100]
    added = sectors.add_sector_series(panel, _symbols())
    banks = added[sectors.column("BIST/Banka")]
    only_two = pd.concat([panel[f"close:{s}"].pct_change() for s in ("A2.IS", "A3.IS")], axis=1).mean(axis=1)[day]
    assert banks[day] / banks[panel.index[99]] - 1 == pytest.approx(only_two)
    holiday = panel.copy()
    holiday.loc[day, ["close:A1.IS", "close:A2.IS", "close:A3.IS"]] = np.nan
    assert np.isnan(sectors.add_sector_series(holiday, _symbols())[sectors.column("BIST/Banka")][day])


def test_sector_series_works_as_cause_and_effect_in_step():
    panel = sectors.add_sector_series(_panel(link=1.0, seed=1), _symbols())
    res = step.run_step(panel, "close:BZ=F", sectors.column("BIST/Enerji"), direction="down", outcome_direction="down")
    assert res["p_value"] < 0.01 and res["lift"] > 0.1
    ev = step.event(panel, sectors.column("BIST/Enerji"), direction="down")
    assert 0.05 < ev.dropna().mean() < 0.15


def test_analytic_p_value_without_permutations_matches_sign_of_effect():
    panel = sectors.add_sector_series(_panel(link=1.0, seed=1), _symbols())
    ev = step.event(panel, "close:BZ=F", direction="down")
    out = step.outcome(panel, sectors.column("BIST/Enerji"), lag=(2, 2), direction="down")
    fast = step.stats(ev, out, permutations=0)
    slow = step.stats(ev, out)
    assert fast["p_value"] < 0.01 and slow["p_value"] < 0.01
    none = step.stats(ev, step.outcome(panel, sectors.column("BIST/Banka"), lag=(2, 2), direction="down"), permutations=0)
    assert none["p_value"] > 0.05


def test_search_finds_the_linked_sector_and_counts_every_screened_candidate(tmp_path):
    panel = sectors.add_sector_series(_panel(link=1.0, seed=2), _symbols())
    register = trials.Register(tmp_path / "d.jsonl")
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    res = search.search(panel, cause, _symbols(), register=register, depth=2, beam=2, lags=[(1, 1)])
    first = res["chains"][0]
    assert first["spec"]["steps"][0]["column"] == sectors.column("BIST/Enerji")
    assert first["spec"]["steps"][0]["direction"] == "down"
    # 1. seviye: 3 sektör × 2 yön; 2. seviye: 2 aday × (kalan 2 sektör × 2 yön); aynı sektör yolda iki kez yok
    assert res["screened"] == 3 * 2 + 2 * (2 * 2)
    assert len(res["chains"]) == 2 * 2  # beam² zincir, hepsi kayıtta
    assert register.count() == 1 + 4  # 1 arama satırı (taranan p'lerle) + 4 zincir
    assert len(register.all()[0]["screened_p"]) == res["screened"]
    assert all(row["source"] == "arama" for row in register.all())


def test_search_never_uses_stock_columns():
    panel = sectors.add_sector_series(_panel(link=1.0, seed=2), _symbols())
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    res = search.search(panel, cause, _symbols(), register=None, depth=2, beam=1, lags=[(1, 1)])
    for item in res["chains"]:
        for stp in item["spec"]["steps"]:
            assert stp["column"].startswith(sectors.PREFIX)


def test_screened_pvalues_enter_the_fdr_family(tmp_path):
    register = trials.Register(tmp_path / "d.jsonl")
    register.add({"source": "arama", "screened_p": [0.2 + i * 0.001 for i in range(300)]})
    register.add({"source": "hipotez", "spec": {}, "p_discovery": 0.01})
    table = trials.fdr_table(register)
    assert table[-1]["q_value"] > 0.05 and table[-1]["passed"] is False  # 301 denemede 0,01 geçmez
    assert table[-1]["family"] == 301


def test_search_screens_only_the_discovery_period(tmp_path):
    """Bağı sadece 2018'den sonra olan sektör (Banka) aramada ilk sıraya çıkmaz; Enerji (bulma döneminde bağlı) çıkar."""
    panel = sectors.add_sector_series(_panel(n=5500, link=0.6, link_after=3.0, seed=2), _symbols())
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    res = search.search(panel, cause, _symbols(), register=None, depth=2, beam=1, lags=[(1, 1)])
    assert res["period"] == list(trials.periods("2018-01-01")[0])  # testlerde ayrım 2018 (conftest)
    assert res["chains"][0]["spec"]["steps"][0]["column"] == sectors.column("BIST/Enerji")
    assert res["chains"][0]["verdict"] in ("destekleniyor", "desteklenmiyor", "belirsiz", "ters")


def test_search_without_register_still_counts_screened_candidates_in_the_family():
    panel = sectors.add_sector_series(_panel(link=1.0, seed=2), _symbols())
    cause = {"column": "close:BZ=F", "direction": "down", "quantile": 0.1}
    res = search.search(panel, cause, _symbols(), register=None, depth=2, beam=2, lags=[(1, 1)])
    assert res["chains"][0]["fdr"]["family"] >= res["screened"] - res["screened"] // 2 + 1
    with pytest.raises(ValueError):
        search.search(panel, cause, _symbols(), register=None, depth=1)


def test_degenerate_outcome_has_no_analytic_evidence():
    panel = _panel()
    ev = step.event(panel, "close:BZ=F", direction="down")
    out = pd.Series(1.0, index=panel.index)
    out.attrs["span"] = 1
    assert step.stats(ev, out, permutations=0)["p_value"] == 1.0


def test_former_bist_members_do_not_create_sectors():
    """G-995: tabloda olmayan eski üyeler sayılmaz; "Cam" tek hisseyle sektör olmaz, sektörler eskisi gibi kalır."""
    from vela.data.symbols import former_bist, load_symbols

    symbols = load_symbols()
    former = former_bist(symbols)
    assert len(former) > 200
    listed = symbols[~symbols["symbol"].isin(former)]
    days = pd.date_range("2026-01-05", periods=3, freq="B")
    stocks = listed.loc[listed["asset_class"] == "hisse", "symbol"]
    panel = pd.DataFrame({f"close:{s}": [1.0, 2.0, 3.0] for s in stocks}, index=days)
    for size in (2, 3):
        now = sectors.add_sector_series(panel, symbols, min_members=size)
        before = sectors.add_sector_series(panel, listed, min_members=size)
        assert list(now.columns) == list(before.columns)
