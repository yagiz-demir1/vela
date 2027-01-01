"""Gece veri hazırlama 1: bütün sembollerin günlük fiyatları (`vela.data.nightly`; iş akışı gizli `vela-veri` deposunda)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from vela.data import nightly
from vela.data.symbols import is_delisted, load_symbols

TODAY = pd.Timestamp("2026-12-08")


def bars(start, end, close=100.0, step=1.0):
    """İş günlerinde artan kapanışlı OHLCV tablosu."""
    index = pd.bdate_range(start, end)
    closes = [close + step * i for i in range(len(index))]
    return pd.DataFrame(
        {"open": closes, "high": [c + 1 for c in closes], "low": [c - 1 for c in closes], "close": closes,
         "volume": [1000.0] * len(index)},
        index=index,
    )


class FakeSource:
    """Sembol → tam geçmiş; istenen [start, end) aralığını döner ve çağrıları kaydeder."""

    def __init__(self, data, fail=()):
        self.data = data
        self.fail = set(fail)
        self.calls = []

    def __call__(self, symbol, start, end):
        self.calls.append((symbol, start, end))
        if symbol in self.fail:
            raise RuntimeError("kaynak kapalı")
        df = self.data.get(symbol)
        if df is None:
            return pd.DataFrame()
        return df[(df.index >= pd.Timestamp(start)) & (df.index < pd.Timestamp(end))]


def test_new_symbol_downloads_full_history():
    full = bars("2026-01-01", "2026-12-08")
    source = FakeSource({"AAA": full})
    df, status, _ = nightly.update_symbol("AAA", nightly.empty_prices(), source, TODAY)
    assert status == "yeni"
    assert source.calls == [("AAA", nightly.START, "2026-12-09")]
    pd.testing.assert_frame_equal(df, full, check_freq=False)


def test_existing_symbol_downloads_only_the_last_days_and_appends():
    full = bars("2026-01-01", "2026-12-08")
    old = full[full.index <= "2026-12-01"]
    source = FakeSource({"AAA": full})
    df, status, _ = nightly.update_symbol("AAA", old, source, TODAY)
    assert status == "guncel"
    assert len(source.calls) == 1
    assert pd.Timestamp(source.calls[0][1]) == pd.Timestamp("2026-12-01") - pd.Timedelta(days=nightly.OVERLAP_DAYS)
    pd.testing.assert_frame_equal(df, full, check_freq=False)


def test_changed_adjusted_prices_trigger_a_full_download():
    """Temettü ya da bölünmede kaynak geçmişi yeniden ölçekler; eski parçayla birleştirmek sahte sıçrama yapar."""
    old = bars("2026-01-01", "2026-12-01")
    rescaled = bars("2026-01-01", "2026-12-08")
    rescaled[["open", "high", "low", "close"]] *= 0.5
    source = FakeSource({"AAA": rescaled})
    df, status, note = nightly.update_symbol("AAA", old, source, TODAY)
    assert status == "yeniden"
    assert "yeniden" in note
    assert source.calls[-1] == ("AAA", nightly.START, "2026-12-09")
    pd.testing.assert_frame_equal(df, rescaled, check_freq=False)


def test_last_stored_day_may_differ_without_full_download():
    """Saklanan son gün kaynakta henüz bitmemiş olabilir (vadeli işlemler gece de işlem görür)."""
    full = bars("2026-01-01", "2026-12-08")
    old = full[full.index <= "2026-12-01"].copy()
    old.loc[old.index[-1], "close"] += 3.0
    source = FakeSource({"AAA": full})
    df, status, _ = nightly.update_symbol("AAA", old, source, TODAY)
    assert status == "guncel"
    assert len(source.calls) == 1
    assert df.loc["2026-12-01", "close"] == full.loc["2026-12-01", "close"]


def test_source_error_keeps_old_data():
    old = bars("2026-01-01", "2026-12-01")
    df, status, note = nightly.update_symbol("AAA", old, FakeSource({}, fail={"AAA"}), TODAY)
    assert status == "hata"
    assert "kaynak kapalı" in note
    pd.testing.assert_frame_equal(df, old)


def test_empty_source_keeps_old_data():
    """İşlemi durmuş sembol listede kalabilir; her gece "hata" sayılırsa iş akışı boşuna kırmızı olur."""
    old = bars("2026-01-01", "2026-12-01")
    df, status, _ = nightly.update_symbol("AAA", old, FakeSource({}), TODAY)
    assert status == "degismedi"
    pd.testing.assert_frame_equal(df, old)


def test_empty_source_for_new_symbol_is_an_error():
    df, status, _ = nightly.update_symbol("AAA", nightly.empty_prices(), FakeSource({}), TODAY)
    assert status == "hata"
    assert df.empty


def test_run_writes_one_price_file_and_a_summary(tmp_path):
    source = FakeSource({"AAA": bars("2026-01-01", "2026-12-08"), "BBB": bars("2026-06-01", "2026-12-08", 50)})
    summary = nightly.run(tmp_path, ["AAA", "BBB"], fetch=source, today=TODAY)
    prices = nightly.read_prices(tmp_path / nightly.PRICES_FILE)
    assert sorted(prices) == ["AAA", "BBB"]
    pd.testing.assert_frame_equal(prices["BBB"], bars("2026-06-01", "2026-12-08", 50), check_freq=False)
    stored = json.loads((tmp_path / nightly.SUMMARY_FILE).read_text(encoding="utf-8"))
    assert stored == summary
    assert summary["date"] == "2026-12-08"
    assert summary["counts"] == {"yeni": 2}
    assert summary["symbols"]["AAA"]["last"] == "2026-12-08"
    assert summary["symbols"]["AAA"]["rows"] == len(bars("2026-01-01", "2026-12-08"))


def test_second_run_updates_from_the_stored_file(tmp_path):
    full = bars("2026-01-01", "2026-12-08")
    nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": full[full.index <= "2026-12-01"]}),
                today=pd.Timestamp("2026-12-01"))
    source = FakeSource({"AAA": full})
    summary = nightly.run(tmp_path, ["AAA"], fetch=source, today=TODAY)
    assert summary["counts"] == {"guncel": 1}
    assert source.calls[0][1] != nightly.START
    pd.testing.assert_frame_equal(nightly.read_prices(tmp_path / nightly.PRICES_FILE)["AAA"], full, check_freq=False)


def test_failed_symbol_keeps_stored_rows_and_is_reported(tmp_path):
    nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-01-01", "2026-12-01")}),
                today=pd.Timestamp("2026-12-01"))
    summary = nightly.run(tmp_path, ["AAA"], fetch=FakeSource({}, fail={"AAA"}), today=TODAY)
    assert summary["symbols"]["AAA"]["status"] == "hata"
    assert len(nightly.read_prices(tmp_path / nightly.PRICES_FILE)["AAA"]) == len(bars("2026-01-01", "2026-12-01"))


def test_summary_marks_stale_symbols_and_quality_notes(tmp_path):
    broken = bars("2026-01-01", "2026-12-08")
    broken.loc["2026-06-01":, ["open", "high", "low", "close"]] *= 100  # birim kırılması (kuruş/lira)
    source = FakeSource({"OLD": bars("2026-01-01", "2026-11-20"), "BRK": broken})
    summary = nightly.run(tmp_path, ["OLD", "BRK"], fetch=source, today=TODAY)
    assert summary["symbols"]["OLD"]["stale"] is True
    assert summary["symbols"]["BRK"]["stale"] is False
    assert summary["symbols"]["BRK"]["quality"]
    assert summary["stale"] == ["OLD"]


def test_symbols_not_in_the_list_are_dropped(tmp_path):
    nightly.run(tmp_path, ["AAA", "OLD"], fetch=FakeSource({"AAA": bars("2026-11-01", "2026-12-01"),
                                                             "OLD": bars("2026-11-01", "2026-12-01")}),
                today=pd.Timestamp("2026-12-01"))
    nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-01", "2026-12-08")}), today=TODAY)
    assert sorted(nightly.read_prices(tmp_path / nightly.PRICES_FILE)) == ["AAA"]


def test_exit_code_is_red_when_many_symbols_fail(tmp_path):
    ok = {f"S{i}": bars("2026-11-01", "2026-12-08") for i in range(9)}
    summary = nightly.run(tmp_path, [*ok, "BAD"], fetch=FakeSource(ok, fail={"BAD"}), today=TODAY)
    assert nightly.exit_code(summary) == 0  # 10'da 1: sınırda
    summary = nightly.run(tmp_path, [*ok, "BAD", "BAD2"], fetch=FakeSource(ok, fail={"BAD", "BAD2"}), today=TODAY)
    assert nightly.exit_code(summary) == 1


def test_exit_code_is_red_when_no_symbol_is_listed(tmp_path):
    assert nightly.exit_code(nightly.run(tmp_path, [], fetch=FakeSource({}), today=TODAY)) == 1



def test_stored_days_missing_from_the_source_window_are_kept():
    full = bars("2026-01-01", "2026-12-01")
    late = full[full.index <= "2026-11-27"].drop(pd.Timestamp("2026-11-25"))  # kaynak gecikmiş ve bir gün eksik
    df, status, _ = nightly.update_symbol("AAA", full, FakeSource({"AAA": late}), TODAY)
    assert status == "guncel"
    pd.testing.assert_frame_equal(df, full, check_freq=False)


def test_no_common_day_means_full_download():
    """10 günden uzun durdurmadan sonra bölünme: karşılaştıracak gün yoksa geçmiş baştan indirilir."""
    full = bars("2026-01-01", "2026-12-08")
    old = full[(full.index <= "2026-09-30") | (full.index == "2026-11-10")]  # son saklı gün tek başına
    after = full[(full.index <= "2026-09-30") | (full.index == "2026-11-10") | (full.index >= "2026-12-01")].copy()
    after[["open", "high", "low", "close"]] *= 0.5
    df, status, _ = nightly.update_symbol("AAA", old, FakeSource({"AAA": after}), TODAY)
    assert status == "yeniden"
    pd.testing.assert_frame_equal(df, after, check_freq=False)


def test_small_dividend_adjustment_triggers_a_full_download():
    old = bars("2026-01-01", "2026-12-01")
    adjusted = bars("2026-01-01", "2026-12-08")
    adjusted[["open", "high", "low", "close"]] *= 0.9985  # %0,15 temettü
    _, status, _ = nightly.update_symbol("AAA", old, FakeSource({"AAA": adjusted}), TODAY)
    assert status == "yeniden"


def test_short_full_download_keeps_the_stored_history():
    old = bars("2020-01-01", "2026-12-01")
    short = bars("2025-01-01", "2026-12-08")
    short[["open", "high", "low", "close"]] *= 0.5
    df, status, note = nightly.update_symbol("AAA", old, FakeSource({"AAA": short}), TODAY)
    assert status == "hata"
    assert "kısa" in note
    pd.testing.assert_frame_equal(df, old)


def test_empty_symbol_list_leaves_stored_files_alone(tmp_path):
    nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-01", "2026-12-01")}),
                today=pd.Timestamp("2026-12-01"))
    before = (tmp_path / nightly.PRICES_FILE).read_bytes(), (tmp_path / nightly.SUMMARY_FILE).read_bytes()
    summary = nightly.run(tmp_path, [], fetch=FakeSource({}), today=TODAY)
    assert nightly.exit_code(summary) == 1
    assert ((tmp_path / nightly.PRICES_FILE).read_bytes(), (tmp_path / nightly.SUMMARY_FILE).read_bytes()) == before


def test_prepare_writes_the_aligned_table_with_calendar_events(tmp_path):
    from vela.data import calendar, panel

    takvim = tmp_path / "takvim.csv"
    calendar.save([calendar.make_row("us_tufe", "2026-12-03")], takvim)
    out = tmp_path / "gece"
    data = Path(__file__).resolve().parents[1] / "veri"
    summary = nightly.prepare(out, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-08")}),
                              today=TODAY, calendar_path=takvim, rates_dir=data / "faiz", macro_dir=data / "makro")
    table = panel.read(out / panel.PANEL_FILE)
    assert table.loc["2026-12-03", "olay:us_tufe"] == 1.0
    assert table.loc["2026-12-08", "close:AAA"] == bars("2026-11-02", "2026-12-08")["close"].iloc[-1]
    assert summary["panel"]["error"] == "" and summary["panel"]["events"] == 1
    assert nightly.exit_code(summary) == 0
    assert "Hizalanmış tablo" in nightly.report(summary)


def test_prepare_reports_a_broken_table_and_keeps_prices(tmp_path):
    rates = tmp_path / "faiz"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\nbozuk,1\n", encoding="utf-8")
    summary = nightly.prepare(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-08")}),
                              today=TODAY, rates_dir=rates, macro_dir=tmp_path)
    assert summary["panel"]["error"]
    assert nightly.exit_code(summary) == 1
    assert "AAA" in nightly.read_prices(tmp_path / nightly.PRICES_FILE)


def test_prepare_warns_when_the_calendar_or_external_series_are_missing(tmp_path):
    out = tmp_path / "gece"
    summary = nightly.prepare(out, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-08")}),
                              today=TODAY, calendar_path=tmp_path / "yok.csv", rates_dir=tmp_path / "bos",
                              macro_dir=tmp_path / "bos")
    assert "takvim" in summary["panel"]["warning"] and "faiz" in summary["panel"]["warning"]
    assert nightly.exit_code(summary) == 1
    assert "uyarısı" in nightly.report(summary)


def test_failed_table_removes_the_old_one(tmp_path):
    from vela.data import panel

    data = Path(__file__).resolve().parents[1] / "veri"
    nightly.prepare(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-01")}),
                    today=pd.Timestamp("2026-12-01"), rates_dir=data / "faiz", macro_dir=data / "makro")
    assert (tmp_path / panel.PANEL_FILE).exists()
    rates = tmp_path / "faiz"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\nbozuk,1\n", encoding="utf-8")
    nightly.prepare(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-08")}),
                    today=TODAY, rates_dir=rates, macro_dir=data / "makro")
    assert not (tmp_path / panel.PANEL_FILE).exists()


def with_raw(df, ratio=2.0):
    """Ham kapanışlı tablo (kaynak `loader.from_yahoo` gibi `raw_close` verir)."""
    return df.assign(raw_close=df["close"] * ratio)


def test_store_without_raw_close_is_downloaded_again_once():
    """G-620: 12.12 öncesi dosyada ham kapanış yok; veri paketi için bütün geçmiş bir kez yeniden iner."""
    full = with_raw(bars("2026-01-01", "2026-12-08"))
    old = bars("2026-01-01", "2026-12-01")
    source = FakeSource({"AAA": full})
    df, status, note = nightly.update_symbol("AAA", old, source, TODAY)
    assert status == "yeniden"
    assert "ham" in note
    assert source.calls[-1] == ("AAA", nightly.START, "2026-12-09")
    pd.testing.assert_frame_equal(df, full, check_freq=False)
    df, status, _ = nightly.update_symbol("AAA", full[full.index <= "2026-12-01"], source, TODAY)
    assert status == "guncel"


def test_report_counts_the_corrected_closes(tmp_path):
    """G-2128: kapanışı günün aralığının dışında kalıp düzeltilen günlerin sayısı raporda."""
    wrong = bars("2026-01-05", "2026-12-08", step=0.1)
    wrong.loc[["2026-03-02", "2026-06-01"], "close"] *= 1.5
    summary = nightly.run(tmp_path, ["AAA", "BBB"], fetch=FakeSource({"AAA": wrong, "BBB": bars("2026-01-05", "2026-12-08")}),
                          today=TODAY)
    assert summary["duzeltilen_kapanis"] == {"AAA": 2}
    assert "Aralık dışı kapanış düzeltildi: 2 gün, 1 sembol: AAA 2" in nightly.report(summary)


def test_run_keeps_raw_close_and_writes_the_data_pack(tmp_path):
    from vela.data import pack

    full = with_raw(bars("2025-06-02", "2026-12-08"))
    summary = nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": full}), today=TODAY)
    stored = nightly.read_prices(tmp_path / nightly.PRICES_FILE, raw=True)["AAA"]
    pd.testing.assert_frame_equal(stored, full, check_freq=False)
    assert list(nightly.read_prices(tmp_path / nightly.PRICES_FILE)["AAA"].columns) == nightly.COLUMNS
    manifest = json.loads((tmp_path / pack.PACK_DIR / pack.MANIFEST).read_text(encoding="utf-8"))
    assert sorted(manifest["files"]) == ["duzeltme.parquet", "fiyat-2025.parquet", "fiyat-2026.parquet"]
    assert summary["paket"]["error"] == ""
    assert sorted(summary["paket"]["written"]) == sorted(manifest["files"])
    assert "Veri paketi: 3 dosya" in nightly.report(summary)
    back = pack.read_symbol(tmp_path / pack.PACK_DIR, "AAA")
    np.testing.assert_allclose(back["close"], full["close"], rtol=2e-5)
    np.testing.assert_allclose(back["raw_close"], full["raw_close"], rtol=1e-6)


def test_data_pack_error_keeps_prices_and_turns_the_run_red(tmp_path, monkeypatch):
    from vela.data import pack

    def broken(*args, **kwargs):
        raise OSError("disk dolu")

    monkeypatch.setattr(pack, "write", broken)
    summary = nightly.run(tmp_path, ["AAA"], fetch=FakeSource({"AAA": bars("2026-01-01", "2026-12-08")}), today=TODAY)
    assert "disk dolu" in summary["paket"]["error"]
    assert (tmp_path / nightly.PRICES_FILE).exists()
    assert nightly.exit_code(summary) == 1
    assert "Veri paketi: HATA" in nightly.report(summary)


# G-790 (13.12): Yahoo döviz kurlarına ara sıra cumartesi tarihli satır koyar (GBPUSD=X, 2026-12-12). Hafta sonu
# satırı hizalanmış tabloya girmez ve gece işini her gece kırmızı yapıyordu; alımda cumaya taşınır ya da atılır.
def with_weekend_row(df, day, close):
    row = df.iloc[[-1]].copy()
    row.index = pd.DatetimeIndex([pd.Timestamp(day)])
    row["close"] = close
    return pd.concat([df, row]).sort_index()


def test_weekend_row_is_dropped_when_friday_exists():
    fx = with_weekend_row(bars("2026-11-02", "2026-12-11"), "2026-12-12", 999.0)
    df, status, _ = nightly.update_symbol("GBPUSD=X", nightly.empty_prices(), FakeSource({"GBPUSD=X": fx}),
                                          pd.Timestamp("2026-12-13"))
    assert status == "yeni"
    assert not (df.index.dayofweek >= 5).any()
    assert df.index.max() == pd.Timestamp("2026-12-11")
    assert df.loc["2026-12-11", "close"] == fx.loc["2026-12-11", "close"]  # cumanın kendi kapanışı korunur


def test_weekend_row_moves_to_friday_when_friday_is_missing():
    fx = with_weekend_row(bars("2026-11-02", "2026-12-10"), "2026-12-12", 999.0)
    df, _, _ = nightly.update_symbol("GBPUSD=X", nightly.empty_prices(), FakeSource({"GBPUSD=X": fx}),
                                     pd.Timestamp("2026-12-13"))
    assert not (df.index.dayofweek >= 5).any()
    assert df.loc["2026-12-11", "close"] == 999.0


def test_stored_weekend_row_is_cleaned_on_the_next_update():
    full = bars("2026-11-02", "2026-12-18")
    old = with_weekend_row(full[full.index <= "2026-12-11"], "2026-12-12", 999.0)
    df, status, _ = nightly.update_symbol("GBPUSD=X", old, FakeSource({"GBPUSD=X": full}), pd.Timestamp("2026-12-18"))
    assert status == "guncel"
    assert not (df.index.dayofweek >= 5).any()
    pd.testing.assert_frame_equal(df, full, check_freq=False)


def test_weekend_fx_row_keeps_the_nightly_run_green(tmp_path):
    fx = with_weekend_row(bars("2026-11-02", "2026-12-11"), "2026-12-12", 999.0)
    summary = nightly.prepare(tmp_path, ["GBPUSD=X", "AAA"], fetch=FakeSource(
        {"GBPUSD=X": fx, "AAA": bars("2026-11-02", "2026-12-11")}), today=pd.Timestamp("2026-12-13"))
    assert "hafta sonu" not in summary["panel"]["warning"]
    assert summary["symbols"]["GBPUSD=X"]["last"] == "2026-12-11"


def test_prepare_writes_the_data_card_and_keeps_the_run_green(tmp_path):
    """G-882: gece işi veri karnesini yazar; karne uyarısı (ör. boş seri) iş akışını kırmızı yapmaz."""
    import json

    from vela.data import readiness

    out = tmp_path / "gece"
    data = Path(__file__).resolve().parents[1] / "veri"
    summary = nightly.prepare(out, ["AAA"], fetch=FakeSource({"AAA": bars("2026-11-02", "2026-12-08")}),
                              today=TODAY, rates_dir=data / "faiz", macro_dir=data / "makro")
    card = json.loads((out / readiness.CARD_FILE).read_text(encoding="utf-8"))
    assert any(row["column"] == "close:AAA" for row in card)
    info = summary["karne"]
    assert info["columns"] == len(card) and sum(info["levels"].values()) == len(card)
    assert info["levels"]["uyari"] > 0  # sahte veride boş jeopolitik/makro sütunları var
    assert nightly.exit_code(summary) == 0
    assert "Veri karnesi" in nightly.report(summary)


def test_prepare_reports_blanked_bad_closes(tmp_path):
    """G-884: hatalı kapanış (sıçrayıp ertesi gün dönen) tabloda boştur; özet ve rapor sayısını söyler."""
    from vela.data import panel

    data = Path(__file__).resolve().parents[1] / "veri"
    spiky = bars("2026-11-02", "2026-12-08")
    spiky.loc["2026-11-10", ["open", "high", "low", "close"]] *= 6  # bütün mum: aralık dışı kapanışı G-1067 düzeltir
    out = tmp_path / "gece"
    summary = nightly.prepare(out, ["AAA"], fetch=FakeSource({"AAA": spiky}), today=TODAY,
                              rates_dir=data / "faiz", macro_dir=data / "makro")
    assert summary["panel"]["blanked"] == {"AAA": 1}
    assert np.isnan(panel.read(out / panel.PANEL_FILE).loc["2026-11-10", "close:AAA"])
    assert "Hatalı kapanış (tabloda boş): 1 gün" in nightly.report(summary)


def test_indexes_with_early_history_start_before_2000_and_old_stores_are_extended_once():
    """G-1033: DAX ve NASDAQ-100 1987/1985'ten; öteki semboller 2000'den. 2000'den başlayan eski dosya bir kez uzar."""
    full = bars("1987-12-30", "2026-12-08")
    source = FakeSource({"^GDAXI": full, "AAA": full})
    df, status, _ = nightly.update_symbol("^GDAXI", full[full.index >= "2000-01-01"], source, TODAY)
    assert status == "yeniden" and df.index[0] == pd.Timestamp("1987-12-30")
    assert nightly.update_symbol("^GDAXI", df, source, TODAY)[1] == "guncel"
    assert nightly.update_symbol("AAA", nightly.empty_prices(), source, TODAY)[0].index[0] >= pd.Timestamp("2000-01-01")


