"""G-2149: Nedensellik'in tahmin kaydı; kayıt yalnız sona eklenir, süresi dolan tahmin puanlanır."""

import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from test_five_years import make_client as causality_client
from test_linked import DATA, LAST, prices, walk
from test_questions import UNTIL
from test_questions import make_client as question_client
from vela.causal import forecasts, linked, questions, similar_days, weekly
from vela.web import causality_api, forecasts_api, questions_api

NOW = datetime(2026, 12, 22, 12, tzinfo=UTC)
OWN_PAGE = {"host": "127.0.0.1"}


@pytest.fixture(autouse=True)
def journal(tmp_path, monkeypatch):
    path = tmp_path / "kayit" / "tahminler.jsonl"
    monkeypatch.setenv("VELA_TAHMIN_DOSYASI", str(path))
    return path


def forecast(base="2026-12-18", **changes):
    due = str((pd.Timestamp(base) + pd.Timedelta(weeks=1)).date())
    return {"source": "linked", "symbol": "JPM", "sector": False, "about": {"link": "oil", "span": "1w", "weeks": 1}, "base": base, "due": due,
            "expected": 3.0, "direction": 1, "low": -1.0, "high": 5.0, "usual": 0.0, "unit": "%", "claims": True} | changes


def made(base):
    """Tahminin yazıldığı an: başlangıcından sonraki pazartesi."""
    return datetime.fromisoformat(base).replace(tzinfo=UTC) + timedelta(days=3)


def write(*forecasts_):
    return sum(forecasts.record([one], made(one["base"])) for one in forecasts_)


def outcome(actual):
    return {"linked": lambda one: (one["base"], one["due"], actual)}


# --- Kayıt yalnız sona eklenir; süresi dolan tahmin puanlanır ----------------------------------------------------------


def test_journal_only_grows_and_due_forecasts_are_scored(journal):
    assert forecasts.record([forecast()], NOW) == 1
    written = journal.read_bytes()
    assert forecasts.score(outcome(2.0), NOW) == 0  # süresi dolmadı
    assert journal.read_bytes() == written and forecasts.rows(NOW)["rows"][0]["state"] == "waiting"
    later = NOW + timedelta(days=4)
    assert forecasts.score(outcome(2.0), later) == 1
    assert journal.read_bytes().startswith(written)  # tahminin satırı olduğu gibi durur
    row = forecasts.rows(later)["rows"][0]
    assert row["state"] == "scored" and row["expected"] == 3.0
    assert {name: row["score"][name] for name in ("start", "end", "actual", "hit", "inside")} == {
        "start": "2026-12-18", "end": "2026-12-25", "actual": 2.0, "hit": True, "inside": True}
    whole = journal.read_bytes()
    assert forecasts.score(outcome(-9.0), later) == 0 and journal.read_bytes() == whole  # sonuç ikinci kez yazılmaz


def test_same_forecast_is_written_once(journal):
    forecasts.record([forecast(), forecast()], NOW)
    assert forecasts.record([forecast(expected=9.0)], NOW) == 0
    assert write(forecast(sector=True), forecast("2026-12-11")) == 2
    assert [row["expected"] for row in forecasts.rows(NOW)["rows"]] == [3.0] * 3


def test_open_condition_is_not_asked_again_until_it_is_scored():
    waiting = {"source": "ask", "due": None}
    assert write(forecast("2026-12-04", **waiting)) == 1
    assert write(forecast("2026-12-11", **waiting)) == 0  # aynı haftayı iki kez saydırırdı
    assert forecasts.rows(NOW)["rows"][0]["state"] == "condition"
    forecasts.score({"ask": lambda one: ("2026-12-11", "2026-12-18", 1.0)}, NOW)
    assert forecasts.record([forecast("2026-12-18", **waiting)], NOW) == 1


