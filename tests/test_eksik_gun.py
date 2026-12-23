"""G-1197: Yahoo'nun bir süre boş verdiği gün bilgisayarda kalıcı eksik kalmaz.

Ölçüldü (13 gün, 295 gerçek veri kontrolü, 23.12.2026): Yahoo biten günün kapanışını borsanın yerel gece yarısından sonra
boş verebiliyor. BIST, XETRA ve Londra hisselerinde sabah doluyor; ABD hisselerinde ve endekslerde ertesi seans boyunca
boş kalabiliyor. Boş satırı yfinance attığı için tabloda o gün hiç yoktur.
"""

from datetime import UTC, datetime

import pandas as pd
import pytest

from vela.data.loader import load_prices

INDEX = "XU100.IS"


class Yahoo:
    """Günleri ve kapanışları değiştirilebilen sahte kaynak; istekleri kaydeder. `blank` günlerin satırı gelmez."""

    def __init__(self, days):
        self.close = {pd.Timestamp(day): 100.0 + i for i, day in enumerate(days)}
        self.blank: set[pd.Timestamp] = set()
        self.calls: list[tuple[str, str]] = []
        self.down = False

    def hide(self, *days):
        self.blank = {pd.Timestamp(day) for day in days}

    def __call__(self, ticker, start, end):
        self.calls.append((start, end))
        if self.down:
            raise OSError("ağ yok")
        days = [d for d in sorted(self.close)
                if pd.Timestamp(start) <= d < pd.Timestamp(end) and d not in self.blank]
        close = [self.close[d] for d in days]
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                             "volume": [1000] * len(days)}, index=pd.DatetimeIndex(days))


@pytest.fixture
def ask(tmp_path):
    def run(yahoo, now, start="2026-10-01"):
        """`now` anında program gibi ister: bitiş yarın. Döner: tablodaki günler (ay-gün)."""
        moment = datetime.fromisoformat(now).replace(tzinfo=UTC)
        end = (moment + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        frame = load_prices(INDEX, start, end, source=yahoo, cache_dir=str(tmp_path), now=moment)
        return [f"{day:%m-%d}" for day in frame.index]

    return run


def weekdays(first, last):
    return list(pd.bdate_range(first, last))


def test_day_that_was_blank_is_filled_by_a_later_download(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-23"))
    yahoo.hide("2026-12-22")
    assert ask(yahoo, "2026-12-23T17:30")[-2:] == ["12-21", "12-23"]  # 23.12 kesin, 22.12 Yahoo'da boş
    yahoo.hide()
    yahoo.close[pd.Timestamp("2026-12-24")] = 120.0
    before = len(yahoo.calls)
    assert ask(yahoo, "2026-12-24T17:30")[-4:] == ["12-21", "12-22", "12-23", "12-24"]
    assert len(yahoo.calls) - before == 1  # ek istek yok: aynı istek daha erken başlar


def test_hole_left_by_an_older_version_is_filled(ask):
    yahoo = Yahoo(weekdays("2026-11-23", "2026-12-23"))
    yahoo.hide("2026-12-01")
    assert "12-01" not in ask(yahoo, "2026-12-23T17:30")
    yahoo.hide()
    yahoo.close[pd.Timestamp("2026-12-24")] = 130.0
    assert "12-01" in ask(yahoo, "2026-12-24T17:30")


def test_holiday_does_not_add_requests_and_changes_nothing(ask):
    days = [d for d in weekdays("2026-12-01", "2026-12-23") if d != pd.Timestamp("2026-12-15")]
    yahoo = Yahoo(days)
    first = ask(yahoo, "2026-12-22T17:30")
    assert "12-15" not in first and len(yahoo.calls) == 1
    assert ask(yahoo, "2026-12-23T17:30") == first + ["12-23"]
    assert len(yahoo.calls) == 2
    assert ask(yahoo, "2026-12-23T18:30") == first + ["12-23"]  # aralık elde: istek yok
    assert len(yahoo.calls) == 2


def test_stored_day_is_kept_while_the_source_shows_it_blank(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))
    assert ask(yahoo, "2026-12-22T17:30")[-1] == "12-22"
    yahoo.close[pd.Timestamp("2026-12-23")] = 120.0
    yahoo.hide("2026-12-22")  # ertesi gün: 23.12 geldi, 22.12 boşaldı
    before = len(yahoo.calls)
    assert ask(yahoo, "2026-12-23T17:30")[-3:] == ["12-21", "12-22", "12-23"]
    assert len(yahoo.calls) - before <= 2


def test_new_scale_is_still_noticed_when_the_last_day_is_blank(ask, tmp_path):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))
    ask(yahoo, "2026-12-22T17:30")
    yahoo.close = {day: value / 2 for day, value in yahoo.close.items()}  # bölünme: bütün geçmiş yarıya indi
    yahoo.close[pd.Timestamp("2026-12-23")] = 55.0
    yahoo.hide("2026-12-22")
    moment = datetime(2026, 12, 23, 17, 30, tzinfo=UTC)
    frame = load_prices(INDEX, "2026-10-01", "2026-12-24", source=yahoo, cache_dir=str(tmp_path), now=moment)
    assert frame["close"].max() < 56  # eski ölçekte gün kalmadı
