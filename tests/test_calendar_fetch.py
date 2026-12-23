"""Ekonomik takvim kaynak okuyucuları (07.12): resmi sayfaların kayıtlı kopyalarıyla (tests/fixtures/takvim/)."""

import pytest

from takvim_kaynaklari import FOLDER, TODAY, fake_fetch
from vela.data import calendar, calendar_fetch as cf


def page(name):
    return (FOLDER / name).read_text(encoding="utf-8")


def test_central_bank_meeting_pages():
    fed = cf.parse_fed(page("fed_fomc.html"))
    assert {"2026-01-28", "2026-12-09", "2027-01-27"} <= set(fed) and len([d for d in fed if d[:4] == "2026"]) == 8
    ecb = cf.parse_ecb(page("ecb_takvim.html"))
    assert ecb[:2] == ["2026-12-17", "2027-02-04"]
    assert "2028-10-11" not in ecb and "2028-10-12" in ecb  # "(Day 1)" yazılmayan ilk gün alınmaz
    assert cf.parse_ecb_decisions(page("ecb_kararlar_2026.html"))[-1] == "2026-10-29"
    boe = cf.parse_boe(page("boe_mpc.html"))
    assert boe[:2] == ["2026-02-05", "2026-03-19"] and "2026-12-17" in boe and len(boe) == 16
    boj = cf.parse_boj(page("boj_mpm.html"))
    assert boj[:2] == ["2026-01-23", "2026-03-19"]  # iki günlük toplantının ikinci günü
    tcmb = cf.parse_tcmb(page("tcmb_takvim.html"))
    assert tcmb[:3] == ["2026-01-22", "2026-03-12", "2026-04-22"] and "2027-01-21" in tcmb


def test_meeting_parsers_reject_changed_pages():
    with pytest.raises(ValueError):
        cf.parse_tcmb("<html>bakım</html>")
    with pytest.raises(ValueError):
        cf.parse_fed("<h4>2026 FOMC Meetings</h4>")


def test_release_calendars():
    assert cf.parse_fred_calendar(page("fred_istihdam_2026.html"))[0] == ("2026-01-09", "07:30")
    flash = cf.parse_ical_dates(page("eurostat_takvim.ics"), "Flash estimate inflation euro area")
    assert "2026-12-01" in flash
    assert cf.parse_ons_latest(page("ons_son.html")) == ("2026-10", "2026-11-18", "2026-12-16")
    assert ("2026-09", "2026-10-21") in cf.parse_ons_previous(page("ons_onceki.html"))


def test_times_are_converted_to_utc_with_daylight_saving():
    assert cf.to_utc("2026-07-14", "07:30", "America/Chicago") == "12:30"
    assert cf.to_utc("2026-12-10", "07:30", "America/Chicago") == "13:30"
    assert cf.to_utc("2026-12-10", "14:00", "Europe/Istanbul") == "11:00"


def test_rate_after_decision_handles_delayed_effect_and_holds():
    series = {"2026-09-17": 1.0, "2026-09-18": 1.0, "2026-09-23": 1.0, "2026-09-24": 1.25, "2026-10-05": 1.25}
    assert cf.rate_after(series, "2026-09-18") == ("1.25", "1")  # BoJ: karar 6 gün sonra yürürlükte
    assert cf.rate_after({"2026-10-01": 3.875, "2026-10-30": 3.875}, "2026-10-15") == ("3.875", "3.875")  # sabit
    assert cf.rate_after({"2026-12-01": 36.0, "2026-12-05": 36.0}, "2026-12-04") == ("", "36")  # seri henüz yok


def test_values_from_series():
    index = {"2025-10": 100.0, "2026-10": 103.04}
    assert cf.yoy(index, "2026-10") == "3"
    assert cf.monthly_change({"2026-10": 159_000.0, "2026-11": 158_994.0}, "2026-11") == "-6"
    assert cf.yoy(index, "2026-11") == ""


def test_collect_builds_calendar_from_official_pages():
    rows, refreshed = cf.collect(fake_fetch(), TODAY, log=lambda _: None)
    assert refreshed == set(calendar.EVENTS)
    by_id = {r["id"]: r for r in rows}
    fed = by_id["fed_faiz:2026-12-09"]
    assert (fed["time_utc"], fed["actual"], fed["previous"]) == ("19:00", "", "3.875")  # 14:00 New York
    assert (by_id["tcmb_faiz:2026-10-22"]["actual"], by_id["tcmb_faiz:2026-10-22"]["previous"]) == ("36", "37")
    assert by_id["boj_faiz:2026-09-18"]["actual"] == "1.25"
    assert by_id["ecb_faiz:2026-10-29"]["actual"] == "2.5"  # geçmiş ECB kararı yıllık listeden
    cpi = by_id["us_tufe:2026-09"]
    assert (cpi["date"], cpi["time_utc"], cpi["actual"], cpi["previous"]) == ("2026-10-14", "12:30", "3.7", "3.4")
    assert by_id["us_istihdam:2026-11"]["actual"] == "-6" and by_id["us_issizlik:2026-11"]["actual"] == "4"
    uk = by_id["uk_tufe:2026-11"]
    assert (uk["date"], uk["time_utc"], uk["actual"]) == ("2026-12-16", "07:00", "")  # henüz açıklanmadı
    assert by_id["uk_tufe:2026-10"]["actual"] == "3.6"
    assert by_id["ea_tufe:2025-11"]["actual"] == "2.1"
    assert all(r["date"] >= cf.HISTORY_START for r in rows)


