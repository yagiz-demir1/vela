"""G-1597: saatleri hizala. Olaydan sonraki ilk kapanış tepkidir, öngörü ondan sonra başlar."""

import json

import numpy as np
import pandas as pd
import pytest

from vela.causal import chain, clock, reverse, sectors, sharp, step, trials

SPX, NIKKEI, NDX, DAX, BIST = "close:^GSPC", "close:^N225", "close:^NDX", "close:^GDAXI", "close:XU100.IS"
SYMBOLS = pd.DataFrame([{"symbol": s, "exchange": e, "sector": "", "asset_class": a, "name": s} for s, e, a in (
    ("^GSPC", "NYSE", "endeks"), ("^N225", "TSE", "endeks"), ("^NDX", "NASDAQ", "endeks"), ("BZ=F", "ICE", "emtia"))])
FALL = {"column": SPX, "direction": "down", "quantile": 0.1}


def _panel(*, reaction=0.0, prediction=0.0, n=5200, seed=0):
    """S&P 500 ve Nikkei. `reaction`: Nikkei ertesi satırda S&P'yi izler (Tokyo'nun haberi ilk fiyatlaması).
    `prediction`: ondan bir sonraki satırda izler (gerçek öngörü). ^NDX ve BZ=F bağımsız."""
    rng = np.random.default_rng(seed)
    us, japan, tech, oil = (rng.normal(0, 0.01, n) for _ in range(4))
    japan[1:] += reaction * us[:-1]
    japan[2:] += prediction * us[:-2]
    days = pd.bdate_range("2004-01-01", periods=n)
    return pd.DataFrame({SPX: 100 * np.cumprod(1 + us), NIKKEI: 100 * np.cumprod(1 + japan),
                         NDX: 100 * np.cumprod(1 + tech), "close:BZ=F": 100 * np.cumprod(1 + oil)}, index=days)


def _spec(direction="down"):
    return {"cause": FALL, "steps": [{"column": NIKKEI, "direction": direction, "lag": [1, 1]},
                                     {"column": NDX, "direction": "down", "lag": [1, 1]}]}


# --- saat sırası ---

@pytest.mark.parametrize("cause,effect,wait,before", [
    (SPX, NIKKEI, 1, 0), (SPX, DAX, 1, 0), (SPX, BIST, 1, 0), (DAX, NIKKEI, 1, 0),  # hedef önce kapanır
    (NIKKEI, SPX, 0, 1), (NIKKEI, DAX, 0, 1), (DAX, SPX, 0, 1),  # hedef sonra kapanır
    (SPX, NDX, 0, 1), (sectors.PREFIX + "BIST/Enerji", BIST, 0, 1),  # aynı anda kapanır
    ("close:EURUSD=X", SPX, 1, 0), (SPX, "close:EURUSD=X", 0, 1),  # kur gece yarısı kapanır
    ("faiz:USD", SPX, 1, 1), ("issizlik:US", DAX, 1, 1),  # gün içindeki saat bilinmiyor: iki uç da temkinli
    ("olay:fed_faiz", DAX, 1, 0), ("olay:fed_faiz", SPX, 0, 1), ("olay:us_tufe", DAX, 0, 1), ("olay:us_tufe", NIKKEI, 1, 0),
    ("olay:tcmb_faiz", BIST, 0, 1), ("olay:boj_faiz", NIKKEI, 1, 1),
    ("jeopolitik:GPRD", NIKKEI, 1, 0), ("jeopolitik:GPRD", SPX, 0, 1),
])
def test_order_of_event_and_close_on_the_same_day(cause, effect, wait, before):
    assert clock.timing(cause, effect) == (wait, before)


def test_series_closing_at_the_same_moment_are_not_a_reaction():
    assert clock.together(SPX, NDX) and clock.together(DAX, "close:^FTSE") and clock.together(DAX, "close:^STOXX50E")
    assert not clock.together(SPX, NIKKEI) and not clock.together(NIKKEI, DAX) and not clock.together("faiz:USD", SPX)


# --- tepki ve öngörü ---

def test_tokyo_open_gap_is_a_reaction_and_not_a_prediction():
    """Planın bitme şartı: S&P 500 → Nikkei bağı "tepki" çıkar, "öngörü" çıkmaz."""
    panel = _panel(reaction=0.6)
    first = chain.run_chain(panel, _spec())["steps"][0]
    assert first["wait"] == 1 and first["lag"] == [1, 1]
    assert first["reaction"]["lift"] > 0.2 and first["reaction"]["p_value"] < 1e-6
    assert abs(first["lift"]) < 0.08 and first["p_value"] > 0.05
    single = step.run_step(panel, SPX, NIKKEI, outcome_direction="down")
    assert single["p_value"] > 0.05


def test_move_after_the_first_close_is_a_prediction():
    first = chain.run_chain(_panel(prediction=0.6), _spec())["steps"][0]
    assert first["lift"] > 0.2 and first["p_value"] < 0.01
    assert abs(first["reaction"]["lift"]) < 0.08


