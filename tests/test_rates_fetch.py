"""G-128: faiz dosyalarının kendiliğinden güncellenmesi (ECB, New York Fed ve BIS). Ağa çıkılmaz: kaynaklar sahte."""

import json
from datetime import date
from http.client import IncompleteRead
from pathlib import Path

import pandas as pd
import pytest

from vela.data import rates_fetch
from vela.data.rates import load_history, load_rates

TODAY = date(2026, 12, 6)


def nyfed(rows):
    """Gerçek biçim (24.12.2026): yeniden eskiye; 2008'den önce üst sınır yok."""
    out = [{"effectiveDate": d, "type": "EFFR", "percentRate": 1.0, "targetRateFrom": low,
            **({} if high is None else {"targetRateTo": high})} for d, low, high in rows]
    return json.dumps({"refRates": out[::-1]})


def bis(rows):
    return "FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE\n" + "".join(f"D,TR,{d},{v}\n" for d, v in rows)


ECB = "D.U2.EUR.4F.KR.DFR.LEV"
NYFED = "markets.newyorkfed.org"
SOURCE = {
    ECB: bis([("2026-09-15", "2.25"), ("2026-09-16", "2.5"), ("2026-12-04", "2.5"), ("2026-12-05", "")]),
    NYFED: nyfed([("2026-09-17", 3.75, 4.0), ("2026-12-10", 3.5, 3.75)]),
    "TR": bis([("2026-10-22", "37"), ("2026-10-23", "36"), ("2026-10-24", "NaN"), ("2026-11-27", "36"),
               ("2026-12-12", "34.5")]),
    "GB": bis([("1999-01-04", "6.25"), ("1999-01-07", "6"), ("1999-01-08", "NaN"), ("2026-11-05", "3.75"),
               ("2026-12-04", "3.75")]),  # G-426
    "JP": bis([("1999-01-04", "0.25"), ("2016-02-16", "-0.1"), ("2024-03-21", "0.1"), ("2026-12-04", "0.75")]),
    **{area: bis([("1999-01-04", "3"), ("2026-12-04", "2")])
       for area in ("CH", "HK", "KR", "IN", "CN", "CA", "AU", "BR", "SE", "NO", "DK", "MX", "ZA", "PL", "NZ")},  # G-1512, G-1571
}


def fake_fetch(seen=None, source=SOURCE):
    def fetch(url):
        if seen is not None:
            seen.append(url)
        for key, text in source.items():
            if f"D.{key}?" in url or f"/{key}?" in url or f"//{key}/" in url:
                return text
        raise OSError(f"bilinmeyen adres: {url}")
    return fetch


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "faiz"
    root.mkdir()
    (root / "EUR.csv").write_text("date,annual_pct\n2014-06-11,-0.10\n2026-09-16,2.50\n", encoding="utf-8")
    (root / "USD.csv").write_text("date,annual_pct\n2025-12-11,3.625\n2026-09-17,3.875\n", encoding="utf-8")
    (root / "TRY.csv").write_text("date,annual_pct\n2026-01-23,37.00\n2026-10-23,36.00\n", encoding="utf-8")
    return root


def test_only_new_decisions_are_appended_and_old_lines_keep_their_text(folder):
    seen = []
    report = rates_fetch.update_rates(fake_fetch(seen), folder, today=TODAY)
    by = {entry["currency"]: entry for entry in report}
    assert by["EUR"]["status"] == "ayni" and by["EUR"]["added"] == 0 and by["EUR"]["notes"] == []
    assert by["USD"]["status"] == "guncellendi" and by["USD"]["added"] == 1
    assert by["TRY"]["status"] == "guncellendi" and by["TRY"]["added"] == 1
    assert (folder / "EUR.csv").read_text(encoding="utf-8") == "date,annual_pct\n2014-06-11,-0.10\n2026-09-16,2.50\n"
    assert (folder / "USD.csv").read_text(encoding="utf-8").endswith("2026-09-17,3.875\n2026-12-10,3.625\n")
    assert (folder / "TRY.csv").read_text(encoding="utf-8").endswith("2026-10-23,36.00\n2026-12-12,34.50\n")
    assert load_rates("TRY", folder).iloc[-1] == pytest.approx(34.5)
    bis_url = next(url for url in seen if "stats.bis.org" in url)
    assert "startPeriod=2025-10-23" in bis_url  # son dosya tarihinden bir yıl önce: son günün değeri de gelir
    again = rates_fetch.update_rates(fake_fetch(), folder, today=TODAY)
    assert [entry["status"] for entry in again] == ["ayni"] * len(rates_fetch.SOURCES)