def test_new_days_still_arrive_when_the_early_years_cannot_be_downloaded():
    """G-1033: eski yıllar gelmezse ya da kısa gelirse o gecenin yeni günü yine eklenir."""
    full = bars("2000-01-03", "2026-12-08")
    old = full[full.index <= "2026-12-04"]

    def broken(symbol, start, end):
        if start < "2000":
            raise RuntimeError("zaman aşımı")
        return full[(full.index >= start) & (full.index < end)]

    for source in (broken, FakeSource({"^GDAXI": full})):
        df, status, _ = nightly.update_symbol("^GDAXI", old, source, TODAY)
        assert status == "guncel" and df.index[-1] == pd.Timestamp("2026-12-08")


def test_full_download_keeps_stored_last_days_the_source_did_not_return():
    """G-1094: ^GDAXI ve ^NDX baştan indirilirken kaynak son günü vermedi, saklı gün de silindi (pakette 21.12'de bitti)."""
    old = bars("2026-01-01", "2026-12-07")
    rescaled = bars("2026-01-01", "2026-12-04")
    rescaled.loc[:"2026-11-30", ["open", "high", "low", "close"]] *= 0.98  # 01.12'de temettü: önceki günler düzeltildi
    df, status, _ = nightly.update_symbol("AAA", old, FakeSource({"AAA": rescaled}), TODAY)
    assert status == "yeniden" and df.index.max() == pd.Timestamp("2026-12-07")
    assert df.loc["2026-12-07", "close"] == old.loc["2026-12-07", "close"]  # saklı gün olduğu gibi
    assert df.loc["2026-11-30", "close"] == rescaled.loc["2026-11-30", "close"]
    assert df.index.is_unique and df.index.is_monotonic_increasing