def test_same_exchange_keeps_its_window():
    panel = _panel()
    ndx = panel[NDX].pct_change().to_numpy().copy()
    ndx[1:] += 0.6 * panel[SPX].pct_change().fillna(0).to_numpy()[:-1]
    panel[NDX] = 100 * np.cumprod(1 + np.nan_to_num(ndx))
    result = step.run_step(panel, SPX, NDX, outcome_direction="down")
    assert result["lift"] > 0.2 and result["p_value"] < 0.01


def test_reaction_starts_at_the_last_close_before_the_event():
    days = pd.bdate_range("2024-01-01", periods=6)
    panel = pd.DataFrame({NIKKEI: [100, 101, 99, 105, 104, 110.0]}, index=days)
    after_close = step.reaction(panel, NIKKEI, clock.Timing(1, 0), direction="up")  # D → D+1
    same_day = step.reaction(panel, NIKKEI, clock.Timing(0, 1), direction="up")  # D−1 → D
    unknown = step.reaction(panel, NIKKEI, clock.Timing(1, 1), direction="up")  # D−1 → D+1
    assert after_close.tolist()[:5] == [1, 0, 1, 0, 1]
    assert same_day.tolist()[1:] == [1, 0, 1, 0, 1]
    assert unknown.tolist()[1:5] == [0, 1, 1, 1]


def test_window_starting_on_a_holiday_has_no_answer():
    """Tokyo olaydan sonraki gün kapalıysa eldeki son kapanış olaydan öncedir: pencere tepkiyi de içerirdi."""
    days = pd.bdate_range("2024-01-01", periods=6)
    panel = pd.DataFrame({NIKKEI: [100, np.nan, 90, 91, 92, 93.0]}, index=days)
    out = step.outcome(panel, NIKKEI, lag=(2, 2), direction="down")  # 1. satır tatil: D=0 için pencere 1 → 2
    assert np.isnan(out.iloc[0]) and out.iloc[1] == 0


def test_measured_windows_never_start_before_the_event_is_known():
    """Olaydan sonraki ilk kapanışa kadarki fiyatlar değişince öngörü sonucu değişmez."""
    panel = _panel(seed=3)
    wait = clock.timing(SPX, NIKKEI).wait
    day = 3000
    changed = panel.copy()
    changed.iloc[:day + wait, changed.columns.get_loc(NIKKEI)] *= 0.5  # olay günü ve öncesi
    lag = tuple(clock.shifted((1, 1), wait))
    before = step.outcome(panel, NIKKEI, lag=lag, direction="down").iloc[day]
    assert before == step.outcome(changed, NIKKEI, lag=lag, direction="down").iloc[day]


# --- arama ve kayıt ---

def test_reverse_search_lists_the_reaction_apart_from_its_verdicts(tmp_path):
    def run(name, **links):
        return reverse.run(_panel(**links), NIKKEI, SYMBOLS, trials.Register(tmp_path / name), lags=[(1, 1)])

    told = run("a.jsonl", reaction=0.6)
    causes = {(r["cause"]["column"], r["target_direction"]) for r in told["reactions"]["rows"]}
    assert (SPX, "down") in causes or (SPX, "up") in causes
    assert all(r["verdict"] == "tepki" for r in told["reactions"]["rows"])
    assert not [r for r in told["causes"] if r["verdict"] == "destekleniyor" and r["cause"]["column"] == SPX]
    ahead = run("b.jsonl", prediction=0.6)
    assert [r for r in ahead["causes"] if r["verdict"] == "destekleniyor" and r["cause"]["column"] == SPX]
    assert not [r for r in ahead["reactions"]["rows"] if r["cause"]["column"] == SPX]


def test_old_support_measured_with_the_old_clock_reads_as_unclear(tmp_path):
    register = trials.Register(tmp_path / "d.jsonl")
    trials.evaluate(_panel(prediction=0.9), _spec(), register=register)
    record = register.all()[0]
    assert record["clock"] == clock.VERSION

    def now(row):
        register.path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        return trials.fdr_table(register)[0]["verdict_now"]

    old = {k: v for k, v in record.items() if k != "clock"} | {"verdict": "destekleniyor", "p_discovery": 1e-9}
    assert now(old) == "belirsiz"
    assert now({**old, "clock": clock.VERSION}) == "destekleniyor"
    same = {"cause": FALL, "steps": [{"column": NDX, "direction": "down", "lag": [1, 1]}] * 2}
    assert now({**old, "spec": same}) == "destekleniyor"  # saat kuralı bu zinciri değiştirmiyor


def test_news_window_still_ends_at_the_real_close():
    assert clock.close_utc(NIKKEI, "2024-07-17") < clock.close_utc(DAX, "2024-07-17") < clock.close_utc(SPX, "2024-07-17")
    assert not hasattr(sharp, "_close_utc")
