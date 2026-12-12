"""G-475: zincir tahminleri kayda geçer, süresi dolunca kendiliğinden denetlenir ve taban oranla karşılaştırılır."""

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_causal_ask import LABELS, SYMBOLS, FakeAsk
from test_causal_news_chain import GOOD, PREMISE, _chain
from test_causal_stock_view import TARGET, _panel

from vela.causal import forward, news_chain, trials, workspace
from vela.web.app import check_own_page
from vela.web.causal_api import register_causal_routes

DAYS = pd.bdate_range("2024-01-01", periods=60)
MADE = pd.Timestamp("2024-01-09 15:00")  # salı; başlangıç ertesi iş günü (10 Ocak)


def _prices(values=None):
    values = np.linspace(100, 160, len(DAYS)) if values is None else values
    return pd.DataFrame({TARGET: values}, index=DAYS)


def _prediction(**changes):
    base = {"premise": PREMISE, "mechanism": "Sahte mekanizma", "series": TARGET, "label": "Örnek Şirket",
            "direction": "yukari", "days": 5, "base_rate": 0.55, "rank": 1, "texts": [PREMISE, "Sonuç"],
            "counts": {"steps": 2, "measured": 0, "supporting": 0, "inferred": 1}, "news": False}
    return {**base, **changes}


def _log(tmp_path):
    return forward.PredictionLog(tmp_path / forward.PREDICTION_FILE)


def test_prediction_is_logged_once_and_starts_on_the_next_business_day(tmp_path):
    log = _log(tmp_path)
    assert forward.log_predictions(log, [_prediction(), _prediction(direction="asagi", rank=2)], MADE) == {"new": 2, "total": 2}
    assert forward.log_predictions(log, [_prediction(mechanism="Başka anlatım")], MADE) == {"new": 0, "total": 1}
    assert forward.log_predictions(log, [_prediction(premise=PREMISE.upper() + " ")], MADE)["new"] == 0  # aynı öncül
    assert forward.log_predictions(log, [_prediction()], MADE + pd.Timedelta(days=1))["new"] == 1  # ertesi gün yeni tahmin
    rows = log.all()
    assert len(rows) == 3 and rows[0]["start"] == "2024-01-10" and rows[0]["made_at"] == "2024-01-09T15:00:00Z"
    assert rows[0]["rank"] == 1 and rows[1]["rank"] == 2 and rows[0]["base_rate"] == 0.55 and rows[0]["texts"][1] == "Sonuç"


def test_prediction_waits_until_its_horizon_closes_then_holds_or_fails(tmp_path):
    log = _log(tmp_path)
    forward.log_predictions(log, [_prediction(), _prediction(direction="asagi", rank=2)], MADE)
    up, down = log.all()
    start = DAYS.get_loc(pd.Timestamp("2024-01-10"))
    early = forward.check_prediction(_prices().iloc[:start + 3], up)  # başlangıçtan sonra 2 işlem günü geçti
    assert early["status"] == "bekliyor" and early["left"] == 3 and early["return"] is None
    assert forward.check_prediction(_prices().iloc[:start], up)["left"] == 5  # başlangıç günü henüz kapanmadı
    done = forward.check_prediction(_prices(), up)
    assert done["status"] == "tuttu" and done["end"] == DAYS[start + 5].strftime("%Y-%m-%d")
    assert done["return"] == pytest.approx(_prices()[TARGET].iloc[start + 5] / _prices()[TARGET].iloc[start] - 1)
    assert forward.check_prediction(_prices(), down)["status"] == "tutmadı"
    flat = forward.check_prediction(_prices(np.full(len(DAYS), 100.0)), up)  # değişmeyen fiyat: ne yükseldi ne düştü
    assert flat["status"] == "tutmadı" and forward.check_prediction(_prices(np.full(len(DAYS), 100.0)), down)["status"] == "tutmadı"
    rows = forward.check_predictions(_prices().rename(columns={TARGET: "close:BASKA"}), log)
    assert [row["status"] for row in rows] == ["hata", "hata"]  # seri tabloda yok: kayıt bozulmaz


def _done(count, hits, base=0.5, series=TARGET, rank=1, days=5, gap=10):
    """`count` bitmiş tahmin, ilk `hits` tanesi tutmuş; başlangıçlar `gap` iş günü arayla."""
    starts = pd.bdate_range("2023-01-02", periods=count, freq=f"{gap}B")
    return [{"status": "tuttu" if k < hits else "tutmadı", "base_rate": base, "series": series, "rank": rank,
             "days": days, "direction": "yukari", "start": day.strftime("%Y-%m-%d")} for k, day in enumerate(starts)]


