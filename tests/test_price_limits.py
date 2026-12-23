"""Tavan/taban kuralı (G-169, Yağız 11.12): BIST hissesinde kilitli günde alım ya da satım yapılamaz.

- Kapanışta işlemde: kapanış %9,5 ve üstü yükselmiş ve günün en yükseğindeyse (tavan) alım, %9,5 ve üstü düşmüş ve
  günün en düşüğündeyse (taban) satım o gün olmaz; pozisyon önceki hâlinde kalır, ertesi gün hedefe gidilir.
- Ertesi gün açılışında işlemde: o açılışın tavanda/tabanda olmasına bakılır.
- Sadece BIST hisselerinde; endeks, ABD hissesi, emtia etkilenmez. Sunucu varsayılanı eski davranış ("none").
Ağa çıkılmaz.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.engine.market_rules import block_locked_trades, has_price_limits, locked_days, restrict_price_limits
from vela.metrics import equity_metrics
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.ui import watchlists
from vela.web.app import create_app
from vela.web.assumptions import Assumptions, describe_for_model

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")
# Sert yükselişin ertesi gün de sürdüğünü varsayan strateji: %9'dan fazla yükselen günün kapanışında alır.
CHASE = ('@strateji(ad="Sert yükseliş takibi", parametreler={"esik": 1.09})\ndef t(f, g, p):\n'
         '    return f.close > f.close.shift(1) * p.esik, f.close < f.close.shift(1)\n')


def days(n):
    return pd.bdate_range("2021-01-01", periods=n)  # G-1102: günlük sınırın %10 olduğu yıllar (13.03.2020 sonrası)


def candles(rows):
    """rows: (open, high, low, close)."""
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=days(len(rows)), dtype=float)
    return frame.assign(volume=1000.0)


# --- Saf kurallar --------------------------------------------------------------------------------------------

def test_locked_close_days():
    prices = candles([
        (100, 101, 99, 100),
        (101, 110, 100, 110),     # +%10, kapanış en yüksekte: tavan
        (110, 121, 110, 120.5),   # +%9,5 ama kapanış en yüksekte değil: kilitli değil
        (120, 121, 108.4, 108.4),  # −%10, kapanış en düşükte: taban
        (108, 114, 107, 113.5),   # +%4,7: kilitli değil
    ])
    up, down = locked_days(prices, "close")
    assert up.tolist() == [False, True, False, False, False]
    assert down.tolist() == [False, False, False, True, False]


def test_locked_next_open_looks_at_next_days_open():
    prices = candles([
        (100, 101, 99, 100),
        (100, 101, 99, 100),
        (110, 110, 105, 106),   # açılış +%10 ve günün en yükseği: tavanda açıldı
        (95.4, 100, 95.4, 99),  # açılış −%10 ve günün en düşüğü: tabanda açıldı
        (99, 100, 98, 99),
    ])
    up, down = locked_days(prices, "next_open")
    # 1. günün sinyali 2. günün açılışında işlem görür: o açılış tavanda
    assert up.tolist() == [False, True, False, False, False]
    assert down.tolist() == [False, False, True, False, False]


def test_block_locked_trades_delays_to_next_day():
    index = days(6)
    target = pd.Series([0, 1, 1, 0, 0, 1], index=index, dtype=float)
    up = pd.Series([False, True, False, False, False, True], index=index)
    down = pd.Series([False, False, False, True, False, False], index=index)
    done, blocked = block_locked_trades(target, up, down)
    assert done.tolist() == [0, 0, 1, 1, 0, 0]  # alım 1 gün, satım 1 gün gecikti; son alım hiç olmadı
    assert blocked == 3
    # Kilitli gün yönle eşleşmiyorsa işlem olur: tavanda satış, tabanda alım serbest
    free, none = block_locked_trades(pd.Series([1, 0], index=days(2), dtype=float),
                                     pd.Series([True, True], index=days(2)), pd.Series([True, False], index=days(2)))
    assert free.tolist() == [0, 0] and none == 1  # 0. gün alım tavanda engellendi; 1. gün hedef zaten 0


def test_only_bist_stocks_have_limits():
    assert has_price_limits("GARAN.IS")
    assert not has_price_limits("XU100.IS")  # endeks
    assert not has_price_limits("AAPL")
    assert not has_price_limits("GC=F")
    assert not has_price_limits("YOK.XX")


def test_restrict_price_limits_note_and_markets():
    prices = candles([(100, 101, 99, 100), (101, 110, 100, 110), (110, 112, 109, 111), (111, 112, 110, 111)])
    target = pd.Series([0, 1, 1, 1], index=prices.index, dtype=float)
    limited, note = restrict_price_limits(target, prices, "GARAN.IS")
    assert limited.tolist() == [0, 0, 1, 1]
    assert "tavan" in note and "1 gün" in note
    same, none = restrict_price_limits(target, prices, "AAPL")
    assert same.equals(target) and none is None


def test_server_default_is_old_behaviour():
    assert Assumptions().limits == "none"
    assert "Tavan/taban" in describe_for_model(Assumptions(limits="market"), 10)
    assert "Tavan/taban" not in describe_for_model(Assumptions(), 10)


# --- Web ------------------------------------------------------------------------------------------------------

def frame(ticker: str) -> pd.DataFrame:
    """Rastgele yürüyüş + her 60 günde bir tavan kapanışı (+%10, kapanış = en yüksek)."""
    rng = np.random.default_rng(sum(map(ord, ticker)))
    steps = rng.normal(0.0002, 0.01, len(INDEX))
    steps[60::60] = np.log(1.10)
    close = 100 * np.exp(np.cumsum(steps))
    open_ = close / np.exp(steps) * (1 + rng.normal(0, 0.002, len(INDEX)))
    high = np.maximum(open_, close) * 1.004
    low = np.minimum(open_, close) * 0.996
    high[60::60] = close[60::60]
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": 1000.0}, index=INDEX)


def source(ticker, start, end):
    return frame(ticker)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")  # bütün veri geliştirme dönemi
    # Toplu testler hazır BIST30 listesi (45 sembol indirme) yerine dört hisselik listeyle çalışır: ölçülen kural aynı (G-1120).
    watchlists.save_watchlist("Dörtlü", ["GARAN.IS", "ASELS.IS", "AKBNK.IS", "THYAO.IS"])

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=source, store_root=tmp_path / "depo", results_db=tmp_path / "sonuc.sqlite",
                     research_runner=runner)
    return TestClient(app, base_url=BASE)


def single(client, symbol, code, **assumptions):
    body = {"symbol": symbol, "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme",
            "assumptions": assumptions}
    response = client.post("/api/strategy/test", json=body, headers=OWN)
    assert response.status_code == 200, response.text
    return response.json()


def expected_sharpe(symbol, limited):
    prices = frame(symbol)
    positions = compile_strategy(CHASE).positions(prices)
    if limited:
        up, down = locked_days(prices, "close")
        positions, _ = block_locked_trades(positions, up, down)
    return equity_metrics(run_backtest(prices["close"], positions, cost_bps=10)["equity"])["sharpe"]


def test_single_test_applies_limits_on_bist(client):
    plain = single(client, "GARAN.IS", CHASE)
    limited = single(client, "GARAN.IS", CHASE, limits="market")
    assert plain["metrics"]["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", False))
    assert limited["metrics"]["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", True))
    assert limited["metrics"]["sharpe"] != pytest.approx(plain["metrics"]["sharpe"])
    assert any("tavan" in note for note in limited["notes"])
    assert not any("tavan" in note for note in plain["notes"])


def test_single_test_ignores_limits_elsewhere(client):
    plain = single(client, "AAPL", CHASE)
    limited = single(client, "AAPL", CHASE, limits="market")
    assert limited["metrics"]["sharpe"] == pytest.approx(plain["metrics"]["sharpe"])
    assert not any("tavan" in note for note in limited["notes"])


def test_batch_rows_and_portfolio_summary_apply_limits(client):
    def batch(**assumptions):
        body = {"code": CHASE, "universe": "Dörtlü", "cost_bps": 10, "assumptions": assumptions}
        response = client.post("/api/strategy/batch", json=body, headers=OWN)
        assert response.status_code == 200, response.text
        return response.json()

    result = batch(limits="market")
    row = next(row for row in result["rows"] if row["symbol"] == "GARAN.IS")
    assert row["sharpe"] == pytest.approx(expected_sharpe("GARAN.IS", True))
    assert any("Tavan/taban" in note for note in result["notes"])
    assert result["summary"]["portfolio"]["total_return"] != pytest.approx(batch()["summary"]["portfolio"]["total_return"])


def test_next_close_and_missing_open():
    prices = candles([
        (100, 101, 99, 100),
        (0, 101, 0, 100),        # eksik açılış (eski BIST): açılışta kilit sayılmaz
        (100, 110, 100, 110),   # kapanış tavanda
        (110, 111, 109, 110),
    ])
    up, down = locked_days(prices, "next_open")
    assert not up.any() and not down.any()
    # portföy hesabı "ertesi gün açılışı"nda ertesi kapanıştan dolar: 1. günün sinyali 2. günün kapanışında
    up, down = locked_days(prices, "next_close")
    assert up.tolist() == [False, True, False, False] and not down.any()


def test_portfolio_flag_uses_next_close():
    from vela.web.assumptions import limited_positions
    prices = candles([(100, 101, 99, 100), (100, 101, 99, 100), (100, 110, 100, 110), (110, 111, 109, 110)])
    target = pd.Series([0, 1, 1, 1], index=prices.index, dtype=float)
    rules = Assumptions(limits="market", execution="next_open")
    lagged, note = limited_positions(target, prices, "GARAN.IS", rules, portfolio=True)
    assert lagged.tolist() == [0, 0, 1, 1] and note
    opened, none = limited_positions(target, prices, "GARAN.IS", rules)  # 2. günün açılışı tavanda değil
    assert opened.equals(target) and none is None


def test_unlisted_bist_stock_still_has_limits():
    assert has_price_limits("YENIHISSE.IS")
    assert not has_price_limits("XUYENI.IS")


# --- G-1102: sınır tarihe göre (30.11.2015'e kadar seans başına %10, 12.03.2020'ye kadar günlük %20, sonra %10) ---

def limit_day(day: str, move: float, execution: str = "close") -> tuple[bool, bool]:
    """Önceki gün 100; `day` günü `move` kadar oynayıp en yükseğinde (ya da en düşüğünde) kapanıyor ve öyle açılıyor.
    Döner: o günün (ya da "next_…"te bir önceki sinyal gününün) alım ve satım kilidi."""
    index = pd.DatetimeIndex([pd.Timestamp(day) - pd.offsets.BDay(1), pd.Timestamp(day)])
    price = 100 * (1 + move)
    prices = pd.DataFrame({"open": [100, price], "high": [101, max(price, 100)], "low": [99, min(price, 100)],
                           "close": [100, price], "volume": 1000.0}, index=index)
    up, down = locked_days(prices, execution)
    row = 0 if execution.startswith("next") else 1
    return bool(up.iloc[row]), bool(down.iloc[row])


def test_ten_percent_move_is_not_a_lock_while_the_daily_limit_was_twenty_percent():
    assert limit_day("2015-11-30", 0.10) == (False, False)  # günlük %20'nin ilk günü
    assert limit_day("2018-06-01", 0.10) == (False, False)
    assert limit_day("2020-03-12", -0.10) == (False, False)  # %20'nin son günü
    assert limit_day("2020-03-13", 0.10) == (True, False)  # %10'un ilk günü (duyuru 2020/20)
    assert limit_day("2020-03-13", -0.10) == (False, True)
    assert limit_day("2026-12-01", 0.10) == (True, False)


def test_twenty_percent_move_is_a_lock_in_the_twenty_percent_years():
    assert limit_day("2018-06-01", 0.20) == (True, False)
    assert limit_day("2018-06-01", -0.20) == (False, True)
    assert limit_day("2018-06-01", 0.185) == (False, False)  # eşik %19


def test_before_single_session_the_old_ten_percent_approximation_stays():
    # 27.11.2015'e kadar sınır seans başına %10'du (baz: önceki seansın ortalaması); günlük veriden tam bilinemez.
    assert limit_day("2015-11-27", 0.10) == (True, False)
    assert limit_day("2010-05-03", -0.10) == (False, True)


def test_next_day_fills_use_the_limit_of_the_trading_day():
    # Sinyal 12.03.2020'de (%20 günü), işlem 13.03.2020'de (%10 günü): o günün sınırı geçerli.
    assert limit_day("2020-03-13", 0.10, "next_open") == (True, False)
    assert limit_day("2020-03-13", 0.10, "next_close") == (True, False)
    assert limit_day("2020-03-12", 0.10, "next_open") == (False, False)
