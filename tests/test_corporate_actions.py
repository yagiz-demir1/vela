"""Grafikteki olay işaretleri (07.12): temettü, bölünme ve bilanço tarihleri."""

import json

import pandas as pd
import pytest

from vela.data import corporate_actions as ca


def history(rows):
    """rows: [(tarih, kapanış, temettü, bölünme)] → yfinance `history(actions=True)` biçimi."""
    index = pd.DatetimeIndex([pd.Timestamp(r[0]) for r in rows]).tz_localize("America/New_York")
    return pd.DataFrame({
        "Close": [r[1] for r in rows],
        "Dividends": [r[2] for r in rows],
        "Stock Splits": [r[3] for r in rows],
    }, index=index)


def earnings(rows):
    """rows: [(tarih, tahmin, gerçekleşen, sürpriz)] → `get_earnings_dates` biçimi."""
    index = pd.DatetimeIndex([pd.Timestamp(r[0]) for r in rows]).tz_localize("America/New_York")
    return pd.DataFrame({
        "EPS Estimate": [r[1] for r in rows],
        "Reported EPS": [r[2] for r in rows],
        "Surprise(%)": [r[3] for r in rows],
    }, index=index)


class FakeSource:
    def __init__(self, hist=None, earn=None, earnings_error=None):
        self.calls = 0
        self.hist = hist if hist is not None else history([
            ("2024-05-09", 100.0, 0.0, 0.0),
            ("2024-05-10", 98.0, 0.5, 0.0),
            ("2024-06-10", 50.0, 0.0, 2.0),
            ("2024-06-11", 51.0, 0.0, 0.0),
        ])
        self.earn = earn if earn is not None else earnings([
            ("2099-01-30 16:00", 1.5, None, None),
            ("2024-05-02 16:00", 1.2, 1.3, 8.33),
        ])
        self.earnings_error = earnings_error

    def __call__(self, symbol):
        self.calls += 1
        if self.earnings_error:
            return {"history": self.hist, "earnings": None, "earnings_error": self.earnings_error}
        return {"history": self.hist, "earnings": self.earn}


def by_type(result, kind):
    return [e for e in result["events"] if e["type"] == kind]


def test_dividend_has_amount_and_yield_from_previous_raw_close(tmp_path):
    result = ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path)
    assert result["available"] is True
    [div] = by_type(result, "temettu")
    assert div["date"] == "2024-05-10"
    assert div["amount"] == pytest.approx(0.5)
    assert div["yield_pct"] == pytest.approx(0.5)  # 0.5 / önceki günün kapanışı 100
    assert result["currency"] == "USD"


def test_split_ratio_text(tmp_path):
    result = ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path)
    [split] = by_type(result, "bolunme")
    assert split["date"] == "2024-06-10"
    assert split["ratio"] == pytest.approx(2.0)
    assert split["text"] == "2:1"


@pytest.mark.parametrize("ratio, text", [(2.0, "2:1"), (0.1, "1:10"), (1.5, "3:2"), (4.0, "4:1"), (1.25, "5:4")])
def test_split_text_forms(ratio, text):
    assert ca.split_text(ratio) == text


def test_earnings_past_are_events_future_is_next(tmp_path):
    result = ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path, today="2026-12-07")
    [earn] = by_type(result, "bilanco")
    assert earn["date"] == "2024-05-02"
    assert earn["eps_estimate"] == pytest.approx(1.2)
    assert earn["eps_actual"] == pytest.approx(1.3)
    assert earn["surprise_pct"] == pytest.approx(8.33)
    assert result["next_earnings"] == "2099-01-30"


def test_earnings_hour_is_kept_when_known(tmp_path):
    """G-1614: kapanıştan sonraki bilanço ertesi günün haberidir; gün başı (00.00) saatin bilinmediğini söyler."""
    source = FakeSource(earn=earnings([("2024-05-02 16:00", 1.2, 1.3, 8.33), ("2024-02-01 00:00", 1.2, 1.3, 8.33)]))
    unknown, known = by_type(ca.get_corporate_actions("AAPL", source=source, cache_dir=tmp_path), "bilanco")
    assert known["at"] == "2024-05-02T20:00:00Z" and "at" not in unknown