def test_scorecard_compares_primary_predictions_with_their_base_rates():
    few = forward.score_predictions(_done(10, 9))
    assert few["verdict"] == "yetersiz" and few["n"] == 10 and few["hits"] == 9 and few["expected"] == pytest.approx(5.0)
    good = forward.score_predictions(_done(40, 30))
    assert good["verdict"] == "taban oranı geçiyor" and good["p_value"] < 0.01 and good["rate"] == pytest.approx(0.75)
    plain = forward.score_predictions(_done(40, 21))
    assert plain["verdict"] == "fark yok" and plain["p_value"] > 0.3
    # Karşı senaryolar (ikinci, üçüncü zincir) karneye girmez: ana zincirin tersi oldukları için oranı %50'ye çeker
    mixed = forward.score_predictions(_done(40, 30) + _done(40, 0, rank=2))
    assert mixed["n"] == 40 and mixed["hits"] == 30 and mixed["alternatives"] == 40
    waiting = forward.score_predictions(_done(5, 5) + [{"status": "bekliyor", "rank": 1}, {"status": "hata", "rank": 1}])
    assert waiting["n"] == 5 and waiting["waiting"] == 1


def test_overlapping_windows_on_the_same_series_are_counted_once():
    """Aynı seride üst üste binen pencereler bağımsız değildir: süre dolmadan başlayan ikinci tahmin sayılmaz."""
    rows = _done(40, 40, gap=1)  # her gün yeni 5 günlük tahmin
    score = forward.score_predictions(rows)
    assert score["n"] == 8 and score["overlapping"] == 32  # 40 günde üst üste binmeyen 8 pencere
    other = forward.score_predictions(rows + _done(40, 40, gap=1, series="close:BASKA"))
    assert other["n"] == 16  # başka seri ayrı sayılır


def test_tail_probability_uses_each_predictions_own_base_rate():
    assert forward.poisson_binomial_tail(2, [0.5, 0.5]) == pytest.approx(0.25)
    assert forward.poisson_binomial_tail(1, [0.2, 0.5]) == pytest.approx(1 - 0.8 * 0.5)
    assert forward.poisson_binomial_tail(0, [0.3]) == 1.0 and forward.poisson_binomial_tail(1, []) == 1.0


def test_building_a_chain_logs_its_prediction_with_rank_and_frozen_base_rate(tmp_path):
    panel = _panel(hike_effect=0.03)
    register = trials.Register(tmp_path / trials.FILE)
    log = _log(tmp_path)
    counter = _chain([(PREMISE, 0, "yok"), ("Tersi olur", 0, "yok")], direction="asagi", days=20)
    result = news_chain.build(panel, PREMISE, symbols=SYMBOLS, labels=LABELS, register=register,
                              ask=FakeAsk({"chains": [GOOD, counter]}), target=TARGET, prediction_log=log, now=MADE)
    assert result["tracked"] == {"new": 2, "total": 2}
    first, second = log.all()
    assert first["rank"] == 1 and first["direction"] == "yukari" and first["days"] == 5 and first["premise"] == PREMISE
    assert first["base_rate"] == result["chains"][0]["prediction"]["base_rate"] and first["counts"]["measured"] == 1
    assert second["rank"] == 2 and second["direction"] == "asagi" and first["texts"][0] == PREMISE
    again = news_chain.build(panel, PREMISE, symbols=SYMBOLS, labels=LABELS, register=register,
                             ask=FakeAsk({"chains": [GOOD]}), target=TARGET, prediction_log=log, now=MADE)
    assert again["tracked"] == {"new": 0, "total": 1} and len(log.all()) == 2
    assert "tracked" not in news_chain.build(panel, PREMISE, symbols=SYMBOLS, labels=LABELS, register=register,
                                             ask=FakeAsk({"chains": [GOOD]}), target=TARGET)


def test_prompt_asks_for_the_most_likely_chain_first(tmp_path):
    model = FakeAsk({"chains": [GOOD]})
    news_chain.build(_panel(), PREMISE, symbols=SYMBOLS, labels=LABELS, register=trials.Register(tmp_path / trials.FILE),
                     ask=model, target=TARGET)
    assert "en olası" in model.prompts[0] and "ilk sıra" in model.prompts[0]


def test_api_lists_chain_predictions_with_their_scorecard(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    work = workspace.Workspace(symbols=SYMBOLS, read_daily=lambda symbol: pd.DataFrame(), root=tmp_path)
    app = FastAPI()
    register_causal_routes(app, work=work, check_own_page=check_own_page,
                           ask_factory=lambda **kwargs: FakeAsk({"chains": [GOOD]}))
    _panel(hike_effect=0.03).to_parquet(tmp_path / workspace.PANEL_FILE)
    client = TestClient(app, base_url="http://127.0.0.1")
    empty = client.get("/api/causal/chain-predictions").json()
    assert empty["rows"] == [] and empty["score"]["verdict"] == "yetersiz" and empty["min"] == forward.MIN_PREDICTIONS
    body = client.post("/api/causal/ask", json={"question": PREMISE, "target": TARGET, "chain": True}).json()
    assert body["tracked"] == {"new": 1, "total": 1}
    listed = client.get("/api/causal/chain-predictions").json()
    assert len(listed["rows"]) == 1 and listed["rows"][0]["status"] == "bekliyor" and listed["rows"][0]["label"] == "Örnek Şirket"
    assert listed["score"]["waiting"] == 1
    forward.log_predictions(forward.PredictionLog(tmp_path / forward.PREDICTION_FILE),
                            [_prediction(premise="Sonraki", rank=1), _prediction(premise="Sonraki", rank=2, direction="asagi")],
                            pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1))
    order = [(row["premise"], row["rank"]) for row in client.get("/api/causal/chain-predictions").json()["rows"]]
    assert order == [("Sonraki", 1), ("Sonraki", 2), (PREMISE, 1)]  # en yeni cevap üstte, içinde ana tahmin önce


