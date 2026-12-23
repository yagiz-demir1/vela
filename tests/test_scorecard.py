"""İleri test karnesi (G-171; 11.12, Yağız: "kağıt işlemlerin ve YZ önerilerinin gerçek isabeti tek ekranda").

Bitme şartı:
- 63 iş gününden (≈3 ay) kısa kayıt hüküm almaz ("erken"); 3 ve 6 aylık hedefe ilerleme yazılır.
- Al-tut'tan belirgin iyi ya da kötü giden strateji ayırt edilir; farkı olmayan "belirsiz" kalır.
- Satır sayısı arttıkça eşik sıkılaşır (Bonferroni): şansla "iyi/kötü" denen satır oranı yapay veride ≤ %8.
- Kağıt satırının getirisi kağıt işlem özetiyle, sabit strateji satırı ileri test günlüğü özetiyle aynıdır.
- İsabet sadece pozisyondaki günlerden sayılır (Wilson aralığıyla).
- Zincirlerin ileri kaydı kaynağa göre sayılır; "tutuyor" oranı şansla beklenen oranın yanında verilir.
- API: `/api/karne` ve `/api/karne/zincirler` (tablo yoksa `available: False` ve ne yapılacağı).
"""

from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vela.forward import paper, scorecard
from vela.web import forward_api
from vela.web.scorecard_api import register_scorecard_routes

DAYS = pd.bdate_range("2026-01-05", periods=140).strftime("%Y-%m-%d")


def daily(price_returns, positions, symbol="AAPL", cost=0.0) -> pd.DataFrame:
    """Uzun biçimli günlük satırlar: i. günün getirisi (i-1). günün pozisyonuyla."""
    price_returns = np.asarray(price_returns, dtype=float)
    positions = np.asarray(positions, dtype=float)
    previous = np.concatenate([[0.0], positions[:-1]])
    strat = (1 + previous * price_returns) * (1 - cost * np.abs(positions - previous)) - 1
    return pd.DataFrame({"symbol": symbol, "date": DAYS[:len(positions)], "prev_position": previous,
                         "price_return": price_returns, "strat_return": strat})


def rng_returns(seed, n, scale=0.01):
    return np.random.default_rng(seed).normal(0.0, scale, n)


# --- hüküm ---


def test_short_record_is_early_and_shows_progress():
    line = scorecard.line_stats(daily(rng_returns(1, 21), np.ones(21)))
    assert line["days"] == 20  # ilk günün getirisi yok
    result = scorecard.judge(line, family=1)
    assert result["verdict"] == "erken"
    assert result["progress_3m"] == pytest.approx(20 / 63) and result["progress_6m"] == pytest.approx(20 / 126)


def test_clear_winner_loser_and_noise_are_told_apart():
    returns = rng_returns(2, 130)
    knows = np.concatenate([(returns[1:] > 0).astype(float), [0.0]])  # yarını bilen: sadece yükselişte uzun
    wrong = np.concatenate([(returns[1:] < 0).astype(float), [0.0]])  # hep yanlış tarafta
    noise = np.random.default_rng(3).integers(0, 2, 130).astype(float)
    verdicts = [scorecard.judge(scorecard.line_stats(daily(returns, pos)), family=3)["verdict"]
                for pos in (knows, wrong, noise)]
    assert verdicts == ["iyi", "kötü", "belirsiz"]


def test_buy_and_hold_itself_is_never_better_or_worse():
    line = scorecard.line_stats(daily(rng_returns(4, 130), np.ones(130)))
    assert line["excess_return"] == pytest.approx(0.0, abs=1e-12)
    assert scorecard.judge(line, family=1)["verdict"] == "belirsiz"


def test_more_lines_widen_the_interval():
    line = scorecard.line_stats(daily(rng_returns(5, 130), np.random.default_rng(6).integers(0, 2, 130)))
    one, many = scorecard.judge(line, family=1), scorecard.judge(line, family=20)
    assert many["excess_low"] < one["excess_low"] < one["excess_high"] < many["excess_high"]