@pytest.mark.parametrize(("change", "left"), [
    (lambda lines: [lines[0].replace('"expected": 3.0', '"expected": 8.0'), *lines[1:]], 2),  # değiştirilen
    (lambda lines: lines[1:], 2),  # silinen
    (lambda lines: [lines[0][:40], *lines[1:]], 2),  # yarım kalan
])
def test_changed_lines_do_not_count_and_are_reported(journal, change, left):
    for base in ("2026-12-04", "2026-12-11", "2026-12-18"):
        write(forecast(base))
    assert forecasts.rows(NOW)["damaged"] == 0
    journal.write_text("\n".join(change(journal.read_text("utf-8").splitlines())) + "\n", "utf-8")
    found = forecasts.rows(NOW)
    assert len(found["rows"]) == left and found["damaged"] >= 1
    damaged = found["damaged"]
    write(forecast("2026-11-27"))
    assert forecasts.rows(NOW)["damaged"] == damaged  # yeni satır sağlam sayılır


def test_half_written_last_line_does_not_spoil_the_next(journal):
    forecasts.record([forecast()], NOW)
    with open(journal, "a", encoding="utf-8") as file:
        file.write('{"type": "forec')
    write(forecast("2026-12-11"))
    found = forecasts.rows(NOW)
    assert len(found["rows"]) == 2 and found["damaged"] == 1


def test_forecast_without_a_claim_has_no_direction_result():
    forecasts.record([forecast(claims=False)], NOW)
    later = NOW + timedelta(days=5)
    forecasts.score(outcome(7.0), later)
    score = forecasts.rows(later)["rows"][0]["score"]
    assert score["hit"] is None and score["inside"] is False
    assert forecasts.track("linked", later) == {"judged": 0, "hits": 0, "enough": False}


def test_unreadable_price_keeps_the_forecast_visible():
    def broken(one):
        raise OSError("bağlantı yok")

    write(forecast("2026-11-06"))
    assert forecasts.score({"linked": broken}, NOW) == 0
    assert forecasts.rows(NOW)["rows"][0]["state"] == "late"


def test_hit_rate_needs_many_results_from_separate_weeks():
    weeks = [str(day.date()) for day in pd.date_range("2025-06-06", periods=30, freq="W-FRI")]
    same = [forecast(weeks[0], symbol=f"S{i}") for i in range(30)]
    write(*same)
    forecasts.score(outcome(1.0), NOW)
    assert forecasts.track("linked", NOW) == {"judged": 30, "hits": 30, "enough": False}  # hepsi aynı hafta
    write(*(forecast(base) for base in weeks[1:]))
    forecasts.score(outcome(-1.0), NOW)
    assert forecasts.track("linked", NOW) == {"judged": 59, "hits": 30, "enough": True}
    assert forecasts.track("ask", NOW)["judged"] == 0


def test_known_outcome_is_not_a_forecast():
    saturday = datetime(2026, 12, 26, 12, tzinfo=UTC)
    assert forecasts.record([forecast()], saturday) == 0  # süresi dün doldu
    assert forecasts.record([forecast(due="2027-01-15")], saturday) == 0  # dört haftanın ilki yaşandı
    assert forecasts.record([forecast("2026-11-27", due=None, source="ask")], NOW) == 0  # bayat fiyat


def test_one_move_counts_once():
    """Aynı hissenin aynı günlerine bakan üç tahmin tek sonuçtur; güçlü bağınki (ilk yazılan) sayılır."""
    spans = [forecast(about={"link": link, "span": span, "weeks": 1}, direction=way) for link, span, way in (("oil", "1m", 1), ("oil", "3m", 1), ("gas", "1m", -1))]
    forecasts.record(spans, NOW)
    later = NOW + timedelta(days=5)
    assert forecasts.score(outcome(2.0), later) == 3
    assert forecasts.track("linked", later) == {"judged": 1, "hits": 1, "enough": False}


def test_unwritable_journal_does_not_stop_the_answer(journal):
    journal.mkdir(parents=True)
    assert forecasts.record([forecast()], NOW) == 0 and forecasts.track("linked", NOW)["judged"] == 0


# --- Sonuçlar -----------------------------------------------------------------------------------------------------


def lagging():
    """Petrol son haftada sert çıktı, hisse izlemedi."""
    oil = DATA["BZ=F"].copy()
    oil.iloc[-3:] = 0.08
    follows = 0.6 * oil
    follows.iloc[-3:] = 0
    closes = prices(steps=1.2 * DATA["^GSPC"] + follows + walk(50, 0.004))
    return closes | {"BZ=F": 100 * np.exp(oil.cumsum())}


