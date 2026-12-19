"""Gece veri hazırlama 2: hizalanmış veri tablosu (`vela.data.panel`)."""

import numpy as np
import pandas as pd
import pytest

from vela.data import external, panel


def closes(values: dict) -> pd.DataFrame:
    index = pd.DatetimeIndex(list(values))
    c = list(values.values())
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": [1.0] * len(c)}, index=index)


@pytest.fixture
def dirs(tmp_path):
    rates = tmp_path / "faiz"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\n2026-01-01,40.0\n2026-03-04,45.0\n", encoding="utf-8")
    macro = tmp_path / "makro"
    macro.mkdir()
    return {"rates_dir": rates, "macro_dir": macro}


PRICES = {
    "AAA": closes({"2026-03-02": 10.0, "2026-03-03": 11.0, "2026-03-05": 12.1}),  # 4 Mart tatil
    "BBB": closes({"2026-03-02": 5.0, "2026-03-03": 5.0, "2026-03-04": 4.0, "2026-03-05": 4.0}),
}


def test_rows_are_business_days_and_closes_are_not_filled(dirs):
    table = panel.build(PRICES, start="2026-03-02", **dirs)
    assert list(table.index) == list(pd.bdate_range("2026-03-02", "2026-03-05"))
    assert np.isnan(table.loc["2026-03-04", "close:AAA"])
    assert table.loc["2026-03-05", "close:AAA"] == 12.1
    assert table.loc["2026-03-04", "close:BBB"] == 4.0


def test_asof_close_fills_holidays_only_a_few_days(dirs):
    table = panel.build(PRICES, start="2026-03-02", **dirs)
    assert panel.asof_close(table, "AAA").loc["2026-03-04"] == 11.0
    long_gap = panel.build({"AAA": closes({"2026-03-02": 1.0, "2026-03-20": 2.0})}, start="2026-03-02", **dirs)
    filled = panel.asof_close(long_gap, "AAA", max_fill=5)
    assert filled.loc["2026-03-09"] == 1.0 and np.isnan(filled.loc["2026-03-10"])


def test_returns_skip_days_without_trading(dirs):
    table = panel.build(PRICES, start="2026-03-02", **dirs)
    ret = panel.returns(table, "AAA")
    assert ret.loc["2026-03-03"] == pytest.approx(0.1)
    assert np.isnan(ret.loc["2026-03-04"])
    assert ret.loc["2026-03-05"] == pytest.approx(0.1)  # 3 Mart'tan 5 Mart'a, tatil sıfır getiri sayılmaz


def test_external_series_are_known_values(dirs):
    table = panel.build(PRICES, start="2026-03-02", **dirs)
    assert table.loc["2026-03-03", "faiz:TRY"] == 40.0
    assert table.loc["2026-03-04", "faiz:TRY"] == 45.0  # karar günü dahil
    assert table["enflasyon:tufe_tr"].isna().all()  # dosya yok
    assert {item["name"] for item in external.available()} <= set(table.columns)


def test_boe_and_boj_policy_rates_are_panel_columns(dirs):
    """G-426: BoE ve BoJ faizi tabloya girer (olay kütüphanesi için); dosyası olmayan para boş sütundur."""
    (dirs["rates_dir"] / "GBP.csv").write_text("date,annual_pct\n2025-01-01,4.5\n2026-03-05,4.25\n", encoding="utf-8")
    table = panel.build(PRICES, start="2026-03-02", **dirs)
    assert table.loc["2026-03-04", "faiz:GBP"] == 4.5 and table.loc["2026-03-05", "faiz:GBP"] == 4.25
    assert table["faiz:JPY"].isna().all()


def test_policy_rates_use_old_decisions_only_in_the_panel(dirs):
    """G-743: tabloda `faiz:` sütunu eski kararlarla uzar; grafik göstergesi ve reel faiz dosyanın kendisinden."""
    history = dirs["rates_dir"] / "gecmis"
    history.mkdir()
    (history / "TRY.csv").write_text("date,annual_pct\n2025-06-02,50.0\n2025-06-04,48.0\n", encoding="utf-8")
    table = panel.build(PRICES, start="2025-06-02", **dirs)
    assert table.loc["2025-06-03", "faiz:TRY"] == 50.0 and table.loc["2025-06-04", "faiz:TRY"] == 48.0
    assert table.loc["2026-03-04", "faiz:TRY"] == 45.0
    chart = external.on_bars("faiz:TRY", table.index, rates_dir=dirs["rates_dir"])
    assert np.isnan(chart.loc["2025-06-04"]) and chart.loc["2026-03-04"] == 45.0
    (dirs["macro_dir"] / "tufe_tr.csv").write_text(
        "period,value,published\n2024-04-01,100,2024-05-03\n2024-12-01,128,2025-01-03\n"
        "2025-04-01,150,2025-05-03\n2025-12-01,160,2026-01-05\n", encoding="utf-8")
    table = panel.build(PRICES, start="2025-06-02", **dirs)
    assert table["enflasyon:tufe_tr"].loc["2025-06-04"] == pytest.approx(50.0)
    assert np.isnan(table.loc["2025-06-04", "reel:TRY"])  # reel faiz eski kararları görmez
    assert table.loc["2026-03-04", "reel:TRY"] == pytest.approx((1.45 / 1.25 - 1) * 100)