def test_chance_verdicts_stay_rare_on_random_strategies():
    """Al-tut'la aynı beklenen getiri (fiyat eğilimsiz, pozisyon rastgele): 200 deneme × 5 satır; en az bir satıra 'iyi/kötü' denen deneme ≤ %8."""
    rng = np.random.default_rng(7)
    false_alarms = 0
    for _ in range(200):
        lines = []
        for _ in range(5):
            returns = rng.normal(0.0, 0.012, 130)  # beklenen fark 0 (pozisyon rastgele)
            lines.append(scorecard.line_stats(daily(returns, rng.integers(0, 2, 130))))
        verdicts = [scorecard.judge(line, family=5)["verdict"] for line in lines]
        false_alarms += any(v in ("iyi", "kötü") for v in verdicts)
    assert false_alarms / 200 <= 0.08


# --- isabet ---


def test_hit_rate_counts_only_days_in_position():
    returns = np.array([0.0, 0.01, -0.02, 0.03, 0.01, -0.01])
    positions = np.array([1, 1, 0, 0, 1, 1], dtype=float)  # pozisyonda geçen günler: 1, 2, 5 (önceki gün uzun)
    line = scorecard.line_stats(daily(returns, positions))
    assert (line["hit_days"], line["hits"]) == (3, 1)  # +%1 isabet, −%2 ve −%1 değil
    low, high = line["hit_low"], line["hit_high"]
    assert 0 < low < 1 / 3 < high < 1


def test_short_position_hits_on_falling_days():
    line = scorecard.line_stats(daily([0.0, -0.01, -0.02, 0.01], [-1, -1, -1, 0]))
    assert (line["hit_days"], line["hits"]) == (3, 2)


# --- kaynaklar ---


def _utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def test_paper_line_matches_paper_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path))
    tracking = paper.add_tracking(strategy_file="s", name="S", code="x", symbols=["AAPL", "THYAO.IS"], source="L",
                                  now=_utc("2026-11-01 12:00"))
    rows = []
    for symbol, closes, positions in (("AAPL", [100, 102, 101, 105], [1, 1, 0, 1]),
                                      ("THYAO.IS", [50, 49, 51, 52], [0, 1, 1, 1])):
        for i, day in enumerate(DAYS[:4]):
            rows.append({"takip": tracking["id"], "symbol": symbol, "date": day, "position": positions[i],
                         "close": closes[i], "prev_date": DAYS[i - 1] if i else "",
                         "prev_close": closes[i - 1] if i else "", "recorded_at": "t", "late": False})
    paper._append_rows(rows)
    journal = paper.read_journal(tracking["id"])
    (line,) = scorecard.paper_lines([tracking], paper.read_journal())
    assert line["kind"] == "kagit" and line["name"] == "S" and line["source"] == "L"
    assert line["strat_return"] == pytest.approx(paper.summary(tracking, journal)["paper_return"])
    bench = np.mean([105 / 100 - 1, 52 / 50 - 1])
    assert line["bench_return"] == pytest.approx(bench)
    assert line["days"] == 3 and line["symbols"] == 2


def test_journal_lines_match_forward_summary(tmp_path):
    path = tmp_path / "gunluk.csv"
    p = '"{""fast"": 50, ""slow"": 200}"'
    path.write_text("\n".join([
        "asof,ticker,strategy,params,position,close,prev_date,prev_close,code_version,recorded_at",
        f"2026-12-01,AAPL,ma_crossover,{p},1.0,100.0,2026-11-30,99.0,v,t",
        f"2026-12-01,MSFT,ma_crossover,{p},0.0,200.0,2026-11-30,199.0,v,t",
        f"2026-12-02,AAPL,ma_crossover,{p},1.0,110.0,2026-12-01,100.0,v,t",
        f"2026-12-02,MSFT,ma_crossover,{p},1.0,220.0,2026-12-01,200.0,v,t",
        f"2026-12-03,AAPL,ma_crossover,{p},0.0,121.0,2026-12-02,110.0,v,t",
        f"2026-12-03,MSFT,ma_crossover,{p},1.0,209.0,2026-12-02,220.0,v,t",
    ]) + "\n", encoding="utf-8")
    (line,) = scorecard.journal_lines(path)
    (expected,) = forward_api.summarize(path)["strategies"]
    assert line["kind"] == "sabit" and line["name"] == expected["title"]
    assert line["strat_return"] == pytest.approx(expected["strat_return"])
    assert line["bench_return"] == pytest.approx(expected["bench_return"])
    assert line["days"] == 2 and line["symbols"] == 2
    assert (line["hit_days"], line["hits"]) == (3, 2)  # AAPL +%10, +%10; MSFT −%5


def test_missing_journal_gives_no_lines(tmp_path):
    assert scorecard.journal_lines(tmp_path / "yok.csv") == []


