"""Hayatta kalma yanılgısı (güvenilirlik denetimi 2, 07.12): endeks üyelik geçmişi.

`veri/endeks_degisiklikleri.csv` (tarih, endeks, sembol, değişiklik "giris"/"cikis") günlük endeks kontrolüyle
dolar. Toplu testte endeks listesi seçilince eski üyeler de teste girer ve her sembol sadece üye olduğu günlerde
pozisyon alabilir. Kayıt başlamadan önceki günler için bugünkü üyeler kullanılır ve sonuç bunu not eder.
Ağa çıkılmaz.
"""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from vela.data import membership
from vela.strategies.python_strategy import compile_strategy, lookahead_dates
from vela.web.app import create_app

BASE = "http://127.0.0.1:8000"
OWN = {"Origin": BASE}
ALWAYS = '@strateji(ad="Hep içeride", parametreler={})\ndef h(f, g, p):\n    return f.close > 0, f.close < 0\n'


def write_events(path, lines):
    path.write_text("date,index,symbol,change\n" + "".join(line + "\n" for line in lines), encoding="utf-8")
    return path


def test_no_events_means_current_members_all_the_time(tmp_path):
    path = write_events(tmp_path / "e.csv", [])
    dates = pd.bdate_range("2020-01-01", periods=5)
    assert membership.member_mask("BIST30", "GARAN.IS", dates, current=True, path=path).all()
    assert not membership.member_mask("BIST30", "XYZ.IS", dates, current=False, path=path).any()
    assert membership.former_members("BIST30", path=path) == []


def test_mask_follows_entries_and_exits(tmp_path):
    path = write_events(tmp_path / "e.csv", [
        "2027-03-01,BIST30,OLD.IS,cikis",
        "2027-03-01,BIST30,NEW.IS,giris",
        "2027-06-01,BIST30,OLD.IS,giris",
    ])
    dates = pd.DatetimeIndex(["2027-02-26", "2027-03-01", "2027-04-01", "2027-06-01"])
    old = membership.member_mask("BIST30", "OLD.IS", dates, current=True, path=path)
    new = membership.member_mask("BIST30", "NEW.IS", dates, current=True, path=path)
    assert old.tolist() == [True, False, False, True]  # çıktı, sonra geri girdi
    assert new.tolist() == [False, True, True, True]   # girdiği günden beri
    other = membership.member_mask("BIST100", "OLD.IS", dates, current=False, path=path)
    assert not other.any()  # başka endeksin kaydı karışmaz


def test_former_members_are_those_whose_last_change_is_exit(tmp_path):
    path = write_events(tmp_path / "e.csv", [
        "2027-03-01,BIST30,OLD.IS,cikis",
        "2027-03-01,BIST30,BACK.IS,cikis",
        "2027-06-01,BIST30,BACK.IS,giris",
        "2027-03-01,BIST100,OTHER.IS,cikis",
    ])
    assert membership.former_members("BIST30", path=path) == ["OLD.IS"]


def test_note_mentions_bias_before_recording_start(tmp_path):
    path = write_events(tmp_path / "e.csv", [])
    note = membership.survivorship_note("MDAX", pd.Timestamp("2015-01-01"), path=path)
    assert "hayatta kalma" in note and membership.RECORDING_START in note
    # G-360: uyarı ölçülen sapmayı söyler (S&P 500, 2006–2025: bugünkü üyeler yılda ~5–7 puan fazla gösterdi)
    assert "S&P 500" in note and "5–7 puan" in note and "Sharpe" in note
    assert membership.survivorship_note("Benim listem", pd.Timestamp("2015-01-01"), path=path) is None
    assert membership.survivorship_note("MDAX", pd.Timestamp(membership.RECORDING_START), path=path) is None


def test_repository_file_exists_and_is_valid():
    events = membership.load_events()
    assert list(events.columns) == ["date", "index", "symbol", "change"]
    assert set(events["change"]) <= {"giris", "cikis"}


# --- Toplu test ------------------------------------------------------------------------------------------------

INDEX = pd.bdate_range("2016-01-01", "2023-12-29", name="date")


