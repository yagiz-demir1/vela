"""G-1760…G-1764: yapay zekâ bağlantısında yeni özellikler: mum boyu, açık pozisyon, Olaylar, endeks sayfası, kendi koşulları.
Ayrılmış dönem (2022-01-01'den sonrası) hiçbirinde görünmez; yalnız "bugün pozisyonda mı" sorusu son güne bakar."""

import asyncio
import json
import re
from types import SimpleNamespace

import pytest

from final_period import final_url
from test_ai_link import Assistant, assistant, client, finished, history, rows_of  # noqa: F401 (fikstürler)
from test_layers_api import HEDGED, OWN, PLAIN
from vela.ai_link import guide, pages, shape
from vela.ai_link.calls import ToolError
from vela.data import index_weights
from vela.ui import saved_indicators, watchlists

CUTOFF = "2022-01-01"
LAST = "2023-12-29"
ALWAYS = '@strateji(ad="Hep içeride", parametreler={"n": 5})\ndef k(f, g, p):\n    return f.close > 0, f.close < 0\n'
NEVER = '@strateji(ad="Hiç", parametreler={"n": 5})\ndef k(f, g, p):\n    return f.close < 0, f.close > 0\n'
SHORT = ('@strateji(ad="Kısa", parametreler={"n": 5}, yon="kisa")\ndef k(f, g, p):\n    ay = f.close.index.month\n'
         '    return pd.Series((ay == 12), f.close.index), pd.Series((ay != 12), f.close.index)\n')
OWN_INDICATOR = '@gosterge(ad="Fark", panel="alt", parametreler={"n": 10})\ndef fark(f, g, p):\n    return f.close - g.sma(p.n)\n'


@pytest.fixture(autouse=True)
def _no_weight_download(monkeypatch):
    def offline(url):
        raise OSError("testte ağ yok")
    monkeypatch.setattr(index_weights, "_fetch", offline)


# --- G-1760: mum boyu ---

def test_search_runs_on_weekly_candles_and_says_so(assistant):
    weekly = finished(assistant, assistant.use("start_search", mode="own", code=PLAIN, symbols=["^NDX"], timeframe="1w"))
    daily = finished(assistant, assistant.use("start_search", mode="own", code=PLAIN, symbols=["^NDX"]))
    assert weekly["timeframe"] == "1w" and "timeframe" not in daily
    assert rows_of(weekly["candidates"])[0]["sharpe"] != rows_of(daily["candidates"])[0]["sharpe"]
    listed = {row["id"]: row for row in rows_of(assistant.use("list_results"))}
    assert listed[f"atolye-{rows_of(weekly['candidates'])[0]['candidate_id']}"]["timeframe"] == "1w"
    assert listed[f"atolye-{rows_of(daily['candidates'])[0]['candidate_id']}"]["timeframe"] is None


def test_hourly_search_outside_crypto_is_refused_with_the_reason(assistant):
    assert "kripto" in assistant.refused("start_search", mode="own", code=PLAIN, symbols=["^NDX"], timeframe="4h")
    assert "Input should be" in assistant.refused("start_search", mode="own", code=PLAIN, symbols=["^NDX"], timeframe="3h")


def test_single_test_runs_on_weekly_candles(assistant):
    weekly, daily = (assistant.use("run_test", code=PLAIN, symbols=["^NDX"], timeframe=candle) for candle in ("1w", "1d"))
    assert weekly["metrics"]["trades"] < daily["metrics"]["trades"]
    listed = {row["id"]: row for row in rows_of(assistant.use("list_results"))}
    assert listed[str(weekly["history_id"])]["timeframe"] == "1w"
    assert "kripto" in assistant.refused("run_test", code=PLAIN, symbols=["^NDX"], timeframe="4h")


def test_candle_named_in_the_code_is_used_when_none_is_chosen(assistant):
    """Seçilmeyen mum `1d` diye gönderilseydi haftalık kayıtlı strateji sessizce günlük ölçülürdü."""
    named, chosen = (assistant.use("run_test", code=code, symbols=["^NDX"], **extra)["metrics"]
                     for code, extra in (("# Mum: 1w\n" + PLAIN, {}), (PLAIN, {"timeframe": "1w"})))
    assert named == chosen


