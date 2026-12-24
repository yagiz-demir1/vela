"""G-097: Araştırma ajanı çekirdeği: aday değerlendirme, kayıt ve araştırma döngüsü (dil modeli yok, sahte model).

Hesap testlerinde strateji aynı süreçte çalıştırılır (`in_process`, hızlı); ayrı süreç `run_strategy_code_many`'nin
kendi testlerinde ölçülür.
"""

import itertools
import threading

import numpy as np
import pandas as pd
import pytest

from vela.engine.portfolio import align_closes, equal_weight, run_portfolio
from vela.research import evaluate, store
from vela.research.evaluate import evaluate_candidate
from vela.research.session import final_test, run_session, session_summary
from vela.research.store import create_session, get_session, list_candidates
from vela.results.db import count_trials
from vela.validation.luck import ALPHA
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.strategies.sandbox import run_strategy_code_many

ALWAYS = '''
@strateji(ad="Hep içeride")
def hep(f, g, p):
    return f.close > 0, f.close < 0
'''
NEVER = '''
@strateji(ad="Hiç girmez")
def hic(f, g, p):
    return f.close < 0, f.close < 0
'''
MA = '''
@strateji(ad="Ortalama üstü", parametreler={"pencere": 20})
def ortalama(f, g, p):
    ort = g.sma(p.pencere)
    return f.close > ort, f.close < ort
'''
FUTURE = '''
@strateji(ad="Yarını bilen")
def yarin(f, g, p):
    yarin = f.close.shift(-1)
    return yarin > f.close, yarin < f.close
'''
BROKEN = "@strateji(ad='Bozuk')\ndef bozuk(f, g, p:\n    return 1\n"


def frame(seed, start="2016-01-01", years=6):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, f"{int(start[:4]) + years}-01-01", inclusive="left", name="date")
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(index)))), index=index)
    return pd.DataFrame({"open": close, "high": close * 1.005, "low": close * 0.995, "close": close,
                         "volume": 1000.0})


@pytest.fixture
def frames():
    return {"AAA": frame(1), "BBB": frame(2), "CCC": frame(3, start="2017-01-01", years=5)}  # CCC sonra başlar


def in_process(code, frames, params=None, timeout=None, memory_mb=1024, lookahead_symbols=2):
    """run_strategy_code_many ile aynı sonuç, aynı süreçte (testlerde hızlı)."""
    strategy = compile_strategy(code)
    params = params or {}
    positions = {symbol: strategy.positions(df, **params) for symbol, df in frames.items()}
    lookahead = {symbol: lookahead_dates(strategy, frames[symbol], **params)
                 for symbol in list(frames)[:lookahead_symbols]}
    return {"name": strategy.name, "params": {**strategy.params, **params}, "direction": strategy.direction,
            "positions": positions, "errors": {}, "lookahead": lookahead}


def positions_of(code, frames):
    return in_process(code, frames)["positions"]


# --- Ayrı süreçte çok sembol ---------------------------------------------------------------------

def test_run_strategy_code_many_runs_every_symbol_in_one_process(frames):
    result = run_strategy_code_many(MA, frames, timeout=60)
    assert result["name"] == "Ortalama üstü" and result["params"] == {"pencere": 20}
    assert set(result["positions"]) == set(frames) and result["errors"] == {}
    expected = compile_strategy(MA).positions(frames["BBB"])
    pd.testing.assert_series_equal(result["positions"]["BBB"], expected)
    assert set(result["lookahead"]) == {"AAA", "BBB"}  # ilk iki sembolde denetlenir
    assert all(days == [] for days in result["lookahead"].values())


def test_run_strategy_code_many_errors(frames):
    with pytest.raises(ValueError, match="satır"):
        run_strategy_code_many(BROKEN, frames, timeout=60)
    short = {**frames, "KISA": frames["AAA"].iloc[:0]}  # boş veri: o sembol hata, diğerleri çalışır
    result = run_strategy_code_many(MA, short, timeout=60)
    assert set(result["positions"]) == set(frames) and set(result["errors"]) == {"KISA"}
    looking = run_strategy_code_many(FUTURE, frames, timeout=60)
    assert len(looking["lookahead"]["AAA"]) > 0