def test_geopolitical_risk_index_columns_are_on_event_days(dirs, tmp_path):
    """G-427: GPR endeksi tabloya olay gününe hizalı girer (gazete günü − 1, hafta gününe göre oran); dosya yoksa
    sütunlar boştur."""
    from test_gpr import write_history

    geo = tmp_path / "jeopolitik"
    write_history(geo, {"2026-03-03": 90.0, "2026-03-04": 150.0}, end="2026-03-04")
    table = panel.build(PRICES, start="2026-03-02", geo_dir=geo, **dirs)
    assert table.loc["2026-03-02", "jeopolitik:gpr"] == pytest.approx(90.0)   # salı gazetesi → pazartesi
    assert table.loc["2026-03-03", "jeopolitik:gpr"] == pytest.approx(150.0)
    assert table.loc["2026-03-03", "jeopolitik:gpr_eylem"] == pytest.approx(150.0)
    assert np.isnan(table.loc["2026-03-04", "jeopolitik:gpr"])  # perşembe gazetesi henüz yok
    empty = panel.build(PRICES, start="2026-03-02", geo_dir=tmp_path / "yok", **dirs)
    assert empty["jeopolitik:gpr"].isna().all()


def test_conflict_death_columns_are_on_event_days(dirs, tmp_path):
    """G-797: UCDP günlük can kaybı tabloya olay gününe hizalı girer (hafta sonu pazartesiye, günlük ortalama);
    dosyanın bittiği günden sonrası ve dosya yoksa sütunlar boştur."""
    from test_ucdp import write_file

    geo = tmp_path / "jeopolitik"
    write_file(geo, pd.Series([4, 30, 0, 60, 8], index=pd.date_range("2026-02-27", "2026-03-03")))  # cuma … salı
    table = panel.build(PRICES, start="2026-03-02", geo_dir=geo, **dirs)
    assert table.loc["2026-03-02", "jeopolitik:ucdp_can_kaybi_dunya"] == pytest.approx(30.0)  # cumartesi + pazar + pazartesi
    assert table.loc["2026-03-03", "jeopolitik:ucdp_can_kaybi_dunya"] == pytest.approx(8.0)
    assert table.loc["2026-03-03", "jeopolitik:ucdp_can_kaybi_ortadogu"] == pytest.approx(4.0)
    assert np.isnan(table.loc["2026-03-04", "jeopolitik:ucdp_can_kaybi_dunya"])
    assert "jeopolitik:ucdp_can_kaybi_tr" not in table.columns  # seyrek seri tabloya girmez
    empty = panel.build(PRICES, start="2026-03-02", geo_dir=tmp_path / "yok", **dirs)
    assert empty["jeopolitik:ucdp_can_kaybi_ortadogu"].isna().all()


def test_polecat_event_share_columns_are_on_event_days(dirs, tmp_path):
    """G-801: POLECAT olay payları (binde) tabloya olay gününe hizalı girer (hafta sonu pazartesiye toplanır); dosyanın
    bittiği günden sonrası ve dosya yoksa sütunlar boştur. Sadece seçilmiş seriler girer."""
    from test_polecat import write_file

    from vela.data import polecat

    geo = tmp_path / "jeopolitik"
    write_file(geo, {"2026-02-27": {"toplam": 1000, "ortadogu_catisma": 20},   # cuma
                     "2026-02-28": {"toplam": 400, "ortadogu_catisma": 60},    # cumartesi
                     "2026-03-01": {"toplam": 600, "ortadogu_catisma": 120},   # pazar
                     "2026-03-02": {"toplam": 1000, "ortadogu_catisma": 220, "tr_catisma": 9},
                     "2026-03-03": {"toplam": 800, "ortadogu_catisma": 40, "rusya_ukrayna_baski": 16}})
    table = panel.build(PRICES, start="2026-03-02", geo_dir=geo, **dirs)
    assert table.loc["2026-03-02", "jeopolitik:polecat_catisma_ortadogu"] == pytest.approx(1000 * 400 / 2000)
    assert table.loc["2026-03-03", "jeopolitik:polecat_catisma_ortadogu"] == pytest.approx(50.0)
    assert table.loc["2026-03-03", "jeopolitik:polecat_baski_rusya_ukrayna"] == pytest.approx(20.0)
    assert np.isnan(table.loc["2026-03-04", "jeopolitik:polecat_catisma_ortadogu"])
    assert [c for c in table.columns if c.startswith(polecat.PANEL_PREFIX)] == polecat.PANEL_COLUMNS
    assert "jeopolitik:polecat_catisma_tr" not in table.columns  # seyrek seri tabloya girmez
    empty = panel.build(PRICES, start="2026-03-02", geo_dir=tmp_path / "yok", **dirs)
    assert empty["jeopolitik:polecat_catisma_ortadogu"].isna().all()


