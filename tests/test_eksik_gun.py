"""G-1197: Yahoo'nun bir süre boş verdiği gün bilgisayarda kalıcı eksik kalmaz.

Ölçüldü (13 gün, 295 gerçek veri kontrolü, 23.12.2026): Yahoo biten günün kapanışını borsanın yerel gece yarısından sonra
boş verebiliyor. BIST, XETRA ve Londra hisselerinde sabah doluyor; ABD hisselerinde ve endekslerde ertesi seans boyunca
boş kalabiliyor. Boş satırı yfinance attığı için tabloda o gün hiç yoktur.
"""

from datetime import UTC, datetime

import pandas as pd
import pytest

from vela.data import pack_sync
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


# --- B: son bitmiş gün eksikse aynı gün yeniden istenir ----------------------------------------------------------


def test_missing_last_day_is_asked_again_after_six_hours(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))
    yahoo.hide("2026-12-22")
    assert ask(yahoo, "2026-12-23T04:00")[-1] == "12-21"  # gece: 22.12 boş
    yahoo.hide()
    assert ask(yahoo, "2026-12-23T09:30")[-1] == "12-21" and len(yahoo.calls) == 1  # 6 saat dolmadı
    assert ask(yahoo, "2026-12-23T10:30")[-1] == "12-22" and len(yahoo.calls) == 2
    assert ask(yahoo, "2026-12-23T15:00")[-1] == "12-22" and len(yahoo.calls) == 2  # tam: bir daha sorulmaz


def test_todays_session_arrives_after_an_early_opening(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))
    assert ask(yahoo, "2026-12-23T05:00")[-1] == "12-22"
    yahoo.close[pd.Timestamp("2026-12-23")] = 120.0
    assert ask(yahoo, "2026-12-23T17:00")[-1] == "12-23"  # 23.12 bitti; aralık "indirildi" sayılsa da istenir


def test_holiday_costs_at_most_three_extra_requests_a_day(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))  # 23.12 tatil
    ask(yahoo, "2026-12-24T00:00")
    first = len(yahoo.calls)
    for hour in range(24):  # program bütün gün açık, her saat ister
        ask(yahoo, f"2026-12-24T{hour:02}:30")
    assert len(yahoo.calls) - first <= 3


def test_weekend_and_stopped_symbol_are_not_asked_again(ask):
    yahoo = Yahoo(weekdays("2026-12-07", "2026-12-18"))
    ask(yahoo, "2026-12-19T00:00")
    ask(yahoo, "2026-12-19T12:00")  # cumartesi: son hafta içi gün elde
    assert len(yahoo.calls) == 1
    ask(yahoo, "2026-12-30T01:00")  # 12 gündür yeni gün yok: işlemi durmuş
    calls = len(yahoo.calls)
    ask(yahoo, "2026-12-30T12:00")
    assert len(yahoo.calls) == calls


def test_stored_table_is_returned_when_the_repeat_fails(ask):
    yahoo = Yahoo(weekdays("2026-12-14", "2026-12-22"))
    yahoo.hide("2026-12-22")
    ask(yahoo, "2026-12-23T04:00")
    yahoo.down = True
    assert ask(yahoo, "2026-12-23T11:00")[-1] == "12-21"
    calls = len(yahoo.calls)
    assert ask(yahoo, "2026-12-23T12:00")[-1] == "12-21" and len(yahoo.calls) == calls  # 6 saat beklenir


def test_past_range_is_never_asked_again(tmp_path):
    yahoo = Yahoo(weekdays("2026-12-07", "2026-12-16"))
    for hour in (1, 12):
        load_prices(INDEX, "2026-12-01", "2026-12-17", source=yahoo, cache_dir=str(tmp_path),
                    now=datetime(2026, 12, 23, hour, tzinfo=UTC))
    assert len(yahoo.calls) == 1


def test_past_range_ending_on_a_holiday_is_not_asked_again(tmp_path):
    yahoo = Yahoo(weekdays("2024-12-02", "2024-12-30"))  # 31.12.2024: XETRA kapalı
    for day in (21, 22, 23):
        load_prices("^GDAXI", "2024-12-01", "2025-01-01", source=yahoo, cache_dir=str(tmp_path),
                    now=datetime(2026, 12, day, 12, tzinfo=UTC))
    assert len(yahoo.calls) == 1


# --- Gece paketi önbellekten geride ve başka ölçekteyken ---------------------------------------------------------


@pytest.fixture
def packed(monkeypatch, tmp_path):
    """Paket 18.12'de biter; önbellekte 22.12'ye kadar 100'lük kapanışlar var, 26.11 (tatil) eksik."""
    days = [d for d in weekdays("2026-11-02", "2026-12-22") if d != pd.Timestamp("2026-11-26")]
    yahoo = Yahoo(days)
    yahoo.close = dict.fromkeys(yahoo.close, 100.0)
    load_prices(INDEX, "2026-10-01", "2026-12-23", source=yahoo, cache_dir=str(tmp_path),
                now=datetime(2026, 12, 22, 17, 30, tzinfo=UTC))
    stored = Yahoo([d for d in days if d <= pd.Timestamp("2026-12-18")])
    stored.close = dict.fromkeys(stored.close, 103.0)  # paket temettüden önceki ölçekte
    table = stored(INDEX, "2026-01-01", "2027-01-01")
    table["raw_close"] = table["close"]
    monkeypatch.setattr(pack_sync, "stored", lambda *args, **kwargs: table.copy())
    monkeypatch.setattr(pack_sync, "sync_in_background", lambda *args: None)

    def run():
        return load_prices(INDEX, "2026-10-01", "2026-12-24", source=pack_sync.pack_first(yahoo, tmp_path / "paket"),
                           cache_dir=str(tmp_path), now=datetime(2026, 12, 23, 17, 30, tzinfo=UTC))

    return yahoo, run