def test_update_keeps_old_rows_of_a_broken_source(tmp_path):
    path = tmp_path / "takvim.csv"
    assert cf.update(str(path), fetch=fake_fetch(), today=TODAY, log=lambda _: None) == 0
    before = [r for r in calendar.load(path) if r["event"] == "tcmb_faiz"]
    code = cf.update(str(path), fetch=fake_fetch(frozenset({"tcmb_takvim.html"})), today=TODAY, log=lambda _: None)
    assert code == 1  # bir kaynak okunamadı: iş akışı kırmızı olur
    after = calendar.load(path)
    assert [r for r in after if r["event"] == "tcmb_faiz"] == before
    assert any(r["event"] == "fed_faiz" for r in after)


def test_turkey_cpi_dates_from_tuik_calendar_and_values_from_tcmb():
    """08.12: TÜİK takviminden tarih (İstanbul 10:00 → 07:00 UTC), TCMB tablosundan yıllık değişim."""
    releases = cf.parse_tuik_calendar(page("tuik_takvim_2026.json"))
    assert releases[0] == ("2025-12", "2026-01-05", "10:00") and releases[-1] == ("2026-11", "2026-12-03", "10:00")
    assert len(releases) == 12  # üretici fiyatları ve başka bültenler alınmaz
    values = cf.parse_tcmb_cpi(page("tcmb_tufe.html"))
    assert values["2026-11"] == 30.08 and values["2024-05"] == 75.45
    rows, refreshed = cf.collect(fake_fetch(), TODAY, log=lambda _: None)
    assert "tr_tufe" in refreshed
    by_id = {r["id"]: r for r in rows}
    nov = by_id["tr_tufe:2026-11"]
    assert (nov["date"], nov["time_utc"], nov["actual"], nov["previous"]) == ("2026-12-03", "07:00", "30.08", "29.77")
    assert by_id["tr_tufe:2023-12"]["date"] == "2024-01-03"  # 2024 takviminden
    assert nov["country"] == "TR" and nov["category"] == "enflasyon"


def test_turkey_cpi_parsers_reject_changed_pages():
    with pytest.raises(ValueError):
        cf.parse_tuik_calendar("[]")
    with pytest.raises(ValueError):
        cf.parse_tcmb_cpi("<html>bakım</html>")


def test_japan_cpi_schedule_and_values():
    """08.12: Japonya takvimi (yılı yazılmayan satırlar) ve yıllık değişim (önce 2025 bazlı seri)."""
    schedule = cf.parse_jp_schedule(page("jp_takvim.html"))
    assert schedule[0] == ("2025-12", "2026-01-23")
    assert ("2026-01", "2026-02-20") in schedule and ("2026-11", "2026-12-18") in schedule
    assert ("2026-12", "2027-01-22") in schedule and schedule[-1] == ("2027-02", "2027-03-19")
    index_2025 = cf.parse_jp_index(page("jp_zmi2025aa.csv"))
    index_2020 = cf.parse_jp_index(page("jp_zmi2020aa.csv"))
    assert index_2025["2026-10"] == 103.052 and "2024-12" not in index_2025
    # Ekim 2026: 103.052 / 100.708 - 1 = %2.33 (2025 bazı); 2020 bazında %2.43 çıkardı.
    assert cf.yoy_from_bases([index_2025, index_2020], "2026-10") == "2.3"
    # Aralık 2025: 2025 bazlı seride bir yıl öncesi yok → 2020 bazı: 113.012 / 110.659 - 1 = %2.13
    assert cf.yoy_from_bases([index_2025, index_2020], "2025-12") == "2.1"
    with pytest.raises(ValueError):
        cf.parse_jp_schedule("<html></html>")


def test_japan_release_time_moves_to_previous_utc_day():
    """Tokyo 08:30 = önceki gün 23:30 UTC; ekran `date` + `time_utc`'yi UTC an olarak okur."""
    assert cf.to_utc_moment("2026-11-20", "08:30", "Asia/Tokyo") == ("2026-11-19", "23:30")
    rows, _ = cf.collect(fake_fetch(), TODAY, log=lambda _: None)
    by_id = {r["id"]: r for r in rows}
    october = by_id["jp_tufe:2026-10"]
    assert (october["date"], october["time_utc"], october["actual"], october["previous"]) == (
        "2026-11-19", "23:30", "2.3", "2.1")
    upcoming = by_id["jp_tufe:2026-11"]
    assert (upcoming["date"], upcoming["actual"]) == ("2026-12-17", "")  # henüz açıklanmadı


def test_same_day_banks_do_not_wait_ten_days_for_a_hold():
    """G-1196: Fed, BoE ve TCMB kararı en geç ertesi iş günü seride görünür; sabit bırakılan karar 10 gün "bekleniyor" kalmasın."""
    series = {"2026-12-09": 36.0, "2026-12-10": 36.0, "2026-12-14": 36.0}
    rows = cf.meeting_rows("tcmb_faiz", ["2026-12-10"], series, today="2026-12-23")
    assert rows[0]["actual"] == "36" and rows[0]["previous"] == "36"
    assert cf.meeting_rows("ecb_faiz", ["2026-12-10"], series, today="2026-12-23")[0]["actual"] == ""  # ECB: 10 gün