def test_calendar_events_mark_the_first_business_day(dirs):
    rows = [{"event": "us_tufe", "date": "2026-03-03"}, {"event": "tr_faiz", "date": "2026-03-01"},  # pazar
            {"event": "us_tufe", "date": "2026-04-10"},  # tablonun dışında
            {"event": "us_tufe", "date": "2025-06-11"}]  # tablodan önce: ilk satıra düşmez
    table = panel.build(PRICES, start="2026-02-27", calendar_rows=rows, **dirs)  # 27 Şubat cuma
    assert table["olay:us_tufe"].tolist() == [0.0, 0.0, 1.0, 0.0, 0.0]
    assert table["olay:tr_faiz"].tolist() == [0.0, 1.0, 0.0, 0.0, 0.0]  # pazar → pazartesi


def test_earlier_rows_do_not_change_when_later_data_arrives(dirs):
    """Geleceğe bakmama: D'ye kadarki satırlar D'den sonraki fiyatlardan etkilenmez."""
    full = panel.build(PRICES, start="2026-03-02", **dirs)
    cut = {s: df[df.index <= "2026-03-03"] for s, df in PRICES.items()}
    early = panel.build(cut, start="2026-03-02", **dirs)
    pd.testing.assert_frame_equal(early, full.loc[:"2026-03-03"], check_freq=False)


def test_empty_prices_give_an_empty_table(dirs):
    assert panel.build({}, **dirs).empty


def test_write_and_read_round_trip(dirs, tmp_path):
    table = panel.build(PRICES, start="2026-03-02", calendar_rows=[{"event": "x", "date": "2026-03-02"}], **dirs)
    panel.write(table, tmp_path / panel.PANEL_FILE)
    pd.testing.assert_frame_equal(panel.read(tmp_path / panel.PANEL_FILE), table, check_freq=False)


def test_weekend_closes_are_counted():
    prices = {"AAA": closes({"2026-03-06": 1.0, "2026-03-07": 2.0}), "BBB": closes({"2026-03-08": 3.0})}
    assert panel.weekend_closes(prices) == 2


# --- G-782: haber olay türleri tabloda ---------------------------------------------------------------------------------


def test_news_events_become_counts_per_business_day_on_their_day_or_later(dirs):
    news = pd.DataFrame({"date": pd.to_datetime(["2026-03-03", "2026-03-03", "2026-03-07", "2026-03-04"]),
                         "type": ["siyaset:secim", "siyaset:secim", "afet:dogal", "faiz_artis:TRY"]})
    table = panel.build(PRICES, start="2026-03-02", news=news, **dirs)
    assert list(table["haber:siyaset:secim"]) == [0.0, 2.0, 0.0, 0.0]  # sadece kendi günü, önceki gün boş
    assert table["haber:afet:dogal"].sum() == 0  # cumartesi → pazartesi; tablo perşembe bitiyor
    assert "haber:faiz_artis:TRY" not in table  # verisi tablodan gelen türün haber sütunu yok
    later = panel.build({**PRICES, "CCC": closes({"2026-03-09": 1.0})}, start="2026-03-02", news=news, **dirs)
    assert later.loc["2026-03-09", "haber:afet:dogal"] == 1.0
    news_columns = [c for c in table if c.startswith("haber:")]
    assert later.loc[:"2026-03-05", news_columns].equals(table[news_columns])  # sonraki günler önceki satırı değiştirmez
    assert not any(column.startswith("haber:") for column in panel.build(PRICES, start="2026-03-02", **dirs))


# --- G-804: kaydın eksik olduğu günler -------------------------------------------------------------------------------