def frame(ticker):
    rng = np.random.default_rng(sum(map(ord, ticker)))
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(INDEX))))
    return pd.DataFrame({"open": close, "high": close * 1.004, "low": close * 0.996, "close": close,
                         "volume": 1000.0}, index=INDEX)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    events = write_events(tmp_path / "degisiklikler.csv", [
        "2018-01-02,BIST30,GARAN.IS,giris",     # GARAN 2018'den beri üye
        "2020-01-02,BIST30,BINHO.IS,cikis",     # BINHO 2020'de çıktı (bugün BIST 30'da değil)
    ])
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))

    def runner(code, frames, params=None, **kwargs):
        strategy = compile_strategy(code)
        return {"name": strategy.name, "params": strategy.params, "direction": strategy.direction,
                "positions": {s: strategy.positions(df) for s, df in frames.items()}, "errors": {},
                "lookahead": {s: lookahead_dates(strategy, frames[s]) for s in list(frames)[:1]}}

    app = create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite", research_runner=runner,
                     research_proposer=lambda keys: OneIdea())
    return TestClient(app, base_url=BASE)


def test_batch_uses_point_in_time_members(client):
    from vela.data.symbols import get_symbol
    assert "BIST30" not in get_symbol("BINHO.IS")["indices"]  # örnek: bugün BIST 30'da olmayan BIST hissesi
    response = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "BIST30", "cost_bps": 0},
                           headers=OWN)
    assert response.status_code == 200, response.text
    result = response.json()
    rows = {row["symbol"]: row for row in result["rows"]}
    assert "BINHO.IS" in rows  # eski üye teste girdi
    # BINHO çıkış gününün (2020-01-02) kapanışına kadar pozisyonda
    close = frame("BINHO.IS")["close"]
    held = close.loc[:"2020-01-02"]  # çıkış günü kapanışta satılır
    assert rows["BINHO.IS"]["total_return"] == pytest.approx(held.iloc[-1] / held.iloc[0] - 1, rel=1e-9)
    # GARAN 2018'den önce pozisyonsuz
    close = frame("GARAN.IS")["close"]
    assert rows["GARAN.IS"]["total_return"] == pytest.approx(close.iloc[-1] / close.loc["2018-01-02"] - 1, rel=1e-9)
    assert any("eski üye" in note for note in result["notes"])
    # G-360: sayfa uyarıyı belirgin kutuda göstersin diye ayrıca döner; G-995: 2017 öncesi üyelik tahmindir
    assert "tahmin" in result["survivorship"] and result["survivorship"] in result["notes"]


def test_user_list_has_no_membership_rule(client, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))
    assert client.put("/api/watchlists/Benim", json={"symbols": ["GARAN.IS"]}, headers=OWN).status_code == 200
    result = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "Benim", "cost_bps": 0},
                         headers=OWN).json()
    close = frame("GARAN.IS")["close"]
    assert result["rows"][0]["total_return"] == pytest.approx(close.iloc[-1] / close.iloc[0] - 1, rel=1e-9)
    assert not any("hayatta kalma" in note for note in result["notes"])
    assert result.get("survivorship") is None


# --- G-1160: toplu testin ve çapraz testin al-tut'u da sadece üyelik günlerinde ---------------------------------


@pytest.mark.parametrize("assumptions", [{}, {"cash": "none"}, {"execution": "next_open"},
                                         {"limits": "market", "costs": "market"}])
def test_always_long_strategy_equals_buy_and_hold_on_an_index_list(client, assumptions):
    """Her gün alımda kalan strateji al-tut'un kendisidir: endekse sonradan giren ya da çıkan sembolde de."""
    response = client.post("/api/strategy/batch", json={
        "code": ALWAYS, "universe": "BIST30", "cost_bps": 10, "cross": True, "assumptions": assumptions}, headers=OWN)
    assert response.status_code == 200, response.text
    result = response.json()
    rows = {row["symbol"]: row for row in result["rows"]}
    assert {"GARAN.IS", "BINHO.IS"} <= set(rows)
    for row in rows.values():
        assert row["bench_total_return"] == pytest.approx(row["total_return"], rel=1e-9), row["symbol"]
        assert row["bench_real_total_return"] == (row["real_total_return"] if row["real_total_return"] is None
                                                  else pytest.approx(row["real_total_return"], rel=1e-9))
    assert result["summary"]["beat"] == 0
    # Fark yoksa çapraz test "geride" demez: eşitlik ne yenme ne yenilmedir
    assert result["cross"]["verdict"] == "karisik" and result["cross"]["tied"] == result["cross"]["tested"]
    assert result["cross"]["median_excess_return"] == pytest.approx(0, abs=1e-9)
    assert any("al-tut da sadece" in note for note in result["notes"])