# --- Değerlendirme -------------------------------------------------------------------------------

def test_always_long_equals_equal_weight_buy_and_hold(frames):
    result = evaluate_candidate(frames, positions_of(ALWAYS, frames), cost_bps=10)
    closes = align_closes(frames)
    bench = run_portfolio(closes, equal_weight(closes), cost_bps=10)["equity"]
    assert result["metrics"]["total_return"] == pytest.approx(float(bench.iloc[-1] / bench.iloc[0] - 1), rel=1e-12)
    assert result["benchmark"]["total_return"] == pytest.approx(result["metrics"]["total_return"], rel=1e-12)
    assert result["stats"]["ex_sr_daily"] == pytest.approx(0.0, abs=1e-12)
    assert result["stats"]["n_days"] == len(closes) - 1
    assert not any(window["beat"] for window in result["windows"])  # eşitlik "iyi" sayılmaz


def test_never_in_stays_flat_and_counts_no_trades(frames):
    result = evaluate_candidate(frames, positions_of(NEVER, frames), cost_bps=10)
    assert result["metrics"]["total_return"] == 0.0 and result["metrics"]["trades"] == 0
    assert result["curves"]["equity"][-1]["value"] == 1.0


def test_walk_forward_windows_are_three_plus_one_years(frames):
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    # 2016–2021 verisi, 3 yıl eğitim / 1 yıl test: 2019, 2020, 2021 test yılları.
    assert [w["start"][:4] for w in result["windows"]] == ["2019", "2020", "2021"]
    for window in result["windows"]:
        assert set(window) == {"start", "end", "strategy", "benchmark", "beat"}
        assert window["beat"] == (window["strategy"] > window["benchmark"])


def test_double_cost_lowers_the_excess_return_of_a_trading_strategy(frames):
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    assert result["metrics"]["trades"] > 10
    assert result["cost"]["double_cost_bps"] == 20
    assert result["cost"]["excess_at_double"] < result["cost"]["excess"]


def test_curves_are_weekly_and_json_ready(frames):
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    times = [point["time"] for point in result["curves"]["equity"]]
    assert times == sorted(set(times)) and 250 < len(times) < 330  # 6 yıl ≈ 313 hafta
    assert [p["time"] for p in result["curves"]["benchmark_equity"]] == times
    assert all(isinstance(point["value"], float) for point in result["curves"]["equity"])


# --- Araştırma döngüsü ---------------------------------------------------------------------------

class FakeProposer:
    """Sırayla verilen kod listelerini döndürür; kendisine verilen geçmişi saklar."""

    def __init__(self, batches):
        self.batches = list(batches)
        self.seen = []

    def propose(self, request, history, count):
        self.seen.append(([h["name"] for h in history], count))
        return self.batches.pop(0)[:count] if self.batches else []


def new_session(db, budget=3):
    return create_session(db, request="Trend takip eden stratejiler bul", universe=["AAA", "BBB", "CCC"],
                          universe_name="Deneme evreni", budget=budget, cost_bps=10)


def test_session_evaluates_budget_counts_trials_and_feeds_history(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db, budget=3)
    proposer = FakeProposer([[MA, BROKEN], [ALWAYS, NEVER], [FUTURE]])
    run_session(db, session, proposer, frames, runner=in_process)

    candidates = list_candidates(db, session)
    assert [c["name"] for c in candidates] == ["Ortalama üstü", None, "Hep içeride", "Hiç girmez"]
    assert candidates[1]["error"] and "satır" in candidates[1]["error"]  # hatalı aday kaydedilir, sayılmaz
    assert get_session(db, session)["status"] == "bitti"
    assert count_trials(db, "gelistirme", source="arastirma") == 3
    # İkinci öneride model ilk turun sonuçlarını görür (hatalı aday da geçmişte, adı yok).
    assert proposer.seen[0] == ([], 3) and proposer.seen[1] == (["Ortalama üstü", None], 2)