def test_events_sorted_by_date(tmp_path):
    result = ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path)
    dates = [e["date"] for e in result["events"]]
    assert dates == sorted(dates)
    assert [e["type"] for e in result["events"]] == ["bilanco", "temettu", "bolunme"]


def test_missing_earnings_keeps_dividends_and_warns(tmp_path):
    source = FakeSource(earnings_error="No earnings dates found")
    result = ca.get_corporate_actions("THYAO.IS", source=source, cache_dir=tmp_path)
    assert by_type(result, "bilanco") == []
    assert len(by_type(result, "temettu")) == 1
    assert result["next_earnings"] is None
    assert "bilanço" in result["warning"].lower()


def test_warning_does_not_leak_the_raw_error_text(tmp_path):
    """G-1204: YKBNK'de kullanıcıya "Cannot infer dst time…" metni sızıyordu."""
    source = FakeSource(earnings_error="Cannot infer dst time from 2025-11-02 01:00:00, try using the 'ambiguous' argument")
    warning = ca.get_corporate_actions("THYAO.IS", source=source, cache_dir=tmp_path)["warning"]
    assert "Cannot infer" not in warning and "bilanço" in warning.lower()


def test_values_are_json_safe(tmp_path):
    # Tahmin yoksa (NaN) None olur; sonuç JSON'a çevrilebilir.
    earn = earnings([("2024-05-02 16:00", float("nan"), 1.3, float("nan"))])
    result = ca.get_corporate_actions("AAPL", source=FakeSource(earn=earn), cache_dir=tmp_path)
    [e] = by_type(result, "bilanco")
    assert e["eps_estimate"] is None and e["surprise_pct"] is None
    json.dumps(result, allow_nan=False)


def test_non_stock_is_not_fetched(tmp_path):
    def boom(_):
        raise AssertionError("kaynak çağrılmamalı")
    result = ca.get_corporate_actions("XU100.IS", source=boom, cache_dir=tmp_path)
    assert result["available"] is False
    assert result["events"] == []


def test_cache_is_reused(tmp_path):
    source = FakeSource()
    first = ca.get_corporate_actions("AAPL", source=source, cache_dir=tmp_path)
    second = ca.get_corporate_actions("AAPL", source=source, cache_dir=tmp_path)
    assert source.calls == 1
    assert first == second


def test_empty_history_gives_no_events(tmp_path):
    empty = pd.DataFrame(columns=["Close", "Dividends", "Stock Splits"])
    result = ca.get_corporate_actions("AAPL", source=FakeSource(hist=empty, earn=earnings([])), cache_dir=tmp_path)
    assert result["available"] is True
    assert result["events"] == []


def test_source_currency_wins(tmp_path):
    # Londra hisseleri Yahoo'da peni (GBp): temettü tutarı da peni.
    class Pence(FakeSource):
        def __call__(self, symbol):
            return {**super().__call__(symbol), "currency": "GBp"}
    result = ca.get_corporate_actions("AAPL", source=Pence(), cache_dir=tmp_path)
    assert result["currency"] == "GBp"


def test_implausible_dividend_is_flagged(tmp_path):
    # TUPRS.IS 2003 (gerçek Yahoo verisi): eski TL tutarı yeni TL fiyatıyla → verim %643.957.
    hist = history([("2003-04-10", 13.3, 0.0, 0.0), ("2003-04-11", 13.0, 8555.4, 0.0)])
    result = ca.get_corporate_actions("AAPL", source=FakeSource(hist=hist), cache_dir=tmp_path)
    [div] = by_type(result, "temettu")
    assert div["yield_pct"] is None and div["suspect"] is True


def test_record_without_dividend_yield_is_refreshed_at_once(tmp_path):  # G-1369
    """G-1244 öncesi kayıtta temettü verimi yok: bir gün beklenmez; kaynağa ulaşılamazsa olaylar yine görünür."""
    ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path)
    path = tmp_path / "AAPL.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    del old["dividend_yield"]
    path.write_text(json.dumps(old), encoding="utf-8")

    def down(symbol):
        raise OSError("ağ yok")
    assert ca.get_corporate_actions("AAPL", source=down, cache_dir=tmp_path) == old
    assert "dividend_yield" in ca.get_corporate_actions("AAPL", source=FakeSource(), cache_dir=tmp_path)
