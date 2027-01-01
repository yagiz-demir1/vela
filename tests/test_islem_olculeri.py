"""G-1420: Sortino, kâr faktörü ve işlem içindeki en kötü / en iyi nokta; beklenen değerler elle hesaplandı."""

import math

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.engine.backtest import run_backtest
from vela.metrics import sortino
from vela.metrics.trades import net_trade_returns, profit_factor
from vela.research.evaluate import evaluate_candidate
from vela.ui.workshop import add_excursions, next_open_fill, trade_list
from vela.web.app import create_app

DAYS = pd.bdate_range("2024-01-01", periods=6)
FRAME = pd.DataFrame({"open": [100, 101, 104, 96, 111, 119.0], "high": [150, 108, 106, 112, 125, 140.0],
                      "low": [50, 99, 90, 94, 109, 80.0], "close": [100, 105, 95, 110, 120, 118.0], "volume": 1e6}, index=DAYS)


def series(values):
    return pd.Series(values, index=DAYS[:len(values)], dtype=float)


def test_sortino_counts_only_the_downside_over_all_days():
    equity = series([1.0, 1.02, 1.02 * 0.99, 1.02 * 0.99 * 1.03, 1.02 * 0.99 * 1.03 * 0.97])  # +%2, -%1, +%3, -%3
    downside = math.sqrt((0.01**2 + 0.03**2) / 4)  # payda bütün günler, sadece zararlı günler değil
    assert sortino(equity) == pytest.approx((0.01 / 4) / downside * math.sqrt(252))


def test_sortino_measures_against_the_cash_return_of_the_same_day():
    equity = series([1.0, 1.02, 1.02 * 1.001])
    cash = series([0.5, 0.01, 0.002])  # ilk günün getirisi yok: 0.5 kullanılmaz
    assert sortino(equity, cash) == pytest.approx((0.01 - 0.001) / 2 / math.sqrt(0.001**2 / 2) * math.sqrt(252))


def test_sortino_is_undefined_after_the_account_was_nearly_wiped_out():
    """G-1753: 1 → 0,005 → 0,3 giden hesapta tek günlük +%5.900 oranı şişirir; toplam kayıp %70'tir."""
    assert math.isnan(sortino(series([1.0, 1.02, 0.005, 0.3, 0.31, 0.3])))
    assert math.isnan(sortino(series([1.0, 1.02, 0.005, 0.3, 0.31, 0.3]), series([0.0, 0.0001, 0.0001, 0.0001, 0.0001, 0.0001])))
    assert sortino(series([1.0, 1.02, 0.02, 0.3, 0.31, 0.3])) > 0  # %98 kayıp: tanımlı


def test_sortino_stays_for_an_account_that_melts_slowly():
    """G-1753: masrafla %99'dan fazla eriyen hesapta sıçrama yoktur; eksi oran anlamlıdır ve görünür."""
    melting = [0.5 ** day * (1.1 if day % 2 else 1.0) for day in range(12)]
    assert min(melting) < 0.001 and sortino(pd.Series(melting, index=pd.bdate_range("2024-01-01", periods=12))) < 0


def test_sortino_is_undefined_without_a_losing_day_or_only_in_cash():
    assert math.isnan(sortino(series([1.0, 1.01, 1.02])))
    assert math.isnan(sortino(series([1.0])))
    cash = series([0.0, 0.0001, 0.0002, 0.0003])
    assert math.isnan(sortino((1 + cash).cumprod(), cash))  # fark sadece yuvarlama gürültüsü


def test_profit_factor_divides_total_gain_by_total_loss():
    assert profit_factor([0.10, -0.05, 0.02, -0.01, 0.0]) == pytest.approx(0.12 / 0.06)
    assert profit_factor([-0.05]) == 0.0
    assert profit_factor([0.10]) is None and profit_factor([]) is None  # zarar yok: oran tanımsız