def test_locked_exit_day_delays_buy_and_hold_too(client, monkeypatch):
    """Çıkış günü taban kilitliyse strateji ertesi gün satar; al-tut da öyle (yoksa fark strateji başarısı sayılır)."""
    prices = frame("BINHO.IS")
    day = INDEX.get_loc(pd.Timestamp("2020-01-02"))
    # G-1102: 02.01.2020'de günlük sınır %20 idi (13.03.2020'ye kadar): taban −%20
    prices.iloc[day:, :4] *= 0.8 * prices["close"].iloc[day - 1] / prices["close"].iloc[day]
    prices.iloc[day, :4] = prices["close"].iloc[day]  # bütün gün tabanda
    original = frame
    monkeypatch.setitem(globals(), "frame", lambda ticker: prices if ticker == "BINHO.IS" else original(ticker))
    result = client.post("/api/strategy/batch", json={
        "code": ALWAYS, "universe": "BIST30", "cost_bps": 0,
        "assumptions": {"limits": "market", "cash": "none"}}, headers=OWN).json()
    row = {r["symbol"]: r for r in result["rows"]}["BINHO.IS"]
    sold_next_day = prices["close"].iloc[day + 1] / prices["close"].iloc[0] - 1
    assert row["total_return"] == pytest.approx(sold_next_day, rel=1e-9)
    assert row["bench_total_return"] == pytest.approx(sold_next_day, rel=1e-9)


def test_symbol_that_was_never_a_member_in_the_period_is_not_counted(client, tmp_path, monkeypatch):
    """Dönemde hiç üye olmayan hissede strateji de al-tut da sadece nakittir: çapraz testte eşitlik sayılmaz."""
    events = write_events(tmp_path / "yeni.csv", ["2024-06-03,BIST30,GARAN.IS,giris"])  # fiyatlar 2023'te bitiyor
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))
    rates = tmp_path / "faizler"
    rates.mkdir()
    (rates / "TRY.csv").write_text("date,annual_pct\n2015-01-01,8\n2018-09-14,24\n2021-01-01,17\n", encoding="utf-8")
    monkeypatch.setenv("VELA_FAIZ_DIR", str(rates))
    for cash in ("rate", "none"):
        result = client.post("/api/strategy/batch", json={
            "code": ALWAYS, "universe": "BIST30", "cross": True, "assumptions": {"cash": cash}}, headers=OWN).json()
        row = {r["symbol"]: r for r in result["rows"]}["GARAN.IS"]
        assert row["sharpe"] is None and row["bench_sharpe"] is None and row["beat"] is False
        assert result["cross"]["skipped"] == 1 and result["cross"]["tested"] == len(result["rows"]) - 1


def test_buy_and_hold_of_a_user_list_covers_the_whole_period(client, tmp_path, monkeypatch):
    monkeypatch.setenv("VELA_IZLEME_DOSYASI", str(tmp_path / "liste.json"))
    client.put("/api/watchlists/Benim", json={"symbols": ["GARAN.IS"]}, headers=OWN)
    result = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "Benim", "cost_bps": 0},
                         headers=OWN).json()
    close = frame("GARAN.IS")["close"]
    assert result["rows"][0]["bench_total_return"] == pytest.approx(close.iloc[-1] / close.iloc[0] - 1, rel=1e-9)
    assert not any("al-tut da sadece" in note for note in result["notes"])


# --- G-1032: araştırma oturumu ve al-tut da o günün üyeleriyle ----------------------------------------------------