def test_a_source_that_disagrees_on_the_last_file_day_is_reported(folder):
    source = {**SOURCE, "TR": bis([("2026-10-23", "35"), ("2026-11-27", "35")])}
    [entry] = [e for e in rates_fetch.update_rates(fake_fetch(source=source), folder, today=TODAY)
               if e["currency"] == "TRY"]
    assert entry["status"] == "ayni"
    assert entry["notes"] and "2026-10-23" in entry["notes"][0]


@pytest.mark.parametrize("source,message", [
    ({"TR": bis([("2026-12-01", "NaN")])}, "boş"),
    ({"TR": bis([("2026-12-01", "400")])}, "akla yatkın"),
    ({"TR": bis([("2026-09-01", "36")])}, "güncel değil"),
    ({"TR": "<html>bakım</html>"}, "TIME_PERIOD"),
    ({}, "OSError"),
])
def test_bad_sources_leave_the_file_unchanged_and_others_still_update(folder, source, message):
    before = (folder / "TRY.csv").read_text(encoding="utf-8")
    sources = {**{k: v for k, v in SOURCE.items() if k != "TR"}, **source}
    report = rates_fetch.update_rates(fake_fetch(source=sources), folder, today=TODAY)
    by = {entry["currency"]: entry for entry in report}
    assert by["TRY"]["status"] == "hata" and message in by["TRY"]["message"]
    assert (folder / "TRY.csv").read_text(encoding="utf-8") == before
    assert by["USD"]["status"] == "guncellendi"


def test_missing_file_is_created_from_the_source(tmp_path):
    root = tmp_path / "bos"
    root.mkdir()
    rates_fetch.update_rates(fake_fetch(), root, today=TODAY)
    assert (root / "EUR.csv").read_text(encoding="utf-8") == "date,annual_pct\n2026-09-15,2.25\n2026-09-16,2.50\n"


def test_boe_and_boj_rates_come_from_bis_with_history_before_2000(tmp_path):
    """G-426: GBP ve JPY dosyaları BIS'ten kurulur; tablo 2000'de başladığı için geçmiş 1999'dan istenir."""
    root, seen = tmp_path / "bos", []
    root.mkdir()
    by = {e["currency"]: e for e in rates_fetch.update_rates(fake_fetch(seen), root, today=TODAY)}
    assert by["GBP"]["status"] == "guncellendi" and by["JPY"]["status"] == "guncellendi"
    assert (root / "GBP.csv").read_text(encoding="utf-8") == (
        "date,annual_pct\n1999-01-04,6.25\n1999-01-07,6.00\n2026-11-05,3.75\n")
    assert load_rates("JPY", root).tolist() == [0.25, -0.1, 0.1, 0.75]
    assert any("D.GB?" in url and "startPeriod=1999-01-01" in url for url in seen)
    assert any("D.JP?" in url and "startPeriod=1999-01-01" in url for url in seen)
    assert any("D.TR?" in url and "startPeriod=2010-05-20" in url for url in seen)  # TRY değişmedi
    assert rates_fetch.SOURCES["GBP"] == "BIS WS_CBPOL D.GB" and rates_fetch.SOURCES["JPY"] == "BIS WS_CBPOL D.JP"