def test_net_trade_returns_include_size_and_cost():
    close = series([100, 110, 110, 110, 88, 88])
    positions = series([0.5, 0, 0, -1, 0, 0])  # yarım alım %10 yükselişte (satılan pay %52,4: G-2249); açığa satış %20 düşüşte
    gross = net_trade_returns(close.to_frame("a"), positions.to_frame("a"))
    assert gross == pytest.approx([0.05, 0.20])
    net = net_trade_returns(close.to_frame("a"), positions.to_frame("a"), cost_rate=0.001)
    assert net == pytest.approx([1.05 * (1 - 0.0005) * (1 - 0.001 * 0.55 / 1.05) - 1, 1.2 * (1 - 0.001) * (1 - 0.001 * 0.8 / 1.2) - 1], abs=2e-6)


@pytest.mark.parametrize("seed", range(4))
def test_net_trade_returns_multiply_to_the_engine_result(seed):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2020-01-01", periods=300)
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 300))), index=days)
    positions = pd.Series(np.repeat(rng.integers(-1, 2, 60), 5).astype(float), index=days)
    equity = run_backtest(close, positions, cost_bps=10)["equity"]
    net = net_trade_returns(close.to_frame("a"), positions.to_frame("a"), cost_rate=0.001)
    assert len(net) == len(trade_list(close.to_frame("close"), positions))
    assert np.prod(1 + net) == pytest.approx(equity.iloc[-1], rel=1e-4)


def excursions(positions, execution="close"):
    rows = add_excursions(trade_list(FRAME, positions, execution), FRAME, positions, execution)
    return rows[["en_kotu", "en_iyi"]].to_numpy().tolist()


def test_worst_and_best_point_start_after_a_close_entry():
    # 1. günün kapanışında (105) alım, 4. günün kapanışında satış: giriş gününün 99 ve 108'i sayılmaz
    assert excursions(series([0, 1, 1, 1, 0, 0])) == [pytest.approx([90 / 105 - 1, 125 / 105 - 1])]


def test_short_trade_is_worst_at_the_high():
    assert excursions(series([0, -1, -1, 0, 0, 0])) == [pytest.approx([1 - 112 / 105, 1 - 90 / 105])]


def test_next_open_includes_the_entry_day_but_not_the_exit_day():
    # sinyal 0. gün, alım 1. günün açılışında (101); çıkış sinyali 2. gün, satış 3. günün açılışında (96)
    assert excursions(series([1, 1, 0, 0, 0, 0]), "next_open") == [pytest.approx([90 / 101 - 1, 108 / 101 - 1])]


def test_exit_price_counts_when_it_is_the_extreme():
    assert excursions(series([1, 0, 0, 0, 0, 0]), "next_open") == [pytest.approx([99 / 101 - 1, 108 / 101 - 1])]
    gap = FRAME.copy()
    gap.loc[DAYS[2], ["open", "low"]] = 80.0
    positions = series([1, 0, 0, 0, 0, 0])
    row = add_excursions(trade_list(gap, positions, "next_open"), gap, positions, "next_open").iloc[0]
    assert row.en_kotu == pytest.approx(80 / 101 - 1) == row.getiri  # açılıştaki boşlukta satıldı


def test_open_trade_runs_to_the_last_day_and_unfilled_signal_is_zero():
    assert excursions(series([0, 0, 0, 1, 1, 1])) == [pytest.approx([80 / 110 - 1, 140 / 110 - 1])]
    assert excursions(series([0, 0, 0, 0, 0, 1])) == [[0, 0]]
    assert excursions(series([0, 0, 0, 0, 0, 1]), "next_open") == [[0, 0]]
    assert excursions(series([0, 0, 0, 0, 1, 1]), "next_open") == [pytest.approx([80 / 119 - 1, 140 / 119 - 1])]


def test_missing_high_or_low_is_skipped():
    frame = FRAME.copy()
    frame.loc[DAYS[2], "low"] = 0.0
    frame.loc[DAYS[4], "high"] = np.nan
    positions = series([0, 1, 1, 1, 0, 0])
    row = add_excursions(trade_list(frame, positions), frame, positions, "close").iloc[0]
    assert (row.en_kotu, row.en_iyi) == pytest.approx((94 / 105 - 1, 120 / 105 - 1))  # en iyi: çıkış fiyatı