def test_weights_and_benchmark_follow_the_members_of_the_day():
    from vela.research.evaluate import evaluate_candidate

    days = pd.bdate_range("2020-01-01", periods=9)
    frames = {"A": pd.DataFrame({"close": np.linspace(100, 108, 9)}, index=days),
              "GIREN": pd.DataFrame({"close": 100 * 2.0 ** np.arange(9)}, index=days),   # girmeden önce çok yükseldi
              "BATAN": pd.DataFrame({"close": [100.0, 90, 80]}, index=days[:3])}          # fiyatı bitti, sonra çıktı
    inside = {"A": np.ones(9, bool), "GIREN": days >= days[6], "BATAN": days < days[4]}
    positions = {name: pd.Series(inside[name][:len(frame)].astype(float), index=frame.index)
                 for name, frame in frames.items()}
    result = evaluate_candidate(frames, positions, 0.0, member=lambda name, dates: pd.Series(
        inside[name][days.get_indexer(dates)], index=dates))
    a, b = (frames[name]["close"].reindex(days).ffill().pct_change().fillna(0) for name in ("A", "BATAN"))
    giren = frames["GIREN"]["close"].pct_change().fillna(0)
    expected = pd.concat([(a + b)[1:5] / 2, a[5:7], (a + giren)[7:] / 2])
    assert result["benchmark"]["total_return"] == pytest.approx((1 + expected).prod() - 1)
    assert result["metrics"]["total_return"] == pytest.approx(result["benchmark"]["total_return"])
    rows = {row["symbol"]: row for row in result["details"]["symbols"]}  # sembol satırı da sadece üyelik günlerini sayar
    assert rows["GIREN"]["buy_hold"] == pytest.approx(rows["GIREN"]["strategy"]) == pytest.approx(3.0)
    assert rows["GIREN"]["exposure"] == 1.0


def test_stock_that_cannot_be_sold_on_the_exit_day_stays_until_it_is_sold():
    """Tabanda kilitli günde endeksten çıkan hissenin zararı hesaptan silinmez (G-169 kuralı üyelikle de geçerli)."""
    from vela.web.assumptions import Assumptions
    from vela.web.portfolio_measure import evaluate_universe

    days = pd.bdate_range("2021-01-01", periods=8)  # G-1102: günlük sınırın %10 olduğu yıllar

    def bars(close):
        close = np.asarray(close, dtype=float)
        return pd.DataFrame({"open": close * 1.02, "high": close * 1.03, "low": close, "close": close, "volume": 1e6},
                            index=days)

    frames = {"THYAO.IS": bars([100.0] * 8), "GARAN.IS": bars([100, 100, 100, 90, 81, 81, 81, 81])}  # 4. ve 5. gün taban
    inside = {"THYAO.IS": np.ones(8, bool), "GARAN.IS": days < days[3]}  # ilk taban günü endeksten çıktı
    result = evaluate_universe(
        frames, {name: pd.Series(1.0, index=days) for name in frames}, 0.0,
        Assumptions(limits="market"), lambda symbol: frames[symbol],
        member=lambda name, dates: pd.Series(inside[name][days.get_indexer(dates)], index=dates))
    assert result["metrics"]["total_return"] == pytest.approx(0.95 * 0.95 - 1)  # %10 düşüşlerin ikisinde de yarı pay
    assert result["benchmark"]["total_return"] == pytest.approx(0.95 - 1)


class OneIdea:
    model, usage = "sahte", {}

    def propose(self, request, history, count):
        return [] if history else [ALWAYS]


def research_on(client, name):
    import time
    started = client.post("/api/research/start", json={"request": "x", "universe": name, "budget": 1, "cost_bps": 0},
                          headers=OWN)
    assert started.status_code == 200, started.text
    for _ in range(600):
        data = client.get(f"/api/research/{started.json()['session_id']}").json()
        if data["session"]["status"] != "calisiyor":
            assert data["session"]["status"] == "bitti", data["session"]["message"]
            return data
        time.sleep(0.05)
    raise AssertionError("Araştırma bitmedi")