def test_main_prints_a_line_per_currency_and_fails_on_errors(folder, monkeypatch, capsys):
    without_tr = {k: v for k, v in SOURCE.items() if k != "TR"}
    real_update = rates_fetch.update_rates
    monkeypatch.setattr(rates_fetch, "update_rates",
                        lambda: real_update(fake_fetch(source=without_tr), folder, today=TODAY))
    real_backfill = rates_fetch.backfill
    old = dict(OLD, US=OLD["US"] + "D,US,2025-12-10,3.75\n")  # bu testte USD dosyası 2025'te başlar
    monkeypatch.setattr(rates_fetch, "backfill", lambda: real_backfill(fake_fetch(source=old), folder))  # G-743
    real_early, asked = rates_fetch.early, []
    monkeypatch.setattr(rates_fetch, "early", lambda: asked.append(1) or real_early(fake_fetch(source={
        "DE": bis([("1998-12-31", "3")]), "US": bis([("1998-12-31", "4.75")]),
        "GB": bis([("1998-12-10", "6.25"), ("1999-01-07", "6")]), "JP": bis([("1998-12-31", "0.25")])}), folder))  # G-1033
    assert rates_fetch.main() == 1
    out = capsys.readouterr().out
    assert "faiz EUR (ECB FM DFR): ayni" in out and "faiz TRY (BIS WS_CBPOL D.TR): hata" in out
    assert "faiz geçmişi EUR (BIS WS_CBPOL D.DE): guncellendi (1 1999 öncesi karar, sonuncusu 1998-12-31)" in out
    # G-1161: GBP ve JPY'nin geçmiş dosyası yoktu; yalnız 1999 öncesi kararlarla açılır
    assert "faiz geçmişi GBP (BIS WS_CBPOL D.GB): guncellendi (1 1999 öncesi karar, sonuncusu 1998-12-10)" in out
    assert (folder / "gecmis" / "GBP.csv").read_text(encoding="utf-8") == "date,annual_pct\n1998-12-10,6.25\n"
    assert "faiz geçmişi USD (BIS WS_CBPOL D.US): guncellendi (4 eski karar, sonuncusu 2025-12-10)" in out
    monkeypatch.setattr(rates_fetch, "update_rates", lambda: real_update(fake_fetch(), folder, today=TODAY))
    assert rates_fetch.main() == 0


@pytest.mark.parametrize("value,text", [(36.0, "36.00"), (2.5, "2.50"), (3.875, "3.875"), (-0.1, "-0.10"),
                                        (0.125, "0.125")])
def test_format_matches_the_existing_files(value, text):
    assert rates_fetch.format_rate(value) == text


# --- G-743: eski faiz kararları (sadece nedensellik tablosu için) ---

OLD = {
    ECB: bis([("1999-01-01", "2.00"), ("1999-01-04", "2.75"), ("1999-04-09", "1.50"),
                              ("2008-10-08", "1.00"), ("2008-10-09", "1.50"),  # koridor daraltması: alınmaz
                              ("2014-06-10", "0.00"), ("2014-06-11", "-0.10"), ("2026-12-04", "2.50")]),
    "US": bis([("1998-11-17", "4.75"), ("1999-06-30", "5.00"), ("2008-10-29", "1.00"),
                                ("2008-12-15", "1.00")]),
    "TR": bis([("1999-01-04", "400"), ("2002-02-20", "57"), ("2002-03-14", "54"), ("2010-05-20", "7"),
               ("2014-07-17", "8.75"), ("2014-07-18", "8.25"), ("2026-12-04", "36")]),
}


def test_backfill_writes_old_decisions_beside_the_files_and_leaves_them_alone(folder):
    (folder / "TRY.csv").write_text("date,annual_pct\n2014-07-18,8.25\n2026-10-23,36.00\n", encoding="utf-8")
    (folder / "USD.csv").write_text("date,annual_pct\n2008-12-16,0.125\n", encoding="utf-8")
    before = {c: (folder / f"{c}.csv").read_text(encoding="utf-8") for c in ("TRY", "USD", "EUR")}
    seen = []
    report = rates_fetch.backfill(fake_fetch(seen, OLD), folder)
    by = {entry["currency"]: entry for entry in report}
    assert {c: (folder / f"{c}.csv").read_text(encoding="utf-8") for c in before} == before  # nakit faizi aynı
    # TRY: akla yatkın olmayan (%400) günden sonrası; dosyanın ilk gününden (18.07.2014) öncesi
    assert (folder / "gecmis" / "TRY.csv").read_text(encoding="utf-8") == (
        "date,annual_pct\n2002-02-20,57.00\n2002-03-14,54.00\n2010-05-20,7.00\n2014-07-17,8.75\n")
    assert by["TRY"]["status"] == "guncellendi" and by["TRY"]["added"] == 4 and by["TRY"]["notes"]
    # USD: 2008 öncesi tek hedef; 1999'dan önceki kararlar alınmaz, ilk satır o gün geçerli değerdir
    assert (folder / "gecmis" / "USD.csv").read_text(encoding="utf-8") == (
        "date,annual_pct\n1999-01-01,4.75\n1999-06-30,5.00\n2008-10-29,1.00\n")
    assert (folder / "gecmis" / "EUR.csv").read_text(encoding="utf-8") == (
        "date,annual_pct\n1999-01-01,2.00\n1999-01-04,2.75\n1999-04-09,1.50\n2014-06-10,0.00\n")
    assert any("D.US?" in url and "startPeriod=1999-01-01" in url for url in seen)
    assert any("D.TR?" in url and "startPeriod=1999-01-01" in url for url in seen)
    assert "GBP" not in by and "JPY" not in by  # bunların dosyası zaten 1999'dan başlar