def test_no_trades_keeps_the_columns():
    rows = add_excursions(trade_list(FRAME, series([0] * 6)), FRAME, series([0] * 6), "close")
    assert rows.empty and {"en_kotu", "en_iyi"} <= set(rows.columns)


# --- sayfanın kullandığı yol ---------------------------------------------------------------------------------

@pytest.fixture
def post(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    app = create_app(source=lambda ticker, start, end: FRAME, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")

    def run(decorator, entry, leave, **fields):
        code = (f"@strateji('t'{decorator})\ndef s(f, g, p):\n    d = pd.Series(range(len(f.open)), index=f.open.index)\n"
                f"    return {entry}{leave and ', ' + leave}\n")
        answer = client.post("/api/strategy/test", headers={"Origin": "http://127.0.0.1:8000"},
                             json={"code": code, "symbol": "AAPL", "cost_bps": 10, **fields})
        assert answer.status_code == 200, answer.text
        return answer.json(), client
    return run


def test_page_result_has_the_measures_and_the_history_keeps_them(post):
    body, client = post("", "(d == 0) | (d == 3)", "(d == 2) | (d == 4)")
    assert [row["en_kotu"] for row in body["trades"]] == pytest.approx([90 / 100 - 1, 109 / 110 - 1])
    assert [row["en_iyi"] for row in body["trades"]] == pytest.approx([108 / 100 - 1, 125 / 110 - 1])
    net = [row["net_getiri"] for row in body["trades"]]
    assert net == pytest.approx([0.95 * 0.999**2 - 1, 120 / 110 * 0.999**2 - 1], abs=2e-6)
    assert body["metrics"]["profit_factor"] == pytest.approx(net[1] / -net[0])
    assert body["metrics"]["sortino"] is not None and body["benchmark"]["sortino"] is not None
    kept = client.get(f"/api/history/{body['history_id']}").json()
    for key in ("sortino", "profit_factor"):
        assert kept["metrics"][key] == body["metrics"][key]
    assert kept["benchmark"]["sortino"] == body["benchmark"]["sortino"]


def test_day_trade_uses_only_that_day(post):
    body, _ = post(", zaman='gun_ici'", "d == 2", "")
    row = body["trades"][0]
    assert (row["en_kotu"], row["en_iyi"]) == pytest.approx((90 / 104 - 1, 106 / 104 - 1))


def test_overnight_trade_sees_no_intraday_range(post):
    body, _ = post(", zaman='gecelik'", "d == 2", "")
    row = body["trades"][0]
    assert (row["en_kotu"], row["en_iyi"]) == pytest.approx((0, 96 / 95 - 1))


def test_layered_trade_is_measured_in_money(post, tmp_path, monkeypatch):
    zero_rates(tmp_path / "faiz", monkeypatch)
    body, _ = post("", "vadeli(2.0 * ((d >= 0) & (d < 2)))", "")
    row = body["trades"][0]  # kapanışlar 100 → 105 → 95, iki kat kaldıraç; gün içi uçlar (50, 150) görülmez
    assert row["en_iyi"] == pytest.approx(0.10, abs=0.005) and row["en_kotu"] == pytest.approx(-0.10, abs=0.01)
    assert row["en_kotu"] <= row["getiri"] == row["net_getiri"] and body["metrics"]["profit_factor"] == 0.0


@pytest.mark.parametrize("decorator, execution", [("", "close"), ("", "next_open"), (", zaman='acilis'", "close"),
                                                  (", zaman='gun_ici'", "close"), (", zaman='gecelik'", "close")])
def test_net_returns_of_the_list_multiply_to_the_result(post, decorator, execution):
    leave = "" if "gun_ici" in decorator or "gecelik" in decorator else "d % 2 == 0"
    body, _ = post(decorator, "d % 2 == 1", leave, assumptions={"execution": execution, "cash": "none"})
    assert len(body["trades"]) >= 2
    assert np.prod([1 + row["net_getiri"] for row in body["trades"]]) == pytest.approx(1 + body["metrics"]["total_return"], rel=1e-4)
    for row in body["trades"]:
        assert row["en_kotu"] - 1e-12 <= row["getiri"] <= row["en_iyi"] + 1e-12


def test_workshop_candidate_has_the_measures():
    rng = np.random.default_rng(1)
    days = pd.bdate_range("2015-01-01", periods=1200)
    frames, positions = {}, {}
    for name in ("A", "B"):
        close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0002, 0.015, 1200))), index=days)
        frames[name] = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
        positions[name] = pd.Series(np.repeat(rng.integers(0, 2, 60), 20).astype(float), index=days)
    result = evaluate_candidate(frames, positions, 10.0)
    assert result["metrics"]["profit_factor"] > 0
    assert np.isfinite([result["metrics"]["sortino"], result["benchmark"]["sortino"]]).all()