def test_session_stops_on_event_and_on_empty_proposal(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    stop = threading.Event()
    stop.set()
    first = new_session(db)
    run_session(db, first, FakeProposer([[MA]]), frames, stop=stop, runner=in_process)
    assert get_session(db, first)["status"] == "durduruldu" and list_candidates(db, first) == []

    second = new_session(db)
    run_session(db, second, FakeProposer([]), frames, runner=in_process)
    assert get_session(db, second)["status"] == "bitti" and "öneri" in get_session(db, second)["message"]


def test_proposer_failure_marks_session_as_error(tmp_path, frames):
    class Failing:
        def propose(self, request, history, count):
            raise RuntimeError("Gemini kotası doldu")

    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db)
    run_session(db, session, Failing(), frames, runner=in_process)
    state = get_session(db, session)
    assert state["status"] == "hata" and "kotası doldu" in state["message"]


def test_too_many_broken_candidates_end_the_session(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db, budget=2)
    run_session(db, session, FakeProposer([[BROKEN]] * 10), frames, runner=in_process)
    assert len(list_candidates(db, session)) == 4  # bütçenin iki katı deneme
    assert count_trials(db, "gelistirme", source="arastirma") == 0


def test_summary_decisions_and_chance_test_use_all_research_candidates(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db, budget=4)
    run_session(db, session, FakeProposer([[MA, ALWAYS, FUTURE, NEVER]]), frames, runner=in_process)
    summary = session_summary(db, session)
    by_name = {c["name"]: c for c in summary["candidates"]}
    assert summary["session"]["status"] == "bitti" and summary["trials"] == 4
    assert by_name["Yarını bilen"]["decision"] == "geleceğe bakıyor"
    assert by_name["Hep içeride"]["decision"] == "zayıf"
    assert by_name["Hep içeride"]["chance_p"] is None and by_name["Hiç girmez"]["chance_p"] is None  # ölçülecek fark yok
    assert by_name["Yarını bilen"]["chance_p"] <= ALPHA  # geleceği gören strateji şansla açıklanamaz; kararı yine ayrı
    assert by_name["Ortalama üstü"]["chance_p"] > ALPHA and by_name["Ortalama üstü"]["decision"] == "zayıf"  # rastgele veri
    for candidate in summary["candidates"]:
        assert candidate["chance_p"] is None or 0.0 < candidate["chance_p"] <= 1.0
        assert candidate["decision"] in {"geleceğe bakıyor", "final testine hazır", "zayıf"}

    # Başka oturumdaki adaylar da sayılır: deneme sayısı arttıkça aynı adayın şans olasılığı azalmaz
    # (eklenenler aynı adayların kopyası ve ölçülemeyenler: çıta da yükselmez).
    other = new_session(db, budget=3)
    run_session(db, other, FakeProposer([[MA, ALWAYS, NEVER]]), frames, runner=in_process)
    again = {c["name"]: c for c in session_summary(db, session)["candidates"]}
    assert session_summary(db, session)["trials"] == 7
    assert again["Ortalama üstü"]["chance_p"] == pytest.approx(by_name["Ortalama üstü"]["chance_p"])


def test_final_test_runs_once_on_final_days_and_is_counted(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db, budget=1)
    cutoff = "2020-01-01"
    development = {s: df[df.index < cutoff] for s, df in frames.items()}
    run_session(db, session, FakeProposer([[MA]]), development, runner=in_process)
    [candidate] = list_candidates(db, session)

    result = final_test(db, candidate["id"], frames, cutoff, runner=in_process)
    assert result["curves"]["equity"][0]["time"] >= int(pd.Timestamp(cutoff, tz="UTC").timestamp())
    assert count_trials(db, "final", source="arastirma") == 1
    with pytest.raises(ValueError, match="bir kez"):
        final_test(db, candidate["id"], frames, cutoff, runner=in_process)
    summary = session_summary(db, session)
    assert summary["candidates"][0]["final"]["metrics"]["total_return"] == result["metrics"]["total_return"]