def later_prices():
    ahead = pd.bdate_range(LAST, periods=40)[1:]
    return {name: pd.concat([close, pd.Series(close.iloc[-1], ahead)]) for name, close in lagging().items()}


def test_unpriced_rest_is_scored_against_the_market():
    closes = lagging()
    found = linked.answer("JPM", closes, {}, None, LAST)
    oil = next(link for link in found["links"] if link["name"] == "oil")
    assert oil["spans"]["1w"]["verdict"] == "less"
    assert all(one["kind"] == ("forecast" if one["verdict"] == "less" else "relation") for link in found["links"] for one in link["spans"].values())
    week = next(one for one in linked.forecasts("JPM", found, LAST, closes, "2026-12-22", sector=False) if one["about"] == {"link": "oil", "span": "1w", "weeks": 1}) | {"made": "2026-12-20T10:00:00+00:00"}
    assert week["direction"] == 1 and 10 < week["expected"] < 20 and week["due"] == "2026-12-25"
    assert linked.after(week, closes, LAST) is None
    ahead = pd.bdate_range(LAST, periods=7)[1:]
    for name, step in (("JPM", 0.03), ("^GSPC", 0.01)):
        closes[name] = pd.concat([closes[name], closes[name].iloc[-1] * np.exp(pd.Series(step, ahead).cumsum())])
    half = closes | {"JPM": closes["JPM"][:"2026-12-23"]}
    assert linked.after(week, half, pd.Timestamp("2026-12-25")) is None  # fiyatı çarşambada kalmış
    holes = {name: close[(close.index <= LAST) | (close.index > "2027-01-08")] if name in ("JPM", "^GSPC") else close for name, close in later_prices().items()}
    assert linked.after(week, holes, pd.Timestamp("2027-01-29")) is None  # eksik haftanın yerine sonraki hafta sayılmaz
    start, end, actual = linked.after(week, closes, pd.Timestamp("2026-12-25"))
    assert (start, end) == ("2026-12-18", "2026-12-25")
    assert actual == pytest.approx(100 * np.expm1(0.15 - found["market_beta"] * 0.05)) and found["market_beta"] == pytest.approx(1.2, abs=0.05)
    old = {name: value for name, value in week.items() if name != "seen"}  # G-2274'ten önceki kayıt: eski kuralıyla puanlanır
    _, _, actual = linked.after(old | {"made": "2026-12-22T10:00:00+00:00"}, closes, pd.Timestamp("2026-12-25"))
    assert actual == pytest.approx(100 * np.expm1(0.09 - found["market_beta"] * 0.03))  # salı yazıldı: pazartesi ve salı sayılmaz
    empty = {name: close.drop(close[LAST + pd.Timedelta(days=1):"2026-12-25"].index) for name, close in closes.items()}
    assert linked.after(week, empty, pd.Timestamp("2026-12-25")) is None  # o hafta hiç kapanış yok: sonuç sıfır sayılmaz


def test_no_forecast_from_an_unfinished_week():
    closes = lagging()
    found = linked.answer("JPM", closes, {}, None, LAST)
    assert linked.forecasts("JPM", found | {"until": "2026-12-11"}, LAST, closes, "2026-12-22", sector=False) == []