def test_saved_compared_and_mixed_strategies_name_their_candle(assistant):
    weekly = "# Mum: 1w\n" + PLAIN
    assistant.use("save_strategy", code=weekly, name="Haftalik")
    assert [row["timeframe"] for row in assistant.use("list_strategies")["strategies"]] == ["1w"]
    compared = rows_of(assistant.use("compare_strategies", symbol="^NDX", strategies=[{"code": weekly}, {"code": PLAIN}]))
    assert {row["timeframe"] for row in compared} == {"1w", "1d"}  # satırlar sonuca göre sıralıdır
    mixed = assistant.use("run_mix", sleeves=[{"code": weekly, "symbol": "^NDX"}, {"code": PLAIN, "symbol": "^GSPC"}])
    assert rows_of(mixed["sleeves"])[0]["timeframe"] == "1w"


def test_list_test_runs_on_weekly_candles(assistant):
    watchlists.save_watchlist("Bankalar", ["GARAN.IS", "AKBNK.IS", "ISCTR.IS", "YKBNK.IS"])
    weekly, daily = (rows_of(assistant.use("run_list_test", code=PLAIN, universe="Bankalar", timeframe=candle)) for candle in ("1w", "1d"))
    assert {row["symbol"]: row["trades"] for row in weekly} != {row["symbol"]: row["trades"] for row in daily}
    assert "Input should be" in assistant.refused("run_list_test", code=PLAIN, universe="Bankalar", timeframe="1h")


# --- G-1761: açık pozisyon ---

def test_position_today_of_a_saved_test_shows_no_return_or_price(assistant):
    saved = assistant.use("run_test", code=ALWAYS, symbols=["^NDX"])["history_id"]
    before = history(assistant.client)
    answer = assistant.use("position_today", id=str(saved))
    assert answer["as_of"] == LAST and answer["symbol"] == "^NDX"
    assert answer["open"] == [{"side": "long", "entered": shape.LONG_AGO}]
    assert set(answer) == {"strategy", "symbol", "as_of", "open", "note"}  # getiri, fiyat ve büyüklük yok
    assert history(assistant.client) == before  # deneme ve kayıt değil
    assert assistant.client.get("/api/strategy/final-looks").json()["count"] == 0


def test_position_today_names_a_recent_entry_the_side_and_the_layers(assistant):
    short = assistant.use("run_test", code=SHORT, symbols=["^NDX"], assumptions={"shorts": "allow"})["history_id"]
    assert assistant.use("position_today", id=str(short))["open"] == [{"side": "short", "entered": "2023-12-01"}]
    none = assistant.use("run_test", code=NEVER, symbols=["^NDX"])["history_id"]
    assert assistant.use("position_today", id=str(none))["open"] == []
    hedged = assistant.use("run_test", code=HEDGED, symbols=["^NDX"])["history_id"]
    layers = assistant.use("position_today", id=str(hedged))["open"]
    assert {"side": "long", "layer": "spot", "entered": shape.LONG_AGO} in layers


def test_position_today_uses_the_settings_and_parameters_of_the_test(assistant):
    code = ALWAYS.replace("f.close > 0, f.close < 0", "f.close > p.n, f.close < 0")
    inside, outside = rows_of(assistant.use("run_test", code=code, symbols=["^NDX"], variants=[{"n": 5}, {"n": 10**9}]))
    assert assistant.use("position_today", id=str(inside["history_id"]))["open"]
    assert not assistant.use("position_today", id=str(outside["history_id"]))["open"]
    stopped = assistant.use("run_test", code=ALWAYS, symbols=["^NDX"], risk={"max_drawdown_pct": 1})["history_id"]
    assert not assistant.use("position_today", id=str(stopped))["open"]  # düşüş sınırı testte olduğu gibi durdurur