class CountingProposer(FakeProposer):
    """G-808: her öneride bir model isteği; maliyet özeti GeminiProposer.cost_summary ile aynı biçimde."""

    def cost_summary(self):
        calls = len(self.seen)
        return {"requests": calls, "usd": 0.001 * calls, "unknown": [], "models": {}}


def test_session_record_keeps_the_model_cost_totals(tmp_path, frames):
    db = str(tmp_path / "sonuc.sqlite")
    session = new_session(db, budget=2)
    run_session(db, session, CountingProposer([[MA], [ALWAYS]]), frames, runner=in_process)
    usage = get_session(db, session)["usage"]
    assert usage["requests"] == 2 and usage["usd"] == pytest.approx(0.002)
    assert get_session(db, new_session(db))["usage"] is None  # Gemini'siz ya da eski oturum


def test_result_without_the_best_five_trades(frames):
    """G-1012: en iyi 5 işlem nakitte geçseydi; motor ve maliyet aynı, sonuç asıl getiriden yüksek olamaz."""
    result = evaluate_candidate(frames, positions_of(MA, frames), cost_bps=10)
    part = result["without_best"]
    assert part["count"] == 5 and part["trades"] == result["metrics"]["trades"] > 5
    assert part["total_return"] < result["metrics"]["total_return"]
    assert part["annual_return"] < result["metrics"]["annual_return"]


def test_result_without_best_trades_is_empty_when_there_are_too_few_trades(frames):
    result = evaluate_candidate(frames, positions_of(ALWAYS, frames), cost_bps=10)
    assert result["metrics"]["trades"] <= 5
    assert result["without_best"] == {"count": 5, "trades": result["metrics"]["trades"], "total_return": None,
                                      "annual_return": None}


def test_rounding_noise_is_a_tie_not_a_win(frames, monkeypatch):  # G-1366
    result = evaluate_candidate(frames, positions_of(ALWAYS, frames), cost_bps=10)
    noise = itertools.count()
    real = evaluate._period_return
    monkeypatch.setattr(evaluate, "_period_return", lambda *args: real(*args) + 1e-15 * (next(noise) % 2 == 0))
    noisy = evaluate_candidate(frames, positions_of(ALWAYS, frames), cost_bps=10)
    assert [w["strategy"] > w["benchmark"] for w in noisy["windows"]] == [True] * 3
    assert [w["beat"] for w in noisy["windows"]] == [w["beat"] for w in result["windows"]] == [False] * 3


def test_saved_candidates_are_counted_with_the_same_rule(tmp_path):  # G-1366: eski kayıt değişmez, okunurken düzelir
    windows = [{"start": "1999-01-04", "end": "1999-12-30", "strategy": 1.02 + 1e-15, "benchmark": 1.02, "beat": True},
               {"start": "2000-01-03", "end": "2000-12-29", "strategy": 0.1, "benchmark": -0.2, "beat": True}]
    part = {"metrics": {}, "benchmark": {}, "windows": windows}
    db = str(tmp_path / "s.sqlite")
    session = store.create_session(db, "x", ["A"], "A", 1, 5.0)
    saved = store.add_candidate(db, session, "eski", "kod", result={**part, "stats": {}, "lookahead": [], "alt": part})
    for candidate in (store.get_candidate(db, saved), store.list_candidates(db, session)[0], store.brief_candidates(db, session)[0]):
        for counted in (candidate["result"], candidate["result"]["alt"]):
            assert [w["beat"] for w in counted["windows"]] == [False, True]