def test_part_that_already_happened_is_not_forecast_again():
    """G-2254: hafta ortasında yazılan tahmin yalnız kalanı bekler."""
    closes = lagging()
    found = linked.answer("JPM", closes, {}, None, LAST)

    def week(stock, market=0.0, lost=(), late=()):
        ahead = pd.bdate_range(LAST, periods=3)[1:]  # pazartesi, salı
        steps = {"JPM": stock, "^GSPC": market}
        now = {name: pd.concat([close, close.iloc[-1] * np.exp(pd.Series(steps.get(name, 0.0) / 2, ahead).cumsum())]) if name not in lost else close
               for name, close in closes.items()}
        now |= {name: now[name].iloc[:-1] for name in late}
        return next((one for one in linked.forecasts("JPM", found, LAST, now, "2026-12-22", sector=False) if one["about"]["link"] == "oil" and one["about"]["span"] == "1w"), None)

    whole = week(0.0)["expected"]
    assert whole == pytest.approx(next(one for one in linked.forecasts("JPM", found, LAST, closes, "2026-12-22", sector=False) if one["about"]["span"] == "1w")["expected"])
    log = 100 * np.log1p(whole / 100)
    assert week(0.04)["expected"] == pytest.approx(100 * np.expm1((log - 4) / 100))
    assert week(0.04, 0.02)["expected"] == pytest.approx(100 * np.expm1((log - 4 + 2 * found["market_beta"]) / 100))  # borsayla gelen kısım bağın değildir
    assert week(-0.03)["expected"] == pytest.approx(100 * np.expm1((log + 3) / 100))
    assert week(log / 100 - 0.001) is None and week(log / 100 + 0.1) is None  # kalan, hissenin olağan oynamasından küçük
    assert week(0.04, lost=("^GSPC",)) is None  # borsanın yaptığı bilinmeden ne kadarının olduğu söylenemez
    assert week(0.04, late=("^GSPC",)) is None and week(0.04, late=("JPM",)) is None  # biri bir gün geride


def test_move_of_the_day_it_was_written_counts():
    """G-2274: salı kapanmadan yazılan tahminde salının hareketi ya beklenenden düşülür ya sonuca girer, kaybolmaz."""
    closes = lagging()
    found = linked.answer("JPM", closes, {}, None, LAST)

    def written(days):
        ahead = pd.bdate_range(LAST, periods=days + 1)[1:]
        seen = {name: pd.concat([close, pd.Series(close.iloc[-1], ahead)]) for name, close in closes.items()}
        return next(one for one in linked.forecasts("JPM", found, LAST, seen, "2026-12-22", sector=False) if one["about"]["link"] == "oil" and one["about"]["span"] == "1w")

    days = pd.bdate_range(LAST, periods=12)[1:]
    jump = pd.Series(0.0, days)
    jump["2026-12-22"] = 0.1  # salı
    later = {name: pd.concat([close, close.iloc[-1] * np.exp((jump if name == "JPM" else 0 * jump).cumsum())]) for name, close in closes.items()}
    for known, seen, actual in ((0, "2026-12-18", 0.1), (1, "2026-12-21", 0.1), (2, "2026-12-22", 0.0)):
        one = written(known)
        assert one["seen"] == seen
        result = linked.after(one | {"made": "2026-12-22T10:00:00+00:00"}, later, pd.Timestamp("2026-12-25"))
        assert result[2] == pytest.approx(100 * np.expm1(actual), abs=1e-9)


def test_sector_forecast_waits_for_the_market_close():
    """Sektörün yazılırken bilinen hareketi sonuca girmesin: borsanın son günü sektörünkinden eskiyse tahmin yazılmaz."""
    closes = lagging()
    closes |= {name: closes["JPM"] for name in linked.peers("JPM").members}
    found = linked.answer("JPM", closes, {}, None, LAST, sector=True)
    found = found | {"links": [one | {"until": found["until"], "spans": {"1w": {"verdict": "less", "expected": 9.0, "actual": 0.0, "usual": 1.0}}} for one in found["links"][:1]]}
    day = pd.Series([0.0], pd.bdate_range(LAST, periods=2)[1:])

    def written(late=()):
        seen = {name: close if name in late else pd.concat([close, day + close.iloc[-1]]) for name, close in closes.items()}
        return linked.forecasts("JPM", found, LAST, seen, "2026-12-22", sector=True)

    assert [one["seen"] for one in written()] == ["2026-12-21"] and [one["seen"] for one in written(closes)] == ["2026-12-18"]
    assert written(("^GSPC",)) == []
    closes[next(name for name in linked.peers("JPM").members if name != "JPM")] = closes["JPM"][:0]  # mumu daha bitmemiş yeni üye
    assert [one["seen"] for one in written(closes)] == ["2026-12-18"]