def test_position_today_of_a_search_candidate(assistant):
    done = finished(assistant, assistant.use("start_search", mode="own", code=ALWAYS, symbols=["^NDX"]))
    key = f"atolye-{rows_of(done['candidates'])[0]['candidate_id']}"
    assert assistant.use("position_today", id=key)["open"][0]["side"] == "long"
    many = finished(assistant, assistant.use("start_search", mode="own", code=ALWAYS, symbols=["^NDX", "^GSPC"]))
    assert "one symbol" in assistant.refused("position_today", id=f"atolye-{rows_of(many['candidates'])[0]['candidate_id']}")
    weekly = finished(assistant, assistant.use("start_search", mode="own", code=ALWAYS, symbols=["^NDX"], timeframe="1w"))
    key = f"atolye-{rows_of(weekly['candidates'])[0]['candidate_id']}"
    assert assistant.use("position_today", id=key)["open"][0]["side"] == "long"


def test_position_today_of_every_setting_of_a_grid(assistant):
    code = ALWAYS.replace("f.close > 0, f.close < 0", "f.close > p.n, f.close < p.n")
    grid = finished(assistant, assistant.use("start_search", mode="grid", code=code, symbols=["^NDX"],
                                             ranges={"n": {"start": 1, "stop": 1_000_001, "step": 500_000}}))
    keys = {row["params"]["n"]: f"atolye-{row['candidate_id']}" for row in rows_of(grid["candidates"])}
    assert assistant.use("position_today", id=keys[1])["open"] and not assistant.use("position_today", id=keys[1_000_001])["open"]
    assert assistant.use("position_today", id=f"arama-{grid['session_id']}")["open"]


def _changes_on_the_last_day(inside_before):
    """`icerde`: son günde (2023-12-29) değişen koşul."""
    return (f'    son = pd.Series(f.close.index >= pd.Timestamp("{LAST}"), f.close.index)\n    icerde = {"~son" if inside_before else "son"}\n')


def test_layered_position_closed_on_the_last_day_is_not_open(assistant):
    head = '@strateji(ad="Son gün", parametreler={"n": 5})\ndef k(f, g, p):\n' + _changes_on_the_last_day(True)
    code = head + "    return [spot(1.0 * icerde), vadeli(-0.5 * icerde)]\n"
    saved = assistant.use("run_test", code=code, symbols=["^NDX"])["history_id"]
    assert assistant.use("position_today", id=str(saved))["open"] == []


def test_signal_of_the_last_day_is_not_bought_yet_when_trading_at_the_next_open(assistant):
    code = ('@strateji(ad="Son gün", parametreler={"n": 5})\ndef k(f, g, p):\n' + _changes_on_the_last_day(False)
            + "    return icerde, ~icerde\n")
    late = assistant.use("run_test", code=code, symbols=["^NDX"], assumptions={"execution": "next_open"})["history_id"]
    answer = assistant.use("position_today", id=str(late))
    assert answer["open"] == [{"side": "long", "entered": shape.NEXT_OPEN}] and answer["timing"] == shape.NEXT_OPEN_NOTE
    same_day = assistant.use("run_test", code=code, symbols=["^NDX"], assumptions={"execution": "close"})["history_id"]
    assert assistant.use("position_today", id=str(same_day))["open"] == [{"side": "long", "entered": LAST}]


def test_position_today_refuses_unsaved_code_and_results_of_the_reserved_period(assistant):
    assert "Extra inputs" in assistant.refused("position_today", id="1", code=PLAIN)
    assert "999" in assistant.refused("position_today", id="999")
    assert "Unknown id" in assistant.refused("position_today", id="yok")
    seen = assistant.client.post(final_url(assistant.client), headers=OWN, json={"code": PLAIN, "symbol": "^NDX", "period": "final"}).json()
    assert assistant.refused("position_today", id=str(seen["history_id"])) == shape.HIDDEN


# --- G-1762: Olaylar ---

def test_world_events_are_listed_and_filtered(assistant):
    everything = assistant.use("world_events")
    assert everything["total"] == len(everything["rows"]) >= 71
    elections = rows_of(assistant.use("world_events", kind="election"))
    assert 0 < len(elections) < everything["total"]
    assert [row["id"] for row in rows_of(assistant.use("world_events", find="ever given"))] == ["suez-2021"]