# --- zincirler ---


def test_chain_summary_counts_by_source():
    rows = ([{"source": "gemini", "status": "tutuyor", "n": 60, "lift": 0.1, "p_value": 1e-6}] * 2
            + [{"source": "gemini", "status": "tutmuyor", "n": 60, "lift": 0.0, "p_value": 0.8}] * 6
            + [{"source": "gemini", "status": "bekliyor", "n": 5, "lift": 0.0, "p_value": None}] * 3
            + [{"source": "elle", "status": "hata"}])
    summary = scorecard.chain_summary(rows)
    assert summary["chance_rate"] == pytest.approx(0.025)
    gemini = next(item for item in summary["sources"] if item["source"] == "gemini")
    assert (gemini["total"], gemini["tutuyor"], gemini["tutmuyor"], gemini["bekliyor"]) == (11, 2, 6, 3)
    assert gemini["decided"] == 8 and gemini["rate"] == pytest.approx(0.25)
    assert gemini["low"] < 0.25 < gemini["high"]
    other = next(item for item in summary["sources"] if item["source"] == "elle")
    assert other["hata"] == 1 and other["rate"] is None
    assert summary["total"] == 12
    assert "şanstan" in summary["text"]  # Nedensellik → Zincir karnesi ile aynı özet


def test_chain_summary_uses_corrected_result_like_the_causal_page():  # G-206
    """Tek başına p < 0,05 ama izlenen bütün zincirlerle düzeltilince geçemeyen "zayıf" sayılır, "tutuyor" değil."""
    rows = ([{"source": "gemini", "status": "tutmuyor", "n": 60, "lift": 0.0, "p_value": 0.9}] * 40
            + [{"source": "gemini", "status": "tutuyor", "n": 60, "lift": 0.1, "p_value": 0.03}])
    (gemini,) = scorecard.chain_summary(rows)["sources"]
    assert gemini["tutuyor"] == 0 and gemini["zayif"] == 1 and gemini["tutmuyor"] == 40
    assert gemini["decided"] == 41 and gemini["rate"] == 0


# --- API ---


def test_api_scorecard_and_chains(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path / "kagit"))
    monkeypatch.setenv("VELA_ILERI_DOSYASI", str(tmp_path / "yok.csv"))
    state = {"rows": [{"source": "gemini", "status": "bekliyor"}]}

    def rows():
        return state["rows"]

    app = FastAPI()
    register_scorecard_routes(app, chain_rows=rows)
    client = TestClient(app)
    paper.add_tracking(strategy_file="s", name="S", code="x", symbols=["AAPL"], source="AAPL",
                       now=_utc("2026-11-01 12:00"))
    body = client.get("/api/karne").json()
    assert body["min_days"] == 63 and body["goal_days"] == 126
    (line,) = body["lines"]
    assert line["name"] == "S" and line["days"] == 0 and line["verdict"] == "erken"
    assert body["notes"]
    chains = client.get("/api/karne/zincirler").json()
    assert chains["available"] and chains["total"] == 1 and chains["sources"][0]["bekliyor"] == 1
    assert "Henüz hükmü verilen zincir yok" in chains["text"]
    state["rows"] = None
    missing = client.get("/api/karne/zincirler").json()
    assert not missing["available"] and missing["sources"] == [] and "Veriyi hazırla" in missing["message"]


def test_app_serves_scorecard_and_reports_missing_causal_table(tmp_path, monkeypatch):
    from vela.web.app import create_app

    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path / "kagit"))
    monkeypatch.setenv("VELA_ILERI_DOSYASI", str(tmp_path / "yok.csv"))
    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path / "nedensellik"))
    client = TestClient(create_app(store_root=tmp_path / "depo", results_db=tmp_path / "s.sqlite"))
    assert client.get("/api/karne").json()["lines"] == []
    missing = client.get("/api/karne/zincirler")
    assert missing.status_code == 200 and not missing.json()["available"]
    assert "Veriyi hazırla" in missing.json()["message"]