def test_question_waits_for_its_cause():
    days = pd.date_range("2026-10-02", periods=6, freq="W-FRI")
    weeks = pd.DataFrame({"us10y": [9.0, 1.0, 2.0, 8.0, 0.0, 0.0], "reit": [0.0, 0.0, 0.0, 0.0, -2.0, 1.0]}, days)
    one = {"about": {"cause": "us10y", "target": "reit", "weeks": 1}, "threshold": 5.0, "base": "2026-10-09", "unit": "%", "made": "2026-10-12T10:00:00+00:00"}
    assert questions.after(one, weeks.iloc[:4]) is None
    assert questions.after(one, weeks) == ("2026-10-23", "2026-10-30", pytest.approx(-2.0))
    assert questions.after(one | {"threshold": -5.0}, weeks) is None
    last = one | {"base": "2026-10-23", "made": "2026-10-25T10:00:00+00:00"}
    assert questions.after(last, weeks) == ("2026-10-23", "2026-10-30", pytest.approx(-2.0))
    assert questions.after(last | {"made": "2026-10-27T10:00:00+00:00"}, weeks) is None  # salı yazıldı: o hafta başlamıştı
    assert questions.after(one, weeks.drop(days[4])) is None  # silinen haftanın yerine sonraki hafta sayılmaz


def test_basket_reaches_as_far_as_most_of_its_companies():
    days = pd.to_datetime(["2026-12-18", "2026-12-25"])
    closes = {symbol: pd.Series(1.0, days) for symbol in (*weekly.BUILDERS, "VNQ", "SPY")}
    closes |= {"DHI": closes["DHI"][:1], "SPY": closes["SPY"][:1]}
    assert weekly.reaches("builders", closes) == days[1] and weekly.reaches("reit_rel", closes) == days[0]
    closes = {symbol: pd.Series(1.0, days) for symbol in weekly.symbols_of(["gyo_rel"])}
    assert weekly.reaches("gyo_rel", closes | {"XU100.IS": closes["XU100.IS"][:1]}) == days[0]  # karşılaştırılan endeks geride


def test_week_without_a_close_is_not_a_zero_move():
    days = pd.bdate_range("2026-11-30", "2026-12-18")
    closes = {symbol: pd.Series(1.0, days) for symbol in ("VNQ", "SPY")}
    weeks = pd.DataFrame({"reit_rel": 0.0, "spx": 0.0}, pd.date_range("2026-12-04", periods=3, freq="W-FRI"))
    gap = closes | {"VNQ": closes["VNQ"].drop(days[5:10])}
    assert list(weekly.without_gaps(weeks, gap)["reit_rel"].isna()) == [False, True, False]
    assert not weekly.without_gaps(weeks, gap)["spx"].isna().any() and not weekly.without_gaps(weeks, closes).isna().any().any()


def test_half_week_of_one_company_is_cut():
    days = pd.to_datetime(["2026-12-11", "2026-12-18", "2026-12-23"])
    assert list(weekly.settled(pd.Series(1.0, days)).index) == list(days[:2])
    assert list(weekly.settled(pd.Series(1.0, days[:2])).index) == [days[0]]  # cuma kapanışı yarım inmiş olabilir