def test_event_effect_is_measured_only_with_prices_before_the_reserved_period(assistant):
    event = assistant.use("world_events", id="suez-2021")
    assert event["text"] and event["sources"] and event["prices_until"] == CUTOFF
    full = assistant.client.get("/api/world-events/effects").json()["effects"]
    shown = {row["symbol"]: row for row in rows_of(event["markets"])}
    for row in full["suez-2021"]:
        assert shown[row["symbol"]]["after_5_days"] == pytest.approx(row["d5"], abs=1e-4)
        assert shown[row["symbol"]]["days_watched"] < row["watched"]  # sınırdan sonraki günler izlenmedi
    late = next(row["id"] for row in rows_of(assistant.use("world_events")) if "2022-02" <= row["date"] < "2023-06" and full[row["id"]])
    assert "markets" not in assistant.use("world_events", id=late)
    assert "Unknown event" in assistant.refused("world_events", id="yok")


# --- G-1609: olay türü tablosu ---

def test_event_type_gives_every_example_with_counts_and_chance(assistant):
    types = assistant.use("world_events")["types"]
    assert len(types) == 11 and types["war"] == 18
    answer = assistant.use("world_events", type="war")
    page = assistant.client.get("/api/world-events/types/war", params={"before": CUTOFF}).json()
    markets = rows_of(answer["markets"])
    assert [row["symbol"] for row in markets] == [market["symbol"] for market in page["markets"]]
    summary = page["markets"][0]["summary"]
    assert markets[0]["n"] == [summary[span]["n"] for span in ("d1", "d5", "d20")]
    assert markets[0]["median"] == [summary[span]["median"] for span in ("d1", "d5", "d20")]
    assert markets[0]["rose"] == [summary[span]["up"] for span in ("d1", "d5", "d20")]
    assert len(rows_of(answer["examples"])) == 18 and answer["examples_symbol"] == markets[0]["symbol"]
    assert answer["luck"]["tests"] >= answer["luck"]["found"] and "after" in answer["note"] and "caused" in answer["note"]


def test_event_type_examples_of_another_market(assistant):
    answer = assistant.use("world_events", type="war", symbol="GC=F")
    assert answer["examples_symbol"] == "GC=F"
    assert "^GDAXI" in assistant.refused("world_events", type="war", symbol="AAPL")
    assert "war" in assistant.refused("world_events", type="yok")


def test_event_type_never_shows_the_reserved_period(assistant):
    full = {row["id"]: row for row in assistant.client.get("/api/world-events/types/war").json()["markets"][0]["rows"]}
    late = [key for key, row in full.items() if row["date"] >= CUTOFF and row["d1"] is not None]
    answer = assistant.use("world_events", type="war")
    shown = {row["id"]: row for row in rows_of(answer["examples"])}
    assert late and all(shown[key].get("after_1_day") is None for key in late) and answer["prices_until"] == CUTOFF


def test_examples_name_the_market_they_were_measured_on(assistant):
    """Yabancı seçim kendi ülkesinin endeksiyle ölçülür: hangisi olduğu yazmazsa program tahmin eder."""
    answer = assistant.use("world_events", type="other_election", symbol="own")
    page = assistant.client.get("/api/world-events/types/other_election", params={"before": CUTOFF}).json()["markets"][0]["rows"]
    assert [row["symbol"] for row in rows_of(answer["examples"])] == [row["symbol"] for row in page]
    assert "symbol" not in assistant.use("world_events", type="war", symbol="GC=F")["examples"]["columns"]  # hepsi aynıysa yinelenmez


@pytest.mark.parametrize(("markets", "missing", "symbol"), [([{"symbol": "^GSPC"}], ["GC=F"], "GC=F"), ([], ["^GSPC", "GC=F"], "")])
def test_failed_price_download_is_not_called_an_unknown_symbol(markets, missing, symbol):
    async def get(path, **params):
        return {"type": "war", "markets": markets, "missing": missing}

    context = SimpleNamespace(api=SimpleNamespace(get=get))
    with pytest.raises(ToolError, match="could not be loaded"):
        asyncio.run(pages.show_events(context, pages.EventArgs(type="war", symbol=symbol)))


def test_guide_says_after_and_asks_for_sources(assistant):
    text = guide.topic_text("context", {})
    for expected in ("type", "never say that the event caused", "sources", "too few examples", "luck"):
        assert expected in text, expected


# --- G-1763: endeks sayfası ---