def test_workspace_chain_rows_measure_the_real_forward_log(tmp_path, monkeypatch):
    """Nedensellik sekmesiyle aynı ölçüm: ileri kayıttaki zincir sonraki olaylarla 'tutuyor' sayılır."""
    from test_causal_propose import CHAIN, _panel, _symbols

    from vela.causal import forward, propose, workspace
    from vela.web.scorecard_api import workspace_chain_rows

    monkeypatch.setenv("VELA_NEDENSELLIK_DIR", str(tmp_path))
    log = forward.ForwardLog(workspace.folder() / forward.FILE)
    spec = propose.normalize(CHAIN)["spec"]
    log.add_chain(spec, source="gemini", label="m", trial_id=1, start="2018-01-01")
    log.add_chain(spec, source="gemini", label="m", trial_id=2, start="2023-12-01")  # henüz az olay

    class Work:
        symbols = _symbols()

        def load(self):
            return _panel(link=0.9, seed=2)

    summary = scorecard.chain_summary(workspace_chain_rows(Work())())
    (gemini,) = summary["sources"]
    assert (gemini["tutuyor"], gemini["bekliyor"], gemini["decided"]) == (1, 1, 1)


def test_hit_interval_uses_days_not_symbol_days_when_symbols_move_together():
    returns = rng_returns(8, 80)
    one = scorecard.line_stats(daily(returns, np.ones(80)))
    many = scorecard.line_stats(pd.concat([daily(returns, np.ones(80), symbol=s) for s in "ABCDEFGHIJ"]))
    assert many["hit_rate"] == pytest.approx(one["hit_rate"]) and many["hit_days"] == 10 * one["hit_days"]
    assert (many["hit_low"], many["hit_high"]) == pytest.approx((one["hit_low"], one["hit_high"]))


def test_fixed_line_follows_forward_table_when_a_ticker_stops_early(tmp_path):
    path = tmp_path / "gunluk.csv"
    rows = ["asof,ticker,strategy,params,position,close,prev_date,prev_close,code_version,recorded_at"]
    days = ["2026-12-01", "2026-12-02", "2026-12-03"]
    for ticker, closes in (("AAPL", [100.0, 110.0, 121.0]), ("MSFT", [200.0, 100.0])):  # MSFT son gün yok
        for i, close in enumerate(closes):
            previous = (days[i - 1], closes[i - 1]) if i else ("", "")
            rows.append(f'{days[i]},{ticker},macd,"{{}}",1.0,{close},{previous[0]},{previous[1]},v,t')
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    (line,) = scorecard.journal_lines(path)
    (expected,) = forward_api.summarize(path)["strategies"]
    assert line["strat_return"] == pytest.approx(expected["strat_return"])
    assert line["bench_return"] == pytest.approx(expected["bench_return"])


# --- G-1010: sonucun kanıt sayılması için gereken süre ------------------------------------------------------------------


def test_needed_time_matches_the_hand_calculated_power():
    # Tek satır, %95 güven, %80 güç: ((1,960 + 0,842) / 1)² = 7,85 yıl; 6 ayda Φ(√0,5 − 1,960) = %10,5
    part = scorecard.evidence(1)
    assert part["needed_years"] == pytest.approx(7.849, abs=0.01)
    assert part["chance_6m"] == pytest.approx(0.105, abs=0.001)
    assert part["family"] == 1 and part["year_days"] == 252


def test_needed_time_grows_with_the_number_of_lines_judged_together():
    years = [scorecard.evidence(n)["needed_years"] for n in (1, 2, 5, 20)]
    assert years == sorted(years) and years[2] == pytest.approx(11.68, abs=0.02)
    assert scorecard.evidence(5)["chance_6m"] < scorecard.evidence(1)["chance_6m"]
    assert scorecard.evidence(0) == scorecard.evidence(1)


def test_needed_time_agrees_with_the_verdict_on_simulated_records():
    """Bilgi oranı 1 olan strateji: hüküm 6 ayda ~%10, gereken sürede ~%80 olasılıkla "iyi" çıkar."""
    rng = np.random.default_rng(7)
    part = scorecard.evidence(1)
    for days, expected in ((126, part["chance_6m"]), (round(part["needed_years"] * 252), 0.8)):
        excess = rng.normal(1 / 252, 1 / np.sqrt(252), (2000, days))
        se = excess.std(axis=1, ddof=1) / np.sqrt(days)
        good = [scorecard.judge({"days": days, "excess_mean": m, "excess_se": s}, 1)["verdict"] == "iyi"
                for m, s in zip(excess.mean(axis=1), se)]
        assert np.mean(good) == pytest.approx(expected, abs=0.03)


def test_scorecard_answer_carries_the_needed_time(tmp_path):
    body = scorecard.scorecard([], pd.DataFrame(), tmp_path / "yok.csv")
    assert body["evidence"] == scorecard.evidence(body["family"])
