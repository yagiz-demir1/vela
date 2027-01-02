"""G-960: tek, toplu, karma ve faktör testleri araştırma adaylarıyla aynı şans testine girer."""

import sqlite3

import numpy as np
import pandas as pd
import pytest

from final_period import single_url
from test_batch_api import MA, SYMBOLS, make  # noqa: F401  (make: sahte veriyle uygulama)
from test_batch_api import OWN
from test_factor_api import make as make_factor  # noqa: F401
from test_factor_api import post as post_factor
from test_research_chance import DAYS, new_session, result_of

from vela.research import store
from vela.research.chance import chances, family_size, latest_chances, screen_chance, use_old_cash
from vela.research.evaluate import weekly_points
from vela.results.db import count_trials, screen_timings
from vela.research.session import session_summary

MA_LONG = MA.replace("20", "100")


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "ortak.sqlite")


def curves(seed, skill=0.0):
    """`screen_chance`in kimliği ve eğrileri; her tohum ayrı test."""
    points = result_of(seed, skill)["curves"]
    return {"seed": seed, "skill": skill}, points["equity"], points["benchmark_equity"]


def single(client, code=MA, **body):
    response = client.post(single_url(client, body.get("period")), headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": code, "cost_bps": 10, "period": "gelistirme", **body})
    assert response.status_code == 200, response.text
    return response.json()


def test_forty_independent_screen_tests_raise_a_candidates_p_value(db):
    candidate = store.add_candidate(db, new_session(db), "A", "kod", result=result_of(1, skill=0.0006))
    alone = chances(db)[candidate]["p"]
    for seed in range(20, 60):
        screen_chance(db, *curves(seed))
    assert chances(db)[candidate]["p"] > alone
    assert set(chances(db)) == {candidate}  # aday tablosuna ekran denemesi karışmaz
    assert family_size(db) == 41


def test_screen_test_is_measured_against_the_candidates_too(db):
    alone = screen_chance(db, *curves(1, skill=0.0006))
    session = new_session(db)
    for seed in range(20, 60):
        store.add_candidate(db, session, "B", "kod", result=result_of(seed))
    crowded = screen_chance(db, *curves(1, skill=0.0006))
    assert crowded["p"] > alone["p"] and crowded["edge"] == pytest.approx(alone["edge"])
    assert (alone["trials"], crowded["trials"]) == (1, 41)


def test_repeating_the_same_test_does_not_move_the_bar(db):
    candidate = store.add_candidate(db, new_session(db), "A", "kod", result=result_of(1, skill=0.0006))
    first = screen_chance(db, *curves(2))
    before = chances(db)[candidate]
    assert screen_chance(db, *curves(2)) == first
    assert chances(db)[candidate] == before and len(screen_timings(db)) == 1


def test_interest_on_idle_cash_is_not_skill(db):
    result = result_of(3, cash=0.0015)["curves"]
    interest = pd.Series(0.0015, index=DAYS)
    with_cash = screen_chance(db, {"faiz": True}, result["equity"], result["benchmark_equity"], interest)
    assert with_cash["edge"] == pytest.approx(screen_chance(db, *curves(3))["edge"], abs=0.02)


def test_unmeasurable_test_is_not_stored(db):
    flat = weekly_points(pd.Series(np.linspace(1, 2, len(DAYS)), index=DAYS))
    assert screen_chance(db, {}, flat, flat) == {"id": None, "p": None, "edge": None, "trials": 0}  # al-tut'un aynısı: ölçülecek fark yok
    assert screen_timings(db) == []


def test_busy_results_file_gives_no_probability_instead_of_an_error(db, monkeypatch):
    def locked(*_):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr("vela.research.chance.save_screen_timing", locked)
    assert screen_chance(db, *curves(2)) is None


def test_revised_prices_replace_the_same_test_instead_of_adding_one(db):
    """Temettü ya da veri düzeltmesinden sonra aynı test biraz farklı getiri verir: yeni deneme değildir."""
    identity, equity, benchmark = curves(2)
    first = screen_chance(db, identity, equity, benchmark)
    revised = [{**point, "value": point["value"] * (1 + 1e-5 * (index % 3))} for index, point in enumerate(equity)]
    again = screen_chance(db, identity, revised, benchmark)
    assert again["id"] == first["id"] and again["trials"] == 1 and again["edge"] != first["edge"]


def test_earlier_tests_are_read_again_with_the_whole_family(db):
    first = screen_chance(db, *curves(1, skill=0.0006))
    for seed in range(20, 60):
        last = screen_chance(db, *curves(seed))
    now = latest_chances(db, [first["id"], last["id"], 999])
    assert now[first["id"]]["p"] > first["p"] and now[first["id"]]["trials"] == 41
    assert now[last["id"]] == last and 999 not in now


def test_old_candidates_are_measured_before_the_screen_test(db):
    """G-885'ten önceki adayların getirisi araştırma sayfası açılmadan da aileye girer."""
    session = new_session(db)
    for seed in range(20, 25):
        store.add_candidate(db, session, "eski", "kod", result=result_of(seed))
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")
    use_old_cash(db, lambda *_: None)
    assert screen_chance(db, *curves(1))["trials"] == 6


def test_old_candidates_without_rates_are_not_asked_again_at_every_test(db):
    store.add_candidate(db, new_session(db), "eski", "kod", result=result_of(20))
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE research_candidates SET timing = NULL")
    calls = []

    def no_rates(*_):
        calls.append(1)
        raise ValueError("faiz verisi yok")

    use_old_cash(db, no_rates)
    assert [screen_chance(db, *curves(seed))["trials"] for seed in (1, 2)] == [1, 2] and len(calls) == 1


def test_results_file_replaced_during_the_test_gives_no_probability(db, monkeypatch):
    monkeypatch.setattr("vela.research.chance.save_screen_timing", lambda *_: 12)  # yedek geri yüklendi: satır yok
    assert screen_chance(db, *curves(2)) is None


def test_search_page_counts_the_screen_tests(db):
    session = new_session(db)
    store.add_candidate(db, session, "A", "kod", result=result_of(1))
    screen_chance(db, *curves(2))
    assert session_summary(db, session)["trials"] == 2


def test_single_test_writes_its_probability_and_the_number_of_trials(make):
    client, _, path = make()
    first = single(client)["chance"]
    assert 0 < first["p"] <= 1 and first["trials"] == 1
    assert single(client)["chance"] == first
    assert single(client, MA_LONG)["chance"]["trials"] == 2
    assert len(screen_timings(str(path))) == 2 and count_trials(str(path), "gelistirme") == 3


def test_benchmark_choice_does_not_change_the_probability(make):
    client, _, _ = make()
    assert single(client, benchmark="cash")["chance"] == single(client)["chance"]  # hep sembolün al-tut'una göre


def test_final_test_is_neither_stored_nor_measured(make):
    client, _, path = make()
    assert single(client, period="final")["chance"] is None
    assert screen_timings(str(path)) == []


def test_final_boundary_moved_later_is_not_stored(make):
    """Kullanıcı sınırı ileri alınca geliştirme dönemi saklanan veriyi içerir: ortak aileye girmez."""
    client, _, path = make()
    assert single(client, cutoff="2025-06-01")["chance"] is None and screen_timings(str(path)) == []
    assert single(client, cutoff="2023-06-01")["chance"]["trials"] == 1


def test_compared_strategies_are_all_measured_with_the_last_family(make):
    client, _, _ = make()
    response = client.post("/api/strategy/compare", headers=OWN, json={
        "symbol": "GARAN.IS", "strategies": [{"code": MA}, {"code": MA_LONG}], "cost_bps": 10})
    assert response.status_code == 200, response.text
    found = [row["chance"] for row in response.json()["rows"]]
    assert [chance["trials"] for chance in found] == [2, 2]
    ids = [chance["id"] for chance in found]
    assert client.get("/api/strategy/chances", params={"ids": ids}).json() == {str(chance["id"]): chance for chance in found}


def test_position_today_is_not_a_trial(make):
    client, _, path = make()
    response = client.post("/api/strategy/today", headers=OWN, json={
        "symbol": "GARAN.IS", "timeframe": "1d", "code": MA, "cost_bps": 10, "period": "gelistirme"})
    assert response.status_code == 200, response.text
    assert screen_timings(str(path)) == []


@pytest.mark.parametrize("cross", [False, True])
def test_list_test_is_one_trial_in_the_family(make, cross):
    client, _, path = make()
    response = client.post("/api/strategy/batch", headers=OWN, json={"code": MA, "universe": "Bankalar", "cross": cross})
    assert response.status_code == 200, response.text
    chance = response.json()["chance"]
    assert 0 < chance["p"] <= 1 and chance["trials"] == 1 == len(screen_timings(str(path)))
    assert count_trials(str(path), "gelistirme") == len(SYMBOLS)  # deneme sayacı eskisi gibi sembol başına


def test_mix_adds_the_account_and_each_strategy(make):
    client, _, path = make()
    sleeves = [{"code": MA, "universe": "Bankalar"}, {"code": MA_LONG, "symbol": "GARAN.IS"}]
    response = client.post("/api/strategy/portfolio", headers=OWN, json={"sleeves": sleeves, "cost_bps": 10})
    assert response.status_code == 200, response.text
    chance = response.json()["chance"]
    assert 0 < chance["p"] <= 1 and chance["trials"] == 3 == len(screen_timings(str(path)))


def test_factor_test_is_in_the_family(make_factor):
    client, path = make_factor()
    response = post_factor(client)
    assert response.status_code == 200, response.text
    chance = response.json()["chance"]
    assert 0 < chance["p"] <= 1 and chance["trials"] == 1 == len(screen_timings(str(path)))


def test_saved_test_shows_the_one_chance_verdict_with_every_trial_so_far(make):  # noqa: F811
    """G-2147: geçmişteki kayıt test ekranıyla aynı şans testini okur; sonraki denemeler hesaba girer, ikinci hüküm yoktur."""
    client = make()[0]
    shown = single(client)
    saved = client.get(f"/api/history/{shown['history_id']}").json()
    assert saved["chance"] == shown["chance"] and shown["chance"]["p"] is not None
    assert "chance" not in saved["detail"]
    listed = client.post("/api/strategy/batch", headers=OWN, json={"code": MA_LONG, "universe": "Bankalar"})
    assert listed.status_code == 200, listed.text
    later = client.get(f"/api/history/{shown['history_id']}").json()["chance"]
    record = client.get(f"/api/history/{listed.json()['history_id']}").json()
    assert later["trials"] == record["chance"]["trials"] == shown["chance"]["trials"] + 1
    assert record["chance"] == listed.json()["chance"]


def test_final_and_old_records_have_no_chance_verdict(make, tmp_path):  # noqa: F811
    from vela.web.history_api import current_chance

    client = make()[0]
    final = single(client, period="final")
    assert client.get(f"/api/history/{final['history_id']}").json()["chance"] is None
    assert current_chance(str(tmp_path / "yok.sqlite"), None) is None
    assert current_chance(str(tmp_path / "yok.sqlite"), {"notes": []}) is None  # G-2147'den önceki kayıt


def test_record_keeps_its_own_verdict_when_the_prices_were_corrected_or_the_trials_cannot_be_read(db):
    """G-2147: aynı test düzeltilmiş fiyatla yinelenince yeni getirinin şansı eski kayda yazılmaz; bozuk deneme tablosu kaydı kapatmaz."""
    from vela.web.history_api import current_chance

    identity, *first = curves(1)
    saved = screen_chance(db, identity, *first)
    assert current_chance(db, {"chance": dict(saved)}) == saved
    rerun = screen_chance(db, identity, *curves(2)[1:])
    assert rerun["id"] == saved["id"] and rerun["edge"] != saved["edge"]
    assert current_chance(db, {"chance": dict(saved)}) == saved
    assert current_chance(db, {"chance": dict(rerun)}) == rerun
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TABLE screen_timings")
        conn.execute("CREATE TABLE screen_timings (id INTEGER)")
    assert current_chance(db, {"chance": dict(rerun)}) == rerun
