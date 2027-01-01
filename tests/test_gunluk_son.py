"""G-2231: Piyasa bakışındaki tahvil ve petrol satırları yeni sürüm beklemeden ilerler (`vela.data.daily_recent`)."""

import os
from pathlib import Path

import pandas as pd
import pytest
import yaml

from vela.data import daily_recent, daily_series

ROOT = Path(__file__).resolve().parents[1]
HEAD = "series,date,value\n"
NEW = HEAD + "getiri_de_10,2026-12-23,3.3\ngetiri_de_10,2026-12-29,3.37\ngetiri_de_10,2026-12-30,3.35\n"


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_MAKRO_DIR", str(tmp_path / "makro"))
    monkeypatch.setenv("VELA_GUNLUK_SERILER", str(tmp_path / "son" / "gunluk_seriler.csv"))
    daily_recent._last_try.clear()
    daily_series.save("getiri_de_10", pd.Series([3.28, 3.31], index=pd.DatetimeIndex(["2026-12-22", "2026-12-23"])))


def days(values):
    return {f"{day:%m-%d}": value for day, value in values.items()}


def test_downloaded_days_continue_the_shipped_series():
    daily_recent.refresh(lambda: NEW)
    assert days(daily_recent.load("getiri_de_10")) == {"12-22": 3.28, "12-23": 3.3, "12-29": 3.37, "12-30": 3.35}


def test_strategy_tests_keep_reading_the_shipped_file():
    daily_recent.refresh(lambda: NEW)
    assert days(daily_series.load("getiri_de_10")) == {"12-22": 3.28, "12-23": 3.31}


@pytest.mark.parametrize("text", ["<html>hata</html>", HEAD + "getiri_de_10,2026-12-30,999\n", HEAD + "getiri_de_10,2026-12-30,nan\n"])
def test_broken_download_changes_nothing(text):
    daily_recent.refresh(lambda: text)
    assert not daily_recent.local_path().exists()
    assert days(daily_recent.load("getiri_de_10")) == {"12-22": 3.28, "12-23": 3.31}


def test_source_is_asked_again_only_when_the_file_is_old():
    asked = []

    def fetch():
        asked.append(1)
        return NEW

    for _ in range(3):
        daily_recent.refresh(fetch)
    assert len(asked) == 1
    os.utime(daily_recent.local_path(), (0, 0))
    daily_recent._last_try.clear()
    daily_recent.refresh(fetch)
    assert len(asked) == 2


def test_unreachable_source_is_not_asked_on_every_page():
    asked = []

    def fetch():
        asked.append(1)
        raise OSError("internet yok")

    for _ in range(3):
        daily_recent.refresh(fetch)
    assert len(asked) == 1


def test_newer_release_is_not_overwritten_by_an_old_download():
    daily_recent.refresh(lambda: HEAD + "getiri_de_10,2026-12-22,9.9\n")
    assert days(daily_recent.load("getiri_de_10")) == {"12-22": 3.28, "12-23": 3.31}


def test_unknown_series_is_skipped():
    assert daily_recent.parse(HEAD + "getiri_xx_10,2026-12-30,1\n") == {}


def test_job_keeps_the_known_days_of_a_source_it_cannot_read(tmp_path, capsys):
    path = tmp_path / "gunluk_seriler.csv"
    path.write_text(NEW, encoding="utf-8")

    def fetch(url):
        raise OSError("kapalı")

    assert daily_recent.main(["--file", str(path)], fetch) == 1
    assert "getiri_de_10: hata" in capsys.readouterr().out
    assert days(daily_recent.parse(path.read_text(encoding="utf-8"))["getiri_de_10"])["12-30"] == 3.35
    assert days(daily_series.load("getiri_de_10")) == {"12-22": 3.28, "12-23": 3.31}  # depodaki dosya değişmedi


def test_job_writes_only_the_last_days():
    long = pd.Series(1.0, index=pd.date_range("2020-01-01", "2026-12-30"))
    assert len(daily_recent.parse(daily_recent.to_csv({"getiri_de_10": long}))["getiri_de_10"]) == daily_recent.DAYS


def test_daily_workflow_writes_the_file_the_program_downloads():
    text = (ROOT / ".github" / "workflows" / "ekonomik-takvim.yml").read_text(encoding="utf-8")
    steps = {step.get("name"): step.get("run", "") for step in yaml.safe_load(text)["jobs"]["yenile"]["steps"]}
    assert "vela.data.daily_recent --file /tmp/takvim/gunluk_seriler.csv" in steps["Günlük serilerin son günleri"]
    assert "origin/kayit/takvim:gunluk_seriler.csv" in steps["Önceki takvimi al"]
    assert "git add gunluk_seriler.csv" in steps["Takvimi veri dalına yaz"]
    assert daily_recent.URL.endswith("/kayit/takvim/gunluk_seriler.csv")
