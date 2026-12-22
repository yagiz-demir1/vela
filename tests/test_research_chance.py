"""G-885: araştırma adaylarının şans testi: saklanan haftalık getiri, eski adaylar, süren oturum, karar."""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from vela.research import store
from vela.research.chance import chances
from vela.research.evaluate import NO_INTEREST_NOTE, evaluate_candidate, weekly_points
from vela.research.session import decide, session_summary
from vela.validation.luck import ALPHA, annual_edge, timing_returns

DAYS = pd.bdate_range("2010-01-04", "2020-12-31")


def frames_and_positions(seed, skill=0.0):
    """Bir sembol ve rastgele giriş çıkış; `skill`: pozisyondayken günlük fazladan getiri (gerçek zamanlama becerisi)."""
    rng = np.random.default_rng(seed)
    held = pd.Series(np.repeat(rng.integers(0, 2, len(DAYS) // 10 + 1), 10)[:len(DAYS)].astype(float), index=DAYS)
    returns = rng.normal(0.0003, 0.01, len(DAYS)) + skill * (held.shift(1).fillna(0).to_numpy() - 0.5)
    close = pd.Series(100 * np.cumprod(1 + returns), index=DAYS)
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})
    return {"AAA": frame}, {"AAA": held}


def result_of(seed, skill=0.0, cash=None):
    cash_returns = None if cash is None else pd.Series(cash, index=DAYS)
    result = evaluate_candidate(*frames_and_positions(seed, skill), 0.0, cash_returns=cash_returns)
    return {**result, "lookahead": [], "params": {}}


def new_session(db, **options):
    session = store.create_session(db, "istek", ["AAA"], "Deneme", 10, 0.0, **options)
    store.update_session(db, session, "bitti")
    return session


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "sonuc.sqlite")


def test_skilled_candidate_is_ready_and_lucky_ones_are_weak(db):
    session = new_session(db)
    skilled = store.add_candidate(db, session, "Becerili", "kod", result=result_of(0, skill=0.002))
    for seed in range(1, 15):
        store.add_candidate(db, session, f"Rastgele {seed}", "kod", result=result_of(seed))
    rows = {c["id"]: c for c in session_summary(db, session)["candidates"]}
    assert rows[skilled]["decision"] == "final testine hazır" and rows[skilled]["chance_p"] <= ALPHA
    assert rows[skilled]["edge"] > 0.1
    assert [c["decision"] for c in rows.values()].count("zayıf") == 14


def test_the_family_spans_sessions_and_updates_with_new_candidates(db):
    first, second = new_session(db), new_session(db)
    mine = store.add_candidate(db, first, "A", "kod", result=result_of(1, skill=0.0006))
    alone = chances(db)[mine]["p"]
    for seed in range(20, 60):
        store.add_candidate(db, second, "B", "kod", result=result_of(seed))
    assert chances(db)[mine]["p"] > alone and len(chances(db)) == 41


def test_interest_on_idle_cash_is_not_skill_and_is_not_stored_as_a_curve(db):
    session = new_session(db)
    plain = store.add_candidate(db, session, "faizsiz", "kod", result=result_of(3))
    rate = store.add_candidate(db, session, "faizli", "kod", result=result_of(3, cash=0.0015))  # yılda ~%45
    table = chances(db)
    assert table[rate]["edge"] == pytest.approx(table[plain]["edge"], abs=0.02)
    assert set(store.get_candidate(db, rate)["result"]["curves"]) == {"equity", "benchmark_equity"}


def test_old_candidates_are_measured_from_their_stored_curves(db):
    """G-885'ten önce eklenen adayda haftalık getiri yok: kayıtlı eğrilerinden ve oturumun faizinden bir kez hesaplanır."""
    session = new_session(db, assumptions={"cash": "rate"})
    result = result_of(4, skill=0.001, cash=0.0015)
    candidate = store.add_candidate(db, session, "eski", "kod", result=result)
    fresh = chances(db)[candidate]
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")
    calls = []

    def old_cash(row, first, last):
        calls.append((row["id"], first, last))
        return weekly_points(pd.Series(1.0015 ** np.arange(len(DAYS)), index=DAYS))

    assert chances(db) == {}  # faizi bilinmeden ölçülmez
    again = chances(db, old_cash)[candidate]
    assert again["edge"] == pytest.approx(fresh["edge"], abs=0.005) and again["p"] == pytest.approx(fresh["p"], abs=0.02)
    chances(db, old_cash)
    assert len(calls) == 1 and calls[0][0] == session


def test_old_candidate_without_interest_data_is_tried_again_later(db):
    session = new_session(db, assumptions={"cash": "rate"})
    candidate = store.add_candidate(db, session, "eski", "kod", result=result_of(5))
    other = store.add_candidate(db, session, "eski 2", "kod", result=result_of(9))
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")

    calls = []

    def no_rates(*_):
        calls.append(1)
        raise ValueError("faiz verisi yok")

    rows = session_summary(db, session, no_rates)["candidates"]
    assert [(row["chance_p"], row["decision"]) for row in rows] == [(None, "ölçülemedi")] * 2  # "zayıf" değil: test yapılmadı
    assert store.missing_timing(db) == [candidate, other]
    assert len(calls) == 1  # aynı oturumun öteki adayları için veri yeniden istenmez


def test_old_candidate_computed_without_interest_needs_no_rates(db):
    """O zaman faiz bulunamadığı için faizsiz hesaplanmış aday: nakit faizsiz sayılır, faiz aranmaz."""
    session = new_session(db, assumptions={"cash": "rate"})
    result = {**result_of(8), "notes": [f"{NO_INTEREST_NOTE}: kur yok"]}
    candidate = store.add_candidate(db, session, "eski", "kod", result=result)
    fresh = chances(db)[candidate]
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")

    def no_rates(*_):
        raise ValueError("faiz verisi yok")

    assert chances(db, no_rates)[candidate] == fresh


def test_decision_waits_until_the_session_ends(db):
    session = store.create_session(db, "istek", ["AAA"], "Deneme", 10, 0.0)
    store.add_candidate(db, session, "A", "kod", result=result_of(6, skill=0.002))
    [row] = session_summary(db, session)["candidates"]
    assert row["decision"] == "ölçülüyor" and row["chance_p"] is None
    store.update_session(db, session, "bitti")
    assert session_summary(db, session)["candidates"][0]["decision"] == "final testine hazır"


def test_decide_keeps_errors_and_lookahead_first():
    good = {"lookahead": []}
    assert decide(None, "hata", None) == "hata"
    assert decide({"lookahead": ["2020-01-01"]}, None, 0.001) == "geleceğe bakıyor"
    assert decide(good, None, ALPHA) == "final testine hazır"
    assert decide(good, None, ALPHA + 0.001) == decide(good, None, None) == "zayıf"


def test_stored_weekly_returns_survive_the_database(db):
    result = result_of(7)
    timing = timing_returns(result["curves"]["equity"], result["curves"]["benchmark_equity"])
    candidate = store.add_candidate(db, new_session(db), "A", "kod", result=result)
    [(stored_id, stored)] = store.timings(db)
    assert stored_id == candidate and stored[0] == timing[0]
    np.testing.assert_array_equal(stored[1], timing[1])
    assert chances(db)[candidate]["edge"] == pytest.approx(annual_edge(timing))