def test_scan_gap_days_without_events_are_blank_not_zero(dirs):
    news = pd.DataFrame({"date": pd.to_datetime(["2026-03-03"]), "type": ["siyaset:secim"]})
    gaps = [("2026-03-02T23:00:00Z", "2026-03-03T10:00:00Z")]  # 2 ve 3 Mart
    table = panel.build(PRICES, start="2026-03-02", news=news, news_gaps=gaps, **dirs)
    column = table["haber:siyaset:secim"]
    assert np.isnan(column["2026-03-02"])  # boşlukta, olay yok: bilinmiyor
    assert column["2026-03-03"] == 1.0  # boşlukta ama olay var: olay oldu
    assert column["2026-03-04"] == 0.0 and column["2026-03-05"] == 0.0  # aralık dışı değişmez
    assert panel.news_gap_days(table) == 1
    same = panel.build(PRICES, start="2026-03-02", news=news, **dirs)  # boşluk kaydı yok: eskisi gibi
    assert same["haber:siyaset:secim"].tolist() == [0.0, 1.0, 0.0, 0.0] and panel.news_gap_days(same) == 0


def test_news_events_of_proxy_types_get_their_own_news_column():
    """G-881: haber kaydındaki `jeopolitik:catisma` olayları tabloda `haber:jeopolitik:catisma` sütununa girer (vekil
    GPR sütunu değişmez)."""
    days = pd.bdate_range("2026-03-02", periods=5)
    news = pd.DataFrame({"date": ["2026-03-03", "2026-03-03", "2026-03-05"],
                         "type": ["jeopolitik:catisma", "jeopolitik:yaptirim", "jeopolitik:catisma"]})
    counts = panel._news_counts(news, days)
    assert list(counts["haber:jeopolitik:catisma"]) == [0.0, 1.0, 0.0, 1.0, 0.0]
    assert list(counts["haber:jeopolitik:yaptirim"]) == [0.0, 1.0, 0.0, 0.0, 0.0]


# --- G-884: veri hatası olan kapanışlar istatistiğe girmez --------------------------------------------------------------

def _series(values, start="2026-01-05"):
    days = pd.bdate_range(start, periods=len(values))
    return closes(dict(zip(days.strftime("%Y-%m-%d"), values)))


def test_one_day_spike_that_reverts_is_blank_in_the_panel(dirs):
    values = [100.0, 101, 102, 510, 103, 104, 105]  # 4. gün ×5, ertesi gün geri: hatalı kapanış
    table = panel.build({"AAA": _series(values)}, start="2026-01-05", **dirs)
    column = table["close:AAA"]
    assert np.isnan(column.iloc[3])
    assert column.drop(column.index[3]).tolist() == [100.0, 101, 102, 103, 104, 105]
    assert list(panel.bad_days(_series(values)["close"])) == [pd.Timestamp("2026-01-08")]


def test_lasting_jump_stays_because_it_can_be_real(dirs):
    values = [100.0, 101, 102, 15, 15.2, 15.1, 15.3]  # ÷6,8 ve kalıcı (ör. FNMA 08.09.2008)
    table = panel.build({"AAA": _series(values)}, start="2026-01-05", **dirs)
    assert table["close:AAA"].notna().all()
    assert len(panel.bad_days(_series(values)["close"])) == 0


def test_cluster_of_big_jumps_blanks_the_whole_broken_stretch(dirs):
    """LIN.DE 2007 gibi: iki listeleme karışmış, 60 işlem günü içinde en az 3 ×3'lük sıçrama → aradaki her gün boş."""
    values = [100.0] * 10 + [900.0, 905, 100, 101, 899, 102, 103] + [104.0] * 10
    table = panel.build({"AAA": _series(values)}, start="2026-01-05", **dirs)
    column = table["close:AAA"]
    assert column.iloc[:10].notna().all() and column.iloc[16:].notna().all()
    assert column.iloc[10:16].isna().all()  # ilk sıçrama gününden son sıçrama gününe kadar
    assert panel.returns(table, "AAA").max() < 0.05  # kalan getirilerde sıçrama yok


def test_bond_yields_are_never_blanked(dirs):
    values = [0.05, 0.05, 0.2, 0.05, 0.05]
    table = panel.build({"^IRX": _series(values)}, start="2026-01-05", **dirs)
    assert table["close:^IRX"].notna().all()


def test_bad_day_rule_is_documented_as_the_one_exception_to_no_lookahead():
    """Hatalı kapanış ancak ertesi işlem günü anlaşılır: tablo belgesinde istisna olarak yazılı."""
    assert "G-884" in panel.__doc__ and "ertesi işlem günü" in panel.__doc__
