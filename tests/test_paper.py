"""Kağıt işlem kaydı (07.12, Yağız: "sinyaller canlı kaydedilip backtestle karşılaştırılsın"). Ağa çıkılmaz.

Bitme şartı:
- Bir gün ancak piyasa kapandıktan sonra (kesinleşince) ve takipten sonra kapandıysa kaydedilir; aynı gün iki kez
  yazılmaz; uygulama kapalıyken kaçan günler sonradan yazılır ve "geç" işaretlenir.
- Her günün sinyali sadece o güne kadarki veriyle hesaplanır: dürüst stratejide kağıt sonuç backtestle aynıdır
  (uyuşmayan gün 0); geleceğe bakan stratejide uyuşmayan günler ve getiri farkı görünür.
- İşlem listesi pozisyonun değiştiği günlerdir (kapanış fiyatıyla); BIST hissesinde kısa pozisyon yoktur.
- API: takip başlatma (sembol ya da liste), kontrol, ayrıntı, durdurma, silme; kayıtlı kod değişince takip eski
  kodla sürer ve not düşülür.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.forward import paper
from vela.strategies.python_strategy import compile_strategy
from vela.ui import saved_strategies, watchlists
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
INDEX = pd.bdate_range("2026-10-01", "2026-12-07", name="date")
# Dalgalı fiyat: ortalama kesişimleri birkaç kez değişsin.
CLOSE = 100 + 10 * np.sin(np.arange(len(INDEX)) / 4.0) + np.arange(len(INDEX)) * 0.05

HONEST = '@strateji(ad="Ortalama üstü", parametreler={"n": 5})\ndef o(f, g, p):\n    return f.close > g.sma(p.n), f.close < g.sma(p.n)\n'
PEEK = '@strateji(ad="Yarını bilen")\ndef y(f, g, p):\n    return f.close.shift(-1) > f.close, f.close.shift(-1) < f.close\n'
SHORT = '@strateji(ad="Hep kısa", yon="kisa")\ndef k(f, g, p):\n    return f.close > 0, f.close < 0\n'


def frame(ticker="AAPL", end=None) -> pd.DataFrame:
    df = pd.DataFrame({"open": CLOSE, "high": CLOSE * 1.01, "low": CLOSE * 0.99, "close": CLOSE, "volume": 1.0},
                      index=INDEX)
    return df if end is None else df.loc[:end]


def test_simultaneous_changes_do_not_lose_a_tracking(tmp_path, monkeypatch):
    """G-1395: takip dosyası oku-değiştir-yaz; aynı anda gelen ekleme, durdurma ve silme birbirinin kaydını ezmez."""
    monkeypatch.setenv("VELA_KAGIT_DIR", str(tmp_path / "kagit"))

    def add(name):
        return paper.add_tracking(strategy_file=name, name=name, code="x", symbols=["AAPL"], source="AAPL")["id"]

    stopped, deleted = add("durdurulan"), add("silinen")
    read = paper._read_store

    def slow_read():
        data = read()
        time.sleep(0.02)  # okuma ile yazma arasına öteki istek girebilsin
        return data

    monkeypatch.setattr(paper, "_read_store", slow_read)
    with ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(add, f"yeni{number}") for number in range(6)]
        jobs += [pool.submit(paper.set_active, stopped, False), pool.submit(paper.delete_tracking, deleted)]
        for job in jobs:
            job.result()
    trackings = {t["name"]: t for t in paper.list_trackings()}
    assert set(trackings) == {"durdurulan", *(f"yeni{number}" for number in range(6))}
    assert len({t["id"] for t in trackings.values()}) == 7
    assert trackings["durdurulan"]["active"] is False


def runner(code, frames, params=None, **kwargs):
    strategy = compile_strategy(code)
    return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
            "positions": {key: strategy.positions(df) for key, df in frames.items()}, "errors": {}, "lookahead": {}}


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def track(code=HONEST, symbols=("AAPL",), created="2026-11-02 12:00"):
    return paper.add_tracking(strategy_file="s", name="S", code=code, symbols=list(symbols), source=",".join(symbols),
                              now=utc(created))


# --- kapanış ve kesinleşme ---


def test_close_times_follow_each_market():
    assert paper.close_time("THYAO.IS", "2026-12-07") == utc("2026-12-07 15:10")  # İstanbul 18:10
    assert paper.close_time("AAPL", "2026-12-07") == utc("2026-12-07 21:00")  # New York 16:00 (kış)
    assert paper.close_time("AAPL", "2026-07-07") == utc("2026-07-07 20:00")  # yaz saati


def test_only_final_days_after_tracking_start_are_recorded_once():
    tracking = track(created="2026-12-01 12:00")  # 1 Aralık ABD kapanışından önce
    first = paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-07 21:10"))
    days = paper.read_journal(tracking["id"])["date"].tolist()
    assert days == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]  # 7 Aralık henüz kesin değil
    assert first["recorded"] == 4
    again = paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-07 21:40"))
    assert again["recorded"] == 1
    journal = paper.read_journal(tracking["id"])
    assert journal["date"].tolist()[-1] == "2026-12-07"
    assert journal["late"].tolist() == [True, True, True, True, False]  # kaçan günler geç, 7 Aralık zamanında
    assert paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-07 23:00"))["recorded"] == 0


def test_day_that_closed_before_tracking_is_not_recorded():
    tracking = track(created="2026-12-04 22:00")  # 4 Aralık kapanışından sonra
    paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-07 21:40"))
    assert paper.read_journal(tracking["id"])["date"].tolist() == ["2026-12-07"]


def test_each_day_sees_only_data_up_to_that_day():
    seen = []

    def spy(code, frames):
        seen.extend((key, df.index[-1].strftime("%Y-%m-%d")) for key, df in frames.items())
        return runner(code, frames)

    tracking = track(created="2026-12-02 12:00")
    paper.record_tracking(tracking, lambda s: frame(s), spy, now=utc("2026-12-07 22:00"))
    assert all(key.endswith(last) for key, last in seen) and len(seen) == 4


# --- karşılaştırma ---


def test_honest_strategy_matches_backtest():
    tracking = track(created="2026-10-15 12:00")
    paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-08 00:00"))
    result = paper.compare(tracking, lambda s: frame(s), runner)
    assert result["days"] > 30 and result["mismatch_days"] == 0 and result["mismatches"] == []
    assert result["paper_return"] == pytest.approx(result["backtest_return"], abs=1e-12)
    assert result["trades"], "pozisyon birkaç kez değişmeli"
    trade = result["trades"][-1]  # en eski işlem: nakitten giriş
    assert trade["from"] == 0 and trade["to"] == 1 and trade["price"] == pytest.approx(
        frame().at[pd.Timestamp(trade["date"]), "close"])


def test_peeking_strategy_shows_mismatches_and_return_gap():
    tracking = track(code=PEEK, created="2026-10-15 12:00")
    paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-08 00:00"))
    result = paper.compare(tracking, lambda s: frame(s), runner)
    # Kayıt anında yarın bilinmez (pozisyon 0); bugünkü veriyle backtest yarını bilir.
    assert result["mismatch_days"] >= 3  # yön değiştirdiği her dönüşte
    assert result["backtest_return"] > result["paper_return"] + 0.01
    assert result["symbols_detail"][0]["mismatch_days"] == result["mismatch_days"]


def test_bist_stock_has_no_short_position_and_costs_are_charged():
    short = track(code=SHORT, symbols=("THYAO.IS",), created="2026-11-02 12:00")
    paper.record_tracking(short, lambda s: frame(s), runner, now=utc("2026-12-08 00:00"))
    assert set(paper.read_journal(short["id"])["position"]) == {0.0}

    usa = track(code=SHORT, symbols=("AAPL",), created="2026-11-02 12:00")
    paper.record_tracking(usa, lambda s: frame(s), runner, now=utc("2026-12-08 00:00"))
    rows = paper.read_journal(usa["id"])
    assert set(rows["position"]) == {-1.0}
    positions, returns = paper.paper_series(rows)
    gross = 1 - np.prod(1 + returns[1:])  # G-1070: satılan adet sabit
    assert paper.summary(usa)["paper_return"] < gross  # giriş maliyeti düşüldü


def test_failing_symbol_does_not_stop_others():
    def read(symbol):
        if symbol == "MSFT":
            raise ValueError("indirilemedi")
        return frame(symbol)

    tracking = track(symbols=("AAPL", "MSFT"), created="2026-12-01 12:00")
    result = paper.record_tracking(tracking, read, runner, now=utc("2026-12-07 22:00"))
    assert result["errors"] == {"MSFT": "indirilemedi"}
    assert set(paper.read_journal(tracking["id"])["symbol"]) == {"AAPL"}


# --- API ---


@pytest.fixture
def client(tmp_path):
    clock = {"now": utc("2026-11-02 12:00")}
    app = create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite", research_runner=runner, paper_clock=lambda: clock["now"])
    c = TestClient(app, base_url=BASE)
    c.clock = clock
    saved_strategies.save_strategy(HONEST)
    return c


def test_api_start_check_detail_stop_delete(client):
    file = saved_strategies.list_strategies()[0]["file"]
    started = client.post("/api/paper", json={"strategy": file, "symbol": "AAPL"}, headers=OWN)
    assert started.status_code == 200, started.text
    tracking = started.json()
    assert tracking["name"] == "Ortalama üstü" and tracking["symbols"] == ["AAPL"] and tracking["days"] == 0

    client.clock["now"] = utc("2026-12-01 23:00")
    checked = client.post("/api/paper/check", headers=OWN).json()
    assert checked["recorded"] > 15 and checked["errors"] == {}
    listed = client.get("/api/paper").json()
    item = listed["trackings"][0]
    assert item["last"] == "2026-12-01" and item["paper_return"] is not None and item["code_note"] is None
    assert listed["notes"]

    detail = client.get(f"/api/paper/{tracking['id']}").json()
    assert detail["mismatch_days"] == 0 and detail["backtest_return"] == pytest.approx(detail["paper_return"])
    assert detail["symbols_detail"][0]["symbol"] == "AAPL" and detail["trades"]

    assert client.post(f"/api/paper/{tracking['id']}/active", json={"active": False}, headers=OWN).json()["active"] is False
    client.clock["now"] = utc("2026-12-07 23:00")
    assert client.post("/api/paper/check", headers=OWN).json()["recorded"] == 0  # durdurulan takip yazmaz

    assert client.delete(f"/api/paper/{tracking['id']}", headers=OWN).json() == {"deleted": tracking["id"]}
    assert client.get("/api/paper").json()["trackings"] == []
    assert paper.read_journal().empty


def test_api_list_tracking_and_changed_code_note(client):
    watchlists.save_watchlist("Kağıt listesi", ["AAPL", "MSFT"])
    file = saved_strategies.list_strategies()[0]["file"]
    tracking = client.post("/api/paper", json={"strategy": file, "universe": "Kağıt listesi"}, headers=OWN).json()
    assert tracking["symbols"] == ["AAPL", "MSFT"] and tracking["source"] == "Kağıt listesi"

    saved_strategies.save_strategy(HONEST.replace('"n": 5', '"n": 7'), overwrite=True)
    item = client.get("/api/paper").json()["trackings"][0]
    assert "değişti" in item["code_note"]
    assert paper.get_tracking(tracking["id"])["code"] == HONEST  # takip eski kodla sürer


def test_tracking_with_a_smoothed_series_does_not_start(client):
    # G-1030: geçmiş değerleri sonradan değişen seriyi kullanan stratejiyle yeni takip başlamaz
    saved_strategies.save_strategy('@strateji(ad="Güven")\ndef k(f, g, p):\n    x = g.is_guveni_de()\n    return x > 100, x < 100\n')
    smoothed = next(item["file"] for item in saved_strategies.list_strategies() if item["name"] == "Güven")
    refused = client.post("/api/paper", json={"strategy": smoothed, "symbol": "AAPL"}, headers=OWN)
    assert refused.status_code == 400 and "sonradan değiştiriyor" in refused.json()["detail"]


def test_api_errors(client):
    assert client.post("/api/paper", json={"strategy": "yok", "symbol": "AAPL"}, headers=OWN).status_code == 404
    file = saved_strategies.list_strategies()[0]["file"]
    assert client.post("/api/paper", json={"strategy": file}, headers=OWN).status_code == 400
    assert client.post("/api/paper", json={"strategy": file, "symbol": "YOKBOYLE"}, headers=OWN).status_code == 404
    assert client.post("/api/paper", json={"strategy": file, "symbol": "AAPL"},
                       headers={"Origin": "https://kotu.example"}).status_code == 403
    assert client.get("/api/paper/99").status_code == 404
    assert client.delete("/api/paper/99", headers=OWN).status_code == 404


# --- G-807: Strateji fikirleri → Kayıtlı stratejiler → "Takibe al" (Yağız 18.12) ---


def test_api_tracks_with_discovery_list_and_refuses_same_list_twice(client):
    code = "# Keşif listesi: Deneme | AAPL, MSFT\n" + HONEST.replace("Ortalama üstü", "Keşifli")
    file = saved_strategies.save_strategy(code)["file"]
    started = client.post("/api/paper", json={"strategy": file, "discovery": True}, headers=OWN)
    assert started.status_code == 200, started.text
    assert started.json()["symbols"] == ["AAPL", "MSFT"] and started.json()["source"] == "Deneme"

    again = client.post("/api/paper", json={"strategy": file, "discovery": True}, headers=OWN)
    assert again.status_code == 409 and "zaten takipte" in again.json()["detail"]
    other = client.post("/api/paper", json={"strategy": file, "symbol": "AAPL"}, headers=OWN)
    assert other.status_code == 200  # başka listede takip açılabilir

    client.post(f"/api/paper/{started.json()['id']}/active", json={"active": False}, headers=OWN)
    assert client.post("/api/paper", json={"strategy": file, "discovery": True}, headers=OWN).status_code == 200

    plain = saved_strategies.list_strategies()
    no_discovery = next(item["file"] for item in plain if item["file"] != file)
    missing = client.post("/api/paper", json={"strategy": no_discovery, "discovery": True}, headers=OWN)
    assert missing.status_code == 400 and "keşif listesi" in missing.json()["detail"]


def test_summary_has_buy_and_hold_return_for_the_same_days():
    tracking = track(symbols=("AAPL", "MSFT"))
    for symbol in ("AAPL", "MSFT"):
        paper.record_tracking({**tracking, "symbols": [symbol]}, lambda s: frame(s), runner, now=utc("2026-12-01 23:00"))
    item = paper.summary(tracking)
    days = INDEX[(INDEX >= "2026-11-02") & (INDEX <= "2026-12-01")]
    expected = CLOSE[INDEX.get_loc(days[-1])] / CLOSE[INDEX.get_loc(days[0])] - 1.0
    assert item["bench_return"] == pytest.approx(expected)
    assert paper.summary(track(symbols=("SPY",)))["bench_return"] is None  # kayıt yokken


def test_api_list_tells_how_long_a_record_must_be(client):
    """G-1010: gereken süre, birlikte izlenen açık takiplerin sayısına göre."""
    from vela.forward.scorecard import evidence

    assert client.get("/api/paper").json()["evidence"] == evidence(1)
    file = saved_strategies.list_strategies()[0]["file"]
    first = client.post("/api/paper", json={"strategy": file, "symbol": "AAPL"}, headers=OWN).json()
    client.post("/api/paper", json={"strategy": file, "symbol": "MSFT"}, headers=OWN)
    assert client.get("/api/paper").json()["evidence"] == evidence(2)
    client.post(f"/api/paper/{first['id']}/active", json={"active": False}, headers=OWN)
    assert client.get("/api/paper").json()["evidence"] == evidence(1)
    # Günü kaydedilmiş takip durdurulsa da denenmiş sayılır: kötüleri durdurmak kalanı kanıta yaklaştırmaz
    client.post(f"/api/paper/{first['id']}/active", json={"active": True}, headers=OWN)
    client.clock["now"] = utc("2026-12-01 23:00")
    client.post("/api/paper/check", headers=OWN)
    client.post(f"/api/paper/{first['id']}/active", json={"active": False}, headers=OWN)
    assert client.get("/api/paper").json()["evidence"] == evidence(2)


def test_gap_of_a_stopped_tracking_is_not_counted():  # G-1092
    rows = pd.DataFrame({
        "symbol": "AAA", "date": ["2026-11-02", "2026-11-03", "2026-12-01", "2026-12-02"], "position": 1.0,
        "close": [100.0, 101.0, 150.0, 153.0], "prev_date": ["2026-10-30", "2026-11-02", "2026-11-30", "2026-12-01"],
        "prev_close": [99.0, 100.0, 149.0, 150.0]})
    resumes = ["2026-12-01T09:00:00+00:00"]
    assert np.allclose(paper.paper_series(rows, resumes)[1], [0.0, 0.01, 0.0, 0.02])  # 4 hafta durdu: +%48 yazılmaz
    # Durdurulmamış takipte kaynağın atladığı gün: pozisyon taşındı, hareket sayılır (GitHub günlüğü de böyle)
    assert np.allclose(paper.paper_series(rows)[1], [0.0, 0.01, 150 / 101 - 1, 0.02])
    assert np.allclose(paper.paper_series(rows, ["2026-10-01T09:00:00+00:00"])[1], [0.0, 0.01, 150 / 101 - 1, 0.02])
    tracking = {"id": 1, "name": "x", "strategy_file": "", "symbols": ["AAA"], "source": "", "created_at": "",
                "active": True, "stopped_at": None, "code_hash": "", "resumed_at": resumes[0], "code": ""}
    full = rows.assign(takip=1, recorded_at="", late=False)
    assert abs(paper.summary(tracking, full)["bench_return"] - (1.01 * 1.02 - 1)) < 1e-12


def test_stop_and_restart_keep_every_restart_time():
    tracking = track(created="2026-11-01 12:00")
    for stop, start in (("2026-11-05 10:00", "2026-11-10 10:00"), ("2026-11-20 10:00", "2026-12-01 10:00")):
        paper.set_active(tracking["id"], False, now=utc(stop))
        tracking = paper.set_active(tracking["id"], True, now=utc(start))
    assert [moment[:10] for moment in paper.resume_times(tracking)] == ["2026-11-10", "2026-12-01"]
    old = {"resumed_at": "2026-10-05T10:00:00+00:00"}  # eski sürümün kaydı: liste yok
    assert paper.resume_times(old) == ["2026-10-05T10:00:00+00:00"]


def test_detail_compares_paper_backtest_and_buy_and_hold_over_the_same_days(monkeypatch):
    days = pd.to_datetime(["2026-10-30", "2026-11-02", "2026-11-03", "2026-11-30", "2026-12-01", "2026-12-02"])
    prices = pd.DataFrame({"close": [99.0, 100.0, 101.0, 149.0, 150.0, 153.0]}, index=days)
    rows = pd.DataFrame({
        "takip": 1, "symbol": "AAPL", "date": ["2026-11-02", "2026-11-03", "2026-12-01", "2026-12-02"], "position": 1.0,
        "close": [100.0, 101.0, 150.0, 153.0], "prev_date": ["2026-10-30", "2026-11-02", "2026-11-30", "2026-12-01"],
        "prev_close": [99.0, 100.0, 149.0, 150.0], "recorded_at": "", "late": False})
    tracking = {"id": 1, "name": "x", "strategy_file": "", "symbols": ["AAPL"], "source": "", "created_at": "",
                "active": True, "stopped_at": None, "code_hash": "", "resumed_at": "2026-12-01T09:00:00+00:00", "code": ""}
    monkeypatch.setattr(paper, "read_journal", lambda tracking_id=None: rows)
    got = paper.compare(tracking, lambda s: prices, lambda code, frames: {"positions": {"AAPL": pd.Series(1.0, index=frames["AAPL"].index)}, "errors": {}})
    detail = got["symbols_detail"][0]
    assert abs(detail["bench_return"] - (1.01 * 1.02 - 1)) < 1e-12 and detail["mismatch_days"] == 0
    assert abs(detail["backtest_return"] - detail["paper_return"]) < 1e-12  # aynı pozisyon, aynı günler: aynı getiri


def test_two_checks_at_once_write_each_day_once():  # G-1092
    tracking = track(created="2026-12-01 12:00")
    held = {}

    def slow_runner(code, frames):  # ikinci kontrol, birincisi yazmadan önce günlüğü okumuş olur
        if not held:
            held["first"] = True
            paper.record_tracking(tracking, lambda s: frame(s), runner, now=utc("2026-12-07 21:10"))
        return runner(code, frames)

    outer = paper.record_tracking(tracking, lambda s: frame(s), slow_runner, now=utc("2026-12-07 21:10"))
    journal = paper.read_journal(tracking["id"])
    assert outer["recorded"] == 0 and len(journal) == 4 and not journal.duplicated(["takip", "symbol", "date"]).any()


def test_mixed_currency_list_says_so_even_without_cash_interest():  # G-1092
    from vela.web.assumptions import Assumptions
    from vela.web.portfolio_measure import MIXED_NOTE, portfolio_cash

    frames = {"AAPL": frame("AAPL"), "THYAO.IS": frame("THYAO.IS")}
    assert portfolio_cash(frames, Assumptions(), lambda s: frame(s))[2] == [MIXED_NOTE]
    assert portfolio_cash({"AAPL": frame("AAPL"), "MSFT": frame("MSFT")}, Assumptions(), lambda s: frame(s))[2] == []
    assert portfolio_cash(frames, Assumptions(currency="USD"), lambda s: frame(s))[2] == []


def test_detail_and_list_show_the_same_buy_and_hold(monkeypatch):
    """G-1198: ayrıntı kartı al-tut'u bugünkü veriden, liste kayıtlı kapanışlardan hesaplıyordu: iki ekranda iki değer.
    İkisi de kayıtlı kapanışları kullanır; bugünkü veriyle hesap ayrı alanda (`bench_today`) durur."""
    days = pd.to_datetime(["2026-10-30", "2026-11-02", "2026-11-03"])
    prices = pd.DataFrame({"close": [99.0, 100.0, 102.0]}, index=days)  # veri sonradan düzeltildi: 101 → 102
    rows = pd.DataFrame({
        "takip": 1, "symbol": "AAPL", "date": ["2026-11-02", "2026-11-03"], "position": 1.0, "close": [100.0, 101.0],
        "prev_date": ["2026-10-30", "2026-11-02"], "prev_close": [99.0, 100.0], "recorded_at": "", "late": False})
    tracking = {"id": 1, "name": "x", "strategy_file": "", "symbols": ["AAPL"], "source": "", "created_at": "",
                "active": True, "stopped_at": None, "code_hash": "", "code": ""}
    monkeypatch.setattr(paper, "read_journal", lambda tracking_id=None: rows)
    got = paper.compare(tracking, lambda s: prices, lambda code, frames: {"positions": {"AAPL": pd.Series(1.0, index=frames["AAPL"].index)}, "errors": {}})
    listed = paper.summary(tracking, rows)["bench_return"]
    assert got["bench_return"] == pytest.approx(listed) and got["symbols_detail"][0]["bench_return"] == pytest.approx(listed)
    assert got["bench_today"] == pytest.approx(102 / 100 - 1) and got["bench_today"] != pytest.approx(listed)


# --- G-2253: ilk okunan kapanış sonradan kesinleşir (BIST'te kapanış seansı) ---


def record_days(tracking, early=None, scale=1.0, last="2026-12-07"):
    """Her günü kendi akşamında kaydeder. `early`: {gün: o akşam okunan, henüz kesinleşmemiş kapanış}; `scale`: son günde bütün geçmişin
    ölçeği (temettü düzeltmesi)."""
    for day in INDEX[(INDEX >= "2026-12-01") & (INDEX <= last)]:
        seen = frame(end=day).copy()
        seen.loc[day, "close"] = (early or {}).get(f"{day:%Y-%m-%d}", seen.at[day, "close"])
        if day == INDEX[-1]:
            seen.loc[:INDEX[-2], "close"] *= scale
        paper.record_tracking(tracking, lambda _, seen=seen: seen, runner, now=day.to_pydatetime().replace(hour=22, tzinfo=UTC))


LONG = '@strateji(ad="Hep uzun")\ndef u(f, g, p):\n    return f.close > 0, f.close < 0\n'


def test_a_close_corrected_the_next_day_is_not_lost():
    exact = frame()["close"]
    tracking = track(code=LONG, created="2026-12-01 12:00")
    record_days(tracking, early={"2026-12-03": float(exact["2026-12-03"]) * 0.99})
    rows = paper.read_journal(tracking["id"])
    assert rows["close"].iloc[2] == pytest.approx(exact["2026-12-03"] * 0.99)  # yazılan satır değişmez
    _, returns = paper.paper_series(rows)
    assert returns[1:] == pytest.approx(exact.pct_change()["2026-12-02":].to_numpy())


def test_a_dividend_adjustment_is_not_taken_for_a_correction():
    """Temettüde geçmişin bütünü kayar: önceki günün kendi değişimi aynı kalır, düzeltme yoktur."""
    tracking = track(code=LONG, created="2026-12-01 12:00")
    record_days(tracking, scale=0.97)
    _, returns = paper.paper_series(paper.read_journal(tracking["id"]))
    expected = frame()["close"].pct_change()["2026-12-02":].to_numpy()
    assert returns[1:-1] == pytest.approx(expected[:-1])
    assert 1 + returns[-1] == pytest.approx((1 + expected[-1]) / 0.97)


@pytest.mark.parametrize("rows, total", [
    # (kapanış, önceki kapanış, ondan önceki): 2. günün kapanışı iki gün sonra düzeldi; 4. günün tabanı değişmedi
    ([(100, 100, 100), (99, 100, 100), (100, 99, 100), (100, 100, 100)], 1.0),
    # 2. gün kaynakta yoktu, 4. günün indirmesinde geldi (110): iki günlük hareket silinmez
    ([(100, 100, 100), (121, 100, 100), (121, 121, 110)], 1.21),
])
def test_other_changes_of_the_past_are_not_taken_for_a_correction(rows, total):
    days = [f"2026-12-0{day}" for day in range(1, len(rows) + 1)]
    table = pd.DataFrame(rows, columns=["close", "prev_close", "before_close"]).assign(date=days, prev_date=["", *days[:-1]], position=1.0)
    _, returns = paper.paper_series(table)
    assert np.prod(1 + returns) == pytest.approx(total)


def test_a_day_without_the_new_column_is_read_as_before():
    tracking = track(code=LONG, created="2026-12-01 12:00")
    record_days(tracking, early={"2026-12-03": 90.0})
    old = paper.read_journal(tracking["id"]).assign(before_close=np.nan)
    _, returns = paper.paper_series(old)
    assert returns[2] == pytest.approx(90.0 / frame()["close"]["2026-12-02"] - 1)


def test_intraday_fill_keeps_its_price_on_a_corrected_day():
    """Gün içi dolumlu günde yalnız dolumdan sonraki parça yeni kapanışa uzar."""
    tracking = track(code=LONG, created="2026-12-01 12:00")
    record_days(tracking, early={"2026-12-03": 90.0})
    rows = paper.read_journal(tracking["id"])
    exact = frame()["close"]
    rows.loc[2, "fills"] = json.dumps([["d", 95.0, 0.0, "kâr al"]])
    rows.loc[2:, "position"] = 0.0
    growth = paper.row_growth(rows, [], 0.0)
    assert growth[2] == pytest.approx(95.0 / exact["2026-12-02"]) and growth[3:] == pytest.approx(1.0)