def test_index_members_facts_and_statistics_before_the_reserved_period(assistant):
    answer = assistant.use("index_info", symbol="^GDAXI", members=5)
    assert answer["members_total"] >= 38 and len(answer["members"]["rows"]) == 5 and answer["facts"]["provider"] == "STOXX"
    stats = answer["statistics"]
    assert stats["until"] < CUTOFF and stats["worst_drawdown"] < 0 < stats["volatility"]
    assert "days" not in stats and answer["weights"] == {"kind": "not available"}
    changes = rows_of(assistant.use("index_info", symbol="XU100.IS", members=0)["recent_changes"])
    assert 0 < len(changes) <= shape.MAX_CHANGES and {row["change"] for row in changes} <= {"added", "removed"}
    today = assistant.client.get("/api/index/stats", params={"symbol": "^GDAXI"}).json()
    assert today["days"][-1] == LAST  # sayfanın kendisi değişmedi


def test_index_weights_come_largest_first(assistant):
    basket = assistant.use("index_info", symbol="DX-Y.NYB")
    weights = [row["weight"] for row in rows_of(basket["members"])]
    assert basket["weights"]["kind"] == "fixed" and weights == sorted(weights, reverse=True) and sum(weights) == pytest.approx(1, abs=0.01)


def test_volatility_index_has_no_statistics_and_a_stock_is_refused(assistant):
    assert "statistics" not in assistant.use("index_info", symbol="^VIX")
    assert "endeks" in assistant.refused("index_info", symbol="AAPL")


# --- G-1764: kendi koşulları ---

RULES = {"name": "Dipten dönüş", "entry": [{"left": {"name": "rsi", "params": {"window": 14}}, "op": "<", "right": 45}],
         "exit": [{"left": {"name": "rsi", "params": {"window": 14}}, "op": ">", "right": 60}]}


def test_conditions_become_code_that_can_be_tested(assistant):
    code = assistant.use("conditions_to_code", **RULES)["code"]
    assert history(assistant.client) == []  # yalnız kod: deneme değil
    assert assistant.use("run_test", code=code, symbols=["^NDX"])["metrics"]["trades"] > 0
    until_broken = assistant.use("conditions_to_code", name="Eğilim", entry=[
        {"left": {"name": "close"}, "op": ">", "right": {"name": "sma", "params": {"window": 50}, "lag": 2}}])["code"]
    assert ".shift(2)" in until_broken and "~" in until_broken


def test_wrong_conditions_are_refused(assistant):
    broken = {**RULES, "entry": [{"left": {"name": "yok"}, "op": "<", "right": 1}]}
    assert "yok" in assistant.refused("conditions_to_code", **broken)
    typo = {**RULES, "entry": [{"left": {"name": "rsi", "lags": 3}, "op": "<", "right": 1}]}
    assert "Extra inputs" in assistant.refused("conditions_to_code", **typo)


def test_the_users_own_indicators_are_in_the_guide_and_in_conditions(assistant):
    saved_indicators.save_indicator(OWN_INDICATOR)
    text = assistant.raw("guide", topic="conditions")["content"][0]["text"]
    assert "ozel:fark" in text and "n=10" in text
    code = assistant.use("conditions_to_code", name="Farkla", entry=[{"left": {"name": "ozel:fark", "params": {"n": 20}}, "op": ">", "right": 0}])["code"]
    assert assistant.use("run_test", code=code, symbols=["^NDX"])["metrics"]["trades"] > 0


def test_example_conditions_in_the_guide_work(assistant):
    example = json.loads(re.search(r"^\{.*?^ \"exit.*?\}$", guide.topic_text("conditions", {}), re.S | re.M).group(0))
    assert "@strateji" in assistant.use("conditions_to_code", **example)["code"]


def test_new_answers_stay_small(assistant):
    """G-1555 ile aynı kural: aşılıyorsa ayrıntı ayrı çağrıya taşınmalı."""
    for name, arguments, limit in (("world_events", {}, 7_000), ("world_events", {"id": "suez-2021"}, 1_600), ("world_events", {"type": "war"}, 3_500),
                                   ("index_info", {"symbol": "^GDAXI"}, 3_000)):
        assert len(assistant.raw(name, **arguments)["content"][0]["text"]) < limit, name


def test_new_topics_are_announced(assistant):
    assert {"conditions", "context"} <= set(assistant.use("overview")["guide_topics"])