def test_backfill_does_not_fetch_again_when_the_history_file_exists(folder):
    (folder / "USD.csv").write_text("date,annual_pct\n2008-12-16,0.125\n", encoding="utf-8")
    rates_fetch.backfill(fake_fetch(source=OLD), folder)
    text = (folder / "gecmis" / "EUR.csv").read_text(encoding="utf-8")
    seen = []
    report = rates_fetch.backfill(fake_fetch(seen, OLD), folder)
    assert seen == [] and all(entry["status"] == "ayni" and "dokunulmadı" in entry["message"] for entry in report)
    assert (folder / "gecmis" / "EUR.csv").read_text(encoding="utf-8") == text


def test_backfill_error_in_one_currency_does_not_stop_the_others(folder):
    report = rates_fetch.backfill(fake_fetch(source={ECB: OLD[ECB]}), folder)
    by = {entry["currency"]: entry for entry in report}
    assert by["EUR"]["status"] == "guncellendi" and by["TRY"]["status"] == "hata" and by["TRY"]["message"]
    assert not (folder / "gecmis" / "TRY.csv").exists()


def test_backfill_refuses_a_source_that_stops_long_before_the_main_file(folder):
    """Yarım gelen kaynak yazılmaz: yazılsaydı dosya bir daha indirilmez, eksik kalırdı."""
    short = {**OLD, ECB: bis([("1999-01-01", "2.00"), ("2005-12-06", "1.25")])}
    by = {entry["currency"]: entry for entry in rates_fetch.backfill(fake_fetch(source=short), folder)}
    assert by["EUR"]["status"] == "hata" and "ulaşmıyor" in by["EUR"]["message"]
    assert not (folder / "gecmis" / "EUR.csv").exists()
    (folder / "USD.csv").unlink()
    by = {entry["currency"]: entry for entry in rates_fetch.backfill(fake_fetch(source=OLD), folder)}
    assert by["USD"]["status"] == "hata" and "ana dosya yok" in by["USD"]["message"]


# --- G-992, G-1474: New York Fed okunamazken yedek kaynak BIS ---

def without_nyfed(extra):
    return {**{k: v for k, v in SOURCE.items() if k != NYFED}, **extra}


def test_fred_is_never_asked(folder):
    """G-1474: FRED'in şartları içeriği saklamayı yasaklıyor."""
    seen = []
    for source in (SOURCE, without_nyfed({})):
        rates_fetch.update_rates(fake_fetch(seen, source), folder, today=TODAY)
        rates_fetch.backfill(fake_fetch(seen, source), folder)
    assert seen and not any("stlouisfed" in url for url in seen)
    assert any("ecb.europa.eu" in url for url in seen) and not any("D.XM" in url for url in seen)


def test_target_range_midpoint_and_the_single_target_before_2008():
    daily = rates_fetch.parse_nyfed(nyfed([("2008-12-15", 1.0, None), ("2008-12-16", 0.0, 0.25)]))
    assert daily.tolist() == [1.0, 0.125] and daily.index.is_monotonic_increasing
    with pytest.raises(ValueError, match="New York Fed"):
        rates_fetch.parse_nyfed("<html>bakım</html>")


