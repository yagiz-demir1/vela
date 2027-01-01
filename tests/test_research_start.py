"""G-1037: atölyede isteğe bağlı başlangıç günü. Ölçüm o günden başlar, göstergeler önceki veriyle ısınır."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from final_period import open_final
from test_research_api import ALWAYS, BASE, MA, OWN, in_process, start, wait_done
from vela.research import store
from vela.web.app import create_app

LONG = '@strateji(ad="Uzun ortalama")\ndef u(f, g, p):\n    o = g.sma(200)\n    return f.close > o, f.close < o\n'


def early(ticker, start, end):
    index = pd.bdate_range(start, "2025-12-31", name="date")
    close = 100 + 10 * np.sin(np.arange(len(index)) / 40) + np.arange(len(index)) / 50
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1000.0}, index=index)  # hacimsiz satır borsa tatilinde okunmaz (G-2131)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2024-01-01")
    seen = []

    def runner(code, frames, **kwargs):
        seen.append(min(df.index[0] for df in frames.values()).date().isoformat())
        return in_process(code, frames)

    db = str(tmp_path / "s.sqlite")
    made = TestClient(create_app(source=early, store_root=tmp_path / "d", results_db=db, research_runner=runner), base_url=BASE)
    made.db, made.seen = db, seen
    return made


def run(client, **body):
    body = {"universe": "", "symbols": ["^GDAXI"], "source": "kendi", "code": LONG, "budget": 1, "cost_bps": 0, **body}
    answer = start(client, **body)
    assert answer.status_code == 200, answer.text
    data = wait_done(client, answer.json()["session_id"])
    assert data["session"]["status"] == "bitti", data["session"]["message"]
    return data


def test_measurement_starts_on_the_chosen_day_and_indicators_are_warm(client):
    data = run(client, start="1995-01-02")
    result = data["candidates"][0]["result"]
    assert result["first_date"] == "1995-01-02" and client.seen[-1] == "1987-12-30"  # kod bütün geçmişi görür
    assert data["period"]["start"] == "1995-01-02" and data["session"]["start_date"] == "1995-01-02"
    assert not data["period"]["early_missing"]
    # aynı sonuç elle: pozisyonlar bütün veriden, getiri 1995'ten
    frame = early("^GDAXI", "1987-12-30", None).loc[:"2023-12-31"]
    held = in_process(LONG, {"^GDAXI": frame})["positions"]["^GDAXI"].loc["1995-01-02":]
    move = frame["close"].loc["1995-01-02":].pct_change().fillna(0.0)
    assert result["metrics"]["total_return"] == pytest.approx(float((1 + held.shift(1).fillna(0) * move).prod() - 1))
    assert result["benchmark"]["total_return"] == pytest.approx(float((1 + move).prod() - 1))
    assert result["windows"][0]["start"] >= "1998-01-01"  # kayan pencere de o günden: 3 yıl + test yılı
    assert result["curves"]["equity"][0]["time"] >= pd.Timestamp("1995-01-01").timestamp()
    week = store.timings(client.db)[0][1][0]  # şans testinin ilk haftası
    assert pd.Timestamp(week * 7 * 86400, unit="s").year == 1995


def test_without_a_start_day_nothing_changes(client):
    plain = run(client, symbols=["GC=F"])  # eski yılı olmayan sembolde varsayılan gün yok (G-1162)
    assert plain["session"]["start_date"] is None
    result = plain["candidates"][0]["result"]
    first = result["first_date"]
    assert first.startswith("2000-01") and "warm_from" not in result
    assert "warm_from" not in store.brief_candidates(client.db, plain["session"]["id"])[0]["result"]
    # verinin ilk gününü seçmek de aynı sonucu verir
    same = run(client, symbols=["GC=F"], start=first)["candidates"][0]["result"]
    assert same.pop("warm_from") == first
    assert same == result


def test_early_index_without_a_start_day_is_the_same_as_choosing_1995(client):
    plain = run(client)
    assert plain["session"]["start_date"] == "1995-01-01" and client.seen[-1] == "1987-12-30"
    result = plain["candidates"][0]["result"]
    assert result["first_date"] == "1995-01-02" and result["warm_from"] == "1987-12-30"
    assert run(client, start="1995-01-01")["candidates"][0]["result"] == result
    # verinin ilk gününü seçmek bütün yılları ölçer
    whole = run(client, start="1987-12-30")["candidates"][0]["result"]
    assert whole["first_date"] == "1987-12-30"


def test_start_day_must_be_before_the_final_period(client):
    for day in ("2024-01-01", "2025-06-01"):
        answer = start(client, universe="", symbols=["^GDAXI"], source="kendi", code=ALWAYS, start=day)
        assert answer.status_code == 400 and "2024-01-01" in answer.json()["detail"]
    assert start(client, universe="", symbols=["^GDAXI"], source="kendi", code=ALWAYS, start="dün").status_code == 422


def test_symbol_that_starts_later_joins_later_and_no_data_is_an_error(client, tmp_path):
    data = run(client, symbols=["^GDAXI", "GC=F"], start="2010-01-04", code=MA)
    assert data["candidates"][0]["result"]["first_date"] == "2010-01-04"

    def short(ticker, start, end):
        return early(ticker, start, end).loc["2005":"2008"]

    other = TestClient(create_app(source=short, store_root=tmp_path / "k", results_db=tmp_path / "k.sqlite",
                                  research_runner=in_process), base_url=BASE)
    answer = start(other, universe="", symbols=["SI=F"], source="kendi", code=ALWAYS, start="2012-01-02")
    session = wait_done(other, answer.json()["session_id"])["session"]
    assert session["status"] == "hata" and "2012-01-02" in session["message"]


def test_templates_tried_from_another_day_can_be_tried_again(client):
    done = run(client, source="sablon", start="1995-01-02")["candidates"][0]["code"]
    since = "1988-12-29"
    assert store.tried_codes(client.db, ["^GDAXI"], "sablon", None, since, "1995-01-02") == {done}
    assert store.tried_codes(client.db, ["^GDAXI"], "sablon", None, since) == set()
    assert store.tried_codes(client.db, ["^GDAXI"], "sablon", None, since, "2000-01-03") == set()
    assert store.tried_codes(client.db, ["^GDAXI"], "sablon", None, "1987-01-01", "1995-01-02") == set()  # ısınma yılları eksikti


def test_param_search_and_final_test_use_the_same_history(client):
    data = run(client, source="parametre", code=MA, ranges={"n": {"start": 10, "stop": 20, "step": 10}}, start="2005-01-03")
    assert {c["result"]["first_date"] for c in data["candidates"]} == {"2005-01-03"}
    brief = store.brief_candidates(client.db, data["session"]["id"])  # çok adaylı oturumun kısa cevabı
    assert {c["result"]["warm_from"] for c in brief} == {"1987-12-30"}
    answer = open_final(client, data['candidates'][0]['id'])
    assert answer.status_code == 200 and answer.json()["first_date"] == "2024-01-01"
    assert client.seen[-1] == "1987-12-30"  # göstergeler geliştirmedekiyle aynı geçmişten
