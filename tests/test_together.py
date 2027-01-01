"""G-1617: "Sebepler birlikte" ve "Zincir" (`vela.causal.together`)."""

import json

import numpy as np
import pandas as pd
import pytest
from test_questions import UNTIL, WEEKS, make_client, noise

from vela.causal import together as t


def frame(**columns):
    return pd.DataFrame(columns)


def explain(weeks, causes, period=1):
    return t.together(weeks, "y", causes, period=period, until=UNTIL)


def plain(seed):
    return pd.Series(np.random.default_rng(seed).normal(0, 1, len(WEEKS)), WEEKS)


# --- Sebepler birlikte --------------------------------------------------------------------------------------------


def test_known_shares_are_found():
    a, b, c = plain(1), plain(2), plain(3)
    found = explain(frame(y=-2 * a + b + plain(4), a=a, b=b, c=c), ["a", "b", "c"])  # paylar 4/6, 1/6, 0
    shares = {one["name"]: one["share"] for one in found["causes"]}
    assert shares == pytest.approx({"a": 4 / 6, "b": 1 / 6, "c": 0}, abs=0.06)
    assert found["low"] < 5 / 6 < found["high"] and sum(shares.values()) == pytest.approx(found["explained"], abs=0.01)
    a_part, b_part, c_part = found["causes"]
    assert a_part["effect"] == pytest.approx(-2, abs=0.2) and a_part["low"] < a_part["effect"] < a_part["high"] < 0
    assert [a_part["state"], b_part["state"], c_part["state"]] == ["steady", "steady", "unclear"]
    json.dumps(found, allow_nan=False)


def test_linked_causes_share_what_they_have_in_common():
    common = plain(5)
    a, b = common + plain(6) / 3, common + plain(7) / 3
    found = explain(frame(y=a + b + plain(8), a=a, b=b), ["a", "b"])
    first, second = (one["share"] for one in found["causes"])
    assert first == pytest.approx(second, abs=0.06) and first > 0.3


def test_unrelated_causes_explain_nothing_and_are_rarely_called_clear():
    clear, explained = 0, []
    for seed in range(100, 200):
        found = explain(frame(y=noise(seed, 0.9), a=plain(seed + 1000), b=plain(seed + 2000)), ["a", "b"], period=2)
        explained.append(found["explained"])
        clear += sum(one["state"] != "unclear" for one in found["causes"])
    assert np.mean(explained) < 0.02 and clear / 200 <= 0.16  # %90 aralık: 200 denemede %10'un üst sınırı


def test_cause_with_a_turned_sign_varies():
    a = plain(9)
    turned = a.where(a.index < "2018", -a)
    assert explain(frame(y=turned + plain(10), a=a), ["a"])["causes"][0]["state"] == "varies"
    late = a.where(a.index >= "2018").where(a.index < UNTIL)
    assert explain(frame(y=late + plain(10), a=late), ["a"])["causes"][0]["state"] == "single"  # dönüş ölçülmedi


def test_weeks_are_split_into_parts_that_add_up():
    a, b = plain(11), plain(12)
    found = explain(frame(y=a - b + plain(13), a=a, b=b), ["a", "b"])
    moves = [week["move"] for week in found["weeks"]]
    assert len(moves) in (8, 9) and moves[1:6] == sorted(moves[1:6])
    assert all(sum(week["parts"]) + week["rest"] == pytest.approx(week["move"]) for week in found["weeks"])


def test_more_causes_against_mean_a_worse_week():
    a, b = plain(14), plain(15)
    against = explain(frame(y=a - b + plain(16), a=a, b=b), ["a", "b"])["against"]
    assert [one["count"] for one in against] == [0, 1, 2] and sum(one["n"] for one in against) == 360
    assert against[0]["mean"] > 0 > against[2]["mean"] and against[2]["down"] > 0.8


def test_short_period_is_not_measured():
    a = plain(17).where(WEEKS > pd.Timestamp("2026-06-01"))
    assert explain(frame(y=plain(18), a=a), ["a"], period=2) == {"n": 30, "target": "y", "few": True}


def test_quiet_weeks_do_not_shrink_the_usual_decision():
    a = pd.Series(0.0, WEEKS)
    a.iloc[::10] = 100
    assert t.usual_sizes(frame(a=a), ["a"], UNTIL)["a"] == 100


# --- Zincir -------------------------------------------------------------------------------------------------------


def linked(seed, second=-0.5):
    a = plain(seed) * 10
    b = 0.8 * a + plain(seed + 1) * 3
    return frame(a=a, b=b, c=second * b + plain(seed + 2) * 2)


def test_chain_multiplies_known_links():
    found = t.chain(linked(20), ["a", "b", "c"], first_unit="bp", until=UNTIL)
    assert found["step"] == 25 and [one["state"] for one in found["links"]] == ["strong", "strong"]
    assert found["links"][0]["value"] == pytest.approx(20, abs=1) and found["total"]["value"] == pytest.approx(-10, abs=0.7)
    assert found["links"][1]["value"] == found["total"]["value"]
    assert found["direct"]["value"] == pytest.approx(found["total"]["value"], abs=0.7)
    for one in (*found["links"], found["total"], found["direct"]):
        assert one["low"] < one["value"] < one["high"]
    json.dumps(found, allow_nan=False)


def test_broken_and_weak_links_are_named():
    weeks = linked(30)
    weeks["d"] = plain(39)
    found = t.chain(weeks, ["a", "b", "d"], first_unit="%", until=UNTIL)
    assert found["step"] == 5 and found["links"][1]["state"] == "broken" and found["weakest"] == 1
    turned = weeks["b"].where(weeks.index < "2018", -weeks["b"]) + plain(40)
    assert t.chain(weeks.assign(d=turned), ["a", "b", "d"], first_unit="%", until=UNTIL)["links"][1]["state"] == "varies"


def test_direct_path_shows_when_the_chain_goes_elsewhere():
    weeks = linked(50)
    weeks["c"] = weeks["c"] + weeks["a"]  # ikinci yol: a doğrudan c'yi de iter
    found = t.chain(weeks, ["a", "b", "c"], first_unit="bp", until=UNTIL)
    assert found["direct"]["low"] > found["total"]["high"]


# --- Sunucu yolları -----------------------------------------------------------------------------------------------


def test_api_measures_together_and_chain(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    found = client.get("/api/questions/together?target=reit&cause=us10y&cause=spx&period=1").json()
    assert [one["name"] for one in found["causes"]] == ["us10y", "spx"] and found["explained"] > 0.8 and found["prices_missing"] == []
    path = client.get("/api/questions/chain?link=us10y&link=spx&link=reit").json()
    assert path["step"] == 25 and path["links"][0]["value"] < 0 and path["until"] < UNTIL


@pytest.mark.parametrize("path", [
    "together?target=reit&cause=reit&period=1", "together?target=reit&cause=spx&cause=spx&period=1", "together?target=reit&cause=spx&period=3",
    "together?target=reit&period=1", "together?target=reit&cause=spx&cause=oil&cause=gold&cause=vix&cause=copper&period=1",
    "together?target=us5y&cause=credit&period=1", "ask?cause=credit&target=us5y", "chain?link=spx&link=us5y&link=credit",
    "chain?link=spx", "chain?link=spx&link=oil&link=spx", "chain?link=spx&link=oil&link=gold&link=vix&link=copper&link=reit", "chain?link=spx&link=moon"])
def test_api_refuses_impossible_choices(tmp_path, monkeypatch, path):
    assert make_client(tmp_path, monkeypatch).get(f"/api/questions/{path}").status_code == 422