def test_full_download_drops_stored_days_left_in_the_old_scale():
    """Bölünme saklı son günden sonraysa kaynağın bütün geçmişi yeni ölçektedir; eski ölçekli gün sahte sıçrama olurdu."""
    old = bars("2026-01-01", "2026-12-07")
    rescaled = bars("2026-01-01", "2026-12-04")
    rescaled[["open", "high", "low", "close"]] *= 0.5
    df, status, _ = nightly.update_symbol("AAA", old, FakeSource({"AAA": rescaled}), TODAY)
    assert status == "yeniden" and df.index.max() == pd.Timestamp("2026-12-04")


def test_full_download_for_missing_raw_close_does_not_keep_days_without_it():
    old = bars("2026-01-01", "2026-12-07")
    fresh = bars("2026-01-01", "2026-12-04")
    fresh[nightly.RAW_CLOSE] = fresh["close"]
    df, status, _ = nightly.update_symbol("AAA", old, FakeSource({"AAA": fresh}), TODAY)
    assert status == "yeniden" and df[nightly.RAW_CLOSE].notna().all()


def test_report_warns_about_impossible_moves_and_halted_stocks(tmp_path):
    """G-2132: borsanın çoğu fiyat sınırını aşmışsa ve bir hisse uzun süredir işlem görmüyorsa raporda yazar."""
    table = load_symbols()
    stocks = list(table[(table["exchange"] == "BIST") & (table["asset_class"] == "hisse")]["symbol"])
    stocks = [symbol for symbol in stocks if not is_delisted(symbol)][:25]
    normal = {symbol: bars("2026-01-05", "2026-12-08", step=0.01) for symbol in stocks}
    summary = nightly.run(tmp_path / "a", stocks, fetch=FakeSource(normal), today=TODAY)
    assert summary["supheli"] == {"gunler": {}, "duran": {}} and "UYARI" not in nightly.report(summary)
    assert "işlem görmeyen hisse: yok" in nightly.report(summary)

    broken = {symbol: df.copy() for symbol, df in normal.items()}
    for df in broken.values():
        df.loc[df.index >= "2026-06-03", ["open", "high", "low", "close"]] *= 1.2
    quiet = broken[stocks[3]]
    quiet.loc[quiet.index > "2026-11-10", "volume"] = 0.0
    summary = nightly.run(tmp_path / "b", stocks, fetch=FakeSource(broken), today=TODAY)
    assert summary["supheli"]["gunler"] == {"2026-06-03": 25} and list(summary["supheli"]["duran"]) == [stocks[3]]
    text = nightly.report(summary)
    assert "2026-06-03 25 hisse" in text and f"işlem görmeyen hisse: {stocks[3]} 20" in text