def test_research_on_an_index_list_uses_the_members_of_the_day(client, monkeypatch):
    monkeypatch.delitem(membership.HISTORY_START, "BIST30")  # geçmişi olmayan liste gibi: uyarı da beklenir (G-995)
    data = research_on(client, "BIST30")
    session, result = data["session"], data["candidates"][0]["result"]
    assert session["former"] == ["BINHO.IS"] and "BINHO.IS" not in session["universe"]  # keşif listesi bugünkü üyeler
    assert any("1 eski üye teste girdi" in note for note in result["notes"])
    assert any("hayatta kalma" in note for note in result["notes"])
    batch = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "BIST30", "cost_bps": 0},
                        headers=OWN).json()["summary"]
    assert result["metrics"]["total_return"] == pytest.approx(batch["portfolio"]["total_return"])
    assert result["benchmark"]["total_return"] == pytest.approx(batch["benchmark"]["total_return"])
    assert result["metrics"]["total_return"] == pytest.approx(result["benchmark"]["total_return"])  # hep içeride = al-tut
    symbols = {row["symbol"]: row for row in result["details"]["symbols"]}
    held = pd.Series(INDEX <= "2020-01-01", index=INDEX).sum()
    assert symbols["BINHO.IS"]["days_held"] == held


def test_universe_list_tells_which_lists_have_membership_history(client):
    since = {row["name"]: row["history_since"] for row in client.get("/api/research/universes").json()}
    counts = {row["name"]: (row["count"], row["tested"]) for row in client.get("/api/research/universes").json()}
    assert counts["BIST30"][1] == counts["BIST30"][0] + 1  # süre tahmini eski üyeyi de sayar
    assert counts["Emtia"][0] == counts["Emtia"][1]
    assert since["DAX40"] == "2000-01-01" and since["SP500"] == "1996-01-02" and since["Emtia"] is None


def test_strategy_mix_shares_the_sleeve_among_the_members_of_the_day(client):
    result = client.post("/api/strategy/portfolio", json={"cost_bps": 0, "sleeves": [
        {"code": ALWAYS, "universe": "BIST30"}, {"code": ALWAYS, "symbol": "AKBNK.IS"}]}, headers=OWN)
    assert result.status_code == 200, result.text
    batch = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "BIST30", "cost_bps": 0},
                        headers=OWN).json()["summary"]
    sleeve = result.json()["sleeves"][0]
    assert sleeve["metrics"]["total_return"] == pytest.approx(batch["portfolio"]["total_return"])
    assert sleeve["benchmark"]["total_return"] == pytest.approx(batch["benchmark"]["total_return"])


def test_sessions_before_the_rule_and_own_picks_keep_their_calculation(client, tmp_path):
    from vela.research import store
    from vela.web.universe import session_universe

    db = str(tmp_path / "sonuc.sqlite")
    old = store.get_session(db, store.create_session(db, "x", ["GARAN.IS"], "BIST30", 1, 0.0))
    assert old["former"] is None and session_universe(old).member is None
    assert session_universe({**old, "former": []}).member is not None
    store.create_session(db, "x", ["GARAN.IS"], "BIST30", 1, 0.0, source="sablon", former=[])
    session = store.list_sessions(db)[0]["id"]
    store.add_candidate(db, session, "a", "kod", error="hata")
    assert store.tried_codes(db, ["GARAN.IS"], "sablon", []) == {"kod"}
    assert store.tried_codes(db, ["GARAN.IS"], "sablon") == set()


# --- G-361/G-362: S&P 500 ve DAX geçmiş üyeliği --------------------------------------------------------------


def test_lists_with_loaded_history_need_no_bias_note_after_history_start(tmp_path):
    path = write_events(tmp_path / "e.csv", [])
    assert "SP500" in membership.INDEX_TAGS
    assert membership.survivorship_note("SP500", pd.Timestamp("2005-01-03"), path=path) is None
    assert membership.survivorship_note("DAX40", pd.Timestamp("2005-01-03"), path=path) is None
    note = membership.survivorship_note("DAX40", pd.Timestamp("1995-01-02"), path=path)
    assert "2000-01-01" in note and "hayatta kalma" in note  # geçmişten önce başlayan test yine uyarılır
    assert "2026-12-07" in membership.survivorship_note("MDAX", pd.Timestamp("2005-01-03"), path=path)


def test_former_members_since_and_missing_note(tmp_path):
    path = write_events(tmp_path / "e.csv", [
        "1998-03-02,SP500,GONE1,cikis",
        "2012-05-01,SP500,GONE2,cikis",
        "2012-05-01,SP500,NEW,giris",
    ])
    assert membership.former_members("SP500", path=path) == ["GONE1", "GONE2"]
    assert membership.former_members("SP500", path=path, since=pd.Timestamp("2010-01-04", tz="America/New_York")) == ["GONE2"]
    note = membership.missing_former_note("SP500", ["GONE2"])
    assert "1 eski üyenin fiyatı bulunamadı (GONE2)" in note and "iyimser" in note
    assert membership.missing_former_note("SP500", []) is None
    assert membership.missing_former_note("MDAX", ["X.DE"]) is None  # geçmişi yüklenmemiş liste: ilk not yeter