def test_usd_comes_from_bis_when_the_new_york_fed_is_blocked(folder):
    source = without_nyfed({"US": bis([("2026-09-17", "3.875"), ("2026-12-02", "4.125"), ("2026-12-05", "NaN")])})
    by = {e["currency"]: e for e in rates_fetch.update_rates(fake_fetch(source=source), folder, today=TODAY)}
    assert by["USD"]["status"] == "guncellendi"
    assert (folder / "USD.csv").read_text(encoding="utf-8").endswith("2026-09-17,3.875\n2026-12-02,4.125\n")


def test_backup_source_is_not_asked_while_the_first_works(folder):
    seen = []
    rates_fetch.update_rates(fake_fetch(seen), folder, today=TODAY)
    assert not any("D.US?" in url for url in seen)
    assert any(NYFED in url and "startDate=2025-09-17&endDate=2026-12-06" in url for url in seen)


def test_both_sources_failing_names_both_errors_and_keeps_the_file(folder):
    before = (folder / "USD.csv").read_text(encoding="utf-8")
    by = {e["currency"]: e for e in rates_fetch.update_rates(fake_fetch(source=without_nyfed({})), folder, today=TODAY)}
    assert by["USD"]["status"] == "hata" and "newyorkfed" in by["USD"]["message"] and "D.US" in by["USD"]["message"]
    assert (folder / "USD.csv").read_text(encoding="utf-8") == before


@pytest.mark.parametrize("broken", ['{"refRates": []}', nyfed([("2026-06-01", 3.0, 3.25)]), "<html>", None])
def test_backup_is_used_when_the_first_source_is_empty_stale_or_cut_off(folder, broken):
    source = without_nyfed({"US": bis([("2026-09-17", "3.875"), ("2026-12-02", "4.125"), ("2026-12-05", "4.125")])})

    def fetch(url):
        if NYFED in url:
            if broken is None:
                raise IncompleteRead(b"")
            return broken
        return fake_fetch(source=source)(url)

    by = {e["currency"]: e for e in rates_fetch.update_rates(fetch, folder, today=TODAY)}
    assert by["USD"]["status"] == "guncellendi"


def test_backup_rebuilds_a_missing_file_from_the_first_day(folder):
    (folder / "USD.csv").unlink()
    seen = []
    source = without_nyfed({"US": bis([("2008-12-16", "0.125"), ("2026-12-05", "3.875")])})
    rates_fetch.update_rates(fake_fetch(seen, source), folder, today=TODAY)
    assert any("D.US" in url and "startPeriod=2008-12-16" in url for url in seen)


def test_decisions_before_1999_are_added_once_in_front_of_the_history(folder):
    """G-1033: 2000 öncesi DAX ve NASDAQ-100 testinde boştaki para faiz kazansın; var olan satırlar değişmez."""
    (folder / "gecmis").mkdir()
    old = "date,annual_pct\n1999-01-01,2.00\n1999-01-04,2.75\n"
    for currency in ("EUR", "USD"):
        (folder / "gecmis" / f"{currency}.csv").write_text(old, encoding="utf-8")
    source, seen = {"DE": bis([("1987-12-01", "3.25"), ("1987-12-02", "3.25"), ("1998-12-09", "3"), ("1998-12-31", "3")]),
                    "US": bis([("1985-09-01", "7.8"), ("1990-01-02", "8.25")])}, []  # USD eksik: yazılmaz
    by = {entry["currency"]: entry for entry in rates_fetch.early(fake_fetch(seen, source), folder)}
    assert by["EUR"]["status"] == "guncellendi" and by["EUR"]["added"] == 2 and by["USD"]["status"] == "hata"
    assert (folder / "gecmis" / "EUR.csv").read_text(encoding="utf-8") == (
        "date,annual_pct\n1987-12-01,3.25\n1998-12-09,3.00\n1999-01-01,2.00\n1999-01-04,2.75\n")
    assert (folder / "gecmis" / "USD.csv").read_text(encoding="utf-8") == old
    seen.clear()
    assert rates_fetch.early_currency("EUR", folder, fake_fetch(seen, source))["status"] == "ayni" and seen == []


def test_repository_rates_cover_the_early_index_years():
    folder = Path(__file__).resolve().parents[1] / "veri" / "faiz"
    assert load_history("EUR", folder).index[0] <= pd.Timestamp("1987-12-30")
    assert load_history("USD", folder).index[0] <= pd.Timestamp("1985-10-01")