def long_frame(ticker, start, end):
    """400 gün; hacmi günden güne çok değişen hisse (kayma maliyeti her gün farklı) ve değer kaybeden euro."""
    days = pd.bdate_range("2018-01-01", periods=400)
    rng = np.random.default_rng(5)
    close = np.linspace(1.2, 0.9, 400) if ticker == "EURUSD=X" else 100 * np.exp(np.cumsum(rng.normal(0, 0.02, 400)))
    return pd.DataFrame({"open": close * 1.001, "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": 10 ** rng.uniform(1, 6, 400)}, index=days)


def zero_rates(folder, monkeypatch):
    """Vadeli faiz dosyası olmadan ölçülmez (G-1512); burada faiz %0'dır."""
    folder.mkdir()
    for currency in ("USD", "EUR"):
        (folder / f"{currency}.csv").write_text("date,annual_pct\n2000-01-01,0\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(folder))


@pytest.fixture
def long_post(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    zero_rates(tmp_path / "faiz", monkeypatch)
    app = create_app(source=long_frame, store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite")
    client = TestClient(app, base_url="http://127.0.0.1:8000")

    def run(answer, **fields):
        code = f"@strateji('t')\ndef s(f, g, p):\n    d = pd.Series(range(len(f.close)), index=f.close.index)\n    return {answer}\n"
        result = client.post("/api/strategy/test", headers={"Origin": "http://127.0.0.1:8000"}, json={"code": code, **fields})
        assert result.status_code == 200, result.text
        return result.json(), client
    return run


@pytest.mark.parametrize("execution", ["close", "next_open"])
def test_daily_cost_is_the_one_of_the_day_the_trade_fills(long_post, execution):
    body, _ = long_post("d % 7 == 1, d % 7 == 4", symbol="AAPL", assumptions={"costs": "liquidity", "execution": execution})
    product = np.prod([1 + row["net_getiri"] for row in body["trades"]])
    assert product == pytest.approx(1 + body["metrics"]["total_return"], rel=2e-3)


def test_deposit_benchmark_has_no_sortino(long_post, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_FAIZ_DIR", str(tmp_path))
    (tmp_path / "EUR.csv").write_text("date,annual_pct\n2014-06-11,-0.40\n", encoding="utf-8")
    body, _ = long_post("d % 7 == 1, d % 7 == 4", symbol="SAP.DE", benchmark="cash")  # euro faizi o yıllarda eksiydi: her gün kayıp
    assert body["benchmark_label"].startswith("Mevduat") and body["benchmark"]["total_return"] < 0
    assert body["benchmark"]["sortino"] is None and body["benchmark"]["sharpe"] == 0


def test_layered_trades_in_another_currency_say_they_are_local(long_post):
    text = "kâr faktörü varlığın kendi para biriminde"
    abroad, client = long_post("vadeli(1.0 * (d % 7 < 4))", symbol="SAP.DE", assumptions={"currency": "USD"})
    assert any(text in note for note in abroad["notes"])
    assert not any(text in note for note in long_post("vadeli(1.0 * (d % 7 < 4))", symbol="SAP.DE")[0]["notes"])
    assert client.get(f"/api/history/{abroad['history_id']}").json()["metrics"]["hit_rate"] == abroad["metrics"]["hit_rate"]
