"""Ekonomik takvim dosyası (07.12): satır kurma, birleştirme kuralları, "önceki" doldurma, CSV gidiş-dönüş."""

import pytest

from vela.data import calendar


def row(event, day, period="", actual="", previous=""):
    return calendar.make_row(event, day, period=period, actual=actual, previous=previous)


def test_rows_are_keyed_by_period_for_releases_and_by_date_for_decisions():
    assert row("us_tufe", "2026-12-10", period="2026-11")["id"] == "us_tufe:2026-11"
    assert row("fed_faiz", "2026-12-09")["id"] == "fed_faiz:2026-12-09"
    decision = row("tcmb_faiz", "2026-12-10")
    assert (decision["country"], decision["category"], decision["unit"]) == ("TR", "faiz", "%")


def test_merge_keeps_first_actual_and_past_rows():
    old = [row("us_tufe", "2026-11-10", period="2026-10", actual="3.0", previous="2.9"),
           row("tcmb_faiz", "2026-10-22", actual="36", previous="37")]
    new = [row("us_tufe", "2026-11-10", period="2026-10", actual="3.1", previous="2.9")]  # kaynak değeri düzeltti
    merged = calendar.merge(old, new, refreshed={"us_tufe", "tcmb_faiz"}, today="2026-12-07")
    assert [r["id"] for r in merged] == ["tcmb_faiz:2026-10-22", "us_tufe:2026-10"]  # geçmiş satır silinmez
    assert merged[1]["actual"] == "3.0"  # ilk yazılan değer kalır


def test_merge_takes_new_date_and_fills_empty_actual():
    old = [row("us_tufe", "2026-12-10", period="2026-11")]
    new = [row("us_tufe", "2026-12-11", period="2026-11", actual="2.8")]  # tarih değişti, değer açıklandı
    merged = calendar.merge(old, new, refreshed={"us_tufe"}, today="2026-12-12")
    assert len(merged) == 1 and merged[0]["date"] == "2026-12-11" and merged[0]["actual"] == "2.8"


def test_merge_drops_cancelled_future_meetings_only_when_source_was_read():
    old = [row("ecb_faiz", "2027-01-20"), row("boe_faiz", "2027-01-21")]
    new = [row("ecb_faiz", "2027-02-04")]
    merged = calendar.merge(old, new, refreshed={"ecb_faiz"}, today="2026-12-07")
    ids = [r["id"] for r in merged]
    assert "ecb_faiz:2027-01-20" not in ids  # resmi takvimden çıktı
    assert "boe_faiz:2027-01-21" in ids  # BoE kaynağı okunmadı: satırı kalır
    assert "ecb_faiz:2027-02-04" in ids


def test_fill_previous_uses_last_announced_value_for_upcoming_events():
    rows = [row("us_tufe", "2026-11-10", period="2026-10", actual="3.0"),
            row("us_tufe", "2026-12-10", period="2026-11"),
            row("uk_tufe", "2026-12-16", period="2026-11")]
    filled = {r["id"]: r for r in calendar.fill_previous(rows, today="2026-12-07")}
    assert filled["us_tufe:2026-11"]["previous"] == "3.0"
    assert filled["uk_tufe:2026-11"]["previous"] == ""  # aynı olayın açıklanmış değeri yok


def test_csv_round_trip_and_rejects_wrong_format(tmp_path):
    rows = [row("fed_faiz", "2026-12-09", previous="3.875"), row("us_tufe", "2026-11-10", period="2026-10", actual="3")]
    path = tmp_path / "takvim.csv"
    calendar.save(rows, path)
    assert calendar.load(path) == sorted(rows, key=lambda r: r["date"])
    assert calendar.load(tmp_path / "yok.csv") == []
    with pytest.raises(ValueError, match="eksik sütun"):
        calendar.parse_csv("<html>404</html>\n")


def test_upcoming_previous_follows_the_last_decision():
    """G-1196: Fed 09.12'de 4,125 açıkladı; 27.01 satırındaki "önceki" eski 3,875'te kalmamalı."""
    old = [row("fed_faiz", "2026-12-09", previous="3.875"), row("fed_faiz", "2027-01-27", previous="3.875")]
    new = [row("fed_faiz", "2026-12-09", actual="4.125", previous="3.875"), row("fed_faiz", "2027-01-27", previous="4.125")]
    merged = {r["id"]: r for r in calendar.merge(old, new, refreshed={"fed_faiz"}, today="2026-12-23")}
    assert merged["fed_faiz:2027-01-27"]["previous"] == "4.125"  # gelecekteki satırda eski "önceki" korunmaz
    assert merged["fed_faiz:2026-12-09"]["previous"] == "3.875"
    # "sabit" yazılmış karar seride sonradan değişmiş görünürse (gecikmeli yürürlük) yeni değer alınır
    held = [row("tcmb_faiz", "2026-12-10", actual="36", previous="36")]
    late = [row("tcmb_faiz", "2026-12-10", actual="34.5", previous="36")]
    assert calendar.merge(held, late, refreshed={"tcmb_faiz"}, today="2026-12-23")[0]["actual"] == "34.5"