def test_older_pack_does_not_replace_newer_days_when_yahoo_is_down(packed):
    yahoo, run = packed
    yahoo.down = True
    frame = run()
    assert frame.index[-1] == pd.Timestamp("2026-12-22") and set(frame["close"]) == {100.0}


def test_pack_on_another_scale_does_not_leave_a_jump(packed):
    yahoo, run = packed
    yahoo.close[pd.Timestamp("2026-12-23")] = 100.0
    yahoo.hide("2026-12-18")  # paketin son günü Yahoo'da boş: dikiş o günle denetlenemez
    frame = run()
    assert frame.index[-1] == pd.Timestamp("2026-12-23") and set(frame["close"]) == {100.0}


def test_jump_is_noticed_even_if_only_the_older_days_differ(ask, tmp_path):
    """Yeni parçanın son günü önbellekle aynı, eski günleri başka ölçekte: parça olduğu gibi yazılmaz."""
    days = [d for d in weekdays("2026-11-02", "2026-12-22") if d != pd.Timestamp("2026-11-26")]
    yahoo = Yahoo(days)
    yahoo.close = dict.fromkeys(yahoo.close, 100.0)
    ask(yahoo, "2026-12-22T17:30")
    yahoo.close[pd.Timestamp("2026-12-23")] = 100.0
    calls = []

    def mixed(ticker, start, end):
        calls.append(start)
        frame = yahoo(ticker, start, end)
        if len(calls) == 1:
            frame.loc[:"2026-12-18", ["open", "high", "low", "close"]] *= 1.03
        return frame

    frame = load_prices(INDEX, "2026-10-01", "2026-12-24", source=mixed, cache_dir=str(tmp_path),
                        now=datetime(2026, 12, 23, 17, 30, tzinfo=UTC))
    assert len(calls) == 2 and set(frame["close"]) == {100.0}


def test_discarded_download_is_not_recorded_as_done(packed, tmp_path):
    """Geride kalan indirme atılınca kapsanan aralık da genişlemez: eski yıllar sonraki çağrıda istenir."""
    yahoo, run = packed
    yahoo.close = dict.fromkeys([*weekdays("2026-08-03", "2026-10-30"), *yahoo.close], 100.0)
    yahoo.down = True
    source = pack_sync.pack_first(yahoo, tmp_path / "paket")

    def early(hour):
        return load_prices(INDEX, "2026-08-01", "2026-12-23", source=source, cache_dir=str(tmp_path),
                           now=datetime(2026, 12, 23, hour, tzinfo=UTC))

    assert early(17).index[0] == pd.Timestamp("2026-11-02")
    yahoo.down = False
    source = yahoo
    assert early(18).index[0] == pd.Timestamp("2026-08-03")


def test_intraday_price_stays_unfinished_when_the_download_is_discarded(tmp_path):
    yahoo = Yahoo(weekdays("2026-12-01", "2026-12-22"))
    yahoo.close = dict.fromkeys(yahoo.close, 100.0)
    yahoo.close[pd.Timestamp("2026-12-22")] = 90.0

    def at(hour, source):
        return load_prices(INDEX, "2026-11-01", "2026-12-23", source=source, cache_dir=str(tmp_path),
                           now=datetime(2026, 12, 22, hour, tzinfo=UTC))

    assert at(10, yahoo)["close"].iloc[-1] == 90.0  # seans içi
    yahoo.close = {day: value / 2 for day, value in yahoo.close.items()}
    yahoo.close[pd.Timestamp("2026-12-22")] = 48.0
    calls = []

    def short_full(ticker, start, end):  # kapanış geldi, ama baştan indirme 18.12'de kaldı
        calls.append(start)
        return yahoo(ticker, start, end if len(calls) == 1 else "2026-12-19")

    at(17, short_full)
    assert len(calls) == 2
    assert at(19, yahoo)["close"].iloc[-1] == 48.0


def test_failed_scale_check_of_the_pack_is_an_error_not_a_short_table(packed):
    yahoo, run = packed
    yahoo.close[pd.Timestamp("2026-12-23")] = 100.0
    yahoo.hide("2026-12-18")
    calls = []

    def limited(ticker, start, end):
        calls.append(start)
        if len(calls) == 2:
            raise OSError("istek sınırı")
        return yahoo(ticker, start, end)

    with pytest.raises(OSError):
        pack_sync.pack_first(limited)(INDEX, "2026-11-01", "2026-12-24")
    assert len(calls) == 2