def test_benchmark_is_the_stricter_of_the_long_and_the_recent_base_rate(tmp_path):
    """Piyasa uzun süre tek yöne giderken hep o yönü söylemek karneyi geçmemeli: kıyas, bütün geçmişin ve son beş yılın
    oranından yüksek olanıdır (gerçek tabloda "hep yukarı" denemesinde yanlış alarm %12'den %4'e indi)."""
    days = pd.bdate_range("2010-01-01", periods=3000)
    steps = np.r_[np.tile([1.0, -1.0], 800), np.ones(1400)]  # önce yarı yarıya, son 1.400 gün hep yükseliş
    panel = pd.DataFrame({TARGET: 1000 + np.cumsum(steps)}, index=days)
    long, n = news_chain.base_rate(panel, TARGET, 1, "yukari")
    recent, m = news_chain.base_rate(panel, TARGET, 1, "yukari", last=news_chain.RECENT_DAYS)
    assert long == pytest.approx(2199 / 2999) and n == 2999 and recent == 1.0 and m == news_chain.RECENT_DAYS
    log = _log(tmp_path)
    forward.log_predictions(log, [_prediction(base_rate=long, recent_rate=recent, days=1)], days[-10])
    row = forward.check_prediction(panel, log.all()[0])
    assert row["status"] == "tuttu" and row["benchmark"] == 1.0 and row["base_rate"] == pytest.approx(long)
    assert forward.check_prediction(panel, {**log.all()[0], "recent_rate": None})["benchmark"] == pytest.approx(long)
    score = forward.score_predictions(_done(40, 30) + [{**row, "series": "close:BASKA"}])
    assert score["expected"] == pytest.approx(21.0)  # 40 × 0,5 + 1 × 1,0: satırın kıyası kullanılır
    built = news_chain.build(_panel(hike_effect=0.03), PREMISE, symbols=SYMBOLS, labels=LABELS, ask=FakeAsk({"chains": [GOOD]}),
                             register=trials.Register(tmp_path / trials.FILE), target=TARGET, prediction_log=log, now=MADE)
    assert built["chains"][0]["prediction"]["recent_rate"] == log.all()[-1]["recent_rate"] is not None


def test_rank_is_the_models_own_order_even_when_its_first_chain_is_rejected(tmp_path):
    """Modelin ilk (en olası) zinciri biçim denetiminden geçmezse sıradaki zincir "ana tahmin" olmaz."""
    bad = _chain([(PREMISE, 0, "yok"), ("Geçersiz süre", 0, "yok")], days=7)
    counter = _chain([(PREMISE, 0, "yok"), ("Tersi olur", 0, "yok")], direction="asagi")
    log = _log(tmp_path)
    result = news_chain.build(_panel(hike_effect=0.03), PREMISE, symbols=SYMBOLS, labels=LABELS, ask=FakeAsk({"chains": [bad, counter]}),
                              register=trials.Register(tmp_path / trials.FILE), target=TARGET, prediction_log=log, now=MADE)
    assert [chain["rank"] for chain in result["chains"]] == [2] and log.all()[0]["rank"] == 2
    assert forward.score_predictions(forward.check_predictions(_panel(), log))["alternatives"] == 1


def test_alternative_that_later_becomes_the_main_prediction_is_logged_as_main(tmp_path):
    log = _log(tmp_path)
    forward.log_predictions(log, [_prediction(direction="asagi"), _prediction(rank=2)], MADE)
    assert forward.log_predictions(log, [_prediction(rank=1)], MADE)["new"] == 1  # aynı gün yeniden soruldu, sıra değişti
    assert forward.log_predictions(log, [_prediction(rank=1), _prediction(rank=3)], MADE)["new"] == 0
    assert [(row["direction"], row["rank"]) for row in log.all()] == [("asagi", 1), ("yukari", 2), ("yukari", 1)]


def test_waiting_prediction_already_blocks_a_later_overlapping_one():
    """Sayılan tahminler sonradan değişmesin: süresi dolmamış uzun tahmin, aynı seride sonra başlayan kısa tahmini
    baştan dışarıda bırakır (uzun olan bitince kısa olan zaten düşecekti)."""
    long = {"status": "bekliyor", "base_rate": 0.5, "series": TARGET, "rank": 1, "days": 20, "direction": "yukari",
            "start": "2023-01-02", "id": 1}
    short = {**long, "status": "tuttu", "days": 1, "start": "2023-01-04", "id": 2}
    score = forward.score_predictions([long, short])
    assert score["n"] == 0 and score["overlapping"] == 1 and score["waiting"] == 1
    assert forward.score_predictions([short])["n"] == 1