def _counts(index: str, days: list[str], events, catalog) -> dict[str, int]:
    """Her gün için üye sayısı. Sembol başına bir kez hesaplanır (eskiden gün başına ayrı: 13.12, G-700)."""
    current = {row.symbol for row in catalog.itertuples() if index in list(row.indices)}
    own = events[events["index"] == index]
    dates = pd.DatetimeIndex(days)
    total = pd.Series(0, index=dates)
    for symbol in set(own["symbol"]) | current:
        total += membership.member_mask(index, symbol, dates, current=symbol in current, events=own).astype(int)
    return dict(zip(days, total.tolist()))


def test_repository_history_rebuilds_plausible_member_counts():
    """Geçmiş kayıtlarla her tarihte endeks büyüklüğü makul (S&P 500 ~500; DAX 2021-09-20'den önce 30, sonra 40).
    DAX'ta Yahoo kodu bilinmeyen eski üyeler (ör. Mannesmann) "KOD-YOK:<ad>" koduyla sayılır."""
    from vela.data.symbols import load_symbols

    events, catalog = membership.load_events(), load_symbols()
    for day, count in _counts("SP500", ["1996-06-03", "2008-06-02", "2020-06-01", "2026-12-10"], events, catalog).items():
        assert 480 <= count <= 510, (day, count)
    expected = {"2000-01-03": 30, "2005-06-01": 30, "2015-06-01": 30, "2021-06-01": 30, "2022-06-01": 40, "2026-12-10": 40}
    assert _counts("DAX40", list(expected), events, catalog) == expected


def test_batch_on_list_with_loaded_history_notes_only_missing_former_members(tmp_path, monkeypatch):
    """G-362: DAX geçmişi 2000'den beri yüklü; 2016'da başlayan testte genel uyarı yok, fiyatı olmayan eski üye
    sayıyla not edilir; katalogdaki eski üye (DWNI.DE) üye olduğu günlerle teste girer."""
    monkeypatch.setenv("VELA_HOLDOUT_START", "2030-01-01")
    events = write_events(tmp_path / "e.csv", [
        "2017-01-02,DAX40,DWNI.DE,cikis",
        "2019-06-03,DAX40,YOKAG.DE,cikis",   # fiyatı (katalog satırı) yok
        "2005-06-01,DAX40,ESKI.DE,cikis",    # testten önce çıkmış: sayılmaz
    ])
    monkeypatch.setenv("VELA_UYELIK_DOSYASI", str(events))
    app = create_app(source=lambda ticker, start, end: frame(ticker), store_root=tmp_path / "depo",
                     results_db=tmp_path / "sonuc.sqlite")
    client = TestClient(app, base_url=BASE)
    result = client.post("/api/strategy/batch", json={"code": ALWAYS, "universe": "DAX40", "cost_bps": 0},
                         headers=OWN).json()
    rows = {row["symbol"]: row for row in result["rows"]}
    assert "DWNI.DE" in rows
    close = frame("DWNI.DE")["close"].loc[:"2017-01-02"]
    assert rows["DWNI.DE"]["total_return"] == pytest.approx(close.iloc[-1] / close.iloc[0] - 1, rel=1e-9)
    assert not any("üyelik geçmişi" in note for note in result["notes"])
    assert "1 eski üyenin fiyatı bulunamadı (YOKAG.DE)" in result["survivorship"]



def test_renamed_company_is_a_member_under_its_new_code():
    """G-362: FB → META (2022) kod değişikliği; META 2013'ten beri üye sayılır, FB eski üye sayılmaz."""
    events = membership.load_events()
    dates = pd.DatetimeIndex(["2015-01-02", "2023-01-03"])
    assert membership.member_mask("SP500", "META", dates, current=True, events=events).tolist() == [True, True]
    assert "FB" not in membership.former_members("SP500", events=events)


