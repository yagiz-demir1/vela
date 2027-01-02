"""G-1472: saatlik strateji testi. Günde bir karar veren strateji saatlik ve günlük motorda aynı sonucu vermeli; geleceğe
bakan kod yakalanmalı; saklanan dönem saatlikte açılmamalı. Kod gerçek kum havuzunda çalışır, ağa çıkılmaz."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data.store import write_prices
from vela.indicators.external_series import external_names_in
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
HOURS = pd.date_range("2022-01-01 04:00", "2023-06-30 23:00", freq="h", tz="UTC", name="date")
DAILY = ('@strateji(ad="Ortalama", yon="{side}")\ndef k(f, g, p):\n'
         '    ust = f.close > f.close.rolling(20).mean()\n    return ust, ~ust\n')
ONCE_A_DAY = ('@strateji(ad="Ortalama", yon="{side}")\ndef k(f, g, p):\n'
              '    kapanis = f.close[f.close.index.hour == 23]\n'
              '    ust = kapanis > kapanis.rolling(20).mean()\n'
              '    return ust.reindex(f.close.index, fill_value=False), (~ust).reindex(f.close.index, fill_value=False)\n')
FAST = ('@strateji(ad="Hızlı")\ndef k(f, g, p):\n    ust = f.close > g.sma(20)\n    return ust, ~ust\n')
PEEK = ('@strateji(ad="Bakan")\ndef k(f, g, p):\n    artar = f.close.shift(-1) > f.close\n    return artar, ~artar\n')


def hourly_candles():
    rng = np.random.default_rng(5)
    close = 20000 * np.exp(np.cumsum(rng.normal(0.00002, 0.006, len(HOURS))))
    opens = np.append(20000.0, close[:-1]) * np.exp(rng.normal(0, 0.0004, len(HOURS)))
    table = pd.DataFrame({"open": opens, "high": np.maximum(opens, close) * 1.001, "low": np.minimum(opens, close) * 0.999,
                          "close": close, "volume": 10.0}, index=HOURS)
    return table.drop(HOURS[5000:5007])  # borsa kapalıydı: 7 saat yok


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2023-04-01")
    hourly = hourly_candles()
    days = hourly.groupby(hourly.index.normalize()).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    write_prices("BTCUSDT", hourly, timeframe="1h", root=tmp_path / "d")
    app = create_app(source=lambda ticker, start, end: days.tz_localize(None), hourly_source=lambda symbol: hourly,
                     store_root=tmp_path / "d", results_db=tmp_path / "s.sqlite")
    return TestClient(app, base_url=BASE)


def run(client, code, timeframe="1h", **body):
    return client.post("/api/strategy/test", headers={"Origin": BASE}, json={
        "symbol": "BTCUSDT", "code": code, "timeframe": timeframe, "cost_bps": 12, **body})


@pytest.mark.parametrize("side", ["uzun", "kisa"])
@pytest.mark.parametrize("assumptions", [{}, {"cash": "rate", "borrow_bps": 300, "costs": "market"}])
@pytest.mark.parametrize("span", [{}, {"start": "2022-05-10", "end": "2022-12-20"}])
def test_one_decision_a_day_gives_the_daily_result(client, side, assumptions, span):
    hourly = run(client, ONCE_A_DAY.format(side=side), assumptions=assumptions, **span)
    daily = run(client, DAILY.format(side=side), "1d", assumptions={**assumptions, "execution": "next_open"}, **span)
    assert hourly.status_code == daily.status_code == 200, hourly.text + daily.text
    hourly, daily = hourly.json(), daily.json()
    for curve in ("equity", "benchmark_equity"):
        assert [p["time"] for p in hourly[curve]] == [p["time"] for p in daily[curve]]
        assert [p["value"] for p in hourly[curve]] == pytest.approx([p["value"] for p in daily[curve]], rel=1e-9)
    assert daily["metrics"]["trades"] > 3
    same = ("total_return", "annual_return", "sharpe", "sortino", "max_drawdown", "trades", "hit_rate", "avg_worst", "avg_best")
    assert [hourly["metrics"][key] for key in same] == pytest.approx([daily["metrics"][key] for key in same], rel=1e-6)
    # İşlem başına ödünç günlükte dünkü kapanıştaki, saatlikte gün başındaki büyüklükten: sermaye eğrisi yine aynı
    assert hourly["metrics"]["profit_factor"] == pytest.approx(daily["metrics"]["profit_factor"], rel=1e-4)
    assert hourly["without_best"]["total_return"] == pytest.approx(daily["without_best"]["total_return"], rel=1e-6)
    assert hourly["sharpe_test"] == pytest.approx(daily["sharpe_test"], rel=1e-6)
    for ours, theirs in zip(hourly["trades"], daily["trades"], strict=True):
        assert ours["giris_tarihi"] == f"{theirs['giris_tarihi']} 00:00"
        assert ours["net_getiri"] == pytest.approx(theirs["net_getiri"], abs=1e-4)
        assert ours["saat"] in (24 * theirs["gun"], 24 * theirs["gun"] + 23)  # sonda açık kalan işlem son saate kadar
    for ours, theirs in zip(hourly["regimes"]["rows"], daily["regimes"]["rows"], strict=True):
        assert (ours["days"], ours["in_market"]) == (theirs["days"], pytest.approx(theirs["in_market"]))


def test_hourly_trades_fill_at_the_next_open_and_pay_every_time(client):
    result = run(client, FAST).json()
    prices = hourly_candles().tz_localize(None)
    first = result["trades"][0]
    entry = pd.Timestamp(first["giris_tarihi"])
    assert first["giris_fiyati"] == pytest.approx(prices["open"][entry])
    assert entry >= pd.Timestamp("2022-01-02")  # ilk gün ölçünün başlangıcıdır
    assert result["assumptions"]["execution_label"] == "sonraki saatin açılışı"
    assert result["timeframe"] == "1h"
    free = run(client, FAST, cost_bps=0).json()["metrics"]
    paid = result["metrics"]
    turns = 2 * paid["trades"] - (result["trades"][-1]["cikis_tarihi"] is None)
    assert paid["trades"] > 100
    assert (1 + paid["total_return"]) / (1 + free["total_return"]) == pytest.approx((1 - 0.0012) ** turns, rel=1e-6)


def test_code_that_looks_one_hour_ahead_is_caught(client):
    assert run(client, PEEK).json()["lookahead"]
    assert run(client, FAST).json()["lookahead"] == []


def test_reserved_period_stays_closed(client):
    result = run(client, FAST, end="2023-06-30").json()
    assert result["equity"][-1]["time"] < pd.Timestamp("2023-04-01").timestamp()
    assert result["trades"][-1]["giris_tarihi"] < "2023-04-01"
    for body in ({"period": "final"}, {"cutoff": "2023-05-01"}):
        refused = run(client, FAST, **body)
        assert refused.status_code == 400 and "saklanan" in refused.json()["detail"]


@pytest.mark.parametrize("body, word", [
    ({"symbol": "AAPL"}, "kripto"),
    ({"risk": {"stop_pct": 5}}, "Risk"),
    ({"tax": {"tax_pct": 20}}, "Vergi"),
    ({"benchmark": "cash"}, "al-tut"),
    ({"assumptions": {"currency": "TRY"}}, "para birimi"),
    ({"code": FAST.replace('ad="Hızlı"', 'ad="H", zaman="gecelik"')}, "zaman"),
    ({"code": FAST.replace("~ust\n", "~ust, emir(stop=5)\n")}, "emir"),
    ({"code": FAST.replace("return ust, ~ust", "return spot(ust.astype(float))")}, "Katman"),
    ({"code": FAST.replace("g.sma(20)", "g.faiz_usd()")}, "faiz_usd"),
    ({"code": FAST.replace("g.sma(20)", "g.goreli_guc()")}, "goreli_guc"),
])
def test_unsupported_settings_are_refused_with_the_reason(client, body, word):
    refused = run(client, **{"code": FAST, **body})
    assert refused.status_code == 400 and word in refused.json()["detail"], refused.text


def test_daily_series_are_found_in_code_not_in_comments():
    assert external_names_in("x = g.faiz_usd() + goreli_guc()  # enflasyon_tr") == ["faiz_usd", "goreli_guc"]
    assert external_names_in("x = g.sma(20)") == []


def test_hourly_result_is_counted_and_stored_as_hourly(client):
    before = run(client, FAST).json()
    after = run(client, FAST).json()
    assert after["trials"] == before["trials"] + 1
    row = client.get(f"/api/history/{after['history_id']}").json()
    assert row["assumptions"]["execution_label"] == "sonraki saatin açılışı"
    assert row["assumptions"]["timeframe"] == "1h"  # ekran bununla günlük testlere göndermeyi kapatır


def test_hourly_record_names_both_packs_when_the_pack_changes_during_the_test(client, monkeypatch):  # G-2123
    from vela.data import pack_sync

    packs = iter(["2026-12-31 aaaaaaaa", "2027-01-04 bbbbbbbb"])
    monkeypatch.setattr(pack_sync, "data_version", lambda: next(packs))
    row = client.get(f"/api/history/{run(client, FAST).json()['history_id']}").json()
    assert row["data_version"] == "2026-12-31 aaaaaaaa → 2027-01-04 bbbbbbbb"


def test_decision_on_the_last_bar_is_not_a_trade_yet(client):
    """G-2291: son mumun kararı hiç uygulanmadı; aramadaki gibi işlem sayılmaz, listeye ve ortalamalara girmez."""
    waiting = 0
    close = hourly_candles()["close"]
    for day in pd.date_range("2022-12-01", "2022-12-20"):
        seen = close[close.index.normalize().tz_localize(None) <= day]
        above = (seen > seen.rolling(20).mean()).to_numpy()
        waiting += above[-1] and not above[-2]
        result = run(client, FAST, start="2022-11-20", end=f"{day:%Y-%m-%d}").json()
        assert result["metrics"]["trades"] == len(result["trades"])
        if above[-1] and not above[-2]:
            assert result["trades"][-1]["cikis_tarihi"] is not None
    assert waiting