def test_similar_day_is_scored_on_the_trading_day():
    level = pd.Series([90.0, 100.0, 101.0, 103.0, 104.0], pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-23", "2026-12-28"]))
    one = {"about": {"days": 2}, "base": "2026-12-18"}
    assert similar_days.after(one, level) == ("2026-12-18", "2026-12-23", pytest.approx(3.0))
    assert similar_days.after(one, level.iloc[:-1]) is None  # sonrasında kapanış yok: son fiyat yarım inmiş olabilir
    assert similar_days.after({"about": {"days": 4}, "base": "2026-12-18"}, level) is None


# --- Sunucu yolları -----------------------------------------------------------------------------------------------


def at(monkeypatch, module, day):
    monkeypatch.setattr(module, "_now", lambda: pd.Timestamp(day, tz="UTC").to_pydatetime())


def test_every_answer_has_one_kind(tmp_path, monkeypatch):
    client = question_client(tmp_path, monkeypatch)
    ask = "/api/questions/ask?cause=us10y&target=reit"
    assert client.get(ask).json()["kind"] == "relation"
    later = client.get(ask + "&ahead=1").json()
    assert later["kind"] == "forecast" and later["track"] == {"judged": 0, "hits": 0, "enough": False}
    assert client.get("/api/questions/together?target=reit&cause=us10y").json()["kind"] == "relation"
    assert client.get("/api/questions/chain?link=us10y&link=reit").json()["kind"] == "relation"


def test_question_is_recorded_from_today_even_if_measured_earlier(tmp_path, monkeypatch):
    client = question_client(tmp_path, monkeypatch)
    at(monkeypatch, forecasts_api, "2026-12-27")
    client.get(f"/api/questions/ask?cause=us10y&target=reit&before={UNTIL}&record=true")  # aynı hafta tahmin değildir
    found = client.get(f"/api/questions/ask?cause=us10y&target=reit&ahead=4&before={UNTIL}&record=true").json()
    (row,) = client.get("/api/forecasts").json()["rows"]
    assert row["base"] == "2026-12-25" and row["state"] == "condition" and row["expected"] == found["median"] and row["claims"] == (found["chance"] < questions.CLAIM and found["n"] >= 20)
    assert row["threshold"] == found["threshold"] and found["weeks"][0]["date"] < UNTIL


def test_only_the_screen_records(tmp_path, monkeypatch):
    """G-2255: yapay zekânın ve toplu sorguların baktığı tahmin kayda girmez."""
    client = question_client(tmp_path, monkeypatch)
    for module in (questions_api, forecasts_api):
        at(monkeypatch, module, "2026-12-27")
    ask = "/api/questions/ask?cause=us10y&target=reit&ahead=4"
    assert client.get(ask).json()["kind"] == "forecast" and client.get("/api/forecasts").json()["rows"] == []
    client.get(ask + "&record=true")
    assert len(client.get("/api/forecasts").json()["rows"]) == 1


def test_linked_forecast_is_recorded_and_scored_by_the_page(tmp_path, monkeypatch):
    closes = lagging()
    ahead = pd.bdate_range(LAST, periods=11)[1:]
    for name in ("JPM", "^GSPC"):
        closes[name] = pd.concat([closes[name], closes[name].iloc[-1] * np.exp(pd.Series(0.03 if name == "JPM" else 0.0, ahead).cumsum())])
    client = causality_client(tmp_path, monkeypatch, closes)
    monkeypatch.setattr(causality_api.daily_series, "load", lambda name: pd.Series(dtype=float))
    monkeypatch.setenv("VELA_CACHE_DIR", str(tmp_path / "onbellek"))
    for module in (causality_api, forecasts_api):
        at(monkeypatch, module, "2026-12-22")
    assert client.get("/api/causality/JPM/linked?record=true").json()["track"]["judged"] == 0
    listed = client.get("/api/forecasts").json()
    assert listed["rows"] and {row["state"] for row in listed["rows"]} == {"waiting"} and listed["damaged"] == 0
    for module in (causality_api, forecasts_api):
        at(monkeypatch, module, "2026-12-29")
    assert client.post("/api/forecasts/score", headers=OWN_PAGE | {"origin": "http://kotu.example"}).status_code == 403
    assert client.post("/api/forecasts/score", headers=OWN_PAGE).json()["scored"] >= 1
    row = next(row for row in client.get("/api/forecasts").json()["rows"] if row["about"] == {"link": "oil", "span": "1w", "weeks": 1})
    assert row["state"] == "scored" and row["score"]["hit"] is True and row["score"]["actual"] == pytest.approx(100 * np.expm1(0.09), rel=0.01)  # salı yazıldı
    assert json.dumps(row, allow_nan=False)


def test_similar_days_are_recorded_only_for_the_last_close(tmp_path, monkeypatch):
    closes = prices()
    client = causality_client(tmp_path, monkeypatch, closes)
    for module in (causality_api, forecasts_api):
        at(monkeypatch, module, "2026-12-19 06:00")  # petrolün cuma kapanışı kesinleşti (G-2288)
    found = client.get("/api/causality/JPM").json()
    assert found["kind"] == "explanation"
    client.get("/api/causality/JPM/similar?day=2024-06-03&record=true")
    assert client.get("/api/forecasts").json()["rows"] == []
    last = client.get("/api/causality/JPM/similar?day=2026-12-18&record=true").json()
    assert last["kind"] == "forecast" and len(client.get("/api/forecasts").json()["rows"]) == len(last["after"])