# --- G-995: BIST 30 ve BIST 100'ün geçmiş üyeleri ------------------------------------------------------------


@pytest.mark.parametrize("index, size", [("BIST30", 30), ("BIST100", 100)])
def test_bist_history_always_has_the_full_number_of_members(index, size):
    from vela.data.symbols import load_symbols

    days = [str(day.date()) for day in pd.date_range("2000-01-01", "2026-12-10", freq="MS")] + ["2026-12-10"]
    counts = _counts(index, days, membership.load_events(), load_symbols())
    assert set(counts.values()) == {size}, {day: n for day, n in counts.items() if n != size}


@pytest.mark.parametrize("index, symbol, day, member", [
    ("BIST100", "ENJSA.IS", "2018-02-13", False),  # KAP 658736: Enerjisa 14.02.2018'de girdi, CarrefourSA çıktı
    ("BIST100", "ENJSA.IS", "2018-02-14", True),
    ("BIST100", "CRFSA.IS", "2018-02-13", True),
    ("BIST100", "CRFSA.IS", "2018-02-14", False),
    ("BIST30", "SKBNK.IS", "2018-02-13", True),
    ("BIST30", "SKBNK.IS", "2018-02-14", False),
    ("BIST30", "ECILC.IS", "2018-02-19", False),  # KAP 659515: MLP Sağlık girdi
    ("BIST100", "ASYAB.IS", "2010-06-01", True),  # Bank Asya: üyeyken değeri düştü, sonra kapandı
    ("BIST100", "ASYAB.IS", "2026-06-01", False),
])
def test_bist_history_has_known_changes(index, symbol, day, member):
    from vela.data.symbols import load_symbols

    row = load_symbols().set_index("symbol").loc[symbol]
    assert membership.member_mask(index, symbol, [day], current=index in list(row["indices"])).tolist() == [member]


def test_former_bist_members_have_a_price_source():
    from vela.data.symbols import DELISTED_BIST, load_symbols

    known = set(load_symbols()["symbol"])
    events = membership.load_events()
    missing = {s for i in ("BIST30", "BIST100") for s in membership.former_members(i, events=events)} - known
    assert missing == {"ITTFH.IS"}  # İttifak Holding: hiçbir ücretsiz kaynakta fiyatı yok
    assert DELISTED_BIST <= known
    traded = {s for i in ("BIST30", "BIST100") for s in membership.former_members(i, events=events)}
    assert DELISTED_BIST <= traded  # hiçbiri bugün üye değil


def test_note_says_that_early_bist_membership_is_an_estimate(tmp_path):
    path = write_events(tmp_path / "e.csv", [])
    for index in ("BIST30", "BIST100"):
        assert membership.survivorship_note(index, pd.Timestamp("2005-01-03"), path=path) is None
        assert "2000-01-01" in membership.survivorship_note(index, pd.Timestamp("1999-12-30"), path=path)
        note = membership.estimate_note(index, pd.Timestamp("2017-06-30", tz="Europe/Istanbul"))
        assert "tahmin" in note and "2017-07-01" in note
        assert membership.estimate_note(index, pd.Timestamp("2017-07-01")) is None
    assert membership.estimate_note("DAX40", pd.Timestamp("2001-01-02")) is None
    assert "tahmin" in membership.estimate_note("BIST100", pd.Timestamp("2000-01-04"))  # fiyatların ilk günü
    assert membership.estimate_note("BIST100", pd.Timestamp("1999-12-30")) is None  # öncesini öteki not söyler


def test_survivorship_text_joins_estimate_and_missing_members(tmp_path):
    from vela.web.universe import survivorship_text

    events = membership.load_events(write_events(tmp_path / "e.csv", ["2019-07-01,BIST100,ITTFH.IS,cikis"]))
    text = survivorship_text("BIST100", pd.Timestamp("2010-01-04"), events, tested=set(), current=set())
    assert "tahmin" in text and "1 eski üyenin fiyatı bulunamadı (ITTFH.IS)" in text
    text = survivorship_text("BIST100", pd.Timestamp("2018-01-02"), events, tested=set(), current=set())
    assert "tahmin" not in text and "ITTFH.IS" in text
    assert survivorship_text("BIST100", pd.Timestamp("2020-01-02"), events, tested=set(), current=set()) is None
